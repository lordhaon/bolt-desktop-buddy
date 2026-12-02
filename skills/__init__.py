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
    ctx.fire(name, text="") something happened (like "dm"): starts your routines that wait for "<this file's name>:<name>"

A skill can be a plugin too: settings, its own menu page, timers, commands, and changing what Bolt does. See PLUGINS.md.
A bigger one can be a folder with an __init__.py instead of one file.

For web requests use skills.get_json(url): it verifies HTTPS with Windows' own certificate store.

Files starting with "_" are ignored. Drop a new file in here and choose Reload in the Skills window.
"""
import importlib.util
import json
import os
import re
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Signal

import plugins
from paths import USER_SKILLS_DIR
from version import VERSION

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
        self.settings, self.mine = [], False          # its SETTINGS; whether it's one of yours (not built in)


class SkillContext:
    def __init__(self, manager, skill, phone=False, auto=False, who="", text=""):
        self._m, self._skill, self.phone, self.auto, self._who = manager, skill, phone, auto, who
        self.text = text         # what was asked
        self.who = who           # which phone asked ("" = you, here)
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
        self._m.asked[self._who] = (time.time() + CONFIRM_SECS, self._skill, fn, self.text)
        return f"{question} (yes or no)"

    def say(self, text, secs=8):
        """Have Bolt say something whenever you like (and keep it in the chat)."""
        def go():
            self._m.plugins.saying = True              # so a plugin's on_say doesn't hear itself
            try:
                self.bot.say_logged(text, secs)
            finally:
                self._m.plugins.saying = False
        self._m.ui.emit(go)

    def every(self, secs, fn):
        """Run fn on a background thread every `secs` seconds, until the plugin is turned off or reloaded."""
        self._m.plugins.every(self._skill.key, secs, fn)

    def fire(self, name, text=""):
        """Something happened that a routine can start on: "<plugin>:<name>" (Menu → Routines → + Trigger → When a plugin says so).
        Name: letters, numbers and _. text: a short note for the chat (never run as a step). Safe to call from any thread."""
        name = str(name)
        if not re.fullmatch(r"[A-Za-z0-9_]{1,40}", name):
            raise ValueError("ctx.fire: the name can only have letters, numbers and _")
        ev = f"{self._skill.key}:{name}"
        why = ev + (f": {' '.join(str(text).split())[:100]}" if text else "")
        self._m.plugins.action(kind="event", name=ev, text=str(text)[:200], source="plugin")
        fn = getattr(self.bot, "routine_event", None)
        if callable(fn):
            self.on_ui(lambda: fn("event", name=ev, why=why))

    def effect(self, name, secs=None):
        """Play a pixel effect over him: confetti, poof, zap, hearts, sleep, alert, sparkle, dizzy or halo (fx.py), or one of
        this plugin's own (ctx.add_effects). Loops go on for secs. Safe from any thread. Off if he's hidden or effects are off."""
        import fx
        mine = f"{self._skill.key}.{name}"
        if fx.known(mine):
            name = mine
        elif name not in fx.names():
            raise ValueError(f"ctx.effect: no effect called {name!r} (there's {', '.join(fx.names())})")
        self.on_ui(lambda: self.bot.effect(name, secs))

    def add_effects(self, folder):
        """This plugin's own effects: a folder with effects.json and a PNG sprite sheet for each (the same layout as Bolt's
        effects/ folder; buddies/emberwing bakes its from pixelfx). Then ctx.effect("name") plays one. Gone when it stops."""
        import fx
        key = self._skill.key
        names = fx.register(key, folder)
        self._m.plugins.on_stop(key, lambda: fx.unregister(key))
        return names

    def add_theme(self, name, spec):
        """A theme for the panels, menus, cards and portals (see PLUGINS.md). It shows up in Customize, and "Match buddy" picks it
        for the buddies in spec["buddies"]. Gone when the plugin stops."""
        import apps, themes

        def go():
            themes.add(name, spec)
            if spec.get("menu"):
                apps.THEMES[name] = apps._menu_theme(**spec["menu"])
            if callable(getattr(self.bot, "apply_theme", None)):
                self.bot.apply_theme()

        def undo():
            def gone():
                themes.remove(name)
                apps.THEMES.pop(name, None)
                if callable(getattr(self.bot, "apply_theme", None)):
                    self.bot.apply_theme()
            self.call_ui(gone)
        self.call_ui(go)
        self._m.plugins.on_stop(self._skill.key, undo)

    def after(self, secs, fn):
        self._m.plugins.every(self._skill.key, secs, fn, once=True)

    def wrap(self, name, fn, target=None):
        """Run fn(original, *args) whenever Bolt would call his own `name` (call original(*args) to do the usual thing)."""
        target = self.bot if target is None else target
        self.call_ui(lambda: self._m.plugins.wraps.add(self._skill.key, target, name, fn, self._m.plugins.broke))

    def secret(self, name):
        """One of your SETTINGS secrets, from Windows Credential Manager ("" if there is none)."""
        if not any(s.get("secret") == name for s in self._skill.settings):
            raise ValueError(f"{name} isn't one of this plugin's secrets")
        from secrets_store import get_secret
        return get_secret(name)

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
        self.plugins = plugins.Plugins(self, lambda sk: SkillContext(self, sk, auto=True), DATA_DIR / "loading.txt")
        self.safe = "--safe" in sys.argv                    # Bolt without your own skills, in case one gets in the way
        self.load(held=self.plugins.held())

    def load(self, held=None):
        again = self.plugins.started
        self.plugins.stop_all()
        self.asked.clear()
        self.skills, self.errors = [], {}
        found = {}
        lib = str(SKILLS_DIR / "lib")                       # pure Python packages your plugins need
        if os.path.isdir(lib) and lib not in sys.path and not self.safe:
            sys.path.append(lib)
        for folder in (BUILTIN_SKILLS_DIR, SKILLS_DIR):     # your own skill wins over a built-in one with the same name
            if self.safe and folder != BUILTIN_SKILLS_DIR:
                continue
            for p in sorted(folder.glob("*.py")) + sorted(folder.glob("*/__init__.py")):
                key = p.parent.name if p.name == "__init__.py" and p.parent != folder else p.stem
                if not key.startswith("_") and key not in ("data", "lib"):
                    found[key] = p
        for key, path in sorted(found.items()):
            modname = f"bolt_skill_{key}"
            mine = SKILLS_DIR != BUILTIN_SKILLS_DIR and SKILLS_DIR in path.parents
            if key == held and mine:
                self.errors[key] = "Bolt stopped while this was loading, so it was left out. Press Reload skills to try it again."
                continue
            try:
                if mine:
                    self.plugins.loading(key)
                for old in [m for m in sys.modules if m.startswith(modname + ".")]:
                    del sys.modules[old]
                spec = importlib.util.spec_from_file_location(modname, path, submodule_search_locations=[str(path.parent)] if path.name == "__init__.py" else None)
                mod = importlib.util.module_from_spec(spec)
                sys.modules[modname] = mod
                spec.loader.exec_module(mod)
                need = getattr(mod, "NEEDS", None)
                if need and plugins.newer(need, VERSION):
                    raise ValueError(f"needs Bolt {need} or newer (this is {VERSION})")
                if getattr(mod, "PATTERN", None) is None and any(hasattr(mod, h) for h in plugins.Plugins.HOOKS + ("on_load", "make_page", "MENU", "COMMANDS")):
                    mod.PATTERN, mod.run = re.compile(r"(?!)"), (lambda text, match, ctx: None)     # a plugin with nothing to say
                if not callable(getattr(mod, "run", None)) or getattr(mod, "PATTERN", None) is None:
                    raise ValueError("needs PATTERN and run(text, match, ctx)")
                sk = Skill(key, mod)
                sk.mine, sk.settings = mine, plugins.settings_of(mod, self.own_keys())
                self.skills.append(sk)
            except (Exception, SystemExit) as e:
                self.errors[key] = f"{type(e).__name__}: {e}"
                print(f"skill {key} failed to load:", e)
        self.plugins.loaded()
        self.skills.sort(key=lambda s: (s.priority, s.key))
        if again:
            self.plugins.start_all()
        return len(self.skills)

    def own_keys(self):
        """Bolt's own settings, which a plugin's can't be."""
        return getattr(self.bot, "own_settings", ())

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
            return q[1], q[2], q[3]
        return (q[1], lambda: "Okay, I won't.", "") if NO.match(t) else None

    def did(self, sk, text, reply, source):
        """Tell the plugins what a skill just did (not the questions it asks, or a "no")."""
        r = str(reply or "")
        if text and r and not r.endswith("(yes or no)"):
            self.plugins.action(skill=sk.key, text=text, reply=r, source=source)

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
                self.did(a[0], a[2], r, "voice" if voice else "chat")
                self.reply.emit(str(r or "Done."), text, voice)
            threading.Thread(target=do, daemon=True).start()
            return True
        cands = [c for c in self.candidates(text) if c[0].first or not first]
        if not cands:
            return False

        def work():
            for sk, m in cands:
                try:
                    r = sk.module.run(text, m, SkillContext(self, sk, text=text))
                except Exception as e:
                    traceback.print_exc()
                    r = f"My {sk.name} skill hiccuped: {e}"
                if r:
                    self.did(sk, text, r, "voice" if voice else "chat")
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
