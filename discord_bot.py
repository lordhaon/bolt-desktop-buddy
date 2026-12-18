"""Discord: talk to Bolt from anywhere, by text or voice message, in a private chat (DM) with your own Discord bot.

Set up in Menu → Settings → Connections → Discord:
  1. At discord.com/developers/applications press New Application, name it, open Bot, press Reset Token and copy it.
  2. Paste the token, tick "Talk to me on Discord", press Test, then "Add to my server" and pick a server you're in
     (a bot can only get DMs from people it shares a server with).
  3. In Discord, click your bot in that server's member list, Message, and send it the code shown in Bolt.
That person is now the only one he listens to. Anyone else, and anything posted in servers, is ignored.
The token is kept in Windows Credential Manager. Bolt connects out to Discord (its "gateway"), so nothing on your PC is
opened to the internet. Your messages go through Discord's servers, like any Discord DM.
"""
import json
import os
import random
import ssl
import threading
import time
import urllib.error
import urllib.request

from PySide6.QtCore import QObject, Signal

from telegram_bot import new_code, TokenRefused

API = "https://discord.com/api/v10"
MAX_TEXT = 1900                          # Discord allows 2000
MAX_VOICE = 20 << 20
INTENTS = 1 << 12                        # DIRECT_MESSAGES only: no servers, no message-content privilege needed
FATAL = {4004: "Discord didn't accept the bot token. Reset it in the Developer Portal and paste it again.",
         4010: "Discord refused the connection (shard).", 4011: "Discord refused the connection (sharding required).",
         4012: "Discord refused the connection (API version).", 4013: "Discord refused the connection (intents).",
         4014: "Discord refused the connection (intents not allowed)."}
UA = "DiscordBot (https://github.com/lordhaon/bolt-desktop-buddy, 2)"


def _ctx():
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


class DiscordLink(QObject):
    label, icon = "Discord", "🎮"
    message = Signal(str, str)           # from you: (DM channel id, text)
    voice = Signal(str, bytes)           # from you: a voice message (OGG/Opus)
    paired = Signal(str, str, str)       # the right code came: (DM channel id, user id, name)
    stranger = Signal(str)               # someone else wrote to your bot
    heard = Signal(str, str)             # a voice message, turned into text
    status = Signal(str)                 # "" when it's working, else what's wrong

    def __init__(self, api=API):
        super().__init__()
        self.api = api.rstrip("/")
        self.token, self.user, self.code = "", "", ""
        self._stop = threading.Event()
        self.thread = None
        self.session = self.resume_url = ""
        self.seq = None
        self.me = ""
        self.invite_url = ""
        self.last_error = ""

    # ---- control
    def configure(self, token, user="", code=""):
        self.stop()
        self.token, self.user, self.code = (token or "").strip(), str(user or ""), code
        self.session = self.resume_url = ""
        self.seq = None
        if self.token:
            self._stop = threading.Event()
            self.thread = threading.Thread(target=self._run, args=(self._stop,), daemon=True)
            self.thread.start()

    def stop(self):
        self._stop.set()

    def ready(self):
        return bool(self.token and self.thread and self.thread.is_alive())

    # ---- the REST API
    def rest(self, method, path, body=None, token=None, timeout=20, retry=True):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.api + path, data=data, method=method, headers={
            "Authorization": f"Bot {token or self.token}", "User-Agent": UA, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx() if req.full_url.startswith("https") else None) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise TokenRefused(FATAL[4004]) from None
            if e.code == 429 and retry:
                try:
                    wait = float(json.load(e).get("retry_after", 1))
                except Exception:
                    wait = 1.0
                time.sleep(min(wait, 10))
                return self.rest(method, path, body, token, timeout, retry=False)
            try:
                msg = json.load(e).get("message")
            except Exception:
                msg = ""
            raise RuntimeError(f"Discord said {e.code}" + (f": {msg}" if msg else "")) from None

    def test(self, token):
        """(ok, message) for the Test button. Also works out the link that adds the bot to a server."""
        try:
            me = self.rest("GET", "/users/@me", token=token.strip(), timeout=15)
            app = self.rest("GET", "/oauth2/applications/@me", token=token.strip(), timeout=15) or {}
        except Exception as e:
            return False, str(e)
        app_id = app.get("id") or me.get("id")
        self.invite_url = f"https://discord.com/oauth2/authorize?client_id={app_id}&scope=bot&permissions=0"
        return True, (f"That's your bot {me.get('username')}. Press \"Add to my server\", pick a server you're in, "
                      "then Save and send it the code.")

    def send(self, chat, text):
        """Send text to a DM channel (split into pieces Discord accepts). Runs in the background."""
        if not (self.token and chat and text):
            return

        def go():
            rest = str(text)
            while rest:
                piece, rest = rest[:MAX_TEXT], rest[MAX_TEXT:]
                try:
                    self.rest("POST", f"/channels/{chat}/messages", {"content": piece, "allowed_mentions": {"parse": []}})
                except Exception as e:
                    print("discord send:", e)
                    return
        threading.Thread(target=go, daemon=True).start()

    def typing(self, chat):
        def go():
            try:
                self.rest("POST", f"/channels/{chat}/typing", timeout=10, retry=False)
            except Exception:
                pass
        threading.Thread(target=go, daemon=True).start()

    def download(self, att):
        if int(att.get("size") or 0) > MAX_VOICE:
            raise RuntimeError("that voice message is too long")
        url = att.get("url") or ""
        if not url.startswith(("https://cdn.discordapp.com/", "https://media.discordapp.net/", self.api.rsplit("/api", 1)[0])):
            raise RuntimeError("that file isn't on Discord")
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60, context=_ctx() if url.startswith("https") else None) as r:
            return r.read(MAX_VOICE + 1)[:MAX_VOICE]

    # ---- the gateway
    def _run(self, stop):
        from websockets.exceptions import ConnectionClosed
        wait, told = 2, False
        while not stop.is_set():
            try:
                url = self.resume_url or (self.rest("GET", "/gateway/bot", timeout=15) or {}).get("url") or "wss://gateway.discord.gg"
                self._session(stop, url)
                wait = 2
            except TokenRefused as e:
                return self.status.emit(str(e))
            except ConnectionClosed as e:
                code = e.rcvd.code if e.rcvd else 0
                if code in FATAL:
                    return self.status.emit(FATAL[code])
                if code in (4007, 4009):
                    self.session = self.resume_url = ""
                    self.seq = None
            except Exception as e:
                self.last_error = str(e)
                if not told:
                    self.status.emit(f"Can't reach Discord ({e}). I'll keep trying.")
                    told = True
                stop.wait(wait)
                wait = min(60, wait * 2)
                continue
            if told:
                self.status.emit("")
                told = False
            stop.wait(1)

    def _session(self, stop, url):
        from websockets.sync.client import connect
        url = url.rstrip("/") + "/?v=10&encoding=json"
        with connect(url, open_timeout=15, close_timeout=2, max_size=1 << 22,
                     ssl=_ctx() if url.startswith("wss") else None, user_agent_header=UA) as ws:
            hello = json.loads(ws.recv(timeout=20))
            every = float(hello["d"]["heartbeat_interval"]) / 1000
            if self.session:
                ws.send(json.dumps({"op": 6, "d": {"token": self.token, "session_id": self.session, "seq": self.seq}}))
            else:
                ws.send(json.dumps({"op": 2, "d": {"token": self.token, "intents": INTENTS,
                                                    "properties": {"os": "windows", "browser": "bolt", "device": "bolt"}}}))
            beat, acked = time.time() + every * random.random(), True
            while not stop.is_set():
                if time.time() >= beat:
                    if not acked:
                        return                                     # a dead connection: resume on a new one
                    ws.send(json.dumps({"op": 1, "d": self.seq}))
                    beat, acked = time.time() + every, False
                try:
                    raw = ws.recv(timeout=max(0.05, min(1.0, beat - time.time())))
                except TimeoutError:
                    continue
                msg = json.loads(raw)
                op = msg.get("op")
                if msg.get("s") is not None:
                    self.seq = msg["s"]
                if op == 11:
                    acked = True
                elif op == 1:
                    ws.send(json.dumps({"op": 1, "d": self.seq}))
                elif op == 7:
                    return                                         # Discord asks us to reconnect (and resume)
                elif op == 9:
                    if not msg.get("d"):
                        self.session = self.resume_url = ""
                        self.seq = None
                    stop.wait(1 + 4 * random.random())
                    return
                elif op == 0:
                    self._dispatch(msg.get("t"), msg.get("d") or {})
            ws.close()

    def _dispatch(self, kind, d):
        if kind == "READY":
            self.session, self.resume_url = d.get("session_id", ""), d.get("resume_gateway_url", "")
            self.me = str((d.get("user") or {}).get("id", ""))
            self.status.emit("")
        elif kind == "MESSAGE_CREATE":
            self._handle(d)

    def _handle(self, d):
        if d.get("guild_id"):
            return                                                 # only DMs
        author = d.get("author") or {}
        uid, chan = str(author.get("id", "")), str(d.get("channel_id", ""))
        if not uid or not chan or author.get("bot") or uid == self.me:
            return
        who = author.get("global_name") or author.get("username") or "someone"
        text = (d.get("content") or "").strip()
        if self.user and uid == self.user:
            if text:
                self.message.emit(chan, text)
                return
            att = next((a for a in d.get("attachments") or [] if str(a.get("content_type", "")).startswith("audio/")), None)
            if att:
                try:
                    self.voice.emit(chan, self.download(att))
                except Exception as e:
                    self.send(chan, f"I couldn't get that voice message: {e}")
            return
        if not self.user and self.code:
            if self.code in text.replace("/start", " ").split():
                self.user = uid
                self.paired.emit(chan, uid, who)
                return
            self.send(chan, "Hi! Send me the code shown in Bolt (Menu → Settings → Connections → Discord) to link your account.")
            return
        self.stranger.emit(f"{who} ({uid})")


class DiscordMixin:
    """Talking to Bolt over Discord DMs. Answers go back the same way as Telegram's (telegram_bot.TelegramMixin)."""

    def init_discord(self):
        self.dc = DiscordLink(os.environ.get("BOLT_DISCORD_API", API))
        self.dc.message.connect(lambda chat, text: self.on_telegram(chat, text, link=self.dc))
        self.dc.voice.connect(lambda chat, audio: self.on_telegram_voice(chat, audio, link=self.dc))
        self.dc.heard.connect(lambda chat, text: self.on_telegram(chat, text, voice=True, link=self.dc))
        self.dc.paired.connect(self.on_discord_paired)
        self.dc.stranger.connect(lambda who: __import__("safety").log_action("discord", f"ignored a message from {who}", "discord"))
        self.dc.status.connect(self.on_discord_status)
        self.dc_code = new_code()
        self.dc_status = ""
        self.apply_discord()

    def apply_discord(self):
        from secrets_store import get_secret
        token = (get_secret("discord_token") or "") if self.cfg.get("discord_enabled") else ""
        if not token:
            self.dc.stop()
            self.dc.token = ""
            return
        self.dc.configure(token, str(self.cfg.get("discord_user") or ""), self.dc_code)

    def discord_info(self):
        """For Connections: what to show."""
        return {"code": self.dc_code, "paired": self.cfg.get("discord_name", "") if self.cfg.get("discord_user") else "",
                "status": self.dc_status, "unpair": self.unpair_discord, "test": self.dc.test,
                "invite": lambda: self.dc.invite_url}

    def unpair_discord(self):
        self.cfg.pop("discord_user", None)
        self.cfg.pop("discord_name", None)
        self.dc_code = new_code()
        self.skill_mgr.save_config(self.cfg)
        self.apply_discord()

    def on_discord_status(self, text):
        if text != self.dc_status and text:
            self.chat.note("🎮 Discord: " + text)
        self.dc_status = text

    def on_discord_paired(self, chat, user, who):
        self.cfg["discord_user"], self.cfg["discord_name"] = user, who[:60]
        self.skill_mgr.save_config(self.cfg)
        import safety
        safety.log_action("discord", f"linked to {who}", "discord")
        self.dc.send(chat, f"👋 Hi, it's {self.cfg.get('name', 'Bolt')}! You're linked to your PC now. Ask me anything, "
                           "set reminders, add to-dos, or send a voice message. I'll ask \"yes?\" before anything risky.")
        self.say(f"🎮 Discord is linked to {who}. You can talk to me from Discord now!", 6)
