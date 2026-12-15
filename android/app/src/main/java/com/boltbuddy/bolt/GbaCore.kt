package com.boltbuddy.bolt

import android.graphics.Bitmap
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import com.sun.jna.Callback
import com.sun.jna.Library
import com.sun.jna.Memory
import com.sun.jna.Native
import com.sun.jna.NativeLong
import com.sun.jna.Pointer
import com.sun.jna.Structure
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.zip.ZipInputStream

/**
 * The Game Boy: the mGBA emulator (a libretro core, jniLibs/<abi>/libmgba_libretro.so, MPL-2.0, https://mgba.io)
 * driven through JNA, so there's no C of our own. Everything that touches the core runs on [GbaEmu]'s own thread.
 * The same idea as the PC plugin's retro.py.
 */
@Suppress("FunctionName")
interface LibRetro : Library {
    fun retro_api_version(): Int
    fun retro_init()
    fun retro_deinit()
    fun retro_set_environment(cb: EnvCb)
    fun retro_set_video_refresh(cb: VideoCb)
    fun retro_set_audio_sample(cb: SampleCb)
    fun retro_set_audio_sample_batch(cb: BatchCb)
    fun retro_set_input_poll(cb: PollCb)
    fun retro_set_input_state(cb: StateCb)
    fun retro_load_game(info: GameInfo): Byte          // C bool: one byte, so never read it as an int
    fun retro_get_system_av_info(info: AvInfo)
    fun retro_run()
    fun retro_reset()
    fun retro_unload_game()
    fun retro_serialize_size(): NativeLong            // size_t is a long on Android, 32 and 64 bit
    fun retro_serialize(data: Pointer, size: NativeLong): Byte
    fun retro_unserialize(data: Pointer, size: NativeLong): Byte
    fun retro_get_memory_data(id: Int): Pointer?
    fun retro_get_memory_size(id: Int): NativeLong

    interface EnvCb : Callback { fun invoke(cmd: Int, data: Pointer?): Byte }
    interface VideoCb : Callback { fun invoke(data: Pointer?, width: Int, height: Int, pitch: NativeLong) }
    interface SampleCb : Callback { fun invoke(left: Short, right: Short) }
    interface BatchCb : Callback { fun invoke(data: Pointer, frames: NativeLong): NativeLong }
    interface PollCb : Callback { fun invoke() }
    interface StateCb : Callback { fun invoke(port: Int, device: Int, index: Int, id: Int): Short }

    @Structure.FieldOrder("path", "data", "size", "meta")
    class GameInfo : Structure() {
        @JvmField var path: String? = null
        @JvmField var data: Pointer? = null
        @JvmField var size = NativeLong(0)
        @JvmField var meta: String? = null
    }

    @Structure.FieldOrder("baseWidth", "baseHeight", "maxWidth", "maxHeight", "aspect", "fps", "sampleRate")
    class AvInfo : Structure() {
        @JvmField var baseWidth = 0
        @JvmField var baseHeight = 0
        @JvmField var maxWidth = 0
        @JvmField var maxHeight = 0
        @JvmField var aspect = 0f
        @JvmField var fps = 0.0
        @JvmField var sampleRate = 0.0
    }
}

object Gba {
    // joypad ids (libretro)
    const val B = 0; const val Y = 1; const val SELECT = 2; const val START = 3; const val UP = 4; const val DOWN = 5
    const val LEFT = 6; const val RIGHT = 7; const val A = 8; const val X = 9; const val L = 10; const val R = 11
    val EXTS = listOf(".gba", ".gb", ".gbc", ".sgb")

    private var lib: LibRetro? = null

    /** The core, loaded once per process (libretro cores are one per process). */
    fun core(): LibRetro = lib ?: Native.load("mgba_libretro", LibRetro::class.java).also { lib = it }

    /** A game's bytes, from a .gba / .gb / .gbc or the first one inside a .zip. */
    fun readRom(f: File): Pair<ByteArray, String> {
        if (f.name.lowercase().endsWith(".zip")) {
            ZipInputStream(f.inputStream().buffered()).use { z ->
                while (true) {
                    val e = z.nextEntry ?: break
                    if (EXTS.any { e.name.lowercase().endsWith(it) }) return z.readBytes() to e.name.substringAfterLast('/')
                }
            }
            throw IllegalArgumentException("That zip has no Game Boy game in it.")
        }
        return f.readBytes() to f.name
    }

    /** The title in the cartridge header ("POKEMON EMER"), or "". */
    fun headerTitle(data: ByteArray, name: String): String = try {
        val (a, b) = if (name.lowercase().endsWith(".gba")) 0xA0 to 0xAC else 0x134 to 0x143
        if (data.size > b) String(data, a, b - a, Charsets.US_ASCII).substringBefore('\u0000').trim() else ""
    } catch (_: Exception) { "" }
}

/**
 * A running game on its own thread at the console's speed. The view reads [frame]; touch and pads set [keys].
 * [onFrame] runs on the emulator thread every frame (Bolt watches through it).
 */
class GbaEmu(romFile: File, private val saveDir: File, volume: Float = 0.8f) {
    val title: String
    val stem = romFile.nameWithoutExtension
    val sav = File(saveDir, "$stem.sav")
    val stateFile = File(saveDir, "$stem.state")

    @Volatile var keys = 0                   // bit per joypad id, from the screen and pads
    @Volatile var fast = false
    @Volatile var paused = false
    @Volatile var running = true
    @Volatile var lastInput = System.currentTimeMillis()
    @Volatile var frameNo = 0L
    val presses = ArrayList<Long>()          // when A / B went down (button mashing), emulator thread only
    var onFrame: ((GbaEmu) -> Unit)? = null
    var onError: ((String) -> Unit)? = null
    var onNewFrame: (() -> Unit)? = null     // a new picture is ready (any thread)

    // the picture: two bitmaps, the core writes one while the screen shows the other
    @Volatile var frame: Bitmap? = null
    @Volatile var frameW = 240
    @Volatile var frameH = 160
    private var spare: Bitmap? = null
    private var buf: ByteBuffer? = null
    @Volatile var lastPixels: ByteArray? = null     // RGB565, frameW x frameH, every 15th frame (for Bolt's eyes)
    private var fmt = 0                     // 0 = 0RGB1555, 1 = XRGB8888, 2 = RGB565

    private val core = Gba.core()
    private val romMem: Memory
    private val sysDir = Memory(1024)
    private val jobs = ArrayList<() -> Unit>()
    private var track: AudioTrack? = null
    private val fps: Double
    private var lastSram = ByteArray(0)
    private val thread: Thread

    // keep the callbacks alive as long as the core (JNA only holds weak references)
    private val env = object : LibRetro.EnvCb {
        override fun invoke(cmd: Int, data: Pointer?): Byte {
            if (data == null) return 0
            return when (cmd and 0xFFFF) {
                3 -> { data.setByte(0, 1); 1 }                                    // GET_CAN_DUPE
                10 -> {                                                            // SET_PIXEL_FORMAT
                    val f = data.getInt(0)
                    if (f == 1 || f == 2) { fmt = f; 1 } else 0
                }
                9, 31 -> { data.setPointer(0, sysDir); 1 }                         // system / save directory
                17 -> { data.setByte(0, 0); 1 }                                    // GET_VARIABLE_UPDATE
                37 -> 1                                                            // SET_GEOMETRY
                else -> 0
            }
        }
    }
    private val video = object : LibRetro.VideoCb {
        override fun invoke(data: Pointer?, width: Int, height: Int, pitch: NativeLong) {
            frameNo++
            if (data == null) return
            val p = pitch.toInt()
            if (fmt == 1) draw8888(data, width, height, p) else draw565(data, width, height, p)
            onNewFrame?.invoke()
        }
    }
    private val sample = object : LibRetro.SampleCb {
        override fun invoke(left: Short, right: Short) { if (!fast) track?.write(shortArrayOf(left, right), 0, 2, AudioTrack.WRITE_NON_BLOCKING) }
    }
    private val batch = object : LibRetro.BatchCb {
        override fun invoke(data: Pointer, frames: NativeLong): NativeLong {
            val n = frames.toInt()
            if (!fast && n > 0) track?.let { t ->
                val pcm = data.getShortArray(0, n * 2)
                t.write(pcm, 0, pcm.size, AudioTrack.WRITE_NON_BLOCKING)        // full: skip rather than fall behind
            }
            return frames
        }
    }
    private val poll = object : LibRetro.PollCb { override fun invoke() {} }
    private val input = object : LibRetro.StateCb {
        override fun invoke(port: Int, device: Int, index: Int, id: Int): Short =
            if (port == 0 && device == 1 && id in 0..15 && (keys shr id) and 1 == 1) 1 else 0
    }

    init {
        saveDir.mkdirs()
        val (data, inner) = Gba.readRom(romFile)
        title = Gba.headerTitle(data, inner).ifBlank { stem }
        sysDir.setString(0, saveDir.absolutePath)
        core.retro_set_environment(env)
        core.retro_init()
        core.retro_set_video_refresh(video)
        core.retro_set_audio_sample(sample)
        core.retro_set_audio_sample_batch(batch)
        core.retro_set_input_poll(poll)
        core.retro_set_input_state(input)
        romMem = Memory(data.size.toLong()).apply { write(0, data, 0, data.size) }
        val info = LibRetro.GameInfo().apply { path = romFile.absolutePath; this.data = romMem; size = NativeLong(data.size.toLong()) }
        if (core.retro_load_game(info).toInt() == 0) {
            core.retro_deinit()
            throw IllegalStateException("The emulator couldn't start that game.")
        }
        val av = LibRetro.AvInfo()
        core.retro_get_system_av_info(av)
        fps = if (av.fps > 1) av.fps else 59.7275
        if (sav.exists()) setSram(sav.readBytes())
        lastSram = sram()
        track = openAudio(if (av.sampleRate > 1000) av.sampleRate.toInt() else 32768, volume)
        thread = Thread({ loop() }, "gba").apply { priority = Thread.MAX_PRIORITY; start() }
    }

    private fun openAudio(rate: Int, volume: Float): AudioTrack? = try {
        val min = AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_STEREO, AudioFormat.ENCODING_PCM_16BIT)
        AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_GAME).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_STEREO).build())
            .setBufferSizeInBytes(maxOf(min * 2, rate / 10 * 4))
            .setTransferMode(AudioTrack.MODE_STREAM)
            .build().apply { setVolume(volume); play() }
    } catch (e: Exception) { null }

    fun setVolume(v: Float) { track?.setVolume(v) }

    // ---- the picture
    private fun draw565(data: Pointer, w: Int, h: Int, pitch: Int) {
        val bw = pitch / 2                                       // the bitmap is pitch wide; the view shows w of it
        var bmp = spare
        if (bmp == null || bmp.width != bw || bmp.height != h) bmp = Bitmap.createBitmap(bw, h, Bitmap.Config.RGB_565)
        var b = buf
        if (b == null || b.capacity() != pitch * h) b = ByteBuffer.allocateDirect(pitch * h).order(ByteOrder.nativeOrder()).also { buf = it }
        b.rewind()
        b.put(data.getByteBuffer(0, (pitch * h).toLong()))
        b.rewind()
        bmp.copyPixelsFromBuffer(b)
        if (frameNo % 15 == 0L) {
            val px = ByteArray(pitch * h); b.rewind(); b.get(px); lastPixels = px
        }
        frameW = w; frameH = h
        spare = frame
        frame = bmp
    }

    private var ints: IntArray? = null
    private fun draw8888(data: Pointer, w: Int, h: Int, pitch: Int) {
        val n = w * h
        var px = ints
        if (px == null || px.size != n) px = IntArray(n).also { ints = it }
        for (y in 0 until h) {
            data.read((y * pitch).toLong(), px, y * w, w)
            for (x in y * w until y * w + w) px[x] = px[x] or (0xFF shl 24)
        }
        var bmp = spare
        if (bmp == null || bmp.width != w || bmp.height != h || bmp.config != Bitmap.Config.ARGB_8888) bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        bmp.setPixels(px, 0, w, 0, 0, w, h)
        if (frameNo % 15 == 0L) lastPixels = to565(px, w, h)
        frameW = w; frameH = h
        spare = frame
        frame = bmp
    }

    private fun to565(px: IntArray, w: Int, h: Int): ByteArray {
        val out = ByteArray(w * h * 2)
        for (i in 0 until w * h) {
            val c = px[i]
            val v = ((c shr 19 and 31) shl 11) or ((c shr 10 and 63) shl 5) or (c shr 3 and 31)
            out[i * 2] = v.toByte(); out[i * 2 + 1] = (v shr 8).toByte()
        }
        return out
    }

    /** The bytes per row of [lastPixels] (the core's pitch, or width x 2 after a conversion). */
    val pixelPitch get() = (frame?.width ?: 240) * 2

    // ---- running
    fun post(fn: () -> Unit) = synchronized(jobs) { jobs.add(fn) }

    private fun loop() {
        val step = (1_000_000_000.0 / fps).toLong()
        var next = System.nanoTime()
        var sramAt = System.currentTimeMillis()
        var prev = 0
        try {
            while (running) {
                val todo = synchronized(jobs) { ArrayList(jobs).also { jobs.clear() } }
                todo.forEach { try { it() } catch (e: Exception) { onError?.invoke(e.message ?: "That didn't work.") } }
                if (!running) break
                if (paused) { Thread.sleep(30); next = System.nanoTime(); continue }
                val k = keys
                if (k != 0) lastInput = System.currentTimeMillis()
                val down = k and prev.inv()
                if (down and ((1 shl Gba.A) or (1 shl Gba.B)) != 0) presses.add(System.currentTimeMillis())
                prev = k
                core.retro_run()
                try { onFrame?.invoke(this) } catch (_: Exception) {}
                if (System.currentTimeMillis() - sramAt > 20_000) { sramAt = System.currentTimeMillis(); writeSram() }
                if (fast) {
                    repeat(3) { if (running) core.retro_run() }        // 4x
                    next = System.nanoTime()
                    continue
                }
                next += step
                val wait = next - System.nanoTime()
                if (wait > 0) Thread.sleep(wait / 1_000_000, (wait % 1_000_000).toInt())
                else if (wait < -250_000_000) next = System.nanoTime()      // a hiccup: don't race to catch up
            }
        } catch (e: Throwable) {
            onError?.invoke("The game stopped: ${e.message}")
        } finally {
            shutdown()
        }
    }

    // ---- saves
    private fun sram(): ByteArray {
        val n = core.retro_get_memory_size(0).toInt()
        val p = core.retro_get_memory_data(0)
        return if (n > 0 && p != null) p.getByteArray(0, n) else ByteArray(0)
    }

    private fun setSram(data: ByteArray) {
        val n = core.retro_get_memory_size(0).toInt()
        val p = core.retro_get_memory_data(0)
        if (n > 0 && p != null && data.isNotEmpty()) p.write(0, data, 0, minOf(n, data.size))
    }

    private fun writeSram() {
        try {
            val d = sram()
            if (d.isNotEmpty() && !d.contentEquals(lastSram)) {
                val tmp = File(saveDir, "$stem.sav.tmp")
                tmp.writeBytes(d)
                if (!tmp.renameTo(sav)) { sav.delete(); tmp.renameTo(sav) }
                lastSram = d
            }
        } catch (_: Exception) {}
    }

    fun saveState(done: (Boolean) -> Unit) = post {
        val n = core.retro_serialize_size().toLong()
        val m = Memory(maxOf(n, 1))
        val ok = n > 0 && core.retro_serialize(m, NativeLong(n)).toInt() != 0
        if (ok) stateFile.writeBytes(m.getByteArray(0, n.toInt()))
        done(ok)
    }

    fun loadState(done: (Boolean) -> Unit) = post {
        if (!stateFile.exists()) { done(false); return@post }
        val d = stateFile.readBytes()
        val m = Memory(d.size.toLong()).apply { write(0, d, 0, d.size) }
        done(core.retro_unserialize(m, NativeLong(d.size.toLong())).toInt() != 0)
    }

    fun reset() = post { core.retro_reset() }

    /** Stop and wait for it (the save is written on the way out). */
    fun stop() {
        running = false
        if (Thread.currentThread() !== thread) try { thread.join(3000) } catch (_: InterruptedException) {}
    }

    private fun shutdown() {
        writeSram()
        try { track?.stop(); track?.release() } catch (_: Exception) {}
        track = null
        try { core.retro_unload_game(); core.retro_deinit() } catch (_: Throwable) {}
    }
}
