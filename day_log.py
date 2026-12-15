"""What you did each day, for "what did I do today?", streaks and Bolt's moods. Counts only: no text, no titles.

day_log.json, next to notes.json:
    {"days": {"2026-12-09": {"focus": 2, "focus_min": 50, "reminder": 3, "note": 1, "habit": 2, "sent": 1, "dm": 4,
                             "first": "08:52", "apps": {"Code": 140, ...}}},
     "best": 6, "paid": {"7": "2026-12-09"}}
Kept for KEEP days. "apps" is minutes in each app, only while "Spot things I do often" is on (habit_watch.py).
A day counts for the streak when you did something real: a focus session, a reminder or to-do ticked off, a habit, or a note.
No Qt here.
"""
import json
import os
import threading
from datetime import date, datetime, timedelta

KEEP = 60
REAL = ("focus", "reminder", "habit", "note", "todo")
# streak milestones: days in a row -> (coins, XP)
MILESTONES = {3: (10, 15), 7: (25, 30), 14: (50, 60), 30: (100, 120), 60: (150, 200), 100: (250, 300)}
WORDS = {"focus": ("focus session", "focus sessions"), "reminder": ("reminder done", "reminders done"),
         "habit": ("habit logged", "habits logged"), "todo": ("to-do ticked off", "to-dos ticked off"), "note": ("note written", "notes written"),
         "sent": ("file sent to a friend", "files sent to friends"), "dm": ("message to a friend", "messages to friends")}


class DayLog:
    def __init__(self, path, today=date.today):
        self.path, self.today = path, today
        self._lock = threading.RLock()
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            self.data = {"days": dict(d.get("days") or {}), "best": int(d.get("best") or 0), "paid": dict(d.get("paid") or {})}
        except (OSError, ValueError, AttributeError, TypeError):
            self.data = {"days": {}, "best": 0, "paid": {}}

    def _save(self):
        days = self.data["days"]
        for k in sorted(days)[:-KEEP]:
            del days[k]
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    def day(self, d=None):
        return self.data["days"].get((d or self.today()).isoformat(), {})

    def add(self, kind, n=1, when=None):
        """Count something done today. Returns the streak milestone this just reached ((days, coins, xp)) or None."""
        with self._lock:
            before = self.streak()
            d = self.data["days"].setdefault(self.today().isoformat(), {})
            d.setdefault("first", (when or datetime.now()).strftime("%H:%M"))
            d[kind] = d.get(kind, 0) + n
            after = self.streak()
            self.data["best"] = max(self.data["best"], after)
            hit = None
            if after > before and after in MILESTONES and self.data["paid"].get(str(after)) != self.today().isoformat():
                self.data["paid"][str(after)] = self.today().isoformat()
                hit = (after, *MILESTONES[after])
            self._save()
            return hit

    def seen(self, when=None):
        """You're at the PC: note the first time today (for the morning hello and the summary)."""
        with self._lock:
            d = self.data["days"].setdefault(self.today().isoformat(), {})
            if "first" not in d:
                d["first"] = (when or datetime.now()).strftime("%H:%M")
                self._save()
                return True
            return False

    def app_minutes(self, name, mins=1):
        with self._lock:
            apps = self.data["days"].setdefault(self.today().isoformat(), {}).setdefault("apps", {})
            apps[name] = apps.get(name, 0) + mins
            if len(apps) > 40:                                   # keep the busiest
                for k in sorted(apps, key=apps.get)[:len(apps) - 40]:
                    del apps[k]
            self._save()

    def forget_apps(self):
        with self._lock:
            for d in self.data["days"].values():
                d.pop("apps", None)
            self._save()

    def real(self, d):
        e = self.data["days"].get(d.isoformat(), {})
        return any(e.get(k) for k in REAL)

    def streak(self):
        """Days in a row with something real done, counting today if it has one (else up to yesterday: still alive)."""
        d = self.today()
        if not self.real(d):
            d -= timedelta(days=1)
        n = 0
        while self.real(d):
            n += 1
            d -= timedelta(days=1)
        return n

    def bits(self, d=None):
        """What got done that day, as short bits: ["2 focus sessions (50 min)", "1 note written"]."""
        e = self.day(d)
        out = []
        for k in ("focus", "reminder", "habit", "note", "sent", "dm"):
            n = e.get(k, 0)
            if n:
                one, many = WORDS[k]
                out.append(f"{n} {one if n == 1 else many}" + (f" ({fmt_mins(e.get('focus_min', 0))})" if k == "focus" else ""))
        return out

    def summary(self, d=None, extra=None):
        """A few friendly lines about a day. extra: more lines to add (habits, reminders still to do...)."""
        d = d or self.today()
        e = self.day(d)
        when = "today" if d == self.today() else ("yesterday" if d == self.today() - timedelta(days=1) else d.strftime("%A"))
        bits = self.bits(d)
        lines = []
        if bits:
            lines.append(f"Here's {when}: " + join(bits) + ".")
        else:
            lines.append(f"Nothing ticked off {when} yet. That's okay, there's always tomorrow!" if when != "today"
                         else "Nothing ticked off yet today. Want to start a focus session or check off a reminder?")
        apps = e.get("apps") or {}
        if apps:
            top = sorted(apps.items(), key=lambda kv: -kv[1])[:3]
            lines.append("Most of your time was in " + join(f"{a} ({fmt_mins(m)})" for a, m in top) + ".")
        s = self.streak()
        if s >= 2:
            lines.append(f"🔥 {s} days in a row" + (" (your best!)" if s >= self.data["best"] else f" (best: {self.data['best']})") + ".")
        lines += list(extra or [])
        return "\n".join(lines)


def fmt_mins(m):
    m = int(m)
    if m < 60:
        return f"{m} min"
    h, r = divmod(m, 60)
    return f"{h}h {r}m" if r else f"{h}h"


def join(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]
