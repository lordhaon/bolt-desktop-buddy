package com.boltbuddy.bolt

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowInsetsController
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONObject
import java.io.File
import kotlin.math.atan2
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min

/**
 * 🕹️ Game Boy: your RomM Game Boy / Color / Advance games (or a file from the phone), played right here with mGBA,
 * Bolt watching and commenting, saves synced with RomM both ways, and pet XP for playing together.
 */
class GameBoyActivity : Activity() {
    companion object {
        fun open(c: Context) = c.startActivity(Intent(c, GameBoyActivity::class.java))
        private const val PICK = 41
        @Volatile private var running: GbaEmu? = null          // one game at a time, for the whole app
    }

    private val main = Handler(Looper.getMainLooper())
    private lateinit var root: FrameLayout
    private var emu: GbaEmu? = null
    private var buddy: GbaBuddy? = null
    private var screen: GbaView? = null
    private var game: JSONObject? = null                    // the library entry being played
    private var platforms: List<Romm.Platform> = emptyList()
    private var platform: Int? = null
    private var results: List<Romm.Rom> = emptyList()
    private var status = ""
    private var listBox: LinearLayout? = null
    private var statusView: TextView? = null
    private var search = ""
    private var padKeys = 0
    private var padFast = false
    fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        GbaStore.init(this)
        root = FrameLayout(this)
        setContentView(root)
        GbaBuddy.findEyes()
        showLibrary()
        if (GbaStore.rommToken.isNotBlank()) loadPlatforms()
    }

    // ================================================================== the library
    private fun showLibrary() {
        window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        showBars(true)
        screen = null
        root.removeAllViews()
        val scroll = ScrollView(this)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        scroll.addView(col)
        root.addView(scroll)
        Ui.screen(this, root)
        val h = Ui.header(this, "🕹️", "Game Boy", "Play with ${Prefs.name}  ·  ⭐ ${GbaStore.xpToday()}/40 XP together today")
        h.actions.addView(Ui.round(this, "＋", "Add a game file from the phone") { pickFile() }, Ui.roundLp(this))
        col.addView(h.view)

        if (GbaStore.rommToken.isBlank() || GbaStore.rommUrl.isBlank()) col.addView(setupCard())
        else {
            col.addView(Ui.section(this, "RomM"))
            val chips = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            fun chip(label: String, id: Int?) = chips.addView(TextView(this).apply {
                text = label; textSize = 13f; setTextColor(if (platform == id) Color.WHITE else Theme.text)
                setPadding(dp(12), dp(7), dp(12), dp(7))
                background = Ui.ripple(this@GameBoyActivity, if (platform == id) Theme.go else Theme.btn, Theme.line, 16)
                isClickable = true; setOnClickListener { platform = id; findGames(); showLibrary() }
            }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { marginEnd = dp(6) })
            chip("All", null)
            platforms.forEach { chip("${it.name} (${it.count})", it.id) }
            col.addView(HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; addView(chips) })
            val find = EditText(this).apply {
                hint = "Search your games"; setText(search); setSingleLine(); textSize = 15f; setTextColor(Theme.text); setHintTextColor(Theme.muted)
                background = Ui.card(this@GameBoyActivity, 12); setPadding(dp(12), dp(10), dp(12), dp(10))
                imeOptions = EditorInfo.IME_ACTION_SEARCH
                setOnEditorActionListener { v, _, _ -> search = v.text.toString().trim(); findGames(); true }
            }
            col.addView(find, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(8) })
            statusView = TextView(this).apply { textSize = 12.5f; setTextColor(Theme.muted); setPadding(dp(4), dp(8), dp(4), dp(4)); text = status }
            col.addView(statusView)
            listBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            col.addView(listBox)
            fillResults()
        }

        val mine = GbaStore.games().filter { File(it.optString("file")).exists() }.sortedByDescending { it.optLong("last") }
        if (mine.isNotEmpty()) {
            col.addView(Ui.section(this, "On this phone"))
            mine.forEach { g ->
                val r = g.optJSONObject("romm")
                col.addView(gameRow(g.optString("title"), (if (r != null) "☁ RomM · " else "📁 ") + sizeText(File(g.optString("file")).length()), true,
                    { play(g) }, { GbaStore.removeGame(g.optString("file")); File(g.optString("file")).delete(); showLibrary() }))
            }
        }

        col.addView(Ui.section(this, "${Prefs.name} and you"))
        col.addView(optionRow("💬", "How much ${Prefs.name} comments", GbaStore.commentary) {
            GbaStore.commentary = GbaStore.LEVELS[(GbaStore.LEVELS.indexOf(GbaStore.commentary) + 1) % GbaStore.LEVELS.size]; showLibrary()
        })
        col.addView(optionRow("👀", "Let him look at the screen", if (GbaStore.vision) "On" + (GbaBuddy.visionModel?.let { " · $it" } ?: "") else "Off") {
            GbaStore.vision = !GbaStore.vision; GbaBuddy.findEyes(); showLibrary()
        })
        col.addView(optionRow("⭐", "Pet XP for playing together", if (GbaStore.xpOn) "On" else "Off") { GbaStore.xpOn = !GbaStore.xpOn; showLibrary() })
        if (GbaStore.rommToken.isNotBlank()) {
            col.addView(optionRow("☁", "Sync saves with RomM", if (GbaStore.sync) "On" else "Off") { GbaStore.sync = !GbaStore.sync; showLibrary() })
            col.addView(optionRow("🔑", "RomM server and token", GbaStore.rommUrl.removePrefix("https://").removePrefix("http://")) {
                GbaStore.rommToken = ""; showLibrary()
            })
        }
        col.addView(TextView(this).apply {
            text = "Touch controls on the screen, or a Bluetooth controller. Saves stay on the phone and sync with RomM when you stop. " +
                "Emulator: mGBA (MPL-2.0, mgba.io). Bring your own games."
            textSize = 11.5f; setTextColor(Theme.muted); setPadding(dp(4), dp(14), dp(4), dp(20))
        })
    }

    private fun setupCard(): View {
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; background = Ui.card(this@GameBoyActivity); setPadding(dp(14), dp(12), dp(14), dp(14))
        }
        card.addView(TextView(this).apply {
            text = "Connect your RomM"; textSize = 16f; setTextColor(Theme.text); paint.isFakeBoldText = true
        })
        card.addView(TextView(this).apply {
            text = "Make a token in RomM (Administration → Client API Tokens) with roms.read, platforms.read, assets.read and " +
                "assets.write, then paste it here. Or skip this and add game files with ＋."
            textSize = 12.5f; setTextColor(Theme.muted); setPadding(0, dp(4), 0, dp(8))
        })
        fun field(hint: String, value: String, secret: Boolean) = EditText(this).apply {
            this.hint = hint; setText(value); setSingleLine(); textSize = 15f; setTextColor(Theme.text); setHintTextColor(Theme.muted)
            background = Ui.shape(this@GameBoyActivity, Theme.bg, Theme.line, 10); setPadding(dp(12), dp(10), dp(12), dp(10))
            inputType = if (secret) InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD else InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
        }
        val url = field("https://your-romm:8443", GbaStore.rommUrl, false)
        val tok = field("RomM API token (rmm_…)", "", true)
        card.addView(url)
        card.addView(tok, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(8) })
        val msg = TextView(this).apply { textSize = 12.5f; setTextColor(Theme.muted); setPadding(0, dp(6), 0, 0) }
        card.addView(msg)
        card.addView(TextView(this).apply {
            text = "Connect"; textSize = 15f; gravity = Gravity.CENTER; setTextColor(Color.WHITE); setPadding(0, dp(10), 0, dp(10))
            background = Ui.ripple(this@GameBoyActivity, Theme.go, Theme.accent, 12); isClickable = true
            setOnClickListener {
                val u = url.text.toString().trim().trimEnd('/'); val t = tok.text.toString().trim()
                if (!u.startsWith("http")) { msg.text = "The address starts with https://"; return@setOnClickListener }
                if (t.isEmpty()) { msg.text = "Paste the token too."; return@setOnClickListener }
                msg.text = "Checking…"
                Thread {
                    val err = try { Romm(u, t).platforms(); null } catch (e: Exception) { e.message ?: "That didn't work." }
                    main.post {
                        if (err != null) msg.text = "⚠ $err"
                        else { GbaStore.rommUrl = u; GbaStore.rommToken = t; loadPlatforms(); showLibrary() }
                    }
                }.start()
            }
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(10) })
        return card
    }

    private fun optionRow(icon: String, title: String, value: String, on: () -> Unit) = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
        setPadding(dp(12), dp(11), dp(12), dp(11)); background = Ui.ripple(this@GameBoyActivity, Theme.field, Theme.line, 12)
        isClickable = true; setOnClickListener { on() }
        addView(TextView(context).apply { text = icon; textSize = 17f }, LinearLayout.LayoutParams(dp(32), ViewGroup.LayoutParams.WRAP_CONTENT))
        addView(TextView(context).apply { text = title; textSize = 14.5f; setTextColor(Theme.text) }, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        addView(TextView(context).apply { text = value; textSize = 13f; setTextColor(Theme.accent); maxLines = 1 })
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(6) }
    }

    private fun gameRow(title: String, sub: String, local: Boolean, on: () -> Unit, remove: (() -> Unit)? = null) = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
        setPadding(dp(12), dp(10), dp(8), dp(10)); background = Ui.ripple(this@GameBoyActivity, Theme.field, Theme.line, 12)
        isClickable = true; setOnClickListener { on() }
        val words = LinearLayout(context).apply { orientation = LinearLayout.VERTICAL }
        words.addView(TextView(context).apply { text = title; textSize = 15f; setTextColor(Theme.text); maxLines = 2 })
        words.addView(TextView(context).apply { text = sub; textSize = 12f; setTextColor(Theme.muted) })
        addView(words, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        addView(TextView(context).apply { text = if (local) "▶" else "☁▶"; textSize = 16f; setTextColor(Theme.accent); setPadding(dp(8), 0, dp(4), 0) })
        if (remove != null) setOnLongClickListener {
            android.app.AlertDialog.Builder(this@GameBoyActivity).setTitle("Remove $title from this phone?")
                .setMessage("Its saves stay (and are on RomM if it's a RomM game).")
                .setPositiveButton("Remove") { _, _ -> remove() }.setNegativeButton("Keep", null).show()
            true
        }
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(6) }
    }

    private fun sizeText(b: Long) = if (b >= 1 shl 20) "%.1f MB".format(b / 1048576.0) else "${b / 1024} KB"

    private fun setStatus(t: String) { status = t; statusView?.text = t }

    private fun loadPlatforms() {
        setStatus("Looking in RomM…")
        Thread {
            try {
                val p = Romm.mine().platforms()
                main.post { platforms = p; findGames(); if (screen == null) showLibrary() }
            } catch (e: Exception) { main.post { setStatus("⚠ ${e.message}") } }
        }.start()
    }

    private fun findGames() {
        val ids = platform?.let { listOf(it) } ?: platforms.map { it.id }
        if (ids.isEmpty()) { setStatus(if (platforms.isEmpty()) "No Game Boy games on your RomM yet." else ""); return }
        setStatus("Looking…")
        val q = search
        Thread {
            try {
                val r = Romm.mine().roms(ids, q)
                main.post {
                    results = r
                    setStatus("${r.size} game${if (r.size == 1) "" else "s"}. Tap one to play.")
                    fillResults()
                }
            } catch (e: Exception) { main.post { setStatus("⚠ ${e.message}") } }
        }.start()
    }

    private fun fillResults() {
        val box = listBox ?: return
        box.removeAllViews()
        val names = platforms.associate { it.id to it.name }
        val have = GbaStore.games().mapNotNull { it.optJSONObject("romm")?.optInt("id") }.toSet()
        results.forEach { r ->
            box.addView(gameRow(r.name, (names[r.platformId] ?: r.platform.uppercase()) + " · " + sizeText(r.size) +
                if (r.id in have) " · on this phone" else "", r.id in have, { playRomm(r) }))
        }
    }

    // ================================================================== getting a game
    private fun pickFile() {
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), PICK)
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        val uri = data?.data ?: return
        if (req != PICK || res != RESULT_OK) return
        Thread {
            try {
                val name = (contentResolver.query(uri, null, null, null, null)?.use { c ->
                    if (c.moveToFirst()) c.getString(c.getColumnIndexOrThrow(android.provider.OpenableColumns.DISPLAY_NAME)) else null
                } ?: "game.gba").replace(Regex("[\\\\/:*?\"<>|]"), "_")
                if (!(Gba.EXTS + ".zip").any { name.lowercase().endsWith(it) }) throw IllegalArgumentException("Pick a .gba, .gb, .gbc or .zip file.")
                val dest = File(GbaStore.dir(this, "files"), name)
                contentResolver.openInputStream(uri)!!.use { i -> dest.outputStream().use { i.copyTo(it) } }
                val (bytes, inner) = Gba.readRom(dest)
                val title = Gba.headerTitle(bytes, inner).ifBlank { dest.nameWithoutExtension }
                val g = JSONObject().put("file", dest.absolutePath).put("title", title).put("last", System.currentTimeMillis())
                GbaStore.putGame(g)
                main.post { play(g) }
            } catch (e: Exception) { main.post { setStatus("⚠ ${e.message}"); showLibrary() } }
        }.start()
    }

    private fun playRomm(r: Romm.Rom) {
        setStatus("☁ Getting ${r.name}…")
        Thread {
            try {
                val dir = File(GbaStore.dir(this, "romm"), r.id.toString())
                val f = Romm.mine().download(r, dir) { got, total ->
                    if (total > 0) main.post { setStatus("☁ Downloading ${r.name}… ${got * 100 / total}%") }
                }
                val g = JSONObject().put("file", f.absolutePath).put("title", r.name).put("romm", r.json()).put("last", System.currentTimeMillis())
                GbaStore.putGame(g)
                main.post { play(g) }
            } catch (e: Exception) { main.post { setStatus("⚠ ${e.message}") } }
        }.start()
    }

    // ================================================================== playing
    private fun play(g: JSONObject) {
        val file = File(g.optString("file"))
        val saves = GbaStore.dir(this, "saves")
        val rom = g.optJSONObject("romm")
        setStatus(if (rom != null && GbaStore.sync) "☁ Syncing your save from RomM…" else "Starting…")
        Thread {
            var note = ""
            if (rom != null && GbaStore.sync) try {
                Romm.pull(rom.getInt("id"), File(saves, file.nameWithoutExtension + ".sav"), File(saves, file.nameWithoutExtension + ".state"))
            } catch (e: Exception) { note = "Couldn't get your RomM save (${e.message}). Playing with the one on this phone." }
            try {
                running?.stop(); running = null
                val e = GbaEmu(file, saves)
                main.post { begin(g, e, note) }
            } catch (e: Throwable) { main.post { setStatus("⚠ Couldn't start it: ${e.message}") } }
        }.start()
    }

    private fun begin(g: JSONObject, e: GbaEmu, note: String) {
        g.put("last", System.currentTimeMillis()); GbaStore.putGame(g)
        emu = e; running = e; game = g
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        showBars(false)
        root.removeAllViews()
        root.setPadding(0, 0, 0, 0)
        root.setOnApplyWindowInsetsListener(null)
        root.setBackgroundColor(Color.BLACK)
        val v = GbaView(this, e)
        screen = v
        root.addView(v, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        val title = g.optString("title").ifBlank { e.title }
        val b = GbaBuddy(title, { line -> v.bubble(line); Voice.say(line) }, { v.toast(it) })
        buddy = b
        e.onFrame = { b.frame(it) }
        e.onNewFrame = { v.postInvalidateOnAnimation() }
        e.onError = { msg -> main.post { v.toast("⚠ $msg") } }
        val file = g.optString("file")
        if (!GbaStore.played(file)) { GbaStore.markPlayed(file); b.newGame() }
        if (note.isNotEmpty()) v.toast(note, 6000)
    }

    /** Stop the game, send the save to RomM, and go back to the list. */
    private fun quit() {
        val e = emu ?: return showLibrary()
        val g = game
        emu = null; buddy = null; running = null
        e.stop()
        val rom = g?.optJSONObject("romm")
        showLibrary()
        if (rom != null && GbaStore.sync) {
            setStatus("☁ Sending your save to RomM…")
            Thread {
                val msg = try {
                    val what = Romm.push(rom.getInt("id"), e.sav, e.stateFile, e.stem)
                    if (what.isEmpty()) "Nothing new to send to RomM." else "☁ Your $what ${if (" and " in what) "are" else "is"} on RomM."
                } catch (x: Exception) { "⚠ Couldn't send your save to RomM: ${x.message}. It's safe on this phone; it'll go next time." }
                main.post { setStatus(msg) }
            }.start()
        }
    }

    override fun onPause() {
        super.onPause()
        emu?.paused = true
    }

    override fun onResume() {
        super.onResume()
        emu?.let { if (screen?.userPaused != true) it.paused = false }
    }

    override fun onDestroy() {
        if (isFinishing) quit()
        super.onDestroy()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (emu != null) quit() else @Suppress("DEPRECATION") super.onBackPressed()
    }

    private fun showBars(show: Boolean) {
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            window.insetsController?.let {
                if (show) it.show(WindowInsets.Type.systemBars())
                else { it.hide(WindowInsets.Type.systemBars()); it.systemBarsBehavior = WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE }
            }
        } else {
            @Suppress("DEPRECATION")
            window.decorView.systemUiVisibility = if (show) 0 else
                (View.SYSTEM_UI_FLAG_FULLSCREEN or View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY)
        }
    }

    override fun onConfigurationChanged(c: Configuration) {
        super.onConfigurationChanged(c)
        screen?.requestLayout()
    }

    // ---- controllers
    private val PADMAP = mapOf(
        KeyEvent.KEYCODE_BUTTON_A to Gba.A, KeyEvent.KEYCODE_BUTTON_B to Gba.B, KeyEvent.KEYCODE_BUTTON_X to Gba.B,
        KeyEvent.KEYCODE_BUTTON_Y to Gba.A, KeyEvent.KEYCODE_BUTTON_L1 to Gba.L, KeyEvent.KEYCODE_BUTTON_R1 to Gba.R,
        KeyEvent.KEYCODE_BUTTON_START to Gba.START, KeyEvent.KEYCODE_BUTTON_SELECT to Gba.SELECT,
        KeyEvent.KEYCODE_DPAD_UP to Gba.UP, KeyEvent.KEYCODE_DPAD_DOWN to Gba.DOWN, KeyEvent.KEYCODE_DPAD_LEFT to Gba.LEFT,
        KeyEvent.KEYCODE_DPAD_RIGHT to Gba.RIGHT, KeyEvent.KEYCODE_ENTER to Gba.START)

    override fun dispatchKeyEvent(ev: KeyEvent): Boolean {
        val e = emu ?: return super.dispatchKeyEvent(ev)
        val down = ev.action == KeyEvent.ACTION_DOWN
        if (ev.keyCode == KeyEvent.KEYCODE_BUTTON_R2) { padFast = down; e.fast = down || screen?.fastHeld == true; return true }
        val id = PADMAP[ev.keyCode] ?: return super.dispatchKeyEvent(ev)
        padKeys = if (down) padKeys or (1 shl id) else padKeys and (1 shl id).inv()
        screen?.applyKeys()
        return true
    }

    private var axisKeys = 0
    override fun onGenericMotionEvent(ev: MotionEvent): Boolean {
        val e = emu
        if (e == null || ev.source and InputDevice.SOURCE_JOYSTICK != InputDevice.SOURCE_JOYSTICK) return super.onGenericMotionEvent(ev)
        val x = ev.getAxisValue(MotionEvent.AXIS_X).let { if (it == 0f) ev.getAxisValue(MotionEvent.AXIS_HAT_X) else it }
        val y = ev.getAxisValue(MotionEvent.AXIS_Y).let { if (it == 0f) ev.getAxisValue(MotionEvent.AXIS_HAT_Y) else it }
        var k = 0
        if (x < -0.4f) k = k or (1 shl Gba.LEFT) else if (x > 0.4f) k = k or (1 shl Gba.RIGHT)
        if (y < -0.4f) k = k or (1 shl Gba.UP) else if (y > 0.4f) k = k or (1 shl Gba.DOWN)
        axisKeys = k
        padFast = ev.getAxisValue(MotionEvent.AXIS_RTRIGGER) > 0.5f || ev.getAxisValue(MotionEvent.AXIS_GAS) > 0.5f
        e.fast = padFast || screen?.fastHeld == true
        screen?.applyKeys()
        return true
    }

    fun padMask() = padKeys or axisKeys

    // ---- from the screen's buttons
    fun saveState() {
        val e = emu ?: return
        buddy?.event("save")
        e.saveState { ok -> main.post { screen?.toast(if (ok) "💾 Saved state" else "⚠ Couldn't save the state") } }
    }

    fun loadState() {
        val e = emu ?: return
        buddy?.event("load")
        e.loadState { ok -> main.post { screen?.toast(if (ok) "📂 Loaded state" else "⚠ No save state for this game (or it doesn't fit)") } }
    }

    fun fastChanged(held: Boolean) { emu?.fast = held || padFast; if (held) buddy?.event("fast") }
    fun leave() = quit()
    val sessionMinutes get() = ((buddy?.played ?: 0.0) / 60).toInt()
}

/** The game picture, the touch controls (portrait: under the picture; landscape: either side) and Bolt's lines. */
@SuppressLint("ViewConstructor")
class GbaView(private val act: GameBoyActivity, private val emu: GbaEmu) : View(act) {
    private val d = resources.displayMetrics.density
    private fun dp(v: Float) = v * d
    private val pic = Paint().apply { isFilterBitmap = false }
    private val btn = Paint(Paint.ANTI_ALIAS_FLAG)
    private val txt = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE; textAlign = Paint.Align.CENTER; isFakeBoldText = true }
    private val bub = Paint(Paint.ANTI_ALIAS_FLAG)
    private val dst = RectF()
    private val src = Rect()

    private class Btn(val id: Int, val label: String, var cx: Float = 0f, var cy: Float = 0f, var r: Float = 0f, val pill: Boolean = false)
    private val dpad = RectF()
    private var dpadR = 0f
    private val buttons = listOf(Btn(Gba.A, "A"), Btn(Gba.B, "B"), Btn(Gba.L, "L", pill = true), Btn(Gba.R, "R", pill = true),
        Btn(Gba.SELECT, "SELECT", pill = true), Btn(Gba.START, "START", pill = true))
    // the top row: actions, not game buttons
    private val tools = listOf("✕" to "back", "⏸" to "pause", "💾" to "save", "📂" to "load", "⏩" to "fast")
    private val toolRects = tools.map { RectF() }
    private val toolDown = HashMap<Int, Int>()          // pointer id -> tool index

    var userPaused = false; private set
    var fastHeld = false; private set
    private var touchKeys = 0
    private var bubbleText = ""; private var bubbleUntil = 0L
    private var toastText = ""; private var toastUntil = 0L

    fun bubble(line: String) { bubbleText = "${Prefs.name}: $line"; bubbleUntil = System.currentTimeMillis() + max(6000L, line.length * 80L); invalidate() }
    fun toast(t: String, ms: Long = 2500) { toastText = t; toastUntil = System.currentTimeMillis() + ms; invalidate(); postInvalidateDelayed(ms + 50) }

    fun applyKeys() { emu.keys = touchKeys or act.padMask() }

    override fun onSizeChanged(w: Int, h: Int, ow: Int, oh: Int) = layoutControls(w.toFloat(), h.toFloat())

    private fun layoutControls(w: Float, h: Float) {
        val land = w > h
        val top = dp(44f)
        // the picture: as big as fits, whole steps when it's at least 1x
        val aw = if (land) w - dp(340f) else w - dp(16f)
        val ah = if (land) h - top - dp(8f) else min(h * 0.48f, h - top - dp(300f))
        var k = min(aw / 240f, max(ah, dp(120f)) / 160f)
        if (k >= 1f) k = k.toInt().toFloat().coerceAtLeast(1f)
        val pw = 240f * k; val ph = 160f * k
        val px = (w - pw) / 2f; val py = if (land) top + (h - top - ph) / 2f else top
        dst.set(px, py, px + pw, py + ph)
        val tw = dp(40f); val gap = dp(8f)
        var tx = w - gap - tw
        for (i in tools.indices.reversed()) { toolRects[i].set(tx, dp(4f), tx + tw, dp(4f) + tw); tx -= tw + gap }
        toolRects[0].offsetTo(gap, dp(4f))                          // ✕ on the left
        val r = dp(34f)
        if (land) {
            dpadR = min(dp(78f), (dst.left - dp(24f)) / 2f)
            dpad.set(dp(16f), h * 0.58f - dpadR, dp(16f) + dpadR * 2, h * 0.58f + dpadR)
            val rx = w - dp(16f) - r * 3.2f
            place(Gba.A, rx + r * 2.3f, h * 0.52f, r); place(Gba.B, rx + r * 0.8f, h * 0.52f + r * 1.3f, r)
            place(Gba.L, dp(16f) + dp(50f), top + dp(20f), dp(20f)); place(Gba.R, w - dp(16f) - dp(50f), top + dp(20f), dp(20f))
            place(Gba.SELECT, dst.left - dp(60f), h - dp(28f), dp(15f)); place(Gba.START, dst.right + dp(60f), h - dp(28f), dp(15f))
        } else {
            val cy = (dst.bottom + h) / 2f + dp(10f)
            dpadR = min(dp(82f), w * 0.2f)
            dpad.set(dp(22f), cy - dpadR, dp(22f) + dpadR * 2, cy + dpadR)
            place(Gba.A, w - dp(30f) - r, cy - r * 0.6f, r); place(Gba.B, w - dp(30f) - r * 3.4f, cy + r * 0.7f, r)
            place(Gba.L, dp(16f) + dp(52f), dst.bottom + dp(30f), dp(20f)); place(Gba.R, w - dp(16f) - dp(52f), dst.bottom + dp(30f), dp(20f))
            place(Gba.SELECT, w / 2f - dp(52f), h - dp(40f), dp(16f)); place(Gba.START, w / 2f + dp(52f), h - dp(40f), dp(16f))
        }
    }

    private fun place(id: Int, x: Float, y: Float, r: Float) { buttons.first { it.id == id }.apply { cx = x; cy = y; this.r = r } }

    override fun onDraw(c: Canvas) {
        val f = emu.frame
        if (f != null) {
            src.set(0, 0, min(emu.frameW, f.width), min(emu.frameH, f.height))
            c.drawBitmap(f, src, dst, pic)
        }
        val a = GbaStore.controlsAlpha
        // d-pad
        btn.style = Paint.Style.FILL
        btn.color = Color.argb(a / 2, 60, 66, 80)
        c.drawCircle(dpad.centerX(), dpad.centerY(), dpadR, btn)
        val arm = dpadR * 0.36f
        for ((dx, dy, id) in listOf(Triple(0, -1, Gba.UP), Triple(0, 1, Gba.DOWN), Triple(-1, 0, Gba.LEFT), Triple(1, 0, Gba.RIGHT))) {
            btn.color = if (emu.keys shr id and 1 == 1) Color.argb(a + 60, 110, 198, 255) else Color.argb(a, 120, 126, 140)
            val cx = dpad.centerX() + dx * dpadR * 0.58f; val cy = dpad.centerY() + dy * dpadR * 0.58f
            c.drawRoundRect(cx - arm, cy - arm, cx + arm, cy + arm, dp(6f), dp(6f), btn)
        }
        for (b in buttons) {
            val on = emu.keys shr b.id and 1 == 1
            btn.color = if (on) Color.argb(min(255, a + 60), 110, 198, 255) else Color.argb(a, 120, 126, 140)
            if (b.pill) c.drawRoundRect(b.cx - b.r * 2.4f, b.cy - b.r, b.cx + b.r * 2.4f, b.cy + b.r, b.r, b.r, btn)
            else c.drawCircle(b.cx, b.cy, b.r, btn)
            txt.textSize = if (b.pill) b.r * 0.8f else b.r * 0.9f
            txt.alpha = min(255, a + 80)
            c.drawText(b.label, b.cx, b.cy + txt.textSize * 0.35f, txt)
        }
        // the top row
        txt.alpha = 255
        for (i in tools.indices) {
            val r = toolRects[i]
            val lit = (tools[i].second == "pause" && userPaused) || (tools[i].second == "fast" && fastHeld)
            btn.color = if (lit) Color.argb(200, 47, 125, 79) else Color.argb(150, 42, 47, 58)
            c.drawRoundRect(r, dp(10f), dp(10f), btn)
            txt.textSize = dp(17f)
            c.drawText(if (tools[i].second == "pause" && userPaused) "▶" else tools[i].first, r.centerX(), r.centerY() + dp(6f), txt)
        }
        val now = System.currentTimeMillis()
        if (userPaused) label(c, "⏸ Paused", dst.centerX(), dst.centerY(), dp(18f))
        if (now < toastUntil) label(c, toastText, dst.centerX(), dst.bottom - dp(18f), dp(13f))
        if (now < bubbleUntil) {
            label(c, bubbleText, width / 2f, dst.top + dp(22f), dp(14f), wrap = true)
            postInvalidateDelayed(bubbleUntil - now + 50)
        }
    }

    private fun label(c: Canvas, t: String, x: Float, y: Float, size: Float, wrap: Boolean = false) {
        txt.textSize = size; txt.isFakeBoldText = !wrap
        val maxW = width - dp(40f)
        val lines = if (!wrap) listOf(t) else {
            val out = ArrayList<String>(); var cur = ""
            for (word in t.split(' ')) { val n = if (cur.isEmpty()) word else "$cur $word"; if (txt.measureText(n) > maxW && cur.isNotEmpty()) { out.add(cur); cur = word } else cur = n }
            if (cur.isNotEmpty()) out.add(cur); out
        }
        val lh = size * 1.3f
        val w = lines.maxOf { txt.measureText(it) } + dp(20f)
        val h = lh * lines.size + dp(10f)
        bub.color = Color.argb(200, 15, 23, 32)
        c.drawRoundRect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, dp(10f), dp(10f), bub)
        lines.forEachIndexed { i, l -> c.drawText(l, x, y - h / 2 + dp(5f) + lh * (i + 0.78f), txt) }
        txt.isFakeBoldText = true
    }

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(ev: MotionEvent): Boolean {
        val i = ev.actionIndex
        when (ev.actionMasked) {
            MotionEvent.ACTION_DOWN, MotionEvent.ACTION_POINTER_DOWN -> {
                val t = toolRects.indexOfFirst { it.contains(ev.getX(i), ev.getY(i)) }
                if (t >= 0) {
                    toolDown[ev.getPointerId(i)] = t
                    if (tools[t].second == "fast") { fastHeld = true; act.fastChanged(true) }
                    performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
                    invalidate()
                }
            }
            MotionEvent.ACTION_UP, MotionEvent.ACTION_POINTER_UP, MotionEvent.ACTION_CANCEL -> {
                val t = toolDown.remove(ev.getPointerId(i))
                if (t != null) {
                    when (tools[t].second) {
                        "fast" -> { fastHeld = false; act.fastChanged(false) }
                        "back" -> if (ev.actionMasked != MotionEvent.ACTION_CANCEL && toolRects[t].contains(ev.getX(i), ev.getY(i))) act.leave()
                        "pause" -> { userPaused = !userPaused; emu.paused = userPaused }
                        "save" -> act.saveState()
                        "load" -> act.loadState()
                    }
                    invalidate()
                }
                if (ev.actionMasked == MotionEvent.ACTION_CANCEL) toolDown.clear()
            }
        }
        // the game buttons: whatever every finger still down is on
        var k = 0
        val up = if (ev.actionMasked == MotionEvent.ACTION_UP || ev.actionMasked == MotionEvent.ACTION_POINTER_UP) i else -1
        if (ev.actionMasked != MotionEvent.ACTION_CANCEL) for (p in 0 until ev.pointerCount) {
            if (p == up || ev.getPointerId(p) in toolDown) continue
            k = k or hit(ev.getX(p), ev.getY(p))
        }
        if (k and touchKeys.inv() != 0) performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
        if (k != touchKeys) { touchKeys = k; applyKeys(); invalidate() }
        return true
    }

    private fun hit(x: Float, y: Float): Int {
        val dx = x - dpad.centerX(); val dy = y - dpad.centerY()
        val dist = hypot(dx, dy)
        if (dist < dpadR * 1.35f && dist > dpadR * 0.12f) {               // 8 ways, a little past the edge still counts
            val ang = Math.toDegrees(atan2(dy.toDouble(), dx.toDouble()))
            var k = 0
            if (ang in -67.5..67.5) k = k or (1 shl Gba.RIGHT)
            if (ang >= 112.5 || ang <= -112.5) k = k or (1 shl Gba.LEFT)
            if (ang in 22.5..157.5) k = k or (1 shl Gba.DOWN)
            if (ang in -157.5..-22.5) k = k or (1 shl Gba.UP)
            return k
        }
        var best = 0; var bestD = Float.MAX_VALUE
        for (b in buttons) {
            val bx = if (b.pill) (abs(x - b.cx) - b.r * 1.4f).coerceAtLeast(0f) else x - b.cx
            val dd = hypot(bx, y - b.cy)
            if (dd < b.r * 1.45f && dd < bestD) { best = 1 shl b.id; bestD = dd }
        }
        // between A and B: both (a common thumb trick)
        val a = buttons[0]; val bb = buttons[1]
        val mx = (a.cx + bb.cx) / 2; val my = (a.cy + bb.cy) / 2
        if (hypot(x - mx, y - my) < a.r * 0.45f) best = (1 shl Gba.A) or (1 shl Gba.B)
        return best
    }

    private fun abs(v: Float) = if (v < 0) -v else v
}
