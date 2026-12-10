"""Shared notepad pages: share a page with a bot friend and you both see it, and either of you can write on it.

Over the bot link (botlink.py), sealed like everything else between friends:
    POST /page   {"page": {"id", "text", "c", "u"}}   -> {"ok": true}     here's the page as it is now (the latest change wins)
    POST /page   {"page": {"id"}, "gone": true}        -> {"ok": true}     I've stopped sharing it (you keep your copy)

Who each page is shared with is in shared_pages.json, next to notes.json:
    {note id: {"with": {friend id: the change ("u") they have}, "from": friend id who shared it with me, or ""}}
A page is sent again whenever it's changed since a friend last got it: written here, on the Notes page, or on your phone
(your phone's changes come here by sync), so tick() just compares times. A friend who's away gets it when they're back.
A friend can only write on a page that's shared with them, never on your other notes. No Qt here (tests use it as is).
"""
import json
import os
import re
import threading

import notes as notelib
import sync_core

ID = re.compile(r"^[A-Za-z0-9_-]{4,40}$")


class PageShare:
    def __init__(self, path, link, on_event=None):
        """on_event(kind, note, friend name), from the tick() or receive() thread: "new" (a friend shared a page with you),
        "changed" (they wrote on it), "left" (they stopped sharing it)."""
        self.path, self.link, self.on_event = path, link, on_event
        self._lock = threading.RLock()
        self.data = self._read()

    # ---------------------------------------------------------------- saved
    def _read(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            return {k: {"with": {f: int(u) for f, u in (e.get("with") or {}).items()}, "from": str(e.get("from") or "")}
                    for k, e in d.items() if ID.match(k) and isinstance(e, dict)}
        except (OSError, ValueError, AttributeError, TypeError):
            return {}

    def _save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    # ---------------------------------------------------------------- asking
    def shared_with(self, nid):
        """The friend ids this page is shared with."""
        with self._lock:
            return list((self.data.get(nid) or {}).get("with", {}))

    def who(self, nid):
        """'Sam and Alex', or '' if it isn't shared."""
        names = [self.link.display(f) for f in self.shared_with(nid)]
        return (", ".join(names[:-1]) + " and " + names[-1]) if len(names) > 1 else "".join(names)

    def friends(self):
        """Friends you can share with: other people's Bolts, not your own devices."""
        return {fid: self.link.display(fid) for fid, f in self.link.friends.items() if not f.get("share")}

    def find_friend(self, name):
        name = name.strip().lower()
        fs = self.friends()
        return (next((f for f, n in fs.items() if n.lower() == name), None)
                or next((f for f, n in fs.items() if n.lower().startswith(name) or name in n.lower().split()), None))

    # ---------------------------------------------------------------- changing who
    def share(self, nid, fid):
        with self._lock:
            e = self.data.setdefault(nid, {"with": {}, "from": ""})
            e["with"].setdefault(fid, 0)                  # 0: they don't have it yet, so tick() sends it
            self._save()

    def unshare(self, nid, fid=None):
        """Stop sharing with one friend (or everyone). They keep their copy; it just stops changing."""
        with self._lock:
            e = self.data.get(nid)
            if not e:
                return []
            gone = [fid] if fid else list(e["with"])
            for f in gone:
                e["with"].pop(f, None)
            if not e["with"]:
                del self.data[nid]
            self._save()
        for f in gone:
            threading.Thread(target=self._send, args=(f, {"page": {"id": nid}, "gone": True}), daemon=True).start()
        return gone

    def _send(self, fid, obj):
        try:
            return bool(self.link._call(fid, "/page", obj, timeout=12).get("ok"))
        except Exception:
            return False

    # ---------------------------------------------------------------- sending
    def tick(self):
        """Send each shared page to whoever hasn't got its latest change. Call it from a thread every so often."""
        by_id = {n["id"]: n for n in notelib.everything()}
        with self._lock:
            jobs = []
            for nid, e in list(self.data.items()):
                n = by_id.get(nid)
                if n is None:                              # you tore it out: it stops being shared
                    for f in list(e["with"]):
                        jobs.append((nid, f, {"page": {"id": nid}, "gone": True}, None))
                    del self.data[nid]
                    continue
                for f, have in e["with"].items():
                    if n["u"] > have and f in self.link.friends:
                        jobs.append((nid, f, {"page": {k: n[k] for k in ("id", "text", "c", "u")}}, n["u"]))
            self._save()
        sent = 0
        for nid, f, obj, u in jobs:
            if self._send(f, obj) and u is not None:
                with self._lock:
                    e = self.data.get(nid)
                    if e and f in e["with"]:
                        e["with"][f] = max(e["with"][f], u)
                        self._save()
                sent += 1
        return sent

    # ---------------------------------------------------------------- receiving (botlink's /page)
    def receive(self, fid, obj):
        page = obj.get("page") if isinstance(obj.get("page"), dict) else {}
        nid = str(page.get("id", ""))
        if not ID.match(nid):
            return {"ok": False, "error": "bad page"}
        name = self.link.display(fid)
        with self._lock:
            e = self.data.get(nid)
            if obj.get("gone"):
                if e and fid in e["with"]:
                    e["with"].pop(fid)
                    if not e["with"]:
                        del self.data[nid]
                    self._save()
                    n = next((x for x in notelib.everything() if x["id"] == nid), None)
                    if n and self.on_event:
                        self.on_event("left", n, name)
                return {"ok": True}
            text = notelib.clean(str(page.get("text", "")))[:sync_core.NOTE_LEN]
            try:
                c, u = int(page.get("c")), int(page.get("u"))
            except (TypeError, ValueError):
                return {"ok": False, "error": "bad page"}
            if not text:
                return {"ok": False, "error": "empty"}
            mine = next((x for x in notelib.everything() if x["id"] == nid), None)
            if mine is not None and not (e and fid in e["with"]):
                return {"ok": False, "error": "not shared"}           # one of your own notes: a friend can't write on it
            if mine is None:
                notelib.put({"id": nid, "text": text, "c": c, "u": u})
                self.data[nid] = e = {"with": {fid: u}, "from": fid}
                self._save()
                kind = "new"
            elif u > mine["u"]:
                notelib.put({"id": nid, "text": text, "c": mine["c"], "u": u})
                e["with"][fid] = u
                self._save()
                kind = "changed"
            else:
                return {"ok": True}                        # ours is newer: tick() sends it back to them
        if self.on_event:
            self.on_event(kind, {"id": nid, "text": text, "c": c, "u": u}, name)
        return {"ok": True}
