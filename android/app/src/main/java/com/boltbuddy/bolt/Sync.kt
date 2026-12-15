package com.boltbuddy.bolt

import android.os.Handler
import android.os.Looper
import org.json.JSONObject
import java.util.UUID

/** One shared bot on several devices: the merging rules, the same as the PC's sync_core.py (see there). Times in epoch ms. */
object SyncCore {
    val THEMES = listOf("auto", "tech", "forest", "mushroom", "ocean", "galaxy")
    val PROFILE = listOf("name", "look", "personality", "theme")
    private const val KEEP_FINISHED = 180L * 86_400_000
    private const val JUST_DUE_BEFORE = 120_000L
    private const val JUST_DUE_AFTER = 600_000L
    const val NOTE_LEN = 8000
    private const val MAX_NOTES = 1000
    private val ID = Regex("[0-9a-z]{4,40}")
    private val REPEAT = Regex("daily|weekdays|weekly:[0-6]")

    /** A reminder: live (x < 0), or finished at x (f = it went off, rather than being deleted). */
    data class Rem(val d: Long, val t: String, val r: String, val x: Long = -1, val f: Boolean = false) {
        val live get() = x < 0
    }
    /** A setting (a look is a map, the rest are strings) and when it was changed. */
    data class Val(val v: Any, val u: Long)
    /** A note: live (x < 0), made at c and last changed at u; or deleted at x. */
    data class Note(val t: String, val c: Long, val u: Long, val x: Long = -1) {
        val live get() = x < 0
    }
    data class State(val rem: Map<String, Rem> = emptyMap(), val prof: Map<String, Val> = emptyMap(), val pet: Pet.Share = Pet.Share(),
                     val note: Map<String, Note> = emptyMap(), val chat: Map<String, SharedCore.Tab> = emptyMap(),
                     val mem: Map<String, SharedCore.Mem> = emptyMap(), val kv: Map<String, SharedCore.Kv> = emptyMap(),
                     val host: SharedCore.Host? = null, val todo: Map<String, SharedCore.Todo> = emptyMap())

    fun newId() = UUID.randomUUID().toString().replace("-", "").take(16)
    private fun okMs(v: Long) = v in 0 until 100_000_000_000_000L

    fun cleanValue(key: String, v: Any?): Any? = when (key) {
        "look" -> when (v) {
            is JSONObject -> v.keys().asSequence().take(10).associate { it.take(20) to v.optString(it).take(20) }
            is Map<*, *> -> v.entries.take(10).associate { it.key.toString().take(20) to it.value.toString().take(20) }
            else -> emptyMap()
        }.ifEmpty { null }
        "name" -> (v as? String)?.trim()?.replace(Regex("\\s+"), " ")?.take(40)?.ifEmpty { null }
        "theme" -> (v as? String)?.trim()?.takeIf { it in THEMES }
        else -> (v as? String)?.trim()?.take(4000)
    }

    fun parse(o: JSONObject?): State {
        val rem = LinkedHashMap<String, Rem>()
        val prof = LinkedHashMap<String, Val>()
        o?.optJSONObject("rem")?.let { a ->
            for (k in a.keys()) {
                val e = a.optJSONObject(k) ?: continue
                if (!ID.matches(k)) continue
                if (e.has("x")) {
                    val x = e.optLong("x", -1)
                    if (okMs(x)) rem[k] = Rem(0, "", "", x, e.optInt("f") == 1)
                } else {
                    val d = e.optLong("d", -1)
                    val t = e.optString("t")
                    if (okMs(d) && t.isNotBlank()) rem[k] = Rem(d, t.take(500), e.optString("r").takeIf { REPEAT.matches(it) } ?: "")
                }
            }
        }
        o?.optJSONObject("prof")?.let { a ->
            for (k in PROFILE) {
                val e = a.optJSONObject(k) ?: continue
                val v = cleanValue(k, e.opt("v")) ?: continue
                val u = e.optLong("u", -1)
                if (okMs(u)) prof[k] = Val(v, u)
            }
        }
        val note = LinkedHashMap<String, Note>()
        o?.optJSONObject("note")?.let { a ->
            for (k in a.keys()) {
                val e = a.optJSONObject(k) ?: continue
                if (!ID.matches(k)) continue
                if (e.has("x")) {
                    val x = e.optLong("x", -1)
                    if (okMs(x)) note[k] = Note("", 0, 0, x)
                } else {
                    val t = e.optString("t"); val c = e.optLong("c", -1); val u = e.optLong("u", -1)
                    if (t.isNotBlank() && okMs(c) && okMs(u)) note[k] = Note(t.take(NOTE_LEN), c, u)
                }
                if (note.size >= 5 * MAX_NOTES) break
            }
        }
        return State(rem, prof, Pet.Share.parse(o?.optJSONObject("pet")), note, SharedCore.parseChat(o?.optJSONObject("chat")),
            SharedCore.parseMem(o?.optJSONObject("mem")), SharedCore.parseKv(o?.optJSONObject("kv")), SharedCore.parseHost(o?.optJSONObject("host")),
            SharedCore.parseTodo(o?.optJSONObject("todo")))
    }

    fun json(s: State) = JSONObject().apply {
        put("rem", JSONObject().apply {
            s.rem.forEach { (k, e) ->
                put(k, if (e.live) JSONObject().put("d", e.d).put("t", e.t).put("r", e.r)
                       else JSONObject().put("x", e.x).put("f", if (e.f) 1 else 0))
            }
        })
        put("note", JSONObject().apply {
            s.note.forEach { (k, e) ->
                put(k, if (e.live) JSONObject().put("t", e.t).put("c", e.c).put("u", e.u) else JSONObject().put("x", e.x))
            }
        })
        put("pet", s.pet.json())
        put("chat", SharedCore.chatJson(s.chat))
        put("mem", SharedCore.memJson(s.mem))
        put("todo", SharedCore.todoJson(s.todo))
        put("kv", SharedCore.kvJson(s.kv))
        put("host", SharedCore.hostJson(s.host))
        put("prof", JSONObject().apply {
            s.prof.forEach { (k, e) -> put(k, JSONObject().put("v", (e.v as? Map<*, *>)?.let { JSONObject(it) } ?: e.v).put("u", e.u)) }
        })
    }

    /** Give every reminder an id of its own. */
    fun withIds(list: List<Reminder>, s: State = State()): List<Reminder> {
        val seen = HashSet<String>()
        return list.map { r ->
            val ok = ID.matches(r.id) && r.id !in seen && s.rem[r.id]?.live != false
            (if (ok) r else r.copy(id = newId())).also { seen.add(it.id) }
        }
    }

    /** Record this phone's reminders (with ids). Ones that are gone are marked finished (went off, if they were due). */
    fun stampReminders(s: State, list: List<Reminder>, now: Long): State {
        val rem = LinkedHashMap(s.rem)
        list.forEach { rem[it.id] = Rem(it.due, it.text.take(500), it.repeat ?: "") }
        val here = list.map { it.id }.toSet()
        for ((k, e) in s.rem) if (k !in here && e.live) rem[k] = Rem(0, "", "", now, e.d <= now)
        rem.values.removeAll { !it.live && it.x < now - KEEP_FINISHED }
        return s.copy(rem = rem)
    }

    /** Give every note an id of its own (never one that was deleted). */
    fun withNoteIds(list: List<NoteItem>, s: State = State()): List<NoteItem> {
        val seen = HashSet<String>()
        return list.map { n ->
            val ok = ID.matches(n.id) && n.id !in seen && s.note[n.id]?.live != false
            (if (ok) n else n.copy(id = newId())).also { seen.add(it.id) }
        }
    }

    /** Record this phone's notes (with ids). Ones that are gone are marked deleted; one whose text didn't change keeps its time. */
    fun stampNotes(s: State, list: List<NoteItem>, now: Long): State {
        val note = LinkedHashMap(s.note)
        for (n in list) {
            val text = n.text.take(NOTE_LEN)
            val old = note[n.id]
            if (old == null || !old.live || old.t != text) {
                val u = if (old != null && old.live) maxOf(n.u, old.u + 1) else n.u
                note[n.id] = Note(text, n.c, u)
            }
        }
        val here = list.map { it.id }.toSet()
        for ((k, e) in s.note) if (k !in here && e.live) note[k] = Note("", 0, 0, now)
        note.values.removeAll { !it.live && it.x < now - KEEP_FINISHED }
        return s.copy(note = note)
    }

    /** The notes this phone should have, newest first. */
    fun toNotes(s: State) = s.note.filterValues { it.live }.map { (k, e) -> NoteItem(k, e.t, e.c, e.u) }.sortedByDescending { it.u }.take(MAX_NOTES)

    /** Record this phone's settings. One never seen before gets time 0, so a phone that joins takes on the home's bot. */
    fun stampProfile(s: State, values: Map<String, Any>, now: Long, first: Long = 0, normLook: (Map<String, String>) -> Map<String, String> = { it }): State {
        val prof = LinkedHashMap(s.prof)
        for (k in PROFILE) {
            val v = cleanValue(k, values[k]) ?: continue
            val old = prof[k]
            if (old == null) prof[k] = Val(v, first)
            else if ((if (k == "look") normLook(lookOf(old.v)) else old.v) != v) prof[k] = Val(v, maxOf(now, old.u + 1))
        }
        return s.copy(prof = prof)
    }

    fun lookOf(v: Any): Map<String, String> = (v as Map<*, *>).entries.associate { it.key.toString() to it.value.toString() }

    /** Returns the merged state, and reminders that just went off on the other device and should show here too. */
    fun merge(mine: State, theirs: State, now: Long, theirsWin: Boolean): Pair<State, List<Rem>> {
        val rem = LinkedHashMap(mine.rem)
        val show = ArrayList<Rem>()
        for ((k, t) in theirs.rem) {
            val m = rem[k]
            if (m == null) {
                if (t.live || t.x >= now - KEEP_FINISHED) rem[k] = t
            } else if (!m.live) {
                if (!t.live) rem[k] = m.copy(x = maxOf(m.x, t.x), f = m.f || t.f)
            } else if (!t.live || t.d > m.d) {
                rem[k] = t
                if ((t.live || t.f) && m.d in now - JUST_DUE_AFTER..now + JUST_DUE_BEFORE) show.add(m)
            }
        }
        val prof = LinkedHashMap(mine.prof)
        for ((k, t) in theirs.prof) {
            val m = prof[k]
            if (m == null || t.u > m.u || (theirsWin && t.u == m.u)) prof[k] = t
        }
        val note = LinkedHashMap(mine.note)
        for ((k, t) in theirs.note) {
            val m = note[k]
            if (m == null) {
                if (t.live || t.x >= now - KEEP_FINISHED) note[k] = t
            } else if (!m.live) {
                if (!t.live) note[k] = m.copy(x = maxOf(m.x, t.x))
            } else if (!t.live || t.u > m.u || (theirsWin && t.u == m.u)) note[k] = t
        }
        return State(rem, prof, mine.pet.merge(theirs.pet, theirsWin), note, SharedCore.mergeChat(mine.chat, theirs.chat, theirsWin),
            SharedCore.mergeMem(mine.mem, theirs.mem, now, theirsWin), SharedCore.mergeKv(mine.kv, theirs.kv, theirsWin),
            SharedCore.mergeHost(mine.host, theirs.host, theirsWin), SharedCore.mergeTodo(mine.todo, theirs.todo, now, theirsWin)) to show
    }

    /** The same reminder made on two devices before they shared: keep one (sync_core.drop_doubles). */
    fun dropDoubles(s: State, now: Long): State {
        val seen = HashMap<Pair<String, String>, MutableList<Long>>()
        val rem = LinkedHashMap(s.rem)
        for (k in s.rem.keys.sorted()) {
            val e = s.rem[k]!!
            if (!e.live) continue
            val key = e.t.trim().lowercase() to e.r
            if (seen[key]?.any { kotlin.math.abs(e.d - it) < 60_000 } == true) rem[k] = Rem(0, "", "", now, false)
            else seen.getOrPut(key) { ArrayList() }.add(e.d)
        }
        return s.copy(rem = rem)
    }

    /** A short fingerprint of a state: a device that already has it is told so instead of being sent it again. */
    fun rev(s: State): String = java.security.MessageDigest.getInstance("SHA-256").digest(json(s).toString().toByteArray())
        .take(8).joinToString("") { "%02x".format(it) }

    /** The host's side of a sync (sync_core.answer): (new state, reply, reminders that just went off there). */
    fun answer(state: State, req: JSONObject, now: Long): Triple<State, JSONObject, List<Rem>> {
        var s = state
        var show: List<Rem> = emptyList()
        req.optJSONObject("state")?.let { theirs ->
            val (merged, sh) = merge(s, parse(theirs), now, theirsWin = false)
            s = dropDoubles(merged, now).let { it.copy(chat = SharedCore.dropOldTabs(it.chat, now), todo = SharedCore.dropOldTodos(it.todo, now)) }
            show = sh
        }
        val r = rev(s)
        val reply = JSONObject().put("ok", true).put("rev", r)
        if (req.optString("rev") != r) reply.put("state", json(s))
        return Triple(s, reply, show)
    }

    /** The reminder list this phone should have. */
    fun toReminders(s: State) = s.rem.filterValues { it.live }
        .map { (k, e) -> Reminder(e.d, e.t, e.r.ifEmpty { null }, k) }.sortedBy { it.due }
}

/** Keeps this phone's bot the same as your other devices', through the bot link. Main thread, except the request.
 * The host is the device the others sync with: the PC this phone shares with (Prefs.shareHome) unless another one was picked,
 * which can be this phone. As the host, the phone answers the PC's syncs (serve) instead of asking. */
object Sync {
    private const val EVERY = 20_000L
    private val main by lazy { Handler(Looper.getMainLooper()) }
    private var busy = false
    private var again = false
    private var rev = ""
    private var sent: SyncCore.State? = null       // what the host last had from us
    private var started = false
    /** The old host, to tell once that this phone is the host now. */
    private var tell = ""
    /** For the friends screen: what happened last. */
    @Volatile var status = ""; private set

    val on get() = Prefs.shareHome.isNotEmpty()

    /** The shared state. Chats and memories live here even when nothing is shared (Chats.kt). */
    internal var state: SyncCore.State
        get() {
            val raw = Prefs.syncState
            cached?.let { (r, s) -> if (r == raw) return s }        // read once, not on every look at a chat
            return SyncCore.parse(try { JSONObject(raw) } catch (_: Exception) { null }).also { cached = raw to it }
        }
        set(v) { val raw = SyncCore.json(v).toString(); Prefs.syncState = raw; cached = raw to v }
    private var cached: Pair<String, SyncCore.State>? = null

    /** The host's link id: the PC this phone shares with, unless another device (maybe this phone) was picked. */
    fun hostId(): String = state.host?.v ?: Prefs.shareHome
    val isHost get() = on && hostId() == Prefs.linkId

    private val ticker = object : Runnable { override fun run() { sync(); main.postDelayed(this, EVERY) } }

    fun start() { if (!started) { started = true; main.postDelayed(ticker, 4000) } }
    fun stop() { started = false; main.removeCallbacks(ticker) }

    /** Share the bot that lives on this friend (your PC), or "" to stop. Starts fresh: the PC's bot is taken on.
     * Chats, memories and skills' data are kept (and combined with the PC's). */
    fun setHome(fid: String) {
        Prefs.shareHome = fid
        val keep = state
        state = SyncCore.State(chat = keep.chat, mem = keep.mem, kv = keep.kv, todo = keep.todo)
        rev = ""; sent = null; tell = ""; status = if (fid.isEmpty()) "" else "Connecting…"
        if (fid.isEmpty() && Art.id.isNotEmpty()) { Art.clear(); BoltService.instance?.reloadLook() }   // not the PC's buddy any more
        if (on) { Prefs.saveReminders(Prefs.reminders()); Prefs.saveNotes(Prefs.notes()); sync() }
        Chats.changed(); Todos.changed()
    }

    /** Make a device the host: this phone (Prefs.linkId) or the PC. Everything is shared first, so nothing is lost. */
    fun makeHost(fid: String) {
        val old = hostId()
        if (!on || fid == old) return
        val s = stamped()
        state = s.copy(host = SharedCore.Host(fid, maxOf(System.currentTimeMillis(), (s.host?.u ?: 0) + 1)))
        if (fid == Prefs.linkId && BotLink.friend(old) != null) tell = old
        rev = ""; sent = null
        status = if (fid == Prefs.linkId) "👑 This phone is the host" else "Connecting…"
        sync()
    }

    /** Called by Prefs.saveNotes with the notes about to be saved: returns them with ids, and notes the changes. */
    fun notesSaved(list: List<NoteItem>): List<NoteItem> {
        if (!on) return SyncCore.withNoteIds(list)
        val s = state
        val out = SyncCore.withNoteIds(list, s)
        val next = SyncCore.stampNotes(s, out, System.currentTimeMillis())
        if (next != s) { state = next; kick() }
        return out
    }

    /** Called by Prefs.saveReminders with the list about to be saved: returns it with ids, and notes the changes. */
    fun remindersSaved(list: List<Reminder>): List<Reminder> {
        if (!on) return SyncCore.withIds(list)
        val s = state
        val out = SyncCore.withIds(list, s)
        val next = SyncCore.stampReminders(s, out, System.currentTimeMillis())
        if (next != s) { state = next; kick() }
        return out
    }

    /** Something changed here: sync in a moment (a few changes together make one sync). */
    fun kick() {
        if (!on || !started) return
        main.removeCallbacks(ticker); main.postDelayed(ticker, 700)
    }

    private fun mine(): Map<String, Any> = mapOf("name" to Prefs.name, "look" to (Prefs.look - "art"), "theme" to Prefs.theme, "personality" to Prefs.personality)

    private fun stamped(): SyncCore.State {
        val s = state
        val next = SyncCore.stampProfile(s, mine(), System.currentTimeMillis(), first = if (isHost) 1 else 0) { Robot.fullLook(it) }
            .let { it.copy(pet = it.pet.merge(Pet.share(), true), chat = SharedCore.withFixed(it.chat)) }
        if (next != s) state = next
        return next
    }

    fun sync() {
        if (!on || !BotLink.running) return
        if (BotLink.friend(Prefs.shareHome) == null) return setHome("")      // unfriended
        val target = tell.ifEmpty { if (isHost) "" else hostId() }
        if (target.isEmpty()) return
        if (BotLink.friend(target) == null) { tell = ""; if (target != Prefs.shareHome) status = "⚠ The host isn't one of your bot friends any more."; return }
        if (busy) { again = true; return }
        if (Prefs.reminders().any { it.id.isEmpty() }) Prefs.saveReminders(Prefs.reminders())
        val s = stamped()
        busy = true
        val req = JSONObject().put("rev", rev).put("art", Art.id)     // "art": we can show the PC's pictures of its buddy
        if (s != sent) req.put("state", SyncCore.json(s))
        Thread({
            val res = try { Result.success(BotLink.sync(target, req)) } catch (e: Exception) { Result.failure(e) }
            main.post {
                busy = false
                if (on) res.onSuccess { got(it, s, target) }.onFailure { status = problem(it.message ?: "") }
                if (again) { again = false; kick() }
            }
        }, "bolt-sync").start()
    }

    fun problem(m: String) = when (m) {
        "sharing is off" -> "⚠ Turn on sharing for this phone on the PC too (Bot friends)."
        "", "not friends", "pairing" -> "⚠ The pairing doesn't match any more. Tap Pair again."
        "unknown" -> "⚠ The other device's Bolt needs an update first."
        "stale or replayed request" -> "⚠ The phone's and the PC's clocks are too far apart."
        else -> "Can't reach the host right now. I'll keep trying."
    }

    private fun got(o: JSONObject, asked: SyncCore.State, target: String) {
        val wasTell = target == tell
        sent = asked
        rev = o.optString("rev")
        if (wasTell) tell = ""
        status = if (isHost) "👑 This phone is the host" else "✓ In step with the host"
        Plugins.refresh()
        val newArt = o.optJSONObject("art")?.let { Art.store(it) } ?: false      // pictures of a buddy we can't draw (Art.kt)
        val theirs = o.optJSONObject("state")
        if (theirs == null) {
            if (wasTell) { rev = ""; sent = null }
            if (newArt && applyProfile(state)) BoltService.instance?.let { it.reloadLook(); it.say("Fresh from the PC! How do I look?", 4) }
            return
        }
        val now = System.currentTimeMillis()
        val (next, show) = SyncCore.merge(stamped(), SyncCore.parse(theirs), now, theirsWin = true)
        sent = next.takeIf { it == SyncCore.parse(theirs) } ?: asked
        if (wasTell) { rev = ""; sent = null }          // the old host: from now on we're the one asked
        take(next, show)
    }

    /** As the host: another of your devices asks (on the bot link's thread). Returns the reply, or {"error"}. */
    fun serve(fid: String, req: JSONObject): JSONObject {
        if (fid != Prefs.shareHome) return JSONObject().put("error", "sharing is off")
        val done = java.util.concurrent.CountDownLatch(1)
        var reply = JSONObject().put("error", "busy")
        main.post {
            try {
                val (next, r, show) = SyncCore.answer(stamped(), req, System.currentTimeMillis())
                reply = r
                if (r.has("state") || next != state) take(next, show)
                if (isHost) status = "👑 This phone is the host"
            } catch (e: Exception) { reply = JSONObject().put("error", "sync failed") }
            done.countDown()
        }
        done.await(15, java.util.concurrent.TimeUnit.SECONDS)
        return reply
    }

    /** A merged state: keep it, and bring everything here in line with it. */
    private fun take(next: SyncCore.State, show: List<SyncCore.Rem>) {
        val before = state
        state = next
        Pet.take(next.pet)
        val list = SyncCore.toReminders(next)
        if (list != Prefs.reminders().sortedBy { it.due }) Prefs.saveReminders(list)
        val notes = SyncCore.toNotes(next)
        if (notes != Prefs.notes()) Prefs.saveNotes(notes)
        if (applyProfile(next)) BoltService.instance?.let { it.reloadLook(); it.say("Fresh from the PC! How do I look?", 4) }
        if (show.isNotEmpty()) BoltService.instance?.showReminder(show.map { it.t to "" })
        BoltService.instance?.remindersChanged()
        if (before.chat != next.chat || before.mem != next.mem) Chats.changed()
        if (before.todo != next.todo) Todos.changed()
    }

    private fun applyProfile(s: SyncCore.State): Boolean {
        var changed = false
        fun <T> set(old: T, new: T, put: (T) -> Unit) { if (old != new) { put(new); changed = true } }
        for ((k, e) in s.prof) when (k) {
            "name" -> set(Prefs.name, e.v as String) { Prefs.name = it }
            "theme" -> set(Prefs.theme, e.v as String) { Prefs.theme = it }
            "personality" -> if (Prefs.personality.trim() != e.v) Prefs.personality = e.v as String
            "look" -> set(Prefs.look, Art.lookFor(SyncCore.lookOf(e.v))) { Prefs.look = it }
        }
        return changed
    }
}
