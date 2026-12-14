"""Bolt's face: the eyes and mouth for each of his moods (feelings.py), shared by the robot (bot.py) and the
animals (animals.py). px(x, y, w, h, colour) paints cells on his grid."""
from PySide6.QtGui import QColor

TONGUE = QColor("#ff7a93")


def face(px, pose, eye, white, by, xs, ey, mouth):
    """Bolt's eyes and mouth, for the robot and the animals. xs: the left x of each 2-cell eye; ey: the eyes' top row;
    mouth: (x, width, row) of its middle. Special eyes (x, dazed, happy, a blink, alert) win; otherwise his feel
    (feelings.py) picks the face. Drawn facing right; the caller mirrors it."""
    eyes, feel = pose.get("eyes"), pose.get("feel") or "content"
    mx, mw, my = mouth
    dim = QColor(eye)
    dim.setAlpha(110)
    if eyes == "happy":
        feel = "happy"
    if eyes == "x":
        for ex in xs:
            for dx, dy in ((0, 0), (2, 0), (1, 1), (0, 2), (2, 2)):
                px(ex - (1 if ex == xs[0] else 0) + dx, ey - 1 + dy + by, 1, 1, eye)
        feel = None
    elif eyes == "dazed":
        px(xs[0], ey + 1 + by, 2, 1, eye)                   # one sleepy eye
        px(xs[1], ey - 1 + by, 2, 3, eye)                   # one wide eye
        px(xs[1], ey - 1 + by, 1, 1, white)
        feel = None
    elif pose.get("blink"):
        for ex in xs:
            px(ex, ey + 1 + by, 2, 1, eye)
    elif pose.get("alert"):
        for ex in xs:
            px(ex, ey - 1 + by, 2, 3, eye)
            px(ex, ey - 1 + by, 1, 1, white)
    elif feel == "happy":                                   # ^ ^
        for ex in xs:
            px(ex, ey + by, 2, 1, eye)
            px(ex - 1, ey + 1 + by, 1, 1, eye)
            px(ex + 2, ey + 1 + by, 1, 1, eye)
    elif feel == "sad":                                     # droopy: high at the inside, low at the outside
        px(xs[0] + 1, ey + by, 1, 1, eye)
        px(xs[1], ey + by, 1, 1, eye)
        for ex in xs:
            px(ex, ey + 1 + by, 2, 1, eye)
    elif feel == "sleepy":                                  # half-closed
        for ex in xs:
            px(ex, ey + by, 2, 1, dim)
            px(ex, ey + 1 + by, 2, 1, eye)
    elif feel == "grumpy":                                  # lidded: low at the inside
        px(xs[0], ey + by, 1, 1, eye)
        px(xs[1] + 1, ey + by, 1, 1, eye)
        for ex in xs:
            px(ex, ey + 1 + by, 2, 1, eye)
    elif feel == "curious":                                 # one eye wider
        px(xs[0], ey + by, 2, 2, eye)
        px(xs[0], ey + by, 1, 1, white)
        px(xs[1], ey - 1 + by, 2, 3, eye)
        px(xs[1], ey - 1 + by, 1, 1, white)
    else:                                                   # content: big soft eyes with a sparkle
        for ex in xs:
            px(ex, ey - 1 + by, 2, 3, eye)
            px(ex, ey - 1 + by, 1, 1, white)
    # ---- mouth
    if pose.get("mouth"):                                   # talking or chewing: open
        px(mx, my - 1 + by, mw, 2, eye)
        return
    if feel is None:
        return
    if feel == "happy":                                     # a big open smile
        px(mx - 1, my - 1 + by, 1, 1, eye)
        px(mx, my - 1 + by, mw, 1, TONGUE)
        px(mx, my + by, mw, 1, eye)
        px(mx + mw, my - 1 + by, 1, 1, eye)
    elif feel == "sad":                                     # a small frown
        px(mx - 1, my + by, 1, 1, eye)
        px(mx, my - 1 + by, mw, 1, eye)
        px(mx + mw, my + by, 1, 1, eye)
    elif feel == "grumpy":                                  # flat
        px(mx - 1, my + by, mw + 2, 1, eye)
    elif feel in ("sleepy", "curious"):                     # a little "o"
        px(mx + (mw - 1) // 2, my + by, max(1, mw - 1), 1, eye)
    else:                                                   # content: a small smile
        px(mx - 1, my - 1 + by, 1, 1, eye)
        px(mx, my + by, mw, 1, eye)
        px(mx + mw, my - 1 + by, 1, 1, eye)
