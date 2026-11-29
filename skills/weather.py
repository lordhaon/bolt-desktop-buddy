"""Weather from Open-Meteo (free, no API key). Remembers the last city you asked about."""
import re
import time
import urllib.parse

from skills import get_json

NAME = "Weather"
DESCRIPTION = "Current weather and the forecast for today / tomorrow."
EXAMPLES = ["what's the weather", "weather in Chicago", "weather in Tifton Georgia", "weather 31793", "will it rain tomorrow", "how cold is it outside"]
QUESTION = re.compile(r"\b(?:weather|forecast|will it (?:rain|snow)|is it (?:going to )?(?:rain|snow)|"
                     r"(?:need|bring) an umbrella|how (?:hot|cold|warm) is it|temperature (?:in|for|today|tomorrow|outside))\b", re.I)
PATTERN = re.compile(QUESTION.pattern + r"|^.{2,60}$", re.I)       # short ones only right after "which city?" (wanted)
PRIORITY = 40
_asked = [0.0]          # when he last asked which city

WHEN = r"\b(?:today|tomorrow|tonight|right now|now|later|currently|this (?:week|weekend|morning|afternoon|evening)|the (?:week|weekend|morning|afternoon|evening))\b"
NOT_A_PLACE = re.compile(r"(?:for|in|at|on|it|here|there|me|my (?:area|city|town)|the area|town|outside|like|report|forecast|update|please|near me|around here|looking|going|be|is|the)?(?: (?:outside|here|please|like))*$", re.I)
CHATTER = re.compile(r"(?:what|how|who|why|when|where|tell|thanks?|thank|yes|yeah|no|nope|ok|okay|never|hi|hello|hey|stop|bye|goodbye|remind|open|play|show|can|could|"
                     r"do|please|cancel|nothing|forget|i|you|are|is|lol|cool|good|great|nice|set|start|find|send|add)\b", re.I)
STATES = dict(al="alabama", ak="alaska", az="arizona", ar="arkansas", ca="california", co="colorado", ct="connecticut", de="delaware",
              dc="district of columbia", fl="florida", ga="georgia", hi="hawaii", id="idaho", il="illinois", ia="iowa", ks="kansas",
              ky="kentucky", la="louisiana", me="maine", md="maryland", ma="massachusetts", mi="michigan", mn="minnesota", ms="mississippi",
              mo="missouri", mt="montana", ne="nebraska", nv="nevada", nh="new hampshire", nj="new jersey", nm="new mexico", ny="new york",
              nc="north carolina", nd="north dakota", oh="ohio", ok="oklahoma", pa="pennsylvania", ri="rhode island", sc="south carolina",
              sd="south dakota", tn="tennessee", tx="texas", ut="utah", vt="vermont", va="virginia", wa="washington", wv="west virginia",
              wi="wisconsin", wy="wyoming")
STATES["or"] = "oregon"
STATES["in"] = "indiana"

CODES = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "foggy", 48: "foggy",
         51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
         61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
         71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "rain showers", 81: "rain showers",
         82: "heavy showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorms",
         96: "thunderstorms with hail", 99: "thunderstorms with hail"}
ICONS = {0: "☀️", 1: "🌤️", 2: "⛅", 3: "☁️", 45: "🌫️", 48: "🌫️", 95: "⛈️", 96: "⛈️", 99: "⛈️"}


def _get(url):
    return get_json(url)


def _search(name, **kw):
    q = urllib.parse.urlencode({"name": name, "count": 10, "language": "en", "format": "json", **kw})
    return _get("https://geocoding-api.open-meteo.com/v1/search?" + q).get("results") or []


def in_region(r, region):
    region = STATES.get(region, region)
    return region in (r.get("admin1", "").lower(), r.get("country", "").lower(), r.get("country_code", "").lower())


def geocode(place):
    """A place: "Tifton", "Tifton, GA", "Tifton Georgia", "Tifton Georgia 31794" or a US ZIP code."""
    place = re.sub(r"\b(?:zip ?code|zip|united states|usa|u\.s\.a?\.?)(?!\w)", " ", place, flags=re.I)
    z = re.search(r"\b(\d{5})(?:-\d{4})?\b", place)
    if z:
        place = place.replace(z.group(0), " ")
    place = re.sub(r"\s+", " ", place).strip(" ,.")
    if z:
        res = _search(z.group(1), countryCode="US")
        if res and (not place or any(w in (res[0]["name"] + " " + res[0].get("admin1", "")).lower()
                                     for w in re.findall(r"[a-z]{3,}", place.lower()))):
            return res[0]
    if not place:
        return None
    name, _, region = place.partition(",")
    region = region.strip().lower().rstrip(".")
    if region:
        res = _search(name.strip())
        return next((r for r in res if in_region(r, region)), None) or (res[0] if res else None)
    words = place.split()
    abbr = len(words) > 1 and words[-1].lower() in STATES
    if not abbr:
        res = _search(place)
        if res:
            return res[0]
    for k in range(1, min(3, len(words) - 1) + 1):          # "Tifton Georgia", "Raleigh North Carolina"
        region = " ".join(words[-k:]).lower()
        r = next((r for r in _search(" ".join(words[:-k])) if in_region(r, region)), None)
        if r:
            return r
    if abbr:
        res = _search(place)
        return res[0] if res else None
    return None


def find_place(text):
    """The place a weather question names, or None for "here"."""
    t = re.sub(WHEN, " ", text, flags=re.I)
    t = re.sub(r"\b(?:for|on|at)\s+(?=in\b)", " ", t, flags=re.I)
    z = re.search(r"\b\d{5}(?:-\d{4})?\b", t)
    m = re.search(r"\b(?:in|for|at)\s+([A-Za-z0-9][A-Za-z0-9 .'\-]+(?:,\s*[A-Za-z0-9 .]+)?)", t)
    m = m or re.match(r"\s*(?:the\s+)?(?:weather|forecast)\s+([A-Za-z][A-Za-z .'\-]+(?:,\s*[A-Za-z .]+)?(?:\s\d{5})?)\s*[?.!]*\s*$", t, re.I)
    p = re.sub(r"\s+", " ", m.group(1)).strip(" ?.!,") if m else ""
    if NOT_A_PLACE.match(p) or (re.match(r"\d", p) and not re.match(r"\d{5}\b", p)):
        p = ""
    return p or (z.group(0) if z else None)


def follow_up(text):
    """An answer to "which city?": "Tifton Georgia", "zip code 31793", "I'm in Boston"."""
    t = re.sub(r"^(?:i'?m in|it'?s|try|how about|what about|in|my|the)\s+", "", text.strip().strip("?.!").strip(), flags=re.I)
    t = re.sub(r"^(?:zip ?code|zip|city)(?: is)?\s+", "", t, flags=re.I)
    if not re.fullmatch(r"\d{5}(?:-\d{4})?|[A-Za-z][A-Za-z .,'\-]+(?:\s\d{5})?", t) or len(t.split()) > 5 or len(t) > 60 or CHATTER.match(t):
        return None
    return t


def wanted(text, match, ctx):
    return bool(QUESTION.search(text)) or (time.time() - _asked[0] < 120 and follow_up(text) is not None)


def icon(code):
    if code in ICONS:
        return ICONS[code]
    return "🌨️" if 71 <= code <= 86 and code not in (80, 81, 82) else "🌧️" if code >= 51 else "🌡️"


def run(text, match, ctx):
    s = ctx.settings
    answering = not QUESTION.search(text)
    place = (follow_up(text) if answering else find_place(text)) or s.get("city")
    if not place:
        _asked[0] = time.time()
        return "Which city? You can say a city and state, or a ZIP code, and I'll remember it."
    loc = geocode(place)
    if not loc:
        if answering:
            return None                     # it wasn't a place after all
        _asked[0] = time.time()
        return f"I couldn't find a place called {place}. Try the city and state, or a ZIP code."
    _asked[0] = 0.0
    if not s.get("city"):
        s["city"] = place
        ctx.save()
    units = s.setdefault("units", "fahrenheit")
    q = urllib.parse.urlencode({
        "latitude": loc["latitude"], "longitude": loc["longitude"], "timezone": "auto", "forecast_days": 3,
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "temperature_unit": units, "wind_speed_unit": "mph" if units == "fahrenheit" else "kmh"})
    w = _get("https://api.open-meteo.com/v1/forecast?" + q)
    cur, day = w["current"], w["daily"]
    deg = "°F" if units == "fahrenheit" else "°C"
    where = loc["name"] + (", " + loc["admin1"] if loc.get("admin1") and loc["admin1"] != loc["name"] else "")
    tomorrow = bool(re.search(r"\btomorrow\b", text, re.I))
    i = 1 if tomorrow else 0
    hi, lo = round(day["temperature_2m_max"][i]), round(day["temperature_2m_min"][i])
    rain = day["precipitation_probability_max"][i] or 0
    code = day["weather_code"][i]
    if re.search(r"rain|snow|umbrella", text, re.I):
        when = "tomorrow" if tomorrow else "today"
        verdict = "Yes, probably" if rain >= 60 else "Maybe" if rain >= 30 else "Nope, probably not"
        return f"{icon(code)} {verdict}: {rain}% chance of rain or snow in {where} {when}. High {hi}{deg}."
    if tomorrow:
        return f"{icon(code)} Tomorrow in {where}: {CODES.get(code, 'mixed')}, {lo} to {hi}{deg}, {rain}% chance of rain."
    c = cur["weather_code"]
    feels = round(cur["apparent_temperature"])
    t = round(cur["temperature_2m"])
    extra = f" (feels like {feels})" if abs(feels - t) >= 3 else ""
    return (f"{icon(c)} {where}: {t}{deg}{extra}, {CODES.get(c, 'mixed')}. "
            f"Today {lo} to {hi}{deg}, {rain}% chance of rain.")
