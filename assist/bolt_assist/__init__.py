"""Bolt Assist: what the smart display shows that only the PC knows.

Bolt Assist (the display app, android/ "assist" flavor) pairs with the PC like the phone app does, over the encrypted bot
link, and gets reminders, his look and theme by syncing. This plugin answers the rest through the link's plugin calls
(PLUGINS.md, "On the phone"): no port, no web server. It only answers a device you marked as your own and ticked
"Let it use my skills" for, and only once "📱 Also works from my phone" is ticked for this plugin on the Skills page.

    phone_call("dash")                      the weather, the next events on your calendar, what's playing, your devices
    phone_call("ha",    {"entity_id"})       switch one of the devices you listed (if you allowed it)
    phone_call("media", {"key": "play"})     play/pause, next, previous on this PC (if you allowed it)
"""
import re
import threading
import time
import urllib.parse

NAME = "Bolt Assist"
DESCRIPTION = "Weather, calendar, music and Home Assistant devices for the Bolt Assist display."
EXAMPLES = []
VERSION = "1.0.0"
AUTHOR = "Bolt"
NEEDS = "2.5.0"
PHONE_KIND = "assist"
PATTERN = re.compile(r"(?!)")          # nothing to say in the chat: it only answers the display


def run(text, match, ctx):
    return None

SETTINGS = [
    {"type": "note", "label": "For the Bolt Assist display. Tick \"📱 Also works from my phone\" for it on the Skills page, and pair the "
                              "display in Bot friends (This is my own device, Let it use my skills)."},
    {"key": "city", "label": "Weather for", "placeholder": "your Weather skill's city",
     "help": "A city, \"city, state\" or ZIP. Empty: the same place as the Weather skill."},
    {"key": "devices", "type": "multiline", "label": "Home Assistant devices on the display, one per line",
     "help": "Entity ids like light.kitchen or switch.fan. Empty: the first 8 lights and switches."},
    {"key": "control", "type": "check", "label": "Let the display switch those devices", "default": False,
     "help": "Lights, switches, fans, scenes and scripts only. Locks, doors and garages are never switched from it."},
    {"key": "media", "type": "check", "label": "Let the display play, pause and skip music on this PC", "default": False},
]

SWITCHABLE = ("light", "switch", "fan", "input_boolean", "scene", "script", "media_player")
SHOWN = SWITCHABLE + ("sensor", "binary_sensor", "climate", "cover", "lock")
MEDIA_KEYS = {"play": 0xB3, "next": 0xB0, "prev": 0xB1}
_weather = {"at": 0.0, "key": "", "data": None}
_lock = threading.Lock()


def _opt(ctx, key):
    default = next((s.get("default") for s in SETTINGS if s.get("key") == key), None)
    v = ctx.settings.get(key)
    return default if v is None else v


def _get(url, timeout=8):
    from skills import get_json            # Bolt's own fetch: its certificates, its user agent
    return get_json(url, timeout=timeout)


# ------------------------------------------------------------------ weather (open-meteo, like the Weather skill)
WORDS = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Fog", 51: "Light drizzle", 53: "Drizzle",
         55: "Heavy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain", 71: "Light snow",
         73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Showers", 81: "Showers", 82: "Heavy showers", 85: "Snow showers",
         86: "Heavy snow showers", 95: "Thunderstorms", 96: "Storms with hail", 99: "Storms with hail"}


def _icon(c):
    return ("☀️" if c == 0 else "🌤️" if c == 1 else "⛅" if c == 2 else "☁️" if c == 3 else "🌫️" if c in (45, 48)
            else "⛈️" if c in (95, 96, 99) else "🌨️" if c in (71, 73, 75, 77, 85, 86) else "🌧️" if 51 <= c <= 82 else "🌡️")


def _weather_now(ctx):
    wx = ctx.settings  # this plugin's own city, else the Weather skill's
    skill_cfg = (ctx.bot.cfg.get("skills") or {}).get("weather") or {}
    place = (str(wx.get("city") or "").strip() or str(skill_cfg.get("city") or "").strip())
    units = skill_cfg.get("units") or "fahrenheit"
    if not place:
        return {"error": "Set a city: ask Bolt \"what's the weather in …\" once, or set it in this plugin's settings."}
    key = f"{place}|{units}"
    with _lock:
        if _weather["key"] == key and time.time() - _weather["at"] < 600 and _weather["data"]:
            return _weather["data"]
    try:
        import importlib
        wmod = importlib.import_module("bolt_skill_weather")
        loc = wmod.geocode(place)
    except Exception:
        loc = None
    if not loc:
        return {"error": f"I couldn't find {place}."}
    q = urllib.parse.urlencode({
        "latitude": loc["latitude"], "longitude": loc["longitude"], "timezone": "auto", "forecast_days": 4,
        "current": "temperature_2m,apparent_temperature,weather_code",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "temperature_unit": units})
    w = _get("https://api.open-meteo.com/v1/forecast?" + q)
    cur, day = w["current"], w["daily"]
    deg = "°F" if units == "fahrenheit" else "°C"
    days = []
    for i in range(min(4, len(day["time"]))):
        c = day["weather_code"][i]
        days.append({"date": day["time"][i], "icon": _icon(c), "text": WORDS.get(c, "Mixed"),
                     "hi": round(day["temperature_2m_max"][i]), "lo": round(day["temperature_2m_min"][i]),
                     "rain": day["precipitation_probability_max"][i] or 0})
    c = cur["weather_code"]
    data = {"place": loc["name"], "deg": deg, "temp": round(cur["temperature_2m"]), "feels": round(cur["apparent_temperature"]),
            "icon": _icon(c), "text": WORDS.get(c, "Mixed"), "days": days}
    with _lock:
        _weather.update(at=time.time(), key=key, data=data)
    return data


# ------------------------------------------------------------------ the rest
def _events(ctx):
    fn = getattr(ctx.bot, "events_between", None)
    if not callable(fn):
        return []
    now = time.time()
    out = []
    for e in fn(now - 1800, now + 3 * 86400)[:8]:
        out.append({"title": str(e.get("title", ""))[:80], "start": int(e.get("start", 0)), "end": int(e.get("end", 0)),
                    "all": bool(e.get("all"))})
    return out


def _media(ctx):
    m = getattr(ctx.bot, "media", None) or {}
    if not m.get("title"):
        return None
    return {"title": str(m.get("title", ""))[:100], "artist": str(m.get("artist", ""))[:80],
            "kind": m.get("mode") or "music", "app": str(m.get("app", ""))[:40]}       # only reported while it plays


def _wanted(ctx):
    return [l.strip() for l in str(ctx.settings.get("devices") or "").splitlines() if re.fullmatch(r"[a-z_]+\.[a-z0-9_]+", l.strip())]


def _devices(ctx):
    ha = ctx.bot.ha
    if not ha.ready():
        return []
    states = ha.states()
    by_id = {s["entity_id"]: s for s in states}
    wanted = _wanted(ctx)
    if wanted:
        picked = [by_id[e] for e in wanted if e in by_id and e.split(".")[0] in SHOWN][:16]
    else:
        picked = [s for s in states if s["entity_id"].split(".")[0] in ("light", "switch")][:8]
    out = []
    for s in picked:
        dom = s["entity_id"].split(".")[0]
        a = s.get("attributes", {})
        unit = a.get("unit_of_measurement", "")
        out.append({"id": s["entity_id"], "name": str(a.get("friendly_name") or s["entity_id"])[:40], "state": str(s["state"])[:30],
                    "unit": unit, "switch": dom in SWITCHABLE,
                    "kind": dom})
    return out


def phone_call(name, data, ctx):
    data = data if isinstance(data, dict) else {}
    if name == "dash":
        out = {"ok": True, "name": ctx.bot.cfg.get("name", "Bolt"), "now": int(time.time()),
               "control": bool(_opt(ctx, "control")), "media_control": bool(_opt(ctx, "media"))}
        for key, fn in (("weather", _weather_now), ("events", _events), ("media", _media), ("devices", _devices)):
            try:
                out[key] = fn(ctx)
            except Exception as e:
                out[key] = {"error": f"{type(e).__name__}: {e}"[:120]} if key == "weather" else ([] if key != "media" else None)
        return out

    if name == "ha":
        if not _opt(ctx, "control"):
            return {"ok": False, "error": "Switching devices from the display is off on the PC."}
        eid = str(data.get("entity_id") or "")
        dom = eid.split(".")[0]
        if dom not in SWITCHABLE:
            return {"ok": False, "error": "That kind of device can't be switched from the display."}
        if eid not in {d["id"] for d in _devices(ctx)}:
            return {"ok": False, "error": "That device isn't on the display's list."}
        if dom in ("scene", "script"):
            ctx.bot.ha.call(dom, "turn_on", {"entity_id": eid})
        else:
            ctx.bot.ha.call("homeassistant", "toggle", {"entity_id": eid})
        ctx.bot.skill_mgr.plugins.action(kind="ha", text=f"toggle {eid}", reply="toggled", source="phone")
        return {"ok": True}

    if name == "media":
        if not _opt(ctx, "media"):
            return {"ok": False, "error": "Music buttons on the display are off on the PC."}
        vk = MEDIA_KEYS.get(str(data.get("key")))
        if vk is None:
            return {"ok": False, "error": "unknown button"}
        import ctypes
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        return {"ok": True}

    return {"ok": False, "error": "unknown"}
