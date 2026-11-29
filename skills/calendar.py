"""What's on your calendar. Calendars are added in Menu → Calendar (calendar_watch.py)."""
import re
import time
from datetime import datetime, timedelta

NAME = "Calendar"
DESCRIPTION = "What's next, and what's on today, tomorrow or this week (add your calendar in the menu)."
EXAMPLES = ["what's next today", "when's my next meeting", "what's on my calendar tomorrow", "what meetings do I have today",
            "today's calendar", "what's on my calendar this week"]
THING = r"(?:meetings?|appointments?|events?)"
PATTERN = re.compile(rf"^(?:what(?:'s|s| is) (?:up )?next(?: today| for me| on (?:my |the )?(?:calendar|schedule))?|"
                     rf"(?:what|when)(?:'s|s| is) (?:my |the )?next {THING})\W*$|"
                     rf"\b(?:on |check |read |show (?:me )?|what(?:'s|s| is) )?(?:my |today'?s |tomorrow'?s |this week'?s )(?:calendar|schedule|agenda)\b|"
                     rf"\bon (?:the|my) calendar\b|\b(?:what|which|any|how many) (?:\w+ )?{THING} (?:do i have|have i got|are there|today|tomorrow|this week)\b|"
                     rf"\bdo i have (?:any |a )?{THING}\b", re.I)
PRIORITY = 30
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def wanted(text, match, ctx):
    return not re.search(r"\b(?:remind|add|put|schedule (?:a|an|the)|create|cancel|delete)\b", text, re.I)


def clock(t):
    return datetime.fromtimestamp(t).strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")


def say(e, day=False):
    d = datetime.fromtimestamp(e["start"]).strftime("%A ") if day else ""
    at = (d.strip() + ", all day") if day and e["all"] else "all day" if e["all"] else f"{d}{clock(e['start'])}"
    return f"{at}: {e['title']}" + (f" ({e['where'][:60]})" if e["where"] and not e["where"].lower().startswith("http") else "")


def run(text, match, ctx):
    bot, t = ctx.bot, text.lower()
    if not bot.calendars():
        return "📅 I don't have a calendar yet. Add yours in Menu, Calendar."
    if not bot.cal_events:
        bad = next((s for s in bot.cal_status.values() if s.startswith("⚠")), None)
        return f"📅 I can't see your calendar: {bad[2:]}." if bad else "📅 I'm still fetching your calendar. Ask me again in a moment."
    now = time.time()
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    if re.search(r"\bnext\b", t) and not re.search(r"\bweek\b", t):
        end = today + timedelta(days=1) if "today" in t else today + timedelta(days=14)
        ev = [e for e in bot.events_between(now, end.timestamp()) if not e["all"] and e["start"] > now]
        if not ev:
            return "📅 Nothing more today." if "today" in t else "📅 Nothing coming up in the next two weeks."
        e, later = ev[0], datetime.fromtimestamp(ev[0]["start"]).date() != today.date()
        mins = round((e["start"] - now) / 60)
        soon = f" That's in {mins} minute{'s' * (mins != 1)}." if mins < 60 else ""
        return f"📅 Next: {say(e, later)}.{soon}"
    if "week" in t:
        lo, hi, name, day = today, today + timedelta(days=7), "in the next 7 days", True
    else:
        n = 1 if "tomorrow" in t else 0
        name = "tomorrow" if n else "today"
        d = next((i for i, x in enumerate(DAYS) if x in t), None)
        if d is not None:
            n = (d - today.weekday()) % 7
            name = "on " + DAYS[d].capitalize()
        lo, hi, day = today + timedelta(days=n), today + timedelta(days=n + 1), False
    ev = bot.events_between(lo.timestamp(), hi.timestamp())
    if not ev:
        return f"📅 Nothing on your calendar {name}."
    more = f" And {len(ev) - 12} more." if len(ev) > 12 else ""
    return f"📅 {name[0].upper() + name[1:]}: " + "; ".join(say(e, day) for e in ev[:12]) + "." + more
