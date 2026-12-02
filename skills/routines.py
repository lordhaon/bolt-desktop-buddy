"""Routines: a few things one after another. "Good morning" and "good night" are ready made, and you can change them or
add your own. Saved in skills/data/routines.json. A step is anything you'd ask Bolt to do (see steps.py), or one of the
actions only the menu can add, saved as a dict (routine_actions.py: a program, Home Assistant, a webhook, ...).
Routines can also start by themselves (routine_triggers.py: times, unlocking the PC, your phone, plugins...)."""
import difflib
import json
import re

import routine_actions as actions
import routine_triggers as triggers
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
        mine = {k: [x for x in (str(y) if not isinstance(y, dict) else actions.clean(y) for y in v) if x is not None]
                for k, v in mine.items() if isinstance(v, list)}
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
    return ", then ".join(actions.label(x) for x in xs)


def _when(ctx, k):
    ts = [t for t in triggers.of(ctx.data_dir, k)["triggers"] if t["on"]]
    return (" It starts by itself: " + "; ".join(triggers.describe(t, _phone_name(ctx)) for t in ts) + ".") if ts else ""


def _phone_name(ctx):
    link = getattr(ctx.bot, "link", None)
    return (lambda fid: link.display(fid)) if link else None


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
        labels = [actions.label(s) for s in data[k]]
        hit = [s for s, lb in zip(data[k], labels) if norm(lb) == what] or [s for s, lb in zip(data[k], labels) if what in norm(lb)]
        if not hit:
            close = difflib.get_close_matches(what, [norm(lb) for lb in labels], 1, 0.7)
            hit = [s for s, lb in zip(data[k], labels) if close and norm(lb) == close[0]]
        if not hit:
            return f"{m.group(1)} isn't in your {k} routine. It has: {_steps(data[k])}."
        data[k] = [s for s in data[k] if s is not hit[0]]
    else:
        def drop():
            d = load(ctx)
            d.pop(k, None)
            if k in READY_MADE:
                d[k] = list(READY_MADE[k])
            _save(ctx, d)
            triggers.forget(ctx.data_dir, k)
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
        return (f"📋 {k.capitalize()}: {_steps(data[k])}." if data[k] else f"📋 {k.capitalize()} is empty.") + _when(ctx, k)
    k = _called(text, ctx, data)
    if not k:
        return None
    how = "phone" if ctx.phone else "auto" if ctx.auto else "pc"
    if how == "pc":
        new = pending(k, data, ctx)
        if new:
            def go():
                approve_all(k, ctx)
                return run_steps(k, load(ctx), ctx, how="pc")
            return ctx.confirm(f"📋 {k.capitalize()} will {_steps(new)} for the first time (or it's changed since). Go ahead?", go)
    return run_steps(k, data, ctx, how=how)


def pending(k, data, ctx, depth=0, seen=None):
    """Steps that change things and haven't been said yes to as they are now (in this routine, and ones it runs)."""
    seen = set() if seen is None else seen
    if k in seen or depth > actions.MAX_DEPTH:
        return []
    seen.add(k)
    pa = actions.plugin_actions(ctx.bot.skill_mgr)
    out = []
    for s in data.get(k, []):
        if isinstance(s, dict):
            p = pa.get((s.get("plugin"), s.get("action")))
            if actions.gated(s, p[1] if p else None) and not actions.ok_now(s):
                out.append(s)
            if s["do"] == "routine":
                out += pending(s["name"], data, ctx, depth + 1, seen)
    return out


def approve_all(k, ctx, depth=0, seen=None):
    """You said yes: mark this routine's (and the ones it runs) steps that change things as okay, as they are now."""
    data = load(ctx)
    seen = set() if seen is None else seen
    names, todo = [], [(k, 0)]
    while todo:
        n, d = todo.pop()
        if n in seen or d > actions.MAX_DEPTH or n not in data:
            continue
        seen.add(n)
        names.append(n)
        for s in data[n]:
            if isinstance(s, dict):
                if actions.gated(s) or s["do"] == "plugin":
                    actions.approve(s)
                if s["do"] == "routine":
                    todo.append((s["name"], d + 1))
    _save(ctx, data)
    return names


def run_steps(k, data, ctx, how=None, depth=0):
    """Do a routine's steps. Returns what to say.
    how: "pc" (you asked, here, and said yes to anything new), "phone", "trigger" (it started by itself) or "auto" (the rest).
    Steps that change things only run from the phone or a trigger if the routine is allowed to (routine_actions.py)."""
    how = how or ("phone" if ctx.phone else "auto")
    if k not in data:
        return f"I don't have a routine called {k}."
    allowed = triggers.of(ctx.data_dir, k)["auto"]
    lines = [{"good morning": "☀️ Good morning!", "good night": "🌙 Good night!"}.get(k, "") if depth == 0 else ""]
    for s in data[k]:
        try:
            if isinstance(s, dict):
                r = actions.run(s, ctx.bot, ctx.bot.skill_mgr, how=how, allowed=allowed, depth=depth, here=not ctx.phone,
                                run_routine=lambda n, d: run_steps(find(n, data) or n, data, ctx, how=how, depth=d))
            else:
                r = ctx.bot.do_step(s, phone=ctx.phone)
        except Exception as e:
            print("routine step failed:", actions.label(s), e)
            r = f"\"{actions.label(s)}\" didn't work."
        if r is None:
            r = f"(\"{actions.label(s)}\" only works at the PC.)" if ctx.phone else f"I don't know how to \"{actions.label(s)}\"."
        lines.append(r)
    return "\n".join(x for x in lines if x) or ("" if depth else f"✓ {k.capitalize()}: done.")
