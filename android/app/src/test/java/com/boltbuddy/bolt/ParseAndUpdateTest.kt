package com.boltbuddy.bolt

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale

/** The same reminder phrases the PC is tested with, and the updater's version and release parsing. */
class ParseAndUpdateTest {
    private val now = Calendar.getInstance().apply { clear(); set(2026, Calendar.NOVEMBER, 28, 15, 3) }.timeInMillis
    private fun day(ms: Long?) = ms?.let { SimpleDateFormat("dd HH:mm", Locale.US).format(Date(it)) }
    private val bad = ArrayList<String>()

    private fun check(t: String, want: String?, what: String? = null, repeat: String? = null) {
        val r = Parse.reminder(t, now)
        val got = when (r) { null -> null; Parse.Rem.NoTime -> "unparsed"; is Parse.Rem.Ok -> day(r.due) }
        if (got != want || (r is Parse.Rem.Ok && ((what != null && r.what != what) || r.repeat != repeat))) bad.add("$t -> $got $r, wanted $want $what")
    }

    @Test fun reminders() {
        val k = "Wake my children"
        for (t in listOf("330", "3.30", "3 30", "3-30", "3:30", "330 pm", "3.30 pm", "3.30 p.m.", "3 30 PM", "3-30 pm", "3:30 p.m.", "3:30pm",
            "half past three", "half past 3", "three thirty", "three thirty pm", "3:30 in the afternoon", "3.30 this afternoon", "1530", "15:30", "15.30")) {
            check("Remind me at $t to wake my children.", "28 15:30", k)
            check("Remind me to wake my children at $t.", "28 15:30", k)
            check("Set an alarm at $t.", "28 15:30", Parse.NO_TEXT)
            if ("half" !in t && "three" !in t) check("Set an alarm for $t.", "28 15:30", Parse.NO_TEXT)
        }
        check("Set an alarm for 5 p.m.", "28 17:00", Parse.NO_TEXT)
        check("Set an alarm for 7", "28 19:00", Parse.NO_TEXT)
        check("remind me at 4 o'clock to eat", "28 16:00", "Eat")
        check("remind me at quarter to four to eat", "28 15:45", "Eat")
        check("remind me at quarter to one to eat", "29 00:45", "Eat")
        check("remind me at quarter past 4 to eat", "28 16:15", "Eat")
        check("remind me at seven to eat", "28 19:00", "Eat")
        check("remind me tonight at 8 to eat", "28 20:00", "Eat")
        check("remind me at 8 tonight to eat", "28 20:00", "Eat")
        check("remind me tomorrow at 7.15 am to eat", "29 07:15", "Eat")
        check("remind me tomorrow at 715 in the morning to eat", "29 07:15", "Eat")
        check("remind me every day at 9.30 am to take my meds", "29 09:30", "Take my meds", "daily")
        check("remind me every monday at 6 p.m. to take out the bins", "30 18:00", "Take out the bins", "weekly:0")
        check("remind me in 10 minutes to stretch", "28 15:13", "Stretch")
        check("remind me in 1.5 hours to stretch", "28 16:33", "Stretch")
        check("set a reminder for half an hour", "28 15:33")
        check("set an alarm for 10 minutes", "28 15:13")
        check("set a reminder for 1.50 hours", "28 16:33")
        check("remind me to call mom at 5pm", "28 17:00", "Call mom")
        check("remind me at 5pm to pay 3.30 to sam", "28 17:00", "Pay 3.30 to sam")
        check("remind me at 5pm to meet at 330 main street", "28 17:00", "Meet at 330 main street")
        check("remind me in 20 minutes to dial 1130", "28 15:23", "Dial 1130")
        check("remind me at noon to eat", "29 12:00", "Eat")
        check("remind me to call mom", "unparsed")
        check("what time is it", null)
        check("tell me a joke", null)
        check("at 3:30 pm what happens", null)
        assertEquals("", bad.joinToString("\n"))
    }

    @Test fun timeAnswers() {
        for ((t, want) in listOf("3:30 pm" to "28 15:30", "3.30 pm." to "28 15:30", "330" to "28 15:30", "at 330" to "28 15:30",
            "at 3:30" to "28 15:30", "in ten minutes" to "28 15:13", "20 minutes" to "28 15:23", "tomorrow at 9" to "29 09:00",
            "tomorrow at 9 am" to "29 09:00", "five" to "28 17:00", "five pm" to "28 17:00", "half past four" to "28 16:30",
            "um, 4 o'clock" to "28 16:00", "noon" to "29 12:00", "for 5 pm" to "28 17:00", "tell me a joke" to null,
            "what's 5 plus 5" to null, "open spotify" to null, "I have 2 cats" to null, "how are you" to null,
            "5 pm is a nice time for tea" to null)) assertEquals(t, want, day(Parse.timeAnswer(t, now)))
        assertEquals("Wake my children", Parse.reminderSubject("Remind me to wake my children."))
        assertEquals(Parse.NO_TEXT, Parse.reminderSubject("set an alarm"))
        assertEquals("The dentist", Parse.reminderSubject("remind me about the dentist"))
    }

    @Test fun versions() {
        assertTrue(Updater.newer("1.3.0", "1.2.9"))
        assertTrue(Updater.newer("v1.10.0", "1.9.9"))
        assertTrue(Updater.newer("1.3.0", "1.0"))
        assertFalse(Updater.newer("1.3.0", "1.3.0"))
        assertFalse(Updater.newer("1.3", "1.3.0"))
        assertFalse(Updater.newer("1.2.0", "1.3.0"))
        assertEquals("- New robots\n- Fixes", Updater.shortNotes("Intro\n\n## What's new\n- **New robots**\n- Fixes\n\n## Install\nstuff"))
    }

    @Test fun releases() {
        val asset = BuildConfig.UPDATE_ASSET        // Bolt.apk, or BoltAssist.apk for the display app
        val dl = "https://github.com/lordhaon/bolt-desktop-buddy/releases/download/v1.3.0/$asset"
        fun rel(url: String = dl, extra: String = "", name: String = asset) =
            """{"tag_name":"v1.3.0","body":"hi"$extra,"assets":[{"name":"BoltSetup.exe","browser_download_url":"x","size":1},
               {"name":"$name","browser_download_url":"$url","size":42,"digest":"sha256:ABC"}]}"""
        val i = Updater.parse(rel())
        assertNotNull(i)
        assertEquals(listOf("1.3.0", dl, "42", "abc"), listOf(i!!.version, i.url, i.size.toString(), i.sha256))
        assertNull(Updater.parse(rel(url = "https://example.com/$asset")))
        assertNull(Updater.parse(rel(extra = ""","draft":true""")))
        assertNull(Updater.parse(rel(extra = ""","prerelease":true""")))
        assertNull(Updater.parse(rel(name = "Other.apk")))
    }
}
