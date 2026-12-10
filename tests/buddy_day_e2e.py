"""Your day on a real offscreen Bolt: moods, streak coins, the evening recap, "what did I do today?", routine ideas from
habits (made into real routines), and sharing a notepad page with a bot friend. Pictures go to tests/shots/ (or BOLT_SHOTS).
Run: python tests/buddy_day_e2e.py"""
import json, os, sys, tempfile, time
from datetime import date, datetime, timedelta
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from pathlib import Path
from PySide6.QtWidgets import QApplication
app = QApplication([])
import bot, skills, notes as N, buddy_day, routine_triggers, pet_core

tmp = Path(tempfile.mkdtemp())
SHOTS = Path(os.environ.get("BOLT_SHOTS") or Path(__file__).with_name("shots"))
SHOTS.mkdir(exist_ok=True)
bot.CONFIG_PATH, bot.REMINDERS_PATH = tmp / "config.json", tmp / "reminders.json"
US = tmp / "skills"; US.mkdir(); (US / "data").mkdir()
skills.SKILLS_DIR, skills.DATA_DIR = US, US / "data"
bot.SKILL_DATA_DIR = US / "data"
bot.get_secret = bot.read_secret = lambda k: ""
bot.set_secret = lambda k, v: None
bot.CONFIG_PATH.write_text(json.dumps({"alert_port": 5917, "link_enabled": False, "explorer_menu": False, "listen": False,
    "notifications": False, "voice_on": False, "provider": "none", "update_check": False, "name": "Sparky"}))
bot.Bot.refresh_apps = lambda self: None
b = bot.Bot()
said = []
real_say = b.say
b.say = lambda text, secs=8, voice=True: (said.append(text), real_say(text, secs, voice=False))


def pump(s=0.3):
    e = time.time() + s
    while time.time() < e:
        app.processEvents(); time.sleep(0.01)


def ask(text):
    """Through the skills, the way the chat does it."""
    got = {}
    con = b.skill_mgr.reply.connect(lambda r, t, v: got.setdefault("r", r))
    if not b.skill_mgr.try_handle(text, first=True):
        assert b.skill_mgr.try_handle(text), f"nothing heard {text!r}"
    end = time.time() + 10
    while "r" not in got and time.time() < end:
        pump(0.02)
    b.skill_mgr.reply.disconnect(con)
    if got.get("r") is None and "r" in got:            # a first skill passed: the rest have a go
        got.clear()
        con = b.skill_mgr.reply.connect(lambda r, t, v: got.setdefault("r", r))
        b.skill_mgr.try_handle(text)
        while "r" not in got and time.time() < end:
            pump(0.02)
        b.skill_mgr.reply.disconnect(con)
    print(f"  {text!r} -> {got.get('r')!r}"[:230])
    return got.get("r") or ""


class Clock(datetime):
    at = datetime(2026, 12, 9, 9, 0)

    @classmethod
    def now(cls, tz=None):
        return cls.at


pump(1.5)
assert hasattr(b, "day_log") and hasattr(b, "pages") and b.link.page_handler == b.pages.receive

# ---------------------------------------------------------------- things done count, and a streak pays
day = [date.today() - timedelta(days=2)]
b.day_log.today = lambda: day[0]
b.did("focus"); b.did("focus_min", 25)
day[0] += timedelta(days=1)
b.did("reminder")
day[0] += timedelta(days=1)
coins = pet_core.status(b.pet)[3]
N.add("Groceries\n• eggs")                           # notes count by themselves
pump(0.5)
assert b.day_log.day()["note"] == 1, b.day_log.day()
assert pet_core.status(b.pet)[3] >= coins + 10, "3 days in a row: 10 coins"
assert any("3 days in a row" in s for s in said), said
r = ask("what did I do today")
assert "1 note written" in r and "3 days in a row" in r, r
r = ask("what did I do yesterday")
assert "1 reminder done" in r, r
r = ask("what's my streak")
assert "3 days in a row" in r and "4 more" in r, r

# ---------------------------------------------------------------- moods
buddy_day.datetime = Clock
b.day_log.data["days"].get(day[0].isoformat(), {}).pop("first", None)
said.clear()
b._moods()
assert said and ("morning" in said[-1].lower()) and "3 days in a row" in said[-1], said
said.clear()
Clock.at = datetime(2026, 12, 9, 23, 30)
b._moods()
assert said and ("late" in said[-1] or "yawn" in said[-1].lower() or "sleepy" in said[-1]), said
said.clear()
b._moods()
assert not said, "once a night"
Clock.at = datetime(2026, 12, 10, 15, 0)
b._mood["stretch"] = buddy_day.STRETCH - 60
b._moods()
assert said and ("two hours" in said[-1].lower() or "stretch" in said[-1].lower() or "Break" in said[-1]), said
said.clear()


class Bat:
    percent, power_plugged = 12, False
import psutil
psutil.sensors_battery = lambda: Bat
b._moods()
assert said and "12%" in said[-1], said
said.clear()
b._moods()
assert not said, "says it once"
Bat.power_plugged = True
b._moods()
assert not b._mood["battery"]
# the evening recap, once
Clock.at = datetime(2026, 12, 10, 21, 5)
b._evening()
assert said and said[-1].startswith("🌙"), said
said.clear()
b._evening()
assert not said

# ---------------------------------------------------------------- spotting habits → a routine
b.cfg["habit_watch"] = True
_d = date.today() - timedelta(days=16)
_d -= timedelta(days=_d.weekday())
mon = datetime(_d.year, _d.month, _d.day).timestamp()
for d in range(10):
    t0 = mon + (d + 2 * (d // 5)) * 86400
    b.habit_watch.data["ev"].append([t0 + 9 * 3600 + (d % 3) * 240, "open", "spotify.exe"])
    b.habit_watch.data["ev"].append([t0 + 14 * 3600, "open", "code.exe"])
    b.habit_watch.data["ev"].append([t0 + 14 * 3600 + 60, "open", "chrome.exe"])
b.habit_watch._save()
Clock.at = datetime.now().replace(hour=11)
b.habit_watch.data["asked"] = ""
b._offer_habit()
assert b.habit_offer and said and "💡" in said[-1], said
first = b.habit_offer
r = ask("make it a routine")
assert "Made a routine" in r, r
routines = json.loads((US / "data" / "routines.json").read_text(encoding="utf-8"))
name = next(k for k in routines if "at" in k)
assert routines[name][0].startswith("open "), routines
trig = routine_triggers.of(US / "data", name)["triggers"]
assert trig and trig[0]["kind"] == "time" and trig[0]["at"] == first["at"], trig
assert first["key"] not in {s["key"] for s in b.habit_watch.suggestions()}
r = ask("any routine ideas")
assert "💡" in r, r
r = ask("no thanks")
assert "won't suggest" in r and not b.habit_watch.suggestions(), r
assert not any(sk.key == "my_day" for sk, _ in b.skill_mgr.candidates("no thanks")), "with nothing offered, \"no thanks\" isn't ours"

# the Habits page: streak and today on top, your habits, then the ones Bolt spotted with an idea in them
b.habit_watch.data["no"] = []
b.habit_watch._save()
import bolt_menu
from PySide6.QtWidgets import QLabel as QL
b.open_menu("habits")
pump(0.5)
win = b.menu_win
win.resize(900, 760)
win.show()
pump(0.6)
page = next(p for p in win.findChildren(bolt_menu.HabitsPage))
page.refresh(True)
pump(0.3)
texts = [w.text() for w in page.findChildren(QL)]
assert any("3 days in a row" in t for t in texts), [t for t in texts if t][:30]
assert any("Habits Bolt spotted" in t for t in texts) and any("VS Code and Chrome" in t for t in texts), [t for t in texts if t][:40]
win.grab().save(str(SHOTS / "habits_page.png"))
sw = next(w for w in page.findChildren(bolt_menu.Switch) if w.isChecked())
make = next(w for w in page.findChildren(__import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton) if w.text() == "Make it")
make.click()
pump(0.4)
assert "Made a routine" in page.note.text(), page.note.text()
s_page = next((p for p in win.findChildren(bolt_menu.SettingsPage)), None)
if s_page:
    assert not any("Spot things I do often" == w.text() for w in s_page.findChildren(QL)), "moved off Settings"
win.hide()
r = ask("forget what you've seen")
assert "Forgotten" in r and b.habit_watch.count() == (0, 0)
r = ask("stop spotting my habits")
assert b.cfg["habit_watch"] is False

# ---------------------------------------------------------------- sharing a page with a bot friend
b.link.friends["f00d"] = {"name": "Sam", "pub": "x"}
b.link.friends["ph01"] = {"name": "My phone", "pub": "y", "share": True}
b.link.display = lambda fid: {"f00d": "Sam", "ph01": "My phone"}.get(fid, fid)
b.link.is_online = lambda fid: True
sent = []
b.link._call = lambda fid, path, obj, timeout=0: (sent.append((fid, path, obj)), {"ok": True})[1]
g = next(n for n in N.everything() if n["text"].startswith("Groceries"))
b.show_notepad(g["id"])
pump(0.4)
r = ask("share this page with sam")
assert "Shared \"Groceries\" with Sam" in r, r
pump(0.5)
assert b.pages.shared_with(g["id"]) == ["f00d"] and sent and sent[-1][1] == "/page" and sent[-1][2]["page"]["text"] == g["text"], sent
assert b.notepad.with_.text() == "👥 Sam"
r = ask("share this page with my phone")
assert "don't have a bot friend called my phone" in r, "your own devices aren't friends to share with"
# Sam writes on it
said.clear()
res = b.pages.receive("f00d", {"page": {"id": g["id"], "text": "Groceries\n• eggs\n• milk (Sam)", "c": g["c"], "u": g["u"] + 10_000}})
pump(0.5)
assert res["ok"] and b.notepad.edit.toPlainText().endswith("milk (Sam)"), b.notepad.edit.toPlainText()
assert any("Sam wrote on" in s for s in said), said
b.notepad.grab().save(str(SHOTS / "notepad_shared.png"))
# a new page from Sam pops up
said.clear()
b.pages.receive("f00d", {"page": {"id": "zz11zz11", "text": "Camping trip\n• tent", "c": 5, "u": 6}})
pump(0.5)
assert any("Sam shared a page with you" in s for s in said) and b.notepad.cur == "zz11zz11", said
r = ask("who is this page shared with")
assert "shared with Sam" in r, r
r = ask("stop sharing this page")
pump(0.5)
assert "Stopped sharing" in r and not b.pages.shared_with("zz11zz11") and sent[-1][2].get("gone"), r
print("BUDDY DAY E2E OK ->", SHOTS)
os._exit(0)
