"""Bolt's party tricks: dance, backflip, loop-de-loop, barrel roll, sky-written heart,
moonwalk, play dead, juggling and a bow.

TrickMixin is mixed into the Bot widget. Each trick is a little script run one tick at a time
(30 per second) from Bot.tick() while the state is "trick".
"""
import math
import random
import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

TRICK_NAMES = {          # name -> menu label
    "dance": "Dance",
    "backflip": "Backflip",
    "loop": "Loop-de-loop",
    "spin": "Barrel roll",
    "heart": "Skywrite a heart",
    "moonwalk": "Moonwalk",
    "playdead": "Play dead",
    "juggle": "Juggle",
    "bow": "Take a bow",
}

TRICK_PATTERNS = [       # order matters: first match wins
    ("showoff", r"show ?off|all (?:of )?(?:your |the )?tricks|trick show|show me everything"),
    ("backflip", r"(?:back|front)? ?flip(?!\s+a\s+coin)|somersault"),
    ("loop", r"loop(?:[- ]?(?:de|the|da|d)[- ]?loop)?s?"),
    ("spin", r"barrel ?roll|spin(?:ny)?|twirl"),
    ("heart", r"(?:draw|make|write|skywrite|paint)\b.*\bhearts?|sky ?writ\w*"),
    ("moonwalk", r"moon ?walk\w*"),
    ("playdead", r"play(?:ing)? dead|fake (?:your )?death|play possum"),
    ("juggle", r"juggl\w*"),
    ("bow", r"(?:take )?a bow|bow down"),
    ("dance", r"danc\w*|boogie|groove|bust a move|get down"),
    ("random", r"(?:a |some |another |cool |random |your |any )*tricks?"),
]
NOT_A_REQUEST = re.compile(r"\b(?:don'?t|do not|stop|never|hate|tired of)\b", re.I)

INTRO = {
    "dance": ["Hit it!", "Watch these moves!", "Time to boogie!"],
    "backflip": ["Watch this!", "Hold my oil can.", "Ready? Here goes!"],
    "loop": ["Rocket boots, engage!", "Loop-de-loop time!"],
    "spin": ["Do a barrel roll!", "Spin to win!"],
    "heart": ["One sec, I'm making you something.", "Skywriting mode!"],
    "moonwalk": ["Hee-hee!", "Smooth criminal mode."],
    "playdead": ["Oh no… I've been hit…", "Tell my toaster I loved her…"],
    "juggle": ["Three bolts, no hands… well, two hands.", "Juggling!"],
    "bow": ["Thank you, thank you."],
}
PET_INTRO = {   # animals do their tricks with magic, not gadgets
    "backflip": ["Watch this!", "Hold my snack.", "Ready? Here goes!"],
    "loop": ["Wings, flap!", "A little magic... and up!", "Loop-de-loop time!"],
    "heart": ["One sec, I'm making you something.", "Magic sparkle writing!"],
    "playdead": ["Oh no… I've been hit…", "Tell my pond I loved it…"],
    "juggle": ["Magic bubbles, no paws!", "Juggling!"],
}
OUTRO = {
    "dance": ["Nailed it.", "I've still got it!"],
    "backflip": ["Stuck the landing!", "10 out of 10!", "Ta-da!"],
    "loop": ["Wheee! Again?", "That never gets old."],
    "spin": ["Whoa… dizzy.", "Still got it!"],
    "heart": ["For you!", "Made that with love. And exhaust."],
    "moonwalk": ["Shamone!", "Smooth."],
    "playdead": ["Just kidding! I'm fine!", "Gotcha!"],
    "juggle": ["Didn't drop a single one!", "Ta-da!"],
    "bow": [],
}
DURATION = {"dance": 270, "backflip": 52, "loop": 125, "spin": 95, "heart": 230,
            "moonwalk": 130, "playdead": 160, "juggle": 170, "bow": 45}


def parse_trick(text):
    """Chat / voice text -> trick name (or "random"/"showoff"), None if it isn't a trick request."""
    t = text.strip().lower()
    if len(t.split()) > 10 or NOT_A_REQUEST.search(t):
        return None
    for name, pat in TRICK_PATTERNS:
        if re.search(rf"\b(?:{pat})\b", t):
            return name
    return None


class SkyTrail(QWidget):
    """See-through overlay that holds the puffs of skywriting smoke as they fade."""

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.puffs = []       # [x, y, life, size, color]
        self.timer = QTimer(self, interval=33, timeout=self._tick)

    def cover(self, rect):
        self.setGeometry(rect)
        self.show()
        self.timer.start()

    def puff(self, gx, gy, size, color):
        self.puffs.append([gx - self.x(), gy - self.y(), 150, size, QColor(color)])
        if not self.timer.isActive():          # it hides itself whenever the sky is clear
            self.show()
            self.timer.start()

    def _tick(self):
        for p in self.puffs:
            p[2] -= 1
            p[3] += 0.03
        self.puffs = [p for p in self.puffs if p[2] > 0]
        if not self.puffs:
            self.timer.stop()
            self.hide()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for x, y, life, size, col in self.puffs:
            c = QColor(col)
            c.setAlphaF(max(0.0, min(1.0, life / 60)) * 0.85)
            p.setBrush(c)
            p.drawEllipse(int(x - size / 2), int(y - size / 2), int(size), int(size))


class TrickMixin:
    """Mixed into Bot. Needs: fx, fy, scale, facing, squash, state, area(), ground_y(), say(), spawn()."""

    def init_tricks(self):
        self.trick = None
        self.trick_queue = []
        self.spin_mid = False          # rotate around his middle instead of his feet
        self.sky = SkyTrail()

    def trick_busy(self):
        return (self.dragging or self.task_active
                or self.state in ("drag", "fall", "catch", "crash", "fly", "hover", "jump", "perch",
                                  "portal_walk", "portal_in", "portal_out"))

    def do_trick(self, name=None, quiet=False):
        """quiet: a spontaneous trick, so his lines go in the bubble without being spoken."""
        if name == "showoff":
            names = random.sample([n for n in TRICK_NAMES if n not in ("bow", "dance")], 3) + ["bow"]
            self.trick_queue = names[1:]
            name = names[0]
            self.say("Ladies and gentlemen… the amazing " + self.cfg.get("name", "Bolt") + "!", 4)
        elif name in (None, "random"):
            name = random.choice([n for n in TRICK_NAMES if n != "bow"])
        if name not in TRICK_NAMES:
            return self.say(f"I don't know that one yet. I can do: {', '.join(TRICK_NAMES)}.", 6)
        if self.trick_busy():
            return self.say("Can't do tricks right now, I'm busy!", 3)
        if not quiet:
            self.earn_xp("trick")
        area = self.area()
        ground = self.ground_y(area)
        s = self.scale
        if self.chat.isVisible() and name in ("loop", "spin", "heart"):
            self.chat.close_box()
        mid = area.center().x()
        if name in ("loop", "heart", "moonwalk"):  # face the roomy side of the screen
            self.facing = 1 if self.fx + self.width() / 2 < mid else -1
            if name == "moonwalk":
                self.facing = -self.facing       # moonwalk goes backwards
        self.trick = {"name": name, "t": 0, "dur": DURATION[name], "x0": self.fx, "g": ground,
                      "f": self.facing, "s": s, "quiet": quiet}
        if name == "heart":
            self.sky.cover(self.screen().geometry() if self.isVisible() else area)
            self.raise_()
        self.fy = ground
        self.set_state("trick", 10 ** 6)
        if INTRO.get(name) and not (self.trick_queue and name == "bow"):
            line = random.choice(PET_INTRO.get(name) if self.is_pet() and name in PET_INTRO else INTRO[name])
            QTimer.singleShot(0, lambda: self.say(line, 3, voice=not quiet))

    def finish_trick(self):
        name = self.trick["name"] if self.trick else ""
        quiet = bool(self.trick and self.trick.get("quiet"))
        self.trick = None
        self.set_state("idle", 90)
        if self.trick_queue:
            nxt = self.trick_queue.pop(0)
            QTimer.singleShot(500, lambda: self.do_trick(nxt, quiet))
        elif OUTRO.get(name):
            self.say(random.choice(OUTRO[name]), 3, voice=not quiet)

    # ------------------------------------------------------------ per-tick motion
    def trick_tick(self, ground):
        tr = self.trick
        if not tr:
            return self.set_state("idle", 60)
        tr["t"] += 1
        t, s, f, x0, g = tr["t"], tr["s"], tr["f"], tr["x0"], ground
        self.facing = f if tr["name"] != "dance" else self.facing
        getattr(self, "_trick_" + tr["name"])(tr, t, s, f, x0, g)
        if t >= tr["dur"]:
            self.fy = g
            self.squash = (1.0, 1.0, 0.0)
            self.finish_trick()

    def _trick_dance(self, tr, t, s, f, x0, g):
        self.dance_tick(g)

    def _trick_backflip(self, tr, t, s, f, x0, g):
        if t < 10:                                     # crouch
            self.fy = g
            self.squash = (1.1, 0.88, 0.0)
        elif t < 40:                                   # up and over
            p = (t - 10) / 30
            self.fy = g - math.sin(math.pi * p) * 30 * s
            self.fx = x0 - f * math.sin(math.pi * p) * 4 * s
            self.spin_mid = True
            self.squash = (0.9, 0.9, -360 * p * f)
        else:                                          # land
            self.fy = g
            self.fx = x0
            if t == 40:
                self.spawn("dust", 8)
            self.squash = (1.15, 0.85, 0.0) if t < 45 else (1.0, 1.0, 0.0)

    def _trick_loop(self, tr, t, s, f, x0, g):
        R, top = 22 * s, 18 * s
        if t < 20:                                     # take off
            self.fy = g - top * (t / 20)
            self.fx = x0
        elif t < 100:                                  # the loop
            a = 2 * math.pi * (t - 20) / 80
            self.fx = x0 + math.sin(a) * R * f
            self.fy = g - top - (1 - math.cos(a)) * R
            self.spin_mid = True
            self.squash = (0.92, 0.92, -math.degrees(a) * f)
        else:                                          # land
            self.fx = x0
            self.fy = g - top * max(0.0, (tr["dur"] - t) / (tr["dur"] - 100))
            if t == tr["dur"] - 1:
                self.spawn("dust", 6)
        if t % 2 == 0:
            self.spawn("exhaust", 1)

    def _trick_spin(self, tr, t, s, f, x0, g):
        h = 26 * s
        if t < 20:
            self.fy = g - h * (t / 20)
        elif t < 75:
            p = (t - 20) / 55
            self.fy = g - h + math.sin(p * math.pi * 2) * 2 * s
            self.spin_mid = True
            self.squash = (0.92, 0.92, 720 * p * f)
        else:
            self.fy = g - h * max(0.0, (tr["dur"] - t) / (tr["dur"] - 75))
            if t == tr["dur"] - 1:
                self.spawn("dust", 6)
        if t % 2 == 0:
            self.spawn("exhaust", 1)

    def _trick_heart(self, tr, t, s, f, x0, g):
        k = 2.2 * s                                    # heart size (pixels per unit; it is ~32 units wide)
        feet_dx = self.width() / 2
        feet_dy = self.height() - 5 * s                # window top -> his feet
        cx = x0 + feet_dx + f * 18 * k                 # heart centre, out to the roomy side
        cy = g + feet_dy - 75 * s

        def heart(u):                                  # classic heart curve, starts at the top dip
            x = 16 * math.sin(u) ** 3
            y = 13 * math.cos(u) - 5 * math.cos(2 * u) - 2 * math.cos(3 * u) - math.cos(4 * u)
            return cx + x * k, cy - y * k
        start, trace, back = 30, 160, 40               # ticks: fly over, draw, come home
        if t <= start:                                 # fly up to where the heart starts
            hx, hy = heart(0)
            p = t / start
            p = p * p * (3 - 2 * p)
            self.fx = (x0 + feet_dx) * (1 - p) + hx * p - feet_dx
            self.fy = (g + feet_dy) * (1 - p) + hy * p - feet_dy
        elif t <= start + trace:                       # trace it, puffing smoke
            u = 2 * math.pi * (t - start) / trace
            hx, hy = heart(u)
            self.facing = 1 if math.cos(u) > 0 else -1
            self.fx, self.fy = hx - feet_dx, hy - feet_dy
            for j in range(2):
                self.sky.puff(hx + random.uniform(-2, 2) * s, hy + random.uniform(-1, 2) * s, 4.5 * s,
                              random.choice(("#ff7ad9", "#ff9ee6", "#ffffff", "#ff5fa8")))
        else:                                          # glide back down
            p = min(1.0, (t - start - trace) / back)
            hx, hy = heart(0)
            self.fx = (hx - feet_dx) * (1 - p) + x0 * p
            self.fy = (hy - feet_dy) * (1 - p) + g * p
            if t >= tr["dur"] - 1:
                self.spawn("dust", 6)
        if t % 3 == 0:
            self.spawn("exhaust", 1)

    def _trick_moonwalk(self, tr, t, s, f, x0, g):
        self.fy = g
        area = self.area()
        nx = self.fx - f * 0.4 * s                     # glide backwards
        if area.left() < nx < area.right() - self.width():
            self.fx = nx
        if t % 20 == 0:
            self.spawn("dust", 1)

    def _trick_playdead(self, tr, t, s, f, x0, g):
        self.spin_mid = True
        if t < 14:                                     # keel over
            p = t / 14
            self.squash = (1.0, 1.0, -88 * p * p * f)
            self.fy = g + 2 * s * p
        elif t < 115:                                  # very dead
            self.squash = (1.0, 1.0, -90 * f)
            self.fy = g + 2 * s
            if t == 14:
                self.spawn("dust", 6)
        elif t < 125:                                  # boing!
            p = (t - 115) / 10
            self.squash = (1.0, 1.0, -90 * (1 - p) * f)
            self.fy = g - math.sin(math.pi * p) * 14 * s
        else:
            self.spin_mid = False
            hop = abs(math.sin((t - 125) * math.pi / 9))
            self.fy = g - hop * 4 * s

    def _trick_juggle(self, tr, t, s, f, x0, g):
        self.fy = g - (1 if (t // 8) % 2 else 0)

    def _trick_bow(self, tr, t, s, f, x0, g):
        self.fy = g
        p = math.sin(math.pi * min(1.0, t / 40))
        self.squash = (1.0, 1.0, 28 * p * f)

    # ------------------------------------------------------------ drawing
    def trick_pose(self, pose):
        tr = self.trick
        if not tr:
            return
        n, t = tr["name"], tr["t"]
        if n == "backflip":
            pose.update(arms="down" if t < 10 or t >= 42 else "up", eyes="happy",
                        by=2 if t < 10 else 0)
        elif n in ("loop", "spin", "heart"):
            air = 2 < t < tr["dur"] - 2
            pose.update(flame=2 if air else 0, arms="up" if n != "heart" else "wave", eyes="happy")
            if n == "heart" and air:
                pose["arms"] = "wave" if (t // 6) % 2 else "wave2"
        elif n == "moonwalk":
            pose.update(legs=(t // 7) % 4, arms="wave2" if (t // 14) % 2 else "down", eyes="happy",
                        by=1 if (t // 7) % 2 else 0)
        elif n == "playdead":
            if t < 115:
                pose.update(arms="flop", eyes="x", mouth=t > 30 and (t // 25) % 3 == 0)
            else:
                pose.update(arms="up", alert=True, flash=(t // 3) % 2, eyes="happy")
        elif n == "juggle":
            pose.update(arms="up" if (t // 8) % 2 else "wave", eyes="happy")
        elif n == "bow":
            pose.update(arms="down", eyes="happy")

    def draw_trick_extras(self, p, s, by):
        """Things drawn in robot-grid space after the robot (juggled bolts)."""
        tr = self.trick
        if not tr or tr["name"] != "juggle":
            return
        t = tr["t"]
        for k in range(3):
            ph = t * 0.11 + k * 2.094
            x = 9 + math.cos(ph) * 6
            y = 3 - abs(math.sin(ph)) * 9 + by
            if t > tr["dur"] - 12:                     # catch them all at the end
                y = 11 + by
                x = 9 + (k - 1) * 3
            pet = self.is_pet()                    # bubbles for animals, bolts for the robot
            p.fillRect(int((x - 1) * s), int(y * s), int(2 * s), int(2 * s), QColor("#bfefff" if pet else "#aab4c3"))
            p.fillRect(int((x - 0.5 - 0.5 * pet) * s), int((y + 0.5 - 0.5 * pet) * s), max(1, int(s)), max(1, int(s)),
                       QColor("white" if pet else "#6b7585"))
