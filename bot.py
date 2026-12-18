"""
Taskbar Bot - a little robot that walks along your Windows taskbar,
pops alerts, and chats through Ollama (or a cloud AI API).

Run:   pythonw bot.py      (no console)   or   python bot.py
Alert: curl -X POST http://127.0.0.1:5005/alert -d "Build finished!"
"""
import html
import json
import math
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (QAction, QColor, QCursor, QFont, QFontMetrics, QIcon,
                           QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QMenu, QPushButton, QSystemTrayIcon,
                               QTabBar, QTextBrowser, QVBoxLayout, QWidget)

try:
    import winsound
except ImportError:  # not on Windows
    winsound = None

import apps as applib
import voice as voicelib
from media import MediaWatcher
from customize import CustomizeWindow
from reminders import parse_reminder, parse_time_answer, parse_when, reminder_subject, next_due, describe_repeat
from reminder_box import ReminderBox
from notifications import IgnoreAppsDialog, NotificationWatcher, friendly_app_name
import listen as listenlib
from tricks import TRICK_NAMES, TrickMixin, parse_trick
from scare import ScareMixin
from homeassist import INTENT as HA_INTENT, HomeAssistant
from mailcheck import INTENT as MAIL_INTENT, MailChecker
from connections import ConnectionsWindow
from secrets_store import get_secret, read_secret
from skills import DATA_DIR as SKILL_DATA_DIR, SkillManager
from share_setup import ShareSetupDialog
from secrets_store import set_secret
import botlink
from delivery import SEND_TO, DeliveryMixin
from sharing import SharingMixin
from chats import ChatsMixin
from todos import TodosMixin
from voice_id_mixin import VoiceIDMixin
from telegram_bot import TelegramMixin
from discord_bot import DiscordMixin
import notes as notelib
import sync_core
import safety
import feelings
from faces import face
from asking import AskingMixin
from calendar_watch import CalendarMixin
from pet_game import PetMixin, draw_hat
from steps import StepMixin
from focus_mode import FocusMixin
from buddy_day import BuddyDayMixin
from routine_triggers import RoutineTriggersMixin
from bolt_menu import BoltMenu
import animals as animallib
import scout as scoutlib
import robots as robotlib
from kinds import is_robot
import themes
import fx as fxlib

from paths import APP_DIR, DATA_DIR, launch_command
import subprocess
from updater import UpdateCard, Updater, clean_old, run_installer
from version import VERSION
HERE = APP_DIR
CONFIG_PATH = DATA_DIR / "config.json"
REMINDERS_PATH = DATA_DIR / "reminders.json"
SYNC_NAME = "sync.json"          # next to the reminders: what's shared with your other devices

DEFAULT_CONFIG = {
    "name": "Bolt",
    "look": {"head": "box", "body": "classic", "legs": "boots", "antenna": "ball", "color": "sky"},
    "theme": "auto",             # panels / menus / portals: "auto" (match the buddy) or a theme from kinds.py
    # "ollama", "openai" (any OpenAI-compatible API), "anthropic" or "none" (no chatting)
    "provider": "ollama",
    "ollama_url": "http://localhost:11434",
    "ollama_model": "qwen2.5:3b",
    "openai_url": "https://api.openai.com/v1",
    "openai_model": "gpt-4o-mini",
    "openai_key": "",          # or set the OPENAI_API_KEY env var
    "anthropic_model": "claude-haiku-5-5",
    "anthropic_key": "",       # or set the ANTHROPIC_API_KEY env var
    "personality": (
        "You are cheerful, a little sarcastic, and helpful. "
        "You love the user's taskbar and consider it your home."
    ),
    "alert_port": 5005,
    "scale": 3,                # pixel size of the sprite
    "walk_speed": 1.5,         # pixels per tick (~30 ticks per second)
    "chatter_minutes": 30,     # random remarks every ~N minutes, 0 = off
    "conversation_minutes": 20,  # bot starts a random conversation every ~N minutes, 0 = off
    "creativity": 1.1,         # temperature for random conversations (higher = weirder)
    "ai_ouch_chance": 0.5,     # chance the AI writes his reaction to being dropped (else a canned line)
    "catch_chance": 0.5,       # chance his rocket boots catch him when dropped (0 = never, 1 = always)
    "trick_minutes": 15,       # show off a random trick every ~N minutes (0 = off)
    "screen_hop_minutes": 12,  # with 2+ monitors, hop to another screen every ~N minutes (0 = off)
    "calendars": [],           # your calendars' names (Menu → Calendar); their links are in Windows Credential Manager
    "calendar_minutes": 5,     # tell you this long before a meeting (0 = don't)
    "snooze_minutes": 10,      # the Snooze button on the reminder pop-up
    "reminder_idle_dismiss_minutes": 30,   # put the pop-up away if you're away from the PC this long (0 = never)
    "wave_radius": 140,        # wave when the mouse comes this close (pixels), 0 = off
    "scare_chance": 0.25,      # sometimes the pointer spooks him instead (laser zap, jump, faint); 0 = never
    "scare_cooldown": 45,      # seconds between scares
    "burn_secs": 14,           # how long laser burn marks stay on the screen
    "wave_talk_chance": 0.3,   # chance he also says hi out loud when he waves
    "listen": True,            # wake word: "hey <name>" / "okay <name>", then speak
    "keep_listening": "asks",  # after answering you out loud, listen for your reply: "asks" (he asked something), "always" or "never"
    "keep_listening_secs": 12,
    "mic_device": "",          # part of the mic's name, "" = Windows default
    "safety_redact": True,     # hide card numbers, codes, passwords and keys from an AI on the internet (safety.py)
    "pilot_enabled": True,     # "pilot: …": he clicks and types on your PC for you (pilot.py), asking before anything risky
    "discord_enabled": False,  # talk to him in Discord DMs (discord_bot.py); the token is in Windows Credential Manager
    "telegram_enabled": False, # talk to him from Telegram (telegram_bot.py); the token is in Windows Credential Manager
    "calendar_app": "",        # where "add … to my calendar" opens: "google" or "outlook" ("" = guess from your email)
    "voice_id": False,         # only answer your voice (voice_id.py), once he's learned it ("learn my voice")
    "voice_id_strict": "normal",   # relaxed, normal or strict
    "wake_sensitivity": 0.6,   # 0-1, higher = needs a clearer "hey <name>" (fewer false wakes)
    "ha_enabled": False,       # Home Assistant (set up from the menu: Connections…). The token lives in
    "ha_url": "",              #   Windows Credential Manager, not in this file.
    "ha_events": True,         # let HA automations make him talk (event type "bolt_say")
    "ha_allow_unlock": False,  # allow "unlock the front door" / "open the garage"
    "routine_triggers_on": True,     # routines may start by themselves (Menu → Routines; routine_triggers.py)
    "routine_grace_minutes": 60,     # a routine time missed while the PC was off or asleep still runs if it's back within this long
    "email_enabled": False,    # IMAP email check (password in Windows Credential Manager)
    "email_server": "",
    "email_port": 993,
    "email_user": "",
    "email_minutes": 5,
    "email_announce": True,    # tell you when new mail arrives
    "skills": {},              # per-skill settings (e.g. weather city), managed by the skills themselves
    "skills_disabled": [],     # skill file names turned off in the Skills window
    "update_check": True,      # look for new versions on GitHub (once at start, then every 6 hours)
    "skip_version": "",        # an update you said "skip this one" to
    "link_enabled": True,      # bot friends: find nearby bots and swap files with them
    "link_port": 5007,
    "link_max_gb": 4,          # biggest delivery you will accept
    "explorer_menu": True,     # "Send with Bolt" when you right-click a file
    "friends": {},
    "notifications": True,     # pass Windows notifications on through Bolt
    "notify_speak": True,      # read them out loud (only when "Talk out loud" is on)
    "notify_read_body": True,  # read the message text too, not just the title
    "notify_ignore": [],       # app names to skip, e.g. ["NVIDIA", "Snipping Tool"]
    "react_to_media": True,    # dance to music, eat popcorn during movies on his screen
    "conversation_model": "qwen2.5:7b",  # Ollama model for starters (funnier); "" = same as chat
    "max_history": 20,
    "muted": False,
    "effects": True,           # pixel effects over him (confetti, sparkles, hearts...): fx.py, from pixelfx
    # talking out loud
    "voice_on": True,
    "voice_engine": "sapi",    # "sapi" = built-in Windows voices, "piper" = Piper neural TTS
    "voice_name": "David",     # David or Zira (part of the Windows voice name)
    "voice_rate": 1,           # -10 .. 10
    "voice_pitch": 4,          # -10 .. 10
    "voice_robot": 0.5,        # robot effect 0 (none) .. 1 (full tin can)
    "voice_volume": 100,
    "speak_chat": True,        # also read chat replies aloud
    "piper_exe": "",           # only for voice_engine "piper"
    "piper_model": "",
}


# --------------------------------------------------------------------------- config
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception as e:
            print("config.json is invalid, using defaults:", e)
            return cfg
    save_config(cfg)  # writes new default keys into the file
    return cfg


def save_config(cfg):
    try:
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except Exception as e:
        print("could not save config:", e)


def model_name(cfg):
    return cfg.get(f"{cfg['provider']}_model", "?")


# --------------------------------------------------------------------------- AI
def _post(url, body, headers, timeout=180):
    h = {"Content-Type": "application/json"}
    h.update(headers)
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=h)
    return urllib.request.urlopen(req, timeout=timeout)


def _sse_lines(resp):
    for raw in resp:
        line = raw.decode("utf-8", "replace").strip()
        if line.startswith("data:"):
            yield line[5:].strip()


def stream_chat(cfg, messages, on_token):
    """Stream a chat completion, calling on_token(text) for each piece."""
    provider = cfg["provider"]
    temp = cfg.get("_temperature")
    messages, hidden = safety.redact_messages(cfg, messages)      # card numbers, codes, keys: not to an AI online
    if hidden:
        print(f"safety: hid {hidden} secret{'s' * (hidden != 1)} from the AI")

    if provider == "ollama":
        body = {"model": cfg["ollama_model"], "messages": messages, "stream": True}
        if re.match(r"(?:qwen3|deepseek-r1|magistral)", cfg["ollama_model"] or ""):
            body["think"] = False                          # a chat buddy should answer, not think out loud for a minute
        if temp is not None:
            body["options"] = {"temperature": temp}
        with _post(cfg["ollama_url"].rstrip("/") + "/api/chat", body, {}) as r:
            for line in r:
                if not line.strip():
                    continue
                d = json.loads(line)
                if "error" in d:
                    raise RuntimeError(d["error"])
                t = d.get("message", {}).get("content", "")
                if t:
                    on_token(t)
                if d.get("done"):
                    break

    elif provider == "openai":
        key = cfg.get("openai_key") or get_secret("openai_key") or os.environ.get("OPENAI_API_KEY", "")
        body = {"model": cfg["openai_model"], "messages": messages, "stream": True}
        if temp is not None:
            body["temperature"] = min(temp, 2.0)
        url = cfg["openai_url"].rstrip("/") + "/chat/completions"
        with _post(url, body, {"Authorization": f"Bearer {key}"}) as r:
            for data in _sse_lines(r):
                if data == "[DONE]":
                    break
                d = json.loads(data)
                choices = d.get("choices") or []
                if choices:
                    t = (choices[0].get("delta") or {}).get("content") or ""
                    if t:
                        on_token(t)

    elif provider == "anthropic":
        key = cfg.get("anthropic_key") or get_secret("anthropic_key") or os.environ.get("ANTHROPIC_API_KEY", "")
        system = ""
        msgs = list(messages)
        if msgs and msgs[0]["role"] == "system":
            system = msgs.pop(0)["content"]
        while msgs and msgs[0]["role"] != "user":
            msgs.pop(0)
        merged = []  # Anthropic needs alternating roles
        for m in msgs:
            if merged and merged[-1]["role"] == m["role"]:
                merged[-1] = {"role": m["role"], "content": merged[-1]["content"] + "\n\n" + m["content"]}
            else:
                merged.append(dict(m))
        msgs = merged
        body = {"model": cfg["anthropic_model"], "max_tokens": cfg.get("_max_tokens", 1024),
                "system": system, "messages": msgs, "stream": True}
        if temp is not None:
            body["temperature"] = min(temp, 1.0)
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        with _post("https://api.anthropic.com/v1/messages", body, headers) as r:
            for data in _sse_lines(r):
                d = json.loads(data)
                if d.get("type") == "content_block_delta":
                    t = d.get("delta", {}).get("text", "")
                    if t:
                        on_token(t)
                elif d.get("type") == "error":
                    raise RuntimeError(d.get("error", {}).get("message", "API error"))
                elif d.get("type") == "message_stop":
                    break
    elif provider == "none":
        raise RuntimeError("I don't have a brain hooked up yet. Right-click me → Menu → Settings → Setup… to pick one")
    else:
        raise RuntimeError(f"Unknown provider '{provider}' in config.json")


class ChatWorker(QThread):
    token = Signal(str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, cfg, messages):
        super().__init__()
        self.cfg = dict(cfg)
        self.messages = list(messages)

    def run(self):
        out = []

        def on_tok(t):
            out.append(t)
            self.token.emit(t)

        try:
            stream_chat(self.cfg, self.messages, on_tok)
            self.done.emit("".join(out))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            self.failed.emit(f"HTTP {e.code}: {body}")
        except urllib.error.URLError as e:
            self.failed.emit(f"I can't reach the AI server ({e.reason}).")
        except Exception as e:
            self.failed.emit(f"Error: {e}")


# --------------------------------------------------------------------------- alert server
class Bridge(QObject):
    alert = Signal(str, bool)   # text, rephrase-with-AI
    health = Signal(bool)
    apps_ready = Signal(object)
    start_ready = Signal(object)
    ha_reply = Signal(object, str, bool)   # reply (None = not a device), original text, said out loud?
    send_files = Signal(list)              # files from Explorer's "Send with Bolt"


def make_handler(bridge):
    class AlertHandler(BaseHTTPRequestHandler):
        def _reply(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/alert":
                text = parse_qs(u.query).get("text", [""])[0].strip()
                if not text:
                    return self._reply(400, {"error": "missing ?text="})
                bridge.alert.emit(text, False)  # GET never spends AI tokens
                return self._reply(200, {"ok": True})
            self._reply(200, {"bot": "alive", "post": "/alert"})

        def do_POST(self):
            if urlparse(self.path).path == "/send-files":
                # custom header = only our helper script, never a web page (browsers can't add it cross-site)
                if self.headers.get("X-Bolt-Local") != "1":
                    return self._reply(403, {"error": "forbidden"})
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    paths = [str(x) for x in json.loads(self.rfile.read(min(n, 1 << 20))).get("paths", [])][:50]
                except Exception:
                    return self._reply(400, {"error": "bad request"})
                bridge.send_files.emit(paths)
                return self._reply(200, {"ok": True})
            if urlparse(self.path).path != "/alert":
                return self._reply(404, {"error": "use /alert"})
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n).decode("utf-8", "replace")
            try:
                d = json.loads(body)
                text = str(d.get("text") or d.get("message") or "").strip()
                ai = bool(d.get("ai"))
            except Exception:
                text, ai = body.strip(), False
            if not text:
                return self._reply(400, {"error": "empty alert"})
            bridge.alert.emit(text, ai)
            self._reply(200, {"ok": True})

        def log_message(self, *args):
            pass

    return AlertHandler


def start_alert_server(port, bridge):
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(bridge))
    except OSError:
        return None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


OPEN_MENU = re.compile(r"^(?:hey\s+\w+,?\s+)?(?:please\s+)?(?:open|show)(?:\s+me)?\s+(?:your|the|bolt'?s)\s+(?:menu|settings)(?:\s+please)?[.!?]*$", re.I)
OPEN_APP = re.compile(
    r"^(?:hey\s+\w+,?\s+)?(?:please\s+)?(?:(?:can|could|would) you\s+)?(?:please\s+)?"
    r"(open|launch|start|run|fire up|pull up)\s+(?:up\s+)?(?:the\s+|my\s+)?(.+?)"
    r"(?:\s+app)?(?:\s+for me)?(?:\s+please)?[.!?]*$", re.IGNORECASE)

_VERBS = (r"(?:open|close|quit|exit|kill|launch|start|play|pause|resume|stop|go\s+to|switch\s+to|show(?:\s+me)?|turn\s+(?:on|off)"
          r"|set|add|remind|email|reply|pilot|mute|unmute|lock|search|look\s+up|find|in\s+(?:chrome|edge|firefox|brave))")
FILLER = re.compile(rf"^(?:(?:yes|yeah|yep|ok(?:ay)?|um+|uh+|er+|so|and|alright|all\s+right|right|hey)[,.!\s]+)+(?=(?:please\s+)?{_VERBS}\b)", re.I)
VERB_COMMA = re.compile(rf"^((?:please\s+)?{_VERBS})\s*,\s*", re.I)


def tidy_command(text):
    """What speech-to-text adds around a command: "Yes, close, Jellyfin." -> "close Jellyfin." """
    t = FILLER.sub("", text.strip())
    return VERB_COMMA.sub(r"\1 ", t)


# Sparks for random conversations. Add your own!
CONVO_SEEDS = [
    "what pigeons are secretly planning", "a world where gravity takes Tuesdays off",
    "which kitchen appliance would win in a fight", "inventing a new holiday",
    "if the moon had a gift shop", "the user's computer having feelings",
    "a conspiracy theory about socks vanishing in the dryer", "time travel, but only 5 minutes",
    "rating clouds", "what the taskbar icons gossip about at night",
    "the worst superpower imaginable", "a sandwich you'd invent", "dinosaurs with smartphones",
    "if dogs could file complaints", "naming a new color", "an alien reviewing Earth online",
    "living inside a video game", "the most useless invention", "a raccoon running for mayor",
    "what you'd do with a pet cloud", "if every door led somewhere random",
    "swapping lives with a houseplant", "a talent show for robots",
    "the secret life of the mouse cursor", "an underwater city's tourist brochure",
    "which fictional world you'd move to", "a potato with ambition",
    "speaking only in movie quotes for a day", "a heist where the loot is cheese",
    "an extremely specific fear", "unpopular food opinions", "if the internet went on vacation",
    "a cooking show for ghosts", "the user's mysterious secret backstory", "a duck who learned to code",
]

# What he says after being dropped, by how far he fell. Add your own!
OUCH = {
    "light": [
        "Oof.", "Graceful. Totally meant that.", "Stuck the landing! ...mostly.",
        "Hey, careful with the merchandise.", "Boop. I'm fine.", "A little warning next time?",
        "My ankle servo says hi.",
    ],
    "medium": [
        "OW. My circuits!", "I think I bit my antenna.", "Who moved the floor?!",
        "Rude. Very rude.", "That's going in my incident report.",
        "I'm fine. I'm FINE. Everything's spinning, but I'm fine.",
        "Did anyone get the license plate of that taskbar?", "I can taste my own firmware.",
        "Three out of ten. The landing was not my best work.",
    ],
    "big": [
        "WHO TURNED ON GRAVITY?!", "I saw my whole boot sequence flash before my eyes.",
        "My screen is CRACKED. Do you know how expensive pixels are?",
        "I can hear colors now. Is that normal?", "Tell the Recycle Bin... I loved him.",
        "Error 404: dignity not found.", "That was the TOP of the screen. THE TOP.",
        "I'm suing. I'll find a lawyer app.", "Is this... is this the BIOS? Am I in robot heaven?",
        "Everything hurts and my antenna is pointing at the wrong satellite.",
        "Remind me never to trust you with anything ever again.",
        "My rocket boots chose violence today. Against ME.",
        "Note to self: the boots have an ON switch.",
    ],
}
# What an animal buddy says instead of the robot lines above (same keys as the robot lists).
PET_FLAVOR = {
    "OUCH": {
        "light": ["Oof.", "Graceful. Totally meant that.", "Stuck the landing! ...mostly.",
                  "Hey, careful with the merchandise.", "Blub. I'm fine.", "A little warning next time?",
                  "My tiny toe beans say hi."],
        "medium": ["OW. My gills!", "I think I bit my tail.", "Who moved the floor?!", "Rude. Very rude.",
                   "That's going in my incident report.", "I'm fine. I'm FINE. Everything's spinning, but I'm fine.",
                   "Did anyone get the license plate of that taskbar?", "I can taste my own pond water.",
                   "Three out of ten. The landing was not my best work."],
        "big": ["WHO TURNED ON GRAVITY?!", "I saw my whole life flash before my eyes. It was mostly naps.",
                "I need a BANDAGE. Do you know how expensive cute bandages are?",
                "I can hear colors now. Is that normal?", "Tell the Recycle Bin... I loved him.",
                "Error 404: dignity not found.", "That was the TOP of the screen. THE TOP.",
                "I'm suing. I'll find a lawyer app.", "Is this... is this the big pond in the sky?",
                "Everything hurts and my ears are all tangled.",
                "Remind me never to trust you with anything ever again.",
                "My wings chose violence today. Against ME.", "Note to self: flap the wings BEFORE the ground."],
    },
    "MUSIC_START": ["Ooh, I love this song!", "Dance break!", "This is my JAM.", "*happy wiggle intensifies*",
                    "Can't stop, won't stop.", "Bop bop bop!"],
    "MOVIE_START": ["Movie time! Pass the popcorn.", "Shh, it's starting!", "Popcorn! My favourite!",
                    "I got the good seats.", "No spoilers!"],
    "MOVIE_MID": ["*crunch crunch*", "Ooh, this is the good part.", "*munch*", "Did you see that?!",
                  "I'm not crying, my whiskers are just damp.", "*quietly nibbles a popcorn*"],
    "MOVIE_END": ["Great movie! Ten out of ten, would eat popcorn again.", "Aww, is it over?",
                  "That was awesome. Same time tomorrow?", "I need to lie down after that one."],
    "HOP_FLY": ["Road trip!", "Off to the other screen. Don't wait up!", "Wings, take me somewhere new!",
                "This screen's getting boring. Bye!"],
    "HOP_ARRIVE": ["Ooh, new screen. Nice place you've got here.", "Made it!", "Hello, other monitor!",
                   "What's over here?", "Ta-da!", "Smells like pixels in here."],
    "CATCH_START": ["Tiny wings, don't fail me now!", "Not today, gravity!", "FLAP! FLAP! FLAP!",
                    "Whoa whoa whoa—", "Wings! WINGS!", "Emergency fluffy landing!"],
    "CATCH_LAND": ["Nailed it.", "Ten out of ten landing.", "Did you see that? DID YOU SEE THAT?",
                   "Gravity: zero. Me: one.", "And THAT's why I have wings.", "Smooth. Like a bubble.",
                   "You'll have to try harder than that."],
}
TRAVEL_STATES = ("fly", "hover", "jump", "portal_walk", "portal_in", "portal_out", "perch", "trick", "meet", "dive", "scan")
CATCH_DECEL = 2.6   # net upward braking per tick while the boots save him
WAVE_LINES = ["Hi!", "Oh hey!", "Hello there!", "Hiya!", "*waves*", "Heyyy!", "Oh! It's you!",
              "Need something?", "Boop!"]
MUSIC_START = ["Ooh, I love this song!", "Dance break!", "This is my JAM.", "*robot dance intensifies*",
               "Can't stop, won't stop.", "Beep boop, bop bop!"]
MUSIC_END = ["Aww, the music stopped.", "Encore! Encore!", "Phew, what a workout.", "That was a bop."]
MOVIE_START = ["Movie time! Pass the bolts.", "Shh, it's starting!", "Popcorn? No. Pop-BOLTS.",
               "I got the good seats.", "No spoilers!"]
MOVIE_MID = ["*crunch crunch*", "Ooh, this is the good part.", "*munch*", "Did you see that?!",
             "I'm not crying, my optics are leaking.", "*quietly crunches a hex nut*"]
MOVIE_END = ["Great movie! Ten out of ten, would eat bolts again.", "Aww, is it over?",
             "That was awesome. Same time tomorrow?", "I need to lie down after that one."]
HOP_FLY = ["Road trip!", "Off to the other screen. Don't wait up!", "Boots, take me somewhere new!",
           "This screen's getting boring. Bye!"]
HOP_JUMP = ["Hup!", "PARKOUR!", "Watch this jump!", "I believe I can fly... well, jump.",
            "Three, two, one... YEET!"]
HOP_PORTAL = ["Portal time!", "Opening a shortcut...", "Interdimensional travel, coming up!",
              "I know a shortcut.", "Abracadabra, other monitor!"]
HOP_ARRIVE = ["Ooh, new screen. Nice place you've got here.", "Made it!", "Hello, other monitor!",
              "What's over here?", "I'm the first robot to set foot on this screen.",
              "Ta-da!", "Smells like pixels in here."]
CATCH_START = [
    "Rocket boots, don't fail me now!", "Not today, gravity!", "THRUSTERS! THRUSTERS!",
    "Whoa whoa whoa—", "Boots! BOOTS!", "Emergency landing protocol!",
]
CATCH_LAND = [
    "Nailed it.", "Ten out of ten landing.", "Did you see that? DID YOU SEE THAT?",
    "Gravity: zero. Bolt: one.", "And THAT's why I wear the boots.", "Smooth. Like butter. Robot butter.",
    "You'll have to try harder than that.",
]
OUCH_REPEAT = [
    "Again?! Is this a hobby for you?", "I'm starting to think this isn't an accident.",
    "Drop count: {n}. I'm keeping score.", "You know I remember every one of these, right?",
    "Drop number {n}. I'm telling the Task Manager.", "Okay, at this point I'm just a toy to you.",
    "{n} drops. I want hazard pay.",
]
POKE = [
    "Don't poke me while I'm down!", "Five more minutes...", "Ow. Still recovering here.",
    "Is that a doctor? No? Then stop poking.", "Just... give me a sec.",
]
PICKUP = [
    "Wheee!", "Put me down!", "Where are we going?", "I'm afraid of heights!",
    "Gentle, gentle!", "Ooh, the view up here!", "This had better be a hug.",
]

CONVO_MOODS = [
    "dead serious, like it's urgent news", "whispering a secret", "wildly overexcited",
    "suspicious and paranoid", "like a nature documentary narrator", "philosophical at 3am",
    "like you just woke up from a very strange dream", "dramatic, like a soap opera",
]


def convo_prompt():
    seed, mood = random.choice(CONVO_SEEDS), random.choice(CONVO_MOODS)
    return (
        "Blurt out a random, completely off-the-wall conversation starter, the way a weird "
        "friend does out of nowhere. Make a bizarre, oddly specific claim, confession or "
        "hypothetical, then ask the user a question about it that they'll want to answer. "
        f"Topic spark: {seed}. Tone: {mood}. "
        "Avoid boring openers like 'What if', 'Have you ever' or 'Ever notice'. "
        "No greetings, no 'let's talk about it', and don't mention the topic or tone you "
        "were given. 1-2 short sentences.\n"
        "Example of the energy (don't copy it): \"I'm 80% sure the Recycle Bin has been "
        "unionizing the other icons. If it went on strike, what's its first demand?\""
    )


# --------------------------------------------------------------------------- drawing
OUT = QColor("#1e2430")
SCREEN = QColor("#12202e")
EYE_ALERT = QColor("#ffd84a")
CRACK = QColor("#c9d6e3")
NOZZLE = QColor("#5b6472")
FLAME_O = QColor("#ff8a1f")
FLAME_Y = QColor("#ffe066")
BOLT_GRAY = QColor("#aab4c3")
BOLT_DARK = QColor("#6b7585")
GRID_W, GRID_H = 18, 22
KIND_WORDS = re.compile(r"\b(?:thanks?|thank you|thx|love (?:you|ya)|good (?:bot|boy|girl|job)|you'?re (?:the best|awesome|amazing|so cute))\b", re.I)
PAD_X, PAD_TOP, PAD_BOT = 4, 7, 5   # empty grid cells around the robot for squash, stars, sparks, flames

# Customizable look. Pick a buddy: the robot (head/body/legs/antenna parts) or an animal from animals.py.
# Add robot parts here (and a branch in draw_classic_robot); add animals in animals.py.
PALETTES = {
    "sky": {"label": "Sky blue", "body": "#6ec6ff", "shade": "#3a8fd1", "eye": "#7dffb0",
            "boot": "#e0533d", "boot_hi": "#ff9b7a", "tip": "#ff6b6b"},
    "cherry": {"label": "Cherry red", "body": "#ff7a85", "shade": "#c9404f", "eye": "#ffe066",
               "boot": "#3a6fd1", "boot_hi": "#7fb0ff", "tip": "#ffe066"},
    "lime": {"label": "Toxic lime", "body": "#a3e86a", "shade": "#4f9d2d", "eye": "#6ef3ff",
             "boot": "#8b5cf6", "boot_hi": "#c4a8ff", "tip": "#ff7ad9"},
}
ALL_COLORS = {**{k: dict(v, animal="robot") for k, v in PALETTES.items()},
              **{k: dict(v) for k, v in scoutlib.COLORS.items()},
              **{k: dict(v) for k, v in robotlib.COLORS.items()},
              **{k: dict(v) for k, v in animallib.COLORS.items()}}
ANIMAL_NAMES = {"robot": "Robot", "scout": scoutlib.LABEL,
                **{k: v["label"] for k, v in robotlib.TYPES.items()}, **{k: v["label"] for k, v in animallib.ANIMALS.items()}}
PARTS = {
    "animal": ANIMAL_NAMES,
    "color": {k: v["label"] for k, v in ALL_COLORS.items()},
    "head": {"box": "Box", "round": "Round", "dome": "Dome"},
    "body": {"classic": "Classic", "barrel": "Barrel", "slim": "Slim"},
    "legs": {"boots": "Rocket boots", "springs": "Springs", "mech": "Mech feet"},
    "antenna": {"ball": "Ball", "twin": "Twin", "propeller": "Propeller"},
}
ROBOT_PARTS = ("head", "body", "legs", "antenna")
# which buttons the Customize window shows for each buddy
PART_FILTER = {a: {"color": [k for k, v in ALL_COLORS.items() if v["animal"] == a],
                   **{part: (list(PARTS[part]) if a == "robot" else []) for part in ROBOT_PARTS}}
               for a in ANIMAL_NAMES}
DEFAULT_LOOK = {"animal": "robot", "color": "sky", "head": "box", "body": "classic", "legs": "boots", "antenna": "ball"}

# legacy names (sky palette) used by other widgets
BODY = QColor(PALETTES["sky"]["body"])
SHADE = QColor(PALETTES["sky"]["shade"])
EYE = QColor(PALETTES["sky"]["eye"])
BOOT = QColor(PALETTES["sky"]["boot"])


def full_look(look):
    """Fill in defaults. A look with no "animal" is a robot (older configs, robot friends who visit)."""
    out = dict(DEFAULT_LOOK)
    for k, v in (look or {}).items():
        if k in PARTS and v in PARTS[k]:
            out[k] = v
    if out["color"] not in PART_FILTER[out["animal"]]["color"]:
        out["color"] = PART_FILTER[out["animal"]]["color"][0]
    return out


def is_pet(look):
    return not is_robot(full_look(look))


def draw_robot(p, s, pose, look=None):
    """Draw your buddy: the robot, or an animal from animals.py (same pose keys for both)."""
    look = full_look(look)
    if look["animal"] == "robot":
        draw_classic_robot(p, s, pose, look)
    elif look["animal"] == "scout":
        scoutlib.draw_scout(p, s, pose, look)
    elif look["animal"] in robotlib.TYPES:
        robotlib.draw_type(p, s, pose, look)
    else:
        animallib.draw_animal(p, s, pose, look)


def draw_classic_robot(p, s, pose, look):
    def px(x, y, w=1, h=1, c=OUT):
        p.fillRect(int(x * s), int(y * s), int(w * s), int(h * s), c)

    pal = PALETTES.get(look["color"], PALETTES["sky"])
    body_c, shade_c, eye_c = QColor(pal["body"]), QColor(pal["shade"]), QColor(pal["eye"])
    boot_c, boot_hi = QColor(pal["boot"]), QColor(pal["boot_hi"])
    t = pose.get("t", 0)
    by = pose.get("by", 0)
    alert = pose.get("alert", False)
    eye = EYE_ALERT if alert else eye_c
    eyes = pose.get("eyes")
    bent = pose.get("bent")

    # ---- antenna
    tip = EYE_ALERT if (alert and pose.get("flash")) else QColor(pal["tip"])
    ant = look["antenna"]
    if ant == "twin":
        px(6, 1 + by, 1, 2)
        px(5, 0 + by, 2, 1, tip)
        if bent:
            px(12, 2 + by, 1, 1)
            px(13, 1 + by, 1, 1)
            px(14, 1 + by, 2, 1, tip)
        else:
            px(11, 1 + by, 1, 2)
            px(11, 0 + by, 2, 1, tip)
    elif ant == "propeller":
        if bent:
            px(9, 2 + by, 1, 1)
            px(10, 1 + by, 1, 1)
            px(10, 0 + by, 4, 1, tip)               # drooping, stopped blade
        else:
            px(9, 1 + by, 1, 2)
            spin = (t // (1 if pose.get("flame") else 3)) % 4
            width = (7, 3, 1, 3)[spin]
            px(9.5 - width / 2, 0 + by, width, 1, tip)
            px(9, 0 + by, 1, 1)                      # hub
    else:  # ball
        if bent:
            px(9, 2 + by, 1, 1)
            px(10, 1 + by, 1, 1)
            px(11, 1 + by, 2, 1, tip)
        else:
            px(9, 1 + by, 1, 2)
            px(8, 0 + by, 3, 1, tip)

    # ---- head
    hd = look["head"]
    if hd == "round":
        px(4, 3 + by, 10, 1)
        px(3, 4 + by, 12, 6)
        px(4, 10 + by, 10, 1)
        px(4, 4 + by, 10, 6, body_c)
        px(2, 6 + by, 1, 2, shade_c)                 # ear bolts
        px(15, 6 + by, 1, 2, shade_c)
    elif hd == "dome":
        px(5, 2 + by, 8, 1)
        px(4, 3 + by, 10, 1)
        px(3, 4 + by, 12, 7)
        px(5, 3 + by, 8, 1, body_c)
        px(4, 4 + by, 10, 6, body_c)
        px(6, 3 + by, 2, 1, QColor(255, 255, 255, 140))   # shine
        px(4, 9 + by, 10, 1, shade_c)                      # chin band
    else:  # box
        px(3, 3 + by, 12, 8)
        px(4, 4 + by, 10, 6, body_c)
    px(4, 4 + by, 10, 6, SCREEN)                       # a big face screen, so his face reads at a glance
    if pose.get("crack"):
        for cx, cy in ((5, 5), (6, 6), (7, 6), (7, 7), (8, 8), (12, 5), (11, 6)):
            px(cx, cy + by, 1, 1, CRACK)
    face(px, pose, eye, QColor("#ffffff"), by, (5, 11), 5, (8, 2, 9))

    # ---- neck + body
    px(8, 11 + by, 2, 1)
    bd = look["body"]
    light = eye_c if (t // 15) % 2 else shade_c
    if bd == "barrel":
        px(4, 12 + by, 10, 1)
        px(3, 13 + by, 12, 4)
        px(4, 17 + by, 10, 1)
        px(4, 13 + by, 10, 4, body_c)
        px(4, 16 + by, 10, 1, shade_c)
        px(5, 14 + by, 1, 1, shade_c)                # rivets
        px(12, 14 + by, 1, 1, shade_c)
        px(8, 14 + by, 2, 1, light)
    elif bd == "slim":
        px(5, 12 + by, 8, 6)
        px(6, 13 + by, 6, 4, body_c)
        px(6, 15 + by, 6, 1, shade_c)                # belt
        px(8, 15 + by, 2, 1, light)                  # glowing buckle
        px(4, 13 + by, 1, 1)                         # shoulders
        px(13, 13 + by, 1, 1)
    else:  # classic
        px(4, 12 + by, 10, 6)
        px(5, 13 + by, 8, 4, body_c)
        px(5, 16 + by, 8, 1, shade_c)
        px(8, 14 + by, 2, 1, light)

    # ---- arms
    arms = pose.get("arms", "down")
    if arms == "glass":  # holding a magnifying glass out in front
        px(2, 13 + by, 2, 4, shade_c)
        px(14, 12 + by, 3, 2, shade_c)
        px(17, 10 + by, 1, 3, QColor("#8a5a2b"))          # handle
        for gx, gy in ((17, 5), (18, 5), (19, 5), (16, 6), (20, 6), (16, 7), (20, 7),
                       (16, 8), (20, 8), (17, 9), (18, 9), (19, 9)):
            px(gx, gy + by, 1, 1, QColor("#d9dee6"))       # rim
        px(17, 6 + by, 3, 3, QColor(170, 220, 255, 120))   # lens
        px(17, 6 + by, 1, 1, QColor("white"))              # glint
    elif arms == "flop":
        px(0, 16 + by, 4, 2, shade_c)
        px(14, 16 + by, 4, 2, shade_c)
    elif arms == "up":
        px(2, 9 + by, 2, 4, shade_c)
        px(14, 9 + by, 2, 4, shade_c)
    elif arms == "wave":
        px(2, 13 + by, 2, 4, shade_c)
        px(14, 9 + by, 2, 4, shade_c)
    elif arms == "hold":                 # reaching into the popcorn bucket
        px(2, 13 + by, 2, 4, shade_c)
        px(14, 14 + by, 2, 3, shade_c)
    elif arms == "eat":                  # hand up at his mouth
        px(2, 13 + by, 2, 4, shade_c)
        px(14, 11 + by, 2, 3, shade_c)
        px(12, 8 + by, 2, 2, shade_c)
        if pose.get("snack"):
            px(11, 8 + by, 1, 1, BOLT_GRAY)
    elif arms == "mic":                  # holding a microphone up to his mouth
        px(2, 13 + by, 2, 4, shade_c)
        px(14, 12 + by, 2, 3, shade_c)                     # arm
        px(13, 10 + by, 2, 2, shade_c)                     # hand
        px(13, 8 + by, 1, 2, QColor("#2b2f36"))            # handle
        px(12, 6 + by, 3, 2, QColor("#9aa3ad"))            # mic head
        px(12, 6 + by, 1, 1, QColor("white"))              # shine
        px(12, 8 + by, 3, 1, QColor("#5d646e"))            # collar
    elif arms == "wave2":                # hand tipped outward: the other half of a wave
        px(2, 13 + by, 2, 4, shade_c)
        px(14, 11 + by, 2, 2, shade_c)
        px(16, 8 + by, 2, 3, shade_c)
    else:
        px(2, 13 + by, 2, 4, shade_c)
        px(14, 13 + by, 2, 4, shade_c)

    # ---- legs
    legs = pose.get("legs", 0)
    if legs == "splat":
        px(2, 19, 5, 2)
        px(11, 19, 5, 2)
        px(0, 19, 3, 2, boot_c)
        px(15, 19, 3, 2, boot_c)
        return
    if legs == "sit":
        px(6, 18 + by, 5, 2)
        px(11, 18 + by, 3, 2, boot_c)
        px(14, 18 + by, 1, 2, NOZZLE)
        return

    lg = look["legs"]

    def foot(x, lift, flame):
        if lg == "springs":
            for k, yy in enumerate(range(18, 21 - lift)):   # coil
                px(x + (k % 2), yy, 1, 1, NOZZLE)
            px(x - 1, 21 - lift, 4, 1, boot_c)              # pad
            px(x - 1, 21 - lift, 1, 1, boot_hi)
        elif lg == "mech":
            px(x, 18, 2, 1, NOZZLE)                         # piston
            px(x, 19 - lift, 2, 1)
            px(x - 1, 20 - lift, 5, 1, boot_hi)
            px(x - 1, 21 - lift, 5, 1, boot_c)
            px(x + 3, 21 - lift, 1, 1)                      # toe
        else:  # rocket boots
            px(x, 18, 2, 1)                                 # shin
            px(x - 1, 19 - lift, 4, 2, boot_c)              # boot
            px(x - 1, 19 - lift, 1, 1, boot_hi)             # shine
            px(x - 1, 21 - lift, 4, 1, NOZZLE)              # sole / thruster
        if flame:
            fl = flame + (1 if (t // 2) % 2 else 0)         # flicker
            px(x - 1, 22 - lift, 4, 1, FLAME_O)
            px(x, 23 - lift, 2, fl, FLAME_O)
            px(x, 22 - lift, 2, max(1, fl - 1), FLAME_Y)
            px(x, 22 - lift, 1, 1, QColor("white"))

    flame = pose.get("flame", 0)
    if flame:
        foot(6, 0, flame)
        foot(11, 0, flame)
        return
    lift_l = 1 if legs == 2 else 0
    lift_r = 1 if legs == 0 else 0
    foot(6, lift_l, 0)
    foot(11, lift_r, 0)


POP_W, POP_Y = QColor("#fff6dc"), QColor("#ffd65a")


def draw_bucket(p, s, by, pet=False):
    """A striped popcorn bucket (full of bolts for the robot), held in front of him."""
    def px(x, y, w=1, h=1, c=OUT):
        p.fillRect(int(x * s), int(y * s), int(w * s), int(h * s), c)
    top = 13 + by
    a, b = (POP_W, POP_Y) if pet else (BOLT_GRAY, BOLT_DARK)
    for bx, bty, c in ((10, 0, a), (12, -1, b), (13, 0, a), (15, 0, b), (11, -1, a), (14, -1, a), (12, 0, a)):
        px(bx, top + bty, 1, 1, c)                   # heap of bolts and nuts
    px(9, top + 1, 8, 1, OUT)                        # rim
    for i in range(7):                               # red / white stripes
        px(9 + i, top + 2, 1, 5, QColor("#e0533d") if i % 2 == 0 else QColor("#f4f1ea"))
    px(9, top + 2, 1, 5, OUT)
    px(16, top + 2, 1, 5, OUT)
    px(10, top + 7, 6, 1, OUT)


def robot_icon(look=None):
    pm = QPixmap((GRID_W + 4) * 2, (GRID_H + 4) * 2)    # room for gills / ears / tails outside the body grid
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.translate(2 * 2, 3 * 2)
    draw_robot(p, 2, {"legs": 1, "eyes": "happy" if is_pet(look) else None}, look)
    p.end()
    return QIcon(pm)


# --------------------------------------------------------------------------- speech bubble
class Bubble(QWidget):
    PAD, TAIL, MAXW = 10, 10, 260
    clicked = Signal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.label = QLabel(self)
        self.label.setWordWrap(True)
        self.label.setStyleSheet("color:#1e2430;")
        self.label.setFont(QFont("Segoe UI", 10))
        self.tail_x = 20
        self.timer = QTimer(self, singleShot=True, timeout=self.hide)

    def show_text(self, text, secs=8):
        self.label.setStyleSheet(f"color:{themes.panel()['bubble_text']};")
        fm = QFontMetrics(self.label.font())
        r = fm.boundingRect(QRect(0, 0, self.MAXW, 4000), Qt.TextWordWrap, text)
        w, h = max(r.width(), 30) + 4, r.height() + 4
        self.label.setText(text)
        self.label.setGeometry(self.PAD, self.PAD, w, h)
        self.resize(w + 2 * self.PAD, h + 2 * self.PAD + self.TAIL)
        self.show()
        if secs:
            self.timer.start(int(secs * 1000))
        else:
            self.timer.stop()

    def place_over(self, bot, area):
        cx = bot.x() + bot.width() // 2
        x = max(area.left() + 4, min(cx - self.width() // 2, area.right() - self.width() - 4))
        y = bot.y() + int(bot.scale * (PAD_TOP + 1)) - self.height()
        self.tail_x = max(14, min(cx - x, self.width() - 14))
        self.move(x, y)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height() - self.TAIL
        path = QPainterPath()
        path.addRoundedRect(1, 1, w - 2, h - 2, 10, 10)
        tail = QPainterPath()
        tail.moveTo(self.tail_x - 8, h - 2)
        tail.lineTo(self.tail_x, h + self.TAIL - 1)
        tail.lineTo(self.tail_x + 8, h - 2)
        tail.closeSubpath()
        path = path.united(tail)
        pal = themes.panel()
        p.setPen(QPen(QColor(pal["bubble_line"]), 1 if themes.name() == "tech" else 1.5))
        p.setBrush(QColor(pal["bubble"]))
        p.drawPath(path)
        if themes.name() != "tech":                      # a little sprig of leaves (or mushrooms, bubbles, stars) on the corner
            themes.sprig(p, w)

    def mousePressEvent(self, e):
        self.hide()
        self.clicked.emit()


# --------------------------------------------------------------------------- portal
class Portal(QWidget):
    """A swirling oval portal that stands on the taskbar."""

    def __init__(self, scale):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.s = scale
        self.setFixedSize(20 * scale, 36 * scale)
        self.amount = 0.0      # 0 closed .. 1 fully open
        self.target = 0.0
        self.style = None      # None = follow the current theme
        self.t = 0
        self.sparks = []
        self.timer = QTimer(self, interval=33, timeout=self._tick)

    def open_at(self, center_x, ground_bottom):
        self.move(int(center_x - self.width() / 2), int(ground_bottom - self.height() + 2))
        self.amount, self.target = 0.0, 1.0
        self.show()
        self.timer.start()

    def close_portal(self):
        self.target = 0.0

    def center_x(self):
        return self.x() + self.width() / 2

    def _tick(self):
        self.t += 1
        self.amount += (self.target - self.amount) * 0.18
        if self.target == 0 and self.amount < 0.03:
            self.timer.stop()
            self.hide()
            return
        if random.random() < 0.6 * self.amount:
            a = random.uniform(0, math.tau)
            self.sparks.append([a, 1.0, random.randint(10, 20), random.randrange(5)])
        for sp in self.sparks:
            sp[1] *= 0.9          # spiral inward
            sp[0] += 0.25
            sp[2] -= 1
        self.sparks = [sp for sp in self.sparks if sp[2] > 0]
        self.update()

    def paintEvent(self, e):
        if self.amount <= 0.01:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        rx, ry = (w / 2 - 4) * min(1.0, self.amount * 1.2), (h / 2 - 4) * self.amount
        name = self.style or themes.name()
        st = themes.portal_style(name)
        for k, alpha in ((1.25, 30), (1.1, 60)):                       # glow
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(*st["glow"], alpha))
            p.drawEllipse(QPoint(int(cx), int(cy)), int(rx * k), int(ry * k))
        for i, c in enumerate(st["rings"]):                            # swirling rings
            f = 1 - i * 0.18
            wob = math.sin(self.t * 0.2 + i) * 0.04
            p.setBrush(QColor(c))
            p.drawEllipse(QPoint(int(cx + math.sin(self.t * 0.15 + i) * 2), int(cy)),
                          int(rx * (f + wob)), int(ry * (f - wob)))
        p.setBrush(QColor(st["hole"]))
        p.drawEllipse(QPoint(int(cx), int(cy)), int(rx * 0.22), int(ry * 0.3))
        if name != "tech":
            # a living arch: leaves round the edge, sparkles swirling in, mushrooms at its feet
            for k in range(14):
                a = -math.pi / 2 + (k / 13 - 0.5) * math.pi * 1.6 + math.sin(self.t * 0.05 + k) * 0.03
                lx, ly = cx + math.cos(a) * rx * 1.02, cy + math.sin(a) * ry * 1.02
                themes.bit(p, name, lx, ly, 3.4 * self.s * self.amount, math.degrees(a) + (60 if k % 2 else -60), k)
            for a, r, life, k in self.sparks:
                themes.star(p, cx + math.cos(a) * rx * r, cy + math.sin(a) * ry * r,
                            self.s * (0.6 + life / 30), QColor(st["spark"][k % len(st["spark"])]))
            if self.amount > 0.5:
                for k, (dx, size) in enumerate(((-0.95, 1.4), (-0.65, 0.9), (0.75, 1.2), (1.0, 0.8))):
                    themes.sprout(p, name, cx + dx * rx, h - 2, size * self.s * 2.2 * self.amount, k)
        else:
            p.setPen(Qt.NoPen)                                          # tech gate: chasing segment lights
            for k in range(16):
                a = k * math.tau / 16
                on = (k + self.t // 2) % 4 == 0
                c = QColor(st["segment"])
                c.setAlpha(255 if on else 60)
                p.setBrush(c)
                p.drawRoundedRect(int(cx + math.cos(a) * rx * 1.04 - self.s * 0.6),
                                  int(cy + math.sin(a) * ry * 1.04 - self.s * 0.6), int(self.s * 1.2), int(self.s * 1.2), 1, 1)
            for a, r, life, k in self.sparks:
                x = cx + math.cos(a) * rx * r
                y = cy + math.sin(a) * ry * r
                p.fillRect(int(x), int(y), self.s, self.s, QColor(255, 255, 255, min(255, life * 18)))


# --------------------------------------------------------------------------- chat window
MIC = "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3"


def line_icon(path, color, size=20):
    """A stroke icon (24x24 path) as a QIcon."""
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QPixmap
    from PySide6.QtSvg import QSvgRenderer
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
           f'stroke-linecap="round" stroke-linejoin="round"><path d="{path}"/></svg>')
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p)
    p.end()
    return QIcon(pm)


class ChatBox(QWidget):
    """The pop-up chat, with tabs: each tab is its own conversation (kept in sync_core's "chat", shared with your devices).
    What you and he say is saved (said); other lines (notes, a friend's message) stay in the tab until Bolt closes."""
    send = Signal(str)
    closed = Signal()
    talk = Signal()            # the mic button
    said = Signal(str, str)    # (who, text): a finished line from you or him, to keep in the tab
    tab_picked = Signal(str)
    tab_new = Signal()
    tab_menu = Signal(str, str)   # (tab, "rename" | "clear" | "close")

    def __init__(self, title):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(380, 380)
        self.me = "Bolt"           # his name: lines from him or "You" are saved, the rest are extra
        self.tab = "main"
        self.extra = {}            # tab -> [(ms, html)]: lines that aren't saved
        self._stream = None        # [who, text so far] while his answer is coming in
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 16, 14, 14)
        top = QHBoxLayout()
        self.title = QLabel(title)
        self.title.setStyleSheet("color:#cfe9ff;font-weight:600;")
        close = QPushButton("×")
        close.setFixedSize(24, 24)
        close.setCursor(Qt.PointingHandCursor)
        close.setStyleSheet("QPushButton{color:#cfe9ff;background:transparent;border:none;font-size:18px;}"
                            "QPushButton:hover{color:#ff6b6b;}")
        close.clicked.connect(self.close_box)
        top.addWidget(self.title)
        top.addStretch()
        top.addWidget(close)
        lay.addLayout(top)
        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.ElideRight)
        self.tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self._tab_menu)
        self.tabs.tabBarDoubleClicked.connect(lambda i: i >= 0 and self.tab_menu.emit(self.tabs.tabData(i), "rename"))
        self.tabs.currentChanged.connect(self._picked)
        self.tabs.setToolTip("Each tab is its own chat. Double-click to rename, right-click to clear or close.")
        self.tabs.setStyleSheet(
            "QTabBar::tab{color:#9fb3c8;background:#0f1720;border:1px solid #2b3a4a;border-radius:7px;"
            "padding:3px 9px;margin-right:3px;font:9pt 'Segoe UI';max-width:110px;}"
            "QTabBar::tab:selected{color:#e6edf3;border-color:#3a8fd1;background:#16273a;}"
            "QTabBar::tab:hover{color:#e6edf3;}")
        plus = QPushButton("+")
        plus.setFixedSize(26, 24)
        plus.setCursor(Qt.PointingHandCursor)
        plus.setToolTip("New chat")
        plus.setAccessibleName("New chat")
        plus.setStyleSheet("QPushButton{color:#cfe9ff;background:#0f1720;border:1px solid #2b3a4a;border-radius:7px;"
                           "font:bold 12pt 'Segoe UI';}QPushButton:hover{border-color:#6ec6ff;}")
        plus.clicked.connect(self.tab_new.emit)
        tabs.addWidget(self.tabs, 1)
        tabs.addWidget(plus)
        lay.addLayout(tabs)
        self._filling = False
        self.log = QTextBrowser()
        self.log.setOpenExternalLinks(True)
        self.log.setStyleSheet("QTextBrowser{background:#0f1720;color:#e6edf3;border:1px solid #2b3a4a;"
                               "border-radius:8px;padding:6px;font:10pt 'Segoe UI';}")
        lay.addWidget(self.log)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Say something…  (/help for commands)")
        self.input.setStyleSheet("QLineEdit{background:#0f1720;color:#e6edf3;border:1px solid #3a8fd1;"
                                 "border-radius:8px;padding:6px;font:10pt 'Segoe UI';}")
        self.input.returnPressed.connect(self._send)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(self.input, 1)
        self.mic = QPushButton()
        self.mic.setFixedSize(36, 32)
        self.mic.setCursor(Qt.PointingHandCursor)
        self.mic.setToolTip("Talk instead of typing")
        self.mic.setAccessibleName("Talk")
        self.mic.clicked.connect(lambda: (self.set_mic("on"), self.talk.emit()))
        row.addWidget(self.mic)
        lay.addLayout(row)
        self.set_mic("")
        self.ambient = themes.Ambient(self, 10)
        themes.track(self, decor=False)

    def set_mic(self, state):
        """"" waiting, "on" listening, "think" working out what you said."""
        self.mic_state = state
        colors = {"on": ("#ff6b6b", "#3a1f24", "#ff6b6b"), "think": ("#ffd34d", "#2f2a18", "#ffd34d")}
        ink, bg, edge = colors.get(state, ("#e6edf3", "#0f1720", "#3a8fd1"))
        self.mic.setIcon(line_icon(MIC, ink))
        self.mic.setToolTip({"on": "Listening… (click to start again)", "think": "Working out what you said…"}.get(state, "Talk instead of typing"))
        self.mic.setStyleSheet(f"QPushButton{{background:{bg};border:1px solid {edge};border-radius:8px;}}"
                               f"QPushButton:hover{{border-color:#6ec6ff;}}")
        themes.skin(self.mic)

    def _send(self):
        t = self.input.text().strip()
        if t:
            self.input.clear()
            self.send.emit(t)

    @staticmethod
    def _line(who, text, color):
        color = themes.recolor(color, themes.name())
        return f'<b style="color:{color}">{html.escape(who)}:</b> ' + html.escape(text).replace("\n", "<br>")

    def _bottom(self):
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def add(self, who, text, color="#7dffb0"):
        """A line in the open tab. Empty text from him starts an answer that add_stream fills in (end_stream ends it)."""
        self.end_stream()
        line = self._line(who, text, color)
        self.log.append(line)
        self._bottom()
        if who in ("You", self.me):
            if text:
                self.said.emit(who, text)
            else:
                self._stream = [who, ""]
        else:
            self.extra.setdefault(self.tab, []).append((int(time.time() * 1000), line))

    def add_stream(self, text):
        c = self.log.textCursor()
        c.movePosition(c.MoveOperation.End)
        c.insertText(text)
        if self._stream:
            self._stream[1] += text
        self._bottom()

    def end_stream(self):
        """His answer is all here: keep it."""
        s, self._stream = self._stream, None
        if s and s[1].strip():
            self.said.emit(s[0], s[1].strip())

    def note(self, text):
        self.end_stream()
        line = f'<i style="color:{themes.panel()["muted"]}">{html.escape(text)}</i>'
        self.log.append(line)
        self.extra.setdefault(self.tab, []).append((int(time.time() * 1000), line))

    def streaming(self):
        return self._stream is not None

    def set_tabs(self, tabs, current):
        """tabs: [(id, name)]. Shows them, with `current` picked (without telling anyone)."""
        self._filling = True
        try:
            while self.tabs.count() > len(tabs):
                self.tabs.removeTab(self.tabs.count() - 1)
            for i, (k, name) in enumerate(tabs):
                if i >= self.tabs.count():
                    self.tabs.addTab(name)
                self.tabs.setTabText(i, name)
                self.tabs.setTabData(i, k)
                self.tabs.setTabToolTip(i, name)
            ids = [k for k, _ in tabs]
            self.tab = current if current in ids else ids[0]
            self.tabs.setCurrentIndex(ids.index(self.tab))
        finally:
            self._filling = False

    def show_messages(self, msgs, name):
        """The open tab's saved messages ([{"r", "t", "at"}]) and its extra lines, in order."""
        if self._stream:
            return                 # not while he's answering; it's shown again once he's done
        lines = [(m["at"], self._line("You", m["t"], "#6ec6ff") if m["r"] == "u" else self._line(name, m["t"], "#7dffb0"))
                 for m in msgs] + self.extra.get(self.tab, [])
        self.log.setHtml("<br>".join(h for _, h in sorted(lines, key=lambda x: x[0])))
        self._bottom()

    def _picked(self, i):
        if self._filling or i < 0:
            return
        self.end_stream()
        self.tab = self.tabs.tabData(i)
        self.tab_picked.emit(self.tab)

    def _tab_menu(self, pos):
        i = self.tabs.tabAt(pos)
        if i < 0:
            return
        k = self.tabs.tabData(i)
        m = QMenu(self)
        m.setStyleSheet(themes.menu_qss(themes.name()))
        for label, what in (("Rename…", "rename"), ("Clear this chat", "clear"),
                            ("Close tab" if k not in sync_core.FIXED_TABS else None, "close")):
            if label:
                m.addAction(label).triggered.connect(lambda _=False, w=what: self.tab_menu.emit(k, w))
        m.exec(self.tabs.mapToGlobal(pos))

    def open_box(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()

    def close_box(self):
        self.hide()
        self.closed.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close_box()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        themes.paint_panel(p, self.rect(), t=self.ambient.t, flies=self.ambient.flies, radius=12,
                           floor=False, fill_alpha=245)


# --------------------------------------------------------------------------- the bot
def idle_seconds():
    """Seconds since the last keyboard/mouse input anywhere on Windows."""
    try:
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return 0.0


class Bot(BuddyDayMixin, DeliveryMixin, SharingMixin, ChatsMixin, TodosMixin, VoiceIDMixin, TelegramMixin, DiscordMixin, AskingMixin, CalendarMixin, PetMixin, StepMixin, FocusMixin, RoutineTriggersMixin, TrickMixin, ScareMixin, QWidget):
    def __init__(self, entrance=False, updated=False):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.cfg = load_config()
        self.scale = int(self.cfg["scale"])
        self.setFixedSize((GRID_W + 2 * PAD_X) * self.scale, (GRID_H + PAD_TOP + PAD_BOT) * self.scale)
        self.talk_until = 0.0
        self.look = full_look(self.cfg.get("look"))
        self.effects = fxlib.Effects({"head": lambda: self.spot(PAD_TOP), "middle": lambda: self.spot(PAD_TOP + GRID_H / 2),
                                      "feet": lambda: self.spot(PAD_TOP + GRID_H), "cell": self.spot_cell},
                                     lambda: fxlib.pixel(self.scale, GRID_H), lambda: bool(self.cfg.get("effects", True)),
                                     facing=lambda: self.facing)
        self.customizer = None
        self.wheel = None
        self.notepad = None
        self.voice = voicelib.Voice(self.cfg, on_start=lambda d: setattr(self, "talk_until", time.time() + d))
        self.setCursor(Qt.PointingHandCursor)

        area = self.area()
        self.fx = float(area.left() + random.randint(50, max(60, area.width() // 2)))
        self.fy = float(self.ground_y(area))
        self.vy = 0.0
        self.facing = 1
        self.state, self.state_ticks = "idle", 60
        self.t = 0
        self.frame = 1
        self.blink_ticks = 0
        self.feelings = feelings.Feelings(time.time())
        self.feel, self.feel_at = "content", 0
        self.speaking = False
        self.alert_ticks = 0
        self.press_global = None
        self.dragging = False

        # drop / crash physics
        self.vx = 0.0
        self.drag_trail = []          # recent (time, pos) while dragging, for throws
        self.fall_start_y = self.fy
        self.impact_sev = None
        self.bounced = False
        self.crash = None             # dict describing the current crash, or None
        self.damage_until = 0.0       # cracked screen / bent antenna / limp until this time
        self.particles = []
        self.recent_drops = []
        self.last_line = ""
        self.squash = (1.0, 1.0, 0.0)  # sx, sy, rotation degrees
        self.jitter = 0

        # rocket boots / app launching
        self.fly_target = None
        self.fly_cb = None
        self.hover_y = 0.0
        self.task_active = False
        self.task_id = 0
        self.searching = False        # holding the magnifying glass
        self.apps = []
        self.start_rect = None
        self.app_menu = applib.AppMenu(self.cfg["name"], self.theme_name())

        # screen hopping
        self.hop = None               # dict describing the current jump / portal trip
        self.cursor_near = False
        self.wave_cooldown = 0.0
        self.reminder_box = ReminderBox(int(self.cfg.get("snooze_minutes", 10)))
        self.reminder_box.done.connect(self.on_reminder_done)
        self.reminder_box.snooze.connect(self.on_reminder_snooze)
        self.reminder_box.moved.connect(lambda: self.perch_tick() if self.state == "perch" else None)
        self.perch_dx = 0.6        # where on the box he stands (fraction of its width)
        self._last_box_items = []
        self.box_shown_at = 0.0
        self.idle_dismissed = []   # reminders put away while you were away, told to you when you're back
        self.media = None
        self.init_tricks()
        self.init_scare()
        self.pending_reminder = None      # (what, asked at): waiting for you to say when
        self.talk_turn = None      # you spoke to him: {"t": when, "text": what he's said back, "n": how many in a row}
        self.following = False     # listening for a reply, without the wake word
        self.listen_phase = None   # "listen" while recording, "think" while transcribing
        self.mic_level = 0.0
        self.listener = listenlib.Listener(self.cfg.get("name", "Bolt"), self.cfg.get("mic_device", ""),
                                           float(self.cfg.get("wake_sensitivity", 0.6)),
                                           is_busy=lambda: time.time() < self.talk_until + 0.4)
        self.listener.ready.connect(self.on_listen_ready)
        self.listener.ready.connect(lambda err: self._mic("") if err else None)
        self.listener.woke.connect(lambda _: self._mic("on"))
        self.listener.thinking.connect(lambda: self._mic("think"))
        self.listener.heard.connect(lambda _: self._mic(""))
        self.listener.woke.connect(self.on_wake)
        self.listener.level.connect(lambda v: setattr(self, "mic_level", v))
        self.listener.using.connect(lambda name: self.say(f"🎙️ Listening on {name} now.", 4, voice=False))
        self.listener.trouble.connect(self.on_mic_trouble)
        self.listener.thinking.connect(self.on_listen_thinking)
        self.listener.heard.connect(self._heard)
        self.init_voice_id(REMINDERS_PATH.with_name("voiceprint.json"))
        self.follow_n, self.last_spoken = 0, ""
        self.follow_timer = QTimer(self)
        self.follow_timer.timeout.connect(self.keep_listening)
        self.chimes = {}
        try:
            cdir = Path(os.environ.get("TEMP", ".")) / "taskbar_bot"
            cdir.mkdir(exist_ok=True)
            for key, notes in (("up", (660, 990)), ("down", (880, 587))):
                self.chimes[key] = cdir / f"chime_{key}.wav"
                listenlib.make_chime(self.chimes[key], notes)
        except Exception as e:
            print("chime:", e)
        if self.cfg.get("listen", True):
            self.listener.start()
        self.ha = HomeAssistant()
        self.ha.event.connect(self.on_external_alert)
        self.ha.status.connect(self.on_ha_status)
        self.mail = MailChecker()
        self.mail.new_mail.connect(self.on_new_mail)
        self.mail.summary.connect(self.on_mail_summary)
        self.mail.failed.connect(lambda msg: self.say(msg, 7))
        self.connections_win = None
        self.apply_connections()
        self._stream_chat = stream_chat
        self.own_settings = set(DEFAULT_CONFIG)
        import skills as skillslib
        notelib.setup(REMINDERS_PATH.with_name("notes.json"), skillslib.DATA_DIR / "lists.json")    # before the Lists skill loads
        self.skill_mgr = SkillManager(self, save_config)
        notelib.on_change = lambda: self.skill_mgr.ui.emit(self.stamp_shared)     # a note changed (any thread): tell the phone
        self.skill_mgr.reply.connect(self.on_skill_reply)
        self.menu_win = None
        self.notes = []            # recent Windows notifications: (time, app, title, body)
        self.note_watcher = NotificationWatcher()
        self.note_watcher.notified.connect(self.on_notification)
        self.media_watcher = MediaWatcher()
        self.media_watcher.changed.connect(self.on_media)
        self.media_watcher.start()
        self.portals = (Portal(self.scale), Portal(self.scale))

        self.workers = set()
        self.busy = False
        self.server_ok = None

        self.bubble = Bubble()
        self.bubble.clicked.connect(self.on_bubble_click)
        self.pending_convo = False
        self.chat = ChatBox(self.chat_title())
        self.chat.send.connect(self._typed)       # looks the real one up each time, so a plugin can wrap it
        self.chat.talk.connect(self.listen_now)
        self.chat.closed.connect(lambda: None if self.task_active else self.set_state("idle", 40))

        self.reminders = self.load_reminders()
        themes.install()
        self.apply_theme()

        self.bridge = Bridge()
        self.bridge.alert.connect(self.on_external_alert)
        self.bridge.health.connect(self.on_health)
        self.bridge.apps_ready.connect(self.on_apps_ready)
        self.bridge.start_ready.connect(self.on_start_ready)
        self.bridge.ha_reply.connect(self.on_ha_reply)
        self.refresh_apps()
        self.server = start_alert_server(int(self.cfg["alert_port"]), self.bridge)
        self.link = botlink.BotLink(self.cfg, save_config, read_secret, set_secret)
        self.init_delivery(self.link, draw_robot, full_look, PAD_BOT)
        # looked up each time (not passed as they are now), so a plugin that adds a buddy or wraps the drawing counts too
        self.init_sharing(self.link, REMINDERS_PATH.with_name(SYNC_NAME), lambda look: full_look(look),
                          draw=lambda p, s, pose, look: draw_robot(p, s, pose, look),
                          art_info=lambda look: (ANIMAL_NAMES.get(look.get("animal"), ""), is_robot(look)))
        self.init_chats()
        self.init_todos(skillslib.DATA_DIR)
        self.init_pet()
        self.init_focus(REMINDERS_PATH.with_name("focus.json"))
        self.init_asking(self.link, REMINDERS_PATH.with_name("file_requests.json"))
        self.init_telegram()
        self.init_discord()
        self.init_calendar(get_secret, set_secret, save_config)
        self.init_routine_triggers(SKILL_DATA_DIR, idle_seconds)
        self.init_buddy_day(REMINDERS_PATH.parent, SKILL_DATA_DIR, idle_seconds, save_config)
        self.bridge.send_files.connect(self.on_explorer_files)
        QTimer.singleShot(2000, self.apply_explorer_menu)
        if self.cfg.get("link_enabled", True):
            try:
                self.link.start()
            except Exception as e:
                print("bot link off:", e)
                QTimer.singleShot(15_000, lambda e=e: self.say(f"My bot friends link isn't working: {e}", 12))

        self.menu = self.build_menu()
        self.tray = QSystemTrayIcon(robot_icon(self.look))
        self.tray.setToolTip(self.cfg["name"])
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(
            lambda r: self.toggle_chat() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()

        self.init_updates()
        if updated:
            self.entrance_msg = f"Ta-da! I'm now version {VERSION}. Same me, just shinier."
        QTimer(self, interval=33, timeout=self.tick).start()
        QTimer(self, interval=1000, timeout=self.check_reminders).start()
        QTimer(self, interval=120_000, timeout=self.check_health).start()
        self.chatter_timer = QTimer(self, singleShot=True, timeout=self.chatter)
        self.convo_timer = QTimer(self, singleShot=True, timeout=self.auto_conversation)
        self.hop_timer = QTimer(self, singleShot=True, timeout=self.auto_hop)
        self.trick_timer = QTimer(self, singleShot=True, timeout=self.auto_trick)
        self.schedule_chatter()

        self.move(int(self.fx), int(self.fy))
        if entrance:                                   # first run: drop in through a portal over the network icon
            QTimer.singleShot(600, self.portal_entrance)
        else:
            self.show()
            QTimer.singleShot(800, self.greet)
        QTimer.singleShot(3000, self.check_health)
        QTimer.singleShot(1500, self.skill_mgr.plugins.start_all)

    # ---------------------------------------------------------------- helpers
    def area(self):
        scr = self.screen() if self.isVisible() else QApplication.primaryScreen()
        return scr.availableGeometry()

    def ground_y(self, area):
        return area.bottom() - self.height() + 1 + PAD_BOT * self.scale

    def chat_title(self):
        if getattr(self, "chat", None) is not None:
            self.chat.me = self.cfg["name"]          # his lines are the ones kept in the tab
        return f"{self.cfg['name']}  ·  {model_name(self.cfg)}"

    def theme_name(self):
        return themes.resolve(self.cfg.get("theme", "auto"), self.is_pet(), (getattr(self, "look", None) or {}).get("animal"))

    def apply_theme(self):
        """Panels, menus, cards and portals follow the chosen theme (robot -> tech, animals -> forest by default)."""
        name = self.theme_name()
        themes.set_theme(name)
        self.app_menu.set_owner(self.cfg["name"], name)
        self.bubble.update()
        self.chat.update()

    def is_pet(self):
        return is_pet(self.look)

    def flavor(self, name):
        """A canned-line list: the animal version for animals, the robot one for the robot."""
        kind = full_look(self.look)["animal"]
        if name == "WAVE_LINES" and kind == "scout":
            return scoutlib.WAVE_LINES
        if name == "WAVE_LINES" and kind in robotlib.TYPES:
            return robotlib.TYPES[kind]["wave"]
        return PET_FLAVOR[name] if self.is_pet() and name in PET_FLAVOR else globals()[name]

    def system_prompt(self):
        animal = full_look(self.look)["animal"]
        what = {"robot": "robot with rocket boots", "scout": "scout robot"}.get(animal, ANIMAL_NAMES[animal].lower())
        extra = {"robot": "", "scout": scoutlib.BLURB}.get(animal)
        if animal in robotlib.TYPES:
            what, extra = f"{what} robot", robotlib.TYPES[animal]["blurb"]
        if extra is None:
            extra = (animallib.blurb(animal) + " You do everything with cute magic "
                     "(sparkles, little spells, magic portals), never gadgets, lasers or robot parts. ")
        return (f"You are {self.cfg['name']}, a tiny pixel-art {what} who lives on the user's "
                f"Windows taskbar and walks back and forth on it. {extra}{self.cfg['personality']} "
                "Keep replies short (1-3 sentences) unless the user asks for detail. "
                "Reminders are handled by your app, not by you: never claim you set one, and never say "
                "you can't do reminders. If the user seems to want a reminder, cheerfully tell them to "
                "phrase it like 'remind me in 10 minutes to stretch' or use '/remind 10m stretch'. "
                "Smart-home control and email are also handled by your app: if asked, suggest phrasing like "
                "'turn off the kitchen light', 'what's the temperature outside' or 'check my email'. "
                "You can't do things on the PC from this chat yourself: opening, closing or switching apps, windows or "
                "browser tabs, sending messages and changing settings are done by your app's commands before you're asked. "
                "So if the user asks for one of those and you're answering, it did NOT happen: never say you did it, are "
                "doing it or will do it. Say plainly you couldn't, and suggest a phrasing your app understands, like "
                "'close Jellyfin', 'open Jellyfin in Chrome', or 'pilot: …' for anything else on the PC. "
                f"Your app also has these skills (they answer on their own when the user asks): "
                f"{self.skill_mgr.summary() if hasattr(self, 'skill_mgr') else ''}. "
                f"Current date and time: {datetime.now():%A, %B %d %Y, %I:%M %p}."
                + (self.memory_prompt() if hasattr(self, "sync_state") else ""))

    def speak(self, text):
        self.voice.say(text)
        self.last_spoken = text
        if self.talk_turn:
            self.talk_turn.update(text=text, at=time.time())

    def _typed(self, text):
        self.on_user_message(text)

    def _heard(self, text):
        self.on_heard(text)

    def say(self, text, secs=8, voice=True):
        mgr = getattr(self, "skill_mgr", None)             # (he can speak before his skills are loaded)
        if mgr and not mgr.plugins.saying:
            mgr.plugins.tell("on_say", text)
        if getattr(self, "_tg", None) is not None and self.tg_capturing():
            self.tg_capture(text)                          # answering a Telegram message: it goes there, not out loud
            voice = False
        if voice:
            self.speak(text)
        if self.chat.isVisible():
            self.chat.add(self.cfg["name"], text)
        else:
            self.bubble.show_text(text, secs)
            self.bubble.place_over(self, self.area())

    def say_logged(self, text, secs=8):
        """Say it, and keep it in the chat history too (even when the chat is closed)."""
        if not self.chat.isVisible():
            self.chat.add(self.cfg["name"], text)
        self.say(text, secs)

    def spot(self, row):
        """Where on the screen the middle of this row of his grid is (None while he's hidden): for effects."""
        if not self.isVisible():
            return None
        return self.mapToGlobal(QPoint(self.width() // 2, int(row * self.scale)))

    def spot_cell(self, x, y):
        """Where a cell of his grid is on the screen, as he faces now (he's drawn facing right, mirrored when he faces left)."""
        if not self.isVisible():
            return None
        s = self.scale
        cx = (PAD_X + x) * s if self.facing > 0 else self.width() - (PAD_X + x) * s
        return self.mapToGlobal(QPoint(int(cx), int((PAD_TOP + y) * s)))

    def effect(self, name, secs=None):
        """Play a pixel effect over him (fx.py): confetti, poof, zap, hearts, sleep, alert, sparkle, dizzy, halo."""
        try:
            return self.effects.play(name, secs)
        except Exception as e:
            print("effect:", name, e)
            return False

    def ding(self):
        if self.cfg.get("muted") or not winsound:
            return
        try:
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass

    def set_state(self, state, ticks=60):
        self.state, self.state_ticks = state, ticks
        fl = getattr(self, "feelings", None)
        if fl:
            fl.happened(state, time.time())

    def feel_now(self, dozing=False):
        """His mood for his face (feelings.py), worked out about once a second."""
        if dozing:
            return "sleepy"
        if self.t - self.feel_at >= 30 or self.t < self.feel_at:
            self.feel_at = self.t
            try:
                idle = idle_seconds()
            except Exception:
                idle = 0
            self.feel = self.feelings.now(time.time(), datetime.now().hour, idle,
                                          moods=self.cfg.get("buddy_moods", True))
        return self.feel

    def pick_next(self):
        if self.quiet:
            return self.set_state("sit", 400)
        r = random.random()
        h = datetime.now().hour
        if self.cfg.get("buddy_moods", True) and (h >= 23 or h < 5) and r < 0.55 and not self.task_active:   # sleepy late at night
            if r < 0.2:
                self.effect("sleep", 13)
            return self.set_state("sit", random.randint(250, 500))
        if r < 0.3 and idle_seconds() > 600 and not self.task_active:     # nobody's been here for a while: a nap
            self.effect("sleep", 13)
            return self.set_state("sit", 400)
        if r < 0.5:
            self.facing = random.choice((-1, 1))
            self.set_state("walk", random.randint(60, 260))
        elif r < 0.85:
            self.set_state("idle", random.randint(40, 160))
        else:
            self.set_state("sit", random.randint(150, 450))

    # ---------------------------------------------------------------- animation loop
    def tick(self):
        self.t += 1
        area = self.area()
        ground = self.ground_y(area)
        self.squash, self.jitter = (1.0, 1.0, 0.0), 0
        self.spin_mid = False
        self.check_cursor()
        if self.t % 30 == 0:
            self.apply_media()
        if self.state != "drag":
            if self.state == "fall":
                self.vy += 1.4
                self.fy += self.vy
                self.fx += self.vx
                self.vx *= 0.99
                if self.fx <= area.left() or self.fx >= area.right() - self.width():
                    self.vx = -self.vx * 0.5   # bonk off the screen edge
                if (self.will_catch and not self.bounced and self.vy > 6
                        and ground - self.fy <= self.vy * self.vy / (2 * CATCH_DECEL) + 25 * self.scale):
                    self.begin_catch()
                elif self.fy >= ground:
                    self.fy = ground
                    self.land(area)
            elif self.state == "catch":
                self.catch_tick(ground)
            elif self.state == "crash":
                self.fy = ground
                self.crash_tick()
            elif self.state == "fly":
                self.fly_tick()
            elif self.state == "hover":
                self.fy = self.hover_y + math.sin(self.t * 0.15) * 1.5 * self.scale
                if self.t % 3 == 0:
                    self.spawn("exhaust", 1)
            elif self.state in ("jump", "portal_walk", "portal_in", "portal_out"):
                self.hop_tick()
            elif self.state == "perch":
                self.perch_tick()
            elif self.state == "dance":
                self.dance_tick(ground)
            elif self.state == "popcorn":
                self.fy = ground
                self.popcorn_tick()
            elif self.state == "trick":
                self.trick_tick(ground)
            elif self.state in ("meet", "dive", "scan"):
                self.delivery_tick(ground)
            elif self.state == "scare":
                self.scare_tick(ground)
            elif self.state == "alert":
                self.fy = ground - abs(math.sin(self.t * 0.25)) * 4 * self.scale
                self.alert_ticks -= 1
                if self.alert_ticks <= 0:
                    self.set_state("idle", 60)
            else:
                self.fy = ground
                if self.state == "walk":
                    speed = float(self.cfg["walk_speed"])
                    if self.damaged():  # limping: slow, with a hitch every other step
                        speed *= 0.4 if self.frame in (0, 1) else 0.8
                    self.fx += speed * self.facing
                    if self.fx <= area.left():
                        self.facing = 1
                    elif self.fx >= area.right() - self.width():
                        self.facing = -1
                if self.state != "talk":
                    self.state_ticks -= 1
                    if self.state_ticks <= 0:
                        self.pick_next()
            if self.state not in TRAVEL_STATES:
                self.fx = max(area.left(), min(self.fx, area.right() - self.width() + 1))

        if self.blink_ticks > 0:
            self.blink_ticks -= 1
        elif random.random() < 0.012:
            self.blink_ticks = 5
        if self.t % 6 == 0:
            self.frame = (self.frame + 1) % 4
        if self.damaged() and self.t % 25 == 0:
            self.spawn("smoke", 1)
        self.update_particles()

        self.move(int(self.fx) + self.jitter, int(self.fy))
        if self.bubble.isVisible():
            self.bubble.place_over(self, area)
        self.update()

    # ---------------------------------------------------------------- rocket boots
    def fly_to(self, x, y, cb=None, speed=16.0):
        """Fly so the window's top-left ends at (x, y), then call cb."""
        self.fly_target = (float(x), float(y), speed)
        self.fly_cb = cb
        self.crash = None
        self.set_state("fly")

    def fly_to_point(self, gx, gy, cb=None, speed=16.0):
        """Fly so the robot's body centre ends at global point (gx, gy)."""
        s = self.scale
        self.fly_to(gx - self.width() / 2, gy - (PAD_TOP + 13) * s, cb, speed)

    def fly_tick(self):
        tx, ty, top = self.fly_target
        dx, dy = tx - self.fx, ty - self.fy
        dist = math.hypot(dx, dy)
        speed = min(top, max(2.5, dist * 0.18))
        if abs(dx) > 3:
            self.facing = 1 if dx > 0 else -1
        self.spawn("exhaust", 2)
        if dist <= speed:
            self.fx, self.fy = tx, ty
            self.hover_y = ty
            self.set_state("hover")
            cb, self.fly_cb = self.fly_cb, None
            if cb:
                cb()
        else:
            self.fx += dx / dist * speed
            self.fy += dy / dist * speed

    def land_softly(self, cb=None):
        def touchdown():
            self.spawn("dust", 6)
            self.set_state("idle", 40)
            if cb:
                cb()
        self.fly_to(self.fx, self.ground_y(self.area()), touchdown, speed=10)

    # ---------------------------------------------------------------- opening apps
    def refresh_apps(self):
        def work():
            try:
                self.bridge.apps_ready.emit(applib.load_apps())
            except Exception as e:
                print("could not load apps:", e)
            self.bridge.start_ready.emit(applib.start_button_rect())
        threading.Thread(target=work, daemon=True).start()

    def on_apps_ready(self, apps):
        self.apps = apps
        self.note_watcher.apps = apps   # real app names for notifications
        if self.cfg.get("stt_hotwords", True):
            def work():                 # tell Whisper the names of your apps and sites (hotwords.py)
                try:
                    import hotwords
                    import websites
                    extra = [str(w) for w in (self.cfg.get("stt_words") or [])][:30]
                    self.listener.hotwords = hotwords.build(self.cfg.get("name", "Bolt"), apps, websites.known_sites(), extra)
                except Exception as e:
                    print("hotwords:", e)
            threading.Thread(target=work, daemon=True).start()

    def on_start_ready(self, rect):
        if rect:
            dpr = self.screen().devicePixelRatio() if self.isVisible() else 1.0
            self.start_rect = QRect(int(rect.x() / dpr), int(rect.y() / dpr),
                                    int(rect.width() / dpr), int(rect.height() / dpr))

    def start_button_x(self):
        if self.start_rect:
            return self.start_rect.center().x()
        return self.area().center().x() - 180  # guess for a centred Windows 11 taskbar

    def later(self, ms, fn):
        tid = self.task_id
        QTimer.singleShot(int(ms), lambda: fn() if self.task_id == tid and self.task_active else None)

    def abort_task(self):
        if self.task_active:
            self.task_active = False
            self.task_id += 1
            self.searching = False
            self.app_menu.fade_close()
        self.hop = None
        self.setWindowOpacity(1.0)
        for portal in self.portals:
            portal.close_portal()

    def finish_task(self):
        self.searching = False
        self.app_menu.highlight(-1)
        self.app_menu.fade_close()

        def done():
            self.task_active = False
        self.land_softly(done)

    def open_app(self, query):
        query = query.strip().strip(".!?\"'")
        if not query:
            return self.say("Open what? Give me a name!", 4)
        if self.task_active:
            return self.say("One thing at a time! I'm already on a mission.", 4)
        if not self.apps:
            self.refresh_apps()
            return self.say("Still memorizing your apps... try again in a second.", 4)
        if self.state == "crash" or self.dragging:
            return self.say("Give me a moment, I'm still seeing stars.", 4)

        match = applib.find_app(query, self.apps)
        self.task_active = True
        self.task_id += 1
        if self.chat.isVisible():
            self.chat.close_box()
        self.bubble.hide()
        self.say(random.choice(["Into the forest! 🍃", "A little magic... ✨", "Hold on to your leaves!",
                                "One app, coming right up!", "To the enchanted grove!"] if self.is_pet() else
                               ["On it! \U0001F680", "Rocket boots: ENGAGED.", "Hold on to something!",
                                "One app, coming right up!", "To the Start button!"]), 2.5)

        sx = self.start_button_x() - self.width() / 2
        ground = self.ground_y(self.area())
        up = ground - 25 * self.scale
        # take off, swoop over to the Start button and stomp on it
        self.fly_to(self.fx, up, lambda: self.fly_to(
            sx, up, lambda: self.fly_to(sx, ground, lambda: self.press_start(query, match), 12)))

    def press_start(self, query, match):
        self.spawn("dust", 5)
        area = self.area()
        menu = self.app_menu
        menu.set_query("")
        menu.highlight(-1)
        shown = random.sample(self.apps, min(len(self.apps), len(menu.tiles)))
        shown.sort(key=lambda a: a["name"].lower())
        menu.set_apps(shown, total=len(self.apps))
        menu.adjustSize()
        mx = max(area.left() + 8, min(self.start_button_x() - menu.width() // 2,
                                      area.right() - menu.width() - 8))
        menu.pop_open(mx, area.bottom() - 10)
        self.later(250, self.raise_)
        self.later(450, lambda: self.go_beside_menu(lambda: self.scan_menu(query, match)))

    def go_beside_menu(self, cb):
        menu, area = self.app_menu, self.area()
        y = menu.y() + 30
        if area.right() - menu.geometry().right() > self.width():
            x = menu.geometry().right() - PAD_X * self.scale + 4
        else:
            x = menu.x() - self.width() + PAD_X * self.scale - 4
        self.fly_to(x, y, cb)

    def scan_menu(self, query, match):
        """Look around the menu with the magnifying glass, as if searching."""
        self.searching = True
        menu = self.app_menu
        n = len(menu.apps)
        picks = random.sample(range(n), min(3, n)) if n else []
        if random.random() < 0.6:
            self.say(random.choice(["Wand, show me the way...", "Hmm, behind this mushroom?", "Not this one...",
                                    "So many leaves!", "Sparkle, sparkle, find it..."] if self.is_pet() else
                                   ["Hmm... where did you put it...", "Let me see...",
                                    "Not this one...", "So many apps!", "Searching... searching..."]), 2.5)
        step = 0
        for i in picks:
            def look(i=i):
                menu.highlight(i)
                c = menu.tile_center(i)
                side = 1 if self.fx + self.width() / 2 > c.x() else -1
                self.fly_to_point(c.x() + side * 55, c.y(), speed=12)
            self.later(step, look)
            step += 560
        self.later(step + 100, lambda: self.type_query(query, match))

    def type_query(self, query, match):
        menu = self.app_menu
        menu.highlight(-1)
        sr = menu.search.geometry()
        self.fly_to_point(menu.x() + sr.right() + 20, menu.y() + sr.center().y() + 6, speed=12)
        for k in range(1, len(query) + 1):
            def typed(k=k):
                partial = query[:k]
                menu.set_query(partial)
                found, _ = applib.rank(partial, self.apps, len(menu.tiles))
                menu.set_apps(found)
            self.later(350 + k * 110, typed)
        self.later(350 + len(query) * 110 + 450, lambda: self.pick_result(query, match))

    def pick_result(self, query, match):
        menu = self.app_menu
        menu.set_query(query, caret=False)
        if not match:
            menu.set_apps([])
            menu.shake()
            self.searching = False
            self.say(random.choice([
                f"I searched the whole forest. No '{query}' growing here.",
                f"Even my wand can't find '{query}'. Are you sure it's installed?",
            ] if self.is_pet() else [
                f"I looked EVERYWHERE. No '{query}' in here.",
                f"'{query}'? Never heard of it. Are you sure that's installed?",
                f"I searched high and low for '{query}'. Nothing. Zip.",
            ]), 6)
            return self.later(1600, self.finish_task)
        found, _ = applib.rank(query, self.apps, len(menu.tiles))
        if match in found:
            found.remove(match)
        menu.set_apps([match] + found)
        menu.highlight(0)
        c = menu.tile_center(0)
        self.say(random.choice([f"Found it! {match['name']}!", "AHA!", "There you are!",
                                f"{match['name']}, gotcha."]), 3)

        def press():
            self.searching = False
            menu.highlight(0, "press")
            self.spawn("sparks", 6)
            pet = self.is_pet()
            try:
                applib.launch(match)
                self.skill_mgr.plugins.action(kind="app", name=match["name"], source=getattr(self, "asked_by", "chat"))
                self.later(500, lambda: self.say(random.choice([
                    f"Bibbidi-bobbidi... {match['name']}! ✨", "Poof! It's open.",
                    "Ta-da! ✨", f"Here's {match['name']}, fresh from the forest."] if pet else [
                    f"{match['name']} is launching! \U0001F680", "Opened! You're welcome.",
                    "Mission complete.", f"Here's {match['name']}. Anything else?"]), 4))
            except Exception as e:
                err = str(e)
                self.later(500, lambda: self.say(f"I pressed it, but it didn't open: {err}", 6))
            self.later(900, self.finish_task)
        self.fly_to_point(c.x(), c.y(), lambda: self.later(250, press), speed=12)

    def pilot_open_app(self, name):
        """Pilot (pilot.py) starting an app by name, quietly. True if there's one called that."""
        app = applib.find_app(name, self.apps)
        if app is None:
            return False
        applib.launch(app)
        return True

    def open_app_dialog(self):
        name, ok = QInputDialog.getText(None, "Open an app", f"What should {self.cfg['name']} open?")
        if ok and name.strip():
            self.open_app(name)

    # ---------------------------------------------------------------- waving at the cursor
    def check_cursor(self):
        radius = float(self.cfg.get("wave_radius", 140) or 0)
        if radius <= 0 or self.quiet or self.task_active or self.dragging or self.press_global is not None:
            return
        if self.state not in ("idle", "walk", "sit", "wave"):
            self.cursor_near = False
            return
        c = QCursor.pos()
        cx = self.x() + self.width() / 2
        cy = self.y() + (PAD_TOP + 11) * self.scale
        near = math.hypot(c.x() - cx, c.y() - cy) < radius
        if near:
            if self.state in ("idle", "sit", "wave"):
                self.facing = 1 if c.x() > cx else -1   # keep an eye on you
            if not self.cursor_near and self.maybe_scare():  # sometimes it gives him a fright instead
                self.cursor_near = True
                return
            if not self.cursor_near and time.time() > self.wave_cooldown:
                self.set_state("wave", 45)
                self.wave_cooldown = time.time() + 12
                if not self.bubble.isVisible() and random.random() < float(self.cfg.get("wave_talk_chance", 0.3)):
                    self.say(random.choice(self.flavor("WAVE_LINES")), 2.5)
        self.cursor_near = near

    # ---------------------------------------------------------------- music & movies
    def on_media(self, info):
        self.media = info
        self.apply_media()

    def media_mode_here(self):
        m = self.media
        if not m or not m.get("mode") or self.quiet or not self.cfg.get("react_to_media", True):
            return None
        if m["mode"] == "movie":
            mon = m.get("monitor")
            g = self.screen().geometry()
            if mon and abs(g.x() - mon[0]) <= 2 and abs(g.y() - mon[1]) <= 2:
                return "movie"
            return None          # movie on another screen: its sound isn't music, so no dancing
        return "music"

    def apply_media(self):
        want = {"movie": "popcorn", "music": "dance"}.get(self.media_mode_here())
        if self.state in ("dance", "popcorn"):
            if want == self.state:
                return
            ended = self.state
            self.set_state("idle", 60)
            if self.quiet:
                return
            if ended == "popcorn":
                self.say(random.choice(self.flavor("MOVIE_END")), 5)
            elif want is None:
                self.say(random.choice(MUSIC_END), 3, voice=False)
        if not want or self.task_active or self.chat.isVisible() or self.state not in ("idle", "walk", "sit"):
            return
        title = (self.media or {}).get("title") or ""
        if want == "dance":
            self.set_state("dance")
            if random.random() < 0.6:
                artist = (self.media or {}).get("artist") or ""
                lines = list(self.flavor("MUSIC_START"))
                if title:
                    lines += [f"Ooh, {title}! I love this one!", f"{title}? Turn it UP!"]
                if artist:
                    lines.append(f"{artist}! Great taste.")
                self.say(random.choice(lines), 4, voice=False)   # don't talk over your music
        else:
            self.facing = 1 if self.x() + self.width() / 2 < self.area().center().x() else -1
            self.set_state("popcorn")
            lines = list(self.flavor("MOVIE_START"))
            if title:
                short = title if len(title) < 50 else title[:47] + "..."
                lines += [f"Ooh, {short}! Grabbing my bolts.", f"{short}? I've heard good things."]
            self.say(random.choice(lines), 5, voice=False)        # shh, movie's on

    def dance_move(self):
        if self.state == "trick" and self.trick:       # dance on command: show all four moves
            return (self.trick["t"] // 68) % 4
        return (self.t // 128) % 4

    def dance_tick(self, ground):
        beat, move = self.t // 8, self.dance_move()
        self.fy = ground
        if move == 1:
            self.squash = (1.0, 1.0, 7.0 if beat % 2 else -7.0)
        elif move == 2 and self.t % 8 == 0:
            self.facing = -self.facing
        elif move == 3:
            hop = abs(math.sin(self.t * math.pi / 16))
            self.fy = ground - hop * 5 * self.scale
            if hop < 0.15:
                self.squash = (1.12, 0.88, 0.0)
        if self.t % 18 == 0:
            self.spawn("note", 1)

    def popcorn_tick(self):
        ph = self.t % 70
        if ph in (36, 44, 52):
            self.spawn("crumbs", 2)
        if self.t % 4500 == 0 and not self.bubble.isVisible():   # every few minutes, quietly
            self.say(random.choice(self.flavor("MOVIE_MID")), 4, voice=False)

    # ---------------------------------------------------------------- screen hopping
    def other_screens(self):
        here = self.screen()
        return [sc for sc in QApplication.screens() if sc is not here]

    def auto_hop(self):
        if (len(QApplication.screens()) > 1 and not self.quiet and not self.task_active and not self.chat.isVisible()
                and self.state in ("idle", "walk", "sit")):
            self.hop_screen()
        self.schedule_hop()

    def auto_trick(self):
        """Every now and then, show off a trick, but only when he's just hanging around and you're at the PC."""
        if (not self.quiet and not self.task_active and not self.chat.isVisible() and not self.busy and not self.dragging
                and self.state in ("idle", "walk", "sit") and not self.reminder_box.isVisible()
                and idle_seconds() < 300):
            self.do_trick("random", quiet=True)
        mins = float(self.cfg.get("trick_minutes") or 0)
        if mins > 0 and not self.cfg.get("muted"):
            self.trick_timer.start(int(mins * random.uniform(0.6, 1.4) * 60_000))

    def schedule_hop(self):
        self.hop_timer.stop()
        mins = float(self.cfg.get("screen_hop_minutes") or 0)
        if mins > 0 and not self.cfg.get("muted"):
            self.hop_timer.start(int(mins * random.uniform(0.6, 1.4) * 60_000))

    def hop_screen(self, how=None, target=None):
        others = self.other_screens()
        if not others:
            return self.say("I'd love to visit another screen, but you've only got the one!", 5)
        if self.task_active or self.dragging or self.state in ("crash", "fall", "catch"):
            return self.say("Busy right now. Ask me again in a sec!", 4)
        if self.chat.isVisible():
            self.chat.close_box()
        target = target or random.choice(others)
        how = how or random.choice(("fly", "jump", "portal"))
        area = target.availableGeometry()
        tx = random.uniform(area.left() + 40, area.right() - self.width() - 40)
        ty = self.ground_y(area)
        self.task_active = True
        self.task_id += 1
        self.bubble.hide()
        getattr(self, f"hop_{how}")(tx, ty, area)

    def end_hop(self):
        self.hop = None
        self.setWindowOpacity(1.0)
        self.task_active = False
        self.facing = random.choice((-1, 1))
        self.set_state("walk", random.randint(40, 90))

    # --- 1. rocket boots
    def hop_fly(self, tx, ty, area):
        self.say(random.choice(self.flavor("HOP_FLY")), 3)
        cruise = min(self.fy, ty) - 90 * self.scale / 3

        def arrive():
            def touchdown():
                self.say(random.choice(self.flavor("HOP_ARRIVE")), 4)
                self.end_hop()
            self.land_softly(touchdown)
        self.fly_to(self.fx, self.fy - 30 * self.scale,
                    lambda: self.fly_to(tx, cruise, lambda: self.fly_to(tx, ty - 20 * self.scale, arrive, 16), 24))

    # --- 2. one giant leap
    def hop_jump(self, tx, ty, area):
        self.say(random.choice(HOP_JUMP), 3)
        dist = math.hypot(tx - self.fx, ty - self.fy)
        apex = min(self.fy, ty) - max(120, dist * 0.25)
        self.hop = {"kind": "jump", "t": 0, "crouch": 14, "air": int(max(28, min(80, dist / 30))),
                    "x0": self.fx, "y0": self.fy, "x1": tx, "y1": ty, "apex": apex}
        self.facing = 1 if tx > self.fx else -1
        self.set_state("jump")

    # --- 3. portal
    def hop_portal(self, tx, ty, area):
        self.say(random.choice(HOP_PORTAL), 3)
        here = self.area()
        cx = self.fx + self.width() / 2
        side = 1 if cx < here.center().x() else -1
        px = cx + side * 30 * self.scale
        self.facing = side
        a, b = self.portals
        a.open_at(px, here.bottom() + 1)
        self.raise_()
        self.hop = {"kind": "portal", "t": 0, "dest": (tx, ty), "dest_bottom": area.bottom() + 1,
                    "portal_x": px}
        self.later(650, lambda: self.set_state("portal_walk"))

    def hop_tick(self):
        h = self.hop
        if not h:
            return self.set_state("idle", 30)
        h["t"] += 1
        st = self.state
        if st == "jump":
            if h["t"] < h["crouch"]:                      # wind up
                self.squash = (1.15, 0.8, 0.0)
                return
            if h["t"] == h["crouch"]:
                self.spawn("dust", 8)
            u = min(1.0, (h["t"] - h["crouch"]) / h["air"])
            self.fx = h["x0"] + (h["x1"] - h["x0"]) * u
            cy = h["apex"]
            self.fy = (1 - u) ** 2 * h["y0"] + 2 * (1 - u) * u * cy + u * u * h["y1"]
            self.squash = (0.9, 1.12, (u - 0.5) * 30 * self.facing)   # stretch + somersault-ish tilt
            if u >= 1.0:
                self.fx, self.fy = h["x1"], h["y1"]
                self.spawn("dust", 10)
                self.squash = (1.25, 0.75, 0.0)
                self.say(random.choice(self.flavor("HOP_ARRIVE")), 4)
                self.end_hop()
        elif st == "portal_walk":
            target = h["portal_x"] - self.width() / 2
            step = 2.2 * (1 if target > self.fx else -1)
            if abs(target - self.fx) <= abs(step):
                self.fx = target
                h["t"] = 0
                self.set_state("portal_in")
            else:
                self.fx += step
        elif st == "portal_in":                            # get sucked in
            k = min(1.0, h["t"] / 14)
            self.squash = (1 - 0.85 * k, 1 + 0.15 * k, math.sin(h["t"] * 0.9) * 20 * k)
            self.setWindowOpacity(1 - k)
            if k >= 1.0:
                self.bubble.hide()
                tx, ty = h["dest"]
                self.fx, self.fy = tx, ty
                self.move(int(tx), int(ty))
                self.portals[1].open_at(tx + self.width() / 2, h["dest_bottom"])
                QTimer.singleShot(250, self.portals[0].close_portal)
                h["t"] = -14                               # wait for the exit portal to open
                self.set_state("portal_out")
        elif st == "portal_out":                           # pop out the other side
            if h["t"] < 0:
                self.setWindowOpacity(0.0)
                self.squash = (0.15, 1.15, 0.0)
                return
            if h["t"] == 0:
                self.raise_()
            k = min(1.0, h["t"] / 12)
            self.squash = (0.15 + 0.85 * k, 1.15 - 0.15 * k, 0.0)
            self.setWindowOpacity(k)
            if k >= 1.0:
                self.spawn("sparks", 6)
                QTimer.singleShot(500, self.portals[1].close_portal)
                self.say(random.choice(self.flavor("HOP_ARRIVE")), 4)
                self.end_hop()

    # ---------------------------------------------------------------- drops & crashes
    def damaged(self):
        return time.time() < self.damage_until

    def start_fall(self, vx=0.0):
        self.vx, self.vy = vx, 0.0
        self.fall_start_y = self.fy
        self.impact_sev = None
        self.bounced = False
        area = self.area()
        height = (self.ground_y(area) - self.fy) / max(1, area.height())
        # coin flip: will the rocket boots save him? (only if the fall would actually hurt)
        self.will_catch = height >= 0.08 and random.random() < float(self.cfg.get("catch_chance", 0.5))
        self.set_state("fall")

    def begin_catch(self):
        self.set_state("catch")
        self.spawn("exhaust", 8)
        self.say(random.choice(self.flavor("CATCH_START")), 3)

    def catch_tick(self, ground):
        """Thrusters at full blast: brake the fall, then touch down gently."""
        self.vy -= CATCH_DECEL
        self.vx *= 0.85
        self.fx += self.vx
        self.fy = min(self.fy + max(self.vy, 0.0), ground)
        self.spawn("exhaust", 3)
        if self.vy <= 1.0:
            self.vy = 0.0

            def touchdown():
                if random.random() < 0.6:
                    self.say(random.choice(self.flavor("CATCH_LAND")), 4)
            self.land_softly(touchdown)

    def land(self, area):
        ground = self.ground_y(area)
        if self.impact_sev is None:  # first contact: how far did he fall?
            self.impact_sev = max(0.0, ground - self.fall_start_y) / max(1, area.height())
        sev = self.impact_sev
        if sev >= 0.3 and not self.bounced and self.vy > 10:
            self.bounced = True
            self.vy = -self.vy * 0.28
            self.spawn("dust", 6)
            return
        self.vy, self.vx = 0.0, 0.0
        if sev < 0.08:
            return self.set_state("idle", 45)
        tier = "light" if sev < 0.3 else "medium" if sev < 0.65 else "big"
        self.begin_crash(tier)

    def begin_crash(self, tier):
        splat, dizzy = {"light": (6, 35), "medium": (10, 100), "big": (28, 170)}[tier]
        self.crash = {"tier": tier, "t": 0, "splat": splat, "dizzy": dizzy, "recover": 14}
        self.set_state("crash")
        self.spawn("dust", {"light": 6, "medium": 10, "big": 16}[tier])
        if tier != "light":
            self.spawn("sparks", 8 if tier == "medium" else 18)
        if tier == "big":
            self.damage_until = time.time() + 60
            self.spawn("smoke", 4)
        self.bubble.hide()
        self.thud(tier)
        now = time.time()
        self.recent_drops = [t for t in self.recent_drops if now - t < 180] + [now]
        QTimer.singleShot(350, lambda: self.react_to_drop(tier, len(self.recent_drops)))

    def crash_tick(self):
        c = self.crash
        c["t"] += 1
        t, splat, dizzy, rec = c["t"], c["splat"], c["dizzy"], c["recover"]
        if t < splat:  # squashed flat
            k = 1 - t / splat
            flat = 0.45 if c["tier"] == "big" else 0.6
            self.squash = (1 + 0.35 * k + 0.1, flat + (1 - flat) * (1 - k) * 0.3, 0.0)
        elif t < splat + 4:  # spring back up
            self.squash = (0.9, 1.15, 0.0)
        elif t < splat + dizzy:  # dizzy wobble
            amp = 10 if c["tier"] != "light" else 5
            self.squash = (1.0, 1.0, math.sin(self.t * 0.35) * amp)
        elif t < splat + dizzy + rec:  # shake it off
            self.jitter = self.scale if (t // 2) % 2 else -self.scale
        else:
            self.crash = None
            self.set_state("idle", 50)

    def thud(self, tier):
        if self.cfg.get("muted") or not winsound:
            return
        try:
            winsound.MessageBeep(winsound.MB_ICONHAND if tier == "big" else winsound.MB_OK)
        except Exception:
            pass

    def react_to_drop(self, tier, count):
        if count >= 3 and random.random() < 0.6:
            pool = OUCH_REPEAT
        else:
            pool = self.flavor("OUCH")[tier]
        choices = [l for l in pool if l != self.last_line] or pool
        line = random.choice(choices).format(n=count)
        self.last_line = line
        if not self.busy and random.random() < float(self.cfg.get("ai_ouch_chance", 0.5)):
            how = {"light": "a short hop", "medium": "about halfway up the screen",
                   "big": "the very top of the screen"}[tier]
            extra = ("" if tier != "big" else " You have a bandage on your head." if self.is_pet()
                     else " Your screen is cracked and your antenna is bent.")
            again = f" This is drop number {count} in the last few minutes." if count >= 2 else ""
            self.ask_one_liner(
                f"The user just picked you up and dropped you from {how}, and you slammed into "
                f"the taskbar.{extra}{again} React in ONE short, funny, in-character sentence: "
                "dazed, dramatic, or indignant. No quotes around it.",
                fallback=line, secs=6, temperature=self.cfg.get("creativity", 1.1))
        else:
            self.say(line, 6)

    def spawn(self, kind, n):
        s = self.scale
        feet_y = (PAD_TOP + GRID_H) * s
        cx = self.width() / 2
        for _ in range(n):
            if kind == "dust":
                side = random.choice((-1, 1))
                self.particles.append(dict(
                    x=cx + side * random.uniform(3, 7) * s, y=feet_y - s,
                    vx=side * random.uniform(0.8, 2.5), vy=random.uniform(-1.6, -0.4),
                    g=0.08, life=random.randint(14, 24), size=s, color=QColor("#b9a58c")))
            elif kind == "sparks":
                self.particles.append(dict(
                    x=cx + random.uniform(-4, 4) * s, y=(PAD_TOP + 6) * s,
                    vx=random.uniform(-3.5, 3.5), vy=random.uniform(-4.5, -1),
                    g=0.3, life=random.randint(8, 18), size=max(1, s - 1),
                    color=QColor(random.choice(("#ffd84a", "#ffffff", "#ffb02e")))))
            elif kind == "note":
                side = random.choice((-1, 1))
                self.particles.append(dict(
                    x=cx + side * random.uniform(5, 9) * s, y=(PAD_TOP + 6) * s,
                    vx=side * random.uniform(0.2, 0.7), vy=random.uniform(-1.6, -1.0), g=0.0,
                    life=random.randint(24, 36), size=s, note=True,
                    color=QColor(random.choice(("#ffd84a", "#ff7ad9", "#7dffb0", "#6ec6ff")))))
            elif kind == "crumbs":
                self.particles.append(dict(
                    x=cx + (3 if self.facing > 0 else -3) * s, y=(PAD_TOP + 10) * s,
                    vx=random.uniform(-0.8, 0.8) * self.facing, vy=random.uniform(-1.2, 0.2), g=0.25,
                    life=random.randint(10, 16), size=max(1, s - 1), color=POP_W if self.is_pet() else BOLT_GRAY))
            elif kind == "exhaust":
                feet = (PAD_TOP + GRID_H + 1) * s
                bx = (PAD_X + random.choice((7, 12))) * s
                self.particles.append(dict(
                    x=(bx if self.facing > 0 else self.width() - bx) + random.uniform(-s, s), y=feet,
                    vx=random.uniform(-0.4, 0.4), vy=random.uniform(1.5, 3.0), g=0.0,
                    life=random.randint(5, 9), size=s,
                    color=QColor(random.choice(("#ff9be6", "#ffffff", "#b8a4ff", "#ffd84a") if self.is_pet()   # magic
                                               else ("#ff8a1f", "#ffe066", "#ff5a1f")))))
            elif kind == "smoke":
                self.particles.append(dict(
                    x=cx + random.uniform(-3, 3) * s, y=(PAD_TOP + 3) * s,
                    vx=random.uniform(-0.3, 0.3), vy=random.uniform(-0.9, -0.5),
                    g=-0.005, life=random.randint(30, 45), size=s * 2, grow=True,
                    color=QColor(205, 238, 254, 170) if self.is_pet() else QColor("#8a8f98")))
        for p in self.particles:
            p.setdefault("max", p["life"])

    def update_particles(self):
        alive = []
        for p in self.particles:
            p["x"] += p["vx"]
            p["y"] += p["vy"]
            p["vy"] += p["g"]
            p["life"] -= 1
            if p["life"] > 0:
                alive.append(p)
        self.particles = alive

    def paintEvent(self, e):
        p = QPainter(self)
        s = self.scale
        if self.state == "dive" and self.clip_top is not None:   # partly inside the sky portal
            cut = max(0, int(self.clip_top - int(self.fy)))
            p.setClipRect(0, cut, self.width(), max(0, self.height() - cut))
        p.save()
        if self.facing < 0:
            p.translate(self.width(), 0)
            p.scale(-1, 1)
        p.translate(PAD_X * s, PAD_TOP * s)
        sx, sy, rot = self.squash
        if (sx, sy, rot) != (1.0, 1.0, 0.0):  # squash / wobble around his feet
            fx, fy = GRID_W * s / 2, (GRID_H * s / 2 if self.spin_mid else GRID_H * s)
            p.translate(fx, fy)
            p.rotate(rot)
            p.scale(sx, sy)
            p.translate(-fx, -fy)
        st = self.state
        pose = {"t": self.t, "blink": self.blink_ticks > 0, "legs": 1, "arms": "down", "by": 0}
        if self.damaged():
            pose.update(crack=True, bent=True)
        if st == "crash":
            c = self.crash
            if c["t"] < c["splat"]:
                pose.update(eyes="x" if c["tier"] != "light" else "dazed", arms="flop",
                            legs="splat" if c["tier"] == "big" else 1)
            elif c["t"] < c["splat"] + c["dizzy"]:
                pose["eyes"] = "x" if c["tier"] == "big" and (self.t // 20) % 2 else "dazed"
                pose["arms"] = "flop" if c["tier"] == "big" else "down"
        elif st == "walk":
            pose["legs"] = self.frame
            pose["by"] = 1 if self.frame in (0, 2) else 0
        elif st == "sit":
            pose["legs"] = "sit"
            pose["by"] = 2
            pose["blink"] = pose["blink"] or (self.t // 90) % 4 == 3  # dozing
            pose["feel"] = self.feel_now(dozing=True)
        elif st == "alert":
            pose.update(alert=True, flash=(self.t // 4) % 2,
                        arms="up" if (self.t // 8) % 2 else "wave")
        elif st == "catch":
            pose.update(flame=3, arms="up", alert=True, flash=(self.t // 3) % 2)
        elif st == "jump":
            crouching = self.hop and self.hop["t"] < self.hop["crouch"]
            pose.update(arms="down" if crouching else "up", legs=1, by=2 if crouching else 0)
        elif st == "portal_walk":
            pose["legs"] = self.frame
            pose["by"] = 1 if self.frame in (0, 2) else 0
        elif st == "perch":
            cyc = (self.t // 45) % 4
            if cyc == 0:                                   # wave at you
                pose.update(arms="wave" if (self.t // 6) % 2 else "wave2", eyes="happy")
            elif cyc == 2:                                 # hop up and down, antenna flashing
                pose.update(alert=True, flash=(self.t // 4) % 2, arms="up", by=1 if (self.t // 5) % 2 else 0)
            else:
                pose["by"] = 1 if (self.t // 30) % 2 else 0
        elif st == "dance" or (st == "trick" and self.trick and self.trick["name"] == "dance"):
            beat, move = self.t // 8, self.dance_move()
            pose["eyes"] = "happy"
            if move == 0:      # bounce
                pose.update(by=2 if beat % 2 else 0, arms="up" if beat % 2 else "down", legs=beat % 4)
            elif move == 1:    # robot
                pose.update(arms="wave" if beat % 2 else "wave2", legs=1, mouth=beat % 2 == 0)
            elif move == 2:    # spin
                pose.update(arms="up", legs=beat % 4)
            else:              # hop
                pose.update(arms="up" if beat % 2 else "wave", legs=1)
        elif st == "popcorn":
            ph = self.t % 70
            pose["legs"] = "sit"
            pose["by"] = 2
            if ph < 24:
                pose["arms"] = "hold"
            elif ph < 34:
                pose.update(arms="eat", snack=True)
            elif ph < 60:
                pose["arms"] = "eat" if ph < 40 else "hold"
                pose["chew"] = True
            else:
                pose["arms"] = "hold"
        elif st == "trick":
            self.trick_pose(pose)
        elif st == "listen":
            pose.update(arms="mic", eyes="happy" if self.listen_phase == "think" else None,
                        alert=True, flash=self.listen_phase == "listen" and (self.t // 10) % 2,
                        by=1 if (self.t // 20) % 2 else 0)
        elif st == "wave":
            pose["arms"] = "wave" if (self.t // 6) % 2 else "wave2"
            pose["eyes"] = "happy"
            pose["by"] = 1 if self.state_ticks > 38 else 0   # little bounce as he starts
        elif st in ("portal_in", "portal_out"):
            pose.update(arms="wave", eyes="dazed" if st == "portal_out" else None)
        elif st in ("fly", "hover"):
            pose["flame"] = 2 if st == "fly" else 1
            pose["arms"] = "glass" if self.searching else ("up" if st == "fly" else "down")
        elif st in ("drag", "fall"):
            pose.update(arms="up", alert=True, flash=1)
        elif st == "talk":
            pose["arms"] = "wave" if self.speaking and (self.t // 10) % 2 else "down"
        else:  # idle breathing
            pose["by"] = 1 if (self.t // 30) % 2 else 0
        if st == "scare":
            self.scare_pose(pose)
        if st in ("meet", "dive", "scan") or self.parcel:
            self.delivery_pose(pose)
        pose.setdefault("feel", self.feel_now())
        talking = self.speaking or time.time() < self.talk_until
        if pose.get("chew"):
            talking = True
        if "mouth" not in pose:
            pose["mouth"] = talking and (self.t // 4) % 2 == 0
        draw_robot(p, s, pose, self.look)
        hat = self.pet_hat()
        if hat:
            draw_hat(p, s, pose, self.look.get("animal", "robot"), hat)
        if st == "popcorn":
            draw_bucket(p, s, 2, is_pet(self.look))
        if st == "trick":
            self.draw_trick_extras(p, s, pose["by"])
        self.draw_delivery_extras(p, s, pose)
        if st == "listen":                                 # sound waves coming into the mic
            col = QColor("#6ec6ff")
            for k in range(3):
                if self.listen_phase == "think":
                    on = (self.t // 8) % 3 == k
                    h = 1
                else:
                    h = max(1, min(5, int(round(self.mic_level * 6 - k * 1.2 + math.sin(self.t * 0.6 + k)))))
                    on = True
                col.setAlphaF(1.0 if on else 0.3)
                p.fillRect(int((16 + k * 2) * s), int((7 - h / 2 + pose["by"]) * s), s, max(1, int(h * s)), col)
        p.restore()
        self.draw_scan_beam(p)
        self.draw_scare_extras(p, s)

        # dizzy stars circling his head
        c = self.crash
        if st == "crash" and c["tier"] != "light" and c["splat"] <= c["t"] < c["splat"] + c["dizzy"]:
            cx, cy = self.width() / 2, (PAD_TOP + 1.5) * s
            for k in range(3):
                a = self.t * 0.18 + k * 2.094
                x, y = cx + math.cos(a) * 7 * s, cy + math.sin(a) * 1.8 * s
                col = QColor("#ffd84a") if math.sin(a) > 0 else QColor("#b89a2e")
                p.fillRect(int(x - s / 2), int(y - 1.5 * s), s, 3 * s, col)
                p.fillRect(int(x - 1.5 * s), int(y - s / 2), 3 * s, s, col)
        # dust, sparks, smoke
        for q in self.particles:
            if q.get("note"):                      # little music note
                col = QColor(q["color"])
                col.setAlphaF(max(0.0, min(1.0, q["life"] / q["max"])))
                x, y = int(q["x"]), int(q["y"])
                p.fillRect(x, y, s * 2, s * 2, col)          # head
                p.fillRect(x + s, y - s * 4, s, s * 4, col)  # stem
                p.fillRect(x + s, y - s * 4, s * 2, s, col)  # flag
                continue
            col = QColor(q["color"])
            col.setAlphaF(max(0.0, min(1.0, q["life"] / q["max"])) * (0.6 if q.get("grow") else 1.0))
            size = q["size"] * (1 + (1 - q["life"] / q["max"]) * 1.5 if q.get("grow") else 1)
            p.fillRect(int(q["x"] - size / 2), int(q["y"] - size / 2), int(size), int(size), col)

    # ---------------------------------------------------------------- mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press_global = e.globalPosition().toPoint()
            self.drag_offset = self.press_global - self.pos()
            self.dragging = False

    def mouseMoveEvent(self, e):
        if self.press_global is None:
            return
        g = e.globalPosition().toPoint()
        if not self.dragging and (g - self.press_global).manhattanLength() > 6:
            self.dragging = True
            self.crash = None
            self.abort_task()
            self.set_state("drag")
            self.bubble.hide()
            self.drag_trail = []
            if random.random() < 0.35:
                self.say(random.choice(PICKUP), 3)
        if self.dragging:
            pos = g - self.drag_offset
            self.fx, self.fy = float(pos.x()), float(pos.y())
            self.move(pos)
            now = time.time()
            self.drag_trail = [(t, x) for t, x in self.drag_trail if now - t < 0.1] + [(now, pos.x())]

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self.press_global is None:
            return
        self.press_global = None
        if self.dragging:
            self.dragging = False
            vx = 0.0
            if len(self.drag_trail) >= 2:  # flick him sideways to throw
                (t0, x0), (t1, x1) = self.drag_trail[0], self.drag_trail[-1]
                if t1 > t0:
                    vx = max(-25.0, min(25.0, (x1 - x0) / (t1 - t0) * 0.033))
            self.earn_xp("play")
            self.start_fall(vx)
        elif self.state == "crash":
            self.say(random.choice(POKE), 4)
        elif self.state == "perch":
            self.say(random.choice(["Don't forget!", "Hit Done when you've done it!", "This is important!",
                                    "I'll stand here until you do it."]), 3)
        elif self.task_active:
            self.say("Busy! Busy! I'm on a mission!", 2)
        elif self.state == "alert":
            self.alert_ticks = 0
            self.set_state("idle", 60)
        else:
            self.earn_xp("click")
            self.toggle_chat()

    def contextMenuEvent(self, e):
        """Right-click: the quick wheel (quick_wheel.py). Shift+right-click, or Bolt in the middle of the wheel: the full list."""
        if e.modifiers() & Qt.ShiftModifier or not self.cfg.get("quick_wheel", True):
            return self.menu.exec(e.globalPos())
        if self.wheel is None:
            from quick_wheel import QuickWheel
            self.wheel = QuickWheel(self)
        self.wheel.open_for(self)

    def _mic(self, state):
        if getattr(self, "chat", None) is not None:
            self.chat.set_mic(state)

    def show_notepad(self, nid=None, new=False):
        """The notepad (notepad.py) beside him: on note nid, a fresh page, or the newest page."""
        if self.notepad is None:
            from notepad import NotePad
            self.notepad = NotePad(self)
        self.notepad.open_at(nid, new, near=self)

    def chat_with(self, start):
        """Open the chat box with the start of a request typed in ("take a note: "), ready for the rest."""
        if not self.chat.isVisible():
            self.toggle_chat()
        self.chat.input.setText(start)
        self.chat.input.setFocus()
        self.chat.input.end(False)

    # ---------------------------------------------------------------- menu
    def build_menu(self):
        """Short on purpose: everything else has a page in the menu window (bolt_menu.py)."""
        m = QMenu()
        first = m.addAction("Menu…", self.open_menu)
        m.setDefaultAction(first)
        m.addAction("Chat", self.toggle_chat)
        m.addAction("Listen now (talk to me)", self.listen_now)
        m.addAction("Come here", self.come_here)
        self.mute_action = QAction("Muted (no sounds / chatter)", m, checkable=True)
        self.mute_action.setChecked(bool(self.cfg.get("muted")))
        self.mute_action.toggled.connect(self.set_muted)
        m.addAction(self.mute_action)
        # the rest of the switches are on the Settings page
        self.voice_action = QAction("Talk out loud", m, checkable=True)
        self.voice_action.setChecked(bool(self.cfg.get("voice_on", True)))
        self.voice_action.toggled.connect(self.set_voice)
        self.notify_action = QAction("Pass on Windows notifications", m, checkable=True)
        self.notify_action.setChecked(bool(self.cfg.get("notifications", True)))
        self.notify_action.toggled.connect(self.set_notifications)
        self.listen_action = QAction(f"Listen for \"Hey {self.cfg.get('name', 'Bolt')}\"", m, checkable=True)
        self.listen_action.setChecked(bool(self.cfg.get("listen", True)))
        self.listen_action.toggled.connect(self.set_listen)
        self.update_action = m.addAction("Check for updates", lambda: self.updater.check(manual=True))
        self.update_action.setVisible(False)               # shows up when there is one
        m.addSeparator()
        quit_ = m.addAction("Quit", self.quit)
        mine = []

        def refresh():                                     # whatever the plugins add, fresh each time
            for a in mine:
                m.removeAction(a)
            mine.clear()
            for label, sk, fn in self.skill_mgr.plugins.menu_items()[:12]:
                a = QAction(label, m)
                a.triggered.connect(lambda _=False, sk=sk, fn=fn: self.run_plugin(sk, fn))
                m.insertAction(quit_, a)
                mine.append(a)
            if mine:
                mine.append(m.insertSeparator(quit_))
        m.aboutToShow.connect(refresh)
        return m

    def run_plugin(self, sk, fn, *args):
        """Something a plugin added (a menu item, a /command): off this thread, and what it returns is said."""
        from skills import SkillContext

        def work():
            try:
                r = fn(*args, SkillContext(self.skill_mgr, sk))
            except Exception as e:
                print(f"plugin {sk.key}:", e)
                r = f"My {sk.name} plugin hiccuped: {e}"
            if r:
                self.skill_mgr.ui.emit(lambda: self.say_logged(str(r), max(5, min(30, len(str(r)) / 14))))
        threading.Thread(target=work, daemon=True).start()

    def open_menu(self, page=None):
        if self.menu_win is None:
            self.menu_win = BoltMenu(self)
            themes.track(self.menu_win)
        self.menu_win.setWindowTitle(f"{self.cfg['name']}'s menu")
        self.menu_win.open_at(page)

    def open_config(self):
        os.startfile(CONFIG_PATH)

    def open_customize(self):
        if self.customizer is None:
            try:
                voices = voicelib.list_sapi_voices()
            except Exception:
                voices = ["Microsoft David Desktop", "Microsoft Zira Desktop"]
            self.customizer = CustomizeWindow(self.cfg, draw_robot, PARTS, ALL_COLORS, (GRID_W, GRID_H), voices,
                                              part_filter=PART_FILTER)
            themes.track(self.customizer)
            self.customizer.saved.connect(self.apply_customization)
            self.customizer.test_voice.connect(self.test_voice_settings)
        else:
            self.customizer.load(self.cfg)
        themes.bring_to_front(self.customizer)

    def test_voice_settings(self, vals):
        trial = {**self.cfg, **vals, "voice_on": True, "muted": False}
        self.voice.update(trial)
        self.voice.say(random.choice([f"Hi! I'm {vals['name']}. How do I sound?",
                                      f"{vals['name']} reporting for duty!",
                                      "Testing, testing. One two three."]))
        QTimer.singleShot(4000, lambda: self.voice.update(self.cfg))   # back to the saved voice

    def apply_customization(self, vals):
        old_name = self.cfg.get("name", "Bolt")
        if vals.get("name") and vals["name"] != old_name:
            self.listener.set_name(vals["name"])
            self.listen_action.setText(f"Listen for \"Hey {vals['name']}\"")
        self.cfg.update(vals)
        save_config(self.cfg)
        self.look = full_look(vals["look"])
        self.voice.update(self.cfg)
        self.tray.setIcon(robot_icon(self.look))
        self.tray.setToolTip(self.cfg["name"])
        self.chat.title.setText(self.chat_title())
        self.apply_theme()
        self.update()
        self.effect("poof")
        self.set_state("wave", 45)
        if self.cfg["name"] != old_name:
            self.say(f"New name, new me! Call me {self.cfg['name']}.", 5)
        else:
            self.say(random.choice(["Ooh, new look! How do I look?", "Fresh paint! Fancy.",
                                    "I feel like a whole new me."]), 5)

    def set_theme_choice(self, key):
        """The theme picked on the Settings page (the same setting as in Customize)."""
        self.cfg["theme"] = key
        save_config(self.cfg)
        self.apply_theme()
        if self.customizer is not None:
            self.customizer.load(self.cfg)

    def set_muted(self, on):
        self.cfg["muted"] = on
        save_config(self.cfg)
        if on:
            self.voice.stop()
        self.schedule_chatter()

    def set_voice(self, on):
        self.cfg["voice_on"] = on
        save_config(self.cfg)
        self.voice.update(self.cfg)
        if on:
            self.speak(random.choice(["Voice module online!", "Can you hear me now?", "Look, I have a voice!"]))
        else:
            self.voice.stop()

    def come_here(self):
        area = self.area()
        cur = QCursor.pos()
        self.fx = float(max(area.left(), min(cur.x() - self.width() // 2, area.right() - self.width())))
        self.fy = float(cur.y() - self.height() // 2)
        self.start_fall()

    def reload_config(self):
        self.cfg = load_config()
        self.voice.update(self.cfg)
        self.chat.title.setText(self.chat_title())
        self.schedule_chatter()
        self.say(f"Config reloaded. Using {self.cfg['provider']} / {model_name(self.cfg)}.", 5)

    def run_setup(self):
        """The first-run wizard again. Finishing it saves and restarts me so everything picks up the changes."""
        if getattr(self, "wizard", None) and self.wizard.isVisible():
            return self.wizard.raise_()
        self.wizard = make_wizard(self.cfg, first_run=False, voice=self.voice)
        themes.track(self.wizard)

        def done(_):
            vals = self.wizard.result_cfg
            if not vals:
                return
            self.cfg.update(vals)
            save_config(self.cfg)
            self.say("Got it! Back in a sec…", 3)
            QTimer.singleShot(1200, self.restart)
        self.wizard.finished.connect(done)
        self.wizard.show()

    # ---------------------------------------------------------------- updates
    def init_updates(self):
        self.updater = Updater()
        self.update_info = None
        self.update_card = None
        self.updater.found.connect(self.on_update_found)
        self.updater.up_to_date.connect(
            lambda manual: manual and self.say(f"I'm up to date! (version {VERSION})", 5))
        self.updater.check_failed.connect(
            lambda err, manual: manual and self.say(f"Couldn't check for updates ({err}).", 7))
        self.updater.progress.connect(lambda f: self.update_card and self.update_card.set_progress(f))
        self.updater.downloaded.connect(self.on_update_downloaded)
        self.updater.download_failed.connect(self.on_update_failed)
        clean_old()
        if self.cfg.get("update_check", True):
            QTimer.singleShot(90_000, self.updater.check)
            QTimer(self, interval=6 * 3600 * 1000, timeout=self.updater.check).start()

    def on_update_found(self, info, manual):
        self.update_action.setText(f"⬆ Update to {info['version']}…")
        self.update_action.setVisible(True)
        known = self.update_info and self.update_info["version"] == info["version"]
        self.update_info = info
        if not manual and (known or info["version"] == self.cfg.get("skip_version")):
            return                                         # already told you, or you skipped this one
        self.show_update_card()
        if not manual:
            self.ding()
        self.say(f"Psst! Version {info['version']} is out.", 6)

    def show_update_card(self):
        if self.update_card is None:
            self.update_card = UpdateCard()
            self.update_card.answered.connect(self.on_update_answer)
            self.update_card.closed.connect(self.update_card.hide)
            self.update_card.skip.connect(self.skip_update)
        if not self.updater.busy:
            self.update_card.offer(self.update_info, self.cfg.get("name", "Bolt"))
        self.update_card.place_above(self.x() + self.width() / 2, self.y())

    def skip_update(self):
        self.cfg["skip_version"] = self.update_info["version"]
        save_config(self.cfg)
        self.update_card.hide()
        self.say("Okay, I'll skip that one and tell you about the next.", 5)

    def on_update_answer(self, yes):
        if not yes:                                        # cancel while downloading
            self.updater.cancel.set()
            return self.update_card.hide()
        self.update_card.downloading(self.update_info)
        self.update_card.place_above(self.x() + self.width() / 2, self.y())
        self.updater.download(self.update_info)

    def on_update_failed(self, err):
        if err == "cancelled":
            return self.say("Update cancelled.", 4)
        card = self.update_card
        card.failed(err)
        card.title.setText("❌ Update didn't download")
        card.place_above(self.x() + self.width() / 2, self.y())
        self.say("The update didn't work. Try again later: right-click me → Menu → Settings.", 7)

    def on_update_downloaded(self, path):
        self.update_card.installing(self.update_info, self.cfg.get("name", "Bolt"))
        self.update_card.place_above(self.x() + self.width() / 2, self.y())
        self.say("Brb, upgrading myself! 🔧", 4)
        self.spawn("sparks", 4)

        def go():
            try:
                run_installer(path)
            except Exception as e:
                return self.on_update_failed(f"couldn't start the installer ({e})")
            QTimer.singleShot(800, self.quit)
        QTimer.singleShot(1800, go)

    def restart(self):
        subprocess.Popen(launch_command() + ["--after", str(os.getpid())], close_fds=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.quit()

    def quit(self):
        self.skill_mgr.plugins.stop_all()
        self.skill_mgr.plugins.loaded()
        self.voice.stop()
        self.media_watcher.stop()
        self.note_watcher.stop()
        self.listener.stop()
        self.ha.stop()
        self.mail.stop()
        self.tg.stop()
        self.dc.stop()
        self.link.stop()
        if self.server:
            self.server.shutdown()
        self.tray.hide()
        QApplication.quit()

    # ---------------------------------------------------------------- chat
    def toggle_chat(self):
        if self.chat.isVisible():
            self.chat.close_box()
            return
        self.pending_convo = False
        self.bubble.hide()
        area = self.area()
        cx = self.x() + self.width() // 2
        x = max(area.left() + 8, min(cx - self.chat.width() // 2, area.right() - self.chat.width() - 8))
        y = max(area.top() + 8, self.y() - self.chat.height() - 4)
        self.chat.move(x, y)
        if not self.chat.log.toPlainText():
            self.chat.note(f"Connected to {self.cfg['provider']} · {model_name(self.cfg)}. "
                           "Type /help for commands.")
        self.set_state("talk")
        self.facing = 1 if cx < area.center().x() else -1
        self.chat.open_box()

    def on_user_message(self, text, voice=False, skip_ha=False, skip_skills=False):
        if not (skip_ha or skip_skills):
            self.chat.add("You", ("🎙️ " if voice else "") + text, "#6ec6ff")
        if text.startswith("/"):
            return self.command(text)
        text = tidy_command(text)                          # "Yes, close, Jellyfin." -> "close Jellyfin."
        if not (skip_ha or skip_skills):
            self.earn_xp("chat")
            if KIND_WORDS.search(text):
                self.effect("hearts", 4)
            self.asked_by = "voice" if voice else "chat"
            self.skill_mgr.plugins.tell("on_message", text, self.asked_by)
        if not (skip_ha or skip_skills) and self.skill_mgr.try_handle(text, voice, first=True):
            return                                         # your own routines and shortcuts come before anything else
        if not (skip_ha or skip_skills):
            said = self.voice_id_command(text)             # "learn my voice" (voice_id_mixin.py), before "forget …"
            if said is not None:
                return self.say_logged(said, 8) if said else None
            said = self.memory_command(text) or self.todo_command(text)    # memories (chats.py), to-dos (todos.py)
            if said:
                return self.say_logged(said, 8)
        if OPEN_MENU.match(text.strip()):
            return self.open_menu()
        m = SEND_TO.match(text.strip())
        if m:
            return self.send_by_name(m.group(1))
        dm = self.parse_dm(text)
        if dm:
            self.send_dm(*dm)
            self.did("dm")
            return self.chat.add(self.cfg["name"], f"💬 Sent to {self.link.display(dm[0])}: {dm[1]}", "#ffd84a")
        who = self.unknown_dm_target(text)
        if who:
            names = ", ".join(self.link.display(k) for k in self.link.friends) or "none yet (right-click me → Menu → Friends → Bot friends…)"
            msg = f"I don't know a bot called {who}. My bot friends: {names}."
            self.chat.add(self.cfg["name"], msg)
            return self.say(msg, 7)
        pending, self.pending_reminder = self.pending_reminder, None
        if pending and time.time() - pending[1] < 180:     # he just asked "when?"
            if re.fullmatch(r"(?:never ?mind|cancel|stop|nothing|forget it|no)\W*", text.strip(), re.I):
                return self.say_logged("Okay, no reminder.", 3)
            due = parse_time_answer(text)
            if due:
                return self.add_reminder_at(due, pending[0])
        timer_skill = any(sk.key == "timer" and self.skill_mgr.enabled(sk) for sk in self.skill_mgr.skills)
        is_timer = timer_skill and re.search(r"\b(?:timers?|stop ?watch|count ?down)\b", text, re.I) \
            and not re.search(r"\bremind\b", text, re.I)
        rem = None if is_timer else parse_reminder(text)       # timers belong to the Timer skill
        if isinstance(rem, tuple):
            return self.add_reminder_at(*rem)
        if rem == "unparsed":
            self.pending_reminder = (reminder_subject(text), time.time())
            return self.say_logged("Sure, when? You can just say a time, like \"3:30 pm\" or \"in 20 minutes\".", 10)
        trick = parse_trick(text)
        if trick:
            return self.do_trick(trick)
        if not skip_ha and self.ha.ready() and HA_INTENT.search(text):
            return self.ha_command(text, voice)          # falls through here again if it isn't a device
        if MAIL_INTENT.search(text) and (self.mail.ready() or re.search(r"\bcheck\b", text, re.I)):
            self.say("Checking your email…", 3, voice=False)
            return self.mail.check(True)
        if not skip_skills and self.skill_mgr.try_handle(text, voice):
            return                                         # a skill's answer arrives in on_skill_reply
        m = OPEN_APP.match(text)
        if m:
            verb, what = m.group(1).lower(), m.group(2)
            if verb in ("open", "launch") or (self.apps and applib.find_app(what, self.apps)):
                return self.open_app(what)
        if self.busy:
            if voice and not self.chat.isVisible():
                return self.say("Hang on, I'm still thinking…", 3)
            return self.chat.note("Hang on, I'm still thinking…")
        msgs = [{"role": "system", "content": self.system_prompt()}] + self.history     # the open tab (chats.py)
        if voice and not self.chat.isVisible():     # answer in the bubble and out loud
            buf = []

            def tok(t):
                buf.append(t)
                self.say_stream("".join(buf), 15)
            return self.run_ai(msgs, on_token=tok, on_done=self.on_voice_reply,
                               on_fail=lambda err: self.say(err, 6))
        self.chat.add(self.cfg["name"], "")
        self.run_ai(msgs, on_token=self.chat.add_stream, on_done=self.on_reply,
                    on_fail=lambda err: self.chat.note(err))

    def on_voice_reply(self, text):
        self.chat.add(self.cfg["name"], text)
        self.bubble.show_text(text.strip(), max(6, min(20, len(text) / 12)))
        self.bubble.place_over(self, self.area())
        self.speak(text)

    # ---------------------------------------------------------------- voice input
    def on_listen_ready(self, err):
        if err:
            self.say(f"My ears aren't working: {err}", 8, voice=False)

    def on_mic_trouble(self, what):
        """The mic sends pure silence: Windows is blocking it, or it's muted."""
        msg = (f"🎙️ I can't hear anything at all from \"{self.listener.device or 'your mic'}\". It may be muted, or Windows may "
               "be blocking it: Windows Settings → Privacy & security → Microphone → turn on \"Let desktop apps access your "
               "microphone\". Or pick another mic in Menu → Settings.")
        self.chat.note(msg)
        self.say(msg, 14, voice=False)

    def set_listen(self, on):
        self.cfg["listen"] = bool(on)
        save_config(self.cfg)
        if on:
            self.listener.enabled = True
            self.listener.start()
            self.say(f"I'm all ears. Say \"Hey {self.cfg['name']}\"!", 4, voice=False)
        else:
            self.listener.stop()
            self.say("Ears off.", 3, voice=False)

    def restart_listener(self):
        """Use the mic in the settings now (opened by the running listener, so there's no gap where he's deaf)."""
        if self.cfg.get("listen", True):
            self.listener.reopen(self.cfg.get("mic_device", ""))
        else:
            self.listener.mic = self.cfg.get("mic_device", "")

    def listen_now(self):
        if not (self.listener.thread and self.listener.thread.is_alive()):
            self.listener.start()
            QTimer.singleShot(1500, self.listener.listen_now)
        else:
            self.listener.listen_now()

    def chime(self, key):
        path = self.chimes.get(key)
        if path and winsound:
            try:
                winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            except Exception:
                pass

    def keep_listening(self):
        """He's answered something you said out loud: wait for your reply, if he asked for one (or always, if you like)."""
        turn = self.talk_turn
        if not turn:
            self.follow_timer.stop()
            return
        now = time.time()
        if now - turn["t"] > 120:
            self.talk_turn = None
            return
        if not turn["text"] or self.busy or self.voice.busy or now < self.talk_until + 0.6 or now - turn["at"] < 0.8:
            return                                         # still thinking or talking
        self.talk_turn = None
        mode = self.cfg.get("keep_listening", "asks")
        waiting = bool(self.skill_mgr.asked.get("") or self.pending_reminder)
        asked = waiting or listenlib.is_question(turn["text"])
        alive = self.listener.enabled and self.listener.thread and self.listener.thread.is_alive()
        if mode == "never" or not (asked or mode == "always") or turn["n"] >= 15 or not alive or self.listen_phase:
            return
        try:
            secs = max(4.0, min(30.0, float(self.cfg.get("keep_listening_secs", 12))))
        except (TypeError, ValueError):
            secs = 12.0
        self.follow_n = turn["n"] + 1
        self.listener.follow_up(secs)

    def on_wake(self, phrase):
        self.following = phrase == listenlib.FOLLOW
        self.talk_turn = None
        if not self.following:
            self.follow_n = 0
        self.chime("up")
        self.voice_was_state = self.state
        self.listen_phase = "listen"
        self.mic_level = 0.0
        if not self.task_active and not self.dragging and self.state not in ("fall", "catch", "crash", "perch"):
            self.facing = 1 if self.x() + self.width() / 2 < self.area().center().x() else -1
            self.set_state("listen", 10 ** 6)
        if self.following and not self.chat.isVisible():
            self.bubble.show_text(self.bubble_text_for_reply(), 30)
            self.bubble.place_over(self, self.area())
        elif not self.following:
            self.say("🎙️ Listening…", 15, voice=False)

    def bubble_text_for_reply(self):
        return (self.last_spoken[:160] + "\n" if self.last_spoken else "") + "🎙️ …"

    def on_listen_thinking(self):
        self.listen_phase = "think"
        self.mic_level = 0.0
        if self.following:
            return
        if not self.chat.isVisible():
            self.bubble.show_text("🎙️ …", 15)
            self.bubble.place_over(self, self.area())

    def on_heard(self, text):
        following, self.following = self.following, False
        if text.strip() or not following:
            self.chime("down")
        self.listen_phase = None
        if self.state == "listen":
            self.set_state("talk" if self.chat.isVisible() else "idle", 90)
        text = text.strip()
        if following:
            text = self.listener.without_wake(text)
            if not text:
                if not self.chat.isVisible():
                    self.bubble.hide()
                return
            if not (self.skill_mgr.asked.get("") or self.pending_reminder) and listenlib.DONE.fullmatch(text):
                return self.say(random.choice(["Okay!", "Anytime!", "Okay, I'm here if you need me."]), 3)
        if not text:
            return self.say(random.choice(["Hmm, I didn't catch that.", "Say again?", "I heard nothing. Spooky."]),
                            3, voice=False)
        if re.fullmatch(r"(never ?mind|cancel|stop|nothing|forget it)\W*", text, re.I):
            self.pending_reminder = None
            self.skill_mgr.asked.pop("", None)
            self.skill_mgr.plugins.cancel()
            return self.say("Okay!", 2)
        if not self.chat.isVisible():
            self.bubble.show_text(f"🎙️ “{text}”", 4)
            self.bubble.place_over(self, self.area())
        self.talk_turn = {"t": time.time(), "at": 0.0, "text": "", "n": self.follow_n}
        self.follow_timer.start(200)
        self.on_user_message(text, voice=True)

    def on_reply(self, text):
        self.chat.end_stream()          # kept in the open tab (chats.py)
        if getattr(self, "_tg", None) is not None and self.tg_capturing():
            return self.tg_capture(text, final=True)
        if self.cfg.get("speak_chat", True):
            self.speak(text)

    def run_ai(self, msgs, on_token=None, on_done=None, on_fail=None, temperature=None, model=None):
        self.busy = True
        self.speaking = True
        cfg = dict(self.cfg)
        if temperature is not None:
            cfg["_temperature"] = float(temperature)
        if model:
            cfg[f"{cfg['provider']}_model"] = model
        w = ChatWorker(cfg, msgs)
        if on_token:
            w.token.connect(on_token)
        if on_done:
            w.done.connect(on_done)
        if on_fail:
            w.failed.connect(on_fail)

        def finished():
            self.busy = False
            self.speaking = False
            self.workers.discard(w)
        w.finished.connect(finished)
        self.workers.add(w)
        w.start()

    def ask_one_liner(self, prompt, fallback=None, secs=10, temperature=None):
        """Ask the AI for a short remark and show it in the bubble."""
        if self.busy:
            if fallback:
                self.say(fallback, secs)
            return
        msgs = [{"role": "system", "content": self.system_prompt()},
                {"role": "user", "content": prompt}]
        buf = []

        def tok(t):
            buf.append(t)
            self.say_stream("".join(buf), secs)

        def fail(err):
            self.say(fallback or err, secs)
        self.run_ai(msgs, on_token=tok, on_fail=fail, temperature=temperature,
                    on_done=self._one_liner_done)

    def _one_liner_done(self, text):
        text = text.strip().strip('"')
        self.speak(text)
        if self.chat.isVisible():
            self.chat.add(self.cfg["name"], text)

    def say_stream(self, text, secs):
        if not self.chat.isVisible():
            self.bubble.show_text(text.strip().strip('"'), secs)
            self.bubble.place_over(self, self.area())

    def command(self, text):
        cmd, _, rest = text[1:].partition(" ")
        cmd = cmd.lower()
        if cmd == "help":
            self.chat.note("/remind 10m stretch · /remind 3:30pm call mom · /remind daily 9am meds · "
                           "/reminders · /forget 2 · "
                           "/model qwen2.5:7b · /random · /open spotify · /hop [fly|jump|portal] · /voice on|off|zira|david · "
                           "/menu · /skills · /friends · /send [friend] · /dm <friend> <message> · /ha turn off the kitchen light · /email · /connections · /trick [name] · /tricks · /listen [on|off|mics|mic <name>] · /notifications · /notify on|off|ignore <app>|unignore <app> · /clear · /mute · or just say "
                           "\"remind me in 20 minutes to check the oven\"")
        elif cmd == "remind":
            when, _, what = rest.strip().partition(" ")
            if not (when and what):
                return self.chat.note("Usage: /remind 10m take a break")
            self.add_reminder(when, what)
        elif cmd == "reminders":
            self.list_reminders()
        elif cmd in ("forget", "unremind", "delreminder"):
            self.forget_reminder(rest.strip())
        elif cmd == "model":
            if not rest.strip():
                return self.chat.note(f"Current model: {model_name(self.cfg)}")
            self.cfg[f"{self.cfg['provider']}_model"] = rest.strip()
            save_config(self.cfg)
            self.chat.title.setText(self.chat_title())
            self.chat.note(f"Switched to {rest.strip()}.")
        elif cmd == "clear":
            self.clear_chat()
            self.chat.note("This chat starts over. (What I remember about you stays: Menu → Memories.)")
        elif cmd == "open":
            self.open_app(rest)
        elif cmd == "hop":
            arg = rest.strip().lower()
            self.hop_screen(arg if arg in ("fly", "jump", "portal") else None)
        elif cmd == "voice":
            arg = rest.strip().lower()
            if arg in ("on", "off"):
                self.voice_action.setChecked(arg == "on")
                self.chat.note(f"Voice {arg}.")
            elif arg:
                self.cfg["voice_name"] = arg
                save_config(self.cfg)
                self.voice.update(self.cfg)
                self.speak("How do I sound now?")
            else:
                self.chat.note("Voices: " + ", ".join(voicelib.list_sapi_voices()))
        elif cmd == "random":
            self.start_conversation()
        elif cmd in ("notify", "notifications"):
            self.notify_command(cmd, rest.strip())
        elif cmd == "ha":
            if not self.ha.ready():
                return self.chat.note("Home Assistant isn't set up. Right-click me → Menu → Settings → Connections…")
            self.ha_command(rest.strip(), False, forced=True)
        elif cmd in ("email", "mail"):
            self.mail.check(True)
        elif cmd == "connections":
            self.open_connections()
        elif cmd == "menu":
            self.open_menu(rest)
        elif cmd == "skills":
            if rest.strip().lower() == "reload":
                n = self.skill_mgr.load()
                if self.menu_win:
                    self.menu_win.sync_plugins()
                return self.chat.note(f"Reloaded {n} skills." + (f" Broken: {', '.join(self.skill_mgr.errors)}"
                                                                 if self.skill_mgr.errors else ""))
            self.open_skills()
        elif cmd in ("share", "phone"):
            self.share_to_phone()
        elif cmd == "friends":
            self.open_friends()
        elif cmd == "send":
            self.send_by_name(rest.strip())
        elif cmd in ("dm", "msg", "tell"):
            hit = self.parse_dm("dm " + rest)
            if not hit:
                return self.chat.note("Usage: /dm <friend> <message>. Friends: " +
                                      (", ".join(self.link.display(k) for k in self.link.friends) or "none yet"))
            self.send_dm(*hit)
            self.chat.note(f"💬 → {self.link.display(hit[0])}: {hit[1]}")
        elif cmd in ("trick", "tricks"):
            arg = rest.strip().lower()
            if cmd == "tricks" and not arg:
                return self.chat.note("Tricks: " + ", ".join(TRICK_NAMES) + ", showoff. "
                                      "Try /trick loop, or just say \"do a backflip\".")
            self.do_trick(parse_trick(arg) or arg or None)
        elif cmd == "listen":
            arg = rest.strip()
            if arg.lower() in ("on", "off"):
                self.listen_action.setChecked(arg.lower() == "on")
            elif arg.lower() == "mics":
                self.chat.note("Microphones: " + " · ".join(listenlib.list_mics()))
            elif arg.lower().startswith("mic"):
                self.cfg["mic_device"] = arg[3:].strip()
                save_config(self.cfg)
                self.restart_listener()
                self.chat.note(f"Using mic: {self.cfg['mic_device'] or 'Windows default'}")
            else:
                self.listen_now()
        elif cmd == "mute":
            self.mute_action.setChecked(not self.mute_action.isChecked())
            self.chat.note("Muted." if self.cfg["muted"] else "Unmuted.")
        elif self.skill_mgr.plugins.command(cmd):
            self.run_plugin(*self.skill_mgr.plugins.command(cmd), rest.strip())
        else:
            self.chat.note(f"Unknown command /{cmd}. Try /help")

    # ---------------------------------------------------------------- alerts
    def alert(self, text, secs=20):
        self.ding()
        self.effect("zap")
        self.speak(text)
        if not self.task_active and self.state not in ("drag", "fall", "crash"):
            self.set_state("alert")
        self.alert_ticks = int(secs * 30)
        if self.chat.isVisible():
            self.chat.add(self.cfg["name"], "🔔 " + text, "#ffd84a")
        else:
            self.bubble.show_text("🔔 " + text, secs)
            self.bubble.place_over(self, self.area())

    # ---------------------------------------------------------------- windows notifications
    def set_notifications(self, on):
        self.cfg["notifications"] = bool(on)
        save_config(self.cfg)

    def notify_ignored(self, name, app_id):
        ign = [i.lower() for i in self.cfg.get("notify_ignore") or []]
        return any(i and (i in name.lower() or i in app_id.lower()) for i in ign)

    def on_notification(self, app_id, name, title, body):
        if self.apps:
            name = friendly_app_name(app_id, self.apps)   # real Start-menu name, even if apps loaded late
        if not self.cfg.get("notifications", True) or self.notify_ignored(name, app_id):
            return
        self.notes = (self.notes + [(time.time(), name, title, body)])[-20:]
        if self.hold(name):
            return
        if title.strip().lower() == name.strip().lower() and body:
            title, body = body, ""                    # some apps put their own name as the title
        short = body if len(body) <= 160 else body[:157] + "…"
        text = f"📨 {name}: {title}" + (f"\n{short}" if short else "")
        if self.chat.isVisible():
            self.chat.add(name, f"📨 {title}" + (f" — {short}" if short else ""), "#9be29b")
        else:
            self.bubble.show_text(text, 12)
            self.bubble.place_over(self, self.area())
        if not self.task_active and self.state in ("idle", "walk", "sit", "wave"):
            self.set_state("alert")
            self.alert_ticks = 6 * 30                 # a quick hop and antenna flash
        quiet = self.cfg.get("muted") or (self.media and self.media.get("mode"))
        if self.cfg.get("notify_speak", True) and not quiet:
            said = f"{name} says: {title}."
            if self.cfg.get("notify_read_body", True) and body:
                said += " " + (body if len(body) <= 200 else body[:200])
            self.speak(said)

    def ignore_apps_dialog(self):
        dlg = IgnoreAppsDialog(self.apps, list(self.cfg.get("notify_ignore") or []))
        themes.track(dlg)
        dlg.saved.connect(self.set_notify_ignore)
        self._ignore_dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def set_notify_ignore(self, names):
        self.cfg["notify_ignore"] = names
        save_config(self.cfg)
        self.say(f"Okay, ignoring notifications from {', '.join(names)}." if names
                 else "Okay, I'll pass on notifications from every app.", 5)

    def notify_command(self, cmd, arg):
        verb, _, what = arg.partition(" ")
        verb, what = verb.lower(), what.strip()
        if cmd == "notifications" and not arg or verb in ("list", "recent"):
            if not self.notes:
                return self.chat.note("No notifications since I started.")
            return self.chat.note("Recent notifications:\n" + "\n".join(
                f"{datetime.fromtimestamp(t):%I:%M %p} {n}: {ti}" + (f" — {b[:80]}" if b else "")
                for t, n, ti, b in self.notes[-10:]))
        if verb in ("apps", "pick", "choose") or (verb == "ignore" and not what):
            return self.ignore_apps_dialog()
        if verb in ("on", "off"):
            self.notify_action.setChecked(verb == "on")
            return self.chat.note(f"Notifications {verb}.")
        ign = list(self.cfg.get("notify_ignore") or [])
        if verb == "ignore" and what:
            if what.lower() not in [i.lower() for i in ign]:
                ign.append(what)
            self.cfg["notify_ignore"] = ign
            save_config(self.cfg)
            return self.chat.note(f"I'll ignore notifications from {what}. Ignoring: {', '.join(ign)}")
        if verb == "unignore" and what:
            self.cfg["notify_ignore"] = [i for i in ign if i.lower() != what.lower()]
            save_config(self.cfg)
            return self.chat.note(f"Okay, {what} gets through again.")
        state = "on" if self.cfg.get("notifications", True) else "off"
        self.chat.note(f"Notifications are {state}. Ignoring: {', '.join(ign) or 'nothing'}. "
                       "Use /notify on|off, /notify ignore <app>, /notify unignore <app>, /notifications")

    # ---------------------------------------------------------------- home assistant + email
    def apply_connections(self):
        c = self.cfg
        self.ha.allow_unlock = bool(c.get("ha_allow_unlock"))
        token = get_secret("ha_token") if c.get("ha_enabled") else ""
        if c.get("ha_enabled") and c.get("ha_url") and token:
            self.ha.configure(c["ha_url"], token, bool(c.get("ha_events", True)))
        else:
            self.ha.stop()
            self.ha.url = self.ha.token = ""
        pw = get_secret("email_password") if c.get("email_enabled") else ""
        if c.get("email_enabled") and c.get("email_server") and c.get("email_user") and pw:
            self.mail.configure(c["email_server"], c.get("email_port", 993), c["email_user"], pw,
                                c.get("email_minutes", 5) if c.get("email_announce", True) else 0)
        else:
            self.mail.stop()
            self.mail.server = self.mail.password = ""

    def send_by_name(self, who):
        fid = self.find_friend(who)
        if who.strip() and not fid:
            return self.say(f"I don't have a bot friend called {who.strip()}. Right-click me → Menu → Friends → Bot friends…", 5)
        self.send_files_dialog(fid)

    def share_to_phone(self):
        self._share_dlg = ShareSetupDialog(self.cfg, list(self.reminders))
        themes.track(self._share_dlg)
        themes.bring_to_front(self._share_dlg)

    def open_connections(self):
        if self.connections_win and self.connections_win.isVisible():
            return themes.bring_to_front(self.connections_win)
        from skills import SkillContext
        self.connections_win = ConnectionsWindow(self.cfg, telegram=self.telegram_info(), discord=self.discord_info(), plugins=[(s, SkillContext(self.skill_mgr, s, auto=True)) for s in self.skill_mgr.skills
                                                                    if s.settings and self.skill_mgr.enabled(s)])
        themes.track(self.connections_win)
        self.connections_win.saved.connect(self.save_connections)
        themes.bring_to_front(self.connections_win)

    def save_connections(self, vals):
        self.cfg.update(vals)
        save_config(self.cfg)
        self.apply_connections()
        self.apply_telegram()
        self.apply_discord()
        bits = [n for n, on in (("Home Assistant", self.ha.ready()), ("email", self.mail.ready()),
                                ("Telegram", bool(self.cfg.get("telegram_enabled") and self.tg.token)),
                                ("Discord", bool(self.cfg.get("discord_enabled") and self.dc.token))) if on]
        self.say("Connected to " + " and ".join(bits) + "!" if bits else "Connections saved.", 4)

    def on_skill_reply(self, reply, text, voice):
        if reply is None:                                  # no skill wanted it after all: chat / apps / AI
            return self.on_user_message(text, voice, skip_ha=True, skip_skills=True)
        if not self.task_active and self.state in ("idle", "walk", "sit"):
            self.set_state("alert")
            self.alert_ticks = 20
        self.say(reply, max(5, min(30, len(reply) / 14)))

    def open_skills(self):
        self.open_menu("skills")

    def set_skill(self, key, on):
        off = set(self.cfg.get("skills_disabled") or [])
        (off.discard if on else off.add)(key)
        self.cfg["skills_disabled"] = sorted(off)
        save_config(self.cfg)
        sk = next((s for s in self.skill_mgr.skills if s.key == key), None)
        if on and sk:
            threading.Thread(target=self.skill_mgr.plugins.start, args=(sk,), daemon=True).start()
        else:
            self.skill_mgr.plugins.stop(key)

    def set_phone_skill(self, key, on):
        mine = set(self.phone_skills())
        (mine.add if on else mine.discard)(key)
        self.cfg["phone_skills"] = sorted(mine)
        save_config(self.cfg)

    def on_ha_status(self, ok, msg):
        print("home assistant:", msg)
        if not ok and "rejected" in msg:
            self.say(msg + " Right-click me → Menu → Settings → Connections… to fix it.", 8)

    def ha_command(self, text, voice, forced=False):
        def work():
            try:
                reply = self.ha.handle(text)
            except Exception as e:
                reply = f"Home Assistant didn't answer: {e}"
            if reply is None and forced:
                reply = "I couldn't find a device matching that."
            self.bridge.ha_reply.emit(reply, text, voice)
        threading.Thread(target=work, daemon=True).start()

    def on_ha_reply(self, reply, text, voice):
        if reply is None:                                  # not about a device: chat / apps as usual
            return self.on_user_message(text, voice, skip_ha=True)
        if not self.task_active and self.state in ("idle", "walk", "sit", "talk"):
            self.set_state("alert")
            self.alert_ticks = 30                          # quick antenna blink: done!
        self.skill_mgr.plugins.action(kind="ha", text=text, reply=reply, source="voice" if voice else "chat")
        self.say("🏠 " + reply, 5)

    def on_new_mail(self, items):
        if not items or not self.cfg.get("email_announce", True):
            return
        if self.quiet:
            for frm, _ in items:
                self.hold(f"email ({frm})")
            return
        if len(items) == 1:
            frm, subj = items[0]
            text, spoken = f"📧 New email from {frm}:\n{subj}", f"New email from {frm}. {subj}"
        else:
            text = f"📧 {len(items)} new emails:\n" + "\n".join(f"• {f}: {s[:60]}" for f, s in items)
            spoken = f"{len(items)} new emails, from " + ", ".join(dict.fromkeys(f for f, _ in items))
        if self.chat.isVisible():
            self.chat.add(self.cfg["name"], text, "#9be29b")
        else:
            self.bubble.show_text(text, 12)
            self.bubble.place_over(self, self.area())
        if not self.task_active and self.state in ("idle", "walk", "sit", "wave"):
            self.set_state("alert")
            self.alert_ticks = 6 * 30
        if not (self.cfg.get("muted") or (self.media and self.media.get("mode"))):
            self.speak(spoken)

    def on_mail_summary(self, count, items):
        if not count:
            return self.say(random.choice(["No unread email. Inbox zero, baby!", "Nothing new. Your inbox is spotless.",
                                           "Zero unread. Suspiciously quiet…"]), 5)
        lines = "\n".join(f"• {f}: {s[:70]}" for f, s in items[:5])
        self.say(f"You have {count} unread email{'s' if count != 1 else ''}. Latest:\n{lines}", 15, voice=False)
        self.speak(f"You have {count} unread. Latest from " + ", ".join(dict.fromkeys(f for f, _ in items[:3])) + ".")

    def on_external_alert(self, text, ai):
        if ai and not self.busy and not self.task_active:
            self.ding()
            self.set_state("alert")
            self.alert_ticks = 600
            self.ask_one_liner(
                f"Announce this alert to the user in one short, in-character sentence. "
                f"Keep all the important facts. Alert: {text}",
                fallback="🔔 " + text, secs=20)
        else:
            self.alert(text)

    # ---------------------------------------------------------------- reminders
    def load_reminders(self):
        self._reminders_ok = True
        try:
            return json.loads(REMINDERS_PATH.read_text(encoding="utf-8"))
        except Exception:
            self._reminders_ok = False
            return []

    def write_reminders(self):
        tmp = REMINDERS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.reminders, indent=2), encoding="utf-8")
        os.replace(tmp, REMINDERS_PATH)

    def save_reminders(self):
        """Write atomically so a crash or restart mid-write can never wipe the list."""
        try:
            self.stamp_shared()
            self.write_reminders()
            return True
        except Exception as e:
            self.say(f"Uh oh, I couldn't save your reminders: {e}", 10)
            return False

    def add_reminder(self, when, what):
        due = parse_when(when)
        if not due:
            rem = parse_reminder(f"remind me {when} {what}")   # e.g. "/remind 5 pm call mom"
            if isinstance(rem, tuple):
                return self.add_reminder_at(*rem)
            return self.say(f"I don't understand the time '{when}'. Try 10m, 1h30m, 3:30pm or tomorrow 9am.", 6)
        self.add_reminder_at(due, what.strip() or "This is your reminder!")

    def add_reminder_at(self, due, what, repeat=None):
        r = {"due": due.timestamp(), "text": what}
        if repeat:
            r["repeat"] = repeat
        self.reminders.append(r)
        self.reminders.sort(key=lambda r: r["due"])
        if not self.save_reminders():
            return
        self.skill_mgr.plugins.action(kind="reminder", what=what, due=r["due"], repeat=repeat, source=getattr(self, "asked_by", "chat"))
        clock = f"{due:%I:%M %p}".lstrip("0")
        if repeat:
            first = "today" if due.date() == datetime.now().date() else (
                "tomorrow" if (due.date() - datetime.now().date()).days == 1 else f"{due:%a %b %d}")
            return self.say_logged(f"Got it! I'll remind you {describe_repeat(repeat)} at {clock}: {what}. "
                                   f"First one is {first}.", 7)
        when = clock
        if due.date() != datetime.now().date():
            when = f"{'tomorrow' if (due.date() - datetime.now().date()).days == 1 else f'{due:%a %b %d}'} at {when}"
        self.say_logged(f"Got it! I'll remind you {'at ' if when == clock else ''}{when}: {what}", 6)

    def check_reminders(self):
        now = time.time()
        self.check_idle_dismiss(now)
        due = [r for r in self.reminders if r["due"] <= now]
        if not due:
            return
        keep = [r for r in self.reminders if r["due"] > now]
        for r in due:
            if r.get("repeat"):     # daily / weekday / weekly: roll on to the next one
                nxt = next_due(datetime.fromtimestamp(r["due"]), r["repeat"], datetime.fromtimestamp(now))
                keep.append({**r, "due": nxt.timestamp()})
        self.reminders = sorted(keep, key=lambda r: r["due"])
        self.save_reminders()
        items = []
        for r in due:
            late = now - r["due"]
            note = f"Missed while I was off. It was due {datetime.fromtimestamp(r['due']):%a %I:%M %p}" if late > 120 else ""
            items.append((r["text"], note))
        self.show_reminder(items)

    # ---------------------------------------------------------------- reminder pop-up
    def check_idle_dismiss(self, now):
        box = self.reminder_box
        limit = float(self.cfg.get("reminder_idle_dismiss_minutes", 30) or 0) * 60
        idle = idle_seconds()
        if self.idle_dismissed and idle < 3:            # you're back
            n = len(self.idle_dismissed)
            what = "; ".join(self.idle_dismissed[:3]) + ("…" if n > 3 else "")
            self.idle_dismissed = []
            self.say(f"Welcome back! You were away, so I put away {'a reminder' if n == 1 else f'{n} reminders'}: "
                     f"{what}", 10)
        if not (limit and box.isVisible() and box.items):
            return
        if min(now - self.box_shown_at, idle) >= limit:   # nobody's touched the PC since it popped up
            self.idle_dismissed += [t for t, _ in box.items]
            box._finish(lambda: self.leave_perch("Guess you're away. I'll tell you when you're back."))

    def show_reminder(self, items):
        box = self.reminder_box
        already_up = box.isVisible() and box.items
        if not already_up:
            self.box_shown_at = time.time()
        for text, note in items:
            box.add(text, note)
        self._last_box_items = list(box.items)
        self.ding()
        self.effect("alert")
        self.speak("Reminder! " + ". ".join(t for t, _ in items))
        if already_up:
            return
        if self.chat.isVisible():
            self.chat.close_box()
        self.bubble.hide()
        main = QApplication.primaryScreen().availableGeometry()
        box.pop_up(main)
        if self.dragging:
            return                                         # he'll stay in your hand; the box is up anyway
        self.abort_task()                                  # a reminder beats whatever he was doing
        self.task_active = True
        self.task_id += 1
        self.crash = None
        self.perch_dx = random.uniform(0.25, 0.75)
        tx, ty = self.perch_spot()
        s = self.scale
        far = math.hypot(tx - self.fx, ty - self.fy) > 300
        self.say(random.choice(["Reminder incoming!", "Hold on, I've got something for you!",
                                "Don't forget this one!", "Special delivery!"]), 2.5, voice=False)

        def arrive():
            self.set_state("perch")
            self.spawn("dust", 6)
            self.raise_()

        if far:   # take off, cruise over, drop onto the card
            self.fly_to(self.fx, self.fy - 30 * s, lambda: self.fly_to(
                tx, ty - 40 * s, lambda: self.fly_to(tx, ty, arrive, 10), 26))
        else:
            self.fly_to(tx, ty - 25 * s, lambda: self.fly_to(tx, ty, arrive, 10))
        QTimer.singleShot(300, self.raise_)

    def perch_spot(self):
        box = self.reminder_box
        x = box.x() + box.width() * self.perch_dx - self.width() / 2
        y = box.y() - self.height() + PAD_BOT * self.scale + 3     # feet on the card's top edge
        return x, y

    def perch_tick(self):
        self.fx, self.fy = self.perch_spot()
        if self.state == "perch":
            self.move(int(self.fx), int(self.fy))

    def leave_perch(self, line):
        if not (self.task_active and self.state in ("perch", "fly", "hover")):
            self.say(line, 4)
            return
        self.abort_task()
        self.task_active = True
        self.task_id += 1
        self.say(line, 4)

        def landed():
            self.task_active = False
        self.land_softly(landed)          # rocket boots back down to the taskbar

    def on_reminder_done(self):
        self.earn_xp("reminder")
        self.did("reminder")
        self.effect("sparkle")
        self.leave_perch(random.choice(["Nice work!", "Checked off! Proud of you.", "Another one bites the dust.",
                                        "Mission accomplished!"]))

    def on_reminder_snooze(self, minutes):
        due = datetime.fromtimestamp(time.time() + minutes * 60)
        for text, _ in self.reminder_box_last_items():
            self.reminders.append({"due": due.timestamp(), "text": text})
        self.reminders.sort(key=lambda r: r["due"])
        self.save_reminders()
        self.leave_perch(f"Okay, I'll bug you again in {minutes} minutes.")

    def reminder_box_last_items(self):
        return self._last_box_items

    def reminder_dialog(self):
        when, ok = QInputDialog.getText(None, "Reminder", "When? (10m, 1h30m, 3:30pm, tomorrow 9am)")
        if not ok or not when.strip():
            return
        what, ok = QInputDialog.getText(None, "Reminder", "Remind you to…")
        if ok and what.strip():
            self.add_reminder(when, what)

    def list_reminders(self):
        if not self.reminders:
            return self.say("No reminders set.", 5)
        self.reminders.sort(key=lambda r: r["due"])
        lines = []
        for i, r in enumerate(self.reminders, 1):
            d = datetime.fromtimestamp(r["due"])
            if r.get("repeat"):
                lines.append(f"{i}. {describe_repeat(r['repeat'])} {d:%I:%M %p} – {r['text']} (next {d:%a})")
            else:
                lines.append(f"{i}. {d:%a %I:%M %p} – {r['text']}")
        text = "Reminders:\n" + "\n".join(lines) + "\n(/forget N to delete one)"
        if self.chat.isVisible():
            self.chat.note(text)
        else:
            self.say(text, 15)

    def forget_reminder(self, arg):
        self.reminders.sort(key=lambda r: r["due"])
        if not arg:
            return self.say("Which one? Type /reminders to see the numbers, then /forget 2", 6)
        if arg.isdigit() and 1 <= int(arg) <= len(self.reminders):
            r = self.reminders.pop(int(arg) - 1)
        else:
            hits = [r for r in self.reminders if arg.lower() in r["text"].lower()]
            if len(hits) != 1:
                return self.say(f"I couldn't pick one reminder from '{arg}'. Try /reminders then /forget <number>.", 6)
            r = hits[0]
            self.reminders.remove(r)
        if self.save_reminders():
            self.say(f"Deleted: {r['text']}" + (f" ({describe_repeat(r['repeat'])})" if r.get("repeat") else ""), 5)

    # ---------------------------------------------------------------- background chatter / health
    def schedule_chatter(self):
        for timer, key in ((self.chatter_timer, "chatter_minutes"),
                           (self.convo_timer, "conversation_minutes"),
                           (self.hop_timer, "screen_hop_minutes"),
                           (self.trick_timer, "trick_minutes")):
            timer.stop()
            mins = float(self.cfg.get(key) or 0)
            if mins > 0 and not self.cfg.get("muted"):
                timer.start(int(mins * random.uniform(0.6, 1.4) * 60_000))

    # ---------------------------------------------------------------- random conversations
    def auto_conversation(self):
        if not self.chat.isVisible() and self.state not in ("alert", "drag", "crash", "popcorn") and not self.task_active and not self.quiet:
            self.start_conversation()
        mins = float(self.cfg.get("conversation_minutes") or 0)
        if mins > 0 and not self.cfg.get("muted"):
            self.convo_timer.start(int(mins * random.uniform(0.6, 1.4) * 60_000))

    def start_conversation(self):
        if self.busy:
            return self.say("Hold that thought, I'm mid-thought already.", 4)
        prompt = convo_prompt()
        msgs = [{"role": "system", "content": self.system_prompt()},
                {"role": "user", "content": prompt}]
        name = self.cfg["name"]
        buf = []
        in_chat = self.chat.isVisible()
        if in_chat:
            self.chat.add(name, "")
        else:
            self.set_state("alert")
            self.alert_ticks = 45  # a little hop to get attention

        def tok(t):
            buf.append(t)
            if in_chat:
                self.chat.add_stream(t)
            else:
                self.bubble.show_text("".join(buf).strip(), 0)
                self.bubble.place_over(self, self.area())

        def done(text):
            text = text.strip()
            if not text:
                return
            # kept in the open tab, so your reply continues this conversation
            if in_chat:
                self.chat.end_stream()
            else:
                self.chat.add(name, text)
                self.pending_convo = True
            self.speak(text)
            if not in_chat:
                self.bubble.show_text(text + "\n\n(click to answer)", 60)
                self.bubble.place_over(self, self.area())

        self.run_ai(msgs, on_token=tok, on_done=done,
                    on_fail=lambda err: self.chat.note(err) if in_chat else None,
                    temperature=self.cfg.get("creativity", 1.1),
                    model=self.cfg.get("conversation_model") if self.cfg["provider"] == "ollama" else None)

    def on_bubble_click(self):
        if self.pending_convo:
            self.pending_convo = False
            if not self.chat.isVisible():
                self.toggle_chat()

    def chatter(self):
        if not self.chat.isVisible() and self.state not in ("alert", "drag", "crash", "popcorn") and not self.task_active and not self.quiet:
            self.ask_one_liner(random.choice([
                "Make a short, funny remark about life on the taskbar.",
                "Say something encouraging to the user, who is working at their computer.",
                "Remind the user to drink water or stretch, in a playful way.",
                "Comment on the current time of day in one sentence.",
                "Share one surprising fun fact in one sentence.",
            ]))
        self.schedule_chatter()

    def greet(self):
        self.ask_one_liner("You just woke up on the taskbar. Greet the user in one short sentence.",
                           fallback=f"Hi! I'm {self.cfg['name']}. Click me to chat.", secs=7)
        if self.server is None:
            QTimer.singleShot(8000, lambda: self.say(
                f"Port {self.cfg['alert_port']} is busy, so I can't receive alerts. "
                "Is another copy of me running?", 10))

    def check_health(self):
        if self.cfg["provider"] != "ollama":
            return
        url = self.cfg["ollama_url"].rstrip("/") + "/api/tags"

        def probe():
            try:
                urllib.request.urlopen(url, timeout=5).read()
                self.bridge.health.emit(True)
            except Exception:
                self.bridge.health.emit(False)
        threading.Thread(target=probe, daemon=True).start()

    def on_health(self, ok):
        was = self.server_ok
        self.server_ok = ok
        if was is not False and not ok:
            self.alert(f"I can't reach the Ollama server at {self.cfg['ollama_url']}.", 15)
        elif was is False and ok:
            self.say("The Ollama server is back. My brain works again!", 6)


def make_wizard(cfg, first_run=True, voice=None):
    from setup_wizard import SetupWizard
    try:
        voices = voicelib.list_sapi_voices()
    except Exception:
        voices = ["Microsoft David Desktop", "Microsoft Zira Desktop"]
    voice = voice or voicelib.Voice(cfg)

    def test_voice(vals):
        voice.update({**cfg, **vals, "voice_on": True, "muted": False})
        voice.say(f"Hi! I'm {vals['name']}. How do I sound?")

    def test_ai(trial):
        out = []
        stream_chat(trial, [{"role": "system", "content": "Answer in at most eight words."},
                            {"role": "user", "content": "Say hi to your new friend!"}], out.append)
        return "".join(out).strip() or "(an empty reply)"
    return SetupWizard(cfg, draw_robot, PARTS, ALL_COLORS, (GRID_W, GRID_H), voices, PART_FILTER, test_ai=test_ai,
                       test_voice=test_voice, get_secret=get_secret, set_secret=set_secret, first_run=first_run)


def wait_for_exit(pid, secs=15):
    """Restarting: let the old copy let go of its ports first."""
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x00100000, False, int(pid))          # SYNCHRONIZE
    if h:
        k32.WaitForSingleObject(h, int(secs * 1000))
        k32.CloseHandle(h)


def main():
    args = sys.argv[1:]
    if args[:1] == ["--send"]:                     # Explorer's "Send with …": hand the files to the running bot
        import send_with_bolt
        return send_with_bolt.main(args[1:])
    if args[:1] == ["--cleanup"]:                  # the uninstaller: take back the right-click entries and autostart
        from filescan import unregister_menu
        from setup_wizard import set_start_with_windows
        unregister_menu()
        set_start_with_windows(False)
        return
    if args[:1] == ["--selftest"]:                 # packaging check: can everything load?
        out = []
        for mod in ("vosk", "faster_whisper", "ctranslate2", "onnxruntime", "av", "setup_wizard", "modeldl",
                    "send_with_bolt", "win32cred", "truststore", "qrcode", "psutil", "safety", "mail_send", "smtplib",
                    "telegram_bot", "discord_bot", "ollama_install", "pilot", "comtypes"):
            try:
                __import__(mod)
                out.append(f"ok   {mod}")
            except Exception as e:
                out.append(f"FAIL {mod}: {e}")
        try:                                       # pilot: Windows' UI Automation answers
            import pilot
            out.append("ok   pilot" if pilot.Screen().uia.GetRootElement() is not None else "FAIL pilot: no desktop")
        except Exception as e:
            out.append(f"FAIL pilot: {e}")
        try:                                       # voice ID: its sound features work (the model is downloaded later)
            import numpy as np
            import voice_id
            f = voice_id.fbank(np.sin(np.arange(16000) * 0.2) * 3000)
            out.append("ok   voice_id" if f.shape == (98, 80) else f"FAIL voice_id: {f.shape}")
        except Exception as e:
            out.append(f"FAIL voice_id: {e}")
        try:
            import secrets_store as ss
            ss.PREFIX = "BoltSelfTest:"
            ss.set_secret("probe", "ok")
            back = ss.read_secret("probe")
            ss.set_secret("probe", "")
            out.append("ok   secrets" if (back, ss.read_secret("probe")) == ("ok", "") else "FAIL secrets: didn't read back")
        except Exception as e:
            out.append(f"FAIL secrets: {e}")
        try:
            import skills
            mgr = skills.SkillManager(None, lambda *a: None)
            missing = []
            for mod in ("xml.etree.ElementTree", "sqlite3", "csv", "decimal", "concurrent.futures", "html.parser", "email.mime.text", "http.cookiejar", "zoneinfo",
                        "statistics", "uuid", "imaplib", "smtplib", "asyncio", "logging.handlers", "configparser", "fractions", "colorsys", "wave"):
                try:
                    __import__(mod)
                except Exception as e:
                    missing.append(f"{mod} ({e})")
            out.append("ok   Python's own modules for plugins" if not missing else f"FAIL plugin modules: {missing}")
            out.append(f"ok   skills: {len(mgr.skills)} loaded, errors: {mgr.errors or 'none'}")
        except Exception as e:
            out.append(f"FAIL skills: {e}")
        (DATA_DIR / "selftest.txt").write_text("\n".join(out), encoding="utf-8")
        return
    if "--after" in args:
        i = args.index("--after")
        if i + 1 < len(args):
            wait_for_exit(args[i + 1])
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Taskbar Bot")
    first = not CONFIG_PATH.exists() or "--setup" in args
    updated = "--updated" in args
    if first:
        cfg = load_config() if CONFIG_PATH.exists() else dict(DEFAULT_CONFIG)   # nothing saved until it's done
        wiz = make_wizard(cfg)
        if wiz.exec() and wiz.result_cfg:
            cfg.update(wiz.result_cfg)
        else:
            cfg["setup_done"] = True               # skipped: don't ask again every start
        save_config(cfg)
    bot = Bot(entrance=first or updated, updated=updated)  # noqa: F841
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
