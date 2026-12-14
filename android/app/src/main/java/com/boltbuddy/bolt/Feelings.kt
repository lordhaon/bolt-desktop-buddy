package com.boltbuddy.bolt

/** How Bolt feels, for his face (Faces.kt): gentle moods only, never extreme. The PC picks the same moods (feelings.py),
 * from the time and what's happening; here his food, energy and fun count too (Pet).
 *   happy    after you feed, pat or play with him, or he does a trick
 *   curious  just after something new turns up (a notification, a reminder)
 *   grumpy   for a bit after a crash, or when he's very hungry
 *   sad      hungry, or bored and missing you
 *   sleepy   low on energy, or late at night
 *   content  the rest of the time */
object Feelings {
    const val HAPPY_MS = 45_000L
    const val CURIOUS_MS = 10_000L
    const val GRUMPY_MS = 15_000L

    @Volatile private var happyUntil = 0L
    @Volatile private var curiousUntil = 0L
    @Volatile private var grumpyUntil = 0L

    /** Something happened that changes his mood for a little while. */
    fun happened(what: String, now: Long = System.currentTimeMillis()) {
        when (what) {
            "patted", "eat", "wave", "trick", "chase", "play", "talk" -> { happyUntil = now + HAPPY_MS; grumpyUntil = 0L }
            "alert" -> curiousUntil = now + CURIOUS_MS
            "crash" -> { grumpyUntil = now + GRUMPY_MS; happyUntil = 0L }
        }
    }

    /** No Android in here, so it's tested on its own (FeelingsTest). */
    fun pick(now: Long, hour: Int, full: Float, energy: Float, happy: Float, napping: Boolean,
             happyUntil: Long = 0L, curiousUntil: Long = 0L, grumpyUntil: Long = 0L): String = when {
        napping -> "sleepy"
        now < grumpyUntil -> "grumpy"
        now < curiousUntil -> "curious"
        now < happyUntil -> "happy"
        full < 12f -> "grumpy"                      // very hungry: a bit grumpy, never more
        full < 30f || happy < 25f -> "sad"
        energy < 25f || hour >= 23 || hour < 6 -> "sleepy"
        happy > 80f && full > 60f -> "happy"
        else -> Faces.CONTENT
    }

    fun now(): String {
        val s = Pet.now()
        val now = System.currentTimeMillis()
        val hour = java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY)
        return pick(now, hour, s.full, s.energy, s.happy, s.napping, happyUntil, curiousUntil, grumpyUntil)
    }
}
