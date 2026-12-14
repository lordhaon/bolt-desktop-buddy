package com.boltbuddy.bolt

import org.junit.Assert.assertEquals
import org.junit.Test

class FeelingsTest {
    private val noon = 12
    private fun pick(full: Float = 70f, energy: Float = 70f, happy: Float = 60f, napping: Boolean = false, hour: Int = noon,
                     happyUntil: Long = 0L, curiousUntil: Long = 0L, grumpyUntil: Long = 0L) =
        Feelings.pick(1_000L, hour, full, energy, happy, napping, happyUntil, curiousUntil, grumpyUntil)

    @Test fun usuallyContent() = assertEquals("content", pick())
    @Test fun wellLookedAfterIsHappy() = assertEquals("happy", pick(full = 80f, happy = 90f))
    @Test fun hungryIsSadThenGrumpy() { assertEquals("sad", pick(full = 25f)); assertEquals("grumpy", pick(full = 5f)) }
    @Test fun boredIsSad() = assertEquals("sad", pick(happy = 10f))
    @Test fun tiredOrLateIsSleepy() { assertEquals("sleepy", pick(energy = 10f)); assertEquals("sleepy", pick(hour = 1)) }
    @Test fun nappingIsSleepy() = assertEquals("sleepy", pick(full = 5f, napping = true))
    @Test fun momentsWin() {
        assertEquals("happy", pick(full = 25f, happyUntil = 2_000L))
        assertEquals("curious", pick(happyUntil = 2_000L, curiousUntil = 2_000L))
        assertEquals("grumpy", pick(curiousUntil = 2_000L, grumpyUntil = 2_000L))
        assertEquals("content", pick(happyUntil = 500L))                 // it wore off
    }
    @Test fun everyFeelHasAFace() {
        for (f in listOf(pick(), pick(full = 80f, happy = 90f), pick(full = 25f), pick(full = 5f), pick(energy = 10f), pick(curiousUntil = 2_000L)))
            assert(f in Faces.FEELS) { f }
    }
}
