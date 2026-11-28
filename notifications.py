"""Watch Windows toast notifications so Bolt can pass them on.

Windows keeps every toast in a SQLite database (wpndatabase.db). We open it read-only and
poll for new rows, so no special permission or packaged app is needed.
"""
import os
import re
import sqlite3
import xml.etree.ElementTree as ET

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout)

DB_PATH = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Notifications\wpndatabase.db")

QUERY = """select n.Id, h.PrimaryId, n.Payload from Notification n
           join NotificationHandler h on h.RecordId = n.HandlerId
           where n.Type = 'toast' and n.Id > ? order by n.Id"""


def parse_payload(payload):
    """Toast XML -> (title, body). Empty title means nothing worth showing."""
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8", "ignore")
    try:
        root = ET.fromstring(payload)
    except ET.ParseError:
        return "", ""
    texts = []
    for t in root.iter("text"):
        if t.get("placement") == "attribution" or t.get("hint-style", "").startswith("caption"):
            continue
        s = " ".join("".join(t.itertext()).split())
        if s:
            texts.append(s)
    if not texts:
        return "", ""
    return texts[0], " ".join(texts[1:])


def friendly_app_name(app_id, apps=()):
    """'Microsoft.ScreenSketch_8wekyb3d8bbwe!App' -> 'Snipping Tool' (via the Start menu list), else a tidy guess."""
    for a in apps:
        if a.get("id", "").lower() == app_id.lower():
            return a["name"]
    name = app_id
    name = re.sub(r"^electron\.app\.", "", name, flags=re.I)
    if "!" in name:                                   # packaged: Family_hash!App
        name = name.split("!")[0].split("_")[0]
    if "\\" in name:                                  # exe path
        name = os.path.splitext(os.path.basename(name))[0]
    elif "." in name and " " not in name:             # com.vendor.app / Microsoft.Foo
        parts = [p for p in name.split(".") if p.lower() not in ("com", "microsoft", "windows", "app", "exe")]
        name = parts[-1] if parts else name
    name = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)  # ScreenSketch -> Screen Sketch
    return name[:1].upper() + name[1:]


class NotificationWatcher(QObject):
    notified = Signal(str, str, str, str)   # app_id, app name, title, body

    def __init__(self, interval_ms=1500, parent=None):
        super().__init__(parent)
        self.apps = []
        self.last_id = None
        self.ok = os.path.exists(DB_PATH)
        self.timer = QTimer(self, interval=interval_ms, timeout=self.poll)
        if self.ok:
            self.last_id = self._max_id()     # only new ones, never replay old toasts
            self.timer.start()

    def _connect(self):
        return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=0.3)

    def _max_id(self):
        try:
            with self._connect() as c:
                return c.execute("select coalesce(max(Id), 0) from Notification").fetchone()[0]
        except Exception as e:
            print("notification db:", e)
            return 0

    def poll(self):
        try:
            c = self._connect()
            try:
                rows = c.execute(QUERY, (self.last_id or 0,)).fetchall()
            finally:
                c.close()
        except Exception:
            return                            # db busy for a moment, try next tick
        for nid, app_id, payload in rows:
            self.last_id = max(self.last_id or 0, nid)
            title, body = parse_payload(payload)
            if title:
                self.notified.emit(app_id, friendly_app_name(app_id, self.apps), title, body)

    def stop(self):
        self.timer.stop()


def notifying_apps(apps=(), extra=()):
    """Apps worth listing in the ignore picker: [(name, count of saved toasts)].
    Anything that has sent a toast, plus real Start-menu apps Windows has a notification entry for."""
    ids = {a["id"].lower(): a["name"] for a in apps if a.get("id")}
    found = {}
    try:
        c = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=0.5)
        rows = c.execute("""select h.PrimaryId, count(n.Id) from NotificationHandler h
                            left join Notification n on n.HandlerId = h.RecordId and n.Type = 'toast'
                            group by h.RecordId""").fetchall()
        c.close()
    except Exception as e:
        print("notification db:", e)
        rows = []
    for app_id, count in rows:
        if count or app_id.lower() in ids:
            name = friendly_app_name(app_id, apps)
            found[name] = found.get(name, 0) + count
    for name in extra:
        found.setdefault(name, 0)
    return sorted(found.items(), key=lambda nc: (-min(nc[1], 1), nc[0].lower()))


class IgnoreAppsDialog(QDialog):
    """Checklist of apps: ticked = Bolt ignores its notifications."""
    saved = Signal(list)

    def __init__(self, apps, ignored, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Notification apps")
        self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.resize(360, 480)
        self.setStyleSheet("""
            QDialog { background:#1e222b; color:#e6e6e6; }
            QLabel { color:#cfd6e4; }
            QLineEdit, QListWidget { background:#2a2f3a; color:#e6e6e6; border:1px solid #3d4452; border-radius:4px; padding:4px; }
            QListWidget::item { padding:3px; }
            QPushButton { background:#3a4150; color:#fff; border:none; border-radius:4px; padding:6px 12px; }
            QPushButton:hover { background:#4a5366; }
            QPushButton#save { background:#2f7d4f; }
        """)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Tick the apps Bolt should <b>ignore</b>.<br>"
                             "Apps that have sent notifications are listed first."))
        self.search = QLineEdit(placeholderText="Search apps…")
        self.search.textChanged.connect(self.filter)
        lay.addWidget(self.search)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        ign = {i.lower() for i in ignored}
        for name, count in notifying_apps(apps, ignored):
            it = QListWidgetItem(f"{name}   ({count} recent)" if count else name)
            it.setData(Qt.UserRole, name)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if name.lower() in ign else Qt.Unchecked)
            self.list.addItem(it)
        row = QHBoxLayout()
        none = QPushButton("Clear all")
        none.clicked.connect(lambda: [self.list.item(i).setCheckState(Qt.Unchecked) for i in range(self.list.count())])
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save", objectName="save")
        save.clicked.connect(self.save)
        row.addWidget(none)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(save)
        lay.addLayout(row)

    def filter(self, text):
        t = text.lower().strip()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(bool(t) and t not in it.data(Qt.UserRole).lower())

    def save(self):
        names = [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                 if self.list.item(i).checkState() == Qt.Checked]
        self.saved.emit(names)
        self.accept()
