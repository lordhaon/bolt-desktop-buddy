"""Bot friends: your friends (online status, auto-accept, send, say hi, remove) and bots nearby to pair with."""
import html
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QTextBrowser, QVBoxLayout)

STYLE = """
QDialog { background:#1e222b; color:#e6e6e6; }
QLabel { color:#cfd6e4; }
QLabel#h { color:#ffd84a; font-weight:bold; font-size:13px; }
QLabel#help { color:#8f98a8; }
QLineEdit, QListWidget { background:#2a2f3a; color:#e6e6e6; border:1px solid #3d4452; border-radius:4px; padding:4px; }
QListWidget::item { padding:5px; }
QListWidget::item:selected { background:#3a4f6a; }
QCheckBox { color:#e6e6e6; }
QPushButton { background:#3a4150; color:#fff; border:none; border-radius:4px; padding:6px 10px; }
QPushButton:hover { background:#4a5366; }
QPushButton:disabled { color:#777; }
QPushButton#go { background:#2f7d4f; }
"""


class FriendsWindow(QDialog):
    def __init__(self, bot):
        super().__init__()
        self.bot, self.link = bot, bot.link
        self.setWindowTitle("Bot friends")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setStyleSheet(STYLE)
        self.resize(460, 560)
        lay = QVBoxLayout(self)
        me = QLabel(f"You are <b>{self.link.name}</b> on {self.link.host} "
                    f"(port {self.link.port}). Inbox: {self.link.inbox}")
        me.setWordWrap(True)
        me.setObjectName("help")
        lay.addWidget(me)

        lay.addWidget(QLabel("Friends", objectName="h"))
        self.friends = QListWidget()
        self.friends.currentItemChanged.connect(self._sel)
        lay.addWidget(self.friends, 3)
        row = QHBoxLayout()
        self.send_btn = QPushButton("Send files…", objectName="go")
        self.send_btn.clicked.connect(lambda: self._fid() and self.bot.send_files_dialog(self._fid()))
        self.hi_btn = QPushButton("Message…")
        self.hi_btn.clicked.connect(lambda: self._fid() and self.bot.open_dm(self._fid()))
        self.nick_btn = QPushButton("Nickname…")
        self.nick_btn.clicked.connect(self._nick)
        self.friends.itemDoubleClicked.connect(lambda it: it.data(Qt.UserRole) and self.bot.open_dm(it.data(Qt.UserRole)))
        self.auto = QCheckBox("Auto-accept files")
        self.auto.setToolTip("Files from this friend arrive without asking.\nPrograms and scripts always ask.")
        self.auto.toggled.connect(self._auto)
        self.rm_btn = QPushButton("Remove")
        self.rm_btn.clicked.connect(self._remove)
        for w in (self.send_btn, self.hi_btn, self.nick_btn):
            row.addWidget(w)
        row.addStretch(1)
        row.addWidget(self.rm_btn)
        lay.addLayout(row)
        lay.addWidget(self.auto)
        self.share = QCheckBox(f"This is my own device: share {bot.cfg.get('name', 'Bolt')} with it")
        self.share.setToolTip("Your reminders, notes, chats, what he remembers about you, lists, and his name, look, theme\n"
                              "and personality stay the same on both. Turn it on there too. Passwords and keys are never shared.")
        self.share.clicked.connect(self._share)
        lay.addWidget(self.share)
        hrow = QHBoxLayout()
        self.host_lbl = QLabel()
        self.host_lbl.setToolTip("Your other devices keep in step with the host. Its copy wins a tie, and a device you add takes on its bot.")
        self.host_btn = QPushButton("Make it the host")
        self.host_btn.setToolTip("Your other devices will sync with this one instead. Nothing is lost when you switch.")
        self.host_btn.clicked.connect(lambda: self._host(self._fid()))
        self.host_me = QPushButton("Make this PC the host")
        self.host_me.clicked.connect(lambda: self._host(self.link.id))
        hrow.addWidget(self.host_lbl, 1)
        hrow.addWidget(self.host_btn)
        hrow.addWidget(self.host_me)
        lay.addLayout(hrow)
        self.may = {}
        for key, text, tip in (
                ("skills", "Let it use my skills", "Lists, weather, timers, PC status... from your phone.\n"
                                                   "Choose which in right-click → Menu → Skills"),
                ("files", "Allow file requests", "Ask from your phone: \"find the insurance PDF and send it to me\".\n"
                                                 "Looks in Desktop, Documents, Downloads, Pictures and Videos only.\n"
                                                 "It can find and send, never change or delete."),
                ("run", "Let it start things here", "Routines on your phone can run this PC's routines, open its shortcuts and apps, and run scripts you've ticked for it,\n"
                                                    "like when you get to work. Only things that are already on this PC.")):
            c = QCheckBox(text)
            c.setToolTip(tip)
            c.setStyleSheet("margin-left:18px")
            c.clicked.connect(lambda on, k=key: self._set_may(k, on))
            self.may[key] = c
        row3 = QHBoxLayout()
        row3.addWidget(self.may["skills"])
        row3.addWidget(self.may["files"])
        row3.addStretch(1)
        self.sent_btn = QPushButton("Sent files…")
        self.sent_btn.clicked.connect(self._sent)
        row3.addWidget(self.sent_btn)
        lay.addLayout(row3)
        lay.addWidget(self.may["run"])

        lay.addWidget(QLabel("Bots nearby", objectName="h"))
        self.nearby = QListWidget()
        lay.addWidget(self.nearby, 2)
        self.pair_btn = QPushButton("Be friends", objectName="go")
        self.pair_btn.clicked.connect(self._pair_nearby)
        lay.addWidget(self.pair_btn)

        lay.addWidget(QLabel("Add by address (other networks, e.g. Tailscale)", objectName="h"))
        row2 = QHBoxLayout()
        self.addr = QLineEdit(placeholderText="100.101.102.103  or  192.168.2.20:5007")
        go = QPushButton("Be friends")
        go.clicked.connect(self._pair_addr)
        row2.addWidget(self.addr, 1)
        row2.addWidget(go)
        lay.addLayout(row2)
        self.explorer = QCheckBox(f"Show \"Send with {bot.cfg.get('name', 'Bolt')}\" when you right-click a file")
        self.explorer.setChecked(bool(bot.cfg.get("explorer_menu", True)))
        self.explorer.toggled.connect(bot.set_explorer_menu)
        lay.addWidget(self.explorer)
        hint = QLabel("Both screens show the same 6-digit code when you pair. If they don't match, decline. "
                      "You can also drag files straight onto your bot, or right-click a file → Send with "
                      f"{bot.cfg.get('name', 'Bolt')} (on Windows 11 it's under \"Show more options\").", objectName="help")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.link.nearby_changed.connect(self.refresh)
        self.link.friends_changed.connect(self.refresh)
        self.timer = QTimer(self, interval=3000, timeout=self.refresh)
        self.timer.start()
        self.refresh()

    def _fid(self):
        it = self.friends.currentItem()
        return it.data(Qt.UserRole) if it else None

    def refresh(self):
        cur = self._fid()
        self.friends.clear()
        for fid, f in sorted(self.link.friends.items(), key=lambda kv: self.link.display(kv[0]).lower()):
            on = self.link.is_online(fid)
            who = f"{f['nick']}  ({f['name']} on {f.get('host', '')})" if f.get("nick") else f"{f['name']}  ·  {f.get('host', '')}"
            unread = self.bot.dm_unread.get(fid, 0)
            it = QListWidgetItem(f"{'🟢' if on else '⚪'}  {who}"
                                 f"{'  ·  auto-accept' if f.get('auto_accept') else ''}"
                                 f"{'  ·  🔄 shares ' + self.link.name if f.get('share') else ''}"
                                 f"{'  ·  👑 host' if f.get('share') and self.bot.host_id() == fid else ''}"
                                 f"{f'  ·  💬 {unread} new' if unread else ''}")
            it.setData(Qt.UserRole, fid)
            self.friends.addItem(it)
            if fid == cur:
                self.friends.setCurrentItem(it)
        if not self.link.friends:
            self.friends.addItem(QListWidgetItem("No friends yet. Pick a bot below and click Be friends."))
        sel = self.nearby.currentItem().data(Qt.UserRole) if self.nearby.currentItem() else None
        self.nearby.clear()
        for nid, n in sorted(self.link.nearby.items(), key=lambda kv: kv[1]["name"].lower()):
            if nid in self.link.friends:
                continue
            it = QListWidgetItem(f"🤖  {n['name']}  ·  {n['host']}  ·  {n['ip']}")
            it.setData(Qt.UserRole, nid)
            self.nearby.addItem(it)
            if nid == sel:
                self.nearby.setCurrentItem(it)
        if self.nearby.count() == 0:
            self.nearby.addItem(QListWidgetItem("Looking for bots on your network…"))
        self._sel()

    def _sel(self, *a):
        fid = self._fid()
        for w in (self.send_btn, self.hi_btn, self.nick_btn, self.auto, self.share, self.rm_btn):
            w.setEnabled(bool(fid))
        if fid:
            self.auto.blockSignals(True)
            self.auto.setChecked(bool(self.link.friends[fid].get("auto_accept")))
            self.auto.blockSignals(False)
            self.share.setChecked(bool(self.link.friends[fid].get("share")))
        f = self.link.friends.get(fid) or {}
        for k, c in self.may.items():
            c.setEnabled(bool(f.get("share")))
            c.setChecked(bool(f.get("share") and f.get(k)))
        host, sharing = self.bot.host_id(), self.bot.sharing
        where = "this PC" if host == self.link.id else (self.link.display(host) if host in self.link.friends else "a device you no longer share with")
        status = self.bot.client_status() if host != self.link.id else ""
        self.host_lbl.setText((f"👑 Host: {where}" + (f"  ·  {status}" if status else "")) if sharing else "")
        self.host_btn.setVisible(sharing)
        self.host_me.setVisible(sharing)
        self.host_btn.setEnabled(bool(f.get("share")) and host != fid)
        self.host_me.setEnabled(host != self.link.id)

    def _host(self, fid):
        if not fid:
            return
        who = "this PC" if fid == self.link.id else self.link.display(fid)
        if QMessageBox.question(self, "Pick the host", f"Make {who} the host?\n\nYour other devices will keep in step with it, "
                                "and its copy wins when two changes tie. Nothing is lost: everything is shared first.") != QMessageBox.Yes:
            return
        self.bot.make_host(fid)
        self.refresh()

    def _auto(self, on):
        fid = self._fid()
        if fid:
            self.link.friends[fid]["auto_accept"] = bool(on)
            self.link.save_friends()

    def _share(self, on):
        fid = self._fid()
        if not fid:
            return
        if on and QMessageBox.question(
                self, "Share your bot", f"Share {self.link.name} with {self.link.display(fid)}?\n\n"
                "Do this only for a device of your own: it will see and change your reminders and "
                f"{self.link.name}'s name, look and personality.") != QMessageBox.Yes:
            return self.share.setChecked(False)
        self.bot.set_share(fid, on)

    def _set_may(self, key, on):
        fid = self._fid()
        if not fid:
            return
        if on and key == "files" and QMessageBox.question(
                self, "File requests", f"Let {self.link.display(fid)} find files on this PC and take a copy?\n\n"
                "It can look in:\n" + "\n".join(self.bot.request_folders().values()) + "\n\n"
                "Anyone holding that phone unlocked could ask, so the phone wants your fingerprint or PIN for private-looking files. "
                "Password files, keys and hidden files are never offered.") != QMessageBox.Yes:
            return self.may[key].setChecked(False)
        if on and key == "run" and QMessageBox.question(
                self, "Start things here", f"Let routines on {self.link.display(fid)} start things on this PC?\n\n"
                "It can run the routines you've made here and open your shortcuts and any app from the Start menu, by name. "
                "It can't make new ones or send commands. Anyone holding that phone unlocked could use it.") != QMessageBox.Yes:
            return self.may[key].setChecked(False)
        self.bot.set_may(fid, key, on)

    def _sent(self):
        rows = [f"{time.strftime('%b %d, %I:%M %p', time.localtime(r['t']))}  ·  {r['to']}\n{r['path']}"
                f"{'' if r.get('ok') else '  (did not get through)'}" for r in reversed(self.bot.request_log()[-15:])]
        QMessageBox.information(self, "Sent files", "\n\n".join(rows) or "No files have been asked for yet.")

    def _nick(self):
        fid = self._fid()
        if not fid:
            return
        f = self.link.friends[fid]
        nick, ok = QInputDialog.getText(self, "Nickname", f"What do you want to call {f['name']} on {f.get('host', '')}?\n"
                                        "(Leave empty to use their bot's own name.)", text=f.get("nick", ""))
        if ok:
            self.link.set_nick(fid, nick)

    def _remove(self):
        fid = self._fid()
        if fid and QMessageBox.question(self, "Remove friend",
                                        f"Remove {self.link.display(fid)}? You'd need to pair again.") == QMessageBox.Yes:
            self.link.remove_friend(fid)

    def _pair_nearby(self):
        it = self.nearby.currentItem()
        nid = it.data(Qt.UserRole) if it else None
        n = self.link.nearby.get(nid) if nid else None
        if n:
            self.bot.start_pair(n["ip"], n["port"])

    def _pair_addr(self):
        a = self.addr.text().strip()
        if not a:
            return
        host, _, port = a.partition(":")
        self.bot.start_pair(host, int(port) if port.isdigit() else 5007)


class DMWindow(QDialog):
    """Direct messages with one bot friend."""

    def __init__(self, bot, fid):
        super().__init__()
        self.bot, self.link, self.fid = bot, bot.link, fid
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setStyleSheet(STYLE + "QTextBrowser { background:#2a2f3a; border:1px solid #3d4452; border-radius:4px; }")
        self.resize(380, 460)
        lay = QVBoxLayout(self)
        self.status = QLabel(objectName="help")
        lay.addWidget(self.status)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(False)
        lay.addWidget(self.view, 1)
        row = QHBoxLayout()
        self.entry = QLineEdit(placeholderText="Type a message…")
        self.entry.setMaxLength(1000)
        self.entry.returnPressed.connect(self._send)
        go = QPushButton("Send", objectName="go")
        go.clicked.connect(self._send)
        row.addWidget(self.entry, 1)
        row.addWidget(go)
        lay.addLayout(row)
        self.timer = QTimer(self, interval=5000, timeout=self._status)
        self.timer.start()
        self.refresh()
        self.entry.setFocus()

    def _status(self):
        f = self.link.friends.get(self.fid) or {}
        name = self.link.display(self.fid)
        self.setWindowTitle(f"💬 {name}")
        on = self.link.is_online(self.fid)
        self.status.setText(f"{'🟢 online' if on else '⚪ not seen lately (messages may not arrive)'}  ·  "
                            f"{f.get('name', '')} on {f.get('host', '')}")

    def refresh(self):
        self._status()
        me = self.bot.cfg.get("name", "Bolt")
        them = self.link.display(self.fid)
        rows = []
        last_day = None
        for m in self.bot.dms.get(self.fid, []):
            t = time.localtime(m["t"])
            day = time.strftime("%A, %b %d", t)
            if day != last_day:
                rows.append(f"<p align='center' style='color:#8f98a8;font-size:11px'>{day}</p>")
                last_day = day
            mine = m["from"] == "me"
            who = me if mine else them
            color = "#6ec6ff" if mine else "#ffd84a"
            fail = " <span style='color:#ff9e7a'>(not delivered)</span>" if m.get("failed") else ""
            rows.append(f"<p align='{'right' if mine else 'left'}' style='margin:4px'>"
                        f"<span style='color:{color};font-size:11px'>{html.escape(who)} · {time.strftime('%I:%M %p', t).lstrip('0')}</span>"
                        f"{fail}<br>{html.escape(m['text']).replace(chr(10), '<br>')}</p>")
        if not rows:
            rows.append(f"<p style='color:#8f98a8'>No messages yet. Say hi to {html.escape(them)}!</p>")
        self.view.setHtml("".join(rows))
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

    def _send(self):
        text = self.entry.text().strip()
        if text:
            self.entry.clear()
            self.bot.send_dm(self.fid, text)
