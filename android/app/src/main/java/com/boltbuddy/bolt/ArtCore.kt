package com.boltbuddy.bolt

import org.json.JSONObject
import java.util.Base64
import java.util.zip.Inflater
import kotlin.math.abs

/**
 * Pictures of a buddy drawn by the PC (its buddy_art.py), for a buddy this app can't draw itself, like a plugin's
 * custom character. No Android here (Art.kt turns these into bitmaps), so it's tested on its own (ArtTest).
 * The JSON is described in buddy_art.py: a palette, the poses drawn, and one palette index byte per pixel.
 */
class ArtCore private constructor(
    val id: String, val look: Map<String, String>, val label: String, val robot: Boolean,
    val w: Int, val h: Int, val scale: Int, val padX: Int, val padTop: Int,
    val pal: IntArray, val frames: List<Want>, private val px: ByteArray,
) {
    /** A pose, in the phone's terms (Pose in Robot.kt): legs 0-3 walking, -1 splat, -2 sit. t = -1: any time. */
    data class Want(
        val arms: String = "down", val legs: Int = 1, val by: Int = 0, val eyes: String = "",
        val blink: Boolean = false, val mouth: Boolean = false, val alert: Boolean = false, val flash: Boolean = false,
        val flame: Int = 0, val snack: Boolean = false, val crack: Boolean = false, val t: Int = -1,
        val feel: String = "content",     // his mood (Faces.FEELS); pictures from before moods are all "content"
    )

    val count get() = frames.size

    /** Frame i as ARGB colours, row by row (w x h). */
    fun argb(i: Int): IntArray {
        val o = i * w * h
        return IntArray(w * h) { pal[px[o + it].toInt() and 0xff] }
    }

    /** How far a drawn pose is from the wanted one (0 = the same). Getting the legs and wings right matters most. */
    fun distance(f: Want, p: Want): Int {
        var d = 0
        val walkF = f.legs in 0..3; val walkP = p.legs in 0..3
        d += if (f.legs == p.legs) 0 else if (walkF && walkP) 4 else 20
        d += if ((f.flame > 0) != (p.flame > 0)) 20 else if (f.flame != p.flame) 3 else 0
        if (f.arms != p.arms) d += 6
        if (f.eyes != p.eyes) d += 5
        if (f.feel != p.feel) d += 1                              // talking and walking matter more than his mood
        d += 2 * abs(f.by - p.by)
        if (f.blink != p.blink) d += 2
        if (f.mouth != p.mouth) d += 2
        if (f.alert != p.alert) d += 2
        if (f.flash != p.flash) d += 1
        if (f.snack != p.snack) d += 1
        if (f.crack != p.crack) d += 1
        if (f.t >= 0 && (f.t / 3) % 2 != (p.t / 3) % 2) d += 1      // the two flying frames take turns
        return d
    }

    private val picked = HashMap<Want, Int>()
    private val timed = frames.any { it.t >= 0 }

    /** Which frame to show for a pose: the closest one drawn. */
    fun pick(p: Want): Int = picked.getOrPut(p.copy(t = if (timed) (p.t / 3) % 2 * 3 else -1)) {
        var best = 0; var bestD = Int.MAX_VALUE
        frames.forEachIndexed { i, f -> val d = distance(f, p); if (d < bestD) { best = i; bestD = d } }
        best
    }

    companion object {
        const val VERSION = 1
        private const val MAX_PIXELS = 4_000_000
        private val ID = Regex("[0-9a-f]{8,64}")

        /** null if it's not usable (a newer format, damaged, or too big). */
        fun parse(text: String?): ArtCore? = try {
            if (text.isNullOrEmpty()) null else parse(JSONObject(text))
        } catch (_: Exception) { null }

        fun parse(o: JSONObject): ArtCore? = try {
            val id = o.getString("id")
            val w = o.getInt("w"); val h = o.getInt("h"); val scale = o.optInt("scale", 2)
            val pa = o.getJSONArray("pal"); val fa = o.getJSONArray("frames"); val pad = o.getJSONArray("pad")
            val lo = o.getJSONObject("look")
            val ok = o.optInt("v") == VERSION && ID.matches(id) && w in 1..256 && h in 1..256 && scale in 1..8 &&
                pa.length() in 1..256 && fa.length() in 1..200 && w.toLong() * h * fa.length() <= MAX_PIXELS
            if (!ok) null else {
                val pal = IntArray(pa.length()) { java.lang.Long.parseLong(pa.getString(it).removePrefix("#"), 16).toInt() }
                pal[0] = 0
                val frames = List(fa.length()) { i ->
                    val f = fa.getJSONObject(i)
                    Want(f.optString("arms", "down"), f.optInt("legs", 1), f.optInt("by", 0), f.optString("eyes", ""),
                        f.optBoolean("blink"), f.optBoolean("mouth"), f.optBoolean("alert"), f.optBoolean("flash"),
                        f.optInt("flame", 0), f.optBoolean("snack"), f.optBoolean("crack"), if (f.has("t")) f.getInt("t") else -1,
                        f.optString("feel", "content").ifEmpty { "content" })
                }
                val px = inflate(Base64.getDecoder().decode(o.getString("px")), w * h * frames.size)
                if (px == null || px.any { (it.toInt() and 0xff) >= pal.size }) null
                else ArtCore(id, lo.keys().asSequence().take(10).associate { it.take(20) to lo.optString(it).take(20) },
                    o.optString("label").take(40), o.optBoolean("robot"), w, h, scale, pad.getInt(0), pad.getInt(1), pal, frames, px)
            }
        } catch (_: Exception) { null }

        /** Exactly n bytes, or null. */
        private fun inflate(data: ByteArray, n: Int): ByteArray? {
            val inf = Inflater()
            try {
                inf.setInput(data)
                val out = ByteArray(n)
                var got = 0
                while (got < n && !inf.finished()) {
                    val k = inf.inflate(out, got, n - got)
                    if (k == 0 && (inf.needsInput() || inf.needsDictionary())) break
                    got += k
                }
                if (got != n) return null
                if (!inf.finished()) { val extra = ByteArray(1); if (inf.inflate(extra) > 0) return null }
                return out
            } finally { inf.end() }
        }
    }
}
