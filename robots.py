"""
More robot types, drawn in code as pixel art on the same 18 x 22 grid and with the same pose keys as the others
(see animals.py): Kettle, Gyro, Orbit, Crab and Tele. They are all robots: lasers, jets, tech theme, robot voice.

Add one: give it a sprite, eyes, hands and a feet function in TYPES, and list its key in kinds.py.
Sprite letters: O outline, B body, S shade, H highlight, M metal, W bright metal, K screen, A accent, L light.
"""
import math

from PySide6.QtGui import QColor

OUT = QColor("#1a1320")
METAL = QColor("#8792a0")
METAL_HI = QColor("#c3cbd6")
SCREEN = QColor("#12202e")
WHITE = QColor("white")
ALERT = QColor("#ffd84a")
CRACK = QColor("#c9d6e3")
FLAME_O, FLAME_Y = QColor("#ff8a1f"), QColor("#ffe066")
GRIP, RIM, GLASS = QColor("#8a5a2b"), QColor("#d9dee6"), QColor(170, 220, 255, 120)
MIC_DARK, MIC_HEAD = QColor("#2b2f36"), QColor("#9aa3ad")

_PALS = {  # name: label, body, shade, highlight, accent, eye
    "copper": ("Copper", "#e09a62", "#a9683a", "#ffd9b0", "#3fa7a0", "#8dffe0"),
    "mint": ("Mint", "#7fd8b4", "#4a9f80", "#d6f8e8", "#e0637a", "#ffe27a"),
    "plum": ("Plum", "#a684d6", "#7253a3", "#e0cffa", "#f0b34a", "#7df9ff"),
    "slate": ("Slate", "#8fa3b8", "#5f7389", "#dbe6f2", "#ff7a52", "#9dff7a"),
}

KETTLE = {2: "........OO........", 3: ".......OAAO.......", 4: ".....OOOOOOOO.....", 5: "....OHBBBBBBSO....",
          6: "...OOOOOOOOOOOO...", 7: "...OBBBBBBBBBBO...", 8: ".OOOBHBBBBBBBBO.OO", 9: "OMMOBHKKKKKKKBOOMO",
          10: "OMOOBBKKKKKKKBOMMO", 11: "OMOOBBKKKKKKKBOMO.", 12: "OMOOBBKKKKKKKBOO..", 13: "OMMOBBKKKKKKKBO...",
          14: ".OOOBBBBBBBBBSO...", 15: "...OSBBBBBBBSSO...", 16: "....OSSSBBSSSO....", 17: ".....OOOOOOOO....."}
GYRO = {0: ".........O........", 1: "........OAO.......", 2: ".....OOOOOOOO.....", 3: "....OHHBBBBBBO....",
        4: "...OHKKKKKKKKKO...", 5: "...OBKKKKKKKKKO...", 6: "...OBKKKKKKKKKO...", 7: "...OBKKKKKKKKKO...",
        8: "...OBKKKKKKKKKO...", 9: "....OSBBBBBBSO....", 10: ".....OOOMMOOO.....", 11: "....OHBBLLBBSO....",
        12: "....OBAAAAAASO....", 13: "....OBOOOOOOSO...."}
CRAB = {11: "....OOOOOOOOOO....", 12: "..OOBBHHBBBBBBOO..", 13: ".OBBBHBBBBBBBBBBO.", 14: ".OBBBBAALLAABBBSO.",
        15: ".OSBBBBBBBBBBBSSO.", 16: "..OOSSSSSSSSSSOO..", 17: "....OOOOOOOOOO...."}
TELE = {4: "..OOOOOOOOOOOOOO..", 5: "..OHHHBBBBBBBBBO..", 6: "..OBKKKKKKKKKBBO..", 7: "..OBKKKKKKKKKBAO..",
        8: "..OBKKKKKKKKKBBO..", 9: "..OBKKKKKKKKKBMO..", 10: "..OBKKKKKKKKKBBO..", 11: "..OBKKKKKKKKKBSO..",
        12: "..OBKKKKKKKKKBSO..", 13: "..OBBBBBBBBBBBSO..", 14: "..OSSSSSSSSSSSSO..", 15: "..OOOOOOOOOOOOOO.."}


def _orbit():
    rows = {}
    for y in range(3, 16):
        row = ""
        for x in range(18):
            d = math.hypot(x - 9, y - 9)
            if d > 6.4:
                row += "."
            elif d > 5.4:
                row += "O"
            elif 6 <= x <= 12 and 6 <= y <= 10:
                row += "K"
            else:
                row += "H" if (x - 9) + (y - 9) < -6 else "S" if (x - 9) + (y - 9) > 5 else "B"
        rows[y] = row
    return rows


class _Ctx:
    """Everything a part needs to draw itself."""
    def __init__(self, p, s, pose, pal):
        self.p, self.s, self.pose = p, s, pose
        self.t, self.by = pose.get("t", 0), pose.get("by", 0)
        self.legs, self.flame = pose.get("legs", 0), pose.get("flame", 0)
        self.alert, self.flash = pose.get("alert"), pose.get("flash")
        self.eye = ALERT if self.alert else QColor(pal["eye"])
        self.key = {"O": OUT, "B": QColor(pal["body"]), "S": QColor(pal["shade"]), "H": QColor(pal["hi"]), "M": METAL,
                    "W": METAL_HI, "K": SCREEN, "A": ALERT if (self.alert and self.flash) else QColor(pal["accent"]),
                    "L": self.eye if (self.t // 15) % 2 else QColor(pal["shade"])}

    def px(self, x, y, w=1, h=1, c=OUT):
        s = self.s
        self.p.fillRect(int(round(x * s)), int(round(y * s)), max(1, int(round(w * s))), max(1, int(round(h * s))), c)

    def jet(self, x, y, w=2):
        fl = self.flame + (1 if (self.t // 2) % 2 else 0)
        self.px(x, y, w, 1, FLAME_O)
        self.px(x + (w - 1) / 2, y + 1, 1, fl, FLAME_O)
        self.px(x + (w - 1) / 2, y, 1, max(1, fl - 1), FLAME_Y)


# ---------------------------------------------------------------- feet (and other moving bits) per type
def kettle_feet(c):
    if c.legs != "splat":                                        # steam from the spout: more when excited
        busy = c.alert or c.flame or c.pose.get("eyes") == "happy"
        for k in range(4 if busy else 2):
            u = ((c.t + k * 11) % 44) / 44
            col = QColor(235, 242, 250, int(170 * (1 - u)))
            c.px(16.5 + math.sin(c.t * 0.12 + k * 2) * 0.8, 7 - u * 7 + c.by, 1 + (u > 0.4), 1 + (u > 0.4), col)
    _two_feet(c, 5, 10, 18, 4)


def _two_feet(c, xl, xr, top, w):
    if c.legs == "splat":
        for x in (1, 12):
            c.px(x, 19, 5, 2)
            c.px(x + 1, 19, 3, 1, c.key["A"])
        return
    if c.legs == "sit":
        for x in (xl, xr):
            c.px(x - 1, 18 + c.by, w + 1, 2)
            c.px(x, 18 + c.by, w - 1, 1, c.key["A"])
        return
    lifts = (1 if c.legs == 2 else 0, 1 if c.legs == 0 else 0)
    if c.pose.get("eyes") == "happy" and c.legs == 1:
        lifts = (0, (c.t // 5) % 2)                              # happy toe tapping
    for x, lift in zip((xl, xr), (0, 0) if c.flame else lifts):
        for y in range(top, 20 - lift):                          # shin
            c.px(x, y, 3, 1)
            c.px(x + 1, y, 1, 1, METAL)
        c.px(x - 1, 20 - lift, w + 1, 2)
        c.px(x, 20 - lift, w - 1, 1, c.key["A"])
        if c.flame:
            c.jet(x, 22)


def gyro_wheel(c):
    cx, cy, r = 9, 17, 4.6
    moving = c.legs in (0, 2) or (c.legs not in ("sit", "splat") and c.pose.get("by") and c.flame)
    spin = c.t * (0.3 if moving else 0.04)
    for y in range(12, 22):
        for x in range(4, 15):
            d = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
            if d <= r + 0.3:
                a = math.atan2(y + 0.5 - cy, x + 0.5 - cx) - spin
                spoke = abs(math.sin(a * 2)) < 0.5
                col = (OUT if d > r - 0.6 else METAL if d > r - 1.6 else c.key["A"] if d < 1.2 else
                       METAL_HI if spoke else c.key["S"])
                c.px(x, y, 1, 1, col)
    if c.flame:
        c.jet(6, 22)
        c.jet(10, 22)


def orbit_float(c):
    glow = QColor(c.eye)
    h = c.hover
    if c.legs not in ("sit", "splat"):                           # hover glow and a little shadow on the taskbar
        glow.setAlpha(90 + int(40 * math.sin(c.t * 0.2)))
        c.px(6, 17 + h, 6, 1, glow)
        glow.setAlpha(50)
        c.px(7, 18 + h, 4, 2, glow)
        if not c.flame:
            c.px(5, 21, 8, 1, QColor(0, 0, 0, 70))
    if c.flame:
        c.jet(6, 17 + h)
        c.jet(10, 17 + h)


def orbit_ring(c):
    """The front half of the ring, with a moon-bead running along it."""
    for x in range(-1, 20):
        u = (x - 9) / 10.0
        y = 9 + 3.6 * math.sqrt(max(0.0, 1 - u * u)) + u * 1.5 + c.hover + c.by
        c.px(x, round(y), 1, 1, c.key["A"])
        c.px(x, round(y) + 1, 1, 1, OUT)
    u = ((c.t * (3 if c.flame or c.alert else 1)) % 120) / 60 - 1
    y = round(9 + 3.6 * math.sqrt(max(0.0, 1 - u * u)) + u * 1.5 + c.hover + c.by)
    c.px(round(9 + u * 10) - 1, y - 1, 2, 2, WHITE)


def crab_feet(c):
    for k, x in enumerate((6, 12)):                              # eye stalks
        sway = int(round(math.sin(c.t * 0.1 + k))) if not c.pose.get("bent") else 1
        c.px(x - 1, 9 + c.by, 3, 2)
        c.px(x, 9 + c.by, 1, 2, METAL)
        c.px(x - 2, 4 + c.by, 5, 5)
        c.px(x - 1, 5 + c.by, 3, 3, SCREEN)
        if sway > 0 and not c.alert:
            c.px(x - 2, 4 + c.by, 5, 1, c.key["S"])               # eyelid
    for k, x in enumerate((2, 4, 6, 10, 12, 14)):                # scuttling legs
        out = -1 if x < 9 else 1
        if c.legs == "splat":
            c.px(x + out * 2, 20, 2, 1)
            continue
        if c.legs == "sit":
            c.px(x, 18 + c.by, 2, 2)
            c.px(x, 18 + c.by, 1, 1, c.key["A"])
            continue
        step = 1 if c.legs in (0, 2) and (k + (c.legs == 2)) % 2 else 0
        c.px(x, 18, 2, 2)
        c.px(x, 18, 1, 1, METAL)
        c.px(x + out, 20 - step, 2, 2 - (1 if step else 0))
        c.px(x + out, 20 - step, 1, 1, c.key["A"])
    if c.flame:
        for x in (4, 12):
            c.jet(x, 22)


def tele_feet(c):
    wob = int(round(math.sin(c.t * 0.25))) if c.alert or c.flame else 0
    droop = 2 if c.pose.get("bent") else 0
    for side in (-1, 1):                                         # rabbit ears
        for k in range(4):
            x = 9 + side * (1 + k) + (0 if side < 0 else -1) + (wob if k == 3 else 0)
            y = 3 - k + (droop if k >= 2 else 0) * (k - 1)
            c.px(x, y + c.by, 1, 1, METAL if k < 3 else c.key["A"])
    _two_feet(c, 4, 10, 16, 4)


# ---------------------------------------------------------------- the types
TYPES = {
    "kettle": {"label": "Kettle", "sprite": KETTLE, "eyes": ((6, 10), (10, 10)), "mouth": (9, 13), "hands": (14, 14),
               "feet": kettle_feet, "splat": 1,
               "blurb": "You are a steaming teapot robot: warm, fussy, and proud of your brew. You puff steam when excited. ",
               "wave": ["Cuppa?", "Hello! I'm piping hot today.", "*toot toot*", "Steeped to see you!", "Oh! You're back. Tea?"]},
    "gyro": {"label": "Gyro", "sprite": GYRO, "eyes": ((6, 5), (10, 5)), "mouth": (9, 8), "hands": (13, 12),
             "feet": gyro_wheel,
             "blurb": "You are a zippy robot balancing on one big wheel: always moving, always a little wobbly. ",
             "wave": ["Whoa, whoa... hi!", "Look, no hands! Wait.", "Vroom! Hello!", "Balanced AND friendly.", "Just rolling by!"]},
    "orbit": {"label": "Orbit", "sprite": _orbit(), "eyes": ((6, 7), (10, 7)), "mouth": (9, 10), "hands": (14, 11),
              "feet": orbit_float, "feet_first": True, "front": orbit_ring, "floats": True,
              "blurb": "You are a floating orb robot with a ring and a tiny moon: dreamy, spacey and calm. ",
              "wave": ["Greetings from low orbit.", "Hi! You have lovely gravity.", "*hums softly*", "Hello down there!",
                       "I was just floating by."]},
    "crab": {"label": "Crab", "sprite": CRAB, "eyes": ((5, 5), (11, 5)), "mouth": (9, 15), "hands": (16, 13), "claws": True,
             "feet": crab_feet, "splat": 2,
             "blurb": "You are a crab robot with stalk eyes and pincers: a little grumpy, secretly sweet, and you walk sideways. ",
             "wave": ["*click click*", "Oh. It's you. Hi.", "Snip snip, hello!", "Don't tap the shell.", "Scuttling by!"]},
    "tele": {"label": "Tele", "sprite": TELE, "eyes": ((5, 8), (9, 8)), "mouth": (8, 12), "hands": (16, 12),
             "feet": tele_feet, "splat": 3,
             "blurb": "You are a walking retro TV robot with rabbit-ear antennas: theatrical, and you talk like a TV host. ",
             "wave": ["We interrupt this program to say hi!", "Stay tuned!", "Live from your taskbar...", "And we're back!",
                      "You're my favourite viewer."]},
}
COLORS = {f"{kind}_{name}": {"label": v[0], "animal": kind, "body": v[1], "shade": v[2], "hi": v[3], "accent": v[4],
                             "eye": v[5]} for kind in TYPES for name, v in _PALS.items()}


def eye_cell(look):
    """Middle of the front eye, where lasers come from."""
    x, y = TYPES[look["animal"]]["eyes"][1]
    return x + 1.5, y + 1.5 + (2 if TYPES[look["animal"]].get("floats") else 0)


def _eyes(c, spec, dy):
    kind, e = c.pose.get("eyes"), c.eye
    feel = None if kind else (c.pose.get("feel") or "content")
    if kind == "happy":
        feel = "happy"
    dim = QColor(e)
    dim.setAlpha(110)
    for n, (x, y) in enumerate(spec["eyes"]):
        y += dy
        if kind == "x":
            cells = ((0, 0), (2, 0), (1, 1), (0, 2), (2, 2))
        elif kind == "happy":
            cells = ((0, 1), (1, 0), (2, 1))
        elif kind == "dazed":
            cells = ((0, 1), (1, 1), (2, 1)) if n == 0 else ((1, 0), (1, 1), (1, 2), (0, 1), (2, 1))
        elif c.pose.get("blink"):
            cells = ((0, 1), (1, 1), (2, 1))
        elif c.alert:
            cells = [(i, j) for i in range(3) for j in range(3)]
        elif feel == "happy":
            cells = ((0, 1), (1, 0), (2, 1))
        elif feel == "sad":                            # droopy: high at the inside
            cells = ((2, 0), (1, 1), (2, 1), (0, 2), (1, 2), (2, 2)) if n == 0 else                 ((0, 0), (0, 1), (1, 1), (0, 2), (1, 2), (2, 2))
        elif feel == "sleepy":
            cells = ((0, 2), (1, 2), (2, 2))
            for i in range(3):
                c.px(x + i, y + 1, 1, 1, dim)
        elif feel == "grumpy":                         # brow down at the inside, narrowed
            cells = ((0, 1), (0, 2), (1, 2), (2, 2)) if n == 0 else ((2, 1), (0, 2), (1, 2), (2, 2))
        elif feel == "curious" and n == 1:
            cells = [(i, j) for i in range(3) for j in range(3)]
        else:
            cells = ((1, 0), (2, 0), (1, 1), (2, 1), (1, 2), (2, 2))
        for i, j in cells:
            c.px(x + i, y + j, 1, 1, e)
        if not kind and not c.pose.get("blink") and feel not in ("happy", "sleepy", "grumpy"):
            c.px(x + 2, y, 1, 1, WHITE) if feel != "sad" else None
    x, y = spec["mouth"]
    y += dy
    if c.pose.get("mouth") or feel == "happy":        # their mouths are one row, right under the eyes
        c.px(x - 1, y, 3, 1, e)
    elif feel in ("sad", "curious"):                   # a little "o"
        c.px(x, y, 1, 1, e)
    elif feel == "grumpy":
        c.px(x - 1, y, 3, 1, dim)


def _arms(c, spec, dy):
    ax, ay = spec["hands"]
    bx = 17 - ax
    arms = c.pose.get("arms", "down")

    def arm(*cells):
        cells = [(x, y + dy) for x, y in cells]
        for x, y in cells:
            c.px(x - 1, y, 3, 1)
            c.px(x, y - 1, 1, 3)
        for x, y in cells:
            c.px(x, y, 1, 1, METAL)
        x, y = cells[-1]
        if spec.get("claws"):                                    # a snapping pincer
            gap = (c.t // 6) % 2
            c.px(x - 1, y - 2, 4, 3)
            c.px(x, y - 1, 2, 1, c.key["B"])
            c.px(x, y - 2, 1, 1, c.key["B"])
            if gap:
                c.px(x + 1, y - 2, 1, 1, c.key["B"])
        else:
            c.px(x, y, 1, 1, METAL_HI)

    down_l, down_r = ((bx, ay), (bx - 1, ay + 1), (bx - 1, ay + 2)), ((ax, ay), (ax + 1, ay + 1), (ax + 1, ay + 2))
    if arms == "up":
        arm((bx, ay), (bx - 1, ay - 1), (bx - 2, ay - 2), (bx - 2, ay - 3))
        arm((ax, ay), (ax + 1, ay - 1), (ax + 2, ay - 2), (ax + 2, ay - 3))
        return
    arm(*(((bx, ay), (bx - 1, ay + 1), (bx - 2, ay + 3)) if arms == "flop" else down_l))
    if arms == "wave":
        arm((ax, ay), (ax + 1, ay - 1), (ax + 2, ay - 2), (ax + 2, ay - 3))
    elif arms == "wave2":
        arm((ax, ay), (ax + 1, ay), (ax + 2, ay - 1), (ax + 3, ay - 2))
    elif arms == "flop":
        arm((ax, ay), (ax + 1, ay + 1), (ax + 2, ay + 3))
    elif arms == "eat":
        arm((ax, ay), (ax + 1, ay - 1), (ax, ay - 2))
        if c.pose.get("snack"):
            c.px(ax - 1, ay - 3 + dy, 1, 1, METAL_HI)
    elif arms == "mic":
        arm((ax, ay), (ax + 1, ay), (ax + 2, ay - 1))
        c.px(ax + 2, ay - 3 + dy, 1, 2, MIC_DARK)
        c.px(ax + 1, ay - 5 + dy, 3, 2, MIC_HEAD)
        c.px(ax + 1, ay - 5 + dy, 1, 1, WHITE)
    elif arms == "glass":
        arm((ax, ay), (ax + 1, ay - 1), (17, ay - 1))
        for gx, gy in ((17, 4), (18, 4), (19, 4), (16, 5), (20, 5), (16, 6), (20, 6), (16, 7), (20, 7), (17, 8), (18, 8),
                       (19, 8)):
            c.px(gx, gy + dy, 1, 1, RIM)
        c.px(17, 5 + dy, 3, 3, GLASS)
        c.px(17, 5 + dy, 1, 1, WHITE)
        c.px(17, 9 + dy, 1, max(1, ay - 10), GRIP)
    else:
        arm(*down_r)


def draw_type(p, s, pose, look):
    kind = look["animal"]
    spec = TYPES[kind]
    pal = COLORS.get(look.get("color"))
    if not pal or pal["animal"] != kind:
        pal = COLORS[f"{kind}_copper"]
    c = _Ctx(p, s, pose, pal)
    c.hover = 0
    if spec.get("floats"):                                       # bobs in the air; settles down to sit, drops when splatted
        c.hover = 4 if c.legs == "sit" else 6 if c.legs == "splat" else 2 + int(round(math.sin(c.t * 0.1)))
    if c.legs == "splat":                                        # flopped: the body comes down to meet the feet
        c.by += spec.get("splat", 0)
    dy = c.by + c.hover
    if spec.get("feet_first"):
        spec["feet"](c)
    if kind == "gyro" and c.legs in (0, 2):                      # leans as he rolls
        p.save()
        p.translate(0.5 * s, 0)
    for y, row in spec["sprite"].items():
        for x, ch in enumerate(row):
            if ch != ".":
                c.px(x, y + dy, 1, 1, c.key[ch])
    if not spec.get("feet_first"):
        spec["feet"](c)
    if kind == "tele" and (pose.get("eyes") == "dazed" or pose.get("crack")):   # bad reception
        for k in range(6):
            c.px(4 + (c.t * 7 + k * 5) % 9, 6 + (c.t // 3 + k * 3) % 7 + dy, 1, 1, QColor(220, 230, 240, 120))
    _eyes(c, spec, dy)
    if pose.get("crack"):
        x, y = spec["eyes"][0]
        for i, j in ((-1, -1), (0, 0), (1, 0), (1, 1), (2, 2), (4, -1), (3, 0)):
            c.px(x + i, y + j + dy, 1, 1, CRACK)
    if spec.get("front"):
        spec["front"](c)
    _arms(c, spec, dy)
    if kind == "gyro" and c.legs in (0, 2):
        p.restore()
