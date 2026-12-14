package com.boltbuddy.bolt

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject
import java.util.Calendar

data class Reminder(var due: Long, val text: String, val repeat: String? = null, val id: String = "")   // due in epoch ms

/** A note: made at c, last changed at u (epoch ms). Its first line is its title. The same notes as the PC's (notes.py). */
data class NoteItem(val id: String, val text: String, val c: Long, val u: Long) {
    val title get() = text.trim().lineSequence().firstOrNull().orEmpty().replace(Regex("^[#>*\\-\\s]+|[*_`]+"), "").trim().take(80).ifEmpty { "(empty)" }
    /** What comes after the title. */
    val rest get() = text.trim().substringAfter("\n", "").trim()

    companion object {
        fun clean(text: String) = text.replace("\r\n", "\n").trim().lines().joinToString("\n") { it.trimEnd() }.take(SyncCore.NOTE_LEN).trim()

        /** A note with a line added: as a point ("• …") if the note is a list of points (the PC's _add_to). */
        fun added(text: String, extra: String): String {
            var x = extra.trim()
            if (text.trim().lines().drop(1).any { it.startsWith("• ") } && !x.startsWith("• ")) x = "• $x"
            return text.trimEnd() + "\n" + x
        }
    }
}

/** All of Bolt's settings, plus reminders. The PC's "Share setup to phone" QR fills these in. */
object Prefs {
    private lateinit var sp: SharedPreferences

    fun init(ctx: Context) {
        if (!::sp.isInitialized) sp = ctx.applicationContext.getSharedPreferences("bolt", Context.MODE_PRIVATE)
    }

    private fun str(k: String, d: String) = sp.getString(k, d) ?: d
    private fun put(k: String, v: Any) = sp.edit().apply {
        when (v) {
            is String -> putString(k, v); is Int -> putInt(k, v); is Boolean -> putBoolean(k, v)
            is Float -> putFloat(k, v); is Long -> putLong(k, v)
        }
    }.apply()

    // ---- bot friends (bot link)
    var linkId: String get() = str("link_id", ""); set(v) = put("link_id", v)
    var linkKeyEnc: String get() = str("link_key_enc", ""); set(v) = put("link_key_enc", v)   // private key, wrapped by Android Keystore
    var linkFriends: String get() = str("link_friends", "{}"); set(v) = put("link_friends", v)
    var linkEnabled: Boolean get() = sp.getBoolean("link_enabled", true); set(v) = put("link_enabled", v)

    // ---- the shared bot (Sync): the friend he lives on ("" = not shared), and the shared state
    var shareHome: String get() = str("share_home", ""); set(v) = put("share_home", v)
    var syncState: String get() = str("sync_state", "{}"); set(v) = put("sync_state", v)
    var pcArt: String get() = str("pc_art", ""); set(v) = put("pc_art", v)          // the PC's pictures of its buddy (Art.kt)
    var chatTab: String get() = str("chat_tab", "main"); set(v) = put("chat_tab", v)     // the open chat tab (Chats.kt)
    var learnOnOwn: Boolean get() = sp.getBoolean("learn_on_own", true); set(v) = put("learn_on_own", v)

    var name: String get() = str("name", "Bolt"); set(v) = put("name", v)
    var personality: String
        get() = str("personality", "You are cheerful, a little sarcastic, and helpful. You live on the user's phone screen.")
        set(v) = put("personality", v)
    var ollamaUrl: String get() = str("ollama_url", "http://192.168.2.5:11434"); set(v) = put("ollama_url", v.trimEnd('/'))
    var ollamaModel: String get() = str("ollama_model", "qwen2.5:3b"); set(v) = put("ollama_model", v)
    var pitch: Int get() = sp.getInt("voice_pitch", 4); set(v) = put("voice_pitch", v)
    var rate: Int get() = sp.getInt("voice_rate", 1); set(v) = put("voice_rate", v)
    var female: Boolean get() = sp.getBoolean("voice_female", false); set(v) = put("voice_female", v)
    var robot: Float get() = sp.getFloat("voice_robot", 0.5f); set(v) = put("voice_robot", v)   // 0 none .. 1 full tin can
    var voiceOn: Boolean get() = sp.getBoolean("voice_on", true); set(v) = put("voice_on", v)
    var catchChance: Float get() = sp.getFloat("catch_chance", 0.5f); set(v) = put("catch_chance", v)
    var snoozeMinutes: Int get() = sp.getInt("snooze_minutes", 10); set(v) = put("snooze_minutes", v)
    var trickMinutes: Int get() = sp.getInt("trick_minutes", 15); set(v) = put("trick_minutes", v)
    /** Pixel effects over him (Fx.kt). */
    var effects: Boolean get() = sp.getBoolean("effects", true); set(v) = put("effects", v)
    var size: Float get() = sp.getFloat("size", 3.2f); set(v) = put("size", v)     // dp per pixel-art cell
    var running: Boolean get() = sp.getBoolean("running", false); set(v) = put("running", v)
    /** false (default): Bolt lives inside the app. true: he also floats over other apps. */
    var floating: Boolean get() = sp.getBoolean("floating", false); set(v) = put("floating", v)
    /** "auto" (robot -> tech, animals -> enchanted forest), "tech" or "forest", like the PC's theme setting. */
    var theme: String get() = str("theme", "auto"); set(v) = put("theme", v)

    /** The pet game, saved by Pet. */
    var pet: String get() = str("pet", "{}"); set(v) = put("pet", v)

    // ---- weather
    var weatherCity: String get() = str("weather_city", ""); set(v) = put("weather_city", v)
    /** Use the phone's (approximate) location for "what's the weather". Android asks first, and no means no. */
    var weatherHere: Boolean get() = sp.getBoolean("weather_here", true); set(v) = put("weather_here", v)

    // ---- routines (Routines): the list, places being watched, whether you're at each, when each last started by itself
    var routines: String get() = str("routines", "[]"); set(v) = put("routines", v)
    var routinesArmed: String get() = str("routines_armed", ""); set(v) = put("routines_armed", v)
    var routineState: String get() = str("routine_state", "{}"); set(v) = put("routine_state", v)
    /** Which signals used by routines were connected or in range when last checked (Signals). */
    var signalState: String get() = str("signal_state", "{}"); set(v) = put("signal_state", v)
    var routineRan: String get() = str("routine_ran", "{}"); set(v) = put("routine_ran", v)

    // ---- updates from GitHub
    var updateCheck: Boolean get() = sp.getBoolean("update_check", true); set(v) = put("update_check", v)
    var updateChecked: Long get() = sp.getLong("update_checked", 0L); set(v) = put("update_checked", v)
    var updateSkip: String get() = str("update_skip", ""); set(v) = put("update_skip", v)

    var look: Map<String, String>
        get() = try {
            val o = JSONObject(str("look", "{}"))
            Robot.fullLook(o.keys().asSequence().associateWith { o.getString(it) })
        } catch (e: Exception) { Robot.DEFAULT_LOOK }
        set(v) = put("look", JSONObject(v).toString())

    // ------------------------------------------------------------ reminders
    fun reminders(): MutableList<Reminder> = try {
        val a = JSONArray(str("reminders", "[]"))
        MutableList(a.length()) { i ->
            val o = a.getJSONObject(i)
            Reminder(o.getLong("due"), o.getString("text"), o.optString("repeat").ifEmpty { null }, o.optString("id"))
        }
    } catch (e: Exception) { mutableListOf() }

    fun saveReminders(list: List<Reminder>) {
        val a = JSONArray()
        Sync.remindersSaved(list).sortedBy { it.due }.forEach { r ->
            a.put(JSONObject().put("due", r.due).put("text", r.text).put("id", r.id).apply { r.repeat?.let { put("repeat", it) } })
        }
        put("reminders", a.toString())
    }

    fun addReminder(r: Reminder) = saveReminders(reminders().apply { add(r) })

    // ------------------------------------------------------------ notes
    /** Called (on the main thread) after the notes change, here or from the PC: the Notes screen listens. */
    var notesChanged: (() -> Unit)? = null

    /** Newest first. */
    fun notes(): List<NoteItem> = try {
        val a = JSONArray(str("notes", "[]"))
        List(a.length()) { i ->
            val o = a.getJSONObject(i)
            NoteItem(o.optString("id"), o.getString("text"), o.optLong("c"), o.optLong("u"))
        }.sortedByDescending { it.u }
    } catch (e: Exception) { emptyList() }

    fun saveNotes(list: List<NoteItem>) {
        val a = JSONArray()
        Sync.notesSaved(list).sortedByDescending { it.u }.forEach { n ->
            a.put(JSONObject().put("id", n.id).put("text", n.text).put("c", n.c).put("u", n.u))
        }
        put("notes", a.toString())
        notesChanged?.invoke()
    }

    fun addNote(text: String): NoteItem {
        val now = System.currentTimeMillis()
        val n = NoteItem("", NoteItem.clean(text), now, now)
        saveNotes(notes() + n)
        return notes().first { it.c == now && it.text == n.text }
    }

    fun editNote(id: String, text: String) = saveNotes(notes().map {
        if (it.id == id) it.copy(text = NoteItem.clean(text), u = maxOf(System.currentTimeMillis(), it.u + 1)) else it
    })

    fun deleteNote(id: String) = saveNotes(notes().filter { it.id != id })

    /** Add a line to a note; returns the changed note. */
    fun addToNote(n: NoteItem, extra: String): NoteItem {
        editNote(n.id, NoteItem.added(n.text, extra))
        return notes().firstOrNull { it.id == n.id } ?: n
    }

    /** Open the notepad when Bolt makes or shows a note (Settings can turn that off). */
    var notepadPopup: Boolean get() = sp.getBoolean("notepad_popup", true); set(v) = put("notepad_popup", v)

    // ------------------------------------------------------------ import from the PC's QR code
    /** Returns a short summary of what was imported. Throws if it isn't a Bolt setup code. */
    fun applySetup(raw: String): String {
        val o = JSONObject(raw)
        require(o.optInt("bolt") >= 1) { "That QR code isn't a Bolt setup code." }
        o.optString("name").takeIf { it.isNotBlank() }?.let { name = it }
        o.optJSONObject("look")?.let { l -> look = l.keys().asSequence().associateWith { l.getString(it) } }
        o.optString("theme").takeIf { it in Theme.CHOICES }?.let { theme = it }
        o.optString("personality").takeIf { it.isNotBlank() }?.let { personality = it }
        o.optString("ollama_url").takeIf { it.isNotBlank() }?.let { ollamaUrl = it }
        o.optString("ollama_model").takeIf { it.isNotBlank() }?.let { ollamaModel = it }
        if (o.has("voice_pitch")) pitch = o.getInt("voice_pitch")
        if (o.has("voice_rate")) rate = o.getInt("voice_rate")
        if (o.has("voice_female")) female = o.getBoolean("voice_female")
        if (o.has("voice_robot")) robot = o.getDouble("voice_robot").toFloat().coerceIn(0f, 1f)
        if (o.has("voice_on")) voiceOn = o.getBoolean("voice_on")
        if (o.has("catch_chance")) catchChance = o.getDouble("catch_chance").toFloat()
        if (o.has("snooze_minutes")) snoozeMinutes = o.getInt("snooze_minutes")
        var added = 0
        o.optJSONArray("reminders")?.let { a ->
            val list = reminders()
            for (i in 0 until a.length()) {
                val r = a.getJSONObject(i)
                val text = r.getString("text")
                val repeat = r.optString("repeat").ifEmpty { null }
                var due = r.getLong("due") * 1000                         // PC uses seconds
                if (repeat != null) due = nextDue(due, repeat)
                if (list.none { it.text == text && it.repeat == repeat }) { list.add(Reminder(due, text, repeat)); added++ }
            }
            saveReminders(list)
        }
        return "Imported $name (look, personality, AI server ${ollamaUrl}, voice)" +
            if (added > 0) " and $added reminder${if (added == 1) "" else "s"}." else "."
    }

    // ------------------------------------------------------------ repeat helpers (same rules as reminders.py)
    private fun pyWeekday(c: Calendar) = (c.get(Calendar.DAY_OF_WEEK) + 5) % 7      // Monday = 0

    fun repeatMatches(c: Calendar, repeat: String?): Boolean = when {
        repeat == "weekdays" -> pyWeekday(c) < 5
        repeat?.startsWith("weekly:") == true -> pyWeekday(c) == repeat.substringAfter(":").toInt()
        else -> true
    }

    fun nextDue(due: Long, repeat: String, now: Long = System.currentTimeMillis()): Long {
        val c = Calendar.getInstance().apply { timeInMillis = due }
        var guard = 0
        while ((c.timeInMillis <= now || !repeatMatches(c, repeat)) && guard++ < 4000) c.add(Calendar.DAY_OF_MONTH, 1)
        return c.timeInMillis
    }

    fun describeRepeat(repeat: String?): String = when {
        repeat == null -> ""
        repeat == "daily" -> "every day"
        repeat == "weekdays" -> "every weekday"
        repeat.startsWith("weekly:") -> "every " + listOf("Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
            "Saturday", "Sunday")[repeat.substringAfter(":").toInt()]
        else -> repeat
    }
}
