"""Cinder: an original buddy for Bolt (a skin plugin). Put this file in Menu → Skills → Add a plugin, then
pick Cinder in Customize. Draw it differently by changing ROWS (one letter per cell, see KEYS) and PALETTES."""
import math
import sys
KIND = "cinder"
LABEL = "Cinder"
SIDE = "animal"
BLURB = "You are Cinder, a chubby little lava newt with glowing spots and a candle-wick curl on your head. You're warm, cheerful and a bit of a show-off, and you love cozy things. "
NAME = f"{LABEL} (buddy)"
DESCRIPTION = 'A chubby lava newt with glowing spots and a little flame on its wick. Coal and Ash colours.'
VERSION = "1.0.0"
AUTHOR = "Custom buddy"
NEEDS = "2.2.0"
PRIORITY = 90
ROWS = {1: '........AA........',
 2: '........A.........',
 3: '........O.........',
 4: '.....HHHHHHHH.....',
 5: '....HBBBBBBBBB....',
 6: '...HBBBBBBBBBBB...',
 7: '...BBWEBBBBWEBB...',
 8: '...BBEEBBBBEEBB...',
 9: '...BBBBBBBBBBBB...',
 10: '...SCBBBBBBBBCS...',
 11: '....SSBBBBBBSS....',
 12: '....BBHHHHHHBB....',
 13: '...BABHHHHHHBAB...',
 14: '...BBBHHHHHHBBB.S.',
 15: '...BABHHHHHHBAB.S.',
 16: '...BBBHHHHHHBBB.S.',
 17: '...SBBBHHHHBBBSSS.',
 18: '....SBBBBBBBBS....',
 19: '.....SSSSSSSS.....',
 20: '.....FF....FF.....',
 21: '.....FF....FF.....'}
PALETTES = {'coal': {'label': 'Coal',
          'body': '#4a4350',
          'shade': '#2e2933',
          'hi': '#6e6477',
          'accent': '#ff8a2a',
          'eye': '#ffd166',
          'cheek': '#ff7a4a',
          'out': '#17121c',
          'mouth': '#2a1a1a',
          'feet': '#2e2933',
          'glow': '#ff9b3d'},
 'ash': {'label': 'Ash',
         'body': '#b9b4c4',
         'shade': '#8a8497',
         'hi': '#e4e0ea',
         'accent': '#5ce1e6',
         'eye': '#2b6f9e',
         'cheek': '#9fd8e6',
         'out': '#3b3547',
         'mouth': '#3b3547',
         'feet': '#8a8497',
         'glow': '#7ff3f7'}}
FLOATS = False
SHADOW = True
GLOW_WHEN_ALERT = True
MOUTH = (7, 10, 4)              # where the mouth opens when it talks: x, y, width (in cells)
ARM_SPOTS = {'down': ((1, 13), (15, 12)), 'up': ((1, 10), (15, 9)), 'wave': ((1, 13), (16, 9)), 'wave2': ((1, 13), (16, 11)), 'hold': ((2, 15), (13, 15)), 'eat': ((2, 15), (13, 12)), 'mic': ((1, 13), (15, 12)), 'glass': ((1, 13), (15, 12)), 'flop': ((1, 17), (15, 17))}
POSE_ROWS = {}
def extra(pen, pal, pose, dy, name):
    t = int(pose.get("t", 0) or 0)
    pen.px(8 + (t // 6) % 2, 1 + dy, 1, 1, "#ffffff" if (t // 4) % 3 == 0 else pal["accent"])   # the wick flickers
    if pose.get("crack"):
        pen.px(7, 5 + dy, 3, 1, pal["out"])

COLORS = {f"{KIND}_{k}": dict(v, animal=KIND, gill=v.get("hi", v["body"]), gill_hi="#ffffff", belly=v.get("hi", v["body"]),
                              blush=v.get("cheek", "#ff9fb0"))
          for k, v in PALETTES.items()}
DEFAULT_COLOR = next(iter(COLORS))
GRID_W, GRID_H, FEET_ROW = 18, 22, 21
WHITE, TONGUE, WAND, STAR = "#ffffff", "#ff86b0", "#8a5a2b", "#ffd84a"
MIC_DARK, MIC_HEAD = "#2b2f36", "#9aa3ad"
KEYS = {"B": "body", "S": "shade", "H": "hi", "A": "accent", "E": "eye", "W": "white", "M": "mouth", "C": "cheek",
        "F": "feet", "O": "out"}


def _q(c):
    from PySide6.QtGui import QColor
    return QColor(*c) if isinstance(c, tuple) else QColor(c)


class Pen:
    """Fills grid cells: px(x, y, w, h, colour) with x, y in cells (fractions are fine)."""
    def __init__(self, p, s):
        self.p, self.s = p, s

    def px(self, x, y, w=1, h=1, c=WHITE):
        s = self.s
        self.p.fillRect(int(round(x * s)), int(round(y * s)), max(1, int(round(w * s))), max(1, int(round(h * s))),
                        c if not isinstance(c, (str, tuple)) else _q(c))


def parse(rows):
    """ROWS -> {(x, y): letter}. Unknown letters are treated as body, so a typo shows up rather than vanishing."""
    out = {}
    for y, row in (rows or {}).items():
        for x, ch in enumerate(str(row)):
            if ch not in ". ":
                out[(x, int(y))] = ch if ch in KEYS else "B"
    return out


def ring(cells):
    """The 4-neighbour ring round a set of cells: the automatic outline."""
    r = set()
    for x, y in cells:
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n not in cells:
                r.add(n)
    return r


def _groups(cells, letters):
    """Connected groups of the given letters (each eye, the mouth), left to right."""
    todo = {c for c, ch in cells.items() if ch in letters}
    out = []
    while todo:
        stack, g = [todo.pop()], set()
        while stack:
            c = stack.pop()
            g.add(c)
            for n in ((c[0] + 1, c[1]), (c[0] - 1, c[1]), (c[0], c[1] + 1), (c[0], c[1] - 1)):
                if n in todo:
                    todo.discard(n)
                    stack.append(n)
        out.append(g)
    return sorted(out, key=lambda g: min(x for x, _ in g))


def pose_name(pose):
    legs, eyes = pose.get("legs", 1), pose.get("eyes")
    if legs == "splat":
        return "splat"
    if legs == "sit":
        return "sit"
    if pose.get("flame"):
        return "fly"
    if pose.get("crack") or pose.get("bent"):
        return "hurt"
    if pose.get("alert"):
        return "alert"
    if eyes == "happy":
        return "happy"
    if pose.get("mouth"):
        return "talk"
    if pose.get("blink"):
        return "blink"
    if isinstance(legs, int) and legs != 1:
        return f"walk{legs}"
    return "idle"


def _colour(pal, letter):
    k = KEYS[letter]
    if k == "white":
        return WHITE
    if k == "feet":
        return pal.get("feet") or pal["shade"]
    if k == "cheek":
        return pal.get("cheek") or pal["body"]
    return pal[k]


def _picture(pose, name):
    rows = dict(ROWS)
    rows.update(POSE_ROWS.get(name) or {})
    if name.startswith("walk") and name != "walk1":
        rows.update(POSE_ROWS.get("walk") or {})
    cells = parse(rows)
    legs = pose.get("legs", 1)
    feet = {c for c, ch in cells.items() if ch == "F"}
    if FLOATS or legs in ("sit", "splat") or pose.get("flame"):
        for c in feet:                              # floating, sitting or flying: no feet
            cells.pop(c, None)
    elif isinstance(legs, int) and legs in (0, 2) and feet:
        mid = (min(x for x, _ in feet) + max(x for x, _ in feet)) / 2
        lift = {c for c in feet if (c[0] < mid) == (legs == 0)}      # one foot up, then the other
        for c in lift:
            cells.pop(c, None)
        for x, y in lift:
            cells[(x, y - 1)] = "F"
    return cells


def _eyes(pen, pal, pose, cells, dy):
    kind = pose.get("eyes")
    feel = None if (kind or pose.get("blink") or pose.get("alert")) else (pose.get("feel") or "content")
    if feel:
        return _feel_eyes(pen, pal, cells, dy, feel)
    if not kind and not pose.get("blink"):
        return
    eye = _q(pal["out"])
    for n, g in enumerate(_groups(cells, "EWP")):
        if not any(cells[c] == "E" for c in g):
            continue
        xs, ys = [x for x, _ in g], [y for _, y in g]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        for x, y in g:                               # paint the open eye over with body, then draw the new one
            pen.px(x, y + dy, 1, 1, _q(pal["body"]))
        w = x1 - x0 + 1
        if kind == "x":
            for i in range(max(w, y1 - y0 + 1)):
                pen.px(x0 + min(i, w - 1), y0 + i + dy, 1, 1, eye)
                pen.px(x1 - min(i, w - 1), y0 + i + dy, 1, 1, eye)
        elif kind == "happy":                        # an upside-down U
            pen.px(x0, y1 + dy, 1, 1, eye)
            pen.px(x1, y1 + dy, 1, 1, eye)
            pen.px(x0 + (1 if w > 2 else 0), y1 - 1 + dy, max(1, w - 2) if w > 2 else w, 1, eye)
        elif kind == "dazed" and n == 1:             # one eye stays open, staring
            for x, y in g:
                pen.px(x, y + dy, 1, 1, _q(_colour(pal, cells[(x, y)])))
        else:                                        # blink, or the other dazed eye: a line
            pen.px(x0, y1 + dy, w, 1, eye)


def _feel_eyes(pen, pal, cells, dy, feel):
    """His mood (Bolt's feelings.py): bigger eyes, and a shape for each feel. Nothing extreme."""
    fill, line, white = _q(pal["eye"]), _q(pal["out"]), _q("#ffffff")
    dim = _q(pal["eye"])
    dim.setAlpha(110)
    groups = [g for g in _groups(cells, "EWP") if any(cells[c] == "E" for c in g)]
    for n, g in enumerate(groups):
        xs, ys = [x for x, _ in g], [y for _, y in g]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        inner_left = n > 0                           # the second eye's inside is on its left
        if feel == "content" or (feel == "curious" and n > 0):
            for x in range(x0, x1 + 1):              # a row taller, with a sparkle
                pen.px(x, y0 - 1 + dy, 1, 1, fill)
            for x, y in g:
                pen.px(x, y + dy, 1, 1, fill)
            pen.px(x0, y0 - 1 + dy, 1, 1, white)
            continue
        if feel == "curious":
            continue                                 # the first eye stays as drawn
        for x, y in g:                               # paint the open eye over with body, then draw the new one
            pen.px(x, y + dy, 1, 1, _q(pal["body"]))
        w = x1 - x0 + 1
        if feel == "happy":                          # ^
            pen.px(x0, y0 + dy, w, 1, line)
            pen.px(x0 - 1, y1 + dy, 1, 1, line)
            pen.px(x1 + 1, y1 + dy, 1, 1, line)
        elif feel == "sleepy":                       # half-closed
            pen.px(x0, y0 + dy, w, 1, dim)
            pen.px(x0, y1 + dy, w, 1, fill)
        else:                                        # sad: high at the inside; grumpy: low at the inside
            high_left = (feel == "sad") == inner_left
            pen.px(x0 if high_left else x1, y0 + dy, 1, 1, fill)
            pen.px(x0, y1 + dy, w, 1, fill)


def _mouth(pen, pal, pose, cells, dy):
    x, y, w = MOUTH
    if pose.get("mouth"):
        pen.px(x, y + dy, w, 2, pal["mouth"])
        pen.px(x + w // 2 - 1, y + 1 + dy, 2, 1, TONGUE)
        return
    if pose.get("eyes") and pose.get("eyes") != "happy":
        return
    feel = "happy" if pose.get("eyes") == "happy" else (pose.get("feel") or "content")
    line = _q(pal["out"])
    mx, mw, my = x + 1, max(1, w - 2), y + dy
    if feel == "happy":                              # a big open smile
        pen.px(mx - 1, my - 1, 1, 1, line)
        pen.px(mx, my - 1, mw, 1, TONGUE)
        pen.px(mx, my, mw, 1, line)
        pen.px(mx + mw, my - 1, 1, 1, line)
    elif feel == "sad":                              # a small frown
        pen.px(mx - 1, my, 1, 1, line)
        pen.px(mx, my - 1, mw, 1, line)
        pen.px(mx + mw, my, 1, 1, line)
    elif feel == "grumpy":
        pen.px(mx - 1, my, mw + 2, 1, line)
    elif feel in ("sleepy", "curious"):
        pen.px(mx, my, mw, 1, line)
    else:                                            # a small smile
        pen.px(mx - 1, my - 1, 1, 1, line)
        pen.px(mx, my, mw, 1, line)
        pen.px(mx + mw, my - 1, 1, 1, line)


def _arm(pen, pal, x, y, flat=False):
    cells = {(x, y), (x + 1, y)} if flat else {(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)}
    for c in ring(cells):
        pen.px(c[0], c[1], 1, 1, _q(pal["out"]))
    for c in cells:
        pen.px(c[0], c[1], 1, 1, _q(pal["body"]))
    pen.px(x, y + (0 if flat else 1), 2, 1, _q(pal["shade"]))


def _arms(pen, pal, pose, dy, t):
    if not ARM_SPOTS:
        return
    arms = pose.get("arms", "down")
    spots = ARM_SPOTS.get(arms) or ARM_SPOTS.get("down")
    if not spots:
        return
    (lx, ly), (rx, ry) = spots
    flat = arms == "flop"
    drift = int(round(math.sin(t * 0.11 + 1.3))) if (FLOATS and arms == "down") else 0
    _arm(pen, pal, lx, ly + dy + drift, flat)
    if arms == "glass":                              # searching: a little wand (animal) or a magnifier (robot)
        for k in range(5):
            pen.px(rx + 1 + k // 2, ry - 1 - k + dy, 1, 1, _q(WAND))
        sx, sy = rx + 3, ry - 7 + dy
        pen.px(sx, sy, 1, 1, _q(WHITE))
        for ax, ay in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            pen.px(sx + ax, sy + ay, 1, 1, _q(STAR))
    if arms == "mic":
        pen.px(rx + 1, ry - 2 + dy, 1, 2, _q(MIC_DARK))
        pen.px(rx, ry - 4 + dy, 3, 2, _q(MIC_HEAD))
    _arm(pen, pal, rx, ry + dy - drift, flat)
    if arms == "eat" and pose.get("snack"):
        pen.px(rx - 1, ry + dy, 1, 1, _q("#ff8f6b"))


def _sparkles(pen, pal, flame, t, bottom):
    for i in range(1 + int(flame)):
        phase = (t * (0.6 + flame * 0.3) + i * 13) % 32
        y = bottom + 2 + int(phase // 8)
        x = (6, 12, 9, 14)[i % 4] + int(round(math.sin((t + i * 7) * 0.15 + i)))
        pen.px(x, y, 1, 1, _q(pal["accent"] if (t // 3 + i) % 2 else WHITE))


def draw_buddy(p, s, pose, look):
    """Bolt's draw call for this buddy: p is a QPainter at the grid's top-left, s the size of one cell in pixels."""
    pal = COLORS.get((look or {}).get("color")) or COLORS[DEFAULT_COLOR]
    pose = dict(pose or {})
    if pose.get("legs") == "splat":                  # crashed: squashed flat, from the bottom middle
        p.save()
        p.translate(9 * s, (FEET_ROW + 1) * s)
        p.scale(1.25, 0.6)
        p.translate(-9 * s, -(FEET_ROW + 1) * s)
        _draw(p, s, pose, pal, "splat")
        p.restore()
        return
    _draw(p, s, pose, pal, pose_name(pose))


def _draw(p, s, pose, pal, name):
    pen = Pen(p, s)
    t = pose.get("t", 0) or 0
    flame = pose.get("flame", 0) or 0
    legs = pose.get("legs", 1)
    cells = _picture(pose, name)
    if not cells:
        return
    by = pose.get("by", 0) or 0
    bob = int(round(math.sin(t * 0.1))) if (FLOATS and legs not in ("sit", "splat")) else 0
    dy = by + bob - (1 if flame else 0) - (1 if FLOATS and not flame and legs not in ("sit", "splat") else 0)
    if not FLOATS and legs == "sit":                 # no feet when sitting: sit down on the ground instead
        bottom = max(y for _, y in cells)
        dy = FEET_ROW - bottom
    shape = set(cells)
    edge = ring(shape)
    bottom = max(y for _, y in shape)
    if SHADOW and not flame:
        w = max(4, (max(x for x, _ in shape) - min(x for x, _ in shape)) // 2 + (1 - bob))
        pen.px(9 - w / 2, FEET_ROW + 0.4, w, 0.6, _q((20, 10, 40, 55)))
    if GLOW_WHEN_ALERT and pose.get("alert"):
        g = _q(pal.get("glow") or pal["hi"])
        g.setAlpha(160 if pose.get("flash") else 100)
        for x, y in ring(shape | edge) - shape - edge:
            pen.px(x, y + dy, 1, 1, g)
    out = _q(pal["out"])
    for x, y in edge:
        pen.px(x, y + dy, 1, 1, out)
    for (x, y), ch in cells.items():
        pen.px(x, y + dy, 1, 1, _q(_colour(pal, ch)))
    _eyes(pen, pal, pose, cells, dy)
    _mouth(pen, pal, pose, cells, dy)
    _arms(pen, pal, pose, dy, t)
    if flame:
        _sparkles(pen, pal, flame, t, bottom + dy)
    try:
        extra(pen, pal, pose, dy, name)
    except Exception as e:                           # your own extra drawing can't break Bolt's
        print(f"{KIND}: extra() failed: {e}")


# ----------------------------------------------------------------------------------------------- registering with Bolt
_state = {}                       # what on_load added, so on_unload takes exactly that out


def _bolt(ctx):
    """bot.py's module (it's __main__ when Bolt runs), if it has the look tables this expects."""
    need = ("ANIMAL_NAMES", "PARTS", "ALL_COLORS", "PART_FILTER", "full_look", "draw_robot")
    for n in (type(getattr(ctx, "bot", None)).__module__, "__main__", "bot"):
        m = sys.modules.get(n)
        if m is not None and all(hasattr(m, a) for a in need):
            return m
    return None


def _animals(m):
    a = getattr(m, "animallib", None) or sys.modules.get("animals")
    ok = a is not None and callable(getattr(a, "draw_animal", None)) and isinstance(getattr(a, "COLORS", None), dict)
    return a if ok else None


def _kinds():
    k = sys.modules.get("kinds")
    return k if k is not None and isinstance(getattr(k, "ROBOT_KINDS", None), tuple) else None


def problem(m, a):
    """Why this can't be added (None if it can)."""
    try:
        if not KIND.isidentifier() or KIND != KIND.lower():
            return f"KIND {KIND!r} should be lowercase letters, numbers and _"
        if not COLORS:
            return "PALETTES is empty"
        for k, v in PALETTES.items():
            missing = [x for x in ("label", "body", "shade", "hi", "accent", "eye", "out") if x not in v]
            if missing:
                return f"the {k!r} colour in PALETTES is missing {', '.join(missing)}"
        if not parse(ROWS):
            return "ROWS is empty"
        if not isinstance(m.ANIMAL_NAMES, dict) or not isinstance(m.ALL_COLORS, dict) or not isinstance(m.PART_FILTER, dict):
            return "Bolt's look tables aren't what this expects"
        if not isinstance(m.PARTS.get("animal"), dict) or not isinstance(m.PARTS.get("color"), dict):
            return "Bolt's PARTS has no animal / color lists"
        if "color" not in (m.PART_FILTER.get("axolotl") or next(iter(m.PART_FILTER.values()))):
            return "Bolt's PART_FILTER has no colour lists"
        if a is None:
            return "animals.py's draw_animal isn't there"
        if SIDE == "robot" and _kinds() is None:
            return "kinds.ROBOT_KINDS isn't there (try SIDE = \"animal\")"
        if KIND in m.ANIMAL_NAMES and not _state:
            return f"Bolt (or another plugin) already has a buddy called {KIND!r}: pick another KIND"
        if any(k in m.ALL_COLORS for k in COLORS) and not _state:
            return "another buddy already uses these colour names"
    except Exception as e:
        return f"{type(e).__name__}: {e}"
    return None


def _wrapped_draw(original, *args, **kw):
    """Around animals.draw_animal(p, s, pose, look): this buddy is drawn here, everything else as usual."""
    look = args[3] if len(args) > 3 else kw.get("look")
    if isinstance(look, dict) and look.get("animal") == KIND:
        return draw_buddy(args[0], args[1], args[2] if len(args) > 2 else kw.get("pose", {}), look)
    return original(*args, **kw)


def register(m, a):
    sample = m.PART_FILTER.get("axolotl") or next(iter(m.PART_FILTER.values()))
    m.ANIMAL_NAMES[KIND] = LABEL
    if m.PARTS["animal"] is not m.ANIMAL_NAMES:
        m.PARTS["animal"][KIND] = LABEL
    for k, v in COLORS.items():
        m.ALL_COLORS[k] = dict(v)
        m.PARTS["color"][k] = v["label"]
        a.COLORS[k] = dict(v)               # a safety net: if the wrap were ever skipped, nothing crashes
    m.PART_FILTER[KIND] = {part: (list(COLORS) if part == "color" else []) for part in sample}
    if isinstance(getattr(a, "BLURBS", None), dict):
        a.BLURBS[KIND] = BLURB
    k = _kinds()
    if SIDE == "robot" and k is not None and KIND not in k.ROBOT_KINDS:
        k.ROBOT_KINDS = k.ROBOT_KINDS + (KIND,)
    return {"m": m, "a": a}


def unregister(m, a):
    m.ANIMAL_NAMES.pop(KIND, None)
    m.PARTS.get("animal", {}).pop(KIND, None)
    for k in COLORS:
        m.ALL_COLORS.pop(k, None)
        m.PARTS.get("color", {}).pop(k, None)
        a.COLORS.pop(k, None)
    m.PART_FILTER.pop(KIND, None)
    if isinstance(getattr(a, "BLURBS", None), dict):
        a.BLURBS.pop(KIND, None)
    k = _kinds()
    if k is not None and KIND in k.ROBOT_KINDS:
        k.ROBOT_KINDS = tuple(x for x in k.ROBOT_KINDS if x != KIND)


def _refresh(ctx, m):
    """Bolt read your look (and may have built the Customize window) before this plugin loaded: catch them up."""
    bot = getattr(ctx, "bot", None)
    if bot is None:
        return
    cust = getattr(bot, "customizer", None)
    try:
        if cust is not None and not cust.isVisible():
            cust.deleteLater()                      # rebuilt next time it's opened
            bot.customizer = None
    except Exception as e:
        print(f"{KIND}: couldn't refresh Customize:", e)
    try:
        want = m.full_look((getattr(bot, "cfg", {}) or {}).get("look"))
        have = getattr(bot, "look", None)
        if isinstance(have, dict) and (want.get("animal") == KIND or have.get("animal") == KIND) and want != have:
            bot.look = want
            tray, icon = getattr(bot, "tray", None), getattr(m, "robot_icon", None)
            if tray is not None and callable(icon):
                tray.setIcon(icon(bot.look))
            for fn in ("apply_theme", "update"):
                if callable(getattr(bot, fn, None)):
                    getattr(bot, fn)()
    except Exception as e:
        print(f"{KIND}: couldn't update the look:", e)


def on_load(ctx):
    """Bolt started (or reloaded) the plugin: add the buddy."""
    m = _bolt(ctx)
    a = _animals(m) if m else None
    why = "Bolt's look tables weren't found" if m is None else problem(m, a)
    if why:
        print(f"{KIND}: not added ({why}). Bolt is unchanged.")
        _state.clear()
        return
    try:
        ctx.call_ui(lambda: _state.update(register(m, a)))
        ctx.wrap("draw_animal", _wrapped_draw, target=a)
        ctx.call_ui(lambda: _refresh(ctx, m))
    except Exception as e:
        print(f"{KIND}: couldn't add the buddy:", e)
        try:
            ctx.call_ui(lambda: unregister(m, a))
        except Exception:
            pass
        _state.clear()


def on_unload(ctx=None):
    """Turned off, removed, reloaded or Bolt quitting: take the buddy out again (Bolt removes the draw hook itself)."""
    m, a = _state.get("m"), _state.get("a")
    _state.clear()
    if m is None:
        return
    try:
        unregister(m, a)
        if ctx is not None:
            _refresh(ctx, m)
    except Exception as e:
        print(f"{KIND}: couldn't clean up:", e)
