"""Routines: a few things one after another. "Good morning" and "good night" are ready made, and you can change them or
add your own. Saved in skills/data/routines.json. A step is anything you'd ask Bolt to do (see steps.py)."""
import difflib
import json
import re

from skills import clean

NAME = "Routines"
DESCRIPTION = "Several things in one go: good morning, good night, or your own."
EXAMPLES = ["good morning", "good night", "make a routine called movie time: turn off the lights, set volume to 30, open Netflix",
            "run movie time", "add run backup to my good night routine", "add lock my pc to my good night routine", "what's in my good night routine", "list my routines"]
PATTERN = re.compile(r"\w")
PRIORITY = 16
FIRST = True                     # asked before anything else, so wanted() has to be sure

READY_MADE = {"good morning": ["what's the date", "what's the weather", "today's reminders", "to-do list"],
              "good night": ["tomorrow's reminders", "will it rain tomorrow"]}
MAKE = re.compile(r"^(?:make|create|set up|add)\s+(?:a\s+|me a\s+)?(?:new\s+)?routine\s+(?:called\s+|named\s+|for\s+)?[\"“']?(.+?)[\"”']?\s*"
                  r"(?::|,?\s+(?:that (?:does|will)|which does|with|to)\s)\s*(.+)$", re.I | re.S)
CHANGE = re.compile(r"^(?:change|set)\s+(?:my\s+|the\s+)?(.+?)\s+routine\s*(?:\bto\b|:)\s*(.+)$", re.I | re.S)
ADD = re.compile(r"^add\s+(.+?)\s+to\s+(?:my\s+|the\s+)?(.+?)\s+routine$", re.I | re.S)
REMOVE = re.compile(r"^(?:remove|take)\s+(.+?)\s+(?:from|out of|off)\s+(?:my\s+|the\s+)?(.+?)\s+routine$", re.I)
DELETE = re.compile(r"^(?:delete|forget|reset)\s+(?:my\s+|the\s+)?(.+?)\s+routine$", re.I)
SHOW = re.compile(r"^(?:what'?s|what is|show(?: me)?|read)\s+(?:in\s+)?(?:my\s+|the\s+)?(.+?)\s+routine$", re.I)
LIST = re.compile(r"^(?:(?:what are|list|show)(?: me)? my routines|what routines do (?:i|you) have|my routines)$", re.I)
RUN = re.compile(r"^(?:run|start|do|begin)\s+(?:my\s+|the\s+)?(.+?)(?:\s+routine)?$", re.I)
VERB = (r"(?:turn|switch|open|launch|start|run|lock|play|pause|set|say|tell|mute|unmute|wait|show|read|check|what|how|will|dance|"
        r"do|the weather|my|today|tomorrow|next|toggle|close|dim|stop|resume|take|reminders|to-?do)")
MAX_STEPS = 15


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[\"“”'‘’.!?,:]+", "", s.lower())).strip()


def split(s):
    parts = re.split(r"\s*[,;\n]\s*(?:and\s+then\s+|then\s+|and\s+)?|\s+(?:and\s+)?then\s+|\s+and\s+(?=" + VERB + r"\b)",
                     s.strip().rstrip("."), flags=re.I)
    return [p.strip() for p in parts if p and p.strip()][:MAX_STEPS]


def load(ctx):
    try:
        mine = json.loads((ctx.data_dir / "routines.json").read_text(encoding="utf-8"))
        mine = {k: [str(x) for x in v] for k, v in mine.items() if isinstance(v, list)}
    except Exception:
        mine = {}
    return {**{k: list(v) for k, v in READY_MADE.items()}, **mine}


def _save(ctx, data):
    mine = {k: v for k, v in data.items() if READY_MADE.get(k) != v}
    p = ctx.data_dir / "routines.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(mine, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def find(name, data):
    n = norm(name)
    if n in data:
        return n
    close = difflib.get_close_matches(n, data, 1, 0.88)
    return close[0] if close else None


def _t(text):
    return clean(text).strip().rstrip(".!?").strip()


def _called(text, ctx, data):
    """The routine being run, if that's all that was said: "good morning Bolt", "movie time", "run my movie time routine"."""
    t = norm(_t(text))
    t = re.sub(rf"\s+{re.escape(norm(ctx.bot_name))}$", "", t)
    t = {"goodnight": "good night", "goodmorning": "good morning"}.get(t, t)
    if t in data:
        return t
    m = RUN.match(t)
    return find(m.group(1), data) if m else None


def wanted(text, match, ctx):
    t = _t(text)
    if MAKE.match(t) or CHANGE.match(t) or ADD.match(t) or REMOVE.match(t) or DELETE.match(t) or LIST.match(t):
        return True
    data = load(ctx)
    m = SHOW.match(t)
    return bool(m and find(m.group(1), data)) or (len(t) < 80 and _called(text, ctx, data) is not None)


def _steps(xs):
    return ", then ".join(xs)


def _edit(t, ctx, data):
    m = MAKE.match(t)
    if m:
        n, steps = norm(m.group(1)), split(m.group(2))
        if not n or len(n) > 40 or not steps:
            return "Like this: make a routine called movie time: turn off the lights, open Netflix."
        data[n] = steps
        _save(ctx, data)
        return f"📋 Saved. Say \"{n}\" and I'll: {_steps(steps)}."
    add, change, rem, delete = ADD.match(t), CHANGE.match(t), REMOVE.match(t), DELETE.match(t)
    m = add or change or rem or delete
    if not m:
        return None
    name = m.group(2) if (add or (rem and not change)) else m.group(1)
    k = find(name, data)
    if not k:
        return f"I don't have a routine called {norm(name)}."
    if add:
        data[k] = (data[k] + split(m.group(1)))[:MAX_STEPS]
    elif change:
        data[k] = split(m.group(2))
    elif rem:
        what = norm(m.group(1))
        hit = [s for s in data[k] if norm(s) == what] or [s for s in data[k] if what in norm(s)] \
            or difflib.get_close_matches(what, data[k], 1, 0.7)
        if not hit:
            return f"{m.group(1)} isn't in your {k} routine. It has: {_steps(data[k])}."
        data[k] = [s for s in data[k] if s != hit[0]]
    else:
        def drop():
            d = load(ctx)
            d.pop(k, None)
            if k in READY_MADE:
                d[k] = list(READY_MADE[k])
            _save(ctx, d)
            return f"📋 {k.capitalize()} is back to how it started." if k in READY_MADE else f"🗑️ Deleted the {k} routine."
        return ctx.confirm(f"Put {k} back to how it started?" if k in READY_MADE else f"Delete the {k} routine?", drop)
    _save(ctx, data)
    return f"📋 {k.capitalize()} is now: {_steps(data[k])}." if data[k] else f"📋 {k.capitalize()} is empty now."


def run(text, match, ctx):
    t = _t(text)
    data = load(ctx)
    if LIST.match(t):
        return "📋 Your routines: " + "; ".join(f"{k} ({len(v)} step{'s' * (len(v) != 1)})" for k, v in data.items()) + "."
    if any(p.match(t) for p in (MAKE, ADD, CHANGE, REMOVE, DELETE)):
        return "You can only change routines at the PC." if ctx.phone else _edit(t, ctx, data)
    m = SHOW.match(t)
    k = find(m.group(1), data) if m else None
    if k:
        return f"📋 {k.capitalize()}: {_steps(data[k])}." if data[k] else f"📋 {k.capitalize()} is empty."
    k = _called(text, ctx, data)
    if not k:
        return None
    return run_steps(k, data, ctx)


def run_steps(k, data, ctx):
    """Do a routine's steps. Returns what to say."""
    lines = [{"good morning": "☀️ Good morning!", "good night": "🌙 Good night!"}.get(k, "")]
    for s in data[k]:
        try:
            r = ctx.bot.do_step(s, phone=ctx.phone)
        except Exception as e:
            print("routine step failed:", s, e)
            r = f"\"{s}\" didn't work."
        if r is None:
            r = f"(\"{s}\" only works at the PC.)" if ctx.phone else f"I don't know how to \"{s}\"."
        lines.append(r)
    return "\n".join(x for x in lines if x) or f"✓ {k.capitalize()}: done."
