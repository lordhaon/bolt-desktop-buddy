"""A real offscreen Bolt talking to a pretend Discord (a local REST API and gateway): pairing with the code, strangers and
server messages ignored, answers coming back, "yes?" answered from Discord, pilot refused, voice messages fetched,
reconnecting and resuming, and a refused token reported.
Run: python tests/discord_e2e.py (ports 5951, 5952, 5953)."""
import os, sys, json, tempfile, threading, time, queue
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["BOLT_DISCORD_API"] = "http://127.0.0.1:5952/api/v10"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from PySide6.QtWidgets import QApplication
from websockets.sync.server import serve
app = QApplication([])
import bot, skills, safety, secrets_store, sync_core as S
tmp = Path(tempfile.mkdtemp())
safety.LOG_PATH = tmp / "actions.jsonl"
bot.CONFIG_PATH, bot.REMINDERS_PATH = tmp / "config.json", tmp / "reminders.json"
US = tmp / "skills"; US.mkdir(); (US / "data").mkdir()
skills.SKILLS_DIR, skills.DATA_DIR = US, US / "data"
TOKEN = "TESTTOKEN.abc"
SEC = {"discord_token": TOKEN}
bot.get_secret = bot.read_secret = secrets_store.get_secret = lambda k: SEC.get(k, "")
bot.set_secret = secrets_store.set_secret = lambda k, v: SEC.__setitem__(k, v)

# ------------------------------------------------------------------ the pretend Discord
sent, events, ops = [], queue.Queue(), []
seq = [0]
gw = {"identifies": 0, "resumes": 0, "kick": None}
VOICE = b"OggS-pretend-voice"


class API(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def _auth(self):
        if self.headers.get("Authorization") != f"Bot {TOKEN}":
            self._out(401, {"message": "401: Unauthorized", "code": 0})
            return False
        return True

    def do_GET(self):
        if self.path == "/voice.ogg":
            return self._out(200, VOICE, raw=True)
        if not self._auth():
            return
        if self.path.endswith("/gateway/bot"):
            return self._out(200, {"url": "ws://127.0.0.1:5953"})
        if self.path.endswith("/users/@me"):
            return self._out(200, {"id": "42", "username": "my_bolt"})
        if self.path.endswith("/oauth2/applications/@me"):
            return self._out(200, {"id": "4242"})
        self._out(404, {"message": "nope"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if not self._auth():
            return
        parts = self.path.split("/")
        if self.path.endswith("/messages"):
            sent.append((parts[-2], body["content"]))
            return self._out(200, {"id": "1"})
        self._out(204, None)

    def _out(self, code, obj, raw=False):
        data = obj if raw else (json.dumps(obj).encode() if obj is not None else b"")
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def gateway(ws):
    ws.send(json.dumps({"op": 10, "d": {"heartbeat_interval": 400}}))
    first = json.loads(ws.recv(timeout=5))
    ops.append(first["op"])
    if first["d"].get("token") != TOKEN:
        return ws.close(4004, "Authentication failed")
    if first["op"] == 2:
        gw["identifies"] += 1
        assert first["d"]["intents"] == 1 << 12
        seq[0] += 1
        ws.send(json.dumps({"op": 0, "t": "READY", "s": seq[0], "d": {"session_id": "sess1", "resume_gateway_url": "ws://127.0.0.1:5953",
                                                                     "user": {"id": "42"}, "application": {"id": "4242"}}}))
    else:
        gw["resumes"] += 1
        seq[0] += 1
        ws.send(json.dumps({"op": 0, "t": "RESUMED", "s": seq[0], "d": {}}))
    while True:
        if gw["kick"]:
            gw["kick"] = None
            ws.send(json.dumps({"op": 7, "d": None}))
            time.sleep(0.3)
            return
        try:
            m = json.loads(ws.recv(timeout=0.05))
            ops.append(m["op"])
            if m["op"] == 1:
                ws.send(json.dumps({"op": 11}))
        except TimeoutError:
            pass
        try:
            d = events.get_nowait()
        except queue.Empty:
            continue
        seq[0] += 1
        ws.send(json.dumps({"op": 0, "t": "MESSAGE_CREATE", "s": seq[0], "d": d}))


def incoming(user, text, chan=None, who="Pat", guild=None, **extra):
    d = {"id": str(time.time()), "channel_id": chan or f"dm{user}", "content": text,
         "author": {"id": str(user), "username": who.lower(), "global_name": who}, "attachments": []}
    if guild:
        d["guild_id"] = guild
    d.update(extra)
    events.put(d)


srv = ThreadingHTTPServer(("127.0.0.1", 5952), API)
threading.Thread(target=srv.serve_forever, daemon=True).start()
wss = serve(gateway, "127.0.0.1", 5953)
threading.Thread(target=wss.serve_forever, daemon=True).start()

bot.CONFIG_PATH.write_text(json.dumps({"alert_port": 5951, "link_enabled": False, "explorer_menu": False, "listen": False,
    "notifications": False, "voice_on": False, "provider": "none", "update_check": False, "name": "Sparky",
    "discord_enabled": True}))
bot.Bot.refresh_apps = lambda self: None
b = bot.Bot()
bad = []


def check(what, ok, info=None):
    print(("ok   " if ok else "FAIL ") + what)
    ok or bad.append(what) or (info is not None and print("     ", info))


def pump(s=0.3):
    e = time.time() + s
    while time.time() < e:
        app.processEvents(); time.sleep(0.01)


def wait(cond, secs=8):
    e = time.time() + secs
    while time.time() < e and not cond():
        app.processEvents(); time.sleep(0.02)
    return cond()


def to(chan, after):
    return [t for c, t in sent[after:] if c == chan]


ME, OTHER = 777, 999
DM = f"dm{ME}"
check("it connects and identifies", wait(lambda: b.dc.ready() and gw["identifies"] == 1 and b.dc.session == "sess1"))
check("the Test button finds the bot and the invite link", b.dc.test(TOKEN)[0]
      and b.dc.invite_url == "https://discord.com/oauth2/authorize?client_id=4242&scope=bot&permissions=0")
check("a wrong token is refused by Test", not b.dc.test("nope")[0])
n = len(sent)
incoming(ME, "hello?")
check("before pairing: asked for the code", wait(lambda: any("code" in t for t in to(DM, n))))
incoming(ME, f"my code is {b.dc_code}", guild="g1")
pump(1)
check("a code posted in a server doesn't link", not b.cfg.get("discord_user"))
incoming(ME, b.dc_code)
check("the right code in a DM links you", wait(lambda: b.cfg.get("discord_user") == str(ME)) and b.cfg.get("discord_name") == "Pat")
check("and says hi", wait(lambda: any("linked to your PC" in t for t in to(DM, n))))
check("the link is saved", json.loads(bot.CONFIG_PATH.read_text()).get("discord_user") == str(ME))

n = len(sent)
incoming(OTHER, b.dc_code, who="Stranger")
incoming(OTHER, "add rum to my shopping list", who="Stranger")
incoming(ME, "add gin to my shopping list", guild="g1")
pump(2)
check("strangers and server messages are ignored", not to(f"dm{OTHER}", n) and not to(DM, n)
      and "rum" not in json.dumps(S.todos(b.sync_state)) and "gin" not in json.dumps(S.todos(b.sync_state))
      and any("ignored a message" in a["what"] for a in safety.recent()))
incoming(42, "talking to myself", chan=DM, who="Bolt")
pump(1)
check("his own messages are ignored", not to(DM, n))

n = len(sent)
incoming(ME, "add milk to my shopping list")
check("a skill's answer comes back", wait(lambda: any("milk" in t.lower() for t in to(DM, n))))
n = len(sent)
incoming(ME, "remind me in 10 minutes to stretch")
check("reminders work", wait(lambda: any("stretch" in t.lower() for t in to(DM, n))) and any("stretch" in r["text"].lower() for r in b.reminders))
n = len(sent)
incoming(ME, "pilot: open calculator")
check("pilot is refused from Discord", wait(lambda: any("at the PC itself" in t for t in to(DM, n))))
n = len(sent)
incoming(ME, "clear my shopping list")
asked = wait(lambda: any("?" in t for t in to(DM, n)))
incoming(ME, "yes")
check("\"yes?\" is asked and answered in the DM", asked and wait(lambda: "milk" not in json.dumps(S.todos(b.sync_state)).lower()),
      to(DM, n))
check("Discord messages are logged", any(a["kind"] == "discord" for a in safety.recent()))

got = []
b.on_telegram_voice = lambda chat, audio, link=None: got.append((chat, audio, link))
incoming(ME, "", attachments=[{"url": "http://127.0.0.1:5952/voice.ogg", "content_type": "audio/ogg", "size": len(VOICE)}], flags=8192)
check("a voice message is fetched for Whisper", wait(lambda: got) and got[0][:2] == (DM, VOICE) and got[0][2] is b.dc)
got.clear()
incoming(ME, "", attachments=[{"url": "https://evil.example.com/x.ogg", "content_type": "audio/ogg", "size": 5}])
t0 = time.time()
check("but not from somewhere that isn't Discord", wait(lambda: any("isn't on Discord" in t for c, t in sent)) and not got, (sent[-3:], got, time.time() - t0))

n = len(sent)
gw["kick"] = True
check("when Discord says reconnect, he resumes", wait(lambda: gw["resumes"] == 1, 10) and gw["identifies"] == 1)
incoming(ME, "add eggs to my shopping list")
check("and still answers", wait(lambda: any("eggs" in t.lower() for t in to(DM, n)), 10))
check("heartbeats are sent", 1 in ops)

b.unpair_discord()
check("unlinking forgets you and makes a new code", "discord_user" not in b.cfg)
SEC["discord_token"] = "wrong"
b.dc_status = ""
b.apply_discord()
check("a token Discord refuses is reported", wait(lambda: "token" in b.dc_status, 10), b.dc_status)
b.dc.stop()
print("DISCORD E2E OK" if not bad else f"{len(bad)} FAILED")
os._exit(1 if bad else 0)
