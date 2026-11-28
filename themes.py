"""Panel themes for everything around the buddy: chat box, speech bubble, cards, menus, windows and portals.

Two looks:
  tech    - the robot's dark navy panels with glowing circuit traces
  forest  - an enchanted forest: mossy green panels, vines, leaves, pines, mushrooms and drifting fireflies

The config key "theme" is "auto" (match the buddy: robot -> tech, animals -> forest), "tech" or "forest".
"""
import math
import random
import re
import weakref

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget

CHOICES = {"auto": "✨ Match buddy", "tech": "⚙ Tech", "forest": "🍃 Enchanted forest"}


def resolve(choice, is_pet):
    choice = choice if choice in ("tech", "forest") else "auto"
    return ("forest" if is_pet else "tech") if choice == "auto" else choice


# ---------------------------------------------------------------- colours
# every window was written with the tech palette; the forest look swaps these colours
FOREST_MAP = {
    "#161e28": "#10291a", "#1e222b": "#12301f", "#0f1720": "#0b2015", "#2a2f3a": "#183a26",
    "#2b3a4a": "#2f5a3a", "#3d4452": "#3c6b45", "#3a8fd1": "#b48cff", "#6ec6ff": "#b9e86f",
    "#1f4a6e": "#3a2a63", "#3a4150": "#2d5a37", "#4a5366": "#3d7548", "#333a47": "#234a30",
    "#3a4f6a": "#4a3a7a", "#1b2a3a": "#1d4029", "#e6edf3": "#eef8e2", "#e6e6e6": "#eef8e2",
    "#cfe9ff": "#dff2c8", "#cfd6e4": "#dff2c8", "#8f98a8": "#9dc29a", "#8b9bb0": "#9dc29a",
    "#f2f6fa": "#f6fbef", "#2f7d4f": "#6b45b8", "#3a9a61": "#7d57cc", "#7dffb0": "#d9c2ff",
}
_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


def recolor(qss, name):
    if name != "forest" or not qss:
        return qss
    return _HEX.sub(lambda m: FOREST_MAP.get(m.group(0).lower(), m.group(0)), qss)


def menu_qss(name):
    if name == "forest":
        return ("QMenu{background:#12301f;color:#eef8e2;border:1px solid #6fae5a;border-radius:8px;padding:5px;}"
                "QMenu::item{padding:5px 22px 5px 14px;border-radius:5px;}"
                "QMenu::item:selected{background:#4a3a7a;color:#ffffff;}"
                "QMenu::item:disabled{color:#7f9e7c;}"
                "QMenu::separator{height:1px;background:#2f5a3a;margin:4px 8px;}"
                "QMenu::indicator{width:12px;height:12px;}")
    return ("QMenu{background:#161e28;color:#e6edf3;border:1px solid #3a8fd1;border-radius:8px;padding:5px;}"
            "QMenu::item{padding:5px 22px 5px 14px;border-radius:5px;}"
            "QMenu::item:selected{background:#1f4a6e;color:#ffffff;}"
            "QMenu::item:disabled{color:#6b7a8c;}"
            "QMenu::separator{height:1px;background:#2b3a4a;margin:4px 8px;}"
            "QMenu::indicator{width:12px;height:12px;}")


# per-theme colours for painted panels and portals
PANEL = {
    "tech": dict(border="#3a8fd1", accent="#6ec6ff", text="#e6edf3", muted="#8b9bb0", name_color="#7dffb0",
                 bubble="#fdfdf8", bubble_text="#1e2430", bubble_line="#1e2430"),
    "forest": dict(border="#6fae5a", accent="#b9e86f", text="#eef8e2", muted="#9dc29a", name_color="#d9c2ff",
                   bubble="#fbf5e1", bubble_text="#2b3a1f", bubble_line="#3f6b35"),
}
LEAVES = ("#3f8f4a", "#5fb35a", "#2f6e3a", "#7cc96a")
GLOW = ("#fff7a8", "#d6ff78", "#ffffff", "#ffd84a", "#c9b2ff")


# ---------------------------------------------------------------- the current theme
class _Hub(QObject):
    changed = Signal(str)


hub = _Hub()
_state = {"name": "tech"}
_tracked = weakref.WeakSet()


def name():
    return _state["name"]


def panel():
    return PANEL[_state["name"]]


def set_theme(new):
    new = new if new in PANEL else "tech"
    if new == _state["name"]:
        return
    _state["name"] = new
    app = QApplication.instance()
    if app:
        app.setStyleSheet(menu_qss(new))
    for w in list(_tracked):
        try:
            skin(w)
            w.update()
        except RuntimeError:          # widget already deleted
            pass
    hub.changed.emit(new)


def install():
    """Call once at start-up: right-click menus follow the theme."""
    app = QApplication.instance()
    if app:
        app.setStyleSheet(menu_qss(_state["name"]))


def skin(widget, theme=None):
    """Recolour a window's stylesheets (and its children's) for a theme. Safe to call again."""
    theme = theme or _state["name"]
    widget.setProperty("bolt_theme", theme)
    for w in [widget] + widget.findChildren(QWidget):
        if w.property("bolt_noskin"):
            continue
        cur = w.styleSheet()
        if not cur and w.property("bolt_orig") is None:
            continue
        last, orig = w.property("bolt_last"), w.property("bolt_orig")
        if orig is None or cur != last:          # first time, or the code changed it since
            orig = cur
            w.setProperty("bolt_orig", orig)
        new = recolor(orig, theme)
        w.setProperty("bolt_last", new)
        if new != cur:
            w.setStyleSheet(new)


def track(widget, decor=True):
    """Keep a window in the current theme from now on (and give it leafy / circuit corners)."""
    _tracked.add(widget)
    if decor and widget.property("bolt_decor") is None:
        Decor(widget)
        widget.setProperty("bolt_decor", True)
    skin(widget)


# ---------------------------------------------------------------- little painted bits
def star(p, x, y, r, color):
    """A 4-point twinkle."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(x, y - r), QPointF(x + r * 0.28, y - r * 0.28), QPointF(x + r, y),
                             QPointF(x + r * 0.28, y + r * 0.28), QPointF(x, y + r), QPointF(x - r * 0.28, y + r * 0.28),
                             QPointF(x - r, y), QPointF(x - r * 0.28, y - r * 0.28)]))


def leaf(p, x, y, length, angle, color):
    p.save()
    p.translate(x, y)
    p.rotate(angle)
    path = QPainterPath(QPointF(0, 0))
    path.quadTo(length * 0.5, -length * 0.38, length, 0)
    path.quadTo(length * 0.5, length * 0.38, 0, 0)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawPath(path)
    p.setPen(QPen(QColor(255, 255, 255, 60), 1))
    p.drawLine(QPointF(1, 0), QPointF(length * 0.85, 0))
    p.restore()


def mushroom(p, x, y, size, cap):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#f3e6cf"))
    p.drawRoundedRect(QRectF(x - size * 0.22, y - size * 0.75, size * 0.44, size * 0.75), 2, 2)
    p.setBrush(QColor(cap))
    p.drawChord(QRectF(x - size * 0.6, y - size * 1.25, size * 1.2, size * 1.0), 0, 180 * 16)
    p.setBrush(QColor("#fff6e6"))
    for dx, dy in ((-0.25, -1.0), (0.18, -1.08), (0.32, -0.9)):
        p.drawEllipse(QPointF(x + dx * size, y + dy * size), size * 0.08, size * 0.08)


def make_flies(n=12):
    return [[random.random(), random.random(), random.uniform(0, 6.3), random.uniform(0.6, 1.4)] for _ in range(n)]


def drift(flies, t):
    for f in flies:
        f[0] = (f[0] + 0.0016 * f[3] * math.cos(t * 0.05 + f[2])) % 1.0
        f[1] = min(0.97, max(0.03, f[1] + 0.0022 * math.sin(t * 0.07 * f[3] + f[2])))


class Ambient:
    """Gently animates a panel (fireflies drifting, LEDs blinking) while it's on screen."""

    def __init__(self, widget, flies=12, interval=60):
        self.w, self.t, self.flies = widget, 0, make_flies(flies)
        self.timer = QTimer(widget, interval=interval, timeout=self._tick)
        widget.installEventFilter(_AmbientFilter(self, widget))

    def _tick(self):
        if not self.w.isVisible():
            return self.timer.stop()
        self.t += 1
        drift(self.flies, self.t)
        self.w.update()


class _AmbientFilter(QObject):
    def __init__(self, amb, parent):
        super().__init__(parent)
        self.amb = amb

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show:
            self.amb.timer.start()
        elif ev.type() == QEvent.Hide:
            self.amb.timer.stop()
        return False


# ---------------------------------------------------------------- whole panels
def paint_panel(p, rect, theme=None, t=0, flies=None, radius=14, border=None, floor=True, fill_alpha=248):
    """Background + border + decorations of a floating panel."""
    theme = theme or _state["name"]
    r = QRectF(rect).adjusted(1, 1, -1, -1)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    if theme == "forest":
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        g.setColorAt(0.0, QColor(20, 58, 36, fill_alpha))
        g.setColorAt(0.6, QColor(13, 38, 24, fill_alpha))
        g.setColorAt(1.0, QColor(30, 26, 48, fill_alpha))             # dusk violet near the forest floor
        p.setPen(QPen(QColor(border or "#6fae5a"), 2))
        p.setBrush(g)
        p.drawRoundedRect(r, radius, radius)
        if floor:
            _pines(p, r)
        p.setPen(QPen(QColor(180, 140, 255, 90), 1))                   # faint magic inner rim
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(4, 4, -4, -4), max(2, radius - 4), max(2, radius - 4))
        _vine(p, r)
        _corner_leaves(p, r)
        if floor:
            mushroom(p, r.left() + 24, r.bottom() - 4, 13, "#d94a4a")
            mushroom(p, r.left() + 38, r.bottom() - 4, 8, "#b07bff")
            mushroom(p, r.right() - 22, r.bottom() - 4, 11, "#d94a4a")
            mushroom(p, r.right() - 36, r.bottom() - 4, 7, "#ffb02e")
        _fireflies(p, r, t, flies)
    else:
        p.setPen(QPen(QColor(border or "#3a8fd1"), 1.5))
        p.setBrush(QColor(22, 30, 40, fill_alpha))
        p.drawRoundedRect(r, radius, radius)
        _circuits(p, r, t)
    p.restore()


def _pines(p, r):
    p.save()
    p.setClipRect(r.adjusted(3, 3, -3, -3))
    p.setPen(Qt.NoPen)
    n = max(4, int(r.width() / 46))
    for k in range(n + 1):
        tx = r.left() + (k + 0.3) * r.width() / (n + 0.5)
        th = 46 + (k * 37) % 40
        p.setBrush(QColor(8, 30, 18, 150) if k % 2 else QColor(14, 44, 26, 130))
        for lvl in range(3):
            top = r.bottom() - th + lvl * th * 0.28
            half = 9 + lvl * 6 + (k % 3) * 2
            p.drawPolygon(QPolygonF([QPointF(tx, top), QPointF(tx + half, top + th * 0.42),
                                     QPointF(tx - half, top + th * 0.42)]))
    p.restore()


def _vine(p, r):
    w = r.width()
    vine = QPainterPath(QPointF(r.left() + 14, r.top() + 3))
    steps = max(3, int(w / 60))
    for k in range(1, steps + 1):
        x = r.left() + 14 + (w - 28) * k / steps
        vine.quadTo(x - (w - 28) / (2 * steps), r.top() + (8 if k % 2 else -1), x, r.top() + 3)
    p.setPen(QPen(QColor("#4c8a3f"), 2))
    p.setBrush(Qt.NoBrush)
    p.drawPath(vine)
    n = max(4, int(w / 36))
    for k in range(n + 1):
        x = r.left() + 20 + (w - 40) * k / n
        leaf(p, x, r.top() + 4, 13 + (k % 3) * 3, 40 + (k % 2) * 90 + (k * 13) % 30, LEAVES[k % len(LEAVES)])


def _corner_leaves(p, r, size=22):
    for x, y, base in ((r.left() + 3, r.top() + 3, 20), (r.right() - 3, r.top() + 3, 110),
                       (r.left() + 3, r.bottom() - 3, -40), (r.right() - 3, r.bottom() - 3, 200)):
        for k, ang in enumerate((-25, 0, 25)):
            leaf(p, x, y, size - k * 3, base + ang, LEAVES[k])


def _fireflies(p, r, t, flies):
    if flies is None:
        rnd = random.Random(int(r.width() * 7 + r.height()))
        flies = [[rnd.random(), rnd.random(), rnd.uniform(0, 6.3), 1.0] for _ in range(8)]
    for i, (fx, fy, ph, sp) in enumerate(flies):
        x, y = r.left() + 10 + fx * (r.width() - 20), r.top() + 14 + fy * (r.height() - 28)
        glow = 0.5 + 0.5 * math.sin(t * 0.15 * sp + ph)
        c = QColor(GLOW[i % len(GLOW)])
        c.setAlpha(int(110 + 145 * glow))
        halo = QColor(c)
        halo.setAlpha(int(70 * glow))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(x, y), 7, 7)
        star(p, x, y, 1.6 + 1.6 * glow, c)


def _circuits(p, r, t):
    """Glowing circuit traces in the corners with blinking LEDs."""
    line = QColor(58, 143, 209, 110)
    p.setPen(QPen(line, 1.4))
    p.setBrush(Qt.NoBrush)
    traces = (
        # top-left
        [(r.left() + 6, r.top() + 26), (r.left() + 14, r.top() + 18), (r.left() + 44, r.top() + 18), (r.left() + 52, r.top() + 10)],
        [(r.left() + 6, r.top() + 36), (r.left() + 22, r.top() + 36), (r.left() + 30, r.top() + 28)],
        # bottom-right
        [(r.right() - 6, r.bottom() - 26), (r.right() - 14, r.bottom() - 18), (r.right() - 44, r.bottom() - 18),
         (r.right() - 52, r.bottom() - 10)],
        [(r.right() - 6, r.bottom() - 36), (r.right() - 22, r.bottom() - 36), (r.right() - 30, r.bottom() - 28)],
        # top-right tick marks
        [(r.right() - 40, r.top() + 6), (r.right() - 40, r.top() + 12), (r.right() - 12, r.top() + 12)],
    )
    for pts in traces:
        for a, b in zip(pts, pts[1:]):
            p.drawLine(QPointF(*a), QPointF(*b))
    p.setPen(Qt.NoPen)
    leds = [traces[0][-1], traces[1][-1], traces[2][-1], traces[3][-1], traces[4][-1]]
    for i, (x, y) in enumerate(leds):
        on = 0.5 + 0.5 * math.sin(t * 0.12 + i * 1.7)
        c = QColor("#6ec6ff" if i % 2 else "#7dffb0")
        halo = QColor(c)
        halo.setAlpha(int(60 * on))
        p.setBrush(halo)
        p.drawEllipse(QPointF(x, y), 4.5, 4.5)
        c.setAlpha(int(140 + 115 * on))
        p.setBrush(c)
        p.drawEllipse(QPointF(x, y), 2, 2)


class Decor(QWidget):
    """Transparent overlay that adds corner decorations (leaves / circuits) to an ordinary window."""

    def __init__(self, host):
        super().__init__(host)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setProperty("bolt_noskin", True)
        host.installEventFilter(self)
        self.setGeometry(host.rect())
        self.raise_()

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Resize, QEvent.Show, QEvent.ChildAdded, QEvent.LayoutRequest):
            self.setGeometry(obj.rect())
            self.raise_()
        return False

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if (self.parent().property("bolt_theme") or _state["name"]) == "forest":
            _corner_leaves(p, r, 26)
            for x, y, k in ((r.left() + 34, r.top() + 10, 0), (r.right() - 38, r.top() + 12, 3),
                            (r.right() - 14, r.bottom() - 40, 4)):
                star(p, x, y, 3, QColor(GLOW[k]))
        else:
            _circuits(p, r, 0)


# ---------------------------------------------------------------- portals
PORTAL = {
    "tech": dict(glow=(160, 90, 255), hole="#0b0318", rings=["#2a0a4a", "#5b21b6", "#8b5cf6", "#22d3ee", "#a5f3fc"],
                 rim=["#5b21b6", "#8b5cf6", "#22d3ee", "#a5f3fc"], spark=("#ffffff",), segment="#a5f3fc"),
    "forest": dict(glow=(150, 230, 110), hole="#06140b", rings=["#0b2a16", "#1f5e30", "#4fa34a", "#c9e86a", "#fff3a8"],
                   rim=["#2f7d3a", "#7cc96a", "#ffd84a", "#ff9be6"], spark=GLOW, segment=None),
}


def portal_style(p_name=None):
    return PORTAL.get(p_name or _state["name"], PORTAL["tech"])
