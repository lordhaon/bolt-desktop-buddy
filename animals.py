"""
Cute animal sprites for the taskbar pet, drawn in code as pixel art.

draw_animal(p, s, pose, look) has the same pose keys as the original robot renderer, so every caller
(bot.py, visitor.py, tricks.py, delivery.py, the Customize window, the tray icon) keeps working:
  arms  down / up / wave / wave2 / hold / eat / flop / glass / mic   -> front legs (paws)
  legs  0..3 walk frames, "sit" (lying, tail curled round), "splat" (flat pancake)
  eyes  None / "x" / "happy" / "dazed", plus blink, alert (big eyes)
  by    bob offset of everything above the feet
  flame 1..3 flying: tiny flapping wings + a trail of bubbles (or sparkles)
  alert / flash  gills (or ears / throat) glow and flash
  mouth open mouth, crack -> a little bandage, bent -> droopy gills / ears, snack -> a treat in the paw

Grid: 18 x 22 cells facing right (the caller mirrors for left), feet on row 21.
Add an animal: write a spec in ANIMALS (head shape, eyes, decoration, tail) and its colours in COLORS.
"""
import math
from functools import lru_cache

import faces
from PySide6.QtGui import QColor

GLOW = QColor("#fff27a")
GLOW_SOFT = QColor(255, 242, 122, 110)
WHITE = QColor("white")
BUBBLE = QColor("#bfefff")
BUBBLE_HI = QColor("white")
WING = QColor(235, 248, 255, 215)
WING_EDGE = QColor("#9fc7e8")
BANDAGE = QColor("#f2c38b")
BANDAGE_DOT = QColor("#c9935a")
MIC_DARK = QColor("#2b2f36")
MIC_HEAD = QColor("#9aa3ad")
TREAT = QColor("#ff8f6b")

# ---------------------------------------------------------------- colours (keys must be unique across animals)
COLORS = {
    # axolotls: the four classic morphs
    "pink": {"label": "Pink", "animal": "axolotl", "body": "#ffb6cb", "shade": "#f28dab", "belly": "#ffdbe6",
             "gill": "#ff5c8d", "gill_hi": "#ffa0bd", "eye": "#2a1626", "blush": "#ff7fa6", "out": "#6b2f47"},
    "wild": {"label": "Wild", "animal": "axolotl", "body": "#8c8456", "shade": "#686239", "belly": "#b8ae80",
             "gill": "#7a4f7a", "gill_hi": "#a982a8", "eye": "#14120c", "blush": "#b98a6a", "out": "#33301c",
             "spots": "#56502f"},
    "gold": {"label": "Gold", "animal": "axolotl", "body": "#ffd66e", "shade": "#eaa83d", "belly": "#fff0b5",
             "gill": "#ff9a3c", "gill_hi": "#ffc684", "eye": "#8a3a22", "blush": "#ff9c79", "out": "#7a4a14"},
    "leucistic": {"label": "White", "animal": "axolotl", "body": "#fbf4f2", "shade": "#e2d2d6", "belly": "#ffffff",
                  "gill": "#ff6f96", "gill_hi": "#ffaec4", "eye": "#1e2430", "blush": "#ffb6c8", "out": "#6a5560"},
    # bunnies
    "cream": {"label": "Cream", "animal": "bunny", "body": "#fff1dc", "shade": "#ecd2ad", "belly": "#ffffff",
              "gill": "#ffb3c6", "gill_hi": "#ffd3df", "eye": "#2a1d1a", "blush": "#ffb0c0", "out": "#6e5640",
              "nose": "#ff86a6"},
    "gray": {"label": "Gray", "animal": "bunny", "body": "#c9ccd6", "shade": "#9ea3b2", "belly": "#f1f2f6",
             "gill": "#ffb3c6", "gill_hi": "#ffd3df", "eye": "#1d1f29", "blush": "#ffb0c0", "out": "#474b5c",
             "nose": "#ff86a6"},
    "cocoa": {"label": "Cocoa", "animal": "bunny", "body": "#b58463", "shade": "#8d6247", "belly": "#e9cdb4",
              "gill": "#f3a3b5", "gill_hi": "#ffc9d5", "eye": "#1b120d", "blush": "#e8909f", "out": "#4a2e1f",
              "nose": "#ff86a6"},
    # frogs
    "leaf": {"label": "Leaf", "animal": "frog", "body": "#8fdc6a", "shade": "#5fb043", "belly": "#e6f7b8",
             "gill": "#f6ffd1", "gill_hi": "#ffffff", "eye": "#1b2416", "blush": "#ff9ab0", "out": "#2f5a22"},
    "blue": {"label": "Blue", "animal": "frog", "body": "#6cc4ff", "shade": "#3a8fd1", "belly": "#d6f0ff",
             "gill": "#e9f7ff", "gill_hi": "#ffffff", "eye": "#0e1a28", "blush": "#ff9ab0", "out": "#1d4a72",
             "spots": "#2c5f96"},
    "berry": {"label": "Berry", "animal": "frog", "body": "#ff6f7d", "shade": "#d94a5a", "belly": "#ffd2d6",
              "gill": "#fff0f1", "gill_hi": "#ffffff", "eye": "#2a0f14", "blush": "#ffd0d6", "out": "#7a2330",
              "spots": "#3b5bd9"},
}


# ---------------------------------------------------------------- shapes
def _spans_cells(spans):
    cells = set()
    for y, x0, x1 in spans:
        for x in range(x0, x1 + 1):
            cells.add((x, y))
    return cells


@lru_cache(maxsize=256)
def _outlined(cells):
    """(fill cells, outline cells) for a frozenset of cells: the outline is the 4-neighbour ring."""
    ring = set()
    for x, y in cells:
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n not in cells:
                ring.add(n)
    return tuple(sorted(cells)), tuple(sorted(ring))


class Pen:
    def __init__(self, p, s):
        self.p, self.s = p, s

    def px(self, x, y, w=1, h=1, c=WHITE):
        s = self.s
        self.p.fillRect(int(round(x * s)), int(round(y * s)), max(1, int(round(w * s))), max(1, int(round(h * s))), c)

    def blob(self, cells, fill, out, dy=0, skip_outline_below=None):
        f, ring = _outlined(frozenset(cells))
        for x, y in ring:
            if skip_outline_below is None or y <= skip_outline_below:
                self.px(x, y + dy, 1, 1, out)
        for x, y in f:
            self.px(x, y + dy, 1, 1, fill)


def wig(t, speed, phase=0.0, amp=1.0):
    return int(round(math.sin(t * speed + phase) * amp))


# ---------------------------------------------------------------- animal parts
HEAD_ROUND = ((5, 7, 13), (6, 6, 14), (7, 5, 15), (8, 5, 15), (9, 5, 15), (10, 5, 15), (11, 5, 15), (12, 6, 14))
HEAD_FROG = ((6, 5, 15), (7, 4, 16), (8, 4, 16), (9, 4, 16), (10, 4, 16), (11, 4, 16), (12, 5, 15))
BODY = ((13, 7, 13), (14, 6, 14), (15, 6, 14), (16, 6, 14), (17, 6, 14), (18, 7, 13))


def gills(pen, pal, pose, by, t):
    """Three feathery fronds each side of the head. Wiggle, glow when alert, droop when bent."""
    alert, flash, bent = pose.get("alert"), pose.get("flash"), pose.get("bent")
    base, hi = QColor(pal["gill"]), QColor(pal["gill_hi"])
    if alert:
        base, hi = (GLOW, WHITE) if flash else (hi, GLOW)
    speed = 0.45 if (pose.get("flame") or alert) else 0.18
    fronds = (  # root -> tip, left side; the root cells hide under the head
        ((6, 6), (5, 5), (4, 4), (3, 3)),
        ((5, 8), (4, 8), (3, 7), (2, 7), (1, 6)),
        ((5, 10), (4, 10), (3, 10), (2, 11), (1, 11)),
    )
    for side in (-1, 1):
        for i, cells in enumerate(fronds):
            ry = cells[0][1]
            w = wig(t, speed, i * 1.7 + (0 if side < 0 else 0.9))
            last = len(cells) - 1
            for k, (x, y) in enumerate(cells):
                if bent:                                       # droop down instead of up
                    y = ry + k
                    w = 0
                dy = w if k >= last - 1 else 0
                gx = x if side < 0 else 20 - x
                if alert and k == last:
                    pen.px(gx - 1, y + by + dy - 1, 3, 3, GLOW_SOFT)
                pen.px(gx, y + by + dy, 1, 1, base)
                if k % 2 == 1 or k == last:                    # feathery filaments
                    pen.px(gx, y + by + dy - 1, 1, 1, hi)


def ears(pen, pal, pose, by, t):
    """Long bunny ears; one flicks now and then, both droop when bent, inner ear glows when alert."""
    alert, flash, bent = pose.get("alert"), pose.get("flash"), pose.get("bent")
    body, out = QColor(pal["body"]), QColor(pal["out"])
    inner = QColor(pal["gill"])
    if alert:
        inner = GLOW if flash else QColor(pal["gill_hi"])
    flick = (t // 7) % 40 == 0 or (t // 7) % 40 == 1
    for side in (-1, 1):
        if bent:
            cells = {(6, 5), (5, 4), (4, 4), (3, 5), (2, 6), (5, 5), (4, 5), (3, 6)}
            inner_cells = [(4, 5)]
        elif alert:
            cells = {(x, y) for x in (7, 8) for y in range(-2, 6)}
            inner_cells = [(8 if side < 0 else 7, y) for y in range(-1, 5)]
        else:
            tilt = 1 if (flick and side > 0) else 0
            cells = {(x, y) for x in (7, 8) for y in range(1, 6)} | {(7 - tilt, y) for y in (-1, 0)}                 | {(8 - tilt, y) for y in (-1, 0)} | {(7 - tilt, -2)}
            col = 8 if side < 0 else 7
            inner_cells = [(col, y) for y in (2, 3, 4)] + [(col - tilt, 0)]
        if side > 0:
            cells = {(20 - x, y) for x, y in cells}
            inner_cells = [(20 - x, y) for x, y in inner_cells]
        pen.blob(cells, body, out, by)
        for x, y in inner_cells:
            pen.px(x, y + by, 1, 1, inner)


def frog_eyes(pen, pal, pose, by, t):
    """Bulgy eye domes on top of the head."""
    body, out = QColor(pal["body"]), QColor(pal["out"])
    for x0 in (5, 12):
        cells = {(x, y) for x in range(x0, x0 + 4) for y in (4, 5, 6)} | {(x0 + 1, 3), (x0 + 2, 3)}
        pen.blob(cells, body, out, by)


def throat(pen, pal, pose, by, t):
    """Frog throat sac: puffs and glows when alert."""
    if pose.get("alert"):
        c = GLOW if pose.get("flash") else QColor(pal["gill"])
        pen.blob({(x, y) for x in range(8, 13) for y in (12, 13)} | {(9, 14), (10, 14), (11, 14)},
                 c, QColor(pal["out"]), by)


def axolotl_tail(pen, pal, pose, by, t):
    speed = 0.5 if pose.get("flame") else 0.15
    w1, w2 = wig(t, speed, 0, 0.6), wig(t, speed, 0.8, 1.2)
    cells = {(6, 15), (6, 16), (6, 17), (5, 15), (5, 16), (5, 17), (4, 15), (4, 16), (4, 17),
             (3, 15 + w1), (3, 16 + w1), (2, 14 + w1), (2, 15 + w1), (1, 13 + w2), (1, 14 + w2), (0, 12 + w2)}
    pen.blob(cells, QColor(pal["body"]), QColor(pal["out"]), by)
    for x, y in ((4, 15), (3, 15 + w1), (2, 14 + w1), (1, 13 + w2)):   # paler fin along the top
        pen.px(x, y + by, 1, 1, QColor(pal["belly"]))


def curled_tail(pen, pal, pose, by, t):
    """Lying down: the tail lies along the ground and curls up at the tip."""
    w = wig(t, 0.06, 0, 0.6)
    cells = {(6, 19), (6, 20), (5, 20), (4, 20), (3, 20), (2, 20), (1, 19), (1, 18 + w), (2, 17 + w), (3, 17 + w)}
    pen.blob(cells, QColor(pal["body"]), QColor(pal["out"]), 0)
    for x in (3, 4, 5):
        pen.px(x, 20, 1, 1, QColor(pal["belly"]))


def puff_tail(pen, pal, pose, by, t):
    w = wig(t, 0.3, 0, 0.6) if pose.get("flame") else 0
    cells = {(3, 15 + w), (4, 15 + w), (3, 16 + w), (4, 16 + w), (5, 15 + w), (5, 16 + w), (4, 14 + w), (4, 17 + w)}
    pen.blob(cells, QColor(pal["belly"]), QColor(pal["out"]), by)


ANIMALS = {
    "axolotl": {"label": "Axolotl", "head": HEAD_ROUND, "eye_y": 8, "deco_back": gills, "deco_front": None,
                "tail": axolotl_tail, "trail": "sparkles", "nose": False},
    "bunny": {"label": "Bunny", "head": HEAD_ROUND, "eye_y": 8, "deco_back": ears, "deco_front": None,
              "tail": puff_tail, "trail": "sparkles", "nose": True},
    "frog": {"label": "Frog", "head": HEAD_FROG, "eye_y": 4, "deco_back": frog_eyes, "deco_front": throat,
             "tail": None, "trail": "sparkles", "nose": False},
}


BLURBS = {
    "axolotl": "You are an axolotl: pink-ish, smiley, with feathery gills that wiggle when you're happy, "
               "little front paws, and tiny wings for flying. You say 'blub' sometimes.",
    "bunny": "You are a bunny with long floppy ears, a cotton-ball tail, and tiny wings for flying.",
    "frog": "You are a little frog with big bulgy eyes, a puffy throat, and tiny wings for flying. You say 'ribbit' sometimes.",
    "robot": "You are a little robot with rocket boots.",
}


def blurb(animal):
    return BLURBS.get(animal or "axolotl", BLURBS["axolotl"])


# ---------------------------------------------------------------- face
def face(pen, pal, pose, by, spec):
    eye = QColor(pal["eye"])
    eyes = pose.get("eyes")
    alert = pose.get("alert")
    ey = spec["eye_y"] + by
    blush = QColor(pal["blush"])
    if spec is ANIMALS["frog"]:
        return frog_face(pen, pal, pose, by, spec, eye, blush)
    pen.px(6, 10 + by, 1, 1, blush)
    pen.px(14, 10 + by, 1, 1, blush)
    faces.face(pen.px, pose, eye, WHITE, by, (7, 12), spec["eye_y"], (9, 3, 12))
    if spec["nose"]:
        pen.px(10, 10 + by, 1, 1, QColor(pal.get("nose", "#ff86a6")))


def frog_face(pen, pal, pose, by, spec, eye, blush):
    """The frog's eyes sit in white domes on top, so its moods move the pupils and lids instead."""
    eyes, feel = pose.get("eyes"), pose.get("feel") or "content"
    ey = spec["eye_y"] + by
    body = QColor(pal["body"])
    for x0 in (5, 12):                                 # eye whites in the domes
        pen.px(x0, ey, 4, 2, WHITE)
    if eyes == "happy":
        feel = "happy"
    if eyes == "x":
        for ex in (6, 13):
            for dx, dy in ((0, 0), (2, 0), (1, 1), (0, 2), (2, 2)):
                pen.px(ex + dx, ey - 1 + dy, 1, 1, eye)
    elif eyes == "dazed":
        pen.px(6, ey + 1, 2, 1, eye)
        pen.px(13, ey - 1, 2, 3, eye)
    elif pose.get("blink"):
        for x0 in (5, 12):
            pen.px(x0, ey, 4, 1, body)
            pen.px(x0, ey + 1, 4, 1, eye)
    elif feel == "happy":
        for ex in (6, 13):
            pen.px(ex, ey + 1, 1, 1, eye)
            pen.px(ex + 1, ey, 1, 1, eye)
            pen.px(ex + 2, ey + 1, 1, 1, eye)
    elif feel in ("sleepy", "grumpy", "sad"):          # lids come down; pupils low
        for x0 in (5, 12):
            pen.px(x0, ey, 4, 1, body)
        for ex in (6, 13):
            pen.px(ex, ey + 1, 2, 1, eye)
        if feel == "grumpy":
            pen.px(5, ey, 1, 1, eye); pen.px(16 - 1, ey, 1, 1, eye)
    elif feel == "curious" or pose.get("alert"):
        pen.px(6, ey, 2, 2, eye)
        pen.px(13, ey - 1, 2, 3, eye)
        pen.px(13, ey - 1, 1, 1, WHITE)
    else:
        for ex in (6, 13):
            pen.px(ex, ey, 2, 2, eye)
            pen.px(ex, ey, 1, 1, WHITE)
    pen.px(5, 10 + by, 2, 1, blush)
    pen.px(14, 10 + by, 2, 1, blush)
    if pose.get("mouth") or feel == "happy" and not eyes:
        pen.px(7, 10 + by, 7, 2, eye)
        pen.px(9, 11 + by, 3, 1, QColor("#ff7a93"))
    elif feel == "sad" and not eyes:                   # a frown
        pen.px(7, 10 + by, 7, 1, eye)
        pen.px(6, 11 + by, 1, 1, eye)
        pen.px(14, 11 + by, 1, 1, eye)
    elif feel == "grumpy" and not eyes:
        pen.px(6, 11 + by, 9, 1, eye)
    else:
        pen.px(6, 10 + by, 1, 1, eye)
        pen.px(7, 11 + by, 7, 1, eye)
        pen.px(14, 10 + by, 1, 1, eye)


# ---------------------------------------------------------------- limbs
PAW_SPOTS = {
    "down": ((3, 15), (16, 15)),
    "up": ((2, 11), (17, 11)),
    "wave": ((3, 15), (17, 10)),
    "wave2": ((3, 15), (18, 12)),
    "hold": ((3, 15), (16, 14)),
    "eat": ((3, 15), (13, 12)),
    "mic": ((3, 15), (15, 13)),
    "glass": ((3, 15), (16, 12)),
    "flop": ((1, 18), (16, 18)),
}


def paw(pen, pal, x, y, by, flat=False):
    cells = {(x, y), (x + 1, y)} if flat else {(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)}
    pen.blob(cells, QColor(pal["shade"]), QColor(pal["out"]), by)
    pen.px(x, y + (0 if flat else 1) + by, 1, 1, QColor(pal["belly"]))   # toe bean


def front_legs(pen, pal, pose, by, t):
    arms = pose.get("arms", "down")
    (lx, ly), (rx, ry) = PAW_SPOTS.get(arms, PAW_SPOTS["down"])
    flat = arms == "flop"
    paw(pen, pal, lx, ly, by, flat)
    if arms == "glass":                                    # animals search with a magic wand, not a magnifying glass
        for k in range(5):                                 # twig wand, angled up and out
            pen.px(17 + k // 2, 11 - k + by, 1, 1, QColor("#8a5a2b" if k < 4 else "#a8743a"))
        tw = 1 if (t // 4) % 2 else 0                      # twinkling star tip
        gold = QColor("#ffd84a")
        pen.px(19, 5 + by, 1, 1, WHITE)
        pen.px(18, 5 + by, 1, 1, gold)
        pen.px(20, 5 + by, 1, 1, gold)
        pen.px(19, 4 + by, 1, 1, gold)
        pen.px(19, 6 + by, 1, 1, gold)
        if tw:
            pen.px(21, 3 + by, 1, 1, QColor("#ff9be6"))
            pen.px(17, 3 + by, 1, 1, QColor("#b8a4ff"))
        else:
            pen.px(21, 7 + by, 1, 1, QColor("#b8a4ff"))
            pen.px(20, 2 + by, 1, 1, QColor("#ff9be6"))
    if arms == "mic":                                      # a little microphone at the mouth
        pen.px(15, 11 + by, 1, 2, MIC_DARK)
        pen.px(14, 9 + by, 3, 2, MIC_HEAD)
        pen.px(14, 9 + by, 1, 1, WHITE)
        pen.px(14, 11 + by, 3, 1, QColor("#5d646e"))
    paw(pen, pal, rx, ry, by, flat)
    if arms == "eat" and pose.get("snack"):
        pen.px(12, 12 + by, 1, 1, TREAT)


def back_legs(pen, pal, pose, t, flying=False):
    legs = pose.get("legs", 0)
    out, c, toe = QColor(pal["out"]), QColor(pal["shade"]), QColor(pal["belly"])

    def leg(x, lift):
        pen.px(x - 1, 19 - lift, 4, 3, out)
        pen.px(x, 19 - lift, 2, 2, c)
        pen.px(x, 20 - lift, 1, 1, toe)

    if legs == "splat":
        for x in (2, 15):
            pen.px(x - 1, 19, 4, 3, out)
            pen.px(x, 20, 2, 1, c)
        return
    if flying:                                             # little paddling feet
        k = (t // 4) % 2
        leg(7, 1 + k)
        leg(12, 2 - k)
        return
    lift_l = 1 if legs == 2 else 0
    lift_r = 1 if legs == 0 else 0
    leg(7, lift_l)
    leg(12, lift_r)


def wings(pen, pose, by, t):
    """Tiny fairy wings that flap while flying."""
    up = (t // 3) % 2 == 0
    for side in (-1, 1):
        if up:
            cells = [(5, 12), (4, 12), (4, 11), (3, 11), (3, 10), (2, 10), (2, 9), (1, 9), (1, 8), (2, 8), (3, 9)]
        else:
            cells = [(5, 13), (4, 13), (3, 13), (2, 13), (1, 13), (0, 14), (1, 14), (2, 14), (3, 14), (4, 14), (1, 12)]
        if side > 0:
            cells = [(20 - x, y) for x, y in cells]
        f, ring = _outlined(frozenset(cells))
        for x, y in ring:
            pen.px(x, y + by, 1, 1, WING_EDGE)
        for x, y in f:
            pen.px(x, y + by, 1, 1, WING)


def trail(pen, kind, flame, t):
    """Bubbles (or sparkles) drifting down from under the feet while flying."""
    n = 1 + int(flame)
    for i in range(n):
        phase = (t * (0.6 + flame * 0.3) + i * 13) % 32
        y = 22 + int(phase // 8)
        x = (6, 12, 9, 14)[i % 4] + wig(t + i * 7, 0.15, i, 1)
        if kind == "sparkles":
            c = GLOW if (t // 3 + i) % 2 else WHITE
            pen.px(x, y, 1, 1, c)
            if i % 2 == 0:
                pen.px(x - 1, y, 3, 1, QColor(c.red(), c.green(), c.blue(), 120))
                pen.px(x, y - 1, 1, 3, QColor(c.red(), c.green(), c.blue(), 120))
        else:
            if i % 2:                                      # little bubble ring
                pen.px(x, y, 2, 1, BUBBLE)
                pen.px(x - 1, y + 1, 1, 1, BUBBLE)
                pen.px(x + 2, y + 1, 1, 1, BUBBLE)
                pen.px(x, y + 2, 2, 1, BUBBLE)
                pen.px(x, y + 1, 1, 1, BUBBLE_HI)
            else:
                pen.px(x, y, 1, 1, BUBBLE)


# ---------------------------------------------------------------- main
def draw_animal(p, s, pose, look):
    """look: {"animal": "axolotl", "color": "pink"} (already checked by full_look)."""
    spec = ANIMALS.get(look.get("animal"), ANIMALS["axolotl"])
    pal = dict(COLORS.get(look.get("color")) or next(c for c in COLORS.values() if c["animal"] == look.get("animal")))
    pen = Pen(p, s)
    t = pose.get("t", 0)
    by = pose.get("by", 0)
    legs = pose.get("legs", 0)
    flame = pose.get("flame", 0)
    body, out = QColor(pal["body"]), QColor(pal["out"])
    sitting = legs == "sit"

    if flame:
        wings(pen, pose, by, t)
    if spec["tail"] and not sitting:
        spec["tail"](pen, pal, pose, by, t)
    if spec["deco_back"]:
        spec["deco_back"](pen, pal, pose, by, t)

    # body + belly
    pen.blob(_spans_cells(BODY), body, out, by)
    pen.px(8, 14 + by, 5, 4, QColor(pal["belly"]))
    if not sitting and legs != "splat":
        back_legs(pen, pal, pose, t, flying=bool(flame))
    elif legs == "splat":
        back_legs(pen, pal, pose, t)
    if sitting:
        if spec["tail"] is axolotl_tail:
            curled_tail(pen, pal, pose, by, t)
        elif spec["tail"] is puff_tail:
            puff_tail(pen, pal, pose, by, t)
        for x in (6, 13):                                  # toes peeking out
            pen.px(x, 21, 2, 1, QColor(pal["shade"]))

    # head
    pen.blob(_spans_cells(spec["head"]), body, out, by)
    if pal.get("spots"):
        for x, y in ((7, 6), (13, 7), (6, 11), (9, 15), (12, 17), (14, 12)):
            pen.px(x, y + by, 1, 1, QColor(pal["spots"]))
    if spec is ANIMALS["frog"]:
        spec["deco_back"](pen, pal, pose, by, t)          # domes over the head line
    face(pen, pal, pose, by, spec)
    if spec["deco_front"]:
        spec["deco_front"](pen, pal, pose, by, t)
    if pose.get("crack"):                                  # bandage on the head
        pen.px(11, 6 + by, 3, 1, BANDAGE)
        pen.px(12, 6 + by, 1, 1, BANDAGE_DOT)

    front_legs(pen, pal, pose, by, t)
    if flame:
        trail(pen, spec["trail"], flame, t)
