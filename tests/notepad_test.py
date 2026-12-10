"""The notepad (flip through notes like a paper pad), the add-to-a-note commands, and the chat box's mic button, on a real
offscreen Bolt. Pictures go to tests/shots/ (or BOLT_SHOTS). Run: python tests/notepad_test.py"""
import json, os, sys, tempfile, threading, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))       # the repo
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QMessageBox
app = QApplication([])
import bot, skills, notes as N

tmp = Path(tempfile.mkdtemp())
SHOTS = Path(os.environ.get("BOLT_SHOTS") or Path(__file__).with_name("shots"))
SHOTS.mkdir(exist_ok=True)
bot.CONFIG_PATH, bot.REMINDERS_PATH = tmp / "config.json", tmp / "reminders.json"
US = tmp / "skills"; US.mkdir(); (US / "data").mkdir()
skills.SKILLS_DIR, skills.DATA_DIR = US, US / "data"
bot.get_secret = bot.read_secret = lambda k: ""
bot.set_secret = lambda k, v: None
bot.CONFIG_PATH.write_text(json.dumps({"alert_port": 5917, "link_enabled": False, "explorer_menu": False, "listen": False,
    "notifications": False, "voice_on": False, "provider": "none", "update_check": False, "name": "Sparky"}))
bot.Bot.refresh_apps = lambda self: None
b = bot.Bot()


def pump(s=0.3):
    e = time.time() + s
    while time.time() < e:
        app.processEvents(); time.sleep(0.01)


def key(w, k, mods=Qt.NoModifier):
    app.sendEvent(w, QKeyEvent(QKeyEvent.KeyPress, k, mods))
    pump(0.25)


def say(text, phone=False):
    sk = next(s for s in b.skill_mgr.skills if s.key == "lists")
    m = sk.pattern.search(text)
    assert m, text
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", sk.module.run(text, m, skills.SkillContext(b.skill_mgr, sk, phone=phone, text=text))))
    th.start()
    while th.is_alive():
        pump(0.02)
    pump(0.2)
    print(f"  {text!r} -> {out['r']!r}"[:160])
    return out["r"]


def texts():
    return [n["text"] for n in sorted(N.everything(), key=lambda n: n["c"])]


pump(1)
for t in ("Plumber\n• Tuesday at 10", "Wifi password is on the router", "Photosynthesis\n• light into sugar\n• in the leaves"):
    N.add(t)
    time.sleep(0.01)

# ---------------------------------------------------------------- the pad itself
b.show_notepad()
pump(0.4)
pad = b.notepad
assert pad.isVisible() and pad.i == 2 and pad.edit.toPlainText().startswith("Photosynthesis"), (pad.i, pad.edit.toPlainText())
assert pad.where.text() == "Page 3 of 3" and not pad.next.isEnabled() and pad.prev.isEnabled()
pad.grab().save(str(SHOTS / "notepad.png"))
pad.flip(-1); pump(0.3)
assert pad.edit.toPlainText().startswith("Wifi") and pad.where.text() == "Page 2 of 3"
key(pad.edit, Qt.Key_Left, Qt.AltModifier)
assert pad.i == 0 and pad.edit.toPlainText().startswith("Plumber")
key(pad.edit, Qt.Key_PageDown, Qt.ControlModifier)
assert pad.i == 1
# writing on a page adds to that note (saved as you type)
pad.edit.moveCursor(pad.edit.textCursor().MoveOperation.End)
pad.edit.insertPlainText("\nIt's the one on the shelf")
pump(1.0)
assert texts()[1] == "Wifi password is on the router\nIt's the one on the shelf", texts()
assert pad.saved.text() == "Saved"
# a new page
pad.new_page(); pump(0.3)
assert pad.where.text() == "Page 4 of 4  ·  new" and pad.edit.toPlainText() == ""
pad.flip(1)                                   # nothing written: you can't flip past a blank page
assert pad.i == 3
pad.edit.insertPlainText("Groceries\n• eggs")
pad.flip(-1); pump(0.3)                       # flipping saves it
assert texts()[3] == "Groceries\n• eggs" and pad.i == 2
# tearing a page out
pad.show_page(3)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
pad.delete_page(); pump(0.3)
assert len(texts()) == 3 and "Groceries\n• eggs" not in texts() and pad.where.text() == "Page 3 of 3"
# changed somewhere else (the phone, the Notes page): the pad follows
pad.show_page(0)
N.update(N.everything()[-1]["id"], "Plumber\n• Tuesday at 10\n• bring cash")
pad._outside(); pump(0.2)
assert pad.edit.toPlainText().endswith("bring cash"), pad.edit.toPlainText()
pad.close_pad(); pump(0.2)
assert not pad.isVisible()

# ---------------------------------------------------------------- saying it
assert "Noted" in say("take a note: call mom about Sunday")
assert pad.isVisible() and pad.edit.toPlainText() == "call mom about Sunday", "a new note pops the pad open on its page"
r = say("add to my note about the plumber: he wants the side door")
assert "Added" in r and texts()[0].endswith("• he wants the side door"), texts()       # a list of points gets a point
assert pad.edit.toPlainText().endswith("side door")
r = say("add bring the ladder to my note about plumber")
assert texts()[0].endswith("• bring the ladder"), texts()
pad.show_page(1)                                                                       # the Wifi page is showing
r = say("add to this note: router is in the hall")
assert texts()[1].endswith("router is in the hall"), texts()
r = say("add to my note about bananas: yellow")
assert "don't have a note about bananas" in r
pad.close_pad(); pump(0.2)
r = say("open my notepad")
assert "notepad" in r and pad.isVisible() and pad.i == len(texts()) - 1
pad.close_pad(); pump(0.2)
r = say("open my notepad", phone=True)
assert "on the PC" in r and not pad.isVisible(), "the phone doesn't pop the pad on the PC"
r = say("take a note: from the phone", phone=True)
assert "Noted" in r and not pad.isVisible()
b.cfg["notepad_popup"] = False
say("take a note: quietly")
assert not pad.isVisible()
b.cfg["notepad_popup"] = True

# the quick wheel's Take a note opens a fresh page
from quick_wheel import QuickWheel
b.wheel = QuickWheel(b)
b.wheel.open_for(b)
pump(0.3)
key(b.wheel, Qt.Key_3)
assert pad.isVisible() and pad.cur is None and "new" in pad.where.text()
pad.close_pad()

# ---------------------------------------------------------------- the chat box's mic button
heard = []
b.listen_now = lambda: heard.append(1)
b.chat.talk.disconnect()
b.chat.talk.connect(lambda: b.listen_now())
b.toggle_chat(); pump(0.3)
assert b.chat.mic.isVisible()
b.chat.mic.click(); pump(0.2)
assert heard == [1] and b.chat.mic_state == "on"
b.chat.grab().save(str(SHOTS / "chat_mic.png"))
b.listener.thinking.emit(); pump(0.1)
assert b.chat.mic_state == "think"
b.listener.heard.emit("hello"); pump(0.3)
assert b.chat.mic_state == ""
print("NOTEPAD OK ->", SHOTS)
os._exit(0)
