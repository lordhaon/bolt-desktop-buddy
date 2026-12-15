"""To-dos that level Bolt up: tick one off and he earns XP by its size, the same on every device (sync_core.py).

    ⚡ quick +10    🔧 normal +20    💪 big +35    🏔️ huge +70

Only real doing counts: a to-do pays once, and only if it was on the list for a couple of minutes first. Reminders you
tick off (pet_game.py), habits (skills/habits.py) and focus sessions (focus_mode.py) pay XP too. Say:
    "add call the plumber to my to-do list"        "add a big to-do: edit the video"
    "I did call the plumber" / "done with the video" / "tick off the plumber"
    "what's on my to-do list"                       "remove the plumber from my to-do list"
Or use Menu → To-dos. Their XP goes into the shared pet (pet_core.py), so it levels him up on your phone too.
"""
import re
import time
from datetime import datetime

import sync_core

SIZE_WORDS = {"quick": "quick", "small": "quick", "little": "quick", "easy": "quick", "normal": "normal", "medium": "normal",
              "big": "big", "large": "big", "hard": "big", "huge": "huge", "giant": "huge", "massive": "huge"}
_SIZE = r"(quick|small|little|easy|normal|medium|big|large|hard|huge|giant|massive)"
_LIST = r"(?:to-?\s?do|todo|task)s?(?:\s+list)?"
ADD_SIZED = re.compile(rf"^(?:please\s+)?add\s+(?:a|an)\s+(?:{_SIZE}\s+)?(?:to-?\s?do|todo|task)\s*[:,-]?\s+(.{{2,}}?)\W*$", re.I)
ADD_TO = re.compile(rf"^(?:please\s+)?(?:add|put)\s+(.{{2,}}?)\s+(?:to|on)\s+(?:my\s+|the\s+)?{_LIST}"
                    rf"(?:\s+as\s+(?:a\s+|an\s+)?{_SIZE}(?:\s+one|\s+task|\s+to-?do)?)?\W*$", re.I)
DONE = re.compile(r"^(?:i\s+(?:just\s+)?(?:did|finished|completed|done)|(?:i'?m\s+)?(?:all\s+)?done\s+(?:with\s+)?|finished\s+|completed\s+"
                  r"|(?:tick|check|cross)\s+off\s+|(?:tick|check|cross)\s+|mark\s+)\s*(.{2,}?)"
                  rf"(?:\s+(?:as\s+)?done|\s+off(?:\s+(?:my\s+|the\s+)?{_LIST})?)?\W*$", re.I)
REMOVE = re.compile(rf"^(?:please\s+)?(?:remove|delete|take)\s+(.{{2,}}?)\s+(?:off|from)\s+(?:my\s+|the\s+)?{_LIST}\W*$", re.I)
SHOW = re.compile(rf"^(?:what'?s|what\s+is|read|show|tell\s+me|list)\s+(?:on\s+)?(?:me\s+)?(?:my|the)\s+{_LIST}\W*$"
                  rf"|^(?:my\s+)?{_LIST}\W*$|^what\s+(?:do\s+i|should\s+i|have\s+i\s+got\s+to)\s+(?:need\s+to\s+)?do(?:\s+today)?\W*$", re.I)
CLEAR = re.compile(rf"^(?:clear|empty|delete|erase)\s+(?:my\s+|the\s+)?{_LIST}\W*$", re.I)
LEVEL = re.compile(r"^what\s+level\s+(?:am\s+i|are\s+you|are\s+we)(?:\s+on)?\W*$|^how\s+much\s+xp\b.*$", re.I)
CHEERS = ["Nice work!", "Boom, done!", "Look at you go!", "Another one down!", "That's how it's done!"]


def now_ms():
    return int(time.time() * 1000)


def today_start():
    return int(datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)


def size_line(z):
    return f"{sync_core.SIZE_ICONS[z]} {z} +{sync_core.SIZES[z]} XP"


class TodosMixin:
    """Needs init_sharing and init_pet first."""

    def init_todos(self, data_dir):
        """Moves an old "to-do" list (skills/data/lists.json) over to the to-dos, once."""
        import json
        import os
        p = data_dir / "lists.json"
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            old = (data.get("lists") or {}).pop("to-do", None)
        except (OSError, ValueError, AttributeError):
            return
        if not isinstance(old, list):
            return
        made = now_ms() - sync_core.TODO_MIN_AGE           # they've been waiting a while already
        for i, item in enumerate(old):
            sync_core.add_todo(self.sync_state, str(item), made + i)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
        self.todos_saved()

    def todos_saved(self):
        self._save_sync()
        if self.sharing:
            self.sync_soon()
        page = getattr(self, "_todos_page", None)
        if page is not None:
            page()

    # ------------------------------------------------------------ doing them
    def add_todo(self, text, size="normal"):
        k = sync_core.add_todo(self.sync_state, text, now_ms(), size)
        if k:
            self.todos_saved()
        return k

    def tick_todo(self, k):
        """Tick one off: XP, a cheer, and it counts for today. Returns what he says."""
        t = next((t for t in sync_core.todos(self.sync_state) if t["id"] == k), None)
        if t is None or t["d"]:
            return ""
        xp = sync_core.tick_todo(self.sync_state, k, now_ms())
        self.todos_saved()
        self.did("todo")
        self.effect("sparkle")
        if xp:
            self.add_xp(xp, wait=4)
            self.spawn("sparks", 10 if xp < 35 else 18)
            if xp >= 35:
                self.effect("confetti")
            if not self.task_active and self.state in ("idle", "walk", "sit"):
                self.set_state("wave", 50)
            level, into, need, _ = self.pet_status()
            return f"✅ {t['t']}. {sync_core.SIZE_ICONS[t['z']]} +{xp} XP! {__import__('random').choice(CHEERS)} (level {level}: {into}/{need})"
        if t["p"]:
            return f"✅ {t['t']}, done again. (It already paid its XP.)"
        return f"✅ {t['t']}, done! No XP for ones added just now, though: they're for doing, not typing."

    def todo_summary(self):
        n, xp = sync_core.done_since(self.sync_state, today_start())
        open_ = [t for t in sync_core.todos(self.sync_state) if not t["d"]]
        return n, xp, open_

    # ------------------------------------------------------------ what you say
    def todo_command(self, text):
        """To-do phrases. Returns his answer, or None if it isn't one (or "I did …" matches no to-do)."""
        t = text.strip()
        m = ADD_SIZED.match(t)
        if m:
            return self._todo_add(m.group(2), SIZE_WORDS.get((m.group(1) or "").lower(), "normal"))
        m = ADD_TO.match(t)
        if m:
            return self._todo_add(m.group(1), SIZE_WORDS.get((m.group(2) or "").lower(), "normal"))
        if SHOW.match(t):
            n, xp, open_ = self.todo_summary()
            if not open_:
                return ("🎉 Nothing left to do! " if n else "Your to-do list is empty. ") + \
                    (f"You ticked off {n} today for +{xp} XP." if n else "Say \"add call the plumber to my to-do list\".")
            lines = [f"• {sync_core.SIZE_ICONS[o['z']]} {o['t']}" for o in open_[:20]]
            more = f"\n…and {len(open_) - 20} more in Menu → To-dos." if len(open_) > 20 else ""
            today = f"\nDone today: {n} (+{xp} XP)." if n else ""
            return "✅ Your to-dos:\n" + "\n".join(lines) + more + today
        if CLEAR.match(t):
            return "Tick them off or remove them in Menu → To-dos."
        if LEVEL.match(t):
            level, into, need, coins = self.pet_status()
            n, xp, _ = self.todo_summary()
            return f"⭐ Level {level}: {into}/{need} XP to the next one, and {coins} coins." + \
                (f" Today's to-dos gave {xp} XP." if xp else " Tick off a to-do to earn more!")
        m = REMOVE.match(t)
        if m:
            hits = sync_core.find_todos(self.sync_state, m.group(1))
            if not hits:
                return f"\"{m.group(1)}\" isn't on your to-do list."
            if len(hits) > 1:
                return "That matches " + ", ".join(f"\"{h['t']}\"" for h in hits[:4]) + ". Which one?"
            sync_core.remove_todo(self.sync_state, hits[0]["id"], now_ms())
            self.todos_saved()
            return f"🗑️ Took \"{hits[0]['t']}\" off your to-do list."
        m = DONE.match(t)
        if m:
            about = re.sub(r"^(?:with|the|my)\s+", "", m.group(1).strip(), flags=re.I)
            hits = sync_core.find_todos(self.sync_state, about)
            if len(hits) == 1:
                return self.tick_todo(hits[0]["id"])
            if len(hits) > 1:
                return "Which one? " + ", ".join(f"\"{h['t']}\"" for h in hits[:4]) + "."
        return None

    def _todo_add(self, what, size):
        what = what.strip(" .!\"'")
        if self.add_todo(what, size):
            return f"📝 Added \"{what}\" to your to-dos ({size_line(size)}). Tick it off when it's done!"
        return f"\"{what}\" is already on your to-do list."
