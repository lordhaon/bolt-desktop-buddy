"""Weather from Open-Meteo (free, no API key). Remembers the last city you asked about."""
import re
import urllib.parse

from skills import get_json

NAME = "Weather"
DESCRIPTION = "Current weather and the forecast for today / tomorrow."
EXAMPLES = ["what's the weather", "weather in Chicago", "will it rain tomorrow", "how cold is it outside"]
PATTERN = re.compile(r"\b(?:weather|forecast|will it (?:rain|snow)|is it (?:going to )?(?:rain|snow)|"
                     r"(?:need|bring) an umbrella|how (?:hot|cold|warm) is it|temperature (?:in|for|today|tomorrow|outside))\b", re.I)
PRIORITY = 40

CODES = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "foggy", 48: "foggy",
         51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle", 57: "freezing drizzle",
         61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain",
         71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains", 80: "rain showers", 81: "rain showers",
         82: "heavy showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorms",
         96: "thunderstorms with hail", 99: "thunderstorms with hail"}
ICONS = {0: "☀️", 1: "🌤️", 2: "⛅", 3: "☁️", 45: "🌫️", 48: "🌫️", 95: "⛈️", 96: "⛈️", 99: "⛈️"}


def _get(url):
    return get_json(url)


def geocode(place):
    name, _, region = place.partition(",")
    q = urllib.parse.urlencode({"name": name.strip(), "count": 10, "language": "en", "format": "json"})
    res = _get("https://geocoding-api.open-meteo.com/v1/search?" + q).get("results") or []
    region = region.strip().lower()
    if region:
        res = [r for r in res if region in (r.get("admin1", "") + " " + r.get("country", "") + " "
                                            + r.get("country_code", "")).lower()] or res
    return res[0] if res else None


def icon(code):
    if code in ICONS:
        return ICONS[code]
    return "🌨️" if 71 <= code <= 86 and code not in (80, 81, 82) else "🌧️" if code >= 51 else "🌡️"


def run(text, match, ctx):
    s = ctx.settings
    m = re.search(r"\b(?:in|for|at)\s+([A-Za-z][A-Za-z .'\-]+(?:,\s*[A-Za-z .]+)?)", text)
    place = None
    if m:
        place = re.sub(r"\b(?:today|tomorrow|tonight|right now|now|this (?:week|weekend|morning|afternoon|evening))\b.*$",
                       "", m.group(1), flags=re.I).strip(" ?.!,")
        if place.lower() in ("the morning", "the afternoon", "the evening", "it", "here", ""):
            place = None
    place = place or s.get("city")
    if not place:
        return "Which city? Say \"weather in Boston\" once and I'll remember it."
    loc = geocode(place)
    if not loc:
        return f"I couldn't find a place called {place}."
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
    where = loc["name"]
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
        return f"{icon(code)} Tomorrow in {where}: {CODES.get(code, 'mixed')}, {lo}–{hi}{deg}, {rain}% chance of rain."
    c = cur["weather_code"]
    feels = round(cur["apparent_temperature"])
    t = round(cur["temperature_2m"])
    extra = f" (feels like {feels})" if abs(feels - t) >= 3 else ""
    return (f"{icon(c)} {where}: {t}{deg}{extra}, {CODES.get(c, 'mixed')}. "
            f"Today {lo}–{hi}{deg}, {rain}% chance of rain.")
