package com.boltbuddy.bolt

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.location.Geocoder
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.Locale
import kotlin.math.abs
import kotlin.math.round
import kotlin.math.roundToInt

/** The weather from Open-Meteo (free, no key): the PC's skills/weather.py, plus the phone's own rough location. */
object Weather {
    data class Spot(val lat: Double, val lon: Double, val name: String)

    private val I = RegexOption.IGNORE_CASE
    private val QUESTION = Regex("\\b(?:weather|forecast|will it (?:rain|snow)|is it (?:going to )?(?:rain|snow)|(?:need|bring) an umbrella|" +
        "how (?:hot|cold|warm) is it|temperature (?:in|for|today|tomorrow|outside))\\b", I)
    private val WHEN = Regex("\\b(?:today|tomorrow|tonight|right now|now|later|currently|this (?:week|weekend|morning|afternoon|evening)|the (?:week|weekend|morning|afternoon|evening))\\b", I)
    private val NOT_A_PLACE = Regex("(?:for|in|at|on|it|here|there|me|my (?:area|city|town)|the area|town|outside|like|report|forecast|update|please|near me|around here|looking|going|be|is|the)?(?: (?:outside|here|please|like))*", I)
    private val CHATTER = Regex("^(?:what|how|who|why|when|where|tell|thanks?|thank|yes|yeah|no|nope|ok|okay|never|hi|hello|hey|stop|bye|goodbye|remind|open|play|show|can|could|" +
        "do|please|cancel|nothing|forget|i|you|are|is|lol|cool|good|great|nice|set|start|find|send|add)\\b", I)
    private val STATES: Map<String, String> = ("al=alabama ak=alaska az=arizona ar=arkansas ca=california co=colorado ct=connecticut de=delaware dc=district_of_columbia " +
        "fl=florida ga=georgia hi=hawaii id=idaho il=illinois in=indiana ia=iowa ks=kansas ky=kentucky la=louisiana me=maine md=maryland ma=massachusetts " +
        "mi=michigan mn=minnesota ms=mississippi mo=missouri mt=montana ne=nebraska nv=nevada nh=new_hampshire nj=new_jersey nm=new_mexico ny=new_york " +
        "nc=north_carolina nd=north_dakota oh=ohio ok=oklahoma or=oregon pa=pennsylvania ri=rhode_island sc=south_carolina sd=south_dakota tn=tennessee " +
        "tx=texas ut=utah vt=vermont va=virginia wa=washington wv=west_virginia wi=wisconsin wy=wyoming")
        .split(" ").associate { it.substringBefore("=") to it.substringAfter("=").replace('_', ' ') }

    // ------------------------------------------------------------ what was asked
    fun asked(text: String) = QUESTION.containsMatchIn(text)

    /** The place a weather question names, or null for "here". */
    fun place(text: String): String? {
        val t = text.replace(WHEN, " ").replace(Regex("\\b(?:for|on|at)\\s+(?=in\\b)", I), " ")
        val zip = Regex("\\b\\d{5}(?:-\\d{4})?\\b").find(t)?.value
        val m = Regex("\\b(?:in|for|at)\\s+([A-Za-z0-9][A-Za-z0-9 .'\\-]+(?:,\\s*[A-Za-z0-9 .]+)?)").find(t)
            ?: Regex("^\\s*(?:the\\s+)?(?:weather|forecast)\\s+([A-Za-z][A-Za-z .'\\-]+(?:,\\s*[A-Za-z .]+)?(?:\\s\\d{5})?)\\s*[?.!]*\\s*$", I).find(t)
        var p = m?.groupValues?.get(1)?.replace(Regex("\\s+"), " ")?.trim(' ', '?', '.', '!', ',') ?: ""
        if (NOT_A_PLACE.matches(p) || (Regex("^\\d").containsMatchIn(p) && !Regex("^\\d{5}\\b").containsMatchIn(p))) p = ""
        return p.ifEmpty { zip }
    }

    /** An answer to "which city?": "Tifton Georgia", "zip code 31793", "I'm in Boston". */
    fun followUp(text: String): String? {
        val t = text.replace('’', '\'').trim(' ', '?', '.', '!')
            .replace(Regex("^(?:i'?m in|it'?s|try|how about|what about|in|my|the)\\s+", I), "")
            .replace(Regex("^(?:zip ?code|zip|city)(?: is)?\\s+", I), "")
        val ok = Regex("\\d{5}(?:-\\d{4})?|[A-Za-z][A-Za-z .,'\\-]+(?:\\s\\d{5})?").matches(t) && t.split(Regex("\\s+")).size <= 5 && t.length <= 60
        return if (ok && !CHATTER.containsMatchIn(t)) t else null
    }

    // ------------------------------------------------------------ finding a place (blocking)
    private fun get(url: String): JSONObject {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 8000; c.readTimeout = 10000
        try { return JSONObject(c.inputStream.bufferedReader().use { it.readText() }) } finally { c.disconnect() }
    }

    private fun search(name: String, us: Boolean = false): List<JSONObject> {
        val a = get("https://geocoding-api.open-meteo.com/v1/search?name=" + URLEncoder.encode(name, "UTF-8") +
            "&count=10&language=en&format=json" + if (us) "&countryCode=US" else "").optJSONArray("results") ?: return emptyList()
        return List(a.length()) { a.getJSONObject(it) }
    }

    private fun inRegion(r: JSONObject, region: String): Boolean {
        val x = STATES[region] ?: region
        return x == r.optString("admin1").lowercase() || x == r.optString("country").lowercase() || x == r.optString("country_code").lowercase()
    }

    private fun spot(r: JSONObject): Spot {
        val state = r.optString("admin1")
        return Spot(r.getDouble("latitude"), r.getDouble("longitude"), r.getString("name") + if (state.isNotEmpty() && state != r.getString("name")) ", $state" else "")
    }

    /** "Tifton", "Tifton, GA", "Tifton Georgia", "Tifton Georgia 31794" or a US ZIP code. Throws if it can't look. */
    fun geocode(text: String): Spot? {
        var p = text.replace(Regex("\\b(?:zip ?code|zip|united states|usa|u\\.s\\.a?\\.?)(?!\\w)", I), " ")
        val zip = Regex("\\b(\\d{5})(?:-\\d{4})?\\b").find(p)
        if (zip != null) p = p.replace(zip.value, " ")
        p = p.replace(Regex("\\s+"), " ").trim(' ', ',', '.')
        if (zip != null) search(zip.groupValues[1], us = true).firstOrNull()?.let { r ->
            val full = (r.optString("name") + " " + r.optString("admin1")).lowercase()
            if (p.isEmpty() || Regex("[a-z]{3,}").findAll(p.lowercase()).any { it.value in full }) return spot(r)
        }
        if (p.isEmpty()) return null
        if ("," in p) {
            val region = p.substringAfter(",").trim().lowercase().trimEnd('.')
            val res = search(p.substringBefore(",").trim())
            return (res.firstOrNull { inRegion(it, region) } ?: res.firstOrNull())?.let { spot(it) }
        }
        val words = p.split(" ")
        val abbr = words.size > 1 && words.last().lowercase() in STATES
        if (!abbr) search(p).firstOrNull()?.let { return spot(it) }
        for (k in 1..minOf(3, words.size - 1)) {                     // "Tifton Georgia", "Raleigh North Carolina"
            val region = words.takeLast(k).joinToString(" ").lowercase()
            search(words.dropLast(k).joinToString(" ")).firstOrNull { inRegion(it, region) }?.let { return spot(it) }
        }
        return if (abbr) search(p).firstOrNull()?.let { spot(it) } else null
    }

    // ------------------------------------------------------------ the forecast (blocking)
    private fun words(c: Int) = when (c) {
        0 -> "clear"; 1 -> "mostly clear"; 2 -> "partly cloudy"; 3 -> "overcast"; 45, 48 -> "foggy"; 51 -> "light drizzle"; 53 -> "drizzle"; 55 -> "heavy drizzle"
        56, 57 -> "freezing drizzle"; 61 -> "light rain"; 63 -> "rain"; 65 -> "heavy rain"; 66, 67 -> "freezing rain"; 71 -> "light snow"; 73 -> "snow"; 75 -> "heavy snow"
        77 -> "snow grains"; 80, 81 -> "rain showers"; 82 -> "heavy showers"; 85 -> "snow showers"; 86 -> "heavy snow showers"; 95 -> "thunderstorms"
        96, 99 -> "thunderstorms with hail"; else -> "mixed"
    }

    private fun icon(c: Int) = when (c) {
        0 -> "☀️"; 1 -> "🌤️"; 2 -> "⛅"; 3 -> "☁️"; 45, 48 -> "🌫️"; 95, 96, 99 -> "⛈️"; in 71..77, 85, 86 -> "🌨️"; in 51..82 -> "🌧️"; else -> "🌡️"
    }

    /** Fahrenheit where it's used, Celsius elsewhere (the phone's region). */
    private fun fahrenheit() = Locale.getDefault().country in listOf("US", "BS", "BZ", "KY", "PW", "LR", "")

    fun forecast(text: String, at: Spot): String {
        val f = fahrenheit()
        val w = get("https://api.open-meteo.com/v1/forecast?latitude=${at.lat}&longitude=${at.lon}&timezone=auto&forecast_days=3" +
            "&current=temperature_2m,apparent_temperature,weather_code&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max" +
            "&temperature_unit=" + if (f) "fahrenheit" else "celsius")
        return describe(text, at.name, w, if (f) "°F" else "°C")
    }

    fun describe(text: String, where: String, w: JSONObject, deg: String): String {
        val cur = w.getJSONObject("current"); val day = w.getJSONObject("daily")
        val tomorrow = Regex("\\btomorrow\\b", I).containsMatchIn(text)
        val i = if (tomorrow) 1 else 0
        val hi = day.getJSONArray("temperature_2m_max").getDouble(i).roundToInt()
        val lo = day.getJSONArray("temperature_2m_min").getDouble(i).roundToInt()
        val rain = day.getJSONArray("precipitation_probability_max").optInt(i, 0)
        val code = day.getJSONArray("weather_code").optInt(i, -1)
        if (Regex("rain|snow|umbrella", I).containsMatchIn(text)) {
            val verdict = if (rain >= 60) "Yes, probably" else if (rain >= 30) "Maybe" else "Nope, probably not"
            return "${icon(code)} $verdict: $rain% chance of rain or snow in $where ${if (tomorrow) "tomorrow" else "today"}. High $hi$deg."
        }
        if (tomorrow) return "${icon(code)} Tomorrow in $where: ${words(code)}, $lo to $hi$deg, $rain% chance of rain."
        val c = cur.optInt("weather_code", -1)
        val t = cur.getDouble("temperature_2m").roundToInt()
        val feels = cur.getDouble("apparent_temperature").roundToInt()
        return "${icon(c)} $where: $t$deg${if (abs(feels - t) >= 3) " (feels like $feels)" else ""}, ${words(c)}. Today $lo to $hi$deg, $rain% chance of rain."
    }

    // ------------------------------------------------------------ where the phone is
    fun mayLocate(ctx: Context) = ctx.checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED

    /** Two decimals is about a kilometre: plenty for the weather. */
    fun rough(lat: Double, lon: Double) = Spot(round(lat * 100) / 100, round(lon * 100) / 100, "")

    /** Roughly where the phone is, once, on the main thread. null if it can't tell within a few seconds. */
    fun locate(act: Activity, done: (Spot?) -> Unit) = find(act) { l -> done(l?.let { rough(it.latitude, it.longitude) }) }

    /** Where the phone is, once, on the main thread. exact: a newer, closer answer. fresh: not one from before. */
    @SuppressLint("MissingPermission")
    @Suppress("DEPRECATION")
    fun find(ctx: Context, exact: Boolean = false, fresh: Boolean = false, done: (Location?) -> Unit) {
        val lm = ctx.applicationContext.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        val main = Handler(Looper.getMainLooper())
        var over = false
        var best: Location? = null
        val listeners = ArrayList<LocationListener>()
        fun finish(l: Location?) {
            if (over) return
            over = true
            main.removeCallbacksAndMessages(null)
            listeners.forEach { try { lm.removeUpdates(it) } catch (_: Exception) {} }
            done(l)
        }
        fun age(l: Location) = (SystemClock.elapsedRealtimeNanos() - l.elapsedRealtimeNanos) / 60_000_000_000L       // minutes
        try {
            val on = lm.getProviders(true)
            if (on.isEmpty()) return finish(null)
            val last = on.mapNotNull { try { lm.getLastKnownLocation(it) } catch (_: Exception) { null } }.minByOrNull { age(it) }
            if (last != null && !fresh && age(last) <= (if (exact) 2 else 20)) return finish(last)
            main.postDelayed({ finish(best ?: last?.takeIf { !exact && age(it) < 720 }) }, if (exact) 15000 else 8000)
            for (p in on) if (p != LocationManager.PASSIVE_PROVIDER) try {
                val l = object : LocationListener {
                    override fun onLocationChanged(x: Location) {
                        if (best.let { it == null || x.accuracy < it.accuracy }) best = x
                        if (!exact || x.accuracy <= 60) finish(x)
                    }
                    override fun onProviderDisabled(x: String) {}
                    override fun onProviderEnabled(x: String) {}
                    @Deprecated("older phones call it") override fun onStatusChanged(x: String?, s: Int, e: Bundle?) {}
                }
                listeners.add(l)
                if (exact) lm.requestLocationUpdates(p, 1000, 0f, l, Looper.getMainLooper()) else lm.requestSingleUpdate(p, l, Looper.getMainLooper())
            } catch (_: Exception) {}          // some sources need the exact-location permission
        } catch (_: Exception) { finish(null) }
    }

    /** Blocking: the weather where the phone is, with the town's name if Android knows it. */
    fun here(ctx: Context, text: String, at: Spot): String {
        val name = try {
            @Suppress("DEPRECATION")
            if (Geocoder.isPresent()) Geocoder(ctx).getFromLocation(at.lat, at.lon, 1)?.firstOrNull()?.let { a ->
                listOfNotNull(a.locality ?: a.subAdminArea, a.adminArea).joinToString(", ").ifEmpty { null }
            } else null
        } catch (_: Exception) { null }
        return forecast(text, at.copy(name = name ?: "Your area"))
    }
}
