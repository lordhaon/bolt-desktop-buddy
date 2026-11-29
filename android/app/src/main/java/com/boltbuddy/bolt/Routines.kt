package com.boltbuddy.bolt

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationManager
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

/** One thing a routine does. k: say, weather, reminders, message (f = friend), app (v = package), pc (f = which PC, p = routine | shortcut | app | script). */
data class Step(val k: String, val v: String = "", val f: String = "", val p: String = "", val n: String = "") {
    fun json(): JSONObject = JSONObject().put("k", k).put("v", v).put("f", f).put("p", p).put("n", n)

    fun label(friend: (String) -> String): String = when (k) {
        "say" -> "💬 Say \"$v\""
        "weather" -> "🌤 Tell me the weather"
        "reminders" -> "⏰ Read today's reminders"
        "message" -> "✉ Tell ${friend(f)} \"$v\""
        "app" -> "📱 Open $n on this phone"
        "pc" -> "🖥 ${friend(f)}: " + when (p) { "routine" -> "run $v"; "script" -> "run the script $v"; else -> "open $v" }
        else -> k
    }

    companion object {
        val KINDS = listOf("say", "weather", "reminders", "message", "app", "pc")
        fun parse(o: JSONObject): Step? = Step(o.optString("k"), o.optString("v").take(1000), o.optString("f"), o.optString("p"), o.optString("n").take(80))
            .takeIf { it.k in KINDS && (it.k != "pc" || it.p in listOf("routine", "shortcut", "app", "script")) }
    }
}

/** A routine. `at`: "" (only when asked), "arrive" or "leave" (a place), "wifi", "wifioff", "bt" or "btoff" (connecting), "see" or "gone" (in range).
 *  sk: "wifi" or "bt", sig: the network's name or the device's address. days: Monday first. from/to: minutes of the day, the same = all day. */
data class Routine(val id: String, val name: String, val steps: List<Step> = emptyList(), val on: Boolean = true, val at: String = "",
                   val lat: Double = 0.0, val lon: Double = 0.0, val place: String = "", val radius: Int = 200,
                   val days: String = "1111111", val from: Int = 0, val to: Int = 0, val sk: String = "", val sig: String = "", val sigName: String = "") {
    fun json(): JSONObject = JSONObject().put("id", id).put("name", name).put("on", on).put("at", at).put("lat", lat).put("lon", lon).put("place", place)
        .put("radius", radius).put("days", days).put("from", from).put("to", to).put("sk", sk).put("sig", sig).put("sigName", sigName).put("steps", JSONArray(steps.map { it.json() }))

    val bySignal get() = at in SIGNALS
    val signalled get() = bySignal && sig.isNotEmpty()
    val placed get() = (at == "arrive" || at == "leave") && (lat != 0.0 || lon != 0.0)

    /** May it start by itself at this time? */
    fun allowed(now: Calendar): Boolean {
        val m = now.get(Calendar.HOUR_OF_DAY) * 60 + now.get(Calendar.MINUTE)
        val night = from > to                                              // "10 pm to 6 am": after midnight belongs to the day before
        val day = ((now.get(Calendar.DAY_OF_WEEK) + 5) % 7 + if (night && m < to) 6 else 0) % 7
        if (days.getOrElse(day) { '1' } != '1') return false
        return from == to || if (night) m >= from || m < to else m in from until to
    }

    companion object {
        val SIGNALS = listOf("wifi", "wifioff", "bt", "btoff", "see", "gone")

        fun parse(o: JSONObject): Routine? {
            val id = o.optString("id"); val name = o.optString("name").trim().take(40)
            if (id.isEmpty() || name.isEmpty()) return null
            val st = o.optJSONArray("steps") ?: JSONArray()
            return Routine(id, name, (0 until st.length()).mapNotNull { i -> st.optJSONObject(i)?.let { Step.parse(it) } }, o.optBoolean("on", true),
                o.optString("at").takeIf { it == "arrive" || it == "leave" || it in SIGNALS } ?: "", o.optDouble("lat", 0.0), o.optDouble("lon", 0.0), o.optString("place"),
                o.optInt("radius", 200).coerceIn(100, 2000), o.optString("days").takeIf { Regex("[01]{7}").matches(it) } ?: "1111111",
                o.optInt("from").coerceIn(0, 1439), o.optInt("to").coerceIn(0, 1439),
                o.optString("sk").takeIf { it == "wifi" || it == "bt" } ?: "", o.optString("sig").take(80), o.optString("sigName").take(80))
        }
    }
}

/** Routines on the phone: run by name, or by arriving at or leaving a place. Some steps can be sent to a PC (asking.py there). */
object Routines {
    private const val CH = "bolt_routines"
    private const val COOL_DOWN = 10 * 60_000L          // a place's edge can wobble
    private const val TRY_PC = 20 * 60_000L             // you've arrived, but the phone may not be on the Wi-Fi yet
    private val main by lazy { Handler(Looper.getMainLooper()) }

    // ------------------------------------------------------------ the list
    fun all(): List<Routine> = try {
        val a = JSONArray(Prefs.routines)
        (0 until a.length()).mapNotNull { i -> a.optJSONObject(i)?.let { Routine.parse(it) } }
    } catch (_: Exception) { emptyList() }

    fun save(list: List<Routine>) { Prefs.routines = JSONArray(list.map { it.json() }).toString() }

    fun put(r: Routine) = save(all().toMutableList().apply { val i = indexOfFirst { it.id == r.id }; if (i >= 0) set(i, r) else add(r) })

    private fun norm(s: String) = s.lowercase().replace(Regex("[\"“”'‘’.!?,:]"), "").replace(Regex("\\s+"), " ").trim()

    /** "movie time", "run my movie time routine": the routine that was asked for. */
    fun called(text: String, list: List<Routine>, bot: String): Routine? {
        val t = norm(text).removeSuffix(" " + norm(bot)).replace(Regex("^(?:hey |ok |okay )?" + Regex.escape(norm(bot)) + " "), "")
        list.firstOrNull { norm(it.name) == t }?.let { return it }
        val m = Regex("^(?:please )?(?:run|start|do|begin) (?:my |the )?(.+?)(?: routine)?$").find(t) ?: return null
        return list.firstOrNull { norm(it.name) == m.groupValues[1] }
    }

    // ------------------------------------------------------------ places
    fun mayWatch(ctx: Context): Boolean {
        fun has(p: String) = ctx.checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED
        return has(Manifest.permission.ACCESS_FINE_LOCATION) && (Build.VERSION.SDK_INT < 29 || has(Manifest.permission.ACCESS_BACKGROUND_LOCATION))
    }

    private fun intent(ctx: Context, id: String) = PendingIntent.getBroadcast(ctx, 0,
        Intent(ctx, RoutineReceiver::class.java).setData(Uri.parse("bolt:routine/$id")),
        PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)     // Android adds "arrived or left" to it

    /** Ask Android to watch the places (again: it forgets them when the phone restarts). */
    @SuppressLint("MissingPermission")
    fun arm(ctx: Context) {
        val app = ctx.applicationContext
        Signals.arm(app)
        val lm = app.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        val want = all().filter { it.on && it.placed }
        for (id in Prefs.routinesArmed.split(" ").filter { it.isNotEmpty() })
            try { lm.removeProximityAlert(intent(app, id)) } catch (_: Exception) {}
        Prefs.routinesArmed = ""
        if (want.isEmpty() || !mayWatch(app)) return
        // If you left while the phone was off, note it, or the next arrival would look like you'd never gone.
        Weather.find(app, exact = true) { here ->
            if (here != null) for (r in want) if (distance(here, r) > r.radius + 300 + here.accuracy) setInside(r.id, false)
            for (r in want) try { lm.addProximityAlert(r.lat, r.lon, r.radius.toFloat(), -1, intent(app, r.id)) } catch (_: Exception) {}
            Prefs.routinesArmed = want.joinToString(" ") { it.id }
        }
    }

    fun distance(l: Location, r: Routine): Float = FloatArray(1).also { Location.distanceBetween(l.latitude, l.longitude, r.lat, r.lon, it) }[0]

    private fun states() = try { JSONObject(Prefs.routineState) } catch (_: Exception) { JSONObject() }
    fun setInside(id: String, inside: Boolean) { Prefs.routineState = states().put(id, inside).toString() }

    /** Whether a routine should start, given what was known before. Pure, so it can be tested. */
    fun shouldRun(r: Routine, wasInside: Boolean, entering: Boolean, lastRun: Long, now: Calendar) =
        r.on && !r.bySignal && wasInside != entering && (r.at == "arrive") == entering && r.at.isNotEmpty() &&
            (now.timeInMillis - lastRun > COOL_DOWN || lastRun > now.timeInMillis) && r.allowed(now)

    /** Android says you've arrived at or left a routine's place. */
    fun crossed(ctx: Context, id: String, entering: Boolean) {
        val r = all().firstOrNull { it.id == id } ?: return
        val was = states().optBoolean(id, false)
        setInside(id, entering)
        val now = Calendar.getInstance()
        val ran = try { JSONObject(Prefs.routineRan) } catch (_: Exception) { JSONObject() }
        if (!shouldRun(r, was, entering, ran.optLong(id), now)) return
        Prefs.routineRan = ran.put(id, now.timeInMillis).toString()
        run(ctx, r, (if (entering) "arrived at " else "left ") + r.place.ifEmpty { "the place" })
    }

    // ------------------------------------------------------------ running
    fun friendName(fid: String) = BotLink.friend(fid)?.let { f -> f.nick.ifEmpty { f.host.ifEmpty { f.name } } } ?: "?"

    /** In the background. why: "arrived at Work", or "" when you asked for it. */
    fun run(ctx: Context, r: Routine, why: String) {
        val app = ctx.applicationContext
        val wake = (app.getSystemService(Context.POWER_SERVICE) as PowerManager).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "bolt:routine")
        wake.setReferenceCounted(false)
        wake.acquire(TRY_PC + 60_000)
        Thread({
            try {
                try { FriendsActivity.ensureService(app) } catch (_: Exception) {}
                for (i in 0 until 20) { if (BotLink.running) break; Thread.sleep(250) }
                val lines = ArrayList<String>()
                for (s in r.steps) if (s.k != "pc") try { phoneStep(app, r, s)?.let { lines.add(it) } } catch (_: Exception) { lines.add("\"${s.label(::friendName)}\" didn't work.") }
                val title = "📋 ${r.name}" + if (why.isEmpty()) "" else ": $why"
                val pcs = r.steps.filter { it.k == "pc" }.groupBy { it.f }
                if (lines.isNotEmpty() || why.isNotEmpty())
                    notify(app, r.id, title, (lines + if (pcs.isNotEmpty()) listOf("Asking ${pcs.keys.joinToString { friendName(it) }}…") else emptyList()).joinToString("\n").ifEmpty { "Done." })
                val out = ArrayList<String>()
                val threads = pcs.map { (fid, steps) -> Thread { val t = toPc(fid, r, steps, why); synchronized(out) { out.add(t) } }.apply { start() } }
                threads.forEach { it.join() }
                if (out.isNotEmpty()) {
                    notify(app, r.id, title, (lines + out).joinToString("\n"))
                    main.post { BoltService.instance?.say(out.joinToString(" "), 5, speak = why.isEmpty()) }
                }
            } finally { try { wake.release() } catch (_: Exception) {} }
        }, "bolt-routine").start()
    }

    /** Out loud only if the phone isn't on silent or vibrate. */
    private fun speak(app: Context, text: String): String {
        val quiet = (app.getSystemService(Context.AUDIO_SERVICE) as AudioManager).ringerMode != AudioManager.RINGER_MODE_NORMAL
        main.post { BoltService.instance?.say(text, 8, speak = !quiet) ?: if (!quiet) { Voice.init(app); Voice.say(text) } else Unit }
        return text
    }

    private fun phoneStep(app: Context, r: Routine, s: Step): String? = when (s.k) {
        "say" -> speak(app, s.v)
        "reminders" -> speak(app, today())
        "weather" -> speak(app, weather(app, r))
        "message" -> { DMs.init(app); DMs.send(s.f, s.v); "✉ Told ${friendName(s.f)}." }
        "app" -> open(app, s)
        else -> null
    }

    private fun today(): String {
        val end = Calendar.getInstance().apply { add(Calendar.DAY_OF_MONTH, 1); set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0) }.timeInMillis
        val list = Prefs.reminders().filter { it.due < end }.sortedBy { it.due }
        val f = SimpleDateFormat("h:mm a", Locale.getDefault())
        return if (list.isEmpty()) "No reminders today." else "Reminders today: " + list.joinToString(", ") { "${it.text} at ${f.format(Date(it.due))}" } + "."
    }

    private fun weather(app: Context, r: Routine): String = try {
        if (r.placed && r.at == "arrive") Weather.here(app, "weather", Weather.rough(r.lat, r.lon))
        else if (Prefs.weatherCity.isNotEmpty()) Weather.geocode(Prefs.weatherCity)?.let { Weather.forecast("weather", it) } ?: "I couldn't find ${Prefs.weatherCity}."
        else if (r.placed) Weather.here(app, "weather", Weather.rough(r.lat, r.lon))
        else "Ask me for the weather in your city once, and I'll remember it for routines."
    } catch (_: Exception) { "I couldn't reach the weather." }

    /** Android only lets an app open another from the background if it may draw over apps; otherwise there's something to tap. */
    private fun open(app: Context, s: Step): String {
        val i = app.packageManager.getLaunchIntentForPackage(s.v)?.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK) ?: return "${s.n} isn't on this phone any more."
        if (Settings.canDrawOverlays(app)) try { app.startActivity(i); return "Opened ${s.n}." } catch (_: Exception) {}
        channel(app)
        val pi = PendingIntent.getActivity(app, s.v.hashCode(), i, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        app.getSystemService(NotificationManager::class.java).notify("open", s.v.hashCode(), Notification.Builder(app, CH).setSmallIcon(R.drawable.ic_bolt)
            .setContentTitle("📱 Open ${s.n}").setContentText("Tap to open it.").setContentIntent(pi).setAutoCancel(true).build())
        return "${s.n} is ready to open: tap its notification."
    }

    /** Keeps trying for a while. The same id each time, so the PC does it once even if its answer got lost. */
    private fun toPc(fid: String, r: Routine, steps: List<Step>, why: String): String {
        val who = friendName(fid)
        if (BotLink.friend(fid) == null) return "That PC isn't a bot friend any more."
        val id = LinkCrypto.randomHex(8)
        val until = System.currentTimeMillis() + if (why.isEmpty()) 15_000 else TRY_PC
        while (true) {
            try {
                val o = BotLink.pcRun(fid, id, r.name, why, steps)
                if (!o.optBoolean("ok")) return problem(o.optString("error"), who)
                val miss = o.optJSONArray("missing")
                val lost = if (miss == null) emptyList() else (0 until miss.length()).map { miss.optString(it) }
                return if (lost.isEmpty()) "🖥 $who is on it." else "🖥 $who couldn't find ${lost.joinToString()}."
            } catch (e: Exception) {
                val m = (e as? LinkError)?.message ?: ""
                if (m in FINAL) return problem(m, who)
                if (System.currentTimeMillis() + 5000 > until) return "🖥 I couldn't reach $who. Is it on, and is Bolt running there?"
            }
            Thread.sleep(if (why.isEmpty()) 4000 else 15_000)
        }
    }

    private val FINAL = listOf("sharing is off", "unknown", "not friends")

    fun problem(e: String, who: String) = when (e) {
        "sharing is off", "off" -> "$who hasn't allowed this phone. On that PC: right-click Bolt, Menu, Friends & phone, Bot friends. Pick this phone, tick \"This is my own device\" and \"Let it start things here\"."
        "unknown" -> "$who's Bolt needs an update first (1.9.0 or newer)."
        "not friends" -> "The pairing with $who doesn't match any more. Pair again in Friends."
        else -> "I couldn't reach $who. Is it on, and is Bolt running there?"
    }

    private fun channel(app: Context) = app.getSystemService(NotificationManager::class.java)
        .createNotificationChannel(NotificationChannel(CH, "Routines", NotificationManager.IMPORTANCE_DEFAULT))

    private fun notify(app: Context, id: String, title: String, text: String) {
        channel(app)
        val pi = PendingIntent.getActivity(app, 31, Intent(app, RoutinesActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        app.getSystemService(NotificationManager::class.java).notify("routine", id.hashCode(), Notification.Builder(app, CH).setSmallIcon(R.drawable.ic_bolt)
            .setContentTitle(title).setContentText(text).setStyle(Notification.BigTextStyle().bigText(text)).setContentIntent(pi)
            .setOnlyAlertOnce(true).setAutoCancel(true).build())
    }
}

/** Android tells us about a place here. Not exported: only our own PendingIntents reach it. */
class RoutineReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, i: Intent) {
        Prefs.init(ctx)
        if (i.data?.schemeSpecificPart == "ble") return Signals.bleSeen(ctx, i)
        val id = i.data?.schemeSpecificPart?.removePrefix("routine/") ?: return
        if (!i.hasExtra(LocationManager.KEY_PROXIMITY_ENTERING)) return
        Routines.crossed(ctx, id, i.getBooleanExtra(LocationManager.KEY_PROXIMITY_ENTERING, false))
    }
}
