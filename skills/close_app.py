"""Close an app that's open, after asking. It's asked to close like pressing its X, so it can still offer to save."""
import os
import re
import time

import psutil
import win32api
import win32con
import win32gui
import win32process

NAME = "Close apps"
DESCRIPTION = "Closes an app that's open, after asking you. \"Force close\" ends one that's stuck."
EXAMPLES = ["close Chrome", "quit Spotify", "force close Excel", "close the top one (after \"what's using my cpu\")", "what apps are open"]
PATTERN = re.compile(r"^(?:please\s+|can you\s+|could you\s+)?(?:(force\s+(?:close|quit)|kill|end)|close|quit|exit)\s+(?:the\s+|my\s+)?(.+?)"
                     r"(?:\s+(?:app|program|application|windows?))?(?:\s+please)?[.!?]*$|^(?:what(?:'s|s| is) open on (?:my|the) (?:pc|computer)|what apps (?:are|do i have) open|what apps are running)[.!?]*$", re.I)
PRIORITY = 17
FIRST = True                     # before Home Assistant's "close …", so wanted() only takes apps that really are open

NEVER = {"dwm.exe", "csrss.exe", "winlogon.exe", "lsass.exe", "services.exe", "smss.exe", "wininit.exe", "svchost.exe", "sihost.exe", "ctfmon.exe",
         "searchhost.exe", "searchapp.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe", "lockapp.exe", "logonui.exe",
         "taskmgr.exe", "bolt.exe", "system", "registry", "fontdrvhost.exe", "runtimebroker.exe", "widgets.exe"}
VAGUE = {"it", "that", "this", "everything", "all", "app", "window", "windows", "program", "one", "file", "door", "tab", "microsoft", "google", "the"}


def words(s):
    return re.findall(r"[a-z0-9+#]+", s.lower())


_about = {}


def about(exe):
    """An app's own name for itself, like "Google Chrome"."""
    if exe not in _about:
        name = ""
        try:
            lang, page = win32api.GetFileVersionInfo(exe, "\\VarFileInfo\\Translation")[0]
            name = (win32api.GetFileVersionInfo(exe, f"\\StringFileInfo\\{lang:04x}{page:04x}\\FileDescription") or "").strip()
        except Exception:
            pass
        _about[exe] = name[:60]
    return _about[exe]


def open_apps():
    """{key: {"name", "names", "hwnds", "pids"}} for what has a window open."""
    out, me = {}, os.getpid()

    def each(h, _):
        try:
            if not win32gui.IsWindowVisible(h) or win32gui.GetWindow(h, win32con.GW_OWNER):
                return
            title = win32gui.GetWindowText(h)
            if not title or win32gui.GetWindowLong(h, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW:
                return
            pid = win32process.GetWindowThreadProcessId(h)[1]
            p = psutil.Process(pid)
            exe = p.name().lower()
            if pid == me or exe in NEVER:
                return
            if exe == "explorer.exe":
                if win32gui.GetClassName(h) != "CabinetWClass":
                    return                              # the desktop and the taskbar
                key, name, names = exe, "File Explorer", ["file explorer", "explorer", "folder"]
            elif exe == "applicationframehost.exe":
                key, name, names = "frame:" + title.lower(), title, [title]
            else:
                try:
                    desc = about(p.exe())
                except Exception:
                    desc = ""
                stem = os.path.splitext(exe)[0]
                name, names, key = desc or stem.capitalize(), [desc, stem], exe
                last = re.split(r"\s[-–—|]\s", title)[-1]
                if 0 < len(words(last)) <= 3:
                    names.append(last)                  # "Document1 - Word"
            a = out.setdefault(key, {"name": name, "names": set(), "hwnds": [], "pids": set()})
            a["names"].update(n for n in names if n)
            a["hwnds"].append(h)
            a["pids"].add(pid)
        except Exception:
            pass
    win32gui.EnumWindows(each, None)
    return out


def find(query, apps):
    q = words(query)
    if not q or set(q) <= VAGUE or len("".join(q)) < 2:
        return None
    joined = "".join(q)
    for k, a in apps.items():
        if any("".join(words(n)) == joined for n in a["names"]):
            return k
    for k, a in apps.items():
        if any(set(q) <= set(words(n)) for n in a["names"]):
            return k
    return None


def _query(text, match, ctx):
    q = match.group(2)
    if q and re.fullmatch(r"(?:top|first|busiest|biggest)(?: one| app)?", q, re.I):
        top = getattr(ctx.bot, "top_procs", None)
        return top[0] if top and time.time() - top[1] < 300 else None
    return q


def wanted(text, match, ctx):
    if not match.group(2):
        return True
    q = _query(text, match, ctx)
    return bool(q) and (q != match.group(2) or find(q, open_apps()) is not None)


def run(text, match, ctx):
    apps = open_apps()
    if not match.group(2):
        names = sorted({a["name"] for a in apps.values()}, key=str.lower)
        return "🪟 Open now: " + ", ".join(names[:20]) + "." if names else "🪟 Nothing with a window is open."
    q = _query(text, match, ctx)
    key = find(q, apps) if q else None
    if not key:
        return f"I only close apps that have a window open, and I can't see {q} there." if q else None
    a, force = apps[key], bool(match.group(1)) and not key.startswith("frame:") and key != "explorer.exe"
    n = len(a["hwnds"])
    many = f" ({n} windows)" if n > 1 else ""
    ask = f"Force close {a['name']}{many}? Anything unsaved in it will be lost." if force else f"Close {a['name']}{many}?"
    return ctx.confirm("🪟 " + ask, lambda: close(key, force))


def close(key, force):
    a = open_apps().get(key)
    if not a:
        return "It's already closed."
    refused = False
    if force:
        for pid in a["pids"]:
            try:
                p = psutil.Process(pid)
                if p.name().lower() == key:             # still the same app
                    p.kill()
            except psutil.NoSuchProcess:
                pass
            except Exception:
                refused = True
    else:
        for h in a["hwnds"]:
            try:
                win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)
            except Exception:
                refused = True
    end = time.time() + 4
    while time.time() < end:
        if not any(win32gui.IsWindow(h) and win32gui.IsWindowVisible(h) for h in a["hwnds"]):
            return f"✓ Closed {a['name']}."
        time.sleep(0.2)
    if refused:
        return f"Windows wouldn't let me close {a['name']}. It may be running as administrator."
    return f"{a['name']} is still open. It may be asking you to save something."
