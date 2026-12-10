package com.boltbuddy.bolt

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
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

/** Home: a card with his name, level, coins and needs; his stage in a rounded frame; round buttons to look after him; and the
 * chat in a card underneath. Same look as his long-press menu (☰ opens it). */
class MainActivity : Activity() {
    private lateinit var stage: StageView
    private lateinit var chat: ChatPanel
    private lateinit var title: TextView
    private lateinit var coins: TextView
    private lateinit var xp: ProgressBar
    private lateinit var nap: TextView
    private lateinit var level: TextView
    private lateinit var updateBtn: Button
    private val bars = LinkedHashMap<String, ProgressBar>()
    private val main = Handler(Looper.getMainLooper())
    private var shown = ""                       // theme + name this screen was built with
    private val changed: () -> Unit = { hud() }
    private val clock = object : Runnable { override fun run() { hud(); main.postDelayed(this, 5000) } }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun look() = Theme.name() + Prefs.name

    private fun shape(fill: Int, line: Int, radius: Int, oval: Boolean = false) = GradientDrawable().apply {
        if (oval) shape = GradientDrawable.OVAL else cornerRadius = dp(radius).toFloat()
        setColor(fill); if (line != 0) setStroke(dp(1).coerceAtLeast(1), line)
    }
    private fun ripple(fill: Int, line: Int, radius: Int, oval: Boolean = false) =
        RippleDrawable(ColorStateList.valueOf(Color.argb(70, 255, 255, 255)), shape(fill, line, radius, oval), null)
    private fun txt(size: Float, color: Int, bold: Boolean = false) =
        TextView(this).apply { textSize = size; setTextColor(color); paint.isFakeBoldText = bold; setSingleLine() }

    /** A round icon button (the header's). */
    private fun roundIcon(icon: String, what: String, on: () -> Unit) = TextView(this).apply {
        text = icon; textSize = 17f; gravity = Gravity.CENTER; contentDescription = what
        background = ripple(Theme.btn, Theme.line, 0, oval = true); isClickable = true; setOnClickListener { on() }
    }

    /** A round button with its name under it, like the menu's. */
    private fun tile(row: LinearLayout, icon: String, label: String, on: (View) -> Unit): TextView {
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL }
        val circle = TextView(this).apply {
            text = icon; textSize = 21f; gravity = Gravity.CENTER; contentDescription = label
            background = ripple(Theme.btn, Theme.accent, 0, oval = true); isClickable = true; setOnClickListener(on)
        }
        val name = TextView(this).apply { text = label; textSize = 11.5f; setTextColor(Theme.text); gravity = Gravity.CENTER; setSingleLine(); setPadding(0, dp(3), 0, 0) }
        box.addView(circle, LinearLayout.LayoutParams(dp(50), dp(50)))
        box.addView(name, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        row.addView(box, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        circle.tag = name
        return circle
    }

    private fun bar(color: String) = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
        max = 100
        progressDrawable = android.graphics.drawable.LayerDrawable(arrayOf(
            shape(Theme.line, 0, 6),
            android.graphics.drawable.ClipDrawable(shape(Color.parseColor(color), 0, 6), Gravity.START, android.graphics.drawable.ClipDrawable.HORIZONTAL),
        )).apply { setId(0, android.R.id.background); setId(1, android.R.id.progress) }
    }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        Voice.init(this)
        shown = look()
        @Suppress("DEPRECATION")
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE or WindowManager.LayoutParams.SOFT_INPUT_STATE_HIDDEN)
        val full = ViewGroup.LayoutParams.MATCH_PARENT
        val wrap = ViewGroup.LayoutParams.WRAP_CONTENT

        // ---- the header card: his name and level, coins, the menu; his needs underneath
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(12), dp(10), dp(10), dp(10))
            background = shape(Theme.deep, Theme.border, 18)
        }
        val top = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
        top.addView(TextView(this).apply {
            text = "⚡"; textSize = 20f; gravity = Gravity.CENTER; background = shape(Theme.btn, Theme.accent, 0, oval = true)
        }, LinearLayout.LayoutParams(dp(40), dp(40)))
        val who = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(10), 0, dp(6), 0) }
        title = txt(18f, Theme.text, true)
        level = txt(11.5f, Theme.muted)
        xp = bar("#b48cff")
        who.addView(title)
        val lv = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
        lv.addView(level)
        lv.addView(xp, LinearLayout.LayoutParams(0, dp(5), 1f).apply { marginStart = dp(8) })
        who.addView(lv, LinearLayout.LayoutParams(full, wrap).apply { topMargin = dp(2) })
        top.addView(who, LinearLayout.LayoutParams(0, wrap, 1f))
        coins = txt(14f, Theme.head, true).apply {
            gravity = Gravity.CENTER; setPadding(dp(10), dp(5), dp(10), dp(5)); background = shape(Theme.btn, Theme.line, 14)
        }
        top.addView(coins, LinearLayout.LayoutParams(wrap, wrap).apply { marginEnd = dp(6) })
        for ((icon, what, cls) in listOf(Triple("👥", "Bot friends", FriendsActivity::class.java), Triple("⚙", "Settings", SettingsActivity::class.java)))
            top.addView(roundIcon(icon, what) { startActivity(Intent(this, cls)) }, LinearLayout.LayoutParams(dp(40), dp(40)).apply { marginStart = dp(4) })
        top.addView(roundIcon("☰", "Menu") { startActivity(Intent(this, MenuActivity::class.java)) }, LinearLayout.LayoutParams(dp(40), dp(40)).apply { marginStart = dp(4) })
        card.addView(top)
        val needs = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(10), 0, 0) }
        for ((key, e, c) in listOf(Triple("Food", "🍎", "#ff7a6b"), Triple("Energy", "⚡", "#ffd84a"), Triple("Mood", "💛", "#7dffb0"))) {
            val pill = LinearLayout(this).apply {
                gravity = Gravity.CENTER_VERTICAL; setPadding(dp(8), dp(5), dp(10), dp(5)); background = shape(Theme.field, Theme.line, 14)
                contentDescription = key
            }
            pill.addView(txt(13f, Color.WHITE).apply { text = e })
            bars[key] = bar(c).also { pill.addView(it, LinearLayout.LayoutParams(0, dp(7), 1f).apply { marginStart = dp(6) }) }
            needs.addView(pill, LinearLayout.LayoutParams(0, wrap, 1f).apply { if (needs.childCount > 0) marginStart = dp(6) })
        }
        card.addView(needs)

        // ---- the stage, in a rounded frame
        stage = StageView(this)
        val frame = android.widget.FrameLayout(this).apply {
            background = shape(Theme.deep, 0, 18)
            outlineProvider = android.view.ViewOutlineProvider.BACKGROUND; clipToOutline = true
            foreground = shape(Color.TRANSPARENT, Theme.border, 18)
            addView(stage, android.widget.FrameLayout.LayoutParams(full, full))
        }

        // ---- what you can do with him: round buttons
        val acts = LinearLayout(this).apply { setPadding(0, dp(10), 0, dp(4)) }
        tile(acts, "🍎", "Feed") { feed(it) }
        tile(acts, "🎾", "Ball") { withBuddy { throwBall() } }
        tile(acts, "🎮", "Games") { games(it) }
        nap = tile(acts, "😴", "Nap") { withBuddy { toggleNap() } }
        tile(acts, "🤸", "Tricks") { startActivity(Intent(this, MenuActivity::class.java).putExtra("tricks", true)) }
        tile(acts, "🛍", "Shop") { startActivity(Intent(this, ShopActivity::class.java)) }

        updateBtn = Button(this).apply { visibility = View.GONE; setOnClickListener { startActivity(Intent(this@MainActivity, UpdateActivity::class.java)) } }

        // ---- the chat, in a card: the log, then a rounded field, a round mic and a round send
        chat = ChatPanel(this, home = true)
        chat.view.setPadding(dp(12), dp(8), dp(8), dp(8))
        chat.view.background = shape(Theme.field, Theme.line, 18)

        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Theme.bg); setPadding(dp(12), dp(6), dp(12), dp(10)) }
        val tall = minOf(dp(280), resources.displayMetrics.heightPixels * 2 / 5)
        val stageLp = LinearLayout.LayoutParams(full, tall).apply { topMargin = dp(10) }
        root.addView(card)
        root.addView(frame, stageLp)
        root.addView(acts); root.addView(updateBtn, LinearLayout.LayoutParams(full, wrap).apply { bottomMargin = dp(4) })
        root.addView(chat.view, LinearLayout.LayoutParams(full, 0, 1f).apply { topMargin = dp(6) })
        root.setOnApplyWindowInsetsListener { v, ins ->      // below the status bar; smaller stage while the keyboard is up
            @Suppress("DEPRECATION") val bottom = ins.systemWindowInsetBottom
            @Suppress("DEPRECATION")
            v.setPadding(dp(12), ins.systemWindowInsetTop + dp(6), dp(12), bottom + dp(10))
            val typing = bottom > dp(120)
            val h = if (typing) minOf(tall, dp(160)) else tall
            if (stageLp.height != h) { stageLp.height = h; stage.post { stage.requestLayout() } }
            acts.visibility = if (typing) View.GONE else View.VISIBLE
            ins
        }
        setContentView(root)
        Theme.dress(root)
        // after the theme's own button style: the chat row's mic and send go round, the field a pill
        (chat.view.getChildAt(chat.view.childCount - 1) as? LinearLayout)?.let { row ->
            row.setPadding(0, dp(6), 0, 0)
            for (k in 0 until row.childCount) when (val v = row.getChildAt(k)) {
                is android.widget.EditText -> {
                    v.background = shape(Theme.deep, Theme.line, 22); v.setPadding(dp(14), dp(10), dp(14), dp(10)); v.backgroundTintList = null
                }
                is Button -> {
                    val send = v.tag == "go"
                    if (send) { v.text = "➤"; v.contentDescription = "Send" } else v.contentDescription = "Talk"
                    v.background = ripple(if (send) Theme.go else Theme.btn, if (send) Theme.accent else Theme.line, 0, oval = true)
                    v.setPadding(0, 0, 0, 0); v.minWidth = 0; v.minimumWidth = 0; v.minHeight = 0; v.minimumHeight = 0; v.textSize = 17f
                    v.layoutParams = LinearLayout.LayoutParams(dp(46), dp(46)).apply { marginStart = dp(6) }
                }
            }
        }
        updateBtn.background = ripple(Theme.go, Theme.accent, 22)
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
        title.text = Prefs.name
        level.text = "Level ${s.level}"
        coins.text = "🪙 ${s.coins}"
        xp.max = s.need(); xp.progress = s.xp
        bars["Food"]!!.progress = s.full.toInt()
        bars["Energy"]!!.progress = s.energy.toInt()
        bars["Mood"]!!.progress = s.happy.toInt()
        nap.text = if (s.napping) "⏰" else "😴"
        (nap.tag as? TextView)?.text = if (s.napping) "Wake" else "Nap"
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
