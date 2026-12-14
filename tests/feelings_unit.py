"""Bolt's moods (feelings.py) and his faces for each (faces.py and every buddy): gentle, and every buddy draws them."""
import importlib.util
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import feelings as fl

ok = True


def check(what, got, want):
    global ok
    if got != want:
        ok = False
        print(f"FAIL {what}: got {got!r}, want {want!r}")


NOON, NOW = 12, 100_000.0
check("usually content", fl.pick(NOW, NOON, 0, NOW - 60), "content")
check("late at night", fl.pick(NOW, 1, 0, NOW - 60), "sleepy")
check("night ignored without moods", fl.pick(NOW, 1, 0, NOW - 60, moods=False), "content")
check("missing you", fl.pick(NOW, NOON, 30, NOW - 4 * 3600), "sad")
check("not missing you while you're away", fl.pick(NOW, NOON, 3600, NOW - 4 * 3600), "content")
check("dozing", fl.pick(NOW, NOON, 0, NOW, happy_until=NOW + 5, dozing=True), "sleepy")
f = fl.Feelings(NOW - 5 * 3600)
f.happened("wave", NOW)
check("a wave cheers him up", f.now(NOW + 1, NOON, 0), "happy")
check("and wears off", f.now(NOW + fl.HAPPY_SECS + 1, NOON, 0), "content")
f.happened("alert", NOW + 100)
check("something new", f.now(NOW + 101, NOON, 0), "curious")
f.happened("crash", NOW + 200)
check("a crash", f.now(NOW + 201, NOON, 0), "grumpy")
f.happened("trick", NOW + 202)
check("a trick makes up for it", f.now(NOW + 203, NOON, 0), "happy")
check("no extreme moods", set(fl.FEELS), {"content", "happy", "curious", "sleepy", "sad", "grumpy"})

# every buddy draws every feel, and each looks different from content
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPainter, QColor
app = QApplication.instance() or QApplication([])
import bot

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def plugin(path, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(root, path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.draw_buddy


drawers = {k: (lambda kk: lambda p, s, pose, look: bot.draw_robot(p, s, pose, {"animal": kk}))(k)
           for k in ("robot", "axolotl", "bunny", "frog", "kettle", "gyro", "orbit", "crab", "tele", "scout")}
for k, path in (("cinder", "buddies/cinder_buddy.py"), ("nimbus", "buddies/nimbus_buddy.py"),
                ("wisp", "buddies/wisp_buddy.py"), ("emberwing", "buddies/emberwing/__init__.py")):
    drawers[k] = plugin(path, k)


def shot(draw, feel):
    img = QImage(30 * 4, 34 * 4, QImage.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.translate(5 * 4, 7 * 4)
    draw(p, 4, {"t": 0, "legs": 1, "arms": "down", "by": 0, "feel": feel}, {})
    p.end()
    return bytes(img.constBits())


for k, draw in drawers.items():
    base = shot(draw, "content")
    same = [f for f in fl.FEELS[1:] if shot(draw, f) == base]
    # Scout has one lens and no mouth: curious opens it wide like content's "peek" can, so allow that one
    allowed = {"curious"} if k == "scout" else set()
    check(f"{k}: every feel shows", sorted(set(same) - allowed), [])

print("OK" if ok else "FAILED")
sys.exit(0 if ok else 1)
