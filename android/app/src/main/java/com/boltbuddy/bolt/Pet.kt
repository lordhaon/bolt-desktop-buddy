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
    const val START_COINS = 20

    fun needFor(level: Int) = 40 + level * 20
    /** Coins paid out by every level up so far. */
    fun bonus(level: Int) = 5 * level * (level + 1) - 10
    fun totalFor(level: Int, xp: Int) = (1 until level).sumOf { needFor(it) } + xp
    fun levelOf(total: Int): Pair<Int, Int> {
        var t = total; var l = 1
        while (t >= needFor(l)) { t -= needFor(l); l++ }
        return l to t
    }

    /** One device's counters: XP earned, coins earned, coins spent. */
    data class Led(val x: Int, val c: Int, val s: Int)
    class Marks(val xp: Int, val coins: Int, val hat: String, val decos: Set<String>)

    /** The part of the pet that's the same on every device, and how two copies merge (the PC's pet_core.py). */
    data class Share(val led: Map<String, Led> = emptyMap(), val own: Set<String> = emptySet(), val hat: String = "", val hatAt: Long = -1,
                     val decos: Set<String> = emptySet(), val decosAt: Long = -1, val best: Map<String, Int> = emptyMap(), val gift: String = "") {
        fun merge(t: Share, theirsWin: Boolean): Share {
            val l = LinkedHashMap(led)
            for ((k, e) in t.led) l[k] = (l[k] ?: Led(0, 0, 0)).let { Led(maxOf(it.x, e.x), maxOf(it.c, e.c), maxOf(it.s, e.s)) }
            val b = LinkedHashMap(best)
            for ((k, n) in t.best) b[k] = maxOf(b[k] ?: 0, n)
            fun newer(a: Long, mine: Long) = a >= 0 && (a > mine || (theirsWin && a == mine))
            val h = newer(t.hatAt, hatAt); val d = newer(t.decosAt, decosAt)
            return Share(l, own + t.own, if (h) t.hat else hat, if (h) t.hatAt else hatAt,
                if (d) t.decos else decos, if (d) t.decosAt else decosAt, b, maxOf(gift, t.gift))
        }

        fun json() = JSONObject().put("led", ledJson(led)).put("own", JSONArray(own.sorted())).put("gift", gift)
            .put("best", JSONObject().apply { best.forEach { (k, v) -> put(k, v) } }).apply {
                if (hatAt >= 0) put("hat", JSONObject().put("v", hat).put("u", hatAt))
                if (decosAt >= 0) put("decos", JSONObject().put("v", JSONArray(decos.sorted())).put("u", decosAt))
            }

        companion object {
            val DEV = Regex("[0-9a-z]{4,40}")
            private val KEY = Regex("[a-z_]{1,20}")
            private val DAY = Regex("\\d{4}-\\d\\d-\\d\\d")

            fun ledJson(led: Map<String, Led>) = JSONObject().apply {
                led.forEach { (k, e) -> put(k, JSONObject().put("x", e.x).put("c", e.c).put("s", e.s)) }
            }

            private fun num(o: JSONObject, k: String) = o.optInt(k, 0).coerceIn(0, 10_000_000)
            fun parseLed(o: JSONObject?): Map<String, Led> {
                val out = LinkedHashMap<String, Led>()
                for (k in o?.keys()?.asSequence() ?: emptySequence()) {
                    val e = o!!.optJSONObject(k) ?: continue
                    if (DEV.matches(k) && out.size < 30) out[k] = Led(num(e, "x"), num(e, "c"), num(e, "s"))
                }
                return out
            }

            private fun at(o: JSONObject) = o.optLong("u", -1).let { if (it < 100_000_000_000_000L) it else -1L }
            private fun keys(a: JSONArray?) = (0 until (a?.length() ?: 0)).map { a!!.optString(it) }.filter { KEY.matches(it) }.take(100).toSet()

            fun parse(o: JSONObject?): Share {
                if (o == null) return Share()
                val h = o.optJSONObject("hat")?.takeIf { at(it) >= 0 && (it.optString("v").isEmpty() || KEY.matches(it.optString("v"))) }
                val d = o.optJSONObject("decos")?.takeIf { at(it) >= 0 }
                val best = LinkedHashMap<String, Int>()
                o.optJSONObject("best")?.let { b -> for (k in b.keys()) if (KEY.matches(k)) best[k] = num(b, k) }
                return Share(parseLed(o.optJSONObject("led")), keys(o.optJSONArray("own")), h?.optString("v") ?: "", h?.optLong("u") ?: -1,
                    keys(d?.optJSONArray("v")), d?.optLong("u") ?: -1, best, o.optString("gift").takeIf { DAY.matches(it) } ?: "")
            }
        }
    }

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

        // ---- shared with your other devices (the PC's pet_core.py): what each device has earned and spent
        var dev = SyncCore.newId()
        var led: Map<String, Led> = emptyMap()
        var hatAt = 0L
        var decosAt = 0L

        fun need() = needFor(level)

        /** Everything each edit changed goes into this device's own counters, which only ever grow. */
        fun book(before: Marks, now: Long) {
            val dx = totalFor(level, xp) - before.xp
            val dc = coins - bonus(level) - before.coins
            if (dx > 0 || dc != 0) {
                val m = led[dev] ?: Led(0, 0, 0)
                led = led + (dev to Led(m.x + maxOf(0, dx), m.c + maxOf(0, dc), m.s + maxOf(0, -dc)))
            }
            if (hat != before.hat) hatAt = maxOf(now, hatAt + 1)
            if (decos != before.decos) decosAt = maxOf(now, decosAt + 1)
        }

        fun marks() = Marks(totalFor(level, xp), coins - bonus(level), hat, decos.toSet())

        /** A pet from before sharing: what it has now is what this phone has earned. */
        private fun adopt() {
            if (led.isNotEmpty()) return
            val dc = coins - bonus(level) - START_COINS
            led = mapOf(dev to Led(totalFor(level, xp), maxOf(0, dc), maxOf(0, -dc)))
            if (hat.isNotEmpty() && hatAt == 0L) hatAt = 1
            if (decos.isNotEmpty() && decosAt == 0L) decosAt = 1
        }

        fun share() = Share(led, owned.toSet(), hat, hatAt, decos.toSet(), decosAt, best.toMap(), gift)

        /** Take on the merged progress. */
        fun take(m: Share) {
            led = m.led
            val (l, x) = levelOf(m.led.values.sumOf { it.x })
            level = l; xp = x
            coins = maxOf(0, START_COINS + bonus(l) + m.led.values.sumOf { it.c - it.s })
            owned.addAll(m.own)
            hat = m.hat; hatAt = m.hatAt; decosAt = m.decosAt
            decos.clear(); decos.addAll(m.decos)
            best.putAll(m.best); gift = m.gift
        }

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
            .put("dev", dev).put("led", Share.ledJson(led)).put("hatAt", hatAt).put("decosAt", decosAt)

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
                    o.optString("dev").takeIf { Share.DEV.matches(it) }?.let { dev = it }
                    led = Share.parseLed(o.optJSONObject("led"))
                    hatAt = o.optLong("hatAt"); decosAt = o.optLong("decosAt")
                } catch (_: Exception) {}
                adopt()
            }
        }
    }

    // ------------------------------------------------------------ the saved pet (main thread)
    private val st: State by lazy { State.fromJson(Prefs.pet).also { Prefs.pet = it.toJson().toString() } }     // saved at once: its device id must not change
    private val listeners = LinkedHashSet<() -> Unit>()
    fun listen(f: () -> Unit) { listeners.add(f) }
    fun unlisten(f: () -> Unit) { listeners.remove(f) }

    /** Up to date as of now. */
    fun now(): State = st.apply { settle(System.currentTimeMillis()) }

    /** Change something, save it and tell the screen. */
    fun <T> edit(f: State.() -> T): T {
        val s = now()
        val before = s.marks()
        val r = s.f()
        val was = s.led to (s.hatAt to s.decosAt)
        s.book(before, System.currentTimeMillis())
        saved()
        if (was != s.led to (s.hatAt to s.decosAt)) Sync.kick()
        return r
    }

    private fun saved() {
        Prefs.pet = st.toJson().toString()
        listeners.toList().forEach { it() }
    }

    fun share() = st.share()

    /** Progress from another device. Celebrates if that made a level up. */
    fun take(m: Share) {
        if (m == st.share()) return
        val was = st.level
        st.take(m)
        saved()
        BoltService.instance?.let { if (st.level > was) it.levelUp(st.level); it.petChanged() }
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
