package com.boltbuddy.bolt

import android.os.Handler
import android.os.Looper
import java.util.Calendar
import java.util.concurrent.CopyOnWriteArrayList

/** To-dos that level him up, the same as the PC's todos.py. They live in the shared state (Sync.state), and their XP goes
 * into the shared pet, so your PC has both. Main thread.
 *   ⚡ quick +10    🔧 normal +20    💪 big +35    🏔️ huge +70
 * A to-do pays once, and only if it was on the list a couple of minutes first. Say "add a big to-do: edit the video",
 * "I did call the plumber", "what's on my to-do list", or use Menu → To-dos. */
object Todos {
    private val main by lazy { Handler(Looper.getMainLooper()) }
    private val listeners = CopyOnWriteArrayList<() -> Unit>()

    private val SIZE_WORDS = mapOf("quick" to "quick", "small" to "quick", "little" to "quick", "easy" to "quick", "normal" to "normal",
        "medium" to "normal", "big" to "big", "large" to "big", "hard" to "big", "huge" to "huge", "giant" to "huge", "massive" to "huge")
    private const val SIZE = "(quick|small|little|easy|normal|medium|big|large|hard|huge|giant|massive)"
    private const val LIST = "(?:to-?\\s?do|todo|task)s?(?:\\s+list)?"
    private val I = setOf(RegexOption.IGNORE_CASE)
    private val ADD_SIZED = Regex("^(?:please\\s+)?add\\s+(?:a|an)\\s+(?:$SIZE\\s+)?(?:to-?\\s?do|todo|task)\\s*[:,-]?\\s+(.{2,}?)\\W*$", I)
    private val ADD_TO = Regex("^(?:please\\s+)?(?:add|put)\\s+(.{2,}?)\\s+(?:to|on)\\s+(?:my\\s+|the\\s+)?$LIST" +
        "(?:\\s+as\\s+(?:a\\s+|an\\s+)?$SIZE(?:\\s+one|\\s+task|\\s+to-?do)?)?\\W*$", I)
    private val DONE = Regex("^(?:i\\s+(?:just\\s+)?(?:did|finished|completed|done)|(?:i'?m\\s+)?(?:all\\s+)?done\\s+(?:with\\s+)?|finished\\s+|completed\\s+" +
        "|(?:tick|check|cross)\\s+off\\s+|(?:tick|check|cross)\\s+|mark\\s+)\\s*(.{2,}?)(?:\\s+(?:as\\s+)?done|\\s+off(?:\\s+(?:my\\s+|the\\s+)?$LIST)?)?\\W*$", I)
    private val REMOVE = Regex("^(?:please\\s+)?(?:remove|delete|take)\\s+(.{2,}?)\\s+(?:off|from)\\s+(?:my\\s+|the\\s+)?$LIST\\W*$", I)
    private val SHOW = Regex("^(?:what'?s|what\\s+is|read|show|tell\\s+me|list)\\s+(?:on\\s+)?(?:me\\s+)?(?:my|the)\\s+$LIST\\W*$" +
        "|^(?:my\\s+)?$LIST\\W*$|^what\\s+(?:do\\s+i|should\\s+i|have\\s+i\\s+got\\s+to)\\s+(?:need\\s+to\\s+)?do(?:\\s+today)?\\W*$", I)
    private val CLEAR = Regex("^(?:clear|empty|delete|erase)\\s+(?:my\\s+|the\\s+)?$LIST\\W*$", I)
    private val LEVEL = Regex("^what\\s+level\\s+(?:am\\s+i|are\\s+you|are\\s+we)(?:\\s+on)?\\W*$|^how\\s+much\\s+xp\\b.*$", I)
    private val CHEERS = listOf("Nice work!", "Boom, done!", "Look at you go!", "Another one down!", "That's how it's done!")

    fun listen(f: () -> Unit) { listeners.add(f) }
    fun unlisten(f: () -> Unit) { listeners.remove(f) }
    /** The to-dos changed (here or from another device). */
    fun changed() = main.post { listeners.forEach { try { it() } catch (_: Exception) {} } }

    private fun now() = System.currentTimeMillis()
    fun todayStart(): Long = Calendar.getInstance().apply {
        set(Calendar.HOUR_OF_DAY, 0); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
    }.timeInMillis
    fun sizeLine(z: String) = "${SharedCore.SIZE_ICONS[z]} $z +${SharedCore.SIZES[z]} XP"

    fun all() = SharedCore.todos(Sync.state.todo)
    fun open() = all().filter { it.d == 0L }
    fun today() = SharedCore.doneSince(Sync.state.todo, todayStart())

    private fun edit(f: (Map<String, SharedCore.Todo>) -> Map<String, SharedCore.Todo>): Boolean {
        val s = Sync.state
        val t = f(s.todo)
        if (t == s.todo) return false
        Sync.state = s.copy(todo = t); Sync.kick(); changed()
        return true
    }

    fun add(text: String, size: String = "normal"): Boolean {
        val made = SharedCore.addTodo(Sync.state.todo, text, now(), size) ?: return false
        return edit { made.first }
    }

    fun untick(id: String) = edit { SharedCore.untickTodo(it, id, now()) }
    fun resize(id: String, size: String) = edit { SharedCore.sizeTodo(it, id, size, now()) }
    fun remove(id: String) = edit { SharedCore.removeTodo(it, id, now()) }

    /** Tick one off: its XP into the shared pet, and a cheer. Returns what he says ("" if it's gone or already done). */
    fun tick(id: String): String {
        val t = all().firstOrNull { it.id == id }?.takeIf { it.d == 0L } ?: return ""
        val (todo, xp) = SharedCore.tickTodo(Sync.state.todo, id, now())
        edit { todo }
        val svc = BoltService.instance
        svc?.effect("sparkle")
        if (xp > 0) {
            Pet.earn { addXp(xp) }
            svc?.spawn("sparks", if (xp < 35) 10 else 18)
            if (xp >= 35) svc?.effect("confetti")
            val p = Pet.now()
            return "✅ ${t.t}. ${SharedCore.SIZE_ICONS[t.z]} +$xp XP! ${CHEERS.random()} (level ${p.level}: ${p.xp}/${p.need()})"
        }
        return if (t.p == 1) "✅ ${t.t}, done again. (It already paid its XP.)"
        else "✅ ${t.t}, done! No XP for ones added just now, though: they're for doing, not typing."
    }

    /** To-do phrases: his answer, or null if it isn't one (or "I did …" matches no to-do). */
    fun command(text: String): String? {
        val t = text.trim()
        ADD_SIZED.matchEntire(t)?.let { return addSaid(it.groupValues[2], SIZE_WORDS[it.groupValues[1].lowercase()] ?: "normal") }
        ADD_TO.matchEntire(t)?.let { return addSaid(it.groupValues[1], SIZE_WORDS[it.groupValues[2].lowercase()] ?: "normal") }
        if (SHOW.matches(t)) {
            val (n, xp) = today()
            val open = open()
            if (open.isEmpty()) return (if (n > 0) "🎉 Nothing left to do! You ticked off $n today for +$xp XP."
                else "Your to-do list is empty. Say \"add call the plumber to my to-do list\".")
            return "✅ Your to-dos:\n" + open.take(20).joinToString("\n") { "• ${SharedCore.SIZE_ICONS[it.z]} ${it.t}" } +
                (if (open.size > 20) "\n…and ${open.size - 20} more in Menu → To-dos." else "") +
                (if (n > 0) "\nDone today: $n (+$xp XP)." else "")
        }
        if (CLEAR.matches(t)) return "Tick them off or remove them in Menu → To-dos."
        if (LEVEL.matches(t)) {
            val p = Pet.now()
            val xp = today().second
            return "⭐ Level ${p.level}: ${p.xp}/${p.need()} XP to the next one, and ${p.coins} coins." +
                if (xp > 0) " Today's to-dos gave $xp XP." else " Tick off a to-do to earn more!"
        }
        REMOVE.matchEntire(t)?.let { m ->
            val hits = SharedCore.findTodos(Sync.state.todo, m.groupValues[1])
            if (hits.isEmpty()) return "\"${m.groupValues[1]}\" isn't on your to-do list."
            if (hits.size > 1) return "That matches " + hits.take(4).joinToString(", ") { "\"${it.t}\"" } + ". Which one?"
            remove(hits[0].id)
            return "🗑️ Took \"${hits[0].t}\" off your to-do list."
        }
        DONE.matchEntire(t)?.let { m ->
            val about = m.groupValues[1].trim().replace(Regex("^(?:with|the|my)\\s+", RegexOption.IGNORE_CASE), "")
            val hits = SharedCore.findTodos(Sync.state.todo, about)
            if (hits.size == 1) return tick(hits[0].id)
            if (hits.size > 1) return "Which one? " + hits.take(4).joinToString(", ") { "\"${it.t}\"" } + "."
        }
        return null
    }

    private fun addSaid(what: String, size: String): String {
        val w = what.trim(' ', '.', '!', '"', '\'')
        return if (add(w, size)) "📝 Added \"$w\" to your to-dos (${sizeLine(size)}). Tick it off when it's done!"
        else "\"$w\" is already on your to-do list."
    }
}
