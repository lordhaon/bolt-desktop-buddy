package com.boltbuddy.bolt

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint

/** Bolt's pixel art: same 18x22 grid, parts and colours as the PC version (bot.py draw_robot); animals are in Animals.kt. */
class Pose {
    var t = 0
    var by = 0
    var alert = false
    var flash = false
    var eyes: String? = null      // null, "x", "happy", "dazed"
    var blink = false
    var mouth = false
    var arms = "down"             // down, up, wave, wave2, flop, hold, eat
    var legs = 1                  // 0..3 walk frames, SIT, SPLAT
    var flame = 0
    var crack = false
    var bent = false
    var snack = false             // animals: a treat in the paw while eating

    companion object {
        const val SIT = -2
        const val SPLAT = -1
    }
}

object Robot {
    const val GRID_W = 18
    const val GRID_H = 22
    const val PAD_X = 4
    const val PAD_TOP = 7
    const val PAD_BOT = 5

    val OUT = Color.parseColor("#1e2430")
    val SCREEN = Color.parseColor("#12202e")
    val EYE_ALERT = Color.parseColor("#ffd84a")
    val CRACK = Color.parseColor("#c9d6e3")
    val NOZZLE = Color.parseColor("#5b6472")
    val FLAME_O = Color.parseColor("#ff8a1f")
    val FLAME_Y = Color.parseColor("#ffe066")
    val BOLT_GRAY = Color.parseColor("#aab4c3")
    val BOLT_DARK = Color.parseColor("#6b7585")

    class Pal(body: String, shade: String, eye: String, boot: String, bootHi: String, tip: String) {
        val body = Color.parseColor(body)
        val shade = Color.parseColor(shade)
        val eye = Color.parseColor(eye)
        val boot = Color.parseColor(boot)
        val bootHi = Color.parseColor(bootHi)
        val tip = Color.parseColor(tip)
    }

    val PALETTES = linkedMapOf(
        "sky" to Pal("#6ec6ff", "#3a8fd1", "#7dffb0", "#e0533d", "#ff9b7a", "#ff6b6b"),
        "cherry" to Pal("#ff7a85", "#c9404f", "#ffe066", "#3a6fd1", "#7fb0ff", "#ffe066"),
        "lime" to Pal("#a3e86a", "#4f9d2d", "#6ef3ff", "#8b5cf6", "#c4a8ff", "#ff7ad9"),
    )
    val ROBOT_PARTS = listOf("head", "body", "legs", "antenna")
    /** Every choice on the Look screen, like the PC's PARTS: robot parts plus the animal and its colours. */
    val PARTS = linkedMapOf(
        "animal" to linkedMapOf("robot" to "Robot").apply { putAll(Robots.NAMES); putAll(Animals.NAMES) },
        "color" to linkedMapOf("sky" to "Sky blue", "cherry" to "Cherry red", "lime" to "Toxic lime").apply {
            Robots.COLORS.forEach { (k, v) -> put(k, v.label) }
            Animals.COLORS.forEach { (k, v) -> put(k, v.label) }
        },
        "head" to linkedMapOf("box" to "Box", "round" to "Round", "dome" to "Dome"),
        "body" to linkedMapOf("classic" to "Classic", "barrel" to "Barrel", "slim" to "Slim"),
        "legs" to linkedMapOf("boots" to "Rocket boots", "springs" to "Springs", "mech" to "Mech feet"),
        "antenna" to linkedMapOf("ball" to "Ball", "twin" to "Twin", "propeller" to "Propeller"),
    )
    val DEFAULT_LOOK = mapOf("animal" to "robot", "color" to "sky", "head" to "box", "body" to "classic", "legs" to "boots", "antenna" to "ball")

    /** Which colour keys go with a buddy (the robot's palettes, or that animal's colours). */
    fun colorsFor(animal: String): List<String> =
        if (animal == "robot") PALETTES.keys.toList()
        else if (animal in Robots.NAMES) Robots.COLORS.filterValues { it.animal == animal }.keys.toList()
        else Animals.COLORS.filterValues { it.animal == animal }.keys.toList()

    /** Which parts the Look screen shows for a buddy (animals only pick a colour). */
    fun partsFor(animal: String): List<String> = listOf("animal", "color") + if (animal == "robot") ROBOT_PARTS else emptyList()

    fun fullLook(look: Map<String, String>?): Map<String, String> {
        val out = DEFAULT_LOOK.toMutableMap()
        look?.forEach { (k, v) -> if (PARTS[k]?.containsKey(v) == true) out[k] = v }
        val ok = colorsFor(out["animal"]!!)
        if (out["color"] !in ok) out["color"] = ok.first()
        look?.get("art")?.let { if (Art.keeps(it, out)) out["art"] = it }     // the PC's pictures of a buddy we can't draw (Art.kt)
        return out
    }

    /** Robots get jets, the tech theme and the robot voice; everything else is an animal (like the PC's kinds.py). */
    fun isRobotKind(animal: String?) = animal.isNullOrEmpty() || animal == "robot" || animal in Robots.NAMES
    fun isPet(look: Map<String, String>?): Boolean {
        val full = fullLook(look)
        Art.about(full)?.let { return !it.second }          // shown with the PC's pictures: the PC says which it is
        return !isRobotKind(full["animal"])
    }

    private val paint = Paint().apply { isAntiAlias = false }

    fun draw(cv: Canvas, s: Float, pose: Pose, lookIn: Map<String, String>?) {
        val look = fullLook(lookIn)
        look["art"]?.let { if (Art.draw(cv, s, pose, it)) return }
        if (look["animal"] in Robots.NAMES) return Robots.draw(cv, s, pose, look["animal"]!!, look["color"]!!)
        if (look["animal"] != "robot") return Animals.draw(cv, s, pose, look["animal"]!!, look["color"]!!)
        val pal = PALETTES[look["color"]] ?: PALETTES["sky"]!!
        fun px(x: Float, y: Float, w: Float = 1f, h: Float = 1f, c: Int = OUT) {
            paint.color = c
            cv.drawRect(x * s, y * s, (x + w) * s, (y + h) * s, paint)
        }
        fun px(x: Int, y: Int, w: Int = 1, h: Int = 1, c: Int = OUT) = px(x.toFloat(), y.toFloat(), w.toFloat(), h.toFloat(), c)

        val t = pose.t
        val by = pose.by
        val alert = pose.alert
        val eye = if (alert) EYE_ALERT else pal.eye
        val bent = pose.bent

        // ---- antenna
        val tip = if (alert && pose.flash) EYE_ALERT else pal.tip
        when (look["antenna"]) {
            "twin" -> {
                px(6, 1 + by, 1, 2); px(5, 0 + by, 2, 1, tip)
                if (bent) { px(12, 2 + by); px(13, 1 + by); px(14, 1 + by, 2, 1, tip) }
                else { px(11, 1 + by, 1, 2); px(11, 0 + by, 2, 1, tip) }
            }
            "propeller" -> {
                if (bent) { px(9, 2 + by); px(10, 1 + by); px(10, 0 + by, 4, 1, tip) }
                else {
                    px(9, 1 + by, 1, 2)
                    val spin = (t / (if (pose.flame > 0) 1 else 3)) % 4
                    val width = intArrayOf(7, 3, 1, 3)[spin]
                    px(9.5f - width / 2f, (0 + by).toFloat(), width.toFloat(), 1f, tip)
                    px(9, 0 + by)
                }
            }
            else -> {
                if (bent) { px(9, 2 + by); px(10, 1 + by); px(11, 1 + by, 2, 1, tip) }
                else { px(9, 1 + by, 1, 2); px(8, 0 + by, 3, 1, tip) }
            }
        }

        // ---- head
        when (look["head"]) {
            "round" -> {
                px(4, 3 + by, 10, 1); px(3, 4 + by, 12, 6); px(4, 10 + by, 10, 1)
                px(4, 4 + by, 10, 6, pal.body)
                px(2, 6 + by, 1, 2, pal.shade); px(15, 6 + by, 1, 2, pal.shade)
            }
            "dome" -> {
                px(5, 2 + by, 8, 1); px(4, 3 + by, 10, 1); px(3, 4 + by, 12, 7)
                px(5, 3 + by, 8, 1, pal.body); px(4, 4 + by, 10, 6, pal.body)
                px(6, 3 + by, 2, 1, Color.argb(140, 255, 255, 255))
                px(4, 9 + by, 10, 1, pal.shade)
            }
            else -> { px(3, 3 + by, 12, 8); px(4, 4 + by, 10, 6, pal.body) }
        }
        px(5, 5 + by, 8, 4, SCREEN)
        if (pose.crack) for ((cx, cy) in listOf(5 to 5, 6 to 6, 7 to 6, 7 to 7, 8 to 8, 12 to 5, 11 to 6)) px(cx, cy + by, 1, 1, CRACK)

        // ---- eyes
        when {
            pose.eyes == "x" -> for (ex in intArrayOf(7, 10)) {
                px(ex, 5 + by, 1, 1, eye); px(ex + 2, 5 + by, 1, 1, eye); px(ex + 1, 6 + by, 1, 1, eye)
                px(ex, 7 + by, 1, 1, eye); px(ex + 2, 7 + by, 1, 1, eye)
            }
            pose.eyes == "happy" -> {
                for (ex in intArrayOf(7, 10)) { px(ex, 6 + by, 1, 1, eye); px(ex + 1, 5 + by, 1, 1, eye); px(ex + 2, 6 + by, 1, 1, eye) }
                px(8, 8 + by, 3, 1, eye)
            }
            pose.eyes == "dazed" -> { px(7, 7 + by, 2, 1, eye); px(11, 5 + by, 1, 3, eye) }
            pose.blink -> { px(7, 7 + by, 2, 1, eye); px(10, 7 + by, 2, 1, eye) }
            else -> {
                val eh = if (alert) 3 else 2
                val oy = if (alert) 0 else 1
                px(8, 5 + by + oy, 1, eh, eye); px(11, 5 + by + oy, 1, eh, eye)
            }
        }
        if (pose.mouth) px(9, 8 + by, 2, 1, eye)

        // ---- neck + body
        px(8, 11 + by, 2, 1)
        val light = if ((t / 15) % 2 == 1) pal.eye else pal.shade
        when (look["body"]) {
            "barrel" -> {
                px(4, 12 + by, 10, 1); px(3, 13 + by, 12, 4); px(4, 17 + by, 10, 1)
                px(4, 13 + by, 10, 4, pal.body); px(4, 16 + by, 10, 1, pal.shade)
                px(5, 14 + by, 1, 1, pal.shade); px(12, 14 + by, 1, 1, pal.shade); px(8, 14 + by, 2, 1, light)
            }
            "slim" -> {
                px(5, 12 + by, 8, 6); px(6, 13 + by, 6, 4, pal.body); px(6, 15 + by, 6, 1, pal.shade)
                px(8, 15 + by, 2, 1, light); px(4, 13 + by); px(13, 13 + by)
            }
            else -> {
                px(4, 12 + by, 10, 6); px(5, 13 + by, 8, 4, pal.body); px(5, 16 + by, 8, 1, pal.shade)
                px(8, 14 + by, 2, 1, light)
            }
        }

        // ---- arms
        val sh = pal.shade
        when (pose.arms) {
            "flop" -> { px(0, 16 + by, 4, 2, sh); px(14, 16 + by, 4, 2, sh) }
            "up" -> { px(2, 9 + by, 2, 4, sh); px(14, 9 + by, 2, 4, sh) }
            "wave" -> { px(2, 13 + by, 2, 4, sh); px(14, 9 + by, 2, 4, sh) }
            "wave2" -> { px(2, 13 + by, 2, 4, sh); px(14, 11 + by, 2, 2, sh); px(16, 8 + by, 2, 3, sh) }
            "eat" -> { px(2, 13 + by, 2, 4, sh); px(14, 11 + by, 2, 3, sh); px(12, 8 + by, 2, 2, sh) }
            else -> { px(2, 13 + by, 2, 4, sh); px(14, 13 + by, 2, 4, sh) }
        }

        // ---- legs
        if (pose.legs == Pose.SPLAT) {
            px(2, 19, 5, 2); px(11, 19, 5, 2); px(0, 19, 3, 2, pal.boot); px(15, 19, 3, 2, pal.boot); return
        }
        if (pose.legs == Pose.SIT) {
            px(6, 18 + by, 5, 2); px(11, 18 + by, 3, 2, pal.boot); px(14, 18 + by, 1, 2, NOZZLE); return
        }
        val lg = look["legs"]
        fun foot(x: Int, lift: Int, flame: Int) {
            when (lg) {
                "springs" -> {
                    var k = 0
                    for (yy in 18 until 21 - lift) { px(x + (k % 2), yy, 1, 1, NOZZLE); k++ }
                    px(x - 1, 21 - lift, 4, 1, pal.boot); px(x - 1, 21 - lift, 1, 1, pal.bootHi)
                }
                "mech" -> {
                    px(x, 18, 2, 1, NOZZLE); px(x, 19 - lift, 2, 1)
                    px(x - 1, 20 - lift, 5, 1, pal.bootHi); px(x - 1, 21 - lift, 5, 1, pal.boot); px(x + 3, 21 - lift)
                }
                else -> {
                    px(x, 18, 2, 1); px(x - 1, 19 - lift, 4, 2, pal.boot)
                    px(x - 1, 19 - lift, 1, 1, pal.bootHi); px(x - 1, 21 - lift, 4, 1, NOZZLE)
                }
            }
            if (flame > 0) {
                val fl = flame + if ((t / 2) % 2 == 1) 1 else 0
                px(x - 1, 22 - lift, 4, 1, FLAME_O)
                px(x, 23 - lift, 2, fl, FLAME_O)
                px(x, 22 - lift, 2, maxOf(1, fl - 1), FLAME_Y)
                px(x, 22 - lift, 1, 1, Color.WHITE)
            }
        }
        if (pose.flame > 0) { foot(6, 0, pose.flame); foot(11, 0, pose.flame); return }
        foot(6, if (pose.legs == 2) 1 else 0, 0)
        foot(11, if (pose.legs == 0) 1 else 0, 0)
    }

    /** Three juggled bolts above his head (robot grid space). */
    fun drawJuggle(cv: Canvas, s: Float, t: Int, dur: Int, by: Int) {
        for (k in 0 until 3) {
            val ph = t * 0.11 + k * 2.094
            var x = 9 + Math.cos(ph) * 6
            var y = 3 - Math.abs(Math.sin(ph)) * 9 + by
            if (t > dur - 12) { y = 11.0 + by; x = 9.0 + (k - 1) * 3 }
            paint.color = BOLT_GRAY
            cv.drawRect(((x - 1) * s).toFloat(), (y * s).toFloat(), ((x + 1) * s).toFloat(), ((y + 2) * s).toFloat(), paint)
            paint.color = BOLT_DARK
            cv.drawRect(((x - 0.5) * s).toFloat(), ((y + 0.5) * s).toFloat(), ((x + 0.5) * s).toFloat(), ((y + 1.5) * s).toFloat(), paint)
        }
    }
}
