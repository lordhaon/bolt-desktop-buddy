"""Habits: counts, goals and streaks. No Qt. Saved in skills/data/habits.json:
  {name: {"goal": 8, "per": "day" | "week", "log": {"2026-11-28": 3}, "xp": {"2026-11-28": 3}}}
"xp" is how many already paid out that day, so undoing and logging again doesn't pay twice.
"""
import json
import os
import re
import threading
from datetime import date, timedelta

XP_EACH, XP_GOAL, XP_PER_DAY = 2, 5, 8           # per log, for reaching the goal, and how many logs of one habit pay per day
KEEP_DAYS, MAX_HABITS, MAX_COUNT = 800, 40, 1000
EMOJI = (("water", "💧"), ("work", "💪"), ("exercis", "💪"), ("gym", "💪"), ("walk", "🚶"), ("run", "🏃"), ("read", "📚"), ("meditat", "🧘"),
         ("vitamin", "💊"), ("medic", "💊"), ("stretch", "🤸"), ("sleep", "😴"), ("journal", "📓"), ("stud", "📖"), ("practic", "🎵"),
         ("teeth", "🪥"), ("dog", "🐶"), ("cat", "🐱"), ("clean", "🧹"), ("code", "💻"), ("draw", "🎨"), ("cook", "🍳"))
# said like this, these work without setting anything up first: name, goal, what you'd say
READY = (("water", 8, r"(?:drank|had|drunk)(?: some| more|(?: an?| another| my)?(?: glass| cup| bottle)?(?: of)?)? water|(?:drank|had) (?P<n>\w+) (?:more )?(?:glasses|cups|bottles) of water"),
         ("workout", 1, r"worked out|exercised|went to the gym|did (?:a|my) work ?out"),
         ("walk", 1, r"went (?:for|on) a walk|took a walk"),
         ("reading", 1, r"did (?:my|some) reading|read (?:a book|my book|some|for a while)"),
         ("meditation", 1, r"meditated|did my meditation"),
         ("vitamins", 1, r"took my vitamins?"),
         ("stretching", 1, r"stretched|did my stretch(?:es|ing)"),
         ("journal", 1, r"wrote in my journal|journaled"))
NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())} | {"a": 1, "an": 1, "another": 1}
PAST = {"ran": "run", "took": "tak", "drank": "drink", "drunk": "drink", "ate": "eat", "wrote": "writ", "slept": "sleep", "did": "do", "went": "go",
        "made": "mak", "got": "get", "swam": "swim", "rode": "rid", "fed": "feed", "sang": "sing", "drew": "draw", "cleaned": "clean", "had": "hav"}
SMALL = set("i my the a an some to for of at in on and just today have has ve did do it up out again".split())
_lock = threading.RLock()


def number(s):
    s = (s or "").lower()
    return int(s) if s.isdigit() else NUMBERS.get(s)


def emoji(name):
    return next((e for k, e in EMOJI if k in name), "✅")


def norm(s):
    s = re.sub(r"[\"“”'‘’.!?,:]+", "", s.lower())
    return re.sub(r"^(?:(?:my|the|a|an)\s+)+", "", re.sub(r"\s+", " ", s).strip())


def stem(w):
    if w in PAST:
        return PAST[w]
    for end in ("ings", "ing", "ied", "ies", "ed", "es", "s"):
        if w.endswith(end) and len(w) - len(end) >= 3:
            w = w[:-len(end)]
            break
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "lse":
        w = w[:-1]                               # "jogging", "planned"
    return w[:-1] if len(w) > 3 and w[-1] in "ey" else w


def stems(s):
    return frozenset(stem(w) for w in re.findall(r"[a-z]+", s.lower()) if w not in SMALL)


class Habits:
    def __init__(self, path):
        self.path = path
        self.h = {}
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            for k, v in d.items():
                self.h[k] = {"goal": max(1, min(50, int(v["goal"]))), "per": "week" if v.get("per") == "week" else "day",
                             "log": {a: int(b) for a, b in (v.get("log") or {}).items()}, "xp": {a: int(b) for a, b in (v.get("xp") or {}).items()}}
        except FileNotFoundError:
            pass
        except Exception as e:
            print("habits file unreadable, keeping a copy:", e)
            try:
                os.replace(path, path.with_suffix(".bad"))
            except OSError:
                pass

    def save(self):
        old = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
        for v in self.h.values():
            v["log"] = {d: n for d, n in v["log"].items() if d >= old and n}
            v["xp"] = {d: n for d, n in v["xp"].items() if d >= (date.today() - timedelta(days=10)).isoformat()}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.h, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    # ------------------------------------------------------------ looking things up
    def find(self, name):
        n = norm(re.sub(r"\s+habit$", "", norm(name)))
        if n in self.h:
            return n
        st = stems(n)
        same = [k for k in self.h if st and stems(k) == st]
        if len(same) == 1:
            return same[0]
        part = [k for k in self.h if st and (st <= stems(k) or stems(k) <= st)]
        return part[0] if len(part) == 1 and len(n) > 2 else None

    def count(self, k, day=None):
        """How many in that day's period."""
        h, day = self.h[k], day or date.today()
        if h["per"] == "day":
            return h["log"].get(day.isoformat(), 0)
        mon = day - timedelta(days=day.weekday())
        return sum(h["log"].get((mon + timedelta(days=i)).isoformat(), 0) for i in range(7))

    def met(self, k, day=None):
        return self.count(k, day) >= self.h[k]["goal"]

    def streak(self, k, today=None):
        """Days (or weeks) in a row. Today counts once it's done, and doesn't break it until it's over."""
        step = timedelta(days=1 if self.h[k]["per"] == "day" else 7)
        d, n = today or date.today(), 0
        if not self.met(k, d):
            d -= step
        while n < KEEP_DAYS and self.met(k, d):
            n += 1
            d -= step
        return n

    def best(self, k):
        h = self.h[k]
        days = sorted(date.fromisoformat(d) for d, n in h["log"].items() if n)
        step = timedelta(days=1 if h["per"] == "day" else 7)
        if h["per"] == "week":
            days = sorted({d - timedelta(days=d.weekday()) for d in days})
        top = run = 0
        last = None
        for d in days:
            if not self.met(k, d):
                continue
            run = run + 1 if last and d - last == step else 1
            last, top = d, max(top, run)
        return top

    def line(self, k):
        h, n = self.h[k], self.count(k)
        s = self.streak(k)
        unit = "day" if h["per"] == "day" else "week"
        return (f"{emoji(k)} {k} {n}/{h['goal']}" + (" this week" if unit == "week" else "") + (" ✓" if n >= h["goal"] else "")
                + (f", {s} {unit} streak" if s > 1 else ""))

    # ------------------------------------------------------------ changing things
    def add(self, name, goal=1, per="day"):
        n = norm(name)
        if not n or len(n) > 40 or (n not in self.h and len(self.h) >= MAX_HABITS):
            return None
        self.h.setdefault(n, {"goal": 1, "per": "day", "log": {}, "xp": {}}).update(goal=max(1, min(50, goal)), per=per)
        return n

    def log(self, k, n=1, day=None):
        """Returns (count now, XP earned, reached the goal just now)."""
        h, today = self.h[k], date.today()
        day = day or today
        was = self.count(k, day)
        d = day.isoformat()
        h["log"][d] = max(0, min(MAX_COUNT, h["log"].get(d, 0) + n))
        now = self.count(k, day)
        xp = 0
        if day == today and n > 0:
            paid = h["xp"].get(d, 0)
            worth = min(h["log"][d], h["goal"], XP_PER_DAY)
            xp = max(0, worth - paid) * XP_EACH
            if was < h["goal"] <= now and not h["xp"].get(d + "g"):
                xp += XP_GOAL
                h["xp"][d + "g"] = 1
            h["xp"][d] = max(paid, worth)
        return now, xp, was < h["goal"] <= now
