package com.boltbuddy.bolt

import android.app.Activity
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import java.lang.ref.WeakReference

/** "X wants to be friends (code 123456)" / "X wants to send 2 files" — Yes / No. */
class LinkPromptActivity : Activity() {
    companion object {
        private val open = HashMap<String, WeakReference<LinkPromptActivity>>()
        fun closeFor(token: String) { open.remove(token)?.get()?.finish() }
    }

    private var token = ""
    private var answered = false
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        token = intent.getStringExtra("token") ?: return finish()
        open[token] = WeakReference(this)
        val pair = intent.getStringExtra("kind") == "pair"
        val name = intent.getStringExtra("name") ?: "A bot"
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(18), dp(20), dp(14))
            background = GradientDrawable().apply { setColor(Theme.col("#1e222b")); cornerRadius = dp(14).toFloat(); setStroke(dp(2), Theme.border) }
        }
        fun text(t: String, size: Float, color: String = "#ffffff", bold: Boolean = false) = col.addView(TextView(this).apply {
            this.text = t; textSize = size; setTextColor(Theme.col(color)); paint.isFakeBoldText = bold; setPadding(0, dp(4), 0, dp(4))
        })
        if (pair) {
            text("🤝 $name wants to be friends", 19f, bold = true)
            intent.getStringExtra("host")?.takeIf { it.isNotEmpty() }?.let { text("From $it", 14f, "#8f98a8") }
            text("Check that ${name} shows this code:", 15f, "#cfd6e4")
            col.addView(TextView(this).apply {
                text = (intent.getStringExtra("code") ?: "").chunked(3).joinToString(" ")
                textSize = 40f; setTextColor(Theme.col("#ffd84a")); gravity = Gravity.CENTER; paint.isFakeBoldText = true
                letterSpacing = 0.15f; setPadding(0, dp(8), 0, dp(8))
            })
            text("Friends can send each other files. Only say yes if the codes match.", 13f, "#8f98a8")
        } else {
            text("📦 " + (intent.getStringExtra("title") ?: "$name wants to send you files"), 18f, bold = true)
            text(intent.getStringExtra("text") ?: "", 15f, "#cfd6e4")
            text("Files go to Downloads › Bolt Inbox.", 13f, "#8f98a8")
        }
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END; setPadding(0, dp(10), 0, 0) }
        fun btn(t: String, yes: Boolean) = row.addView(Button(this).apply {
            text = t; isAllCaps = false; if (yes) tag = "go"; setOnClickListener { answer(yes) }
        })
        btn(if (pair) "No" else "Decline", false)
        btn(if (pair) "Be friends" else "Accept", true)
        col.addView(row)
        setContentView(col)
        Theme.dress(col)
        window.setLayout(dp(340), ViewGroup.LayoutParams.WRAP_CONTENT)
        setFinishOnTouchOutside(false)
    }

    private fun answer(yes: Boolean) {
        answered = true
        val ui = BoltService.instance?.linkUi
        if (ui != null) ui.answered(token, yes) else BotLink.decide(token, yes)
        finish()
    }

    override fun onDestroy() {
        if (open[token]?.get() === this) open.remove(token)
        super.onDestroy()
    }
}
