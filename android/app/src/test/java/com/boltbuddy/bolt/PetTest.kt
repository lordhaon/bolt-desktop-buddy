package com.boltbuddy.bolt

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PetTest {
    private val hour = 3_600_000L

    @Test fun needsFadeButNeverToNothing() {
        val s = Pet.State().apply { at = hour }
        s.settle(2 * hour)
        assertEquals(69f, s.full, 0.01f); assertEquals(70f, s.happy, 0.01f); assertEquals(77f, s.energy, 0.01f)
        s.settle(500 * hour)
        assertEquals(10f, s.full, 0.01f); assertEquals(10f, s.happy, 0.01f); assertEquals(10f, s.energy, 0.01f)
        s.settle(1)                                      // clock went backwards
        assertEquals(10f, s.full, 0.01f)
    }

    @Test fun napsFillEnergyAndEnd() {
        val s = Pet.State().apply { at = hour; energy = 10f; napping = true }
        s.settle(hour + 100_000)
        assertEquals(20f, s.energy, 0.01f); assertTrue(s.napping)
        s.settle(2 * hour)
        assertEquals(100f, s.energy, 0.01f); assertFalse(s.napping)
    }

    @Test fun coinsLevelsAndShopping() {
        val s = Pet.State()
        val cake = Pet.FOODS.first { it.key == "cake" }
        assertTrue(s.canEat(cake)); s.eat(cake)
        assertEquals(0, s.coins); assertEquals(100f, s.full, 0.01f); assertFalse(s.canEat(cake))
        assertFalse(s.buy(Pet.HATS[0]))
        s.xp = 0
        assertEquals(1, s.addXp(60)); assertEquals(2, s.level); assertEquals(20, s.coins)
        assertEquals(2, s.addXp(80 + 100)); assertEquals(4, s.level); assertEquals(20 + 30 + 40, s.coins)
        assertTrue(s.buy(Pet.HATS[0])); assertFalse(s.buy(Pet.HATS[0]))
        assertEquals(15, s.dailyGift("a")); assertEquals(0, s.dailyGift("a"))
        s.finishGame("catch", 30, 7); s.finishGame("catch", 10, 2)
        assertEquals(30, s.best["catch"])
    }

    @Test fun savesAndLoads() {
        val s = Pet.State().apply { hat = "crown"; owned.add("crown"); decos.add("rug"); best["copy"] = 4; coins = 77; napping = true; at = 5 }
        val r = Pet.State.fromJson(s.toJson().toString())
        assertEquals(s.toJson().toString(), r.toJson().toString())
        assertEquals(20, Pet.State.fromJson("not json").coins)
        val keys = (Pet.HATS + Pet.DECOS).map { it.key }
        assertEquals(keys.size, keys.toSet().size)
    }
}
