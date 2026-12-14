package com.boltbuddy.bolt

import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import java.util.concurrent.CopyOnWriteArrayList

/** Chat tabs and what he remembers about you, the same as the PC's chats.py. They live in the shared state (Sync.state),
 * so with sharing on your PC has them too. Main thread.
 *  - Tabs: "Chat" and "Watch" (what you say on your watch) are always there; + makes more. Each is its own conversation.
 *  - Memories: "remember that my dog is called Max", "what do you remember about me", "forget my dog". He also picks up
 *    lasting facts on his own after a few messages (Prefs.learnOnOwn). */
object Chats {
    private const val LEARN_EVERY = 3
    private val main by lazy { Handler(Looper.getMainLooper()) }
    private val listeners = CopyOnWriteArrayList<() -> Unit>()
    private var learnCount = 0
    private var learning = false

    private val REMEMBER = Regex("^(?:hey\\s+\\w+[,!]?\\s+)?(?:please\\s+)?(?:can you\\s+)?remember\\s+(?:that\\s+)?(.{3,})$", RegexOption.IGNORE_CASE)
    private val NOT_A_FACT = Regex("^(?:to\\b|this\\b|that\\b|it\\b|what\\b|the copied\\b|when\\b|where\\b|me\\b)|\\bas\\s+(?:my|the|a)\\b", RegexOption.IGNORE_CASE)
    private val FORGET = Regex("^(?:please\\s+)?forget\\s+(?:that\\s+|about\\s+|what i (?:said|told you) about\\s+)?(.{2,}?)\\W*$", RegexOption.IGNORE_CASE)
    private val RECALL = Regex("^(?:what\\s+do\\s+you\\s+(?:remember|know)(?:\\s+about\\s+me)?|what\\s+have\\s+you\\s+learned(?:\\s+about\\s+me)?" +
        "|show\\s+(?:me\\s+)?(?:your|my)\\s+memories|list\\s+(?:your\\s+)?memories)\\W*$", RegexOption.IGNORE_CASE)
    const val LEARNER = "You help a desktop pet remember its owner. From the chat below, list NEW lasting facts about the user that are " +
        "worth remembering for weeks: their name, people and pets in their life, likes and dislikes, hobbies, work or " +
        "school, important dates, where they live. Not passing moods, not what they asked for today, nothing about " +
        "the pet itself, nothing already known. Write each as a short third-person fact (\"Has a dog named Max\"). " +
        "Reply with only a JSON array of strings, [] if there's nothing new."

    fun listen(f: () -> Unit) { listeners.add(f) }
    fun unlisten(f: () -> Unit) { listeners.remove(f) }
    /** The tabs or memories changed (here, on the watch, or from another device). */
    fun changed() = main.post { listeners.forEach { try { it() } catch (_: Exception) {} } }

    private fun now() = System.currentTimeMillis()

    // ------------------------------------------------------------ tabs
    fun tabs() = SharedCore.tabs(Sync.state.chat)

    /** The open tab (on this phone's screens; the watch always uses "watch"). */
    var current: String
        get() = Prefs.chatTab.takeIf { k -> tabs().any { it.first == k } } ?: "main"
        set(v) { Prefs.chatTab = v; changed() }

    fun messages(tab: String) = SharedCore.messages(Sync.state.chat, tab)

    private fun edit(f: (Map<String, SharedCore.Tab>) -> Map<String, SharedCore.Tab>) {
        val s = Sync.state
        val c = f(s.chat)
        if (c != s.chat) { Sync.state = s.copy(chat = c); Sync.kick(); changed() }
    }

    fun add(tab: String, role: String, text: String) = edit { SharedCore.addMsg(it, tab, role, text, now()) }

    fun newTab(): String? {
        val n = 1 + tabs().count { it.second.startsWith("Chat") }
        val made = SharedCore.newTab(Sync.state.chat, "Chat $n", now()) ?: return null
        edit { made.first }
        Prefs.chatTab = made.second
        changed()
        return made.second
    }

    fun rename(tab: String, name: String) = edit { SharedCore.renameTab(it, tab, name, now()) }
    fun clear(tab: String) = edit { SharedCore.clearTab(it, tab, now()) }
    fun close(tab: String) = edit { SharedCore.closeTab(it, tab, now()) }

    /** The tab's conversation for the AI: (role, text), without commands or the 🎙/⌚ marks. */
    fun history(tab: String, max: Int = 20): List<Pair<String, String>> = messages(tab)
        .filterNot { it.r == "u" && it.t.startsWith("/") }.takeLast(max)
        .map { (if (it.r == "u") "user" else "assistant") to it.t.removePrefix("🎙 ").removePrefix("⌚ ") }

    // ------------------------------------------------------------ memories
    fun memories() = SharedCore.memories(Sync.state.mem)

    private fun editMem(f: (Map<String, SharedCore.Mem>) -> Map<String, SharedCore.Mem>?): Boolean {
        val s = Sync.state
        val m = f(s.mem) ?: return false
        if (m == s.mem) return false
        Sync.state = s.copy(mem = m); Sync.kick(); changed()
        return true
    }

    fun remember(text: String, source: String = "you") = editMem { SharedCore.remember(it, text, now(), source) }
    fun forget(id: String) = editMem { SharedCore.forget(it, id, now()) }
    fun forgetAll() = editMem { mem -> SharedCore.memories(mem).fold(mem) { acc, m -> SharedCore.forget(acc, m.id, now()) } }

    /** For his system prompt. */
    fun prompt(): String {
        val m = memories()
        return if (m.isEmpty()) "" else " Things you remember about the user (use them naturally when they fit, don't list them): " +
            m.takeLast(60).joinToString("; ") { it.t } + "."
    }

    /** "remember …", "forget …", "what do you remember": his answer, or null if it's none of those. */
    fun command(text: String): String? {
        val t = text.trim()
        if (RECALL.matches(t)) {
            val m = memories()
            if (m.isEmpty()) return "I don't remember anything about you yet. Tell me something! (\"remember that my dog is called Max\")"
            return "Here's what I remember:\n" + m.takeLast(25).joinToString("\n") { "• ${it.t}" } +
                if (m.size > 25) "\n…and more in Menu → Memories." else ""
        }
        REMEMBER.matchEntire(t)?.let { r ->
            val fact = r.groupValues[1].trim(' ', '.', '!')
            if (NOT_A_FACT.containsMatchIn(fact)) return@let
            return if (remember(fact)) "🧠 Got it, I'll remember that ${if (fact.startsWith("I ")) fact else fact.replaceFirstChar { it.lowercase() }}."
            else "🧠 I already knew that!"
        }
        FORGET.matchEntire(t)?.let { f ->
            val about = f.groupValues[1].trim()
            if (Regex("^(?:it|that|this)$", RegexOption.IGNORE_CASE).matches(about)) return null
            if (Regex("^(?:everything|all of it|all that)", RegexOption.IGNORE_CASE).containsMatchIn(about))
                return "To forget everything, go to Menu → Memories and tap Forget all."
            val hits = SharedCore.findMemories(Sync.state.mem, about)
            if (hits.isEmpty()) return null
            if (hits.size > 3) return "That matches ${hits.size} memories. Say a bit more, or tidy them up in Menu → Memories."
            hits.forEach { forget(it.id) }
            return "🧠 Forgotten: " + hits.joinToString("; ") { it.t }
        }
        return null
    }

    /** After every few of your messages, have the AI pick out anything worth remembering (in the background). */
    fun maybeLearn(tab: String) {
        if (!Prefs.learnOnOwn || learning) return
        val msgs = messages(tab)
        if (msgs.none { it.r == "u" && !it.t.startsWith("/") }) return
        if (++learnCount < LEARN_EVERY) return
        learnCount = 0
        val convo = msgs.takeLast(8).joinToString("\n") { (if (it.r == "u") "User: " else "Pet: ") + it.t.take(400) }
        val known = memories().takeLast(60).joinToString("\n") { "- ${it.t}" }.ifEmpty { "(nothing yet)" }
        learning = true
        Ai.ask(LEARNER, "Already known:\n$known\n\nChat:\n$convo", 0.2, onDone = { got ->
            learning = false
            facts(got).forEach { if (it.length in 3..SharedCore.MEM_LEN) remember(it, "auto") }
        }, onError = { learning = false })
    }

    /** The facts in the AI's answer (a JSON array, maybe with words around it). */
    fun facts(got: String): List<String> = try {
        val a = JSONArray(Regex("\\[.*]", RegexOption.DOT_MATCHES_ALL).find(got)?.value ?: "[]")
        (0 until a.length()).mapNotNull { a.opt(it) as? String }.take(5)
    } catch (_: Exception) { emptyList() }
}
