"""The quick wheel: right-click Bolt and the things you do most fan out around him (a circle, or an arc above him on the
taskbar). Point at one and click, or press its number. Esc, Backspace or a click outside closes it (or goes back from Tricks).
Clicking Bolt in the middle opens the full list (mute, plugins, quit)."""
import math

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget

import themes

ICONS = {
    "chat": "M4 5h16v11H9l-5 4z",
    "talk": "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3",
    "note": "M5 3h10l4 4v14H5zM14 3v5h5M8 13h8M8 17h6",
    "remind": "M6 16v-5a6 6 0 0 1 12 0v5l2 2H4zM10 21h4",
    "focus": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
    "menu": "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
    "here": "M12 21s7-6 7-11a7 7 0 0 0-14 0c0 5 7 11 7 11zM12 8a2 2 0 1 0 0 4",
    "tricks": "M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z",
    "trick": "M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6",
    "back": "M15 6l-6 6 6 6",
}
BUTTON = 60          # each choice's circle
GAP_LABEL = 46       # the name of the one you're pointing at sits this far above the top circle


def icon(renderer_cache, key, color):
    k = (key, color)
    if k not in renderer_cache:
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
               f'stroke-linecap="round" stroke-linejoin="round"><path d="{ICONS[key]}"/></svg>')
        renderer_cache[k] = QSvgRenderer(QByteArray(svg.encode()))
    return renderer_cache[k]


class QuickWheel(QWidget):
    """items: [(label, icon key, fn)]; fn None and a list in 'sub' opens that list as its own wheel (Tricks)."""

    def __init__(self, bot):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.bot = bot
        self.stack = []          # [(title, items)]: Tricks pushes onto it, back pops
        self.hover = -1
        self.spots = []          # (QPointF centre, item)
        self.centre = QPointF()
        self.arc = False
        self.svgs = {}
        self.grow = 1.0
        self.anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=140)
        self.anim.valueChanged.connect(self._grow)

    # ---------------------------------------------------------------- what's on it
    def main_items(self):
        b = self.bot
        focus = getattr(b, "focus", None)
        tricks = [("Show off", "trick", lambda: b.do_trick("showoff")), ("Surprise me", "trick", lambda: b.do_trick())]
        from tricks import TRICK_NAMES
        for key in ("dance", "backflip", "loop", "spin", "moonwalk", "juggle"):
            tricks.append((TRICK_NAMES[key], "trick", lambda k=key: b.do_trick(k)))
        return [
            ("Chat", "chat", b.toggle_chat),
            ("Talk", "talk", b.listen_now),
            ("Take a note", "note", lambda: b.chat_with("take a note: ")),
            ("Remind me", "remind", lambda: b.chat_with("remind me ")),
            ("Focus page" if focus else "Focus 25 min", "focus", (lambda: b.open_menu("Focus")) if focus else (lambda: b.start_focus(25))),
            ("Menu", "menu", b.open_menu),
            ("Come here", "here", b.come_here),
            ("Tricks", "tricks", ("Tricks", tricks)),
        ]

    # ---------------------------------------------------------------- showing it
    def open_for(self, who):
        """Around who (Bolt's window): a full circle, or an arc above him when he's on the taskbar."""
        self.stack = [("", self.main_items())]
        self.hover = -1
        scr = (who.screen() or QApplication.primaryScreen()).availableGeometry()
        c = who.geometry().center()
        self.arc = c.y() > scr.bottom() - 240
        r = self.radius()
        w = 2 * (r + BUTTON) + 220
        h = (r + BUTTON + GAP_LABEL + 40) + (110 if self.arc else r + BUTTON + 30)
        top_part = r + BUTTON // 2 + GAP_LABEL + 30
        x = max(scr.left(), min(c.x() - w // 2, scr.right() - w + 1))
        y = max(scr.top(), min(c.y() - top_part, scr.bottom() - h + 1))
        self.setGeometry(x, y, w, h)
        self.centre = QPointF(c.x() - x, c.y() - y)
        # near a side, slide the circle in so nothing is cut off (Bolt stays where he is)
        lo, hi = r + BUTTON / 2 + 8, w - r - BUTTON / 2 - 8
        self.wheel_c = QPointF(min(max(self.centre.x(), lo), hi), self.centre.y())
        self._layout()
        self.grow = 0.0
        self.show()
        self.activateWindow()
        self.setFocus()
        self.anim.start()

    def radius(self):
        return 168 if self.arc else 122

    def _layout(self):
        items = self.stack[-1][1]
        n, r, c = len(items), self.radius(), self.wheel_c
        if self.arc:      # over his head, from left to right
            angles = [math.pi + math.pi * i / max(1, n - 1) for i in range(n)]
        else:             # all the way round, starting at the top
            angles = [-math.pi / 2 + 2 * math.pi * i / n for i in range(n)]
        self.spots = [(QPointF(c.x() + r * math.cos(a), c.y() + r * math.sin(a)), it) for a, it in zip(angles, items)]

    def _grow(self, v):
        self.grow = float(v)
        self.update()

    # ---------------------------------------------------------------- choosing
    def at(self, pos):
        for i, (p, _) in enumerate(self.spots):
            if (QPointF(pos) - p).manhattanLength() < BUTTON * 0.75:
                return i
        return -1

    def on_bolt(self, pos):
        return (QPointF(pos) - self.centre).manhattanLength() < 60

    def pick(self, i):
        if not 0 <= i < len(self.spots):
            return
        label, _, fn = self.spots[i][1]
        if isinstance(fn, tuple):            # a wheel of its own
            self.stack.append(fn)
            self.hover = -1
            self._layout()
            self.grow = 0.0
            self.anim.start()
            return
        self.close()
        fn()

    def back(self):
        if len(self.stack) > 1:
            self.stack.pop()
            self.hover = -1
            self._layout()
            self.update()
        else:
            self.close()

    def full_list(self):
        self.close()
        self.bot.menu.exec(QCursor.pos())

    def mouseMoveEvent(self, e):
        h = self.at(e.position())
        if h != self.hover:
            self.hover = h
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.RightButton and self.hover < 0:
            return                            # the right-click that opened it
        i = self.at(e.position())
        if i >= 0:
            return self.pick(i)
        if self.on_bolt(e.position()):
            return self.back() if len(self.stack) > 1 else self.full_list()
        self.close()

    def keyPressEvent(self, e):
        k = e.key()
        if Qt.Key_1 <= k <= Qt.Key_9:
            return self.pick(k - Qt.Key_1)
        if k in (Qt.Key_Escape, Qt.Key_Backspace):
            return self.back()
        n = len(self.spots)
        if k in (Qt.Key_Right, Qt.Key_Down, Qt.Key_Tab):
            self.hover = (self.hover + 1) % n
        elif k in (Qt.Key_Left, Qt.Key_Up, Qt.Key_Backtab):
            self.hover = (self.hover - 1) % n if self.hover >= 0 else n - 1
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            return self.pick(self.hover) if self.hover >= 0 else self.full_list()
        self.update()

    # ---------------------------------------------------------------- drawing
    def paintEvent(self, _):
        pal = themes.panel()
        name = themes.name()
        bg = QColor(themes.recolor("#161e28", name))
        line = QColor(themes.recolor("#2b3a4a", name))
        accent, text, muted = QColor(pal["accent"]), QColor(pal["text"]), QColor(pal["muted"])
        hot = QColor("#ffd34d")
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = 0.6 + 0.4 * self.grow
        c, r = self.wheel_c, self.radius() * g

        # a soft ring to tie the choices together
        ring = QColor(accent)
        ring.setAlpha(int(70 * self.grow))
        p.setPen(QPen(ring, 2, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        if self.arc:
            p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), 0, 180 * 16)
        else:
            p.drawEllipse(c, r, r)

        f = QFont(self.font())
        f.setPixelSize(15)
        f.setBold(True)
        small = QFont(f)
        small.setPixelSize(11)
        for i, (pt, (label, key, _)) in enumerate(self.spots):
            pt = QPointF(c.x() + (pt.x() - c.x()) * g, c.y() + (pt.y() - c.y()) * g)
            on = i == self.hover
            rad = BUTTON / 2 * (1.12 if on else 1.0)
            if on:
                halo = QColor(hot)
                halo.setAlpha(70)
                p.setPen(Qt.NoPen)
                p.setBrush(halo)
                p.drawEllipse(pt, rad + 6, rad + 6)
            p.setPen(QPen(hot if on else line, 2))
            fill = QColor(hot if on else bg)
            fill.setAlpha(int(255 * self.grow) if not on else 255)
            p.setBrush(fill)
            p.drawEllipse(pt, rad, rad)
            ic = icon(self.svgs, key, "#1a1405" if on else pal["text"])
            s = 26 * (1.1 if on else 1.0)
            ic.render(p, QRectF(pt.x() - s / 2, pt.y() - s / 2, s, s))
            # its number, for the keyboard
            nb = QPointF(pt.x() + rad * 0.72, pt.y() - rad * 0.72)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#1a1405") if on else QColor(themes.recolor("#2b3a4a", name)))
            p.drawEllipse(nb, 10, 10)
            p.setFont(small)
            p.setPen(hot if on else text)
            p.drawText(QRectF(nb.x() - 10, nb.y() - 10, 20, 20), Qt.AlignCenter, str(i + 1))

        # the name of what you're pointing at, above the wheel
        title = self.stack[-1][0]
        if self.hover >= 0:
            say = self.spots[self.hover][1][0]
        elif len(self.stack) > 1:
            say = f"{title}: pick one, or click me to go back"
        else:
            say = "Pick one, or click me for the full list"
        p.setFont(f)
        fm = QFontMetrics(f)
        tw = fm.horizontalAdvance(say) + 32
        ty = c.y() - self.radius() - BUTTON / 2 - GAP_LABEL
        box = QRectF(c.x() - tw / 2, ty, tw, 34)
        box.moveLeft(max(4, min(box.left(), self.width() - tw - 4)))
        p.setPen(QPen(hot if self.hover >= 0 else line, 2))
        p.setBrush(bg)
        path = QPainterPath()
        path.addRoundedRect(box, 17, 17)
        p.drawPath(path)
        p.setPen(text if self.hover >= 0 else muted)
        p.drawText(box, Qt.AlignCenter, say)
        p.end()

