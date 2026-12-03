package com.boltbuddy.bolt

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.util.Calendar

class RoutinesTest {
    private fun at(day: Int, h: Int, m: Int = 0) = Calendar.getInstance().apply { clear(); set(2026, 10, 30 + day, h, m) }     // Nov 30, 2026 is a Monday

    @Test fun savesAndLoads() {
        val r = Routine("abcd", "Work", listOf(Step("say", "Hi"), Step("pc", "Excel", "f1", "app"), Step("app", "com.x", n = "X")), at = "arrive", lat = 31.45, lon = -83.5,
            place = "Work", radius = 400, days = "1111100", from = 360, to = 720)
        assertEquals(r, Routine.parse(JSONObject(r.json().toString())))
        assertNull(Routine.parse(JSONObject("""{"id":"x","name":" "}""")))
        val odd = Routine.parse(JSONObject("""{"id":"x","name":"a","at":"zap","days":"11","radius":5,"steps":[{"k":"boom"},{"k":"pc","p":"cmd"},7,{"k":"weather"}]}"""))!!
        assertEquals("", odd.at); assertEquals("1111111", odd.days); assertEquals(100, odd.radius); assertEquals(listOf(Step("weather")), odd.steps)
    }

    @Test fun daysAndHours() {
        val r = Routine("a", "Work", days = "1111100", from = 360, to = 720)
        assertTrue(r.allowed(at(0, 8))); assertFalse(r.allowed(at(0, 12))); assertFalse(r.allowed(at(0, 5, 59))); assertFalse(r.allowed(at(5, 8)))
        val night = Routine("a", "Late", days = "0000100", from = 22 * 60, to = 6 * 60)
        assertTrue(night.allowed(at(4, 23))); assertTrue(night.allowed(at(5, 2))); assertFalse(night.allowed(at(4, 2))); assertFalse(night.allowed(at(5, 23)))
        assertTrue(Routine("a", "Any").allowed(at(6, 3)))
    }

    @Test fun startsOnlyOnRealArrivals() {
        val w = Routine("a", "Work", at = "arrive", lat = 1.0, lon = 1.0)
        assertTrue(Routines.shouldRun(w, false, true, 0, at(0, 8)))
        assertFalse("already there (the phone restarted)", Routines.shouldRun(w, true, true, 0, at(0, 8)))
        assertFalse("leaving", Routines.shouldRun(w, true, false, 0, at(0, 17)))
        assertFalse("just ran", Routines.shouldRun(w, false, true, at(0, 7, 55).timeInMillis, at(0, 8)))
        assertFalse("off", Routines.shouldRun(w.copy(on = false), false, true, 0, at(0, 8)))
        val l = w.copy(at = "leave")
        assertTrue(Routines.shouldRun(l, true, false, 0, at(0, 17))); assertFalse(Routines.shouldRun(l, false, true, 0, at(0, 8))); assertFalse(Routines.shouldRun(l, false, false, 0, at(0, 8)))
        assertFalse(Routines.shouldRun(w.copy(at = ""), false, true, 0, at(0, 8)))
    }

    @Test fun signals() {
        val r = Routine("a", "Car", listOf(Step("pc", "backup", "f", "script")), at = "bt", sk = "bt", sig = "AA:BB:CC:DD:EE:FF", sigName = "My car")
        assertEquals(r, Routine.parse(JSONObject(r.json().toString())))
        assertFalse(r.placed); assertEquals("bt:AA:BB:CC:DD:EE:FF", Signals.key(r)); assertEquals("🖥 PC: run the script backup", r.steps[0].label { "PC" })
        val k = Signals.key(r)
        assertTrue(Signals.shouldRun(r, k, false, true, 0, at(0, 8)))
        assertFalse("already connected", Signals.shouldRun(r, k, true, true, 0, at(0, 8)))
        assertFalse("disconnecting", Signals.shouldRun(r, k, true, false, 0, at(0, 8)))
        assertFalse("another device", Signals.shouldRun(r, "bt:00", false, true, 0, at(0, 8)))
        assertFalse("just ran", Signals.shouldRun(r, k, false, true, at(0, 7, 59).timeInMillis, at(0, 8)))
        assertFalse("off", Signals.shouldRun(r.copy(on = false), k, false, true, 0, at(0, 8)))
        assertFalse("wrong day", Signals.shouldRun(r.copy(days = "0000011"), k, false, true, 0, at(0, 8)))
        assertFalse("not chosen", Signals.shouldRun(r.copy(sig = ""), "bt:", false, true, 0, at(0, 8)))
        assertFalse("a place can't start it", Routines.shouldRun(r, true, false, 0, at(0, 8)))
        val off = r.copy(at = "btoff"); assertTrue(Signals.shouldRun(off, k, true, false, 0, at(0, 8))); assertEquals("disconnected from My car", Signals.why(off))
        val w = Routine("w", "Home", at = "gone", sk = "wifi", sig = "Home: 5G"); assertEquals("see:wifi:Home: 5G", Signals.key(w))
        assertTrue(Signals.shouldRun(w, Signals.key(w), true, false, 0, at(0, 8))); assertFalse(Signals.shouldRun(w, Signals.key(w), false, true, 0, at(0, 8)))
        assertEquals("", Signals.key(Routine("p", "P", at = "arrive", sig = "x")))
        assertEquals("", Routine.parse(JSONObject("""{"id":"x","name":"a","at":"bt","sk":"zap"}"""))!!.sk)
        assertEquals("Home", Signals.tidy("\"Home\"")); assertEquals("", Signals.tidy("<unknown ssid>")); assertEquals("", Signals.tidy(null))
        assertEquals(4, Signals.bars(-40)); assertEquals(0, Signals.bars(-99)); assertEquals("▮▮▯▯", Signals.meter(-70))
        assertEquals(true, Signals.changesAddress("4A:00:00:00:00:00", 1)); assertEquals(false, Signals.changesAddress("C1:00:00:00:00:00", 1))
        assertEquals(false, Signals.changesAddress("4A:00:00:00:00:00", 0)); assertNull(Signals.changesAddress("4A:00:00:00:00:00", null))
    }

    @Test fun askingForSignals() {
        for (t in listOf("what wifi is nearby", "scan for Bluetooth devices", "show me nearby signals", "what Bluetooth devices are around?", "find wi-fi networks", "show wifi and bluetooth")) assertTrue(t, Parse.signals(t))
        for (t in listOf("what is wifi", "why is my wifi slow", "turn off the bluetooth", "find my wifi password", "what wifi should I buy", "show me the weather")) assertFalse(t, Parse.signals(t))
    }

    @Test fun byName() {
        val list = listOf(Routine("a", "Work"), Routine("b", "Movie time"))
        for ((t, id) in listOf("work" to "a", "Run my work routine" to "a", "movie time, Bolt!" to "b", "Hey Bolt, start movie time" to "b", "do the work routine" to "a"))
            assertEquals(t, id, Routines.called(t, list, "Bolt")?.id)
        for (t in listOf("how does work go", "run a mile", "I'm going to work", "work out")) assertNull(t, Routines.called(t, list, "Bolt"))
    }

    @Test fun newStepsSaveAndCheck() {
        val steps = listOf(Step("ask", "turn on the lights"), Step("wait", "30"), Step("routine", "b", n = "Movie"), Step("url", "https://example.com/x"),
            Step("webhook", "http://ha.local:8123/api/webhook/abc", p = "POST", b = "{\"a\":1}"), Step("show", "Stretch!"), Step("ringer", "vibrate"), Step("volume", "30"))
        val r = Routine("a", "Morning", steps, at = "time", t = 7 * 60 + 15, days = "1111100", quiet = true)
        assertEquals(r, Routine.parse(JSONObject(r.json().toString())))
        val bad = """[{"k":"wait","v":"0"},{"k":"wait","v":"601"},{"k":"url","v":"javascript:alert(1)"},{"k":"webhook","v":"https://x","p":"PUT"},
            {"k":"ringer","v":"loud"},{"k":"volume","v":"101"},{"k":"ask","v":" "},{"k":"routine"},{"k":"url","v":"file:///sdcard/x"}]"""
        assertEquals(emptyList<Step>(), Routine.parse(JSONObject("""{"id":"x","name":"a","steps":$bad}"""))!!.steps)
        assertEquals("⏳ Wait 30 seconds", Step("wait", "30").label { "" }); assertEquals("⏳ Wait 2 minutes", Step("wait", "120").label { "" })
        val odd = Routine.parse(JSONObject("""{"id":"x","name":"a","at":"every","every":1,"t":5000}"""))!!
        assertEquals(5, odd.every); assertEquals(1439, odd.t); assertEquals("every", odd.at)
        for (k in Routine.EVENTS) assertEquals(k, Routine.parse(JSONObject("""{"id":"x","name":"a","at":"$k"}"""))!!.at)
    }

    @Test fun atATime() {
        val r = Routine("a", "Morning", at = "time", t = 7 * 60 + 30, days = "1111100")
        val saved = at(0, 6).timeInMillis                                       // Monday 6:00
        assertFalse("not yet", Routines.clockDue(r, saved, at(0, 7, 29)))
        assertTrue(Routines.clockDue(r, saved, at(0, 7, 30)))
        assertTrue("asleep until 8", Routines.clockDue(r, saved, at(0, 8, 0)))
        assertFalse("too late: over an hour", Routines.clockDue(r, saved, at(0, 8, 31)))
        assertFalse("already ran", Routines.clockDue(r, at(0, 7, 30).timeInMillis, at(0, 7, 45)))
        assertFalse("saved after its time", Routines.clockDue(r, at(0, 9).timeInMillis, at(0, 10)))
        assertTrue("the next day", Routines.clockDue(r, at(0, 7, 30).timeInMillis, at(1, 7, 31)))
        assertFalse("Saturday", Routines.clockDue(r, at(4, 7, 30).timeInMillis, at(5, 7, 31)))
        assertFalse("off", Routines.clockDue(r.copy(on = false), saved, at(0, 7, 30)))
        assertEquals(at(0, 7, 30).timeInMillis, Routines.nextWake(r, saved, at(0, 6)))
        assertEquals("Friday after, Monday", at(7, 7, 30).timeInMillis, Routines.nextWake(r, saved, at(4, 8)))
        assertFalse("a place can't start it", Routines.shouldRun(r, false, false, 0, at(0, 8)))
    }

    @Test fun everySoOften() {
        val r = Routine("a", "Water", at = "every", every = 30, from = 9 * 60, to = 17 * 60)
        val last = at(0, 9).timeInMillis
        assertFalse(Routines.clockDue(r, last, at(0, 9, 29))); assertTrue(Routines.clockDue(r, last, at(0, 9, 30)))
        assertFalse("after hours", Routines.clockDue(r, at(0, 16, 50).timeInMillis, at(0, 17, 20)))
        assertFalse("never ran: it waits", Routines.clockDue(r, 0, at(0, 12)))
        assertEquals(at(0, 9, 30).timeInMillis, Routines.nextWake(r, last, at(0, 9, 5)))
        assertEquals("after hours: look again in a while", at(0, 17, 35).timeInMillis, Routines.nextWake(r, at(0, 16, 50).timeInMillis, at(0, 17, 20)))
    }

    @Test fun thingsHappening() {
        val r = Routine("a", "Charge", at = "plug", days = "1111111", from = 21 * 60, to = 6 * 60)
        assertTrue(Routines.eventRuns(r, "plug", "", 0, at(0, 22)))
        assertFalse("unplugged", Routines.eventRuns(r, "unplug", "", 0, at(0, 22)))
        assertFalse("daytime", Routines.eventRuns(r, "plug", "", 0, at(0, 12)))
        assertFalse("a wobbly charger", Routines.eventRuns(r, "plug", "", at(0, 21, 58).timeInMillis, at(0, 22)))
        val pc = Routine("p", "PC on", at = "pcon", sig = "f1")
        assertTrue(Routines.eventRuns(pc, "pcon", "f1", 0, at(0, 8))); assertFalse("another PC", Routines.eventRuns(pc, "pcon", "f2", 0, at(0, 8)))
        val s = Routine("s", "Start", at = "start")
        assertTrue("starting again soon after", Routines.eventRuns(s, "start", "", at(0, 7, 59).timeInMillis, at(0, 8)))
        assertTrue(pc.needsBolt); assertFalse(Routine("t", "T", at = "time").needsBolt); assertFalse(Routine("b", "B", at = "bt").needsBolt)
    }

    @Test fun routinesInRoutines() {
        val a = Routine("a", "A", listOf(Step("say", "1"), Step("routine", "b", n = "B"), Step("say", "4")))
        val b = Routine("b", "B", listOf(Step("say", "2"), Step("routine", "c", n = "C")))
        val c = Routine("c", "C", listOf(Step("say", "3"), Step("routine", "a", n = "A")))
        val list = listOf(a, b, c)
        assertEquals(listOf("1", "2", "3", "", "4"), Routines.expand(a, list).map { it.v.takeIf { _ -> it.k == "say" } ?: "" })
        assertEquals("a loop is left as it is", "a", Routines.expand(a, list)[3].v)
        assertEquals(listOf(Step("routine", "gone", n = "X")), Routines.expand(Routine("z", "Z", listOf(Step("routine", "gone", n = "X"))), list))
        val deep = (0..5).map { Routine("d$it", "D$it", listOf(Step("say", "$it"), Step("routine", "d${it + 1}", n = "D${it + 1}"))) }
        assertEquals(listOf("0", "1", "2", "d3"), Routines.expand(deep[0], deep).map { it.v })
    }
}
