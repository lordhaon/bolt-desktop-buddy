package com.boltbuddy.bolt

import org.json.JSONArray
import org.json.JSONObject

/** The newer parts of the shared bot, the same rules as the PC's sync_core.py: chat tabs and their messages, what he remembers
 * about you, skills' data (lists, the weather's city) and which device is the host. SyncCore.State holds them. Times in epoch ms. */
object SharedCore {
    const val MAX_TABS = 20
    const val MSGS_PER_TAB = 80
    const val MSG_LEN = 2000
    const val TAB_NAME = 30
    val FIXED_TABS = linkedMapOf("main" to "Chat", "watch" to "Watch")     // always there; cleared, never closed
    const val MAX_MEMS = 300
    const val MEM_LEN = 300
    val KV_KEYS = listOf("lists", "weather")
    private const val KV_SIZE = 200_000
    private const val KEEP_FINISHED = 180L * 86_400_000
    private val ID = Regex("[0-9a-z]{4,40}")
    private val LINK_ID = Regex("[0-9A-Za-z_-]{4,80}")

    data class Msg(val r: String, val t: String, val at: Long)
    /** A tab: open (x < 0) with its name (named at u), made at c, cleared up to k, and messages; or closed at x. */
    data class Tab(val n: String = "", val u: Long = 0, val c: Long = 0, val k: Long = 0, val m: Map<String, Msg> = emptyMap(), val x: Long = -1) {
        val live get() = x < 0
    }
    /** A memory: s = "you" (you told him) or "auto" (he picked it up); or forgotten at x. */
    data class Mem(val t: String = "", val c: Long = 0, val u: Long = 0, val s: String = "you", val x: Long = -1) {
        val live get() = x < 0
    }
    /** A skill's data, as JSON text, and when it changed. */
    data class Kv(val v: String, val u: Long)
    data class Host(val v: String, val u: Long)

    private fun okMs(v: Long) = v in 0 until 100_000_000_000_000L
    private fun squash(s: String) = s.trim().replace(Regex("\\s+"), " ")

    // ------------------------------------------------------------ reading and writing
    fun parseChat(o: JSONObject?): Map<String, Tab> {
        val out = LinkedHashMap<String, Tab>()
        o ?: return out
        for (k in o.keys()) {
            val e = o.optJSONObject(k) ?: continue
            if (!ID.matches(k)) continue
            if (e.has("x")) {
                val x = e.optLong("x", -1)
                if (okMs(x) && k !in FIXED_TABS) out[k] = Tab(x = x)
                continue
            }
            val n = e.opt("n") as? String ?: continue
            val u = e.optLong("u", -1); val c = e.optLong("c", -1); val kk = e.optLong("k", 0)
            if (!okMs(u) || !okMs(c) || !okMs(kk)) continue
            val msgs = HashMap<String, Msg>()
            e.optJSONObject("m")?.let { m ->
                for (id in m.keys()) {
                    val x = m.optJSONObject(id) ?: continue
                    val r = x.optString("r"); val t = x.opt("t") as? String ?: continue; val at = x.optLong("at", -1)
                    if (ID.matches(id) && (r == "u" || r == "a") && t.isNotBlank() && okMs(at) && at > kk) msgs[id] = Msg(r, t.take(MSG_LEN), at)
                }
            }
            out[k] = Tab(squash(n).take(TAB_NAME).ifEmpty { FIXED_TABS[k] ?: "Chat" }, u, c, kk, newest(msgs))
            if (out.size >= 5 * MAX_TABS) break
        }
        return out
    }

    fun parseMem(o: JSONObject?): Map<String, Mem> {
        val out = LinkedHashMap<String, Mem>()
        o ?: return out
        for (k in o.keys()) {
            val e = o.optJSONObject(k) ?: continue
            if (!ID.matches(k)) continue
            if (e.has("x")) {
                val x = e.optLong("x", -1)
                if (okMs(x)) out[k] = Mem(x = x)
                continue
            }
            val t = e.opt("t") as? String ?: continue
            val c = e.optLong("c", -1); val u = e.optLong("u", -1)
            if (t.isNotBlank() && okMs(c) && okMs(u)) out[k] = Mem(squash(t).take(MEM_LEN), c, u, if (e.optString("s") == "auto") "auto" else "you")
            if (out.size >= 5 * MAX_MEMS) break
        }
        return out
    }

    fun parseKv(o: JSONObject?): Map<String, Kv> {
        val out = LinkedHashMap<String, Kv>()
        for (k in KV_KEYS) {
            val e = o?.optJSONObject(k) ?: continue
            val v = e.opt("v"); val u = e.optLong("u", -1)
            if ((v is JSONObject || v is JSONArray) && okMs(u) && v.toString().length <= KV_SIZE) out[k] = Kv(v.toString(), u)
        }
        return out
    }

    fun parseHost(o: JSONObject?): Host? {
        val v = o?.opt("v") as? String ?: return null
        val u = o.optLong("u", -1)
        return if (LINK_ID.matches(v) && okMs(u)) Host(v, u) else null
    }

    fun chatJson(chat: Map<String, Tab>) = JSONObject().apply {
        chat.forEach { (k, e) ->
            put(k, if (!e.live) JSONObject().put("x", e.x) else JSONObject().put("n", e.n).put("u", e.u).put("c", e.c).put("k", e.k)
                .put("m", JSONObject().apply { e.m.forEach { (id, x) -> put(id, JSONObject().put("r", x.r).put("t", x.t).put("at", x.at)) } }))
        }
    }

    fun memJson(mem: Map<String, Mem>) = JSONObject().apply {
        mem.forEach { (k, e) -> put(k, if (!e.live) JSONObject().put("x", e.x) else JSONObject().put("t", e.t).put("c", e.c).put("u", e.u).put("s", e.s)) }
    }

    fun kvJson(kv: Map<String, Kv>) = JSONObject().apply {
        kv.forEach { (k, e) -> put(k, JSONObject().put("v", if (e.v.startsWith("[")) JSONArray(e.v) else JSONObject(e.v)).put("u", e.u)) }
    }

    fun hostJson(h: Host?) = if (h == null) JSONObject() else JSONObject().put("v", h.v).put("u", h.u)

    private fun newest(msgs: Map<String, Msg>): Map<String, Msg> =
        if (msgs.size <= MSGS_PER_TAB) msgs
        else msgs.entries.sortedWith(compareBy({ it.value.at }, { it.key })).takeLast(MSGS_PER_TAB).associate { it.key to it.value }

    // ------------------------------------------------------------ merging (theirsWin: their copy wins a tie)
    fun mergeChat(mine: Map<String, Tab>, theirs: Map<String, Tab>, theirsWin: Boolean): Map<String, Tab> {
        val out = LinkedHashMap(mine)
        for ((k, t) in theirs) {
            val m = out[k]
            if (m == null) out[k] = t
            else if (!m.live || !t.live) { if (k !in FIXED_TABS) out[k] = Tab(x = maxOf(m.x, t.x)) }
            else {
                val name = if (t.u > m.u || (theirsWin && t.u == m.u)) t else m
                val kk = maxOf(m.k, t.k)
                out[k] = Tab(name.n, name.u, minOf(m.c, t.c), kk, newest((m.m + t.m).filterValues { it.at > kk }))
            }
        }
        return out
    }

    fun mergeMem(mine: Map<String, Mem>, theirs: Map<String, Mem>, now: Long, theirsWin: Boolean): Map<String, Mem> {
        val out = LinkedHashMap(mine)
        for ((k, t) in theirs) {
            val m = out[k]
            if (m == null) { if (t.live || t.x >= now - KEEP_FINISHED) out[k] = t }
            else if (!m.live) { if (!t.live) out[k] = Mem(x = maxOf(m.x, t.x)) }
            else if (!t.live || t.u > m.u || (theirsWin && t.u == m.u)) out[k] = t
        }
        return out
    }

    fun mergeKv(mine: Map<String, Kv>, theirs: Map<String, Kv>, theirsWin: Boolean): Map<String, Kv> {
        val out = LinkedHashMap(mine)
        for ((k, t) in theirs) { val m = out[k]; if (m == null || t.u > m.u || (theirsWin && t.u == m.u)) out[k] = t }
        return out
    }

    fun mergeHost(m: Host?, t: Host?, theirsWin: Boolean) = if (t != null && (m == null || t.u > m.u || (theirsWin && t.u == m.u))) t else m

    // ------------------------------------------------------------ tabs
    /** The open tabs with the fixed ones always there: Chat, Watch, then the rest oldest first. */
    fun withFixed(chat: Map<String, Tab>): Map<String, Tab> {
        if (FIXED_TABS.keys.all { chat[it]?.live == true }) return chat
        val out = LinkedHashMap(chat)
        FIXED_TABS.forEach { (k, n) -> if (out[k]?.live != true) out[k] = Tab(n) }
        return out
    }

    fun tabs(chat: Map<String, Tab>): List<Pair<String, String>> = withFixed(chat).filterValues { it.live }.entries
        .sortedWith(compareBy({ it.key != "main" }, { it.key != "watch" }, { it.value.c }, { it.key })).map { it.key to it.value.n }

    fun newTab(chat: Map<String, Tab>, name: String, now: Long): Pair<Map<String, Tab>, String>? {
        val all = withFixed(chat)
        if (all.values.count { it.live } >= MAX_TABS) return null
        val k = SyncCore.newId()
        return (all + (k to Tab(squash(name).take(TAB_NAME).ifEmpty { "Chat" }, now, now))) to k
    }

    fun renameTab(chat: Map<String, Tab>, k: String, name: String, now: Long): Map<String, Tab> {
        val e = chat[k] ?: return chat
        val n = squash(name).take(TAB_NAME)
        return if (!e.live || n.isEmpty() || n == e.n) chat else chat + (k to e.copy(n = n, u = maxOf(now, e.u + 1)))
    }

    fun clearTab(chat: Map<String, Tab>, k: String, now: Long): Map<String, Tab> {
        val e = chat[k]?.takeIf { it.live } ?: return chat
        return chat + (k to e.copy(k = maxOf(now, e.m.values.maxOfOrNull { it.at } ?: 0), m = emptyMap()))
    }

    /** Closing a fixed tab just clears it. */
    fun closeTab(chat: Map<String, Tab>, k: String, now: Long): Map<String, Tab> =
        if (k in FIXED_TABS) clearTab(chat, k, now) else if (chat[k]?.live == true) chat + (k to Tab(x = now)) else chat

    fun addMsg(chat: Map<String, Tab>, k: String, role: String, text: String, now: Long): Map<String, Tab> {
        val all = withFixed(chat)
        val e = all[k]?.takeIf { it.live } ?: return chat
        val t = text.trim().take(MSG_LEN)
        if (t.isEmpty() || (role != "u" && role != "a")) return chat
        val at = maxOf(now, e.k + 1, (e.m.values.maxOfOrNull { it.at } ?: 0) + 1)       // always after what's there
        return all + (k to e.copy(m = newest(e.m + (SyncCore.newId() to Msg(role, t, at)))))
    }

    fun messages(chat: Map<String, Tab>, k: String): List<Msg> =
        chat[k]?.takeIf { it.live }?.m?.entries?.sortedWith(compareBy({ it.value.at }, { it.key }))?.map { it.value } ?: emptyList()

    fun dropOldTabs(chat: Map<String, Tab>, now: Long) = chat.filterValues { it.live || it.x >= now - KEEP_FINISHED }

    // ------------------------------------------------------------ memories
    data class Memory(val id: String, val t: String, val s: String)

    fun memories(mem: Map<String, Mem>): List<Memory> = mem.entries.filter { it.value.live }
        .sortedWith(compareBy({ it.value.c }, { it.key })).map { Memory(it.key, it.value.t, it.value.s) }

    private val STOP = setOf("the", "a", "an", "is", "are", "my", "i", "user", "users")
    private fun words(s: String) = Regex("[a-z0-9]+").findAll(s.lowercase().replace("'s", "")).map { it.value }.toSet() - STOP

    /** Keep a fact: the new memories, or null (empty, already known, or too many). */
    fun remember(mem: Map<String, Mem>, text: String, now: Long, source: String = "you"): Map<String, Mem>? {
        val t = squash(text).trim(' ', '.').take(MEM_LEN)
        if (t.isEmpty() || words(t).isEmpty()) return null
        val all = memories(mem)
        if (all.any { words(it.t) == words(t) }) return null
        val out = LinkedHashMap(mem)
        if (all.size >= MAX_MEMS) {
            val oldest = all.firstOrNull { it.s == "auto" } ?: return null
            out[oldest.id] = Mem(x = now)
        }
        out[SyncCore.newId()] = Mem(t, now, now, if (source == "auto") "auto" else "you")
        return out
    }

    fun forget(mem: Map<String, Mem>, id: String, now: Long) = if (mem[id]?.live == true) mem + (id to Mem(x = now)) else mem

    /** Memories that mention all the words of `about`. */
    fun findMemories(mem: Map<String, Mem>, about: String): List<Memory> {
        val w = Regex("[a-z0-9']+").findAll(about.lowercase()).map { it.value }.filter { it !in setOf("my", "the", "a", "about", "that", "i") }.toList()
        return if (w.isEmpty()) emptyList() else memories(mem).filter { m -> w.all { it in m.t.lowercase() } }
    }

    // ------------------------------------------------------------ to-dos (they earn XP by size: Todos.kt)
    val SIZES = linkedMapOf("quick" to 10, "normal" to 20, "big" to 35, "huge" to 70)
    val SIZE_ICONS = mapOf("quick" to "⚡", "normal" to "🔧", "big" to "💪", "huge" to "🏔️")
    const val MAX_TODOS = 300
    const val TODO_LEN = 200
    const val TODO_MIN_AGE = 120_000L                 // pays only if it was on the list this long (for doing, not typing)
    const val DONE_SHOWN = 3L * 86_400_000            // ticked-off ones stay on the list this long

    /** A to-do: d = when it was ticked off (0 = not yet), p = 1 once its XP was paid; or removed at x. */
    data class Todo(val t: String = "", val z: String = "normal", val c: Long = 0, val u: Long = 0, val d: Long = 0, val p: Int = 0,
                    val x: Long = -1) {
        val live get() = x < 0
    }
    data class TodoItem(val id: String, val t: String, val z: String, val d: Long, val p: Int)

    fun parseTodo(o: JSONObject?): Map<String, Todo> {
        val out = LinkedHashMap<String, Todo>()
        if (o == null) return out
        for (k in o.keys()) {
            val e = o.optJSONObject(k) ?: continue
            if (!ID.matches(k)) continue
            if (e.has("x")) {
                val x = e.optLong("x", -1)
                if (okMs(x)) out[k] = Todo(x = x)
                continue
            }
            val t = e.opt("t") as? String ?: continue
            val c = e.optLong("c", -1); val u = e.optLong("u", -1); val d = e.optLong("d", 0)
            val z = e.optString("z").takeIf { it in SIZES } ?: "normal"
            if (t.isNotBlank() && okMs(c) && okMs(u) && okMs(d)) out[k] = Todo(squash(t).take(TODO_LEN), z, c, u, d, if (e.optInt("p") == 1) 1 else 0)
            if (out.size >= 5 * MAX_TODOS) break
        }
        return out
    }

    fun todoJson(todo: Map<String, Todo>) = JSONObject().apply {
        todo.forEach { (k, e) ->
            put(k, if (!e.live) JSONObject().put("x", e.x)
                   else JSONObject().put("t", e.t).put("z", e.z).put("c", e.c).put("u", e.u).put("d", e.d).put("p", e.p))
        }
    }

    /** Like memories, but a to-do's "p" (XP paid) is kept from either copy, so it never pays twice. */
    fun mergeTodo(mine: Map<String, Todo>, theirs: Map<String, Todo>, now: Long, theirsWin: Boolean): Map<String, Todo> {
        val out = LinkedHashMap(mine)
        for ((k, t) in theirs) {
            val m = out[k]
            if (m == null) { if (t.live || t.x >= now - KEEP_FINISHED) out[k] = t }
            else if (!m.live) { if (!t.live) out[k] = Todo(x = maxOf(m.x, t.x)) }
            else if (!t.live) out[k] = t
            else out[k] = (if (t.u > m.u || (theirsWin && t.u == m.u)) t else m).copy(p = maxOf(m.p, t.p))
        }
        return out
    }

    /** Ticked off a while ago: removed. Removed long ago: gone. */
    fun dropOldTodos(todo: Map<String, Todo>, now: Long): Map<String, Todo> = LinkedHashMap<String, Todo>().also { out ->
        for ((k, e) in todo) when {
            !e.live -> if (e.x >= now - KEEP_FINISHED) out[k] = e
            e.d > 0 && e.d < now - DONE_SHOWN -> out[k] = Todo(x = now)
            else -> out[k] = e
        }
    }

    /** Open ones oldest first, then the ticked-off ones newest first. */
    fun todos(todo: Map<String, Todo>): List<TodoItem> {
        val live = todo.entries.filter { it.value.live }
        val open = live.filter { it.value.d == 0L }.sortedWith(compareBy({ it.value.c }, { it.key }))
        val done = live.filter { it.value.d > 0 }.sortedWith(compareBy({ -it.value.d }, { it.key }))
        return (open + done).map { TodoItem(it.key, it.value.t, it.value.z, it.value.d, it.value.p) }
    }

    /** (the new to-dos, its id), or null (empty, already on the list, or too many). */
    fun addTodo(todo: Map<String, Todo>, text: String, now: Long, size: String = "normal"): Pair<Map<String, Todo>, String>? {
        val t = squash(text).trim(' ', '.').take(TODO_LEN)
        if (t.isEmpty() || words(t).isEmpty()) return null
        val all = todos(todo)
        if (all.any { it.d == 0L && words(it.t) == words(t) } || all.count { it.d == 0L } >= MAX_TODOS) return null
        val k = SyncCore.newId()
        return (todo + (k to Todo(t, if (size in SIZES) size else "normal", now, now, 0, 0))) to k
    }

    private fun edit(todo: Map<String, Todo>, k: String, now: Long, f: (Todo) -> Todo): Map<String, Todo> {
        val e = todo[k]?.takeIf { it.live } ?: return todo
        return todo + (k to f(e).copy(u = maxOf(now, e.u + 1)))
    }

    /** Tick it off: (the new to-dos, the XP it earns). 0 if it's already done, already paid, or was only just added. */
    fun tickTodo(todo: Map<String, Todo>, k: String, now: Long): Pair<Map<String, Todo>, Int> {
        val e = todo[k]?.takeIf { it.live && it.d == 0L } ?: return todo to 0
        val pays = e.p == 0 && now - e.c >= TODO_MIN_AGE
        return edit(todo, k, now) { it.copy(d = now, p = if (pays) 1 else it.p) } to (if (pays) SIZES[e.z]!! else 0)
    }

    fun untickTodo(todo: Map<String, Todo>, k: String, now: Long) = edit(todo, k, now) { it.copy(d = 0) }
    fun sizeTodo(todo: Map<String, Todo>, k: String, size: String, now: Long) =
        if (size in SIZES && todo[k]?.let { it.live && it.d == 0L && it.z != size } == true) edit(todo, k, now) { it.copy(z = size) } else todo
    fun removeTodo(todo: Map<String, Todo>, k: String, now: Long) = if (todo[k]?.live == true) todo + (k to Todo(x = now)) else todo

    /** Open (or, with done, ticked-off) to-dos that mention all the words of `about`. */
    fun findTodos(todo: Map<String, Todo>, about: String, done: Boolean = false): List<TodoItem> {
        val w = Regex("[a-z0-9']+").findAll(about.lowercase()).map { it.value }
            .filter { it !in setOf("my", "the", "a", "an", "to", "off", "that", "i") }.toList()
        return if (w.isEmpty()) emptyList() else todos(todo).filter { t -> (t.d > 0) == done && w.all { it in t.t.lowercase() } }
    }

    /** (how many were ticked off since then, the XP they paid). */
    fun doneSince(todo: Map<String, Todo>, since: Long): Pair<Int, Int> {
        val got = todos(todo).filter { it.d > 0 && it.d >= since }
        return got.size to got.filter { it.p == 1 }.sumOf { SIZES[it.z]!! }
    }
}
