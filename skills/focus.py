"""Focus timer: "focus for 25 minutes", breaks and rounds. He keeps quiet meanwhile (focus_mode.py)."""
import re

from reminders import DURATION, parse_duration
from skills import clean

NAME = "Focus timer"
DESCRIPTION = "Quiet focus sessions with breaks. Finishing one earns XP."
EXAMPLES = ["focus for 25 minutes", "focus for 50 minutes on taxes with a 10 minute break", "start a pomodoro", "focus 4 rounds of 25 minutes",
            "how long is left in my focus session", "pause focus", "stop focusing", "skip the break", "how much did I focus this week"]
PATTERN = re.compile(r"\b(?:focus(?:ing|ed)?|pomodoros?|(?:skip|end) (?:the|my|this) break)\b", re.I)
PRIORITY = 14
FIRST = True                     # asked before anything else, so wanted() has to be sure

NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight".split())}
N = r"(\d+|one|two|three|four|five|six|seven|eight)"
SESSION = r"(?:focus(?:ing)?(?: session| timer| time| mode)?|pomodoros?(?: session| timer)?)"
START = re.compile(rf"^(?:(?:let'?s|help me|i need to|i want to|time to|start|begin|set|do|run|give me)\s+)*(?:a\s+|an\s+|my\s+|the\s+|some\s+)?"
                   rf"(?:{DURATION}\s+)?{SESSION}(?P<rest>(?:\s+.*)?)$", re.I)
STOP = re.compile(rf"^(?:stop|end|cancel|quit|finish)\s+(?:my\s+|the\s+|this\s+)?{SESSION}$|^i'?m done focusing$", re.I)
PAUSE = re.compile(rf"^pause\s+(?:my\s+|the\s+)?{SESSION}$", re.I)
RESUME = re.compile(rf"^(?:resume|continue|unpause)\s+(?:my\s+|the\s+)?{SESSION}$", re.I)
SKIP = re.compile(r"^(?:skip|end)\s+(?:the|my|this)\s+break$", re.I)
LEFT = re.compile(rf"^(?:how (?:long|much)(?: time)?(?: is|'?s)?(?: left| do i have(?: left)?)?)\s*(?:in|on|of|for)?\s*(?:my\s+|the\s+|this\s+)?{SESSION}(?: left)?$", re.I)
STATS = re.compile(r"^how (?:much|long) (?:did i focus|have i focused|focus(?:ing)? (?:time )?(?:did i do|have i done))\b", re.I)


def _t(text):
    return clean(text).strip().rstrip(".!?").strip()


def parse(t):
    """{"mins", "brk", "rounds", "what"} from a request to start, or None if it isn't one."""
    m = START.match(t)
    if not m:
        return None
    rest, what = m.group("rest") or "", ""
    lead = t[:m.start("rest")] if m.group("rest") else t
    brk, rounds = None, 1
    b = re.search(rf"({DURATION})\s+breaks?\b", rest, re.I)
    if b:
        d = parse_duration(b.group(1))
        brk = d.total_seconds() / 60 if d else None
    elif re.search(r"\bno breaks?\b|\bwithout (?:a )?breaks?\b", rest, re.I):
        brk = 0
    r = re.search(rf"\b{N}\s+(?:rounds?|times|sessions?)\b", rest, re.I)
    if r:
        rounds = NUM.get(r.group(1).lower()) or int(r.group(1) if r.group(1).isdigit() else 1)
    body = rest[:b.start()] + " " + rest[b.end():] if b else rest
    on = re.search(r"\s+on\s+(?:my\s+|the\s+)?(.+?)(?=\s+(?:with|for|without)\b|\s*,|$)", body, re.I)
    if on:
        what = on.group(1).strip()[:60]
        body = body[:on.start()] + " " + body[on.end():]
    d = re.search(DURATION, lead, re.I) or re.search(DURATION, body, re.I)
    secs = parse_duration(d.group(0)) if d else None
    plain = re.sub(DURATION, " ", body, flags=re.I)
    plain = re.sub(rf"\b{N}\s+(?:rounds?|times|sessions?)\b", " ", plain, flags=re.I)
    if re.sub(r"\b(?:for|of|with|and|an?|now|today|please|in|each|no|without|breaks?|timer|session)\b|[,.]", " ", plain, flags=re.I).strip():
        return None                              # more in it than a session: a question, or just talking
    if not secs and (what or rest.strip()) and not (b or r or brk == 0) and not re.match(r"^(?:let'?s|help me|start|begin|set|do|run|time to)\b", t, re.I):
        return None                              # "focus on the good things"
    return {"mins": secs.total_seconds() / 60 if secs else 25, "brk": brk, "rounds": rounds, "what": what}


def wanted(text, match, ctx):
    t = _t(text)
    return any(p.match(t) for p in (STOP, PAUSE, RESUME, SKIP, LEFT, STATS)) or parse(t) is not None


def run(text, match, ctx):
    t, bot = _t(text), ctx.bot
    for pat, fn in ((STOP, bot.stop_focus), (PAUSE, bot.pause_focus), (RESUME, bot.resume_focus), (SKIP, bot.skip_break)):
        if pat.match(t):
            return ctx.call_ui(fn)
    if STATS.match(t):
        return ctx.call_ui(lambda: bot.focus_stats("week" in t.lower()))
    if LEFT.match(t):
        def left():
            from focus_mode import mins_text
            f = bot.focus
            if not f:
                return "You're not in a focus session."
            return f"🎯 {mins_text(bot.focus_left())} left" + (" of your break." if f["phase"] == "break" else ".") + (" It's paused." if f["left"] is not None else "")
        return ctx.call_ui(left)
    p = parse(t)
    if not p:
        return None
    if not 1 <= p["mins"] <= 240:
        return "Pick something between 1 minute and 4 hours."
    brk = p["brk"] if p["brk"] is not None else (10 if p["mins"] >= 45 else 5)
    rounds = max(1, min(8, p["rounds"]))
    return ctx.call_ui(lambda: bot.start_focus(p["mins"], min(60, brk), rounds, p["what"]))
