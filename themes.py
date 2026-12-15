"""Panel themes for everything around the buddy: chat box, speech bubble, cards, menus, windows and portals.

  tech      - the robot's dark navy panels with glowing circuit traces
  forest    - an enchanted forest: mossy green panels, vines, leaves, pines, mushrooms and drifting fireflies
  mushroom  - a mushroom village: warm red-brown panels, spotted caps and floating spores
  ocean     - a reef: deep teal panels, seaweed, shells and rising bubbles
  galaxy    - deep space: violet panels, stars, a ringed planet and a moon

The config key "theme" is "auto" (match the buddy: robot -> tech, animals -> forest) or one of these.
"""
import math
import random
import re
import sys
import weakref

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QApplication, QWidget

CHOICES = {"auto": "✨ Match buddy", "tech": "⚙ Tech", "forest": "🍃 Enchanted forest",
           "mushroom": "🍄 Mushroom", "ocean": "🌊 Ocean", "galaxy": "🌌 Galaxy"}


BUILT_IN = tuple(k for k in CHOICES if k != "auto")
PLUGIN = {}       # themes plugins added: name -> what add() was given (its painting hooks)
BUDDY = {}        # a buddy (look "animal") -> the theme "Match buddy" picks for it


def resolve(choice, is_pet, animal=None):
    choice = choice if choice in CHOICES else "auto"
    if choice != "auto":
        return choice
    return BUDDY.get(animal) or ("forest" if is_pet else "tech")


def like(name):
    """A built-in theme to show where a plugin's can't be (friends, a phone without it): the one it says it's most like."""
    return PLUGIN[name].get("like", "tech") if name in PLUGIN else name


def add(name, spec):
    """A theme from a plugin (ctx.add_theme, see PLUGINS.md). spec: label, colors (21 colours, the same roles as _ROLES), panel,
    scene (3), glows (5), portal, like, buddies (looks it matches), and painting hooks: ground, motes, corners, sprig, bit, sprout."""
    if not isinstance(name, str) or not name.isidentifier() or name in BUILT_IN or name == "auto":
        raise ValueError(f"a theme can't be called {name!r}")
    cols = str(spec["colors"]).split()
    if len(cols) != len(_ROLES) or not all(_HEX.fullmatch(c) for c in cols):
        raise ValueError(f"colors needs {len(_ROLES)} colours like #1a0e10, in the same order as the built-in themes")
    panel = {**PANEL["tech"], **dict(spec.get("panel") or {})}
    portal = {**PORTAL["tech"], **dict(spec.get("portal") or {})}
    scene, glows = tuple(spec.get("scene") or SCENES["mushroom"]), tuple(spec.get("glows") or GLOWS["mushroom"])
    if len(scene) != 3 or len(glows) != 5:
        raise ValueError("scene needs 3 colours and glows 5")
    CHOICES[name] = str(spec.get("label") or name.title())[:30]
    MAPS[name] = _palette(" ".join(c.lower() for c in cols))
    PANEL[name], PORTAL[name], SCENES[name], GLOWS[name] = panel, portal, scene, glows
    PLUGIN[name] = dict(spec, like=spec.get("like") if spec.get("like") in BUILT_IN else "mushroom")
    for kind in spec.get("buddies") or ():
        BUDDY[kind] = name


def remove(name):
    if name not in PLUGIN:
        return
    for d in (CHOICES, MAPS, PANEL, PORTAL, SCENES, GLOWS, PLUGIN):
        d.pop(name, None)
    for k in [k for k, v in BUDDY.items() if v == name]:
        BUDDY.pop(k)
    if _state["name"] == name:
        set_theme("tech")


def _hook(theme, what):
    fn = PLUGIN.get(theme, {}).get(what)
    return fn if callable(fn) else None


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
# the tech colours by what they're for; each new theme gives its own in the same order
_ROLES = ("#161e28", "#1e222b", "#0f1720", "#2a2f3a", "#2b3a4a", "#3d4452", "#3a8fd1", "#6ec6ff", "#1f4a6e", "#3a4150", "#4a5366", "#333a47",
          "#3a4f6a", "#1b2a3a", "#e6edf3", "#cfd6e4", "#8f98a8", "#f2f6fa", "#2f7d4f", "#3a9a61", "#7dffb0")
_SAME = {"#e6e6e6": "#e6edf3", "#cfe9ff": "#cfd6e4", "#8b9bb0": "#8f98a8"}


def _palette(colors):
    m = dict(zip(_ROLES, colors.split()))
    return {**m, **{k: m[v] for k, v in _SAME.items()}}


MAPS = {"forest": FOREST_MAP,
        "mushroom": _palette("#241416 #2b1a1c #1a0e10 #3a2426 #5a3a36 #6e4a40 #d9694f #ffb38a #7a2f2f #55342f #6a443c #452b2a "
                             "#8a3f38 #3f2523 #fbeedd #f3dcc0 #c4a08a #fff6ea #b83f38 #d0554a #ffd9a0"),
        "ocean": _palette("#0a212c #0d2833 #071821 #143844 #1f5260 #2a6675 #2fb8b0 #6ff0e0 #12586e #1d4a58 #2a6272 #1a4350 "
                          "#1d6a80 #123a46 #e8fbf8 #cdf2ee #8fbcc0 #f2fffd #b84a36 #d0624c #ffd9a8"),
        "galaxy": _palette("#120f28 #171330 #0b081c #241d47 #3a2f6b #4a3d85 #9a6bff #ff9be6 #45257a #362c66 #473b82 #2c2452 "
                           "#5a2f94 #241c4a #f1ecff #dcd2ff #a99fd0 #faf7ff #8a2f9e #a444ba #9fe8ff")}
_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


def recolor(qss, name):
    if name not in MAPS or not qss:
        return qss
    return _HEX.sub(lambda m: MAPS[name].get(m.group(0).lower(), m.group(0)), qss)


def menu_qss(name):
    if name == "forest":
        return ("QMenu{background:#12301f;color:#eef8e2;border:1px solid #6fae5a;border-radius:8px;padding:5px;}"
                "QMenu::item{padding:5px 22px 5px 14px;border-radius:5px;}"
                "QMenu::item:selected{background:#4a3a7a;color:#ffffff;}"
                "QMenu::item:disabled{color:#7f9e7c;}"
                "QMenu::separator{height:1px;background:#2f5a3a;margin:4px 8px;}"
                "QMenu::indicator{width:12px;height:12px;}")
    if name in MAPS:
        return recolor(menu_qss("tech"), name).replace("#6b7a8c", MAPS[name]["#8f98a8"])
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
    "mushroom": dict(border="#d9694f", accent="#ffb38a", text="#fbeedd", muted="#c4a08a", name_color="#ffd9a0",
                     bubble="#fff3e2", bubble_text="#43211c", bubble_line="#a8453a"),
    "ocean": dict(border="#2fb8b0", accent="#6ff0e0", text="#e8fbf8", muted="#8fbcc0", name_color="#ffd9a8",
                  bubble="#eefcfa", bubble_text="#0f3540", bubble_line="#1f7f86"),
    "galaxy": dict(border="#9a6bff", accent="#ff9be6", text="#f1ecff", muted="#a99fd0", name_color="#9fe8ff",
                   bubble="#f6f1ff", bubble_text="#2a1d52", bubble_line="#6a45c8"),
}
LEAVES = ("#3f8f4a", "#5fb35a", "#2f6e3a", "#7cc96a")
GLOW = ("#fff7a8", "#d6ff78", "#ffffff", "#ffd84a", "#c9b2ff")
GLOWS = {"mushroom": ("#ffe3b0", "#ffb38a", "#ffffff", "#ffd84a", "#ff9d8a"), "ocean": ("#b8fff4", "#6ff0e0", "#ffffff", "#ffd9a8", "#8fd8ff"),
         "galaxy": ("#ffffff", "#ff9be6", "#9fe8ff", "#ffe08a", "#c9b2ff")}
CAPS = ("#d6453d", "#e8823a", "#d6453d", "#b98a5a", "#c45a8a")
FISH = ("#ff9d6b", "#ffd84a", "#ff7a8a")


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


def glow(theme=None):
    return GLOWS.get(theme or _state["name"], GLOW)


def shell(p, x, y, size, color):
    """A fan shell standing on (x, y)."""
    p.setPen(QPen(QColor(255, 255, 255, 120), 1))
    p.setBrush(QColor(color))
    p.drawPie(QRectF(x - size * 0.6, y - size * 0.7, size * 1.2, size * 1.4), 0, 180 * 16)
    for a in (40, 65, 90, 115, 140):
        p.drawLine(QPointF(x, y), QPointF(x + math.cos(math.radians(a)) * size * 0.55, y - math.sin(math.radians(a)) * size * 0.62))


def weed(p, x, y, size, color, t=0):
    """A strand of seaweed swaying from the sea floor."""
    path = QPainterPath(QPointF(x, y))
    for k in range(1, 5):
        sway = math.sin(t * 0.05 + k + x) * size * 0.05 * k
        path.quadTo(x + (size * 0.16 if k % 2 else -size * 0.16) + sway, y - size * (k - 0.5) / 4, x + sway, y - size * k / 4)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(color), max(1.5, size * 0.1), Qt.SolidLine, Qt.RoundCap))
    p.drawPath(path)


def fish(p, x, y, size, color, flip=1):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QRectF(x - size * 0.5, y - size * 0.28, size, size * 0.56))
    p.drawPolygon(QPolygonF([QPointF(x - flip * size * 0.4, y), QPointF(x - flip * size * 0.8, y - size * 0.28), QPointF(x - flip * size * 0.8, y + size * 0.28)]))
    p.setBrush(QColor("#10202a"))
    p.drawEllipse(QPointF(x + flip * size * 0.28, y - size * 0.06), max(0.8, size * 0.07), max(0.8, size * 0.07))


def bubble(p, x, y, r, alpha=150):
    p.setPen(QPen(QColor(190, 250, 245, alpha), 1.2))
    p.setBrush(QColor(140, 230, 225, alpha // 5))
    p.drawEllipse(QPointF(x, y), r, r)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, alpha))
    p.drawEllipse(QPointF(x - r * 0.35, y - r * 0.35), r * 0.2, r * 0.2)


def planet(p, x, y, r, color, ring="#ffe08a"):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(x, y), r, r)
    p.setBrush(QColor(255, 255, 255, 40))
    p.drawEllipse(QPointF(x - r * 0.25, y - r * 0.3), r * 0.5, r * 0.35)
    if ring:
        p.save()
        p.translate(x, y)
        p.rotate(-20)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(ring), max(1.2, r * 0.18)))
        p.drawArc(QRectF(-r * 1.75, -r * 0.5, r * 3.5, r), 160 * 16, 220 * 16)     # in front, so not across its top
        p.restore()


def moon(p, x, y, r, color="#ffe9b0"):
    path, bite = QPainterPath(), QPainterPath()
    path.addEllipse(QPointF(x, y), r, r)
    bite.addEllipse(QPointF(x + r * 0.5, y - r * 0.25), r * 0.85, r * 0.85)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawPath(path.subtracted(bite))


def bit(p, theme, x, y, size, angle, k):
    """One small piece of a theme, like a leaf of the forest."""
    if _hook(theme, "bit"):
        return _hook(theme, "bit")(p, x, y, size, angle, k)
    if theme == "mushroom":
        p.save()
        p.translate(x, y)
        p.rotate(angle)
        mushroom(p, 0, size * 0.5, size * 0.8, CAPS[k % len(CAPS)])
        p.restore()
    elif theme == "ocean":
        bubble(p, x, y, size * (0.28 + 0.1 * (k % 3)), 200)
    elif theme == "galaxy":
        star(p, x, y, size * (0.4 + 0.12 * (k % 3)), QColor(GLOWS["galaxy"][k % 5]))
    else:
        leaf(p, x, y, size, angle, LEAVES[k % 4])


def sprout(p, theme, x, y, size, k):
    """Something standing on the ground: a mushroom, a shell, a little planet."""
    if _hook(theme, "sprout"):
        return _hook(theme, "sprout")(p, x, y, size, k)
    if theme == "ocean":
        shell(p, x, y, size, ("#ff9d85", "#ffd9a8", "#f7a8c4")[k % 3]) if k % 2 == 0 else weed(p, x, y, size * 1.6, "#3fae7a")
    elif theme == "galaxy":
        planet(p, x, y - size * 0.6, size * 0.45, ("#ff9be6", "#9a6bff", "#6fd0ff", "#ffb36b")[k % 4], "#ffe08a" if k % 2 == 0 else "")
    else:
        mushroom(p, x, y, size, (CAPS if theme == "mushroom" else ("#d94a4a", "#b07bff", "#d94a4a", "#ffb02e"))[k % 4])


def sprig(p, w):
    """On the corner of a speech bubble."""
    name = _state["name"]
    if _hook(name, "sprig"):
        return _hook(name, "sprig")(p, w)
    if name == "mushroom":
        mushroom(p, 8, 12, 10, CAPS[0])
        mushroom(p, 16, 11, 6, CAPS[1])
    elif name == "ocean":
        bubble(p, 6, 8, 4, 220)
        bubble(p, 13, 4, 2.4, 220)
        star(p, w - 8, 7, 3, QColor("#ff9d85"))
    elif name == "galaxy":
        moon(p, 8, 8, 6, "#b48cff")
        star(p, w - 8, 7, 4, QColor("#ff7ad0"))
    else:
        leaf(p, 4, 6, 12, -30, LEAVES[1])
        leaf(p, 4, 6, 9, 20, LEAVES[0])
        star(p, w - 8, 7, 3, QColor("#ffd84a"))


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
    elif theme in SCENES:
        g = QLinearGradient(0, r.top(), 0, r.bottom())
        for at, c in zip((0.0, 0.6, 1.0), SCENES[theme]):
            c = QColor(c)
            c.setAlpha(fill_alpha)
            g.setColorAt(at, c)
        p.setPen(QPen(QColor(border or PANEL[theme]["border"]), 2))
        p.setBrush(g)
        p.drawRoundedRect(r, radius, radius)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(r.adjusted(2, 2, -2, -2), radius, radius)
        p.setClipPath(clip)
        if floor:
            _ground(p, r, theme, t)
        _motes(p, r, theme, t, flies)
        p.restore()
        _corners(p, r, theme, 18, top_only=floor)
    else:
        p.setPen(QPen(QColor(border or "#3a8fd1"), 1.5))
        p.setBrush(QColor(22, 30, 40, fill_alpha))
        p.drawRoundedRect(r, radius, radius)
        _circuits(p, r, t)
    p.restore()


SCENES = {"mushroom": ("#3f2426", "#2b1719", "#3a2418"), "ocean": ("#125060", "#0c3340", "#08222c"), "galaxy": ("#1d1640", "#130f2c", "#2a1648")}


def _ground(p, r, theme, t):
    """What's along the bottom of a panel."""
    if _hook(theme, "ground"):
        return _hook(theme, "ground")(p, r, t)
    n = max(4, int(r.width() / 40))
    if theme == "mushroom":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(90, 55, 34, 150))
        p.drawEllipse(QRectF(r.left() - 20, r.bottom() - 12, r.width() + 40, 30))
        for k in range(n + 1):                             # far ones, faint
            p.save()
            p.setOpacity(0.22 * p.opacity())
            mushroom(p, r.left() + (k + 0.4) * r.width() / (n + 0.5), r.bottom() - 4, 26 + (k * 37) % 22, CAPS[k % len(CAPS)])
            p.restore()
        for x, size, k in ((22, 15, 0), (39, 9, 1), (-24, 13, 2), (-41, 8, 3), (-54, 6, 1)):
            mushroom(p, (r.left() if x > 0 else r.right()) + x, r.bottom() - 4, size, CAPS[k])
    elif theme == "ocean":
        for k in range(n + 1):
            weed(p, r.left() + (k + 0.4) * r.width() / (n + 0.5), r.bottom(), 24 + (k * 37) % 26, QColor(40, 140, 110, 75), t)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(214, 184, 130, 70))
        p.drawEllipse(QRectF(r.left() - 20, r.bottom() - 10, r.width() + 40, 26))
        shell(p, r.left() + 26, r.bottom() - 4, 13, "#ff9d85")
        shell(p, r.right() - 28, r.bottom() - 4, 11, "#f7a8c4")
        weed(p, r.left() + 44, r.bottom() - 2, 26, "#3fae7a", t)
        weed(p, r.right() - 46, r.bottom() - 2, 22, "#3fae7a", t)
    else:
        p.setPen(Qt.NoPen)
        for x, y, w, h, c in ((0.2, 0.75, 0.5, 0.35, (154, 107, 255, 26)), (0.75, 0.35, 0.5, 0.4, (255, 122, 208, 20)), (0.55, 0.95, 0.7, 0.3, (90, 180, 255, 20))):
            p.save()
            p.translate(r.left() + x * r.width(), r.top() + y * r.height())
            p.scale(w * r.width() / 2, h * r.height() / 2)
            g = QRadialGradient(0, 0, 1)
            g.setColorAt(0, QColor(*c[:3], c[3] * 2))
            g.setColorAt(1, QColor(*c[:3], 0))
            p.setBrush(g)
            p.drawEllipse(QPointF(0, 0), 1, 1)
            p.restore()
        rnd = random.Random(7)
        for _ in range(int(r.width() * r.height() / 5000) + 10):
            p.setBrush(QColor(255, 255, 255, rnd.randint(40, 150)))
            p.drawEllipse(QPointF(r.left() + rnd.random() * r.width(), r.top() + rnd.random() * r.height()), 0.9, 0.9)
        planet(p, r.left() + 26, r.bottom() - 20, 10, "#ff9be6")
        planet(p, r.right() - 24, r.bottom() - 16, 6, "#6fd0ff", "")


def backdrop(p, rect, t=0):
    """The scenery behind a window's contents, kept faint."""
    if _state["name"] in SCENES:
        p.setOpacity(0.55)
        _ground(p, QRectF(rect), _state["name"], t)
        p.setOpacity(1)


def _motes(p, r, theme, t, flies):
    """What drifts about: spores, bubbles, twinkling stars."""
    if _hook(theme, "motes"):
        return _hook(theme, "motes")(p, r, t, flies)
    if flies is None:
        rnd = random.Random(int(r.width() * 7 + r.height()))
        flies = [[rnd.random(), rnd.random(), rnd.uniform(0, 6.3), 1.0] for _ in range(8)]
    for i, (fx, fy, ph, sp) in enumerate(flies):
        x = r.left() + 10 + fx * (r.width() - 20)
        y = r.top() + 14 + fy * (r.height() - 28)
        g = 0.5 + 0.5 * math.sin(t * 0.12 * sp + ph)
        c = QColor(GLOWS[theme][i % 5])
        if theme == "ocean":
            y = r.top() + 14 + ((fy - t * 0.0022 * sp) % 1.0) * (r.height() - 28)       # always rising
            if i % 6 == 5:
                fish(p, x, y, 13, FISH[i // 6 % 3], 1 if i % 12 == 5 else -1)
            else:
                bubble(p, x, y, 2 + i % 3 * 1.3, int(70 + 70 * g))
        elif theme == "galaxy":
            c.setAlpha(int(90 + 165 * g))
            star(p, x, y, 1.6 + 2.2 * g, c)
        else:
            p.setPen(Qt.NoPen)
            c.setAlpha(int(40 * g) + 12)
            p.setBrush(c)
            p.drawEllipse(QPointF(x, y), 5, 5)
            c.setAlpha(int(120 + 110 * g))
            p.setBrush(c)
            p.drawEllipse(QPointF(x, y), 1.6, 1.6)


def _corners(p, r, theme, size, top_only=False):
    if _hook(theme, "corners"):
        return _hook(theme, "corners")(p, r, size, top_only)
    left, top, right, bottom = r.left(), r.top(), r.right(), r.bottom()
    if theme == "mushroom":
        if not top_only:
            for x, k, f in ((16, 0, 1.0), (30, 1, 0.6), (-10, 2, 0.6), (-21, 3, 0.4), (-29, 1, 0.3)):
                mushroom(p, (left if x > 0 else right) + x, bottom - 2, size * f, CAPS[k])
        for x, y, k in ((12, 12, 0), (24, 7, 1), (8, 25, 3), (-12, 11, 3), (-25, 7, 0), (-8, 24, 1)):      # spores in the top corners
            p.setPen(Qt.NoPen)
            c = QColor(GLOWS["mushroom"][k])
            c.setAlpha(60)
            p.setBrush(c)
            px = (left if x > 0 else right) + x
            p.drawEllipse(QPointF(px, top + y), 4.5, 4.5)
            c.setAlpha(220)
            p.setBrush(c)
            p.drawEllipse(QPointF(px, top + y), 1.8, 1.8)
    elif theme == "ocean":
        for x, y, rad in ((11, 12, 5), (22, 8, 3), (9, 25, 2.4), (-12, 11, 4.5), (-23, 8, 2.6), (-9, 24, 3)):
            bubble(p, (left if x > 0 else right) + x, top + y, rad, 190)
        if not top_only:
            weed(p, left + 10, bottom - 1, size * 1.5, "#3fae7a")
            weed(p, left + 18, bottom - 1, size, "#2f8f70")
            shell(p, left + 32, bottom - 3, size * 0.6, "#ff9d85")
            weed(p, right - 7, bottom - 1, size * 0.8, "#3fae7a")
            shell(p, right - 20, bottom - 2, size * 0.4, "#f7a8c4")
    else:
        moon(p, left + 15, top + 15, size * 0.45)
        for x, y, s, k in ((34, 9, 3, 1), (9, 34, 2.4, 2), (-12, 12, 4.5, 0), (-28, 8, 2.6, 2), (-9, 28, 2.4, 1)):
            star(p, (left if x > 0 else right) + x, top + y, s, QColor(GLOWS["galaxy"][k]))
        if not top_only:
            planet(p, right - 10, bottom - 9, size * 0.22, "#ff9be6", "")
            star(p, left + 12, bottom - 12, 4, QColor("#9fe8ff"))
            star(p, left + 26, bottom - 8, 2.4, QColor("#ffe08a"))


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
        look = self.parent().property("bolt_theme") or _state["name"]
        if look in SCENES:
            _corners(p, r, look, 22)
        elif look == "forest":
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
    "mushroom": dict(glow=(255, 150, 110), hole="#1a0a08", rings=["#3a1614", "#7a2f2a", "#c8493f", "#f0a070", "#ffe9c8"],
                     rim=["#8a3328", "#d6453d", "#ffb36b", "#fff0d8"], spark=GLOWS["mushroom"], segment=None),
    "ocean": dict(glow=(80, 220, 210), hole="#04141c", rings=["#073040", "#0f5f70", "#22a0a0", "#7af0e0", "#e0fffb"],
                  rim=["#0f5f70", "#22a0a0", "#6ff0e0", "#ffd9a8"], spark=GLOWS["ocean"], segment=None),
    "galaxy": dict(glow=(170, 100, 255), hole="#05030f", rings=["#1a0f3a", "#45257a", "#8a4ad8", "#ff9be6", "#ffffff"],
                   rim=["#45257a", "#9a6bff", "#ff9be6", "#9fe8ff"], spark=GLOWS["galaxy"], segment=None),
}


def portal_style(p_name=None):
    return PORTAL.get(p_name or _state["name"], PORTAL["tech"])


def bring_to_front(w):
    """Show a window in front of everything once, as a normal window: others can still cover it afterwards (being
    "always on top" got in the way of reading what was behind the menu). Windows may refuse a plain activateWindow when
    the request came from a voice command or a timer, so it's lifted to the top and straight back down."""
    if w.isMinimized():
        w.showNormal()
    else:
        w.show()
    w.raise_()
    w.activateWindow()
    if sys.platform == "win32":
        try:
            import ctypes
            hwnd, user32 = int(w.winId()), ctypes.windll.user32
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0013)     # HWND_TOPMOST; SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
            user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0013)     # HWND_NOTOPMOST: in front, but not stuck there
        except Exception:
            pass
