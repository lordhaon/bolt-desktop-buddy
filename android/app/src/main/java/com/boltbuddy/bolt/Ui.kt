package com.boltbuddy.bolt

import android.app.Activity
import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView

/** The look of his long-press menu, for every screen: a header card, round buttons, small capital section headings and
 * rounded cards. Colours come from Theme, so they follow the theme you picked. */
object Ui {
    private fun dp(c: Context, v: Int) = (v * c.resources.displayMetrics.density).toInt()

    fun shape(c: Context, fill: Int, line: Int, radius: Int, oval: Boolean = false) = GradientDrawable().apply {
        if (oval) shape = GradientDrawable.OVAL else cornerRadius = dp(c, radius).toFloat()
        setColor(fill); if (line != 0) setStroke(dp(c, 1).coerceAtLeast(1), line)
    }

    fun ripple(c: Context, fill: Int, line: Int, radius: Int, oval: Boolean = false) =
        RippleDrawable(ColorStateList.valueOf(Color.argb(70, 255, 255, 255)), shape(c, fill, line, radius, oval), null)

    /** A round button showing an emoji or symbol. go: the main action's colour. */
    fun round(c: Context, icon: String, what: String, go: Boolean = false, on: (View) -> Unit) = TextView(c).apply {
        text = icon; textSize = 17f; gravity = Gravity.CENTER; contentDescription = what; tag = "noskin"
        setTextColor(Color.WHITE)
        background = ripple(c, if (go) Theme.go else Theme.btn, if (go) Theme.accent else Theme.line, 0, oval = true)
        isClickable = true; setOnClickListener(on)
    }

    fun roundLp(c: Context, size: Int = 40) = LinearLayout.LayoutParams(dp(c, size), dp(c, size)).apply { marginStart = dp(c, 6) }

    /** The header card: a round badge, the title (and a line under it), any round buttons, and ✕ to close. */
    class Header(val view: LinearLayout, val title: TextView, val sub: TextView, val actions: LinearLayout)

    fun header(a: Activity, icon: String, title: String, sub: String = "", close: (() -> Unit)? = { a.finish() }): Header {
        val card = LinearLayout(a).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(a, 10), dp(a, 10), dp(a, 10), dp(a, 10))
            background = shape(a, Theme.deep, Theme.border, 18)
        }
        card.addView(TextView(a).apply {
            text = icon; textSize = 19f; gravity = Gravity.CENTER; background = shape(a, Theme.btn, Theme.accent, 0, oval = true)
        }, LinearLayout.LayoutParams(dp(a, 42), dp(a, 42)))
        val words = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(a, 12), 0, dp(a, 6), 0) }
        val t = TextView(a).apply { text = title; textSize = 18f; setTextColor(Theme.text); paint.isFakeBoldText = true; maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END }
        val s = TextView(a).apply { text = sub; textSize = 12f; setTextColor(Theme.muted); maxLines = 2; visibility = if (sub.isEmpty()) View.GONE else View.VISIBLE }
        words.addView(t); words.addView(s)
        card.addView(words, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        val acts = LinearLayout(a).apply { gravity = Gravity.CENTER_VERTICAL }
        card.addView(acts)
        if (close != null) card.addView(round(a, "✕", "Close") { close() }, roundLp(a))
        return Header(card, t, s, acts)
    }

    /** Set a header's line under the title (hidden when empty). */
    fun sub(h: Header, text: String) { h.sub.text = text; h.sub.visibility = if (text.isEmpty()) View.GONE else View.VISIBLE }

    /** A small capital heading, like the menu's "EVERY DAY". */
    fun section(c: Context, text: String, top: Int = 16) = TextView(c).apply {
        this.text = text.uppercase(); textSize = 11.5f; setTextColor(Theme.muted); letterSpacing = .08f; paint.isFakeBoldText = true
        setPadding(dp(c, 4), dp(c, top), 0, dp(c, 4))
    }

    /** A rounded card's background (fill, line). */
    fun card(c: Context, radius: Int = 14) = shape(c, Theme.field, Theme.line, radius)

    /** A full screen: the theme's background, side margins, clear of the status and nav bars, and the bars in the same colour. */
    fun screen(a: Activity, root: ViewGroup, sides: Int = 12) {
        root.setBackgroundColor(Theme.bg)
        root.setPadding(dp(a, sides), dp(a, 8), dp(a, sides), dp(a, 8))
        root.setOnApplyWindowInsetsListener { v, ins ->
            @Suppress("DEPRECATION")
            v.setPadding(dp(a, sides), ins.systemWindowInsetTop + dp(a, 8), dp(a, sides), ins.systemWindowInsetBottom + dp(a, 8)); ins
        }
        a.window.statusBarColor = Theme.bg; a.window.navigationBarColor = Theme.bg
    }
}
