package com.boltbuddy.bolt.watch

import android.app.Activity
import android.content.Intent
import android.content.res.ColorStateList
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.os.Bundle
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Bolt on your wrist: his picture and how he's doing, Talk, quick buttons (feed, nap, a trick) and your next reminders.
 * Everything goes through the Bolt app on the phone. Same colours as the phone's forest look. */
class WatchActivity : Activity() {
    private val green = Color.parseColor("#2f5a35")
    private val leaf = Color.parseColor("#7cc96a")
    private val violet = Color.parseColor("#6b45c9")
    private val lilac = Color.parseColor("#b9a2ff")
    private val ink = Color.parseColor("#e8f2dc")
    private val muted = Color.parseColor("#9db59a")

    private lateinit var pic: ImageView
    private lateinit var title: TextView
    private lateinit var mood: TextView
    private lateinit var said: TextView
    private lateinit var next: TextView
    private lateinit var typed: EditText
    private lateinit var voiceBtn: TextView
    /** He reads his answers out loud (the watch's own voice), after you ask him something. */
    private var tts: TextToSpeech? = null
    private var ttsReady = false
    private var speaking = true
    private var askedAt = 0L
    private val bars = HashMap<String, ProgressBar>()

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun shape(fill: Int, line: Int, radius: Int, oval: Boolean = false) = GradientDrawable().apply {
        if (oval) shape = GradientDrawable.OVAL else cornerRadius = dp(radius).toFloat()
        setColor(fill); if (line != 0) setStroke(dp(1).coerceAtLeast(1), line)
    }

    private fun round(icon: String, what: String, size: Int, fill: Int, line: Int, on: () -> Unit) = TextView(this).apply {
        text = icon; textSize = if (size > 50) 22f else 17f; gravity = Gravity.CENTER; contentDescription = what; setTextColor(Color.WHITE)
        background = RippleDrawable(ColorStateList.valueOf(Color.argb(80, 255, 255, 255)), shape(fill, line, 0, oval = true), null)
        isClickable = true; setOnClickListener { on() }
        layoutParams = LinearLayout.LayoutParams(dp(size), dp(size)).apply { setMargins(dp(3), dp(3), dp(3), dp(3)) }
    }

    private fun bar(color: String) = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
        max = 100
        progressDrawable = android.graphics.drawable.LayerDrawable(arrayOf(
            shape(Color.parseColor("#33402f"), 0, 4),
            android.graphics.drawable.ClipDrawable(shape(Color.parseColor(color), 0, 4), Gravity.START, android.graphics.drawable.ClipDrawable.HORIZONTAL),
        )).apply { setId(0, android.R.id.background); setId(1, android.R.id.progress) }
    }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val wrap = ViewGroup.LayoutParams.WRAP_CONTENT
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL
            setPadding(dp(18), dp(22), dp(18), dp(40))
        }
        pic = ImageView(this).apply { scaleType = ImageView.ScaleType.FIT_CENTER; setImageResource(R.mipmap.ic_launcher); contentDescription = "Bolt" }
        col.addView(pic, LinearLayout.LayoutParams(dp(78), dp(78)))
        title = TextView(this).apply { textSize = 15f; setTextColor(ink); paint.isFakeBoldText = true; gravity = Gravity.CENTER }
        mood = TextView(this).apply { textSize = 12f; setTextColor(muted); gravity = Gravity.CENTER }
        col.addView(title); col.addView(mood)

        val needs = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(dp(6), dp(6), dp(6), dp(4)) }
        for ((key, e, c) in listOf(Triple("full", "🍎", "#ff7a6b"), Triple("energy", "⚡", "#ffd84a"), Triple("happy", "💛", "#7dffb0"))) {
            needs.addView(TextView(this).apply { text = e; textSize = 10f })
            bars[key] = bar(c).also { needs.addView(it, LinearLayout.LayoutParams(0, dp(5), 1f).apply { setMargins(dp(3), 0, dp(6), 0) }) }
        }
        col.addView(needs, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, wrap))

        col.addView(round("🎙", "Talk to Bolt", 58, violet, lilac) { talk() })
        val row = LinearLayout(this).apply { gravity = Gravity.CENTER }
        row.addView(round("🍎", "Feed", 42, green, leaf) { tap("feed") })
        row.addView(round("😴", "Nap", 42, green, leaf) { tap("nap") })
        row.addView(round("🤸", "A trick", 42, green, leaf) { tap("trick") })
        col.addView(row)
        // three round buttons is all a round screen fits across: Type, and his voice on or off, go under them
        fun pill(label: String, what: String, on: () -> Unit) = TextView(this).apply {
            text = label; textSize = 12f; setTextColor(ink); gravity = Gravity.CENTER; contentDescription = what
            setPadding(dp(12), dp(6), dp(12), dp(6))
            background = RippleDrawable(ColorStateList.valueOf(Color.argb(80, 255, 255, 255)), shape(green, leaf, 16), null)
            isClickable = true; setOnClickListener { on() }
        }
        val pills = LinearLayout(this).apply { gravity = Gravity.CENTER; setPadding(0, dp(4), 0, 0) }
        pills.addView(pill("⌨  Type", "Type to Bolt") { typing() })
        voiceBtn = pill("", "His voice") {
            speaking = !speaking
            getSharedPreferences("bolt", 0).edit().putBoolean("speak", speaking).apply()
            if (!speaking) tts?.stop()
            voiceLabel()
        }
        pills.addView(voiceBtn, LinearLayout.LayoutParams(wrap, wrap).apply { marginStart = dp(6) })
        col.addView(pills)
        speaking = getSharedPreferences("bolt", 0).getBoolean("speak", true)
        voiceLabel()
        tts = TextToSpeech(this) { ok -> ttsReady = ok == TextToSpeech.SUCCESS }

        typed = EditText(this).apply {
            hint = "Say something…"; setSingleLine(); textSize = 13f; setTextColor(ink); setHintTextColor(muted); visibility = View.GONE
            imeOptions = EditorInfo.IME_ACTION_SEND
            background = shape(Color.parseColor("#14201a"), green, 16); setPadding(dp(10), dp(6), dp(10), dp(6))
            setOnEditorActionListener { v, _, _ -> val t = v.text.toString().trim(); if (t.isNotEmpty()) ask(t); v.text = ""; visibility = View.GONE; true }
        }
        col.addView(typed, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, wrap).apply { topMargin = dp(4) })

        said = TextView(this).apply {
            textSize = 13f; setTextColor(ink); gravity = Gravity.CENTER; visibility = View.GONE
            background = shape(Color.parseColor("#1c2f20"), leaf, 14); setPadding(dp(10), dp(8), dp(10), dp(8))
        }
        col.addView(said, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, wrap).apply { topMargin = dp(6) })
        next = TextView(this).apply { textSize = 11f; setTextColor(muted); gravity = Gravity.CENTER; setPadding(0, dp(8), 0, 0) }
        col.addView(next)

        val sc = ScrollView(this).apply { addView(col); isVerticalScrollBarEnabled = false; setBackgroundColor(Color.BLACK) }
        setContentView(sc)
        show()
        if (intent.getBooleanExtra("talk", false) && b == null) talk()
    }

    override fun onNewIntent(i: Intent) {
        super.onNewIntent(i)
        if (i.getBooleanExtra("talk", false)) talk()
    }

    override fun onResume() {
        super.onResume()
        Phone.onSay = { t -> answer(t, fromBolt = true) }
        Phone.onStatus = { show() }
        Phone.refresh(this)
    }

    override fun onDestroy() {
        tts?.shutdown(); tts = null
        super.onDestroy()
    }

    private fun voiceLabel() {
        voiceBtn.text = if (speaking) "🔊" else "🔇"
        voiceBtn.contentDescription = if (speaking) "His voice is on" else "His voice is off"
    }

    /** Out loud: the first couple of sentences, without the emoji (it would read their names). */
    private fun speak(t: String) {
        if (!speaking || !ttsReady || t == "…") return
        var words = t.replace(Regex("[\\p{So}\\p{Sk}\\p{Cs}\\uFE0F\\u200D]"), "").replace(Regex("\\s+"), " ").trim()
        val ends = Regex("(?<=[.!?])\\s").findAll(words).map { it.range.first }.toList()
        if (ends.size >= 2) words = words.substring(0, ends[1])
        if (words.length > 220) words = words.take(220).substringBeforeLast(' ') + "…"
        if (words.isNotEmpty()) tts?.speak(words, TextToSpeech.QUEUE_ADD, null, "bolt${System.nanoTime()}")
    }

    override fun onPause() {
        Phone.onSay = null; Phone.onStatus = null
        super.onPause()
    }

    private fun show() {
        val s = Phone.status(this)
        Phone.buddy(this)?.let { pic.setImageDrawable(android.graphics.drawable.BitmapDrawable(resources, it).apply { paint.isFilterBitmap = false }) }
        if (s == null) {
            title.text = "Bolt"
            mood.text = "Open Bolt on your phone"
            return
        }
        title.text = "${s.optString("name", "Bolt")} · Lv ${s.optInt("level", 1)}"
        mood.text = "${s.optString("mood")}  ·  🪙 ${s.optInt("coins")}"
        for ((k, bar) in bars) bar.progress = s.optInt(k)
        val rem = s.optJSONArray("reminders")
        next.text = if (rem == null || rem.length() == 0) "No reminders" else (0 until rem.length()).joinToString("\n") { i ->
            val r = rem.getJSONObject(i)
            val due = r.optLong("due")
            val fmt = if (due - System.currentTimeMillis() < 20 * 3_600_000L) "h:mm a" else "EEE h:mm a"
            "⏰ " + SimpleDateFormat(fmt, Locale.getDefault()).format(Date(due)) + "  " + r.optString("text")
        }
    }

    private fun answer(t: String, fromBolt: Boolean = false) {
        said.visibility = View.VISIBLE
        said.text = t
        if (fromBolt && System.currentTimeMillis() - askedAt < 90_000) speak(t)      // an answer to something you asked
    }

    private fun tap(what: String) {
        askedAt = 0L                                     // Feed, Nap, Trick: he just shows it
        answer("…")
        Phone.send(this, "/bolt/do", what) { ok -> if (!ok) answer("I can't reach your phone. Is Bluetooth on?") }
    }

    private fun ask(t: String) {
        askedAt = System.currentTimeMillis()
        tts?.stop()
        answer("🎙 \"$t\"\n…")
        Phone.send(this, "/bolt/ask", t) { ok -> if (!ok) answer("I can't reach your phone. Is Bluetooth on?") }
    }

    private fun talk() {
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_PROMPT, "Talk to Bolt")
        try { startActivityForResult(i, 1) } catch (_: Exception) { typing() }
    }

    private fun typing() {
        typed.visibility = View.VISIBLE
        typed.requestFocus()
        (getSystemService(INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager).showSoftInput(typed, 0)
    }

    @Deprecated("old API, fine for this")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        if (req == 1 && res == RESULT_OK) data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.let { ask(it) }
    }
}
