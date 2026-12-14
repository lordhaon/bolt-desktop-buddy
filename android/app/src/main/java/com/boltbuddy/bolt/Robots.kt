package com.boltbuddy.bolt

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * The other robot buddies, ported from the PC's scout.py and robots.py: Scout, Kettle, Gyro, Orbit, Crab and Tele.
 * Same 18x22 grid, poses and colours. They all count as robots (jets, tech theme, robot voice).
 */
object Robots {
    class Pal(val label: String, val animal: String, body: String, shade: String, hi: String, accent: String, eye: String) {
        val body = Color.parseColor(body)
        val shade = Color.parseColor(shade)
        val hi = Color.parseColor(hi)
        val accent = Color.parseColor(accent)
        val eye = Color.parseColor(eye)
    }
    class Sprite(val top: Int, val rows: List<String>)
    class Type(val label: String, val sprite: Sprite, val eyes: IntArray, val mx: Int, val my: Int, val ax: Int, val ay: Int,
               val splat: Int, val blurb: String)
    private fun sprite(top: Int, vararg rows: String) = Sprite(top, rows.toList())

    private val KETTLE = sprite(2,
        "........OO........",
        ".......OAAO.......",
        ".....OOOOOOOO.....",
        "....OHBBBBBBSO....",
        "...OOOOOOOOOOOO...",
        "...OBBBBBBBBBBO...",
        ".OOOBHBBBBBBBBO.OO",
        "OMMOBHKKKKKKKBOOMO",
        "OMOOBBKKKKKKKBOMMO",
        "OMOOBBKKKKKKKBOMO.",
        "OMOOBBKKKKKKKBOO..",
        "OMMOBBKKKKKKKBO...",
        ".OOOBBBBBBBBBSO...",
        "...OSBBBBBBBSSO...",
        "....OSSSBBSSSO....",
        ".....OOOOOOOO.....")
    private val GYRO = sprite(0,
        ".........O........",
        "........OAO.......",
        ".....OOOOOOOO.....",
        "....OHHBBBBBBO....",
        "...OHKKKKKKKKKO...",
        "...OBKKKKKKKKKO...",
        "...OBKKKKKKKKKO...",
        "...OBKKKKKKKKKO...",
        "...OBKKKKKKKKKO...",
        "....OSBBBBBBSO....",
        ".....OOOMMOOO.....",
        "....OHBBLLBBSO....",
        "....OBAAAAAASO....",
        "....OBOOOOOOSO....")
    private val ORBIT = sprite(3,
        ".......OOOOO......",
        "......OHBBBBO.....",
        ".....OHBBBBBBO....",
        "....OHKKKKKKKBO...",
        "...OHBKKKKKKKBBO..",
        "...OBBKKKKKKKBBO..",
        "...OBBKKKKKKKBBO..",
        "...OBBKKKKKKKBSO..",
        "...OBBBBBBBBBSSO..",
        "....OBBBBBBBSSO...",
        ".....OBBBBBSSO....",
        "......OBBBSSO.....",
        ".......OOOOO......")
    private val CRAB = sprite(11,
        "....OOOOOOOOOO....",
        "..OOBBHHBBBBBBOO..",
        ".OBBBHBBBBBBBBBBO.",
        ".OBBBBAALLAABBBSO.",
        ".OSBBBBBBBBBBBSSO.",
        "..OOSSSSSSSSSSOO..",
        "....OOOOOOOOOO....")
    private val TELE = sprite(4,
        "..OOOOOOOOOOOOOO..",
        "..OHHHBBBBBBBBBO..",
        "..OBKKKKKKKKKBBO..",
        "..OBKKKKKKKKKBAO..",
        "..OBKKKKKKKKKBBO..",
        "..OBKKKKKKKKKBMO..",
        "..OBKKKKKKKKKBBO..",
        "..OBKKKKKKKKKBSO..",
        "..OBKKKKKKKKKBSO..",
        "..OBBBBBBBBBBBSO..",
        "..OSSSSSSSSSSSSO..",
        "..OOOOOOOOOOOOOO..")
    val TYPES = linkedMapOf(
        "kettle" to Type("Kettle", KETTLE, intArrayOf(6, 10, 10, 10), 9, 13, 14, 14, splat = 1,
            blurb = "You are a steaming teapot robot: warm, fussy, and proud of your brew. You puff steam when excited. "),
        "gyro" to Type("Gyro", GYRO, intArrayOf(6, 5, 10, 5), 9, 8, 13, 12, splat = 0,
            blurb = "You are a zippy robot balancing on one big wheel: always moving, always a little wobbly. "),
        "orbit" to Type("Orbit", ORBIT, intArrayOf(6, 7, 10, 7), 9, 10, 14, 11, splat = 0,
            blurb = "You are a floating orb robot with a ring and a tiny moon: dreamy, spacey and calm. "),
        "crab" to Type("Crab", CRAB, intArrayOf(5, 5, 11, 5), 9, 15, 16, 13, splat = 2,
            blurb = "You are a crab robot with stalk eyes and pincers: a little grumpy, secretly sweet, and you walk sideways. "),
        "tele" to Type("Tele", TELE, intArrayOf(5, 8, 9, 8), 8, 12, 16, 12, splat = 3,
            blurb = "You are a walking retro TV robot with rabbit-ear antennas: theatrical, and you talk like a TV host. "),
    )
    val COLORS = linkedMapOf(
        "scout_teal" to Pal("Teal", "scout", "#4fc3b0", "#2f8f88", "#b8f2e6", "#8a6fd1", "#ffd84a"),
        "scout_orange" to Pal("Orange", "scout", "#ff9e5e", "#c96a34", "#ffd9b8", "#3f6fb5", "#7df9ff"),
        "scout_moss" to Pal("Moss", "scout", "#9ccc4f", "#6a9a2d", "#dff5b5", "#c4568a", "#ffe9a8"),
        "scout_dusk" to Pal("Dusk", "scout", "#8f9bd8", "#5f6aa8", "#d5dbff", "#d98a3d", "#8dffb0"),
        "kettle_copper" to Pal("Copper", "kettle", "#e09a62", "#a9683a", "#ffd9b0", "#3fa7a0", "#8dffe0"),
        "kettle_mint" to Pal("Mint", "kettle", "#7fd8b4", "#4a9f80", "#d6f8e8", "#e0637a", "#ffe27a"),
        "kettle_plum" to Pal("Plum", "kettle", "#a684d6", "#7253a3", "#e0cffa", "#f0b34a", "#7df9ff"),
        "kettle_slate" to Pal("Slate", "kettle", "#8fa3b8", "#5f7389", "#dbe6f2", "#ff7a52", "#9dff7a"),
        "gyro_copper" to Pal("Copper", "gyro", "#e09a62", "#a9683a", "#ffd9b0", "#3fa7a0", "#8dffe0"),
        "gyro_mint" to Pal("Mint", "gyro", "#7fd8b4", "#4a9f80", "#d6f8e8", "#e0637a", "#ffe27a"),
        "gyro_plum" to Pal("Plum", "gyro", "#a684d6", "#7253a3", "#e0cffa", "#f0b34a", "#7df9ff"),
        "gyro_slate" to Pal("Slate", "gyro", "#8fa3b8", "#5f7389", "#dbe6f2", "#ff7a52", "#9dff7a"),
        "orbit_copper" to Pal("Copper", "orbit", "#e09a62", "#a9683a", "#ffd9b0", "#3fa7a0", "#8dffe0"),
        "orbit_mint" to Pal("Mint", "orbit", "#7fd8b4", "#4a9f80", "#d6f8e8", "#e0637a", "#ffe27a"),
        "orbit_plum" to Pal("Plum", "orbit", "#a684d6", "#7253a3", "#e0cffa", "#f0b34a", "#7df9ff"),
        "orbit_slate" to Pal("Slate", "orbit", "#8fa3b8", "#5f7389", "#dbe6f2", "#ff7a52", "#9dff7a"),
        "crab_copper" to Pal("Copper", "crab", "#e09a62", "#a9683a", "#ffd9b0", "#3fa7a0", "#8dffe0"),
        "crab_mint" to Pal("Mint", "crab", "#7fd8b4", "#4a9f80", "#d6f8e8", "#e0637a", "#ffe27a"),
        "crab_plum" to Pal("Plum", "crab", "#a684d6", "#7253a3", "#e0cffa", "#f0b34a", "#7df9ff"),
        "crab_slate" to Pal("Slate", "crab", "#8fa3b8", "#5f7389", "#dbe6f2", "#ff7a52", "#9dff7a"),
        "tele_copper" to Pal("Copper", "tele", "#e09a62", "#a9683a", "#ffd9b0", "#3fa7a0", "#8dffe0"),
        "tele_mint" to Pal("Mint", "tele", "#7fd8b4", "#4a9f80", "#d6f8e8", "#e0637a", "#ffe27a"),
        "tele_plum" to Pal("Plum", "tele", "#a684d6", "#7253a3", "#e0cffa", "#f0b34a", "#7df9ff"),
        "tele_slate" to Pal("Slate", "tele", "#8fa3b8", "#5f7389", "#dbe6f2", "#ff7a52", "#9dff7a"),
    )
    private const val SCOUT_BLURB = "You are a curious little explorer bot on bird legs, with one big lens for an eye and a dish ear that perks up. You love investigating things and reporting what you find. "
    private val HEAD = listOf("......OMMO..", ".....OOOOO..", "....OBBBBBO.", "..OOBWBBBBBO.", "..OBWBBOOOOBO", ".OBWBBO....O", ".OBBBBO....O", ".OBBBBO....O", ".OSBBBBOOOOBO", "..OSSBBBBBBO", "...OOSSSSOO.")
    private val BODY = listOf("..OOOOMMOO...", "OOOBBBBBBO...", "OPPOBWBBBO...", "OPPOBBBBSO...", "OPPOSBBSSO...", ".OOOOSSSO....")
    private val EAR_UP = listOf("OO...", "OMMO.", "OMHMO", ".OMMO", "..OMO", "...OO")
    private val EAR_REST = listOf(".OO..", "OMMO.", "OMMMO", ".OMMO", "..OMO", "...OO")
    private val EAR_DROOP = listOf(".....", ".....", "..OO.", ".OMMO", "OMMOO", "OOO..")

    /** Every buddy here: key -> name on the Look screen. */
    val NAMES: Map<String, String> = linkedMapOf("scout" to "Scout").apply { TYPES.forEach { (k, v) -> put(k, v.label) } }
    fun blurb(kind: String): String = if (kind == "scout") SCOUT_BLURB else TYPES[kind]?.blurb ?: ""

    private val OUT = Color.parseColor("#1a1320")
    private val METAL = Color.parseColor("#8792a0")
    private val METAL_HI = Color.parseColor("#c3cbd6")
    private val SCREEN = Color.parseColor("#12202e")
    private val ALERT = Color.parseColor("#ffd84a")
    private val CRACK = Color.parseColor("#c9d6e3")
    private val FLAME_O = Color.parseColor("#ff8a1f")
    private val FLAME_Y = Color.parseColor("#ffe066")
    private const val WHITE = Color.WHITE
    private val paint = Paint().apply { isAntiAlias = false }

    fun draw(cv: Canvas, s: Float, pose: Pose, kind: String, color: String) {
        val pal = COLORS[color]?.takeIf { it.animal == kind } ?: COLORS.values.first { it.animal == kind }
        val c = Ctx(cv, s, pose, pal)
        if (kind == "scout") c.scout() else c.type(kind, TYPES[kind] ?: return)
    }

    private class Ctx(val cv: Canvas, val s: Float, val pose: Pose, val pal: Pal) {
        val t = pose.t
        var by = pose.by
        var hover = 0
        val legs = pose.legs
        val flame = pose.flame
        val alert = pose.alert
        val eye = if (alert) ALERT else pal.eye
        val sit = legs == Pose.SIT
        val splat = legs == Pose.SPLAT
        val accent = if (alert && pose.flash) ALERT else pal.accent
        val light = if ((t / 15) % 2 == 1) eye else pal.shade

        fun px(x: Float, y: Float, w: Float = 1f, h: Float = 1f, c: Int = OUT) {
            paint.color = c
            cv.drawRect(x * s, y * s, (x + w) * s, (y + h) * s, paint)
        }
        fun px(x: Int, y: Int, w: Int = 1, h: Int = 1, c: Int = OUT) = px(x.toFloat(), y.toFloat(), w.toFloat(), h.toFloat(), c)

        fun jet(x: Int, y: Int) {
            val fl = flame + if ((t / 2) % 2 == 1) 1 else 0
            px(x, y, 2, 1, FLAME_O)
            px(x + 0.5f, y + 1f, 1f, fl.toFloat(), FLAME_O)
            px(x + 0.5f, y.toFloat(), 1f, max(1, fl - 1).toFloat(), FLAME_Y)
        }

        fun twoFeet(xl: Int, xr: Int, top: Int, w: Int) {
            if (splat) {
                for (x in intArrayOf(1, 12)) { px(x, 19, 5, 2); px(x + 1, 19, 3, 1, accent) }
                return
            }
            if (sit) {
                for (x in intArrayOf(xl, xr)) { px(x - 1, 18 + by, w + 1, 2); px(x, 18 + by, w - 1, 1, accent) }
                return
            }
            var l = if (legs == 2) 1 else 0
            var r = if (legs == 0) 1 else 0
            if (pose.eyes == "happy" && legs == 1) { l = 0; r = (t / 5) % 2 }          // happy toe tapping
            if (flame > 0) { l = 0; r = 0 }
            for ((x, lift) in listOf(xl to l, xr to r)) {
                for (y in top until 20 - lift) { px(x, y, 3, 1); px(x + 1, y, 1, 1, METAL) }
                px(x - 1, 20 - lift, w + 1, 2)
                px(x, 20 - lift, w - 1, 1, accent)
                if (flame > 0) jet(x, 22)
            }
        }

        fun kettleFeet() {
            if (!splat) {                                                             // steam: more when excited
                val busy = alert || flame > 0 || pose.eyes == "happy"
                for (k in 0 until if (busy) 4 else 2) {
                    val u = ((t + k * 11) % 44) / 44f
                    val z = if (u > 0.4f) 2f else 1f
                    px(16.5f + sin(t * 0.12f + k * 2) * 0.8f, 7 - u * 7 + by, z, z, Color.argb((170 * (1 - u)).toInt(), 235, 242, 250))
                }
            }
            twoFeet(5, 10, 18, 4)
        }

        fun gyroWheel() {
            val cx = 9f
            val cy = 17f
            val r = 4.6f
            val spin = t * if (legs == 0 || legs == 2 || (flame > 0 && by != 0)) 0.3f else 0.04f
            for (y in 12 until 22) for (x in 4 until 15) {
                val d = hypot(x + 0.5f - cx, y + 0.5f - cy)
                if (d > r + 0.3f) continue
                val a = atan2(y + 0.5f - cy, x + 0.5f - cx) - spin
                px(x, y, 1, 1, when {
                    d > r - 0.6f -> OUT
                    d > r - 1.6f -> METAL
                    d < 1.2f -> accent
                    abs(sin(a * 2)) < 0.5f -> METAL_HI
                    else -> pal.shade
                })
            }
            if (flame > 0) { jet(6, 22); jet(10, 22) }
        }

        fun orbitFloat() {
            if (!sit && !splat) {
                fun glow(a: Int) = Color.argb(a, Color.red(eye), Color.green(eye), Color.blue(eye))
                px(6, 17 + hover, 6, 1, glow(90 + (40 * sin(t * 0.2f)).toInt()))
                px(7, 18 + hover, 4, 2, glow(50))
                if (flame == 0) px(5, 21, 8, 1, Color.argb(70, 0, 0, 0))
            }
            if (flame > 0) { jet(6, 17 + hover); jet(10, 17 + hover) }
        }

        private fun ringY(u: Float) = (9 + 3.6f * sqrt(max(0f, 1 - u * u)) + u * 1.5f + hover + by).roundToInt()

        fun orbitRing() {
            for (x in -1 until 20) {
                val y = ringY((x - 9) / 10f)
                px(x, y, 1, 1, accent)
                px(x, y + 1)
            }
            val u = ((t * if (flame > 0 || alert) 3 else 1) % 120) / 60f - 1             // the little moon
            px((9 + u * 10).roundToInt() - 1, ringY(u) - 1, 2, 2, WHITE)
        }

        fun crabFeet() {
            for ((k, x) in intArrayOf(6, 12).withIndex()) {                           // eye stalks
                val sway = if (pose.bent) 1 else sin(t * 0.1f + k).roundToInt()
                px(x - 1, 9 + by, 3, 2)
                px(x, 9 + by, 1, 2, METAL)
                px(x - 2, 4 + by, 5, 5)
                px(x - 1, 5 + by, 3, 3, SCREEN)
                if (sway > 0 && !alert) px(x - 2, 4 + by, 5, 1, pal.shade)              // eyelid
            }
            for ((k, x) in intArrayOf(2, 4, 6, 10, 12, 14).withIndex()) {              // scuttling legs
                val out = if (x < 9) -1 else 1
                if (splat) { px(x + out * 2, 20, 2, 1); continue }
                if (sit) { px(x, 18 + by, 2, 2); px(x, 18 + by, 1, 1, accent); continue }
                val step = if ((legs == 0 || legs == 2) && (k + (if (legs == 2) 1 else 0)) % 2 == 1) 1 else 0
                px(x, 18, 2, 2)
                px(x, 18, 1, 1, METAL)
                px(x + out, 20 - step, 2, 2 - step)
                px(x + out, 20 - step, 1, 1, accent)
            }
            if (flame > 0) { jet(4, 22); jet(12, 22) }
        }

        fun teleFeet() {
            val wob = if (alert || flame > 0) sin(t * 0.25f).roundToInt() else 0
            val droop = if (pose.bent) 2 else 0
            for (side in intArrayOf(-1, 1)) for (k in 0 until 4) {                    // rabbit ears
                val x = 9 + side * (1 + k) + (if (side < 0) 0 else -1) + (if (k == 3) wob else 0)
                val y = 3 - k + (if (k >= 2) droop * (k - 1) else 0)
                px(x, y + by, 1, 1, if (k < 3) METAL else accent)
            }
            twoFeet(4, 10, 16, 4)
        }

        fun eyes(sp: Type, dy: Int) {
            val feel = if (pose.eyes == "happy") "happy" else if (pose.eyes != null) null else pose.feel ?: Faces.CONTENT
            for (n in 0..1) {
                val x = sp.eyes[n * 2]
                val y = sp.eyes[n * 2 + 1] + dy
                fun dots(vararg v: Int) { for (i in v.indices step 2) px(x + v[i], y + v[i + 1], 1, 1, eye) }
                when {
                    pose.eyes == "x" -> dots(0, 0, 2, 0, 1, 1, 0, 2, 2, 2)
                    pose.eyes == "happy" -> dots(0, 1, 1, 0, 2, 1)
                    pose.eyes == "dazed" -> if (n == 0) dots(0, 1, 1, 1, 2, 1) else dots(1, 0, 1, 1, 1, 2, 0, 1, 2, 1)
                    pose.blink -> dots(0, 1, 1, 1, 2, 1)
                    alert -> { px(x, y, 3, 3, eye); px(x + 2, y, 1, 1, WHITE) }
                    feel == "happy" -> dots(0, 1, 1, 0, 2, 1)
                    feel == "sad" -> if (n == 0) dots(2, 0, 1, 1, 2, 1, 0, 2, 1, 2, 2, 2) else dots(0, 0, 0, 1, 1, 1, 0, 2, 1, 2, 2, 2)
                    feel == "sleepy" -> { px(x, y + 1, 3, 1, Faces.dim(eye)); dots(0, 2, 1, 2, 2, 2) }
                    feel == "grumpy" -> if (n == 0) dots(0, 1, 0, 2, 1, 2, 2, 2) else dots(2, 1, 0, 2, 1, 2, 2, 2)
                    feel == "curious" && n == 1 -> { px(x, y, 3, 3, eye); px(x + 2, y, 1, 1, WHITE) }
                    else -> { px(x + 1, y, 2, 3, eye); px(x + 2, y, 1, 1, WHITE) }
                }
            }
            when {                                          // their mouths are one row, right under the eyes
                pose.mouth || feel == "happy" -> px(sp.mx - 1, sp.my + dy, 3, 1, eye)
                feel == "sad" || feel == "curious" -> px(sp.mx, sp.my + dy, 1, 1, eye)
                feel == "grumpy" -> px(sp.mx - 1, sp.my + dy, 3, 1, Faces.dim(eye))
            }
        }

        fun arms(sp: Type, dy: Int, claws: Boolean) {
            val ax = sp.ax
            val ay = sp.ay
            val bx = 17 - ax
            fun arm(vararg v: Int) {
                for (i in v.indices step 2) { px(v[i] - 1, v[i + 1] + dy, 3, 1); px(v[i], v[i + 1] + dy - 1, 1, 3) }
                for (i in v.indices step 2) px(v[i], v[i + 1] + dy, 1, 1, METAL)
                val x = v[v.size - 2]
                val y = v[v.size - 1] + dy
                if (claws) {                                                          // a snapping pincer
                    px(x - 1, y - 2, 4, 3)
                    px(x, y - 1, 2, 1, pal.body)
                    px(x, y - 2, 1, 1, pal.body)
                    if ((t / 6) % 2 == 1) px(x + 1, y - 2, 1, 1, pal.body)
                } else px(x, y, 1, 1, METAL_HI)
            }
            if (pose.arms == "up") {
                arm(bx, ay, bx - 1, ay - 1, bx - 2, ay - 2, bx - 2, ay - 3)
                arm(ax, ay, ax + 1, ay - 1, ax + 2, ay - 2, ax + 2, ay - 3)
                return
            }
            if (pose.arms == "flop") arm(bx, ay, bx - 1, ay + 1, bx - 2, ay + 3) else arm(bx, ay, bx - 1, ay + 1, bx - 1, ay + 2)
            when (pose.arms) {
                "wave" -> arm(ax, ay, ax + 1, ay - 1, ax + 2, ay - 2, ax + 2, ay - 3)
                "wave2" -> arm(ax, ay, ax + 1, ay, ax + 2, ay - 1, ax + 3, ay - 2)
                "flop" -> arm(ax, ay, ax + 1, ay + 1, ax + 2, ay + 3)
                "eat" -> {
                    arm(ax, ay, ax + 1, ay - 1, ax, ay - 2)
                    if (pose.snack) px(ax - 1, ay - 3 + dy, 1, 1, METAL_HI)
                }
                else -> arm(ax, ay, ax + 1, ay + 1, ax + 1, ay + 2)
            }
        }

        fun rows(rows: List<String>, x0: Int, y0: Int, key: (Char) -> Int) {
            for ((y, row) in rows.withIndex()) for ((x, ch) in row.withIndex()) if (ch != '.') px(x0 + x, y0 + y, 1, 1, key(ch))
        }

        fun type(kind: String, sp: Type) {
            if (kind == "orbit") hover = if (sit) 4 else if (splat) 6 else 2 + sin(t * 0.1f).roundToInt()
            if (splat) by += sp.splat                                                  // flopped: body down on the feet
            val dy = by + hover
            val lean = kind == "gyro" && (legs == 0 || legs == 2)                      // leans as he rolls
            if (kind == "orbit") orbitFloat()
            if (lean) { cv.save(); cv.translate(0.5f * s, 0f) }
            rows(sp.sprite.rows, 0, sp.sprite.top + dy) { ch ->
                when (ch) {
                    'B' -> pal.body
                    'S' -> pal.shade
                    'H' -> pal.hi
                    'M' -> METAL
                    'W' -> METAL_HI
                    'K' -> SCREEN
                    'A' -> accent
                    'L' -> light
                    else -> OUT
                }
            }
            when (kind) { "kettle" -> kettleFeet(); "gyro" -> gyroWheel(); "crab" -> crabFeet(); "tele" -> teleFeet() }
            if (kind == "tele" && (pose.eyes == "dazed" || pose.crack)) for (k in 0 until 6)     // bad reception
                px(4 + (t * 7 + k * 5) % 9, 6 + (t / 3 + k * 3) % 7 + dy, 1, 1, Color.argb(120, 220, 230, 240))
            eyes(sp, dy)
            if (pose.crack) {
                val x = sp.eyes[0]
                val y = sp.eyes[1] + dy
                for ((i, j) in listOf(-1 to -1, 0 to 0, 1 to 0, 1 to 1, 2 to 2, 4 to -1, 3 to 0)) px(x + i, y + j, 1, 1, CRACK)
            }
            if (kind == "orbit") orbitRing()
            arms(sp, dy, kind == "crab")
            if (lean) cv.restore()
        }

        // ------------------------------------------------------------ the Scout
        fun scout() {
            val bent = pose.bent
            val key = { ch: Char ->
                when (ch) {
                    'M' -> METAL
                    'H' -> METAL_HI
                    'B' -> pal.body
                    'S' -> pal.shade
                    'W' -> pal.hi
                    'P' -> pal.accent
                    else -> OUT
                }
            }
            val calm = !alert && pose.eyes == null && flame == 0 && pose.arms == "down" && legs == 1
            val hx = if (calm && (t / 45) % 7 == 5) 1 else 0                            // leans in for a closer look
            val wag = sin(t * if (pose.eyes == "happy") 0.5f else 0.12f).roundToInt()
            val tail = listOf(0 to 14 + wag, 1 to 15, 2 to 16)
            for ((x, y) in tail) { px(x - 1, y + by, 3, 1); px(x, y - 1 + by, 1, 3) }
            for ((x, y) in tail) px(x, y + by, 1, 1, METAL)
            rows(if (bent) EAR_DROOP else if (alert) EAR_UP else EAR_REST, 1 + hx, (if (alert && !bent) -1 else 0) + by, key)
            if (alert && pose.flash && !bent) px(2 + hx, by - 1, 1, 1, ALERT)
            rows(BODY, 3, 12 + by, key)
            rows(HEAD, 4 + hx, 1 + by, key)
            if (alert && pose.flash) px(11 + hx, 1 + by, 2, 1, ALERT)
            px(9, 14 + by, 1, 1, if ((t / 15) % 2 == 1) eye else pal.hi)

            val lx = 11 + hx
            val ly = 6 + by
            px(lx, ly, 4, 3)
            fun dots(vararg v: Int) { for (i in v.indices step 2) px(lx + v[i], ly + v[i + 1], 1, 1, eye) }
            when {
                pose.eyes == "x" -> dots(0, 0, 3, 0, 1, 1, 2, 1, 0, 2, 3, 2)
                pose.eyes == "happy" -> dots(0, 2, 1, 1, 2, 1, 3, 2)
                pose.eyes == "dazed" -> {
                    px(lx, ly, 4, 1, pal.shade)
                    px(lx, ly + 1, 4, 2, eye)
                    px(lx + (t / 8) % 4, ly + 1 + (t / 16) % 2)
                }
                pose.blink -> { px(lx, ly, 4, 3, pal.shade); px(lx, ly + 1, 4, 1) }
                !alert && hx == 0 && pose.feel == "happy" -> dots(0, 2, 1, 1, 2, 1, 3, 2)
                !alert && hx == 0 && pose.feel == "sleepy" -> { px(lx, ly, 4, 2, pal.shade); px(lx, ly + 2, 4, 1, eye) }
                !alert && hx == 0 && pose.feel == "sad" -> {
                    px(lx, ly, 4, 3, eye); px(lx + 2, ly, 2, 1, pal.shade); px(lx + 3, ly + 1, 1, 1, pal.shade)
                    px(lx + 1, ly + 2, 1, 1, WHITE)
                }
                !alert && hx == 0 && pose.feel == "grumpy" -> {
                    px(lx, ly, 4, 3, eye); px(lx, ly, 3, 1, pal.shade); px(lx, ly + 1, 1, 1, pal.shade)
                    px(lx + 2, ly + 2, 1, 1, WHITE)
                }
                else -> {
                    px(lx, ly, 4, 3, eye)
                    if (alert || hx > 0 || pose.feel == "curious") { px(lx, ly - 1, 4, 1, eye); px(lx, ly + 3, 4, 1, eye) }
                    px(lx + 1, ly + (if (alert) 0 else 1), 1, 1, WHITE)
                }
            }
            if (pose.crack) for ((x, y) in listOf(6 to 4, 7 to 5, 7 to 6, 8 to 6, 12 to 6, 13 to 7, 12 to 8)) px(x + hx, y + by, 1, 1, CRACK)
            if (pose.mouth) { px(8 + hx, 9 + by, 1, 1, eye); px(10 + hx, 10 + by, 2, 1, eye) }

            fun arm(vararg v: Int) {
                for (i in v.indices step 2) { px(v[i] - 1, v[i + 1] + by, 3, 1); px(v[i], v[i + 1] - 1 + by, 1, 3) }
                for (i in v.indices step 2) px(v[i], v[i + 1] + by, 1, 1, METAL)
                px(v[v.size - 2], v[v.size - 1] + by, 1, 1, METAL_HI)
            }
            when (pose.arms) {
                "up" -> { arm(3, 13, 2, 12, 1, 11); arm(13, 14, 14, 13, 15, 12, 15, 11) }
                "wave" -> arm(13, 14, 14, 13, 15, 12, 16, 11)
                "wave2" -> arm(13, 14, 14, 14, 15, 13, 17, 12, 16, 13)
                "hold" -> arm(13, 14, 14, 15)
                "eat" -> { arm(13, 14, 14, 13, 14, 12, 13, 11); if (pose.snack) px(12, 10 + by, 1, 1, METAL_HI) }
                "flop" -> { arm(13, 15, 14, 16, 14, 17); arm(2, 17, 1, 18) }
            }

            fun seg(x: Int, y: Int) { px(x - 1, y, 3, 1); px(x, y, 1, 1, METAL) }
            fun foot(x: Int, y: Int) { px(x - 1, y, 5, 1); px(x, y, 3, 1, METAL); px(x + 1, y) }
            if (splat) { foot(1, 20); foot(14, 20); px(4, 19, 10, 1); return }
            if (sit) {
                for (x in intArrayOf(5, 10)) { px(x - 1, 18 + by, 4, 1); px(x, 18 + by, 2, 1, METAL); foot(x, 19 + by) }
                return
            }
            fun leg(hip: Int, knee: Int, shin: Int, toes: Int, lift: Boolean) {
                seg(hip, 18)
                seg(knee, 19)
                if (lift) { foot(toes, 20); return }
                seg(shin, 20)
                foot(toes, 21)
            }
            if (flame > 0) {
                for (x in intArrayOf(5, 10)) {
                    leg(x, x - 1, x, x - 1, false)
                    val fl = flame + if ((t / 2) % 2 == 1) 1 else 0
                    px(x - 1, 22, 3, 1, FLAME_O)
                    px(x, 23, 1, fl, FLAME_O)
                    px(x, 22, 1, max(1, fl - 1), FLAME_Y)
                }
                px(4, 17 + by, 1, 1 + flame, FLAME_O)
                return
            }
            when (legs) {
                0 -> { leg(5, 4, 3, 2, false); leg(10, 10, 11, 11, true) }
                2 -> { leg(6, 5, 5, 5, true); leg(10, 9, 10, 9, false) }
                else -> { leg(5, 4, 5, 4, false); leg(10, 9, 10, 9, pose.eyes == "happy" && (t / 5) % 2 == 1) }
            }
        }
    }
}
