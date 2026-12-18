"""Telegram: talk to Bolt from anywhere, by text or voice note, in your own private chat with your own bot.

Set up in Menu → Settings → Connections → Telegram:
  1. In Telegram, message @BotFather, send /newbot, pick a name, and copy the token it gives you.
  2. Paste the token, tick "Talk to me on Telegram" and Save.
  3. Send your new bot the code shown there ("/start 123456"). That chat is now the only one he listens to: anyone
     else who finds your bot is ignored (and written in Settings → Safety → What he's done).
The token is kept in Windows Credential Manager. Bolt asks Telegram for new messages ("long polling"), so nothing on
your PC is opened to the internet. Your messages go through Telegram's servers, like any Telegram chat.
"""
import json
import os
import secrets
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from PySide6.QtCore import QObject, Signal

API = "https://api.telegram.org"
MAX_TEXT = 4000
MAX_VOICE = 20 << 20


def _ctx():
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


def new_code():
    return f"{secrets.randbelow(900000) + 100000}"


class TokenRefused(Exception):
    pass


class TelegramLink(QObject):
    label, icon = "Telegram", "✈️"
    message = Signal(int, str)           # from your chat: (chat id, text)
    voice = Signal(int, bytes)           # from your chat: a voice note (OGG/Opus)
    paired = Signal(int, str)            # the right code came from this chat: (chat id, who)
    stranger = Signal(str)               # someone else wrote to your bot
    heard = Signal(int, str)             # a voice note, turned into text
    status = Signal(str)                 # "" when it's working, else what's wrong

    def __init__(self, api=API):
        super().__init__()
        self.api = api.rstrip("/")
        self.token, self.chat, self.code = "", 0, ""
        self._stop = threading.Event()
        self.thread = None
        self.offset = 0
        self.last_error = ""

    # ---- control
    def configure(self, token, chat=0, code=""):
        self.stop()
        self.token, self.chat, self.code = (token or "").strip(), int(chat or 0), code
        if self.token:
            self._stop = threading.Event()
            self.thread = threading.Thread(target=self._run, args=(self._stop,), daemon=True)
            self.thread.start()

    def stop(self):
        self._stop.set()

    def ready(self):
        return bool(self.token and self.thread and self.thread.is_alive())

    # ---- the Bot API
    def call(self, method, params=None, timeout=30, token=None):
        url = f"{self.api}/bot{token or self.token}/{method}"
        data = json.dumps(params or {}).encode()
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx() if url.startswith("https") else None) as r:
                out = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 404):
                raise TokenRefused("Telegram didn't accept the bot token. Copy it again from @BotFather.") from None
            try:
                out = json.load(e)
            except Exception:
                raise RuntimeError(f"Telegram said {e.code}") from None
        if not out.get("ok"):
            raise RuntimeError(out.get("description") or "Telegram said no")
        return out.get("result")

    def test(self, token):
        """(ok, message) for the Test button."""
        try:
            me = self.call("getMe", token=token.strip(), timeout=15)
            return True, f"That's your bot @{me.get('username')}. Save, then send it the code."
        except Exception as e:
            return False, str(e)

    def send(self, chat, text):
        """Send text to a chat (split into pieces Telegram accepts). Runs in the background."""
        if not (self.token and chat and text):
            return

        def go():
            rest = str(text)
            while rest:
                piece, rest = rest[:MAX_TEXT], rest[MAX_TEXT:]
                try:
                    self.call("sendMessage", {"chat_id": chat, "text": piece, "disable_web_page_preview": True})
                except Exception as e:
                    print("telegram send:", e)
                    return
        threading.Thread(target=go, daemon=True).start()

    def typing(self, chat):
        threading.Thread(target=lambda: self._quiet("sendChatAction", {"chat_id": chat, "action": "typing"}), daemon=True).start()

    def _quiet(self, method, params):
        try:
            self.call(method, params, timeout=10)
        except Exception:
            pass

    def download(self, file_id):
        info = self.call("getFile", {"file_id": file_id})
        if int(info.get("file_size") or 0) > MAX_VOICE:
            raise RuntimeError("that voice note is too long")
        url = f"{self.api}/file/bot{self.token}/{info['file_path']}"
        with urllib.request.urlopen(url, timeout=60, context=_ctx() if url.startswith("https") else None) as r:
            return r.read(MAX_VOICE + 1)[:MAX_VOICE]

    # ---- polling
    def _run(self, stop):
        wait, told = 2, False
        try:
            self.call("deleteWebhook", {"drop_pending_updates": False}, timeout=15)
        except TokenRefused as e:
            self.status.emit(str(e))
            return
        except Exception:
            pass
        while not stop.is_set():
            try:
                ups = self.call("getUpdates", {"offset": self.offset, "timeout": 25, "allowed_updates": ["message"]}, timeout=40)
                if told:
                    self.status.emit("")
                wait, told = 2, False
            except TokenRefused as e:
                self.status.emit(str(e))
                return
            except Exception as e:
                self.last_error = str(e)
                if not told:
                    self.status.emit(f"Can't reach Telegram ({e}). I'll keep trying.")
                    told = True
                stop.wait(wait)
                wait = min(60, wait * 2)
                continue
            for u in ups or []:
                self.offset = max(self.offset, int(u.get("update_id", 0)) + 1)
                if stop.is_set():
                    return
                self._handle(u.get("message") or {})

    def _handle(self, msg):
        chat = msg.get("chat") or {}
        cid = int(chat.get("id") or 0)
        if not cid:
            return
        who = " ".join(x for x in ((msg.get("from") or {}).get("first_name"), (msg.get("from") or {}).get("username")) if x)
        text = (msg.get("text") or "").strip()
        if self.chat and cid == self.chat:
            if text:
                self.message.emit(cid, text)
            elif msg.get("voice") or msg.get("audio"):
                v = msg.get("voice") or msg.get("audio")
                try:
                    self.voice.emit(cid, self.download(v["file_id"]))
                except Exception as e:
                    self.send(cid, f"I couldn't get that voice note: {e}")
            return
        if not self.chat and chat.get("type") == "private" and self.code:
            words = text.replace("/start", " ").split()
            if self.code in words:
                self.chat = cid
                self.paired.emit(cid, who or "you")
                return
            self.send(cid, "Hi! Send me the code shown in Bolt (Menu → Settings → Connections → Telegram) to link this chat.")
            return
        self.stranger.emit(f"{who or 'someone'} ({cid})")


class TelegramMixin:
    """Talking to Bolt over Telegram. Needs the skills and chat set up first."""

    def init_telegram(self):
        self.tg = TelegramLink(os.environ.get("BOLT_TELEGRAM_API", API))
        self.tg.message.connect(self.on_telegram)
        self.tg.voice.connect(self.on_telegram_voice)
        self.tg.paired.connect(self.on_telegram_paired)
        self.tg.stranger.connect(lambda who: __import__("safety").log_action("telegram", f"ignored a message from {who}",
                                                                               "telegram"))
        self.tg.status.connect(self.on_telegram_status)
        self.tg.heard.connect(lambda chat, text: self.on_telegram(chat, text, voice=True))
        self.tg_code = new_code()
        self.tg_status = ""
        self._tg = None                   # the message he's answering: {"chat", "until", "got": [...], "timer"}
        self.apply_telegram()

    def telegram_token(self):
        from secrets_store import get_secret
        return get_secret("telegram_token") or ""

    def apply_telegram(self):
        token = self.telegram_token() if self.cfg.get("telegram_enabled") else ""
        if not token:
            self.tg.stop()
            self.tg.token = ""
            return
        self.tg.configure(token, int(self.cfg.get("telegram_chat") or 0), self.tg_code)

    def telegram_info(self):
        """For Connections: what to show."""
        chat = int(self.cfg.get("telegram_chat") or 0)
        return {"code": self.tg_code, "paired": self.cfg.get("telegram_name", "") if chat else "", "status": self.tg_status,
                "unpair": self.unpair_telegram, "test": self.tg.test}

    def unpair_telegram(self):
        self.cfg.pop("telegram_chat", None)
        self.cfg.pop("telegram_name", None)
        self.tg_code = new_code()
        self.skill_mgr.save_config(self.cfg)
        self.apply_telegram()

    def on_telegram_status(self, text):
        self.tg_status = text
        if text:
            self.chat.note("✈️ Telegram: " + text)

    def on_telegram_paired(self, chat, who):
        self.cfg["telegram_chat"], self.cfg["telegram_name"] = chat, who[:60]
        self.skill_mgr.save_config(self.cfg)
        import safety
        safety.log_action("telegram", f"linked to {who}'s chat", "telegram")
        self.tg.send(chat, f"👋 Hi, it's {self.cfg.get('name', 'Bolt')}! This chat is linked to your PC now. Ask me anything, "
                           "set reminders, add to-dos, or send a voice note. I'll ask \"yes?\" before anything risky.")
        self.say(f"✈️ Telegram is linked to {who}'s chat. You can talk to me from your phone now!", 6)

    def on_telegram(self, chat, text, voice=False, link=None):
        """A message from your Telegram chat or Discord DM (link): answered like a chat message, and the answer sent back."""
        import safety
        link = link or self.tg
        safety.log_action(link.label.lower(), text[:200], link.label.lower())
        self._tg_flush(done=True)
        if text.strip().lower() in ("/start", "/help"):
            return link.send(chat, "Ask me anything, like \"remind me at 5 to call Sam\", \"add milk to my shopping list\", "
                                      "\"what's on my calendar tomorrow\" or \"read my latest email\". Voice notes work too.")
        from PySide6.QtCore import QTimer
        t = QTimer(self, singleShot=True)
        t.timeout.connect(self._tg_flush)
        self._tg = {"chat": chat, "until": time.time() + 90, "got": [], "timer": t, "any": False, "at": time.time(), "link": link}
        link.typing(chat)
        self.chat.note(f"{link.icon} From {link.label}{' (voice note)' if voice else ''}")
        self.on_user_message(text)
        if self._tg is not None and not self._tg["got"]:
            t.start(5000)                                  # in case nothing he does says anything

    def on_telegram_voice(self, chat, audio, link=None):
        """A voice note: turned into text on this PC (Whisper), then answered like a message."""
        link = link or self.tg

        def work():
            try:
                import io
                from faster_whisper import decode_audio
                pcm = decode_audio(io.BytesIO(audio), sampling_rate=16000)
                model = getattr(self.listener, "whisper", None)
                if model is None:
                    from faster_whisper import WhisperModel
                    import listen
                    if not (listen.WHISPER_DIR / "model.bin").exists():
                        raise RuntimeError("I need my speech model first (Menu → Settings → Setup…, turn on listening)")
                    model = self.listener.whisper = WhisperModel(str(listen.WHISPER_DIR), device="cpu", compute_type="int8")
                segs, _ = model.transcribe(pcm, language="en", beam_size=1, vad_filter=True, without_timestamps=True)
                text = " ".join(s.text.strip() for s in segs).strip()
            except Exception as e:
                return link.send(chat, f"I couldn't understand that voice note: {e}")
            if not text:
                return link.send(chat, "I couldn't hear any words in that voice note.")
            link.send(chat, f"🎙️ “{text}”")
            link.heard.emit(chat, text)
        threading.Thread(target=work, daemon=True).start()

    # ---- catching what he says back
    def tg_capturing(self):
        return self._tg is not None and time.time() < self._tg["until"]

    def tg_capture(self, text, final=False):
        """Called from say() and on_reply(): while answering a Telegram message, what he says goes there too."""
        if not self.tg_capturing() or not text or not str(text).strip():
            return
        self._tg["got"].append(str(text).strip())
        self._tg["timer"].start(400 if final else 1500)

    def _tg_flush(self, done=False):
        st = self._tg
        if st is None:
            return
        if self.busy and not done and time.time() < st["until"]:
            st["timer"].start(800)                          # the AI is still writing
            return
        got, st["got"] = st["got"], []
        out = list(dict.fromkeys(got))                      # each thing once, in order
        if out:
            st["any"] = True
            st["link"].send(st["chat"], "\n\n".join(out))
        progress = bool(out) and out[-1].endswith(("…", "..."))
        if done or time.time() >= st["until"] or (st["any"] and not progress):
            if not st["any"] and not done:
                st["link"].send(st["chat"], "👍")
            self._tg = None
