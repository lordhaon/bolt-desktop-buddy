"""A real offscreen Bolt: notes said to him, notes he writes with the AI, and a phone syncing them over the bot link.
Run: python tests/notes_e2e.py (needs ports 5919 and 5995-5998 free)."""
import os, sys, json, tempfile, threading, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))       # the repo
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QGuiApplication
app = QApplication([])
import bot, botlink, skills, notes as N, sync_core as S
tmp = Path(tempfile.mkdtemp())
bot.CONFIG_PATH, bot.REMINDERS_PATH = tmp / "config.json", tmp / "reminders.json"
US = tmp / "skills"; US.mkdir(); (US / "data").mkdir()
skills.SKILLS_DIR, skills.DATA_DIR = US, US / "data"
(US / "data" / "lists.json").write_text(json.dumps({"lists": {"shopping": ["milk"]}, "notes": [{"t": 1700000000, "text": "old note from 2.6"}]}))
SEC = {}
bot.get_secret = lambda k: SEC.get(k, "") if k == "link_key" else ""
bot.read_secret = bot.get_secret
bot.set_secret = lambda k, v: SEC.__setitem__(k, v)
bot.broadcast = None
botlink.broadcast_addresses = lambda: {"127.0.0.1"}
botlink.local_addrs = lambda: []
botlink.UDP_PORT = 5996
bot.CONFIG_PATH.write_text(json.dumps({"alert_port": 5919, "link_enabled": False, "link_port": 5997, "explorer_menu": False, "listen": False,
    "notifications": False, "voice_on": False, "provider": "none", "update_check": False, "name": "Sparky"}))
bot.Bot.refresh_apps = lambda self: None
b = bot.Bot()


def pump(s=0.3):
    e = time.time() + s
    while time.time() < e:
        app.processEvents(); time.sleep(0.01)


def say(text):
    """What the Lists & notes skill answers (and any yes/no it asks: answered yes)."""
    sk = next(s for s in b.skill_mgr.skills if s.key == "lists")
    m = sk.pattern.search(text)
    assert m, text
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", sk.module.run(text, m, skills.SkillContext(b.skill_mgr, sk, text=text))))
    th.start()
    while th.is_alive():
        pump(0.02)
    r = out["r"]
    if isinstance(r, str) and r.endswith("(yes or no)"):
        a = b.skill_mgr.answer("yes")
        r = a[1]()
    pump(0.1)
    print(f"  {text!r} -> {r!r}"[:200])
    return r


pump(1)
assert [n["text"] for n in N.everything()] == ["old note from 2.6"], N.everything()       # moved over from lists.json
assert json.loads((US / "data" / "lists.json").read_text())["lists"] == {"shopping": ["milk"]}

# said
assert "Noted: call the plumber on Tuesday" in say("take a note: call the plumber on Tuesday")
assert "Noted" in say("jot this down: wifi password is on the router")
assert "milk" in say("what's on my shopping list")
r = say("read my notes"); assert "3 notes" in r and "call the plumber" in r
assert "router" in say("show my note about wifi")
assert "don't have a note" in say("show my note about zebras")

# written by Bolt (a stand-in AI)
asked = []
def fake_ai(msgs, temperature=None):
    asked.append(msgs)
    return "Photosynthesis\n• Plants turn light into sugar\n• Needs water and CO2\n• Makes oxygen"
b.ai_text = fake_ai
r = say("make notes on photosynthesis")
assert "Photosynthesis" in r and "on your phone" in r and "photosynthesis" in asked[-1][-1]["content"], r
assert N.find("photosynthesis")[0]["text"].startswith("Photosynthesis\n• Plants")
QGuiApplication.clipboard().setText("The meeting moved to Friday at 3pm in room 4. Bring the budget sheet.")
pump(.1)
r = say("make notes on what I copied")
assert "on what you copied" in r and "room 4" in asked[-1][-1]["content"], r
QGuiApplication.clipboard().setText("")
pump(.1)
assert "no text on the clipboard" in say("summarize my clipboard into a note")
S.add_msg(b.sync_state, b.chat_tab, "a", "Octopuses have three hearts.", int(time.time() * 1000))   # what he said last
assert "Saved what I said" in say("save that as a note")
assert N.find("octopuses")
def broken_ai(msgs, temperature=None):
    raise RuntimeError("I don't have a brain hooked up yet")
b.ai_text = broken_ai
assert "couldn't write notes" in say("make notes on volcanoes")
assert len(N.everything()) == 6, len(N.everything())

# deleting
assert "Deleted" in say("delete my note about octopuses")
assert not N.find("octopuses") and len(N.everything()) == 5

# the phone: a second bot link, sharing with this PC
b.link.start()
psec = {}
ph = botlink.BotLink({"name": "Phone", "link_enabled": True, "look": {"animal": "frog"}}, lambda c: None, lambda k: psec.get(k),
                     psec.__setitem__, port=5998, udp_port=5995)
common = {"look": {}, "host": "t", "ip": "127.0.0.1", "auto_accept": False, "addrs": [], "added": 0}
b.link.friends[ph.id] = {"name": "Phone", "pub": ph.pub, "port": 5998, "share": True, **common}
ph.friends[b.link.id] = {"name": "Sparky", "pub": b.link.pub, "port": 5997, **common}
ph.start()


def phone_sync(state):
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", ph._call(b.link.id, "/sync", {"rev": "", "state": state})))
    th.start()
    while th.is_alive():
        pump(0.02)
    return out["r"]


got = phone_sync(S.empty())
phone = S.clean(got["state"])
assert len(S.to_notes(phone)) == 5, S.to_notes(phone)                               # the phone gets every note
pn = S.to_notes(phone)
plumber = next(n for n in pn if "plumber" in n["text"])
wifi = next(n for n in pn if "wifi" in n["text"])
plumber["text"], plumber["u"] = "call the plumber on Wednesday", plumber["u"] + 10
pn = [n for n in pn if n["id"] != wifi["id"]] + [{"id": S.new_id(), "text": "Made on the phone", "c": 5, "u": int(time.time() * 1000)}]
S.stamp_notes(phone, pn, int(time.time() * 1000))
got = phone_sync(phone)
pump(.3)
texts = [n["text"] for n in N.everything()]
assert "call the plumber on Wednesday" in texts and "Made on the phone" in texts, texts       # edits and new ones come here
assert not any("wifi" in t for t in texts), texts                                                  # and deletions
assert len(texts) == 5, texts
# a note made here afterwards goes to the phone
say("take a note: buy a new kettle"); pump(.3)
got = phone_sync(S.clean(got["state"]))
assert any(n["text"] == "buy a new kettle" for n in S.to_notes(S.clean(got["state"])))
# and an older phone (it doesn't know notes) changes nothing
before = sorted(n["text"] for n in N.everything())
phone_sync({"rem": {}, "prof": {}}); pump(.3)
assert sorted(n["text"] for n in N.everything()) == before
ph.stop() if hasattr(ph, "stop") else None
b.quit()
print("NOTES E2E OK"); sys.stdout.flush(); os._exit(0)
