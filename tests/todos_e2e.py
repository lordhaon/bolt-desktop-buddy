"""A real offscreen Bolt: to-dos that earn XP (said and in Menu → To-dos), the old to-do list moving over, finished
reminders paying, and the to-dos and XP reaching a phone that shares the bot. Run: python tests/todos_e2e.py
(ports 5939, 5995-5998)."""
import os, sys, json, tempfile, threading, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))       # the repo
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
app = QApplication([])
import bot, botlink, skills, pet_core, sync_core as S
tmp = Path(tempfile.mkdtemp())
bot.CONFIG_PATH, bot.REMINDERS_PATH = tmp / "config.json", tmp / "reminders.json"
US = tmp / "skills"; US.mkdir(); (US / "data").mkdir()
skills.SKILLS_DIR, skills.DATA_DIR = US, US / "data"
(US / "data" / "lists.json").write_text(json.dumps({"lists": {"shopping": ["milk"], "to-do": ["water the plants", "book the dentist"]}}))
SEC = {}
bot.get_secret = lambda k: SEC.get(k, "") if k == "link_key" else ""
bot.read_secret = bot.get_secret
bot.set_secret = lambda k, v: SEC.__setitem__(k, v)
botlink.broadcast_addresses = lambda: {"127.0.0.1"}
botlink.local_addrs = lambda: []
botlink.UDP_PORT = 5996
bot.CONFIG_PATH.write_text(json.dumps({"alert_port": 5939, "link_enabled": False, "link_port": 5997, "explorer_menu": False, "listen": False,
    "notifications": False, "voice_on": False, "provider": "none", "update_check": False, "name": "Sparky"}))
bot.Bot.refresh_apps = lambda self: None
b = bot.Bot()
shots = os.environ.get("BOLT_SHOTS")


def pump(s=0.3):
    e = time.time() + s
    while time.time() < e:
        app.processEvents(); time.sleep(0.01)


def said():
    return [m["t"] for m in S.messages(b.sync_state, "main") if m["r"] == "a"][-1]


def xp():
    return pet_core.total_xp(b.pet)


def todo(word):
    return next(t for t in S.todos(b.sync_state) if word in t["t"])


pump(1)
# the old "to-do" list moved over (and can pay straight away); the shopping list stayed
assert [t["t"] for t in S.todos(b.sync_state)] == ["water the plants", "book the dentist"], S.todos(b.sync_state)
assert json.loads((US / "data" / "lists.json").read_text()) == {"lists": {"shopping": ["milk"]}}

# said: add (sized), show, tick off
b.on_user_message("add a big to-do: edit the video"); pump(.1)
assert todo("video")["z"] == "big" and "+35 XP" in said(), said()
b.on_user_message("add call the plumber to my to-do list"); pump(.1)
assert todo("plumber")["z"] == "normal"
b.on_user_message("add a quick task answer that text"); pump(.1)
assert todo("text")["z"] == "quick"
b.on_user_message("add call the plumber to my to-do list"); pump(.1)
assert "already" in said() and len(S.todos(b.sync_state)) == 5
b.on_user_message("what's on my to-do list"); pump(.1)
assert "💪 edit the video" in said() and "⚡ answer that text" in said(), said()

x0 = xp()
b.on_user_message("I did water the plants"); pump(.1)
assert xp() == x0 + 20 and "+20 XP" in said() and todo("plants")["d"], (xp(), said())
assert b.day_log.day().get("todo") == 1, "it counts for today"
b.on_user_message("I did call the plumber"); pump(.1)                 # only just added: done, but no XP
assert xp() == x0 + 20 and todo("plumber")["d"] and "No XP" in said(), said()
b.on_user_message("I did my homework"); pump(.1)                       # not a to-do: left for the AI
assert "homework" not in said()

# a to-do that's been waiting pays by its size, once
todo_id = todo("video")["id"]
b.sync_state["todo"][todo_id]["c"] -= S.TODO_MIN_AGE
b.on_user_message("done with the video"); pump(.1)
assert xp() == x0 + 55 and "+35 XP" in said(), said()
S.untick_todo(b.sync_state, todo_id, int(time.time() * 1000))
assert b.tick_todo(todo_id).startswith("✅") and xp() == x0 + 55, "ticking it again pays nothing"
b.on_user_message("remove answer that text from my to-do list"); pump(.1)
assert "answer that text" not in [t["t"] for t in S.todos(b.sync_state)]
b.on_user_message("what level am I"); pump(.1)
assert said().startswith("⭐ Level"), said()

# a finished reminder pays 10
x1 = xp()
b.on_reminder_done(); pump(.1)
assert xp() == x1 + 10, xp() - x1

# Menu → To-dos: add, tick (pays when it's waited), the level bar
b.open_menu("To-dos"); pump(.3)
win = b.menu_win
page = win.pages["To-dos"]
page.add_box.setText("plan next week's posts")
page.size.setCurrentIndex(2)
page.add(); pump(.1)
assert todo("posts")["z"] == "big"
b.sync_state["todo"][todo("posts")["id"]]["c"] -= S.TODO_MIN_AGE
x2 = xp()
row = next(i for i in range(page.list.count()) if "posts" in page.list.item(i).text())
page.list.item(row).setCheckState(Qt.Checked); pump(.2)
assert xp() == x2 + 35 and todo("posts")["d"]
assert "done today" in page.count.text() and page.bar.maximum() > 0, page.count.text()
if shots:
    win.grab().save(os.path.join(shots, "todos.png"))

# the phone: a second bot link sharing the bot gets the to-dos and the XP; one it ticks off comes back
b.link.start()
psec = {}
ph = botlink.BotLink({"name": "Phone", "link_enabled": True, "look": {"animal": "frog"}}, lambda c: None, lambda k: psec.get(k),
                     psec.__setitem__, port=5998, udp_port=5995)
common = {"look": {}, "host": "t", "ip": "127.0.0.1", "auto_accept": False, "addrs": [], "added": 0}
b.link.friends[ph.id] = {"name": "Phone", "pub": ph.pub, "port": 5998, "share": True, **common}
ph.friends[b.link.id] = {"name": "Sparky", "pub": b.link.pub, "port": 5997, "share": True, **common}
ph.start()
phone = {"state": S.empty()}


def phone_sync():
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", ph._call(b.link.id, "/sync", {"rev": "", "state": phone["state"]})))
    th.start()
    while th.is_alive():
        pump(0.02)
    phone["state"], _ = S.merge(phone["state"], S.clean(out["r"]["state"]), int(time.time() * 1000), theirs_win=True)


phone_sync()
p = phone["state"]
assert [t["t"] for t in S.todos(p) if not t["d"]] == ["book the dentist"], S.todos(p)
assert pet_core.total_xp(p["pet"]) == xp(), "the XP comes across"
k = S.todos(p)[0]["id"]
earned = S.tick_todo(p, k, int(time.time() * 1000))
assert earned == 20, earned                                            # it was on the old list, so it's been waiting
pet_core.earn(p["pet"], "phone1234", earned)
phone_sync()
pump(.5)
assert todo("dentist")["d"] and todo("dentist")["p"] == 1, "ticked on the phone"
assert pet_core.total_xp(b.pet) == pet_core.total_xp(p["pet"]), "and its XP"
assert b.tick_todo(k) == "", "already done here too"
print("TODOS E2E OK")
os._exit(0)
