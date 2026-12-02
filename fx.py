"""
Pixel effects that play over the buddy: confetti, a poof, a zap, hearts, Zs and more.

The effects are from pixelfx by Patch and Hugo Duprez (https://github.com/patch-gg/pixelfx, MIT License; see
THIRD_PARTY.md and effects/LICENSE-pixelfx.txt). They were baked into the sprite sheets in effects/ (one PNG per
effect, frames left to right in rows, and effects.json saying how big each frame is and where its middle is).

Each one plays in its own little see-through window that clicks pass through, so it can be bigger than the buddy and
follows him while he walks. Plugins: ctx.effect("confetti").
"""
import json
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QWidget

from paths import APP_DIR

DIR = APP_DIR / "effects"
CREDIT = "Effects from pixelfx by Patch and Hugo Duprez (MIT)"
STOCK_H = 38      # how tall the stand-in character is that pixelfx draws its over-the-head effects round
# where on him each one goes: his feet, his middle, or over his head
WHERE = {"confetti": "feet", "poof": "feet", "zap": "middle", "hearts": "head", "sleep": "head", "alert": "head",
         "sparkle": "feet", "dizzy": "head", "halo": "head"}
ABOUT = {"confetti": "party poppers", "poof": "a puff of smoke", "zap": "a lightning zap", "hearts": "hearts over his head",
         "sleep": "floating Zs", "alert": "a bouncing !", "sparkle": "a burst of sparkles", "dizzy": "spinning and ???",
         "halo": "a little halo"}



def pixel(scale, tall):
    """How big an effect's pixels are for a buddy `tall` of his pixels high at `scale`: pixelfx draws round a character
    STOCK_H high, so a smaller buddy gets smaller (still whole) pixels and the effects fit him."""
    return max(1, round(scale * tall / STOCK_H))


_info = None
_sheets = {}
_extra = {}        # effects plugins added: "plugin.name" -> its info, with "dir"


def info():
    """{name: {w, h, n (frames), fps, loop, ox, oy (its middle in the frame), cols, ...}}; {} if they're missing."""
    global _info
    if _info is None:
        try:
            _info = json.loads((DIR / "effects.json").read_text(encoding="utf-8"))
        except Exception:
            _info = {}
    return _info


def names():
    """Bolt's own."""
    return list(info())


def known(name):
    return name in info() or name in _extra


def find(name):
    return info().get(name) or _extra.get(name)


def register(prefix, folder):
    """A plugin's effects: folder/effects.json and a PNG for each, played as "<prefix>.<name>". Returns their names.
    Beyond Bolt's own fields each can say where it goes: "where" (head, middle, feet) or "cell": [x, y] on his grid as he
    faces right, "flip": true to turn round with him, and "move": [x, y] pixels a second to travel."""
    from pathlib import Path
    folder = Path(folder)
    data = json.loads((folder / "effects.json").read_text(encoding="utf-8"))
    out = []
    for n, m in data.items():
        if not (isinstance(n, str) and n.replace("_", "").isalnum() and isinstance(m, dict)):
            continue
        try:
            m = dict(m, w=int(m["w"]), h=int(m["h"]), n=int(m["n"]), fps=int(m.get("fps", 30)), cols=max(1, int(m.get("cols", 1))),
                     ox=float(m.get("ox", 0)), oy=float(m.get("oy", 0)), loop=bool(m.get("loop")), dir=str(folder), file=f"{n}.png")
        except (KeyError, TypeError, ValueError):
            continue
        if 0 < m["w"] <= 2048 and 0 < m["h"] <= 2048 and 0 < m["n"] <= 2000 and 0 < m["fps"] <= 120:
            _extra[f"{prefix}.{n}"] = m
            _sheets.pop(f"{prefix}.{n}", None)
            out.append(n)
    return out


def unregister(prefix):
    for k in [k for k in _extra if k.startswith(prefix + ".")]:
        _extra.pop(k)
        _sheets.pop(k, None)


def sheet(name):
    if name not in _sheets:
        m = _extra.get(name)
        img = QImage(str(Path(m["dir"]) / m["file"]) if m else str(DIR / f"{name}.png"))
        _sheets[name] = None if img.isNull() else img
    return _sheets[name]


def frame_rect(m, i):
    return QRect((i % m["cols"]) * m["w"], (i // m["cols"]) * m["h"], m["w"], m["h"])


def frame_at(m, secs, until=None):
    """Which frame to show `secs` after it started, or None when it's over. Loops go round until `until` seconds."""
    i = int(secs * m["fps"])
    if m["loop"] and until is not None:
        return i % m["n"] if secs < until else None
    return i if i < m["n"] else None


class Effect(QWidget):
    """One effect playing. where() gives the screen point its middle goes on (None: stop)."""

    def __init__(self, name, scale, where, secs=None, flip=False):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.name, self.m, self.img, self.s, self.where, self.secs = name, find(name), sheet(name), max(1, int(scale)), where, secs
        self.flip = bool(flip)
        self.setFixedSize(self.m["w"] * self.s, self.m["h"] * self.s)
        self.t0, self.i = time.monotonic(), 0
        self.timer = QTimer(self, interval=33, timeout=self.step)
        self.timer.start()
        self.place()

    def place(self):
        at = self.where()
        if at is None:
            return False
        ox = self.m["w"] - self.m["ox"] if self.flip else self.m["ox"]
        x, y = at.x() - ox * self.s, at.y() - self.m["oy"] * self.s
        mv = self.m.get("move")
        if mv:                                        # it travels: a fireball flying off
            secs = time.monotonic() - self.t0
            x += float(mv[0]) * secs * self.s * (-1 if self.flip else 1)
            y += float(mv[1]) * secs * self.s
        self.move(int(x), int(y))
        return True

    def step(self):
        i = frame_at(self.m, time.monotonic() - self.t0, self.secs)
        if i is None or not self.place():
            return self.stop()
        if i != self.i:
            self.i = i
            self.update()

    def stop(self):
        self.timer.stop()
        self.close()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, False)        # pixel art: big square pixels
        if self.flip:
            p.translate(self.width(), 0)
            p.scale(-1, 1)
        p.drawImage(self.rect(), self.img, frame_rect(self.m, self.i))


class Effects:
    """Plays them over a buddy. head/feet/middle: functions giving those points on the screen (None while he's hidden)."""

    def __init__(self, anchors, scale, enabled=lambda: True, facing=lambda: 1):
        self.anchors, self.scale, self.enabled, self.facing = anchors, scale, enabled, facing
        self.playing = {}

    def play(self, name, secs=None):
        """Show it; a loop (hearts, sleep, dizzy, halo) goes on for secs. True if it's showing."""
        m = find(name)
        if not m or not self.enabled() or sheet(name) is None:
            return False
        kind = m.get("where") or WHERE.get(name, "feet")
        cell = m.get("cell")
        if cell and "cell" in self.anchors:
            fn = lambda c=self.anchors["cell"], x=float(cell[0]), y=float(cell[1]): c(x, y)      # noqa: E731
            kind = "cell"
        else:
            fn = self.anchors.get(kind) or self.anchors["feet"]
        if fn() is None:
            return False
        flip = bool(m.get("flip")) and self.facing() < 0
        if kind == "head" and m.get("actor"):        # drawn round a taller character: down to his head
            s, k = self.scale(), STOCK_H

            def where(fn=fn):
                at = fn()
                return None if at is None else at + QPoint(0, int(k * s))
        else:
            where = fn
        self.stop(name)
        fx = Effect(name, self.scale(), where, secs, flip)
        fx.destroyed.connect(lambda *_: self.playing.pop(name, None) if self.playing.get(name) is fx else None)
        self.playing[name] = fx
        fx.show()
        return True

    def stop(self, name=None):
        for k in ([name] if name else list(self.playing)):
            fx = self.playing.pop(k, None)
            if fx is not None:
                try:
                    fx.stop()
                except RuntimeError:            # already gone
                    pass
