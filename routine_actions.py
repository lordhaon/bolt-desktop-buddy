"""More things a routine step can do, besides a sentence (steps.py): run a program or script, Home Assistant, open a website or
file, a webhook, say or show something, run another routine, wait, or an action a plugin adds (ROUTINE_ACTIONS, PLUGINS.md).

These steps are dicts in skills/data/routines.json, like {"do": "program", "path": "C:\\Tools\\backup.ps1", ...}.
Only the Routines page in the menu makes them (Menu → Routines → + Action…): nothing said in chat, nothing from a phone and
nothing the AI says can add one, so a program's path is always one you picked.

Steps that change things (a program, a Home Assistant service, scene or script, a POST webhook, a plugin action marked
"changes") are "gated":
  * the first time (and again whenever a program's file changes) you're asked before it runs: "yes" in chat, or a box from ▶ Run;
  * from your phone or when the routine starts by itself (a trigger), they're left out unless you've ticked
    "Allow when it starts by itself or from my phone" for that routine (and said yes once).
Reading a Home Assistant state, a GET webhook, opening a website, saying something, waiting and running another routine aren't gated
(the other routine's own steps still are).
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import time
import urllib.error
import urllib.request

PROGRAMS = (".ps1", ".bat", ".cmd", ".exe", ".py", ".pyw")
RUNNABLE = PROGRAMS + (".vbs", ".vbe", ".js", ".jse", ".wsf", ".msi", ".com", ".scr", ".lnk", ".url", ".hta", ".cpl", ".reg", ".jar")
BAD_FOR_CMD = re.compile(r'["%^&|<>!]')
SERVICE = re.compile(r"^[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*$")
ENTITY = re.compile(r"^[a-z_][a-z0-9_]*\.[a-z0-9_]+$")
PLUGIN_NAME = re.compile(r"^[A-Za-z0-9_]{1,40}$")
MAX_WAIT = 600
MAX_OUT = 400
MAX_DEPTH = 3
SAY_PROGRAM = ("output", "code", "nothing")
SAY_WEB = ("status", "body", "nothing")
KINDS = ("program", "ha_call", "ha_scene", "ha_state", "open", "webhook", "say", "routine", "wait", "plugin")
TITLES = {"program": "Run a program or script", "ha_call": "Home Assistant: do something (a service)",
          "ha_scene": "Home Assistant: start a scene or script", "ha_state": "Home Assistant: tell me how something is",
          "open": "Open a website, file or folder", "webhook": "Call a webhook (web address)", "say": "Say or show something",
          "routine": "Run another routine", "wait": "Wait", "plugin": "A plugin's action"}
NO_WINDOW = 0x08000000


def _s(v, n=500):
    return str(v if v is not None else "").strip()[:n]


def _int(v, d, lo, hi):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return d


# ------------------------------------------------------------ what a step is
def clean(s):
    """A dict step, checked and tidied, or None if it isn't one Bolt can do. Keeps "ok" (said yes to)."""
    if not isinstance(s, dict) or s.get("do") not in KINDS:
        return None
    k = s["do"]
    out = {"do": k}
    if k == "program":
        out.update(path=os.path.normpath(_s(s.get("path"), 400)) if _s(s.get("path")) else "", args=_s(s.get("args"), 400),
                   cwd=_s(s.get("cwd"), 400), timeout=_int(s.get("timeout"), 60, 1, 3600),
                   say=s.get("say") if s.get("say") in SAY_PROGRAM else "output", name=_s(s.get("name"), 40))
        if not out["path"]:
            return None
    elif k == "ha_call":
        out.update(service=_s(s.get("service"), 80).lower(), entity=_s(s.get("entity"), 120).lower(), data=s.get("data") or {})
        if not SERVICE.match(out["service"]) or (out["entity"] and not all(ENTITY.match(e.strip()) for e in out["entity"].split(","))):
            return None
        if isinstance(out["data"], str):
            try:
                out["data"] = json.loads(out["data"]) if out["data"].strip() else {}
            except ValueError:
                return None
        if not isinstance(out["data"], dict):
            return None
    elif k in ("ha_scene", "ha_state"):
        out["entity"] = _s(s.get("entity"), 120).lower()
        if not ENTITY.match(out["entity"]) or (k == "ha_scene" and out["entity"].split(".")[0] not in ("scene", "script", "automation")):
            return None
    elif k == "open":
        out["target"] = _s(s.get("target"), 1000)
        if not out["target"]:
            return None
    elif k == "webhook":
        out.update(method="POST" if str(s.get("method", "")).upper() == "POST" else "GET", url=_s(s.get("url"), 1000),
                   body=_s(s.get("body"), 4000), say=s.get("say") if s.get("say") in SAY_WEB else "status")
        if not re.match(r"^https?://[^\s/]+", out["url"], re.I):
            return None
    elif k == "say":
        out.update(text=_s(s.get("text"), 1000), aloud=bool(s.get("aloud", True)))
        if not out["text"]:
            return None
    elif k == "routine":
        out["name"] = _s(s.get("name"), 40).lower()
        if not out["name"]:
            return None
    elif k == "wait":
        out["secs"] = _int(s.get("secs"), 5, 1, MAX_WAIT)
    elif k == "plugin":
        out.update(plugin=_s(s.get("plugin"), 60), action=_s(s.get("action"), 40), value=_s(s.get("value"), 1000))
        if not PLUGIN_NAME.match(out["action"]) or not out["plugin"]:
            return None
    if s.get("ok"):
        out["ok"] = s["ok"] if isinstance(s["ok"], str) else True
    return out


def label(s):
    """How the step reads in a list."""
    if isinstance(s, str):
        return s
    k = s.get("do")
    if k == "program":
        name = s.get("name") or os.path.basename(s.get("path", ""))
        return f"▶ Run {name}" + (f" {s['args']}" if s.get("args") else "")
    if k == "ha_call":
        return f"🏠 {s['service']}" + (f" → {s['entity']}" if s.get("entity") else "") + (f" {json.dumps(s['data'])}" if s.get("data") else "")
    if k == "ha_scene":
        return f"🏠 Start {s['entity']}"
    if k == "ha_state":
        return f"🏠 Tell me {s['entity']}"
    if k == "open":
        return f"🔗 Open {s['target']}"
    if k == "webhook":
        return f"🌐 {s['method']} {s['url']}"
    if k == "say":
        return ("💬 Say " if s.get("aloud", True) else "💬 Show ") + f"\"{s['text']}\""
    if k == "routine":
        return f"📋 Run the {s['name']} routine"
    if k == "wait":
        return f"⏳ Wait {s['secs']} seconds"
    if k == "plugin":
        return f"🧩 {s['plugin']}: {s['action']}" + (f" ({s['value']})" if s.get("value") else "")
    return k or "?"


def gated(s, plugin_action=None):
    """Does this step change things (so it's asked about first, and left out of phone and trigger runs unless allowed)?"""
    if not isinstance(s, dict):
        return False
    k = s.get("do")
    if k in ("program", "ha_call", "ha_scene"):
        return True
    if k == "webhook":
        return s.get("method") == "POST"
    if k == "plugin":
        return bool(plugin_action is None or plugin_action.get("changes", True))
    return False


# ------------------------------------------------------------ programs
def digest(path):
    """What a program's file is now: its SHA-256, or size and time for a very big one."""
    st = os.stat(path)
    if st.st_size > 200 << 20:
        return f"size:{st.st_size}:{int(st.st_mtime)}"
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def split_args(args):
    """Windows-style: quotes group words, backslashes stay as they are."""
    out = []
    for a in shlex.split(args or "", posix=False):
        out.append(a[1:-1] if len(a) >= 2 and a[0] == a[-1] and a[0] in "\"'" else a)
    return out


def program_problem(s):
    path = s.get("path", "")
    ext = os.path.splitext(path)[1].lower()
    if ext not in PROGRAMS:
        return "It has to be a .ps1, .bat, .cmd, .exe, .py or .pyw file."
    if not os.path.isfile(path):
        return "That file isn't there any more."
    if ext in (".bat", ".cmd") and (BAD_FOR_CMD.search(path) or BAD_FOR_CMD.search(s.get("args", ""))):
        return "Its name, folder or arguments have a character (like & or %) that Windows scripts trip over."
    if s.get("cwd") and not os.path.isdir(s["cwd"]):
        return "Its working folder isn't there any more."
    if ext in (".py", ".pyw") and not python_cmd():
        return "Python isn't installed (or isn't on the PATH), so I can't run a .py file."
    try:
        split_args(s.get("args", ""))
    except ValueError:
        return "Its arguments have a quote that isn't closed."
    return None


def python_cmd():
    """How to start Python on this PC (never Bolt's own exe)."""
    if shutil.which("py"):
        return [shutil.which("py"), "-3"]
    p = shutil.which("python") or shutil.which("python3")
    if p and "windowsapps" not in p.lower():          # the Store's stand-in only opens the Store
        return [p]
    return None


def program_cmd(s):
    path, args = s["path"], split_args(s.get("args", ""))
    ext = os.path.splitext(path)[1].lower()
    if ext == ".ps1":
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File", path] + args
    if ext in (".bat", ".cmd"):
        tail = " ".join(f'"{a}"' if " " in a else a for a in args)
        return f'cmd.exe /d /s /c ""{path}"{(" " + tail) if tail else ""}"'
    if ext in (".py", ".pyw"):
        return python_cmd() + [path] + args
    return [path] + args


def _text(b):
    for enc in ("utf-8", "cp1252", "cp437"):
        try:
            return b.decode(enc)
        except (UnicodeDecodeError, AttributeError):
            continue
    return b.decode("utf-8", "replace")


def run_program(s, popen=subprocess.Popen):
    """Run it hidden, wait (up to its timeout) and say what it should. Returns what to say."""
    name = s.get("name") or os.path.basename(s["path"])
    bad = program_problem(s)
    if bad:
        return f"▶ I can't run {name}. {bad}"
    try:
        p = popen(program_cmd(s), cwd=s.get("cwd") or os.path.dirname(s["path"]) or None, stdout=subprocess.PIPE,
                  stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW if os.name == "nt" else 0)
    except OSError as e:
        return f"▶ I couldn't start {name}: {e}"
    try:
        out, _ = p.communicate(timeout=s.get("timeout", 60))
    except subprocess.TimeoutExpired:
        p.kill()
        try:
            p.communicate(timeout=5)
        except Exception:
            pass
        return f"▶ {name} took longer than {s.get('timeout', 60)} seconds, so I stopped it."
    code, out = p.returncode, _text(out or b"").strip()
    if s.get("say") == "output" and out:
        tail = out[-MAX_OUT:]
        return f"▶ {name}" + ("" if code == 0 else f" (code {code})") + ": " + ("…" if len(out) > MAX_OUT else "") + tail
    if s.get("say") == "nothing" and code == 0:
        return ""
    return f"▶ {name} is done." if code == 0 else f"▶ {name} finished with a problem (code {code})."


# ------------------------------------------------------------ Home Assistant (Menu → Connections… has its URL and token)
NEEDS_UNLOCK = re.compile(r"^(?:lock\.(?:unlock|open)|cover\.open\w*|alarm_control_panel\.alarm_disarm)$")


def _ha_error(e):
    if isinstance(e, urllib.error.HTTPError):
        return "Home Assistant said no (token rejected)." if e.code == 401 else f"Home Assistant answered {e.code}."
    return f"I couldn't reach Home Assistant: {e}"


def ha_call(s, ha):
    if not ha or not ha.ready():
        return "🏠 Home Assistant isn't set up. Add it in Menu → Connections…"
    if NEEDS_UNLOCK.match(s["service"]) and not getattr(ha, "allow_unlock", False):
        return f"🏠 I left {s['service']}: unlocking and opening need \"Allow unlocking doors\" in Connections."
    data = dict(s.get("data") or {})
    ents = [e.strip() for e in s.get("entity", "").split(",") if e.strip()]
    if ents:
        data["entity_id"] = ents[0] if len(ents) == 1 else ents
    dom, svc = s["service"].split(".", 1)
    try:
        ha.call(dom, svc, data)
    except Exception as e:
        return "🏠 " + _ha_error(e)
    return f"🏠 Done: {s['service']}" + (f" for {', '.join(ents)}" if ents else "") + "."


def ha_scene(s, ha):
    dom = s["entity"].split(".")[0]
    return ha_call({"service": f"{dom}.{'trigger' if dom == 'automation' else 'turn_on'}", "entity": s["entity"], "data": {}}, ha)


def ha_state(s, ha):
    if not ha or not ha.ready():
        return "🏠 Home Assistant isn't set up. Add it in Menu → Connections…"
    try:
        st = next((x for x in ha.states(refresh=True) if x.get("entity_id") == s["entity"]), None)
    except Exception as e:
        return "🏠 " + _ha_error(e)
    if not st:
        return f"🏠 Home Assistant doesn't have {s['entity']}."
    try:
        return "🏠 " + ha.describe(st)
    except Exception:
        unit = (st.get("attributes") or {}).get("unit_of_measurement", "")
        return f"🏠 {ha.name_of(st)} is {st.get('state')}{(' ' + unit) if unit else ''}."


# ------------------------------------------------------------ the web, opening things
def webhook(s, opener=None):
    body = None
    headers = {"User-Agent": "Bolt Desktop Buddy"}
    if s["method"] == "POST":
        raw = s.get("body", "")
        try:
            json.loads(raw)
            headers["Content-Type"] = "application/json"
        except ValueError:
            headers["Content-Type"] = "text/plain; charset=utf-8"
        body = raw.encode("utf-8")
    req = urllib.request.Request(s["url"], data=body, method=s["method"], headers=headers)
    host = re.sub(r"^https?://([^/:?#]+).*$", r"\1", s["url"], flags=re.I)
    try:
        if opener is None:
            from skills import ssl_context
            r = urllib.request.urlopen(req, timeout=15, context=ssl_context())
        else:
            r = opener(req)
        with r:
            code, text = r.status, _text(r.read(20000)).strip()
    except urllib.error.HTTPError as e:
        return f"🌐 {host} answered {e.code}."
    except Exception as e:
        return f"🌐 I couldn't reach {host}: {e}"
    if s.get("say") == "body" and text:
        return f"🌐 {text[:MAX_OUT]}"
    if s.get("say") == "nothing":
        return ""
    return f"🌐 {host}: {code} OK." if 200 <= code < 300 else f"🌐 {host} answered {code}."


def open_problem(target):
    if re.match(r"^https?://\S+$", target, re.I):
        return None
    if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) and not re.match(r"^[a-z]:[\\/]", target, re.I):
        return "Only web addresses (http or https), files and folders."
    if not os.path.exists(target):
        return "That file or folder isn't there any more."
    if os.path.isfile(target) and os.path.splitext(target)[1].lower() in RUNNABLE:
        return "That's a program. Use \"Run a program or script\" for it instead."
    return None


def open_target(target, starter=None):
    bad = open_problem(target)
    if bad:
        return f"🔗 I can't open {target}. {bad}"
    try:
        (starter or os.startfile)(target)
    except Exception as e:
        return f"🔗 I couldn't open {target}: {e}"
    return f"🔗 Opened {target if len(target) < 60 else os.path.basename(target) or target}."


# ------------------------------------------------------------ plugins
def plugin_actions(skill_mgr):
    """Actions plugins add: {(plugin key, action): (skill, its dict)}. ROUTINE_ACTIONS = {"name": {"label", "run", "changes", "ask"}}."""
    out = {}
    for sk in list(getattr(skill_mgr.plugins, "running", {}).values()):
        had = getattr(sk.module, "ROUTINE_ACTIONS", None)
        if not isinstance(had, dict) or not skill_mgr.enabled(sk):
            continue
        for name, a in had.items():
            if PLUGIN_NAME.match(str(name)) and isinstance(a, dict) and callable(a.get("run")):
                out[(sk.key, str(name))] = (sk, a)
    return out


# ------------------------------------------------------------ yes, it's okay
def approval(s):
    """What a yes to a program is a yes to: its file as it is now, and how it's run (what's passed to it, and where)."""
    import hashlib
    return "run:" + hashlib.sha256("\0".join([digest(s["path"]), s.get("args", ""), s.get("cwd", "")]).encode("utf-8")).hexdigest()


def ok_now(s):
    """Has it been said yes to, as it is now?"""
    if not s.get("ok"):
        return False
    if s.get("do") == "program":
        try:
            return s["ok"] == approval(s)
        except OSError:
            return False
    return True


def approve(s):
    """Mark it as said yes to (a program: as its file is now)."""
    if s.get("do") == "program":
        try:
            s["ok"] = approval(s)
        except OSError:
            s.pop("ok", None)
    else:
        s["ok"] = True
    return s


# ------------------------------------------------------------ doing one
def run(s, bot, mgr, how="auto", allowed=False, run_routine=None, depth=0, sleep=time.sleep, here=True):
    """Do a dict step. how: "pc" (you, here), "phone", "trigger" or "auto". allowed: the routine's "allow when it starts by itself".
    run_routine(name, depth) runs another routine. here: it's running on the PC (not a phone's own chat), so it may open things.
    Returns what to say ("" for nothing), or None if it can't be done from where it was asked."""
    k = s["do"]
    pa = plugin_actions(mgr).get((s.get("plugin"), s.get("action"))) if k == "plugin" else None
    if gated(s, pa[1] if pa else None):
        what = label(s)
        if how != "pc" and not allowed:
            where = "from your phone" if how == "phone" else "when it starts by itself"
            return f"(I left \"{what}\": it changes things, so it doesn't run {where} unless you tick \"Allow\" for this routine.)"
        if not ok_now(s):
            return f"(I left \"{what}\": it's new or has changed. Run the routine yourself once and say yes.)"
    if k == "program":
        return run_program(s)
    if k == "ha_call":
        return ha_call(s, getattr(bot, "ha", None))
    if k == "ha_scene":
        return ha_scene(s, getattr(bot, "ha", None))
    if k == "ha_state":
        return ha_state(s, getattr(bot, "ha", None))
    if k == "open":
        if not here:
            return None
        return open_target(s["target"])
    if k == "webhook":
        return webhook(s)
    if k == "say":
        if not s.get("aloud", True):                 # only in the chat, not out loud
            mgr.ui.emit(lambda t=s["text"]: bot.chat.add(bot.cfg.get("name", "Bolt"), t))
            return ""
        return s["text"]
    if k == "wait":
        sleep(s["secs"])
        return ""
    if k == "routine":
        if depth >= MAX_DEPTH or run_routine is None:
            return f"(I didn't run {s['name']}: routines can only go {MAX_DEPTH} deep.)"
        return run_routine(s["name"], depth + 1)
    if k == "plugin":
        if not pa:
            return f"(\"{label(s)}\" needs its plugin, which isn't on.)"
        from skills import SkillContext
        try:
            r = pa[1]["run"](s.get("value", ""), SkillContext(mgr, pa[0], phone=how == "phone", auto=True))
        except Exception as e:
            mgr.plugins.broke(pa[0].key, f"its routine action {s['action']} failed: {type(e).__name__}: {e}")
            return f"\"{label(s)}\" didn't work."
        return "" if r is None else str(r)
    return None
