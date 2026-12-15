"""A real offscreen Bolt: chat tabs in the pop-up, memories (told and learned), and sharing them with a phone,
first with this PC as the host and then with the phone as the host. Run: python tests/chats_e2e.py (ports 5929, 5985-5988)."""
import os, sys, json, tempfile, threading, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))       # the repo
from pathlib import Path
from PySide6.QtWidgets import QApplication
app = QApplication([])
import bot, botlink, skills, sync_core as S
tmp = Path(tempfile.mkdtemp())
bot.CONFIG_PATH, bot.REMINDERS_PATH = tmp / "config.json", tmp / "reminders.json"
US = tmp / "skills"; US.mkdir(); (US / "data").mkdir()
skills.SKILLS_DIR, skills.DATA_DIR = US, US / "data"
(US / "data" / "lists.json").write_text(json.dumps({"lists": {"shopping": ["milk"]}}))
SEC = {}
bot.get_secret = lambda k: SEC.get(k, "") if k == "link_key" else ""
bot.read_secret = bot.get_secret
bot.set_secret = lambda k, v: SEC.__setitem__(k, v)
botlink.broadcast_addresses = lambda: {"127.0.0.1"}
botlink.local_addrs = lambda: []
botlink.UDP_PORT = 5986
bot.CONFIG_PATH.write_text(json.dumps({"alert_port": 5929, "link_enabled": False, "link_port": 5987, "explorer_menu": False, "listen": False,
    "notifications": False, "voice_on": False, "provider": "none", "update_check": False, "name": "Sparky",
    "skills": {"weather": {"city": "Denver", "units": "fahrenheit"}}}))
bot.Bot.refresh_apps = lambda self: None
b = bot.Bot()
shots = os.environ.get("BOLT_SHOTS")


def pump(s=0.3):
    e = time.time() + s
    while time.time() < e:
        app.processEvents(); time.sleep(0.01)


def texts(tab):
    return [m["t"] for m in S.messages(b.sync_state, tab)]


pump(1)
c = b.chat
c.resize(380, 380)
c.show()
pump(.2)
assert [c.tabs.tabText(i) for i in range(c.tabs.count())] == ["Chat", "Watch"], "the fixed tabs"

# what you and he say is kept in the open tab
c.add("You", "hello there")
c.add("Sparky", "")
c.add_stream("Hi! ")
c.add_stream("How are you?")
c.end_stream()
c.note("Connected to nothing.")
assert texts("main") == ["hello there", "Hi! How are you?"], texts("main")
assert b.history == [{"role": "user", "content": "hello there"}, {"role": "assistant", "content": "Hi! How are you?"}]

# a new tab is its own conversation
b.new_chat_tab(); pump(.1)
t2 = b.chat_tab
assert t2 not in ("main", "watch") and c.tabs.tabText(c.tabs.currentIndex()) == "Chat 2"
assert b.history == [] and "hello there" not in c.log.toPlainText()
c.add("You", "homework help please")
assert texts(t2) == ["homework help please"]
c.tabs.setCurrentIndex(0); pump(.1)
assert b.chat_tab == "main" and "hello there" in c.log.toPlainText() and "Connected to nothing" in c.log.toPlainText()
assert "homework" not in c.log.toPlainText()
if shots:
    c.grab().save(os.path.join(shots, "chat_tabs.png"))
b.chat_tab_action(t2, "close"); pump(.1)
assert t2 not in [k for k, _ in S.tabs(b.sync_state)] and c.tabs.count() == 2
c.tabs.setCurrentIndex(0); pump(.1)

# memories: told, and the AI's prompt has them
b.on_user_message("remember that my cat is called Luna"); pump(.2)
assert [m["t"] for m in S.memories(b.sync_state)] == ["my cat is called Luna"], S.memories(b.sync_state)
assert "Luna" in b.system_prompt()
b.on_user_message("what do you remember about me"); pump(.2)
assert "Luna" in texts("main")[-1], texts("main")

# ...and learned on his own after a few messages
asked = []


def fake_ai(msgs, temperature=None):
    asked.append(msgs)
    return 'Sure: ["Drinks tea every morning", "my cat is called Luna"]'


b.ai_text = fake_ai
for i in range(3):
    c.add("You", f"I always have tea in the morning {i}")
    c.add("Sparky", f"Tea is lovely {i}")
end = time.time() + 5
while not any(m["s"] == "auto" for m in S.memories(b.sync_state)) and time.time() < end:
    pump(.05)
mems = S.memories(b.sync_state)
assert [m["t"] for m in mems] == ["my cat is called Luna", "Drinks tea every morning"], mems
assert "Luna" in asked[0][1]["content"], "he's told what he already knows"

# the phone: a second bot link, sharing with this PC (the host to begin with)
b.link.start()
psec = {}
ph = botlink.BotLink({"name": "Phone", "link_enabled": True, "look": {"animal": "frog"}}, lambda c: None, lambda k: psec.get(k),
                     psec.__setitem__, port=5988, udp_port=5985)
common = {"look": {}, "host": "t", "ip": "127.0.0.1", "auto_accept": False, "addrs": [], "added": 0}
b.link.friends[ph.id] = {"name": "Phone", "pub": ph.pub, "port": 5988, "share": True, **common}
ph.friends[b.link.id] = {"name": "Sparky", "pub": b.link.pub, "port": 5987, "share": True, **common}
ph.start()
phone = {"state": S.empty()}


def phone_sync():
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", ph._call(b.link.id, "/sync", {"rev": "", "state": phone["state"]})))
    th.start()
    while th.is_alive():
        pump(0.02)
    got = out["r"]
    phone["state"], _ = S.merge(phone["state"], S.clean(got["state"]), int(time.time() * 1000), theirs_win=True)
    return got


phone_sync()
p = phone["state"]
assert [m["t"] for m in S.messages(p, "main")][:2] == ["hello there", "Hi! How are you?"], "the phone gets the chats"
assert len(S.memories(p)) == 2 and S.kv(p, "lists") == {"shopping": ["milk"]} and S.kv(p, "weather")["city"] == "Denver"
S.add_msg(p, "watch", "u", "what time is it", int(time.time() * 1000))
S.add_msg(p, "watch", "a", "Snack o'clock!", int(time.time() * 1000))
S.remember(p, "Plays the piano", int(time.time() * 1000))
S.stamp_kv(p, "lists", {"shopping": ["milk", "eggs"]}, int(time.time() * 1000) + 5)
phone_sync(); pump(.3)
assert texts("watch") == ["what time is it", "Snack o'clock!"], texts("watch")
assert "Plays the piano" in [m["t"] for m in S.memories(b.sync_state)]
assert json.loads((US / "data" / "lists.json").read_text()) == {"lists": {"shopping": ["milk", "eggs"]}}, "lists come across"
c.tabs.setCurrentIndex(1); pump(.1)
assert "Snack o'clock" in c.log.toPlainText(), "the Watch tab shows the watch's chat"
c.tabs.setCurrentIndex(0); pump(.1)

# now the phone is the host: it answers, and this PC asks it
phone_sync()


def phone_answers(req):
    phone["state"], reply, _ = S.answer(phone["state"], req["obj"], int(time.time() * 1000))
    ph.decide(req["token"], reply)


ph.sync_request.connect(phone_answers)
b.make_host(ph.id)
assert not b.is_host() and b.host_id() == ph.id
end = time.time() + 8
while S.host(phone["state"]) != ph.id and time.time() < end:
    pump(.05)
assert S.host(phone["state"]) == ph.id, "the host change reaches the phone"
S.add_msg(phone["state"], "main", "u", "typed on the phone", int(time.time() * 1000))
S.rename_tab(phone["state"], "main", "Everyday", int(time.time() * 1000))
b.sync_with_host()
end = time.time() + 8
while "typed on the phone" not in texts("main") and time.time() < end:
    pump(.05)
assert "typed on the phone" in texts("main"), texts("main")
assert c.tabs.tabText(0) == "Everyday" and "typed on the phone" in c.log.toPlainText()
c.add("You", "typed on the PC")
b.sync_with_host()
end = time.time() + 8
while "typed on the PC" not in [m["t"] for m in S.messages(phone["state"], "main")] and time.time() < end:
    pump(.05)
assert "typed on the PC" in [m["t"] for m in S.messages(phone["state"], "main")], "the PC sends to the host"
assert "In step" in b.client_status(), b.client_status()
if shots:
    c.grab().save(os.path.join(shots, "chat_tabs_synced.png"))

# and back: this PC is the host again
b.make_host(b.link.id)
end = time.time() + 8
while S.host(phone["state"]) != b.link.id and time.time() < end:
    pump(.05)
assert S.host(phone["state"]) == b.link.id and b.is_host(), "the old host hears it's not the host any more"
b.quit()
print("CHATS E2E OK"); sys.stdout.flush(); os._exit(0)
