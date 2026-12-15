"""Bolt and your day: moods that follow it, streaks that pay, a recap in the evening, spotting things you do often, and
notepad pages shared with bot friends. The parts without Qt are day_log.py, habit_watch.py and page_share.py.

Moods (once a minute, never during a focus session or while he's busy):
  morning   the first time you're at the PC today: a wave, and your streak and today's reminders
  sleepy    late at night: yawns, more naps, and one "it's getting late" a night
  restless  you've been at it two hours without a break: he asks you to stretch, and dances
  worried   the laptop's battery is low and not charging
  proud     a streak milestone or a level: confetti (pet_game.py does levels)
Settings: buddy_moods (on), day_summary (on) and day_summary_at (minutes, 21:00), habit_watch (off).
"""
import random
import threading
import time
from datetime import date, datetime

from PySide6.QtCore import QTimer

import day_log as daylib
import habit_watch as hw
import notes as notelib
import page_share
import pet_core
import routine_triggers as triggers

LATE = (23, 5)              # sleepy from 11 pm to 5 am
STRETCH = 120 * 60          # at it this long without 5 minutes away
AWAY = 5 * 60


class BuddyDayMixin:
    def init_buddy_day(self, folder, skill_data, idle_seconds, save_cfg):
        self._save_cfg = save_cfg
        self._idle = idle_seconds
        self._skill_data = skill_data
        self.day_log = daylib.DayLog(folder / "day_log.json")
        self.habit_watch = hw.HabitWatch(folder / "habit_watch.json", self.day_log, idle_seconds)
        self.pages = page_share.PageShare(folder / "shared_pages.json", self.link,
                                          on_event=lambda k, n, who: self.skill_mgr.ui.emit(lambda: self._page_event(k, n, who)))
        self.link.page_handler = self.pages.receive
        self.habit_offer = None
        self._mood = {"since": time.time(), "late": "", "battery": False, "stretch": 0.0, "summary": "", "busy": False}
        self._ticks = 0
        orig = notelib.add

        def counted(text):                      # every note made here (said, the AI's, the notepad's) counts for the day
            n = orig(text)
            self.skill_mgr.ui.emit(lambda: self.did("note"))
            return n
        notelib.add = counted
        self.link.send_status.connect(lambda job, state, frac, msg: self.did("sent") if state == "done" else None)
        QTimer(self, interval=60_000, timeout=self._day_tick).start()
        QTimer.singleShot(20_000, self._day_tick)

    def routine_event(self, kind, **kw):
        """Unlocking and starting count for spotting habits ("you open Slack right after unlocking")."""
        if kind in ("unlock", "startup") and self.cfg.get("habit_watch") and hasattr(self, "habit_watch"):
            self.habit_watch.event(kind)
        return super().routine_event(kind, **kw)

    # ---------------------------------------------------------------- things done
    def did(self, kind, n=1):
        """Count something you did today: focus, focus_min, reminder, habit, note, todo, sent, dm."""
        if not hasattr(self, "day_log"):
            return
        hit = self.day_log.add(kind, n)
        if hit:
            days, coins, xp = hit
            pet_core.give(self.pet, self._pet_dev, coins)
            self._save_sync()
            self.add_xp(xp, wait=0)
            self.spawn("sparks", 14)
            self.effect("confetti")
            if not self.task_active and self.state in ("idle", "walk", "sit"):
                self.set_state("wave", 70)
            self.say(f"🔥 {days} days in a row! Here's {coins} coins. Keep it going!", 7)

    def day_summary(self, d=None):
        extra = []
        if (d or date.today()) == date.today():
            left = [r for r in self.reminders if datetime.fromtimestamp(r["due"]).date() == date.today() and r["due"] > time.time()]
            if left:
                extra.append(f"Still to come today: {len(left)} reminder{'s' * (len(left) != 1)}.")
        return self.day_log.summary(d, extra)

    # ---------------------------------------------------------------- once a minute
    def _day_tick(self):
        self._ticks += 1
        idle = float(self._idle() or 0)
        here = idle < 120
        if self.cfg.get("habit_watch") and not self._mood["busy"]:
            self._mood["busy"] = True

            def watch():
                try:
                    self.habit_watch.tick()
                finally:
                    self._mood["busy"] = False
            threading.Thread(target=watch, daemon=True).start()
        if self.pages.data:
            threading.Thread(target=self.pages.tick, daemon=True).start()
        if not here or self.quiet or self.task_active:
            if idle >= AWAY:
                self._mood["stretch"] = 0.0
            return
        if self.cfg.get("buddy_moods", True):
            self._moods()
        self._evening()
        self._offer_habit()

    def _moods(self):
        now = datetime.now()
        m = self._mood
        if self.day_log.seen() and 5 <= now.hour < 12:           # good morning
            bits = [random.choice(["Good morning! ☀️", "Morning! Ready for today?", "Hey, good morning!"])]
            s = self.day_log.streak()
            if s >= 2:
                bits.append(f"That's {s} days in a row. 🔥")
            left = [r for r in self.reminders if datetime.fromtimestamp(r["due"]).date() == date.today() and r["due"] > time.time()]
            if left:
                bits.append(f"You've got {len(left)} reminder{'s' * (len(left) != 1)} today.")
            self.set_state("wave", 70)
            return self.say(" ".join(bits), 7)
        late = now.hour >= LATE[0] or now.hour < LATE[1]
        night = (now.date() if now.hour >= 12 else date.fromordinal(now.date().toordinal() - 1)).isoformat()
        if late and m["late"] != night:
            m["late"] = night
            self.effect("sleep", 13)
            self.set_state("sit", 300)
            return self.say(random.choice(["🥱 It's getting late… don't stay up too long!", "*yawn* Bedtime soon?",
                                           "🥱 I'm getting sleepy. Are you?"]), 6)
        m["stretch"] += 60
        if m["stretch"] >= STRETCH:
            m["stretch"] = 0.0
            self.say(random.choice(["You've been at it for two hours. Stretch with me! 🙆", "Two hours straight! Time to stand up for a minute?",
                                    "Break time? Roll your shoulders, look out the window. I'll dance meanwhile!"]), 7)
            return QTimer.singleShot(1500, lambda: self.do_trick("dance", quiet=True))
        try:
            import psutil
            b = psutil.sensors_battery()
        except Exception:
            b = None
        if b and not b.power_plugged and b.percent <= 15:
            if not m["battery"]:
                m["battery"] = True
                self.set_state("alert", 60)
                return self.say(f"😟 Your battery's at {int(b.percent)}%. Can we plug in?", 7)
        elif b:
            m["battery"] = False

    def _evening(self):
        if not self.cfg.get("day_summary", True):
            return
        now = datetime.now()
        at = int(self.cfg.get("day_summary_at", 21 * 60))
        today = now.date().isoformat()
        if now.hour * 60 + now.minute < at or self._mood["summary"] == today or self.cfg.get("day_summary_seen") == today:
            return
        self._mood["summary"] = today
        self.cfg["day_summary_seen"] = today
        self._save_cfg(self.cfg)
        self.say("🌙 " + self.day_summary(), 14)

    # ---------------------------------------------------------------- habits → routines
    def _offer_habit(self):
        if not self.cfg.get("habit_watch") or datetime.now().hour < 9:
            return
        today = date.today().isoformat()
        if self.habit_watch.data.get("asked") == today:
            return
        ideas = self.habit_watch.suggestions()
        if not ideas:
            return
        self.habit_watch.asked_today(today)
        self.habit_offer = ideas[0]
        self.say(f"💡 {ideas[0]['text']} Say \"make it a routine\", or \"no thanks\".", 12)

    def make_habit_routine(self, s):
        """Turn a suggestion into a normal routine (Menu → Routines). Returns its name."""
        mod, ctx = self._mine("routines")
        if not mod:
            raise RuntimeError("the Routines skill is off")
        name, steps, trigger = hw.routine_for(s, self.apps or [])
        data = mod.load(ctx)
        base, k = name, 2
        while name in data:
            name, k = f"{base} {k}", k + 1
        data[name] = steps
        mod._save(ctx, data)
        if trigger:
            triggers.put(self._skill_data, name, triggers=[trigger])
        self.habit_watch.drop(s["key"])
        if self.habit_offer and self.habit_offer["key"] == s["key"]:
            self.habit_offer = None
        return name

    def no_habit(self, s):
        self.habit_watch.drop(s["key"])
        if self.habit_offer and self.habit_offer["key"] == s["key"]:
            self.habit_offer = None

    # ---------------------------------------------------------------- shared pages
    def _page_event(self, kind, note, who):
        title = notelib.title(note)
        if kind == "new":
            self.say(f"📒 {who} shared a page with you: \"{title}\". It's in your notepad.", 7)
            if self.cfg.get("notepad_popup", True) and hasattr(self, "show_notepad"):
                self.show_notepad(note["id"])
        elif kind == "changed":
            pad = getattr(self, "notepad", None)
            if pad is not None and pad.isVisible():
                pad._outside()
            self.say(f"📒 {who} wrote on \"{title}\".", 4, voice=False)
        elif kind == "left":
            self.say(f"📒 {who} stopped sharing \"{title}\". You still have your copy.", 6, voice=False)
