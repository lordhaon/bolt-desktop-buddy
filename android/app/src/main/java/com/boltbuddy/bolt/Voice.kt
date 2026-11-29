package com.boltbuddy.bolt

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.sin

/**
 * Bolt's voice: Android text-to-speech with the pitch / speed from his settings, then the same
 * "tin can" robot effect as the PC (ring modulation at 55 Hz + a 6 ms comb echo).
 */
object Voice {
    private var tts: TextToSpeech? = null
    private var ready = false
    private val pending = ArrayList<String>()
    private lateinit var cacheDir: File
    private val worker = Executors.newSingleThreadExecutor()
    private val done = ConcurrentHashMap<String, CountDownLatch>()
    @Volatile private var gen = 0
    @Volatile private var track: AudioTrack? = null
    @Volatile var speaking = false
        private set
    private val queued = AtomicInteger()
    private var failed = false
    private var app: Context? = null
    /** Voice chat: play everything ourselves instead of leaving it to the voice engine, and hold the sound while talking. */
    @Volatile var chatting = false
    /** Why the last thing couldn't be said, for the voice chat to show. */
    @Volatile var problem: String? = null
    /** How many things he's been asked to say. */
    var said = 0
        private set
    /** Talking, or about to. */
    val busy get() = speaking || queued.get() > 0 || (!failed && pending.isNotEmpty())

    // Google voice codes (they don't say "male"/"female" in their names).
    private val MALE = listOf("iom", "iol", "tpd")
    private val FEMALE = listOf("tpf", "sfg", "tpc", "iob", "iog")

    fun init(ctx: Context) {
        if (tts != null) return
        app = ctx.applicationContext
        cacheDir = ctx.applicationContext.cacheDir
        tts = TextToSpeech(ctx.applicationContext) { status ->
            ready = status == TextToSpeech.SUCCESS
            failed = !ready
            if (failed) problem = "the phone's voice engine didn't start"
            if (ready) {
                tts?.language = Locale.getDefault()
                applySettings()
                tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                    override fun onStart(id: String?) { if (id?.startsWith("live") == true) speaking = true }
                    override fun onDone(id: String?) { id?.let { done.remove(it)?.countDown() }; if (id?.startsWith("live") == true) speaking = false }
                    override fun onStop(id: String?, interrupted: Boolean) { id?.let { done.remove(it)?.countDown() }; if (id?.startsWith("live") == true) speaking = false }
                    @Deprecated("old API") override fun onError(id: String?) { id?.let { done.remove(it)?.countDown() }; speaking = false }
                    override fun onError(id: String?, code: Int) { problem = "voice engine error $code"; id?.let { done.remove(it)?.countDown() }; speaking = false }
                })
                pending.forEach { say(it) }
                pending.clear()
            }
        }
    }

    fun applySettings() {
        val t = tts ?: return
        t.setPitch((1f + Prefs.pitch * 0.07f).coerceIn(0.5f, 2f))
        t.setSpeechRate((1f + Prefs.rate * 0.08f).coerceIn(0.5f, 2f))
        try {
            val lang = Locale.getDefault().language
            val offline = t.voices?.filter {
                it.locale.language == lang && !it.isNetworkConnectionRequired && "notInstalled" !in it.features
            } ?: return
            val codes = if (Prefs.female) FEMALE else MALE
            val pick = codes.firstNotNullOfOrNull { c -> offline.firstOrNull { it.name.contains("-x-$c-") } }
                ?: offline.firstOrNull { it.name.lowercase().contains(if (Prefs.female) "female" else "male") }
            pick?.let { t.voice = it }
        } catch (_: Exception) {
        }
    }

    fun say(text: String) {
        said++
        if (!Prefs.voiceOn) return
        val clean = text.replace(Regex("°[FC]?"), " degrees").replace(Regex("[\\p{So}\\p{Cn}*_#`]"), "").trim()
        if (clean.isEmpty()) return
        problem = null
        if (!ready) {
            if (failed) problem = "the phone's voice engine didn't start" else pending.add(clean)
            return
        }
        val g = gen
        queued.incrementAndGet()
        worker.execute { try { if (g == gen) speakRobot(clean, g) } finally { queued.decrementAndGet() } }
    }

    fun stop() {
        gen++
        pending.clear()
        tts?.stop()
        done.keys.toList().forEach { done.remove(it)?.countDown() }      // don't keep the next thing waiting on this one
        try { track?.pause(); track?.flush() } catch (_: Exception) {}
        speaking = false
    }

    // ------------------------------------------------------------------ robot voice
    private fun speakRobot(text: String, g: Int) {
        val t = tts ?: return
        val amount = if (Robot.isPet(Prefs.look)) 0f else Prefs.robot     // animals always use a plain voice, like the PC
        if (amount <= 0f && !chatting) return live(t, text)
        val id = "file${System.nanoTime()}"
        val f = File(cacheDir, "say.wav")
        try { f.delete() } catch (_: Exception) {}       // never play an old one by mistake
        val latch = CountDownLatch(1)
        done[id] = latch
        if (t.synthesizeToFile(text, null, f, id) != TextToSpeech.SUCCESS) {
            done.remove(id)
            return live(t, text)
        }
        latch.await(20, TimeUnit.SECONDS)
        if (g != gen) return
        val wav = try { readWav(f) } catch (_: Exception) { null }
        if (wav == null) return live(t, text)
        val (rate, pcm) = wav
        if (amount > 0f) robotize(pcm, rate, amount)
        val audio = app?.getSystemService(Context.AUDIO_SERVICE) as? AudioManager
        val focus = if (!chatting) null else AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT)
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setOnAudioFocusChangeListener({ }, Handler(Looper.getMainLooper())).build()
        focus?.let { audio?.requestAudioFocus(it) }
        try { play(pcm, rate, g) } finally { focus?.let { audio?.abandonAudioFocusRequest(it) } }
    }

    private fun live(t: TextToSpeech, text: String) {
        speaking = true
        if (t.speak(text, TextToSpeech.QUEUE_ADD, null, "live${System.nanoTime()}") != TextToSpeech.SUCCESS) {
            speaking = false
            problem = "the voice engine isn't answering"
        }
    }

    /** Returns (sample rate, 16-bit mono samples). */
    private fun readWav(f: File): Pair<Int, ShortArray>? {
        val b = ByteBuffer.wrap(f.readBytes()).order(ByteOrder.LITTLE_ENDIAN)
        if (b.limit() < 44) return null
        b.position(12)
        var rate = 0; var channels = 1; var bits = 16
        while (b.remaining() >= 8) {
            val idBytes = ByteArray(4); b.get(idBytes)
            val size = b.int
            val name = String(idBytes)
            if (name == "fmt ") {
                val start = b.position()
                b.short; channels = b.short.toInt(); rate = b.int; b.int; b.short; bits = b.short.toInt()
                b.position(start + size)
            } else if (name == "data") {
                if (bits != 16 || rate == 0) return null
                val n = minOf(size, b.remaining()) / 2
                val all = ShortArray(n); b.asShortBuffer().get(all)
                if (channels == 1) return rate to all
                return rate to ShortArray(n / channels) { all[it * channels] }
            } else b.position(minOf(b.limit(), b.position() + size + (size and 1)))
        }
        return null
    }

    /** Same recipe as the PC (voice.py robotize): ring-modulate + short metallic comb echo. */
    private fun robotize(x: ShortArray, sr: Int, amount: Float) {
        val y = FloatArray(x.size)
        val w = 2 * PI * 55 / sr
        for (i in x.indices) {
            val s = x[i] / 32768f
            y[i] = s * (1 - 0.6f * amount) + s * sin(w * i).toFloat() * (0.9f * amount)
        }
        val d = (sr * 0.006).toInt()
        for (i in y.size - 1 downTo d) y[i] += y[i - d] * 0.45f * amount
        var peak = 0f
        for (v in y) peak = maxOf(peak, abs(v))
        if (peak == 0f) peak = 1f
        for (i in x.indices) x[i] = ((y[i] / peak * 0.9f).coerceIn(-1f, 1f) * 32767).toInt().toShort()
    }

    private fun play(pcm: ShortArray, rate: Int, g: Int) {
        val minBuf = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val tr = AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setBufferSizeInBytes(maxOf(minBuf, rate / 5 * 2))
            .setTransferMode(AudioTrack.MODE_STREAM).build()
        track = tr
        speaking = true
        try {
            tr.play()
            var off = 0
            while (off < pcm.size && g == gen) {
                val n = tr.write(pcm, off, minOf(4096, pcm.size - off))
                if (n <= 0) break
                off += n
            }
            // wait for the tail of the buffer to finish playing
            while (g == gen && tr.playbackHeadPosition < off) Thread.sleep(20)
        } catch (e: Exception) {
            problem = "the sound wouldn't play (${e.javaClass.simpleName})"
        } finally {
            try { tr.stop() } catch (_: Exception) {}
            tr.release()
            if (track === tr) track = null
            speaking = false
        }
    }
}
