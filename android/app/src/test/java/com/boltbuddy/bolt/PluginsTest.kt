package com.boltbuddy.bolt

import org.json.JSONArray
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PluginsTest {
    private val list = Plugins.parse(JSONArray("""[{"key":"bolt_games","name":"Games","icon":"🎮","examples":["play a game",""],"hash":"ab","offline":true},
        {"key":"notes","name":"My notes","hash":""},{"key":"../x","name":"bad"},{"key":"bolt_games","name":"again"},7]"""))

    @Test fun parses() {
        assertEquals(listOf("bolt_games", "notes"), list.map { it.key })
        assertEquals(listOf("play a game"), list[0].examples)
        assertTrue(list[0].hasPage && list[0].offline)
        assertFalse(list[1].hasPage)
    }

    @Test fun called() {
        for (t in listOf("games", "open games", "Play the games!", "show me games page")) assertEquals(t, "bolt_games", Plugins.called(t, list)?.key)
        for (t in listOf("my notes", "open my notes", "play", "games are fun", "")) assertNull(t, Plugins.called(t, list))
    }

    @Test fun gamesSayWhatTheyAre() {
        val l = Plugins.parse(JSONArray("""[{"key":"chess_pack","name":"Chess","hash":"a","kind":"game"},
            {"key":"bolt_games","name":"Games","hash":"b"},{"key":"notes","name":"My notes","hash":"c"},
            {"key":"game_tracker","name":"Scores","hash":"d","kind":"tool"},{"key":"chores","name":"Chores","hash":"","kind":"GAME "}]"""))
        assertEquals(listOf(true, true, false, false, true), l.map { it.isGame })   // kind wins; without one (older PCs) the name or key
        assertEquals("game", l[0].kind)
        assertFalse(l[4].hasPage)
        assertFalse(list[1].isGame)
        assertTrue(list[0].isGame)
    }

    @Test fun wraps() {
        val evil = "{\"a\":\"</script><script>alert(1)</script>\"}"
        val p = Plugins.wrap("<!DOCTYPE html>\n<html lang=\"en\"><head data-x>\n<title>t</title></head><header>hi</header></html>", mapOf("bg" to "#112233"), "Bo\"lt</script>", evil)
        assertTrue(p.startsWith("<!DOCTYPE html>\n<html lang=\"en\"><head data-x><meta charset"))
        assertTrue(p.contains("--bg:#112233;") && p.contains(Plugins.CSP) && p.endsWith("<header>hi</header></html>"))
        assertEquals(1, Regex("</script>").findAll(p).count())
        assertTrue(Plugins.wrap("<header>hi</header>", emptyMap(), "B", "{}").startsWith("<!doctype html><meta"))
        assertTrue(Plugins.wrap("<!doctype html><p>hi", emptyMap(), "B", "{}").let { it.startsWith("<!doctype html><meta") && it.endsWith("<p>hi") })
    }
}
