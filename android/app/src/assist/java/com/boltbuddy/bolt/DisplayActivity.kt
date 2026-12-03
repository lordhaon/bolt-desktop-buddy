package com.boltbuddy.bolt

import android.app.Activity
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.format.DateFormat
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.widget.Button
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import java.util.Calendar
import java.util.Date
import kotlin.math.abs
import kotlin.math.roundToInt

/**
 * Bolt Assist's home: a smart display built around him. A big clock over his stage, and pages for reminders and
 * timers, today's weather and calendar, and music and Home Assistant devices, with the chat and mic underneath.
 *
 * It pairs with the PC like the phone app (👥 Bot friends: This is my own PC). Reminders, his look and theme come by
 * syncing; weather, calendar, music and devices come from the bolt_assist plugin on the PC (assist/bolt_assist), asked
 * over the same encrypted link. Timers live here on the display.
 */
class DisplayActivity : Activity() {
    private val main = Handler(Looper.getMainLooper())
    private lateinit var stage: StageView
    private lateinit var chat: ChatPanel
    private lateinit var clock: TextView
    private lateinit var date: TextView
    private lateinit var status: TextView
    private lateinit var pageBox: LinearLayout
    private lateinit var pageScroll: ScrollView
    private lateinit var pageCard: FrameLayout
    private lateinit var over: LinearLayout       // the built-in clock and date
    private lateinit var faceBox: FrameLayout     // a plugin's clock face, instead of them
    private val webs = HashMap<String, PluginWeb>()    // plugin pages and faces, made when first shown
    private var displays: List<Plugins.Item> = emptyList()
    private var faces: List<Plugins.Item> = emptyList()
    private var pluginSig = ""
    private var started = false
    private val tabs = ArrayList<Button>()
    private var page = 0
    private var touchedAt = 0L
    private var typing = false                     // the keyboard is up: no page flipping, chat gets the column
    private var dash: JSONObject? = null
    private var dashProblem = ""
    private var dashAt = 0L
    private var polling = false
    private var shown = ""
    private var tone: ToneGenerator? = null

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun dpf(v: Float) = v * resources.displayMetrics.density
    private fun look() = Theme.name() + Prefs.name

    // ------------------------------------------------------------ timers (kept on the display)
    object Timers {
        data class T(val id: Long, val label: String, val end: Long, var rang: Boolean = false)
        val list = ArrayList<T>()
        private var loaded = false

        fun load(a: Activity) {
            if (loaded) return
            loaded = true
            val raw = a.getSharedPreferences("assist", MODE_PRIVATE).getString("timers", "[]") ?: "[]"
            try {
                val arr = JSONArray(raw)
                for (i in 0 until arr.length()) arr.getJSONObject(i).let { list.add(T(it.getLong("id"), it.getString("label"), it.getLong("end"))) }
            } catch (_: Exception) {}
        }

        fun save(a: Activity) {
            val arr = JSONArray()
            for (t in list) arr.put(JSONObject().put("id", t.id).put("label", t.label).put("end", t.end))
            a.getSharedPreferences("assist", MODE_PRIVATE).edit().putString("timers", arr.toString()).apply()
        }

        fun add(a: Activity, secs: Long, label: String = ""): T {
            val t = T(System.currentTimeMillis(), label.ifEmpty { describe(secs) }, System.currentTimeMillis() + secs * 1000)
            list.add(t); save(a); return t
        }

        fun describe(secs: Long) = when {
            secs >= 3600 && secs % 3600 == 0L -> "${secs / 3600} hour"
            secs >= 60 && secs % 60 == 0L -> "${secs / 60} min"
            secs >= 60 -> "${secs / 60} min ${secs % 60} s"
            else -> "$secs s"
        }

        fun left(t: T): String {
            val s = ((t.end - System.currentTimeMillis()) / 1000).coerceAtLeast(0)
            return if (s >= 3600) "%d:%02d:%02d".format(s / 3600, s / 60 % 60, s % 60) else "%d:%02d".format(s / 60, s % 60)
        }
    }

    private val SET_TIMER = Regex("(?:set|start|make)?\\s*(?:a|an)?\\s*(?:timer\\s+(?:for\\s+)?)?(\\d+|a|an|one|half an?)\\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)\\s*(?:timer)?", RegexOption.IGNORE_CASE)
    private val CANCEL_TIMER = Regex("\\b(?:cancel|stop|clear|delete)\\b.*\\btimers?\\b", RegexOption.IGNORE_CASE)

    /** "set a timer for 10 minutes", "5 minute timer", "cancel the timer": timers ring here, on the display. */
    private fun timerWords(text: String): Boolean {
        val low = text.trim().lowercase()
        if (CANCEL_TIMER.containsMatchIn(low)) {
            val n = Timers.list.size
            Timers.list.clear(); Timers.save(this); render()
            chat.boltSays(if (n == 0) "There's no timer running." else if (n == 1) "Timer cancelled." else "All $n timers cancelled.")
            return true
        }
        if (!Regex("\\btimer\\b").containsMatchIn(low)) return false
        val m = SET_TIMER.find(low)
        if (m == null) { chat.boltSays("How long? Say something like \"timer for 10 minutes\"."); return true }
        val n = when (val w = m.groupValues[1]) { "a", "an", "one" -> 1.0; "half a", "half an" -> 0.5; else -> w.toDouble() }
        val unit = m.groupValues[2]
        val secs = (n * when { unit.startsWith("h") -> 3600; unit.startsWith("m") -> 60; else -> 1 }).roundToInt().toLong()
        if (secs !in 1..86_400) { chat.boltSays("That's too long for a timer. Try a reminder instead."); return true }
        val t = Timers.add(this, secs)
        showPage(0)
        chat.boltSays("⏲ ${t.label} timer, starting now!")
        return true
    }

    private fun tickTimers() {
        val now = System.currentTimeMillis()
        var changed = false
        for (t in Timers.list) if (!t.rang && now >= t.end) {
            t.rang = true; changed = true
            BoltService.instance?.let { it.say("⏲ Your ${t.label} timer is done!", 10); it.effect("alert", 4.0) }
            try { (tone ?: ToneGenerator(AudioManager.STREAM_ALARM, 90).also { tone = it }).startTone(ToneGenerator.TONE_CDMA_ALERT_CALL_GUARD, 1500) } catch (_: Exception) {}
        }
        if (Timers.list.removeAll { it.rang && now - it.end > 60_000 }) changed = true
        if (changed) { Timers.save(this); render() }
    }

    // ------------------------------------------------------------ the screen
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        Voice.init(this)
        Timers.load(this)
        shown = look()
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        build()
        if (BoltService.instance == null) BoltService.start(this)
    }

    private fun build() {
        webs.values.forEach { it.destroy() }; webs.clear()
        Plugins.init(this)
        displays = Plugins.all().filter { it.isDisplay }.take(8)
        faces = Plugins.all().filter { it.isFace }.take(12)
        pluginSig = sig()
        val wide = resources.configuration.orientation == Configuration.ORIENTATION_LANDSCAPE
        fun txt(size: Float, color: Int, bold: Boolean = false, mono: Boolean = false) = TextView(this).apply {
            textSize = size; setTextColor(color)
            typeface = Typeface.create(if (mono) Typeface.MONOSPACE else Typeface.DEFAULT, if (bold) Typeface.BOLD else Typeface.NORMAL)
        }

        // ---- the stage, with the clock over it
        stage = StageView(this)
        val stageBox = FrameLayout(this)
        stageBox.addView(stage, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        over = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL; setPadding(0, dp(34), 0, 0) }
        clock = txt(if (wide) 72f else 60f, Theme.text, bold = true, mono = true).apply { setShadowLayer(dpf(10f), 0f, dpf(3f), Theme.deep); gravity = Gravity.CENTER }
        date = txt(18f, Theme.muted).apply { gravity = Gravity.CENTER }
        over.addView(clock); over.addView(date)
        stageBox.addView(over, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP))
        over.setOnLongClickListener { Prefs.init(this); toggleNight(); true }
        over.setOnClickListener { nextFace() }
        // a plugin's face fills the top of the stage, above him; the catcher on top of it takes the taps, so the face is only looked at
        faceBox = FrameLayout(this).apply { visibility = View.GONE; setPadding(0, dp(40), 0, 0) }
        stageBox.addView(faceBox, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT, Gravity.TOP))
        val catcher = View(this).apply {
            setOnClickListener { nextFace() }
            setOnLongClickListener { Prefs.init(this@DisplayActivity); toggleNight(); true }
        }
        faceBox.addView(catcher, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        stageBox.addOnLayoutChangeListener { _, _, top, _, bottom, _, ot, _, ob ->    // the face gets the top ~58%, Bolt the rest
            if (bottom - top != ob - ot) faceBox.layoutParams = faceBox.layoutParams.apply { height = ((bottom - top) * 0.58f).toInt() }
        }
        status = txt(14f, Theme.muted).apply { setPadding(dp(12), dp(8), dp(12), dp(8)) }
        stageBox.addView(status, FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP or Gravity.START))
        val icons = LinearLayout(this).apply { setPadding(0, dp(4), dp(4), 0) }
        fun icon(t: String, what: String, go: () -> Unit) = Button(this).apply {
            text = t; textSize = 16f; contentDescription = what; setOnClickListener { go() }
            background = null; setTextColor(Theme.text); minWidth = dp(44); minimumWidth = dp(44)
            icons.addView(this, LinearLayout.LayoutParams(dp(48), dp(44)))
        }
        icon("🐾", "Pet & games") { startActivity(Intent(this, MainActivity::class.java)) }
        icon("👥", "Bot friends") { startActivity(Intent(this, FriendsActivity::class.java)) }
        icon("⚙", "Settings") { startActivity(Intent(this, SettingsActivity::class.java)) }
        stageBox.addView(icons, FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP or Gravity.END))
        stageBox.background = GradientDrawable().apply { cornerRadius = dpf(16f); setColor(Theme.deep); setStroke(dp(2), Theme.line) }
        stageBox.clipToOutline = true

        // ---- the pages
        val tabRow: View
        tabs.clear()
        val names = listOf("⏰  Reminders", "☀  Today", "🏠  Home") + displays.map { "${it.icon}  ${it.name}" }
        val tabLine = LinearLayout(this)
        val many = names.size > 3                                  // plugin pages too: the row scrolls sideways
        for ((i, t) in names.withIndex()) {
            val bt = Button(this).apply { text = t; textSize = 15f; isAllCaps = false; isSingleLine = true; setOnClickListener { touchedAt = System.currentTimeMillis(); showPage(i) } }
            tabs.add(bt)
            tabLine.addView(bt, if (many) LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { rightMargin = dp(4) }
                else LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        }
        tabRow = if (many) HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; addView(tabLine) } else tabLine
        if (page >= names.size) page = 0
        pageBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(12), dp(10), dp(12), dp(10)) }
        pageScroll = ScrollView(this).apply { addView(pageBox); isFillViewport = true }
        pageCard = FrameLayout(this).apply { addView(pageScroll); Theme.card(this, 16f) }

        chat = ChatPanel(this, home = true)
        chat.intercept = { timerWords(it) }
        chat.view.setPadding(dp(10), dp(4), dp(10), dp(4))
        val chatCard = FrameLayout(this).apply { addView(chat.view); Theme.card(this, 16f) }

        val side = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        side.addView(tabRow)
        val short = resources.configuration.screenHeightDp < 520           // a phone on its side: the page gets most of the column
        side.addView(pageCard, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, if (short && wide) 2.2f else 1.5f).apply { topMargin = dp(4) })
        side.addView(chatCard, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f).apply { topMargin = dp(10) })

        val root = LinearLayout(this).apply {
            orientation = if (wide) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
            setBackgroundColor(Theme.bg); setPadding(dp(12), dp(12), dp(12), dp(12))
        }
        if (wide) {
            root.addView(stageBox, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1.25f))
            root.addView(side, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.MATCH_PARENT, 1f).apply { leftMargin = dp(12) })
        } else {
            root.addView(stageBox, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 0.9f))
            root.addView(side, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1.1f).apply { topMargin = dp(12) })
        }
        if (Build.VERSION.SDK_INT >= 30) {
            val pad = dp(12)
            root.setOnApplyWindowInsetsListener { v, ins ->       // the window draws under the keyboard: make room for it ourselves
                val ime = ins.getInsets(WindowInsets.Type.ime()).bottom
                typing = ime > 0
                v.setPadding(pad, pad, pad, pad + ime)
                val hide = typing && wide                          // on its side the keyboard leaves no room for a page
                tabRow.visibility = if (hide) View.GONE else View.VISIBLE
                pageCard.visibility = if (hide) View.GONE else View.VISIBLE
                if (!typing) main.postDelayed({ chat.refresh() }, 250)   // the chat got shorter again: back to its newest line
                ins
            }
        }
        setContentView(root)
        Theme.skin(root)
        for (t in tabs) t.setPadding(0, dp(6), 0, dp(6))
        for (i in 0 until icons.childCount) icons.getChildAt(i).apply { background = null; setPadding(0, 0, 0, 0) }
        window.statusBarColor = Theme.bg; window.navigationBarColor = Theme.bg
        stage.addOnLayoutChangeListener { _, _, top, _, bottom, _, ot, _, ob -> if (bottom - top != ob - ot) fitBolt(bottom - top) }
        for (t in tabs.drop(3)) t.setPadding(dp(16), dp(6), dp(16), dp(6))
        showPage(page)
        applyFace()
    }

    // ------------------------------------------------------------ plugins: pages and clock faces from the PC
    private fun sig() = (displays + faces).joinToString("|") { it.key + ":" + it.hash }

    private val pluginsChanged: () -> Unit = {
        val d = Plugins.all().filter { it.isDisplay }.take(8)
        val f = Plugins.all().filter { it.isFace }.take(12)
        if ((d + f).joinToString("|") { it.key + ":" + it.hash } != pluginSig) rebuild()
    }

    private fun rebuild() {
        stage.deactivate()
        build()
        if (started) stage.activate()
    }

    private var faceKey: String
        get() = getSharedPreferences("assist", MODE_PRIVATE).getString("face", "") ?: ""
        set(v) { getSharedPreferences("assist", MODE_PRIVATE).edit().putString("face", v).apply() }

    /** Tap the clock: the next face (the built-in one, then the plugins' faces). */
    private fun nextFace() {
        touchedAt = System.currentTimeMillis()
        if (faces.isEmpty()) return
        val order = listOf("") + faces.map { it.key }
        faceKey = order[(order.indexOf(faceKey).coerceAtLeast(0) + 1) % order.size]
        applyFace()
        BoltService.instance?.say(faces.firstOrNull { it.key == faceKey }?.let { "${it.icon} ${it.name}" } ?: "🕐 My clock", 3)
    }

    private fun web(item: Plugins.Item, transparent: Boolean): PluginWeb? = webs[item.key] ?: run {
        val html = Plugins.page(item) ?: return null
        PluginWeb.make(this, item, html, transparent) { showPage(0) }?.also { webs[item.key] = it }
    }

    private fun applyFace() {
        val f = faces.firstOrNull { it.key == faceKey }
        val w = f?.let { web(it, transparent = true) }
        for (i in faceBox.childCount - 1 downTo 0) if (faceBox.getChildAt(i) is android.webkit.WebView) faceBox.removeViewAt(i)
        if (w == null) { over.visibility = View.VISIBLE; faceBox.visibility = View.GONE; return }
        (w.view.parent as? ViewGroup)?.removeView(w.view)
        faceBox.addView(w.view, 0, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        over.visibility = View.GONE; faceBox.visibility = View.VISIBLE
    }

    /** Make him a good size for this screen: about two fifths of his stage's height. */
    private fun fitBolt(h: Int) {
        if (h <= 0) return
        val cells = Robot.GRID_H + Robot.PAD_TOP + Robot.PAD_BOT
        val want = (h * 0.42f / resources.displayMetrics.density / cells).coerceIn(2.5f, 12f)
        if (abs(want - Prefs.size) < 0.25f) return
        Prefs.size = want
        main.postDelayed({ BoltService.instance?.reloadLook() }, 300)
    }

    private fun immersive() {
        if (Build.VERSION.SDK_INT >= 30) {
            window.setDecorFitsSystemWindows(false)          // use the space the hidden bars leave
            window.insetsController?.let {
                it.hide(WindowInsets.Type.statusBars() or WindowInsets.Type.navigationBars())
                it.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            }
        } else {
            @Suppress("DEPRECATION")
            window.decorView.systemUiVisibility = (View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or View.SYSTEM_UI_FLAG_FULLSCREEN or
                View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_LAYOUT_STABLE)
        }
    }

    // ------------------------------------------------------------ night: dim the screen from 10 pm to 7 am
    private var nightOn: Boolean
        get() = getSharedPreferences("assist", MODE_PRIVATE).getBoolean("night", true)
        set(v) { getSharedPreferences("assist", MODE_PRIVATE).edit().putBoolean("night", v).apply() }

    private fun toggleNight() {
        nightOn = !nightOn
        chat.boltSays(if (nightOn) "🌙 I'll dim the screen at night." else "☀ I'll keep the screen bright at night.", speak = false)
        applyNight()
    }

    private fun applyNight() {
        val hr = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
        val dim = nightOn && (hr >= 22 || hr < 7) && System.currentTimeMillis() - touchedAt > 60_000
        val lp = window.attributes
        val want = if (dim) 0.03f else WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE
        if (lp.screenBrightness != want) { lp.screenBrightness = want; window.attributes = lp }
    }

    // ------------------------------------------------------------ every second
    private val second = object : Runnable {
        override fun run() {
            val now = Date()
            clock.text = DateFormat.format(if (DateFormat.is24HourFormat(this@DisplayActivity)) "HH:mm" else "h:mm", now)
            date.text = DateFormat.format("EEEE, MMMM d", now)
            val home = Prefs.shareHome
            status.text = when {
                home.isEmpty() -> "● ${Prefs.name} · not paired"
                BotLink.isOnline(home) -> "● ${Prefs.name} · PC online"
                else -> "● ${Prefs.name} · PC away"
            }
            status.setTextColor(if (home.isNotEmpty() && BotLink.isOnline(home)) Theme.col("#3a9a61") else Theme.muted)
            tickTimers()
            if (page == 0 && Timers.list.isNotEmpty()) render()
            if (!typing && System.currentTimeMillis() - touchedAt > 45_000 && (System.currentTimeMillis() / 1000) % 30 == 0L) showPage((page + 1) % tabs.size.coerceAtLeast(1))
            if (System.currentTimeMillis() - dashAt > 30_000) poll()
            Plugins.refresh()                                  // new or changed pages and faces from the PC (at most every 5 minutes)
            applyNight()
            main.postDelayed(this, 1000 - System.currentTimeMillis() % 1000)
        }
    }

    override fun dispatchTouchEvent(ev: MotionEvent?): Boolean {
        if (ev?.action == MotionEvent.ACTION_DOWN) { touchedAt = System.currentTimeMillis(); applyNight() }
        return super.dispatchTouchEvent(ev)
    }

    override fun onStart() {
        super.onStart()
        started = true
        stage.activate()
        main.post(second)
        Plugins.onChange = pluginsChanged
        Plugins.refresh(now = true)
        webs.values.forEach { it.resume() }
    }

    override fun onResume() {
        super.onResume()
        if (shown != look()) return recreate()
        immersive()
        chat.refresh()
        dashAt = 0
    }

    override fun onWindowFocusChanged(has: Boolean) {
        super.onWindowFocusChanged(has)
        if (has) immersive()
    }

    override fun onStop() {
        started = false
        main.removeCallbacks(second)
        stage.deactivate()
        if (Plugins.onChange === pluginsChanged) Plugins.onChange = null
        webs.values.forEach { it.pause() }
        super.onStop()
    }

    override fun onDestroy() {
        tone?.release(); tone = null
        webs.values.forEach { it.destroy() }; webs.clear()
        super.onDestroy()
    }

    override fun onConfigurationChanged(c: Configuration) {
        super.onConfigurationChanged(c)
        rebuild()
    }

    @Deprecated("old API, fine for this")
    override fun onBackPressed() { if (page != 0) showPage(0) }      // it's a display: back doesn't leave it

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, got: IntArray) {
        super.onRequestPermissionsResult(code, perms, got)
        chat.onPermission(code, got)
    }

    @Deprecated("old API, fine for this")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        chat.onActivityResult(req, res, data)
    }

    // ------------------------------------------------------------ the PC's part (assist/bolt_assist)
    private fun poll() {
        val home = Prefs.shareHome
        dashAt = System.currentTimeMillis()
        if (home.isEmpty() || polling) {
            if (home.isEmpty()) { dashProblem = "pair"; if (page != 0) render() }
            return
        }
        polling = true
        FriendsActivity.ensureServiceAsync(this) {
            Thread {
                val res = try {
                    val o = BotLink.plugin(home, JSONObject().put("op", "call").put("key", "bolt_assist").put("name", "dash").put("data", JSONObject()))
                    if (o.optBoolean("ok")) Result.success(o.optJSONObject("result") ?: JSONObject()) else Result.failure(Exception(o.optString("error")))
                } catch (e: Exception) { Result.failure(Exception("away")) }
                main.post {
                    polling = false
                    res.onSuccess { dash = it; dashProblem = "" }.onFailure { dashProblem = it.message ?: "away" }
                    if (!isFinishing && page != 0) render()
                }
            }.start()
        }
    }

    private fun pcCall(name: String, data: JSONObject) {
        val home = Prefs.shareHome.ifEmpty { return }
        Thread {
            val msg = try {
                val o = BotLink.plugin(home, JSONObject().put("op", "call").put("key", "bolt_assist").put("name", name).put("data", data))
                val r = o.optJSONObject("result")
                if (!o.optBoolean("ok")) o.optString("error") else if (r != null && !r.optBoolean("ok")) r.optString("error") else ""
            } catch (_: Exception) { "I can't reach the PC right now." }
            main.post {
                if (msg.isNotEmpty()) BoltService.instance?.say(msg, 5, speak = false)
                main.postDelayed({ dashAt = 0 }, 1200)            // fresh states in a moment
            }
        }.start()
    }

    // ------------------------------------------------------------ pages
    private fun showPage(i: Int) {
        page = if (i in tabs.indices) i else 0
        tabs.forEachIndexed { k, b -> Theme.button(b, go = k == page) }
        for (k in pageCard.childCount - 1 downTo 0) if (pageCard.getChildAt(k) is android.webkit.WebView) pageCard.removeViewAt(k)
        val item = displays.getOrNull(page - 3)
        val w = item?.let { web(it, transparent = true) }          // see-through, so it sits inside the card like the built-in pages
        if (w != null) {
            (w.view.parent as? ViewGroup)?.removeView(w.view)
            pageCard.addView(w.view, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT).apply { setMargins(dp(3), dp(3), dp(3), dp(3)) })
            pageScroll.visibility = View.GONE
            (tabs[page].parent?.parent as? HorizontalScrollView)?.let { h -> h.post { h.smoothScrollTo(tabs[page].left - dp(20), 0) } }
            return
        }
        if (item != null) page = 0                                   // its page didn't come (yet)
        tabs.forEachIndexed { k, b -> Theme.button(b, go = k == page) }
        pageScroll.visibility = View.VISIBLE
        render()
    }

    private fun render() {
        if (!::pageBox.isInitialized) return
        pageBox.removeAllViews()
        when (page) { 0 -> remindersPage(); 1 -> todayPage(); 2 -> homePage(); else -> return }
        Theme.skin(pageBox)
        for (i in 0 until pageBox.childCount) (pageBox.getChildAt(i) as? ViewGroup)?.let { g -> for (k in 0 until g.childCount) (g.getChildAt(k) as? Button)?.let { if (it.tag == "go") Theme.button(it, true) } }
    }

    private fun head(t: String) = pageBox.addView(TextView(this).apply {
        text = t; textSize = 15f; setTextColor(Theme.head); typeface = Typeface.create(Typeface.MONOSPACE, Typeface.BOLD)
        setPadding(0, if (pageBox.childCount == 0) 0 else dp(12), 0, dp(6)); letterSpacing = 0.06f
    })

    private fun muted(t: String) = pageBox.addView(TextView(this).apply { text = t; textSize = 15f; setTextColor(Theme.muted); setPadding(0, dp(4), 0, dp(4)) })

    /** A row: a chip on the left (a time), then words. */
    private fun row(chipTop: String, chipBottom: String, words: String, extra: View? = null) {
        val r = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(4), 0, dp(4)) }
        val chip = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(dp(6), dp(4), dp(6), dp(4))
            background = GradientDrawable().apply { cornerRadius = dpf(8f); setColor(Theme.col("#1f4a6e")); setStroke(dp(2), Theme.border) }
            addView(TextView(context).apply { text = chipTop; textSize = 15f; setTextColor(Theme.text); typeface = Typeface.create(Typeface.MONOSPACE, Typeface.BOLD); gravity = Gravity.CENTER })
            if (chipBottom.isNotEmpty()) addView(TextView(context).apply { text = chipBottom; textSize = 11f; setTextColor(Theme.muted); gravity = Gravity.CENTER })
        }
        r.addView(chip, LinearLayout.LayoutParams(dp(92), ViewGroup.LayoutParams.WRAP_CONTENT))
        r.addView(TextView(this).apply { text = words; textSize = 17f; setTextColor(Theme.text); setPadding(dp(12), 0, dp(6), 0) },
            LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        if (extra != null) r.addView(extra)
        pageBox.addView(r)
    }

    private fun whenOf(ms: Long, allDay: Boolean = false): Pair<String, String> {
        val c = Calendar.getInstance().apply { timeInMillis = ms }
        val today = Calendar.getInstance()
        val days = ((Calendar.getInstance().apply { timeInMillis = ms; set(Calendar.HOUR_OF_DAY, 12) }.timeInMillis -
            today.apply { set(Calendar.HOUR_OF_DAY, 12) }.timeInMillis) / 86_400_000.0).roundToInt()
        val day = when (days) { 0 -> "Today"; 1 -> "Tomorrow"; else -> DateFormat.format("EEE MMM d", c).toString() }
        val t = if (allDay) "All day" else DateFormat.getTimeFormat(this).format(c.time)
        return t to day
    }

    private fun remindersPage() {
        head("⏲  TIMERS")
        if (Timers.list.isEmpty()) muted("Say \"timer for 10 minutes\", or tap the minutes:")
        for (t in Timers.list.toList()) {
            val x = Button(this).apply { text = "✕"; setOnClickListener { Timers.list.remove(t); Timers.save(this@DisplayActivity); render() } }
            row(if (t.rang) "DONE" else Timers.left(t), "", "${t.label} timer", x)
        }
        val presets = LinearLayout(this)
        for ((label, secs) in listOf("1" to 60L, "5" to 300L, "10" to 600L, "15" to 900L, "30" to 1800L)) {
            presets.addView(Button(this).apply { text = label; textSize = 13f; isSingleLine = true; minWidth = 0; minimumWidth = 0
                setPadding(dp(2), paddingTop, dp(2), paddingBottom); setOnClickListener { Timers.add(this@DisplayActivity, secs); render() } },
                LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        }
        pageBox.addView(presets)

        head("⏰  REMINDERS")
        val now = System.currentTimeMillis()
        val list = Prefs.reminders().filter { it.due > now - 60_000 }.sortedBy { it.due }.take(8)
        if (list.isEmpty()) muted("Nothing coming up. Say \"remind me at 6 pm to feed the cat\".")
        for (r in list) {
            val (t, d) = whenOf(r.due)
            row(t, d, r.text + if (r.repeat != null) "  ↻" else "")
        }
    }

    private fun problemText(): String? = when {
        Prefs.shareHome.isEmpty() || dashProblem == "pair" ->
            "Pair me with your PC: tap 👥, pick your PC, and tick \"This is my own PC\". On the PC, tick \"This is my own device\" and \"Let it use my skills\"."
        dash == null && dashProblem == "away" -> "I can't reach the PC right now."
        dash == null && dashProblem.contains("off for phones") ->
            "On the PC, add the Bolt Assist plugin (assist/bolt_assist) and tick \"📱 Also works from my phone\" for it on the Skills page."
        dash == null && dashProblem == "off" -> "On the PC: Bot friends → this display → tick \"Let it use my skills\"."
        dash == null && dashProblem.isNotEmpty() -> "The PC said: $dashProblem"
        dash == null -> "Asking the PC…"
        else -> null
    }

    private fun todayPage() {
        problemText()?.let { head("☀  TODAY"); muted(it); return }
        val d = dash!!
        val w = d.optJSONObject("weather")
        head("☀  WEATHER" + (w?.optString("place")?.takeIf { it.isNotEmpty() }?.let { "  ·  ${it.uppercase()}" } ?: ""))
        if (w == null || w.has("error")) muted(w?.optString("error") ?: "No weather from the PC.")
        else {
            val deg = w.optString("deg")
            val big = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
            big.addView(TextView(this).apply { text = w.optString("icon"); textSize = 46f })
            big.addView(TextView(this).apply {
                text = "${w.optInt("temp")}$deg"; textSize = 44f; setTextColor(Theme.text); typeface = Typeface.create(Typeface.MONOSPACE, Typeface.BOLD)
                setPadding(dp(12), 0, dp(12), 0)
            })
            big.addView(TextView(this).apply {
                text = "${w.optString("text")}\nFeels like ${w.optInt("feels")}$deg"; textSize = 16f; setTextColor(Theme.muted)
            })
            pageBox.addView(big)
            val days = w.optJSONArray("days") ?: JSONArray()
            val strip = LinearLayout(this).apply { setPadding(0, dp(8), 0, 0) }
            for (i in 0 until minOf(4, days.length())) {
                val o = days.getJSONObject(i)
                val label = if (i == 0) "Today" else DateFormat.format("EEE", java.text.SimpleDateFormat("yyyy-MM-dd", java.util.Locale.US).parse(o.optString("date")) ?: Date()).toString()
                strip.addView(TextView(this).apply {
                    text = "$label\n${o.optString("icon")}\n${o.optInt("hi")}° / ${o.optInt("lo")}°\n💧${o.optInt("rain")}%"
                    textSize = 14f; setTextColor(Theme.text); gravity = Gravity.CENTER; setPadding(dp(4), dp(6), dp(4), dp(6))
                    background = GradientDrawable().apply { cornerRadius = dpf(10f); setColor(Theme.deep); setStroke(dp(1), Theme.line) }
                }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { setMargins(dp(3), 0, dp(3), 0) })
            }
            pageBox.addView(strip)
        }
        head("📅  CALENDAR")
        val ev = d.optJSONArray("events") ?: JSONArray()
        if (ev.length() == 0) muted("Nothing on your calendar for the next few days.")
        for (i in 0 until ev.length()) {
            val e = ev.getJSONObject(i)
            val (t, day) = whenOf(e.optLong("start") * 1000, e.optBoolean("all"))
            row(t, day, e.optString("title"))
        }
    }

    private fun homePage() {
        problemText()?.let { head("🏠  HOME"); muted(it); return }
        val d = dash!!
        head("🎵  NOW PLAYING ON THE PC")
        val m = d.optJSONObject("media")
        if (m == null) muted("Nothing's playing.")
        else {
            pageBox.addView(TextView(this).apply {
                text = (if (m.optString("kind") == "movie") "🎬 " else "♪ ") + m.optString("title") +
                    (m.optString("artist").takeIf { it.isNotEmpty() }?.let { "\n$it" } ?: "")
                textSize = 18f; setTextColor(Theme.text); setPadding(0, dp(2), 0, dp(6))
            })
        }
        if (d.optBoolean("media_control")) {
            val keys = LinearLayout(this)
            for ((label, key) in listOf("⏮" to "prev", "⏯" to "play", "⏭" to "next")) keys.addView(Button(this).apply {
                text = label; textSize = 20f; setOnClickListener { pcCall("media", JSONObject().put("key", key)) }
            }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            pageBox.addView(keys)
        }
        head("💡  DEVICES")
        val devs = d.optJSONArray("devices") ?: JSONArray()
        if (devs.length() == 0) muted("No Home Assistant devices. Connect Home Assistant on the PC, and list devices in the Bolt Assist plugin's settings.")
        val control = d.optBoolean("control")
        var line: LinearLayout? = null
        for (i in 0 until devs.length()) {
            val o = devs.getJSONObject(i)
            if (i % 2 == 0) line = LinearLayout(this).also { pageBox.addView(it) }
            val on = o.optString("state") in listOf("on", "playing", "open", "unlocked", "home")
            val st = o.optString("state") + o.optString("unit").let { if (it.isEmpty()) "" else " $it" }
            line!!.addView(Button(this).apply {
                text = "${o.optString("name")}\n$st"; textSize = 14f; tag = if (on) "go" else null
                isEnabled = control && o.optBoolean("switch")
                setOnClickListener { pcCall("ha", JSONObject().put("entity_id", o.optString("id"))) }
            }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        }
        if (devs.length() % 2 == 1) line?.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f))
        if (devs.length() > 0 && !control) muted("To switch these from here, tick \"Let the display switch those devices\" in the plugin's settings on the PC.")
    }
}
