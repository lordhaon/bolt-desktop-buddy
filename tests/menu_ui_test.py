"""The menu window (grouped sidebar, find box, Settings switches, Notes page) and the right-click quick wheel, on a real
offscreen Bolt. Saves a picture of each to tests/shots/ (or the folder in BOLT_SHOTS). Run: python tests/menu_ui_test.py"""
import json, os, sys, tempfile, time, types
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))       # the repo
from pathlib import Path
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent, QKeyEvent
from PySide6.QtWidgets import QApplication, QLabel
app = QApplication([])
import bot, skills, themes, notes as N
import bolt_menu as M

tmp = Path(tempfile.mkdtemp())
SHOTS = Path(os.environ.get("BOLT_SHOTS") or Path(__file__).with_name("shots"))
SHOTS.mkdir(exist_ok=True)
bot.CONFIG_PATH, bot.REMINDERS_PATH = tmp / "config.json", tmp / "reminders.json"
US = tmp / "skills"; US.mkdir(); (US / "data").mkdir()
skills.SKILLS_DIR, skills.DATA_DIR = US, US / "data"
bot.get_secret = bot.read_secret = lambda k: ""
bot.set_secret = lambda k, v: None
bot.CONFIG_PATH.write_text(json.dumps({"alert_port": 5918, "link_enabled": False, "explorer_menu": False, "listen": False,
    "notifications": True, "voice_on": False, "provider": "none", "update_check": False, "name": "Sparky"}))
bot.Bot.refresh_apps = lambda self: None
b = bot.Bot()


def pump(s=0.3):
    e = time.time() + s
    while time.time() < e:
        app.processEvents(); time.sleep(0.01)


def shot(w, name):
    w.grab().save(str(SHOTS / f"{name}.png"))


def key(w, k, text=""):
    app.sendEvent(w, QKeyEvent(QKeyEvent.KeyPress, k, Qt.NoModifier, text))
    pump(0.25)


pump(1)
N.add("Photosynthesis\n• plants turn light into sugar\n• it happens in the leaves")
N.add("Wifi password is on the router")

# ---------------------------------------------------------------- the menu window
b.open_menu()
w = b.menu_win
pump(0.5)
nav = [(w.nav.item(i).text(), w.nav.item(i).data(Qt.UserRole + 1)) for i in range(w.nav.count())]
heads = [t for t, k in nav if k == M.NavDelegate.HEAD]
assert heads == ["Every day", "Do things", "Bolt"], heads
assert [t for t, k in nav if k != M.NavDelegate.HEAD][:4] == ["Home", "Reminders", "To-dos", "Notes"], nav
assert w.badges.get("Notes") == 2, w.badges
shot(w, "menu_home")
for i, (t, k) in enumerate(nav):          # every page opens and is the one shown
    if k == M.NavDelegate.PAGE:
        w.nav.setCurrentRow(i)
        pump(0.15)
        assert w.page().TITLE == t, (t, w.page().TITLE)
print("every page opens:", len([1 for _, k in nav if k == M.NavDelegate.PAGE]))

# Look and voice opens Customize and stays where you were
opened = []
b.open_customize = lambda: opened.append(1)
w.nav.setCurrentRow(w._nav_row("Habits"))
w.nav.setCurrentRow(w._nav_row(M.LOOK))
pump(0.2)
assert opened and w.page().TITLE == "Habits" and w.nav.currentItem().text() == "Habits"
w.open_at("look")
assert len(opened) == 2

# the find box
def shown():
    return [w.nav.item(i).text() for i in range(w.nav.count()) if not w.nav.item(i).isHidden()]

w.find.setText("wheel")
assert shown() == ["Bolt", "Settings"], shown()
w.find.setText("theme")
assert "Settings" in shown() and M.LOOK in shown(), shown()
w.find.setText("clipboard")
assert "Clipboard" in shown() and "Home" not in shown(), shown()
shot(w, "menu_find")
w.find.returnPressed.emit()
pump(0.1)
assert w.page().TITLE == "Clipboard"
w.find.setText("zzzz nothing")
assert shown() == [], shown()
w.find.clear()
assert len(shown()) == w.nav.count()

# Settings: switches stay in step with the bot's own settings
w.open_at("settings")
pump(0.3)
sp = w.pages["Settings"]
sw = {s.accessibleName(): s for s in sp.findChildren(M.Switch)}
assert {"Talk out loud", "Sounds and chatter", "Pixel effects", "Quick wheel", "Pass on notifications"} <= set(sw), sw.keys()
sw["Talk out loud"].click(); pump(0.1)
assert b.voice_action.isChecked() and b.cfg["voice_on"] is True
b.voice_action.setChecked(False); pump(0.1)
assert not sw["Talk out loud"].isChecked()
sw["Sounds and chatter"].click(); pump(0.1)                    # sounds off = muted
assert b.cfg["muted"] is True and b.mute_action.isChecked()
sw["Sounds and chatter"].click(); pump(0.1)
assert b.cfg["muted"] is False
sw["Pass on notifications"].click(); pump(0.1)
assert b.cfg["notifications"] is False
sw["Pass on notifications"].click()
sp.themes["ocean"].click(); pump(0.3)
assert b.cfg["theme"] == "ocean" and themes.name() == "ocean" and sp.themes["ocean"].isChecked()
assert json.loads(bot.CONFIG_PATH.read_text())["theme"] == "ocean"
shot(w, "settings_ocean")
sp.themes["auto"].click(); pump(0.3)
assert themes.name() == "tech"
shot(w, "settings")

# Notes: open, edit, new, delete with undo
w.open_at("notes")
pump(0.3)
npg = w.pages["Notes"]
assert npg.list.count() == 2 and npg.cur is not None
first = npg.cur
assert npg.edit.toPlainText().startswith(N.everything()[0]["text"].split("\n")[0])
npg.edit.setPlainText(npg.edit.toPlainText() + "\n• and it makes oxygen"); pump(0.1)
assert npg.save_btn.isEnabled()
npg.save(); pump(0.1)
assert "oxygen" in next(n["text"] for n in N.everything() if n["id"] == first)
npg.new(); npg.edit.setPlainText("Plumber Tuesday at 10"); npg.save(); pump(0.1)
assert len(N.everything()) == 3 and npg.list.count() == 3
npg.find.setText("plumber"); pump(0.1)
assert npg.list.count() == 1
npg.find.clear(); pump(0.1)
gone = npg.cur
npg.delete(); pump(0.1)
assert len(N.everything()) == 2 and npg.undo_bar.isVisible() and "Plumber" in npg.undo_text.text()
shot(w, "notes_undo")
npg.undo(); pump(0.1)
assert len(N.everything()) == 3 and any("Plumber" in n["text"] for n in N.everything()) and not npg.undo_bar.isVisible()
assert gone not in [n["id"] for n in N.everything()]           # a new id: the old one stays deleted on the phone
w._badges()
assert w.badges["Notes"] == 3
npg.list.setCurrentRow(0); pump(0.1)
shot(w, "notes")

# a plugin page goes under Plugins, and away again
fake = types.SimpleNamespace(key="fakeplug", name="Fake", module=types.SimpleNamespace(make_page=lambda ctx: QLabel("hello from a plugin")))
b.skill_mgr.plugins.pages = lambda: [(fake, "Weather board", "🌦")]
w.open_at("weather")
pump(0.2)
assert "Plugins" in shown() and w.page().TITLE == "Weather board", shown()
shot(w, "menu_plugin")
b.skill_mgr.plugins.pages = lambda: []
w.open_at("home")
assert "Plugins" not in shown() and "Weather board" not in shown() and w.page().TITLE == "Home"
w.hide()

# ---------------------------------------------------------------- the quick wheel
area = b.area()
b.move(area.center().x() - b.width() // 2, area.bottom() - b.height() + 1)     # on the taskbar
pump(0.2)
b.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(10, 10), b.mapToGlobal(QPoint(10, 10))))
pump(0.4)
wh = b.wheel
assert wh.isVisible() and wh.arc and len(wh.spots) == 8
assert all(p.y() < wh.centre.y() + 1 for p, _ in wh.spots), "on the taskbar it fans out above him"
assert wh.geometry().bottom() <= area.bottom() and wh.geometry().top() >= area.top()
key(wh, Qt.Key_Right)
assert wh.hover == 0
shot(wh, "wheel_taskbar")
key(wh, Qt.Key_8, "8")                                          # Tricks: a wheel of its own
assert wh.isVisible() and wh.stack[-1][0] == "Tricks" and len(wh.spots) == 8
shot(wh, "wheel_tricks")
key(wh, Qt.Key_Escape)
assert wh.isVisible() and len(wh.stack) == 1
key(wh, Qt.Key_4, "4")                                          # Remind me: the chat box, ready for the rest
assert not wh.isVisible() and b.chat.isVisible() and b.chat.input.text() == "remind me ", b.chat.input.text()
b.chat.close_box(); pump(0.2)

from PySide6.QtWidgets import QWidget
spot = QWidget()                     # out on the desktop (where he flies or perches): a full circle
spot.setGeometry(area.center().x() - b.width() // 2, area.center().y() - b.height() // 2, b.width(), b.height())
wh.open_for(spot)
pump(0.4)
assert wh.isVisible() and not wh.arc
assert min(p.y() for p, _ in wh.spots) < wh.centre.y() < max(p.y() for p, _ in wh.spots)
wh.hover = 2
wh.update()
shot(wh, "wheel_desktop")
key(wh, Qt.Key_Escape)
assert not wh.isVisible()

spot.setGeometry(area.left(), area.bottom() - b.height() + 1, b.width(), b.height())   # in the corner: slid in, nothing off screen
wh.open_for(spot)
pump(0.4)
g = wh.geometry()
assert g.left() >= area.left() and all(wh.mapToGlobal(p.toPoint()).x() - 30 >= area.left() for p, _ in wh.spots)
key(wh, Qt.Key_Escape)

listed = []                                                      # Shift, or the wheel turned off: the full list
b.menu.exec = lambda pos: listed.append(pos)
b.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(10, 10), b.mapToGlobal(QPoint(10, 10)), Qt.ShiftModifier))
b.cfg["quick_wheel"] = False
b.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(10, 10), b.mapToGlobal(QPoint(10, 10))))
assert len(listed) == 2 and not wh.isVisible()
# Memories: what he remembers, added here or said, forgotten here
import sync_core as S
S.remember(b.sync_state, "my dog is called Max", 1000)
S.remember(b.sync_state, "Drinks tea every morning", 1001, "auto")
w.show()
w.open_at("memories")
pump(0.3)
mp = w.pages["Memories"]
assert mp.list.count() == 2 and mp.list.item(0).text().startswith("✨"), [mp.list.item(i).text() for i in range(mp.list.count())]
mp.add_box.setText("Plays the piano"); mp.add(); pump(0.1)
assert mp.list.count() == 3 and "Plays the piano" in [m["t"] for m in S.memories(b.sync_state)]
shot(w, "memories_page")
mp.list.item(0).setSelected(True); mp.forget(); pump(0.1)
assert [m["t"] for m in S.memories(b.sync_state)] == ["my dog is called Max", "Drinks tea every morning"]
mp.learn.click(); pump(0.1)
assert b.cfg["learn_on_own"] is False
print("MENU UI OK ->", SHOTS)
os._exit(0)
