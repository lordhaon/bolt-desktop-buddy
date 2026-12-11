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
 * The PC's panel themes (themes.py), for the phone:
 *   tech     - the robot's dark navy panels with glowing circuit traces
 *   forest   - an enchanted forest: mossy green panels, leaves, pines, mushrooms and fireflies
 *   mushroom - a mushroom village; ocean - a reef; galaxy - deep space
 * Prefs.theme is "auto" (robot -> tech, animals -> forest) or one of these.
 * Screens are written with the tech colours; col() swaps them for the theme's, like the PC's recolor().
 */
object Theme {
    val CHOICES = linkedMapOf("auto" to "✨ Match buddy", "tech" to "⚙ Tech", "forest" to "🍃 Enchanted forest",
        "mushroom" to "🍄 Mushroom", "ocean" to "🌊 Ocean", "galaxy" to "🌌 Galaxy")
    val NAMES: Set<String> = CHOICES.keys - "auto"

    fun resolve(choice: String, pet: Boolean) =
        if (choice in NAMES) choice else if (pet) "forest" else "tech"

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

    // the PC's MAPS for the other themes
    private val MAPS: Map<String, Map<String, String>> = mapOf(
        "forest" to FOREST_MAP,
        "mushroom" to mapOf(
            "#161e28" to "#241416", "#1e222b" to "#2b1a1c", "#0f1720" to "#1a0e10", "#2a2f3a" to "#3a2426", "#2b3a4a" to "#5a3a36",
            "#3d4452" to "#6e4a40", "#3a8fd1" to "#d9694f", "#6ec6ff" to "#ffb38a", "#1f4a6e" to "#7a2f2f", "#3a4150" to "#55342f",
            "#4a5366" to "#6a443c", "#333a47" to "#452b2a", "#3a4f6a" to "#8a3f38", "#1b2a3a" to "#3f2523", "#e6edf3" to "#fbeedd",
            "#cfd6e4" to "#f3dcc0", "#8f98a8" to "#c4a08a", "#f2f6fa" to "#fff6ea", "#2f7d4f" to "#b83f38", "#3a9a61" to "#d0554a",
            "#7dffb0" to "#ffd9a0", "#e6e6e6" to "#fbeedd", "#cfe9ff" to "#f3dcc0", "#8b9bb0" to "#c4a08a", "#2a2f3b" to "#3a2426",
            "#353b49" to "#452b2a", "#3b6fd8" to "#b83f38", "#c8d0e0" to "#f3dcc0", "#ffd84a" to "#ffc98a", "#141a2e" to "#241416",
            "#3a3f4c" to "#5a3a36"),
        "ocean" to mapOf(
            "#161e28" to "#0a212c", "#1e222b" to "#0d2833", "#0f1720" to "#071821", "#2a2f3a" to "#143844", "#2b3a4a" to "#1f5260",
            "#3d4452" to "#2a6675", "#3a8fd1" to "#2fb8b0", "#6ec6ff" to "#6ff0e0", "#1f4a6e" to "#12586e", "#3a4150" to "#1d4a58",
            "#4a5366" to "#2a6272", "#333a47" to "#1a4350", "#3a4f6a" to "#1d6a80", "#1b2a3a" to "#123a46", "#e6edf3" to "#e8fbf8",
            "#cfd6e4" to "#cdf2ee", "#8f98a8" to "#8fbcc0", "#f2f6fa" to "#f2fffd", "#2f7d4f" to "#b84a36", "#3a9a61" to "#d0624c",
            "#7dffb0" to "#ffd9a8", "#e6e6e6" to "#e8fbf8", "#cfe9ff" to "#cdf2ee", "#8b9bb0" to "#8fbcc0", "#2a2f3b" to "#143844",
            "#353b49" to "#1a4350", "#3b6fd8" to "#b84a36", "#c8d0e0" to "#cdf2ee", "#ffd84a" to "#ffd9a8", "#141a2e" to "#0a212c",
            "#3a3f4c" to "#1f5260"),
        "galaxy" to mapOf(
            "#161e28" to "#120f28", "#1e222b" to "#171330", "#0f1720" to "#0b081c", "#2a2f3a" to "#241d47", "#2b3a4a" to "#3a2f6b",
            "#3d4452" to "#4a3d85", "#3a8fd1" to "#9a6bff", "#6ec6ff" to "#ff9be6", "#1f4a6e" to "#45257a", "#3a4150" to "#362c66",
            "#4a5366" to "#473b82", "#333a47" to "#2c2452", "#3a4f6a" to "#5a2f94", "#1b2a3a" to "#241c4a", "#e6edf3" to "#f1ecff",
            "#cfd6e4" to "#dcd2ff", "#8f98a8" to "#a99fd0", "#f2f6fa" to "#faf7ff", "#2f7d4f" to "#8a2f9e", "#3a9a61" to "#a444ba",
            "#7dffb0" to "#9fe8ff", "#e6e6e6" to "#f1ecff", "#cfe9ff" to "#dcd2ff", "#8b9bb0" to "#a99fd0", "#2a2f3b" to "#241d47",
            "#353b49" to "#2c2452", "#3b6fd8" to "#8a2f9e", "#c8d0e0" to "#dcd2ff", "#ffd84a" to "#ffe08a", "#141a2e" to "#120f28",
            "#3a3f4c" to "#3a2f6b"),
    )
    private val BUBBLES = mapOf(
        "tech" to listOf("#fdfdf8", "#1e2430", "#1e2430"),
        "forest" to listOf("#fbf5e1", "#2b3a1f", "#3f6b35"),
        "mushroom" to listOf("#fff3e2", "#43211c", "#a8453a"),
        "ocean" to listOf("#eefcfa", "#0f3540", "#1f7f86"),
        "galaxy" to listOf("#f6f1ff", "#2a1d52", "#6a45c8"),
    )

    /** A colour from the tech palette, swapped for its twin in the current theme. */
    fun col(hex: String): Int = Color.parseColor(MAPS[name()]?.get(hex.lowercase()) ?: hex)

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
    /** Speech bubble (PC PANEL bubble colours). */
    private fun bub(i: Int) = Color.parseColor(BUBBLES.getValue(name())[i])
    val bubble get() = bub(0)
    val bubbleText get() = bub(1)
    val bubbleLine get() = bub(2)

    private fun dens(v: View) = v.resources.displayMetrics.density

    /** Rounded PC-style button: flat fill, soft border, ripple. go = the green (forest: violet) main action. */
    fun button(b: Button, go: Boolean = false) {
        val d = dens(b)
        val shape = GradientDrawable().apply {
            cornerRadius = 22 * d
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
            is EditText -> {
                v.setTextColor(Color.WHITE); v.setHintTextColor(muted)
                if (v.background != null) {                // a rounded field (a page-like box sets no background and keeps it)
                    val d = dens(v)
                    v.background = GradientDrawable().apply { cornerRadius = 14 * d; setColor(deep); setStroke((1 * d).toInt().coerceAtLeast(1), line) }
                    v.setPadding((14 * d).toInt(), (10 * d).toInt(), (14 * d).toInt(), (10 * d).toInt())
                    (v.layoutParams as? ViewGroup.MarginLayoutParams)?.let { it.topMargin = maxOf(it.topMargin, (4 * d).toInt()); it.bottomMargin = maxOf(it.bottomMargin, (4 * d).toInt()); v.layoutParams = it }
                }
            }
            is SeekBar -> { v.progressTintList = tint; v.thumbTintList = tint }
            is Spinner -> {
                val d = dens(v)
                v.background = GradientDrawable().apply { cornerRadius = 14 * d; setColor(deep); setStroke((1 * d).toInt().coerceAtLeast(1), line) }
                v.setPadding((8 * d).toInt(), (6 * d).toInt(), (8 * d).toInt(), (6 * d).toInt())
            }
        }
        if (v is CheckBox) { v.buttonTintList = tint; v.setTextColor(text) }
        if (v is ViewGroup) for (i in 0 until v.childCount) skin(v.getChildAt(i))
    }

    /** Theme a whole screen: skin its widgets and lay leafy / circuit corners over it. */
    fun dress(root: View) {
        skin(root)
        val deco = Decor(name(), dens(root))
        root.overlay.add(deco)
        root.addOnLayoutChangeListener { v, l, t, r, b, _, _, _, _ ->
            deco.setBounds(v.paddingLeft, v.paddingTop, r - l - v.paddingRight, b - t - v.paddingBottom)
        }
    }

    // ------------------------------------------------------------ painted bits
    private val LEAVES = intArrayOf(Color.parseColor("#3f8f4a"), Color.parseColor("#5fb35a"), Color.parseColor("#2f6e3a"), Color.parseColor("#7cc96a"))
    private val GLOW = intArrayOf(Color.parseColor("#fff7a8"), Color.parseColor("#d6ff78"), Color.WHITE, Color.parseColor("#ffd84a"), Color.parseColor("#c9b2ff"))

    private val GLOWS = mapOf(
        "mushroom" to intArrayOf(Color.parseColor("#ffe3b0"), Color.parseColor("#ffb38a"), Color.parseColor("#ffffff"), Color.parseColor("#ffd84a"), Color.parseColor("#ff9d8a")),
        "ocean" to intArrayOf(Color.parseColor("#b8fff4"), Color.parseColor("#6ff0e0"), Color.parseColor("#ffffff"), Color.parseColor("#ffd9a8"), Color.parseColor("#8fd8ff")),
        "galaxy" to intArrayOf(Color.parseColor("#ffffff"), Color.parseColor("#ff9be6"), Color.parseColor("#9fe8ff"), Color.parseColor("#ffe08a"), Color.parseColor("#c9b2ff")),
    )
    private val CAPS = intArrayOf(Color.parseColor("#d6453d"), Color.parseColor("#e8823a"), Color.parseColor("#d6453d"), Color.parseColor("#b98a5a"), Color.parseColor("#c45a8a"))

    private fun fade(c: Int, a: Int) = Color.argb(a.coerceIn(0, 255), Color.red(c), Color.green(c), Color.blue(c))

    fun bubble(cv: Canvas, p: Paint, x: Float, y: Float, r: Float, d: Float, alpha: Int = 170) {
        p.style = Paint.Style.FILL; p.color = Color.argb(alpha / 5, 140, 230, 225); cv.drawCircle(x, y, r, p)
        p.style = Paint.Style.STROKE; p.strokeWidth = 1.2f * d; p.color = Color.argb(alpha, 190, 250, 245); cv.drawCircle(x, y, r, p)
        p.style = Paint.Style.FILL; p.color = Color.argb(alpha, 255, 255, 255); cv.drawCircle(x - r * 0.35f, y - r * 0.35f, r * 0.2f, p)
    }

    /** A strand of seaweed swaying from the sea floor. */
    fun weed(cv: Canvas, p: Paint, x: Float, y: Float, size: Float, color: Int, t: Int = 0) {
        val path = Path().apply { moveTo(x, y) }
        for (k in 1..4) {
            val sway = sin(t * 0.05f + k + x) * size * 0.05f * k
            path.quadTo(x + (if (k % 2 == 1) size * 0.16f else -size * 0.16f) + sway, y - size * (k - 0.5f) / 4, x + sway, y - size * k / 4)
        }
        p.style = Paint.Style.STROKE; p.strokeWidth = size * 0.1f; p.strokeCap = Paint.Cap.ROUND; p.color = color
        cv.drawPath(path, p); p.style = Paint.Style.FILL
    }

    fun shell(cv: Canvas, p: Paint, x: Float, y: Float, size: Float, color: Int) {
        p.style = Paint.Style.FILL; p.color = color
        cv.drawArc(x - size * 0.6f, y - size * 0.7f, x + size * 0.6f, y + size * 0.7f, 180f, 180f, true, p)
        p.strokeWidth = size * 0.06f; p.color = Color.argb(120, 255, 255, 255)
        for (a in listOf(40, 65, 90, 115, 140)) {
            val r = Math.toRadians(a.toDouble()).toFloat()
            cv.drawLine(x, y, x + cos(r) * size * 0.55f, y - sin(r) * size * 0.62f, p)
        }
    }

    fun fish(cv: Canvas, p: Paint, x: Float, y: Float, size: Float, color: Int, flip: Int) {
        p.style = Paint.Style.FILL; p.color = color
        cv.drawOval(x - size * 0.5f, y - size * 0.28f, x + size * 0.5f, y + size * 0.28f, p)
        cv.drawPath(Path().apply {
            moveTo(x - flip * size * 0.4f, y); lineTo(x - flip * size * 0.8f, y - size * 0.28f); lineTo(x - flip * size * 0.8f, y + size * 0.28f); close()
        }, p)
        p.color = Color.parseColor("#10202a"); cv.drawCircle(x + flip * size * 0.28f, y - size * 0.06f, size * 0.07f, p)
    }

    fun planet(cv: Canvas, p: Paint, x: Float, y: Float, r: Float, color: Int, ring: Boolean = true) {
        p.style = Paint.Style.FILL; p.color = color; cv.drawCircle(x, y, r, p)
        p.color = Color.argb(40, 255, 255, 255); cv.drawOval(x - r * 0.75f, y - r * 0.65f, x + r * 0.25f, y + r * 0.05f, p)
        if (!ring) return
        cv.save(); cv.rotate(-20f, x, y)
        p.style = Paint.Style.STROKE; p.strokeWidth = r * 0.18f; p.color = Color.parseColor("#ffe08a")
        cv.drawArc(x - r * 1.75f, y - r * 0.5f, x + r * 1.75f, y + r * 0.5f, -20f, 220f, false, p)      // in front, so not across its top
        p.style = Paint.Style.FILL; cv.restore()
    }

    fun moon(cv: Canvas, p: Paint, x: Float, y: Float, r: Float) {
        val a = Path().apply { addCircle(x, y, r, Path.Direction.CW) }
        a.op(Path().apply { addCircle(x + r * 0.5f, y - r * 0.25f, r * 0.85f, Path.Direction.CW) }, Path.Op.DIFFERENCE)
        p.style = Paint.Style.FILL; p.color = Color.parseColor("#ffe9b0"); cv.drawPath(a, p)
    }

    /** What's in the corners of a screen for the mushroom, ocean and galaxy themes (PC _corners). */
    private fun corners(cv: Canvas, p: Paint, r: RectF, theme: String, d: Float) {
        val g = GLOWS.getValue(theme)
        fun x(v: Float) = (if (v > 0) r.left else r.right) + v * d
        when (theme) {
            "mushroom" -> {
                for ((vx, k, f) in listOf(Triple(16f, 0, 22f), Triple(31f, 1, 13f), Triple(-11f, 2, 14f), Triple(-23f, 3, 9f)))
                    mushroom(cv, p, x(vx), r.bottom - 2 * d, f * d, CAPS[k])
                for ((vx, vy, k) in listOf(Triple(12f, 12f, 0), Triple(24f, 7f, 1), Triple(8f, 25f, 3), Triple(-12f, 11f, 3), Triple(-25f, 7f, 0), Triple(-8f, 24f, 1))) {
                    p.style = Paint.Style.FILL
                    p.color = fade(g[k], 60); cv.drawCircle(x(vx), r.top + vy * d, 4.5f * d, p)
                    p.color = fade(g[k], 220); cv.drawCircle(x(vx), r.top + vy * d, 1.8f * d, p)
                }
            }
            "ocean" -> {
                for ((vx, vy, s) in listOf(Triple(11f, 12f, 5f), Triple(22f, 8f, 3f), Triple(9f, 25f, 2.4f), Triple(-12f, 11f, 4.5f), Triple(-23f, 8f, 2.6f)))
                    bubble(cv, p, x(vx), r.top + vy * d, s * d, d)
                weed(cv, p, x(9f), r.bottom - d, 32 * d, Color.parseColor("#3fae7a")); weed(cv, p, x(17f), r.bottom - d, 21 * d, Color.parseColor("#2f8f70"))
                shell(cv, p, x(31f), r.bottom - 2 * d, 12 * d, Color.parseColor("#ff9d85")); weed(cv, p, x(-7f), r.bottom - d, 18 * d, Color.parseColor("#3fae7a"))
            }
            else -> {
                moon(cv, p, x(15f), r.top + 15 * d, 10 * d)
                for ((vx, vy, k) in listOf(Triple(34f, 9f, 1), Triple(9f, 34f, 2), Triple(-12f, 12f, 0), Triple(-28f, 8f, 2)))
                    star(cv, p, x(vx), r.top + vy * d, (if (k == 0) 4.5f else 2.7f) * d, g[k])
                planet(cv, p, x(-12f), r.bottom - 11 * d, 5 * d, Color.parseColor("#ff9be6"), false)
                star(cv, p, x(12f), r.bottom - 12 * d, 4 * d, g[2])
            }
        }
    }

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

    /** Overlay for a screen: leafy corners + a few twinkles (forest), circuit traces (tech), or what the theme has. */
    class Decor(private val theme: String, private val d: Float) : Drawable() {
        private val p = Paint(Paint.ANTI_ALIAS_FLAG)
        override fun draw(cv: Canvas) {
            val r = RectF(bounds)
            if (r.width() <= 0) return
            if (theme in GLOWS) corners(cv, p, r, theme, d)
            else if (theme == "forest") {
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

    private fun paintScene(cv: Canvas, w: Float, h: Float, d: Float, th: String) {
        val key = "$th$w$h"
        if (key != skyKey) {
            skyKey = key
            val c = when (th) { "mushroom" -> listOf("#4a2430", "#3f2426", "#2b1719"); "ocean" -> listOf("#1a7080", "#0f4656", "#08222c"); else -> listOf("#0b0820", "#1d1640", "#3a1c5c") }
            skyShader = LinearGradient(0f, 0f, 0f, h, c.map { Color.parseColor(it) }.toIntArray(), floatArrayOf(0f, 0.55f, 1f), Shader.TileMode.CLAMP)
        }
        val p = stageP
        p.shader = skyShader; p.style = Paint.Style.FILL; cv.drawRect(0f, 0f, w, h, p); p.shader = null
        val t = (System.currentTimeMillis() / 50 % 1_000_000).toInt()
        val floor = h - 10 * d
        val g = GLOWS.getValue(th)
        val n = (w / (46 * d)).toInt() + 2
        when (th) {
            "mushroom" -> {
                p.color = Color.parseColor("#33fbe9c8")
                for (st in stars) if (st[1] < 0.35f) cv.drawRect(st[0] * w, st[1] * h, st[0] * w + 2 * d, st[1] * h + 2 * d, p)
                for (k in 0..n) {                       // a big far row, hazy
                    val x = (k + 0.4f) * w / n; val size = (44 + (k * 37) % 40) * d
                    p.style = Paint.Style.FILL; p.color = Color.parseColor("#4a2c28")
                    cv.drawRect(x - size * 0.16f, floor - size * 0.8f, x + size * 0.16f, floor, p)
                    p.color = Color.parseColor(if (k % 2 == 0) "#6a2f2c" else "#6b4030"); cv.drawArc(x - size * 0.6f, floor - size * 1.25f, x + size * 0.6f, floor - size * 0.25f, 180f, 180f, true, p)
                }
                p.color = Color.parseColor("#4a3320"); cv.drawRect(0f, floor, w, h, p)
                p.color = Color.parseColor("#6b4a2a"); cv.drawRect(0f, floor, w, floor + 2 * d, p)
                for ((vx, s, k) in listOf(Triple(26f, 22f, 0), Triple(48f, 13f, 1), Triple(62f, 9f, 3), Triple(-24f, 19f, 2), Triple(-45f, 11f, 4), Triple(-58f, 8f, 1)))
                    mushroom(cv, p, (if (vx > 0) 0f else w) + vx * d, floor + 2 * d, s * d, CAPS[k])
            }
            "ocean" -> {
                for (k in 0..n) weed(cv, p, (k + 0.4f) * w / n, floor, (46 + (k * 37) % 50) * d, Color.parseColor("#4d2f9f80"), t)
                p.color = Color.parseColor("#8a744a"); cv.drawRect(0f, floor, w, h, p)
                p.color = Color.parseColor("#c9ab74"); cv.drawRect(0f, floor, w, floor + 2 * d, p)
                weed(cv, p, 16 * d, floor, 54 * d, Color.parseColor("#3fae7a"), t); weed(cv, p, 28 * d, floor, 36 * d, Color.parseColor("#2f8f70"), t)
                weed(cv, p, w - 18 * d, floor, 46 * d, Color.parseColor("#3fae7a"), t)
                shell(cv, p, 48 * d, floor + 2 * d, 15 * d, Color.parseColor("#ff9d85")); shell(cv, p, w - 42 * d, floor + 2 * d, 12 * d, Color.parseColor("#f7a8c4"))
            }
            else -> {
                for (st in stars) { p.color = fade(Color.WHITE, 60 + (st[2] * 150).toInt()); cv.drawCircle(st[0] * w, st[1] * 1.3f * h, (0.7f + st[2]) * d, p) }
                moon(cv, p, 40 * d, 46 * d, 18 * d); planet(cv, p, w - 46 * d, h * 0.3f, 15 * d, Color.parseColor("#ff9be6"))
                planet(cv, p, w * 0.3f, h * 0.55f, 5 * d, Color.parseColor("#6fd0ff"), false)
                p.color = Color.parseColor("#4a3d85"); cv.drawRect(0f, floor, w, h, p)
                p.color = Color.parseColor("#9a6bff"); cv.drawRect(0f, floor, w, floor + 2 * d, p)
            }
        }
        for ((i, fl) in flies.withIndex()) {
            val x = ((fl[0] + 0.03f * sin(t * 0.02f * fl[3] + fl[2])) % 1f) * w
            val y = (fl[1] + 0.04f * cos(t * 0.03f * fl[3] + fl[2])) * h
            val glow = 0.5f + 0.5f * sin(t * 0.15f * fl[3] + fl[2])
            val c = g[i % g.size]
            p.style = Paint.Style.FILL
            when (th) {
                "ocean" -> if (i % 5 == 4) {
                    val dir = if (i % 10 == 4) 1 else -1
                    val fx = ((fl[0] + t * 0.0012f * fl[3] * dir) % 1.2f + 1.2f) % 1.2f - 0.1f
                    fish(cv, p, fx * w, y, 20 * d, Color.parseColor(if (dir == 1) "#ff9d6b" else "#ffd84a"), dir)
                } else {
                    val up = ((fl[1] - t * 0.0022f * fl[3]) % 1f + 1f) % 1f * floor
                    bubble(cv, p, x, up, (2.5f + i % 3 * 1.6f) * d, d, (80 + 80 * glow).toInt())
                }
                "galaxy" -> star(cv, p, x, y, (1.8f + 2.6f * glow) * d, fade(c, (90 + 165 * glow).toInt()))
                else -> {
                    p.color = fade(c, (40 * glow).toInt() + 12); cv.drawCircle(x, y, 6 * d, p)
                    p.color = fade(c, (120 + 110 * glow).toInt()); cv.drawCircle(x, y, 2 * d, p)
                }
            }
        }
    }

    /** Night sky with stars (tech) or a dusky forest with pines, mushrooms and drifting fireflies (forest). */
    fun paintStage(cv: Canvas, w: Float, h: Float, d: Float) {
        val th = name()
        if (th in GLOWS) return paintScene(cv, w, h, d, th)
        val f = th == "forest"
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

    /** Portal colours (PC PORTAL). */
    fun portalColors(theme: String? = null): Pair<Int, IntArray> = when (theme ?: name()) {
        "forest" -> portal("#06140b", "#7cc96a", "#ffd84a", "#ff9be6")
        "mushroom" -> portal("#1a0a08", "#d6453d", "#ffb36b", "#fff0d8")
        "ocean" -> portal("#04141c", "#22a0a0", "#6ff0e0", "#ffd9a8")
        "galaxy" -> portal("#05030f", "#9a6bff", "#ff9be6", "#9fe8ff")
        else -> portal("#2a0f4a", "#b46bff", "#4ad8ff", "#ffffff")
    }

    private fun portal(hole: String, vararg rim: String) = Color.parseColor(hole) to rim.map { Color.parseColor(it) }.toIntArray()
}
