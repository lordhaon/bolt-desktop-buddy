"""
Reminder parsing. Understands everyday phrasing, e.g.
  remind me in 10 minutes to stretch        remind me to call mom at 5pm
  set a reminder for half an hour           remind me tomorrow at 9am about the dentist
  remind me at 3:30 pm: take out the trash  in 2 hours remind me to check the oven
  remind me every day at 9am to take my meds   remind me every monday at 6pm to take out the bins
  /remind 10m stretch    /remind 1h30m laundry    /remind 15:00 meeting
"""
import difflib
import re
from datetime import datetime, timedelta

UNITS = {"h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600,
         "m": 60, "min": 60, "mins": 60, "minute": 60, "minutes": 60,
         "s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1}
UNIT_RE = r"(?:hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)"
NUM_RE = r"(?:\d+(?:\.\d+)?|an?|one|two|three|four|five|ten|fifteen|twenty|thirty|forty-five|half an?)"
WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10,
         "fifteen": 15, "twenty": 20, "thirty": 30, "forty-five": 45}

DURATION = rf"{NUM_RE}\s*{UNIT_RE}(?:\s*(?:and\s+)?\d+\s*{UNIT_RE})?"
CLOCK = r"(?:\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)|\d{1,2}:\d{2}|noon|midnight)"
TIME_PATTERNS = [
    re.compile(rf"\b(?:in|for|after)\s+(?P<dur>{DURATION})\b", re.I),
    re.compile(rf"\b(?P<tom1>tomorrow\s+)?(?:at\s+)?(?P<clock>{CLOCK})(?P<tom2>\s+tomorrow)?(?!\w)(?!:\d)", re.I),
    re.compile(r"\b(?P<tom1>tomorrow\s+)?at\s+(?P<bare>\d{1,2})(?P<tom2>\s+tomorrow)?\b", re.I),
]
LEAD = re.compile(r"^(?:(?:hey|ok|okay|yo)\s+\w+[,!]?\s+)?(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+)?"
                  r"(?:please\s+)?(?:(?:set|make|create|add|put|start)\s+(?:me\s+)?(?:(?:a|an|the|one|up)\s+)?"
                  r"(?:reminder|alarm|timer)|remind(?:\s+me)?|reminder|alarm|timer)\b", re.I)

# common misspellings: anything close to "remind"/"reminder" that isn't a real different word
_REAL_WORDS = {"remember", "remembered", "remembering", "reminded", "reminding", "remain", "remains",
               "remained", "remake", "remix", "remove", "rewind", "rescind"}


def fix_typos(text):
    def fix(m):
        w = m.group(0)
        lw = w.lower()
        if lw in _REAL_WORDS or lw in ("remind", "reminder", "reminders", "alarm", "timer"):
            return w
        for good in ("reminder", "remind", "alarm", "timer"):
            if lw[0] == good[0] and difflib.SequenceMatcher(None, lw, good).ratio() >= 0.8:
                return good
        return w
    text = re.sub(r"[A-Za-z]{5,11}", fix, text)
    return re.sub(r"\breminder\s+me\b", "remind me", text, flags=re.I)


def parse_duration(s):
    s = s.lower().strip()
    s = re.sub(r"half an? hour", "30 minutes", s)
    s = re.sub(r"\band\b", " ", s)
    total, pos = 0.0, 0
    for m in re.finditer(rf"(\d+(?:\.\d+)?|an?|one|two|three|four|five|ten|fifteen|twenty|thirty|forty-five)\s*({UNIT_RE})(?![a-z])", s):
        if s[pos:m.start()].strip():
            return None
        n = WORDS.get(m.group(1))
        total += (n if n is not None else float(m.group(1))) * UNITS[m.group(2)]
        pos = m.end()
    if s[pos:].strip() or total <= 0:
        return None
    return timedelta(seconds=total)


def parse_clock(s, tomorrow=False, now=None):
    now = now or datetime.now()
    s = s.lower().replace(".", "").replace(" ", "")
    if s == "noon":
        h, mi, ap = 12, 0, None
    elif s == "midnight":
        h, mi, ap = 0, 0, None
    else:
        m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(am|pm)?", s)
        if not m:
            return None
        h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        if h > 23 or mi > 59 or (ap and h > 12):
            return None
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
    base = now + timedelta(days=1) if tomorrow else now

    def at(hour):
        d = base.replace(hour=hour, minute=mi, second=0, microsecond=0)
        if d <= now and not tomorrow:
            d += timedelta(days=1)
        return d

    if ap is None and s not in ("noon", "midnight") and 1 <= h <= 12:
        # "at 5" / "5:30" with no am/pm: whichever of 5am / 5pm comes next
        return min(at(h % 12), at(h % 12 + 12))
    return at(h)


def parse_when(s, now=None):
    """Bare time spec, for /remind: '10m', '1h30m', '90' (minutes), '3:30pm', '15:00', 'noon'."""
    now = now or datetime.now()
    t = s.strip().lower()
    if re.fullmatch(r"\d+(\.\d+)?", t):
        return now + timedelta(minutes=float(t))
    d = parse_duration(t)
    if d:
        return now + d
    tomorrow = "tomorrow" in t
    t = re.sub(r"\btomorrow\b|\bat\b", "", t).strip()
    return parse_clock(t, tomorrow, now) if t else None


DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
REPEATS = [  # (pattern, repeat kind, default time if none given)
    (re.compile(r"\bevery\s+morning\b", re.I), "daily", "9:00am"),
    (re.compile(r"\bevery\s+(?:evening|afternoon)\b", re.I), "daily", "6:00pm"),
    (re.compile(r"\bevery\s+night\b|\bnightly\b", re.I), "daily", "9:00pm"),
    (re.compile(r"\b(?:every\s+weekday|on\s+weekdays|weekdays)\b", re.I), "weekdays", None),
    (re.compile(r"\b(?:every|on|each)\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?\b", re.I),
     "weekly", None),
    (re.compile(r"\b(?:every\s*day|everyday|daily|each\s+day)\b", re.I), "daily", None),
]


def repeat_matches(d, repeat):
    if repeat == "weekdays":
        return d.weekday() < 5
    if repeat and repeat.startswith("weekly:"):
        return d.weekday() == int(repeat.split(":")[1])
    return True


def next_due(due, repeat, now=None):
    """Next time a repeating reminder should fire, strictly after now (keeps the same clock time)."""
    now = now or datetime.now()
    d = due
    while d <= now or not repeat_matches(d, repeat):
        d += timedelta(days=1)
    return d


def describe_repeat(repeat):
    if not repeat:
        return ""
    if repeat == "daily":
        return "every day"
    if repeat == "weekdays":
        return "every weekday"
    if repeat.startswith("weekly:"):
        return "every " + DAYS[int(repeat.split(":")[1])].title()
    return repeat


def _clean_what(what):
    what = re.sub(r"\btomorrow\b", "", what, flags=re.I)
    prev = None
    while prev != what:  # peel off leftover "for", "to", ":" ... at the start
        prev = what
        what = re.sub(r"^\W*(?:to|that|about|of|for|at)\b\s*|^[\s:,\-]+", "", what.strip(), flags=re.I)
    what = re.sub(r"\s+(?:to|that|about|at)\s*$", "", what, flags=re.I).strip(" :,-")
    return (what[:1].upper() + what[1:]) if what else "This is your reminder!"


def parse_reminder(text, now=None):
    """Natural-language reminder -> (due, what, repeat) / "unparsed" / None if it isn't a reminder request.
    repeat is None, "daily", "weekdays" or "weekly:<0-6>"."""
    now = now or datetime.now()
    raw = fix_typos(text.strip().rstrip(".!?"))
    lead = LEAD.search(raw)
    if not lead:
        m = re.match(rf"^(?:in|after)\s+({DURATION})[,\s]+remind\s+me\b", raw, re.I)  # "in 2 hours remind me to..."
        if not m:
            return None
        rest = "in " + m.group(1) + " " + raw[m.end():]
    else:
        rest = raw[lead.end():]

    # ---- repeating: "every day at 9am", "every monday at 6pm", "every morning"
    for pat, kind, default_time in REPEATS:
        rm = pat.search(rest)
        if not rm:
            continue
        repeat = f"weekly:{DAYS.index(rm.group(1).lower())}" if kind == "weekly" else kind
        rest2 = rest[:rm.start()] + " " + rest[rm.end():]
        clock, span = None, None
        for tp in TIME_PATTERNS[1:]:
            cm = tp.search(rest2)
            if cm and (cm.group("clock") if "clock" in tp.groupindex else cm.group("bare")):
                clock = cm.group("clock") if "clock" in tp.groupindex else cm.group("bare")
                span = cm.span()
                break
        clock = clock or default_time
        if not clock:
            return "unparsed"
        first = parse_clock(clock, False, now)
        if not first:
            return "unparsed"
        first = first.replace(year=now.year, month=now.month, day=now.day)
        due = next_due(first, repeat, now)
        what = rest2[:span[0]] + " " + rest2[span[1]:] if span else rest2
        return due, _clean_what(what), repeat

    # ---- one-off
    for pat in TIME_PATTERNS:
        m = pat.search(rest)
        if not m:
            continue
        g = m.groupdict()
        due = None
        if g.get("dur"):
            d = parse_duration(g["dur"])
            due = now + d if d else None
        elif g.get("clock") or g.get("bare"):
            tomorrow = bool(g.get("tom1") or g.get("tom2")) or bool(re.search(r"\btomorrow\b", rest, re.I))
            due = parse_clock(g.get("clock") or g.get("bare"), tomorrow, now)
        if not due:
            continue
        return due, _clean_what(rest[:m.start()] + " " + rest[m.end():]), None
    return "unparsed"  # it IS a reminder request, but we couldn't find a time
