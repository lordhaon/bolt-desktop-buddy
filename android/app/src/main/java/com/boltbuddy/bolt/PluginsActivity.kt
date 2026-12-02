package com.boltbuddy.bolt

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** The plugins on your PC that are ticked for phones: ones with a page open here, the rest are things to say. */
class PluginsActivity : Activity() {
    private lateinit var col: LinearLayout
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        Plugins.init(this)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(Theme.bg)
            setOnApplyWindowInsetsListener { v, ins -> @Suppress("DEPRECATION") v.setPadding(0, ins.systemWindowInsetTop, 0, ins.systemWindowInsetBottom); ins }
        }
        col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(12), dp(16), dp(24)) }
        root.addView(ScrollView(this).apply { addView(col) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)
        Theme.dress(root)
        window.statusBarColor = Theme.bg; window.navigationBarColor = Theme.bg
    }

    override fun onStart() {
        super.onStart()
        Plugins.onChange = { if (!isFinishing) show() }
        show()
        look()
    }

    override fun onStop() { Plugins.onChange = null; super.onStop() }

    private fun look() {
        if (Sync.on) FriendsActivity.ensureServiceAsync(this) { Plugins.refresh(now = true) }
    }

    private fun label(t: String, size: Float = 14f, color: Int = Theme.text, bold: Boolean = false) = TextView(this).apply { text = t; textSize = size; setTextColor(color); paint.isFakeBoldText = bold }
    private fun button(t: String, go: Boolean = false, on: () -> Unit) = Button(this).apply { text = t; isAllCaps = false; if (go) tag = "go"; setOnClickListener { on() } }

    private fun show() {
        col.removeAllViews()
        col.addView(label("🧩  Plugins", 22f, Theme.head, true))
        val list = Plugins.all()
        val note = when {
            !Sync.on -> "Plugins are on your PC. Pair this phone with it and share one bot first: 👥 Bot friends."
            Plugins.problem == "off" -> "Turn on \"Let it use my skills\" for this phone at the PC: Menu → Friends → Bot friends…, pick this phone."
            Plugins.problem == "unknown" -> "The PC's Bolt needs an update first."
            Plugins.problem == "sharing is off" -> Sync.problem("sharing is off")
            Plugins.problem.isNotEmpty() -> "I can't reach the PC right now." + if (list.isEmpty()) "" else " These are what it had last."
            list.isEmpty() -> "None yet. At the PC: Menu → Skills, pick one of yours (🧩) and tick it for phones."
            else -> "From your PC. Tick more for phones there: Menu → Skills."
        }
        col.addView(label(note, 13f, Theme.muted).apply { setPadding(0, dp(4), 0, dp(8)) })
        for (p in list) {
            col.addView(label("${p.icon}  ${p.name}", 17f, Theme.head, true).apply { setPadding(0, dp(14), 0, dp(2)) })
            if (p.about.isNotEmpty()) col.addView(label(p.about, 13f, Theme.muted))
            if (p.hasPage) {
                if (p.isGame) col.addView(label("Also under 🎮 Games on the home screen.", 13f, Theme.muted))
                col.addView(button(if (p.offline) "Open" else "Open (needs the PC)", true) {
                    startActivity(Intent(this, PluginActivity::class.java).putExtra("key", p.key))
                })
            } else {
                col.addView(label(if (p.isGame) "It has no page for the phone yet (a newer version of it on the PC may have one, under 🎮 Games). For now, ask him in the chat:"
                                  else "It has no page for the phone, so ask him in the chat:", 13f, Theme.muted))
                for (e in p.examples) col.addView(button("💬  $e") { startActivity(Intent(this, ChatActivity::class.java).putExtra("type", e)) })
            }
        }
        if (Sync.on) col.addView(button("↻  Check again") { look() },
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(16) })
        Theme.skin(col)
    }
}
