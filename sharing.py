"""One shared bot on your own devices: one of them is the host, and the others keep in step with it.

The host is this PC unless you pick another of your devices (Bot friends… → Make it the host), say your phone.
A device that isn't the host asks the host over the bot link (a sealed /sync request), about every 20 seconds and right
after a change there. Every device answers, so moving the host never loses anything. Only a friend you've marked as your
own device ("share" in the friends list) gets an answer; everyone else is refused.
Shared: reminders, notes (notes.py), name, look, theme, personality, the pet game's progress, chat tabs and what he
remembers about you (chats.py), and your lists and weather city. Never shared: keys, passwords, voice and other settings,
and nothing that opens or runs things ("open my stuff", routines, scripts).
The rules for merging are in sync_core.py.

Your buddy's pictures go too (buddy_art.py), for a phone that asks for them (it sends "art": the id it has, or ""):
the phone draws built-in buddies itself, but needs these for one it doesn't know, like a plugin's custom character.
They're only sent when they've changed since the id the phone has, and older phones (which don't ask) never get them.
"""
import json
import os
import threading
import time

import buddy_art
import notes as notelib
import sync_core


class SharingMixin:
    def init_sharing(self, link, path, full_look, draw=None, art_info=None):
        """draw(painter, scale, pose, look) draws the buddy (bot.draw_robot); art_info(look) -> (name, is a robot).
        Without draw, phones just don't get pictures."""
        self._sync_path, self._norm_look = path, full_look
        self._art_draw, self._art_info, self._art_cache = draw, art_info, buddy_art.ArtCache()
        try:
            self.sync_state = sync_core.clean(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            self.sync_state = sync_core.empty()
        self._sync_saved = sync_core.rev(self.sync_state)
        if self.sharing and not self._reminders_ok:      # the list was lost or unreadable: the shared copy still has it
            self.reminders = sync_core.to_reminders(self.sync_state, [])
        if self.sharing and notelib.PATH is not None and not notelib.PATH.exists() and sync_core.to_notes(self.sync_state):
            notelib.replace_all(sync_core.to_notes(self.sync_state))        # the same for notes.json
        link.sync_request.connect(self.on_sync_request)
        self._client = {"rev": "", "sent": None, "busy": False, "again": False, "tell": "", "status": ""}
        from PySide6.QtCore import QTimer
        self._client_timer = QTimer(self)
        self._client_timer.timeout.connect(self.sync_with_host)
        self._client_timer.start(20_000)
        self._kick_timer = QTimer(self)
        self._kick_timer.setSingleShot(True)
        self._kick_timer.timeout.connect(self.sync_with_host)

    # ------------------------------------------------------------ the host
    def host_id(self):
        """The link id of the host (this PC's own id unless another device was picked)."""
        return sync_core.host(self.sync_state, self.link.id)

    def is_host(self):
        return self.host_id() == self.link.id

    def make_host(self, fid):
        """Make one of your devices (or this PC: its own link id) the host."""
        old = self.host_id()
        if fid == old:
            return
        self.stamp_shared()
        sync_core.set_host(self.sync_state, fid, int(time.time() * 1000))
        self._save_sync()
        if fid == self.link.id and old in self.link.friends:
            self._client["tell"] = old          # the old host must hear it from us, once
        self._client.update(rev="", sent=None)
        self.sync_soon()

    def sync_soon(self):
        """Something changed here: if another device is the host, tell it in a moment."""
        if self.sharing and (not self.is_host() or self._client["tell"]):
            self._kick_timer.start(700)

    def client_status(self):
        return self._client["status"]

    def sync_with_host(self):
        """When another device is the host: send what changed here and take what changed there."""
        c = self._client
        target = c["tell"] or ("" if self.is_host() else self.host_id())
        if not target or not (self.link.friends.get(target) or {}).get("share") or self.link.server is None:
            return
        if c["busy"]:
            c["again"] = True
            return
        self.stamp_shared(force=True)
        state = self.sync_state
        req = {"rev": c["rev"]}
        if state != c["sent"]:
            req["state"] = state
        asked = json.loads(json.dumps(state))
        c["busy"] = True

        def work():
            try:
                got, err = self.link._call(target, "/sync", req, timeout=25), None
            except Exception as e:
                got, err = None, str(e)
            self.skill_mgr.ui.emit(lambda: self._host_answered(target, asked, got, err))
        threading.Thread(target=work, daemon=True, name="bolt-sync").start()

    def _host_answered(self, target, asked, got, err):
        c = self._client
        c["busy"] = False
        if got is None or "error" in got:
            c["status"] = "Can't reach the host right now. I'll keep trying." if got is None else f"⚠ {got.get('error')}"
            if err:
                print("sync with the host failed:", err)
        else:
            c["sent"], c["rev"] = asked, got.get("rev", "")
            c["status"] = "✓ In step with the host"
            if target == c["tell"]:
                c["tell"] = ""
                c["rev"], c["sent"] = "", None
            theirs = got.get("state")
            if theirs is not None:
                now = int(time.time() * 1000)
                self.stamp_shared(force=True)
                merged, show = sync_core.merge(self.sync_state, sync_core.clean(theirs), now, theirs_win=True)
                if merged == sync_core.clean(theirs):
                    c["sent"] = json.loads(json.dumps(merged))
                before = sync_core.rev(self.sync_state)
                self.sync_state = merged
                if sync_core.rev(merged) != before:
                    self._apply_shared()
                if show:
                    self.show_reminder([(e["t"], "") for e in show])
        if c["again"]:
            c["again"] = False
            self.sync_soon()

    @property
    def sharing(self):
        return any(f.get("share") for f in self.link.friends.values())

    def set_share(self, fid, on):
        """Share this bot with a friend that is really your own device (or stop)."""
        f = self.link.friends.get(fid)
        if not f:
            return
        if on:
            f["share"] = True
            self.stamp_shared()
        else:
            for k in ("share", "skills", "files", "run"):      # what it may ask for goes too (asking.py)
                f.pop(k, None)
        self.link.save_friends()

    def stamp_shared(self, force=False):
        """Note what's changed here. Called whenever reminders are saved, and before every sync."""
        if not self.sharing:
            return
        now, new = int(time.time() * 1000), any(not r.get("id") for r in self.reminders)
        for key, value in self._my_kv().items():
            sync_core.stamp_kv(self.sync_state, key, value, now)
        sync_core.stamp_reminders(self.sync_state, self.reminders, now)
        if notelib.PATH is not None and notelib.readable():
            sync_core.stamp_notes(self.sync_state, notelib.everything(), now)
        sync_core.stamp_profile(self.sync_state, self._my_profile(), now, first=1 if self.is_host() else 0,
                                norm_look=self._norm_look)
        self._save_sync()
        if new:
            self.write_reminders()       # keep the ids: after a restart they'd look like different reminders
        if not force:
            self.sync_soon()

    def _my_kv(self):
        """Skills' data that's shared: your lists, and the weather's city and units."""
        out = {}
        try:
            from skills import DATA_DIR
            p = DATA_DIR / "lists.json"
            if p.exists():
                lists = json.loads(p.read_text(encoding="utf-8")).get("lists")    # lists.json is {"lists": {name: [items]}}
                if isinstance(lists, dict):
                    out["lists"] = lists
        except (OSError, ValueError):
            pass
        w = (self.cfg.get("skills") or {}).get("weather")
        if isinstance(w, dict) and w.get("city"):
            out["weather"] = {k: w[k] for k in ("city", "units") if isinstance(w.get(k), str)}
        return out

    def _apply_kv(self):
        lists = sync_core.kv(self.sync_state, "lists")
        mine = self._my_kv()
        if isinstance(lists, dict) and lists != mine.get("lists"):
            try:
                from skills import DATA_DIR
                p = DATA_DIR / "lists.json"
                clean = {str(k)[:60]: [str(i)[:200] for i in v][:500] for k, v in list(lists.items())[:100] if isinstance(v, list)}
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    data = {}
                data = data if isinstance(data, dict) else {}
                data["lists"] = clean
                tmp = p.with_suffix(".tmp")
                tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, p)
            except OSError as e:
                print("couldn't save the shared lists:", e)
        w = sync_core.kv(self.sync_state, "weather")
        if isinstance(w, dict) and isinstance(w.get("city"), str) and w != mine.get("weather"):
            ws = self.cfg.setdefault("skills", {}).setdefault("weather", {})
            ws["city"] = w["city"][:80]
            if w.get("units") in ("fahrenheit", "celsius"):
                ws["units"] = w["units"]
            self.skill_mgr.save_config(self.cfg)

    def _my_profile(self):
        return {"name": self.cfg.get("name", "Bolt"), "look": self._norm_look(self.cfg.get("look")),
                "theme": self._sync_theme(), "personality": self.cfg.get("personality", "")}

    def _sync_theme(self):
        """A plugin's theme (themes.add) goes to the phone as the built-in one it's most like."""
        import themes
        t = self.cfg.get("theme", "auto")
        if t == "auto":                  # "Match buddy" with a plugin buddy that brings its own theme
            t = themes.BUDDY.get((self.cfg.get("look") or {}).get("animal"), "auto")
        return themes.like(t)

    def _save_sync(self):
        r = sync_core.rev(self.sync_state)
        if r == self._sync_saved:
            return
        try:
            tmp = self._sync_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.sync_state), encoding="utf-8")
            os.replace(tmp, self._sync_path)
            self._sync_saved = r
        except OSError as e:
            print("couldn't save the shared state:", e)

    def on_sync_request(self, req):
        """On the GUI thread; the link's thread waits for the answer."""
        reply = {"error": "sharing is off"}
        try:
            if (self.link.friends.get(req["fid"]) or {}).get("share"):
                reply = self._sync(req["obj"])
                seen = getattr(self, "routine_phone_seen", None)      # routines that start when your phone connects or goes
                if seen:
                    seen(req["fid"])
        except Exception as e:
            print("sync failed:", e)
            reply = {"error": "sync failed"}
        self.link.decide(req["token"], reply)

    def _sync(self, obj):
        self.stamp_shared()
        before = self._sync_saved
        self.sync_state, reply, show = sync_core.answer(self.sync_state, obj, int(time.time() * 1000))
        if reply["rev"] != before:
            self._apply_shared()
        if show:
            self.show_reminder([(e["t"], "") for e in show])
        if isinstance(obj.get("art"), str):              # a phone that can show pictures of buddies it doesn't know
            art = self.buddy_art()
            if art and art["id"] != obj["art"]:
                reply["art"] = art
        return reply

    def buddy_art(self):
        """Pictures of the buddy as this PC draws him now (buddy_art.py), or None. Drawn again only when needed."""
        if not self._art_draw:
            return None
        look = self._norm_look(self.cfg.get("look"))

        def make():
            label, robot = self._art_info(look) if self._art_info else ("", False)
            return buddy_art.render(self._art_draw, look, label=label, robot=robot)
        try:
            return self._art_cache.get(look, time.time(), make)
        except Exception as e:
            print("couldn't make the buddy's pictures for the phone:", e)
            return None

    def _apply_shared(self):
        self._save_sync()
        self.pet_changed()
        self._apply_kv()
        if hasattr(self, "chats_changed"):
            self.chats_changed()
        for name in ("_memories_page", "_todos_page"):
            page = getattr(self, name, None)
            if page is not None:
                page()
        if notelib.PATH is not None:
            shared = sync_core.to_notes(self.sync_state)
            key = lambda ns: sorted((n["id"], n["text"], n["u"]) for n in ns)      # noqa: E731
            if key(shared) != key(notelib.everything()):
                notelib.replace_all(shared)
        merged = sync_core.to_reminders(self.sync_state, self.reminders)
        reminders_changed = merged != self.reminders
        self.reminders = merged
        mine, changed = self._my_profile(), {}
        for k, v in sync_core.values(self.sync_state).items():
            if k == "theme" and sync_core.clean_value(k, mine[k]) is None:
                continue                 # a plugin's theme that isn't loaded right now: keep it
            if (self._norm_look(v) if k == "look" else v) != sync_core.clean_value(k, mine[k]):
                changed[k] = v
        if changed:
            self.apply_customization({"look": self.cfg.get("look") or {}, **changed})
        if reminders_changed:
            self.save_reminders()        # last: saving also notes this PC's settings, so they must be the new ones by now
