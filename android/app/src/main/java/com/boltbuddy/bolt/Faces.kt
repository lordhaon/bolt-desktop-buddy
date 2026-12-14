package com.boltbuddy.bolt

import android.graphics.Color

/** Bolt's eyes and mouth for each of his moods (Pet.feel), the same as the PC's faces.py: the robot and the animals.
 * px(x, y, w, h, colour) paints cells on his grid. Special eyes (x, dazed, happy, a blink, alert) win over the mood. */
object Faces {
    const val CONTENT = "content"
    val FEELS = listOf(CONTENT, "happy", "curious", "sleepy", "sad", "grumpy")
    private val TONGUE by lazy { Color.parseColor("#ff7a93") }       // lazy: unit tests use FEELS without Android

    fun dim(c: Int) = Color.argb(110, Color.red(c), Color.green(c), Color.blue(c))

    /** xs: the left x of each 2-cell eye; ey: the eyes' top row; mouth: (x, width, row) of its middle. */
    fun face(px: (Int, Int, Int, Int, Int) -> Unit, pose: Pose, eye: Int, white: Int, by: Int, xs: IntArray, ey: Int,
             mx: Int, mw: Int, my: Int) {
        var feel: String? = if (pose.eyes == "happy") "happy" else pose.feel ?: CONTENT
        val dim = dim(eye)
        val (l, r) = xs[0] to xs[1]
        when {
            pose.eyes == "x" -> {
                for (ex in xs) for ((dx, dy) in listOf(0 to 0, 2 to 0, 1 to 1, 0 to 2, 2 to 2))
                    px(ex - (if (ex == l) 1 else 0) + dx, ey - 1 + dy + by, 1, 1, eye)
                feel = null
            }
            pose.eyes == "dazed" -> {
                px(l, ey + 1 + by, 2, 1, eye); px(r, ey - 1 + by, 2, 3, eye); px(r, ey - 1 + by, 1, 1, white)
                feel = null
            }
            pose.blink -> for (ex in xs) px(ex, ey + 1 + by, 2, 1, eye)
            pose.alert -> for (ex in xs) { px(ex, ey - 1 + by, 2, 3, eye); px(ex, ey - 1 + by, 1, 1, white) }
            feel == "happy" -> for (ex in xs) {                                  // ^ ^
                px(ex, ey + by, 2, 1, eye); px(ex - 1, ey + 1 + by, 1, 1, eye); px(ex + 2, ey + 1 + by, 1, 1, eye)
            }
            feel == "sad" -> {                                                   // droopy: high at the inside
                px(l + 1, ey + by, 1, 1, eye); px(r, ey + by, 1, 1, eye)
                for (ex in xs) px(ex, ey + 1 + by, 2, 1, eye)
            }
            feel == "sleepy" -> for (ex in xs) { px(ex, ey + by, 2, 1, dim); px(ex, ey + 1 + by, 2, 1, eye) }
            feel == "grumpy" -> {                                                // lidded: low at the inside
                px(l, ey + by, 1, 1, eye); px(r + 1, ey + by, 1, 1, eye)
                for (ex in xs) px(ex, ey + 1 + by, 2, 1, eye)
            }
            feel == "curious" -> {                                               // one eye wider
                px(l, ey + by, 2, 2, eye); px(l, ey + by, 1, 1, white)
                px(r, ey - 1 + by, 2, 3, eye); px(r, ey - 1 + by, 1, 1, white)
            }
            else -> for (ex in xs) { px(ex, ey - 1 + by, 2, 3, eye); px(ex, ey - 1 + by, 1, 1, white) }
        }
        // ---- mouth
        if (pose.mouth) { px(mx, my - 1 + by, mw, 2, eye); return }
        when (feel) {
            null -> {}
            "happy" -> {                                                         // a big open smile
                px(mx - 1, my - 1 + by, 1, 1, eye); px(mx, my - 1 + by, mw, 1, TONGUE)
                px(mx, my + by, mw, 1, eye); px(mx + mw, my - 1 + by, 1, 1, eye)
            }
            "sad" -> { px(mx - 1, my + by, 1, 1, eye); px(mx, my - 1 + by, mw, 1, eye); px(mx + mw, my + by, 1, 1, eye) }
            "grumpy" -> px(mx - 1, my + by, mw + 2, 1, eye)
            "sleepy", "curious" -> px(mx + (mw - 1) / 2, my + by, maxOf(1, mw - 1), 1, eye)
            else -> { px(mx - 1, my - 1 + by, 1, 1, eye); px(mx, my + by, mw, 1, eye); px(mx + mw, my - 1 + by, 1, 1, eye) }
        }
    }
}
