package com.boltbuddy.bolt

import android.Manifest
import android.app.Activity
import android.app.role.RoleManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.drawable.GradientDrawable
import android.media.AudioManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import kotlin.math.abs
import kotlin.math.sin

/**
 * The voice chat that opens when Bolt is the phone's digital assistant (hold the side button).
 * He listens, answers out loud, then listens again until you go quiet, say goodbye or close it.
 * Any app can open it, so it takes nothing from the intent. It isn't shown over a locked screen.
 */
class AssistActivity : Activity() {
    private enum class St { OFF, LISTENING, WORKING }

    private lateinit var chat: ChatPanel
    private lateinit var status: TextView
    private lateinit var mic: Button
    private lateinit var buddy: Buddy
    private val main = Handler(Looper.getMainLooper())
    private var st = St.OFF
    private var rec: SpeechRecognizer? = null
    private var turn = 0                         // callbacks from an older recogniser are ignored
    private var retries = 0
    private var hot = false                      // the recogniser is running
    private var answeredAt = 0L
    private var replyBy = 0L                     // he's answered: keep the microphone open for a reply until then
    private var saidBefore = 0
    private var front = false
    private var wanted = true                    // start listening as soon as he's on screen
    private var asking = false                   // Android's microphone question is up
    private var denied = false
    private var leaving = false

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private val audio get() = getSystemService(Context.AUDIO_SERVICE) as AudioManager

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        Voice.init(this)
        window.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        window.setGravity(Gravity.BOTTOM)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        @Suppress("DEPRECATION")
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE or WindowManager.LayoutParams.SOFT_INPUT_STATE_HIDDEN)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(10), dp(12), dp(10))
            isFocusableInTouchMode = true        // so the keyboard doesn't come up by itself
            background = GradientDrawable().apply { setColor(Theme.bg); cornerRadius = dp(12).toFloat(); setStroke(dp(2), Theme.border) }
        }
        val top = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
        buddy = Buddy(this)
        top.addView(buddy, LinearLayout.LayoutParams(dp(88), dp(88)))
        status = TextView(this).apply { setTextColor(Theme.text); textSize = 16f; maxLines = 4; setPadding(dp(8), 0, dp(8), 0) }
        top.addView(status, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        top.addView(Button(this).apply { text = "✕"; contentDescription = "Close"; setOnClickListener { finish() } }, LinearLayout.LayoutParams(dp(52), dp(48)))
        root.addView(top)
        chat = ChatPanel(this, home = false, voice = true)
        chat.onMic = { tapped() }
        chat.onTyping = { if (st == St.LISTENING) quiet("Type to ${Prefs.name}, or tap the mic.") }
        root.addView(chat.view)
        mic = Button(this).apply { tag = "go"; setOnClickListener { tapped() } }
        root.addView(mic, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        setContentView(root)
        Theme.dress(root)
        root.requestFocus()
        quiet("Hi! I'm ${Prefs.name}.")
    }

    override fun onResume() {
        super.onResume()
        front = true
        BoltService.instance?.setChatOpen(true)
        Voice.chatting = true
        main.removeCallbacks(tick); main.post(tick)
    }

    /** The microphone is never on unless he's in front of you. */
    override fun onPause() {
        front = false
        main.removeCallbacks(tick)
        if (st == St.LISTENING) quiet("Tap the mic to talk.")
        else if (st == St.WORKING && !chat.busy) quiet("Tap the mic to talk.")
        Voice.chatting = false
        BoltService.instance?.setChatOpen(false)
        if (isFinishing) Voice.stop()
        super.onPause()
    }

    override fun onDestroy() {
        main.removeCallbacksAndMessages(null)
        drop()
        try { rec?.destroy() } catch (_: Exception) {}
        rec = null
        super.onDestroy()
    }

    /** The button was held again while this is open. */
    override fun onNewIntent(i: Intent) {
        super.onNewIntent(i)
        if (leaving || chat.busy) return
        Voice.stop()
        quiet("")
        wanted = true
    }

    private val tick = object : Runnable {
        override fun run() {
            buddy.talking = Voice.speaking
            buddy.listening = st == St.LISTENING
            buddy.invalidate()
            if (hasWindowFocus()) {
                if (wanted) { wanted = false; listen() }
                else if (st == St.WORKING && !chat.busy && !Voice.busy) {        // he's answered
                    if (leaving) return finish()
                    val p = silent()
                    if (p != null) quiet(p)                                  // you need time to read it
                    else if (answeredAt == 0L) answeredAt = System.currentTimeMillis()
                    else if (System.currentTimeMillis() - answeredAt > 400) { replyBy = System.currentTimeMillis() + REPLY_MS; listen() }
                } else if (st == St.WORKING) { answeredAt = 0L; status.text = if (chat.busy) "Thinking…" else "Talking… tap the mic to cut in." }
            }
            main.postDelayed(this, 80)
        }
    }

    /** Why you couldn't hear him, if you couldn't. */
    private fun silent(): String? = when {
        !Prefs.voiceOn -> "\"Talk out loud\" is off in ${Prefs.name}'s settings. Tap the mic to talk."
        Voice.said == saidBefore -> "I had nothing to say out loud for that one. Tap the mic to talk."
        Voice.problem != null -> "I couldn't say that out loud: ${Voice.problem}. Tap the mic to talk."
        audio.isStreamMute(AudioManager.STREAM_MUSIC) || audio.getStreamVolume(AudioManager.STREAM_MUSIC) == 0 ->
            "Your media volume is off, so you can't hear me. Turn it up, then tap the mic."
        else -> null
    }

    private fun tapped() {
        if (leaving || asking) return
        when {
            st == St.LISTENING -> quiet("Tap the mic to talk.")
            chat.busy -> {}
            else -> { replyBy = 0L; Voice.stop(); listen() }        // also cuts him off while he's talking
        }
    }

    private fun granted() = checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    private fun listen() {
        if (!front || asking) return
        if (!granted()) {
            if (denied) return popup()
            asking = true
            quiet("I need the microphone to hear you.")
            return requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), REQ_MIC)
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) return popup()
        drop()
        val me = turn
        val r = rec ?: try { SpeechRecognizer.createSpeechRecognizer(this) } catch (_: Exception) { return popup() }
        rec = r
        r.setRecognitionListener(object : RecognitionListener {
            private fun old() = me != turn
            override fun onReadyForSpeech(p: Bundle?) { if (!old()) status.text = "Listening…" }
            override fun onBeginningOfSpeech() { if (!old()) retries = 0 }        // (a noise counts too, so replyBy stays)
            override fun onRmsChanged(v: Float) { if (!old()) buddy.level = (v / 10f).coerceIn(0f, 1f) }
            override fun onBufferReceived(x: ByteArray?) {}
            override fun onEndOfSpeech() {}
            override fun onEvent(t: Int, p: Bundle?) {}
            override fun onPartialResults(p: Bundle?) { if (!old()) best(p)?.let { status.text = it } }
            override fun onResults(p: Bundle?) {
                if (old()) return
                hot = false; drop()
                val t = best(p)
                if (t != null) heard(t) else if (!again()) quiet(NOTHING)
            }
            override fun onError(code: Int) { if (!old()) { hot = false; drop(); failed(code) } }
        })
        st = St.LISTENING
        status.text = "Listening…"
        mic.text = "⏹  Stop listening"
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            .putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, packageName)
        hot = true
        try { r.startListening(i) } catch (_: Exception) { popup() }
    }

    /** The phone's recogniser gives up after a few quiet seconds. Right after he's answered, listen on. */
    private fun again(): Boolean {
        if (System.currentTimeMillis() > replyBy - 1500 || !front || leaving) return false
        st = St.LISTENING
        val me = turn
        main.postDelayed({ if (me == turn && st == St.LISTENING && !leaving) listen() }, 150)
        return true
    }

    private fun best(p: Bundle?) = p?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()?.trim()?.ifEmpty { null }

    private fun failed(code: Int) {
        when (code) {
            SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> if (!again()) quiet(NOTHING)
            SpeechRecognizer.ERROR_RECOGNIZER_BUSY, SpeechRecognizer.ERROR_CLIENT ->
                if (retries++ < 2) {
                    try { rec?.destroy() } catch (_: Exception) {}
                    rec = null
                    quiet("Listening…")
                    val me = turn
                    main.postDelayed({ if (me == turn && !leaving) listen() }, 350)
                } else {
                    retries = 0
                    quiet("The phone's speech service is busy. Tap the mic to try again.")
                }
            SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT, SpeechRecognizer.ERROR_SERVER ->
                quiet("The phone's speech service needs the internet, and I couldn't reach it.")
            SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> quiet("The phone won't let its speech service use the microphone. You can type instead.")
            else -> quiet("Something went wrong with the microphone ($code). Tap the mic to try again.")
        }
    }

    /** No recogniser, or no microphone permission: use the phone's own "speak now" pop-up. */
    private fun popup() {
        quiet("Tap the mic to talk, or type.")
        chat.listen()
    }

    private fun heard(text: String) {
        st = St.WORKING
        answeredAt = 0L
        replyBy = 0L
        Voice.problem = null
        saidBefore = Voice.said
        mic.text = "🎙  Talk"
        if (Parse.goodbye(text, Prefs.name) && !chat.awaiting()) {
            leaving = true
            chat.bye(text)
        } else chat.hear(text)
    }

    private fun quiet(text: String) {
        drop()
        st = St.OFF
        status.text = text
        mic.text = "🎙  Talk"
    }

    private fun drop() {
        turn++
        buddy.level = 0f
        if (hot) try { rec?.cancel() } catch (_: Exception) {}        // one that has finished is left alone: it's still letting go of the sound
        hot = false
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, got: IntArray) {
        super.onRequestPermissionsResult(code, perms, got)
        chat.onPermission(code, got)
        if (code != REQ_MIC) return
        asking = false
        if (granted()) wanted = true
        else { denied = true; quiet("No microphone, so type to me. The mic button uses the phone's own pop-up.") }
    }

    @Deprecated("old API, fine for this")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        chat.onActivityResult(req, res, data)
    }

    /** Him, looking at you: talks when he speaks, with rings around him while he listens. */
    private class Buddy(ctx: Context) : View(ctx) {
        var talking = false
        var listening = false
        var level = 0f
        private var t = 0
        private val pose = Pose()
        private val look = Prefs.look
        private val ring = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }

        override fun onDraw(cv: Canvas) {
            t++
            val w = width.toFloat(); val h = height.toFloat(); val d = resources.displayMetrics.density
            if (listening) for (k in 0..1) {
                ring.color = Theme.accent; ring.alpha = 190 - k * 90; ring.strokeWidth = (2 + 3 * level) * d
                cv.drawCircle(w / 2, h / 2, minOf(w, h) / 2 - ring.strokeWidth - k * 5 * d - abs(sin(t * .12f)) * 2 * d, ring)
            }
            val s = minOf(w / (Robot.GRID_W + 8), h / (Robot.GRID_H + 12))
            pose.t = t
            pose.blink = t % 45 < 2
            pose.mouth = talking && (t / 2) % 2 == 0
            cv.save()
            cv.translate((w - Robot.GRID_W * s) / 2, (h - Robot.GRID_H * s) / 2 + 2 * s)
            Robot.draw(cv, s, pose, look)
            cv.restore()
        }
    }

    companion object {
        private const val REQ_MIC = 9
        private const val REPLY_MS = 15_000L
        private const val NOTHING = "I didn't hear anything. Tap the mic to try again."

        /** Is Bolt the phone's assistant right now? null = the phone can't say. */
        fun isDefault(ctx: Context): Boolean? = if (Build.VERSION.SDK_INT < 29) null else try {
            (ctx.getSystemService(Context.ROLE_SERVICE) as RoleManager).isRoleHeld(RoleManager.ROLE_ASSISTANT)
        } catch (_: Exception) { null }

        /** Open the phone's own "digital assistant" screen. Only the user can choose. */
        fun openChooser(act: Activity): Boolean {
            for (a in listOf(Settings.ACTION_VOICE_INPUT_SETTINGS, Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS))
                try { act.startActivity(Intent(a)); return true } catch (_: Exception) {}
            return false
        }
    }
}
