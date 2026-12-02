package com.boltbuddy.bolt

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class FxTest {
    private val all = Fx.parse(listOf(File("../../effects/effects.json"), File("../effects/effects.json")).first { it.exists() }.readText())

    @Test fun sameOnesAsThePc() {
        assertEquals(Fx.WHERE.keys, all.keys)
        for (i in all.values) assertTrue(i.name, File(listOf("../../effects", "../effects").first { File(it).exists() }, "${i.name}.png").exists())
    }

    @Test fun frames() {
        val poof = all.getValue("poof")
        assertEquals(0, Fx.frameAt(poof, 0.0)); assertEquals(poof.n - 1, Fx.frameAt(poof, (poof.n - 1.0) / poof.fps))
        assertNull(Fx.frameAt(poof, 10.0)); assertNull(Fx.frameAt(poof, 10.0, until = 20.0))   // a one-off doesn't go round
        val hearts = all.getValue("hearts")
        assertEquals(0, Fx.frameAt(hearts, hearts.n.toDouble() / hearts.fps, until = 30.0))
        assertNull(Fx.frameAt(hearts, 3.0, until = 2.0))
    }

    @Test fun bad() {
        assertEquals(setOf("ok"), Fx.parse("""{"ok":{"w":4,"h":4,"n":2},"big":{"w":99999,"h":4,"n":2},"none":{"w":4,"h":4,"n":0},"x":7}""").keys)
    }

    @Test fun overHisHead() {
        val p = Fx.Playing(all.getValue("hearts"), 0, null)
        val s = 9f
        val px = Fx.pixel(s, Robot.GRID_H)
        val b = Fx.box(p, 100f, 0f, s, Robot.PAD_TOP, Robot.GRID_H)
        assertEquals(100f - p.info.ox * px, b[0], 0.01f)
        assertEquals(p.info.w * px, b[2] - b[0], 0.01f)
        assertTrue(b[1] < Robot.PAD_TOP * s)                       // it starts above his head
    }
}
