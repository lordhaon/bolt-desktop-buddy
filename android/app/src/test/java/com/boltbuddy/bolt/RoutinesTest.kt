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
}
