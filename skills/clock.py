"""Time, date, and countdowns to holidays or any date."""
import re
import string
from datetime import date, datetime, timedelta

NAME = "Time & date"
DESCRIPTION = "What time / day it is, and how many days until a holiday or date."
EXAMPLES = ["what time is it", "what's the date", "what day is it", "how many days until christmas",
            "days until halloween", "how long until july 4"]
PATTERN = re.compile(r"\b(?:what time is it|the time|what(?:'s| is) (?:the |today'?s )?date|what day is (?:it|today)|"
                     r"days? (?:until|till|til|to go until)|how long (?:until|till)|what year is it)\b", re.I)
PRIORITY = 45


def _thanksgiving(y):
    d = date(y, 11, 1)
    return d + timedelta(days=(3 - d.weekday()) % 7 + 21)


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    return date(y, (h + l_ - 7 * m + 114) // 31, (h + l_ - 7 * m + 114) % 31 + 1)


HOLIDAYS = {
    r"christmas eve": lambda y: date(y, 12, 24), r"christmas|xmas": lambda y: date(y, 12, 25),
    r"new year'?s eve": lambda y: date(y, 12, 31), r"new year'?s?(?: day)?": lambda y: date(y, 1, 1),
    r"halloween": lambda y: date(y, 10, 31), r"valentine'?s?(?: day)?": lambda y: date(y, 2, 14),
    r"(?:the )?(?:4th|fourth) of july|july (?:4|4th|fourth)|independence day": lambda y: date(y, 7, 4),
    r"thanksgiving": _thanksgiving, r"easter": _easter, r"st\.? patrick'?s(?: day)?": lambda y: date(y, 3, 17),
}


def _parse_date(s, today):
    for fmt in ("%B %d", "%b %d", "%m/%d", "%B %d %Y", "%b %d %Y", "%m/%d/%Y", "%Y-%m-%d"):
        try:
            d = datetime.strptime(re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", s.strip().replace(",", "")), fmt).date()
            if "%Y" not in fmt:
                d = d.replace(year=today.year)
                if d < today:
                    d = d.replace(year=today.year + 1)
            return d
        except ValueError:
            continue
    return None


def run(text, match, ctx):
    t = text.lower().strip(" ?!.")
    now = datetime.now()
    today = now.date()
    m = re.search(r"(?:days?|how long) (?:until|till|til|to go until)\s+(.+)$", t)
    if m:
        what = re.sub(r"^(?:it'?s\s+|the\s+)", "", m.group(1)).strip()
        target, label = None, what
        for pat, fn in HOLIDAYS.items():
            if re.fullmatch(pat, what):
                target = fn(today.year)
                if target < today:
                    target = fn(today.year + 1)
                break
        if not target:
            target = _parse_date(what, today)
        if not target:
            return None
        n = (target - today).days
        if n == 0:
            return f"🎉 {string.capwords(label)} is TODAY!"
        return f"📅 {n} day{'s' * (n != 1)} until {string.capwords(label)} ({target:%A, %B} {target.day})."
    if "year" in t:
        return f"It's {now.year}. Still. Time flies when you're a robot."
    if re.search(r"time", t) and not re.search(r"date|day", t):
        return f"🕒 It's {now:%I:%M %p}".replace(" 0", " ") + "."
    return f"📅 Today is {now:%A, %B} {now.day}, {now.year}."
