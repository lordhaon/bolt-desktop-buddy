package com.boltbuddy.bolt

import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** The pet game: needs, coins, levels, hats and decorations. Nothing bad ever happens to him: needs stop at a low point. */
object Pet {
    class Food(val key: String, val label: String, val emoji: String, val price: Int, val full: Int, val happy: Int, val energy: Int)
    class Thing(val key: String, val label: String, val emoji: String, val price: Int)

    val FOODS = listOf(
        Food("apple", "Apple", "🍎", 0, 12, 0, 0),
        Food("cookie", "Cookie", "🍪", 5, 18, 5, 0),
        Food("juice", "Juice", "🧃", 8, 8, 2, 18),
        Food("pizza", "Pizza", "🍕", 12, 40, 5, 0),
        Food("cake", "Cake", "🍰", 20, 40, 20, 5),
    )
    val HATS = listOf(
        Thing("bow", "Bow", "🎀", 30), Thing("flower", "Flower", "🌼", 40), Thing("party", "Party hat", "🎉", 50),
        Thing("cap", "Cap", "🧢", 70), Thing("top", "Top hat", "🎩", 120), Thing("crown", "Crown", "👑", 300),
    )
    val DECOS = listOf(
        Thing("rug", "Cozy rug", "🟥", 40), Thing("plant", "Potted plant", "🪴", 50), Thing("balloon", "Balloons", "🎈", 60),
        Thing("lamp", "Floor lamp", "💡", 80), Thing("lights", "Fairy lights", "✨", 100),
    )
    const val GAME_ENERGY = 8
    private const val LOW = 10f

    /** Everything that's saved. Plain logic, so it can be unit tested. */
    class State {
        var full = 75f
        var energy = 80f
        var happy = 75f
        var coins = 20
        var xp = 0
        var level = 1
        var at = 0L
        var napping = false
        var hat = ""
        var gift = ""
        val owned = LinkedHashSet<String>()
        val decos = LinkedHashSet<String>()
        val best = HashMap<String, Int>()

        fun need() = 40 + level * 20

        private fun sink(v: Float, by: Float) = if (v <= LOW) v else maxOf(LOW, v - by)
        private fun lift(v: Float, by: Number) = (v + by.toFloat()).coerceIn(0f, 100f)

        /** Catch up on the time that's passed (also while the app was closed). */
        fun settle(now: Long) {
            val ms = if (at == 0L) 0L else (now - at).coerceIn(0L, 30L * 86_400_000)
            at = now
            val hours = ms / 3_600_000f
            full = sink(full, hours * 6)
            happy = sink(happy, hours * 5)
            if (napping) {
                energy = lift(energy, hours * 360)                 // a point every ten seconds
                if (energy >= 100f) napping = false
            } else energy = sink(energy, hours * 3)
        }

        /** Returns how many levels that was. Each one pays out some coins. */
        fun addXp(n: Int): Int {
            xp += n
            var ups = 0
            while (xp >= need()) { xp -= need(); level++; coins += 10 * level; ups++ }
            return ups
        }

        fun canEat(f: Food) = full < 97f && coins >= f.price

        fun eat(f: Food): Int {
            coins -= f.price
            full = lift(full, f.full); happy = lift(happy, f.happy); energy = lift(energy, f.energy)
            return addXp(3)
        }

        fun cheer(happyBy: Int, energyBy: Int, xpBy: Int): Int {
            happy = lift(happy, happyBy); energy = lift(energy, energyBy)
            return addXp(xpBy)
        }

        /** Buy something once. False if it's too expensive or already yours. */
        fun buy(t: Thing): Boolean {
            if (t.key in owned || coins < t.price) return false
            coins -= t.price
            owned.add(t.key)
            return true
        }

        /** Coins and xp for a mini-game; keeps the best score. */
        fun finishGame(key: String, score: Int, coinsWon: Int): Int {
            coins += coinsWon
            if (score > (best[key] ?: 0)) best[key] = score
            return cheer(10, -GAME_ENERGY, 5 + coinsWon / 2)
        }

        fun dailyGift(day: String): Int {
            if (gift == day) return 0
            gift = day
            coins += 15
            return 15
        }

        fun toJson(): JSONObject = JSONObject().put("full", full.toDouble()).put("energy", energy.toDouble()).put("happy", happy.toDouble())
            .put("coins", coins).put("xp", xp).put("level", level).put("at", at).put("napping", napping).put("hat", hat).put("gift", gift)
            .put("owned", JSONArray(owned.toList())).put("decos", JSONArray(decos.toList()))
            .put("best", JSONObject().apply { best.forEach { (k, v) -> put(k, v) } })

        companion object {
            fun fromJson(raw: String): State = State().apply {
                try {
                    val o = JSONObject(raw)
                    full = o.optDouble("full", 75.0).toFloat().coerceIn(0f, 100f)
                    energy = o.optDouble("energy", 80.0).toFloat().coerceIn(0f, 100f)
                    happy = o.optDouble("happy", 75.0).toFloat().coerceIn(0f, 100f)
                    coins = o.optInt("coins", 20).coerceAtLeast(0)
                    xp = o.optInt("xp").coerceAtLeast(0)
                    level = o.optInt("level", 1).coerceAtLeast(1)
                    at = o.optLong("at"); napping = o.optBoolean("napping"); hat = o.optString("hat"); gift = o.optString("gift")
                    o.optJSONArray("owned")?.let { a -> for (i in 0 until a.length()) owned.add(a.getString(i)) }
                    o.optJSONArray("decos")?.let { a -> for (i in 0 until a.length()) decos.add(a.getString(i)) }
                    o.optJSONObject("best")?.let { b -> b.keys().forEach { k -> best[k] = b.optInt(k) } }
                } catch (_: Exception) {}
            }
        }
    }

    // ------------------------------------------------------------ the saved pet (main thread)
    private val st: State by lazy { State.fromJson(Prefs.pet) }
    private val listeners = LinkedHashSet<() -> Unit>()
    fun listen(f: () -> Unit) { listeners.add(f) }
    fun unlisten(f: () -> Unit) { listeners.remove(f) }

    /** Up to date as of now. */
    fun now(): State = st.apply { settle(System.currentTimeMillis()) }

    /** Change something, save it and tell the screen. */
    fun <T> edit(f: State.() -> T): T {
        val r = now().f()
        Prefs.pet = st.toJson().toString()
        listeners.toList().forEach { it() }
        return r
    }

    /** Same, for changes that earn xp: buddy celebrates if that was a level up. */
    fun earn(f: State.() -> Int) {
        val ups = edit(f)
        if (ups > 0) BoltService.instance?.levelUp(st.level)
    }

    val napping get() = now().napping
    val hat get() = st.hat
    val decos: Set<String> get() = st.decos

    fun dailyGift(): Int = edit { dailyGift(SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())) }

    /** How he feels, for the AI. */
    fun mood(): String {
        val s = now()
        val feels = listOfNotNull("hungry".takeIf { s.full < 30 }, "sleepy".takeIf { s.energy < 30 }, "a bit lonely".takeIf { s.happy < 30 })
        return if (feels.isEmpty()) "" else "Right now you feel ${feels.joinToString(" and ")}; mention it only if it fits. "
    }
}
