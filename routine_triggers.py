"""Routines that start by themselves: at a time, every so often, when Bolt starts, when you unlock or lock the PC, when it wakes
from sleep, when you've been away or come back, when your phone connects or goes, or when a plugin says so (ctx.fire).

Saved in skills/data/routine_triggers.json, next to routines.json (which stays as it was, so older routines just keep working):

    {"good morning": {"auto": false, "triggers": [{"id": "t1a2b", "kind": "time", "at": 450, "days": "1111100", ...}]}}

  kind   time (at: minutes of the day) | every (every: minutes; from/to: the window) | startup | unlock | lock | wake |
         idle (mins away) | back (after mins away) | phone_on | phone_off (phone: "" = any of your own devices) | event (event: "plugin:name")
  days   Monday first, "1" = that day. from/to: minutes of the day; the same = all day; 22:00 to 06:00 goes past midnight.
         Every kind but "time" only starts inside its days and hours (that's its quiet hours).
  quiet  show it in the bubble and the chat, but don't say it out loud
  auto   (per routine) steps that change things may run when it starts by itself, or from the phone (routine_actions.py)

What's been run is in routine_triggers_state.json, so nothing runs twice:
  * a time that went by while the PC was off or asleep runs once when it's back, if that's within GRACE minutes
    (Settings: routine_grace_minutes), and never more than once however long it was off; "every" only catches up its last one;
  * a trigger doesn't start the same routine again within DEBOUNCE seconds, a routine that's still going isn't started again,
    and no more than MAX_PER_HOUR triggered runs happen in an hour (in case a plugin goes wild).
Triggered runs are "auto" runs: nobody's there to ask (like routines on the phone).
"""
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta

KINDS = {"time": "At a time of day", "every": "Every so often", "startup": "When Bolt starts",
         "unlock": "When I unlock the PC", "lock": "When I lock the PC", "wake": "When the PC wakes from sleep",
         "idle": "When I've been away from the PC", "back": "When I'm back at the PC", "phone_on": "When my phone connects",
         "phone_off": "When my phone goes away", "event": "When a plugin says so"}
EVENTS = ("startup", "unlock", "lock", "wake", "phone_on", "phone_off", "event")
MAX_TRIGGERS = 6
GRACE = 60              # minutes
DEBOUNCE = 60           # seconds
WAKE_GAP = 120          # seconds without a tick: the PC was asleep
WAKE_WAIT = 600         # after it wakes, "wake" routines wait this long for someone to use it (it also wakes by itself for updates)
PHONE_GONE = 300        # seconds without a sync: the phone has gone
FIRST_PHONE = 90        # a phone already there when Bolt starts isn't "connecting"
MAX_PER_HOUR = 30
EVENT_NAME = re.compile(r"^[A-Za-z0-9_]{1,60}:[A-Za-z0-9_]{1,40}$")
DAYS = "Mon Tue Wed Thu Fri Sat Sun".split()


def _int(v, d, lo, hi):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return d


def clock(m):
    m = int(m) % 1440
    return datetime(2000, 1, 1, m // 60, m % 60).strftime("%I:%M %p").lstrip("0")


def clean_trigger(t):
    """A trigger, checked and tidied (with an id), or None."""
    if not isinstance(t, dict) or t.get("kind") not in KINDS:
        return None
    k = t["kind"]
    days = str(t.get("days") or "1111111")
    out = {"id": str(t.get("id") or ("t" + secrets.token_hex(4)))[:20], "kind": k, "on": bool(t.get("on", True)),
           "days": days if re.fullmatch(r"[01]{7}", days) and "1" in days else "1111111",
           "from": _int(t.get("from"), 0, 0, 1439), "to": _int(t.get("to"), 0, 0, 1439), "quiet": bool(t.get("quiet")),
           "since": float(t.get("since") or time.time())}
    if k == "time":
        out["at"] = _int(t.get("at"), 480, 0, 1439)
    elif k == "every":
        out["every"] = _int(t.get("every"), 60, 5, 1440)
    elif k in ("idle", "back"):
        out["mins"] = _int(t.get("mins"), 10, 1, 720)
    elif k in ("phone_on", "phone_off"):
        out["phone"] = str(t.get("phone") or "")[:80]
    elif k == "event":
        ev = str(t.get("event") or "").strip()
        if not EVENT_NAME.match(ev):
            return None
        out["event"] = ev
    return out


def describe(t, phone_name=None):
    k = t["kind"]
    days = t.get("days", "1111111")
    if days == "1111111":
        dtext = "every day"
    elif days == "1111100":
        dtext = "on weekdays"
    elif days == "0000011":
        dtext = "on weekends"
    else:
        dtext = "on " + ", ".join(d for d, b in zip(DAYS, days) if b == "1")
    hours = "" if t.get("from") == t.get("to") else f" between {clock(t['from'])} and {clock(t['to'])}"
    if k == "time":
        s = f"At {clock(t['at'])} {dtext}"
    elif k == "every":
        e = t["every"]
        s = f"Every {e // 60} hour{'s' * (e // 60 != 1)}" if e % 60 == 0 else f"Every {e} minutes"
        s += f" {dtext}{hours}"
    else:
        s = {"idle": f"When I've been away {t.get('mins', 10)} minutes", "back": f"When I'm back after {t.get('mins', 10)}+ minutes away",
             "event": f"When {t.get('event', '?')} happens"}.get(k, KINDS[k])
        if k in ("phone_on", "phone_off") and t.get("phone"):
            who = phone_name(t["phone"]) if phone_name else t["phone"]
            s = s.replace("my phone", who)
        if days != "1111111" or hours:
            s += f" ({dtext}{hours})"
    if t.get("quiet"):
        s += ", quietly"
    return s + ("" if t.get("on", True) else " (off)")


def allowed(t, now):
    """May it start at this time (its days and hours)?"""
    m = now.hour * 60 + now.minute
    fr, to = t.get("from", 0), t.get("to", 0)
    night = fr > to
    day = (now.weekday() - (1 if night and m < to else 0)) % 7
    if t.get("days", "1111111")[day] != "1":
        return False
    return fr == to or (m >= fr or m < to if night else fr <= m < to)


def latest(t, now):
    """The last time a time or every trigger was due, at or before now (a datetime), or None."""
    if t["kind"] == "time":
        for back in range(8):
            d = (now - timedelta(days=back)).replace(hour=t["at"] // 60, minute=t["at"] % 60, second=0, microsecond=0)
            if d <= now and t["days"][d.weekday()] == "1":
                return d
        return None
    if t["kind"] == "every":
        fr, to, step = t.get("from", 0), t.get("to", 0), t["every"]
        length = 1440 if fr == to else (to - fr) % 1440
        for back in range(8):
            start = (now - timedelta(days=back)).replace(hour=fr // 60, minute=fr % 60, second=0, microsecond=0)
            if start > now or t["days"][start.weekday()] != "1":
                continue
            end = start + timedelta(minutes=length)
            last = min(now, end - timedelta(seconds=1))
            n = int((last - start).total_seconds() // (step * 60))
            return start + timedelta(minutes=n * step)
        return None
    return None


# ------------------------------------------------------------ saving
def path(data_dir):
    return os.path.join(str(data_dir), "routine_triggers.json")


_lock = threading.RLock()


def load(data_dir):
    """{routine name: {"auto": bool, "triggers": [..]}}"""
    try:
        with open(path(data_dir), encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for name, v in (raw.items() if isinstance(raw, dict) else []):
        if isinstance(v, dict):
            ts = [x for x in (clean_trigger(t) for t in (v.get("triggers") or [])[:MAX_TRIGGERS]) if x]
            out[str(name)] = {"auto": bool(v.get("auto")), "triggers": ts}
    return out


def save(data_dir, meta):
    with _lock:
        p = path(data_dir)
        keep = {k: v for k, v in meta.items() if v.get("triggers") or v.get("auto")}
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(keep, f, indent=2, ensure_ascii=False)
        os.replace(tmp, p)


def of(data_dir, name):
    return load(data_dir).get(name, {"auto": False, "triggers": []})


def put(data_dir, name, auto=None, triggers=None):
    """Change one routine's triggers and/or its "allow when it starts by itself"."""
    with _lock:
        meta = load(data_dir)
        m = meta.setdefault(name, {"auto": False, "triggers": []})
        if auto is not None:
            m["auto"] = bool(auto)
        if triggers is not None:
            m["triggers"] = [x for x in (clean_trigger(t) for t in triggers[:MAX_TRIGGERS]) if x]
        save(data_dir, meta)
        return m


def forget(data_dir, name):
    """The routine's gone (or reset): its triggers go too."""
    with _lock:
        meta = load(data_dir)
        if meta.pop(name, None) is not None:
            save(data_dir, meta)


# ------------------------------------------------------------ deciding what starts
class Engine:
    """No Qt and no Windows in here, so it can be tested. Every method returns [(routine name, trigger, why)] to start."""

    def __init__(self, data_dir, routines=lambda: None, grace=lambda: GRACE, now=None):
        self.data_dir, self.routines, self.grace = str(data_dir), routines, grace
        self.started = time.time() if now is None else now
        self.last_tick = None
        self.peak = 0.0                    # the longest you've been away, this time
        self.idle_done = set()             # idle triggers that went this time you're away
        self.seen, self.gone = {}, set()   # phones: last sync; ones that have gone
        self.woke_at = None                # it woke up, and nobody has used it yet
        self._lock = threading.Lock()
        self.state_path = os.path.join(self.data_dir, "routine_triggers_state.json")
        try:
            with open(self.state_path, encoding="utf-8") as f:
                self.fired = {str(k): float(v) for k, v in json.load(f).get("fired", {}).items()}
        except (OSError, ValueError, AttributeError):
            self.fired = {}

    def _save_state(self):
        try:
            tmp = self.state_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"fired": self.fired}, f)
            os.replace(tmp, self.state_path)
        except OSError as e:
            print("couldn't save routine trigger state:", e)

    def _all(self, kinds):
        names = self.routines()
        out = []
        for name, m in load(self.data_dir).items():
            if names is not None and name not in names:
                continue                                  # deleted (its triggers are forgotten when it is)
            for t in m["triggers"]:
                if t["on"] and t["kind"] in kinds:
                    out.append((name, t))
        return out

    def _ok(self, t, now):
        if now - self.fired.get(t["id"], 0) < DEBOUNCE:
            return False
        self.fired[t["id"]] = now
        return True

    def tick(self, now, idle_secs=0.0, dt=None):
        """Every few seconds: times, every so often, away and back, waking up, phones going."""
        dt = dt or datetime.fromtimestamp(now)
        out, changed = [], False
        with self._lock:
            woke = self.last_tick is not None and now - self.last_tick > WAKE_GAP
            self.last_tick = now
            if woke:
                self.seen = {k: now for k in self.seen}   # give phones time to catch up after sleeping
            grace = max(1, float(self.grace() or GRACE)) * 60
            for name, t in self._all(("time", "every")):
                occ = latest(t, dt)
                if occ is None:
                    continue
                o = occ.timestamp()
                if o <= max(t["since"], self.fired.get(t["id"], 0)):
                    continue
                self.fired[t["id"]] = o
                changed = True
                g = grace if t["kind"] == "time" else min(grace, t["every"] * 60)
                if now - o <= g:
                    out.append((name, t, "it's " + clock(occ.hour * 60 + occ.minute) if now - o < 120
                                else f"missed at {clock(occ.hour * 60 + occ.minute)}"))
            # away and back
            if idle_secs < 5:
                if self.peak >= 60:
                    for name, t in self._all(("back",)):
                        if self.peak >= t["mins"] * 60 and allowed(t, dt) and self._ok(t, now):
                            out.append((name, t, "you're back"))
                            changed = True
                self.peak, self.idle_done = 0.0, set()
            else:
                self.peak = max(self.peak, idle_secs)
                for name, t in self._all(("idle",)):
                    if t["id"] not in self.idle_done and idle_secs >= t["mins"] * 60:
                        self.idle_done.add(t["id"])
                        if allowed(t, dt) and self._ok(t, now):
                            out.append((name, t, f"you've been away {t['mins']} minutes"))
                            changed = True
            # phones that stopped checking in
            gone = [f for f, at in self.seen.items() if f not in self.gone and now - at > PHONE_GONE]
            self.gone.update(gone)
            if woke:
                self.woke_at = now
            here = self.woke_at is not None and idle_secs < 30 and now - self.woke_at <= WAKE_WAIT
            if self.woke_at is not None and (here or now - self.woke_at > WAKE_WAIT):
                self.woke_at = None
        if changed:
            self._save_state()
        if here:
            out += self.event("wake", now, dt=dt)
        for fid in gone:
            out += self.event("phone_off", now, dt=dt, phone=fid)
        return out

    def event(self, kind, now, dt=None, phone="", name="", why=""):
        """Something happened: startup, unlock, lock, wake, phone_on/off (phone: which), event (name: "plugin:what")."""
        dt = dt or datetime.fromtimestamp(now)
        out = []
        with self._lock:
            for rname, t in self._all((kind,)):
                if kind in ("phone_on", "phone_off") and t.get("phone") and t["phone"] != phone:
                    continue
                if kind == "event" and t.get("event") != name:
                    continue
                if allowed(t, dt) and self._ok(t, now):
                    out.append((rname, t, why or {"startup": "I just started", "unlock": "you unlocked the PC",
                                                  "lock": "you locked the PC", "wake": "the PC woke up", "phone_on": "your phone connected",
                                                  "phone_off": "your phone went away", "event": name}.get(kind, kind)))
            if out:
                self._save_state()
        return out

    def resumed(self, now):
        """Windows says it woke up. That can be for updates in the night, so "wake" waits for you (tick)."""
        with self._lock:
            self.woke_at = now

    def phone_seen(self, fid, now):
        """One of your own devices just synced."""
        with self._lock:
            prev = self.seen.get(fid)
            was_gone = fid in self.gone
            self.seen[fid] = now
            self.gone.discard(fid)
        if prev is None:
            return [] if now - self.started < FIRST_PHONE else self.event("phone_on", now, phone=fid)
        if was_gone or now - prev > PHONE_GONE:
            return self.event("phone_on", now, phone=fid)
        return []


# ------------------------------------------------------------ in Bolt (bot.py)
WM_WTSSESSION_CHANGE, WTS_SESSION_LOCK, WTS_SESSION_UNLOCK = 0x02B1, 0x7, 0x8
WM_POWERBROADCAST, PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC = 0x0218, 0x7, 0x12


def _windows_filter(on_event):
    """Hear Windows say the session was locked or unlocked, or the PC resumed. None if that can't be done."""
    import sys
    if sys.platform != "win32":
        return None
    import ctypes
    import ctypes.wintypes
    from PySide6.QtCore import QAbstractNativeEventFilter

    class Filter(QAbstractNativeEventFilter):
        def nativeEventFilter(self, event_type, message):
            try:
                et = event_type.data() if hasattr(event_type, "data") else bytes(event_type)
                if et == b"windows_generic_MSG":
                    msg = ctypes.wintypes.MSG.from_address(int(message))
                    if msg.message == WM_WTSSESSION_CHANGE and msg.wParam in (WTS_SESSION_LOCK, WTS_SESSION_UNLOCK):
                        on_event("unlock" if msg.wParam == WTS_SESSION_UNLOCK else "lock")
                    elif msg.message == WM_POWERBROADCAST and msg.wParam in (PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC):
                        on_event("resume")
            except Exception:
                pass
            return False, 0
    return Filter()


class RoutineTriggersMixin:
    def init_routine_triggers(self, data_dir, idle_seconds):
        from PySide6.QtCore import QTimer
        self._rt_dir, self._rt_idle = str(data_dir), idle_seconds
        self._rt_running, self._rt_recent, self._rt_lock = set(), [], threading.Lock()
        self.routine_engine = Engine(data_dir, routines=self._rt_routines,
                                     grace=lambda: self.cfg.get("routine_grace_minutes", GRACE))
        QTimer(self, interval=5000, timeout=self._rt_tick).start()
        QTimer.singleShot(12_000, lambda: self.routine_event("startup"))
        self._rt_filter = None
        QTimer.singleShot(4000, self._rt_listen)

    def _rt_listen(self):
        """After he's on the screen (so his window has a handle): hear lock, unlock and resume from Windows."""
        from PySide6.QtWidgets import QApplication
        try:
            self._rt_filter = _windows_filter(lambda kind: self.skill_mgr.ui.emit(lambda: self.routine_event(kind)))
            if self._rt_filter:
                QApplication.instance().installNativeEventFilter(self._rt_filter)
                import ctypes
                ctypes.windll.wtsapi32.WTSRegisterSessionNotification(int(self.winId()), 0)   # NOTIFY_FOR_THIS_SESSION
        except Exception as e:
            print("routine triggers: can't hear lock and unlock:", e)

    def _rt_routines(self):
        mod, ctx = self._mine("routines")
        return set(mod.load(ctx)) if mod else set()

    def _rt_on(self):
        return bool(self.cfg.get("routine_triggers_on", True))

    def _rt_tick(self):
        try:
            idle = float(self._rt_idle() or 0)
        except Exception:
            idle = 0.0
        self._rt_start(self.routine_engine.tick(time.time(), idle))

    def routine_event(self, kind, **kw):
        """startup, unlock, lock, wake; plugins use ctx.fire (kind "event", name "plugin:what")."""
        if kind == "resume":
            return self.routine_engine.resumed(time.time()) if hasattr(self, "routine_engine") else None
        if hasattr(self, "routine_engine"):
            self._rt_start(self.routine_engine.event(kind, time.time(), **kw))

    def routine_phone_seen(self, fid):
        if hasattr(self, "routine_engine"):
            self._rt_start(self.routine_engine.phone_seen(fid, time.time()))

    def _rt_start(self, fires):
        if not fires or not self._rt_on():
            return
        now = time.time()
        for name, t, why in fires:
            with self._rt_lock:
                self._rt_recent = [x for x in self._rt_recent if now - x < 3600]
                if name in self._rt_running or len(self._rt_recent) >= MAX_PER_HOUR:
                    print("routine trigger skipped:", name, "(still going)" if name in self._rt_running else "(too many this hour)")
                    continue
                self._rt_running.add(name)
                self._rt_recent.append(now)
            threading.Thread(target=self._rt_run, args=(name, t, why), daemon=True, name=f"routine-{name}").start()

    def _rt_run(self, name, t, why):
        try:
            mod, ctx = self._mine("routines")
            if not mod:
                return
            data = mod.load(ctx)
            if not data.get(name):
                return
            text = mod.run_steps(name, data, ctx, how="trigger")
            self.skill_mgr.plugins.action(kind="routine", name=name, trigger=t["kind"], why=why, source="trigger")
        except Exception as e:
            print("triggered routine failed:", name, e)
            text = f"My {name} routine hiccuped: {e}"
        finally:
            with self._rt_lock:
                self._rt_running.discard(name)
        head = f"📋 {name.capitalize()} ({why})."
        body = "\n".join([head, text]) if text else head
        aloud = not (t.get("quiet") or self.cfg.get("muted") or self.quiet)

        def tell():
            if not self.chat.isVisible():
                self.chat.add(self.cfg["name"], body)
            self.say(body, max(5, min(30, len(body) / 14)), voice=False)
            if aloud and text:
                self.speak(text)
        self.skill_mgr.ui.emit(tell)
