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

    private fun Pet.State.change(now: Long, f: Pet.State.() -> Unit) { val m = marks(); f(); book(m, now) }

    @Test fun sharesProgressWithThePc() {
        val a = Pet.State.fromJson("{}"); val b = Pet.State.fromJson("{}")
        fun sync() { val m = a.share().merge(b.share(), false); a.take(m); b.take(b.share().merge(m, true)); assertEquals(a.share(), b.share()) }
        a.change(10) { addXp(55) }
        b.change(11) { addXp(10) }
        assertEquals(1, a.level)
        sync(); sync()
        assertEquals(2, a.level); assertEquals(5, a.xp); assertEquals(40, a.coins)     // the level up's 20 coins are paid once
        assertEquals(40, b.coins)
        a.change(20) { buy(Pet.HATS[0]); hat = "bow" }
        sync()
        assertEquals("bow", b.hat); assertTrue("bow" in b.owned); assertEquals(10, b.coins)
        b.change(30) { hat = "" }; a.change(31) { coins += 4 }
        sync()
        assertEquals("", a.hat); assertEquals(14, b.coins)
        a.change(40) { addXp(80) }; b.change(40) { finishGame("catch", 9, 6) }
        assertEquals(3, a.level)
        sync()
        assertEquals(14 + 30 + 6, a.coins); assertEquals(9, a.best["catch"])
    }

    @Test fun savesAndLoads() {
        val s = Pet.State().apply { hat = "crown"; owned.add("crown"); decos.add("rug"); best["copy"] = 4; coins = 77; napping = true; at = 5 }
        val r = Pet.State.fromJson(s.toJson().toString())            // a save from before sharing: counted as this phone's own
        assertEquals(Pet.Led(0, 57, 0), r.led[r.dev]); assertEquals(1L, r.hatAt); assertEquals(1L, r.decosAt)
        assertEquals(77, r.coins); assertEquals("crown", r.hat)
        assertEquals(r.toJson().toString(), Pet.State.fromJson(r.toJson().toString()).toJson().toString())
        val before = r.share(); r.take(before); assertEquals(before, r.share()); assertEquals(77, r.coins)
        assertEquals(20, Pet.State.fromJson("not json").coins)
        val keys = (Pet.HATS + Pet.DECOS).map { it.key }
        assertEquals(keys.size, keys.toSet().size)
    }
}
