"""A real offscreen Bolt talking to a pretend Telegram (a local Bot API server): pairing with the code, strangers
ignored, answers coming back (skills, to-dos, reminders), "yes?" questions answered from Telegram, email drafted and sent
only after "yes", pilot refused from Telegram, and secrets hidden from an AI online.
Run: python tests/telegram_e2e.py (ports 5949, 5950)."""
import os, sys, json, tempfile, threading, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["BOLT_TELEGRAM_API"] = "http://127.0.0.1:5950"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from PySide6.QtWidgets import QApplication
app = QApplication([])
import bot, skills, safety, secrets_store, mail_send, sync_core as S
tmp = Path(tempfile.mkdtemp())
safety.LOG_PATH = tmp / "actions.jsonl"
bot.CONFIG_PATH, bot.REMINDERS_PATH = tmp / "config.json", tmp / "reminders.json"
US = tmp / "skills"; US.mkdir(); (US / "data").mkdir()
skills.SKILLS_DIR, skills.DATA_DIR = US, US / "data"
SEC = {"telegram_token": "123456:TESTTOKEN", "email_password": "app-pass"}
bot.get_secret = bot.read_secret = secrets_store.get_secret = lambda k: SEC.get(k, "")
bot.set_secret = secrets_store.set_secret = lambda k, v: SEC.__setitem__(k, v)

# ------------------------------------------------------------------ the pretend Telegram
updates, sent, uid = [], [], [100]
lock = threading.Lock()


def incoming(chat, text, who="Pat", kind="private"):
    with lock:
        uid[0] += 1
        updates.append({"update_id": uid[0], "message": {"chat": {"id": chat, "type": kind}, "from": {"first_name": who},
                                                          "text": text}})


class API(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if not self.path.startswith("/bot123456:TESTTOKEN/"):
            return self._out(401, {"ok": False, "description": "Unauthorized"})
        method = self.path.rsplit("/", 1)[1]
        if method == "getUpdates":
            end = time.time() + min(2, body.get("timeout", 0))
            while time.time() < end:
                with lock:
                    got = [u for u in updates if u["update_id"] >= body.get("offset", 0)]
                if got:
                    return self._out(200, {"ok": True, "result": got})
                time.sleep(0.05)
            return self._out(200, {"ok": True, "result": []})
        if method == "sendMessage":
            sent.append((body["chat_id"], body["text"]))
        if method == "getMe":
            return self._out(200, {"ok": True, "result": {"username": "my_bolt_bot"}})
        self._out(200, {"ok": True, "result": True})

    def _out(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


srv = ThreadingHTTPServer(("127.0.0.1", 5950), API)
threading.Thread(target=srv.serve_forever, daemon=True).start()

bot.CONFIG_PATH.write_text(json.dumps({"alert_port": 5949, "link_enabled": False, "explorer_menu": False, "listen": False,
    "notifications": False, "voice_on": False, "provider": "none", "update_check": False, "name": "Sparky",
    "telegram_enabled": True, "email_enabled": True, "email_server": "imap.gmail.com", "email_user": "me@example.com", "email_announce": False}))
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


def to(chat, after):
    return [t for c, t in sent[after:] if c == chat]


ME, OTHER = 777, 999
check("it's polling", wait(lambda: b.tg.ready()))
n = len(sent)
incoming(ME, "hello?")
check("before pairing: asked for the code", wait(lambda: any("code" in t for t in to(ME, n))))
incoming(ME, f"/start {b.tg_code}")
check("the right code links that chat", wait(lambda: b.cfg.get("telegram_chat") == ME) and b.cfg.get("telegram_name") == "Pat")
check("and says hi", wait(lambda: any("linked to your PC" in t for t in to(ME, n))))
check("the link is saved", json.loads(bot.CONFIG_PATH.read_text()).get("telegram_chat") == ME)

n = len(sent)
incoming(OTHER, f"/start {b.tg_code}", who="Stranger")
incoming(OTHER, "add rum to my shopping list", who="Stranger")
pump(2)
check("someone else is ignored", not to(OTHER, n) and "rum" not in json.dumps(S.todos(b.sync_state))
      and any("ignored a message" in a["what"] for a in safety.recent()))

n = len(sent)
incoming(ME, "add milk to my shopping list")
check("a skill's answer comes back", wait(lambda: any("milk" in t.lower() for t in to(ME, n))), )
n = len(sent)
incoming(ME, "add a big to-do: edit the video")
check("to-dos work", wait(lambda: any("edit the video" in t for t in to(ME, n))) and any(t["t"] == "edit the video" for t in S.todos(b.sync_state)))
n = len(sent)
incoming(ME, "remind me in 10 minutes to stretch")
check("reminders work", wait(lambda: any("stretch" in t.lower() for t in to(ME, n))) and any("stretch" in r["text"].lower() for r in b.reminders), (to(ME, n), b.reminders))
n = len(sent)
incoming(ME, "/start")
check("/start gives help", wait(lambda: any("Ask me anything" in t for t in to(ME, n))))
n = len(sent)
incoming(ME, "pilot: open calculator")
check("pilot is refused from Telegram", wait(lambda: any("at the PC itself" in t for t in to(ME, n))))

# email: drafted, asked, sent only on "yes"
mails = {"drafts": [], "sent": []}
mail_send.find_address = lambda acct, who: ("Sam Smith", "sam@example.com")
mail_send.save_draft = lambda acct, msg: mails["drafts"].append(msg) or "[Gmail]/Drafts"
mail_send.send = lambda acct, msg: mails["sent"].append(msg)
n = len(sent)
incoming(ME, "email Sam saying the files are ready")
check("an email is drafted and he asks first", wait(lambda: any("Send it now?" in t for t in to(ME, n)))
      and len(mails["drafts"]) == 1 and not mails["sent"])
check("with the right address and words", mails["drafts"][0]["To"] == "Sam Smith <sam@example.com>"
      and "The files are ready." in mails["drafts"][0].get_content())
n = len(sent)
incoming(ME, "yes")
check("\"yes\" from Telegram sends it", wait(lambda: any("Sent to Sam" in t for t in to(ME, n))) and len(mails["sent"]) == 1)
check("and it's logged", any(a["kind"] == "email sent" for a in safety.recent()))
n = len(sent)
incoming(ME, "email Sam saying never mind")
wait(lambda: any("Send it now?" in t for t in to(ME, n)))
incoming(ME, "no")
pump(1.5)
check("\"no\": not sent", len(mails["sent"]) == 1)

# secrets hidden from an AI online, not from one on this PC
cfg = {"provider": "anthropic"}
msgs, k = safety.redact_messages(cfg, [{"role": "user", "content": "my code is 123456 and card 4111 1111 1111 1111"}])
check("an AI online doesn't see codes or cards", k == 2 and "123456" not in msgs[0]["content"] and "4111" not in msgs[0]["content"])
msgs, k = safety.redact_messages({"provider": "ollama", "ollama_url": "http://localhost:11434"}, [{"role": "user", "content": "my code is 123456"}])
check("an AI on this PC does", k == 0)

b.unpair_telegram()
check("unlinking forgets the chat and makes a new code", "telegram_chat" not in b.cfg)
b.tg.stop()
print("TELEGRAM E2E OK" if not bad else f"{len(bad)} FAILED")
os._exit(1 if bad else 0)
