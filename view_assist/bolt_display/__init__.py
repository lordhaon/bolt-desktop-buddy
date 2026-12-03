"""Bolt on a View Assist display (or any Home Assistant dashboard).

Bolt already talks to Home Assistant (Menu → Settings → Connections). This plugin uses that same connection, so nothing
new is opened on the PC: no port, no web server, no pairing. It only goes out from the PC to Home Assistant.

  PC → HA   sensor.bolt      his name, theme colours, what he just said, the chat with the display, upcoming reminders
            sensor.bolt_art  his pictures (the same ones the phone gets, buddy_art.py), sent again only when his look changes
  HA → PC   input_text.bolt_ask changing (anyone on the dashboard can do that), or an event "bolt_ask" with data text

The card (bolt-card.js) draws him from those and writes questions into input_text.bolt_ask. What the display asks is treated
like a phone asking: reminders, the skills that are safe for phones, Home Assistant devices, and chat with his AI. Nothing
that acts on the PC itself. And it's all off until you tick "Let the display ask me things".
"""
import json
import re
import threading
import time
import urllib.error
from datetime import datetime

NAME = "View Assist display"
DESCRIPTION = "Shows Bolt on a Home Assistant / View Assist screen, with his chat and your reminders, and lets it ask him things."
EXAMPLES = ["/display"]
VERSION = "1.0.0"
AUTHOR = "Bolt"
NEEDS = "2.5.0"
PRIORITY = 90

SETTINGS = [
    {"type": "note", "label": "Uses your Home Assistant connection (Connections → Home Assistant). Set up the card with "
                              "the guide in the view_assist folder."},
    {"key": "accept", "type": "check", "label": "Let the display ask me things", "default": False,
     "help": "Questions, reminders and Home Assistant commands typed or said on the display. Anyone who can use your "
             "Home Assistant dashboards can then ask. Skills that act on this PC stay off, like for phones."},
    {"key": "reminders", "type": "check", "label": "Show my upcoming reminders on the display", "default": True},
    {"key": "mirror", "type": "check", "label": "Show my chats here at the PC on the display too", "default": False,
     "help": "Off: the display only shows what was said there, plus reminders going off."},
    {"key": "speak", "type": "check", "label": "Also say the display's answers out loud here", "default": False},
    {"key": "entity", "label": "Entity name", "default": "bolt",
     "help": "sensor.<name>, sensor.<name>_art and input_text.<name>_ask in Home Assistant."},
]

CHAT_KEEP = 14           # lines on the display
REMINDERS_KEEP = 8
HEARTBEAT = 45           # seconds; the card says "offline" after 3 missed
MAX_ASK = 300
MY_KEY = __name__.rsplit(".", 1)[-1].removeprefix("bolt_skill_")
_NONCE = re.compile(r"^\s*([A-Za-z0-9]{1,16})\|")     # the card and the voice sentence put "<id>|" in front


def check_settings(values, ctx):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,30}", (values.get("entity") or "bolt").strip()):
        return "The entity name can only have small letters, numbers and _ (like bolt)."


def test_settings(values, ctx):
    ha = ctx.bot.ha
    if not ha.ready():
        return False, "Connect Home Assistant first: Connections → Home Assistant."
    st = _State.get(ctx)
    try:
        st.push(force=True)
    except Exception as e:
        return False, f"Couldn't update Home Assistant: {e}"
    ask = f"input_text.{st.eid}_ask"
    try:
        ha._req("GET", f"/api/states/{ask}")
        extra = f" {ask} is there."
    except urllib.error.HTTPError as e:
        extra = f" {ask} is missing: add the package from the guide." if e.code == 404 else f" ({ask}: HTTP {e.code})"
    return True, f"Sent sensor.{st.eid}.{extra}"


# ------------------------------------------------------------------ what goes to Home Assistant
class _State:
    """Lives on the bot (not the module) so a reload of the plugin picks up where it left off."""

    @staticmethod
    def get(ctx):
        st = getattr(ctx.bot, "_bolt_display_state", None)
        if st is None:
            st = _State()
            ctx.bot._bolt_display_state = st
        st.ctx = ctx
        return st

    def __init__(self):
        self.ctx = None
        self.lock = threading.Lock()
        self.chat = []                    # {"who": "you" | "bolt", "text", "at", "src": "display" | "pc" | "reminder"}
        self.bubble = {"text": "", "at": 0}
        self.answer = {"id": "", "text": ""}
        self.history = []                 # the display's conversation, for the AI
        self.seen_due = {}                # reminders we've shown, to notice one going off
        self.art_id = None
        self.dirty = threading.Event()
        self.stop = threading.Event()
        self.threads = []
        self.ws_ok = False
        self.last_push = 0.0

    @property
    def eid(self):
        e = str(self.ctx.settings.get("entity") or "bolt").strip().lower()
        return e if re.fullmatch(r"[a-z][a-z0-9_]{0,30}", e) else "bolt"

    def opt(self, key):
        default = next((s.get("default") for s in SETTINGS if s.get("key") == key), None)
        v = self.ctx.settings.get(key)
        return default if v is None else v

    def add(self, who, text, src, bubble=None):
        text = " ".join(str(text).split())[:600]
        if not text:
            return
        with self.lock:
            self.chat.append({"who": who, "text": text, "at": int(time.time()), "src": src})
            del self.chat[:-CHAT_KEEP]
            if bubble or (bubble is None and who == "bolt"):
                self.bubble = {"text": text[:280], "at": int(time.time())}
        self.dirty.set()

    # -------------------------------------------------------------- push
    def _reminders(self):
        bot, now = self.ctx.bot, time.time()
        out = []
        for r in sorted(list(getattr(bot, "reminders", []) or []), key=lambda r: r.get("due", 0)):
            if r.get("due", 0) < now - 60:
                continue
            item = {"text": str(r.get("text", ""))[:120], "due": int(r.get("due", 0))}
            if r.get("repeat"):
                item["repeat"] = True
            out.append(item)
            if len(out) >= REMINDERS_KEEP:
                break
        return out

    def _going_off(self):
        """A reminder we were showing whose time has come: show it as Bolt saying it."""
        now = time.time()
        cur = {(int(r.get("due", 0)), str(r.get("text", ""))) for r in getattr(self.ctx.bot, "reminders", []) or []}
        for key, due in list(self.seen_due.items()):
            if due <= now:
                self.seen_due.pop(key)
                self.add("bolt", f"⏰ {key[1]}", "reminder")
        for due, text in cur:
            if due > now:
                self.seen_due[(due, text)] = due
        for key in [k for k in self.seen_due if k not in cur and self.seen_due[k] > now]:
            self.seen_due.pop(key)      # deleted before it went off

    def _theme(self):
        import themes
        name = themes.name()
        maps = getattr(themes, "MAPS", {}).get(name) or {}
        role = lambda c: maps.get(c, c)                                 # noqa: E731
        p = dict(themes.panel())
        p.update(name=name, bg=role("#161e28"), deep=role("#0f1720"), field=role("#1e222b"), line=role("#2b3a4a"),
                 button=role("#1f4a6e"), good=role("#3a9a61"))
        return p

    def attributes(self):
        bot = self.ctx.bot
        with self.lock:
            chat, bubble, answer = list(self.chat), dict(self.bubble), dict(self.answer)
        return {
            "friendly_name": bot.cfg.get("name", "Bolt"),
            "icon": "mdi:robot-happy",
            "name": bot.cfg.get("name", "Bolt"),
            "theme": self._theme(),
            "bubble": bubble,
            "chat": chat,
            "reminders": self._reminders() if self.opt("reminders") else [],
            "answer": answer.get("text", ""),
            "answer_id": answer.get("id", ""),
            "accept": bool(self.opt("accept")),
            "art_id": self.art_id or "",
            "updated": int(time.time()),
            "heartbeat": HEARTBEAT,
            "version": VERSION,
        }

    def push(self, force=False):
        ha = self.ctx.bot.ha
        if not ha.ready():
            return False
        self._going_off()
        art = None
        try:
            art = self.ctx.call_ui(self.ctx.bot.buddy_art, timeout=10)
        except Exception as e:
            print("bolt_display: no pictures:", e)
        if art and (force or art.get("id") != self.art_id):
            ha._req("POST", f"/api/states/sensor.{self.eid}_art", {
                "state": art["id"],
                "attributes": {"friendly_name": f"{self.ctx.bot.cfg.get('name', 'Bolt')} pictures", "icon": "mdi:image",
                               **{k: art[k] for k in ("v", "w", "h", "scale", "pad", "pal", "frames", "px", "label", "robot")}}})
            self.art_id = art["id"]
        talking = time.time() - self.bubble.get("at", 0) < 8
        ha._req("POST", f"/api/states/sensor.{self.eid}", {"state": "talking" if talking else "online",
                                                           "attributes": self.attributes()})
        self.last_push = time.time()
        return True

    def pusher(self):
        """Pushes on a change (a little batched) and every HEARTBEAT seconds."""
        backoff = 5
        while not self.stop.is_set():
            self.dirty.wait(HEARTBEAT)
            if self.stop.is_set():
                return
            self.stop.wait(0.3)
            self.dirty.clear()
            try:
                if self.push():
                    backoff = 5
            except Exception as e:
                print("bolt_display: couldn't update Home Assistant:", e)
                self.stop.wait(backoff)
                backoff = min(backoff * 2, 120)

    # -------------------------------------------------------------- listen
    def listener(self):
        from websockets.sync.client import connect
        backoff = 5
        while not self.stop.is_set():
            ha = self.ctx.bot.ha
            if not ha.ready():
                self.stop.wait(10)
                continue
            url = re.sub(r"^http", "ws", ha.url) + "/api/websocket"
            try:
                with connect(url, open_timeout=8, close_timeout=2, max_size=2 ** 22) as ws:
                    json.loads(ws.recv())
                    ws.send(json.dumps({"type": "auth", "access_token": ha.token}))
                    if json.loads(ws.recv()).get("type") != "auth_ok":
                        print("bolt_display: Home Assistant refused the token")
                        self.stop.wait(300)
                        continue
                    ask = f"input_text.{self.eid}_ask"
                    ws.send(json.dumps({"id": 1, "type": "subscribe_events", "event_type": "bolt_ask"}))
                    ws.send(json.dumps({"id": 2, "type": "subscribe_trigger",
                                        "trigger": {"platform": "state", "entity_id": ask}}))
                    self.ws_ok, backoff = True, 5
                    self.art_id = None            # HA forgets states set over REST when it restarts: send the pictures again
                    self.dirty.set()
                    while not self.stop.is_set():
                        try:
                            msg = json.loads(ws.recv(timeout=2))
                        except TimeoutError:
                            continue
                        if msg.get("type") != "event":
                            if msg.get("type") == "result" and not msg.get("success"):
                                print("bolt_display: Home Assistant said no:", msg.get("error"))
                            continue
                        ev = msg.get("event") or {}
                        if "variables" in ev:                          # the trigger: input_text changed
                            to = ((ev["variables"].get("trigger") or {}).get("to_state") or {})
                            text = to.get("state", "")
                            if text in ("", "unknown", "unavailable"):
                                continue
                        else:                                          # the event
                            text = str((ev.get("data") or {}).get("text") or "")
                        threading.Thread(target=self.asked, args=(text,), daemon=True).start()
            except Exception as e:
                if self.stop.is_set():
                    return
                print("bolt_display: lost Home Assistant:", e)
            self.ws_ok = False
            self.stop.wait(backoff)
            backoff = min(backoff * 2, 120)

    # -------------------------------------------------------------- answer
    def asked(self, raw):
        m = _NONCE.match(raw or "")
        nid = m.group(1) if m else ""
        text = " ".join((raw[m.end():] if m else raw or "").split())[:MAX_ASK]
        if not text:
            return
        self.add("you", text, "display", bubble=False)
        if not self.opt("accept"):
            reply = ("Questions from this screen are off. Turn them on at the PC: Menu, Skills, "
                     f"{NAME}, Settings, \"Let the display ask me things\".")
        else:
            try:
                reply = self.answer_for(text)
            except Exception as e:
                print("bolt_display: answering failed:", e)
                reply = "Something went wrong while I was thinking about that."
        reply = str(reply or "Done.")
        with self.lock:
            self.answer = {"id": nid, "text": reply[:600]}
        self.add("bolt", reply, "display")
        self.ctx.bot.skill_mgr.plugins.action(kind="display", text=text, reply=reply, source="display")
        if self.opt("speak"):
            self.ctx.on_ui(lambda: self.ctx.bot.speak(reply))

    def answer_for(self, text):
        bot, mgr = self.ctx.bot, self.ctx.bot.skill_mgr
        if re.fullmatch(r"(?:what(?:'s| is| are)? )?(?:my )?(?:next )?reminders?\??", text, re.I):
            rs = self._reminders()
            if not rs:
                return "No reminders coming up."
            return "Coming up: " + "; ".join(f"{_when(r['due'])}: {r['text']}" for r in rs[:4]) + "."

        import reminders as rem_lib
        rem = rem_lib.parse_reminder(text)
        if isinstance(rem, tuple):
            return self.ctx.call_ui(lambda: self.remind(*rem))
        if rem == "unparsed":
            return "When should I remind you? Say it all at once, like \"remind me at 3:30 pm to call mom\"."

        from skills import SkillContext
        allowed = set(bot.phone_skills())
        a = mgr.answer(text, "display")                         # a yes to a skill's "are you sure?"
        if a and a[0].key in allowed:
            r = str(a[1]() or "Done.")
            mgr.did(a[0], a[2], r, "display")
            return r
        for sk, m in mgr.candidates(text):
            if sk.key == MY_KEY:
                continue
            if sk.key not in allowed:
                return f"My {sk.name} skill doesn't work from this screen, only at the PC."
            r = sk.module.run(text, m, SkillContext(mgr, sk, phone=True, who="display", text=text))
            if r:
                mgr.did(sk, text, r, "display")
                return str(r)

        from homeassist import INTENT
        if bot.ha.ready() and INTENT.search(text):
            r = bot.ha.handle(text)
            if r:
                mgr.plugins.action(kind="ha", text=text, reply=r, source="display")
                return r

        if bot.cfg.get("provider") == "none":
            return "My chat is turned off on the PC."
        with self.lock:
            hist = list(self.history[-8:])
        msgs = [{"role": "system", "content": bot.system_prompt() + " You're answering on a screen in the user's home."}]
        msgs += hist + [{"role": "user", "content": text}]
        reply = (bot.ai_text(msgs) or "").strip() or "Hmm, I don't know."
        with self.lock:
            self.history = (hist + [{"role": "user", "content": text}, {"role": "assistant", "content": reply}])[-12:]
        return reply

    def remind(self, due, what, repeat=None):
        """Like bot.add_reminder_at, but answers here instead of out loud at the PC (on the window's thread)."""
        bot = self.ctx.bot
        r = {"due": due.timestamp(), "text": what}
        if repeat:
            r["repeat"] = repeat
        bot.reminders.append(r)
        bot.reminders.sort(key=lambda r: r["due"])
        if not bot.save_reminders():
            return "I couldn't save that reminder."
        bot.skill_mgr.plugins.action(kind="reminder", what=what, due=r["due"], repeat=repeat, source="display")
        self.dirty.set()
        if repeat:
            from reminders import describe_repeat
            return f"Got it! I'll remind you {describe_repeat(repeat)} at {_clock(due)}: {what}."
        return f"Got it! I'll remind you {_when(due.timestamp())}: {what}"


def _clock(d):
    return f"{d:%I:%M %p}".lstrip("0")


def _when(ts):
    d, today = datetime.fromtimestamp(ts), datetime.now().date()
    if d.date() == today:
        return f"at {_clock(d)}"
    if (d.date() - today).days == 1:
        return f"tomorrow at {_clock(d)}"
    return f"{d:%a %b %d} at {_clock(d)}"


# ------------------------------------------------------------------ plugin hooks
def on_load(ctx):
    st = _State.get(ctx)
    st.stop.set()
    for t in st.threads:
        t.join(timeout=3)
    st.stop, st.threads = threading.Event(), []
    for fn in (st.pusher, st.listener):
        t = threading.Thread(target=fn, daemon=True, name=f"bolt_display.{fn.__name__}")
        t.start()
        st.threads.append(t)
    st.dirty.set()

    def alerted(original, text, *a, **kw):            # alerts (Home Assistant's bolt_say, the alert port) skip say()
        s = _State.get(ctx)
        if s.opt("mirror"):
            s.add("bolt", f"🔔 {text}", "pc")
        return original(text, *a, **kw)
    ctx.wrap("alert", alerted)

    def replied(original, text, *a, **kw):            # his AI chat answers stream in, so on_say doesn't hear them
        s = _State.get(ctx)
        if s.opt("mirror"):
            s.add("bolt", text, "pc")
        return original(text, *a, **kw)
    for name in ("on_reply", "on_voice_reply"):
        if callable(getattr(ctx.bot, name, None)):
            ctx.wrap(name, replied)


def on_unload(ctx):
    st = getattr(ctx.bot, "_bolt_display_state", None)
    if st:
        st.stop.set()
        st.dirty.set()


def on_settings(ctx):
    _State.get(ctx).dirty.set()


def on_message(text, source, ctx):
    st = _State.get(ctx)
    if st.opt("mirror"):
        st.add("you", text, "pc", bubble=False)


def on_say(text, ctx):
    st = _State.get(ctx)
    if st.opt("mirror"):
        st.add("bolt", text, "pc")


def on_action(ev, ctx):
    if ev.get("kind") == "reminder" or ev.get("source") == "phone":
        _State.get(ctx).dirty.set()


def _status(arg, ctx):
    st = _State.get(ctx)
    if not ctx.bot.ha.ready():
        return "The display needs Home Assistant: Menu, Settings, Connections."
    ago = int(time.time() - st.last_push) if st.last_push else None
    return (f"Display: sensor.{st.eid} {'sent ' + str(ago) + ' s ago' if ago is not None else 'not sent yet'}, "
            f"{'listening' if st.ws_ok else 'not listening yet'}, questions {'on' if st.opt('accept') else 'off'}.")


COMMANDS = {"display": _status}
