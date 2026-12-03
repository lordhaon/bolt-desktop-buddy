package com.boltbuddy.bolt

import android.content.Context
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * The plugins on your own PC that you ticked for phones. They run there; one can have a page for the phone (PLUGINS.md), which is
 * kept here so it opens at once, and works without the PC if the plugin says so.
 */
object Plugins {
    data class Item(val key: String, val name: String, val icon: String, val about: String, val examples: List<String>, val hash: String, val offline: Boolean,
                    val kind: String = "") {
        val hasPage get() = hash.isNotEmpty()
        /** A game: its page goes under 🎮 Games too. The plugin says so (PHONE_KIND = "game"); an older PC doesn't send that,
         *  so then one called "games" (or "... game") counts. */
        val isGame get() = if (kind.isNotEmpty()) kind == "game" else GAMEY.containsMatchIn(name) || GAMEY.containsMatchIn(key.replace('_', ' '))
        /** Bolt Assist: a page of its own next to Reminders, Today and Home (PHONE_KIND = "display"). */
        val isDisplay get() = kind == "display" && hasPage
        /** Bolt Assist: a clock face drawn over his stage (PHONE_KIND = "face"). */
        val isFace get() = kind == "face" && hasPage
    }

    private val GAMEY = Regex("\\bgames?\\b", RegexOption.IGNORE_CASE)

    /** Plugin games with a page, for the Games button. */
    fun games(): List<Item> = all().filter { it.isGame && it.hasPage }

    private const val EVERY = 5 * 60_000L
    private const val MAX_SAVED = 200_000
    private val KEY = Regex("[A-Za-z0-9_-]{1,60}")
    private var dir: File? = null
    private var items: List<Item> = emptyList()
    private var home = ""
    private var last = 0L
    private var working = false
    /** The plugins screen, while it's open. */
    var onChange: (() -> Unit)? = null
    /** For the plugins screen: what went wrong last, or "". */
    var problem = ""; private set

    fun init(ctx: Context) {
        if (dir != null) return
        val d = File(ctx.applicationContext.filesDir, "plugins")
        d.mkdirs()
        dir = d
        try {
            val o = JSONObject(File(d, "list.json").readText())
            home = o.optString("home")
            items = parse(o.optJSONArray("items"))
        } catch (_: Exception) {}
    }

    fun parse(a: JSONArray?): List<Item> = (0 until minOf(a?.length() ?: 0, 40)).mapNotNull { i ->
        val o = a!!.optJSONObject(i) ?: return@mapNotNull null
        val key = o.optString("key")
        if (!KEY.matches(key)) return@mapNotNull null
        val ex = o.optJSONArray("examples")
        Item(key, o.optString("name", key).take(40), o.optString("icon", "🧩").take(4), o.optString("about").take(300),
            (0 until minOf(ex?.length() ?: 0, 8)).map { ex!!.optString(it).take(120) }.filter { it.isNotBlank() }, o.optString("hash").take(64), o.optBoolean("offline"),
            o.optString("kind").trim().lowercase().take(20))
    }.distinctBy { it.key }

    private fun json(l: List<Item>) = JSONArray(l.map {
        JSONObject().put("key", it.key).put("name", it.name).put("icon", it.icon).put("about", it.about).put("examples", JSONArray(it.examples))
            .put("hash", it.hash).put("offline", it.offline).put("kind", it.kind)
    })

    /** What your PC had last. Another PC's don't count. */
    fun all(): List<Item> = if (home.isNotEmpty() && home == Prefs.shareHome) items else emptyList()
    fun get(key: String) = all().firstOrNull { it.key == key }

    /** "games", "open games", "play games": the plugin with a page that's called that. */
    fun called(text: String, list: List<Item>): Item? {
        val t = norm(text).replace(Regex("^(?:please )?(?:open|show|start|play) (?:me )?(?:the |my )?"), "").removeSuffix(" plugin").removeSuffix(" page")
        return if (t.isEmpty()) null else list.firstOrNull { it.hasPage && norm(it.name) == t }
    }

    private fun norm(s: String) = s.lowercase().replace(Regex("[^\\p{L}\\p{N} ]+"), " ").replace(Regex("\\s+"), " ").trim()

    fun page(i: Item): String? = try { File(dir, "${i.key}.html").takeIf { it.exists() }?.readText() } catch (_: Exception) { null }

    /** Ask the PC what there is now and then, and fetch pages that are new or changed. now = don't wait. Main thread. */
    fun refresh(now: Boolean = false) {
        val d = dir ?: return
        val pc = Prefs.shareHome
        if (pc.isEmpty() || working || !BotLink.running || (!now && System.currentTimeMillis() - last < EVERY)) return
        working = true
        last = System.currentTimeMillis()
        val before = all()
        Thread({
            var got: List<Item>? = null
            var why = ""
            try {
                val o = BotLink.plugin(pc, JSONObject().put("op", "list"))
                if (o.optBoolean("ok")) got = parse(o.optJSONArray("items")).map { fetch(d, pc, it, before.firstOrNull { b -> b.key == it.key }) }
                else if (o.optString("error") == "off") { got = emptyList(); why = "off" }
            } catch (e: Exception) { why = e.message.orEmpty().ifEmpty { "away" } }
            val g = got
            val w = why
            Handler(Looper.getMainLooper()).post {
                working = false
                problem = w
                if (g != null && pc == Prefs.shareHome) keep(d, pc, g, before)
                onChange?.invoke()
            }
        }, "bolt-plugins").start()
    }

    /** Get its page if it's new or changed. If that doesn't work, what there was before is kept. */
    private fun fetch(d: File, pc: String, i: Item, old: Item?): Item {
        val f = File(d, "${i.key}.html")
        if (!i.hasPage || (old?.hash == i.hash && f.exists())) return i
        try {
            val p = BotLink.plugin(pc, JSONObject().put("op", "page").put("key", i.key))
            val html = p.optString("html")
            if (p.optBoolean("ok") && html.isNotEmpty()) {
                val t = File(d, "${i.key}.new")
                t.writeText(html)
                if (t.renameTo(f)) return i.copy(hash = p.optString("hash").take(64))
            }
        } catch (_: Exception) {}
        return i.copy(hash = old?.hash?.takeIf { f.exists() } ?: "")
    }

    private fun keep(d: File, pc: String, g: List<Item>, before: List<Item>) {
        items = g
        home = pc
        try {
            File(d, "list.json").writeText(JSONObject().put("home", pc).put("items", json(g)).toString())
            val want = g.filter { it.hasPage }.map { "${it.key}.html" }
            d.listFiles()?.forEach { f -> if (f.name.endsWith(".html") && f.name !in want) f.delete() }
        } catch (_: Exception) {}
        val new = g.filter { i -> i.hasPage && before.none { it.key == i.key && it.hasPage } }
        if (new.isNotEmpty() && onChange == null)
            BoltService.instance?.say("${new.joinToString(", ") { it.icon + " " + it.name }} came from your PC! Long-press me, then Plugins.", 7)
    }

    // ------------------------------------------------------------ what pages keep on the phone
    private fun store(ctx: Context) = ctx.applicationContext.getSharedPreferences("plugin_data", Context.MODE_PRIVATE)

    fun load(ctx: Context, key: String): String = store(ctx).getString(key, null) ?: "{}"
    fun save(ctx: Context, key: String, json: String): Boolean {
        if (json.length > MAX_SAVED) return false
        store(ctx).edit().putString(key, json).apply()
        return true
    }

    // ------------------------------------------------------------ the page as it's shown
    /** Nothing from outside: no scripts, pictures, fonts or requests that aren't in the page itself. */
    const val CSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; font-src data:; form-action 'none'; base-uri 'none'"

    fun wrap(html: String, colors: Map<String, String>, bot: String, saved: String, transparent: Boolean = false): String {
        // (safe inside a script: what's in it can't end it)
        fun js(s: String) = JSONObject.quote(s).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        val css = ":root{" + colors.entries.joinToString("") { "--${it.key}:${it.value};" } + "}html{background:var(--bg);color:var(--text);font-family:sans-serif;-webkit-text-size-adjust:100%}" +
            (if (transparent) "html,body{background:transparent!important}" else "")
        val head = "<meta charset=\"utf-8\"><meta http-equiv=\"Content-Security-Policy\" content=\"$CSP\">" +
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><style>$css</style><script>" +
            "(function(){var n=window.BoltNative,w={},k=0,d={};try{d=JSON.parse(${js(saved)})}catch(e){}" +
            "window.__bolt=function(i,ok,s){var p=w[i];delete w[i];if(!p)return;if(ok){var v=null;try{v=JSON.parse(s)}catch(e){}p[0](v)}else p[1](new Error(s))};" +
            "window.Bolt={name:${js(bot)},call:function(a,b){return new Promise(function(y,x){var i=++k;w[i]=[y,x];n.call(i,String(a),JSON.stringify(b===undefined?null:b))})}," +
            "say:function(t){n.say(String(t))},save:function(a,v){d[a]=v;return n.save(JSON.stringify(d))},load:function(a){return a in d?d[a]:null}," +
            "online:function(){return n.online()},effect:function(e,s){n.effect(String(e),+s||0)},vibrate:function(m){n.vibrate(+m||20)},close:function(){n.close()}}})();</script>"
        val at = (Regex("<head\\b[^>]*>", RegexOption.IGNORE_CASE).find(html) ?: Regex("<!doctype[^>]*>(?:\\s*<html[^>]*>)?", RegexOption.IGNORE_CASE).find(html))?.range?.last
            ?: return "<!doctype html>$head$html"
        return html.substring(0, at + 1) + head + html.substring(at + 1)
    }
}
