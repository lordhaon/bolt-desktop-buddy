package com.boltbuddy.bolt

import android.app.Activity
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** Spend coins on hats and things for his stage. */
class ShopActivity : Activity() {
    private lateinit var col: LinearLayout
    private lateinit var sc: ScrollView
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(14), dp(16), dp(14))
            background = GradientDrawable().apply { setColor(Theme.bg); cornerRadius = dp(18).toFloat(); setStroke(dp(2), Theme.border) }
        }
        sc = ScrollView(this).apply { addView(col) }
        setContentView(sc)
        Theme.dress(sc)
        window.setLayout(dp(360), ViewGroup.LayoutParams.WRAP_CONTENT)
        window.setBackgroundDrawable(android.graphics.drawable.ColorDrawable(android.graphics.Color.TRANSPARENT))
        fill()
    }

    private fun fill() {
        val s = Pet.now()
        col.removeAllViews()
        fun text(t: String, size: Float, color: Int, bold: Boolean = false) = TextView(this).apply {
            text = t; textSize = size; setTextColor(color); paint.isFakeBoldText = bold
        }
        col.addView(Ui.header(this, "🛍", "Shop", "🪙 ${s.coins} coins").view)
        col.addView(text("Earn coins in the mini-games, by tapping coins on the stage, and by levelling up.", 13f, Theme.muted).apply { setPadding(dp(4), dp(8), dp(4), 0) })
        fun section(title: String, things: List<Pet.Thing>, hats: Boolean) {
            col.addView(Ui.section(this, title, 14))
            for (t in things) {
                val row = LinearLayout(this).apply {
                    gravity = Gravity.CENTER_VERTICAL; setPadding(dp(12), dp(2), dp(4), dp(2)); background = Ui.card(this@ShopActivity)
                }
                row.addView(text("${t.emoji}  ${t.label}", 16f, Theme.text), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
                val mine = t.key in s.owned
                val on = if (hats) s.hat == t.key else t.key in s.decos
                row.addView(Button(this).apply {
                    text = when { !mine -> "${t.price} 🪙"; on -> if (hats) "Take off" else "Put away"; else -> if (hats) "Wear" else "Put out" }
                    isEnabled = mine || s.coins >= t.price
                    alpha = if (isEnabled) 1f else 0.45f
                    if (mine && !on) tag = "go"
                    setOnClickListener {
                        Pet.edit {
                            if (!mine) { if (buy(t)) { if (hats) hat = t.key else decos.add(t.key) } }
                            else if (hats) hat = if (on) "" else t.key
                            else if (on) decos.remove(t.key) else decos.add(t.key)
                        }
                        fill()
                    }
                })
                col.addView(row, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(5) })
            }
        }
        section("Hats", Pet.HATS, true)
        section("For the stage", Pet.DECOS, false)
        Theme.skin(col)
    }
}
