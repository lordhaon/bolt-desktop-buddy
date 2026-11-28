package com.boltbuddy.bolt

import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.speech.RecognizerIntent
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.view.Gravity
import android.view.KeyEvent
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Chat with Bolt: type or tap the mic. Replies appear here, in his bubble, and out loud. */
class ChatActivity : Activity() {
    companion object {
        val log = SpannableStringBuilder()
        private const val REQ_SPEECH = 7
        /** He just asked "when?": what the reminder is about, and when he asked. */
        private var pending: Pair<String, Long>? = null
    }

    private lateinit var logView: TextView
    private lateinit var scroll: ScrollView
    private lateinit var input: EditText
    private var streamStart = -1
    private var busy = false

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        Voice.init(this)
        window.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        // In-app Bolt lives at the top of the main screen, so keep the chat low enough to watch him.
        window.setGravity(if (BoltService.instance?.floating == true) Gravity.TOP else Gravity.BOTTOM)
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE or WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(10), dp(12), dp(10))
            background = GradientDrawable().apply { setColor(Theme.col("#1e222b")); cornerRadius = dp(12).toFloat(); setStroke(dp(2), Theme.border) }
        }
        val title = TextView(this).apply {
            text = "💬  Chat with ${Prefs.name}"; setTextColor(Color.WHITE); textSize = 17f; paint.isFakeBoldText = true
        }
        root.addView(title)
        logView = TextView(this).apply { setTextColor(Theme.col("#e6e6e6")); textSize = 15f; setTextIsSelectable(true) }
        scroll = ScrollView(this).apply { addView(logView) }
        root.addView(scroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(300)).apply { topMargin = dp(6) })
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        input = EditText(this).apply {
            hint = "Say something…"; setTextColor(Color.WHITE); setHintTextColor(Theme.col("#8f98a8"))
            imeOptions = EditorInfo.IME_ACTION_SEND; setSingleLine()
            setOnEditorActionListener { _, id, ev ->
                if (id == EditorInfo.IME_ACTION_SEND || (ev?.keyCode == KeyEvent.KEYCODE_ENTER && ev.action == KeyEvent.ACTION_DOWN)) { send(); true } else false
            }
        }
        row.addView(input, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        row.addView(Button(this).apply { text = "🎙"; setOnClickListener { listen() } })
        row.addView(Button(this).apply { text = "Send"; isAllCaps = false; tag = "go"; setOnClickListener { send() } })
        root.addView(row)
        setContentView(root)
        Theme.dress(root)
        FriendsActivity.ensureServiceAsync(this) {}      // warm up bot friends so "tell Sam …" knows who Sam is
        if (log.isEmpty()) note("Hi! Ask me anything, say \"remind me in 10 minutes to stretch\", or \"do a backflip\".")
        refresh()
        if (intent?.getBooleanExtra("listen", false) == true) listen()
    }

    override fun onResume() { super.onResume(); BoltService.instance?.setChatOpen(true) }
    override fun onPause() { super.onPause(); BoltService.instance?.setChatOpen(false) }

    override fun onNewIntent(i: Intent) {
        super.onNewIntent(i)
        if (i.getBooleanExtra("listen", false)) listen()
    }

    private fun add(who: String, text: String, color: String) {
        val start = log.length
        log.append(who).append(": ")
        log.setSpan(ForegroundColorSpan(Theme.col(color)), start, log.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        log.setSpan(StyleSpan(android.graphics.Typeface.BOLD), start, log.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        log.append(text).append("\n")
        refresh()
    }

    private fun note(text: String) {
        val start = log.length
        log.append(text).append("\n")
        log.setSpan(ForegroundColorSpan(Theme.col("#8f98a8")), start, log.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        refresh()
    }

    private fun refresh() {
        logView.text = log
        scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) }
    }

    private fun boltSays(text: String, speak: Boolean = true) {
        add(Prefs.name, text, "#7dffb0")
        val svc = BoltService.instance
        if (svc != null) svc.say(text, 6, speak) else if (speak) Voice.say(text)
    }

    private fun listen() {
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_PROMPT, "Talk to ${Prefs.name}")
        try { startActivityForResult(i, REQ_SPEECH) } catch (e: Exception) { note("Speech recognition isn't available on this phone.") }
    }

    @Deprecated("old API, fine for this")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        if (req == REQ_SPEECH && res == RESULT_OK) {
            val said = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull() ?: return
            handle(said, voice = true)
        }
    }

    private fun send() {
        val text = input.text.toString().trim()
        if (text.isEmpty()) return
        input.setText("")
        handle(text, voice = false)
    }

    private fun handle(text: String, voice: Boolean) {
        add("You", (if (voice) "🎙 " else "") + text, "#6ec6ff")
        val low = text.lowercase().trim()
        when {
            low == "/help" -> return note("Try: remind me in 20 minutes to check the oven · remind me every day at 9am to take my meds · " +
                "what are my reminders · do a backflip · show off · tell Sam I'm on my way · message mom: dinner? · " +
                "let Lotl know dinner's ready · ask Sam what's up · say hi to Sam · check for updates · /clear")
            low == "/clear" -> { Ai.history.clear(); log.clear(); return note("Memory wiped. Who are you again?") }
            Regex("\\b(?:what are|list|show)\\b.*\\breminders?\\b|^/reminders$").containsMatchIn(low) -> return listReminders()
            Regex("^/?(?:forget|delete|cancel)\\s+(?:reminder\\s+)?(\\d+)$").find(low) != null -> {
                val n = Regex("(\\d+)").find(low)!!.value.toInt()
                val list = Prefs.reminders().sortedBy { it.due }.toMutableList()
                if (n in 1..list.size) { val r = list.removeAt(n - 1); Prefs.saveReminders(list); return boltSays("Deleted: ${r.text}") }
                return boltSays("I don't have a reminder number $n.")
            }
        }
        val asked = pending
        pending = null
        if (asked != null && System.currentTimeMillis() - asked.second < 180_000) {
            if (Regex("(?:never ?mind|cancel|stop|nothing|forget it|no)\\W*").matches(low)) return boltSays("Okay, no reminder.")
            Parse.timeAnswer(text)?.let { return setReminder(Parse.Rem.Ok(it, asked.first, null)) }
        }
        if (Regex("^/update$|\\b(?:check|look) for (?:an? )?updates?\\b|^(?:update yourself|are you up to date)\\W*$").containsMatchIn(low))
            return startActivity(Intent(this, UpdateActivity::class.java))
        // DMs by asking: "tell Sam I'm on my way", "say hi to Lotl" (before reminders and the AI)
        when (val d = Parse.dm(text, BotLink.friends(), Prefs.name)) {
            is Parse.Dm.Ok -> return sendDm(d.fid, d.text)
            is Parse.Dm.Unknown -> {
                val names = BotLink.friends().map { it.display }
                return boltSays(if (names.isEmpty()) "I don't know a bot called ${d.who}. I don't have any bot friends yet: tap 👥 Friends to pair with one."
                    else "I don't know a bot called ${d.who}. My bot friends: ${names.joinToString(", ")}.")
            }
            null -> {}
        }
        when (val r = Parse.reminder(text)) {
            is Parse.Rem.Ok -> return setReminder(r)
            Parse.Rem.NoTime -> {
                pending = Parse.reminderSubject(text) to System.currentTimeMillis()
                return boltSays("Sure, when? You can just say a time, like \"3:30 pm\" or \"in 20 minutes\".")
            }
            null -> {}
        }
        Parse.trick(text)?.let { name ->
            val svc = BoltService.instance ?: return boltSays("Start me from the Bolt app first, then I'll show you!")
            add(Prefs.name, "🤸 ${Parse.TRICKS[name] ?: if (name == "showoff") "Show time!" else "A trick!"}", "#7dffb0")
            if (svc.needsStage()) startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
            finish()                                     // get out of the way so you can watch
            svc.doTrick(name)
            return
        }
        if (busy) return note("Hang on, I'm still thinking…")
        busy = true
        add(Prefs.name, "…", "#7dffb0")
        streamStart = log.length - 2
        Ai.chat(text, onToken = { sofar ->
            log.replace(streamStart, log.length, sofar + "\n")
            refresh()
            BoltService.instance?.sayStream(sofar)
        }, onDone = { full ->
            busy = false
            log.replace(streamStart, log.length, full + "\n"); refresh()
            BoltService.instance?.say(full, 8) ?: Voice.say(full)
        }, onError = { err ->
            busy = false
            log.replace(streamStart, log.length, "(no answer)\n"); note(err)
        })
    }

    private fun setReminder(r: Parse.Rem.Ok) {
        Prefs.addReminder(Reminder(r.due, r.what, r.repeat))
        val clock = SimpleDateFormat("h:mm a", Locale.getDefault()).format(Date(r.due))
        val day = dayWord(r.due)
        boltSays(if (r.repeat != null) "Got it! I'll remind you ${Prefs.describeRepeat(r.repeat)} at $clock: ${r.what}. First one is $day."
        else "Got it! I'll remind you ${if (day == "today") "" else "$day "}at $clock: ${r.what}")
    }

    private fun sendDm(fid: String, msg: String) {
        val who = BotLink.display(fid)
        add(Prefs.name, "💬 Sent to $who: $msg", "#7dffb0")
        FriendsActivity.ensureServiceAsync(this) {
            DMs.send(fid, msg) { ok, err ->
                runOnUiThread {
                    if (ok) BoltService.instance?.say("💬 Sent to $who!", 2, speak = false)
                    else note("Not delivered to $who: $err")
                }
            }
        }
    }

    private fun dayWord(due: Long): String {
        val f = SimpleDateFormat("yyyyMMdd", Locale.US)
        val d = f.format(Date(due)); val now = System.currentTimeMillis()
        return when (d) {
            f.format(Date(now)) -> "today"
            f.format(Date(now + 86_400_000)) -> "tomorrow"
            else -> SimpleDateFormat("EEE MMM d", Locale.getDefault()).format(Date(due))
        }
    }

    private fun listReminders() {
        val list = Prefs.reminders().sortedBy { it.due }
        if (list.isEmpty()) return boltSays("No reminders set.")
        val fmt = SimpleDateFormat("EEE h:mm a", Locale.getDefault())
        val lines = list.mapIndexed { i, r ->
            "${i + 1}. " + (if (r.repeat != null) "${Prefs.describeRepeat(r.repeat)} " else "") + fmt.format(Date(r.due)) + " – " + r.text
        }
        add(Prefs.name, "Reminders:\n" + lines.joinToString("\n") + "\n(say \"forget 2\" to delete one)", "#7dffb0")
        BoltService.instance?.say("You have ${list.size} reminder${if (list.size == 1) "" else "s"}.", 4)
    }
}
