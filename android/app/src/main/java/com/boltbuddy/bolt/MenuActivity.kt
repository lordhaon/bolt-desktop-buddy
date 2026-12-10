package com.boltbuddy.bolt

import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** Long-press Bolt: his menu. */
class MenuActivity : Activity() {
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(12), dp(14), dp(12))
            background = GradientDrawable().apply { setColor(Theme.col("#1e222b")); cornerRadius = dp(12).toFloat(); setStroke(dp(2), Theme.border) }
        }
        col.addView(TextView(this).apply { text = Prefs.name; setTextColor(Color.WHITE); textSize = 18f; paint.isFakeBoldText = true })
        fun btn(label: String, act: () -> Unit) = Button(this).apply {
            text = label; isAllCaps = false; minHeight = dp(42); minimumHeight = dp(42)
            setOnClickListener {
                if (BoltService.instance?.needsStage() == true && label !in listOf("💬 Chat", "🎙 Talk") && "Settings" !in label)
                    startActivity(Intent(this@MenuActivity, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
                act(); finish()
            }
        }
        fun item(label: String, act: () -> Unit) = col.addView(btn(label, act))
        // Tricks go two per row so the menu stays short and Bolt (at the bottom) can't cover it.
        fun pair(a: Pair<String, () -> Unit>, b: Pair<String, () -> Unit>?) {
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            row.addView(btn(a.first, a.second), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            if (b != null) row.addView(btn(b.first, b.second), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            col.addView(row)
        }
        val svc = BoltService.instance
        val tricks = mutableListOf<Pair<String, () -> Unit>>(
            "🎉 Show off" to { svc?.doTrick("showoff") }, "🎲 Surprise" to { svc?.doTrick("random") })
        Parse.TRICKS.forEach { (key, label) -> tricks.add(label to { svc?.doTrick(key) }) }
        pair("💬 Chat" to { startActivity(Intent(this, ChatActivity::class.java)) },
            "🎙 Talk" to { startActivity(Intent(this, ChatActivity::class.java).putExtra("listen", true)) })
        tricks.chunked(2).forEach { pair(it[0], it.getOrNull(1)) }
        item("👥  Bot friends · send files") { startActivity(Intent(this, FriendsActivity::class.java)) }
        item("📝  Notes") { startActivity(Intent(this, NotesActivity::class.java)) }
        item("📋  Routines") { startActivity(Intent(this, RoutinesActivity::class.java)) }
        if (Sync.on) item("🧩  Plugins") { startActivity(Intent(this, PluginsActivity::class.java)) }
        item("📡  Nearby signals") { startActivity(Intent(this, SignalsActivity::class.java)) }
        item("⚙  Settings / customize") { startActivity(Intent(this, SettingsActivity::class.java)) }
        if (svc?.floating == true) {
            item("🏠  Open the app") { startActivity(Intent(this, MainActivity::class.java)) }
            item("🏠  Send ${Prefs.name} back into the app") { Prefs.floating = false; BoltService.restart(this) }
        }
        val sc = ScrollView(this).apply { addView(col) }
        setContentView(sc)
        Theme.dress(sc)
        window.setLayout(dp(320), ViewGroup.LayoutParams.WRAP_CONTENT)
        window.setGravity(android.view.Gravity.TOP)
        window.attributes = window.attributes.apply { y = dp(40) }
    }
}
