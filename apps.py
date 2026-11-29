"""
App discovery, fuzzy matching, launching, and Bolt's own "start menu" window.
"""
import difflib
import json
import os
import re
import subprocess
from pathlib import Path

from PySide6.QtCore import QFileInfo, QPoint, QPropertyAnimation, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import (QFileIconProvider, QGridLayout, QLabel, QVBoxLayout,
                               QWidget)

NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW

JUNK = re.compile(r"\b(uninstall|readme|read me|help|manual|documentation|website|"
                  r"release notes|license|changelog|what's new|support)\b", re.IGNORECASE)

ALIASES = {
    "chrome": "google chrome", "browser": "microsoft edge", "edge": "microsoft edge",
    "explorer": "file explorer", "files": "file explorer", "my files": "file explorer",
    "calc": "calculator", "cmd": "command prompt", "command line": "command prompt",
    "vscode": "visual studio code", "vs code": "visual studio code", "code": "visual studio code",
    "settings": "settings", "control panel": "control panel", "paint": "paint",
    "task manager": "task manager", "store": "microsoft store", "photos": "photos",
    "word": "word", "excel": "excel", "powerpoint": "powerpoint", "outlook": "outlook",
    "spotify": "spotify", "discord": "discord", "steam": "steam", "terminal": "terminal",
}

KNOWN_FOLDERS = {
    "{6D809377-6AF0-444B-8957-A3773F02200E}": os.environ.get("ProgramW6432", r"C:\Program Files"),
    "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}": os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
    "{F38BF404-1D43-42F2-9305-67DE0B28FC23}": os.environ.get("WINDIR", r"C:\Windows"),
    "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}": os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32"),
    "{D65231B0-B2F1-4857-A4CE-A8E7C6EA7D27}": os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "SysWOW64"),
}


def _powershell(script, timeout=20):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
    return r.stdout.strip()


def load_apps():
    """Every app in the Start menu: [{'name', 'id', 'path'}] (path = file used for the icon)."""
    out = _powershell("Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress")
    data = json.loads(out) if out else []
    if isinstance(data, dict):
        data = [data]
    lnks = {}
    for root in (Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
                 Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"):
        if root.exists():
            for f in root.rglob("*.lnk"):
                lnks.setdefault(f.stem.lower(), str(f))
    apps, seen = [], set()
    for d in data:
        name, app_id = (d.get("Name") or "").strip(), (d.get("AppID") or "").strip()
        if not name or not app_id or JUNK.search(name) or app_id.lower().startswith("http"):
            continue
        if name.lower() in seen:
            continue
        seen.add(name.lower())
        apps.append({"name": name, "id": app_id, "path": _icon_path(app_id, lnks.get(name.lower()))})
    apps.sort(key=lambda a: a["name"].lower())
    return apps


def _icon_path(app_id, lnk):
    p = app_id
    for guid, folder in KNOWN_FOLDERS.items():
        if p.upper().startswith(guid):
            p = folder + p[len(guid):]
            break
    if re.match(r"^[a-zA-Z]:\\", p) and os.path.exists(p):
        return p
    return lnk


def launch(app):
    app_id = app["id"]
    if "://" in app_id:
        os.startfile(app_id)
    else:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"], creationflags=NO_WINDOW)


def score(query, name):
    q, n = query.lower().strip(), name.lower()
    if not q:
        return 0
    if q == n:
        return 100
    if n.startswith(q):
        return 85 - min(len(n) - len(q), 20) * 0.5
    if any(w.startswith(q) for w in re.split(r"[\s\-_.]+", n)):
        return 70 - min(len(n), 30) * 0.2
    if q in n:
        return 60
    words = q.split()
    if len(words) > 1 and all(w in n for w in words):
        return 55
    ratio = difflib.SequenceMatcher(None, q, n).ratio()
    return ratio * 50 if ratio > 0.72 else 0


def rank(query, apps, limit=12):
    q = query.lower().strip()
    q = ALIASES.get(q, q)
    scored = [(score(q, a["name"]), a) for a in apps]
    scored = [(s, a) for s, a in scored if s > 0]
    scored.sort(key=lambda sa: (-sa[0], len(sa[1]["name"])))
    return [a for _, a in scored[:limit]], (scored[0][0] if scored else 0)


def find_app(query, apps):
    found, best = rank(query, apps, 1)
    return found[0] if found and best >= 40 else None


def start_button_rect():
    """Start button rectangle in physical screen pixels, or None."""
    script = r"""
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$A=[Windows.Automation.AutomationElement]
$tb=$A::RootElement.FindFirst('Children',(New-Object Windows.Automation.PropertyCondition($A::ClassNameProperty,'Shell_TrayWnd')))
$s=$tb.FindFirst('Descendants',(New-Object Windows.Automation.PropertyCondition($A::AutomationIdProperty,'StartButton')))
$r=$s.Current.BoundingRectangle; "$($r.X),$($r.Y),$($r.Width),$($r.Height)"
"""
    try:
        x, y, w, h = (int(float(v)) for v in _powershell(script).split(","))
        return QRect(x, y, w, h) if w > 0 else None
    except Exception:
        return None


# --------------------------------------------------------------------------- the menu window
def letter_icon(name, size=40):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    hue = sum(map(ord, name)) * 37 % 360
    p.setBrush(QColor.fromHsv(hue, 150, 210))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(0, 0, size, size, 9, 9)
    p.setPen(QColor("white"))
    p.setFont(QFont("Segoe UI", int(size * 0.42), QFont.Bold))
    p.drawText(pm.rect(), Qt.AlignCenter, name[:1].upper())
    p.end()
    return pm


THEMES = {
    "tech": dict(search="QLabel{background:#0f1720;color:#e6edf3;border:1px solid #3a8fd1;"
                        "border-radius:16px;padding:7px 14px;}",
                 heading="color:#cfe9ff;font:600 10pt 'Segoe UI';",
                 text="color:#e6edf3;", muted="color:#8b9bb0;font:{} 'Segoe UI';",
                 title="{}'s apps", prompt="🔍  Search for apps", typed="🔍  ",
                 empty="Nothing here…", footer="{} apps installed",
                 hover=((110, 198, 255, 55), "#6ec6ff"), press=((125, 255, 176, 110), "#7dffb0")),
    "forest": dict(search="QLabel{background:#0d2617;color:#f3ffe6;border:1px solid #b48cff;"
                          "border-radius:16px;padding:7px 14px;}",
                   heading="color:#e9ffd0;font:600 10pt 'Segoe UI';",
                   text="color:#eef8e2;", muted="color:#9dc29a;font:{} 'Segoe UI';",
                   title="🍄  {}'s enchanted grove", prompt="🔮  Ask the forest…", typed="🔮  ",
                   empty="Only leaves here… 🍃", footer="✨ {} apps growing in the grove",
                   hover=((214, 255, 120, 50), "#d6ff78"), press=((196, 150, 255, 120), "#c496ff")),
}


def _menu_theme(border, search, text, muted, hover, press, **words):
    def rgb(c):
        q = QColor(c)
        return q.red(), q.green(), q.blue()
    return dict(search=f"QLabel{{background:{search};color:{text};border:1px solid {border};border-radius:16px;padding:7px 14px;}}",
                heading=f"color:{text};font:600 10pt 'Segoe UI';", text=f"color:{text};", muted=f"color:{muted};" + "font:{} 'Segoe UI';",
                hover=((*rgb(hover), 50), hover), press=((*rgb(press), 120), press), **words)


THEMES["mushroom"] = _menu_theme("#d9694f", "#1a0e10", "#fbeedd", "#c4a08a", "#ffb38a", "#e8604f", title="🍄  {}'s mushroom village",
                                 prompt="🍄  Ask around the village…", typed="🍄  ", empty="Nobody home under that cap…", footer="🍄 {} apps in the village")
THEMES["ocean"] = _menu_theme("#2fb8b0", "#071821", "#e8fbf8", "#8fbcc0", "#6ff0e0", "#ff9d85", title="🐚  {}'s reef",
                              prompt="🌊  Dive for an app…", typed="🌊  ", empty="Only bubbles here…", footer="🐠 {} apps in the reef")
THEMES["galaxy"] = _menu_theme("#9a6bff", "#0b081c", "#f1ecff", "#a99fd0", "#ff9be6", "#9fe8ff", title="🌌  {}'s galaxy",
                               prompt="🔭  Scan the stars…", typed="🔭  ", empty="Just empty space…", footer="⭐ {} apps in orbit")
from themes import drift, glow, make_flies, paint_panel, star  # noqa: E402


class Tile(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(96, 86)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 8, 4, 4)
        lay.setSpacing(4)
        self.icon = QLabel(alignment=Qt.AlignCenter)
        self.icon.setFixedHeight(40)
        self.text = QLabel(alignment=Qt.AlignHCenter | Qt.AlignTop)
        self.text.setWordWrap(True)
        self.text.setFont(QFont("Segoe UI", 8))
        self.text.setStyleSheet("color:#e6edf3;")
        lay.addWidget(self.icon)
        lay.addWidget(self.text)
        self.mode = ""
        self.theme = THEMES["tech"]

    def set_mode(self, mode):
        self.mode = mode
        self.update()

    def paintEvent(self, e):
        if not self.mode:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fill, edge = self.theme["press" if self.mode == "press" else "hover"]
        p.setBrush(QColor(*fill))
        p.setPen(QColor(edge))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
        if self.theme is not THEMES["tech"]:                        # magic twinkles around the chosen tile
            r = self.rect()
            for x, y, k in ((r.left() + 8, r.top() + 8, 0), (r.right() - 9, r.top() + 12, 1), (r.right() - 12, r.bottom() - 10, 2)):
                star(p, x, y, 4 if self.mode == "press" else 3, QColor(glow()[k + (1 if self.mode == "press" else 0)]))


class AppMenu(QWidget):
    COLS, ROWS = 4, 3

    def __init__(self, bot_name, style="tech"):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.theme = THEMES["tech"]
        self.style_name = "tech"
        self.owner = bot_name
        self.total = None
        self.t = 0
        self.flies = make_flies(16)
        self.fly_timer = QTimer(self, interval=60, timeout=self._drift)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.icons = {}
        self.provider = QFileIconProvider()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)
        self.search = QLabel()
        self.search.setFont(QFont("Segoe UI", 10))
        self.search.setStyleSheet("QLabel{background:#0f1720;color:#e6edf3;border:1px solid #3a8fd1;"
                                  "border-radius:16px;padding:7px 14px;}")
        lay.addWidget(self.search)
        self.heading = QLabel(f"{bot_name}'s apps")
        self.heading.setStyleSheet("color:#cfe9ff;font:600 10pt 'Segoe UI';")
        lay.addWidget(self.heading)
        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        self.tiles = []
        for i in range(self.COLS * self.ROWS):
            t = Tile()
            grid.addWidget(t, i // self.COLS, i % self.COLS)
            self.tiles.append(t)
        lay.addWidget(grid_host)
        self.empty = QLabel("Nothing here…", self, alignment=Qt.AlignCenter)
        self.empty.setStyleSheet("color:#8b9bb0;font:italic 10pt 'Segoe UI';")
        self.empty.hide()
        self.footer = QLabel(alignment=Qt.AlignRight)
        self.footer.setStyleSheet("color:#8b9bb0;font:8pt 'Segoe UI';")
        lay.addWidget(self.footer)
        self.apps = []
        self.set_owner(bot_name, style)
        self.adjustSize()
        self.anim = None

    def set_owner(self, name, style="tech"):
        """Who owns the menu and which theme it has."""
        self.owner, self.style_name = name, style if style in THEMES else "tech"
        plain = self.style_name == "tech"
        th = self.theme = THEMES[self.style_name]
        self.search.setStyleSheet(th["search"])
        self.heading.setStyleSheet(th["heading"])
        self.heading.setText(th["title"].format(name))
        self.empty.setStyleSheet(th["muted"].format("italic 10pt"))
        self.empty.setText(th["empty"])
        self.footer.setStyleSheet(th["muted"].format("8pt"))
        if self.total is not None:
            self.footer.setText(th["footer"].format(self.total))
        self.layout().setContentsMargins(18, 16 if plain else 22, 18, 14 if plain else 26)
        for t in self.tiles:
            t.theme = th
            t.text.setStyleSheet(th["text"])
            t.update()
        self.set_query("")
        self.update()

    def _drift(self):
        self.t += 1
        drift(self.flies, self.t)
        self.update()

    def showEvent(self, e):
        self.fly_timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self.fly_timer.stop()
        super().hideEvent(e)

    def icon_for(self, app):
        key = app["name"]
        if key not in self.icons:
            pm = None
            if app.get("path"):
                ic = self.provider.icon(QFileInfo(app["path"]))
                if not ic.isNull():
                    pm = ic.pixmap(40, 40)
            self.icons[key] = pm if pm and not pm.isNull() else letter_icon(key)
        return self.icons[key]

    def set_apps(self, apps, total=None):
        self.apps = apps[:len(self.tiles)]
        for i, t in enumerate(self.tiles):
            if i < len(self.apps):
                a = self.apps[i]
                t.icon.setPixmap(self.icon_for(a))
                name = a["name"] if len(a["name"]) <= 26 else a["name"][:24] + "…"
                t.text.setText(name)
                t.setVisible(True)
            else:
                t.icon.clear()
                t.text.setText("")
            t.set_mode("")
        self.empty.setVisible(not self.apps)
        if not self.apps:
            g = self.tiles[0].parentWidget().geometry()
            self.empty.setGeometry(g)
            self.empty.raise_()
        if total is not None:
            self.total = total
            self.footer.setText(self.theme["footer"].format(total))

    def set_query(self, text, caret=True):
        th = self.theme
        self.search.setText((th["typed"] + text + ("▏" if caret else "")) if text else th["prompt"])

    def highlight(self, i, mode="hover"):
        for j, t in enumerate(self.tiles):
            t.set_mode(mode if j == i else "")

    def tile_center(self, i):
        t = self.tiles[i]
        return t.mapToGlobal(t.rect().center())

    def tile_rect(self, i):
        t = self.tiles[i]
        return QRect(t.mapToGlobal(QPoint(0, 0)), t.size())

    def pop_open(self, x, bottom):
        self.adjustSize()
        self.move(x, bottom - self.height())
        self.setWindowOpacity(0.0)
        self.show()
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(220)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()

    def shake(self):
        x0 = self.x()
        for k, dx in enumerate((-10, 10, -8, 8, -4, 4, 0)):
            QTimer.singleShot(k * 45, lambda dx=dx: self.move(x0 + dx, self.y()))

    def fade_close(self):
        self.anim = QPropertyAnimation(self, b"windowOpacity")
        self.anim.setDuration(200)
        self.anim.setStartValue(self.windowOpacity())
        self.anim.setEndValue(0.0)
        self.anim.finished.connect(self.hide)
        self.anim.start()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        paint_panel(p, self.rect(), self.style_name, self.t, self.flies, radius=16)
