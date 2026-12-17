"""Add something to your calendar: he opens Google Calendar (or Outlook) with the event filled in, and you press Save.

No sign-in or Google project needed: it uses the calendar's own "new event" link, so the event is only made when you
save it. "calendar_app" in config picks "google" (the default) or "outlook". Your calendar links in Menu → Calendar are
read-only, so they can't be used to add events.
"""
import re
import urllib.parse
import webbrowser
from datetime import datetime, timedelta

NAME = "Add to calendar"
DESCRIPTION = "Puts an event in Google Calendar or Outlook: he fills it in, you press Save."
EXAMPLES = ["add dentist to my calendar tomorrow at 3pm", "put lunch with Sam on my calendar friday at 12:30 for 90 minutes",
            "schedule a meeting with Alex on monday at 10am"]
FIRST = True
PRIORITY = 25

_CAL = r"(?:my\s+|the\s+)?(?:google\s+|outlook\s+)?(?:calendar|diary|schedule)"
ADD = re.compile(rf"^(?:please\s+)?(?:add|put|pop|stick)\s+(?P<a>.+?)\s+(?:to|on|in|into)\s+{_CAL}(?P<b>.*?)\W*$"
                 rf"|^(?:please\s+)?(?:schedule|book|set\s+up|create)\s+(?:an?\s+)?(?P<c>(?:meeting|appointment|event|call|lunch|dinner)\b.+?)\W*$", re.I)
PATTERN = re.compile(r"\b(?:calendar|diary|schedule|book|set\s+up|create)\b", re.I)
FOR = re.compile(r"\s+for\s+(?:(?P<h>\d+(?:\.\d+)?|an?|one|two|three)\s*(?:hours?|hrs?)|(?P<m>\d+)\s*(?:minutes?|mins?))"
                 r"(?:\s+and\s+(?P<m2>\d+)\s*(?:minutes?|mins?))?", re.I)
WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3}


def wanted(text, match, ctx):
    m = ADD.match(text.strip())
    return bool(m) and not re.search(r"\b(?:list|note|to-?do|reminder)\b", m.group("a") or "", re.I)


def parse(text, now=None):
    """(title, start, minutes) or None if there's no time in it."""
    from reminders import parse_reminder
    m = ADD.match(text.strip())
    if not m:
        return None
    what = " ".join(x for x in (m.group("a"), m.group("b"), m.group("c")) if x).strip()
    minutes = 60
    f = FOR.search(what)
    if f:
        h = f.group("h")
        minutes = int(float(WORDS.get((h or "").lower(), h or 0)) * 60) + int(f.group("m") or 0) + int(f.group("m2") or 0)
        what = (what[:f.start()] + what[f.end():]).strip()
    what = re.sub(r"(?<!\w)(?:(on|this|next)\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
                  lambda d: d.group(0) if d.group(1) else "on " + d.group(2), what, flags=re.I)   # "friday" → "on friday"
    got = parse_reminder("remind me to " + what, now)
    if not isinstance(got, tuple):
        return None
    due, title, _ = got
    title = re.sub(r"^(?:an?\s+|the\s+)", "", title.strip(" .,"), flags=re.I)
    return title[:1].upper() + title[1:], due, max(5, min(minutes, 24 * 60))


def link(app, title, start, minutes):
    end = start + timedelta(minutes=minutes)
    if app == "outlook":
        q = {"subject": title, "startdt": start.strftime("%Y-%m-%dT%H:%M:%S"), "enddt": end.strftime("%Y-%m-%dT%H:%M:%S"),
             "path": "/calendar/action/compose", "rru": "addevent"}
        return "https://outlook.live.com/calendar/0/deeplink/compose?" + urllib.parse.urlencode(q)
    q = {"action": "TEMPLATE", "text": title, "dates": start.strftime("%Y%m%dT%H%M%S") + "/" + end.strftime("%Y%m%dT%H%M%S")}
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(q)


def run(text, match, ctx):
    got = parse(text, datetime.now())
    if got is None:
        return "When is it? Say it with the day and time, like \"add the dentist to my calendar tomorrow at 3pm\"."
    title, start, minutes = got
    app = ctx.bot.cfg.get("calendar_app") or ("outlook" if "outlook" in (ctx.bot.cfg.get("email_server") or "") else "google")
    url = link(app, title, start, minutes)
    ctx.on_ui(lambda: webbrowser.open(url))
    when = start.strftime("%a %d %b, %I:%M %p").replace(" 0", " ")
    long = f" for {minutes // 60} h{f' {minutes % 60} min' if minutes % 60 else ''}" if minutes >= 60 else f" for {minutes} min"
    return (f"📅 I've opened {'Outlook' if app == 'outlook' else 'Google Calendar'} with \"{title}\" on {when}{long}. "
            "Check it and press Save.")
