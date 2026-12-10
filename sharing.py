"""One shared bot: this PC is the home, and your own devices (the phone app) keep in step with it.

A device asks over the bot link (a sealed /sync request), about every 20 seconds and right after a change there.
Only a friend you've marked as your own device ("share" in the friends list) gets an answer; everyone else is refused.
Shared: reminders, notes (notes.py), name, look, theme, personality, and the pet game's progress. Never shared: keys, passwords, voice and other settings.
The rules for merging are in sync_core.py.

Your buddy's pictures go too (buddy_art.py), for a phone that asks for them (it sends "art": the id it has, or ""):
the phone draws built-in buddies itself, but needs these for one it doesn't know, like a plugin's custom character.
They're only sent when they've changed since the id the phone has, and older phones (which don't ask) never get them.
"""
import json
import os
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

    def stamp_shared(self):
        """Note what's changed here. Called whenever reminders are saved, and before every sync."""
        if not self.sharing:
            return
        now, new = int(time.time() * 1000), any(not r.get("id") for r in self.reminders)
        sync_core.stamp_reminders(self.sync_state, self.reminders, now)
        if notelib.PATH is not None and notelib.readable():
            sync_core.stamp_notes(self.sync_state, notelib.everything(), now)
        sync_core.stamp_profile(self.sync_state, self._my_profile(), now, first=1, norm_look=self._norm_look)
        self._save_sync()
        if new:
            self.write_reminders()       # keep the ids: after a restart they'd look like different reminders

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
