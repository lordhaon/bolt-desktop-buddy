package com.boltbuddy.bolt

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.PopupMenu
import android.widget.ProgressBar
import android.widget.TextView

/** Home: look after your buddy on his stage, play mini-games, and chat underneath. Settings are behind the gear. */
class MainActivity : Activity() {
    private lateinit var stage: StageView
    private lateinit var chat: ChatPanel
    private lateinit var title: TextView
    private lateinit var coins: TextView
    private lateinit var xp: ProgressBar
    private lateinit var nap: Button
    private lateinit var updateBtn: Button
    private val bars = LinkedHashMap<String, ProgressBar>()
    private val main = Handler(Looper.getMainLooper())
    private var shown = ""                       // theme + name this screen was built with
    private val changed: () -> Unit = { hud() }
    private val clock = object : Runnable { override fun run() { hud(); main.postDelayed(this, 5000) } }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun look() = Theme.name() + Prefs.name

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        Voice.init(this)
        shown = look()
        @Suppress("DEPRECATION")
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE or WindowManager.LayoutParams.SOFT_INPUT_STATE_HIDDEN)

        // ---- top: level, coins, friends, the gear
        fun txt(size: Float, color: Int, bold: Boolean = false) = TextView(this).apply { textSize = size; setTextColor(color); paint.isFakeBoldText = bold; setSingleLine() }
        val top = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(dp(12), dp(4), dp(6), 0) }
        title = txt(17f, Color.WHITE, true)
        coins = txt(16f, Theme.head, true).apply { setPadding(dp(8), 0, dp(8), 0) }
        top.addView(title, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        top.addView(coins)
        fun icon(t: String, what: String, cls: Class<*>) = Button(this).apply {
            text = t; textSize = 17f; contentDescription = what; setOnClickListener { startActivity(Intent(this@MainActivity, cls)) }
            top.addView(this, LinearLayout.LayoutParams(dp(48), dp(44)))
        }
        val icons = listOf(icon("📋", "Routines", RoutinesActivity::class.java), icon("👥", "Bot friends", FriendsActivity::class.java), icon("⚙", "Settings", SettingsActivity::class.java))

        // ---- needs
        val needs = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(dp(10), dp(2), dp(10), dp(4)) }
        fun bar(color: String) = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100; progressTintList = ColorStateList.valueOf(Color.parseColor(color)); progressBackgroundTintList = ColorStateList.valueOf(Theme.line)
        }
        for ((key, e, c) in listOf(Triple("Food", "🍎", "#ff7a6b"), Triple("Energy", "⚡", "#ffd84a"), Triple("Mood", "💛", "#7dffb0"))) {
            needs.addView(txt(14f, Color.WHITE).apply { text = e; contentDescription = key; setPadding(dp(4), 0, dp(4), 0) })
            bars[key] = bar(c).also { needs.addView(it, LinearLayout.LayoutParams(0, dp(14), 1f)) }
        }
        xp = bar("#b48cff")

        // ---- the stage and what you can do on it
        stage = StageView(this)
        val acts = LinearLayout(this).apply { setPadding(dp(3), dp(3), dp(3), 0) }
        fun act(e: String, t: String, on: (View) -> Unit) = Button(this).apply {
            text = "$e\n$t"; textSize = 12f; setOnClickListener(on)
            acts.addView(this, LinearLayout.LayoutParams(0, dp(52), 1f))
        }
        act("🍎", "Feed") { feed(it) }
        act("🎾", "Ball") { withBuddy { throwBall() } }
        act("🎮", "Games") { games(it) }
        nap = act("😴", "Nap") { withBuddy { toggleNap() } }
        act("🤸", "Tricks") { startActivity(Intent(this, MenuActivity::class.java).putExtra("tricks", true)) }
        act("🛍", "Shop") { startActivity(Intent(this, ShopActivity::class.java)) }

        updateBtn = Button(this).apply { tag = "go"; visibility = View.GONE; setOnClickListener { startActivity(Intent(this@MainActivity, UpdateActivity::class.java)) } }
        chat = ChatPanel(this, home = true)
        chat.view.setPadding(dp(10), dp(4), dp(10), dp(4))

        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Theme.bg) }
        val tall = minOf(dp(300), resources.displayMetrics.heightPixels * 2 / 5)
        val stageLp = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, tall)
        root.addView(top); root.addView(needs)
        root.addView(xp, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(6)))
        root.addView(stage, stageLp)
        root.addView(acts); root.addView(updateBtn)
        root.addView(chat.view, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        root.setOnApplyWindowInsetsListener { v, ins ->      // below the status bar; smaller stage while the keyboard is up
            @Suppress("DEPRECATION") val bottom = ins.systemWindowInsetBottom
            @Suppress("DEPRECATION")
            v.setPadding(0, ins.systemWindowInsetTop, 0, bottom)
            val typing = bottom > dp(120)
            val h = if (typing) minOf(tall, dp(170)) else tall
            if (stageLp.height != h) { stageLp.height = h; stage.post { stage.requestLayout() } }
            acts.visibility = if (typing) View.GONE else View.VISIBLE
            ins
        }
        setContentView(root)
        for (v in listOf(top, acts, updateBtn, chat.view)) Theme.skin(v)
        for (i in 0 until acts.childCount) acts.getChildAt(i).apply { setPadding(0, dp(2), 0, dp(2)); (layoutParams as LinearLayout.LayoutParams).setMargins(dp(2), dp(1), dp(2), dp(1)) }
        for (i in icons) i.setPadding(0, 0, 0, 0)
        window.statusBarColor = Theme.bg; window.navigationBarColor = Theme.bg

        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 3)
        if (BoltService.instance == null) BoltService.start(this)
    }

    override fun onStart() {
        super.onStart()
        stage.activate()
        Pet.listen(changed)
        main.post(clock)
    }

    override fun onStop() {
        main.removeCallbacks(clock)
        Pet.unlisten(changed)
        stage.deactivate()
        super.onStop()
    }

    override fun onResume() {
        super.onResume()
        // Came back from the "display over other apps" screen with permission granted? Turn floating on now.
        if (Prefs.floating && Settings.canDrawOverlays(this) && BoltService.instance?.floating == false) BoltService.restart(this)
        if (Prefs.floating && !Settings.canDrawOverlays(this)) Prefs.floating = false
        if (shown != look()) return recreate()           // new theme or name from the settings
        chat.refresh()
        val gift = Pet.dailyGift()
        if (gift > 0) main.postDelayed({ BoltService.instance?.say("Welcome back! Here's your daily gift: $gift coins.", 5) }, 1200)
        hud()
    }

    private fun hud() {
        val s = Pet.now()
        title.text = "${Prefs.name}  ·  Lv ${s.level}"
        coins.text = "🪙 ${s.coins}"
        xp.max = s.need(); xp.progress = s.xp
        bars["Food"]!!.progress = s.full.toInt()
        bars["Energy"]!!.progress = s.energy.toInt()
        bars["Mood"]!!.progress = s.happy.toInt()
        nap.text = if (s.napping) "⏰\nWake" else "😴\nNap"
        val up = Updater.found?.takeIf { it.version != Prefs.updateSkip }
        updateBtn.visibility = if (up != null) View.VISIBLE else View.GONE
        if (up != null) updateBtn.text = "⬆  Update to ${up.version}"
    }

    /** He may still be starting up the first time the app opens. */
    private fun withBuddy(f: BoltService.() -> Unit) { BoltService.instance?.f() }

    private fun feed(anchor: View) {
        val have = Pet.now().coins
        PopupMenu(this, anchor).apply {
            Pet.FOODS.forEachIndexed { i, f ->
                menu.add(0, i, i, "${f.emoji}  ${f.label}   ${if (f.price == 0) "free" else "${f.price} 🪙"}").isEnabled = have >= f.price
            }
            setOnMenuItemClickListener { m -> withBuddy { feed(Pet.FOODS[m.itemId]) }; true }
            show()
        }
    }

    private fun games(anchor: View) {
        val best = Pet.now().best
        Plugins.init(this)
        Plugins.refresh()                                      // (at most every few minutes) so a new plugin game shows up
        val fromPc = Plugins.games()
        PopupMenu(this, anchor).apply {
            menu.add(0, 1, 1, "⭐  Star Catch" + (best[GameActivity.CATCH]?.let { "   best $it" } ?: ""))
            menu.add(0, 2, 2, "🪞  Copy Me" + (best[GameActivity.COPY]?.let { "   best $it" } ?: ""))
            fromPc.forEachIndexed { i, p ->                     // plugin games from your PC: their own page (PLUGINS.md, PHONE_KIND)
                menu.add(0, 100 + i, 100 + i, "${p.icon}  ${p.name}" + if (p.offline) "" else "   (needs the PC)")
            }
            setOnMenuItemClickListener { m ->
                if (m.itemId >= 100) {
                    fromPc.getOrNull(m.itemId - 100)?.let { startActivity(Intent(this@MainActivity, PluginActivity::class.java).putExtra("key", it.key)) }
                    return@setOnMenuItemClickListener true
                }
                if (Pet.now().energy < Pet.GAME_ENERGY) withBuddy { say("I'm too sleepy to play. Can I have a nap first?", 4) }
                else {
                    if (Pet.napping) withBuddy { toggleNap() }
                    GameActivity.open(this@MainActivity, if (m.itemId == 1) GameActivity.CATCH else GameActivity.COPY)
                }
                true
            }
            show()
        }
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, got: IntArray) {
        super.onRequestPermissionsResult(code, perms, got)
        chat.onPermission(code, got)
    }

    @Deprecated("old API, fine for this")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        chat.onActivityResult(req, res, data)
    }
}
