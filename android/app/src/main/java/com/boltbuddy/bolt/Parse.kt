package com.boltbuddy.bolt

import java.util.Calendar

/** Port of the PC's reminders.py + tricks.py phrase parsing. */
object Parse {
    private val ASK_FRONT = Regex("^(?:(?:hey|ok|okay|hi)\\s+\\w+[,\\s]+)?(?:(?:please|can\\s+you|could\\s+you|would\\s+you|will\\s+you|go)\\s+)*" +
        "(?:find|get|grab|fetch|locate|look\\s+for|search|dig\\s+up|pull\\s+up|send|share|bring)\\b", RegexOption.IGNORE_CASE)
    private val ASK_FILE = Regex("\\b(?:files?|pdfs?|photos?|pictures?|pics?|images?|screenshots?|videos?|movies?|clips?|recording|songs?|mp3|documents?|docs?|" +
        "word|spreadsheets?|excel|csv|powerpoint|presentation|slides|zip|archive|download(?:s|ed)?|to me|to my phone|my pc|my computer|the pc|send (?:it|that|them)|" +
        "share (?:it|that|them))\\b|\\w\\.[a-z0-9]{2,5}\\b|\\s\\.[a-z0-9]{2,5}\\b", RegexOption.IGNORE_CASE)

    /** Might this be about a file on the PC? Only a first guess: the PC decides (filefind.py). */
    fun fileAsk(text: String) = ASK_FRONT.containsMatchIn(text.trim()) && ASK_FILE.containsMatchIn(text)

    /** "What Wi-Fi is nearby", "scan for Bluetooth": show the signals around. */
    fun signals(text: String) = Regex("^(?:please |can you )?(?:(?:scan|look|search)(?: for)?|show(?: me)?|find|what|which|list|any) (?:the |my |all )?(?:nearby |close )?" +
        "(?:wi-?fi|bluetooth|signals|wireless)(?: (?:networks?|devices?|signals|and (?:wi-?fi|bluetooth)|is|are|there|around|near|nearby|by|me|here|in range))*\\W*$", RegexOption.IGNORE_CASE)
        .containsMatchIn(text.trim())

    /** "That's all, thanks": the end of a voice chat. */
    fun goodbye(text: String, name: String = "Bolt"): Boolean {
        val t = text.lowercase().replace('’', '\'').replace(Regex("[,.!]"), " ").replace(Regex("\\s+"), " ").trim()
            .removeSuffix(" " + name.lowercase())
        return Regex("(?:(?:ok|okay|alright|all right|no|thanks|thank you) )*(?:that's (?:all|it)(?: for now)?|(?:good ?)?bye(?: bye)?|good ?night|" +
            "see you(?: later)?|never ?mind|stop(?: listening)?|cancel|we're done)(?: (?:thanks|thank you|for now))?").matches(t)
    }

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
        return if (w.isEmpty()) NO_TEXT else w.replaceFirstChar { it.uppercase() }
    }

    /** null = not a reminder request. */
    fun reminder(text: String, now: Long = System.currentTimeMillis()): Rem? {
        val raw = normalizeTimes(text.trim().trimEnd('.', '!', '?').replace(Regex("\\breminder\\s+me\\b", RegexOption.IGNORE_CASE), "remind me"))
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
            val what = rest.substring(0, m.range.first) + " " + rest.substring(m.range.last + 1)
            // part of the time was left over: ask rather than guess wrong
            if (Regex("^\\s*[.:]\\d|^\\s*[ap]\\.?m\\b", RegexOption.IGNORE_CASE).containsMatchIn(what)) return Rem.NoTime
            return Rem.Ok(due, cleanWhat(what), null)
        }
        return Rem.NoTime
    }

    // ------------------------------------------------------------ spoken times (port of reminders.py normalize_times)
    const val NO_TEXT = "This is your reminder!"
    private val HOURS = listOf("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
        .withIndex().associate { (i, w) -> w to i + 1 }
    private val MINUTES = linkedMapOf("fifteen" to 15, "thirty" to 30, "forty five" to 45, "forty-five" to 45, "ten" to 10,
        "twenty" to 20, "forty" to 40, "fifty" to 50, "oh five" to 5, "o five" to 5, "five" to 5)
    private val HOUR_WORDS = HOURS.keys.joinToString("|")
    private val MIN_WORDS = MINUTES.keys.sortedByDescending { it.length }.joinToString("|")
    private val HOUR = "(?:1[0-2]|0?[1-9]|$HOUR_WORDS)"
    private const val NOT_UNIT = "(?!\\s*(?:$UNIT|percent|dollars?|bucks)\\b)(?!\\s*%)"
    private fun hour(w: String) = HOURS[w.lowercase()] ?: w.toInt()
    private fun mm(w: String) = "%02d".format(java.util.Locale.US, MINUTES[w.lowercase()] ?: 0)
    private fun rx(p: String) = Regex(p, RegexOption.IGNORE_CASE)

    private val N_AMPM = rx("\\b(\\d{1,4}(?:[:.\\- ]\\d{2})?|$HOUR_WORDS|$MIN_WORDS)\\s*([ap])\\.?\\s?m\\b\\.?")
    private val N_HALF = rx("\\bhalf past ($HOUR)\\b")
    private val N_QPAST = rx("\\b(?:a )?quarter (?:past|after) ($HOUR)\\b")
    private val N_QTO = rx("\\b(?:a )?quarter (?:to|til|till|of) ($HOUR)\\b")
    private val N_WORDS_AMPM = rx("\\b($HOUR_WORDS)[ -]($MIN_WORDS)(?=\\s*[ap]m\\b)")
    private val N_AT_WORDS = rx("\\bat ($HOUR_WORDS)[ -]($MIN_WORDS)\\b$NOT_UNIT")
    private val N_WORD_AMPM = rx("\\b($HOUR_WORDS)(?=\\s*[ap]m\\b)")
    private val N_AT_WORD = rx("\\bat ($HOUR_WORDS)\\b$NOT_UNIT")
    private val N_OCLOCK = rx("\\b($HOUR)\\s*o'?\\s?clock\\b(\\s*[ap]m\\b)?")
    private val N_DIGITS_AMPM = rx("(?<![\\d:.])(1[0-2]|0?[1-9])[.\\- ]?([0-5]\\d)(?=\\s*[ap]m\\b)")
    private val N_ALARM_FOR = rx("\\b(alarm|reminder)\\s+for\\s+(?=\\d)(?!\\d+(?:\\.\\d+)?\\s*$UNIT\\b)")
    private val N_HAS_CLOCK = rx("(?<![\\w:])$CLOCK(?!\\w)")
    private val N_AT_DIGITS = rx("\\b(at\\s+)(1\\d|2[0-3]|0?\\d)[.\\- ]?([0-5]\\d)(?![\\d.])$NOT_UNIT")
    private val N_PART = rx("\\b(?:in the|this)\\s+(morning|afternoon|evening)\\b|\\b(tonight)\\b|\\bat (night)\\b")
    private val N_PART_TIME = Regex("(?<![\\d:])((?:1[0-2]|0?[1-9]):[0-5]\\d|(?<=at )(?:1[0-2]|0?[1-9]))(?![\\d:])$NOT_UNIT")
    private val N_PART_CUT = rx("\\s*(?:\\b(?:in the|this)\\s+(?:morning|afternoon|evening)|\\btonight|\\bat night)\\b")
    private val N_HAS_AMPM = rx("\\d\\s*[ap]m\\b")

    /** Speech-to-text writes 3:30 pm as "3.30 pm", "330", "3 30 p.m.", "half past three"... Turn them into 3:30 pm. */
    fun normalizeTimes(text: String): String {
        var t = text.replace(N_AMPM) { it.groupValues[1] + " " + it.groupValues[2] + "m" }
        t = t.replace(N_HALF) { "${hour(it.groupValues[1])}:30" }
        t = t.replace(N_QPAST) { "${hour(it.groupValues[1])}:15" }
        t = t.replace(N_QTO) { "${(hour(it.groupValues[1]) + 10) % 12 + 1}:45" }
        t = t.replace(N_WORDS_AMPM) { "${hour(it.groupValues[1])}:${mm(it.groupValues[2])}" }
        t = t.replace(N_AT_WORDS) { "at ${hour(it.groupValues[1])}:${mm(it.groupValues[2])}" }
        t = t.replace(N_WORD_AMPM) { "${hour(it.groupValues[1])}" }
        t = t.replace(N_AT_WORD) { "at ${hour(it.groupValues[1])}" }
        t = t.replace(N_OCLOCK) { "${hour(it.groupValues[1])}:00${it.groupValues[2]}" }
        t = t.replace(N_DIGITS_AMPM) { "${it.groupValues[1]}:${it.groupValues[2]}" }
        t = t.replace(N_ALARM_FOR) { "${it.groupValues[1]} at " }
        if (!N_HAS_CLOCK.containsMatchIn(t)) N_AT_DIGITS.find(t)?.let { m ->
            t = t.replaceRange(m.range, "${m.groupValues[1]}${m.groupValues[2]}:${m.groupValues[3]}")
        }
        val part = N_PART.find(t)
        if (part != null && !N_HAS_AMPM.containsMatchIn(t)) N_PART_TIME.find(t)?.let { m ->
            val ap = if (part.groupValues[1].lowercase() == "morning") "am" else "pm"
            t = t.replaceRange(m.range, m.groupValues[1] + " " + ap)
            N_PART_CUT.find(t)?.let { c -> t = t.removeRange(c.range) }
        }
        return t
    }

    /** The answer to "when?": "3:30 pm", "at 330", "in ten minutes", "tomorrow at 9". Null if it's anything else. */
    fun timeAnswer(text: String, now: Long = System.currentTimeMillis()): Long? {
        var t = text.trim().trimEnd('.', '!', '?')
        t = t.replace(rx("^(?:um+|uh+|oh|yeah|yes|okay|ok|make it|how about|let'?s say|set it)\\b[ ,]*"), "")
        t = t.replace(rx("^(?:for|at)\\s+(?=\\d)(?!\\d+(?:\\.\\d+)?\\s*$UNIT\\b)"), "")
        rx("(?:in|for|after)?\\s*($DURATION)(?: from now)?").matchEntire(t)?.let { m -> return duration(m.groupValues[1])?.let { now + it } }
        if (!rx("^(?:at|tomorrow|noon|midnight)\\b").containsMatchIn(t)) t = "at $t"
        val r = reminder("remind me $t", now) as? Rem.Ok ?: return null
        return if (r.what == NO_TEXT && r.repeat == null) r.due else null
    }

    /** What a reminder with no time in it is about ("remind me to call mom" -> "Call mom"). */
    fun reminderSubject(text: String): String {
        val raw = text.trim().trimEnd('.', '!', '?')
        return LEAD.find(raw)?.let { cleanWhat(raw.substring(it.range.last + 1)) } ?: NO_TEXT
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

    // ------------------------------------------------------------ notes (the PC's skills/lists.py)
    sealed class Note {
        /** Your own words: "take a note: call the plumber". */
        data class Take(val text: String) : Note()
        /** Bolt writes one with the AI: "make notes on photosynthesis". */
        data class Write(val topic: String) : Note()
        /** Bolt writes one from what's on the phone's clipboard. */
        object Copied : Note()
        /** What Bolt just said: "save that as a note". */
        object SaveThat : Note()
        /** Open the Notes screen, showing the ones that match `find` (all if it's empty). */
        data class Open(val find: String) : Note()
        /** The flip-through notepad: "open my notepad". */
        object Pad : Note()
        /** "add to my note about the plumber: he's coming at 10", "add bring cash to my note about the plumber". */
        data class AddTo(val about: String, val extra: String) : Note()
        /** "add to this note: bring the ladder": the page open on the notepad, or the newest note. */
        data class AddThis(val extra: String) : Note()
    }

    private const val COPIED = "(?:what i(?:'ve| have)? (?:just )?copied|(?:my |the )?clipboard|this|the copied text)"
    private val NOTE_COPIED = Regex("\\b(?:make|write|take|turn|summari[sz]e|save)\\b.*\\bnotes?\\b.*\\b(?:on|of|from|about)\\s+$COPIED$|" +
        "\\bsummari[sz]e\\s+$COPIED\\s+(?:in)?to\\s+(?:a\\s+)?notes?$|\\bturn\\s+$COPIED\\s+into\\s+(?:a\\s+)?notes?$", RegexOption.IGNORE_CASE)
    private val NOTE_SAVE_THAT = Regex("\\b(?:save|keep|turn|put|make)\\s+(?:that|it|what you (?:just )?said)\\s+(?:as|in|into)\\s+(?:a\\s+)?notes?$|^note that$",
        RegexOption.IGNORE_CASE)
    private val NOTE_WRITE = Regex("\\b(?:make|write|give)\\s+(?:me\\s+)?(?:some\\s+|a few\\s+)?notes\\s+(?:on|about|for)\\s+(.+)$|" +
        "\\bwrite\\s+(?:me\\s+)?a\\s+note\\s+(?:on|about|explaining)\\s+(.+)$", RegexOption.IGNORE_CASE)
    private val NOTE_TAKE = Regex("(?:take|make|add|write) (?:a )?note(?: that)?[:,]?\\s+(.+)$|(?:jot|write) (?:that|this) down[:,]?\\s+(.+)$",
        RegexOption.IGNORE_CASE)
    private val NOTE_FIND = Regex("\\b(?:read|show|open|find|what'?s in)\\s+(?:me\\s+)?(?:my |the )?note\\s+(?:about|on|with|that says)\\s+(.+)$",
        RegexOption.IGNORE_CASE)
    private val NOTE_OPEN = Regex("\\b(?:read|what are|show|list|open|see) (?:me )?(?:all )?(?:of )?(?:my |the )?notes\\b|^(?:my )?notes$",
        RegexOption.IGNORE_CASE)

    private val NOTE_PAD = Regex("\\b(?:open|show|bring up|get|where'?s)\\s+(?:me\\s+)?(?:my |the |your )?(?:note ?pad|notes? ?book)\\b|^(?:my |the )?note ?pad$",
        RegexOption.IGNORE_CASE)
    private val NOTE_ADD_TO = Regex("\\badd\\s+(?:this\\s+|that\\s+)?(?:to|onto)\\s+(?:my |the )?note\\s+(?:about|on|called)\\s+(.+?)[:,]\\s*(.+)$", RegexOption.IGNORE_CASE)
    private val NOTE_ADD_TO2 = Regex("\\badd\\s+(.+?)\\s+(?:to|onto)\\s+(?:my |the )?note\\s+(?:about|on|called)\\s+(.+)$", RegexOption.IGNORE_CASE)
    private val NOTE_ADD_THIS = Regex("\\badd\\s+(?:to|onto)\\s+(?:this|that|the last|my last|the) (?:note|page)[:,]?\\s+(.+)$", RegexOption.IGNORE_CASE)
    private val NOTE_ADD_THIS2 = Regex("\\badd\\s+(.+?)\\s+(?:to|onto)\\s+(?:this|that|the last|my last) (?:note|page)$", RegexOption.IGNORE_CASE)

    /** A note command, the same wording the PC understands. Deleting and editing are on the Notes screen. */
    fun note(text: String): Note? {
        val t = text.trim().trimEnd('.', '!', '?')
        if (NOTE_PAD.containsMatchIn(t)) return Note.Pad
        NOTE_ADD_TO.find(t)?.let { m -> return Note.AddTo(m.groupValues[1].trim(), m.groupValues[2].trim()) }
        NOTE_ADD_TO2.find(t)?.let { m -> return Note.AddTo(m.groupValues[2].trim(), m.groupValues[1].trim()) }
        NOTE_ADD_THIS.find(t)?.let { m -> return Note.AddThis(m.groupValues[1].trim()) }
        NOTE_ADD_THIS2.find(t)?.let { m -> return Note.AddThis(m.groupValues[1].trim()) }
        if (NOTE_COPIED.containsMatchIn(t)) return Note.Copied
        if (NOTE_SAVE_THAT.containsMatchIn(t)) return Note.SaveThat
        NOTE_WRITE.find(t)?.let { m -> return Note.Write(m.groupValues.drop(1).first { it.isNotBlank() }.trim()) }
        NOTE_TAKE.find(t)?.let { m -> return Note.Take(m.groupValues.drop(1).first { it.isNotBlank() }.trim()) }
        NOTE_FIND.find(t)?.let { m -> return Note.Open(m.groupValues[1].trim()) }
        if (NOTE_OPEN.containsMatchIn(t)) return Note.Open("")
        return null
    }

    /** Notes with all of these words (the PC's notes.find). */
    fun findNotes(words: String, notes: List<NoteItem>): List<NoteItem> {
        val want = Regex("[\\w']+").findAll(words.lowercase()).map { it.value }
            .filter { it !in listOf("the", "a", "an", "my", "about", "on", "of") }.toList()
        if (want.isEmpty()) return notes
        return notes.filter { n -> want.all { it in n.text.lowercase() } }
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
