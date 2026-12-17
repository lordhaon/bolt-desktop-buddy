"""Pilot (pilot.py) with a pretend screen, mouse, keyboard and AI: nothing on your PC is clicked.
Checks the steps it takes, that it asks before risky ones, that Esc twice or moving the mouse stops it, that it never
types passwords, and that what it does is logged. Run: python tests/pilot_test.py"""
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from pathlib import Path
from PySide6.QtWidgets import QApplication
app = QApplication([])
import pilot, safety

safety.LOG_PATH = Path(tempfile.mkdtemp()) / "actions.jsonl"
bad = []


def check(what, ok):
    print(("ok   " if ok else "FAIL ") + what)
    ok or bad.append(what)


world = {"mouse": (500, 500), "clicks": [], "typed": [], "keys": [], "esc": [], "fg": 11}
CALC = [("button", "Seven", (10, 10, 50, 50)), ("button", "Plus", (60, 10, 100, 50)), ("button", "Equals", (110, 10, 150, 50)),
        ("edit", "Search", (10, 60, 200, 90)), ("button", "Send", (10, 100, 80, 130)), ("edit", "Password", (10, 140, 200, 170))]


class FakeScreen:
    def __init__(self): pass

    def elements(self, hwnd):
        out = []
        for i, (k, n, r) in enumerate(CALC, 1):
            out.append({"id": i, "kind": k, "name": n, "rect": r, "password": n == "Password", "value": "", "enabled": True})
        return out

    rect = staticmethod(lambda h: (0, 0, 800, 600))


def click_at(x, y, button="left", double=False):
    world["clicks"].append((x, y, button, double))
    world["mouse"] = (x, y)


pilot.Screen = FakeScreen
pilot.click_at = click_at
pilot.type_text = lambda t: world["typed"].append(t)
pilot.press = lambda k: world["keys"].append(k)
pilot.cursor = lambda: world["mouse"]
pilot.windows = lambda: [(11, "Calculator"), (12, "Notepad")]
pilot.window_pid = lambda h: 1
pilot.window_title = lambda h: "Calculator"
pilot.esc_down = lambda: bool(world["esc"] and world["esc"].pop(0))
pilot.user32 = type("U", (), {"GetForegroundWindow": staticmethod(lambda: world["fg"])})()
pilot.bring_front = lambda h: world.__setitem__("fg", h)
pilot.time.sleep = lambda s: None
pilot.Pilot._point = lambda self, el: None
pilot.Pilot._hide_dart = lambda self: None


def fake_ai(steps):
    it = iter(steps)
    return lambda msgs: next(it)


class Bot:
    def __init__(self): self.opened = []
    def pilot_open_app(self, name): self.opened.append(name); return True


said, asked = [], []


def make(steps, goal="add 7 and 7"):
    b = Bot()
    p = pilot.Pilot(b, goal, lambda f: f(), lambda q, fn: asked.append((q, fn)) or "ASKED: " + q, said.append, fake_ai(steps))
    return p, b


# a plain run
world.update(clicks=[], mouse=(500, 500))
p, b = make(['{"do":"click","id":1,"why":"press seven"}', 'Sure! {"do": "click", "id": 2}', '<think>hmm {"do":"x"}</think>{"do":"click","id":1}',
             '{"do":"click","id":3}', '{"do":"done","say":"It is 14."}'])
r = p.run()
check("clicks each button in the middle", [c[:2] for c in world["clicks"]] == [(30, 30), (80, 30), (30, 30), (130, 30)])
check("and finishes with what the AI said", r == "✅ It is 14.", )
check("steps are logged", sum(1 for a in safety.recent() if a["kind"] == "pilot") >= 5)

# asks before a risky one, and carries on after "yes"
world.update(clicks=[])
asked.clear()
p, b = make(['{"do":"type","id":4,"text":"hello"}', '{"do":"click","id":5}', '{"do":"done","say":"Sent."}'])
r = p.run()
check("typed into the box (clicking it first)", world["typed"] == ["hello"] and world["clicks"][0][:2] == (105, 75))
check("asks before pressing Send", r.startswith("ASKED") and "\"Send\"" in r and len(world["clicks"]) == 1)
r2 = asked[0][1]()
check("after yes: presses it and goes on", len(world["clicks"]) == 2 and world["clicks"][1][:2] == (45, 115) and r2 == "✅ Sent.")

# risky keys and the AI's own "risky"
asked.clear()
p, b = make(['{"do":"key","keys":"alt+f4"}'])
check("alt+f4 is asked about", p.run().startswith("ASKED") and world["keys"] == [])
p, b = make(['{"do":"open","app":"Settings","risky":true}'])
check("a step the AI calls risky is asked about", p.run().startswith("ASKED"))

# never passwords
world["typed"].clear()
p, b = make(['{"do":"type","id":6,"text":"hunter2"}'])
r = p.run()
check("won't type into a password box", "password" in r and world["typed"] == [])
p, b = make(['{"do":"type","id":4,"text":"my card is 4111 1111 1111 1111"}'])
r = p.run()
check("won't type a card number anywhere", "don't type" in r and world["typed"] == [])

# stopping
world.update(clicks=[], mouse=(500, 500))


class Mover:
    def __init__(self): self.n = 0
    def __call__(self, msgs):
        self.n += 1
        world["mouse"] = (900, 900)                   # you grab the mouse while he's thinking
        return '{"do":"click","id":1}'


p = pilot.Pilot(Bot(), "x", lambda f: f(), lambda q, fn: q, said.append, Mover())
r = p.run()
check("moving the mouse stops it", r.startswith("🛑") and "mouse" in r and world["clicks"] == [])
world["mouse"] = (500, 500)
p, b = make(['{"do":"click","id":1}'] * 40)
p.stop_flag.set()
p.watch = type("T", (), {"is_alive": lambda self: True})()
r = p.run()
check("Esc twice stops it", r.startswith("🛑") and "Esc" in r)

# open apps, focus windows, mistakes, step limit
p, b = make(['{"do":"focus","window":"notepad"}', '{"do":"open","app":"Paint"}', '{"do":"click","id":99}', '{"do":"fly"}',
             '{"do":"done","say":"ok"}'])
r = p.run()
check("focus brings the window forward", world["fg"] == 12)
check("open starts an app", b.opened == ["Paint"])
check("a wrong id or step is told back to the AI", any("no control 99" in h for h in p.history) and any("can't do" in h for h in p.history))
world["mouse"] = (500, 500)
p, b = make(['{"do":"wait","secs":0.2}'] * 40)
check("stops after 30 steps", "30 steps" in p.run())
p, b = make(["I don't know", "still no"])
check("an AI that won't answer in JSON: stops", "snag" in p.run())

check("parse_step", pilot.parse_step('x {"a":1} {"do":"key","keys":"enter"}') == {"do": "key", "keys": "enter"}
      and pilot.parse_step("nothing") is None)

d = pilot.Dart()
d.pulse = 0.5
img = d.grab()
check("the dart draws", not img.isNull())
print("all good" if not bad else f"{len(bad)} FAILED")
os._exit(1 if bad else 0)
