package com.boltbuddy.bolt

import android.app.Activity
import android.app.AlertDialog
import android.app.KeyguardManager
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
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
import android.view.MotionEvent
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
import org.json.JSONObject
import java.util.Locale

/** The chat box: type or tap the mic. Used on the home screen and in the chat pop-up (from the notification or a roaming buddy).
 * With `out` it has no screen: what he says goes there instead (your watch asking, WatchLink). */
class ChatPanel(private val host: Context, private val home: Boolean, private val voice: Boolean = false,
                private val out: ((String) -> Unit)? = null) {
    private val act: Activity? = host as? Activity
    private val ui = Handler(Looper.getMainLooper())
    private val watch get() = out != null

    /** Open one of his screens; from the watch, just say so instead. */
    private fun open(i: Intent, watchSays: String? = null) {
        if (watch) { watchSays?.let { boltSays(it) }; return }
        act?.startActivity(i) ?: host.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    companion object {
        /** What's on screen: the messages of the tab `shown`, and its extra lines. */
        val log = SpannableStringBuilder()
        private var shown = ""
        /** Lines that aren't saved (notes, "Asking the PC…"), per tab: (when, line). */
        private val extra = HashMap<String, MutableList<Pair<Long, CharSequence>>>()
        /** A panel is filling in an answer, so the log mustn't be redrawn under it. */
        private var streaming = 0
        private const val REQ_SPEECH = 7
        private const val REQ_UNLOCK = 8
        const val REQ_PLACE = 10
        private var askedCity = 0L          // when he last asked which city
        /** Waiting for your fingerprint or PIN before this file is fetched: home, file, when. */
        private var locked: Triple<String, JSONObject, Long>? = null
        /** He just asked "when?": what the reminder is about, and when he asked. */
        private var pending: Pair<String, Long>? = null
    }

    /** This panel's chat tab: the watch's always, otherwise the open one (Chats.current). */
    private val tab get() = if (watch) "watch" else Chats.current
    private var tabRow: LinearLayout? = null
    private val redraw: () -> Unit = { if (streaming == 0) render() }
    private val logView: TextView
    private val scroll: ScrollView
    private val input: EditText
    val view: LinearLayout
    private var streamStart = -1
    /** What he said last ("save that as a note"). */
    private var lastSaid = ""
    /** Working on an answer. */
    var busy = false
        private set
    /** Voice chat: what his mic button does, and you started typing. */
    var onMic: (() -> Unit)? = null
    var onTyping: (() -> Unit)? = null
    /** A screen's own words to catch first (Bolt Assist's timers): true if it took care of them. */
    var intercept: ((String) -> Boolean)? = null

    private fun dp(v: Int) = (v * host.resources.displayMetrics.density).toInt()

    init {
        view = LinearLayout(host).apply { orientation = LinearLayout.VERTICAL }
        if (!watch && !voice) {                     // the tabs: Chat, Watch, your own (+), each its own conversation
            val strip = LinearLayout(host).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            tabRow = LinearLayout(host).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            strip.addView(android.widget.HorizontalScrollView(host).apply { isHorizontalScrollBarEnabled = false; addView(tabRow) },
                LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            strip.addView(Ui.round(host, "+", "New chat") {
                if (Chats.newTab() == null) note("That's ${SharedCore.MAX_TABS} tabs already. Close one first.")
            }, Ui.roundLp(host, 36))
            view.addView(strip)
        }
        view.addOnAttachStateChangeListener(object : android.view.View.OnAttachStateChangeListener {
            override fun onViewAttachedToWindow(v: android.view.View) { Chats.listen(redraw); render() }
            override fun onViewDetachedFromWindow(v: android.view.View) { Chats.unlisten(redraw) }
        })
        logView = TextView(host).apply { setTextColor(Theme.col("#e6e6e6")); textSize = 15f; setTextIsSelectable(true); setPadding(dp(4), dp(2), dp(4), dp(2)) }
        scroll = object : ScrollView(host) {
            // The log is selectable, so it can take focus when the input lets go; a plain ScrollView would then jump to the
            // top of it. Only our own scrolling (to the newest line) moves it.
            override fun computeScrollDeltaToGetChildRectOnScreen(rect: android.graphics.Rect?) = 0
        }.apply { addView(logView) }
        scroll.addOnLayoutChangeListener { v, _, top, _, bottom, _, oldTop, _, oldBottom ->   // resized (keyboard, layout): keep the newest line in view
            if (bottom - top != oldBottom - oldTop) v.post { v.scrollTo(0, (v as ScrollView).getChildAt(0)?.height ?: 0) }   // not fullScroll: that can take focus from the input
        }
        view.addView(scroll, if (home) LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f)
            else LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(if (voice) 200 else 300)).apply { topMargin = dp(6) })
        val row = LinearLayout(host).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        input = EditText(host).apply {
            hint = if (home) "Talk to ${Prefs.name}…" else "Say something…"
            setTextColor(Color.WHITE); setHintTextColor(Theme.col("#8f98a8"))
            imeOptions = EditorInfo.IME_ACTION_SEND; setSingleLine()
            setOnEditorActionListener { _, id, ev ->
                if (id == EditorInfo.IME_ACTION_SEND || (ev?.keyCode == KeyEvent.KEYCODE_ENTER && ev.action == KeyEvent.ACTION_DOWN)) { send(); true } else false
            }
        }
        row.addView(input, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        row.addView(Ui.round(host, "🎙", "Talk") { onMic?.invoke() ?: listen() }, Ui.roundLp(host, 46))
        row.addView(Ui.round(host, "➤", "Send", go = true) { send() }, Ui.roundLp(host, 46))
        row.setPadding(0, dp(6), 0, 0)
        @Suppress("ClickableViewAccessibility")
        input.setOnTouchListener { _, ev -> if (ev.action == MotionEvent.ACTION_DOWN) onTyping?.invoke(); false }
        view.addView(row)
        Plugins.init(host)
        FriendsActivity.ensureServiceAsync(host) {}       // warm up bot friends so "tell Sam …" knows who Sam is
        if (!watch) render()
        if (!watch && Chats.messages(tab).isEmpty() && extra[tab].isNullOrEmpty())
            note("Hi! Ask me anything, say \"remind me in 10 minutes to stretch\", or \"do a backflip\".")
        refresh()
    }

    private fun line(who: String, text: String, color: String): CharSequence {
        val b = SpannableStringBuilder(who).append(": ")
        b.setSpan(ForegroundColorSpan(Theme.col(color)), 0, b.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        b.setSpan(StyleSpan(android.graphics.Typeface.BOLD), 0, b.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        return b.append(text).append("\n")
    }

    /** A line from you or him: kept in this panel's tab (except his "…" while he thinks), and shown if that tab is. */
    private fun add(who: String, text: String, color: String) {
        when {
            who == "You" -> Chats.add(tab, "u", text)
            who == Prefs.name && text != "…" -> Chats.add(tab, "a", text)
        }
        if (tab == shown) { log.append(line(who, text, color)); refresh() }
    }

    private fun note(text: String) {
        out?.invoke(text)
        val l = SpannableStringBuilder(text).append("\n")
        l.setSpan(ForegroundColorSpan(Theme.col("#8f98a8")), 0, l.length, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
        extra.getOrPut(tab) { ArrayList() }.add(System.currentTimeMillis() to l)
        if (tab == shown) { log.append(l); refresh() }
    }

    /** Draw the open tab again: its saved messages and extra lines, in order, and the tab strip. */
    fun render() {
        if (watch) return
        val k = tab
        shown = k
        val lines = Chats.messages(k).map { m -> m.at to (if (m.r == "u") line("You", m.t, "#6ec6ff") else line(Prefs.name, m.t, "#7dffb0")) } +
            (extra[k] ?: emptyList())
        log.clear()
        lines.sortedBy { it.first }.forEach { log.append(it.second) }
        refresh()
        tabRow?.let { row ->
            row.removeAllViews()
            for ((id, name) in Chats.tabs()) row.addView(TextView(host).apply {
                text = name; textSize = 13f; maxLines = 1; tag = "noskin"
                setTextColor(if (id == k) Color.WHITE else Theme.muted)
                setPadding(dp(12), dp(6), dp(12), dp(6))
                background = Ui.ripple(host, if (id == k) Theme.go else Theme.btn, if (id == k) Theme.accent else Theme.line, 14)
                contentDescription = "$name chat" + if (id == k) ", open" else ""
                setOnClickListener { if (id != Chats.current && !busy) Chats.current = id }
                setOnLongClickListener { tabMenu(id, name); true }
            }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { marginEnd = dp(5) })
        }
    }

    private fun tabMenu(id: String, name: String) {
        val a = act ?: return
        val fixed = id in SharedCore.FIXED_TABS
        val items = listOf("Rename…", "Clear this chat") + if (fixed) emptyList() else listOf("Close tab")
        AlertDialog.Builder(a).setTitle(name).setItems(items.toTypedArray<CharSequence>()) { _, i ->
            when (i) {
                0 -> {
                    val box = EditText(a).apply { setText(name); setSingleLine(); setSelectAllOnFocus(true) }
                    AlertDialog.Builder(a).setTitle("Rename chat").setView(box)
                        .setPositiveButton("Save") { _, _ -> Chats.rename(id, box.text.toString()) }.setNegativeButton("Cancel", null).show()
                }
                1 -> { extra.remove(id); Chats.clear(id) }
                2 -> { extra.remove(id); Chats.close(id) }
            }
        }.show()
    }

    fun refresh() {
        logView.text = log
        scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) }
    }

    fun boltSays(text: String, speak: Boolean = true) {
        lastSaid = text
        add(Prefs.name, text, "#7dffb0")
        out?.let { return it(text) }
        val svc = BoltService.instance
        if (svc != null) svc.say(text, 6, speak) else if (speak) Voice.say(text)
    }

    fun listen() {
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_PROMPT, "Talk to ${Prefs.name}")
        try { act!!.startActivityForResult(i, REQ_SPEECH) } catch (e: Exception) { note("Speech recognition isn't available on this phone.") }
    }

    /** The activity passes its onActivityResult here. */
    fun onActivityResult(req: Int, res: Int, data: Intent?) {
        if (req == REQ_SPEECH && res == Activity.RESULT_OK) {
            val said = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull() ?: return
            handle(said, voice = true)
        }
        if (req == REQ_UNLOCK) {
            val (fid, f, at) = locked ?: return
            locked = null
            if (res == Activity.RESULT_OK && System.currentTimeMillis() - at < 300_000) fetch(fid, f) else note("Okay, I left it on the PC.")
        }
    }

    /** Ask him something, as if you'd typed it. */
    fun type(text: String) = handle(text, voice = false)

    /** Voice chat: something you said. */
    fun hear(text: String) = handle(text, voice = true)

    /** He asked you "when?" and is waiting for the time. */
    fun awaiting() = pending?.let { System.currentTimeMillis() - it.second < 180_000 } == true

    fun bye(text: String) {
        add("You", "🎙 $text", "#6ec6ff")
        boltSays("Bye for now!")
    }

    private fun send() {
        val text = input.text.toString().trim()
        if (text.isEmpty()) return
        input.setText("")
        handle(text, voice = false)
    }

    private fun handle(text: String, voice: Boolean) {
        add("You", (if (watch) "⌚ " else if (voice) "🎙 " else "") + text, "#6ec6ff")
        if (intercept?.invoke(text) == true) return
        val low = text.lowercase().trim()
        when {
            low == "/help" -> return note("Try: remind me in 20 minutes to check the oven · remind me every day at 9am to take my meds · " +
                "what are my reminders · do a backflip · show off · tell Sam I'm on my way · message mom: dinner? · " +
                "let Lotl know dinner's ready · ask Sam what's up · take a note: call the plumber · make notes on volcanoes · " +
                "make notes on what I copied · show my notes ·say hi to Sam · find the insurance PDF and send it to me · check for updates · /clear")
            low == "/clear" -> { extra.remove(tab); Chats.clear(tab); render(); return note("This chat starts over. (What I remember about you stays: Menu → Memories.)") }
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
            return open(Intent(host, UpdateActivity::class.java), "⬆ Open Bolt on your phone and I'll check for updates there.")
        if (Sync.on && Parse.fileAsk(text)) return askPc(text, true) { rest(text) }
        rest(text)
    }

    private fun rest(text: String) {
        Chats.command(text)?.let { return boltSays(it) }          // "remember that …", "forget …", "what do you remember"
        Todos.command(text)?.let { return boltSays(it) }          // "add a big to-do: …", "I did …", "what's on my to-do list"
        Routines.called(text, Routines.all(), Prefs.name)?.let { r ->
            boltSays("📋 Okay, ${r.name}.")
            return Routines.run(host, r, "")
        }
        Plugins.called(text, Plugins.all())?.let { p ->
            boltSays("${p.icon} Here's ${p.name}.")
            return open(Intent(host, PluginActivity::class.java).putExtra("key", p.key))
        }
        if (Parse.signals(text)) {
            boltSays("📡 Here's what's around.")
            return open(Intent(host, SignalsActivity::class.java))
        }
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
        Parse.note(text)?.let { return noteCmd(it) }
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
            if (!home && act != null) {                  // get out of the way so you can watch
                if (svc.needsStage()) act.startActivity(Intent(act, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
                act.finish()
            }
            out?.invoke("🤸 ${Parse.TRICKS[name] ?: if (name == "showoff") "Show time!" else "A trick!"}")
            svc.doTrick(name)
            return
        }
        if (busy) return note("Hang on, I'm still thinking…")
        if (Weather.asked(text)) return weather(text)
        if (System.currentTimeMillis() - askedCity < 120_000) Weather.followUp(text)?.let { return forecast(it, it, answering = true) }
        // one of the PC's skills, if it can be reached right now
        if (Sync.on && BotLink.isOnline(Prefs.shareHome)) askPc(text, false) { chat(text) } else chat(text)
    }

    /** Ask the bot on your PC. If it isn't something he does there, `otherwise`. */
    private fun askPc(text: String, file: Boolean, done: (() -> Unit)? = null, otherwise: () -> Unit) {
        if (busy) return note("Hang on, I'm still busy…")
        busy = true
        if (file) note("🔎 Asking the PC…")
        val home = Prefs.shareHome
        FriendsActivity.ensureServiceAsync(host) {
            Thread {
                val res = try { Result.success(BotLink.ask(home, text)) } catch (e: Exception) { Result.failure(e) }
                ui.post {
                    busy = false
                    val o = res.getOrNull()
                    if (o == null && file) boltSays(Sync.problem(res.exceptionOrNull()?.message ?: "").removeSuffix(" I'll keep trying."), speak = false)
                    else if (o == null || !o.optBoolean("handled")) otherwise()
                    else {
                        boltSays(o.optString("say"))
                        done?.invoke()
                        val a = o.optJSONArray("files")
                        if (a != null && a.length() > 0) pick(home, (0 until a.length()).map { a.getJSONObject(it) })
                    }
                }
            }.start()
        }
    }

    private fun pick(home: String, files: List<JSONObject>) {
        val a = act
        if (a == null || watch) return boltSays("I found ${files.size} on your PC: " + files.take(4).joinToString(", ") { it.optString("name") } +
            ". Open Bolt on your phone to get one.")
        if (a.isFinishing) return
        val day = SimpleDateFormat("MMM d, yyyy", Locale.getDefault())
        val rows = files.map { f ->
            (if (f.optBoolean("private")) "🔒 " else "") + f.optString("name") + "\n" + f.optString("folder") + "  ·  " +
                LinkUi.size(f.optLong("size")) + "  ·  " + day.format(Date(f.optLong("when") * 1000)) +
                if (f.optBoolean("too_big")) "  ·  too big to send" else ""
        }
        AlertDialog.Builder(a).setTitle("From your PC")
            .setItems(rows.toTypedArray<CharSequence>()) { _, i ->
                val f = files[i]
                when {
                    f.optBoolean("too_big") -> boltSays("That one's too big. I can carry 4 GB at most.")
                    f.optBoolean("private") -> unlock(home, f)
                    else -> fetch(home, f)
                }
            }
            .setNegativeButton("None of these", null).show()
    }

    /** A private-looking file: make sure it's really you holding the phone. */
    private fun unlock(home: String, f: JSONObject) {
        @Suppress("DEPRECATION")
        val i = (host.getSystemService(Activity.KEYGUARD_SERVICE) as KeyguardManager)
            .createConfirmDeviceCredentialIntent("Is it you?", "\"${f.optString("name")}\" looks private.")
            ?: return boltSays("That one looks private, and this phone has no screen lock. Set one first, then ask me again.")
        locked = Triple(home, f, System.currentTimeMillis())
        try { act!!.startActivityForResult(i, REQ_UNLOCK) } catch (_: Exception) { locked = null; note("I couldn't check it's you, so I left it on the PC.") }
    }

    private fun fetch(home: String, f: JSONObject) {
        val name = f.optString("name")
        note("📦 Getting $name…")
        Thread {
            val err = try { BotLink.fetch(home, f.optString("token"), name, f.optLong("size")); null } catch (e: LinkError) { e.message } catch (_: Exception) { "I lost the PC on the way." }
            ui.post {
                if (err == null) boltSays("Got it! $name is in Downloads, in Bolt Inbox.") else boltSays("I couldn't get $name. ${err.replaceFirstChar { it.uppercase() }}")
            }
        }.start()
    }

    private fun chat(text: String) {
        busy = true
        val k = tab
        val onScreen = k == shown
        add(Prefs.name, "…", "#7dffb0")
        streamStart = log.length - 2
        if (onScreen) streaming++
        var ended = false
        fun end() { if (onScreen && !ended) { ended = true; streaming--; if (streaming == 0) render() } }
        Ai.chat(k, onToken = { sofar ->
            if (onScreen && !ended) { log.replace(streamStart, log.length, sofar + "\n"); refresh() }
            if (!watch) BoltService.instance?.sayStream(sofar)
        }, onDone = { full ->
            busy = false
            lastSaid = full
            Chats.add(k, "a", full)
            end()
            if (out != null) out.invoke(full) else BoltService.instance?.say(full, 8) ?: Voice.say(full)
            Chats.maybeLearn(k)
        }, onError = { err ->
            busy = false
            end()
            note(err)
            if (voice) Voice.say("I can't reach my brain right now.")
        })
    }

    // ------------------------------------------------------------ notes
    /** Notes (Parse.note): kept here and shared with the PC. Ones Bolt writes use the PC's AI when it's there, else this phone's. */
    private fun noteCmd(n: Parse.Note) {
        when (n) {
            is Parse.Note.Take -> {
                if (n.text.isBlank()) return boltSays("What should I write down?")
                val made = Prefs.addNote(n.text)
                boltSays("📝 Noted: ${made.text}")
                pad(made.id)
            }
            Parse.Note.Pad -> {
                val count = Prefs.notes().size
                boltSays(if (count == 0) "📒 Here's your notepad. Write on the first page!" else "📒 Here's your notepad: $count page${if (count == 1) "" else "s"}.", speak = false)
                open(NotepadActivity.open(host))
            }
            is Parse.Note.AddTo -> {
                val found = Parse.findNotes(n.about, Prefs.notes())
                when {
                    found.isEmpty() -> boltSays("📝 I don't have a note about ${n.about}. Say \"take a note: …\" to start one.")
                    found.size > 1 -> boltSays("📝 ${found.size} notes match: " + found.take(6).joinToString(" · ") { it.title } + ". Say a bit more?")
                    else -> {
                        val got = Prefs.addToNote(found[0], n.extra)
                        boltSays("📝 Added to \"${got.title}\": ${n.extra}")
                        pad(got.id)
                    }
                }
            }
            is Parse.Note.AddThis -> {
                val all = Prefs.notes()
                if (all.isEmpty()) return boltSays("📝 There's no note to add to yet. Say \"take a note: …\" first.")
                val target = all.firstOrNull { it.id == NotepadActivity.showing } ?: all.first()      // the page on the pad, or the newest note
                val got = Prefs.addToNote(target, n.extra)
                boltSays("📝 Added to \"${got.title}\": ${n.extra}")
                pad(got.id)
            }
            is Parse.Note.Open -> {
                val all = Prefs.notes()
                val found = Parse.findNotes(n.find, all)
                when {
                    all.isEmpty() -> boltSays("📝 No notes yet. Say \"take a note: …\", or \"make notes on …\" and I'll write some.")
                    found.isEmpty() -> boltSays("📝 I don't have a note about ${n.find}.")
                    else -> {
                        boltSays(if (found.size == 1) "📝 ${found[0].text}" else "📝 Here are your notes.", speak = false)
                        open(Intent(host, NotesActivity::class.java).putExtra("find", n.find))
                    }
                }
            }
            Parse.Note.SaveThat -> {
                if (lastSaid.isBlank()) return boltSays("📝 I haven't said anything to save yet.")
                val made = Prefs.addNote(lastSaid)
                boltSays("📝 Saved what I said as a note.")
                pad(made.id)
            }
            Parse.Note.Copied -> {
                val copied = clipboardText()
                if (copied.isEmpty()) return boltSays("📝 There's no text on the clipboard. Copy something first, then ask again.")
                writeNote("Make notes on this:\n\n" + copied.take(6000), "on what you copied",
                    "make notes on the following text: " + copied.take(3000).replace(Regex("\\s+"), " "))
            }
            is Parse.Note.Write -> writeNote("Write a note about: ${n.topic}", "on ${n.topic}", "make notes on ${n.topic}")
        }
    }

    /** Show the notepad on this note (Settings → "Open the notepad on new notes" turns it off). Not mid voice chat: he's still talking with you. */
    private fun pad(id: String) {
        if (!Prefs.notepadPopup || voice || watch || id.isEmpty()) return
        open(NotepadActivity.open(host, id))
    }

    /** Open the chat box with these words typed in, ready for the rest ("remind me "). */
    fun prefill(start: String) {
        input.setText(start); input.setSelection(start.length); input.requestFocus()
        act?.window?.setSoftInputMode(android.view.WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE)
    }

    private fun writeNote(ask: String, what: String, pcAsk: String) {
        if (busy) return note("Hang on, I'm still thinking…")
        val here = {
            busy = true
            note("📝 Writing…")
            Ai.note(ask, onDone = { got ->
                busy = false
                val text = NoteItem.clean(got)
                if (text.isEmpty()) boltSays("📝 I couldn't think of anything to write $what.")
                else {
                    val made = Prefs.addNote(text)
                    boltSays("📝 Here are my notes $what (saved${if (Sync.on) ", and on your PC too" else ""}):\n$text", speak = false)
                    pad(made.id)
                }
            }, onError = { err -> busy = false; boltSays("📝 I couldn't write notes $what. $err", speak = false) })
        }
        if (Sync.on && BotLink.isOnline(Prefs.shareHome)) {
            note("📝 Asking the PC to write it…")
            askPc(pcAsk, false, done = { Sync.kick() }) { here() }      // the PC saves it, and a sync brings it here
        } else here()
    }

    private fun clipboardText(): String = try {
        val cm = host.getSystemService(Activity.CLIPBOARD_SERVICE) as android.content.ClipboardManager
        cm.primaryClip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(host)?.toString()?.trim().orEmpty()
    } catch (_: Exception) { "" }

    // ------------------------------------------------------------ weather
    private fun weather(text: String) {
        val place = Weather.place(text)
        when {
            place != null -> forecast(text, place)
            !Prefs.weatherHere -> noPlace(text)
            Weather.mayLocate(host) -> here(text)
            act == null -> noPlace(text)
            else -> {
                busy = true
                weatherText = text
                act.requestPermissions(arrayOf(android.Manifest.permission.ACCESS_COARSE_LOCATION), REQ_PLACE)
            }
        }
    }

    private var weatherText: String? = null

    /** The activity passes its onRequestPermissionsResult here. */
    fun onPermission(req: Int, got: IntArray) {
        if (req != REQ_PLACE) return
        val text = weatherText ?: return
        weatherText = null
        busy = false
        if (Weather.mayLocate(host)) here(text)
        else {
            if (got.isNotEmpty()) Prefs.weatherHere = false          // you said no: don't ask again
            noPlace(text)
        }
    }

    private fun noPlace(text: String) {
        if (Prefs.weatherCity.isNotEmpty()) return forecast(text, Prefs.weatherCity)
        askedCity = System.currentTimeMillis()
        weatherAsk = text
        boltSays("Which city? You can say a city and state, or a ZIP code, and I'll remember it.")
    }

    private var weatherAsk: String? = null

    private fun here(text: String) {
        busy = true
        Weather.locate(host) { spot ->
            busy = false
            if (spot == null) {
                if (Prefs.weatherCity.isEmpty()) note("I couldn't tell where the phone is. Is its location turned on?")
                noPlace(text)
            } else background({ Weather.here(host, text, spot) }) { boltSays(it) }
        }
    }

    private fun forecast(text: String, place: String, answering: Boolean = false) {
        val question = if (answering) weatherAsk ?: "weather" else text
        background({
            val spot = Weather.geocode(place)
            if (spot == null) null else Weather.forecast(question, spot).also { if (Prefs.weatherCity.isEmpty()) Prefs.weatherCity = place }
        }) { said ->
            when {
                said != null -> { askedCity = 0; weatherAsk = null; boltSays(said) }
                answering -> { askedCity = 0; weatherAsk = null; chat(text) }        // it wasn't a place after all
                else -> {
                    askedCity = System.currentTimeMillis(); weatherAsk = text
                    boltSays("I couldn't find a place called $place. Try the city and state, or a ZIP code.")
                }
            }
        }
    }

    private fun <T> background(work: () -> T, then: (T) -> Unit) {
        busy = true
        Thread {
            val res = try { Result.success(work()) } catch (e: Exception) { Result.failure(e) }
            ui.post {
                busy = false
                res.fold(then) { boltSays("I couldn't reach the weather. Is the phone online?") }
            }
        }.start()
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
        if (voice) busy = true                           // he says how it went before listening again
        FriendsActivity.ensureServiceAsync(host) {
            DMs.send(fid, msg) { ok, err ->
                ui.post {
                    out?.invoke(if (ok) "💬 Sent to $who!" else "I couldn't get that to $who.")
                    if (voice) { busy = false; Voice.say(if (ok) "Sent to $who!" else "I couldn't get that to $who.") }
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
        out?.let { return it("⏰ " + lines.joinToString("\n")) }
        if (voice) Voice.say(lines.joinToString(". "))
        else BoltService.instance?.say("You have ${list.size} reminder${if (list.size == 1) "" else "s"}.", 4)
    }
}
