package com.boltbuddy.bolt

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.RectF
import org.json.JSONObject

/**
 * Your PC's buddy as pictures (ArtCore), for when the PC shows a buddy this app can't draw itself: one a plugin adds
 * (a custom character), or one added to the PC's own files. Without these the phone fell back to the default robot.
 *
 * Sync asks the PC for them (it sends the id it has), and the PC only sends them when they've changed. A look the phone
 * can draw itself never uses them, so built-in buddies keep their own animation.
 * When they're in use, the phone's look carries "art" = their id next to the closest look it knows (Robot.fullLook
 * keeps it only while that matches), and that key is never sent anywhere (Sync, BotLink).
 */
object Art {
    private var loaded = false
    private var core: ArtCore? = null
    private var bitmaps = arrayOfNulls<Bitmap>(0)
    private var fallback: Map<String, String>? = null
    private val paint = Paint().apply { isAntiAlias = false; isFilterBitmap = false }
    private val dst = RectF()

    @Synchronized private fun get(): ArtCore? {
        if (!loaded) { loaded = true; set(ArtCore.parse(Prefs.pcArt)) }
        return core
    }

    private fun set(c: ArtCore?) {
        core = c
        bitmaps = arrayOfNulls(c?.count ?: 0)
        fallback = c?.let { Robot.fullLook(it.look) }
    }

    /** The id of the pictures we have ("" = none), so the PC knows whether to send new ones. */
    val id get() = get()?.id ?: ""

    /** New pictures from the PC. True if they're different from the ones we had. */
    @Synchronized fun store(o: JSONObject): Boolean {
        val c = ArtCore.parse(o) ?: return false
        if (c.id == id) return false
        Prefs.pcArt = o.toString()
        set(c)
        return true
    }

    @Synchronized fun clear() { Prefs.pcArt = ""; loaded = true; set(null) }

    /** True if this app can't draw `look` (an unknown buddy, or a colour it doesn't have for it). */
    fun unknown(look: Map<String, String>): Boolean {
        val animal = look["animal"] ?: return false
        if (Robot.PARTS["animal"]?.containsKey(animal) != true) return true
        val color = look["color"] ?: return false
        return color !in Robot.colorsFor(animal)
    }

    /** The look to keep for one from the PC: the closest one we know, plus "art" if we have pictures of the real one. */
    fun lookFor(raw: Map<String, String>): Map<String, String> {
        val plain = raw - "art"
        val full = Robot.fullLook(plain)
        val c = get() ?: return full
        return if (unknown(plain) && c.look["animal"] == plain["animal"] && c.look["color"] == plain["color"]) full + ("art" to c.id) else full
    }

    /** For Robot.fullLook: keep "art" only for our pictures, and only while the rest is still what it stood in for. */
    fun keeps(artId: String, rest: Map<String, String>): Boolean {
        val c = get() ?: return false
        return c.id == artId && rest == fallback
    }

    /** The buddy's name and whether it's a robot, if `look` is shown with pictures. */
    fun about(look: Map<String, String>?): Pair<String, Boolean>? {
        val artId = look?.get("art") ?: return null
        val c = get() ?: return null
        return if (artId == c.id) c.label to c.robot else null
    }

    /** Draw the picture closest to `pose`, in Robot.draw's space. False if there are no pictures for this id. */
    fun draw(cv: Canvas, s: Float, pose: Pose, artId: String): Boolean {
        val c = get() ?: return false
        if (c.id != artId) return false
        val legs = when (pose.legs) { Pose.SIT -> -2; Pose.SPLAT -> -1; else -> pose.legs }
        val i = c.pick(ArtCore.Want(pose.arms, legs, pose.by, pose.eyes ?: "", pose.blink, pose.mouth, pose.alert,
            pose.flash, pose.flame, pose.snack, pose.crack || pose.bent, pose.t,
            if (pose.eyes == null && !pose.blink && !pose.alert) pose.feel ?: Faces.CONTENT else Faces.CONTENT))
        val bm = bitmaps[i] ?: Bitmap.createBitmap(c.argb(i), c.w, c.h, Bitmap.Config.ARGB_8888).also { bitmaps[i] = it }
        dst.set(-c.padX * s, -c.padTop * s, (-c.padX + c.w.toFloat() / c.scale) * s, (-c.padTop + c.h.toFloat() / c.scale) * s)
        cv.drawBitmap(bm, null, dst, paint)
        return true
    }
}
