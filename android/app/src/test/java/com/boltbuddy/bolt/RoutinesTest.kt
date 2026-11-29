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

    @Test fun byName() {
        val list = listOf(Routine("a", "Work"), Routine("b", "Movie time"))
        for ((t, id) in listOf("work" to "a", "Run my work routine" to "a", "movie time, Bolt!" to "b", "Hey Bolt, start movie time" to "b", "do the work routine" to "a"))
            assertEquals(t, id, Routines.called(t, list, "Bolt")?.id)
        for (t in listOf("how does work go", "run a mile", "I'm going to work", "work out")) assertNull(t, Routines.called(t, list, "Bolt"))
    }
}
