"""Spot things you do often on the PC, and offer to make them routines. Off until you turn it on (Menu → Settings → On your
screen → "Spot things I do often"). It stays on this PC: nothing here is shared with your phone, friends or the AI.

What it writes down (habit_watch.json, next to notes.json), and nothing else:
  * which app you opened and when ("spotify.exe" at 09:02 on Tuesday): an app with a window that wasn't open a minute ago;
  * when you unlock the PC or Bolt starts;
  * minutes in the app in front (for "what did I do today?", in day_log.py), only while you're at the PC.
Never window titles, what's in them, websites, files or anything you type. "Forget what you've seen" wipes it.

Kept KEEP days. suggest() (no Qt, tested on its own) finds:
  * "time":   you open an app around the same time on most days      -> at that time, open it
  * "unlock": you open an app within a few minutes of unlocking      -> when I unlock the PC, open it
  * "pair":   two apps you open together                             -> one routine that opens both (you say its name)
A suggestion you turn down isn't offered again, and one you make is a normal routine (Menu → Routines) you can change.
"""
import json
import os
import re
import threading
import time
from collections import defaultdict
from datetime import datetime

KEEP = 28
MIN_DAYS = 4            # seen on at least this many different days
NEAR = 25               # minutes either side of the usual time
TOGETHER = 4            # minutes: opened "together", or "after unlocking"
MAX_EVENTS = 6000
# Windows' own bits, Bolt, and things that open by themselves: never suggested
SKIP = re.compile(r"^(?:explorer|searchhost|searchapp|startmenuexperiencehost|shellexperiencehost|applicationframehost|textinputhost|"
                  r"lockapp|systemsettings|taskmgr|bolt|python|pythonw|py|cmd|conhost|windowsterminal|openconsole|rundll32|"
                  r"dllhost|werfault|consent|msiexec|setup|install.*|update.*|.*updater|.*installer|"
                  r"widgets|searchui|cortana|gamebar|gamebarftserver|nvcontainer|ctfmon|smartscreen|securityhealthsystray|"
                  r"crashpad_handler|backgroundtaskhost|useroobebroker|credentialuibroker|pickerhost|"
                  r"screenclippinghost|snippingtool|notepad|razer.*|nvidia.*|.*helper|.*service|.*agent|.*tray)$", re.I)
NICE = {"code": "VS Code", "chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "spotify": "Spotify", "discord": "Discord",
        "slack": "Slack", "teams": "Teams", "ms-teams": "Teams", "outlook": "Outlook", "olk": "Outlook", "winword": "Word",
        "excel": "Excel", "powerpnt": "PowerPoint", "onenote": "OneNote", "steam": "Steam", "obs64": "OBS", "zoom": "Zoom",
        "telegram": "Telegram", "whatsapp": "WhatsApp", "notion": "Notion", "obsidian": "Obsidian", "vlc": "VLC",
        "devenv": "Visual Studio", "studio64": "Android Studio", "pycharm64": "PyCharm", "idea64": "IntelliJ IDEA",
        "blender": "Blender", "unity": "Unity", "epicgameslauncher": "Epic Games", "battle.net": "Battle.net"}
DAYS = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]


def nice(exe):
    stem = exe.lower().removesuffix(".exe")
    return NICE.get(stem) or stem.replace("_", " ").replace("-", " ").title()


def clock(m):
    h, mm = divmod(int(m) % 1440, 60)
    return datetime(2000, 1, 1, h, mm).strftime("%I:%M %p").lstrip("0").lower()


def days_text(mask):
    if mask == "1111111":
        return "every day"
    if mask == "1111100":
        return "on weekdays"
    if mask == "0000011":
        return "on weekends"
    on = [DAYS[i] for i, c in enumerate(mask) if c == "1"]
    return "on " + (on[0] if len(on) == 1 else ", ".join(on[:-1]) + " and " + on[-1])


# ------------------------------------------------------------------------------------------------ finding habits (no Qt)
def suggest(events, no=(), now=None):
    """events: [[epoch secs, "open", exe] | [epoch secs, "unlock"] | [epoch secs, "startup"]]. no: keys turned down or made.
    Returns suggestions, best first: {"key", "kind", "apps", "at"?, "days"?, "text", "name", "seen"}."""
    now = now or time.time()
    cut = now - KEEP * 86400
    opens = [(t, e[2]) for e in events if len(e) >= 3 and e[1] == "open" and (t := e[0]) >= cut and not SKIP.match(e[2].removesuffix(".exe"))]
    unlocks = sorted(e[0] for e in events if e[1] in ("unlock", "startup") and e[0] >= cut)
    out = []

    def day(t):
        return datetime.fromtimestamp(t).date()

    by_app = defaultdict(list)
    for t, a in opens:
        by_app[a].append(t)

    # around the same time on most days
    for a, ts in by_app.items():
        firsts = {}
        for t in sorted(ts):
            firsts.setdefault(day(t), t)                        # the first time each day
        mins = sorted((datetime.fromtimestamp(t).hour * 60 + datetime.fromtimestamp(t).minute, d) for d, t in firsts.items())
        best = []
        for m, _ in mins:                                       # the biggest group within NEAR of each other
            group = [(x, d) for x, d in mins if abs(x - m) <= NEAR]
            if len(group) > len(best):
                best = group
        if len({d for _, d in best}) >= MIN_DAYS:
            at = sorted(x for x, _ in best)[len(best) // 2]
            at = max(0, at - 2) // 5 * 5                         # a little before, on a round number
            wd = {d.weekday() for _, d in best}
            mask = "1111100" if wd <= {0, 1, 2, 3, 4} and len(wd) >= 3 else "0000011" if wd <= {5, 6} else \
                "1111111" if len(wd) >= 5 else "".join("1" if i in wd else "0" for i in range(7))
            key = f"time:{a}:{at // 30}"
            out.append({"key": key, "kind": "time", "apps": [a], "at": at, "days": mask, "seen": len(best),
                        "name": f"{nice(a)} at {clock(at)}",
                        "text": f"You open {nice(a)} around {clock(at)} {days_text(mask)}. Want me to open it for you then?"})

    # right after unlocking (or starting) the PC
    after = defaultdict(set)
    for u in unlocks:
        for t, a in opens:
            if 0 <= t - u <= TOGETHER * 60:
                after[a].add(day(u))
    for a, ds in after.items():
        if len(ds) >= MIN_DAYS:
            out.append({"key": f"unlock:{a}", "kind": "unlock", "apps": [a], "seen": len(ds), "name": f"Open {nice(a)} when I unlock",
                        "text": f"You usually open {nice(a)} right after unlocking the PC. Want me to open it when you unlock?"})

    # two apps opened together
    pairs = defaultdict(set)
    srt = sorted(opens)
    for i, (t, a) in enumerate(srt):
        for t2, b in srt[i + 1:]:
            if t2 - t > TOGETHER * 60:
                break
            if b != a:
                pairs[tuple(sorted((a, b)))].add(day(t))
    for (a, b), ds in pairs.items():
        if len(ds) >= MIN_DAYS:
            out.append({"key": f"pair:{a}:{b}", "kind": "pair", "apps": [a, b], "seen": len(ds),
                        "name": f"{nice(a)} and {nice(b)}",
                        "text": f"You often open {nice(a)} and {nice(b)} together. Want a routine that opens both in one go?"})

    no = set(no)
    out = [s for s in out if s["key"] not in no]
    # an app with a time or unlock habit doesn't need a pair one too, and one kind per app is plenty
    have = set()
    best = []
    for s in sorted(out, key=lambda s: (-s["seen"], {"unlock": 0, "time": 1, "pair": 2}[s["kind"]])):
        apps = set(s["apps"])
        if s["kind"] != "pair" and apps & have:
            continue
        if s["kind"] == "pair" and apps <= have:
            continue
        have |= apps
        best.append(s)
    # apps you open at the same time on the same days: one routine that opens them all
    timed = {}
    for s in [s for s in best if s["kind"] == "time"]:
        timed.setdefault((s["at"], s["days"]), []).append(s)
    for (at, mask), group in timed.items():
        if len(group) > 1:
            apps = [a for s in sorted(group, key=lambda s: -s["seen"]) for a in s["apps"]][:4]
            names = " and ".join(nice(a) for a in apps)
            for s in group:
                best.remove(s)
            best.append({"key": f"time:{'+'.join(sorted(apps))}:{at // 30}", "kind": "time", "apps": apps, "at": at, "days": mask,
                        "seen": max(s["seen"] for s in group), "name": f"{names} at {clock(at)}",
                        "text": f"You open {names} around {clock(at)} {days_text(mask)}. Want me to open them for you then?"})

    return [s for s in best if s["key"] not in no]


def routine_for(s, apps_index=()):
    """(routine name, steps, trigger or None) for a suggestion. Steps are plain sentences ("open spotify"), like ones you'd type."""
    names = []
    for a in s["apps"]:
        n = nice(a)
        hit = next((x["name"] for x in apps_index if x["name"].lower() == n.lower() or n.lower() in x["name"].lower().split()), None)
        names.append(hit or n)
    steps = [f"open {n}" for n in names]
    if s["kind"] == "time":
        return f"{' and '.join(names)} at {clock(s['at'])}", steps, {"kind": "time", "at": s["at"], "days": s["days"], "quiet": True}
    if s["kind"] == "unlock":
        return f"open {names[0]} when I unlock", steps, {"kind": "unlock", "days": "1111111", "from": 0, "to": 0, "quiet": True}
    return f"{' and '.join(names)}", steps, None


# ------------------------------------------------------------------------------------------------ watching (Windows)
def _windows():
    """{exe name: pid} for apps with a visible window, and the exe of the one in front."""
    import ctypes
    import ctypes.wintypes as w
    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
    seen = {}

    def exe_of(pid):
        h = kernel.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf, n = ctypes.create_unicode_buffer(520), w.DWORD(520)
            return os.path.basename(buf.value).lower() if kernel.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
        finally:
            kernel.CloseHandle(h)

    pids = {}

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def each(hwnd, _):
        if user.IsWindowVisible(hwnd) and not user.GetWindow(hwnd, 4) and user.GetWindowTextLengthW(hwnd) > 0:   # GW_OWNER
            pid = w.DWORD()
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value not in pids:
                pids[pid.value] = exe_of(pid.value)
            if pids[pid.value]:
                seen.setdefault(pids[pid.value], pid.value)
        return True
    user.EnumWindows(each, 0)
    pid = w.DWORD()
    user.GetWindowThreadProcessId(user.GetForegroundWindow(), ctypes.byref(pid))
    front = pids.get(pid.value) or exe_of(pid.value)
    return seen, front


class HabitWatch:
    def __init__(self, path, day_log=None, idle_secs=lambda: 0):
        self.path, self.day_log, self.idle_secs = path, day_log, idle_secs
        self._lock = threading.RLock()
        self._open = None
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            self.data = {"ev": list(d.get("ev") or []), "no": list(d.get("no") or []), "asked": str(d.get("asked") or "")}
        except (OSError, ValueError, AttributeError, TypeError):
            self.data = {"ev": [], "no": [], "asked": ""}

    def _save(self):
        cut = time.time() - KEEP * 86400
        self.data["ev"] = [e for e in self.data["ev"] if e and e[0] >= cut][-MAX_EVENTS:]
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data), encoding="utf-8")
        os.replace(tmp, self.path)

    def event(self, kind):
        """unlock or startup."""
        with self._lock:
            self.data["ev"].append([int(time.time()), kind])
            self._save()

    def tick(self):
        """Once a minute (from a thread): which apps opened since last time, and a minute for the one in front."""
        try:
            seen, front = _windows()
        except Exception:
            return
        now = int(time.time())
        with self._lock:
            if self._open is not None:
                for exe in set(seen) - self._open:
                    if not SKIP.match(exe.removesuffix(".exe")):
                        self.data["ev"].append([now, "open", exe])
            self._open = set(seen)
            self._save()
        if self.day_log and front and not SKIP.match(front.removesuffix(".exe")) and self.idle_secs() < 120:
            self.day_log.app_minutes(nice(front))

    def suggestions(self):
        with self._lock:
            return suggest(self.data["ev"], self.data["no"])

    def drop(self, key):
        """Turned down (or made): don't offer it again."""
        with self._lock:
            if key not in self.data["no"]:
                self.data["no"].append(key)
            self._save()

    def asked_today(self, today):
        with self._lock:
            if self.data["asked"] == today:
                return True
            self.data["asked"] = today
            self._save()
            return False

    def forget(self):
        with self._lock:
            self.data["ev"], self._open = [], None
            self._save()
        if self.day_log:
            self.day_log.forget_apps()

    def count(self):
        with self._lock:
            return sum(1 for e in self.data["ev"] if e[1] == "open"), len({datetime.fromtimestamp(e[0]).date() for e in self.data["ev"]})
