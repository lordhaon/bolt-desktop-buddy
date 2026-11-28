package com.boltbuddy.bolt

import android.content.res.ColorStateList
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.ColorFilter
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.drawable.Drawable
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.SeekBar
import android.widget.Spinner
import kotlin.math.cos
import kotlin.math.sin

/**
 * The PC's two panel themes (themes.py), for the phone:
 *   tech   - the robot's dark navy panels with glowing circuit traces
 *   forest - an enchanted forest: mossy green panels, leaves, pines, mushrooms and fireflies
 * Prefs.theme is "auto" (robot -> tech, animals -> forest), "tech" or "forest".
 * Screens are written with the tech colours; col() swaps them for the forest ones, like the PC's recolor().
 */
object Theme {
    val CHOICES = linkedMapOf("auto" to "✨ Match buddy", "tech" to "⚙ Tech", "forest" to "🍃 Enchanted forest")

    fun resolve(choice: String, pet: Boolean) =
        when (choice) { "tech", "forest" -> choice; else -> if (pet) "forest" else "tech" }

    fun name() = resolve(Prefs.theme, Robot.isPet(Prefs.look))
    val forest get() = name() == "forest"

    // the PC's FOREST_MAP, plus the phone's own extra colours
    private val FOREST_MAP = mapOf(
        "#161e28" to "#10291a", "#1e222b" to "#12301f", "#0f1720" to "#0b2015", "#2a2f3a" to "#183a26",
        "#2b3a4a" to "#2f5a3a", "#3d4452" to "#3c6b45", "#3a8fd1" to "#b48cff", "#6ec6ff" to "#b9e86f",
        "#1f4a6e" to "#3a2a63", "#3a4150" to "#2d5a37", "#4a5366" to "#3d7548", "#333a47" to "#234a30",
        "#3a4f6a" to "#4a3a7a", "#1b2a3a" to "#1d4029", "#e6edf3" to "#eef8e2", "#e6e6e6" to "#eef8e2",
        "#cfe9ff" to "#dff2c8", "#cfd6e4" to "#dff2c8", "#8f98a8" to "#9dc29a", "#8b9bb0" to "#9dc29a",
        "#f2f6fa" to "#f6fbef", "#2f7d4f" to "#6b45b8", "#3a9a61" to "#7d57cc", "#7dffb0" to "#d9c2ff",
        // phone-only
        "#2a2f3b" to "#183a26", "#353b49" to "#234a30", "#3b6fd8" to "#6b45b8", "#c8d0e0" to "#dff2c8",
        "#ffd84a" to "#e8f59a", "#141a2e" to "#10291a", "#3a3f4c" to "#2f5a3a",
    )

    /** A colour from the tech palette, swapped for its forest twin when the forest theme is on. */
    fun col(hex: String): Int = Color.parseColor(if (forest) FOREST_MAP[hex.lowercase()] ?: hex else hex)

    val bg get() = col("#1e222b")          // window background
    val deep get() = col("#161e28")        // stage / header strips
    val field get() = col("#2a2f3a")       // cards, inputs
    val line get() = col("#3d4452")        // field borders
    val border get() = col("#3a8fd1")      // panel borders (PC PANEL border)
    val accent get() = col("#6ec6ff")
    val text get() = col("#e6edf3")
    val muted get() = col("#8b9bb0")
    val head get() = col("#ffd84a")        // section headers
    val btn get() = col("#3a4150")
    val go get() = col("#2f7d4f")          // the main action on a screen
    val mine get() = col("#3b6fd8")        // my chat bubbles
    val theirs get() = col("#353b49")
    /** Speech bubble: paper white for tech, parchment for forest (PC PANEL bubble colours). */
    val bubble get() = Color.parseColor(if (forest) "#fbf5e1" else "#fdfdf8")
    val bubbleText get() = Color.parseColor(if (forest) "#2b3a1f" else "#1e2430")
    val bubbleLine get() = Color.parseColor(if (forest) "#3f6b35" else "#1e2430")

    private fun dens(v: View) = v.resources.displayMetrics.density

    /** Rounded PC-style button: flat fill, soft border, ripple. go = the green (forest: violet) main action. */
    fun button(b: Button, go: Boolean = false) {
        val d = dens(b)
        val shape = GradientDrawable().apply {
            cornerRadius = 8 * d
            setColor(if (go) this@Theme.go else btn)
            setStroke((1 * d).toInt().coerceAtLeast(1), if (go) accent else line)
        }
        b.background = RippleDrawable(ColorStateList.valueOf(Color.argb(70, 255, 255, 255)), shape, null)
        b.setTextColor(Color.WHITE); b.isAllCaps = false
        b.minHeight = (44 * d).toInt(); b.minimumHeight = (44 * d).toInt()
        b.setPadding((12 * d).toInt(), (8 * d).toInt(), (12 * d).toInt(), (8 * d).toInt())
        val lp = b.layoutParams as? ViewGroup.MarginLayoutParams
        if (lp != null) { lp.setMargins((3 * d).toInt(), (3 * d).toInt(), (3 * d).toInt(), (3 * d).toInt()); b.layoutParams = lp }
    }

    /** A card / panel background: field colour with a themed border. */
    fun card(v: View, radius: Float = 12f) {
        val d = dens(v)
        v.background = GradientDrawable().apply {
            cornerRadius = radius * d; setColor(field); setStroke((1.5f * d).toInt().coerceAtLeast(1), border)
        }
    }

    /** Walk a screen and theme its buttons, fields, checkboxes and sliders. Tag a view "noskin" to skip it. */
    fun skin(v: View) {
        if (v.tag == "noskin") return
        val tint = ColorStateList.valueOf(accent)
        when (v) {
            is Button -> if (v !is CheckBox) button(v, v.tag == "go")
            is EditText -> { v.backgroundTintList = tint; v.setTextColor(Color.WHITE); v.setHintTextColor(muted) }
            is SeekBar -> { v.progressTintList = tint; v.thumbTintList = tint }
            is Spinner -> v.backgroundTintList = tint
        }
        if (v is CheckBox) { v.buttonTintList = tint; v.setTextColor(text) }
        if (v is ViewGroup) for (i in 0 until v.childCount) skin(v.getChildAt(i))
    }

    /** Theme a whole screen: skin its widgets and lay leafy / circuit corners over it. */
    fun dress(root: View) {
        skin(root)
        val deco = Decor(forest, dens(root))
        root.overlay.add(deco)
        root.addOnLayoutChangeListener { v, l, t, r, b, _, _, _, _ ->
            deco.setBounds(v.paddingLeft, v.paddingTop, r - l - v.paddingRight, b - t - v.paddingBottom)
        }
    }

    // ------------------------------------------------------------ painted bits
    private val LEAVES = intArrayOf(Color.parseColor("#3f8f4a"), Color.parseColor("#5fb35a"), Color.parseColor("#2f6e3a"), Color.parseColor("#7cc96a"))
    private val GLOW = intArrayOf(Color.parseColor("#fff7a8"), Color.parseColor("#d6ff78"), Color.WHITE, Color.parseColor("#ffd84a"), Color.parseColor("#c9b2ff"))

    fun leaf(cv: Canvas, p: Paint, x: Float, y: Float, len: Float, angle: Float, color: Int) {
        cv.save(); cv.translate(x, y); cv.rotate(angle)
        val path = Path().apply { moveTo(0f, 0f); quadTo(len * 0.5f, -len * 0.38f, len, 0f); quadTo(len * 0.5f, len * 0.38f, 0f, 0f) }
        p.style = Paint.Style.FILL; p.color = color; cv.drawPath(path, p)
        p.color = Color.argb(60, 255, 255, 255); p.strokeWidth = 1f; cv.drawLine(1f, 0f, len * 0.85f, 0f, p)
        cv.restore()
    }

    fun star(cv: Canvas, p: Paint, x: Float, y: Float, r: Float, color: Int) {
        val path = Path().apply {
            moveTo(x, y - r); lineTo(x + r * 0.28f, y - r * 0.28f); lineTo(x + r, y); lineTo(x + r * 0.28f, y + r * 0.28f)
            lineTo(x, y + r); lineTo(x - r * 0.28f, y + r * 0.28f); lineTo(x - r, y); lineTo(x - r * 0.28f, y - r * 0.28f); close()
        }
        p.style = Paint.Style.FILL; p.color = color; cv.drawPath(path, p)
    }

    fun mushroom(cv: Canvas, p: Paint, x: Float, y: Float, size: Float, cap: Int) {
        p.style = Paint.Style.FILL
        p.color = Color.parseColor("#f3e6cf"); cv.drawRoundRect(x - size * 0.22f, y - size * 0.75f, x + size * 0.22f, y, 2f, 2f, p)
        p.color = cap; cv.drawArc(x - size * 0.6f, y - size * 1.25f, x + size * 0.6f, y - size * 0.25f, 180f, 180f, true, p)
        p.color = Color.parseColor("#fff6e6")
        for ((dx, dy) in listOf(-0.25f to -1.0f, 0.18f to -1.08f, 0.32f to -0.9f)) cv.drawCircle(x + dx * size, y + dy * size, size * 0.08f, p)
    }

    fun cornerLeaves(cv: Canvas, p: Paint, r: RectF, size: Float) {
        for ((pt, base) in listOf((r.left + 2) to (r.top + 2) to 20f, (r.right - 2) to (r.top + 2) to 110f,
                (r.left + 2) to (r.bottom - 2) to -40f, (r.right - 2) to (r.bottom - 2) to 200f))
            for ((k, ang) in listOf(-25f, 0f, 25f).withIndex()) leaf(cv, p, pt.first, pt.second, size - k * size * 0.14f, base + ang, LEAVES[k])
    }

    /** Glowing circuit traces in two corners with LEDs, like the PC's tech panels. */
    fun circuits(cv: Canvas, p: Paint, r: RectF, d: Float, t: Int) {
        p.style = Paint.Style.STROKE; p.strokeWidth = 1.4f * d; p.color = Color.argb(110, 58, 143, 209)
        val L = r.left; val T = r.top; val R = r.right; val B = r.bottom
        val traces = listOf(
            floatArrayOf(L + 6 * d, T + 26 * d, L + 14 * d, T + 18 * d, L + 44 * d, T + 18 * d, L + 52 * d, T + 10 * d),
            floatArrayOf(L + 6 * d, T + 36 * d, L + 22 * d, T + 36 * d, L + 30 * d, T + 28 * d),
            floatArrayOf(R - 6 * d, B - 26 * d, R - 14 * d, B - 18 * d, R - 44 * d, B - 18 * d, R - 52 * d, B - 10 * d),
            floatArrayOf(R - 6 * d, B - 36 * d, R - 22 * d, B - 36 * d, R - 30 * d, B - 28 * d),
            floatArrayOf(R - 40 * d, T + 6 * d, R - 40 * d, T + 12 * d, R - 12 * d, T + 12 * d),
        )
        for (tr in traces) { var i = 0; while (i + 3 < tr.size) { cv.drawLine(tr[i], tr[i + 1], tr[i + 2], tr[i + 3], p); i += 2 } }
        p.style = Paint.Style.FILL
        for ((i, tr) in traces.withIndex()) {
            val x = tr[tr.size - 2]; val y = tr[tr.size - 1]
            val on = 0.5f + 0.5f * sin(t * 0.12f + i * 1.7f)
            val c = Color.parseColor(if (i % 2 == 1) "#6ec6ff" else "#7dffb0")
            p.color = Color.argb((60 * on).toInt(), Color.red(c), Color.green(c), Color.blue(c)); cv.drawCircle(x, y, 4.5f * d, p)
            p.color = Color.argb((140 + 115 * on).toInt(), Color.red(c), Color.green(c), Color.blue(c)); cv.drawCircle(x, y, 2f * d, p)
        }
    }

    /** Overlay for a screen: leafy corners + a few twinkles (forest), or circuit traces (tech). */
    class Decor(private val forest: Boolean, private val d: Float) : Drawable() {
        private val p = Paint(Paint.ANTI_ALIAS_FLAG)
        override fun draw(cv: Canvas) {
            val r = RectF(bounds)
            if (r.width() <= 0) return
            if (forest) {
                cornerLeaves(cv, p, r, 22 * d)
                star(cv, p, r.left + 34 * d, r.top + 10 * d, 3 * d, GLOW[0])
                star(cv, p, r.right - 38 * d, r.top + 12 * d, 3 * d, GLOW[3])
                star(cv, p, r.right - 14 * d, r.bottom - 40 * d, 3 * d, GLOW[4])
            } else circuits(cv, p, r, d, 0)
        }
        override fun setAlpha(alpha: Int) {}
        override fun setColorFilter(cf: ColorFilter?) {}
        @Deprecated("Deprecated in Java") override fun getOpacity() = PixelFormat.TRANSLUCENT
    }

    // ------------------------------------------------------------ the stage (Bolt's home in the app)
    private val stageP = Paint(Paint.ANTI_ALIAS_FLAG)
    private var skyKey = ""
    private var skyShader: Shader? = null
    private val stars = List(26) { floatArrayOf(Math.random().toFloat(), Math.random().toFloat() * 0.7f, Math.random().toFloat()) }
    private val flies = List(10) { floatArrayOf(Math.random().toFloat(), 0.15f + Math.random().toFloat() * 0.65f, (Math.random() * 6.3).toFloat(), 0.6f + Math.random().toFloat() * 0.8f) }

    /** Night sky with stars (tech) or a dusky forest with pines, mushrooms and drifting fireflies (forest). */
    fun paintStage(cv: Canvas, w: Float, h: Float, d: Float) {
        val f = forest
        val key = "$f$w$h"
        if (key != skyKey) {
            skyKey = key
            skyShader = if (f) LinearGradient(0f, 0f, 0f, h, intArrayOf(Color.parseColor("#1e1a3a"), Color.parseColor("#143a24"), Color.parseColor("#0b2015")),
                floatArrayOf(0f, 0.55f, 1f), Shader.TileMode.CLAMP)
            else LinearGradient(0f, 0f, 0f, h, Color.parseColor("#141a2e"), Color.parseColor("#2a3350"), Shader.TileMode.CLAMP)
        }
        val p = stageP
        p.shader = skyShader; p.style = Paint.Style.FILL; cv.drawRect(0f, 0f, w, h, p); p.shader = null
        val t = (System.currentTimeMillis() / 50).toInt()
        p.color = Color.parseColor(if (f) "#44fff7a8" else "#55ffffff")
        for (st in stars) if (!f || st[1] < 0.35f) cv.drawRect(st[0] * w, st[1] * h, st[0] * w + 2 * d, st[1] * h + 2 * d, p)
        if (f) {
            // two rows of pine silhouettes
            for (row in 0..1) {
                val n = (w / (46 * d)).toInt() + 2
                for (k in 0..n) {
                    val tx = (k + 0.3f + row * 0.5f) * w / n
                    val th = (70 + (k * 37 + row * 23) % 60) * d * (if (row == 0) 1.15f else 0.85f)
                    p.color = if (row == 0) Color.parseColor("#0d2a18") else Color.parseColor("#123622")
                    for (lvl in 0..2) {
                        val top = h - 10 * d - th + lvl * th * 0.28f; val half = (11 + lvl * 7 + (k % 3) * 2) * d
                        cv.drawPath(Path().apply { moveTo(tx, top); lineTo(tx + half, top + th * 0.42f); lineTo(tx - half, top + th * 0.42f); close() }, p)
                    }
                }
            }
            p.color = Color.parseColor("#2f5a3a"); cv.drawRect(0f, h - 10 * d, w, h, p)
            p.color = Color.parseColor("#3f7a45"); cv.drawRect(0f, h - 10 * d, w, h - 8 * d, p)
            mushroom(cv, p, 26 * d, h - 8 * d, 14 * d, Color.parseColor("#d94a4a"))
            mushroom(cv, p, 42 * d, h - 8 * d, 9 * d, Color.parseColor("#b07bff"))
            mushroom(cv, p, w - 24 * d, h - 8 * d, 12 * d, Color.parseColor("#d94a4a"))
            mushroom(cv, p, w - 40 * d, h - 8 * d, 8 * d, Color.parseColor("#ffb02e"))
            for ((i, fl) in flies.withIndex()) {
                val x = ((fl[0] + 0.03f * sin(t * 0.02f * fl[3] + fl[2])) % 1f) * w
                val y = (fl[1] + 0.04f * cos(t * 0.03f * fl[3] + fl[2])) * h
                val glow = 0.5f + 0.5f * sin(t * 0.15f * fl[3] + fl[2])
                val c = GLOW[i % GLOW.size]
                p.color = Color.argb((70 * glow).toInt(), Color.red(c), Color.green(c), Color.blue(c)); cv.drawCircle(x, y, 7 * d, p)
                star(cv, p, x, y, (1.6f + 1.6f * glow) * d, Color.argb((110 + 145 * glow).toInt(), Color.red(c), Color.green(c), Color.blue(c)))
            }
        } else {
            p.color = Color.parseColor("#3a3f4c"); cv.drawRect(0f, h - 10 * d, w, h, p)
            circuits(cv, p, RectF(0f, 0f, w, h - 10 * d), d, t)
        }
    }

    /** Portal colours (PC PORTAL): violet/cyan for tech, green/gold/pink for forest. */
    fun portalColors(theme: String? = null): Pair<Int, IntArray> = if ((theme ?: name()) == "forest")
        Color.parseColor("#06140b") to intArrayOf(Color.parseColor("#7cc96a"), Color.parseColor("#ffd84a"), Color.parseColor("#ff9be6"))
    else Color.parseColor("#2a0f4a") to intArrayOf(Color.parseColor("#b46bff"), Color.parseColor("#4ad8ff"), Color.WHITE)
}
