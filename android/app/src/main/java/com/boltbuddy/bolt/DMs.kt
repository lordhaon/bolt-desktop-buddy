package com.boltbuddy.bolt

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.concurrent.CopyOnWriteArrayList

/**
 * Direct messages with bot friends. A DM travels as the existing sealed /hello (up to 1000 characters).
 * History stays on this phone only (app-private dm_history.json, last 300 per friend).
 */
object DMs {
    class Msg(val t: Double, val from: String, val text: String, var failed: Boolean = false)

    private lateinit var file: File
    private val logs = HashMap<String, MutableList<Msg>>()
    private val unread = HashMap<String, Int>()
    /** The chat screen that's open right now (its messages don't count as unread). */
    @Volatile var openFid: String? = null
    val watchers = CopyOnWriteArrayList<() -> Unit>()

    @Synchronized fun init(ctx: Context) {
        if (::file.isInitialized) return
        file = File(ctx.applicationContext.filesDir, "dm_history.json")
        try {
            val o = JSONObject(file.readText())
            o.optJSONObject("logs")?.let { l ->
                for (k in l.keys()) {
                    val a = l.getJSONArray(k)
                    logs[k] = (0 until a.length()).map { i ->
                        val m = a.getJSONObject(i)
                        Msg(m.optDouble("t"), m.optString("from"), m.optString("text"), m.optBoolean("failed"))
                    }.toMutableList()
                }
            }
            o.optJSONObject("unread")?.let { u -> for (k in u.keys()) unread[k] = u.optInt(k) }
        } catch (_: Exception) {}
    }

    @Synchronized private fun save() {
        try {
            val l = JSONObject()
            for ((k, v) in logs) l.put(k, JSONArray().apply {
                v.forEach { m -> put(JSONObject().put("t", m.t).put("from", m.from).put("text", m.text).apply { if (m.failed) put("failed", true) }) }
            })
            val tmp = File(file.path + ".tmp")
            tmp.writeText(JSONObject().put("logs", l).put("unread", JSONObject(unread as Map<*, *>)).toString())
            tmp.renameTo(file)
        } catch (_: Exception) {}
    }

    private fun changed() = watchers.forEach { try { it() } catch (_: Exception) {} }

    @Synchronized fun history(fid: String): List<Msg> = logs[fid]?.toList() ?: emptyList()
    @Synchronized fun unread(fid: String) = unread[fid] ?: 0

    @Synchronized fun markRead(fid: String) {
        if (unread.remove(fid) != null) { save(); changed() }
    }

    fun forget(fid: String) {
        synchronized(this) { logs.remove(fid); unread.remove(fid); save() }
        changed()
    }

    fun add(fid: String, from: String, text: String): Msg {
        val m = Msg(System.currentTimeMillis() / 1000.0, from, text)
        synchronized(this) {
            val log = logs.getOrPut(fid) { ArrayList() }
            log.add(m)
            while (log.size > 300) log.removeAt(0)
            if (from == "them" && openFid != fid) unread[fid] = (unread[fid] ?: 0) + 1
            save()
        }
        changed()
        return m
    }

    /** Send in the background. onDone(ok, error) runs on the sending thread. */
    fun send(fid: String, textIn: String, onDone: (Boolean, String) -> Unit = { _, _ -> }) {
        val text = textIn.trim().take(1000)
        if (text.isEmpty() || BotLink.friend(fid) == null) return
        val m = add(fid, "me", text)
        BoltService.instance?.dmSending(fid)          // a letter flies up into a portal (if he's on the stage and free)
        Thread({
            val err = try { BotLink.sayHello(fid, text); null } catch (e: Exception) { e.message ?: e.javaClass.simpleName }
            if (err != null) { synchronized(this) { m.failed = true; save() }; changed() }
            onDone(err == null, err ?: "")
        }, "bolt-dm-send").start()
    }
}
