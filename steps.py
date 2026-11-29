"""One thing to do, from a sentence, without the chat: what a routine's steps are made of (skills/routines.py).
Runs on a background thread and returns what to say about it ("" if there's nothing to say), or None if it isn't understood.
"""
import re
import time
from datetime import date, datetime, timedelta

import apps as applib
from homeassist import INTENT as HA_INTENT
from tricks import parse_trick

OPEN = re.compile(r"^(?:open|launch|start|run|pull up)\s+(?:up\s+)?(?:the\s+|my\s+)?(.+?)(?:\s+app)?$", re.I)
MAX_WAIT = 60


class StepMixin:
    def ai_text(self, messages, temperature=None):
        """Ask the AI and wait for the whole answer (background threads only)."""
        out = []
        cfg = {**self.cfg, "_max_tokens": 4096}
        if temperature is not None:
            cfg["_temperature"] = float(temperature)
        self._stream_chat(cfg, messages, out.append)
        return re.sub(r"<think>.*?</think>", "", "".join(out), flags=re.S).strip()

    def reminders_on(self, day):
        """Today's or tomorrow's reminders, as one line."""
        start = datetime.combine(day, datetime.min.time()).timestamp()
        end = datetime.combine(day + timedelta(days=1), datetime.min.time()).timestamp()
        mine = sorted((r for r in list(self.reminders) if start <= r["due"] < end), key=lambda r: r["due"])
        when = "today" if day == date.today() else "tomorrow"
        if not mine:
            return f"⏰ No reminders {when}."
        return f"⏰ Reminders {when}: " + ", ".join(
            f"{r['text']} at {datetime.fromtimestamp(r['due']).strftime('%I:%M %p').lstrip('0')}" for r in mine) + "."

    def do_step(self, text, phone=False, skip=("routines",)):
        from skills import SkillContext
        t = text.strip().strip(".!? ")
        m = re.match(r"^say\s+(.+)$", t, re.I)
        if m:
            return m.group(1)
        m = re.match(r"^wait\s+(?:for\s+)?(\d+)\s*(?:s|secs?|seconds?)$", t, re.I)
        if m:
            time.sleep(min(int(m.group(1)), MAX_WAIT))
            return ""
        if re.fullmatch(r"(?:what are |read |show )?(?:me )?(?:my |today'?s |the )*reminders(?: for)?(?: today)?", t, re.I):
            return self.reminders_on(date.today())
        if re.fullmatch(r"(?:what are |read |show )?(?:me )?(?:my |the )*(?:tomorrow'?s reminders|reminders (?:for )?tomorrow)", t, re.I):
            return self.reminders_on(date.today() + timedelta(days=1))
        t = re.sub(r"^(?:my |the )?(to-?do|to do|shopping|grocery) list$", r"what's on my \1 list", t, flags=re.I)

        found = [(sk, m) for sk, m in self.skill_mgr.candidates(t) if sk.key not in skip]
        found.sort(key=lambda f: not f[0].first)
        if phone:
            found = found[:1] if found and found[0][0].key in self.phone_skills() else []
        elif not (found and found[0][0].first) and self.ha.ready() and HA_INTENT.search(t):
            r = self.ha.handle(t)
            if r:
                return "🏠 " + r
        for sk, m in found:
            r = sk.module.run(t, m, SkillContext(self.skill_mgr, sk, phone=phone, auto=True))
            if r:
                return str(r)
        if phone:                # the rest acts on the PC itself
            return None
        trick = parse_trick(t)
        if trick:
            self.skill_mgr.ui.emit(lambda: self.do_trick(trick, quiet=True))
            return ""
        m = OPEN.match(t)
        app = applib.find_app(m.group(1), self.apps) if m and self.apps else None
        if app:
            applib.launch(app)
            return f"Opened {app['name']}."
        return None
