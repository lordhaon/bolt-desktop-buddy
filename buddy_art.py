"""Your buddy as pictures, for the phone: so it can show a buddy its app can't draw by itself.

The phone app draws the built-in buddies itself (Robot.kt, Robots.kt, Animals.kt), from the look's names. A buddy it
doesn't know, like one a plugin adds (a custom character) or one added to this PC's own files, it can't draw, so it used
to fall back to the default robot. Now this PC draws its own buddy into a small set of pose pictures (standing, walking,
sitting, waving, flying, dazed...) and sends them along with the shared bot (sharing.py). The phone uses them only when
it doesn't know the buddy (Art.kt there), so built-in buddies keep their full animation.

No network and no Windows here, only Qt drawing into images. Plain JSON out:
  {"v": 1, "id": hash of everything below, "look": the look drawn, "label": the buddy's name, "robot": true/false,
   "w": 52, "h": 68, "scale": 2, "pad": [PAD_X, PAD_TOP], "pal": ["#aarrggbb", ...],
   "frames": [{pose keys the phone matches on}, ...],
   "px": base64(zlib(one palette index byte per pixel, frame after frame, row by row; 0 = see-through))}
Each picture covers the buddy's grid plus the padding around it (wings, flames and tails can stick out), at 2 pixels
per grid cell so half-cell details survive.
"""
import base64
import hashlib
import json
import zlib

VERSION = 1
SCALE = 2
MAX_COLORS = 255

# The poses the phone gets. Keys are the phone's Pose names; legs: 0-3 walk frames, -1 splat, -2 sit.
# Anything not given is the default: arms "down", legs 1, by 0, no eyes, no blink/mouth/alert/flash/flame/snack/crack.
FRAMES = [
    {},                                                    # standing
    {"by": 1},                                             # breathing
    {"blink": True},
    {"mouth": True},
    {"by": 1, "mouth": True},
    {"legs": 0, "by": 1}, {"legs": 1}, {"legs": 2, "by": 1}, {"legs": 3},            # walking
    {"legs": -2, "by": 2}, {"legs": -2, "by": 2, "blink": True},                       # sitting, dozing
    {"legs": -2, "by": 2, "arms": "hold"}, {"legs": -2, "by": 2, "arms": "eat", "snack": True},
    {"legs": -2, "by": 2, "arms": "eat", "mouth": True},
    {"legs": -1, "arms": "flop", "eyes": "x"},             # splat
    {"arms": "flop", "eyes": "dazed"}, {"arms": "flop", "eyes": "x"},
    {"eyes": "dazed"}, {"eyes": "x"},
    {"eyes": "happy"}, {"eyes": "happy", "mouth": True}, {"eyes": "happy", "by": 2, "arms": "up"},
    {"eyes": "happy", "arms": "wave"}, {"eyes": "happy", "arms": "wave2"},
    {"arms": "wave"}, {"arms": "wave2"}, {"arms": "hold"},
    {"arms": "up"}, {"arms": "up", "by": 1}, {"arms": "up", "by": 2}, {"by": 2},
    {"arms": "up", "alert": True}, {"arms": "up", "alert": True, "flash": True},
    {"arms": "wave", "alert": True, "flash": True}, {"alert": True},
    {"flame": 1, "t": 0}, {"flame": 1, "t": 3},            # hovering
    {"flame": 2, "arms": "up", "t": 0}, {"flame": 2, "arms": "up", "t": 3},          # flying
    {"flame": 3, "arms": "up", "alert": True, "flash": True},                         # catching
    {"crack": True, "bent": True}, {"crack": True, "bent": True, "legs": 0, "by": 1},
    # his moods (feelings.py; no "feel" = content): standing, breathing and sitting
    *[dict(f, feel=feel) for feel in ("happy", "curious", "sleepy", "sad", "grumpy")
      for f in ({}, {"by": 1}, {"legs": -2, "by": 2})],
]


def pc_pose(f):
    """One of FRAMES as the pose dict bot.py's drawing takes."""
    legs = f.get("legs", 1)
    pose = {"t": f.get("t", 0), "by": f.get("by", 0), "arms": f.get("arms", "down"),
            "legs": "sit" if legs == -2 else "splat" if legs == -1 else legs,
            "blink": bool(f.get("blink")), "mouth": bool(f.get("mouth")), "alert": bool(f.get("alert")),
            "flash": 1 if f.get("flash") else 0, "flame": f.get("flame", 0)}
    if f.get("eyes"):
        pose["eyes"] = f["eyes"]
    pose["feel"] = f.get("feel") or "content"
    for k in ("snack", "crack", "bent"):
        if f.get(k):
            pose[k] = True
    return pose


def render(draw, look, grid=(18, 22), pad=(4, 7, 5), label="", robot=False):
    """Draw every pose of `look` with draw(painter, scale, pose, look) (bot.draw_robot). Returns the JSON above,
    or None if it couldn't be drawn. Must run where Qt can paint (the GUI thread, or any thread with QImage)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter

    gw, gh = grid
    px_, pt, pb = pad
    w, h = (gw + 2 * px_) * SCALE, (gh + pt + pb) * SCALE
    pal, index, out = [0], {0: 0}, bytearray()
    failed = []
    for n, f in enumerate(FRAMES):
        img = QImage(w, h, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        try:
            p.translate(px_ * SCALE, pt * SCALE)
            draw(p, SCALE, pc_pose(f), dict(look))
            ok = True
        except Exception as e:
            ok = False
            failed.append(f"{f}: {type(e).__name__}: {e}")
        finally:
            p.end()
        if not ok:                       # one pose the drawing can't do: show the standing picture for it instead
            if n == 0:
                print("couldn't draw the buddy for the phone:", failed[0])
                return None
            out.extend(out[:w * h])
            continue
        data = memoryview(bytes(img.constBits())[:w * h * 4]).cast("I")     # 0xAARRGGBB each (ARGB32)
        for c in data:
            if c >> 24 == 0:
                out.append(0)
                continue
            i = index.get(c)
            if i is None:
                if len(pal) <= MAX_COLORS:
                    i = index[c] = len(pal)
                    pal.append(c)
                else:                           # too many colours (soft glows): the nearest one we have
                    i = index[c] = _nearest(pal, c)
            out.append(i)
    if failed:
        print(f"the buddy's drawing failed for {len(failed)} pose(s), the phone gets his standing picture there:", failed[0])
    body = {"v": VERSION, "look": {str(k): str(v) for k, v in dict(look).items()}, "label": str(label)[:40],
            "robot": bool(robot), "w": w, "h": h, "scale": SCALE, "pad": [px_, pt],
            "pal": [f"#{c:08x}" for c in pal], "frames": FRAMES,
            "px": base64.b64encode(zlib.compress(bytes(out), 9)).decode("ascii")}
    body["id"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
    return body


def _nearest(pal, c):
    def d(a, b):
        return sum((((a >> s) & 255) - ((b >> s) & 255)) ** 2 for s in (0, 8, 16, 24))
    return min(range(1, len(pal)), key=lambda i: d(pal[i], c))


def pixels(art):
    """The palette index bytes back (for tests and tools)."""
    return zlib.decompress(base64.b64decode(art["px"]))


class ArtCache:
    """Draws the art again only when the look changes, or every `every` seconds (a plugin may draw differently
    after it's updated). The id only changes when the pictures do, so the phone only downloads real changes."""

    def __init__(self, every=600):
        self.every, self._key, self._at, self.art = every, None, 0.0, None

    def get(self, look, now, make):
        key = json.dumps(look, sort_keys=True)
        if key != self._key or now - self._at > self.every:
            self.art, self._key, self._at = make(), key, now
        return self.art
