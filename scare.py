"""Sometimes the mouse pointer sneaking up on your buddy gives him a fright. He reacts with one of these:

  laser  - "INTRUDER!": he charges his eye and zaps the pointer, leaving smoking burn marks on the screen
  jump   - leaps straight up in fright
  faint  - goes stiff, keels over, and his little ghost floats out for a moment

Animals use a sparkly magic beam and leave a glittery pink scorch instead.
"""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from filescan import BEAM_LASER, BEAM_MAGIC, SPARKLE, star

KINDS = (("laser", 0.55), ("jump", 0.25), ("faint", 0.2))
BURN_SECS = 14.0          # how long a burn mark stays on screen (the last 3 s it fades away)

LASER_LINES = ["INTRUDER!", "Back, foul pointer!", "Pew pew!", "Not today, cursor.", "Get away from my taskbar!"]
LASER_PET = ["Shoo! ✨", "Begone, pointy thing!", "Magic missile!", "Hiss! ✨"]
AFTER_LINES = ["Got 'em.", "...and stay out.", "Threat neutralized.", "Sorry about your screen.",
               "That's what you get for sneaking."]
JUMP_LINES = ["AAH!", "Don't sneak up on me like that!", "Yikes!", "My circuits!"]
FAINT_LINES = ["*faints*", "Too... spooky...", "x_x"]
WAKE_LINES = ["I'm fine. Totally fine.", "Did I miss anything?", "That never happened."]

_FLAGS = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput |
          Qt.WindowDoesNotAcceptFocus)


class _Fx(QWidget):
    """A see-through, click-through, always-on-top effect window."""
    alive = []

    def __init__(self):
        super().__init__(None, _FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.t = 0
        _Fx.alive.append(self)
        self.timer = QTimer(self, interval=33, timeout=self._step)
        self.timer.start()

    def _step(self):
        self.t += 1
        if self.step() is False:
            self.timer.stop()
            self.hide()
            if self in _Fx.alive:
                _Fx.alive.remove(self)
            self.deleteLater()
        else:
            self.update()

    def step(self):
        return True


class LaserShot(_Fx):
    """The beam itself: shoots from his eye to the target in a few frames, then fades."""
    TICKS = 9

    def __init__(self, eye, target, scale, magic=False):
        super().__init__()
        m = 12 * scale
        r = QRectF(eye, target).normalized().adjusted(-m, -m, m, m)
        self.setGeometry(r.toAlignedRect())
        self.a = QPointF(eye) - QPointF(self.x(), self.y())
        self.b = QPointF(target) - QPointF(self.x(), self.y())
        self.s, self.magic = scale, magic
        self.show()

    def step(self):
        return self.t < self.TICKS

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        reach = min(1.0, (self.t + 1) / 2)                         # the beam shoots out over 2 frames
        fade = 1.0 if self.t < 5 else max(0.0, 1 - (self.t - 5) / (self.TICKS - 5))
        b = self.a + (self.b - self.a) * reach
        core, halo = BEAM_MAGIC if self.magic else BEAM_LASER
        wob = 1 + 0.25 * math.sin(self.t * 2.3)
        for width, alpha, col in ((5.0, 60, halo), (2.6, 140, halo), (1.0, 255, core)):
            pen = QPen(QColor(*col, int(alpha * fade)))
            pen.setWidthF(width * self.s * wob if width > 1 else max(1.5, width * self.s))
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(self.a, b)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, int(230 * fade)))           # white-hot middle of the beam
        p.drawEllipse(self.a, 1.4 * self.s, 1.4 * self.s)
        if reach >= 1:                                               # flash where it hits
            g = QRadialGradient(self.b, 7 * self.s)
            g.setColorAt(0, QColor(255, 255, 230, int(255 * fade)))
            g.setColorAt(0.4, QColor(*core, int(200 * fade)))
            g.setColorAt(1, QColor(*halo, 0))
            p.setBrush(g)
            p.drawEllipse(self.b, 7 * self.s, 7 * self.s)
        if self.magic:
            for k in range(5):
                f = (k + 0.5) / 5 * reach
                q = self.a + (self.b - self.a) * f
                star(p, q.x(), q.y() + math.sin(self.t + k) * self.s, 0.9 * self.s * fade,
                     QColor(SPARKLE[k % len(SPARKLE)]))


class BurnMark(_Fx):
    """A scorch mark left on the screen: glowing embers that cool down, smoke curling up, then it fades away."""

    def __init__(self, center, scale, magic=False, secs=BURN_SECS):
        super().__init__()
        self.s, self.magic = scale, magic
        self.r = random.uniform(5.5, 7.5) * scale                   # size of the blackened spot
        w, h = int(self.r * 5), int(self.r * 9)
        self.setGeometry(int(center.x() - w / 2), int(center.y() - h + self.r * 2.5), w, h)
        self.c = QPointF(w / 2, h - self.r * 2.5)
        self.life = int(secs * 30)
        rnd = random.Random()
        self.blob = [rnd.uniform(0.75, 1.25) for _ in range(14)]   # ragged edge
        self.cracks = [(rnd.uniform(0, 2 * math.pi), rnd.uniform(1.0, 1.7)) for _ in range(rnd.randint(4, 7))]
        self.embers = [(rnd.uniform(0, 2 * math.pi), rnd.uniform(0, 0.55), rnd.uniform(0, 6)) for _ in range(9)]
        self.smoke = []
        self.show()

    def step(self):
        if self.t >= self.life:
            return False
        heat = self._heat()
        if random.random() < 0.25 + 0.5 * heat and self.t < self.life - 45:
            self.smoke.append([self.c.x() + random.uniform(-0.4, 0.4) * self.r, self.c.y() - self.r * 0.2,
                               random.uniform(-0.25, 0.25), random.uniform(0.6, 1.2), 0, random.uniform(0.6, 1.1)])
        for q in self.smoke:
            q[0] += q[2] + math.sin((q[4] + q[1]) * 0.08) * 0.3       # drift and curl
            q[1] -= q[3]
            q[4] += 1
        self.smoke = [q for q in self.smoke if q[4] < 70 and q[1] > 0]
        return True

    def _heat(self):
        return max(0.0, 1 - self.t / 120)                            # glows for ~4 s

    def _fade(self):
        left = self.life - self.t
        return 1.0 if left > 90 else max(0.0, left / 90)

    def _shape(self, k):
        path = QPainterPath()
        n = len(self.blob)
        for i in range(n + 1):
            a = i / n * 2 * math.pi
            rr = self.r * k * self.blob[i % n]
            pt = QPointF(self.c.x() + math.cos(a) * rr, self.c.y() + math.sin(a) * rr * 0.8)
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        return path

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fade, heat = self._fade(), self._heat()
        p.setPen(Qt.NoPen)
        if self.magic:
            outer, inner, hot = QColor(120, 40, 110), QColor(60, 20, 70), (255, 122, 217)
        else:
            outer, inner, hot = QColor(40, 28, 20), QColor(12, 10, 8), (255, 120, 30)
        outer.setAlphaF(0.45 * fade)
        p.setBrush(outer)
        p.drawPath(self._shape(1.35))                               # soot halo
        inner.setAlphaF(0.85 * fade)
        p.setBrush(inner)
        p.drawPath(self._shape(0.85))                               # charred middle
        pen = QPen(QColor(0, 0, 0, int(160 * fade)))
        pen.setWidthF(max(1.0, 0.35 * self.s))
        p.setPen(pen)
        for a, length in self.cracks:                               # cracks in the "glass"
            q = QPointF(self.c.x() + math.cos(a) * self.r * length, self.c.y() + math.sin(a) * self.r * length * 0.8)
            mid = QPointF(self.c.x() + math.cos(a + 0.25) * self.r * length * 0.6,
                          self.c.y() + math.sin(a + 0.25) * self.r * length * 0.5)
            p.drawLine(self.c, mid)
            p.drawLine(mid, q)
        p.setPen(Qt.NoPen)
        g = QRadialGradient(self.c, self.r * 0.9)                    # cooling glow in the middle
        g.setColorAt(0, QColor(255, 230, 150, int(255 * heat * fade)))
        g.setColorAt(0.35, QColor(*hot, int(220 * heat * fade)))
        g.setColorAt(1, QColor(*hot, 0))
        p.setBrush(g)
        p.drawEllipse(self.c, self.r * 0.9, self.r * 0.75)
        for a, d, ph in self.embers:                                 # flickering embers, even after it cools
            glow = (0.35 + 0.65 * heat) * (0.5 + 0.5 * math.sin(self.t * 0.3 + ph)) * fade
            if glow < 0.08:
                continue
            col = QColor(*hot, int(255 * glow))
            x = self.c.x() + math.cos(a) * self.r * d
            y = self.c.y() + math.sin(a) * self.r * d * 0.8
            p.fillRect(QRectF(x, y, max(1.0, 0.5 * self.s), max(1.0, 0.5 * self.s)), col)
        if self.magic and fade > 0.2:
            for k in range(3):
                a = self.t * 0.05 + k * 2.1
                star(p, self.c.x() + math.cos(a) * self.r * 1.2, self.c.y() + math.sin(a) * self.r * 0.9,
                     0.8 * self.s * fade * abs(math.sin(self.t * 0.2 + k)), QColor(SPARKLE[k % len(SPARKLE)]))
        for x, y, _vx, _vy, age, size in self.smoke:                 # smoke puffs
            k = age / 70
            col = QColor(200, 180, 210) if self.magic else QColor(120, 120, 120)
            col.setAlphaF(max(0.0, 0.35 * (1 - k) * fade))
            p.setBrush(col)
            rad = (0.6 + 2.2 * k) * self.s * size
            p.drawEllipse(QPointF(x, y), rad, rad)


class ScareMixin:
    def init_scare(self):
        self.scare = None
        self.scare_cooldown = time.time() + 30          # no scares right after starting

    def maybe_scare(self):
        """Called when the pointer comes close. True if he got spooked (instead of waving)."""
        chance = float(self.cfg.get("scare_chance", 0.25) or 0)
        if chance <= 0 or time.time() < self.scare_cooldown or random.random() >= chance:
            return False
        self.start_scare()
        return True

    def start_scare(self, kind=None):
        if self.task_active or self.dragging or self.state in ("drag", "fall", "crash", "scare"):
            return
        if kind is None:
            r, acc = random.random(), 0.0
            for kind, w in KINDS:
                acc += w
                if r < acc:
                    break
        self.scare_cooldown = time.time() + float(self.cfg.get("scare_cooldown", 45))
        self.scare = {"kind": kind, "t": 0, "shots": 0, "next": 0, "hop": 0.0}
        self.set_state("scare", 10 ** 6)
        self._face_cursor()
        if kind == "laser":
            self.say(random.choice(LASER_PET if self.is_pet() else LASER_LINES), 2.5)
        elif kind == "jump":
            self.say(random.choice(JUMP_LINES), 2.5)

    def _face_cursor(self):
        self.facing = 1 if QCursor.pos().x() > self.x() + self.width() / 2 else -1

    def _end_scare(self, line=None):
        self.scare = None
        self.set_state("idle", 60)
        self.wave_cooldown = time.time() + 8
        self.cursor_near = True                         # don't wave straight away at the same pointer
        if line:
            self.say(line, 3)

    def scare_tick(self, ground):
        sc = self.scare
        if not sc:
            return self.set_state("idle", 60)
        sc["t"] += 1
        t, s = sc["t"], self.scale
        self.fy = ground
        kind = sc["kind"]
        if kind == "laser":
            if t < 10:                                   # startled hop
                self.fy = ground - math.sin(t / 10 * math.pi) * 6 * s
                self.squash = (0.9, 1.12, 0.0)
            elif t < 30:                                 # charging up, tracking the pointer
                self._face_cursor()
                self.jitter = s if t % 4 < 2 else -s
            elif sc["shots"] < sc.setdefault("max", random.randint(1, 3)):
                self._face_cursor()
                if t >= sc["next"]:
                    self._fire()
                    sc["shots"] += 1
                    sc["next"] = t + 13
                    sc["recoil"] = t
                if t - sc.get("recoil", -99) < 4:          # kickback
                    self.squash = (1.1, 0.92, -6.0)
            elif t > sc["next"] + 20:
                self._end_scare(random.choice(AFTER_LINES) if random.random() < 0.7 else None)
        elif kind == "jump":
            up = 18 * s
            if t < 6:                                    # crouch
                self.squash = (1.15, 0.82, 0.0)
            elif t < 26:                                 # up and down
                u = (t - 6) / 20
                self.fy = ground - math.sin(u * math.pi) * up
                self.squash = (0.88, 1.15, math.sin(t * 1.3) * 8)
            elif t < 32:
                if t == 26:
                    self.spawn("dust", 6)
                self.squash = (1.2, 0.8, 0.0)
            elif t > 50:
                self._end_scare()
        elif kind == "faint":
            if t < 14:                                   # frozen stiff
                self.jitter = s if t % 2 else -s
            elif t < 26:                                 # keels over
                k = (t - 14) / 12
                self.squash = (1.0, 1.0 - 0.15 * k, 28 * k * -self.facing)
                if t == 14:
                    self.say(random.choice(FAINT_LINES), 2.5, voice=False)
            elif t < 110:
                self.squash = (1.0, 0.85, 28 * -self.facing)
            elif t < 122:                                # gets back up
                k = 1 - (t - 110) / 12
                self.squash = (1.0, 1.0 - 0.15 * k, 28 * k * -self.facing)
            else:
                self._end_scare(random.choice(WAKE_LINES))

    def _fire(self):
        eye = self._eye_global()
        target = QPointF(QCursor.pos())
        magic = self.is_pet()
        LaserShot(eye, target, self.scale, magic)
        QTimer.singleShot(60, lambda: BurnMark(target, self.scale, magic,
                                               float(self.cfg.get("burn_secs", BURN_SECS))))
        self.spawn("sparks", 2)

    def scare_pose(self, pose):
        sc = self.scare
        if not sc:
            return
        t, kind = sc["t"], sc["kind"]
        if kind == "laser":
            charging = 10 <= t < 30
            firing = t >= 30
            pose.update(alert=True, flash=(t // 3) % 2 if charging else firing, arms="up" if t < 10 else "down",
                        eyes="happy" if firing and sc["shots"] >= sc.get("max", 9) and t > sc["next"] else None)
        elif kind == "jump":
            pose.update(alert=True, arms="up", eyes=None)
        elif kind == "faint":
            pose.update(alert=t < 14, arms="up" if t < 14 else "flop", eyes="x" if 20 <= t < 116 else None)

    def draw_scare_extras(self, p, s):
        """The "!" over his head, and his little ghost floating out when he faints."""
        sc = self.scare if self.state == "scare" else None
        if not sc:
            return
        t, kind = sc["t"], sc["kind"]
        cx = self.width() / 2
        if t < 22 and kind in ("laser", "jump", "faint"):
            bob = -abs(math.sin(t * 0.5)) * s
            col = QColor("#ff5a4a")
            marks = 2 if kind == "jump" else 1
            for k in range(marks):
                x = cx + (k - (marks - 1) / 2) * 3 * s - s / 2
                p.fillRect(QRectF(x, 1 * s + bob, s, 3 * s), col)
                p.fillRect(QRectF(x, 4.6 * s + bob, s, s), col)
        if kind == "faint" and 30 <= t < 110:
            u = (t - 30) / 80
            gx = cx + math.sin(u * 9) * 2 * s
            gy = (PAD_TOP_CELLS + 4 - u * 9) * s
            a = int(200 * min(1.0, u * 4, (1 - u) * 4))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(235, 240, 255, a))
            p.drawEllipse(QPointF(gx, gy), 1.6 * s, 1.6 * s)                 # head
            p.drawRect(QRectF(gx - 1.6 * s, gy, 3.2 * s, 1.8 * s))           # body
            for k in range(3):                                               # wavy hem
                p.drawEllipse(QPointF(gx - 1.1 * s + k * 1.1 * s, gy + 1.9 * s), 0.55 * s, 0.55 * s)
            p.setBrush(QColor(30, 30, 50, a))
            p.drawRect(QRectF(gx - 0.8 * s, gy - 0.4 * s, 0.5 * s, 0.6 * s))  # eyes
            p.drawRect(QRectF(gx + 0.3 * s, gy - 0.4 * s, 0.5 * s, 0.6 * s))


PAD_TOP_CELLS = 7
