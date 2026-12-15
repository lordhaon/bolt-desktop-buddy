"""One shared bot on several devices: what gets shared, and how two copies are merged.

No Qt and no Windows here (the phone has the same rules in Sync.kt), so a "home" for the bot could run anywhere.

The shared state (plain JSON, times in epoch milliseconds):
  {"rem":  {id: {"d": due, "t": text, "r": "" | "daily" | "weekdays" | "weekly:N"}     a live reminder
                {"x": when it went away, "f": 1 if it went off, 0 if you deleted it}},  a finished one
   "prof": {"name" | "look" | "personality" | "theme": {"v": value, "u": when you changed it}},
   "note": {id: {"t": text, "c": when it was made, "u": when it was last changed}    a note (notes.py)
                {"x": when it was deleted}},
   "pet":  the pet game's progress (pet_core.py),
   "chat": {id: {"n": tab name, "u": when it was named, "c": made, "k": cleared up to (0 = never),   a chat tab
                 "m": {id: {"r": "u" you | "a" him, "t": text, "at": when}}}                        and its messages
                {"x": when the tab was closed}},
   "mem":  {id: {"t": a fact about you, "c": made, "u": changed, "s": "you" told him | "auto" he worked it out}
                {"x": when he forgot it}},
   "todo": {id: {"t": a to-do, "z": "quick" | "normal" | "big" | "huge", "c": made, "u": changed,
                 "d": when it was ticked off (0 = not yet), "p": 1 once its XP was paid}
                {"x": when it was removed}},
   "kv":   {"lists" | "weather": {"v": a skill's saved data, "u": when it changed}},
   "host": {"v": the link id of the device that's the host, "u": when it was picked}}

The host: the device the others sync with. Its copy wins a tie, and a device that joins takes on its bot. Any of your
own devices can be it (the PC, if nobody picked one). Every device still answers a sync, so moving the host is safe.

Merging:
  * A finished reminder always wins (ids are never reused), so deleting on one device can't be undone by another.
  * Two live copies of a repeating reminder: the later due time wins (one of them already rolled on).
  * Profile settings: the latest change wins. On a tie the home's copy does.
  * Notes: a deleted note always wins (ids are never reused); otherwise the latest change wins, on a tie the home's copy.
    Older devices don't know "note" and leave it out, which changes nothing.
  * Chat tabs: a closed tab stays closed (ids are never reused; the fixed tabs "main" and "watch" are cleared instead).
    The name: the latest change wins. Messages from both are kept (each has its own id), then only the newest
    MSGS_PER_TAB; "k" (cleared up to) is the later of the two, and messages from before it go.
  * Memories and to-dos: like notes. A to-do's "p" (XP paid) is kept from either copy, so it never pays twice.
  * Memories: like notes. Skill data and the host: the latest change wins.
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
MAX_TABS, MSGS_PER_TAB, MSG_LEN, TAB_NAME = 20, 80, 2000, 30
FIXED_TABS = {"main": "Chat", "watch": "Watch"}      # every device has these; they can be cleared but not closed
MAX_MEMS, MEM_LEN = 300, 300
MAX_TODOS, TODO_LEN = 300, 200
SIZES = {"quick": 10, "normal": 20, "big": 35, "huge": 70}     # XP for ticking off a to-do of that size
SIZE_ICONS = {"quick": "⚡", "normal": "🔧", "big": "💪", "huge": "🏔️"}
TODO_MIN_AGE = 120_000                    # a to-do pays only if it was on the list this long (for doing, not typing)
DONE_SHOWN = 3 * 86_400_000               # ticked-off to-dos stay on the list (crossed out) this long
KV_KEYS = ("lists", "weather")                       # data only: nothing in them opens or runs anything
KV_SIZE = 200_000
_ID = re.compile(r"[0-9a-z]{4,40}")
_LINK_ID = re.compile(r"[0-9A-Za-z_-]{4,80}")
_REPEAT = re.compile(r"daily|weekdays|weekly:[0-6]")


def new_id():
    return uuid.uuid4().hex[:16]


def empty():
    return {"rem": {}, "prof": {}, "note": {}, "pet": pet_core.empty(), "chat": {}, "mem": {}, "todo": {}, "kv": {}, "host": {}}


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
    out["chat"] = _clean_chat(state.get("chat"))
    out["mem"] = _clean_mem(state.get("mem"))
    out["todo"] = _clean_todo(state.get("todo"))
    kv = state.get("kv")
    for key in KV_KEYS:
        e = kv.get(key) if isinstance(kv, dict) else None
        if isinstance(e, dict) and _ms(e.get("u")) is not None and isinstance(e.get("v"), (dict, list)):
            try:
                if len(json.dumps(e["v"])) <= KV_SIZE:
                    out["kv"][key] = {"v": e["v"], "u": _ms(e["u"])}
            except (TypeError, ValueError):
                pass
    h = state.get("host")
    if isinstance(h, dict) and isinstance(h.get("v"), str) and _LINK_ID.fullmatch(h["v"]) and _ms(h.get("u")) is not None:
        out["host"] = {"v": h["v"], "u": _ms(h["u"])}
    return out


def _clean_chat(chat):
    out = {}
    for k, e in (list(chat.items()) if isinstance(chat, dict) else []):
        if not (isinstance(k, str) and _ID.fullmatch(k) and isinstance(e, dict)):
            continue
        if "x" in e:
            x = _ms(e["x"])
            if x is not None and k not in FIXED_TABS:
                out[k] = {"x": x}
            continue
        n = e.get("n")
        u, c, kk = _ms(e.get("u")), _ms(e.get("c")), _ms(e.get("k") or 0)
        if not isinstance(n, str) or u is None or c is None or kk is None:
            continue
        msgs = {}
        m = e.get("m")
        for mid, x in (list(m.items()) if isinstance(m, dict) else []):
            if not (isinstance(mid, str) and _ID.fullmatch(mid) and isinstance(x, dict)):
                continue
            at, t = _ms(x.get("at")), x.get("t")
            if at is None or x.get("r") not in ("u", "a") or not isinstance(t, str) or not t.strip() or at <= kk:
                continue
            msgs[mid] = {"r": x["r"], "t": t[:MSG_LEN], "at": at}
        out[k] = {"n": " ".join(n.split())[:TAB_NAME] or FIXED_TABS.get(k, "Chat"), "u": u, "c": c, "k": kk,
                  "m": _newest(msgs)}
        if len(out) >= 5 * MAX_TABS:
            break
    return out


def _newest(msgs):
    """Only the newest MSGS_PER_TAB messages."""
    if len(msgs) <= MSGS_PER_TAB:
        return msgs
    keep = sorted(msgs, key=lambda i: (msgs[i]["at"], i))[-MSGS_PER_TAB:]
    return {i: msgs[i] for i in keep}


def _clean_mem(mem):
    out = {}
    for k, e in (list(mem.items()) if isinstance(mem, dict) else []):
        if not (isinstance(k, str) and _ID.fullmatch(k) and isinstance(e, dict)):
            continue
        if "x" in e:
            x = _ms(e["x"])
            if x is not None:
                out[k] = {"x": x}
            continue
        t, c, u = e.get("t"), _ms(e.get("c")), _ms(e.get("u"))
        if isinstance(t, str) and t.strip() and c is not None and u is not None:
            out[k] = {"t": " ".join(t.split())[:MEM_LEN], "c": c, "u": u, "s": "auto" if e.get("s") == "auto" else "you"}
        if len(out) >= 5 * MAX_MEMS:
            break
    return out


def _clean_todo(todo):
    out = {}
    for k, e in (list(todo.items()) if isinstance(todo, dict) else []):
        if not (isinstance(k, str) and _ID.fullmatch(k) and isinstance(e, dict)):
            continue
        if "x" in e:
            x = _ms(e["x"])
            if x is not None:
                out[k] = {"x": x}
            continue
        t, c, u, d = e.get("t"), _ms(e.get("c")), _ms(e.get("u")), _ms(e.get("d") or 0)
        if isinstance(t, str) and t.strip() and c is not None and u is not None and d is not None:
            out[k] = {"t": " ".join(t.split())[:TODO_LEN], "z": e.get("z") if e.get("z") in SIZES else "normal",
                      "c": c, "u": u, "d": d, "p": 1 if e.get("p") == 1 else 0}
        if len(out) >= 5 * MAX_TODOS:
            break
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
           "pet": pet_core.merge(mine["pet"], theirs["pet"], theirs_win),
           "chat": merge_chat(mine.get("chat", {}), theirs.get("chat", {}), theirs_win),
           "mem": dict(mine.get("mem", {})), "todo": dict(mine.get("todo", {})), "kv": dict(mine.get("kv", {})), "host": dict(mine.get("host", {}))}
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
    for k, t in theirs.get("mem", {}).items():
        m = out["mem"].get(k)
        if m is None:
            if "x" not in t or t["x"] >= now - KEEP_FINISHED:
                out["mem"][k] = t
        elif "x" in m:
            if "x" in t:
                out["mem"][k] = {"x": max(m["x"], t["x"])}
        elif "x" in t or t["u"] > m["u"] or (theirs_win and t["u"] == m["u"]):
            out["mem"][k] = t
    for k, t in theirs.get("todo", {}).items():
        m = out["todo"].get(k)
        if m is None:
            if "x" not in t or t["x"] >= now - KEEP_FINISHED:
                out["todo"][k] = t
        elif "x" in m:
            if "x" in t:
                out["todo"][k] = {"x": max(m["x"], t["x"])}
        elif "x" in t:
            out["todo"][k] = t
        else:
            pick = t if t["u"] > m["u"] or (theirs_win and t["u"] == m["u"]) else m
            out["todo"][k] = {**pick, "p": max(m["p"], t["p"])}
    for k, t in theirs.get("kv", {}).items():
        m = out["kv"].get(k)
        if m is None or t["u"] > m["u"] or (theirs_win and t["u"] == m["u"]):
            out["kv"][k] = t
    t, m = theirs.get("host") or {}, out["host"]
    if t and (not m or t["u"] > m["u"] or (theirs_win and t["u"] == m["u"])):
        out["host"] = t
    return out, show


def merge_chat(mine, theirs, theirs_win=False):
    out = dict(mine)
    for k, t in theirs.items():
        m = out.get(k)
        if m is None:
            out[k] = t
        elif "x" in m or "x" in t:
            if k not in FIXED_TABS:
                out[k] = {"x": max(m.get("x", 0), t.get("x", 0))}
        else:
            name = t if (t["u"] > m["u"] or (theirs_win and t["u"] == m["u"])) else m
            kk = max(m["k"], t["k"])
            msgs = {i: x for i, x in {**m["m"], **t["m"]}.items() if x["at"] > kk}
            out[k] = {"n": name["n"], "u": name["u"], "c": min(m["c"], t["c"]), "k": kk, "m": _newest(msgs)}
    return out


# ---------------------------------------------------------------- chat tabs (this device's view of "chat")
def tabs(state):
    """The open tabs, oldest first, with the fixed ones always there: [(id, name)]."""
    chat = state.setdefault("chat", {})
    for k, name in FIXED_TABS.items():
        if k not in chat or "x" in chat[k]:
            chat[k] = {"n": name, "u": 0, "c": 0, "k": 0, "m": {}}
    live = [(e["c"], k) for k, e in chat.items() if "x" not in e]
    order = sorted(live, key=lambda ck: (ck[1] != "main", ck[1] != "watch", ck[0], ck[1]))
    return [(k, chat[k]["n"]) for _, k in order]


def new_tab(state, name, now):
    tabs(state)
    if sum(1 for e in state["chat"].values() if "x" not in e) >= MAX_TABS:
        return None
    k = new_id()
    state["chat"][k] = {"n": " ".join(str(name).split())[:TAB_NAME] or "Chat", "u": now, "c": now, "k": 0, "m": {}}
    return k


def rename_tab(state, k, name, now):
    e = state.get("chat", {}).get(k)
    name = " ".join(str(name).split())[:TAB_NAME]
    if e and "x" not in e and name and name != e["n"]:
        e.update(n=name, u=max(now, e["u"] + 1))


def close_tab(state, k, now):
    """Closing a fixed tab just clears it."""
    e = state.get("chat", {}).get(k)
    if not e or "x" in e:
        return
    if k in FIXED_TABS:
        clear_tab(state, k, now)
    else:
        state["chat"][k] = {"x": now}


def clear_tab(state, k, now):
    e = state.get("chat", {}).get(k)
    if e and "x" not in e:
        e["k"] = max(now, max((x["at"] for x in e["m"].values()), default=0))
        e["m"] = {}


def add_msg(state, k, role, text, now):
    """Keep a message in a tab. Returns its id, or None (no such tab, or nothing to keep)."""
    tabs(state)
    e = state["chat"].get(k)
    text = str(text or "").strip()[:MSG_LEN]
    if not e or "x" in e or role not in ("u", "a") or not text:
        return None
    at = max(now, e["k"] + 1, max((x["at"] for x in e["m"].values()), default=0) + 1)   # always after what's there
    mid = new_id()
    e["m"][mid] = {"r": role, "t": text, "at": at}
    e["m"] = _newest(e["m"])
    return mid


def messages(state, k):
    """A tab's messages, oldest first: [{"r", "t", "at"}]."""
    e = state.get("chat", {}).get(k)
    if not e or "x" in e:
        return []
    return [e["m"][i] for i in sorted(e["m"], key=lambda i: (e["m"][i]["at"], i))]


def drop_old_tabs(state, now):
    """Closed tabs, and to-dos removed long ago, can go; to-dos ticked off a while ago are removed."""
    for k in [k for k, e in state.get("chat", {}).items() if "x" in e and e["x"] < now - KEEP_FINISHED]:
        del state["chat"][k]
    todo = state.get("todo", {})
    for k, e in list(todo.items()):
        if "x" in e:
            if e["x"] < now - KEEP_FINISHED:
                del todo[k]
        elif e["d"] and e["d"] < now - DONE_SHOWN:
            todo[k] = {"x": now}


# ---------------------------------------------------------------- memories
def memories(state):
    """What he remembers, oldest first: [{"id", "t", "s"}]."""
    mem = state.get("mem", {})
    return [{"id": k, "t": mem[k]["t"], "s": mem[k]["s"]}
            for k in sorted((k for k, e in mem.items() if "x" not in e), key=lambda k: (mem[k]["c"], k))]


def _words(s):
    return set(re.findall(r"[a-z0-9]+", s.lower().replace("'s", ""))) - {"the", "a", "an", "is", "are", "my", "i", "user", "users"}


def remember(state, text, now, source="you"):
    """Keep a fact. Returns its id, or None (empty, already known, or too many)."""
    text = " ".join(str(text or "").split()).strip(" .")[:MEM_LEN]
    if not text or not _words(text):
        return None
    mem = state.setdefault("mem", {})
    if any(_words(m["t"]) == _words(text) for m in memories(state)):
        return None
    if len(memories(state)) >= MAX_MEMS:
        oldest_auto = next((m["id"] for m in memories(state) if m["s"] == "auto"), None)
        if oldest_auto is None:
            return None
        mem[oldest_auto] = {"x": now}
    k = new_id()
    mem[k] = {"t": text, "c": now, "u": now, "s": "auto" if source == "auto" else "you"}
    return k


def forget(state, k, now):
    mem = state.get("mem", {})
    if k in mem and "x" not in mem[k]:
        mem[k] = {"x": now}
        return True
    return False


def find_memories(state, about):
    """Memories that mention all the words of `about`."""
    words = [w for w in re.findall(r"[a-z0-9']+", str(about).lower()) if w not in ("my", "the", "a", "about", "that", "i")]
    return [m for m in memories(state) if words and all(w in m["t"].lower() for w in words)]


# ---------------------------------------------------------------- to-dos
def todos(state):
    """The list: open ones oldest first, then the ticked-off ones, newest first. [{"id", "t", "z", "d", "p"}]"""
    todo = state.get("todo", {})
    live = [(k, e) for k, e in todo.items() if "x" not in e]
    open_ = sorted((x for x in live if not x[1]["d"]), key=lambda x: (x[1]["c"], x[0]))
    done = sorted((x for x in live if x[1]["d"]), key=lambda x: (-x[1]["d"], x[0]))
    return [{"id": k, "t": e["t"], "z": e["z"], "d": e["d"], "p": e["p"]} for k, e in open_ + done]


def add_todo(state, text, now, size="normal"):
    """Returns its id, or None (empty, already on the list, or too many)."""
    text = " ".join(str(text or "").split()).strip(" .")[:TODO_LEN]
    if not text or not _words(text):
        return None
    if any(not t["d"] and _words(t["t"]) == _words(text) for t in todos(state)):
        return None
    if sum(1 for t in todos(state) if not t["d"]) >= MAX_TODOS:
        return None
    k = new_id()
    state.setdefault("todo", {})[k] = {"t": text, "z": size if size in SIZES else "normal", "c": now, "u": now, "d": 0, "p": 0}
    return k


def _todo_edit(state, k, now, **change):
    e = state.get("todo", {}).get(k)
    if not e or "x" in e:
        return None
    e.update(change, u=max(now, e["u"] + 1))
    return e


def tick_todo(state, k, now):
    """Tick it off. Returns the XP it earns: 0 if it's already done, already paid, or was only just added."""
    e = state.get("todo", {}).get(k)
    if not e or "x" in e or e["d"]:
        return 0
    pays = not e["p"] and now - e["c"] >= TODO_MIN_AGE
    _todo_edit(state, k, now, d=now, p=1 if pays else e["p"])
    return SIZES[e["z"]] if pays else 0


def untick_todo(state, k, now):
    """Back on the list. Its XP stays paid (so ticking it again pays nothing)."""
    return _todo_edit(state, k, now, d=0) is not None


def size_todo(state, k, size, now):
    if size in SIZES:
        e = state.get("todo", {}).get(k)
        if e and "x" not in e and not e["d"] and e["z"] != size:
            _todo_edit(state, k, now, z=size)


def remove_todo(state, k, now):
    todo = state.get("todo", {})
    if k in todo and "x" not in todo[k]:
        todo[k] = {"x": now}
        return True
    return False


def find_todos(state, about, done=False):
    """Open (or, with done, ticked-off) to-dos that mention all the words of `about`."""
    words = [w for w in re.findall(r"[a-z0-9']+", str(about).lower()) if w not in ("my", "the", "a", "an", "to", "off", "that", "i")]
    return [t for t in todos(state) if bool(t["d"]) == done and words and all(w in t["t"].lower() for w in words)]


def done_since(state, since):
    """(how many to-dos were ticked off since then, the XP they paid)."""
    got = [t for t in todos(state) if t["d"] >= since and t["d"]]
    return len(got), sum(SIZES[t["z"]] for t in got if t["p"])


# ---------------------------------------------------------------- skill data and the host
def stamp_kv(state, key, value, now):
    """This device's copy of a skill's data. Stamped only when it changed."""
    if key not in KV_KEYS or not isinstance(value, (dict, list)):
        return
    kv = state.setdefault("kv", {})
    old = kv.get(key)
    if old is None or old["v"] != value:
        kv[key] = {"v": value, "u": now if old is None else max(now, old["u"] + 1)}


def kv(state, key):
    e = state.get("kv", {}).get(key)
    return e["v"] if e else None


def host(state, default=""):
    return (state.get("host") or {}).get("v") or default


def set_host(state, link_id, now):
    old = state.get("host") or {}
    if old.get("v") != link_id:
        state["host"] = {"v": link_id, "u": max(now, old.get("u", 0) + 1)}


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
        drop_old_tabs(state, now)
    r = rev(state)
    reply = {"ok": True, "rev": r}
    if request.get("rev") != r:
        reply["state"] = state
    return state, reply, show
