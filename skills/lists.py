"""Shopping lists, to-do lists and quick notes, saved in skills/data/lists.json."""
import json
import re
import time

NAME = "Lists & notes"
DESCRIPTION = "Shopping / to-do lists and quick notes."
EXAMPLES = ["add milk to my shopping list", "what's on my shopping list", "remove milk from my shopping list",
            "clear my to-do list", "take a note: call the plumber", "read my notes"]
PATTERN = re.compile(r"\b(?:lists?|notes?|jot (?:that|this) down|write (?:that|this) down)\b", re.I)
PRIORITY = 35


def _path(ctx):
    return ctx.data_dir / "lists.json"


def _load(ctx):
    try:
        return json.loads(_path(ctx).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(ctx, data):
    p = _path(ctx)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def _list_name(s):
    s = (s or "").lower().strip()
    s = re.sub(r"\b(?:my|the|a)\b", "", s).strip()
    s = {"todo": "to-do", "to do": "to-do", "grocery": "shopping", "groceries": "shopping"}.get(s, s)
    return s or "to-do"


def _join(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def run(text, match, ctx):
    t = text.strip().rstrip(".!?")
    data = _load(ctx)
    lists = data.setdefault("lists", {})
    notes = data.setdefault("notes", [])

    m = re.search(r"(?:take|make|add|write) (?:a )?note(?: that)?[:,]?\s+(.+)$|(?:jot|write) (?:that|this) down[:,]?\s+(.+)$", t, re.I)
    if m:
        note = (m.group(1) or m.group(2)).strip()
        notes.append({"t": time.time(), "text": note})
        _save(ctx, data)
        return f"📝 Noted: {note}"
    if re.search(r"\b(?:read|what are|show|list) (?:me )?(?:my |the )?notes\b|\bmy notes\b", t, re.I):
        if not notes:
            return "📝 No notes yet. Say \"take a note: …\""
        return "📝 " + " · ".join(n["text"] for n in notes[-8:])
    if re.search(r"\b(?:clear|delete|erase) (?:all )?(?:my |the )?notes\b", t, re.I):
        if not notes:
            return "📝 There are no notes to clear."

        def wipe():
            d = _load(ctx)
            d["notes"] = []
            _save(ctx, d)
            return "📝 Notes cleared."
        return ctx.confirm(f"📝 Clear your {len(notes)} note{'s' * (len(notes) != 1)}?", wipe)

    m = re.search(r"\badd\s+(.+?)\s+to\s+(?:my |the )?([\w\- ]+?)\s*list\b", t, re.I)
    if m:
        name = _list_name(m.group(2))
        items = [i.strip() for i in re.split(r",\s*|\s+and\s+", m.group(1)) if i.strip()]
        lst = lists.setdefault(name, [])
        lst += [i for i in items if i.lower() not in (x.lower() for x in lst)]
        _save(ctx, data)
        return f"🛒 Added {_join(items)} to your {name} list ({len(lst)} item{'s' * (len(lst) != 1)})."
    m = re.search(r"\b(?:remove|delete|take|cross)\s+(.+?)\s+(?:off|from)\s+(?:my |the )?([\w\- ]+?)\s*list\b", t, re.I)
    if m:
        name = _list_name(m.group(2))
        lst = lists.get(name, [])
        gone = [x for x in lst if x.lower() == m.group(1).lower().strip()]
        if not gone:
            return f"{m.group(1)} isn't on your {name} list."
        lists[name] = [x for x in lst if x not in gone]
        _save(ctx, data)
        return f"✔️ Took {gone[0]} off your {name} list."
    m = re.search(r"\b(?:clear|empty|delete|erase)\s+(?:my |the )?([\w\- ]+?)\s*list\b", t, re.I)
    if m:
        name = _list_name(m.group(1))
        n = len(lists.get(name) or [])
        if not n:
            return f"Your {name} list is already empty."

        def empty():
            d = _load(ctx)
            d.get("lists", {}).pop(name, None)
            _save(ctx, d)
            return f"🗑️ Your {name} list is empty."
        return ctx.confirm(f"🗑️ Clear your {name} list ({n} item{'s' * (n != 1)})?", empty)
    m = re.search(r"\b(?:what'?s|what is|read|show|tell me)\s+(?:on\s+)?(?:me\s+)?(?:my |the )?([\w\- ]+?)\s*list\b", t, re.I)
    if m:
        name = _list_name(m.group(1))
        lst = lists.get(name, [])
        if not lst:
            return f"Your {name} list is empty."
        return f"🛒 {name.title()} list: {_join(lst)}."
    if re.search(r"\b(?:my|what) lists\b", t, re.I):
        return "Your lists: " + (", ".join(f"{k} ({len(v)})" for k, v in lists.items()) or "none yet.")
    return None
