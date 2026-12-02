package com.boltbuddy.bolt

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** art_case.json is a buddy's pictures made by the PC's buddy_art.py (tests/make_art_case.py): the phone must read
 *  them the same, and pick sensible pictures for its poses. */
class ArtTest {
    private val case = JSONObject(javaClass.getResource("/art_case.json")!!.readText())
    private val json = case.getJSONObject("art")
    private val art = ArtCore.parse(json.toString())!!

    @Test fun readsWhatThePcMade() {
        assertEquals(json.getString("id"), art.id)
        assertEquals("ghosty", art.look["animal"])
        assertEquals("Ghosty", art.label)
        assertEquals(json.getJSONArray("frames").length(), art.count)
        assertEquals(52, art.w); assertEquals(68, art.h); assertEquals(2, art.scale)
        assertEquals(4, art.padX); assertEquals(7, art.padTop)
        val probes = case.getJSONArray("probes")
        assertTrue(probes.length() >= 20)
        for (k in 0 until probes.length()) {
            val p = probes.getJSONArray(k)
            val (x, y, i) = Triple(p.getInt(0), p.getInt(1), p.getInt(2))
            assertEquals("pixel $x,$y of frame $i", p.getLong(3).toInt(), art.argb(i)[y * art.w + x])
        }
    }

    private fun frame(p: ArtCore.Want) = art.frames[art.pick(p)]

    @Test fun picksTheClosestPose() {
        assertEquals(ArtCore.Want(), frame(ArtCore.Want(t = 57)).copy(t = -1))
        for (l in 0..3) assertEquals(l, frame(ArtCore.Want(legs = l, by = if (l % 2 == 0) 1 else 0)).legs)
        assertEquals(-2, frame(ArtCore.Want(legs = -2, by = 2)).legs)
        assertEquals(-2, frame(ArtCore.Want(legs = -2, by = 2, arms = "eat", snack = true)).legs)
        assertEquals("eat", frame(ArtCore.Want(legs = -2, by = 2, arms = "eat", snack = true)).arms)
        assertEquals(-1, frame(ArtCore.Want(legs = -1, arms = "flop", eyes = "x")).legs)
        assertEquals("happy", frame(ArtCore.Want(eyes = "happy", arms = "wave")).eyes)
        assertEquals("wave", frame(ArtCore.Want(eyes = "happy", arms = "wave")).arms)
        assertTrue(frame(ArtCore.Want(blink = true)).blink)
        assertTrue(frame(ArtCore.Want(mouth = true)).mouth)
        assertEquals(3, frame(ArtCore.Want(flame = 3, arms = "up", alert = true, flash = true)).flame)
        assertTrue(frame(ArtCore.Want(crack = true)).crack)
    }

    @Test fun flyingTakesTurns() {
        val a = art.pick(ArtCore.Want(flame = 2, arms = "up", t = 0))
        val b = art.pick(ArtCore.Want(flame = 2, arms = "up", t = 3))
        assertNotEquals(a, b)
        assertEquals(2, art.frames[a].flame); assertEquals(2, art.frames[b].flame)
        assertEquals(a, art.pick(ArtCore.Want(flame = 2, arms = "up", t = 6)))
    }

    @Test fun posesItNeverDrewStillGetSomething() {
        val f = frame(ArtCore.Want(arms = "glass", eyes = "nonsense", legs = 9, flame = 1, t = 1))
        assertEquals(1, f.flame)
        assertNotNull(frame(ArtCore.Want(arms = "mic", alert = true)))
    }

    @Test fun walkingFramesReallyDiffer() {
        val one = art.argb(art.pick(ArtCore.Want(legs = 0, by = 1)))
        val two = art.argb(art.pick(ArtCore.Want(legs = -2, by = 2)))
        assertTrue(!one.contentEquals(two))
        assertTrue(one.count { it != 0 } > 300)
        assertEquals(0, one[0])                                   // the corner is see-through
    }

    @Test fun rubbishIsRefused() {
        assertNull(ArtCore.parse(null as String?))
        assertNull(ArtCore.parse(""))
        assertNull(ArtCore.parse("{not json"))
        fun with(k: String, v: Any) = ArtCore.parse(JSONObject(json.toString()).put(k, v).toString())
        assertNull(with("v", 2))                                  // a newer format: wait for an update
        assertNull(with("id", "../../x"))
        assertNull(with("w", 100000))
        assertNull(with("px", "AAAA"))                             // damaged
        assertNull(with("pal", org.json.JSONArray(listOf("#00000000"))))   // indexes past the palette
        assertNotNull(with("label", "Ember"))
    }
}
