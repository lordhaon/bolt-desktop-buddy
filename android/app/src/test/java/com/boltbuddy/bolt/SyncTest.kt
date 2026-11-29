package com.boltbuddy.bolt

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** sync_cases.json holds random cases worked out by the PC's sync_core.py: the phone must come to the same answers. */
class SyncTest {
    private val all = JSONObject(javaClass.getResource("/sync_cases.json")!!.readText())
    private val now = all.getLong("now")

    private fun each(f: (JSONObject, SyncCore.State) -> Unit) {
        val a = all.getJSONArray("cases")
        assertTrue(a.length() > 50)
        for (i in 0 until a.length()) f(a.getJSONObject(i), SyncCore.parse(a.getJSONObject(i).getJSONObject("a")))
    }

    @Test fun mergesLikeThePc() = each { c, a ->
        val (out, show) = SyncCore.merge(a, SyncCore.parse(c.getJSONObject("b")), now, c.getBoolean("win"))
        assertEquals(SyncCore.parse(c.getJSONObject("out")), out)
        assertEquals(c.getJSONArray("show").map { it as String }, show.map { it.t }.sorted())
        val p = Pet.State().apply { take(out.pet) }
        assertEquals(c.getJSONArray("status").map { it as Int }, listOf(p.level, p.xp, p.need(), p.coins))
    }

    @Test fun notesChangesLikeThePc() = each { c, a ->
        val rem = c.getJSONArray("rem").map { it as JSONObject }
            .map { Reminder(it.getLong("d"), it.getString("t"), it.getString("r").ifEmpty { null }, it.getString("id")) }
        val p = c.getJSONObject("prof")
        val s = SyncCore.stampProfile(SyncCore.stampReminders(a, SyncCore.withIds(rem, a), now), p.keySet().associateWith { p.get(it) }, now)
        assertEquals(SyncCore.parse(c.getJSONObject("stamped")), s)
    }

    @Test fun savesAndLoads() = each { _, a -> assertEquals(a, SyncCore.parse(JSONObject(SyncCore.json(a).toString()))) }

    @Test fun idsAreUniqueAndKept() {
        val l = SyncCore.withIds(listOf(Reminder(1, "a"), Reminder(2, "b", null, "abcd1"), Reminder(3, "c", null, "abcd1")))
        assertEquals("abcd1", l[1].id)
        assertEquals(3, l.map { it.id }.toSet().size)
        assertTrue(l.all { it.id.length >= 4 })
        val gone = SyncCore.State(mapOf("abcd1" to SyncCore.Rem(0, "", "", 5)))          // finished: the id isn't used again
        assertTrue(SyncCore.withIds(listOf(l[1]), gone)[0].id != "abcd1")
    }

    @Test fun rubbishIsIgnored() {
        assertEquals(SyncCore.State(), SyncCore.parse(null))
        assertEquals(SyncCore.State(), SyncCore.parse(JSONObject("""{"rem":{"a/b":{"d":1,"t":"x"},"abcd":{"d":"x","t":"y"},"abce":4},"prof":{"theme":{"v":"evil","u":1},"key":{"v":"x","u":2}}}""")))
    }
}
