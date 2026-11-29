"""Bolt's skills: small add-on abilities, one Python file each in this folder.

A skill file defines:

    NAME = "Weather"                       # shown in the Skills window
    DESCRIPTION = "Current weather and forecast"
    EXAMPLES = ["what's the weather", "will it rain tomorrow in Boston"]
    PATTERN = re.compile(r"...", re.I)     # when this matches what you say/type, the skill runs
    PRIORITY = 50                          # optional: lower runs first when several match
    FIRST = True                           # optional: asked before reminders, tricks and Home Assistant too

    def run(text, match, ctx):             # runs on a background thread
        return "the reply"                 # or None to pass ("not for me"), letting chat/AI answer

    def wanted(text, match, ctx): ...      # optional: a quick second check after PATTERN; False means "not for me"

`ctx` (SkillContext) gives you:
    ctx.settings            dict saved in config.json under skills.<file name>; call ctx.save() after changing it
    ctx.bot_name            Bolt's name
    ctx.ask_ai(prompt)      one-shot AI answer (blocking, returns text)
    ctx.on_ui(fn)           run fn on the UI thread (needed to touch Bolt himself)
    ctx.call_ui(fn)         the same, but waits and returns the result (for the clipboard, say)
    ctx.phone               True when your phone is asking (keep to what's fine from there)
    ctx.confirm(question, fn)   return this instead of doing something that can't be taken back: it asks, and fn runs on a "yes"
                            (fn returns what to say). In a routine or from a menu button fn runs straight away.
    ctx.auto                True in a routine or from a menu button: nobody is there to answer
    ctx.bot                 the Bot widget (only use it inside ctx.on_ui)
    ctx.data_dir            folder for files your skill keeps (skills/data)

For web requests use skills.get_json(url): it verifies HTTPS with Windows' own certificate store.

Files starting with "_" are ignored. Drop a new file in here and choose Reload in the Skills window.
"""
import importlib.util
import json
import re
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from paths import USER_SKILLS_DIR

BUILTIN_SKILLS_DIR = Path(__file__).resolve().parent     # the skills that ship with the bot
SKILLS_DIR = USER_SKILLS_DIR                              # your own skills (same folder when run from source)
DATA_DIR = USER_SKILLS_DIR / "data"
CONFIRM_SECS = 60
YES = re.compile(r"^(?:yes|yep|yeah|yup|sure|ok|okay|do it|go ahead|confirm|yes please|yes do it|yes i'?m sure|i'?m sure)$", re.I)
NO = re.compile(r"^(?:no|nope|nah|no thanks|no thank you|cancel|never ?mind|stop|don'?t|don'?t do it|forget it)$", re.I)


class Skill:
    def __init__(self, key, module):
        self.key = key
        self.module = module
        self.name = getattr(module, "NAME", key.title())
        self.description = getattr(module, "DESCRIPTION", "")
        self.examples = list(getattr(module, "EXAMPLES", []))
        self.pattern = getattr(module, "PATTERN", None)
        self.priority = int(getattr(module, "PRIORITY", 50))
        self.wanted = getattr(module, "wanted", None)
        self.first = bool(getattr(module, "FIRST", False))


class SkillContext:
    def __init__(self, manager, skill, phone=False, auto=False, who=""):
        self._m, self._skill, self.phone, self.auto, self._who = manager, skill, phone, auto, who
        self.bot = manager.bot
        self.data_dir = DATA_DIR

    @property
    def bot_name(self):
        return self.bot.cfg.get("name", "Bolt")

    @property
    def settings(self):
        return self.bot.cfg.setdefault("skills", {}).setdefault(self._skill.key, {})

    def save(self):
        self._m.ui.emit(lambda: self._m.save_config(self.bot.cfg))

    def on_ui(self, fn):
        self._m.ui.emit(fn)

    def confirm(self, question, fn):
        if self.auto:
            return fn()
        self._m.asked[self._who] = (time.time() + CONFIRM_SECS, self._skill, fn)
        return f"{question} (yes or no)"

    def call_ui(self, fn, timeout=5):
        """Run fn on the UI thread and wait for what it returns."""
        if threading.current_thread() is threading.main_thread():
            return fn()
        done, out = threading.Event(), {}

        def go():
            try:
                out["r"] = fn()
            except Exception as e:
                out["e"] = e
            done.set()
        self._m.ui.emit(go)
        if not done.wait(timeout):
            raise TimeoutError("the window is busy")
        if "e" in out:
            raise out["e"]
        return out["r"]

    def ask_ai(self, prompt, system=None, temperature=None):
        """Blocking one-shot question to the configured AI (Ollama / OpenAI / Anthropic)."""
        system = system or f"You are {self.bot_name}, a tiny robot. Answer in 1-2 short sentences."
        return self.bot.ai_text([{"role": "system", "content": system}, {"role": "user", "content": prompt}], temperature)


class SkillManager(QObject):
    reply = Signal(object, str, bool)    # reply text (None = no skill took it), original text, voice?
    ui = Signal(object)                  # run a callable on the UI thread

    def __init__(self, bot, save_config):
        super().__init__()
        self.bot = bot
        self.save_config = save_config
        self.skills = []
        self.errors = {}
        self.asked = {}          # who was asked "are you sure?": {"" for you here, or a phone: (until, skill, what to do)}
        self.ui.connect(lambda fn: fn())
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.load()

    def load(self):
        self.skills, self.errors = [], {}
        found = {}
        for folder in (BUILTIN_SKILLS_DIR, SKILLS_DIR):     # your own skill wins over a built-in one with the same name
            for p in sorted(folder.glob("*.py")):
                if not p.name.startswith("_"):
                    found[p.stem] = p
        for path in sorted(found.values(), key=lambda p: p.stem):
            key = path.stem
            modname = f"bolt_skill_{key}"
            try:
                spec = importlib.util.spec_from_file_location(modname, path)
                mod = importlib.util.module_from_spec(spec)
                sys.modules[modname] = mod
                spec.loader.exec_module(mod)
                if not callable(getattr(mod, "run", None)) or getattr(mod, "PATTERN", None) is None:
                    raise ValueError("needs PATTERN and run(text, match, ctx)")
                self.skills.append(Skill(key, mod))
            except Exception as e:
                self.errors[key] = f"{type(e).__name__}: {e}"
                print(f"skill {key} failed to load:", e)
        self.skills.sort(key=lambda s: (s.priority, s.key))
        return len(self.skills)

    def enabled(self, skill):
        return skill.key not in (self.bot.cfg.get("skills_disabled") or [])

    def candidates(self, text):
        out = []
        for sk in self.skills:
            if not self.enabled(sk):
                continue
            try:
                m = sk.pattern.search(text)
                if m and sk.wanted and not sk.wanted(text, m, SkillContext(self, sk)):
                    m = None
            except Exception:
                m = None
            if m:
                out.append((sk, m))
        return out

    def answer(self, text, who=""):
        """The question waiting for a yes or no, if this answers it: (its skill, what to do about it) or None.
        Anything else said instead counts as moving on."""
        q = self.asked.pop(who, None)
        if not q or time.time() > q[0] or not self.enabled(q[1]):
            return None
        t = re.sub(r"[^\w' ]+", "", text.replace("’", "'")).strip()
        t = re.sub(rf"\s+{re.escape(self.bot.cfg.get('name', 'Bolt'))}$", "", t, flags=re.I)
        if YES.match(t):
            return q[1], q[2]
        return (q[1], lambda: "Okay, I won't.") if NO.match(t) else None

    def try_handle(self, text, voice=False, first=False):
        """True if some skill pattern matched; the answer (or None) arrives later via `reply`."""
        a = self.answer(text) if first else None
        if a:
            def do():
                try:
                    r = a[1]()
                except Exception as e:
                    traceback.print_exc()
                    r = f"My {a[0].name} skill hiccuped: {e}"
                self.reply.emit(str(r or "Done."), text, voice)
            threading.Thread(target=do, daemon=True).start()
            return True
        cands = [c for c in self.candidates(text) if c[0].first or not first]
        if not cands:
            return False

        def work():
            for sk, m in cands:
                try:
                    r = sk.module.run(text, m, SkillContext(self, sk))
                except Exception as e:
                    traceback.print_exc()
                    r = f"My {sk.name} skill hiccuped: {e}"
                if r:
                    return self.reply.emit(str(r), text, voice)
            self.reply.emit(None, text, voice)
        threading.Thread(target=work, daemon=True).start()
        return True

    def summary(self):
        return ", ".join(s.name for s in self.skills if self.enabled(s))


def ssl_context():
    """HTTPS checked against Windows' certificate store (OpenSSL alone can pick an expired cross-signed chain)."""
    import ssl
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


def get_json(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "taskbar-bot"})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as r:
        return json.loads(r.read())


def clean(text):
    """Strip 'hey bolt', 'please', 'can you' etc. from the front of a request."""
    return re.sub(r"^(?:(?:hey|ok|okay|hi)\s+\w+[,\s]+)?(?:please\s+|can you\s+|could you\s+|would you\s+|will you\s+)*",
                  "", text.strip(), flags=re.I).strip()
