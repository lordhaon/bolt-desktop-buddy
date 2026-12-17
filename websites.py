"""Websites and browser tabs: "open Jellyfin in Chrome", "go to jellyfin", "close the Jellyfin tab".

- Open tabs are found through Windows' accessibility interface (pilot.Screen), in Chrome, Edge, Brave, Firefox, Opera
  and Vivaldi. A tab that's already open is switched to, not opened again.
- Sites you use are found in your browsers' bookmarks and history (read from their files on this PC, copied first so the
  browser can keep running). Nothing from them leaves the PC or goes to the AI.
- Names are matched with the spaces taken out, so "jelly fin" finds "Jellyfin".
"""
import difflib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import webbrowser
import winreg
from pathlib import Path
from urllib.parse import urlparse

BROWSERS = {   # name you say -> (exe, user data folder under LOCALAPPDATA/APPDATA, kind)
    "chrome": ("chrome.exe", r"Google\Chrome\User Data", "chromium"),
    "edge": ("msedge.exe", r"Microsoft\Edge\User Data", "chromium"),
    "brave": ("brave.exe", r"BraveSoftware\Brave-Browser\User Data", "chromium"),
    "vivaldi": ("vivaldi.exe", r"Vivaldi\User Data", "chromium"),
    "opera": ("opera.exe", r"Opera Software\Opera Stable", "opera"),
    "firefox": ("firefox.exe", r"Mozilla\Firefox\Profiles", "firefox"),
}
BROWSER_EXES = {v[0] for v in BROWSERS.values()}
SAY = r"chrome|google\s+chrome|edge|microsoft\s+edge|firefox|brave|opera|vivaldi|the\s+browser|my\s+browser|a\s+(?:new\s+)?tab"
NO_WINDOW = 0x08000000
_cache = {"at": 0.0, "sites": []}


def compact(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def browser_key(said):
    s = (said or "").lower()
    return next((k for k in BROWSERS if k in s), "")


def matches(query, *names):
    """How well a spoken name fits a title or address: 0 (no) to 3 (exactly)."""
    q = compact(re.sub(r"^(?:the|my)\s+", "", query.strip(), flags=re.I))
    if len(q) < 3:
        return 0
    best = 0
    for n in names:
        c = compact(n)
        if not c:
            continue
        words = [compact(w) for w in re.split(r"[\s\-–—|:·•/]+", n or "") if compact(w)]
        if c == q or q in words:
            best = max(best, 3)
        elif c.startswith(q) or any(w.startswith(q) for w in words):
            best = max(best, 2)
        elif len(q) >= 5 and q in c:
            best = max(best, 1)
        elif len(q) >= 5 and any(difflib.SequenceMatcher(None, q, w).ratio() >= 0.85 for w in words + [c]):
            best = max(best, 1)                       # "jelly finn" for "Jellyfin"
    return best


# ------------------------------------------------------------------ open tabs
def open_tabs():
    """[{"hwnd", "name", "browser", "el"}] for every tab in every browser window you can see."""
    import pilot
    import psutil
    out = []
    try:
        screen = pilot.Screen()
    except Exception as e:
        print("tabs:", e)
        return out
    for hwnd, title in pilot.windows():
        try:
            exe = psutil.Process(pilot.window_pid(hwnd)).name().lower()
        except Exception:
            continue
        if exe not in BROWSER_EXES:
            continue
        try:
            els = screen.elements(hwnd)
        except Exception:
            continue
        for d in els:
            if d["kind"] == "tab" and d["name"]:
                out.append({"hwnd": hwnd, "name": d["name"], "browser": exe, "el": d, "screen": screen})
    return out


def find_tab(query, browser=""):
    exe = BROWSERS[browser][0] if browser else ""
    best, hit = 0, None
    for t in open_tabs():
        if exe and t["browser"] != exe:
            continue
        name = re.sub(r"\s*[-–—]\s*(?:Google Chrome|Microsoft Edge|Brave|Mozilla Firefox|Opera|Vivaldi)$", "", t["name"])
        s = matches(query, name, name.split(" - ")[0], name.split(" | ")[0])
        if s > best:
            best, hit = s, t
    return hit


def select_tab(tab):
    """Bring that tab to the front of its window, and the window to the front."""
    import pilot
    el = tab["el"]["el"]
    try:
        p = el.GetCurrentPattern(10010)                       # SelectionItem
        if p:
            import comtypes.gen.UIAutomationClient as C
            p.QueryInterface(C.IUIAutomationSelectionItemPattern).Select()
        else:
            raise RuntimeError
    except Exception:
        l, t, r, b = tab["el"]["rect"]
        old = pilot.cursor()
        pilot.click_at((l + r) // 2, (t + b) // 2)
        pilot.user32.SetCursorPos(*old)
    pilot.bring_front(tab["hwnd"])
    time.sleep(0.25)


def close_tab(tab):
    import pilot
    select_tab(tab)
    time.sleep(0.2)
    pilot.press("ctrl+w")


# ------------------------------------------------------------------ bookmarks and history
def _profiles(base, kind):
    root = Path(os.environ.get("APPDATA" if kind in ("firefox", "opera") else "LOCALAPPDATA", "")) / base
    if not root.exists():
        return []
    if kind == "opera":
        return [root]
    if kind == "firefox":
        return [p for p in root.iterdir() if p.is_dir()]
    return [p for p in root.iterdir() if p.is_dir() and (p.name == "Default" or p.name.startswith("Profile "))]


def _bookmarks(path):
    out = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "url" and node.get("url", "").startswith(("http://", "https://")):
                out.append((node.get("name", ""), node["url"], 50))
            for c in node.get("children", []) or []:
                walk(c)
            for v in (node.get("roots") or {}).values():
                walk(v)
    try:
        walk(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return out


def _sql(db, query):
    """Rows from a browser's database, from a copy (the browser keeps it locked)."""
    if not db.exists():
        return []
    tmp = Path(tempfile.mkdtemp(prefix="bolt-web-"))
    try:
        shutil.copy2(db, tmp / "db")
        con = sqlite3.connect(f"file:{tmp / 'db'}?mode=ro", uri=True)
        try:
            return con.execute(query).fetchall()
        finally:
            con.close()
    except Exception:
        return []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def known_sites(max_age=300):
    """[(title, url, weight)] from bookmarks and history, newest read cached for a few minutes."""
    if time.time() - _cache["at"] < max_age:
        return _cache["sites"]
    sites = []
    for key, (exe, base, kind) in BROWSERS.items():
        for prof in _profiles(base, kind):
            if kind == "firefox":
                rows = _sql(prof / "places.sqlite", "SELECT title, url, visit_count FROM moz_places "
                                                     "WHERE url LIKE 'http%' ORDER BY visit_count DESC LIMIT 3000")
            else:
                sites += _bookmarks(prof / "Bookmarks")
                rows = _sql(prof / "History", "SELECT title, url, visit_count FROM urls WHERE url LIKE 'http%' "
                                              "ORDER BY visit_count DESC LIMIT 3000")
            sites += [(t or "", u, int(v or 0)) for t, u, v in rows]
    _cache.update(at=time.time(), sites=sites)
    return sites


def find_site(query):
    """(title, url) of the site you most likely mean, or None. A site's own front page wins over a page deep in it."""
    best, hit = (0, 0), None
    for title, url, weight in known_sites():
        host = urlparse(url).hostname or ""
        label = host.split(".")[-2] if host.count(".") >= 1 and not re.fullmatch(r"[\d.]+", host) else host
        by_title = matches(query, title, title.split(" - ")[0], title.split(" | ")[0])
        by_host = matches(query, label)
        s = max(by_title, by_host)
        if not s:
            continue
        path = urlparse(url).path.strip("/")
        root = 2 if not path else 1 if len(path) < 25 else 0
        score = (s, weight + root * 40)
        if score > best:
            best, hit = score, (title, url, bool(by_host) and by_host >= by_title, label)
    if hit is None:
        return None
    title, url, by_host, label = hit
    p = urlparse(url)
    if by_host:                                           # "youtube": the site itself, not a video you once watched
        return label.capitalize(), f"{p.scheme}://{p.netloc}/"
    return (re.split(r"\s+[-|]\s+", title)[0] if title else p.hostname or url), url    # the page the name belongs to


def looks_like_address(q):
    q = q.strip().lower()
    return bool(re.fullmatch(r"(?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?(?:/\S*)?|(?:https?://)?\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?(?:/\S*)?", q))


def open_url(url, browser=""):
    if not re.match(r"^https?://", url, re.I):
        url = "http://" + url if re.match(r"^\d", url) else "https://" + url
    if browser:
        exe = _exe(BROWSERS[browser][0])
        if exe:
            subprocess.Popen([exe, url], creationflags=NO_WINDOW, close_fds=True)
            return
    webbrowser.open(url)


def _exe(name):
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{name}") as k:
                path = winreg.QueryValue(k, None)
                if path and os.path.exists(path.strip('"')):
                    return path.strip('"')
        except OSError:
            pass
    return None
