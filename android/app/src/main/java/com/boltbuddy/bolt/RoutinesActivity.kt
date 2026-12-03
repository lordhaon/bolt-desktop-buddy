package com.boltbuddy.bolt

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.app.TimePickerDialog
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.location.Geocoder
import android.location.LocationManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import android.window.OnBackInvokedDispatcher
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale

/** Make and change routines: what to do, and whether to start by itself: at a place, or with a Wi-Fi or Bluetooth signal. */
class RoutinesActivity : Activity() {
    private lateinit var col: LinearLayout
    private lateinit var scroll: ScrollView
    private val main = Handler(Looper.getMainLooper())
    private var edit: Routine? = null             // the one being changed; null = the list
    private var nameBox: EditText? = null
    private var placeBox: EditText? = null
    private var afterFine: (() -> Unit)? = null
    private var saveAfter = false
    private var near = false                      // the signal being chosen is in range right now

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this); DMs.init(this)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(Theme.bg)
            setOnApplyWindowInsetsListener { v, ins ->
                @Suppress("DEPRECATION") v.setPadding(0, ins.systemWindowInsetTop, 0, ins.systemWindowInsetBottom); ins
            }
        }
        col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(12), dp(16), dp(24)) }
        scroll = ScrollView(this).apply { addView(col) }
        root.addView(scroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)
        Theme.dress(root)
        window.statusBarColor = Theme.bg; window.navigationBarColor = Theme.bg
        if (Build.VERSION.SDK_INT >= 33) onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT) { back() }
        edit = b?.getString("edit")?.let { try { Routine.parse(JSONObject(it)) } catch (_: Exception) { null } }
        if (b == null && intent.hasExtra("sig")) {              // from Nearby signals
            near = intent.getBooleanExtra("near", false)
            blank = Routine(SyncCore.newId(), "", at = intent.getStringExtra("at") ?: "", sk = intent.getStringExtra("sk") ?: "", sig = intent.getStringExtra("sig") ?: "",
                sigName = intent.getStringExtra("name") ?: "")
            edit = blank
        }
        Thread { try { FriendsActivity.ensureService(this) } catch (_: Exception) {}; main.post { if (edit == null) show() } }.start()
        show()
    }

    override fun onSaveInstanceState(out: Bundle) { super.onSaveInstanceState(out); keep(); edit?.let { out.putString("edit", it.copy(name = it.name.ifEmpty { "New routine" }).json().toString()) } }

    override fun onResume() { super.onResume(); if (edit == null) show() }        // back from the phone's permission screen

    @Deprecated("older phones")
    override fun onBackPressed() = back()

    private fun back() {
        val e = edit ?: return finish()
        keep()
        val now = edit!!
        if (now == (Routines.all().firstOrNull { it.id == e.id } ?: blank.takeIf { it?.id == e.id })) { edit = null; return show() }
        AlertDialog.Builder(this).setMessage("Leave without saving?").setPositiveButton("Leave") { _, _ -> edit = null; show() }
            .setNegativeButton("Keep editing", null).show()
    }

    private var blank: Routine? = null

    // ------------------------------------------------------------ bits
    private fun label(t: String, size: Float = 14f, color: Int = Theme.text, bold: Boolean = false) = TextView(this).apply {
        text = t; textSize = size; setTextColor(color); paint.isFakeBoldText = bold
    }
    private fun head(t: String) = col.addView(label(t, 17f, Theme.head, true).apply { setPadding(0, dp(16), 0, dp(4)) })
    private fun button(t: String, go: Boolean = false, on: () -> Unit) = Button(this).apply { text = t; isAllCaps = false; if (go) tag = "go"; setOnClickListener { on() } }
    private fun row(vararg v: View) = LinearLayout(this).apply { for (x in v) addView(x, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f)) }
    private fun card() = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(12), dp(10), dp(12), dp(8))
        background = GradientDrawable().apply { setColor(Theme.field); cornerRadius = dp(10).toFloat(); setStroke(dp(1), Theme.line) }
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(8) }
    }
    private fun toast(t: String) = Toast.makeText(this, t, Toast.LENGTH_LONG).show()
    private fun say(t: String) { if (!isFinishing) AlertDialog.Builder(this).setMessage(t).setPositiveButton("OK", null).show() }
    private fun ask(title: String, hint: String, start: String = "", done: (String) -> Unit) {
        val e = EditText(this).apply { this.hint = hint; setText(start); setSelection(start.length); inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES }
        AlertDialog.Builder(this).setTitle(title).setView(LinearLayout(this).apply { setPadding(dp(20), dp(6), dp(20), 0); addView(e, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)) })
            .setPositiveButton("OK") { _, _ -> e.text.toString().trim().let { if (it.isNotEmpty()) done(it) } }.setNegativeButton("Cancel", null).show()
    }

    private fun show() {
        if (isFinishing) return
        col.removeAllViews(); nameBox = null; placeBox = null
        edit?.let { editor(it) } ?: list()
        Theme.skin(col)
    }

    // ------------------------------------------------------------ the list
    private fun list() {
        col.addView(label("📋 Routines", 22f, Color.WHITE, true))
        col.addView(label("Several things in one go. Say its name, tap Run, or have it start by itself: at a time, every so often, at a place, when you unlock or plug in the phone, " +
            "when your PC comes on, or with a Wi-Fi network or Bluetooth device. A routine can open apps and run scripts on your PC too.", 14f, Theme.muted))
        val all = Routines.all()
        if (all.any { it.on && it.placed } && !Routines.mayWatch(this)) {
            col.addView(label("⚠ ${Prefs.name} can't tell when you arrive or leave yet.", 14f, Theme.head).apply { setPadding(0, dp(8), 0, 0) })
            col.addView(button("Allow location", true) { permissions { Routines.arm(this); show() } })
        }
        val lm = getSystemService(LOCATION_SERVICE) as LocationManager
        if (all.any { it.on && it.placed } && Build.VERSION.SDK_INT >= 28 && !lm.isLocationEnabled)
            col.addView(label("⚠ The phone's Location is off, so places won't work.", 14f, Theme.head).apply { setPadding(0, dp(8), 0, 0) })
        val sigs = all.filter { it.on && it.signalled }
        if (sigs.any { !Signals.may(this, it) }) {
            col.addView(label("⚠ Android hasn't allowed ${Prefs.name} to notice some of these signals yet.", 14f, Theme.head).apply { setPadding(0, dp(8), 0, 0) })
            col.addView(button("Allow", true) { permissions(sigs.filter { !Signals.may(this, it) }) { Routines.arm(this); show() } })
        }
        if (all.any { it.on && it.needsBolt } && !Prefs.running)
            col.addView(label("⚠ ${Prefs.name} has to be running to notice Wi-Fi, what's in range, unlocking, the charger or your PC. Start him from the app.", 14f, Theme.head).apply { setPadding(0, dp(8), 0, 0) })
        if (Signals.problem.isNotEmpty() && sigs.any { it.sk == "bt" && (it.at == "see" || it.at == "gone") })
            col.addView(label("⚠ ${Signals.problem}", 14f, Theme.head).apply { setPadding(0, dp(8), 0, 0) })
        for (r in all) {
            val c = card()
            (c.layoutParams as LinearLayout.LayoutParams).topMargin = dp(8)
            val top = LinearLayout(this)
            top.addView(label(r.name, 17f, Color.WHITE, true), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            if (r.at.isNotEmpty()) top.addView(Switch(this).apply {
                isChecked = r.on; contentDescription = "Start by itself"
                setOnCheckedChangeListener { _, on -> Routines.put(r.copy(on = on)); if (on && r.byClock) Routines.baseline(this@RoutinesActivity, r); Routines.arm(this@RoutinesActivity) }
            })
            c.addView(top)
            c.addView(label(whenText(r), 13f, Theme.accent))
            c.addView(label(r.steps.joinToString("\n") { it.label(Routines::friendName) }.ifEmpty { "Nothing to do yet." }, 13f))
            c.addView(row(button("▶ Run") { Routines.run(this, r, ""); toast("Running ${r.name}…") }, button("✏ Change") { edit = r; show(); scroll.scrollTo(0, 0) },
                button("🗑") { AlertDialog.Builder(this).setMessage("Delete ${r.name}?").setPositiveButton("Delete") { _, _ ->
                    Routines.save(Routines.all().filter { it.id != r.id }); Routines.arm(this); show() }.setNegativeButton("Keep", null).show() }))
            col.addView(c)
        }
        col.addView(button("＋ New routine", true) {
            blank = Routine(SyncCore.newId(), "", at = "arrive", on = true); edit = blank; show(); scroll.scrollTo(0, 0)
        })
        col.addView(button("📡 Nearby signals") { startActivity(Intent(this, SignalsActivity::class.java)) })
    }

    private fun clock(m: Int) = String.format(Locale.US, "%d:%02d %s", (m / 60 + 11) % 12 + 1, m % 60, if (m < 720) "AM" else "PM")

    private fun whenText(r: Routine): String {
        if (r.at.isEmpty()) return "When you ask"
        val d = when (r.days) { "1111111" -> ""; "1111100" -> ", weekdays"; "0000011" -> ", weekends"
            else -> ", " + listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun").filterIndexed { i, _ -> r.days[i] == '1' }.joinToString(" ") }
        val n = r.sigName.ifEmpty { r.sig }.ifEmpty { "(not chosen yet)" }
        val what = when (r.at) {
            "arrive" -> "📍 When you arrive at " + r.place.ifEmpty { "(no place yet)" }
            "leave" -> "🚗 When you leave " + r.place.ifEmpty { "(no place yet)" }
            "wifi" -> "📶 When you connect to $n"
            "wifioff" -> "📶 When you disconnect from $n"
            "bt" -> "🔵 When $n connects"
            "btoff" -> "🔵 When $n disconnects"
            "see" -> "📡 When $n is in range"
            "gone" -> "📡 When $n goes out of range"
            "time" -> "⏰ At ${clock(r.t)}"
            "every" -> "🔁 Every ${Routines.everyText(r.every)}"
            "unlock" -> "🔓 When you unlock the phone"
            "lock" -> "🔒 When the screen goes off"
            "plug" -> "🔌 When you plug in the charger"
            "unplug" -> "🔌 When you unplug the charger"
            "start" -> "🚀 When ${Prefs.name} starts"
            "pcon" -> "🖥 When ${pcName(r)} comes on"
            else -> "🖥 When ${pcName(r)} goes away"
        }
        return what + d + (if (r.from == r.to || r.at == "time") "" else ", ${clock(r.from)} to ${clock(r.to)}") + if (r.quiet) ", quietly" else ""
    }

    private fun pcName(r: Routine) = if (r.sig.isEmpty()) "(no PC chosen)" else BotLink.friend(r.sig)?.let { Routines.friendName(r.sig) } ?: r.sigName.ifEmpty { "a PC" }

    // ------------------------------------------------------------ the editor
    /** What's been typed so far. */
    private fun keep() {
        val e = edit ?: return
        edit = e.copy(name = nameBox?.text?.toString()?.trim()?.take(40) ?: e.name, place = placeBox?.text?.toString()?.trim()?.take(40) ?: e.place)
    }

    private fun editor(r: Routine) {
        col.addView(label("📋 Routine", 22f, Color.WHITE, true))
        head("Name")
        nameBox = EditText(this).apply { setText(r.name); hint = "e.g. Work"; setSingleLine() }.also { col.addView(it) }

        head("When")
        fun kind(k: String, t: String, go: Boolean = r.at == k) = button(t, go) {
            keep(); val e = edit!!
            edit = if ((k == "pcon" || k == "pcoff") == e.byPc) e.copy(at = k) else e.copy(at = k, sig = "", sigName = "", sk = ""); show()
        } as View
        col.addView(row(kind("time", "⏰ At a time"), kind("every", "🔁 Every…")))
        col.addView(row(kind("arrive", "📍 I arrive"), kind("leave", "🚗 I leave")))
        col.addView(row(kind(if (r.at in PHONE) r.at else "unlock", "📱 The phone…", r.at in PHONE), kind(if (r.byPc) r.at else "pcon", "🖥 My PC…", r.byPc)))
        fun signal(sk: String, at: String) { keep(); val e = edit!!; edit = if (e.sk == sk && (sk == "wifi" || (e.at in RANGE) == (at in RANGE))) e.copy(at = at) else e.copy(at = at, sk = sk, sig = "", sigName = ""); show() }
        col.addView(row(button("📶 Wi-Fi", go = r.bySignal && r.sk == "wifi") { signal("wifi", "wifi") }, button("🔵 Bluetooth", go = r.bySignal && r.sk == "bt") { signal("bt", "bt") }))
        col.addView(row(kind("", "Only when I ask")))
        if (r.at == "time") col.addView(row(button("At ${clock(r.t)}", true) { time(r.t) { edit = edit!!.copy(t = it) } }))
        if (r.at == "every") {
            fun ev(m: Int) = button(if (m < 60) "$m min" else "${m / 60} h", go = r.every == m) { keep(); edit = edit!!.copy(every = m); show() } as View
            col.addView(row(ev(15), ev(30), ev(60)))
            col.addView(row(ev(120), ev(240), button(if (r.every in listOf(15, 30, 60, 120, 240)) "Other…" else Routines.everyText(r.every), go = r.every !in listOf(15, 30, 60, 120, 240)) {
                ask("Every how many minutes?", "5 to 1440", r.every.toString()) { t -> t.toIntOrNull()?.let { keep(); edit = edit!!.copy(every = it.coerceIn(5, 1440)); show() } }
            }))
        }
        if (r.at in PHONE) {
            fun ph(k: String, t: String) = button(t, go = r.at == k) { keep(); edit = edit!!.copy(at = k); show() } as View
            col.addView(row(ph("unlock", "🔓 I unlock it"), ph("lock", "🔒 Screen goes off")))
            col.addView(row(ph("plug", "🔌 Plugged in"), ph("unplug", "🔌 Unplugged")))
            col.addView(row(ph("start", "🚀 ${Prefs.name} starts")))
        }
        if (r.byPc) {
            fun pcw(k: String, t: String) = button(t, go = r.at == k) { keep(); edit = edit!!.copy(at = k); show() } as View
            col.addView(row(pcw("pcon", "Comes on"), pcw("pcoff", "Goes away")))
            col.addView(label(if (r.sig.isEmpty()) "Which PC?" else pcName(r), 15f, if (r.sig.isEmpty()) Theme.muted else Color.WHITE).apply { setPadding(0, dp(8), 0, 0) })
            col.addView(row(button("Choose…", go = r.sig.isEmpty()) { friend("Which PC?") { f -> keep(); edit = edit!!.copy(sig = f, sigName = Routines.friendName(f), sk = ""); show() } }))
            col.addView(label("It notices your PC on the same Wi-Fi (or the PC you sync with, anywhere). \"Goes away\" waits until it's been gone a few minutes.", 13f, Theme.muted))
        }
        if (r.needsBolt) col.addView(label("${Prefs.name} has to be running for this one.", 13f, Theme.muted))
        if (r.bySignal) {
            val (on, off) = if (r.sk == "wifi") "wifi" to "wifioff" else "bt" to "btoff"
            col.addView(row(button("Connects", go = r.at == on) { signal(r.sk, on) }, button("Disconnects", go = r.at == off) { signal(r.sk, off) }))
            col.addView(row(button("Comes in range", go = r.at == "see") { signal(r.sk, "see") }, button("Goes out of range", go = r.at == "gone") { signal(r.sk, "gone") }))
            val range = r.at == "see" || r.at == "gone"
            col.addView(label(if (r.sig.isEmpty()) "Which one?" else r.sigName.ifEmpty { r.sig } + if (r.sk == "bt") "  (${r.sig.takeLast(5)})" else "", 15f, if (r.sig.isEmpty()) Theme.muted else Color.WHITE).apply { setPadding(0, dp(8), 0, 0) })
            val choose = button("Choose…", go = r.sig.isEmpty()) {
                keep()
                @Suppress("DEPRECATION") startActivityForResult(Intent(this, SignalsActivity::class.java).putExtra("pick", if (r.sk == "wifi") "wifi" else if (range) "seebt" else "bt"), REQ_PICK)
            }
            if (r.sk == "wifi") col.addView(row(choose, button("Type its name") { ask("The Wi-Fi's name", "Exactly as it's shown", r.sig) { t -> near = false; keep(); edit = edit!!.copy(sig = t.take(32), sigName = t.take(32)); show() } }))
            else col.addView(row(choose))
            if (range) col.addView(label("This can take a few minutes to notice. Signals can be faked, so don't start anything private with one.", 13f, Theme.muted))
        }
        if (r.byPlace) {
            if (r.lat == 0.0 && r.lon == 0.0) col.addView(label("Where? Go there and tap the first button, or find it by address.", 14f, Theme.muted))
            else {
                placeBox = EditText(this).apply { setText(r.place); hint = "What you call it, e.g. Work"; setSingleLine() }.also { col.addView(it) }
                col.addView(label(String.format(Locale.US, "📍 %.5f, %.5f", r.lat, r.lon), 13f, Theme.muted))
            }
            col.addView(row(button("Where I am now") { hereNow() }, button("Find an address") { ask("Address or place", "123 Main St, Tifton GA") { address(it) } }))
            col.addView(label("How close counts", 14f).apply { setPadding(0, dp(8), 0, 0) })
            col.addView(row(*listOf(100, 200, 400, 1000).map { m -> button(if (m < 1000) "$m m" else "1 km", go = r.radius == m) { keep(); edit = edit!!.copy(radius = m); show() } as View }.toTypedArray()))
        }
        if (r.at.isNotEmpty()) {
            col.addView(label("Days", 14f).apply { setPadding(0, dp(8), 0, 0) })
            col.addView(row(*"MTWTFSS".mapIndexed { i, ch -> button(ch.toString(), go = r.days[i] == '1') {
                keep(); val d = edit!!.days.toCharArray().also { it[i] = if (it[i] == '1') '0' else '1' }.concatToString()
                if ('1' in d) { edit = edit!!.copy(days = d); show() }
            }.apply { contentDescription = listOf("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[i] } as View }.toTypedArray()))
            val hours = r.from != r.to
            if (r.at != "time") col.addView(CheckBox(this).apply { text = "Only at certain hours"; isChecked = hours
                setOnClickListener { keep(); edit = if (isChecked) edit!!.copy(from = 360, to = 720) else edit!!.copy(from = 0, to = 0); show() } })
            if (hours && r.at != "time") col.addView(row(button("From ${clock(r.from)}") { time(r.from) { edit = edit!!.copy(from = it) } }, button("To ${clock(r.to)}") { time(r.to) { edit = edit!!.copy(to = it) } }))
        }

        if (r.at.isNotEmpty()) col.addView(CheckBox(this).apply { text = "Quietly (show it, don't say it)"; isChecked = r.quiet
            setOnClickListener { keep(); edit = edit!!.copy(quiet = isChecked); show() } })

        head("Do this")
        if (r.steps.isEmpty()) col.addView(label("Nothing yet.", 14f, Theme.muted))
        r.steps.forEachIndexed { i, s ->
            val line = LinearLayout(this).apply { gravity = android.view.Gravity.CENTER_VERTICAL }
            line.addView(label(s.label(Routines::friendName), 15f), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            if (i > 0) line.addView(button("▲") { steps { it.add(i - 1, it.removeAt(i)) } }, LinearLayout.LayoutParams(dp(52), ViewGroup.LayoutParams.WRAP_CONTENT))
            line.addView(button("✕") { steps { it.removeAt(i) } }, LinearLayout.LayoutParams(dp(52), ViewGroup.LayoutParams.WRAP_CONTENT))
            col.addView(line)
        }
        if (r.steps.size < 15) col.addView(button("＋ Add something") { add() })
        col.addView(label("Steps on the phone run first, in order (a wait holds up the ones after it). Steps on a PC are sent to it together at the end.", 13f, Theme.muted))
        col.addView(row(button("Cancel") { back() }, button("💾 Save", true) { save() }).apply { setPadding(0, dp(14), 0, 0) })
    }

    private fun time(start: Int, done: (Int) -> Unit) = TimePickerDialog(this, { _, h, m -> keep(); done(h * 60 + m); show() }, start / 60, start % 60, false).show()

    private fun steps(f: (MutableList<Step>) -> Unit) { keep(); edit = edit!!.copy(steps = edit!!.steps.toMutableList().also(f).take(15)); show() }

    private fun add() {
        val kinds = listOf("🗣 Anything you'd ask ${Prefs.name}" to { askStep() },
            "🖥 Do something on my PC" to { friend("Which PC?") { pc(it) } },
            "💬 Say something" to { ask("Say what?", "Welcome to work!") { t -> steps { it.add(Step("say", t)) } } },
            "🔔 Show something (not out loud)" to { ask("Show what?", "Time to stretch!") { t -> steps { it.add(Step("show", t)) } } },
            "🌤 Tell me the weather" to { steps { it.add(Step("weather")) } },
            "⏰ Read today's reminders" to { steps { it.add(Step("reminders")) } },
            "✉ Message a bot friend" to { friend("Message who?") { f -> ask("Message for ${Routines.friendName(f)}", "I'm at work!") { t -> steps { it.add(Step("message", t, f)) } } } },
            "📱 Open an app on this phone" to { apps() },
            "🌐 Open a website" to { ask("Which website?", "https://…") { t -> web(t)?.let { u -> steps { it.add(Step("url", u)) } } } },
            "🔗 Call a webhook" to { hook() },
            "📋 Run another routine" to { other() },
            "⏳ Wait" to { waitStep() },
            "🔕 Ringer: sound, vibrate or silent" to { ringerStep() },
            "🔊 Media volume" to { ask("Media volume, 0 to 100", "30") { t -> t.trim().removeSuffix("%").toIntOrNull()?.let { v -> steps { it.add(Step("volume", v.coerceIn(0, 100).toString())) } } ?: say("A number from 0 to 100.") } })
        AlertDialog.Builder(this).setTitle("Add").setItems(kinds.map { it.first }.toTypedArray<CharSequence>()) { _, i -> kinds[i].second() }.show()
    }

    private fun web(t: String): String? {
        val u = if (Regex("^https?://", RegexOption.IGNORE_CASE).containsMatchIn(t)) t.trim() else "https://" + t.trim()
        return u.takeIf { ' ' !in it && Regex("^https?://[^/\\s]+.*$", RegexOption.IGNORE_CASE).matches(it) }
            ?: null.also { say("That doesn't look like a web address.") }
    }

    private fun askStep() {
        val e = EditText(this).apply { hint = "turn on the office lights"; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES }
        AlertDialog.Builder(this).setTitle("What should I do?")
            .setMessage("Anything you'd say to me: \"remind me in an hour to stretch\", \"do a backflip\", \"will it rain today\", \"tell Sam I'm on my way\". " +
                "Anything else goes to your PC's skills (lights, music, Home Assistant, volume…), so it needs your PC paired in 👥 Friends.")
            .setView(LinearLayout(this).apply { setPadding(dp(20), dp(6), dp(20), 0); addView(e, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)) })
            .setPositiveButton("Add") { _, _ -> e.text.toString().trim().take(300).let { t -> if (t.isNotEmpty()) steps { it.add(Step("ask", t)) } } }.setNegativeButton("Cancel", null).show()
    }

    private fun hook() = ask("Webhook address", "http://homeassistant.local:8123/api/webhook/…") { t ->
        val u = web(t) ?: return@ask
        AlertDialog.Builder(this).setTitle("How?").setItems(arrayOf<CharSequence>("GET (just call it)", "POST (send something)")) { _, i ->
            if (i == 0) steps { it.add(Step("webhook", u, p = "GET")) }
            else {
                val e = EditText(this).apply { hint = "{\"from\": \"bolt\"}"; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE; minLines = 3 }
                AlertDialog.Builder(this).setTitle("What to send (optional)").setView(LinearLayout(this).apply { setPadding(dp(20), dp(6), dp(20), 0)
                    addView(e, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)) })
                    .setPositiveButton("Add") { _, _ -> steps { it.add(Step("webhook", u, p = "POST", b = e.text.toString().take(4000))) } }.setNegativeButton("Cancel", null).show()
            }
        }.show()
    }

    private fun other() {
        val me = edit?.id
        val list = Routines.all().filter { it.id != me }
        if (list.isEmpty()) return say("You don't have another routine yet.")
        AlertDialog.Builder(this).setTitle("Run which?").setItems(list.map { it.name }.toTypedArray<CharSequence>()) { _, i ->
            steps { it.add(Step("routine", list[i].id, n = list[i].name)) }
        }.show()
    }

    private fun waitStep() {
        val opts = listOf(5, 10, 30, 60, 120, 300, 600)
        AlertDialog.Builder(this).setTitle("Wait how long?").setItems(opts.map { if (it < 60) "$it seconds" else "${it / 60} minute" + if (it == 60) "" else "s" }.toTypedArray<CharSequence>()) { _, i ->
            steps { it.add(Step("wait", opts[i].toString())) }
        }.show()
    }

    private fun ringerStep() {
        val opts = listOf("normal" to "🔔 Sound on", "vibrate" to "📳 Vibrate", "silent" to "🔕 Silent")
        AlertDialog.Builder(this).setTitle("Set the ringer to").setItems(opts.map { it.second }.toTypedArray<CharSequence>()) { _, i ->
            steps { it.add(Step("ringer", opts[i].first)) }
            val nm = getSystemService(android.app.NotificationManager::class.java)
            if (!nm.isNotificationPolicyAccessGranted) AlertDialog.Builder(this).setTitle("One more step")
                .setMessage("Android only lets an app change the ringer while Do Not Disturb is on (and put the phone on silent) if you allow it. Turn on Bolt on the next screen.")
                .setPositiveButton("Open settings") { _, _ -> try { startActivity(Intent(android.provider.Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS)) } catch (_: Exception) {} }
                .setNegativeButton("Not now", null).show()
        }.show()
    }

    private fun friend(title: String, done: (String) -> Unit) {
        val list = BotLink.friends()
        when {
            !BotLink.running -> say("${Prefs.name} is still starting up. Try again in a moment.")
            list.isEmpty() -> say("No bot friends yet. Install Bolt on that PC, then pair with it in 👥 Friends.")
            list.size == 1 -> done(list[0].id)
            else -> AlertDialog.Builder(this).setTitle(title).setItems(list.map { Routines.friendName(it.id) + if (BotLink.isOnline(it.id)) "  🟢" else "" }.toTypedArray<CharSequence>()) { _, i -> done(list[i].id) }.show()
        }
    }

    /** What that PC can do for this phone: its routines, shortcuts and apps. */
    private fun pc(fid: String) {
        val who = Routines.friendName(fid)
        val wait = AlertDialog.Builder(this).setMessage("Asking $who what it can do…").setNegativeButton("Cancel", null).show()
        Thread {
            val res = try { Result.success(BotLink.pcMenu(fid)) } catch (e: Exception) { Result.failure(e) }
            main.post {
                if (isFinishing || !wait.isShowing) return@post
                wait.dismiss()
                val o = res.getOrNull()
                if (o == null || !o.optBoolean("ok")) return@post say(Routines.problem(o?.optString("error") ?: res.exceptionOrNull()?.message ?: "", who))
                fun names(k: String) = o.optJSONArray(k)?.let { a: JSONArray -> (0 until a.length()).map { a.optString(it) } } ?: emptyList()
                val rows = names("routines").map { "📋 Run $it" to Step("pc", it, fid, "routine") } + names("shortcuts").map { "📌 Open $it" to Step("pc", it, fid, "shortcut") } +
                    names("scripts").map { "📜 Run the script $it" to Step("pc", it, fid, "script") } + names("apps").map { "🖥 Open $it" to Step("pc", it, fid, "app") }
                if (rows.isEmpty()) say("$who has nothing to open yet.") else pick("On $who", rows)
            }
        }.start()
    }

    @Suppress("DEPRECATION")
    private fun apps() {
        val pm = packageManager
        val rows = pm.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
            .map { it.loadLabel(pm).toString() to it.activityInfo.packageName }.filter { it.second != packageName }.distinctBy { it.second }.sortedBy { it.first.lowercase() }
            .map { (n, p) -> "📱 $n" to Step("app", p, n = n) }
        pick("Open on this phone", rows)
    }

    /** Tick as many as you like, with a search box. */
    private fun pick(title: String, rows: List<Pair<String, Step>>) {
        val chosen = LinkedHashSet<Step>()
        var shown = rows
        val lv = ListView(this)
        fun fill() { lv.adapter = ArrayAdapter(this, android.R.layout.simple_list_item_1, shown.map { (if (it.second in chosen) "✅ " else "⬜ ") + it.first }) }
        lv.setOnItemClickListener { _, _, i, _ ->
            shown[i].second.let { if (!chosen.remove(it)) chosen.add(it) }
            val top = lv.firstVisiblePosition; val y = lv.getChildAt(0)?.top ?: 0
            fill(); lv.setSelectionFromTop(top, y)
        }
        val find = EditText(this).apply {
            hint = "Search"; setSingleLine()
            addTextChangedListener(object : TextWatcher {
                override fun afterTextChanged(s: Editable?) { shown = rows.filter { it.first.contains(s.toString().trim(), true) }; fill() }
                override fun beforeTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
                override fun onTextChanged(a: CharSequence?, b: Int, c: Int, d: Int) {}
            })
        }
        fill()
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(4), dp(16), 0); addView(find)
            addView(lv, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(340))) }
        AlertDialog.Builder(this).setTitle(title).setView(box).setPositiveButton("Add") { _, _ -> if (chosen.isNotEmpty()) steps { it.addAll(chosen) } }
            .setNegativeButton("Cancel", null).show()
    }

    // ------------------------------------------------------------ where
    private fun fine(then: () -> Unit) {
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED) return then()
        afterFine = then
        requestPermissions(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION), REQ_FINE)
    }

    private fun hereNow() = fine {
        val wait = AlertDialog.Builder(this).setMessage("Finding where you are…").setNegativeButton("Cancel", null).show()
        Weather.find(this, exact = true, fresh = true) { l ->
            if (isFinishing || !wait.isShowing) return@find
            wait.dismiss()
            if (l == null || l.accuracy > 500) say("I couldn't tell exactly where you are. Check that Location is on, or go near a window.")
            else { keep(); edit = edit!!.copy(lat = l.latitude, lon = l.longitude, place = edit!!.place.ifEmpty { edit!!.name }); show() }
        }
    }

    private fun address(text: String) {
        Thread {
            @Suppress("DEPRECATION")
            val found = try { Geocoder(this).getFromLocationName(text, 5) ?: emptyList() } catch (_: Exception) { null }
            main.post {
                if (isFinishing || edit == null) return@post
                if (found == null) return@post say("I couldn't reach the phone's address lookup.")
                if (found.isEmpty()) return@post say("I couldn't find that address.")
                AlertDialog.Builder(this).setTitle("Which one?").setItems(found.map { it.getAddressLine(0) ?: "${it.latitude}, ${it.longitude}" }.toTypedArray<CharSequence>()) { _, i ->
                    keep(); edit = edit!!.copy(lat = found[i].latitude, lon = found[i].longitude, place = edit!!.place.ifEmpty { edit!!.name.ifEmpty { text.take(40) } }); show()
                }.show()
            }
        }.start()
    }

    /** What Android wants asked before it'll let us notice these signals. */
    private fun permissions(rs: List<Routine>, then: () -> Unit) {
        val keys = rs.map { Signals.key(it) }
        val bt = if (Build.VERSION.SDK_INT < 31) emptyList() else listOfNotNull(
            Manifest.permission.BLUETOOTH_CONNECT.takeIf { keys.any { "bt:" in it } }, Manifest.permission.BLUETOOTH_SCAN.takeIf { keys.any { it.startsWith("see:bt:") } })
            .filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        val place = keys.any { it.startsWith("wifi:") || it.startsWith("see:wifi:") || (it.startsWith("see:bt:") && Build.VERSION.SDK_INT < 31) }
        val rest = { if (place) permissions(then) else then() }
        if (bt.isEmpty()) return rest()
        afterFine = rest
        requestPermissions(bt.toTypedArray(), REQ_BT)
    }

    @Deprecated("the plain way")
    override fun onActivityResult(code: Int, res: Int, i: Intent?) {
        @Suppress("DEPRECATION") super.onActivityResult(code, res, i)
        if (code != REQ_PICK || res != RESULT_OK || i == null || edit == null) return
        near = i.getBooleanExtra("near", false)
        edit = edit!!.copy(sk = i.getStringExtra("sk") ?: "", sig = i.getStringExtra("sig") ?: "", sigName = i.getStringExtra("name") ?: "")
        show()
    }

    /** Exact location first, then "all the time": Android wants them asked separately. */
    private fun permissions(then: () -> Unit) = fine {
        if (Routines.mayWatch(this) || Build.VERSION.SDK_INT < 29) then()
        else AlertDialog.Builder(this).setTitle("One more step")
            .setMessage("To notice places and Wi-Fi while the app is closed, Android needs location set to \"Allow all the time\" (it counts Wi-Fi names as location).\n\n" +
                "${Prefs.name} only compares them with your routines. It stays on this phone.")
            .setPositiveButton("Continue") { _, _ -> afterFine = then; requestPermissions(arrayOf(Manifest.permission.ACCESS_BACKGROUND_LOCATION), REQ_ALWAYS) }
            .setNegativeButton("Not now") { _, _ -> then() }.show()
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, got: IntArray) {
        super.onRequestPermissionsResult(code, perms, got)
        val then = afterFine ?: return
        if (code != REQ_FINE && code != REQ_ALWAYS && code != REQ_BT) return
        afterFine = null
        if (code == REQ_ALWAYS || code == REQ_BT || checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED) then()
        else if (saveAfter) { saveAfter = false; finishSave() }
        else say("That needs precise location. You can allow it in the phone's Settings → Apps → Bolt → Permissions → Location, or find the place by address.")
    }

    private fun save() {
        keep()
        val r = edit!!
        when {
            r.name.isEmpty() -> say("Give it a name first.")
            Routines.all().any { it.id != r.id && it.name.equals(r.name, true) } -> say("You already have a routine called ${r.name}.")
            r.steps.isEmpty() -> say("Add something for it to do first.")
            r.bySignal && !r.signalled -> say(if (r.sk == "wifi") "Choose the Wi-Fi first." else "Choose the Bluetooth device first.")
            r.signalled -> { saveAfter = true; permissions(listOf(r)) { saveAfter = false; finishSave() } }
            r.byPlace && !r.placed -> say("Choose the place first.")
            r.byPc && r.sig.isEmpty() -> say("Choose the PC first.")
            !r.byPlace -> finishSave()
            else -> { saveAfter = true; permissions { saveAfter = false; finishSave() } }
        }
    }

    private fun finishSave() {
        val r = edit ?: return
        val old = Routines.all().firstOrNull { it.id == r.id }
        Routines.put(r)
        edit = null
        show()
        if (r.byClock && (old == null || old.at != r.at || old.t != r.t || old.every != r.every || old.days != r.days || !old.on)) Routines.baseline(this, r)
        if (r.needsBolt && !Prefs.running) toast("Saved. ${Prefs.name} has to be running for it to start by itself.")
        if (r.signalled) {
            if (old == null || Signals.key(old) != Signals.key(r)) Signals.baseline(this, r, near)
            Routines.arm(this)
            return toast(if (Signals.may(this, r)) "Saved." else "Saved. It can't start by itself until Android allows it.")
        }
        if (!r.placed) return Routines.arm(this)
        if (!Routines.mayWatch(this)) return toast("Saved. It can't start by itself until location is allowed all the time.")
        // If you're there already, "arrive" waits until you've left and come back.
        if (old == null || old.lat != r.lat || old.lon != r.lon) Weather.find(this, exact = true) { l ->
            Routines.setInside(r.id, l != null && Routines.distance(l, r) <= r.radius)
            Routines.arm(this)
        } else Routines.arm(this)
        toast("Saved.")
    }

    companion object { private const val REQ_FINE = 51; private const val REQ_ALWAYS = 52; private const val REQ_BT = 53; private const val REQ_PICK = 54
        private val RANGE = listOf("see", "gone"); private val PHONE = listOf("unlock", "lock", "plug", "unplug", "start") }
}
