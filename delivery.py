"""Bot-to-bot deliveries, mixed into the Bot widget.

Incoming: friend's bot drops out of a portal above the network icon, your bot flies over to meet it, an Accept card shows
(unless auto-accept), the parcel is handed over, the visitor climbs back down, and a card offers Open / Show in folder.
Outgoing: right-click a file → Send with Bolt (or drop files on your bot, or use Bot friends…). He flies over, scans it
with a laser, asks who it's for, then carries the parcel up into a portal above the network icon. He drops back out
empty-handed once it's delivered, or still holding it if your friend says no or doesn't answer within 2 minutes.
"""
import json
import math
import os
import random
import re
import threading
import time
import uuid

from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu

from botlink import RISKY
import themes
from kinds import is_robot
from robots import TYPES as ROBOT_TYPES, eye_cell
from scout import EYE_CELL
from filescan import BEAM_LASER, BEAM_MAGIC, HERE, SPARKLE, FileTag, kind_of, register_menu, star, unregister_menu
from visitor import (DeliveryCard, Letter, LinkRelay, SkyPortal, Visitor, draw_parcel, find_network_icon, human, portal_y,
                     tray_spot)

MEET_GAP = 150          # px between the network icon and where your bot waits
ANSWER_SECS = 120       # how long your friend gets to accept before the parcel comes back
SCAN_TICKS = 80         # ~2.6 s of laser scanning
PAD_X, PAD_TOP = 4, 7   # same empty grid cells around the robot as bot.py


class DeliveryMixin:
    def init_delivery(self, link, draw_robot, full_look, pad_bot):
        self.link = link
        self._draw_robot, self._full_look, self._pad_bot = draw_robot, full_look, pad_bot
        self.parcel = False
        self.clip_top = None
        self.sky_portal = None
        self.scan = None
        self._incoming_paths, self._incoming_pos = [], None
        self.deliveries = {}               # token -> incoming delivery
        self.sending = {}                  # job -> outgoing delivery
        self.pair_cards = {}
        self.friends_win = None
        self.relay = LinkRelay()
        self.relay.pair_code.connect(self._on_pair_code)
        self.relay.pair_result.connect(self._on_pair_result)
        link.offer.connect(self.on_link_offer)
        link.progress.connect(self.on_link_progress)
        link.received.connect(self.on_link_received)
        link.receive_failed.connect(self.on_link_failed)
        link.send_status.connect(self.on_send_status)
        link.message.connect(self.on_link_message)
        self.relay.dm_result.connect(self._on_dm_result)
        self.dms = self._load_dms()
        self.dm_unread = {}
        self.dm_wins = {}
        link.pair_request.connect(self.on_pair_request)
        link.mismatch.connect(self.on_mismatch)
        self.setAcceptDrops(True)
        find_network_icon()
        self._portal_watch = QTimer(self, interval=500, timeout=self._portal_guard)
        self._portal_watch.start()

    def _portal_guard(self):
        """Never leave the portal hanging: close it whenever your bot isn't actually on a delivery trip
        (say he got grabbed with the mouse on the way)."""
        sp = self.sky_portal
        if self.state == "dive" and getattr(self, "dive", {}).get("arrive"):
            return                                        # dropping in for the very first time
        if getattr(self, "_trip_broken", False) and self.state not in ("drag", "fall", "catch"):
            self._trip_broken = False                     # landed after being grabbed: not "busy" any more
            if not self.sending and not self.scan and not self.deliveries:
                self.task_active = False
        on_trip = self.task_active and self.state in ("fly", "hover", "dive")
        if self.sending and not on_trip and self.state not in ("scan", "meet"):
            self._trip_broken = True
            # knocked off the trip: shut the portal, report anything that already finished, stop being "busy"
            if sp:
                sp.close_portal()
            self.clip_top = None
            for job, j in list(self.sending.items()):
                if j["result"]:
                    self.sending.pop(job, None)
                    self.parcel = False
                    self.say(self._send_message(j), 6)
            if self.task_active and self.state not in ("drag", "fall", "catch"):
                self.task_active = False
            return
        if sp is not None and sp.target > 0 and not (on_trip and self.sending):
            sp.close_portal()
            if self.state != "dive":
                self.clip_top = None

    # ------------------------------------------------------------ helpers
    def _primary_ground(self):
        return self.ground_y(QApplication.primaryScreen().availableGeometry())

    def _start_mission(self):
        self.abort_task()
        self.task_active = True
        self.task_id += 1
        self.crash = None
        if self.chat.isVisible():
            self.chat.close_box()

    def end_meet(self):
        if self.state in ("meet", "hover", "fly"):
            if self.state == "meet":
                self.set_state("idle", 60)
            else:
                self.land_softly()
        self.task_active = False

    # ------------------------------------------------------------ incoming
    def on_link_offer(self, info):
        name = info["name"]
        if info.get("reason"):
            return self.say(f"📦 {name} tried to send you something, but it's {info['reason']}.", 6)
        token = info["token"]
        d = {"info": info, "visitor": None, "arrived": False, "received": None, "card": DeliveryCard()}
        self.deliveries[token] = d
        card = d["card"]
        card.answered.connect(lambda ok, t=token: self._answer(t, ok))
        card.closed.connect(lambda t=token: self._close_delivery(t))
        spot_x, top = tray_spot()
        d["spot"] = (spot_x, top)
        only_card = len(self.deliveries) > 1 or self.dragging or self.state in ("fall", "catch", "crash")
        if info["auto"]:
            card.receiving(name, info["files"], info["total"])
        else:
            card.ask(name, info["files"], info["total"], info["risky"])
            QTimer.singleShot((ANSWER_SECS - 5) * 1000, lambda t=token: self._answer(t, False, timeout=True))
        self.say(f"📦 {name}'s bot is here with a delivery!", 4)
        self.ding()
        if only_card:
            card.place_above(spot_x, top - 40)
            return
        # your bot flies over to meet it
        self._start_mission()
        meet_x = spot_x - MEET_GAP - self.width() / 2
        ground = self._primary_ground()
        tid = self.task_id

        def arrived():
            if self.task_id == tid:
                self.facing = 1
                self.set_state("meet", 10 ** 6)
        far = abs(self.fx - meet_x) > 250 or abs(self.fy - ground) > 80
        if far:
            self.fly_to(self.fx, min(self.fy, ground) - 30 * self.scale,
                        lambda: self.fly_to(meet_x, ground - 30 * self.scale, lambda: self.fly_to(meet_x, ground, arrived, 8), 24))
        else:
            self.fly_to(meet_x, ground, arrived, 10)
        # the visitor drops out of a portal above the network icon
        v = Visitor(self._draw_robot, self._full_look(info.get("look")), self.scale, self.size(), self._pad_bot, name)
        d["visitor"] = v
        v.portal_theme = info.get("theme")          # they arrive through their own kind of portal
        stand_x = meet_x + self.width() * 0.72

        def visitor_here():
            d["arrived"] = True
            v.facing = -1
            card.place_above((meet_x + stand_x) / 2 + self.width() / 2, min(self.y(), v.y()) + 8 * self.scale)
            if d["received"]:
                self._handoff(token)
        QTimer.singleShot(600, lambda: v.arrive_by_portal(spot_x, top, lambda: v.fly_to(stand_x, v.ground, visitor_here)))

    def _answer(self, token, ok, timeout=False):
        d = self.deliveries.get(token)
        if not d or d.get("answered"):
            return
        d["answered"] = True
        self.link.decide(token, None if timeout else ok)        # None tells the sender "no answer"
        info = d["info"]
        if ok:
            d["card"].receiving(info["name"], info["files"], info["total"])
            return
        d["card"].close()
        self.say("Took too long, so I sent them home." if timeout else random.choice(
            ["No thanks!", "Maybe next time.", "Return to sender!"]), 3)
        self._visitor_go_home(token)
        QTimer.singleShot(1500, lambda: self._finish_delivery(token))

    def on_link_progress(self, token, frac):
        d = self.deliveries.get(token)
        if d:
            d["card"].set_progress(frac)

    def on_link_received(self, r):
        d = self.deliveries.get(r["token"])
        if not d:
            return
        d["received"] = r
        d["card"].done(r["name"], r["paths"])
        if d["visitor"] is None:
            card = d["card"]
            card.place_above(*d["spot"]) if not card.isVisible() else None
            self.say(f"📦 Got {len(r['paths'])} file{'s' * (len(r['paths']) != 1)} from {r['name']}!", 5)
            return
        if d["arrived"]:
            self._handoff(r["token"])

    def _handoff(self, token, tries=0):
        d = self.deliveries.get(token)
        if not d or not d.get("visitor") or d.get("handed"):
            return
        if self.state != "meet" and tries < 40:          # wait until your bot has landed next to the visitor
            return QTimer.singleShot(250, lambda: self._handoff(token, tries + 1))
        d["handed"] = True
        v, r = d["visitor"], d["received"]

        def got_it():
            self.parcel = True
            self.spawn("sparks", 6)
            n = len(r["paths"])
            self.say(f"Got it! Thanks, {r['name']}! ({n} file{'s' * (n != 1)})", 4)
            v.wave(1.8)
            v.cb = lambda: self._visitor_go_home(token)
            QTimer.singleShot(25_000, lambda: self._drop_parcel(token))
        v.give(got_it)

    def _visitor_go_home(self, token):
        d = self.deliveries.get(token)
        v = d and d.get("visitor")
        if v:
            d["visitor"] = None
            v.leave_by_portal(*d["spot"])

    def _drop_parcel(self, token):
        if token in self.deliveries and self.parcel:
            self.parcel = False
            self.end_meet()

    def _close_delivery(self, token):
        d = self.deliveries.get(token)
        if d:
            d["card"].close()
        self.parcel = False
        self._finish_delivery(token)

    def _finish_delivery(self, token):
        d = self.deliveries.pop(token, None)
        if d and d.get("visitor"):
            self._visitor_go_home(token)
        if not self.deliveries and not self.sending:
            self.end_meet()

    def on_link_failed(self, token, msg):
        d = self.deliveries.get(token)
        if not d:
            return
        d["card"].failed(msg)
        self._visitor_go_home(token)
        self.say("Uh oh, the delivery broke on the way.", 4)

    # ------------------------------------------------------------ direct messages
    def _dm_path(self):
        return os.path.join(HERE, "dm_history.json")

    def _load_dms(self):
        try:
            with open(self._dm_path(), encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_dms(self):
        try:
            with open(self._dm_path(), "w", encoding="utf-8") as f:
                json.dump(self.dms, f, ensure_ascii=False, indent=1)
        except OSError as e:
            print("dm history:", e)

    def _add_dm(self, fid, who, text, ok=True):
        log = self.dms.setdefault(fid, [])
        log.append({"t": time.time(), "from": who, "text": text, **({} if ok else {"failed": True})})
        del log[:-300]
        self._save_dms()
        w = self.dm_wins.get(fid)
        if w and w.isVisible():
            w.refresh()
        elif who == "them":
            self.dm_unread[fid] = self.dm_unread.get(fid, 0) + 1
        if self.friends_win and self.friends_win.isVisible():
            self.friends_win.refresh()

    def on_link_message(self, fid, name, text):
        self._add_dm(fid, "them", text)

        def show():
            if not self.task_active and self.state in ("idle", "walk", "sit"):
                self.set_state("wave", 60)
            self.ding()
            self.say(f"💬 {name}: {text}", min(20, 6 + len(text) / 15))
        look = (self.link.friends.get(fid) or {}).get("look") or {}
        style = "tech" if is_robot(look) else "forest"     # comes from *their* world
        if not self.fly_letter("down", style, show):
            show()

    def fly_letter(self, way, style=None, cb=None):
        """A letter flies up into (way="up") or drops out of (way="down") a portal above the network icon.
        Returns False when your bot is busy elsewhere (then nothing is shown)."""
        if self.task_active or self.dragging or self.state in ("fly", "hover", "jump", "portal_walk", "portal_in", "portal_out", "perch", "trick", "meet", "dive", "scan", "fall") or not self.isVisible():
            return False
        try:
            spot_x, top = tray_spot()
            py = portal_y(top, self.height(), self.scale)
            head = (self.x() + self.width() / 2, self.y() + (PAD_TOP + 2) * self.scale)
            letter = Letter(self.scale, style)
            if way == "up":
                letter.send_up(head, (spot_x, py), cb)
            else:
                letter.drop_down((spot_x, py), head, cb)
            if not hasattr(self, "_letters"):
                self._letters = set()
            self._letters.add(letter)                     # keep it alive until it deletes itself
            letter.destroyed.connect(lambda *_, x=letter: self._letters.discard(x))
            return True
        except Exception as e:
            print("letter:", e)
            return False

    def send_dm(self, fid, text):
        text = str(text).strip()[:1000]
        if not text or fid not in self.link.friends:
            return
        self._add_dm(fid, "me", text)
        if self.fly_letter("up"):
            if self.state in ("idle", "walk", "sit"):
                self.set_state("wave", 40)
            self.say(random.choice(["✉️ Off it goes!", "✉️ Sending!", f"✉️ To {self.link.display(fid)}!"]), 2, voice=False)

        def work():
            try:
                self.link.say_hello(fid, text)
                self.relay.dm_result.emit(fid, True, "")
            except Exception as e:
                self.relay.dm_result.emit(fid, False, str(e))
        threading.Thread(target=work, daemon=True).start()

    def _on_dm_result(self, fid, ok, err):
        name = self.link.display(fid)
        if ok:
            self.say(f"💬 Sent to {name}!", 2, voice=False)
            return
        log = self.dms.get(fid) or []
        for m in reversed(log):
            if m["from"] == "me":
                m["failed"] = True
                break
        self._save_dms()
        w = self.dm_wins.get(fid)
        if w and w.isVisible():
            w.refresh()
        if err.lower().startswith("couldn't reach"):
            self.say(f"😕 Message not delivered: {err}", 7)
        else:
            self.say(f"😕 Couldn't reach {name}: {err}", 6)

    def open_dm(self, fid):
        from friends_window import DMWindow
        w = self.dm_wins.get(fid)
        if not (w and w.isVisible()):
            w = DMWindow(self, fid)
            themes.track(w)
            self.dm_wins[fid] = w
        self.dm_unread.pop(fid, None)
        w.show()
        w.raise_()
        w.activateWindow()
        if self.friends_win and self.friends_win.isVisible():
            self.friends_win.refresh()

    def find_friend(self, who):
        """Friend id for a nickname, bot name or PC name (best match), or None."""
        who = re.sub(r"^(?:my\s+)?(?:friend\s+)?", "", str(who).strip(), flags=re.I).lower()
        who = re.sub(r"'s\s+(?:bot|pc|computer|laptop|phone)$", "", who).strip()
        if not who:
            return None
        exact, part = [], []
        for k, f in self.link.friends.items():
            labels = [x.lower() for x in (f.get("nick"), f.get("name"), f.get("host")) if x]
            if who in labels:
                exact.append(k)
            elif any(who in x for x in labels):
                part.append(k)
        return (exact or part or [None])[0]

    def parse_dm(self, text):
        """"tell Sam I'm on my way", "message mom: dinner?", "dm sparky hi", "let Lotl know dinner's ready",
        "ask Lotl what's for dinner", "send Lotl a message saying hi", "say hi to Lotl" → (friend id, message) or None."""
        text = self._strip_dm_fillers(text)
        hi = SAY_HI.match(text)
        if hi:
            fid = self.find_friend(hi.group(2))
            return (fid, hi.group(1).capitalize() + "! 👋") if fid else None
        m = SEND_MSG_TO.match(text) or LET_KNOW.match(text)   # "send Lotl a message saying hi" / "let Lotl know hi"
        if m:
            text = "tell " + m.group(1) + " " + m.group(2)
        m = DM_INTENT.match(text.strip())
        if not m or not self.link.friends:
            return None
        rest = m.group(1)
        asking = text.lower().startswith("ask")
        rest = re.sub(r"^(?:my\s+)?(?:friend\s+)?", "", rest, flags=re.I)
        labels = []
        for k, f in self.link.friends.items():
            for x in (f.get("nick"), f.get("name"), f.get("host")):
                if x:
                    labels.append((x.lower(), k))
        for label, k in sorted(labels, key=lambda lk: -len(lk[0])):     # longest name first
            low = rest.lower()
            if low.startswith(label) and (len(low) == len(label) or not low[len(label)].isalnum()):
                msg = rest[len(label):]
                msg = re.sub(r"^(?:'s\s+(?:bot|pc|phone))?\s*[:,\-]?\s*(?:that\s+|saying\s+)?", "", msg, flags=re.I)
                msg = msg.strip().strip('"').strip()
                if msg and asking and not msg.endswith("?"):
                    msg = msg.rstrip(".!") + "?"
                if msg:
                    return k, msg[:1].upper() + msg[1:]
        return None

    def _strip_dm_fillers(self, text):
        t = text.strip()
        name = re.escape(self.cfg.get("name", "Bolt"))
        t = re.sub(rf"^(?:hey\s+|ok\s+|okay\s+)?{name}\s*[,:!]?\s+", "", t, flags=re.I)
        t = re.sub(r"^(?:please\s+|can you\s+|could you\s+|would you\s+|will you\s+|go\s+)+", "", t, flags=re.I)
        t = re.sub(r"\s*(?:,?\s*please)?[.!]?$", "", t, flags=re.I) if not t.endswith("?") else t
        return t

    def unknown_dm_target(self, text):
        """For an explicit "message X ..." that matched no friend: X, so we can say we don't know them."""
        t = self._strip_dm_fillers(text)
        m = EXPLICIT_DM.match(t)
        return m.group(1) if m else None

    # ------------------------------------------------------------ outgoing
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() and any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()
            self.say("Ooh, a package? Drop it on me!", 2, voice=False)

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        files = [p for p in paths if os.path.isfile(p)]
        if len(files) < len(paths):
            self.say("I can only carry files, not folders (zip it first!).", 4)
        if files:
            e.acceptProposedAction()
            QTimer.singleShot(0, lambda: self.pick_friend_and_send(files))

    def pick_friend_and_send(self, files, fid=None, on_pick=None, on_cancel=None, pos=None):
        friends = self.link.friends
        if not friends:
            self.say("I don't have any bot friends yet! Right-click me → Menu → Friends → Bot friends… to add one.", 6)
            return on_cancel() if on_cancel else None
        go = on_pick or (lambda k: self.send_to_friend(k, files))
        if fid:
            return go(fid)
        m = QMenu()
        m.addSection(f"Send {len(files)} file{'s' * (len(files) != 1)} ({human(sum(os.path.getsize(f) for f in files))}) to…")
        for k, f in sorted(friends.items(), key=lambda kv: (not self.link.is_online(kv[0]), self.link.display(kv[0]).lower())):
            dot = "🟢" if self.link.is_online(k) else "⚪"
            m.addAction(f"{dot} {self.link.display(k)} ({f.get('host', '')})", lambda k=k: go(k))
        if m.exec(pos or QCursor.pos()) is None and on_cancel:
            on_cancel()

    def send_files_dialog(self, fid=None):
        files, _ = QFileDialog.getOpenFileNames(None, "Send files with " + self.cfg.get("name", "Bolt"))
        if files:
            self.pick_friend_and_send(files, fid)

    # ------------------------------------------------------------ "Send with Bolt" from Explorer's right-click menu
    def apply_explorer_menu(self):
        try:
            if self.cfg.get("explorer_menu", True):
                icon = os.path.join(HERE, "bolt.ico")
                if hasattr(self, "tray"):
                    self.tray.icon().pixmap(64, 64).save(icon, "ICO")
                register_menu(f"Send with {self.cfg.get('name', 'Bolt')}", icon if os.path.exists(icon) else None,
                              self.cfg.get("name", "Bolt"))
            else:
                unregister_menu()
        except Exception as e:
            print("explorer menu:", e)

    def set_explorer_menu(self, on):
        self.cfg["explorer_menu"] = bool(on)
        self.link.save_cfg(self.cfg)
        self.apply_explorer_menu()

    def on_explorer_files(self, paths):
        """Explorer may hand files over one process per file, so gather the ones arriving together."""
        files = [p for p in paths if os.path.isfile(p)]
        if not files:
            return self.say("I can only carry files, not folders (zip it first!).", 4)
        if not self._incoming_paths:
            self._incoming_pos = QCursor.pos()
            QTimer.singleShot(700, self._explorer_batch)
        self._incoming_paths += [f for f in files if f not in self._incoming_paths]

    def _explorer_batch(self):
        files, self._incoming_paths = self._incoming_paths[:50], []
        if self.sending or self.scan or self.state in ("scan", "dive"):
            return self.say("One delivery at a time! Try again when I'm back.", 4)
        if not self.link.friends:
            return self.say("I'd love to carry that, but I don't have any bot friends yet! Right-click me → Menu → Friends → Bot friends…", 6)
        self.scan_files(files, self._incoming_pos)

    def scan_files(self, files, pos):
        """Fly over to the file, scan it with a laser, then ask who it's for."""
        self._start_mission()
        s = self.scale
        tag = FileTag(files, s)
        tag.magic = self.is_pet()
        tag.show_at(pos.x(), pos.y())
        scr = QApplication.screenAt(tag.geometry().center()) or QApplication.primaryScreen()
        avail = scr.availableGeometry()
        side = 1 if tag.x() - self.width() >= avail.left() else -1      # bot to the left of the file, facing it
        x = tag.x() - self.width() if side == 1 else tag.x() + tag.width()
        y = tag.y() + tag.doc_rect().center().y() - (PAD_TOP + 6.5) * s
        sc = {"tag": tag, "files": files, "t": 0, "phase": "fly"}
        self.scan = sc
        tid = self.task_id
        self.say(random.choice(["Ooh, a package! Let me take a magic peek.", "Ooh! Let me sprinkle some magic on that.",
                                "A present? Let me check it with magic!"] if self.is_pet() else
                               ["Ooh, a package! Let me take a look.", "Incoming! Let me scan that.",
                                "Special delivery? On it!"]), 3)

        def arrived():
            if self.task_id != tid or self.scan is not sc:
                return tag.fold()
            self.facing = side
            sc["phase"] = "scan"
            self.set_state("scan", 10 ** 6)
        self.fly_to(self.fx, min(self.fy, y + 40 * s), lambda: self.fly_to(x, y, arrived, 14) if self.task_id == tid else None, 16)
        QTimer.singleShot(90_000, lambda: self._scan_abandon(sc))

    def _scan_abandon(self, sc):
        if self.scan is sc and not sc.get("picked"):
            sc["tag"].fold()
            self.scan = None
            if self.state == "scan":
                self.land_softly(lambda: setattr(self, "task_active", False))

    def _eye_global(self):
        s = self.scale
        kind = self.look.get("animal")
        cx, cy = EYE_CELL if kind == "scout" else eye_cell(self.look) if kind in ROBOT_TYPES else (11.5, 6.5)
        ex = (PAD_X + cx) * s
        if self.facing < 0:
            ex = self.width() - ex
        return QPointF(self.x() + ex, self.y() + (PAD_TOP + cy) * s)

    def _scan_report(self, files):
        total = sum(os.path.getsize(f) for f in files if os.path.exists(f))
        if len(files) == 1:
            what = f"{os.path.basename(files[0])} · {human(total)} · {kind_of(files[0]).lower()}"
        else:
            kinds = sorted({kind_of(f).lower() for f in files})
            what = f"{len(files)} files ({', '.join(kinds[:3])}) · {human(total)}"
        warn = ""
        if any(os.path.splitext(f)[1].lower() in RISKY for f in files):
            warn = " ⚠️ That's a program, so your friend will always be asked first."
        head = "✨ Magic peek:" if self.is_pet() else "🔍 Scanned:"
        self.say(f"{head} {what}.{warn} Who's it for?", 10, voice=False)

    def _scan_pick(self):
        sc = self.scan
        if not sc or sc["phase"] != "report":
            return
        sc["phase"] = "pick"
        tag = sc["tag"]

        def picked(fid):
            sc["picked"] = True
            tag.fold()
            self.spawn("sparks", 5)
            self.scan = None
            self.send_to_friend(fid, sc["files"])

        def cancel():
            if sc.get("picked") or self.scan is not sc:
                return
            tag.fold()
            self.scan = None
            self.say("Okay, never mind!", 2)
            self.land_softly(lambda: setattr(self, "task_active", False))
        pos = QPoint(int(self.x() + self.width() / 2), int(self.y() + self.height()))
        self.pick_friend_and_send(sc["files"], on_pick=picked, on_cancel=cancel, pos=pos)

    def draw_scan_beam(self, p):
        sc = self.scan if self.state == "scan" else None
        if not sc or not sc["tag"].scan:
            return
        frac, eye = sc["tag"].scan
        tag = sc["tag"]
        r = tag.doc_rect()
        near_x = tag.x() + (r.left() if eye.x() < tag.x() + r.left() else r.right())
        sy = tag.y() + r.top() + frac * r.height()
        a = QPointF(eye.x() - self.x(), eye.y() - self.y())
        b = QPointF(near_x - self.x(), sy - self.y())
        p.setRenderHint(QPainter.Antialiasing)
        magic = self.is_pet()
        core, halo = BEAM_MAGIC if magic else BEAM_LASER
        glow = QPen(QColor(*halo, 70))
        glow.setWidthF(2.2 * self.scale)
        p.setPen(glow)
        p.drawLine(a, b)
        pen = QPen(QColor(*core, 240))
        pen.setWidthF(max(1.0, 0.6 * self.scale))
        p.setPen(pen)
        p.drawLine(a, b)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(*core, 200))
        p.drawEllipse(a, 1.2 * self.scale, 1.2 * self.scale)
        if magic:                                         # stars twinkling along the spell
            for k in range(4):
                f = ((self.t * 0.04) + k / 4) % 1.0
                star(p, a.x() + (b.x() - a.x()) * f, a.y() + (b.y() - a.y()) * f + math.sin(self.t * 0.5 + k) * self.scale,
                     (0.7 + 0.5 * abs(math.sin(self.t * 0.35 + k))) * self.scale, QColor(SPARKLE[k % len(SPARKLE)]))

    # ------------------------------------------------------------ the trip through the portal
    def send_to_friend(self, fid, files):
        f = self.link.friends.get(fid)
        if not f:
            return
        job = uuid.uuid4().hex[:8]
        self.sending[job] = {"fid": fid, "name": self.link.display(fid), "files": files, "last": -1, "state": "waiting", "result": None}
        self._start_mission()
        self.parcel = True
        self.say(f"📦 Taking it to {f['name']}!", 3)
        self._portal_trip(job)
        threading.Thread(target=self.link.send_files, args=(fid, files, job), daemon=True).start()
        QTimer.singleShot(ANSWER_SECS * 1000 + 5000, lambda: self._send_timeout(job))

    def _portal_trip(self, job):
        spot_x, top = tray_spot()
        py = portal_y(top, self.height(), self.scale)
        if self.sky_portal is None:
            self.sky_portal = SkyPortal(self.scale)
        tid = self.task_id
        x = spot_x - self.width() / 2

        def under_portal():
            if self.task_id != tid:
                return self.sky_portal.close_portal()
            self.clip_top = py
            self.dive = {"t": 0, "py": py, "phase": "up", "job": job, "under": self.fy}
            self.set_state("dive", 10 ** 6)

        def near():
            if self.task_id != tid:
                return
            self.sky_portal.open_at(spot_x, py)
            self.fly_to(x, py - 4 * self.scale, under_portal, 6)
        self.fly_to(x, py + 30 * self.scale, near, 16)

    def portal_entrance(self):
        """First run: a portal opens over the network icon and your new buddy drops out of it."""
        spot_x, top = tray_spot()
        py = portal_y(top, self.height(), self.scale)
        if self.sky_portal is None:
            self.sky_portal = SkyPortal(self.scale)
        self.sky_portal.open_at(spot_x, py)
        self.fx, self.fy = spot_x - self.width() / 2, py - self.height()
        self.clip_top = py
        self.task_active = True
        self.dive = {"t": 0, "py": py, "phase": "wait", "job": None, "under": py - 4 * self.scale, "arrive": True}
        self.set_state("dive", 10 ** 6)
        self.move(int(self.fx), int(self.fy))
        self.show()

    def _arrived(self):
        self.clip_top = None
        self.sky_portal.close_portal()
        self.spawn("sparks", 4)

        def landed():
            self.task_active = False
            n = self.cfg.get("name", "Bolt")
            if getattr(self, "entrance_msg", None):
                return self.say(self.entrance_msg, 8)
            self.say(random.choice([f"Hi! I'm {n}. This taskbar is my new home. Click me to chat!",
                                    f"*whoosh* Made it! I'm {n}. Click me to chat, right-click for everything else."]), 9)
        self.land_softly(landed)

    def on_send_status(self, job, state, frac, msg):
        j = self.sending.get(job)
        if not j or j["result"]:
            return
        j["state"] = state
        if state == "waiting":
            self.say(f"⏳ Waiting for {j['name']} to answer…", ANSWER_SECS, voice=False)
        elif state == "sending":
            pct = int(frac * 10)
            if pct != j["last"]:
                j["last"] = pct
                self.say(f"📤 Sending to {j['name']}… {int(frac * 100)}%", 30, voice=False)
        else:
            self._finish_send(job, state, msg)

    def _send_timeout(self, job):
        j = self.sending.get(job)
        if j and not j["result"] and j["state"] == "waiting":     # still no answer after 2 minutes: come back
            self._finish_send(job, "timeout", "")

    def _finish_send(self, job, state, msg):
        j = self.sending[job]
        j["result"] = (state, msg)
        on_trip = self.task_active and (self.state in ("fly", "hover") or
                                        (self.state == "dive" and self.dive.get("job") == job))
        if not on_trip:                                           # got dragged off somewhere: just say how it went
            self.sending.pop(job, None)
            self.parcel = False
            if not self.sending and self.state not in ("fly", "hover", "dive", "scan", "meet", "perch"):
                self.task_active = False                          # the trip is over; let him get back to normal
            self.say(self._send_message(j), 6)

    def _send_message(self, j):
        state, msg = j["result"]
        n = j["name"]
        if state == "done":
            if self.is_pet():
                return random.choice([f"Poof! ✨ {n} has it now.", f"Delivered by magic to {n}!",
                                      f"Special delivery complete! {n} has it."])
            return random.choice([f"Special delivery complete! {n} has it.", "Delivered. I'm basically the internet.",
                                  f"Package dropped off at {n}'s!"])
        if state == "timeout" or (state == "declined" and msg == "no answer"):
            return f"📦 {n} didn't answer in 2 minutes, so I brought it back."
        if state == "declined" and msg in ("declined", "", None):
            return f"📦 {n} said no thanks, so I brought it back."
        if state == "declined":
            return f"📦 {n}'s bot couldn't take it ({msg}), so I brought it back."
        return f"📦 Couldn't deliver it ({msg}), so I brought it back."

    def delivery_tick(self, ground):
        """Runs from Bot.tick() for the states this mixin adds."""
        if self.state == "meet":
            self.fy = self._primary_ground()
            if self.t % 150 == 0 and not self.parcel:
                self.facing = 1
        elif self.state == "scan":
            sc = self.scan
            if not sc:
                return self.land_softly(lambda: setattr(self, "task_active", False))
            sc["t"] += 1
            if sc["phase"] == "scan":
                sc["tag"].scan = (0.5 - 0.5 * math.cos(sc["t"] * 0.11), self._eye_global())
                if sc["t"] >= SCAN_TICKS:
                    sc["tag"].scan = None
                    sc["tag"].checked = True
                    sc["phase"] = "report"
                    self.spawn("sparks", 3)
                    self._scan_report(sc["files"])
                    QTimer.singleShot(900, self._scan_pick)
        elif self.state == "dive":                       # into the sky portal with the parcel; back out when it's settled
            d = self.dive
            d["t"] += 1
            step = 2.0 * self.scale / 3
            j = self.sending.get(d["job"])
            if d.get("arrive"):                          # first-run entrance: wait for the portal, then drop out
                if d["phase"] == "wait" and d["t"] >= 25:
                    d["phase"] = "drop"
                elif d["phase"] == "drop":
                    self.fy += step
                    if self.fy >= d["under"]:
                        self.fy = d["under"]
                        d["phase"] = "done"
                        self._arrived()
                return
            if d["phase"] == "up":
                self.fy -= step
                if self.fy + self.height() <= d["py"]:
                    d["phase"], d["t"] = "away", 0
            elif d["phase"] == "away":                   # on the other side, waiting for your friend
                res = j["result"] if j else ("failed", "lost track of it")
                if res and d["t"] >= 30:
                    if res[0] == "done":
                        self.parcel = False
                    d["phase"] = "down"
            elif d["phase"] == "down":
                self.fy += step
                if self.fy >= d["under"]:
                    self.fy = d["under"]
                    d["phase"] = "out"
            elif d["phase"] == "out":
                d["phase"] = "home"
                self.clip_top = None
                self.sky_portal.close_portal()
                ok = bool(j and j["result"] and j["result"][0] == "done")
                text = self._send_message(j) if j else "Hmm, I lost track of that one."
                self.sending.pop(d["job"], None)
                self.task_active = True

                def landed():
                    self.task_active = False
                    if not ok:                           # hand the parcel back
                        QTimer.singleShot(2500, lambda: None if self.sending or self.state == "dive"
                                          else setattr(self, "parcel", False))
                self.land_softly(landed)
                self.say(text, 6)

    def delivery_pose(self, pose):
        if self.state == "dive":
            pose.update(arms="hold" if self.parcel else "up", flame=2 if self.dive["phase"] == "up" else 1)
        elif self.state == "scan":
            scanning = self.scan and self.scan["phase"] == "scan"
            pose.update(flame=1, arms="wave" if (scanning and self.is_pet()) else "down",
                        alert=bool(scanning), flash=scanning and (self.t // 4) % 2,
                        eyes="happy" if self.scan and self.scan["phase"] != "scan" else None)
        elif self.state == "meet":
            pose["arms"] = "hold" if self.parcel else ("wave" if (self.t // 40) % 5 == 0 else "down")
            pose["by"] = 1 if (self.t // 25) % 2 else 0
        elif self.parcel:
            pose["arms"] = "hold"

    def draw_delivery_extras(self, p, s, pose):
        if self.parcel:
            draw_parcel(p, s, 11, 12 + pose.get("by", 0))

    # ------------------------------------------------------------ pairing
    def on_mismatch(self, fid):
        f = self.link.friends.get(fid) or {}
        self.say_logged(f"My pairing with {f.get('host') or self.link.display(fid)} doesn't match any more, so we can't talk or sync. "
                        "To fix it: right-click me → Menu → Friends → Pair again.", 15)

    def on_pair_request(self, r):
        card = DeliveryCard()
        card.title.setText(f"🤝 {r['name']} wants to be bot friends")
        card.body.setText(f"From {r['host'] or r['ip']} ({r['ip']}).\nOnly accept if their screen shows this code:")
        card.warn.setText(f"<span style='font-size:22px;color:#ffd84a;letter-spacing:4px'><b>{r['code']}</b></span>")
        card.warn.show()
        card.bar.hide()

        def answer(ok):
            self.link.decide(r["token"], ok)
            card.close()
            self.pair_cards.pop(r["token"], None)
            self.say(f"Yay! {r['name']} and I are friends now!" if ok else "Okay, not friends.", 4)
        card._set_buttons([("Decline", "no", lambda: answer(False)), ("Accept", "yes", lambda: answer(True))])
        self.pair_cards[r["token"]] = card
        card.place_above(self.x() + self.width() / 2, self.y())
        self.ding()
        self.say("🤝 Someone wants to be friends!", 4)
        QTimer.singleShot(88_000, lambda: card.close())

    def start_pair(self, ip, port=None):
        port = int(port or 5007)
        self.say(f"🤝 Knocking on {ip}…", 5, voice=False)

        def work():
            ok, msg, _ = self.link.request_pair(ip, port, on_code=self.relay.pair_code.emit)
            self.relay.pair_result.emit(ok, msg)
        threading.Thread(target=work, daemon=True).start()

    def _on_pair_code(self, code, name):
        self.say(f"🤝 Asking {name} to be friends. Their screen should show the code {code}.", 60, voice=False)

    def _on_pair_result(self, ok, msg):
        self.say(("🤝 " if ok else "😕 ") + msg, 6)
        if self.friends_win and self.friends_win.isVisible():
            self.friends_win.refresh()

    def open_friends(self):
        from friends_window import FriendsWindow
        if self.friends_win and self.friends_win.isVisible():
            return self.friends_win.raise_()
        self.friends_win = FriendsWindow(self)
        themes.track(self.friends_win)
        self.friends_win.show()
        self.friends_win.raise_()
        self.friends_win.activateWindow()

    def say_hi_to(self, fid):
        self.send_dm(fid, random.choice(["Hi! 👋", "Sending you sparkles! ✨" if self.is_pet() else "Beep boop, hello!",
                                              "Waves from over here!", "Just checking in!"]))


SEND_TO = re.compile(r"^(?:send|share|give)\s+(?:a\s+|some\s+|the\s+)?(?:files?|photos?|pictures?|documents?|stuff)\s+to\s+(.+?)\W*$", re.I)
DM_INTENT = re.compile(r"^(?:please\s+)?(?:send\s+(?:a\s+)?(?:dm|message|msg|text|note)\s+to|dm|message|msg|text|tell"
                       r"|ask)\s+(.+)$", re.I | re.S)
LET_KNOW = re.compile(r"^let\s+(.+?)\s+know\s+(?:that\s+)?(.+)$", re.I | re.S)
SEND_MSG_TO = re.compile(r"^(?:send|write)\s+(.+?)\s+an?\s+(?:dm|message|msg|text|note)\b\s*(?:saying|that says|:)?\s*(.+)$",
                         re.I | re.S)
SAY_HI = re.compile(r"^(?:say|wave)\s+(hi|hello|hey|good ?night|good ?morning)\s+to\s+(.+?)\W*$", re.I)
EXPLICIT_DM = re.compile(r"^(?:send\s+(?:a\s+)?(?:dm|message|msg|note)\s+to|dm|message|msg)\s+(\w+)", re.I)
