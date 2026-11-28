package com.boltbuddy.bolt

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import kotlin.math.roundToInt
import kotlin.math.sin

/** Pixel art for the pet game: hats, decorations, and the things that drop onto the stage. */
object PetArt {
    private val paint = Paint().apply { isAntiAlias = false }
    private val emoji = Paint(Paint.ANTI_ALIAS_FLAG).apply { textAlign = Paint.Align.CENTER }
    private fun c(s: String) = Color.parseColor(s)
    private val OUT = c("#1a1320")
    private val GOLD = c("#ffd84a")
    private val GOLD_D = c("#c9962a")
    private val RED = c("#e0533d")
    private val RED_D = c("#a8321f")
    private val BLUE = c("#3a8fd1")
    private val BLUE_D = c("#25608f")
    private val PINK = c("#ff7ab8")
    private val GREEN = c("#5fb35a")
    private val GREEN_D = c("#2f6e3a")
    private val BROWN = c("#8a5a2b")

    private class Pen(val cv: Canvas, val s: Float, val ox: Float, val oy: Float) {
        fun px(x: Number, y: Number, w: Number = 1, h: Number = 1, col: Int = OUT) {
            paint.color = col
            val l = ox + x.toFloat() * s
            val t = oy + y.toFloat() * s
            cv.drawRect(l, t, l + w.toFloat() * s, t + h.toFloat() * s, paint)
        }
    }

    /** Where a hat sits: the middle and top of the head, in the buddy's 18x22 grid. */
    private fun head(kind: String, pose: Pose): Pair<Int, Int> {
        val sit = pose.legs == Pose.SIT
        val splat = pose.legs == Pose.SPLAT
        return when (kind) {
            "scout" -> 11 to 2
            "kettle" -> 9 to (if (splat) 5 else 4)
            "gyro" -> 9 to 2
            "orbit" -> 9 to 3 + (if (sit) 4 else if (splat) 6 else 2 + sin(pose.t * 0.1f).roundToInt())
            "crab" -> 9 to (if (splat) 6 else 4)
            "tele" -> 9 to (if (splat) 7 else 4)
            "axolotl" -> 9 to 3
            "bunny" -> 9 to 4
            "frog" -> 9 to 2
            else -> 9 to 3
        }
    }

    /** Draw in the buddy's own space (same canvas transform as Robot.draw). */
    fun hat(cv: Canvas, s: Float, pose: Pose, kind: String, hat: String) {
        if (hat.isEmpty()) return
        val (hx, hy) = head(kind, pose)
        val p = Pen(cv, s, hx * s, (hy + pose.by) * s)          // (0,0) = top middle of the head
        when (hat) {
            "party" -> {
                for ((i, w) in intArrayOf(1, 2, 3, 4, 5).withIndex()) {
                    p.px(-w / 2f - 1, i - 5, w + 2, 1)
                    p.px(-w / 2f, i - 5, w, 1, if (i % 2 == 0) PINK else GOLD)
                }
                p.px(-1, -7, 2, 2, c("#7df9ff"))
            }
            "cap" -> {
                p.px(-4, -3, 8, 4); p.px(-3, -2, 6, 2, BLUE); p.px(-3, -1, 6, 1, BLUE_D)
                p.px(3, 0, 5, 2); p.px(3, 0, 4, 1, BLUE)
            }
            "top" -> {
                p.px(-4, -7, 8, 8); p.px(-3, -6, 6, 6, c("#3a3f4c")); p.px(-3, -2, 6, 1, RED)
                p.px(-6, 0, 12, 2); p.px(-5, 0, 10, 1, c("#3a3f4c"))
            }
            "crown" -> {
                p.px(-5, -4, 10, 5)
                for (x in intArrayOf(-4, -1, 2)) p.px(x, -4, 2, 2, GOLD)
                p.px(-4, -2, 8, 2, GOLD); p.px(-4, 0, 8, 1, GOLD_D)
                p.px(-3, -1, 1, 1, RED); p.px(0, -1, 1, 1, BLUE); p.px(2, -1, 1, 1, GREEN)
            }
            "flower" -> {
                p.px(2, -3, 5, 5)
                p.px(3, -3, 3, 5, WHITE); p.px(2, -2, 5, 3, WHITE); p.px(4, -1, 1, 1, GOLD); p.px(3, -2, 1, 1, c("#ffe9f2"))
            }
            "bow" -> {
                p.px(-6, -5, 3, 7); p.px(-4, -4, 8, 5); p.px(3, -5, 3, 7)
                p.px(-5, -4, 2, 5, PINK); p.px(-3, -3, 2, 3, PINK); p.px(1, -3, 2, 3, PINK); p.px(3, -4, 2, 5, PINK)
                p.px(-1, -3, 2, 3, c("#d94a8c"))
            }
        }
    }
    private const val WHITE = Color.WHITE

    /** Decorations behind him. q = pixel size, floor = the line he stands on. */
    fun decos(cv: Canvas, w: Float, floor: Float, q: Float, t: Int, on: Set<String>) {
        if ("lights" in on) {
            val cols = intArrayOf(GOLD, PINK, c("#7df9ff"), GREEN)
            val n = 12
            for (i in 0..n) {
                val x = w * i / n
                val y = q * 3 + sin(i * Math.PI.toFloat() / 3).let { it * it } * q * 5
                val lit = (t / 12 + i) % 4 != 0
                paint.color = cols[i % 4]; paint.alpha = if (lit) 255 else 90
                cv.drawRect(x - q, y, x + q, y + 2 * q, paint)
                paint.alpha = 255; paint.color = OUT
                cv.drawRect(x - q / 2, y - q, x + q / 2, y, paint)
            }
        }
        if ("rug" in on) {
            val p = Pen(cv, q, w * 0.5f, floor)
            p.px(-26, -1, 52, 3, RED_D); p.px(-24, -1, 48, 2, RED)
            for (x in -20..16 step 8) p.px(x, -1, 4, 1, GOLD)
        }
        if ("plant" in on) {
            val p = Pen(cv, q, w * 0.1f, floor)
            p.px(-4, -7, 8, 7); p.px(-3, -6, 6, 5, BROWN); p.px(-4, -7, 8, 2, c("#a8713b"))
            val sw = sin(t * 0.04f).roundToInt()
            for ((x, y) in listOf(-5 to -13, 2 to -14, -2 to -18)) {
                p.px(x + sw, y, 4, 4, GREEN_D); p.px(x + sw, y, 3, 3, GREEN)
            }
            p.px(-1, -12, 1, 5, GREEN_D); p.px(1, -11, 1, 4, GREEN_D)
        }
        if ("lamp" in on) {
            val p = Pen(cv, q, w * 0.9f, floor)
            paint.color = Color.argb(36, 255, 226, 140)
            cv.drawCircle(w * 0.9f, floor - 26 * q, 20 * q, paint)
            p.px(-4, -2, 8, 2, c("#5b6472")); p.px(-1, -24, 2, 22, c("#8792a0"))
            p.px(-6, -30, 12, 7); p.px(-5, -29, 10, 5, GOLD); p.px(-5, -25, 10, 1, GOLD_D)
        }
        if ("balloon" in on) {
            for ((i, col) in intArrayOf(RED, BLUE, GOLD).withIndex()) {
                val sway = sin(t * 0.03f + i * 1.7f) * 2
                val p = Pen(cv, q, w * 0.22f + i * 7 * q + sway * q, floor - (34 + (i % 2) * 8) * q)
                p.px(0, 9, 0.5f, 34 + (i % 2) * 8 - 9, c("#c3cbd6"))
                p.px(-3, 1, 7, 6, col); p.px(-2, 0, 5, 8, col); p.px(0, 8, 1, 1, col); p.px(-1, 1, 1, 2, WHITE)
            }
        }
    }

    fun food(cv: Canvas, x: Float, y: Float, size: Float, e: String) {
        emoji.textSize = size
        cv.drawText(e, x, y, emoji)
    }

    fun ball(cv: Canvas, x: Float, y: Float, q: Float, t: Int) {
        val p = Pen(cv, q, x, y - 3 * q)
        p.px(-2, -3, 4, 6); p.px(-3, -2, 6, 4)
        p.px(-2, -2, 4, 4, RED)
        if ((t / 5) % 2 == 0) p.px(-2, -1, 4, 1, WHITE) else p.px(-1, -2, 1, 4, WHITE)
    }

    fun coin(cv: Canvas, x: Float, y: Float, q: Float, t: Int) {
        val w = intArrayOf(6, 4, 2, 4)[(t / 6) % 4].toFloat()
        val p = Pen(cv, q, x, y - 6 * q)
        p.px(-w / 2 - 1, 0, w + 2, 6); p.px(-w / 2, 0, w, 6, GOLD); p.px(-w / 2, 5, w, 1, GOLD_D)
        if (w > 3) p.px(-0.5f, 1, 1, 3, GOLD_D)
    }

    fun star(cv: Canvas, x: Float, y: Float, q: Float, col: Int = GOLD) {
        val p = Pen(cv, q, x, y)
        p.px(-1, -4, 2, 8, col); p.px(-4, -1, 8, 2, col); p.px(-2, -2, 4, 4, col); p.px(-1, -2, 1, 1, WHITE)
    }

    fun battery(cv: Canvas, x: Float, y: Float, q: Float) {
        val p = Pen(cv, q, x, y)
        p.px(-3, -4, 6, 9); p.px(-1, -5, 2, 1); p.px(-2, -3, 4, 7, GREEN); p.px(0, -2, 1, 2, WHITE); p.px(-1, 0, 2, 1, WHITE); p.px(-1, 1, 1, 2, WHITE)
    }

    fun heart(cv: Canvas, x: Float, y: Float, q: Float, col: Int = RED) {
        val p = Pen(cv, q, x, y)
        p.px(-3, -2, 2, 1, col); p.px(1, -2, 2, 1, col); p.px(-3, -1, 6, 2, col); p.px(-2, 1, 4, 1, col); p.px(-1, 2, 2, 1, col)
    }

    /** Something you don't want to catch. */
    fun zap(cv: Canvas, x: Float, y: Float, q: Float, t: Int) {
        val p = Pen(cv, q, x, y)
        val f = if ((t / 4) % 2 == 0) c("#b388ff") else c("#7c4dff")
        p.px(-4, -4, 8, 8); p.px(-3, -3, 6, 6, c("#3b2a63")); p.px(-5, -1, 1, 2, f); p.px(4, -1, 1, 2, f); p.px(-1, -5, 2, 1, f); p.px(-1, 4, 2, 1, f)
        p.px(0, -2, 2, 2, f); p.px(-1, 0, 2, 1, f); p.px(-2, 1, 2, 2, f)
    }
}
