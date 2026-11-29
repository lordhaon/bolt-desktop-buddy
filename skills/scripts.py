"""Run a script by name. Only scripts you added yourself in Menu → Scripts (.bat, .cmd or .ps1) can run; nothing said in chat,
and nothing the AI says, can add or change one. Saved in skills/data/scripts.json."""
import hashlib
import json
import os
import re
import subprocess
import threading

from skills import clean

NAME = "Scripts"
DESCRIPTION = "Runs your own scripts by name. You choose them in Menu, Scripts."
EXAMPLES = ["run backup", "run the clean up script", "what scripts do you have"]
PATTERN = re.compile(r"\w")
PRIORITY = 14
FIRST = True                     # wanted() only takes the exact name of a script you added

RUN = re.compile(r"^(?:please\s+|can you\s+)?(?:run|start|do|launch)\s+(?:my\s+|the\s+)?(.+?)(?:\s+script)?$", re.I)
LIST = re.compile(r"^(?:what scripts (?:do you|can you|are there).*|(?:list|show)(?: me)? (?:my |the )?scripts|my scripts)$", re.I)
KINDS = (".bat", ".cmd", ".ps1")


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[\"“”'‘’.!?,:]+", "", s.lower())).strip()


def load(ctx):
    try:
        d = json.loads((ctx.data_dir / "scripts.json").read_text(encoding="utf-8"))
        return {k: v for k, v in d.items() if isinstance(v, dict) and isinstance(v.get("path"), str)}
    except Exception:
        return {}


def _save(ctx, data):
    p = ctx.data_dir / "scripts.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def problem(path):
    """Why a file can't be used, or None."""
    if os.path.splitext(path)[1].lower() not in KINDS:
        return "It has to be a .bat, .cmd or .ps1 file."
    if not os.path.isfile(path):
        return "That file isn't there any more."
    if re.search(r'["%^&|<>!]', path):
        return "That file's name or folder has a character (like & or %) that Windows scripts trip over. Rename it first."
    return None


def _t(text):
    return clean(text).strip().rstrip(".!?").strip()


def _called(text, ctx, data):
    t, same = _t(text), {k.replace(" ", ""): k for k in data}      # "back up" is backup
    m = RUN.match(t)
    for s in ((m.group(1),) if m else ()) + ((re.sub(r"\s+script$", "", t, flags=re.I),) if re.search(r"\sscript$", t, re.I) else ()):
        k = same.get(norm(s).replace(" ", ""))
        if k:
            return k
    return None


def add(ctx, name, path):
    """From the menu page only. What went wrong, or None."""
    path, n, data = os.path.normpath(path), re.sub(r"\s+script$", "", norm(name)), load(ctx)
    bad = problem(path)
    if bad:
        return bad
    if not n or len(n) > 40:
        return "Give it a short name."
    if n.replace(" ", "") in {k.replace(" ", "") for k in data}:
        return f"You already have {n}."
    for key in ("routines", "my_stuff"):
        sk = next((s for s in ctx.bot.skill_mgr.skills if s.key == key), None)
        if sk and n in sk.module.load(ctx):
            return f"{n} is already a {'routine' if key == 'routines' else 'shortcut'}. Pick another name."
    data[n] = {"path": path, "sha": digest(path), "ask": True}
    _save(ctx, data)
    return None


def changed(s):
    try:
        return digest(s["path"]) != s.get("sha")
    except OSError:
        return True


def wanted(text, match, ctx):
    return bool(LIST.match(_t(text))) or (len(text) < 80 and _called(text, ctx, load(ctx)) is not None)


def run(text, match, ctx):
    data = load(ctx)
    if LIST.match(_t(text)):
        return "📜 Your scripts: " + ", ".join(data) + "." if data else "📜 No scripts yet. Add one in Menu, Scripts."
    k = _called(text, ctx, data)
    if not k:
        return None
    s = data[k]
    bad = problem(s["path"])
    if bad:
        return f"📜 I can't run {k}. {bad}"
    if ctx.auto:
        return run_auto(k, ctx)
    if changed(s):
        return ctx.confirm(f"📜 {k} has changed since you last said it was okay. Run it anyway?", lambda: start(k, ctx, okay=True))
    if s.get("ask", True):
        return ctx.confirm(f"📜 Run {k}?", lambda: start(k, ctx))
    return start(k, ctx)


def run_auto(k, ctx):
    """From a routine: nobody's there to ask, so only a script that's as it was when you added it."""
    s = load(ctx).get(k)
    if s and not problem(s["path"]) and changed(s):
        return f"📜 {k} has changed since you added it, so I left it. Run it yourself once to say it's okay."
    return start(k, ctx)


def start(k, ctx, okay=False):
    """Run a script in its own window, and say when it's done."""
    data = load(ctx)
    s = data.get(k)
    if not s:
        return f"📜 {k} isn't there any more."
    path = s["path"]
    bad = problem(path)
    if bad:
        return f"📜 I can't run {k}. {bad}"
    sha = digest(path)
    if sha != s.get("sha"):
        if not okay:
            return f"📜 {k} just changed, so I left it."
        s["sha"] = sha
        _save(ctx, data)
    if path.lower().endswith(".ps1"):
        cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "RemoteSigned", "-File", path]
    else:
        cmd = f'cmd.exe /d /s /c ""{path}""'
    try:
        p = subprocess.Popen(cmd, cwd=os.path.dirname(path) or None, creationflags=subprocess.CREATE_NEW_CONSOLE)
    except OSError:
        return f"📜 I couldn't start {k}."

    def wait():
        code = p.wait()
        msg = f"📜 {k} is done." if code == 0 else f"📜 {k} finished with a problem (code {code})."
        ctx.on_ui(lambda: ctx.bot.say(msg, 6))
    threading.Thread(target=wait, daemon=True).start()
    return f"📜 Running {k}."
