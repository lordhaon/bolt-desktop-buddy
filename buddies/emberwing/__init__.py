"""
Emberwing: an original dragon buddy for Bolt, with a Dragonfire theme and fire powers. A plugin (a folder): zip the
emberwing folder and add it in Menu → Skills → Add a plugin, then pick Emberwing in Customize.

- He's drawn in code with pixelfx's painter (src/dragon.js) and baked into art/ by src/bake.mjs. His powers are pixelfx's
  fire effects, recoloured and baked into effects/ by the same script. pixelfx: https://github.com/patch-gg/pixelfx by Patch
  and Hugo Duprez, MIT License (effects/LICENSE-pixelfx.txt).
- The Dragonfire theme: ember panels with lava rock and rising sparks, a dragon's-lair app menu and fiery portals. "Match
  buddy" picks it while he's your buddy, or pick it yourself in Customize.
- Powers: say "breathe fire", "fireball", "fire ring", "fire tornado", "meteor", "power up", "flame pillar" or "fire portal"
  ("what are your powers?" lists them). He shows off now and then by himself, too (Menu → Skills → Emberwing to turn it off).
"""
import json
import math
import random
import re
import sys
from pathlib import Path

KIND = "emberwing"
LABEL = "Emberwing"
NAME = "Emberwing (dragon buddy)"
DESCRIPTION = "An original fire dragon buddy with a Dragonfire theme and fire powers. Drawn with pixelfx."
VERSION = "1.1.0"
AUTHOR = "Custom buddy"
NEEDS = "2.5.0"
PRIORITY = 85
ICON = "🐉"
BLURB = ("You are Emberwing, a small, stout dragon with obsidian scales, curved horns, glowing lava seams down your belly and a "
         "spiked club of a tail. You're proud, warm-hearted and a little dramatic, you love treasure, cozy heat and showing off "
         "your fire, and you'd never burn anything you shouldn't. ")
EXAMPLES = ["breathe fire", "fireball", "fire ring", "fire tornado", "what are your powers?"]
SETTINGS = [{"key": "show_off", "label": "Shows off a power now and then", "type": "check", "default": True}]

HERE = Path(__file__).resolve().parent
ART = json.loads((HERE / "art" / "art.json").read_text(encoding="utf-8"))
FEET_ROW = 21
WHITE, WAND, STAR, MIC_DARK, MIC_HEAD = "#ffffff", "#8a5a2b", "#ffd84a", "#2b2f36", "#9aa3ad"
ARM_SPOTS = {"down": None, "up": ((5, 10), (13, 10)), "wave": (None, (14, 9)), "wave2": (None, (14, 11)),
             "hold": ((7, 15), (11, 15)), "eat": (None, (13, 11)), "mic": (None, (13, 12)), "glass": (None, (13, 13)),
             "flop": ((4, 18), (14, 18))}       # None: his paws stay tucked in, as baked
COLORS = {f"{KIND}_{k}": dict(v, animal=KIND, gill=v["hi"], gill_hi="#ffffff", belly=v["accent"], blush=v["cheek"])
          for k, v in ART["palettes"].items()}
DEFAULT_COLOR = next(iter(COLORS))

# ---------------------------------------------------------------------------------------------------------- powers
POWERS = {   # his effect (effects/<name>.png) -> (what you say, how long a looping one goes on, what he says, his pose)
    "breath": (r"breathe? (?:some )?fire|fire ?breath|flame ?breath|roar", 2.4, ["RAWRRR!", "Hhhhhhaaaa!", "Toasty!"], "talk"),
    "fireball": (r"fire ?ball|throw (?:a )?fire", None, ["Fireball!", "Catch!", "Fwoosh!"], "talk"),
    "ring": (r"fire ?ring|ring of fire", None, ["Ring of fire!", "Stand back!"], "wave"),
    "tornado": (r"fire ?tornado|firenado|tornado", 3.0, ["Spinning up!", "Whirlwind of flame!"], "wave"),
    "meteor": (r"meteor|comet", None, ["Incoming!", "Look up!"], "alert"),
    "blaze": (r"power ?up|blaze|light (?:yourself )?up|heat up|get hot", 3.0, ["Feel the heat!", "Fully stoked!"], "wave"),
    "pillar": (r"(?:flame|fire) ?pillar|pillar of (?:fire|flame)|eruption|erupt", 2.4, ["Eruption!", "Pillar of flame!"], "up"),
    "portal": (r"fire ?portal|open (?:a )?portal|portal", 2.6, ["Through the flames!", "A door of fire!"], "wave"),
}
PATTERN = re.compile(r"^(?:(?:hey )?(?:emberwing,? )?(?:can you |please |do (?:a |the |your )?|use (?:your )?)?)?(?:"
                     + "|".join(f"(?P<{k}>{v[0]})" for k, v in POWERS.items())
                     + r"|(?P<list>(?:what are )?(?:your |his )?(?:dragon |fire )?powers|what can you do,? dragon))[.!?]*$", re.I)
# when he's your buddy, Bolt's own effects play as fire instead (effects/, baked by src/bake.mjs): a blaze for an alert's
# zap, a fire portal for a new look, a ring of fire for a ticked reminder, and fire-coloured versions of the rest
FIERY = {"zap": "blaze", "poof": "portal", "sparkle": "ring", "confetti": "confetti", "hearts": "hearts", "sleep": "sleep",
         "alert": "alert", "dizzy": "dizzy", "halo": "halo"}

_state = {}


def _is_me(bot):
    return (getattr(bot, "look", None) or {}).get("animal") == KIND


def run(text, m, ctx):
    if not _is_me(ctx.bot):
        return "Only Emberwing has fire powers. Pick him in Customize (Menu → Settings → Customize…)."
    if m.group("list"):
        return ("My powers: breathe fire, fireball, fire ring, fire tornado, meteor, power up, flame pillar and fire portal. "
                "Just ask!")
    name = next(k for k in POWERS if m.group(k))
    power(ctx, name)
    return random.choice(POWERS[name][2])


def power(ctx, name):
    _, secs, _, pose = POWERS[name]
    effect = name

    def go():
        bot = ctx.bot
        if pose and not getattr(bot, "task_active", False) and getattr(bot, "state", "") in ("idle", "walk", "sit", "talk", "wave", "alert"):
            bot.set_state(pose, 60)
            if pose == "alert":
                bot.alert_ticks = 45
    ctx.on_ui(go)
    ctx.effect(effect, secs)


def _show_off(ctx):
    bot = ctx.bot
    if not _is_me(bot) or not ctx.settings.get("show_off", True) or bot.cfg.get("muted") or random.random() > 0.35:
        return
    if getattr(bot, "state", "") in ("idle", "walk", "sit") and not getattr(bot, "task_active", False):
        name = random.choice(["breath", "ring", "blaze", "pillar", "fireball"])
        power(ctx, name)
        ctx.say(random.choice(["Did you see that?", "Just keeping warm.", "Still got it.", POWERS[name][2][0]]), 3)


# ---------------------------------------------------------------------------------------------------------- drawing him
_img = {}


def _sheet(color):
    from PySide6.QtGui import QImage
    key = color.split("_", 1)[1] if color.startswith(KIND + "_") else next(iter(ART["palettes"]))
    if key not in _img:
        _img[key] = QImage(str(HERE / "art" / f"{key}.png"))
    return _img[key]


_index = {k: i for i, k in enumerate(ART["order"])}


def frame_for(pose):
    """The baked picture for one of Bolt's poses: (body, eyes, mouth) as in art.json's order."""
    legs, eyes, t = pose.get("legs", 1), pose.get("eyes"), int(pose.get("t", 0) or 0)
    if legs == "sit":
        body = "sit"
    elif pose.get("flame"):
        body = "fly0" if (t // 5) % 2 else "fly1"
    elif legs in (0, 2):
        body = f"walk{legs}"
    else:
        body = "stand"
    e = "x" if eyes in ("x", "dazed") else "happy" if eyes == "happy" else "blink" if pose.get("blink") else "open"
    feel = pose.get("feel")
    if e == "open" and feel and not pose.get("alert"):        # his mood (Bolt's feelings.py), if this art has it
        e = feel
    key = f"{body} {e} {1 if pose.get('mouth') else 0}"
    if key not in _index:
        key = f"{body} {'happy' if e == 'happy' else 'open'} {1 if pose.get('mouth') else 0}"
    return _index[key], body


def _q(c):
    from PySide6.QtGui import QColor
    return QColor(*c) if isinstance(c, tuple) else QColor(c)


def _cell(p, s, x, y, w, h, c):
    p.fillRect(int(round(x * s)), int(round(y * s)), max(1, int(round(w * s))), max(1, int(round(h * s))), _q(c))


def _claw(p, s, pal, x, y, flat=False):
    """A small forepaw: a scale-coloured cell with a pale claw tip (no outline, so it doesn't read as an eye)."""
    _cell(p, s, x, y, 1, 1, pal["shade"])
    _cell(p, s, x, y + (0 if flat else 1), 1, 1, pal["claw"])


def _arms(p, s, pal, pose, dy):
    arms = pose.get("arms", "down")
    spots = ARM_SPOTS.get(arms)
    if not spots:
        return
    left, (rx, ry) = spots
    flat = arms == "flop"
    if left:
        _claw(p, s, pal, left[0], left[1] + dy, flat)
    if arms == "glass":                               # searching: a little wand with a star
        for k in range(5):
            _cell(p, s, rx + 1 + k // 2, ry - 1 - k + dy, 1, 1, WAND)
        sx, sy = rx + 3, ry - 7 + dy
        _cell(p, s, sx, sy, 1, 1, WHITE)
        for ax, ay in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            _cell(p, s, sx + ax, sy + ay, 1, 1, STAR)
    if arms == "mic":
        _cell(p, s, rx + 1, ry - 2 + dy, 1, 2, MIC_DARK)
        _cell(p, s, rx, ry - 4 + dy, 3, 2, MIC_HEAD)
    _claw(p, s, pal, rx, ry + dy, flat)
    if arms == "eat" and pose.get("snack"):
        _cell(p, s, rx - 1, ry + dy, 1, 1, "#ff8f6b")


def draw_buddy(p, s, pose, look):
    """Bolt's draw call: p is at the grid's top-left, s the size of one cell in pixels."""
    pose = dict(pose or {})
    color = (look or {}).get("color") or DEFAULT_COLOR
    pal = COLORS.get(color) or COLORS[DEFAULT_COLOR]
    if pose.get("legs") == "splat":                   # crashed: squashed flat
        p.save()
        p.translate(9 * s, (FEET_ROW + 1) * s)
        p.scale(1.25, 0.6)
        p.translate(-9 * s, -(FEET_ROW + 1) * s)
        _draw(p, s, dict(pose, legs=1, eyes=pose.get("eyes") or "x"), pal, color)
        p.restore()
        return
    _draw(p, s, pose, pal, color)


def _draw(p, s, pose, pal, color):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainter
    img = _sheet(color)
    i, body = frame_for(pose)
    w, h, cols = ART["w"], ART["h"], ART["cols"]
    by = pose.get("by", 0) or 0
    if not pose.get("flame") and body != "sit":       # a shadow under him
        _cell(p, s, 4.5, FEET_ROW + 0.4, 9, 0.6, (20, 10, 10, 60))
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform, False)
    p.drawImage(QRectF(-ART["ox"] * s, (-ART["oy"] + by) * s, w * s, h * s), img, QRectF((i % cols) * w, (i // cols) * h, w, h))
    p.restore()
    dy = by + (2 if body == "sit" else -1 if body.startswith("fly") else 0)
    _arms(p, s, pal, pose, dy)
    if pose.get("crack") or pose.get("bent"):          # hurt: a bandage on his head
        _cell(p, s, 9, 3 + dy, 3, 1, "#f2c38b")
        _cell(p, s, 10, 3 + dy, 1, 1, "#c9935a")


# ---------------------------------------------------------------------------------------------------------- the theme
def _flame(p, x, y, size, k=0, t=0, alpha=230):
    """A little licking flame standing on (x, y)."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainterPath, QRadialGradient
    from PySide6.QtCore import Qt
    sway = math.sin(t * 0.25 + k * 1.7) * size * 0.12
    h = size * (1 + 0.12 * math.sin(t * 0.4 + k))
    path = QPainterPath(QPointF(x, y))
    path.cubicTo(x - size * 0.55, y - h * 0.15, x - size * 0.35, y - h * 0.6, x + sway, y - h)
    path.cubicTo(x + size * 0.35, y - h * 0.6, x + size * 0.55, y - h * 0.15, x, y)
    g = QRadialGradient(QPointF(x, y - h * 0.2), h * 0.9)
    for at, c in ((0, "#fff3b0"), (0.35, "#ffb347"), (0.75, "#ff5a1f"), (1, "#a01a0a")):
        q = _q(c)
        q.setAlpha(alpha)
        g.setColorAt(at, q)
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawPath(path)


def _ember(p, x, y, r, c="#ffb347", alpha=230):
    from PySide6.QtCore import QPointF, Qt
    q = _q(c)
    q.setAlpha(int(alpha * 0.35))
    p.setPen(Qt.NoPen)
    p.setBrush(q)
    p.drawEllipse(QPointF(x, y), r * 1.7, r * 1.7)
    q.setAlpha(alpha)
    p.setBrush(q)
    p.drawRect(int(x - r / 2), int(y - r / 2), max(1, int(r)), max(1, int(r)))


def _ground(p, r, t):
    """Dark rock along the bottom with lava glowing in its cracks, and a few flames."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QPen, QPolygonF
    rnd = random.Random(int(r.width()))
    pts = [QPointF(r.left() - 4, r.bottom() + 4)]
    x = r.left() - 4
    while x < r.right() + 8:
        pts.append(QPointF(x, r.bottom() - 8 - rnd.random() * 14))
        x += 10 + rnd.random() * 18
    pts.append(QPointF(r.right() + 4, r.bottom() + 4))
    p.setPen(Qt.NoPen)
    p.setBrush(_q((30, 14, 12, 210)))
    p.drawPolygon(QPolygonF(pts))
    glow = 0.6 + 0.4 * math.sin(t * 0.08)
    for k in range(max(3, int(r.width() / 70))):                 # lava in the cracks
        x0 = r.left() + (k + 0.5) * r.width() / max(3, int(r.width() / 70))
        y0 = r.bottom() - 2
        p.setPen(QPen(_q((255, 120, 40, int(150 * glow))), 1.6))
        p.drawLine(QPointF(x0, y0), QPointF(x0 + 6 - k % 3 * 4, y0 - 7))
        p.drawLine(QPointF(x0 + 6 - k % 3 * 4, y0 - 7), QPointF(x0 + 2, y0 - 12))
    for k, fx in enumerate((24, 44, -26, -48)):
        _flame(p, (r.left() if fx > 0 else r.right()) + fx, r.bottom() - 6, 14 - k % 2 * 5, k, t)


def _motes(p, r, t, flies):
    """Sparks rising and winking out."""
    rnd = random.Random(int(r.width() * 7 + r.height()))
    flies = flies or [[rnd.random(), rnd.random(), rnd.uniform(0, 6.3), 1.0] for _ in range(10)]
    for i, (fx, fy, ph, sp) in enumerate(flies):
        x = r.left() + 10 + fx * (r.width() - 20) + math.sin(t * 0.05 * sp + ph) * 6
        u = (fy - t * 0.003 * sp) % 1.0
        y = r.top() + 14 + u * (r.height() - 28)
        _ember(p, x, y, 1.4 + (i % 3) * 0.6, ("#ffd23c", "#ff8a2a", "#ffb347", "#ff5a2a")[i % 4], int(80 + 170 * u))


def _corners(p, r, size, top_only=False):
    for x, y, rad, k in ((12, 12, 2.2, 0), (24, 7, 1.4, 1), (9, 24, 1.2, 2), (-12, 11, 2, 3), (-24, 8, 1.4, 0), (-9, 23, 1.2, 1)):
        _ember(p, (r.left() if x > 0 else r.right()) + x, r.top() + y, rad, ("#ffd23c", "#ff8a2a", "#ffb347", "#ff5a2a")[k])
    if not top_only:
        for x, f, k in ((14, 1.0, 0), (26, 0.6, 1), (-12, 0.8, 2), (-24, 0.5, 3)):
            _flame(p, (r.left() if x > 0 else r.right()) + x, r.bottom() - 2, size * f, k)


THEME = dict(
    label="🔥 Dragonfire",
    # the same roles as Bolt's themes (themes._ROLES): backgrounds, borders, accents, text, buttons
    colors="#1c0d0a #22100c #120706 #2e1610 #5a2a18 #6e3420 #ff7a2a #ffc46a #7a2a14 #4a2216 #5e2c1a #3a1a12 "
           "#8a3a1a #2a120c #fff0e0 #ffd9b0 #c89a7a #fff8f0 #c8401a #e0582a #ffd23c",
    panel=dict(border="#ff7a2a", accent="#ffc46a", text="#fff0e0", muted="#c89a7a", name_color="#ffd23c",
               bubble="#fff4e6", bubble_text="#3a140a", bubble_line="#c8401a"),
    scene=("#3a1410", "#24100c", "#3a1a0c"),
    glows=("#ffd23c", "#ff8a2a", "#ffffff", "#ffb347", "#ff5a2a"),
    portal=dict(glow=(255, 120, 40), hole="#140504", rings=["#3a0a06", "#8a1f10", "#e0451a", "#ffa83a", "#fff0b0"],
                rim=["#8a1f10", "#ff5a1f", "#ffb347", "#fff0b0"], spark=("#ffd23c", "#ff8a2a", "#ffffff", "#ffb347", "#ff5a2a"),
                segment=None),
    menu=dict(border="#ff7a2a", search="#120706", text="#fff0e0", muted="#c89a7a", hover="#ffc46a", press="#ff5a2a",
              title="🐉  {}'s lair", prompt="🔥  Search the hoard…", typed="🔥  ", empty="Only ashes here…",
              footer="🐉 {} treasures in the hoard"),
    like="mushroom",                      # what friends and phones without it see: the nearest built-in theme
    buddies=[KIND],                       # "Match buddy" picks it for him
    ground=_ground, motes=_motes, corners=_corners,
    sprig=lambda p, w: (_flame(p, 8, 14, 11), _ember(p, w - 9, 7, 1.6, "#ffd23c")),
    bit=lambda p, x, y, size, angle, k: _ember(p, x, y, max(1.2, size * 0.22), ("#ffd23c", "#ff8a2a", "#ffb347", "#ff5a2a")[k % 4]),
    sprout=lambda p, x, y, size, k: _flame(p, x, y, size * 0.9, k),
)


# ---------------------------------------------------------------------------------------------------------- with Bolt
def _bolt(ctx):
    need = ("ANIMAL_NAMES", "PARTS", "ALL_COLORS", "PART_FILTER", "full_look", "draw_robot")
    for n in (type(getattr(ctx, "bot", None)).__module__, "__main__", "bot"):
        m = sys.modules.get(n)
        if m is not None and all(hasattr(m, a) for a in need):
            return m
    return None


def _animals(m):
    a = getattr(m, "animallib", None) or sys.modules.get("animals")
    return a if a is not None and callable(getattr(a, "draw_animal", None)) and isinstance(getattr(a, "COLORS", None), dict) else None


def _wrapped_draw(original, *args, **kw):
    look = args[3] if len(args) > 3 else kw.get("look")
    if isinstance(look, dict) and look.get("animal") == KIND:
        return draw_buddy(args[0], args[1], args[2] if len(args) > 2 else kw.get("pose", {}), look)
    return original(*args, **kw)


def _fiery_effect(ctx):
    def wrapped(original, name, secs=None):
        if name in FIERY and _is_me(ctx.bot):
            import fx
            mine = f"{_plugin_key(ctx)}.{FIERY[name]}"
            if fx.known(mine):
                return original(mine, secs)
        return original(name, secs)
    return wrapped


def _plugin_key(ctx):
    return getattr(getattr(ctx, "_skill", None), "key", KIND)


def register(m, a):
    sample = m.PART_FILTER.get("axolotl") or next(iter(m.PART_FILTER.values()))
    m.ANIMAL_NAMES[KIND] = LABEL
    if m.PARTS["animal"] is not m.ANIMAL_NAMES:
        m.PARTS["animal"][KIND] = LABEL
    for k, v in COLORS.items():
        m.ALL_COLORS[k] = dict(v)
        m.PARTS["color"][k] = v["label"]
        a.COLORS[k] = dict(v)
    m.PART_FILTER[KIND] = {part: (list(COLORS) if part == "color" else []) for part in sample}
    if isinstance(getattr(a, "BLURBS", None), dict):
        a.BLURBS[KIND] = BLURB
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


def _refresh(ctx, m):
    """Bolt read your look before this plugin loaded: catch up (his picture, the theme, Customize)."""
    bot = getattr(ctx, "bot", None)
    if bot is None:
        return
    cust = getattr(bot, "customizer", None)
    try:
        if cust is not None and not cust.isVisible():
            cust.deleteLater()
            bot.customizer = None
    except Exception as e:
        print(f"{KIND}: couldn't refresh Customize:", e)
    try:
        want = m.full_look((getattr(bot, "cfg", {}) or {}).get("look"))
        if isinstance(getattr(bot, "look", None), dict) and want != bot.look and KIND in (want.get("animal"), bot.look.get("animal")):
            bot.look = want
            icon = getattr(m, "robot_icon", None)
            if getattr(bot, "tray", None) is not None and callable(icon):
                bot.tray.setIcon(icon(bot.look))
        for fn in ("apply_theme", "update"):
            if callable(getattr(bot, fn, None)):
                getattr(bot, fn)()
    except Exception as e:
        print(f"{KIND}: couldn't update the look:", e)


def on_load(ctx):
    m = _bolt(ctx)
    a = _animals(m) if m else None
    if m is None or a is None:
        print(f"{KIND}: Bolt's look tables weren't found; not added.")
        return
    if KIND in m.ANIMAL_NAMES and not _state:
        print(f"{KIND}: another buddy is already called {KIND}; not added.")
        return
    try:
        if getattr(ctx, "add_effects", None):
            ctx.add_effects(HERE / "effects")
        ctx.call_ui(lambda: _state.update(register(m, a)))
        ctx.wrap("draw_animal", _wrapped_draw, target=a)
        ctx.wrap("effect", _fiery_effect(ctx))
        if getattr(ctx, "add_theme", None):
            ctx.add_theme("dragonfire", THEME)
        ctx.call_ui(lambda: _refresh(ctx, m))
        ctx.every(15 * 60, lambda: ctx.on_ui(lambda: _show_off(ctx)))
    except Exception as e:
        print(f"{KIND}: couldn't add the buddy:", e)
        try:
            ctx.call_ui(lambda: unregister(m, a))
        except Exception:
            pass
        _state.clear()


def on_unload(ctx=None):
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
