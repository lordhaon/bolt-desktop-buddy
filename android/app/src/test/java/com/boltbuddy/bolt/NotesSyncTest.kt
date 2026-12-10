package com.boltbuddy.bolt

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** notes_cases.json: random notes worked out by the PC's sync_core.py (android/tools/make_notes_cases.py). Same answers here. */
class NotesSyncTest {
    private val all = JSONObject(javaClass.getResource("/notes_cases.json")!!.readText())
    private val now = all.getLong("now")

    private fun state(notes: JSONObject) = SyncCore.parse(JSONObject().put("note", notes))

    private fun each(f: (JSONObject) -> Unit) {
        val a = all.getJSONArray("cases")
        assertTrue(a.length() > 50)
        for (i in 0 until a.length()) f(a.getJSONObject(i))
    }

    @Test fun mergesLikeThePc() = each { c ->
        val (out, _) = SyncCore.merge(state(c.getJSONObject("a")), state(c.getJSONObject("b")), now, c.getBoolean("win"))
        assertEquals(state(c.getJSONObject("out")).note, out.note)
        val list = c.getJSONArray("list").map { it as JSONObject }.map { NoteItem(it.getString("id"), it.getString("text"), it.getLong("c"), it.getLong("u")) }
        assertEquals(list, SyncCore.toNotes(out))
    }

    @Test fun stampsLikeThePc() = each { c ->
        val a = state(c.getJSONObject("a"))
        val local = c.getJSONArray("local").map { it as JSONObject }.map { NoteItem(it.getString("id"), it.getString("text"), it.getLong("c"), it.getLong("u")) }
        val s = SyncCore.stampNotes(a, SyncCore.withNoteIds(local, a), now)
        assertEquals(state(c.getJSONObject("stamped")).note, s.note)
    }

    @Test fun savesAndLoads() = each { c ->
        val a = state(c.getJSONObject("a"))
        assertEquals(a, SyncCore.parse(JSONObject(SyncCore.json(a).toString())))
    }

    @Test fun aDeletedIdIsNeverReused() {
        val s = SyncCore.State(note = mapOf("gone1" to SyncCore.Note("", 0, 0, x = 5)))
        val l = SyncCore.withNoteIds(listOf(NoteItem("gone1", "back from the dead?", 1, 1), NoteItem("", "new", 2, 2)), s)
        assertNotEquals("gone1", l[0].id)
        assertEquals(2, l.map { it.id }.toSet().size)
    }

    @Test fun olderDevicesChangeNothing() {
        val mine = SyncCore.State(note = mapOf("abcd1" to SyncCore.Note("call the plumber", 1, 2)))
        val (out, _) = SyncCore.merge(mine, SyncCore.parse(JSONObject("""{"rem":{},"prof":{}}""")), 10, true)
        assertEquals(mine.note, out.note)
    }

    @Test fun rubbishIsIgnored() {
        val s = SyncCore.parse(JSONObject("""{"note":{"a/b":{"t":"x","c":1,"u":1},"abcd":{"t":"","c":1,"u":1},"abce":{"t":"x","c":"no","u":1},"abcf":4}}"""))
        assertTrue(s.note.isEmpty())
        assertNull(SyncCore.parse(null).note["abcd"])
    }

    @Test fun titles() {
        assertEquals("Photosynthesis", NoteItem("a", "# **Photosynthesis**\n• plants", 0, 0).title)
        assertEquals("• plants", NoteItem("a", "Photosynthesis\n• plants", 0, 0).rest)
        assertEquals("a\nb", NoteItem.clean("  a  \r\nb\n\n"))
    }

    @Test fun addingALine() {
        assertEquals("Plumber\n• Tuesday\n• bring cash", NoteItem.added("Plumber\n• Tuesday", "bring cash"))
        assertEquals("Wifi is on the router\nin the hall", NoteItem.added("Wifi is on the router  ", " in the hall"))
        assertEquals("A\n• b\n• c", NoteItem.added("A\n• b", "• c"))
    }

    @Test fun phoneUnderstandsTheSameWords() {
        assertEquals(Parse.Note.Take("call the plumber"), Parse.note("take a note: call the plumber"))
        assertEquals(Parse.Note.Take("wifi is on the router"), Parse.note("jot this down: wifi is on the router"))
        assertEquals(Parse.Note.Write("photosynthesis"), Parse.note("make notes on photosynthesis"))
        assertEquals(Parse.Note.Write("the french revolution"), Parse.note("write me a note about the french revolution"))
        assertEquals(Parse.Note.Copied, Parse.note("make notes on what I copied"))
        assertEquals(Parse.Note.Copied, Parse.note("summarize my clipboard into a note"))
        assertEquals(Parse.Note.SaveThat, Parse.note("save that as a note"))
        assertEquals(Parse.Note.Open(""), Parse.note("show my notes"))
        assertEquals(Parse.Note.Open("wifi"), Parse.note("show my note about wifi"))
        assertEquals(Parse.Note.Pad, Parse.note("open my notepad"))
        assertEquals(Parse.Note.Pad, Parse.note("show me the note pad"))
        assertEquals(Parse.Note.Pad, Parse.note("notepad"))
        assertEquals(Parse.Note.AddTo("the plumber", "he's coming at 10"), Parse.note("add to my note about the plumber: he's coming at 10"))
        assertEquals(Parse.Note.AddTo("the plumber", "bring the ladder"), Parse.note("add bring the ladder to my note about the plumber"))
        assertEquals(Parse.Note.AddThis("router is in the hall"), Parse.note("add to this note: router is in the hall"))
        assertEquals(Parse.Note.AddThis("eggs"), Parse.note("add eggs to this note"))
        assertEquals(Parse.Note.Take("call mom"), Parse.note("add a note: call mom"))
        assertEquals(Parse.Note.Open("wifi"), Parse.note("show my note about wifi"))
        assertNull(Parse.note("add milk to my shopping list"))
        assertNull(Parse.note("remind me in 10 minutes to stretch"))
        assertNull(Parse.note("what's the weather"))
        val ns = listOf(NoteItem("a", "Wifi\npassword on the router", 0, 2), NoteItem("b", "Plumber Tuesday", 0, 1))
        assertEquals(listOf("a"), Parse.findNotes("the wifi", ns).map { it.id })
        assertEquals(2, Parse.findNotes("", ns).size)
    }
}
