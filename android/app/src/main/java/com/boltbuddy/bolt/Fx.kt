package com.boltbuddy.bolt

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import org.json.JSONObject
import kotlin.math.max
import kotlin.math.roundToInt

/**
 * Pixel effects over Bolt: confetti, a poof, a zap, hearts, Zs and more, the same ones as the PC (fx.py).
 * From pixelfx by Patch and Hugo Duprez (https://github.com/patch-gg/pixelfx, MIT License): baked into sprite sheets
 * in the PC's effects/ folder, which the build copies into the app's assets/effects.
 */
object Fx {
    const val CREDIT = "Effects from pixelfx by Patch and Hugo Duprez (MIT): github.com/patch-gg/pixelfx"
    const val STOCK_H = 38            // the stand-in character pixelfx draws its over-the-head effects round

    /** How one is laid out in its sheet: frame size, how many, how fast, where its middle is, and where on him it goes. */
    data class Info(val name: String, val w: Int, val h: Int, val n: Int, val fps: Int, val loop: Boolean, val ox: Int, val oy: Int,
                    val cols: Int, val actor: Boolean) {
        val where get() = WHERE[name] ?: "feet"
    }

    val WHERE = mapOf("confetti" to "feet", "poof" to "feet", "zap" to "middle", "hearts" to "head", "sleep" to "head",
        "alert" to "head", "sparkle" to "feet", "dizzy" to "head", "halo" to "head")

    fun parse(json: String): Map<String, Info> {
        val o = JSONObject(json)
        return o.keys().asSequence().mapNotNull { k ->
            val m = o.optJSONObject(k) ?: return@mapNotNull null
            val i = Info(k, m.optInt("w"), m.optInt("h"), m.optInt("n"), m.optInt("fps", 30), m.optBoolean("loop"),
                m.optInt("ox"), m.optInt("oy"), max(1, m.optInt("cols", 1)), m.optBoolean("actor"))
            if (i.w in 1..1024 && i.h in 1..1024 && i.n in 1..1000 && i.fps in 1..120) k to i else null
        }.toMap()
    }

    /** Which frame `secs` after it started, or null when it's over. Loops go round until `until` (when there is one). */
    fun frameAt(i: Info, secs: Double, until: Double? = null): Int? {
        val f = (secs * i.fps).toInt()
        if (i.loop && until != null) return if (secs < until) f % i.n else null
        return if (f < i.n) f else null
    }

    /** Pixel size for a buddy `tall` art cells high at s px a cell (pixelfx draws round a character STOCK_H high). */
    fun pixel(s: Float, tall: Int) = max(1f, (s * tall / STOCK_H).roundToInt().toFloat())

    private var infos: Map<String, Info>? = null
    private val sheets = HashMap<String, Bitmap?>()
    private val paint by lazy { Paint().apply { isFilterBitmap = false; isAntiAlias = false } }

    fun all(ctx: Context): Map<String, Info> = infos ?: try {
        parse(ctx.assets.open("effects/effects.json").bufferedReader().use { it.readText() })
    } catch (_: Exception) { emptyMap() }.also { infos = it }

    private fun sheet(ctx: Context, name: String): Bitmap? = sheets.getOrPut(name) {
        try { ctx.assets.open("effects/$name.png").use { BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inScaled = false }) } }
        catch (_: Exception) { null }
    }

    /** One playing. */
    class Playing(val info: Info, val started: Long, val until: Double?) {
        fun frame(now: Long) = frameAt(info, (now - started) / 1000.0, until)
    }

    fun start(ctx: Context, name: String, secs: Double?): Playing? {
        val i = all(ctx)[name] ?: return null
        if (sheet(ctx, name) == null) return null
        return Playing(i, System.currentTimeMillis(), secs)
    }

    /** Where its frame goes (left, top, right, bottom) for a buddy whose art (s px a cell) has its middle at x and its top at top:
     *  the effect's middle on his head, middle or feet. */
    fun box(p: Playing, x: Float, top: Float, s: Float, padTop: Int, gridH: Int): FloatArray {
        val i = p.info
        val px = pixel(s, gridH)
        val row = when (i.where) { "head" -> padTop.toFloat(); "middle" -> padTop + gridH / 2f; else -> (padTop + gridH).toFloat() }
        var ay = top + row * s
        if (i.where == "head" && i.actor) ay += STOCK_H * px        // drawn round a taller character: down to his head
        val l = x - i.ox * px; val t = ay - i.oy * px
        return floatArrayOf(l, t, l + i.w * px, t + i.h * px)
    }

    fun draw(ctx: Context, cv: Canvas, p: Playing, f: Int, b4: FloatArray) {
        val b = sheet(ctx, p.info.name) ?: return
        val i = p.info
        val c = f % i.cols; val r = f / i.cols
        cv.drawBitmap(b, Rect(c * i.w, r * i.h, (c + 1) * i.w, (r + 1) * i.h), RectF(b4[0], b4[1], b4[2], b4[3]), paint)
    }
}
