package com.boltbuddy.bolt

import java.util.Calendar

/** Port of the PC's reminders.py + tricks.py phrase parsing. */
object Parse {
    sealed class Rem {
        data class Ok(val due: Long, val what: String, val repeat: String?) : Rem()
        object NoTime : Rem()
    }

    private val UNITS = mapOf("h" to 3600, "hr" to 3600, "hrs" to 3600, "hour" to 3600, "hours" to 3600,
        "m" to 60, "min" to 60, "mins" to 60, "minute" to 60, "minutes" to 60,
        "s" to 1, "sec" to 1, "secs" to 1, "second" to 1, "seconds" to 1)
    private const val UNIT = "(?:hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)"
    private const val NUM = "(?:\\d+(?:\\.\\d+)?|an?|one|two|three|four|five|ten|fifteen|twenty|thirty|forty-five|half an?)"
    private val WORDS = mapOf("a" to 1, "an" to 1, "one" to 1, "two" to 2, "three" to 3, "four" to 4, "five" to 5,
        "ten" to 10, "fifteen" to 15, "twenty" to 20, "thirty" to 30, "forty-five" to 45)
    private const val DURATION = "$NUM\\s*$UNIT(?:\\s*(?:and\\s+)?\\d+\\s*$UNIT)?"
    private const val CLOCK = "(?:\\d{1,2}(?::\\d{2})?\\s*(?:am|pm|a\\.m\\.|p\\.m\\.)|\\d{1,2}:\\d{2}|noon|midnight)"
    private val TIME_DUR = Regex("\\b(?:in|for|after)\\s+($DURATION)\\b", RegexOption.IGNORE_CASE)
    private val TIME_CLOCK = Regex("\\b(tomorrow\\s+)?(?:at\\s+)?($CLOCK)(\\s+tomorrow)?(?!\\w)(?!:\\d)", RegexOption.IGNORE_CASE)
    private val TIME_BARE = Regex("\\b(tomorrow\\s+)?at\\s+(\\d{1,2})(\\s+tomorrow)?\\b", RegexOption.IGNORE_CASE)
    private val LEAD = Regex("^(?:(?:hey|ok|okay|yo)\\s+\\w+[,!]?\\s+)?(?:please\\s+)?(?:(?:can|could|would|will)\\s+you\\s+)?" +
        "(?:please\\s+)?(?:(?:set|make|create|add|put|start)\\s+(?:me\\s+)?(?:(?:a|an|the|one|up)\\s+)?" +
        "(?:reminder|alarm|timer)|remind(?:\\s+me)?|reminder|alarm|timer)\\b", RegexOption.IGNORE_CASE)
    private val REPEATS = listOf(
        Triple(Regex("\\bevery\\s+morning\\b", RegexOption.IGNORE_CASE), "daily", "9:00am"),
        Triple(Regex("\\bevery\\s+(?:evening|afternoon)\\b", RegexOption.IGNORE_CASE), "daily", "6:00pm"),
        Triple(Regex("\\bevery\\s+night\\b|\\bnightly\\b", RegexOption.IGNORE_CASE), "daily", "9:00pm"),
        Triple(Regex("\\b(?:every\\s+weekday|on\\s+weekdays|weekdays)\\b", RegexOption.IGNORE_CASE), "weekdays", null),
        Triple(Regex("\\b(?:every|on|each)\\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?\\b",
            RegexOption.IGNORE_CASE), "weekly", null),
        Triple(Regex("\\b(?:every\\s*day|everyday|daily|each\\s+day)\\b", RegexOption.IGNORE_CASE), "daily", null),
    )
    private val DAYS = listOf("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

    fun duration(sIn: String): Long? {
        var s = sIn.lowercase().trim().replace(Regex("half an? hour"), "30 minutes").replace(Regex("\\band\\b"), " ")
        var total = 0.0
        var pos = 0
        for (m in Regex("(\\d+(?:\\.\\d+)?|an?|one|two|three|four|five|ten|fifteen|twenty|thirty|forty-five)\\s*($UNIT)(?![a-z])").findAll(s)) {
            if (s.substring(pos, m.range.first).isNotBlank()) return null
            val n = WORDS[m.groupValues[1]]?.toDouble() ?: m.groupValues[1].toDouble()
            total += n * (UNITS[m.groupValues[2]] ?: return null)
            pos = m.range.last + 1
        }
        s = s.substring(pos)
        if (s.isNotBlank() || total <= 0) return null
        return (total * 1000).toLong()
    }

    fun clock(sIn: String, tomorrow: Boolean, now: Long = System.currentTimeMillis()): Long? {
        val s = sIn.lowercase().replace(".", "").replace(" ", "")
        var h: Int; val mi: Int; var ap: String? = null
        when (s) {
            "noon" -> { h = 12; mi = 0 }
            "midnight" -> { h = 0; mi = 0 }
            else -> {
                val m = Regex("(\\d{1,2})(?::(\\d{2}))?(am|pm)?").matchEntire(s) ?: return null
                h = m.groupValues[1].toInt(); mi = m.groupValues[2].ifEmpty { "0" }.toInt(); ap = m.groupValues[3].ifEmpty { null }
                if (h > 23 || mi > 59 || (ap != null && h > 12)) return null
                if (ap == "pm" && h < 12) h += 12
                if (ap == "am" && h == 12) h = 0
            }
        }
        fun at(hour: Int): Long {
            val c = Calendar.getInstance().apply {
                timeInMillis = now
                if (tomorrow) add(Calendar.DAY_OF_MONTH, 1)
                set(Calendar.HOUR_OF_DAY, hour); set(Calendar.MINUTE, mi); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
            }
            if (c.timeInMillis <= now && !tomorrow) c.add(Calendar.DAY_OF_MONTH, 1)
            return c.timeInMillis
        }
        if (ap == null && s != "noon" && s != "midnight" && h in 1..12) return minOf(at(h % 12), at(h % 12 + 12))
        return at(h)
    }

    private fun cleanWhat(wIn: String): String {
        var w = wIn.replace(Regex("\\btomorrow\\b", RegexOption.IGNORE_CASE), "")
        var prev: String? = null
        while (prev != w) {
            prev = w
            w = w.trim().replace(Regex("^\\W*(?:to|that|about|of|for|at)\\b\\s*|^[\\s:,\\-]+", RegexOption.IGNORE_CASE), "")
        }
        w = w.replace(Regex("\\s+(?:to|that|about|at)\\s*$", RegexOption.IGNORE_CASE), "").trim(' ', ':', ',', '-')
        return if (w.isEmpty()) "This is your reminder!" else w.replaceFirstChar { it.uppercase() }
    }

    /** null = not a reminder request. */
    fun reminder(text: String, now: Long = System.currentTimeMillis()): Rem? {
        val raw = text.trim().trimEnd('.', '!', '?').replace(Regex("\\breminder\\s+me\\b", RegexOption.IGNORE_CASE), "remind me")
        val lead = LEAD.find(raw)
        val rest = if (lead == null) {
            val m = Regex("^(?:in|after)\\s+($DURATION)[,\\s]+remind\\s+me\\b", RegexOption.IGNORE_CASE).find(raw) ?: return null
            "in " + m.groupValues[1] + " " + raw.substring(m.range.last + 1)
        } else raw.substring(lead.range.last + 1)

        for ((pat, kind, defTime) in REPEATS) {
            val rm = pat.find(rest) ?: continue
            val repeat = if (kind == "weekly") "weekly:${DAYS.indexOf(rm.groupValues[1].lowercase())}" else kind
            val rest2 = rest.substring(0, rm.range.first) + " " + rest.substring(rm.range.last + 1)
            var clk: String? = null; var span: IntRange? = null
            TIME_CLOCK.find(rest2)?.let { clk = it.groupValues[2]; span = it.range }
            if (clk == null) TIME_BARE.find(rest2)?.let { clk = it.groupValues[2]; span = it.range }
            val c = clk ?: defTime ?: return Rem.NoTime
            val first = clock(c, false, now) ?: return Rem.NoTime
            val start = Calendar.getInstance().apply {
                timeInMillis = first
                val n = Calendar.getInstance().apply { timeInMillis = now }
                set(n.get(Calendar.YEAR), n.get(Calendar.MONTH), n.get(Calendar.DAY_OF_MONTH))
            }.timeInMillis
            val what = span?.let { rest2.substring(0, it.first) + " " + rest2.substring(it.last + 1) } ?: rest2
            return Rem.Ok(Prefs.nextDue(start, repeat, now), cleanWhat(what), repeat)
        }
        TIME_DUR.find(rest)?.let { m ->
            duration(m.groupValues[1])?.let { d ->
                return Rem.Ok(now + d, cleanWhat(rest.substring(0, m.range.first) + " " + rest.substring(m.range.last + 1)), null)
            }
        }
        for (pat in listOf(TIME_CLOCK, TIME_BARE)) {
            val m = pat.find(rest) ?: continue
            val tom = m.groupValues[1].isNotEmpty() || m.groupValues[3].isNotEmpty() ||
                Regex("\\btomorrow\\b", RegexOption.IGNORE_CASE).containsMatchIn(rest)
            val due = clock(m.groupValues[2], tom, now) ?: continue
            return Rem.Ok(due, cleanWhat(rest.substring(0, m.range.first) + " " + rest.substring(m.range.last + 1)), null)
        }
        return Rem.NoTime
    }

    // ------------------------------------------------------------ tricks
    val TRICKS = linkedMapOf("dance" to "Dance", "backflip" to "Backflip", "loop" to "Loop-de-loop",
        "spin" to "Barrel roll", "moonwalk" to "Moonwalk", "playdead" to "Play dead", "juggle" to "Juggle bolts",
        "bow" to "Take a bow")
    private val TRICK_PATTERNS = listOf(
        "showoff" to "show ?off|all (?:of )?(?:your |the )?tricks|trick show|show me everything",
        "backflip" to "(?:back|front)? ?flip(?!\\s+a\\s+coin)|somersault",
        "loop" to "loop(?:[- ]?(?:de|the|da|d)[- ]?loop)?s?",
        "spin" to "barrel ?roll|spin(?:ny)?|twirl",
        "moonwalk" to "moon ?walk\\w*",
        "playdead" to "play(?:ing)? dead|fake (?:your )?death|play possum",
        "juggle" to "juggl\\w*",
        "bow" to "(?:take )?a bow|bow down",
        "dance" to "danc\\w*|boogie|groove|bust a move|get down",
        "random" to "(?:a |some |another |cool |random |your |any )*tricks?",
    )
    private val NOT_A_REQUEST = Regex("\\b(?:don'?t|do not|stop|never|hate|tired of)\\b", RegexOption.IGNORE_CASE)

    fun trick(text: String): String? {
        val t = text.trim().lowercase()
        if (t.split(Regex("\\s+")).size > 10 || NOT_A_REQUEST.containsMatchIn(t)) return null
        for ((name, pat) in TRICK_PATTERNS) if (Regex("\\b(?:$pat)\\b").containsMatchIn(t)) return name
        return null
    }

    // ------------------------------------------------------------ DMs by chat (port of delivery.py parse_dm)
    sealed class Dm {
        class Ok(val fid: String, val text: String) : Dm()
        /** An explicit "message X …" where X isn't one of your bot friends. */
        class Unknown(val who: String) : Dm()
    }

    private val I = setOf(RegexOption.IGNORE_CASE)
    private val IS = setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL)
    private val DM_INTENT = Regex("^(?:please\\s+)?(?:send\\s+(?:a\\s+)?(?:dm|message|msg|text|note)\\s+to|dm|message|msg|text|tell|ask)\\s+(.+)$", IS)
    private val LET_KNOW = Regex("^let\\s+(.+?)\\s+know\\s+(?:that\\s+)?(.+)$", IS)
    private val SEND_MSG_TO = Regex("^(?:send|write)\\s+(.+?)\\s+an?\\s+(?:dm|message|msg|text|note)\\b\\s*(?:saying|that says|:)?\\s*(.+)$", IS)
    private val SAY_HI = Regex("^(?:say|wave)\\s+(hi|hello|hey|good ?night|good ?morning)\\s+to\\s+(.+?)\\W*$", I)
    private val EXPLICIT_DM = Regex("^(?:send\\s+(?:a\\s+)?(?:dm|message|msg|note)\\s+to|dm|message|msg)\\s+(\\w+)", I)

    private fun stripDmFillers(text: String, botName: String): String {
        var t = text.trim()
        t = t.replace(Regex("^(?:hey\\s+|ok\\s+|okay\\s+)?${Regex.escape(botName)}\\s*[,:!]?\\s+", I), "")
        t = t.replace(Regex("^(?:please\\s+|can you\\s+|could you\\s+|would you\\s+|will you\\s+|go\\s+)+", I), "")
        if (!t.endsWith("?")) t = t.replace(Regex("\\s*(?:,?\\s*please)?[.!]?$", I), "")
        return t
    }

    private fun labels(f: BotLink.Friend) = listOf(f.nick, f.name, f.host).filter { it.isNotBlank() }.map { it.lowercase() }

    /** Friend for a nickname, bot name or PC name: exact match first, then partial. */
    fun findFriend(whoIn: String, friends: List<BotLink.Friend>): BotLink.Friend? {
        var who = whoIn.trim().replace(Regex("^(?:my\\s+)?(?:friend\\s+)?", I), "").lowercase()
        who = who.replace(Regex("'s\\s+(?:bot|pc|computer|laptop|phone)$"), "").trim()
        if (who.isEmpty()) return null
        return friends.firstOrNull { who in labels(it) } ?: friends.firstOrNull { f -> labels(f).any { who in it } }
    }

    /** "tell Sam I'm on my way", "message mom: dinner?", "dm sparky hi", "let Lotl know dinner's ready",
     *  "ask Lotl what's for dinner", "send Lotl a message saying hi", "say hi to Lotl" -> who and what. */
    fun dm(textIn: String, friends: List<BotLink.Friend>, botName: String): Dm? {
        var text = stripDmFillers(textIn, botName)
        SAY_HI.find(text)?.let { m ->
            val f = findFriend(m.groupValues[2], friends) ?: return null
            return Dm.Ok(f.id, m.groupValues[1].lowercase().replaceFirstChar { it.uppercase() } + "! 👋")
        }
        (SEND_MSG_TO.find(text) ?: LET_KNOW.find(text))?.let { m -> text = "tell " + m.groupValues[1] + " " + m.groupValues[2] }
        val m = DM_INTENT.find(text.trim())
        if (m != null && friends.isNotEmpty()) {
            val asking = text.lowercase().startsWith("ask")
            val rest = m.groupValues[1].replace(Regex("^(?:my\\s+)?(?:friend\\s+)?", I), "")
            val low = rest.lowercase()
            val all = friends.flatMap { f -> labels(f).map { it to f } }.sortedByDescending { it.first.length }   // longest name first
            for ((label, f) in all) {
                if (!low.startsWith(label) || (low.length > label.length && low[label.length].isLetterOrDigit())) continue
                var msg = rest.substring(label.length)
                msg = msg.replace(Regex("^(?:'s\\s+(?:bot|pc|phone))?\\s*[:,\\-]?\\s*(?:that\\s+|saying\\s+)?", I), "")
                msg = msg.trim().trim('"').trim()
                if (msg.isNotEmpty() && asking && !msg.endsWith("?")) msg = msg.trimEnd('.', '!') + "?"
                if (msg.isNotEmpty()) return Dm.Ok(f.id, msg.take(1).uppercase() + msg.substring(1))
            }
        }
        // only the explicit forms get "I don't know them"; "tell me a joke" falls through to the AI
        return EXPLICIT_DM.find(stripDmFillers(textIn, botName))?.let { Dm.Unknown(it.groupValues[1]) }
    }
}
