package com.boltbuddy.bolt

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.security.MessageDigest
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.UUID

/** The Game Boy's own settings and records (its own file, so the main prefs stay small). */
object GbaStore {
    const val ROMM_DEFAULT = ""
    val LEVELS = listOf("Off", "Quiet", "Normal", "Chatty")
    private lateinit var sp: SharedPreferences
    fun init(c: Context) { if (!::sp.isInitialized) sp = c.applicationContext.getSharedPreferences("gameboy", Context.MODE_PRIVATE) }

    var rommUrl: String get() = sp.getString("romm_url", ROMM_DEFAULT) ?: ROMM_DEFAULT
        set(v) = sp.edit().putString("romm_url", v.trim().trimEnd('/')).apply()
    var rommToken: String get() = sp.getString("romm_token", "") ?: ""
        set(v) = sp.edit().putString("romm_token", v.trim()).apply()
    var sync: Boolean get() = sp.getBoolean("sync", true); set(v) = sp.edit().putBoolean("sync", v).apply()
    var commentary: String get() = sp.getString("commentary", "Normal").takeIf { it in LEVELS } ?: "Normal"
        set(v) = sp.edit().putString("commentary", v).apply()
    var vision: Boolean get() = sp.getBoolean("vision", true); set(v) = sp.edit().putBoolean("vision", v).apply()
    var xpOn: Boolean get() = sp.getBoolean("xp", true); set(v) = sp.edit().putBoolean("xp", v).apply()
    var controlsAlpha: Int get() = sp.getInt("alpha", 150); set(v) = sp.edit().putInt("alpha", v).apply()

    /** The games you've downloaded or added: [{file, title, romm:{...}?, last}] */
    fun games(): List<JSONObject> = try {
        val a = JSONArray(sp.getString("games", "[]")); (0 until a.length()).map { a.getJSONObject(it) }
    } catch (_: Exception) { emptyList() }

    fun putGame(g: JSONObject) {
        val all = games().filter { it.optString("file") != g.optString("file") } + g
        sp.edit().putString("games", JSONArray(all).toString()).apply()
    }

    fun removeGame(file: String) = sp.edit().putString("games", JSONArray(games().filter { it.optString("file") != file }).toString()).apply()

    fun played(file: String): Boolean = sp.getBoolean("played:$file", false)
    fun markPlayed(file: String) = sp.edit().putBoolean("played:$file", true).apply()

    /** What we last synced for a RomM game: sav_seen, sav_hash, state_seen, state_hash. */
    fun syncBox(romId: Int): JSONObject = try { JSONObject(sp.getString("sync:$romId", "{}")!!) } catch (_: Exception) { JSONObject() }
    fun putSyncBox(romId: Int, o: JSONObject) = sp.edit().putString("sync:$romId", o.toString()).apply()

    /** XP from games today (40 at most, like the PC). */
    fun xpToday(): Int = if (sp.getString("xp_day", "") == today()) sp.getInt("xp_got", 0) else 0
    fun addXpToday(n: Int) = sp.edit().putString("xp_day", today()).putInt("xp_got", xpToday() + n).apply()
    private fun today() = SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date())

    fun dir(c: Context, what: String) = File(c.filesDir, "gameboy/$what").apply { mkdirs() }
}

class RommException(msg: String) : IOException(msg)

/** RomM's API (5.x): find Game Boy games, download them, sync saves and states. Blocking: background threads only. */
class Romm(private val base: String, private val token: String) {
    data class Rom(val id: Int, val name: String, val fsName: String, val platform: String, val platformId: Int, val size: Long, val multi: Boolean) {
        fun json(): JSONObject = JSONObject().put("id", id).put("name", name).put("fs_name", fsName).put("platform", platform)
            .put("platform_id", platformId).put("size", size).put("multi", multi)
        companion object {
            fun of(o: JSONObject) = Rom(o.getInt("id"), o.optString("name").ifBlank { o.optString("fs_name") }, o.getString("fs_name"),
                o.optString("platform_slug", o.optString("platform")).lowercase(), o.optInt("platform_id"),
                o.optLong("fs_size_bytes", o.optLong("size")), o.optBoolean("has_multiple_files", o.optBoolean("multi")))
        }
    }
    data class Platform(val id: Int, val slug: String, val name: String, val count: Int)

    val ready get() = base.isNotBlank() && token.isNotBlank()

    private fun open(path: String, method: String = "GET", timeout: Int = 25_000): HttpURLConnection {
        if (!ready) throw RommException("Add your RomM token first.")
        val c = URL(base.trimEnd('/') + path).openConnection() as HttpURLConnection
        c.requestMethod = method
        c.connectTimeout = 12_000; c.readTimeout = timeout
        c.setRequestProperty("Authorization", "Bearer $token")
        c.setRequestProperty("Accept", "application/json")
        return c
    }

    private fun check(c: HttpURLConnection) {
        val code = try { c.responseCode } catch (e: IOException) { throw RommException("Can't reach RomM at $base (${e.message}).") }
        when {
            code == 401 || code == 403 -> throw RommException("RomM said no: check the token (it needs roms.read, platforms.read, assets.read and assets.write).")
            code == 404 -> throw RommException("RomM couldn't find that.")
            code >= 400 -> throw RommException("RomM answered $code.")
        }
    }

    private fun json(path: String): Any {
        val c = open(path)
        try { check(c); return c.inputStream.bufferedReader().readText().let { if (it.trimStart().startsWith("[")) JSONArray(it) else JSONObject(it) } }
        finally { c.disconnect() }
    }

    private fun bytes(path: String): ByteArray {
        val c = open(path, timeout = 60_000)
        try { check(c); return c.inputStream.readBytes() } finally { c.disconnect() }
    }

    fun platforms(): List<Platform> {
        val a = json("/api/platforms") as JSONArray
        val order = SLUGS.withIndex().associate { it.value to it.index }
        return (0 until a.length()).map { a.getJSONObject(it) }.mapNotNull { p ->
            val slug = p.optString("slug").lowercase().ifBlank { p.optString("fs_slug").lowercase() }
            val fs = p.optString("fs_slug").lowercase()
            if ((slug in SLUGS || fs in SLUGS) && p.optInt("rom_count", 1) > 0)
                Platform(p.getInt("id"), if (slug in SLUGS) slug else fs,
                    p.optString("display_name").ifBlank { p.optString("custom_name").ifBlank { p.optString("name") } }, p.optInt("rom_count"))
            else null
        }.sortedBy { order[it.slug] ?: 9 }
    }

    fun roms(platformIds: List<Int>, search: String = "", limit: Int = 500): List<Rom> {
        val q = StringBuilder("/api/roms?limit=$limit&offset=0&order_by=name&order_dir=asc&with_char_index=false" +
            "&with_rom_id_index=false&with_filter_values=false&with_files=false")
        platformIds.forEach { q.append("&platform_ids=").append(it) }
        if (search.isNotBlank()) q.append("&search_term=").append(URLEncoder.encode(search, "UTF-8"))
        val page = json(q.toString())
        val items = if (page is JSONObject) page.optJSONArray("items") ?: JSONArray() else page as JSONArray
        return (0 until items.length()).map { items.getJSONObject(it) }
            .filter { it.optBoolean("has_file_on_disk", true) && !it.optBoolean("missing_from_fs") }
            .map { Rom.of(it) }
    }

    /** Download the game (once) into dir. -> the file. */
    fun download(rom: Rom, dir: File, progress: (Long, Long) -> Unit): File {
        dir.mkdirs()
        val name = rom.fsName + if (rom.multi && !rom.fsName.lowercase().endsWith(".zip")) ".zip" else ""
        val dest = File(dir, name)
        if (dest.exists() && dest.length() > 0) return dest
        val c = open("/api/roms/${rom.id}/content/" + URLEncoder.encode(rom.fsName, "UTF-8").replace("+", "%20"), timeout = 120_000)
        try {
            check(c)
            val total = c.contentLengthLong.takeIf { it > 0 } ?: rom.size
            val part = File(dir, "$name.part")
            c.inputStream.use { inp -> part.outputStream().use { out ->
                val b = ByteArray(65536); var got = 0L
                while (true) { val n = inp.read(b); if (n < 0) break; out.write(b, 0, n); got += n; progress(got, total) }
            } }
            if (!part.renameTo(dest)) throw RommException("Couldn't save the game.")
            return dest
        } finally { c.disconnect() }
    }

    fun saves(romId: Int) = json("/api/saves?rom_id=$romId") as JSONArray
    fun states(romId: Int) = json("/api/states?rom_id=$romId") as JSONArray
    fun saveContent(id: Int) = bytes("/api/saves/$id/content")
    fun stateContent(id: Int) = bytes("/api/states/$id/content")

    /** A new save / state on the server (never replaces one: RomM keeps the history). -> its JSON. */
    fun add(kind: String, romId: Int, fileName: String, content: ByteArray): JSONObject {
        val (path, field) = if (kind == "sav") "/api/saves" to "saveFile" else "/api/states" to "stateFile"
        val b = UUID.randomUUID().toString().replace("-", "")
        val c = open("$path?rom_id=$romId&emulator=mgba", "POST", 60_000)
        c.doOutput = true
        c.setRequestProperty("Content-Type", "multipart/form-data; boundary=$b")
        try {
            c.outputStream.use { o ->
                o.write("--$b\r\nContent-Disposition: form-data; name=\"$field\"; filename=\"${fileName.replace("\"", "'")}\"\r\nContent-Type: application/octet-stream\r\n\r\n".toByteArray())
                o.write(content)
                o.write("\r\n--$b--\r\n".toByteArray())
            }
            check(c)
            return JSONObject(c.inputStream.bufferedReader().readText())
        } finally { c.disconnect() }
    }

    companion object {
        val SLUGS = listOf("gba", "gb", "gbc", "sgb")

        fun mine() = Romm(GbaStore.rommUrl, GbaStore.rommToken)

        /** The most recently updated save / state, whatever it's called (.srm, .sav, .state0, .state.auto…). */
        fun newest(a: JSONArray): JSONObject? = (0 until a.length()).map { a.getJSONObject(it) }
            .filter { it.optLong("file_size_bytes", 1) > 0 && !it.optBoolean("missing_from_fs") }
            .maxByOrNull { it.optString("updated_at") }

        fun digest(f: File): String = if (!f.exists()) "" else
            MessageDigest.getInstance("SHA-1").digest(f.readBytes()).joinToString("") { "%02x".format(it) }

        /** Before playing: bring down RomM's newest save and state if they changed there since we last synced.
         *  A local save that would be replaced is kept as <game>.sav.before-romm. */
        fun pull(rom: Int, sav: File, state: File) {
            val r = mine()
            val box = GbaStore.syncBox(rom)
            for ((kind, local) in listOf("sav" to sav, "state" to state)) {
                val list = if (kind == "sav") r.saves(rom) else r.states(rom)
                val remote = newest(list) ?: continue
                val seen = "${remote.getInt("id")}@${remote.optString("updated_at")}"
                if (box.optString("${kind}_seen") == seen && local.exists()) continue
                val data = if (kind == "sav") r.saveContent(remote.getInt("id")) else r.stateContent(remote.getInt("id"))
                if (local.exists()) {
                    val old = local.readBytes()
                    if (!old.contentEquals(data)) File(local.path + ".before-romm").writeBytes(old)
                }
                local.parentFile?.mkdirs()
                local.writeBytes(data)
                box.put("${kind}_seen", seen)
            }
            box.put("sav_hash", digest(sav)).put("state_hash", digest(state))
            GbaStore.putSyncBox(rom, box)
        }

        /** After playing: send what changed. -> "save", "save and save state", or "" */
        fun push(rom: Int, sav: File, state: File, stem: String): String {
            val r = mine()
            val box = GbaStore.syncBox(rom)
            val stamp = SimpleDateFormat("yyyy-MM-dd_HH-mm-ss", Locale.US).apply { timeZone = TimeZone.getTimeZone("UTC") }.format(Date())
            val sent = ArrayList<String>()
            for ((kind, local, ext) in listOf(Triple("sav", sav, "srm"), Triple("state", state, "state"))) {
                val h = digest(local)
                if (h.isEmpty() || h == box.optString("${kind}_hash")) continue
                val res = r.add(kind, rom, "$stem [$stamp].$ext", local.readBytes())
                box.put("${kind}_seen", "${res.optInt("id")}@${res.optString("updated_at")}").put("${kind}_hash", h)
                sent.add(if (kind == "sav") "save" else "save state")
            }
            GbaStore.putSyncBox(rom, box)
            return sent.joinToString(" and ")
        }
    }
}
