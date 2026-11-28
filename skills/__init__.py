"""Bolt's skills: small add-on abilities, one Python file each in this folder.

A skill file defines:

    NAME = "Weather"                       # shown in the Skills window
    DESCRIPTION = "Current weather and forecast"
    EXAMPLES = ["what's the weather", "will it rain tomorrow in Boston"]
    PATTERN = re.compile(r"...", re.I)     # when this matches what you say/type, the skill runs
    PRIORITY = 50                          # optional: lower runs first when several match

    def run(text, match, ctx):             # runs on a background thread
        return "the reply"                 # or None to pass ("not for me"), letting chat/AI answer

`ctx` (SkillContext) gives you:
    ctx.settings            dict saved in config.json under skills.<file name>; call ctx.save() after changing it
    ctx.bot_name            Bolt's name
    ctx.ask_ai(prompt)      one-shot AI answer (blocking, returns text)
    ctx.on_ui(fn)           run fn on the UI thread (needed to touch Bolt himself)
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
import traceback
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from paths import USER_SKILLS_DIR

BUILTIN_SKILLS_DIR = Path(__file__).resolve().parent     # the skills that ship with the bot
SKILLS_DIR = USER_SKILLS_DIR                              # your own skills (same folder when run from source)
DATA_DIR = USER_SKILLS_DIR / "data"


class Skill:
    def __init__(self, key, module):
        self.key = key
        self.module = module
        self.name = getattr(module, "NAME", key.title())
        self.description = getattr(module, "DESCRIPTION", "")
        self.examples = list(getattr(module, "EXAMPLES", []))
        self.pattern = getattr(module, "PATTERN", None)
        self.priority = int(getattr(module, "PRIORITY", 50))


class SkillContext:
    def __init__(self, manager, skill):
        self._m, self._skill = manager, skill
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

    def ask_ai(self, prompt, timeout=60):
        """Blocking one-shot question to the configured AI (Ollama / OpenAI / Anthropic)."""
        cfg = self.bot.cfg
        system = f"You are {self.bot_name}, a tiny robot. Answer in 1-2 short sentences."
        if cfg.get("provider", "ollama") == "ollama":
            body = {"model": cfg.get("ollama_model"), "stream": False,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
            req = urllib.request.Request(cfg["ollama_url"].rstrip("/") + "/api/chat", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())["message"]["content"].strip()
        raise RuntimeError("ask_ai currently supports Ollama only")


class SkillManager(QObject):
    reply = Signal(object, str, bool)    # reply text (None = no skill took it), original text, voice?
    ui = Signal(object)                  # run a callable on the UI thread

    def __init__(self, bot, save_config):
        super().__init__()
        self.bot = bot
        self.save_config = save_config
        self.skills = []
        self.errors = {}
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
            except Exception:
                m = None
            if m:
                out.append((sk, m))
        return out

    def try_handle(self, text, voice=False):
        """True if some skill pattern matched; the answer (or None) arrives later via `reply`."""
        cands = self.candidates(text)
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
