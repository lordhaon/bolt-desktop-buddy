"""Home Assistant: control devices from chat / voice, read sensors, and let HA make Bolt talk.

REST API for states and service calls, WebSocket for the "bolt_say" event.
"""
import difflib
import json
import re
import threading
import time
import urllib.error
import urllib.request

from PySide6.QtCore import QObject, Signal

INTENT = re.compile(
    r"^(?:(?:hey|ok|okay)\s+\w+[,\s]+)?(?:please\s+|can you\s+|could you\s+|would you\s+)?"
    r"(?:turn|switch|toggle|set|dim|brighten|lock|unlock|open|close|activate|run|start|trigger|"
    r"what(?:'s|s| is)|is|are|how (?:warm|cold|hot|humid)|status of|check)\b", re.I)

ON_OFF_DOMAINS = ("light", "switch", "fan", "input_boolean", "media_player", "climate", "automation",
                  "group", "humidifier", "siren", "vacuum", "cover", "script", "scene")
FILLER = re.compile(r"\b(?:the|my|a|an|please|in|of|for me|now|right now)\b", re.I)


def norm(s):
    s = re.sub(r"[_\-.]", " ", s.lower())
    s = FILLER.sub(" ", s)
    s = re.sub(r"[^a-z0-9% ]", " ", s)
    return " ".join(s.split())


def singular(s):
    return " ".join(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in s.split())


class HomeAssistant(QObject):
    event = Signal(str, bool)          # text, rephrase with AI
    status = Signal(bool, str)         # websocket connected?, message

    def __init__(self):
        super().__init__()
        self.url = ""
        self.token = ""
        self.listen_events = True
        self.allow_unlock = False      # unlocking doors / opening garage doors needs an explicit opt-in
        self._states, self._states_at = [], 0.0
        self._stop = threading.Event()
        self._ws_thread = None

    # ------------------------------------------------------------ setup
    def configure(self, url, token, listen_events=True):
        self.stop()
        self.url = (url or "").strip().rstrip("/")
        self.token = (token or "").strip()
        self.listen_events = listen_events
        self._states_at = 0
        if self.ready() and listen_events:
            self._stop = threading.Event()
            self._ws_thread = threading.Thread(target=self._ws_loop, daemon=True)
            self._ws_thread.start()

    def ready(self):
        return bool(self.url and self.token)

    def stop(self):
        self._stop.set()

    # ------------------------------------------------------------ REST
    def _req(self, method, path, body=None, timeout=8):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
        return json.loads(raw) if raw else None

    def test(self):
        """(ok, message) for the settings window."""
        if not self.ready():
            return False, "Enter the URL and a long-lived access token."
        try:
            msg = self._req("GET", "/api/")
            states = self.states(refresh=True)
            lights = sum(1 for s in states if s["entity_id"].startswith("light."))
            return True, f"{msg.get('message', 'Connected').rstrip('.')}. Found {len(states)} entities ({lights} lights)."
        except urllib.error.HTTPError as e:
            return False, "Token rejected (401). Make a new long-lived token." if e.code == 401 else f"HTTP {e.code}"
        except Exception as e:
            return False, f"Can't reach Home Assistant: {e}"

    def states(self, refresh=False):
        if refresh or time.time() - self._states_at > 30:
            self._states = self._req("GET", "/api/states") or []
            self._states_at = time.time()
        return self._states

    def call(self, domain, service, data):
        self._req("POST", f"/api/services/{domain}/{service}", data)
        self._states_at = 0

    # ------------------------------------------------------------ matching
    def find(self, name, domains=None, min_score=0.62):
        q = singular(norm(name))
        if not q:
            return None
        best, best_score = None, 0.0
        for st in self.states():
            eid = st["entity_id"]
            dom, obj = eid.split(".", 1)
            if domains and dom not in domains:
                continue
            fname = st.get("attributes", {}).get("friendly_name") or obj
            for cand in (singular(norm(fname)), singular(norm(obj))):
                if not cand:
                    continue
                score = difflib.SequenceMatcher(None, q, cand).ratio()
                qw, cw = set(q.split()), set(cand.split())
                if qw and qw <= cw:
                    score = max(score, 0.8 + 0.2 * len(qw) / len(cw))
                elif cw and cw <= qw:
                    score = max(score, 0.75 + 0.2 * len(cw) / len(qw))
                if domains and dom == domains[0]:
                    score += 0.02                    # prefer the most likely kind of thing
                if score > best_score:
                    best, best_score = st, score
        return best if best_score >= min_score else None

    @staticmethod
    def name_of(st):
        return st.get("attributes", {}).get("friendly_name") or st["entity_id"]

    def describe(self, st):
        a, dom, state = st.get("attributes", {}), st["entity_id"].split(".")[0], st["state"]
        name = self.name_of(st)
        if state in ("unavailable", "unknown"):
            return f"{name} is {state}."
        if dom == "light" and state == "on" and a.get("brightness") is not None:
            return f"{name} is on at {round(a['brightness'] / 2.55)}%."
        if dom == "climate":
            cur, tgt = a.get("current_temperature"), a.get("temperature")
            bits = [f"{name} is {state}"]
            if cur is not None:
                bits.append(f"it's {cur}° in there")
            if tgt is not None:
                bits.append(f"set to {tgt}°")
            return ", ".join(bits) + "."
        if dom == "cover" and a.get("current_position") is not None:
            return f"{name} is {state} ({a['current_position']}% open)."
        if dom == "media_player" and state == "playing" and a.get("media_title"):
            return f"{name} is playing {a['media_title']}."
        unit = a.get("unit_of_measurement", "")
        if dom == "binary_sensor":
            state = {"on": "detecting something" if "motion" in a.get("device_class", "") else "on"}.get(state, state)
        return f"{name} is {state}{(' ' + unit) if unit and unit != '%' else unit}."

    # ------------------------------------------------------------ commands
    def handle(self, text):
        """Do what the sentence asks. Returns a reply, or None if it isn't about a known device."""
        t = re.sub(r"^(?:(?:hey|ok|okay)\s+\w+[,\s]+)?(?:please\s+|can you\s+|could you\s+|would you\s+)?", "",
                   text.strip().rstrip(".!?"), flags=re.I)
        tl = t.lower()

        m = re.match(r"(?:turn|switch)\s+(on|off)\s+(.+)$", tl) or re.match(r"(?:turn|switch)\s+(.+?)\s+(on|off)$", tl)
        if m:
            if m.group(1) in ("on", "off"):          # "turn off the lamp"
                on, what = m.group(1) == "on", m.group(2)
            else:                                    # "turn the lamp off"
                on, what = m.group(2) == "on", m.group(1)
            if re.fullmatch(r"(?:all\s+(?:of\s+)?(?:the\s+)?|every\s+)lights?", what.strip()):
                self.call("light", "turn_on" if on else "turn_off", {"entity_id": "all"})
                return f"All lights {'on' if on else 'off'}!"
            st = self.find(what, ON_OFF_DOMAINS)
            if not st:
                return None
            self.call("homeassistant", "turn_on" if on else "turn_off", {"entity_id": st["entity_id"]})
            return f"{self.name_of(st)}: {'on' if on else 'off'}!"

        m = re.match(r"toggle\s+(.+)$", tl)
        if m:
            st = self.find(m.group(1), ON_OFF_DOMAINS)
            if not st:
                return None
            self.call("homeassistant", "toggle", {"entity_id": st["entity_id"]})
            return f"Toggled {self.name_of(st)}."

        m = re.match(r"(?:set|dim|turn)\s+(.+?)\s+(?:to|at)\s+(\d+(?:\.\d+)?)\s*(%|percent|degrees?|°)?$", tl)
        d = None if m else re.match(r"(dim|brighten)\s+(.+)$", tl)
        if d:
            st = self.find(d.group(2), ("light",))
            if not st:
                return None
            step = -25 if d.group(1) == "dim" else 25
            self.call("light", "turn_on", {"entity_id": st["entity_id"], "brightness_step_pct": step})
            return f"{'Dimmed' if step < 0 else 'Brightened'} {self.name_of(st)}."
        if m:
            what, val = m.group(1), float(m.group(2))
            st = self.find(what, ("light", "climate", "cover", "fan", "media_player", "input_number", "number"))
            if not st:
                return None
            dom, eid = st["entity_id"].split(".")[0], st["entity_id"]
            if dom == "light":
                self.call("light", "turn_on", {"entity_id": eid, "brightness_pct": max(0, min(100, int(val)))})
                return f"{self.name_of(st)} set to {int(val)}%."
            if dom == "climate":
                self.call("climate", "set_temperature", {"entity_id": eid, "temperature": val})
                return f"{self.name_of(st)} set to {val:g}°."
            if dom == "cover":
                self.call("cover", "set_cover_position", {"entity_id": eid, "position": int(val)})
                return f"{self.name_of(st)} moving to {int(val)}%."
            if dom == "fan":
                self.call("fan", "set_percentage", {"entity_id": eid, "percentage": int(val)})
                return f"{self.name_of(st)} at {int(val)}%."
            if dom == "media_player":
                self.call("media_player", "volume_set", {"entity_id": eid, "volume_level": max(0, min(100, val)) / 100})
                return f"{self.name_of(st)} volume {int(val)}%."
            self.call(dom, "set_value", {"entity_id": eid, "value": val})
            return f"{self.name_of(st)} set to {val:g}."

        m = re.match(r"(lock|unlock)\s+(.+)$", tl)
        if m:
            st = self.find(m.group(2), ("lock",))
            if not st:
                return None
            if m.group(1) == "unlock" and not self.allow_unlock:
                return (f"For safety I won't unlock {self.name_of(st)}. Turn on \"Allow unlocking doors\" "
                        "in Connections if you really want that.")
            self.call("lock", m.group(1), {"entity_id": st["entity_id"]})
            return f"{self.name_of(st)}: {m.group(1)}ed."

        m = re.match(r"(open|close)\s+(.+)$", tl)
        if m:
            st = self.find(m.group(2), ("cover",), min_score=0.7)   # otherwise it's "open spotify"
            if not st:
                return None
            if (m.group(1) == "open" and not self.allow_unlock
                    and st.get("attributes", {}).get("device_class") in ("garage", "door", "gate")):
                return (f"For safety I won't open {self.name_of(st)}. Turn on \"Allow unlocking doors\" "
                        "in Connections if you really want that.")
            self.call("cover", f"{m.group(1)}_cover", {"entity_id": st["entity_id"]})
            return f"{'Opening' if m.group(1) == 'open' else 'Closing'} {self.name_of(st)}."

        m = re.match(r"(?:activate|run|start|trigger)\s+(?:scene\s+|script\s+)?(.+?)(?:\s+scene|\s+script)?$", tl)
        if m:
            st = self.find(m.group(1), ("scene", "script", "automation"), min_score=0.7)
            if not st:
                return None
            dom = st["entity_id"].split(".")[0]
            self.call(dom, "trigger" if dom == "automation" else "turn_on", {"entity_id": st["entity_id"]})
            return f"Running {self.name_of(st)}."

        m = re.match(r"(?:what(?:'s|s| is)|is|are|status of|check|how (?:warm|cold|hot|humid) is)\s+(.+?)"
                     r"(?:\s+(?:on|off|open|closed|locked|unlocked|at|right now|now))?$", tl)
        if m:
            what = re.sub(r"^(?:the\s+)?(?:status|state|temperature|temp|reading|level)\s+(?:of|in|on)\s+", "", m.group(1))
            what = re.sub(r"\b(?:outside|out there)\b", "outdoor", what)
            st = self.find(what, None, min_score=0.74)
            if not st and re.search(r"temp|warm|cold|hot", tl):
                st = self.find(what + " temperature", ("sensor", "climate", "weather"), min_score=0.7)
            if not st:
                return None
            return self.describe(st)
        return None

    # ------------------------------------------------------------ websocket: HA -> Bolt
    def _ws_loop(self):
        from websockets.sync.client import connect
        wsurl = re.sub(r"^http", "ws", self.url) + "/api/websocket"
        backoff = 5
        while not self._stop.is_set():
            try:
                with connect(wsurl, open_timeout=8, close_timeout=2) as ws:
                    json.loads(ws.recv())                                   # auth_required
                    ws.send(json.dumps({"type": "auth", "access_token": self.token}))
                    if json.loads(ws.recv()).get("type") != "auth_ok":
                        self.status.emit(False, "Home Assistant rejected the token.")
                        return
                    for i, ev in enumerate(("bolt_say", "bolt_alert"), 1):
                        ws.send(json.dumps({"id": i, "type": "subscribe_events", "event_type": ev}))
                    self.status.emit(True, "Connected to Home Assistant.")
                    backoff = 5
                    while not self._stop.is_set():
                        try:
                            msg = json.loads(ws.recv(timeout=2))
                        except TimeoutError:
                            continue
                        if msg.get("type") == "event":
                            data = msg["event"].get("data") or {}
                            text = str(data.get("text") or data.get("message") or "").strip()
                            if text:
                                self.event.emit(text, bool(data.get("ai")))
            except Exception as e:
                if self._stop.is_set():
                    return
                self.status.emit(False, f"Home Assistant connection lost ({e}); retrying.")
            self._stop.wait(backoff)
            backoff = min(backoff * 2, 120)
