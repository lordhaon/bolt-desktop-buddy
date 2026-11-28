"""Friend's bot that visits to deliver files: drops out of a portal above the network icon,
flies over to your bot, hands over a parcel, and flies back up into the portal. Plus the parcel and the cards."""
import math
import os
import random
import subprocess
import threading

from PySide6.QtCore import QObject, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

import themes

BOX, BOX_DARK, TAPE = QColor("#c8955a"), QColor("#8a6236"), QColor("#f1e3b8")


def draw_parcel(p, s, x, y):
    """A little cardboard parcel with a paper sticking out, top-left at grid (x, y), 6x5 cells."""
    def px(a, b, w=1, h=1, c=BOX):
        p.fillRect(int((x + a) * s), int((y + b) * s), max(1, int(w * s)), max(1, int(h * s)), c)
    px(1, -1, 3, 2, QColor("#ffffff"))           # document peeking out
    px(1, -1, 3, 1, QColor("#dfe6ee"))
    px(0, 0, 6, 5, BOX_DARK)                    # outline
    px(1, 1, 4, 3, BOX)
    px(0, 1, 6, 1, TAPE)                        # tape
    px(2, 0, 2, 5, TAPE)


def tray_spot():
    """(x, y): middle of the network icon on the primary taskbar, y = top of the taskbar."""
    screen = QApplication.primaryScreen()
    full, avail = screen.geometry(), screen.availableGeometry()
    top = avail.bottom() + 1
    x = None
    try:
        import win32gui
        tray = win32gui.FindWindow("Shell_TrayWnd", None)
        nw = win32gui.FindWindowEx(tray, 0, "TrayNotifyWnd", None)
        if nw:
            l, t, r, b = win32gui.GetWindowRect(nw)
            dpr = screen.devicePixelRatio()
            x = (l + (r - l) * 0.58) / dpr
    except Exception:
        pass
    if _NET.get("x") is not None:
        x = _NET["x"]
    if x is None:
        x = full.right() - 150
    return int(x), int(top)


_NET = {}


def find_network_icon():
    """Ask UI Automation where the network icon is (slow, so run once in the background)."""
    def work():
        ps = ("Add-Type -AssemblyName UIAutomationClient;"
              "$r=[Windows.Automation.AutomationElement]::RootElement;"
              "$c=New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::ClassNameProperty,'Shell_TrayWnd');"
              "$tb=$r.FindFirst([Windows.Automation.TreeScope]::Children,$c);"
              "foreach($e in $tb.FindAll([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.Condition]::TrueCondition)){"
              "if($e.Current.Name -match '^(Network|Internet|Wi-Fi|Ethernet)'){$b=$e.Current.BoundingRectangle;"
              "Write-Output ('{0},{1}' -f ($b.X+$b.Width/2),$b.Y);break}}")
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                                 timeout=20, creationflags=0x08000000).stdout.strip()
            if out:
                x, _ = out.splitlines()[0].split(",")
                dpr = QApplication.primaryScreen().devicePixelRatio()
                _NET["x"] = float(x) / dpr
        except Exception:
            pass
    threading.Thread(target=work, daemon=True).start()


def portal_y(top, bot_height, s):
    """Global y of the sky portal: a little above where a bot standing on the taskbar would reach."""
    return int(top - bot_height - 16 * s)


class SkyPortal(QWidget):
    """A flat swirling ring hanging in the air: bots drop out of it and fly up into it."""

    def __init__(self, scale):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.s = scale
        self.setFixedSize(34 * scale, 22 * scale)
        self.amount, self.target, self.t = 0.0, 0.0, 0
        self.sparks = []
        self.style = None            # None = follow the current theme; "tech" / "forest" to pin it
        self.timer = QTimer(self, interval=33, timeout=self._tick)

    def open_at(self, cx, cy):
        """Centre the ring on global (cx, cy)."""
        self.move(int(cx - self.width() / 2), int(cy - self.height() / 2))
        self.target = 1.0
        self.show()
        self.raise_()
        self.timer.start()

    def close_portal(self):
        self.target = 0.0

    def _tick(self):
        self.t += 1
        self.amount += (self.target - self.amount) * 0.16
        if self.target == 0 and self.amount < 0.03:
            self.amount = 0.0
            self.timer.stop()
            self.hide()
            return
        if random.random() < 0.7 * self.amount:
            self.sparks.append([random.uniform(0, math.tau), 1.0, random.randint(10, 22), random.randrange(5)])
        for sp in self.sparks:
            sp[0] += 0.22
            sp[1] *= 0.92
            sp[2] -= 1
        self.sparks = [sp for sp in self.sparks if sp[2] > 0]
        self.update()

    def paintEvent(self, e):
        if self.amount <= 0.01:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        rx, ry = (w / 2 - 3) * self.amount, (h / 2 - 3) * min(1.0, self.amount * 1.3) * 0.55
        name = self.style or themes.name()
        st = themes.portal_style(name)
        p.setPen(Qt.NoPen)
        for k, alpha in ((1.35, 35), (1.15, 70)):                       # glow
            p.setBrush(QColor(*st["glow"], alpha))
            p.drawEllipse(QRect(int(cx - rx * k), int(cy - ry * k * 1.4), int(2 * rx * k), int(2 * ry * k * 1.4)))
        p.setBrush(QColor(st["hole"]))                                   # the hole
        p.drawEllipse(QRect(int(cx - rx), int(cy - ry), int(2 * rx), int(2 * ry)))
        for i, c in enumerate(st["rim"]):                                # swirling rim
            pen = QPen(QColor(c))
            pen.setWidthF(max(1.0, self.s * (1.2 - i * 0.2)))
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            f = 1 - i * 0.08
            a0 = int((self.t * (9 + i * 4)) % 360) * 16
            p.drawArc(QRect(int(cx - rx * f), int(cy - ry * f), int(2 * rx * f), int(2 * ry * f)), a0, 250 * 16)
        if name == "forest":                                             # a fairy ring: leaves turning around the rim
            for k in range(10):
                a = self.t * 0.05 + k * math.tau / 10
                lx, ly = cx + math.cos(a) * rx * 1.05, cy + math.sin(a) * ry * 1.05
                themes.leaf(p, lx, ly, 3.2 * self.s * self.amount, math.degrees(a) + 90, themes.LEAVES[k % 4])
            for a, r, life, k in self.sparks:
                themes.star(p, cx + math.cos(a) * rx * r, cy + math.sin(a) * ry * r, self.s * 0.9,
                            QColor(st["spark"][k % len(st["spark"])]))
        else:
            p.setPen(Qt.NoPen)                                           # tech: segment lights chasing round the gate
            for k in range(12):
                a = k * math.tau / 12
                on = (k + self.t // 3) % 4 == 0
                c = QColor(st["segment"])
                c.setAlpha(255 if on else 70)
                p.setBrush(c)
                p.drawEllipse(QRect(int(cx + math.cos(a) * rx * 1.08 - self.s * 0.5),
                                    int(cy + math.sin(a) * ry * 1.08 - self.s * 0.5), self.s, self.s))
            for a, r, life, k in self.sparks:
                x = cx + math.cos(a) * rx * r
                y = cy + math.sin(a) * ry * r
                p.fillRect(int(x), int(y), self.s, self.s, QColor(255, 255, 255, min(255, life * 16)))


class Visitor(QWidget):
    """A friend's bot. Script it with climb_up(), fly_to(), give(), leave()."""

    def __init__(self, draw_robot, look, scale, size, pad_bot, name):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.draw_robot, self.look, self.s, self.name = draw_robot, look, scale, name
        self.pad_bot = pad_bot
        self.setFixedSize(size)
        self.fx = self.fy = 0.0
        self.t = 0
        self.mode = "idle"
        self.facing = -1
        self.parcel = True
        self.clip_y = None           # global y below which he's hidden (behind the taskbar)
        self.clip_top = None         # global y above which he's hidden (still inside the sky portal)
        self.portal = None
        self.target = None
        self.cb = None
        self.say_text, self.say_until = "", 0
        self.timer = QTimer(self, interval=33, timeout=self._tick)

    def portal_kind(self):
        """The friend's own portal style: the theme they sent with the delivery, else a guess from their buddy."""
        if getattr(self, "portal_theme", None) in ("tech", "forest"):
            return self.portal_theme
        animal = (self.look or {}).get("animal", "robot")
        return "tech" if animal in ("robot", "", None) else "forest"

    # ---------- script
    def climb_up(self, cx, top, cb=None):
        """Start hidden below the taskbar top at x=cx, climb up and stand on the taskbar."""
        self.clip_y = top
        self.fx = cx - self.width() / 2
        self.ground = top - self.height() + self.pad_bot * self.s
        self.fy = self.ground + self.height() * 0.75
        self.mode, self.cb, self.t0 = "climb", cb, self.t
        self.show()
        self.raise_()
        self.timer.start()

    def arrive_by_portal(self, cx, top, cb=None):
        """A portal opens above x=cx; he drops out of it, then flies down to stand on the taskbar."""
        self.py = portal_y(top, self.height(), self.s)
        self.ground = top - self.height() + self.pad_bot * self.s
        self.portal = SkyPortal(self.s)
        self.portal.style = self.portal_kind()
        self.portal.open_at(cx, self.py)
        self.fx = cx - self.width() / 2
        self.fy = self.py - self.height()                 # fully inside the portal (hidden)
        self.clip_top = self.py
        self.mode, self.cb = "wait", cb
        self.move(int(self.fx), int(self.fy))
        self.show()
        self.raise_()
        self.timer.start()
        QTimer.singleShot(500, lambda: setattr(self, "mode", "emerge") if self.mode == "wait" else None)

    def leave_by_portal(self, cx, top, cb=None):
        """Fly up under the portal above x=cx and disappear into it."""
        self.py = portal_y(top, self.height(), self.s)
        if self.portal is None:
            self.portal = SkyPortal(self.s)
            self.portal.style = self.portal_kind()
        self.portal.open_at(cx, self.py)
        self.target, self.mode = (cx - self.width() / 2, self.py - 4 * self.s), "fly"
        self.cb = lambda: self._rise(cb)

    def _rise(self, cb):
        self.clip_top = self.py
        self.mode, self.cb = "rise", cb

    def fly_to(self, x, y, cb=None):
        self.target, self.cb, self.mode = (x, y), cb, "fly"

    def give(self, cb=None):
        self.mode, self.cb, self.t0 = "give", cb, self.t

    def leave(self, cx, top, cb=None):
        self.home = (cx - self.width() / 2, top - self.height() + self.pad_bot * self.s)
        self.target, self.mode = self.home, "fly"
        self.cb = lambda: self._sink(top, cb)

    def _sink(self, top, cb):
        self.clip_y = top
        self.mode, self.cb, self.t0 = "sink", cb, self.t

    def wave(self, secs=2.5):
        self.mode, self.t0, self.wave_ticks = "wave", self.t, int(secs * 30)

    # ---------- motion
    def _done(self):
        cb, self.cb = self.cb, None
        self.mode = "idle"
        if cb:
            cb()

    def _tick(self):
        self.t += 1
        if self.mode == "climb":
            k = (self.t - self.t0) / 45
            self.fy = self.ground + self.height() * 0.75 * (1 - min(1.0, k))
            if k >= 1:
                self.fy = self.ground
                self.clip_y = None
                self._done()
        elif self.mode == "sink":
            k = (self.t - self.t0) / 35
            self.fy = self.ground_from_clip() + self.height() * 0.8 * min(1.0, k)
            if k >= 1:
                self.timer.stop()
                self.hide()
                self._done()
                self.deleteLater()
                return
        elif self.mode == "emerge":
            self.fy += 2.0 * self.s / 3
            if self.fy >= self.py - 2 * self.s:                # all the way out
                self.clip_top = None
                self.portal.close_portal()
                self.target, self.mode = (self.fx, self.ground), "fly"
        elif self.mode == "rise":
            self.fy -= 2.0 * self.s / 3
            if self.fy + self.height() <= self.py:            # all the way in
                self.portal.close_portal()
                self.timer.stop()
                self.hide()
                self._done()
                QTimer.singleShot(1500, self.portal.deleteLater)
                self.deleteLater()
                return
        elif self.mode == "fly":
            tx, ty = self.target
            dx, dy = tx - self.fx, ty - self.fy
            d = math.hypot(dx, dy)
            sp = min(9.0, max(2.0, d * 0.15))
            if abs(dx) > 2:
                self.facing = 1 if dx > 0 else -1
            if d <= sp:
                self.fx, self.fy = tx, ty
                self._done()
            else:
                self.fx += dx / d * sp
                self.fy += dy / d * sp
        elif self.mode == "give":
            if self.t - self.t0 >= 18:
                self.parcel = False
                self._done()
        elif self.mode == "wave":
            if self.t - self.t0 >= self.wave_ticks:
                self._done()
        self.move(int(self.fx), int(self.fy))
        self.update()

    def ground_from_clip(self):
        return self.clip_y - self.height() + self.pad_bot * self.s

    # ---------- drawing
    def paintEvent(self, e):
        p = QPainter(self)
        s = self.s
        if self.clip_y is not None:                     # hidden behind the taskbar below this line
            p.setClipRect(QRect(0, 0, self.width(), max(0, int(self.clip_y - self.y()))))
        if self.clip_top is not None:                   # still partly inside the portal above this line
            cut = max(0, int(self.clip_top - int(self.fy)))
            p.setClipRect(QRect(0, cut, self.width(), max(0, self.height() - cut)))
        p.save()
        if self.facing < 0:
            p.translate(self.width(), 0)
            p.scale(-1, 1)
        p.translate(4 * s, 7 * s)
        pose = {"t": self.t, "legs": 1, "arms": "down", "by": 0}
        if self.mode in ("climb", "sink"):
            pose.update(arms="up", legs=(self.t // 6) % 4, by=1 if (self.t // 6) % 2 else 0)
        elif self.mode in ("emerge", "rise", "wait"):
            pose.update(flame=1 if self.mode == "emerge" else 2, arms="hold" if self.parcel else "up")
        elif self.mode == "fly":
            pose.update(flame=2, arms="hold" if self.parcel else "up", eyes="happy")
        elif self.mode == "give":
            pose.update(arms="wave2", eyes="happy")
        elif self.mode == "wave":
            pose.update(arms="wave" if (self.t // 6) % 2 else "wave2", eyes="happy")
        else:
            pose.update(arms="hold" if self.parcel else "down", by=1 if (self.t // 25) % 2 else 0)
        self.draw_robot(p, s, pose, self.look)
        if self.parcel:
            reach = min(1.0, (self.t - getattr(self, "t0", 0)) / 18) if self.mode == "give" else 0
            draw_parcel(p, s, 11 + reach * 6, 12 + pose["by"] - reach * 1)
        p.restore()


# ---------------------------------------------------------------------- cards
CARD_STYLE = """
QWidget#card { background:#1e222b; border:2px solid #ffd84a; border-radius:10px; }
QLabel { color:#e6e6e6; }
QLabel#title { color:#ffd84a; font-weight:bold; font-size:13px; }
QLabel#warn { color:#ff9e7a; }
QPushButton { background:#3a4150; color:#fff; border:none; border-radius:4px; padding:5px 12px; }
QPushButton:hover { background:#4a5366; }
QPushButton#yes { background:#2f7d4f; }
QPushButton#no { background:#7d2f2f; }
QProgressBar { background:#2a2f3a; border:none; border-radius:4px; height:10px; text-align:center; color:#fff; }
QProgressBar::chunk { background:#6ec6ff; border-radius:4px; }
"""


def human(n):
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024


class Letter(QWidget):
    """A little letter that flies up into a sky portal (sending a DM) or drops out of one (receiving)."""

    def __init__(self, scale, style=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.s = scale
        self.style = style or themes.name()
        self.setFixedSize(16 * scale, 14 * scale)
        self.portal = SkyPortal(scale)
        self.portal.style = self.style
        self.t, self.k, self.n = 0, 0, 40
        self.a = self.b = self.c = (0, 0)
        self.size = 1.0
        self.mode = ""
        self.cb = None
        self.timer = QTimer(self, interval=33, timeout=self._tick)

    def send_up(self, start, portal_xy, cb=None):
        """From start (global x, y) up into a portal opened at portal_xy."""
        self.portal.open_at(*portal_xy)
        self.a, self.c = start, (portal_xy[0], portal_xy[1] - 2 * self.s)
        self.b = ((start[0] + portal_xy[0]) / 2, min(start[1], portal_xy[1]) - 50 * self.s / 4)
        self._go("up", 46, cb)

    def drop_down(self, portal_xy, end, cb=None):
        """Out of a portal at portal_xy, fluttering down to end (global x, y)."""
        self.portal.open_at(*portal_xy)
        self.a, self.c = (portal_xy[0], portal_xy[1]), end
        self.b = ((portal_xy[0] + end[0]) / 2 + 30, (portal_xy[1] + end[1]) / 2 - 20)
        self._go("down", 44, cb)

    def _go(self, mode, n, cb):
        self.mode, self.n, self.k, self.cb = mode, n, -8, cb      # a short wait while the portal opens
        self._place(*(self.a if mode == "up" else (-9999, -9999)))
        self.show()
        self.raise_()
        self.timer.start()

    def _place(self, x, y):
        self.move(int(x - self.width() / 2), int(y - self.height() / 2))

    def _tick(self):
        self.t += 1
        self.k += 1
        if self.k < 0:
            return self.update()
        f = min(1.0, self.k / self.n)
        e = f * f * (3 - 2 * f)
        x = (1 - e) ** 2 * self.a[0] + 2 * (1 - e) * e * self.b[0] + e * e * self.c[0]
        y = (1 - e) ** 2 * self.a[1] + 2 * (1 - e) * e * self.b[1] + e * e * self.c[1]
        if self.mode == "down":
            x += math.sin(self.t * 0.25) * 6 * (1 - f)             # flutter side to side as it falls
        self.size = 1 - max(0.0, (f - 0.8) / 0.2) * 0.9 if self.mode == "up" else min(1.0, 0.2 + f * 4)
        self._place(x, y)
        self.update()
        if f >= 1:
            self.timer.stop()
            self.portal.close_portal()
            QTimer.singleShot(1500, self.portal.deleteLater)
            self.hide()
            QTimer.singleShot(1600, self.deleteLater)
            if self.cb:
                self.cb()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s, w, h = self.s, self.width(), self.height()
        p.translate(w / 2, h / 2)
        p.rotate(math.sin(self.t * 0.2) * 10)
        p.scale(self.size, self.size)
        forest = self.style == "forest"
        ew, eh = 11 * s, 7.5 * s
        body = QRect(int(-ew / 2), int(-eh / 2), int(ew), int(eh))
        p.setPen(QPen(QColor("#8a6236" if forest else "#3a4a5e"), max(1.0, s * 0.35)))
        p.setBrush(QColor("#f6ecd0" if forest else "#ffffff"))
        p.drawRect(body)
        p.drawLine(int(-ew / 2), int(-eh / 2), 0, int(eh * 0.12))               # the flap
        p.drawLine(int(ew / 2), int(-eh / 2), 0, int(eh * 0.12))
        p.setPen(Qt.NoPen)
        if forest:                                                              # heart seal and a leaf
            p.setBrush(QColor("#ff7ad9"))
            p.drawEllipse(QRect(int(-1.4 * s), int(-0.2 * s), int(1.6 * s), int(1.6 * s)))
            p.drawEllipse(QRect(int(-0.2 * s), int(-0.2 * s), int(1.6 * s), int(1.6 * s)))
            themes.leaf(p, ew / 2 - s, -eh / 2, 3.5 * s, -40, themes.LEAVES[1])
            for k in range(3):
                a = self.t * 0.3 + k * 2.1
                themes.star(p, math.cos(a) * ew * 0.7, math.sin(a) * eh * 0.8, s * 0.8,
                            QColor(themes.GLOW[k % len(themes.GLOW)]))
        else:                                                                   # blue seal and speed lines
            p.setBrush(QColor("#3a8fd1"))
            p.drawEllipse(QRect(int(-1 * s), int(-0.1 * s), int(2 * s), int(2 * s)))
            p.setPen(QPen(QColor(110, 198, 255, 160), max(1.0, s * 0.3)))
            for k in range(3):
                y = -eh / 3 + k * eh / 3
                off = (self.t * 2 + k * 5) % (3 * s)
                p.drawLine(int(-ew / 2 - 1.2 * s - off), int(y), int(-ew / 2 - 3.5 * s - off), int(y))


class DeliveryCard(QWidget):
    """Floats above the two bots: asks to accept, shows progress, then Open / Show in folder."""
    answered = Signal(bool)
    closed = Signal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(CARD_STYLE)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = QWidget(objectName="card")
        outer.addWidget(self.card)
        self.lay = QVBoxLayout(self.card)
        self.title = QLabel(objectName="title")
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.warn = QLabel(objectName="warn")
        self.warn.setWordWrap(True)
        self.bar = QProgressBar(maximum=1000, textVisible=False)
        self.buttons = QHBoxLayout()
        for w in (self.title, self.body, self.warn, self.bar):
            self.lay.addWidget(w)
        self.lay.addLayout(self.buttons)
        self.setFixedWidth(320)
        self.paths = []
        themes.track(self, decor=False)

    def _set_buttons(self, specs):
        while self.buttons.count():
            it = self.buttons.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        self.buttons.addStretch(1)
        for label, name, fn in specs:
            b = QPushButton(label, objectName=name)
            b.clicked.connect(fn)
            self.buttons.addWidget(b)

    def ask(self, friend, files, total, risky):
        self.title.setText(f"📦 {friend}'s bot has a delivery!")
        names = ", ".join(f["name"] for f in files[:4]) + (f" +{len(files) - 4} more" if len(files) > 4 else "")
        self.body.setText(f"{names}\n{human(total)}")
        self.warn.setText("⚠ Contains a program or script: only accept if you expected it." if risky else "")
        self.warn.setVisible(bool(risky))
        self.bar.hide()
        self._set_buttons([("Decline", "no", lambda: self.answered.emit(False)),
                           ("Accept", "yes", lambda: self.answered.emit(True))])
        self.adjustSize()

    def receiving(self, friend, files, total):
        self.title.setText(f"📦 Receiving from {friend}…")
        self.body.setText(", ".join(f["name"] for f in files[:4]) + f"\n{human(total)}")
        self.warn.hide()
        self.bar.show()
        self.bar.setValue(0)
        self._set_buttons([])
        self.adjustSize()

    def set_progress(self, frac):
        self.bar.setValue(int(frac * 1000))

    def done(self, friend, paths):
        self.paths = paths
        self.title.setText(f"✅ From {friend}")
        self.body.setText("\n".join(os.path.basename(x) for x in paths[:5]) +
                          (f"\n+{len(paths) - 5} more" if len(paths) > 5 else "") +
                          f"\nSaved in {os.path.dirname(paths[0])}")
        self.bar.hide()
        specs = [("Show in folder", "", self.show_folder)]
        if len(paths) == 1:
            specs.append(("Open", "", lambda: os.startfile(paths[0])))
        specs.append(("Close", "yes", self.closed.emit))
        self._set_buttons(specs)
        self.adjustSize()

    def failed(self, msg):
        self.title.setText("❌ Delivery failed")
        self.body.setText(msg)
        self.bar.hide()
        self.warn.hide()
        self._set_buttons([("Close", "", self.closed.emit)])
        self.adjustSize()

    def show_folder(self):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(self.paths[0])])

    def place_above(self, x_center, y_top):
        themes.skin(self)
        self.adjustSize()
        scr = QApplication.primaryScreen().availableGeometry()
        x = max(scr.left() + 8, min(int(x_center - self.width() / 2), scr.right() - self.width() - 8))
        self.move(x, int(y_top - self.height() - 8))
        self.show()
        self.raise_()


class LinkRelay(QObject):
    """Carries results from worker threads back to the UI thread."""
    pair_code = Signal(str, str)              # code, other bot's name
    pair_result = Signal(bool, str)
    dm_result = Signal(str, bool, str)        # friend id, delivered?, error message
