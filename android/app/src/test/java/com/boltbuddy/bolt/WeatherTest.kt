package com.boltbuddy.bolt

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test

class WeatherTest {
    @Test fun findsThePlace() {
        for ((t, p) in listOf(
            "weather in Tifton Georgia" to "Tifton Georgia", "weather in Tifton Georgia 31794" to "Tifton Georgia 31794", "weather 31793" to "31793",
            "what's the weather in 31793" to "31793", "weather for tomorrow in Tifton, GA" to "Tifton, GA", "will it rain in Boston tomorrow?" to "Boston",
            "weather Tifton Georgia" to "Tifton Georgia", "the weather" to null, "what's the weather like" to null, "weather today" to null, "weather report" to null,
            "can you tell me about the weather" to null, "will it rain tomorrow" to null, "what's the weather for tomorrow" to null, "weather for the weekend" to null,
            "weather in my area" to null, "weather right now here" to null, "how cold is it outside" to null, "will it rain in 2 hours" to null))
            assertEquals(t, p, Weather.place(t))
        assertTrue(Weather.asked("can you tell me about the weather")); assertFalse(Weather.asked("zip code 31793"))
    }

    @Test fun answersWhichCity() {
        for ((t, p) in listOf("zip code 31793" to "31793", "Tifton Georgia" to "Tifton Georgia", "I'm in Boston" to "Boston", "my zip is 31793" to "31793", "Tifton, GA." to "Tifton, GA",
            "tell me a joke" to null, "thanks" to null, "never mind" to null, "what time is it" to null, "I don't know really" to null, "123" to null))
            assertEquals(t, p, Weather.followUp(t))
    }

    @Test fun describes() {
        val w = JSONObject("""{"current":{"temperature_2m":71.6,"apparent_temperature":70,"weather_code":2},
            "daily":{"weather_code":[2,61,0],"temperature_2m_max":[80.2,70,60],"temperature_2m_min":[55.1,50,40],"precipitation_probability_max":[10,65,null]}}""")
        assertEquals("⛅ Tifton, Georgia: 72°F, partly cloudy. Today 55 to 80°F, 10% chance of rain.", Weather.describe("weather", "Tifton, Georgia", w, "°F"))
        assertTrue(Weather.describe("will it rain tomorrow", "Tifton", w, "°F").contains("Yes, probably: 65%"))
    }

    /** Really asks Open-Meteo; only with BOLT_NET set. */
    @Test fun online() {
        assumeTrue(System.getenv("BOLT_NET") != null)
        for (p in listOf("Tifton Georgia", "Tifton Georgia 31794", "31793", "Tifton GA", "Tifton, GA")) {
            val s = Weather.geocode(p)
            assertEquals(p, "Tifton, Georgia", s?.name)
        }
        assertTrue(Weather.geocode("Raleigh North Carolina")!!.name.contains("North Carolina"))
        assertTrue(Weather.geocode("Portland Maine")!!.name.contains("Maine"))
        assertNotNull(Weather.geocode("New York")); assertNull(Weather.geocode("qwxzv blorp"))
        println("ONLINE " + Weather.forecast("weather", Weather.geocode("31793")!!))
    }
}
