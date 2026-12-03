package com.boltbuddy.bolt

import android.Manifest
import android.annotation.SuppressLint
import android.app.AlarmManager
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

/** One thing a routine does. k: say, weather, reminders, message (f = friend), app (v = package), pc (f = which PC, p = routine | shortcut | app | script),
 *  ask (v = anything you'd say to him), wait (v = seconds), routine (v = its id, n = its name), url (v), webhook (v = address, p = GET | POST, b = what to send),
 *  show (v, shown but not said), ringer (v = normal | vibrate | silent), volume (v = 0-100, media). */
data class Step(val k: String, val v: String = "", val f: String = "", val p: String = "", val n: String = "", val b: String = "") {
    fun json(): JSONObject = JSONObject().put("k", k).put("v", v).put("f", f).put("p", p).put("n", n).put("b", b)

    fun label(friend: (String) -> String): String = when (k) {
        "say" -> "💬 Say \"$v\""
        "weather" -> "🌤 Tell me the weather"
        "reminders" -> "⏰ Read today's reminders"
        "message" -> "✉ Tell ${friend(f)} \"$v\""
        "app" -> "📱 Open $n on this phone"
        "pc" -> "🖥 ${friend(f)}: " + when (p) { "routine" -> "run $v"; "script" -> "run the script $v"; else -> "open $v" }
        "ask" -> "🗣 \"$v\""
        "wait" -> "⏳ Wait " + (v.toIntOrNull() ?: 0).let { if (it < 60) "$it seconds" else if (it % 60 == 0) "${it / 60} minute" + (if (it == 60) "" else "s") else "${it / 60} min ${it % 60} s" }
        "routine" -> "📋 Run $n"
        "url" -> "🌐 Open $v"
        "webhook" -> "🔗 $p $v"
        "show" -> "🔔 Show \"$v\""
        "ringer" -> "🔕 Ringer: " + when (v) { "vibrate" -> "vibrate"; "silent" -> "silent"; else -> "sound on" }
        "volume" -> "🔊 Media volume $v%"
        else -> k
    }

    companion object {
        val KINDS = listOf("say", "weather", "reminders", "message", "app", "pc", "ask", "wait", "routine", "url", "webhook", "show", "ringer", "volume")
        private val WEB = Regex("^https?://\\S+$", RegexOption.IGNORE_CASE)
        fun parse(o: JSONObject): Step? = Step(o.optString("k"), o.optString("v").take(1000), o.optString("f"), o.optString("p"), o.optString("n").take(80), o.optString("b").take(4000))
            .takeIf { s -> s.k in KINDS && when (s.k) {
                "pc" -> s.p in listOf("routine", "shortcut", "app", "script")
                "ask", "say", "show" -> s.v.isNotBlank()
                "wait" -> s.v.toIntOrNull() in 1..600
                "routine" -> s.v.isNotEmpty()
                "url" -> WEB.matches(s.v)
                "webhook" -> WEB.matches(s.v) && s.p in listOf("GET", "POST")
                "ringer" -> s.v in listOf("normal", "vibrate", "silent")
                "volume" -> s.v.toIntOrNull() in 0..100
                else -> true
            } }
    }
}

/** A routine. `at`: "" (only when asked), "arrive" or "leave" (a place), "wifi", "wifioff", "bt" or "btoff" (connecting), "see" or "gone" (in range),
 *  "time" (at `t`, minutes of the day), "every" (`every` minutes), or something happening (EVENTS): unlock, lock (the screen goes off), plug, unplug,
 *  start (Bolt starts), pcon or pcoff (a PC, sig = its id, comes online or goes away).
 *  sk: "wifi" or "bt", sig: the network's name or the device's address. days: Monday first. from/to: minutes of the day, the same = all day.
 *  quiet: shown, not said. */
data class Routine(val id: String, val name: String, val steps: List<Step> = emptyList(), val on: Boolean = true, val at: String = "",
                   val lat: Double = 0.0, val lon: Double = 0.0, val place: String = "", val radius: Int = 200,
                   val days: String = "1111111", val from: Int = 0, val to: Int = 0, val sk: String = "", val sig: String = "", val sigName: String = "",
                   val t: Int = 450, val every: Int = 60, val quiet: Boolean = false) {
    fun json(): JSONObject = JSONObject().put("id", id).put("name", name).put("on", on).put("at", at).put("lat", lat).put("lon", lon).put("place", place)
        .put("radius", radius).put("days", days).put("from", from).put("to", to).put("sk", sk).put("sig", sig).put("sigName", sigName)
        .put("t", t).put("every", every).put("quiet", quiet).put("steps", JSONArray(steps.map { it.json() }))

    val bySignal get() = at in SIGNALS
    val signalled get() = bySignal && sig.isNotEmpty()
    val byPlace get() = at == "arrive" || at == "leave"
    val placed get() = byPlace && (lat != 0.0 || lon != 0.0)
    val byClock get() = at == "time" || at == "every"
    val byPc get() = at == "pcon" || at == "pcoff"
    /** Needs Bolt running to notice it. */
    val needsBolt get() = at in EVENTS || at == "wifi" || at == "wifioff" || at == "see" || at == "gone"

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
        val EVENTS = listOf("unlock", "lock", "plug", "unplug", "start", "pcon", "pcoff")

        fun parse(o: JSONObject): Routine? {
            val id = o.optString("id"); val name = o.optString("name").trim().take(40)
            if (id.isEmpty() || name.isEmpty()) return null
            val st = o.optJSONArray("steps") ?: JSONArray()
            return Routine(id, name, (0 until st.length()).mapNotNull { i -> st.optJSONObject(i)?.let { Step.parse(it) } }, o.optBoolean("on", true),
                o.optString("at").takeIf { it == "arrive" || it == "leave" || it == "time" || it == "every" || it in SIGNALS || it in EVENTS } ?: "",
                o.optDouble("lat", 0.0), o.optDouble("lon", 0.0), o.optString("place"),
                o.optInt("radius", 200).coerceIn(100, 2000), o.optString("days").takeIf { Regex("[01]{7}").matches(it) } ?: "1111111",
                o.optInt("from").coerceIn(0, 1439), o.optInt("to").coerceIn(0, 1439),
                o.optString("sk").takeIf { it == "wifi" || it == "bt" } ?: "", o.optString("sig").take(80), o.optString("sigName").take(80),
                o.optInt("t", 450).coerceIn(0, 1439), o.optInt("every", 60).coerceIn(5, 1440), o.optBoolean("quiet", false))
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
        schedule(app)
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
        r.on && r.byPlace && wasInside != entering && (r.at == "arrive") == entering &&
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

    // ------------------------------------------------------------ times, and things happening
    const val GRACE = 60 * 60_000L                     // a time missed while the phone was asleep or off still runs, once, within an hour
    private const val EVENT_COOL = 5 * 60_000L         // a charger that wobbles, or unlocking twice in a row
    private const val PC_GONE = 3 * 60_000L            // a PC has to be quiet this long to count as gone

    private fun ranMap() = try { JSONObject(Prefs.routineRan) } catch (_: Exception) { JSONObject() }

    /** When a "time" routine was last due, at or before now (0 if that day isn't one of its days). Pure. */
    fun lastDue(r: Routine, now: Calendar): Long {
        val c = (now.clone() as Calendar).apply { set(Calendar.HOUR_OF_DAY, r.t / 60); set(Calendar.MINUTE, r.t % 60); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0) }
        if (c.after(now)) c.add(Calendar.DAY_OF_MONTH, -1)
        return if (r.days.getOrElse((c.get(Calendar.DAY_OF_WEEK) + 5) % 7) { '1' } == '1') c.timeInMillis else 0
    }

    /** Should a time or every-so-often routine run now? lastRun: when it last ran (or was saved). Pure, so it can be tested. */
    fun clockDue(r: Routine, lastRun: Long, now: Calendar): Boolean {
        if (!r.on || lastRun <= 0) return false
        val ms = now.timeInMillis
        return when (r.at) {
            "time" -> lastDue(r, now).let { it > lastRun && ms - it <= GRACE }
            "every" -> ms - lastRun >= r.every * 60_000L && r.allowed(now)
            else -> false
        }
    }

    /** When to wake up next for a clock routine. Pure. */
    fun nextWake(r: Routine, lastRun: Long, now: Calendar): Long {
        val ms = now.timeInMillis
        if (r.at == "every") return (lastRun + r.every * 60_000L).let { if (it > ms) it else ms + minOf(r.every, 15) * 60_000L }
        val c = (now.clone() as Calendar).apply { set(Calendar.HOUR_OF_DAY, r.t / 60); set(Calendar.MINUTE, r.t % 60); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0) }
        if (!c.after(now)) c.add(Calendar.DAY_OF_MONTH, 1)
        for (i in 0 until 8) { if (r.days.getOrElse((c.get(Calendar.DAY_OF_WEEK) + 5) % 7) { '1' } == '1') return c.timeInMillis; c.add(Calendar.DAY_OF_MONTH, 1) }
        return ms + 86_400_000L
    }

    /** Should something that happened (unlock, plug, start, pcon…) start this routine? Pure. */
    fun eventRuns(r: Routine, kind: String, fid: String, lastRun: Long, now: Calendar) =
        r.on && r.at == kind && (!r.byPc || r.sig == fid) && r.allowed(now) &&
            (kind == "start" || now.timeInMillis - lastRun > EVENT_COOL || lastRun > now.timeInMillis)

    /** A clock routine was made or changed: it waits for its next time, rather than catching up. */
    fun baseline(ctx: Context, r: Routine) {
        Prefs.routineRan = ranMap().put(r.id, System.currentTimeMillis()).toString()
        schedule(ctx)
    }

    private var lastTick = 0L

    /** Every half a minute while Bolt runs, and when Android wakes us for the next time. */
    fun tick(ctx: Context, force: Boolean = false) {
        val now = Calendar.getInstance(); val ms = now.timeInMillis
        if (!force && ms - lastTick in 0 until 30_000) return
        lastTick = ms
        val list = all()
        val clocks = list.filter { it.on && it.byClock }
        if (clocks.isNotEmpty()) {
            val ran = ranMap(); var changed = false
            for (r in clocks) {
                val last = ran.optLong(r.id, 0)
                if (last <= 0 || last > ms + 60_000) { ran.put(r.id, ms); changed = true; continue }      // new, or the clock went back
                if (!clockDue(r, last, now)) continue
                ran.put(r.id, ms); changed = true
                run(ctx, r, why(r, now))
            }
            if (changed) Prefs.routineRan = ran.toString()
            schedule(ctx, list)
        }
        watchPcs(ctx, list, ms)
    }

    private fun tickIntent(ctx: Context) = PendingIntent.getBroadcast(ctx, 2, Intent(ctx, RoutineReceiver::class.java).setData(Uri.parse("bolt:tick")),
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

    /** Ask Android to wake us for the next time, so they run even when Bolt isn't (within a few minutes: Android batches these). */
    fun schedule(ctx: Context, list: List<Routine> = all()) {
        val app = ctx.applicationContext
        val am = app.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val clocks = list.filter { it.on && it.byClock }
        if (clocks.isEmpty()) return try { am.cancel(tickIntent(app)) } catch (_: Exception) {}
        val ran = ranMap(); val now = Calendar.getInstance()
        val next = clocks.minOf { nextWake(it, ran.optLong(it.id, now.timeInMillis), now) }
        try { am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, next, tickIntent(app)) } catch (_: Exception) {}
    }

    /** Something happened on the phone: "unlock", "lock", "plug", "unplug", "start"; or a PC came or went ("pcon"/"pcoff", fid). */
    fun event(ctx: Context, kind: String, fid: String = "") {
        val now = Calendar.getInstance()
        val ran = ranMap()
        val go = all().filter { eventRuns(it, kind, fid, ran.optLong(it.id, 0), now) }
        if (go.isEmpty()) return
        for (r in go) ran.put(r.id, now.timeInMillis)
        Prefs.routineRan = ran.toString()
        for (r in go) run(ctx, r, why(r, now))
    }

    private val pcOn = HashMap<String, Boolean>()
    private val pcQuiet = HashMap<String, Long>()

    /** Is a PC there? It counts as gone once it's been quiet for a few minutes, so a blip doesn't start anything. */
    private fun watchPcs(ctx: Context, list: List<Routine>, ms: Long) {
        for (fid in list.filter { it.on && it.byPc && it.sig.isNotEmpty() }.map { it.sig }.toSet()) {
            val on = BotLink.isOnline(fid)
            val was = pcOn[fid]
            if (on) pcQuiet.remove(fid) else pcQuiet.putIfAbsent(fid, ms)
            when {
                was == null -> if (on || ms - (pcQuiet[fid] ?: ms) >= PC_GONE) pcOn[fid] = on       // first look: just note it
                on && !was -> { pcOn[fid] = true; event(ctx, "pcon", fid) }
                !on && was && ms - (pcQuiet[fid] ?: ms) >= PC_GONE -> { pcOn[fid] = false; event(ctx, "pcoff", fid) }
            }
        }
    }

    fun why(r: Routine, now: Calendar = Calendar.getInstance()): String = when (r.at) {
        "time" -> "it's " + SimpleDateFormat("h:mm a", Locale.getDefault()).format(now.time)
        "every" -> "every " + everyText(r.every)
        "unlock" -> "you unlocked the phone"
        "lock" -> "the screen went off"
        "plug" -> "the charger's in"
        "unplug" -> "the charger's out"
        "start" -> "${Prefs.name} started"
        "pcon" -> "${r.sigName.ifEmpty { friendName(r.sig) }} is on"
        "pcoff" -> "${r.sigName.ifEmpty { friendName(r.sig) }} went away"
        else -> ""
    }

    fun everyText(m: Int) = when { m % 60 != 0 -> "$m minutes"; m == 60 -> "hour"; else -> "${m / 60} hours" }

    // ------------------------------------------------------------ running
    fun friendName(fid: String) = BotLink.friend(fid)?.let { f -> f.nick.ifEmpty { f.host.ifEmpty { f.name } } } ?: "?"

    /** A routine's steps, with "run another routine" opened up (up to 3 deep, never round in circles). Pure. */
    fun expand(r: Routine, list: List<Routine>, depth: Int = 0, seen: MutableSet<String> = mutableSetOf(r.id)): List<Step> = r.steps.flatMap { s ->
        if (s.k != "routine") return@flatMap listOf(s)
        val sub = list.firstOrNull { it.id == s.v }
        if (sub == null || depth >= 2 || !seen.add(sub.id)) return@flatMap listOf(s)        // left as it is: it says it couldn't
        expand(sub, list, depth + 1, seen).also { seen.remove(sub.id) }
    }

    /** In the background. why: "arrived at Work", or "" when you asked for it. */
    fun run(ctx: Context, r: Routine, why: String) {
        val app = ctx.applicationContext
        val steps = expand(r, all())
        val waits = steps.filter { it.k == "wait" }.sumOf { (it.v.toIntOrNull() ?: 0).toLong() } * 1000
        val wake = (app.getSystemService(Context.POWER_SERVICE) as PowerManager).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "bolt:routine")
        wake.setReferenceCounted(false)
        wake.acquire(TRY_PC + waits + 60_000)
        Thread({
            try {
                try { FriendsActivity.ensureService(app) } catch (_: Exception) {}
                for (i in 0 until 20) { if (BotLink.running) break; Thread.sleep(250) }
                val lines = ArrayList<String>()
                for (s in steps) if (s.k != "pc") try { phoneStep(app, r, s)?.let { lines.add(it) } } catch (_: Exception) { lines.add("\"${s.label(::friendName)}\" didn't work.") }
                val title = "📋 ${r.name}" + if (why.isEmpty()) "" else ": $why"
                val pcs = steps.filter { it.k == "pc" }.groupBy { it.f }
                if (lines.isNotEmpty() || why.isNotEmpty())
                    notify(app, r.id, title, (lines + if (pcs.isNotEmpty()) listOf("Asking ${pcs.keys.joinToString { friendName(it) }}…") else emptyList()).joinToString("\n").ifEmpty { "Done." })
                val out = ArrayList<String>()
                val threads = pcs.map { (fid, some) -> Thread { val t = toPc(fid, r, some, why); synchronized(out) { out.add(t) } }.apply { start() } }
                threads.forEach { it.join() }
                if (out.isNotEmpty()) {
                    notify(app, r.id, title, (lines + out).joinToString("\n"))
                    main.post { BoltService.instance?.say(out.joinToString(" "), 5, speak = why.isEmpty() && !r.quiet) }
                }
            } finally { try { wake.release() } catch (_: Exception) {} }
        }, "bolt-routine").start()
    }

    /** Out loud only if the phone isn't on silent or vibrate. */
    private fun speak(app: Context, text: String, hush: Boolean = false): String {
        val quiet = hush || (app.getSystemService(Context.AUDIO_SERVICE) as AudioManager).ringerMode != AudioManager.RINGER_MODE_NORMAL
        main.post { BoltService.instance?.say(text, 8, speak = !quiet) ?: if (!quiet) { Voice.init(app); Voice.say(text) } else Unit }
        return text
    }

    private fun phoneStep(app: Context, r: Routine, s: Step): String? = when (s.k) {
        "say" -> speak(app, s.v, r.quiet)
        "reminders" -> speak(app, today(), r.quiet)
        "weather" -> speak(app, weather(app, r), r.quiet)
        "message" -> { DMs.init(app); DMs.send(s.f, s.v); "✉ Told ${friendName(s.f)}." }
        "app" -> open(app, s)
        "ask" -> ask(app, r, s.v)
        "wait" -> { Thread.sleep((s.v.toIntOrNull() ?: 0).coerceIn(0, 600) * 1000L); null }
        "routine" -> "I couldn't run ${s.n}: it's been deleted, or it would go round in circles."
        "url" -> open(app, Intent(Intent.ACTION_VIEW, Uri.parse(s.v)), s.v, s.v.substringAfter("://").substringBefore("/"))
        "webhook" -> webhook(s)
        "show" -> { main.post { BoltService.instance?.say(s.v, 8, speak = false) }; s.v }
        "ringer" -> ringer(app, s.v)
        "volume" -> volume(app, s.v.toIntOrNull() ?: 50)
        else -> null
    }

    /** Anything you'd say to him: things the phone does itself first, then the PC's skills (lights, music, Home Assistant…). */
    private fun ask(app: Context, r: Routine, text: String): String? {
        when (val m = Parse.reminder(text)) {
            is Parse.Rem.Ok -> {
                Prefs.addReminder(Reminder(m.due, m.what, m.repeat))
                main.post { BoltService.instance?.remindersChanged() }
                return "⏰ I'll remind you at ${SimpleDateFormat("h:mm a", Locale.getDefault()).format(Date(m.due))}: ${m.what}"
            }
            else -> {}
        }
        Parse.trick(text)?.let { t -> main.post { BoltService.instance?.doTrick(t) }; return null }
        if (Weather.asked(text)) return speak(app, Weather.place(text)?.let { p -> Weather.geocode(p)?.let { Weather.forecast(text, it) } ?: "I couldn't find $p." }
            ?: weather(app, r, text), r.quiet)
        when (val d = Parse.dm(text, BotLink.friends(), Prefs.name)) {
            is Parse.Dm.Ok -> { DMs.init(app); DMs.send(d.fid, d.text); return "✉ Told ${friendName(d.fid)}." }
            else -> {}
        }
        if (!Sync.on) return "I don't know how to \"$text\" on my own. Pair with your PC in 👥 Friends and I'll ask it."
        val home = Prefs.shareHome
        return try {
            val o = BotLink.ask(home, text)
            if (o.optBoolean("handled")) speak(app, o.optString("say").ifEmpty { "Done." }, r.quiet) else "🖥 ${friendName(home)} didn't know how to \"$text\"."
        } catch (e: Exception) { "🖥 I couldn't reach ${friendName(home)} for \"$text\"." }
    }

    /** GET, or POST what you wrote (as JSON if it looks like JSON). Only says how it went. */
    private fun webhook(s: Step): String {
        val c = java.net.URL(s.v).openConnection() as java.net.HttpURLConnection
        return try {
            c.connectTimeout = 10_000; c.readTimeout = 15_000; c.requestMethod = s.p; c.instanceFollowRedirects = true
            if (s.p == "POST") {
                c.doOutput = true
                c.setRequestProperty("Content-Type", if (s.b.trimStart().startsWith("{") || s.b.trimStart().startsWith("[")) "application/json" else "text/plain; charset=utf-8")
                c.outputStream.use { it.write(s.b.toByteArray()) }
            }
            val code = c.responseCode
            try { (if (code < 400) c.inputStream else c.errorStream)?.use { it.readBytes() } } catch (_: Exception) {}
            val host = c.url.host
            if (code in 200..299) "🔗 $host: done." else "🔗 $host said $code."
        } catch (e: Exception) { "🔗 I couldn't reach ${s.v.substringAfter("://").substringBefore("/")}." } finally { c.disconnect() }
    }

    /** Silent needs Do Not Disturb access (Android asks for that in its own settings). */
    private fun ringer(app: Context, v: String): String {
        val am = app.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        return try {
            am.ringerMode = when (v) { "silent" -> AudioManager.RINGER_MODE_SILENT; "vibrate" -> AudioManager.RINGER_MODE_VIBRATE; else -> AudioManager.RINGER_MODE_NORMAL }
            when (v) { "silent" -> "🔕 The phone's on silent."; "vibrate" -> "📳 The phone's on vibrate."; else -> "🔔 The phone's ringer is on." }
        } catch (_: SecurityException) {
            "🔕 I couldn't change the ringer: allow Bolt in Settings → Apps → Special access → Do Not Disturb."
        }
    }

    private fun volume(app: Context, pct: Int): String {
        val am = app.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val max = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        am.setStreamVolume(AudioManager.STREAM_MUSIC, Math.round(max * pct.coerceIn(0, 100) / 100f), 0)
        return "🔊 Media volume ${pct.coerceIn(0, 100)}%."
    }

    private fun today(): String {
        val end = Calendar.getInstance().apply { add(Calendar.DAY_OF_MONTH, 1); set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0) }.timeInMillis
        val list = Prefs.reminders().filter { it.due < end }.sortedBy { it.due }
        val f = SimpleDateFormat("h:mm a", Locale.getDefault())
        return if (list.isEmpty()) "No reminders today." else "Reminders today: " + list.joinToString(", ") { "${it.text} at ${f.format(Date(it.due))}" } + "."
    }

    private fun weather(app: Context, r: Routine, q: String = "weather"): String = try {
        if (r.placed && r.at == "arrive") Weather.here(app, q, Weather.rough(r.lat, r.lon))
        else if (Prefs.weatherCity.isNotEmpty()) Weather.geocode(Prefs.weatherCity)?.let { Weather.forecast(q, it) } ?: "I couldn't find ${Prefs.weatherCity}."
        else if (r.placed) Weather.here(app, q, Weather.rough(r.lat, r.lon))
        else "Ask me for the weather in your city once, and I'll remember it for routines."
    } catch (_: Exception) { "I couldn't reach the weather." }

    /** Android only lets an app open another from the background if it may draw over apps; otherwise there's something to tap. */
    private fun open(app: Context, s: Step): String {
        val i = app.packageManager.getLaunchIntentForPackage(s.v) ?: return "${s.n} isn't on this phone any more."
        return open(app, i, s.v, s.n)
    }

    private fun open(app: Context, intent: Intent, key: String, name: String): String {
        val i = intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (Settings.canDrawOverlays(app)) try { app.startActivity(i); return "Opened $name." } catch (_: Exception) {}
        channel(app)
        val pi = PendingIntent.getActivity(app, key.hashCode(), i, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        app.getSystemService(NotificationManager::class.java).notify("open", key.hashCode(), Notification.Builder(app, CH).setSmallIcon(R.drawable.ic_bolt)
            .setContentTitle("📱 Open $name").setContentText("Tap to open it.").setContentIntent(pi).setAutoCancel(true).build())
        return "$name is ready to open: tap its notification."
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
        if (i.data?.schemeSpecificPart == "tick") return Routines.tick(ctx, force = true)
        val id = i.data?.schemeSpecificPart?.removePrefix("routine/") ?: return
        if (!i.hasExtra(LocationManager.KEY_PROXIMITY_ENTERING)) return
        Routines.crossed(ctx, id, i.getBooleanExtra(LocationManager.KEY_PROXIMITY_ENTERING, false))
    }
}
