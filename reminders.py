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
NO_TEXT = "This is your reminder!"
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


HOURS = {w: i for i, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), 1)}
MINUTES = {"fifteen": 15, "thirty": 30, "forty five": 45, "forty-five": 45, "ten": 10, "twenty": 20, "forty": 40,
           "fifty": 50, "oh five": 5, "o five": 5, "five": 5}
_HOUR = r"(?:1[0-2]|0?[1-9]|" + "|".join(HOURS) + ")"
_NOT_UNIT = rf"(?!\s*(?:{UNIT_RE}|percent|dollars?|bucks)\b)(?!\s*%)"


def _hour(w):
    return HOURS.get(w.lower()) or int(w)


def normalize_times(text):
    """Speech-to-text writes 3:30 pm as "3.30 pm", "330", "3 30 p.m.", "half past three"... Turn them into 3:30 pm."""
    t = text
    # p.m. / p m / pm -> pm (after a number or a spoken hour)
    t = re.sub(rf"\b(\d{{1,4}}(?:[:.\- ]\d{{2}})?|{'|'.join(HOURS)}|{'|'.join(MINUTES)})\s*([ap])\.?\s?m\b\.?",
               r"\1 \2m", t, flags=re.I)
    # half past three, quarter past / to four
    t = re.sub(rf"\bhalf past ({_HOUR})\b", lambda m: f"{_hour(m[1])}:30", t, flags=re.I)
    t = re.sub(rf"\b(?:a )?quarter (?:past|after) ({_HOUR})\b", lambda m: f"{_hour(m[1])}:15", t, flags=re.I)
    t = re.sub(rf"\b(?:a )?quarter (?:to|til|till|of) ({_HOUR})\b",
               lambda m: f"{(_hour(m[1]) - 2) % 12 + 1}:45", t, flags=re.I)
    # three thirty (pm), three pm, at three, 3 o'clock
    words, mins = "|".join(HOURS), "|".join(sorted(MINUTES, key=len, reverse=True))
    t = re.sub(rf"\b({words})[ -]({mins})(?=\s*[ap]m\b)", lambda m: f"{_hour(m[1])}:{MINUTES[m[2].lower()]:02d}",
               t, flags=re.I)
    t = re.sub(rf"\bat ({words})[ -]({mins})\b" + _NOT_UNIT,
               lambda m: f"at {_hour(m[1])}:{MINUTES[m[2].lower()]:02d}", t, flags=re.I)
    t = re.sub(rf"\b({words})(?=\s*[ap]m\b)", lambda m: str(_hour(m[1])), t, flags=re.I)
    t = re.sub(rf"\bat ({words})\b" + _NOT_UNIT, lambda m: f"at {_hour(m[1])}", t, flags=re.I)
    t = re.sub(rf"\b({_HOUR})\s*o'?\s?clock\b(\s*[ap]m\b)?",
               lambda m: f"{_hour(m[1])}:00{m[2] or ''}", t, flags=re.I)
    # 3.30 pm, 3-30 pm, 3 30 pm, 330 pm (the am/pm makes it certain)
    t = re.sub(r"(?<![\d:.])(1[0-2]|0?[1-9])[.\- ]?([0-5]\d)(?=\s*[ap]m\b)", r"\1:\2", t, flags=re.I)
    # "for 7" / "for 3.30" straight after alarm or reminder is a time
    t = re.sub(r"\b(alarm|reminder)\s+for\s+(?=\d)(?!\d+(?:\.\d+)?\s*" + UNIT_RE + r"\b)", r"\1 at ", t, flags=re.I)
    # no am/pm: only right after "at", and only if there's no clearer time in the sentence
    if not re.search(rf"(?<![\w:]){CLOCK}(?!\w)", t, re.I):
        t = re.sub(r"\b(at\s+)(1\d|2[0-3]|0?\d)[.\- ]?([0-5]\d)(?![\d.])" + _NOT_UNIT, r"\1\2:\3", t, count=1, flags=re.I)
    # 3:30 in the afternoon / this evening / tonight at 8 -> am or pm
    part = re.search(r"\b(?:in the|this)\s+(morning|afternoon|evening)\b|\b(tonight)\b|\bat (night)\b", t, re.I)
    if part and not re.search(r"\d\s*[ap]m\b", t, re.I):
        ap = "am" if (part[1] or "").lower() == "morning" else "pm"
        t2, n = re.subn(r"(?<![\d:])((?:1[0-2]|0?[1-9]):[0-5]\d|(?<=at )(?:1[0-2]|0?[1-9]))(?![\d:])" + _NOT_UNIT,
                        rf"\1 {ap}", t, count=1)
        if n:
            t = re.sub(r"\s*(?:\b(?:in the|this)\s+(?:morning|afternoon|evening)|\btonight|\bat night)\b", "", t2,
                       count=1, flags=re.I)
    return t


def parse_time_answer(text, now=None):
    """The answer to "when?": "3:30 pm", "at 330", "in ten minutes", "tomorrow at 9". None if it's anything else."""
    now = now or datetime.now()
    t = re.sub(r"^(?:um+|uh+|oh|yeah|yes|okay|ok|make it|how about|let'?s say|set it)\b[ ,]*", "",
               text.strip().rstrip(".!?"), flags=re.I)
    t = re.sub(r"^(?:for|at)\s+(?=\d)(?!\d+(?:\.\d+)?\s*" + UNIT_RE + r"\b)", "", t, flags=re.I)
    dur = re.fullmatch(rf"(?:in|for|after)?\s*({DURATION})(?: from now)?", t, re.I)
    if dur:
        d = parse_duration(dur[1])
        return now + d if d else None
    if not re.match(r"(?:at|tomorrow|noon|midnight)\b", t, re.I):
        t = "at " + t
    rem = parse_reminder("remind me " + t, now)
    return rem[0] if isinstance(rem, tuple) and rem[1] == NO_TEXT and not rem[2] else None


def reminder_subject(text):
    """What a reminder with no time in it is about ("remind me to call mom" -> "Call mom")."""
    raw = fix_typos(text.strip().rstrip(".!?"))
    lead = LEAD.search(raw)
    return _clean_what(raw[lead.end():]) if lead else NO_TEXT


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
    if not re.fullmatch(r"\d+(\.\d+)?", t):
        t = normalize_times(t).lower()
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
    return (what[:1].upper() + what[1:]) if what else NO_TEXT


def parse_reminder(text, now=None):
    """Natural-language reminder -> (due, what, repeat) / "unparsed" / None if it isn't a reminder request.
    repeat is None, "daily", "weekdays" or "weekly:<0-6>"."""
    now = now or datetime.now()
    raw = normalize_times(fix_typos(text.strip().rstrip(".!?")))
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
        what = rest[:m.start()] + " " + rest[m.end():]
        if re.match(r"\s*[.:]\d|\s*[ap]\.?m\b", what, re.I):
            return "unparsed"                # part of the time was left over: ask rather than guess wrong
        return due, _clean_what(what), None
    return "unparsed"  # it IS a reminder request, but we couldn't find a time
