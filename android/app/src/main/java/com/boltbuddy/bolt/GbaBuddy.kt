package com.boltbuddy.bolt

import android.graphics.Bitmap
import android.os.Handler
import android.os.Looper
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL
import kotlin.math.abs
import kotlin.random.Random

/**
 * Bolt on the couch while you play: notices what happens on the screen (fades, flashes, new scenes, button mashing,
 * being stuck), says something now and then, and turns playing together into pet XP. Same rules as the PC plugin:
 * 2 XP every 5 minutes you're actually playing, +5 for a new game, +5 at half an hour, 40 a day at most.
 */
class GbaBuddy(private val game: String, private val say: (String) -> Unit, private val toast: (String) -> Unit) {
    private val main = Handler(Looper.getMainLooper())
    private var n = 0
    private var tLast = 0L
    var played = 0.0; private set                  // seconds this session
    private var active = 0.0
    private var prevMean = -1.0
    private val hist = ArrayList<IntArray>()
    private var still = 0.0
    private var idleSaid = false
    private val marks = HashSet<Int>()
    private val lines = ArrayList<String>()
    @Volatile private var lastAt = 0L
    @Volatile private var busy = false
    private var greeted = false
    private val events = java.util.concurrent.ConcurrentLinkedQueue<String>()

    fun event(e: String) { events.add(e) }

    /** Every frame, on the emulator thread. Cheap: only every 15th frame does anything. */
    fun frame(emu: GbaEmu) {
        if (++n % 15 != 0) return
        val now = System.currentTimeMillis()
        val dt = if (tLast == 0L) 0.0 else minOf(1.0, (now - tLast) / 1000.0)
        tLast = now
        played += dt
        if (now - emu.lastInput < 45_000) {
            active += dt
            if (active >= 300) { active -= 300; xp(2, "") }
        }
        val px = emu.lastPixels ?: return
        val sig = sample(px, emu.frameW, emu.frameH, emu.pixelPitch)
        val mean = sig.average()
        var ev: String? = events.poll()
        if (!greeted && played > 6) { greeted = true; ev = "start" }
        if (ev == null && prevMean >= 0) {
            if (mean < 12 && prevMean > 40) ev = "dark"
            else if (mean > 225 && prevMean < 170) ev = "flash"
        }
        var diff = -1.0
        if (hist.size >= 8) {
            val old = hist[hist.size - 8]
            diff = sig.indices.sumOf { abs(sig[it] - old[it]) }.toDouble() / sig.size
            if (ev == null && diff > 55 && mean > 20) ev = "scene"
        }
        still = if (diff in 0.0..1.5) still + dt else if (still >= 0) 0.0 else still + dt
        if (ev == null && still > 60 && now - emu.lastInput < 20_000) { ev = "stuck"; still = -240.0 }
        if (now - emu.lastInput > 180_000) { if (ev == null && !idleSaid) { ev = "idle"; idleSaid = true } } else idleSaid = false
        emu.presses.removeAll { now - it > 2000 }
        if (ev == null && emu.presses.size >= 12) { ev = "mash"; emu.presses.clear() }
        val mins = (played / 60).toInt()
        for (m in listOf(15, 30, 60, 90, 120, 180)) if (mins >= m && marks.add(m)) {
            if (m == 30) xp(5, "half an hour")
            ev = "time:$m"; break
        }
        if (ev == null && GbaStore.vision && visionModel != null && now - lastAt > gap() * 1600L) ev = "look"
        prevMean = mean
        hist.add(sig); if (hist.size > 8) hist.removeAt(0)
        if (ev != null) maybe(ev, emu)
    }

    private fun gap() = when (GbaStore.commentary) { "Quiet" -> 240; "Chatty" -> 50; else -> 120 }

    private fun maybe(ev: String, emu: GbaEmu) {
        if (GbaStore.commentary == "Off" || busy) return
        val kind = ev.substringBefore(':')
        val now = System.currentTimeMillis()
        if (kind !in MUST && (now - lastAt < gap() * 1000L || Random.nextDouble() > (CHANCE[kind] ?: 0.5))) return
        busy = true; lastAt = now
        val png = if (GbaStore.vision) snapshot(emu) else null
        Thread({ talk(ev, png, now) }, "gba-buddy").start()
    }

    private fun talk(ev: String, png: ByteArray?, askedAt: Long) {
        try {
            val line = makeLine(ev, png)
            if (line.isNotBlank() && (System.currentTimeMillis() - askedAt < 45_000 || ev.substringBefore(':') in MUST)) {
                synchronized(lines) { lines.add(line); if (lines.size > 6) lines.removeAt(0) }
                main.post { say(line) }
            }
        } catch (_: Exception) {
        } finally { busy = false; lastAt = System.currentTimeMillis() }
    }

    private fun makeLine(ev: String, png: ByteArray?): String {
        val kind = ev.substringBefore(':'); val arg = ev.substringAfter(':', "")
        val mins = (played / 60).toInt()
        val what = SEEN[kind] ?: "We've been playing for $arg minutes now."
        val system = "You are ${Prefs.name}, a small cheerful buddy sitting next to your friend while they play $game on a Game Boy. " +
            "You're their couch buddy and commentator, talking to them (the player) as \"you\". React in ONE short sentence, " +
            "under 15 words: playful, warm, specific to the game when you can. No hashtags, no quotation marks, never say you're " +
            "an AI, and don't just describe the picture like a caption."
        var prompt = "$what We've played $mins minute${if (mins == 1) "" else "s"} so far."
        val recent = synchronized(lines) { lines.takeLast(4) }
        if (recent.isNotEmpty()) prompt += " Don't repeat any of these: " + recent.joinToString(" | ")
        var line = ""
        val model = visionModel
        if (png != null && model != null) line = clean(try { askVision(model, system, "$prompt This is the screen right now.", png) } catch (_: Exception) { "" })
        if (line.isEmpty()) line = clean(askText(system, prompt))
        if (line.isEmpty()) {
            val pool = CANNED[kind] ?: CANNED["look"]!!
            line = pool.random().replace("{game}", game).replace("{mins}", arg.ifEmpty { "$mins" })
        }
        return line
    }

    private fun askText(system: String, prompt: String): String {
        val lock = Object(); var out = ""; var done = false
        Ai.ask(system, prompt, 0.9, { synchronized(lock) { out = it; done = true; lock.notifyAll() } },
            { synchronized(lock) { done = true; lock.notifyAll() } })
        synchronized(lock) { val end = System.currentTimeMillis() + 40_000; while (!done && System.currentTimeMillis() < end) lock.wait(1000) }
        return out
    }

    private fun askVision(model: String, system: String, prompt: String, png: ByteArray): String {
        val c = URL(Prefs.ollamaUrl + "/api/chat").openConnection() as HttpURLConnection
        c.requestMethod = "POST"; c.doOutput = true; c.connectTimeout = 8000; c.readTimeout = 60_000
        c.setRequestProperty("Content-Type", "application/json")
        val body = JSONObject().put("model", model).put("stream", false).put("keep_alive", "10m")
            .put("options", JSONObject().put("num_predict", 60).put("temperature", 0.9))
            .put("messages", JSONArray().put(JSONObject().put("role", "system").put("content", system))
                .put(JSONObject().put("role", "user").put("content", prompt).put("images", JSONArray().put(Base64.encodeToString(png, Base64.NO_WRAP)))))
        try {
            c.outputStream.use { it.write(body.toString().toByteArray()) }
            if (c.responseCode != 200) return ""
            return JSONObject(c.inputStream.bufferedReader().readText()).optJSONObject("message")?.optString("content") ?: ""
        } finally { c.disconnect() }
    }

    private fun xp(n: Int, why: String) {
        if (!GbaStore.xpOn || n <= 0) return
        main.post {
            val give = minOf(n, 40 - GbaStore.xpToday())
            if (give <= 0) return@post
            GbaStore.addXpToday(give)
            Pet.earn { addXp(give) }
            toast("+$give XP with ${Prefs.name}" + if (why.isNotEmpty()) " ($why)" else "")
        }
    }

    /** +5 the first time you play a game together. */
    fun newGame() = xp(5, "a new game together")

    private fun snapshot(emu: GbaEmu): ByteArray? = try {
        val f = emu.frame ?: return null
        val crop = Bitmap.createBitmap(f, 0, 0, minOf(emu.frameW, f.width), minOf(emu.frameH, f.height))
        val big = Bitmap.createScaledBitmap(crop, crop.width * 2, crop.height * 2, false)
        ByteArrayOutputStream().also { big.compress(Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()
    } catch (_: Exception) { null }

    companion object {
        @Volatile var visionModel: String? = null
        private var lookedAt = 0L
        private val VISION = Regex("vl\\b|vl:|llava|vision|moondream|minicpm-v|gemma3|bakllava", RegexOption.IGNORE_CASE)

        /** Find a vision model on the Ollama server (in the background, once every few minutes). */
        fun findEyes() {
            if (!GbaStore.vision || System.currentTimeMillis() - lookedAt < 300_000) return
            lookedAt = System.currentTimeMillis()
            Thread {
                try {
                    val c = URL(Prefs.ollamaUrl + "/api/tags").openConnection() as HttpURLConnection
                    c.connectTimeout = 5000; c.readTimeout = 8000
                    val a = JSONObject(c.inputStream.bufferedReader().readText()).optJSONArray("models") ?: JSONArray()
                    visionModel = (0 until a.length()).map { a.getJSONObject(it).optString("name") }.firstOrNull { VISION.containsMatchIn(it) }
                    c.disconnect()
                } catch (_: Exception) { visionModel = null }
            }.start()
        }

        fun clean(t: String): String {
            var s = t.replace(Regex("<think>.*?</think>", RegexOption.DOT_MATCHES_ALL), "").trim()
            s = s.lineSequence().map { it.trim() }.firstOrNull { it.isNotEmpty() } ?: ""
            s = s.trim('"', '\'', '“', '”').trim()
            if (Regex("^\\w+\\s*:").containsMatchIn(s)) s = s.substringAfter(':').trim()
            if (s.split(' ').size > 18) Regex("(.+?[.!?])(\\s|$)").find(s)?.let { s = it.groupValues[1] }
            return s.take(160)
        }

        /** 160 brightness values (16 x 10) of an RGB565 picture. */
        fun sample(px: ByteArray, w: Int, h: Int, pitch: Int): IntArray {
            val out = IntArray(160)
            var i = 0
            for (gy in 0 until 10) {
                val row = (gy * h / 10 + h / 20) * pitch
                for (gx in 0 until 16) {
                    val o = row + (gx * w / 16 + w / 32) * 2
                    if (o + 1 >= px.size) { out[i++] = 0; continue }
                    val v = (px[o].toInt() and 0xFF) or ((px[o + 1].toInt() and 0xFF) shl 8)
                    val r = (v shr 11) shl 3; val g = ((v shr 5) and 63) shl 2; val b = (v and 31) shl 3
                    out[i++] = (r * 3 + g * 6 + b) / 10
                }
            }
            return out
        }

        private val MUST = setOf("start", "idle", "time")
        private val CHANCE = mapOf("scene" to .3, "dark" to .45, "flash" to .45, "stuck" to .8, "mash" to .6, "save" to .5,
            "load" to .7, "fast" to .35, "look" to 1.0)
        private val SEEN = mapOf(
            "start" to "We just started playing.",
            "dark" to "The screen just faded to black (a transition, a cutscene, or maybe they lost).",
            "flash" to "The screen just flashed bright white (a big hit, an attack, or something exciting).",
            "scene" to "The screen just changed to a whole new scene.",
            "stuck" to "The screen has looked the same for over a minute while they keep pressing buttons (stuck? reading?).",
            "idle" to "Nobody has pressed anything for a few minutes.",
            "mash" to "They're mashing buttons really fast.",
            "save" to "They just made a save state.",
            "load" to "They just loaded a save state (went back in time!).",
            "fast" to "They're fast-forwarding.",
            "look" to "Nothing special happened, just glancing at the game.")
        private val CANNED = mapOf(
            "start" to listOf("Ooh, {game}! Let's go!", "Snacks ready? Let's play {game}!", "I call dibs on watching. Go go go!"),
            "dark" to listOf("Ooh, dramatic.", "Lights out!", "Wait, what happened?!"),
            "flash" to listOf("Whoa! Bright!", "Kapow!", "Did you see that?!"),
            "scene" to listOf("New place! Ooh.", "Where are we now?", "Ooh, I like this bit."),
            "stuck" to listOf("Hmm, this part's tricky.", "Take your time. I'm not going anywhere."),
            "idle" to listOf("Still there? I'll guard the game.", "Pause break? I'll wait."),
            "mash" to listOf("Button mashing! My favourite strategy too.", "Those thumbs are fast!"),
            "save" to listOf("Smart. Save often!", "Saved! Safety first."),
            "load" to listOf("Time travel! I won't tell anyone.", "Do-over!"),
            "fast" to listOf("Zoom zoom!", "Skipping the boring bit, nice."),
            "look" to listOf("This is fun.", "You're doing great.", "I could watch this all day."),
            "time" to listOf("{mins} minutes already! Time flies.", "{mins} minutes of {game}. Best day."))
    }
}
