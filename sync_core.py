"""One shared bot on several devices: what gets shared, and how two copies are merged.

No Qt and no Windows here (the phone has the same rules in Sync.kt), so a "home" for the bot could run anywhere.

The shared state (plain JSON, times in epoch milliseconds):
  {"rem":  {id: {"d": due, "t": text, "r": "" | "daily" | "weekdays" | "weekly:N"}     a live reminder
                {"x": when it went away, "f": 1 if it went off, 0 if you deleted it}},  a finished one
   "prof": {"name" | "look" | "personality" | "theme": {"v": value, "u": when you changed it}},
   "note": {id: {"t": text, "c": when it was made, "u": when it was last changed}    a note (notes.py)
                {"x": when it was deleted}},
   "pet":  the pet game's progress (pet_core.py)}

Merging:
  * A finished reminder always wins (ids are never reused), so deleting on one device can't be undone by another.
  * Two live copies of a repeating reminder: the later due time wins (one of them already rolled on).
  * Profile settings: the latest change wins. On a tie the home's copy does.
  * Notes: a deleted note always wins (ids are never reused); otherwise the latest change wins, on a tie the home's copy.
    Older devices don't know "note" and leave it out, which changes nothing.
Every device keeps its own full copy, so it works offline and catches up later.
"""
import hashlib
import json
import re
import uuid

import kinds
import pet_core

PROFILE = ("name", "look", "personality", "theme")
THEMES = ("auto",) + kinds.THEMES
KEEP_FINISHED = 180 * 86_400_000          # remember finished reminders this long, so an old device can't bring them back
JUST_DUE_BEFORE, JUST_DUE_AFTER = 120_000, 600_000
MAX_REMINDERS = 2000
MAX_NOTES, NOTE_LEN = 1000, 8000
_ID = re.compile(r"[0-9a-z]{4,40}")
_REPEAT = re.compile(r"daily|weekdays|weekly:[0-6]")


def new_id():
    return uuid.uuid4().hex[:16]


def empty():
    return {"rem": {}, "prof": {}, "note": {}, "pet": pet_core.empty()}


def _ms(v):
    try:
        v = int(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return v if 0 <= v < 10 ** 14 else None


def clean_value(key, v):
    """A profile setting from another device, checked. None = not usable."""
    if key == "look":
        if not isinstance(v, dict):
            return None
        out = {str(k)[:20]: str(x)[:20] for k, x in list(v.items())[:10] if isinstance(x, (str, int))}
        return out or None
    if not isinstance(v, str):
        return None
    v = v.strip()
    if key == "name":
        return " ".join(v.split())[:40] or None
    if key == "theme":
        return v if v in THEMES else None
    return v[:4000]


def clean(state):
    """Only well-formed entries of a state from a file or another device."""
    out = empty()
    if not isinstance(state, dict):
        return out
    rem = state.get("rem")
    for k, e in (list(rem.items()) if isinstance(rem, dict) else []):
        if not (isinstance(k, str) and _ID.fullmatch(k) and isinstance(e, dict)):
            continue
        if "x" in e:
            x = _ms(e["x"])
            if x is not None:
                out["rem"][k] = {"x": x, "f": 1 if e.get("f") == 1 else 0}
            continue
        d, t, r = _ms(e.get("d")), e.get("t"), e.get("r") or ""
        if d is None or not isinstance(t, str) or not t.strip():
            continue
        out["rem"][k] = {"d": d, "t": t[:500], "r": r if isinstance(r, str) and _REPEAT.fullmatch(r) else ""}
        if len(out["rem"]) >= 5 * MAX_REMINDERS:
            break
    prof = state.get("prof")
    for key in PROFILE:
        e = prof.get(key) if isinstance(prof, dict) else None
        if isinstance(e, dict):
            v, u = clean_value(key, e.get("v")), _ms(e.get("u"))
            if v is not None and u is not None:
                out["prof"][key] = {"v": v, "u": u}
    note = state.get("note")
    for k, e in (list(note.items()) if isinstance(note, dict) else []):
        if not (isinstance(k, str) and _ID.fullmatch(k) and isinstance(e, dict)):
            continue
        if "x" in e:
            x = _ms(e["x"])
            if x is not None:
                out["note"][k] = {"x": x}
        else:
            t, c, u = e.get("t"), _ms(e.get("c")), _ms(e.get("u"))
            if isinstance(t, str) and t.strip() and c is not None and u is not None:
                out["note"][k] = {"t": t[:NOTE_LEN], "c": c, "u": u}
        if len(out["note"]) >= 5 * MAX_NOTES:
            break
    out["pet"] = pet_core.clean(state.get("pet"))
    return out


def stamp_reminders(state, reminders, now):
    """Record this device's reminder list ({"id", "due" in seconds, "text", "repeat"}) in the state.
    Reminders without an id get one. Ones that are gone are marked finished (went off, if they were due)."""
    rem = state["rem"]
    here = set()
    for r in reminders:
        if not (isinstance(r.get("id"), str) and _ID.fullmatch(r["id"])) or r["id"] in here or "x" in rem.get(r["id"], {}):
            r["id"] = new_id()
        here.add(r["id"])
        rem[r["id"]] = {"d": int(round(r["due"] * 1000)), "t": str(r["text"])[:500], "r": r.get("repeat") or ""}
    for k, e in rem.items():
        if k not in here and "x" not in e:
            rem[k] = {"x": now, "f": 1 if e["d"] <= now else 0}
    for k in [k for k, e in rem.items() if "x" in e and e["x"] < now - KEEP_FINISHED]:
        del rem[k]


def stamp_notes(state, notes, now):
    """Record this device's notes ({"id", "text", "c", "u"}, times in ms). Notes without an id get one; ones that are gone
    are marked deleted. A note whose text didn't change keeps its time."""
    note = state.setdefault("note", {})
    here = set()
    for n in notes:
        if not (isinstance(n.get("id"), str) and _ID.fullmatch(n["id"])) or n["id"] in here or "x" in note.get(n["id"], {}):
            n["id"] = new_id()
        here.add(n["id"])
        text = str(n.get("text") or "")[:NOTE_LEN]
        old = note.get(n["id"])
        if old is None or old["t"] != text:
            c, u = _ms(n.get("c")), _ms(n.get("u")) or now
            if old is not None:
                u = max(u, old["u"] + 1)         # an edit is always newer than what it replaced
            note[n["id"]] = {"t": text, "c": now if c is None else c, "u": u}
    for k, e in note.items():
        if k not in here and "x" not in e:
            note[k] = {"x": now}
    for k in [k for k, e in note.items() if "x" in e and e["x"] < now - KEEP_FINISHED]:
        del note[k]


def to_notes(state):
    """The notes this device should have, newest first."""
    out = [{"id": k, "text": e["t"], "c": e["c"], "u": e["u"]} for k, e in state.get("note", {}).items() if "x" not in e]
    return sorted(out, key=lambda n: -n["u"])[:MAX_NOTES]


def stamp_profile(state, values, now, first=0, norm_look=None):
    """Record this device's settings. A changed one is stamped now; one never seen before gets `first`
    (1 on the home, 0 on the others, so a device that joins takes on the home's bot).
    norm_look: how this device reads a look (it may not know every part), so reading it isn't taken for a change."""
    prof = state["prof"]
    for key in PROFILE:
        v = clean_value(key, values.get(key))
        if v is None:
            continue
        old = prof.get(key)
        if old is None:
            prof[key] = {"v": v, "u": first}
        elif (norm_look(old["v"]) if key == "look" and norm_look else old["v"]) != v:
            prof[key] = {"v": v, "u": max(now, old["u"] + 1)}


def merge(mine, theirs, now, theirs_win=False):
    """Returns (merged state, reminders that just went off on the other device and should show here too)."""
    out = {"rem": dict(mine["rem"]), "prof": dict(mine["prof"]), "note": dict(mine.get("note", {})),
           "pet": pet_core.merge(mine["pet"], theirs["pet"], theirs_win)}
    show = []
    for k, t in theirs["rem"].items():
        m = out["rem"].get(k)
        if m is None:
            if "x" not in t or t["x"] >= now - KEEP_FINISHED:
                out["rem"][k] = t
            continue
        if "x" in m:
            if "x" in t:
                out["rem"][k] = {"x": max(m["x"], t["x"]), "f": max(m["f"], t["f"])}
            continue
        if "x" not in t and t["d"] <= m["d"]:
            continue
        out["rem"][k] = t
        went_off = t["f"] == 1 if "x" in t else True
        if went_off and now - JUST_DUE_AFTER <= m["d"] <= now + JUST_DUE_BEFORE:
            show.append({"id": k, **m})
    for key, t in theirs["prof"].items():
        m = out["prof"].get(key)
        if m is None or t["u"] > m["u"] or (theirs_win and t["u"] == m["u"]):
            out["prof"][key] = t
    for k, t in theirs.get("note", {}).items():
        m = out["note"].get(k)
        if m is None:
            if "x" not in t or t["x"] >= now - KEEP_FINISHED:
                out["note"][k] = t
        elif "x" in m:
            if "x" in t:
                out["note"][k] = {"x": max(m["x"], t["x"])}
        elif "x" in t or t["u"] > m["u"] or (theirs_win and t["u"] == m["u"]):
            out["note"][k] = t
    return out, show


def drop_doubles(state, now):
    """The same reminder made on two devices before they shared (say, from the setup QR code): keep one."""
    seen = {}
    for k in sorted(k for k, e in state["rem"].items() if "x" not in e):
        e = state["rem"][k]
        key = (e["t"].strip().lower(), e["r"])
        if any(abs(e["d"] - d) < 60_000 for d in seen.get(key, [])):
            state["rem"][k] = {"x": now, "f": 0}
        else:
            seen.setdefault(key, []).append(e["d"])


def live(state):
    return {k: e for k, e in state["rem"].items() if "x" not in e}


def to_reminders(state, current):
    """The reminder list this device should have, keeping its own copies where nothing changed."""
    have = {r.get("id"): r for r in current}
    out = []
    for k, e in live(state).items():
        r = have.get(k)
        if r is None or int(round(r["due"] * 1000)) != e["d"] or str(r["text"])[:500] != e["t"]:
            r = {"due": e["d"] / 1000, "text": e["t"], "id": k}
            if e["r"]:
                r["repeat"] = e["r"]
        out.append(r)
    return sorted(out, key=lambda r: r["due"])[:MAX_REMINDERS]


def values(state):
    return {k: e["v"] for k, e in state["prof"].items()}


def rev(state):
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()[:16]


def answer(state, request, now):
    """The home's side of a sync. request: {"rev": last one it saw, "state": its copy, if anything changed there}.
    Returns (new state, reply, reminders to show)."""
    show = []
    if request.get("state") is not None:
        state, show = merge(state, clean(request["state"]), now)
        drop_doubles(state, now)
    r = rev(state)
    reply = {"ok": True, "rev": r}
    if request.get("rev") != r:
        reply["state"] = state
    return state, reply, show
