"""
The Scout: a curious little explorer bot. A round lantern head with one big lens, a folding dish ear, a pod body with
a backpack and a stub tail, and backward-bending bird legs. Drawn in code as pixel art on the same 18 x 22 grid, with
the same pose keys as the robot and the animals (see animals.py). A robot in every other way: laser, jets, tech theme.
"""
import math

from PySide6.QtGui import QColor

LABEL = "Scout"
EYE_CELL = (12.5, 7.5)          # middle of the lens, where lasers come from

# keys must be unique across all buddies
COLORS = {
    "scout_teal": {"label": "Teal", "animal": "scout", "body": "#4fc3b0", "shade": "#2f8f88", "hi": "#b8f2e6",
                   "pack": "#8a6fd1", "lens": "#ffd84a"},
    "scout_orange": {"label": "Orange", "animal": "scout", "body": "#ff9e5e", "shade": "#c96a34", "hi": "#ffd9b8",
                     "pack": "#3f6fb5", "lens": "#7df9ff"},
    "scout_moss": {"label": "Moss", "animal": "scout", "body": "#9ccc4f", "shade": "#6a9a2d", "hi": "#dff5b5",
                   "pack": "#c4568a", "lens": "#ffe9a8"},
    "scout_dusk": {"label": "Dusk", "animal": "scout", "body": "#8f9bd8", "shade": "#5f6aa8", "hi": "#d5dbff",
                   "pack": "#d98a3d", "lens": "#8dffb0"},
}
BLURB = ("You are a curious little explorer bot on bird legs, with one big lens for an eye and a dish ear that perks up. "
         "You love investigating things and reporting what you find. ")
WAVE_LINES = ["Ooh, hello!", "New lifeform spotted! Oh, it's you.", "*chirp!*", "Hi! Find anything interesting?",
              "*tilts head*", "Scanning... friend detected!"]

OUT = QColor("#1a1320")
METAL = QColor("#8792a0")
METAL_HI = QColor("#c3cbd6")
WHITE = QColor("white")
ALERT = QColor("#ffd84a")
CRACK = QColor("#e8f0f8")
FLAME_O, FLAME_Y = QColor("#ff8a1f"), QColor("#ffe066")
GRIP = QColor("#8a5a2b")
RIM = QColor("#d9dee6")
GLASS = QColor(170, 220, 255, 120)
MIC_DARK, MIC_HEAD = QColor("#2b2f36"), QColor("#9aa3ad")

HEAD = (  # from row 1, column 4
    "......OMMO..",
    ".....OOOOO..",
    "....OBBBBBO.",
    "..OOBWBBBBBO.",
    "..OBWBBOOOOBO",
    ".OBWBBO....O",
    ".OBBBBO....O",
    ".OBBBBO....O",
    ".OSBBBBOOOOBO",
    "..OSSBBBBBBO",
    "...OOSSSSOO.",
)
BODY = (  # from row 12, column 3
    "..OOOOMMOO...",
    "OOOBBBBBBO...",
    "OPPOBWBBBO...",
    "OPPOBBBBSO...",
    "OPPOSBBSSO...",
    ".OOOOSSSO....",
)
EAR_UP = ("OO...", "OMMO.", "OMHMO", ".OMMO", "..OMO", "...OO")
EAR_REST = (".OO..", "OMMO.", "OMMMO", ".OMMO", "..OMO", "...OO")
EAR_DROOP = (".....", ".....", "..OO.", ".OMMO", "OMMOO", "OOO..")


def draw_scout(p, s, pose, look):
    def px(x, y, w=1, h=1, c=OUT):
        p.fillRect(int(round(x * s)), int(round(y * s)), max(1, int(round(w * s))), max(1, int(round(h * s))), c)

    pal = COLORS.get(look.get("color"), COLORS["scout_teal"])
    key = {"O": OUT, "M": METAL, "H": METAL_HI, "B": QColor(pal["body"]), "S": QColor(pal["shade"]),
           "W": QColor(pal["hi"]), "P": QColor(pal["pack"])}

    def sprite(rows, x0, y0):
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch != ".":
                    px(x0 + x, y0 + y, 1, 1, key[ch])

    t, by = pose.get("t", 0), pose.get("by", 0)
    alert, flash, bent = pose.get("alert"), pose.get("flash"), pose.get("bent")
    eyes, arms, legs = pose.get("eyes"), pose.get("arms", "down"), pose.get("legs", 0)
    lens = ALERT if alert else QColor(pal["lens"])
    flame = pose.get("flame", 0)
    calm = not alert and not eyes and not flame and arms == "down" and legs == 1
    peek = 1 if calm and (t // 45) % 7 == 5 else 0             # now and then he leans in for a closer look
    hx = peek

    # ---- tail
    wag = int(round(math.sin(t * (0.5 if eyes == "happy" else 0.12))))
    for x, y in ((0, 14 + wag), (1, 15), (2, 16)):
        px(x - 1, y + by, 3, 1)
        px(x, y - 1 + by, 1, 3)
    for x, y in ((0, 14 + wag), (1, 15), (2, 16)):
        px(x, y + by, 1, 1, METAL)

    # ---- dish ear, body, head
    sprite(EAR_DROOP if bent else EAR_UP if alert else EAR_REST, 1 + hx, (-1 if alert and not bent else 0) + by)
    if alert and flash and not bent:
        px(2 + hx, by - 1, 1, 1, ALERT)                          # ear tip blinks
    sprite(BODY, 3, 12 + by)
    sprite(HEAD, 4 + hx, 1 + by)
    if alert and flash:
        px(11 + hx, 1 + by, 2, 1, ALERT)                         # lantern cap lights up
    px(9, 14 + by, 1, 1, lens if (t // 15) % 2 else key["W"])    # chest light

    # ---- the lens
    lx, ly = 11 + hx, 6 + by
    px(lx, ly, 4, 3, OUT)
    if eyes == "x":
        for x, y in ((0, 0), (3, 0), (1, 1), (2, 1), (0, 2), (3, 2)):
            px(lx + x, ly + y, 1, 1, lens)
    elif eyes == "happy":                                        # a smiling arc
        for x, y in ((0, 2), (1, 1), (2, 1), (3, 2)):
            px(lx + x, ly + y, 1, 1, lens)
    elif eyes == "dazed":                                        # half shut, drifting glint
        px(lx, ly, 4, 1, key["S"])
        px(lx, ly + 1, 4, 2, lens)
        px(lx + (t // 8) % 4, ly + 1 + (t // 16) % 2, 1, 1, OUT)
    elif pose.get("blink"):
        px(lx, ly, 4, 3, key["S"])
        px(lx, ly + 1, 4, 1, OUT)
    elif not alert and not peek and pose.get("feel") in ("happy", "sad", "sleepy", "grumpy"):
        feel = pose["feel"]
        if feel == "happy":                                      # the smiling arc
            for x, y in ((0, 2), (1, 1), (2, 1), (3, 2)):
                px(lx + x, ly + y, 1, 1, lens)
        elif feel == "sleepy":                                   # shutter half down
            px(lx, ly, 4, 2, key["S"])
            px(lx, ly + 2, 4, 1, lens)
        elif feel == "sad":                                      # shutter down at the outside, glint low
            px(lx, ly, 4, 3, lens)
            px(lx + 2, ly, 2, 1, key["S"])
            px(lx + 3, ly + 1, 1, 1, key["S"])
            px(lx + 1, ly + 2, 1, 1, WHITE)
        else:                                                    # grumpy: shutter down at the inside
            px(lx, ly, 4, 3, lens)
            px(lx, ly, 3, 1, key["S"])
            px(lx, ly + 1, 1, 1, key["S"])
            px(lx + 2, ly + 2, 1, 1, WHITE)
    else:
        px(lx, ly, 4, 3, lens)
        if alert or peek or pose.get("feel") == "curious":       # shutter pulled wide open
            px(lx, ly - 1, 4, 1, lens)
            px(lx, ly + 3, 4, 1, lens)
        px(lx + 1, ly + (0 if alert else 1), 1, 1, WHITE)
    if pose.get("crack"):
        for x, y in ((6, 4), (7, 5), (7, 6), (8, 6), (12, 6), (13, 7), (12, 8)):
            px(x + hx, y + by, 1, 1, CRACK)
    if pose.get("mouth"):                                        # speaker on his cheek
        px(8 + hx, 9 + by, 1, 1, lens)
        px(10 + hx, 10 + by, 2, 1, lens)

    # ---- a thin folding arm (tucked away until he needs it); cells in order, the last one is the claw
    def arm(*cells):
        for x, y in cells:
            px(x - 1, y + by, 3, 1)
            px(x, y - 1 + by, 1, 3)
        for x, y in cells:
            px(x, y + by, 1, 1, METAL)
        x, y = cells[-1]
        px(x, y + by, 1, 1, METAL_HI)

    back_up = ((3, 13), (2, 12), (1, 11))
    if arms == "up":
        arm(*back_up)
        arm((13, 14), (14, 13), (15, 12), (15, 11))
    elif arms == "wave":
        arm((13, 14), (14, 13), (15, 12), (16, 11))
    elif arms == "wave2":
        arm((13, 14), (14, 14), (15, 13), (17, 12), (16, 13))
    elif arms == "hold":
        arm((13, 14), (14, 15))
    elif arms == "eat":
        arm((13, 14), (14, 13), (14, 12), (13, 11))
        if pose.get("snack"):
            px(12, 10 + by, 1, 1, METAL_HI)
    elif arms == "flop":
        arm((13, 15), (14, 16), (14, 17))
        arm((2, 17), (1, 18))
    elif arms == "mic":
        arm((13, 14), (14, 13), (15, 13))
        px(15, 11 + by, 1, 2, MIC_DARK)
        px(14, 9 + by, 3, 2, MIC_HEAD)
        px(14, 9 + by, 1, 1, WHITE)
    elif arms == "glass":
        arm((13, 14), (14, 13), (15, 13))
        px(17, 10 + by, 1, 3, GRIP)
        for gx, gy in ((17, 5), (18, 5), (19, 5), (16, 6), (20, 6), (16, 7), (20, 7),
                       (16, 8), (20, 8), (17, 9), (18, 9), (19, 9)):
            px(gx, gy + by, 1, 1, RIM)
        px(17, 6 + by, 3, 3, GLASS)
        px(17, 6 + by, 1, 1, WHITE)

    # ---- bird legs
    def seg(x, y):
        px(x - 1, y, 3, 1)
        px(x, y, 1, 1, METAL)

    def foot(x, y, toe=True):
        px(x - 1, y, 5, 1)
        px(x, y, 3, 1, METAL)
        if toe:
            px(x + 1, y, 1, 1, OUT)                              # gap between the two toes

    if legs == "splat":
        foot(1, 20)
        foot(14, 20)
        px(4, 19, 10, 1)
        return
    if legs == "sit":                                            # knees folded up under him
        for x in (5, 10):
            px(x - 1, 18 + by, 4, 1)
            px(x, 18 + by, 2, 1, METAL)
            foot(x, 19 + by)
        return

    def leg(hip, knee, shin, toes, lift):
        seg(hip, 18)
        seg(knee, 19)
        if lift:
            foot(toes, 20)
            return
        seg(shin, 20)
        foot(toes, 21)

    if flame:                                                    # legs trail behind, jets in the feet
        for x in (5, 10):
            leg(x, x - 1, x, x - 1, False)
            fl = flame + (1 if (t // 2) % 2 else 0)
            px(x - 1, 22, 3, 1, FLAME_O)
            px(x, 23, 1, fl, FLAME_O)
            px(x, 22, 1, max(1, fl - 1), FLAME_Y)
        px(4, 17 + by, 1, 1 + flame, FLAME_O)                    # backpack jet
        return
    if legs == 0:                                                # strutting: long stride, one foot up
        leg(5, 4, 3, 2, False)
        leg(10, 10, 11, 11, True)
    elif legs == 2:
        leg(6, 5, 5, 5, True)
        leg(10, 9, 10, 10, False)
    else:
        tap = eyes == "happy" and (t // 5) % 2                   # happy toe tapping
        leg(5, 4, 5, 4, False)
        leg(10, 9, 10, 9, tap)
