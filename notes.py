"""Your notes: what you asked Bolt to jot down, and the ones he writes for you. Saved in notes.json next to config.json and
shared with your phone (sync_core's "note"). No Qt here, and safe from any thread.

A note: {"id", "text", "c": when it was made, "u": when it was last changed} (epoch ms). Its first line is its title.
"""
import json
import os
import re
import threading
import time

import sync_core

PATH = None              # notes.json (setup)
on_change = None         # called after a change made here (from whatever thread made it)
_lock = threading.RLock()
_ok = True               # False: notes.json was there but unreadable, so nothing is saved over it


def setup(path, old_lists=None):
    """Where the notes live. Notes from before 2.7.0 were in the Lists skill's lists.json: they move here once."""
    global PATH, _ok
    PATH, _ok = path, True
    if path.exists() or not (old_lists and old_lists.exists()):
        return
    try:
        data = json.loads(old_lists.read_text(encoding="utf-8"))
        old = data.pop("notes", None) or []
        now = _now()
        _write([{"id": sync_core.new_id(), "text": str(n["text"]), "c": int(n.get("t", now / 1000) * 1000),
                 "u": int(n.get("t", now / 1000) * 1000)} for n in old if isinstance(n, dict) and str(n.get("text", "")).strip()])
        _atomic(old_lists, json.dumps(data, indent=2, ensure_ascii=False))
    except Exception as e:
        print("couldn't move the old notes over:", e)


def _now():
    return int(time.time() * 1000)


def _atomic(path, text):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _read():
    global _ok
    if PATH is None or not PATH.exists():
        return []
    try:
        got = json.loads(PATH.read_text(encoding="utf-8"))
        _ok = True
        return [n for n in got if isinstance(n, dict) and isinstance(n.get("text"), str)]
    except Exception as e:
        print("couldn't read notes.json:", e)
        _ok = False
        return None


def _write(notes):
    if PATH is None:
        raise RuntimeError("notes.setup() wasn't called")
    _atomic(PATH, json.dumps(sorted(notes, key=lambda n: -n.get("u", 0)), indent=1, ensure_ascii=False))


def readable():
    """False if notes.json is there but couldn't be read (then sharing leaves the shared notes alone)."""
    with _lock:
        _read()
        return _ok


def everything():
    """Every note, newest first."""
    with _lock:
        return sorted(_read() or [], key=lambda n: -n.get("u", 0))


def _changed():
    if callable(on_change):
        try:
            on_change()
        except Exception as e:
            print("notes changed, but:", e)


def _edit(fn):
    with _lock:
        notes = _read()
        if notes is None:
            raise OSError("your notes file couldn't be read, so I won't write over it")
        out = fn(notes)
        _write(notes)
    _changed()
    return out


def add(text):
    text = clean(text)
    if not text:
        raise ValueError("an empty note")
    now = _now()
    note = {"id": sync_core.new_id(), "text": text, "c": now, "u": now}
    return _edit(lambda notes: (notes.append(note), note)[1])


def update(nid, text):
    text = clean(text)

    def go(notes):
        for n in notes:
            if n.get("id") == nid:
                n["text"], n["u"] = text, max(_now(), n.get("u", 0) + 1)
                return n
        return None
    return _edit(go)


def put(note):
    """Add or replace a note as it is, keeping its id and times: a page a bot friend shared or changed (page_share.py)."""
    note = {"id": note["id"], "text": clean(note["text"]), "c": int(note["c"]), "u": int(note["u"])}

    def go(notes):
        for i, n in enumerate(notes):
            if n.get("id") == note["id"]:
                notes[i] = note
                return note
        notes.append(note)
        return note
    return _edit(go)


def delete(nid):
    def go(notes):
        keep = [n for n in notes if n.get("id") != nid]
        gone = len(keep) != len(notes)
        notes[:] = keep
        return gone
    return _edit(go)


def clear():
    return _edit(lambda notes: (len(notes), notes.clear())[0])


def replace_all(notes):
    """Notes that came from another device (sharing.py). Doesn't call on_change: it's not a change made here."""
    with _lock:
        if _read() is None:
            return
        _write([dict(n) for n in notes])


def clean(text):
    lines = [ln.rstrip() for ln in str(text or "").replace("\r\n", "\n").strip().split("\n")]
    return "\n".join(lines)[:sync_core.NOTE_LEN].strip()


def title(note):
    """Its first line, without markdown."""
    first = (note.get("text") or "").strip().split("\n", 1)[0]
    return re.sub(r"^[#>*\-\s]+|[*_`]+", "", first).strip()[:80] or "(empty)"


def find(words):
    """Notes that have all these words (newest first)."""
    want = [w for w in re.findall(r"[\w']+", (words or "").lower()) if w not in ("the", "a", "an", "my", "about", "on", "of")]
    if not want:
        return []
    return [n for n in everything() if all(w in n["text"].lower() for w in want)]
