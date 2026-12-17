"""What makes a skill a plugin: things a skill file can have besides PATTERN and run(), so nobody has to change Bolt's own files.
All of it is optional and described in PLUGINS.md. This is the machinery; skills/__init__.py loads the files.

Everything a plugin adds is taken away again when it's turned off or skills are reloaded, and a plugin that fails is left out
without taking Bolt down with it.
"""
import hashlib
import os
import queue
import shutil
import threading
import time
import traceback
import zipfile
from pathlib import Path

API = 1
KINDS = ("text", "password", "secret", "check", "number", "choice", "multiline", "note")
OWN_SECRETS = {"link_key", "ha_token", "email_password", "openai_key", "anthropic_key"}
MAX_ZIP = 50 << 20


def newer(need, have):
    def parts(v):
        return [int(x) if x.isdigit() else 0 for x in str(v).split(".")]
    return parts(need) > parts(have)


def settings_of(mod, own_keys=()):
    """A plugin's SETTINGS, checked. Raises ValueError with what's wrong."""
    out = []
    had = getattr(mod, "SETTINGS", None)
    if not isinstance(had, list):                      # (a skill may use that name for something else)
        return out
    for s in had:
        if not isinstance(s, dict):
            raise ValueError("SETTINGS should be a list of dicts")
        s = dict(s)
        s.setdefault("type", "text")
        if s["type"] not in KINDS:
            raise ValueError(f"SETTINGS: there's no type {s['type']!r}")
        if s["type"] in ("secret", "password"):
            s["type"] = "secret"
            name = str(s.get("secret") or s.get("key") or "")
            if not name or name in OWN_SECRETS or name.startswith("calendar_"):
                raise ValueError(f"SETTINGS: {name or 'a secret'} isn't a name a plugin can use")
            s["secret"] = s["key"] = name
        elif s["type"] != "note":
            if not s.get("key"):
                raise ValueError("SETTINGS: every one needs a key")
            if s.get("config") in own_keys:
                raise ValueError(f"SETTINGS: {s['config']} is one of Bolt's own settings")
        s.setdefault("label", s.get("key", ""))
        out.append(s)
    return out


def value(ctx, s):
    """What a setting is now. Secrets: only whether there is one."""
    if s["type"] == "note":
        return None
    if s["type"] == "secret":
        from secrets_store import get_secret
        return bool(get_secret(s["secret"]))
    v = ctx.bot.cfg.get(s["config"]) if s.get("config") else ctx.settings.get(s["key"])
    return s.get("default") if v is None else v


def store(ctx, s, v):
    if s["type"] == "secret":
        if v:
            from secrets_store import set_secret
            set_secret(s["secret"], v)
    elif s.get("config"):
        ctx.bot.cfg[s["config"]] = v
    elif s["type"] != "note":
        ctx.settings[s["key"]] = v


# ------------------------------------------------------------ replacing what Bolt does
class Wraps:
    """ctx.wrap: run a plugin's function around one of Bolt's, without changing Bolt."""
    def __init__(self):
        self.on = {}                 # (id of target, name) -> {"target", "name", "real", "had", "fns": [(key, fn, [errors])]}

    def add(self, key, target, name, fn, broke):
        real = getattr(target, name)
        if not callable(real):
            raise ValueError(f"{name} isn't something that can be wrapped")
        k = (id(target), name)
        if k not in self.on:
            e = self.on[k] = {"target": target, "name": name, "real": real, "had": vars(target).get(name), "fns": []}

            def outer(*a, **kw):
                return self._call(e, list(e["fns"]), a, kw, broke)
            setattr(target, name, outer)
        self.on[k]["fns"].append((key, fn, []))

    def _call(self, e, fns, a, kw, broke):
        if not fns:
            return e["real"](*a, **kw)
        key, fn, errors = fns[-1]
        done = []

        def original(*a2, **kw2):
            r = self._call(e, fns[:-1], a2, kw2, broke)
            done.append(r)
            return r
        if len(errors) >= 3:
            return self._call(e, fns[:-1], a, kw, broke)
        try:
            return fn(original, *a, **kw)
        except Exception as x:
            errors.append(x)
            traceback.print_exc()
            broke(key, f"its change to {e['name']} failed: {type(x).__name__}: {x}")
            return done[-1] if done else self._call(e, fns[:-1], a, kw, broke)

    def remove(self, key):
        for k, e in list(self.on.items()):
            e["fns"] = [f for f in e["fns"] if f[0] != key]
            if not e["fns"]:
                if e["had"] is None:
                    try:
                        delattr(e["target"], e["name"])
                    except AttributeError:
                        pass
                else:
                    setattr(e["target"], e["name"], e["had"])
                del self.on[k]


# ------------------------------------------------------------ starting, stopping and telling plugins
class Plugins:
    HOOKS = ("on_action", "on_message", "on_say")

    def __init__(self, manager, context, marker):
        self.m, self.context, self.marker = manager, context, Path(marker)
        self.wraps, self.stops, self.running, self.trouble = Wraps(), {}, {}, {}
        self.undo = {}                                 # plugin -> what to run when it stops (take out its theme, effects...)
        self.started = self.saying = False
        self._q = queue.Queue(maxsize=500)
        self._load_lock = threading.Lock()
        threading.Thread(target=self._deliver, daemon=True).start()

    # ---- a plugin that takes Bolt down while loading is left out the next time
    def held(self):
        """The plugin that was loading when Bolt stopped last time, if any. Forgets it."""
        try:
            key = self.marker.read_text(encoding="utf-8").strip()
            self.marker.unlink()
            return key
        except OSError:
            return None

    def loading(self, key):
        try:
            self.marker.write_text(key, encoding="utf-8")
        except OSError:
            pass

    def loaded(self):
        try:
            self.marker.unlink()
        except OSError:
            pass

    # ---- life
    def broke(self, key, what):
        self.trouble[key] = what
        print(f"plugin {key}: {what}")

    def start_all(self):
        """After Bolt is up (and after every reload), one at a time on a background thread."""
        self.started = True
        todo = [s for s in self.m.skills if self.m.enabled(s)]
        threading.Thread(target=lambda: [self.start(s) for s in todo], daemon=True).start()

    def start(self, sk):
        with self._load_lock:
            if self.running.get(sk.key) is sk or sk not in self.m.skills or not self.m.enabled(sk):
                return
            self.running[sk.key] = sk
            self.stops[sk.key] = threading.Event()
            fn = getattr(sk.module, "on_load", None)
            if not callable(fn):
                return

            def go():
                try:
                    fn(self.context(sk))
                except Exception as e:
                    traceback.print_exc()
                    self.broke(sk.key, f"on_load failed: {type(e).__name__}: {e}")
            t = threading.Thread(target=go, daemon=True, name=f"plugin-{sk.key}")
            if sk.mine:
                self.loading(sk.key)
            t.start()
            t.join(10)                                  # a slow one doesn't hold up the rest
            self.loaded()

    def stop(self, key):
        sk = self.running.pop(key, None)
        ev = self.stops.pop(key, None)
        if ev:
            ev.set()
        self.wraps.remove(key)
        fn = getattr(sk.module, "on_unload", None) if sk else None
        if callable(fn):
            try:
                fn(self.context(sk))
            except Exception as e:
                print(f"plugin {key}: on_unload failed:", e)
        for undo in reversed(self.undo.pop(key, [])):
            try:
                undo()
            except Exception as e:
                print(f"plugin {key}: couldn't tidy up:", e)

    def on_stop(self, key, fn):
        self.undo.setdefault(key, []).append(fn)

    def stop_all(self):
        for key in list(self.running):
            self.stop(key)
        self.trouble.clear()

    def every(self, key, secs, fn, once=False):
        """Run fn on a background thread every so often, until the plugin is turned off or reloaded."""
        ev = self.stops.get(key)
        if ev is None:
            return
        secs = max(0.0 if once else 1.0, float(secs))

        def loop():
            while not ev.wait(secs):
                try:
                    fn()
                except Exception as e:
                    traceback.print_exc()
                    self.broke(key, f"its timer failed: {type(e).__name__}: {e}")
                if once:
                    return
        threading.Thread(target=loop, daemon=True, name=f"plugin-{key}-timer").start()

    # ---- what happened
    def tell(self, hook, *args):
        """Pass something on to every plugin that wants it, in order, on a background thread."""
        if not self.started or not any(callable(getattr(s.module, hook, None)) for s in self.running.values()):
            return
        try:
            self._q.put_nowait((hook, args))
        except queue.Full:
            pass

    def action(self, **ev):
        ev.setdefault("at", time.time())
        import safety                                   # what he's done: Menu → Settings → Safety
        safety.log_action(ev.get("kind") or ev.get("skill") or "action", ev.get("text") or ev.get("name") or ev.get("what") or "",
                          ev.get("source", ""), reply=str(ev.get("reply", ""))[:200])
        self.tell("on_action", ev)

    def _deliver(self):
        while True:
            hook, args = self._q.get()
            for sk in list(self.running.values()):
                fn = getattr(sk.module, hook, None)
                if callable(fn) and self.m.enabled(sk):
                    try:
                        a = [dict(x) if isinstance(x, dict) else x for x in args]
                        fn(*a, self.context(sk))
                    except Exception as e:
                        traceback.print_exc()
                        self.broke(sk.key, f"{hook} failed: {type(e).__name__}: {e}")

    def cancel(self):
        for sk in list(self.running.values()):
            fn = getattr(sk.module, "on_cancel", None)
            if callable(fn):
                try:
                    fn()
                except Exception as e:
                    self.broke(sk.key, f"on_cancel failed: {type(e).__name__}: {e}")

    # ---- what they add
    def command(self, name):
        for sk in list(self.running.values()):
            had = getattr(sk.module, "COMMANDS", None)     # (a skill may use that name for something else)
            fn = had.get(name) if isinstance(had, dict) else None
            if callable(fn):
                return sk, fn
        return None

    def menu_items(self):
        out = []
        for sk in list(self.running.values()):
            had = getattr(sk.module, "MENU", None)
            for item in had if isinstance(had, list) else []:
                try:
                    label, fn = item
                    out.append((str(label)[:60], sk, fn))
                except Exception as e:
                    self.broke(sk.key, f"MENU: {e}")
        return out

    def pages(self):
        """Plugins with a page of their own in the menu: [(skill, title, icon)]"""
        return [(s, str(getattr(s.module, "PAGE", "") or s.name)[:24], str(getattr(s.module, "ICON", "🧩"))[:2])
                for s in self.running.values() if callable(getattr(s.module, "make_page", None))]


# ------------------------------------------------------------ adding one
def _safe(name):
    return name.replace("-", "_").isidentifier() and not name.startswith("_") and name.lower() not in ("data", "lib", "skills")


def inspect(path):
    """(name, None) for a plugin that can be added, or (None, why not)."""
    p = Path(path)
    if p.suffix.lower() == ".py":
        return (p.stem, None) if _safe(p.stem) else (None, "Give the file a simple name, like my_plugin.py.")
    if p.suffix.lower() != ".zip":
        return None, "Pick a .py file, or a .zip with a plugin's folder in it."
    try:
        with zipfile.ZipFile(p) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            if sum(i.file_size for i in infos) > MAX_ZIP or len(infos) > 2000:
                return None, "That's too big for a plugin."
            parts = [i.filename.replace("\\", "/").split("/") for i in infos]
            if any(".." in x or x[0] == "" or ":" in x[0] for x in parts):
                return None, "That zip isn't safe to open."
            tops = {x[0] for x in parts}
            if len(tops) == 1 and any(len(x) == 2 and x[1] == "__init__.py" for x in parts):
                name = tops.pop()
                return (name, None) if _safe(name) else (None, "The folder in it needs a simple name, like my_plugin.")
            if len(parts) == 1 and len(parts[0]) == 1 and parts[0][0].endswith(".py"):
                name = parts[0][0][:-3]
                return (name, None) if _safe(name) else (None, "The file in it needs a simple name, like my_plugin.py.")
    except (OSError, zipfile.BadZipFile):
        return None, "I couldn't open that zip."
    return None, "That zip should have one folder with an __init__.py in it, or one .py file."


def install(path, folder):
    """Copy a plugin into the skills folder. Keeps the one it replaces next to it, as _name.bak. Returns its name; raises ValueError."""
    name, bad = inspect(path)
    if bad:
        raise ValueError(bad)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f"_new_{hashlib.sha256(os.urandom(8)).hexdigest()[:8]}"
    tmp.mkdir()
    try:
        if str(path).lower().endswith(".zip"):
            with zipfile.ZipFile(path) as z:
                z.extractall(tmp)
            made = next(tmp.iterdir())
        else:
            made = Path(shutil.copy(path, tmp))
        dest = folder / made.name
        for old in (folder / f"{name}.py", folder / name):
            if old.exists():
                bak = folder / f"_{old.name}.bak"
                if bak.is_dir():
                    shutil.rmtree(bak)
                elif bak.exists():
                    bak.unlink()
                old.rename(bak)
        made.rename(dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return name
