package com.boltbuddy.bolt

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Chat tabs, memories, skills' data and the host (SharedCore), the same rules as the PC's sync_core.py (tests/chats_unit.py). */
class SharedTest {
    private fun rt(s: SyncCore.State) = SyncCore.parse(JSONObject(SyncCore.json(s).toString()))
    private fun texts(s: SyncCore.State, tab: String) = SharedCore.messages(s.chat, tab).map { it.t }

    @Test fun fixedTabsAlwaysThere() = assertEquals(listOf("main" to "Chat", "watch" to "Watch"), SharedCore.tabs(emptyMap()))

    @Test fun messagesKeepOrderWithTheSameClock() {
        var c = SharedCore.addMsg(emptyMap(), "main", "u", "hi", 1000)
        c = SharedCore.addMsg(c, "main", "a", "hello!", 1000)
        assertEquals(listOf("hi", "hello!"), SharedCore.messages(c, "main").map { it.t })
    }

    @Test fun bothDevicesMessagesAreKept() {
        val (c0, k) = SharedCore.newTab(emptyMap(), "Homework", 2000)!!
        val a = SyncCore.State(chat = c0)
        val b = rt(a).let { it.copy(chat = SharedCore.addMsg(it.chat, k, "u", "from the phone", 3000)) }
        val a2 = a.copy(chat = SharedCore.addMsg(a.chat, k, "u", "from the PC", 3001))
        val (m, _) = SyncCore.merge(a2, rt(b), 4000, theirsWin = false)
        assertEquals(listOf("from the PC", "from the phone"), texts(m, k).sorted())
    }

    @Test fun closedStaysClosedAndClearedStaysCleared() {
        val (c0, k) = SharedCore.newTab(SharedCore.addMsg(emptyMap(), "main", "u", "old", 1000), "X", 1000)
            .let { it!!.first to it.second }
        val a = SyncCore.State(chat = SharedCore.addMsg(c0, k, "u", "x", 1500))
        val closed = a.copy(chat = SharedCore.clearTab(SharedCore.closeTab(a.chat, k, 2000), "main", 2000))
        val (m, _) = SyncCore.merge(rt(closed), rt(a), 3000, theirsWin = true)
        assertFalse(SharedCore.tabs(m.chat).any { it.first == k })
        assertEquals(emptyList<String>(), texts(m, "main"))
        assertEquals(closed.chat, SharedCore.closeTab(closed.chat, "main", 2500).let { closed.chat })   // closing Chat only clears it
        assertTrue(SharedCore.tabs(SharedCore.closeTab(closed.chat, "main", 2500)).any { it.first == "main" })
    }

    @Test fun onlyTheNewestMessages() {
        var c: Map<String, SharedCore.Tab> = emptyMap()
        repeat(SharedCore.MSGS_PER_TAB + 25) { c = SharedCore.addMsg(c, "main", "u", "m$it", 10_000L + it) }
        assertEquals(SharedCore.MSGS_PER_TAB, SharedCore.messages(c, "main").size)
        assertEquals("m${SharedCore.MSGS_PER_TAB + 24}", SharedCore.messages(c, "main").last().t)
    }

    @Test fun renameComesAcross() {
        val a = SyncCore.State(chat = SharedCore.withFixed(emptyMap()))
        val b = a.copy(chat = SharedCore.renameTab(a.chat, "main", "Everyday", 5000))
        assertEquals("Everyday", SharedCore.tabs(SyncCore.merge(a, rt(b), 6000, false).first.chat).first().second)
    }

    @Test fun memories() {
        val m1 = SharedCore.remember(emptyMap(), "my dog is called Max", 1000)!!
        assertNull(SharedCore.remember(m1, "My dog is called Max.", 1001))
        val m2 = SharedCore.remember(m1, "Likes pizza", 1002, "auto")!!
        val b = rt(SyncCore.State(mem = m2))
        assertEquals(listOf("you", "auto"), SharedCore.memories(b.mem).map { it.s })
        val gone = SharedCore.forget(b.mem, SharedCore.findMemories(b.mem, "pizza").single().id, 2000)
        val (m, _) = SyncCore.merge(SyncCore.State(mem = m2), rt(SyncCore.State(mem = gone)), 3000, false)
        assertEquals(listOf("my dog is called Max"), SharedCore.memories(m.mem).map { it.t })
    }

    @Test fun skillDataAndHost() {
        val a = SyncCore.parse(JSONObject("""{"kv": {"lists": {"v": {"shopping": ["milk"]}, "u": 1000}, "scripts": {"v": {"x": 1}, "u": 1}},
            "host": {"v": "pc_1234", "u": 5}}"""))
        assertEquals(listOf("lists"), a.kv.keys.toList())
        assertEquals("pc_1234", a.host?.v)
        val b = a.copy(kv = a.kv + ("lists" to SharedCore.Kv("""{"shopping":["milk","eggs"]}""", 2000)), host = SharedCore.Host("phone_99", 6))
        val (m, _) = SyncCore.merge(a, rt(b), 3000, false)
        assertEquals(listOf("milk", "eggs"), JSONObject(m.kv["lists"]!!.v).getJSONArray("shopping").let { j -> (0 until j.length()).map { j.getString(it) } })
        assertEquals("phone_99", m.host?.v)
        val older = SyncCore.parse(JSONObject("""{"rem": {}, "prof": {}}"""))      // an older device knows none of it
        assertEquals(m.host, SyncCore.merge(m, older, 4000, true).first.host)
    }

    /** A state the way the PC writes it (sync_core.py), and the phone answering as the host. */
    @Test fun answersThePcAsHost() {
        val pc = JSONObject("""{"rem": {}, "prof": {}, "note": {}, "pet": {},
            "chat": {"main": {"n": "Chat", "u": 0, "c": 0, "k": 0, "m": {"aaaa1111": {"r": "u", "t": "typed on the PC", "at": 5000}}},
                     "watch": {"n": "Watch", "u": 0, "c": 0, "k": 0, "m": {}}},
            "mem": {"bbbb2222": {"t": "Plays the piano", "c": 1, "u": 1, "s": "auto"}}, "kv": {}, "host": {"v": "phone_99", "u": 7}}""")
        val mine = SyncCore.State(chat = SharedCore.addMsg(emptyMap(), "main", "u", "typed on the phone", 6000))
        val (s, reply, _) = SyncCore.answer(mine, JSONObject().put("rev", "").put("state", pc), 7000)
        assertEquals(listOf("typed on the PC", "typed on the phone"), texts(s, "main"))
        assertEquals("phone_99", s.host?.v)
        assertNotNull(reply.optJSONObject("state"))
        val again = SyncCore.answer(s, JSONObject().put("rev", reply.getString("rev")), 8000).second
        assertFalse("nothing changed: no state sent back", again.has("state"))
        assertEquals(SyncCore.parse(reply.getJSONObject("state")), s)
    }

    @Test fun todosPayOnceBySize() {
        val (t0, k) = SharedCore.addTodo(emptyMap(), "  Edit   the video. ", 1000, "big")!!
        assertEquals("Edit the video", SharedCore.todos(t0).single().t)
        assertNull(SharedCore.addTodo(t0, "edit the VIDEO", 1001))
        assertEquals(0, SharedCore.tickTodo(t0, k, 1000 + SharedCore.TODO_MIN_AGE - 1).second)
        val (t1, xp) = SharedCore.tickTodo(t0, k, 1000 + SharedCore.TODO_MIN_AGE)
        assertEquals(35, xp)
        val t2 = SharedCore.untickTodo(t1, k, 1_000_000)
        assertEquals(0, SharedCore.tickTodo(t2, k, 1_000_001).second)
        // a later change from a device that never paid keeps the paid mark
        val other = SharedCore.sizeTodo(rt(SyncCore.State(todo = t0)).todo, k, "huge", 5_000_000)
        val (m, _) = SyncCore.merge(SyncCore.State(todo = t2), rt(SyncCore.State(todo = other)), 6_000_000, false)
        assertEquals("huge", m.todo[k]!!.z)
        assertEquals(1, m.todo[k]!!.p)
        assertEquals(0, SharedCore.tickTodo(m.todo, k, 7_000_000).second)
        val gone = SharedCore.removeTodo(other, k, 8_000_000)
        assertTrue(SharedCore.todos(SyncCore.merge(m, rt(SyncCore.State(todo = gone)), 8_000_001, false).first.todo).isEmpty())
    }

    @Test fun todoListOrderAndToday() {
        var t: Map<String, SharedCore.Todo> = emptyMap()
        val ids = listOf("water the plants", "call the plumber", "buy a phone case").mapIndexed { i, s ->
            SharedCore.addTodo(t, s, i + 1L)!!.also { t = it.first }.second }
        t = SharedCore.tickTodo(t, ids[0], SharedCore.TODO_MIN_AGE + 10).first
        t = SharedCore.tickTodo(t, ids[2], SharedCore.TODO_MIN_AGE + 20).first
        assertEquals(listOf(ids[1], ids[2], ids[0]), SharedCore.todos(t).map { it.id })
        assertEquals(listOf(ids[1]), SharedCore.findTodos(t, "the plumber").map { it.id })
        assertEquals(2 to 40, SharedCore.doneSince(t, 0))
        val tidy = SharedCore.dropOldTodos(t, SharedCore.TODO_MIN_AGE + 20 + SharedCore.DONE_SHOWN + 1)
        assertEquals(listOf(ids[1]), SharedCore.todos(tidy).map { it.id })
    }

    /** A to-do the way the PC writes it (sync_core.py). */
    @Test fun readsThePcsTodos() {
        val pc = JSONObject("""{"rem": {}, "prof": {}, "todo": {"abcd1234": {"t": "edit the video", "z": "big", "c": 1, "u": 2, "d": 0, "p": 0},
            "abcd5678": {"x": 5}, "BAD!": {"t": "x", "c": 1, "u": 1}}}""")
        val s = SyncCore.parse(pc)
        assertEquals(listOf("edit the video"), SharedCore.todos(s.todo).map { it.t })
        assertEquals(setOf("abcd1234", "abcd5678"), s.todo.keys)
        assertEquals(s, rt(s))
    }
}
