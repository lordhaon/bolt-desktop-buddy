package com.boltbuddy.bolt

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import kotlin.math.roundToInt
import kotlin.math.sin

/**
 * Cute animal buddies, ported from the PC's animals.py (same 18x22 grid, poses, parts and colours).
 * Robot.draw() hands off to Animals.draw() when look["animal"] isn't "robot".
 *   arms -> front paws (a magic wand for "glass"), legs -> back feet / lying down / splat,
 *   flame -> tiny fairy wings + a sparkle trail, alert -> gills / ears / throat glow.
 */
object Animals {
    class Pal(val label: String, val animal: String, m: Map<String, String>) {
        val body = c(m["body"]); val shade = c(m["shade"]); val belly = c(m["belly"])
        val gill = c(m["gill"]); val gillHi = c(m["gill_hi"]); val eye = c(m["eye"])
        val blush = c(m["blush"]); val out = c(m["out"])
        val spots: Int? = m["spots"]?.let { Color.parseColor(it) }
        val nose = Color.parseColor(m["nose"] ?: "#ff86a6")
        private fun c(s: String?) = Color.parseColor(s ?: "#ff00ff")
    }

    private fun pal(label: String, animal: String, vararg kv: Pair<String, String>) = Pal(label, animal, kv.toMap())

    // keys must be unique across animals (and not clash with the robot's sky / cherry / lime)
    val COLORS = linkedMapOf(
        "pink" to pal("Pink", "axolotl", "body" to "#ffb6cb", "shade" to "#f28dab", "belly" to "#ffdbe6",
            "gill" to "#ff5c8d", "gill_hi" to "#ffa0bd", "eye" to "#2a1626", "blush" to "#ff7fa6", "out" to "#6b2f47"),
        "wild" to pal("Wild", "axolotl", "body" to "#8c8456", "shade" to "#686239", "belly" to "#b8ae80",
            "gill" to "#7a4f7a", "gill_hi" to "#a982a8", "eye" to "#14120c", "blush" to "#b98a6a", "out" to "#33301c",
            "spots" to "#56502f"),
        "gold" to pal("Gold", "axolotl", "body" to "#ffd66e", "shade" to "#eaa83d", "belly" to "#fff0b5",
            "gill" to "#ff9a3c", "gill_hi" to "#ffc684", "eye" to "#8a3a22", "blush" to "#ff9c79", "out" to "#7a4a14"),
        "leucistic" to pal("White", "axolotl", "body" to "#fbf4f2", "shade" to "#e2d2d6", "belly" to "#ffffff",
            "gill" to "#ff6f96", "gill_hi" to "#ffaec4", "eye" to "#1e2430", "blush" to "#ffb6c8", "out" to "#6a5560"),
        "cream" to pal("Cream", "bunny", "body" to "#fff1dc", "shade" to "#ecd2ad", "belly" to "#ffffff",
            "gill" to "#ffb3c6", "gill_hi" to "#ffd3df", "eye" to "#2a1d1a", "blush" to "#ffb0c0", "out" to "#6e5640",
            "nose" to "#ff86a6"),
        "gray" to pal("Gray", "bunny", "body" to "#c9ccd6", "shade" to "#9ea3b2", "belly" to "#f1f2f6",
            "gill" to "#ffb3c6", "gill_hi" to "#ffd3df", "eye" to "#1d1f29", "blush" to "#ffb0c0", "out" to "#474b5c",
            "nose" to "#ff86a6"),
        "cocoa" to pal("Cocoa", "bunny", "body" to "#b58463", "shade" to "#8d6247", "belly" to "#e9cdb4",
            "gill" to "#f3a3b5", "gill_hi" to "#ffc9d5", "eye" to "#1b120d", "blush" to "#e8909f", "out" to "#4a2e1f",
            "nose" to "#ff86a6"),
        "leaf" to pal("Leaf", "frog", "body" to "#8fdc6a", "shade" to "#5fb043", "belly" to "#e6f7b8",
            "gill" to "#f6ffd1", "gill_hi" to "#ffffff", "eye" to "#1b2416", "blush" to "#ff9ab0", "out" to "#2f5a22"),
        "blue" to pal("Blue", "frog", "body" to "#6cc4ff", "shade" to "#3a8fd1", "belly" to "#d6f0ff",
            "gill" to "#e9f7ff", "gill_hi" to "#ffffff", "eye" to "#0e1a28", "blush" to "#ff9ab0", "out" to "#1d4a72",
            "spots" to "#2c5f96"),
        "berry" to pal("Berry", "frog", "body" to "#ff6f7d", "shade" to "#d94a5a", "belly" to "#ffd2d6",
            "gill" to "#fff0f1", "gill_hi" to "#ffffff", "eye" to "#2a0f14", "blush" to "#ffd0d6", "out" to "#7a2330",
            "spots" to "#3b5bd9"),
    )
    val NAMES = linkedMapOf("axolotl" to "Axolotl", "bunny" to "Bunny", "frog" to "Frog")

    private val GLOW = Color.parseColor("#fff27a")
    private val GLOW_SOFT = Color.argb(110, 255, 242, 122)
    private const val WHITE = Color.WHITE
    private val WING = Color.argb(215, 235, 248, 255)
    private val WING_EDGE = Color.parseColor("#9fc7e8")
    private val BANDAGE = Color.parseColor("#f2c38b")
    private val BANDAGE_DOT = Color.parseColor("#c9935a")
    private val TREAT = Color.parseColor("#ff8f6b")
    private val TONGUE = Color.parseColor("#ff7a93")
    private val WAND = Color.parseColor("#8a5a2b"); private val WAND_TIP = Color.parseColor("#a8743a")
    private val STAR_GOLD = Color.parseColor("#ffd84a"); private val PINK_SPARK = Color.parseColor("#ff9be6")
    private val LILAC_SPARK = Color.parseColor("#b8a4ff")
    private val MIC_DARK = Color.parseColor("#2b2f36"); private val MIC_HEAD = Color.parseColor("#9aa3ad")

    private fun spans(vararg sp: IntArray): Set<Long> {
        val out = HashSet<Long>()
        for (a in sp) for (x in a[1]..a[2]) out.add(key(x, a[0]))
        return out
    }
    private fun key(x: Int, y: Int) = (x.toLong() shl 32) or (y.toLong() and 0xffffffffL)
    private fun kx(k: Long) = (k shr 32).toInt()
    private fun ky(k: Long) = k.toInt()

    private val HEAD_ROUND = spans(intArrayOf(5, 7, 13), intArrayOf(6, 6, 14), intArrayOf(7, 5, 15), intArrayOf(8, 5, 15),
        intArrayOf(9, 5, 15), intArrayOf(10, 5, 15), intArrayOf(11, 5, 15), intArrayOf(12, 6, 14))
    private val HEAD_FROG = spans(intArrayOf(6, 5, 15), intArrayOf(7, 4, 16), intArrayOf(8, 4, 16), intArrayOf(9, 4, 16),
        intArrayOf(10, 4, 16), intArrayOf(11, 4, 16), intArrayOf(12, 5, 15))
    private val BODY = spans(intArrayOf(13, 7, 13), intArrayOf(14, 6, 14), intArrayOf(15, 6, 14), intArrayOf(16, 6, 14),
        intArrayOf(17, 6, 14), intArrayOf(18, 7, 13))

    private fun wig(t: Int, speed: Double, phase: Double = 0.0, amp: Double = 1.0) = (sin(t * speed + phase) * amp).roundToInt()

    /** Pixel pen in grid cells, rounded the same way as the PC. */
    private class Pen(val cv: Canvas, val s: Float) {
        val paint = Paint().apply { isAntiAlias = false }
        fun px(x: Number, y: Number, w: Number = 1, h: Number = 1, c: Int = WHITE) {
            paint.color = c
            val l = (x.toFloat() * s).roundToInt(); val t = (y.toFloat() * s).roundToInt()
            val ww = maxOf(1, (w.toFloat() * s).roundToInt()); val hh = maxOf(1, (h.toFloat() * s).roundToInt())
            cv.drawRect(l.toFloat(), t.toFloat(), (l + ww).toFloat(), (t + hh).toFloat(), paint)
        }
        /** Fill a set of cells with a 1-cell outline ring around them. */
        fun blob(cells: Set<Long>, fill: Int, out: Int, dy: Int = 0) {
            for (k in cells) {
                val x = kx(k); val y = ky(k)
                for (n in longArrayOf(key(x + 1, y), key(x - 1, y), key(x, y + 1), key(x, y - 1)))
                    if (n !in cells) px(kx(n), ky(n) + dy, 1, 1, out)
            }
            for (k in cells) px(kx(k), ky(k) + dy, 1, 1, fill)
        }
    }

    private fun cells(vararg xy: Int): MutableSet<Long> {
        val out = HashSet<Long>(); var i = 0
        while (i < xy.size) { out.add(key(xy[i], xy[i + 1])); i += 2 }
        return out
    }
    private fun mirror(c: Set<Long>) = c.map { key(20 - kx(it), ky(it)) }.toSet()

    // ------------------------------------------------------------ parts
    private fun gills(pen: Pen, pal: Pal, p: Pose, by: Int, t: Int) {
        var base = pal.gill; var hi = pal.gillHi
        if (p.alert) { if (p.flash) { base = GLOW; hi = WHITE } else { base = pal.gillHi; hi = GLOW } }
        val speed = if (p.flame > 0 || p.alert) 0.45 else 0.18
        val fronds = arrayOf(
            intArrayOf(6, 6, 5, 5, 4, 4, 3, 3),
            intArrayOf(5, 8, 4, 8, 3, 7, 2, 7, 1, 6),
            intArrayOf(5, 10, 4, 10, 3, 10, 2, 11, 1, 11),
        )
        for (side in intArrayOf(-1, 1)) for ((i, fr) in fronds.withIndex()) {
            val ry = fr[1]
            var w = wig(t, speed, i * 1.7 + if (side < 0) 0.0 else 0.9)
            val n = fr.size / 2; val last = n - 1
            for (k in 0 until n) {
                val x = fr[k * 2]; var y = fr[k * 2 + 1]
                if (p.bent) { y = ry + k; w = 0 }
                val dy = if (k >= last - 1) w else 0
                val gx = if (side < 0) x else 20 - x
                if (p.alert && k == last) pen.px(gx - 1, y + by + dy - 1, 3, 3, GLOW_SOFT)
                pen.px(gx, y + by + dy, 1, 1, base)
                if (k % 2 == 1 || k == last) pen.px(gx, y + by + dy - 1, 1, 1, hi)
            }
        }
    }

    private fun ears(pen: Pen, pal: Pal, p: Pose, by: Int, t: Int) {
        var inner = pal.gill
        if (p.alert) inner = if (p.flash) GLOW else pal.gillHi
        val flick = (t / 7) % 40 == 0 || (t / 7) % 40 == 1
        for (side in intArrayOf(-1, 1)) {
            var c: Set<Long>; var inn: List<Long>
            when {
                p.bent -> { c = cells(6, 5, 5, 4, 4, 4, 3, 5, 2, 6, 5, 5, 4, 5, 3, 6); inn = listOf(key(4, 5)) }
                p.alert -> {
                    c = HashSet<Long>().apply { for (x in 7..8) for (y in -2..5) add(key(x, y)) }
                    val col = if (side < 0) 8 else 7
                    inn = (-1..4).map { key(col, it) }
                }
                else -> {
                    val tilt = if (flick && side > 0) 1 else 0
                    c = HashSet<Long>().apply {
                        for (x in 7..8) for (y in 1..5) add(key(x, y))
                        for (y in -1..0) { add(key(7 - tilt, y)); add(key(8 - tilt, y)) }
                        add(key(7 - tilt, -2))
                    }
                    val col = if (side < 0) 8 else 7
                    inn = listOf(key(col, 2), key(col, 3), key(col, 4), key(col - tilt, 0))
                }
            }
            if (side > 0) { c = mirror(c); inn = inn.map { key(20 - kx(it), ky(it)) } }
            pen.blob(c, pal.body, pal.out, by)
            for (k in inn) pen.px(kx(k), ky(k) + by, 1, 1, inner)
        }
    }

    private fun frogEyes(pen: Pen, pal: Pal, by: Int) {
        for (x0 in intArrayOf(5, 12)) {
            val c = HashSet<Long>()
            for (x in x0 until x0 + 4) for (y in 4..6) c.add(key(x, y))
            c.add(key(x0 + 1, 3)); c.add(key(x0 + 2, 3))
            pen.blob(c, pal.body, pal.out, by)
        }
    }

    private fun throat(pen: Pen, pal: Pal, p: Pose, by: Int) {
        if (!p.alert) return
        val c = HashSet<Long>()
        for (x in 8..12) for (y in 12..13) c.add(key(x, y))
        c.add(key(9, 14)); c.add(key(10, 14)); c.add(key(11, 14))
        pen.blob(c, if (p.flash) GLOW else pal.gill, pal.out, by)
    }

    private fun axolotlTail(pen: Pen, pal: Pal, p: Pose, by: Int, t: Int) {
        val speed = if (p.flame > 0) 0.5 else 0.15
        val w1 = wig(t, speed, 0.0, 0.6); val w2 = wig(t, speed, 0.8, 1.2)
        val c = cells(6, 15, 6, 16, 6, 17, 5, 15, 5, 16, 5, 17, 4, 15, 4, 16, 4, 17,
            3, 15 + w1, 3, 16 + w1, 2, 14 + w1, 2, 15 + w1, 1, 13 + w2, 1, 14 + w2, 0, 12 + w2)
        pen.blob(c, pal.body, pal.out, by)
        for ((x, y) in listOf(4 to 15, 3 to 15 + w1, 2 to 14 + w1, 1 to 13 + w2)) pen.px(x, y + by, 1, 1, pal.belly)
    }

    private fun curledTail(pen: Pen, pal: Pal, t: Int) {
        val w = wig(t, 0.06, 0.0, 0.6)
        pen.blob(cells(6, 19, 6, 20, 5, 20, 4, 20, 3, 20, 2, 20, 1, 19, 1, 18 + w, 2, 17 + w, 3, 17 + w), pal.body, pal.out, 0)
        for (x in 3..5) pen.px(x, 20, 1, 1, pal.belly)
    }

    private fun puffTail(pen: Pen, pal: Pal, p: Pose, by: Int, t: Int) {
        val w = if (p.flame > 0) wig(t, 0.3, 0.0, 0.6) else 0
        pen.blob(cells(3, 15 + w, 4, 15 + w, 3, 16 + w, 4, 16 + w, 5, 15 + w, 5, 16 + w, 4, 14 + w, 4, 17 + w), pal.belly, pal.out, by)
    }

    // ------------------------------------------------------------ face
    private fun face(pen: Pen, pal: Pal, p: Pose, by: Int, animal: String) {
        val eye = pal.eye
        if (animal == "frog") return frogFace(pen, pal, p, by, eye)
        pen.px(6, 10 + by, 1, 1, pal.blush); pen.px(14, 10 + by, 1, 1, pal.blush)
        Faces.face({ x, y, w, h, c -> pen.px(x, y, w, h, c) }, p, eye, WHITE, by, intArrayOf(7, 12), 8, 9, 3, 12)
        if (animal == "bunny") pen.px(10, 10 + by, 1, 1, pal.nose)
    }

    /** The frog's eyes sit in white domes on top, so its moods move the pupils and lids instead. */
    private fun frogFace(pen: Pen, pal: Pal, p: Pose, by: Int, eye: Int) {
        val feel = if (p.eyes == "happy") "happy" else p.feel ?: Faces.CONTENT
        val ey = 4 + by
        for (x0 in intArrayOf(5, 12)) pen.px(x0, ey, 4, 2, WHITE)
        when {
            p.eyes == "x" -> for (ex in intArrayOf(6, 13))
                for ((dx, dy) in listOf(0 to 0, 2 to 0, 1 to 1, 0 to 2, 2 to 2)) pen.px(ex + dx, ey - 1 + dy, 1, 1, eye)
            p.eyes == "dazed" -> { pen.px(6, ey + 1, 2, 1, eye); pen.px(13, ey - 1, 2, 3, eye) }
            p.blink -> for (x0 in intArrayOf(5, 12)) { pen.px(x0, ey, 4, 1, pal.body); pen.px(x0, ey + 1, 4, 1, eye) }
            feel == "happy" -> for (ex in intArrayOf(6, 13)) {
                pen.px(ex, ey + 1, 1, 1, eye); pen.px(ex + 1, ey, 1, 1, eye); pen.px(ex + 2, ey + 1, 1, 1, eye)
            }
            feel == "sleepy" || feel == "grumpy" || feel == "sad" -> {          // lids come down; pupils low
                for (x0 in intArrayOf(5, 12)) pen.px(x0, ey, 4, 1, pal.body)
                for (ex in intArrayOf(6, 13)) pen.px(ex, ey + 1, 2, 1, eye)
                if (feel == "grumpy") { pen.px(5, ey, 1, 1, eye); pen.px(15, ey, 1, 1, eye) }
            }
            feel == "curious" || p.alert -> { pen.px(6, ey, 2, 2, eye); pen.px(13, ey - 1, 2, 3, eye); pen.px(13, ey - 1, 1, 1, WHITE) }
            else -> for (ex in intArrayOf(6, 13)) { pen.px(ex, ey, 2, 2, eye); pen.px(ex, ey, 1, 1, WHITE) }
        }
        pen.px(5, 10 + by, 2, 1, pal.blush); pen.px(14, 10 + by, 2, 1, pal.blush)
        val plain = p.eyes == null
        when {
            p.mouth || (feel == "happy" && plain) -> { pen.px(7, 10 + by, 7, 2, eye); pen.px(9, 11 + by, 3, 1, TONGUE) }
            feel == "sad" && plain -> { pen.px(7, 10 + by, 7, 1, eye); pen.px(6, 11 + by, 1, 1, eye); pen.px(14, 11 + by, 1, 1, eye) }
            feel == "grumpy" && plain -> pen.px(6, 11 + by, 9, 1, eye)
            else -> { pen.px(6, 10 + by, 1, 1, eye); pen.px(7, 11 + by, 7, 1, eye); pen.px(14, 10 + by, 1, 1, eye) }
        }
    }

    // ------------------------------------------------------------ limbs
    private val PAW_SPOTS = mapOf(
        "down" to intArrayOf(3, 15, 16, 15), "up" to intArrayOf(2, 11, 17, 11), "wave" to intArrayOf(3, 15, 17, 10),
        "wave2" to intArrayOf(3, 15, 18, 12), "hold" to intArrayOf(3, 15, 16, 14), "eat" to intArrayOf(3, 15, 13, 12),
        "mic" to intArrayOf(3, 15, 15, 13), "glass" to intArrayOf(3, 15, 16, 12), "flop" to intArrayOf(1, 18, 16, 18),
    )

    private fun paw(pen: Pen, pal: Pal, x: Int, y: Int, by: Int, flat: Boolean) {
        val c = if (flat) cells(x, y, x + 1, y) else cells(x, y, x + 1, y, x, y + 1, x + 1, y + 1)
        pen.blob(c, pal.shade, pal.out, by)
        pen.px(x, y + (if (flat) 0 else 1) + by, 1, 1, pal.belly)
    }

    private fun frontLegs(pen: Pen, pal: Pal, p: Pose, by: Int, t: Int) {
        val sp = PAW_SPOTS[p.arms] ?: PAW_SPOTS["down"]!!
        val flat = p.arms == "flop"
        paw(pen, pal, sp[0], sp[1], by, flat)
        if (p.arms == "glass") {                                 // animals search with a magic wand
            for (k in 0 until 5) pen.px(17 + k / 2, 11 - k + by, 1, 1, if (k < 4) WAND else WAND_TIP)
            pen.px(19, 5 + by, 1, 1, WHITE); pen.px(18, 5 + by, 1, 1, STAR_GOLD); pen.px(20, 5 + by, 1, 1, STAR_GOLD)
            pen.px(19, 4 + by, 1, 1, STAR_GOLD); pen.px(19, 6 + by, 1, 1, STAR_GOLD)
            if ((t / 4) % 2 == 1) { pen.px(21, 3 + by, 1, 1, PINK_SPARK); pen.px(17, 3 + by, 1, 1, LILAC_SPARK) }
            else { pen.px(21, 7 + by, 1, 1, LILAC_SPARK); pen.px(20, 2 + by, 1, 1, PINK_SPARK) }
        }
        if (p.arms == "mic") {
            pen.px(15, 11 + by, 1, 2, MIC_DARK); pen.px(14, 9 + by, 3, 2, MIC_HEAD); pen.px(14, 9 + by, 1, 1, WHITE)
            pen.px(14, 11 + by, 3, 1, Color.parseColor("#5d646e"))
        }
        paw(pen, pal, sp[2], sp[3], by, flat)
        if (p.arms == "eat" && p.snack) pen.px(12, 12 + by, 1, 1, TREAT)
    }

    private fun backLegs(pen: Pen, pal: Pal, p: Pose, t: Int, flying: Boolean) {
        fun leg(x: Int, lift: Int) {
            pen.px(x - 1, 19 - lift, 4, 3, pal.out); pen.px(x, 19 - lift, 2, 2, pal.shade); pen.px(x, 20 - lift, 1, 1, pal.belly)
        }
        if (p.legs == Pose.SPLAT) {
            for (x in intArrayOf(2, 15)) { pen.px(x - 1, 19, 4, 3, pal.out); pen.px(x, 20, 2, 1, pal.shade) }
            return
        }
        if (flying) { val k = (t / 4) % 2; leg(7, 1 + k); leg(12, 2 - k); return }
        leg(7, if (p.legs == 2) 1 else 0)
        leg(12, if (p.legs == 0) 1 else 0)
    }

    private fun wings(pen: Pen, by: Int, t: Int) {
        val up = (t / 3) % 2 == 0
        for (side in intArrayOf(-1, 1)) {
            var c: Set<Long> = if (up) cells(5, 12, 4, 12, 4, 11, 3, 11, 3, 10, 2, 10, 2, 9, 1, 9, 1, 8, 2, 8, 3, 9)
                else cells(5, 13, 4, 13, 3, 13, 2, 13, 1, 13, 0, 14, 1, 14, 2, 14, 3, 14, 4, 14, 1, 12)
            if (side > 0) c = mirror(c)
            pen.blob(c, WING, WING_EDGE, by)
        }
    }

    private fun sparkles(pen: Pen, flame: Int, t: Int) {
        for (i in 0 until 1 + flame) {
            val phase = (t * (0.6 + flame * 0.3) + i * 13) % 32
            val y = 22 + (phase / 8).toInt()
            val x = intArrayOf(6, 12, 9, 14)[i % 4] + wig(t + i * 7, 0.15, i.toDouble(), 1.0)
            val c = if ((t / 3 + i) % 2 == 1) GLOW else WHITE
            pen.px(x, y, 1, 1, c)
            if (i % 2 == 0) {
                val soft = Color.argb(120, Color.red(c), Color.green(c), Color.blue(c))
                pen.px(x - 1, y, 3, 1, soft); pen.px(x, y - 1, 1, 3, soft)
            }
        }
    }

    // ------------------------------------------------------------ main
    fun draw(cv: Canvas, s: Float, p: Pose, animal: String, color: String) {
        val pal = COLORS[color]?.takeIf { it.animal == animal } ?: COLORS.values.first { it.animal == animal }
        val pen = Pen(cv, s)
        val t = p.t; val by = p.by
        val sitting = p.legs == Pose.SIT
        val flying = p.flame > 0
        if (flying) wings(pen, by, t)
        if (!sitting) when (animal) {
            "axolotl" -> axolotlTail(pen, pal, p, by, t)
            "bunny" -> puffTail(pen, pal, p, by, t)
        }
        when (animal) { "axolotl" -> gills(pen, pal, p, by, t); "bunny" -> ears(pen, pal, p, by, t); else -> frogEyes(pen, pal, by) }

        pen.blob(BODY, pal.body, pal.out, by)
        pen.px(8, 14 + by, 5, 4, pal.belly)
        if (!sitting) backLegs(pen, pal, p, t, flying)
        if (sitting) {
            if (animal == "axolotl") curledTail(pen, pal, t) else if (animal == "bunny") puffTail(pen, pal, p, by, t)
            for (x in intArrayOf(6, 13)) pen.px(x, 21, 2, 1, pal.shade)
        }

        pen.blob(if (animal == "frog") HEAD_FROG else HEAD_ROUND, pal.body, pal.out, by)
        pal.spots?.let { sc -> for ((x, y) in listOf(7 to 6, 13 to 7, 6 to 11, 9 to 15, 12 to 17, 14 to 12)) pen.px(x, y + by, 1, 1, sc) }
        if (animal == "frog") frogEyes(pen, pal, by)              // domes over the head line
        face(pen, pal, p, by, animal)
        if (animal == "frog") throat(pen, pal, p, by)
        if (p.crack) { pen.px(11, 6 + by, 3, 1, BANDAGE); pen.px(12, 6 + by, 1, 1, BANDAGE_DOT) }
        frontLegs(pen, pal, p, by, t)
        if (flying) sparkles(pen, p.flame, t)
    }
}
