"""Habits: "I drank water", "I worked out". Daily or weekly goals and streaks; each one earns XP (habits_core.py)."""
import re
from datetime import date, timedelta

import habits_core as core
from skills import clean

NAME = "Habits"
DESCRIPTION = "Counts your habits, with goals and streaks. Logging them earns XP."
EXAMPLES = ["I drank water", "I worked out", "track reading every day", "track workouts 3 times a week", "log reading", "how are my habits",
            "what's my water streak", "set my water goal to 6", "undo water", "stop tracking water"]
PATTERN = re.compile(r"\b(?:i|i'?ve|log|track(?:ing)?|habits?|streaks?|goal|undo|done|check off|mark|how (?:much|many)|\+\s?\d)\b|\+\d", re.I)
PRIORITY = 18
FIRST = True                     # asked before anything else, so wanted() has to be sure

TIMES = r"(?P<n>\d+|once|twice|one|two|three|four|five|six|seven|eight|nine|ten)(?:\s+(?:times?|x|glasses|cups))?"
EVERY = re.compile(rf"\s+(?:{TIMES}\s+(?:an?|per|every|each)\s+(?P<per>day|week)|(?P<each>every ?day|daily|each day|every week|weekly|each week)(?:\s+{TIMES.replace('?P<n>', '?P<m>')})?)$", re.I)
TRACK = re.compile(r"^(?:(?:start\s+)?track(?:ing)?|(?:add|create|make|new)\s+(?:a\s+)?(?:new\s+)?habit\s*(?:called|named|for|to|:)?)\s+(?:my\s+)?(.+)$", re.I)
UNTRACK = re.compile(r"^(?:stop tracking|untrack|(?:delete|remove|forget)\s+(?:my\s+|the\s+)?(?=.+habit$))\s*(?:my\s+)?(.+?)(?:\s+habit)?$", re.I)
GOAL = re.compile(r"^(?:set|change|make)\s+(?:my\s+|the\s+)?(.+?)\s+goal\s+(?:to\s+)?(?P<n>\d+|[a-z]+)(?:\s+(?:times?|glasses|cups))?(?:\s+(?:an?|per)\s+(?P<per>day|week))?$", re.I)
LIST = re.compile(r"^(?:(?:how are|what are|show(?: me)?|list|read|check)\s+)?my habits(?: going| doing| today| looking)?$|^habits$|^how am i doing (?:on|with) my habits$", re.I)
STREAK = re.compile(r"^(?:what'?s|what is|how long is|how'?s)\s+my\s+(.+?)\s+streak$", re.I)
HOW = re.compile(r"^how (?:much|many)(?: (?:glasses|cups|times)(?: of)?)?\s*(.*?)\s*(?:did|have)\s+i\s+(?:drink|drunk|drank|had|have|do|done|log(?:ged)?|work(?:ed)? out|.+?)(?:\s+today|\s+this week|\s+so far)*$", re.I)
UNDO = re.compile(r"^(?:undo|unlog|take (?:one|back)(?: off)?|remove one)\s+(?:my\s+|the\s+|from\s+)?(.+?)(?:\s+habit)?$", re.I)
LOG = re.compile(r"^(?:log|check off|mark off|tick off)\s+(?:my\s+)?(?:(?P<n>\d+|one|two|three|four|five|six)\s+)?(.+?)$|^\+\s?(?P<p>\d+)\s+(.+)$|"
                 r"^mark\s+(?:my\s+)?(.+?)\s+(?:as\s+)?done$|^(?:i'?m\s+)?done with\s+(?:my\s+)?(.+)$", re.I)
SAID = re.compile(r"^(?:i|i'?ve|i have)\s+(?:just\s+|already\s+|finally\s+)?(.+?)$", re.I)
WHEN = re.compile(r"\s+(?:(?P<y>yesterday)|today|this (?:morning|afternoon|evening)|tonight|just now|already|again)$", re.I)


def _t(text):
    return clean(text).strip().rstrip(".!?").strip()


def _load(ctx):
    return core.Habits(ctx.data_dir / "habits.json")


def _when(t):
    day = date.today()
    while True:
        m = WHEN.search(t)
        if not m:
            return t, day
        if m.group("y"):
            day = date.today() - timedelta(days=1)
        t = t[:m.start()]


def understand(text, hs):
    """What's being asked: (what, ...) or None."""
    t = _t(text)
    if len(t) > 120:
        return None
    if LIST.match(t):
        return ("list",)
    m = GOAL.match(t)
    if m and core.number(m.group("n")) and hs.find(m.group(1)):
        return ("goal", hs.find(m.group(1)), core.number(m.group("n")), m.group("per"))
    m = UNTRACK.match(t)
    if m and hs.find(m.group(1)):
        return ("drop", hs.find(m.group(1)))
    m = STREAK.match(t)
    if m and hs.find(m.group(1)):
        return ("streak", hs.find(m.group(1)))
    m = UNDO.match(t)
    if m and hs.find(m.group(1)):
        return ("log", hs.find(m.group(1)), -1, date.today())
    m = TRACK.match(t)
    if m:
        name, goal, per = m.group(1), 1, "day"
        e = EVERY.search(name)
        habit = re.search(r"\bhabit\b", t, re.I)
        if e:
            name = name[:e.start()]
            word = (e.group("n") or e.group("m") or "").lower()
            goal = {"once": 1, "twice": 2}.get(word) or core.number(word) or 1
            per = "week" if (e.group("per") or e.group("each") or "").lower().find("week") >= 0 else "day"
        name = core.norm(re.sub(r"\s+habit$", "", name, flags=re.I))
        ready = next((r for r in core.READY if core.stems(r[0]) == core.stems(name)), None)
        if name and len(name) <= 40 and (e or habit or ready or hs.find(name)):      # "track my package" isn't one
            return ("track", ready[0] if ready else name, goal if e or not ready else ready[1], per)
    t2, day = _when(t)
    m = LOG.match(t2)
    if m:
        name = next((g for g in (m.group(2), m.group(4), m.group(5), m.group(6)) if g), "")
        k = hs.find(name)
        if k:
            return ("log", k, core.number(m.group("n") or m.group("p")) or 1, day)
    m = SAID.match(t2)
    if m:
        for name, goal, pat in core.READY:
            r = re.fullmatch(pat, m.group(1), re.I)
            if r:
                n = core.number(r.groupdict().get("n")) if r.groupdict().get("n") else 1
                if n:
                    return ("log", hs.find(name) or name, n, day)
        words = re.sub(r"^(?:did|done|finished|completed)\s+(?:my\s+|the\s+|some\s+)?", "", m.group(1), flags=re.I)
        st = core.stems(words)
        k = next((k for k in hs.h if st and core.stems(k) == st), None)
        if k:
            return ("log", k, 1, day)
    m = re.match(r"^did i (.+)$", t2, re.I)
    if m:
        st = core.stems(m.group(1))
        k = next((k for k in hs.h if st and (core.stems(k) == st or any(n == k and core.stems(x) & st for n, _, x in core.READY))), None)
        if k:
            return ("show", k)
    m = HOW.match(t)
    if m:
        k = hs.find(m.group(1)) if m.group(1) else None
        if k:
            return ("show", k)
    return None


def wanted(text, match, ctx):
    with core._lock:
        return understand(text, _load(ctx)) is not None


def praise(hs, k, now, reached):
    h = hs.h[k]
    s = hs.streak(k)
    unit = "day" if h["per"] == "day" else "week"
    if reached:
        return f"{core.emoji(k)} {k.capitalize()}: goal reached!" + (f" That's {s} {unit}s in a row. 🔥" if s > 1 else "")
    return f"{core.emoji(k)} {k.capitalize()}: {now} of {h['goal']} {'today' if unit == 'day' else 'this week'}." if now < h["goal"] \
        else f"{core.emoji(k)} {k.capitalize()}: {now} {'today' if unit == 'day' else 'this week'}. Above and beyond!"


def run(text, match, ctx):
    with core._lock:
        hs = _load(ctx)
        u = understand(text, hs)
        if not u:
            return None
        what = u[0]
        if what == "list":
            if not hs.h:
                return "No habits yet. Say \"I drank water\" or \"track reading every day\"."
            return "\n".join(hs.line(k) for k in hs.h)
        if what == "track":
            k = hs.add(*u[1:])
            if not k:
                return "I can't add that one. Use a short name (and I can keep 40 at most)."
            hs.save()
            g = u[2]
            return f"{core.emoji(k)} Tracking {k}: {'once' if g == 1 else f'{g} times'} a {u[3]}. Say \"log {k}\" when you've done it."
        k = u[1]
        if what == "goal":
            hs.add(k, u[2], u[3] or hs.h[k]["per"])
            hs.save()
            return f"{core.emoji(k)} Your {k} goal is {hs.h[k]['goal']} a {hs.h[k]['per']} now."
        if what == "drop":
            def drop():
                with core._lock:
                    h = _load(ctx)
                    h.h.pop(k, None)
                    h.save()
                return f"🗑️ Okay, I'm not tracking {k} any more."
            return ctx.confirm(f"🗑️ Stop tracking {k}? Its history goes too.", drop)
        if what == "streak":
            s, b, unit = hs.streak(k), hs.best(k), hs.h[k]["per"]
            return f"{core.emoji(k)} {k.capitalize()}: {s} {unit}{'s' * (s != 1)} in a row. Best: {b}."
        if what == "show":
            return hs.line(k) + "."
        n, day = u[2], u[3]
        new = k not in hs.h
        if new and not hs.add(k, next((g for r, g, _ in core.READY if r == k), 1)):
            return "I'm already tracking 40 habits. Stop one first."
        now, xp, reached = hs.log(k, max(-1, min(20, n)), day)
        hs.save()
        if n < 0:
            return f"↩️ {k.capitalize()}: back to {now}."
        out = praise(hs, k, now, reached) if day == date.today() else f"{core.emoji(k)} Added to yesterday: {k} {now}/{hs.h[k]['goal']}."
        if new:
            out += f" (New habit, {hs.h[k]['goal']} a day. Change it with \"set my {k} goal to …\".)"
    if n > 0 and hasattr(ctx.bot, "did"):
        ctx.on_ui(lambda: ctx.bot.did("habit"))
    if xp:
        ctx.on_ui(lambda: ctx.bot.add_xp(xp))
        out += f" +{xp} XP"
    return out
