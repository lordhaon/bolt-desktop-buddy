"""Focus sessions: he sits quietly while you work, then calls a break. Saved in focus.json, so a restart doesn't lose one.
Held back while you focus: chatter, tricks, hopping, dancing, waving, app notifications and email. Reminders, alerts and
messages from friends still come through. What you say is understood in skills/focus.py.
  {"now": {"phase": "focus"|"break", "end": when, "left": secs (paused), "mins", "brk", "round", "rounds", "what"},
   "days": {"2026-11-28": [minutes, sessions]}}
"""
import json
import os
import time
from datetime import date, timedelta

from PySide6.QtCore import QTimer

MIN_XP_MINS, MAX_XP = 5, 24
LATE = 120                       # ended longer ago than this (the PC was off or asleep): no fanfare


def mins_text(secs):
    m = max(0, int(-(-secs // 60)))
    h, m = divmod(m, 60)
    return " ".join(x for x in (f"{h} hour{'s' * (h != 1)}" if h else "", f"{m} minute{'s' * (m != 1)}" if m or not h else "") if x)


def adj(mins):
    return f"{mins:g}-minute"


def xp_for(mins):
    return min(MAX_XP, int(mins * 0.4)) if mins >= MIN_XP_MINS else 0


class FocusMixin:
    def init_focus(self, path):
        self._focus_path, self.focus, self.focus_days, self._held = path, None, {}, []
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            self.focus_days = {k: [int(v[0]), int(v[1])] for k, v in (d.get("days") or {}).items()}
            n = d.get("now")
            if n:
                self.focus = {"phase": "break" if n["phase"] == "break" else "focus", "end": float(n["end"]),
                              "left": None if n.get("left") is None else float(n["left"]), "mins": float(n["mins"]),
                              "brk": float(n["brk"]), "round": int(n["round"]), "rounds": int(n["rounds"]), "what": str(n.get("what") or "")[:60]}
        except Exception:
            self.focus = None
        QTimer(self, interval=1000, timeout=self.check_focus).start()

    @property
    def quiet(self):
        """Focusing right now (not on a break, not paused): no interruptions."""
        f = getattr(self, "focus", None)
        return bool(f and f["phase"] == "focus" and f["left"] is None)

    def _save_focus(self):
        old = (date.today() - timedelta(days=400)).isoformat()
        self.focus_days = {k: v for k, v in self.focus_days.items() if k >= old}
        try:
            tmp = self._focus_path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"now": self.focus, "days": self.focus_days}), encoding="utf-8")
            os.replace(tmp, self._focus_path)
        except OSError as e:
            print("couldn't save the focus timer:", e)

    def focus_left(self):
        f = self.focus
        return 0 if not f else f["left"] if f["left"] is not None else max(0.0, f["end"] - time.time())

    def start_focus(self, mins=25, brk=5, rounds=1, what=""):
        self.focus = {"phase": "focus", "end": time.time() + mins * 60, "left": None, "mins": mins, "brk": brk,
                      "round": 1, "rounds": rounds, "what": what}
        self._held = []
        self._settle()
        self._save_focus()
        more = f", then a {adj(brk)} break" if brk else ""
        return (f"🎯 Focusing for {mins_text(mins * 60)}" + (f" on {what}" if what else "")
                + (f", {rounds} rounds" + (f" with {adj(brk)} breaks" if brk else "") if rounds > 1 else more) + ". I'll keep quiet.")

    def _settle(self):
        if not self.task_active and self.state in ("idle", "walk", "sit", "wave", "dance", "popcorn"):
            self.set_state("sit", 400)

    def pause_focus(self):
        f = self.focus
        if not f:
            return "You're not in a focus session."
        if f["left"] is not None:
            return "It's already paused. Say \"resume focus\"."
        f["left"] = self.focus_left()
        self._save_focus()
        return f"⏸️ Paused with {mins_text(f['left'])} left." + self._held_text()

    def resume_focus(self):
        f = self.focus
        if not f or f["left"] is None:
            return "There's nothing paused."
        f["end"], f["left"] = time.time() + f["left"], None
        if f["phase"] == "focus":
            self._settle()
        self._save_focus()
        return f"▶️ Back to it: {mins_text(self.focus_left())} left."

    def stop_focus(self):
        f = self.focus
        if not f:
            return "You're not in a focus session."
        done = f["mins"] - self.focus_left() / 60 if f["phase"] == "focus" else 0
        if done >= MIN_XP_MINS:
            self._log_focus(done, 0)
        self.focus = None
        self._save_focus()
        kept = f" I logged {mins_text(int(done) * 60)}." if done >= MIN_XP_MINS else ""
        return ("🎯 Focus session stopped." if f["phase"] == "focus" else "Break's over, and so is the session.") + kept + self._held_text()

    def skip_break(self):
        f = self.focus
        if not f or f["phase"] != "break":
            return "You're not on a break."
        return self._next_round()

    def _next_round(self):
        f = self.focus
        if f["round"] >= f["rounds"]:
            self.focus = None
            self._save_focus()
            return "Break's over! Ready when you are."
        f.update(phase="focus", round=f["round"] + 1, end=time.time() + f["mins"] * 60, left=None)
        self._held = []
        self._settle()
        self._save_focus()
        return f"🎯 Round {f['round']} of {f['rounds']}: {mins_text(f['mins'] * 60)}. Let's go!"

    def _log_focus(self, mins, sessions):
        d = self.focus_days.setdefault(date.today().isoformat(), [0, 0])
        d[0] += int(mins)
        d[1] += sessions

    def check_focus(self):
        f = self.focus
        tip = self.cfg["name"]
        if f:
            label = ("Focus" if f["phase"] == "focus" else "Break") + (" (paused)" if f["left"] is not None else "")
            tip += f"\n{label}: {mins_text(self.focus_left())} left"
        if self.toolTip() != tip and (f or self.toolTip()):
            self.setToolTip(tip if f else "")
        if not f or f["left"] is not None or time.time() < f["end"]:
            return
        late = time.time() - f["end"] > LATE
        if f["phase"] == "break":
            msg = self._next_round() if not late else ""
            if late:
                self.focus = None
                self._save_focus()
            return self._focus_call(msg) if msg else None
        if late:
            self.focus = None
            self._save_focus()
            return self.say("Your focus session ran out while I was off, so I didn't count it.", 6)
        self._log_focus(f["mins"], 1)
        if hasattr(self, "did"):
            self.did("focus_min", int(f["mins"]))
            self.did("focus")
        last = f["round"] >= f["rounds"]
        if f["brk"]:
            f.update(phase="break", end=time.time() + f["brk"] * 60)
        else:
            self.focus = None
        self._save_focus()
        msg = f"🎯 {mins_text(f['mins'] * 60).capitalize()} done" + (f" on {f['what']}" if f["what"] else "") + "! "
        msg += f"Take a {adj(f['brk'])} break." if f["brk"] else ""
        self._focus_call(msg.strip() + self._held_text())
        if not self.task_active and self.state in ("idle", "walk", "sit", "alert"):
            self.spawn("sparks", 10)
        self.add_xp(xp_for(f["mins"]))
        if not f["brk"] and not last:
            self.focus = f
            self._next_round()

    def _focus_call(self, msg):
        self.ding()
        if not self.task_active and self.state not in ("drag", "fall", "crash"):
            self.set_state("alert")
            self.alert_ticks = 150
        self.say_logged(msg, 15)

    # ------------------------------------------------------------ what's held back
    def hold(self, what):
        """True if this should wait until the session is over."""
        if not self.quiet:
            return False
        self._held.append(what)
        return True

    def _held_text(self):
        if not self._held:
            return ""
        counts = {}
        for w in self._held:
            counts[w] = counts.get(w, 0) + 1
        self._held = []
        return " While you were busy: " + ", ".join(f"{n} from {w}" for w, n in list(counts.items())[:6]) + "."

    def focus_stats(self, week=False):
        days = [date.today() - timedelta(days=i) for i in range(7 if week else 1)]
        got = [self.focus_days.get(d.isoformat(), [0, 0]) for d in days]
        m, n = sum(g[0] for g in got), sum(g[1] for g in got)
        when = "in the last 7 days" if week else "today"
        return f"🎯 {mins_text(m * 60)} of focus {when}, {n} full session{'s' * (n != 1)}." if m else f"🎯 No focus time {when} yet."
