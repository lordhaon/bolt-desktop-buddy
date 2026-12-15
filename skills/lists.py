"""Shopping lists and to-do lists (saved in skills/data/lists.json), and notes (notes.py, shared with your phone):
ones you say, and ones Bolt writes for you with the AI."""
import json
import re

import notes as notelib

NAME = "Lists & notes"
DESCRIPTION = "Shopping / to-do lists, and notes: ones you say, and ones Bolt writes for you. Notes are on your phone too."
EXAMPLES = ["add milk to my shopping list", "what's on my shopping list", "remove milk from my shopping list",
            "clear my to-do list", "take a note: call the plumber", "read my notes", "make notes on photosynthesis",
            "make notes on what I copied", "save that as a note", "show my note about the plumber", "delete my note about the plumber",
            "open my notepad", "add to my note about the plumber: he's coming at 10", "add to this note: bring the ladder",
            "share this page with Sam", "stop sharing this page"]
PATTERN = re.compile(r"\b(?:lists?|notes?|notepad|note ?pad|(?:this|that|the) page|jot (?:that|this) down|write (?:that|this) down)\b", re.I)
PRIORITY = 35
WRITER = ("You write short, useful notes. Reply with only the note: a short title on the first line (no # or quotes), then 3 to "
          "8 short points, each on its own line starting with \"• \". Plain text, no intro and no sign-off.")
COPIED = r"(?:what i(?:'ve| have)? (?:just )?copied|(?:my |the )?clipboard|this|the copied text)"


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
    return s or "shopping"


def _join(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _write_note(ctx, ask, what):
    """Bolt writes a note with the AI and saves it."""
    try:
        got = ctx.ask_ai(ask, system=WRITER, temperature=0.4)
    except Exception as e:
        return f"📝 I couldn't write notes {what}: {e}"
    got = notelib.clean(re.sub(r"^```\w*\n|\n```$", "", (got or "").strip()))
    if not got:
        return f"📝 I couldn't think of anything to write {what}."
    n = notelib.add(got)
    _pad(ctx, n["id"])
    return f"📝 Here are my notes {what} (saved, and on your phone too):\n{got}"


def _copied(ctx):
    def read():
        from PySide6.QtGui import QGuiApplication
        return QGuiApplication.clipboard().text()
    try:
        return (ctx.call_ui(read) or "").strip()
    except Exception:
        return ""


def _pad(ctx, nid=None, new=False):
    """Show the notepad on this page (on the PC, when you asked here: not from the phone or a routine)."""
    bot = getattr(ctx, "bot", None)
    if ctx.phone or ctx.auto or bot is None or not hasattr(bot, "show_notepad") or not bot.cfg.get("notepad_popup", True):
        return
    ctx.on_ui(lambda: bot.show_notepad(nid, new))


def _add_to(note, extra):
    """Add a line to a note: as a point if it's a list of points."""
    lines = note["text"].split("\n")
    extra = extra.strip()
    if any(line.startswith("• ") for line in lines[1:]) and not extra.startswith("• "):
        extra = "• " + extra
    return notelib.update(note["id"], note["text"].rstrip() + "\n" + extra)


def _last_reply(ctx):
    for m in reversed(getattr(ctx.bot, "history", None) or []):
        if m.get("role") == "assistant" and str(m.get("content", "")).strip():
            return str(m["content"]).strip()
    return ""


def _notes(text, ctx):
    t = text.strip().rstrip(".!?")
    # Bolt writes them: from what you copied, from what he just said, or about something
    if re.search(rf"\b(?:make|write|take|turn|summari[sz]e|save)\b.*\bnotes?\b.*\b(?:on|of|from|about)\s+{COPIED}$|"
                 rf"\bsummari[sz]e\s+{COPIED}\s+(?:in)?to\s+(?:a\s+)?notes?$|\bturn\s+{COPIED}\s+into\s+(?:a\s+)?notes?$", t, re.I):
        copied = _copied(ctx)
        if not copied:
            return "📝 There's no text on the clipboard. Copy something first, then ask again."
        return _write_note(ctx, "Make notes on this:\n\n" + copied[:6000], "on what you copied")
    if re.search(r"\b(?:save|keep|turn|put|make)\s+(?:that|it|what you (?:just )?said)\s+(?:as|in|into)\s+(?:a\s+)?notes?$|^note that$", t, re.I):
        said = _last_reply(ctx)
        if not said:
            return "📝 I haven't said anything to save yet."
        n = notelib.add(said)
        _pad(ctx, n["id"])
        return "📝 Saved what I said as a note."
    m = re.search(r"\b(?:make|write|give)\s+(?:me\s+)?(?:some\s+|a few\s+)?notes\s+(?:on|about|for)\s+(.+)$|"
                  r"\bwrite\s+(?:me\s+)?a\s+note\s+(?:on|about|explaining)\s+(.+)$", t, re.I)
    if m:
        topic = (m.group(1) or m.group(2)).strip()
        return _write_note(ctx, f"Write a note about: {topic}", f"on {topic}")

    # sharing a page with a bot friend (page_share.py)
    m = (re.search(r"^(?:stop|quit) sharing\s+(?:this|that|the) (?:note|page)(?:\s+with\s+(.+))?$", t, re.I)
         or re.search(r"^(?:share)\s+(?:this|that|the) (?:note|page)\s+with\s+(.+)$", t, re.I)
         or re.search(r"^(?:share)\s+(?:my |the )?note\s+(?:about|on|called)\s+(.+?)\s+with\s+(.+)$", t, re.I)
         or re.search(r"^(?:stop|quit) sharing\s+(?:my |the )?note\s+(?:about|on|called)\s+(.+?)(?:\s+with\s+(.+))?$", t, re.I)
         or re.search(r"^who(?:'s| is)\s+(?:this|that|the) (?:note|page) shared with$", t, re.I))
    if m:
        bot = getattr(ctx, "bot", None)
        pages = getattr(bot, "pages", None)
        if ctx.phone or pages is None:
            return "📒 Sharing pages with bot friends happens on the PC: open the notepad there and tap 👥."
        stop = t.lower().startswith(("stop", "quit"))
        about = m.group(1) if "note about" in t.lower() or "note on" in t.lower() or "note called" in t.lower() else None
        who = (m.group(2) if about is not None else m.group(1)) if m.lastindex else None
        if about is not None:
            found = notelib.find(about)
            if not found:
                return f"📝 I don't have a note about {about}."
            if len(found) > 1:
                return f"📝 {len(found)} notes match: " + " · ".join(notelib.title(n) for n in found[:6]) + ". Say a bit more?"
            note = found[0]
        else:
            have = notelib.everything()
            pad = getattr(bot, "notepad", None)
            showing = ctx.call_ui(lambda: pad.cur if pad is not None and pad.isVisible() else None)
            note = next((n for n in have if n["id"] == showing), have[0] if have else None)
            if note is None:
                return "📝 There's no note to share yet."
        title = notelib.title(note)
        if t.lower().startswith("who"):
            names = pages.who(note["id"])
            return f"📒 \"{title}\" is shared with {names}." if names else f"📒 \"{title}\" isn't shared with anyone."
        fid = pages.find_friend(who) if who else None
        if who and not fid:
            have = list(pages.friends().values())
            return (f"📒 I don't have a bot friend called {who}." + (f" Your friends: {', '.join(have)}." if have
                    else " Pair with a friend's Bolt first (Menu → Bot friends)."))
        if stop:
            gone = pages.unshare(note["id"], fid)
            return (f"📒 Stopped sharing \"{title}\" with " + " and ".join(bot.link.display(f) for f in gone) + ". They keep their copy."
                    if gone else f"📒 \"{title}\" wasn't shared.")
        pages.share(note["id"], fid)
        import threading
        threading.Thread(target=pages.tick, daemon=True).start()
        _pad(ctx, note["id"])
        return f"📒 Shared \"{title}\" with {bot.link.display(fid)}. You can both write on it." + \
            ("" if bot.link.is_online(fid) else " They're not around right now, so it goes when they're back.")

    # the notepad
    if re.search(r"\b(?:open|show|bring up|get|where'?s)\s+(?:me\s+)?(?:my |the |your )?(?:note ?pad|notes? ?book)\b|^(?:my |the )?note ?pad$", t, re.I):
        bot = getattr(ctx, "bot", None)
        if ctx.phone or bot is None or not hasattr(bot, "show_notepad"):
            return "📝 The notepad is on the PC. On the phone, your notes are under 📝 Notes."
        ctx.on_ui(lambda: bot.show_notepad())
        n = len(notelib.everything())
        return f"📒 Here's your notepad: {n} page{'s' * (n != 1)}." if n else "📒 Here's your notepad. Write on the first page!"

    # adding to one: "add to my note about wifi: …", "add … to my note about wifi", "add to this note: …"
    m = re.search(r"\badd\s+(?:this\s+|that\s+)?(?:to|onto)\s+(?:my |the )?note\s+(?:about|on|called)\s+(.+?)[:,]\s*(.+)$", t, re.I)
    about, extra = (m.group(1), m.group(2)) if m else (None, None)
    if not m:
        m = re.search(r"\badd\s+(.+?)\s+(?:to|onto)\s+(?:my |the )?note\s+(?:about|on|called)\s+(.+)$", t, re.I)
        about, extra = (m.group(2), m.group(1)) if m else (None, None)
    if m:
        found = notelib.find(about)
        if not found:
            return f"📝 I don't have a note about {about}. Say \"take a note: …\" to start one."
        if len(found) > 1:
            return f"📝 {len(found)} notes match: " + " · ".join(notelib.title(n) for n in found[:6]) + ". Say a bit more?"
        n = _add_to(found[0], extra)
        _pad(ctx, n["id"])
        return f"📝 Added to \"{notelib.title(n)}\": {extra.strip()}"
    m = (re.search(r"\badd\s+(?:to|onto)\s+(?:this|that|the last|my last|the) (?:note|page)[:,]?\s+(.+)$", t, re.I)
         or re.search(r"\badd\s+(.+?)\s+(?:to|onto)\s+(?:this|that|the last|my last) (?:note|page)$", t, re.I))
    if m:
        have = notelib.everything()
        if not have:
            return "📝 There's no note to add to yet. Say \"take a note: …\" first."
        bot = getattr(ctx, "bot", None)
        pad = getattr(bot, "notepad", None) if bot is not None else None
        showing = None
        if pad is not None and not ctx.phone:
            try:
                showing = ctx.call_ui(lambda: pad.cur if pad.isVisible() else None)
            except Exception:
                showing = None
        target = next((n for n in have if n["id"] == showing), have[0])        # the page on the pad, or the newest note
        n = _add_to(target, m.group(1))
        _pad(ctx, n["id"])
        return f"📝 Added to \"{notelib.title(n)}\": {m.group(1).strip()}"

    # your own words, as you said them
    m = re.search(r"(?:take|make|add|write) (?:a )?note(?: that)?[:,]?\s+(.+)$|(?:jot|write) (?:that|this) down[:,]?\s+(.+)$", t, re.I)
    if m:
        note = notelib.add((m.group(1) or m.group(2)).strip())
        _pad(ctx, note["id"])
        return f"📝 Noted: {note['text']}"

    # finding, reading and deleting
    m = re.search(r"\b(?:delete|remove|erase|forget)\s+(?:my |the )?note\s+(?:about|on|with|that says)\s+(.+)$", t, re.I)
    if m:
        found = notelib.find(m.group(1))
        if not found:
            return f"📝 I don't have a note about {m.group(1)}."
        if len(found) > 1:
            return f"📝 {len(found)} notes match: " + " · ".join(notelib.title(n) for n in found[:6]) + ". Say a bit more?"
        n = found[0]
        return ctx.confirm(f"📝 Delete your note \"{notelib.title(n)}\"?",
                           lambda: "📝 Deleted." if notelib.delete(n["id"]) else "📝 It was already gone.")
    m = re.search(r"\b(?:read|show|open|find|what'?s in|what does)\s+(?:me\s+)?(?:my |the )?note\s+(?:about|on|with|that says)\s+(.+?)(?:\s+say)?$", t, re.I)
    if m:
        found = notelib.find(m.group(1))
        if not found:
            return f"📝 I don't have a note about {m.group(1)}."
        more = f"\n(and {len(found) - 1} more: " + " · ".join(notelib.title(n) for n in found[1:5]) + ")" if len(found) > 1 else ""
        _pad(ctx, found[0]["id"])
        return "📝 " + found[0]["text"] + more
    if re.search(r"\b(?:clear|delete|erase) (?:all )?(?:of )?(?:my |the )?notes\b", t, re.I):
        have = notelib.everything()
        if not have:
            return "📝 There are no notes to clear."
        return ctx.confirm(f"📝 Clear all {len(have)} note{'s' * (len(have) != 1)}? They go from your phone too.",
                           lambda: f"📝 Cleared {notelib.clear()} notes.")
    if re.search(r"\b(?:read|what are|show|list) (?:me )?(?:all )?(?:of )?(?:my |the )?notes\b|\bmy notes\b", t, re.I):
        have = notelib.everything()
        if not have:
            return "📝 No notes yet. Say \"take a note: …\", or \"make notes on …\" and I'll write some."
        if len(have) == 1:
            return "📝 " + have[0]["text"]
        return (f"📝 {len(have)} notes: " + " · ".join(notelib.title(n) for n in have[:15]) + (" …" if len(have) > 15 else "")
                + "\nSay \"show my note about …\" to read one.")
    return None


def run(text, match, ctx):
    t = text.strip().rstrip(".!?")
    if re.search(r"\bnotes?\b|\bnote ?pad\b|\b(?:this|that|the) page\b|(?:jot|write) (?:that|this) down", t, re.I):
        said = _notes(text, ctx)
        if said is not None:
            return said
    data = _load(ctx)
    lists = data.setdefault("lists", {})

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
