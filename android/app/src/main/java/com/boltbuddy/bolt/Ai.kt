package com.boltbuddy.bolt

import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Chat with the Ollama server (same one the PC Bolt uses). Callbacks arrive on the main thread. */
object Ai {
    private val main = Handler(Looper.getMainLooper())

    /** What your buddy is, like the PC's animal blurbs. */
    private fun buddy(): String = Art.about(Robot.fullLook(Prefs.look))?.takeIf { it.first.isNotBlank() }?.let { (label, robot) ->
        "a tiny pixel-art ${label.lowercase()}" + if (robot) " robot with jets" else " (you do everything with cute magic)"
    } ?: when (val kind = Robot.fullLook(Prefs.look)["animal"]!!) {
        "axolotl" -> "a tiny pixel-art axolotl with feathery gills that wiggle when you're happy, little front paws and tiny " +
            "wings for flying (you say 'blub' sometimes, and do everything with cute magic)"
        "bunny" -> "a tiny pixel-art bunny with long floppy ears, a cotton-ball tail and tiny wings for flying (you do everything with cute magic)"
        "frog" -> "a tiny pixel-art frog with big bulgy eyes, a puffy throat and tiny wings for flying (you say 'ribbit' sometimes, " +
            "and do everything with cute magic)"
        in Robots.NAMES -> "a tiny pixel-art ${kind} robot with jets"
        else -> "a tiny pixel-art robot with rocket boots"
    }

    fun systemPrompt(): String = "You are ${Prefs.name}, ${buddy()} who lives on the " +
        "user's phone screen, walking along the bottom. ${Robots.blurb(Robot.fullLook(Prefs.look)["animal"]!!)}${Pet.mood()}${Prefs.personality} Keep replies short (1-3 sentences) unless " +
        "asked for detail. Reminders and tricks are handled by your app, not by you: never claim you set a reminder. " +
        "If the user wants one, tell them to say 'remind me in 10 minutes to stretch'. " +
        "Current date and time: ${SimpleDateFormat("EEEE, MMMM d yyyy, h:mm a", Locale.getDefault()).format(Date())}." + Chats.prompt()

    /** Answer the conversation in a chat tab (Chats.kt), which already has what you just said. */
    fun chat(tab: String, onToken: (String) -> Unit, onDone: (String) -> Unit, onError: (String) -> Unit) {
        val msgs = JSONArray().put(JSONObject().put("role", "system").put("content", systemPrompt()))
        Chats.history(tab).forEach { (r, c) -> msgs.put(JSONObject().put("role", r).put("content", c)) }
        stream(msgs, onToken, onDone, onError)
    }

    /** A quiet one-off question with its own instructions (learning about you). */
    fun ask(system: String, prompt: String, temperature: Double, onDone: (String) -> Unit, onError: (String) -> Unit) {
        val msgs = JSONArray().put(JSONObject().put("role", "system").put("content", system))
            .put(JSONObject().put("role", "user").put("content", prompt))
        stream(msgs, {}, onDone, onError, temperature = temperature)
    }

    fun oneLiner(prompt: String, onDone: (String) -> Unit, onError: (String) -> Unit) {
        val msgs = JSONArray().put(JSONObject().put("role", "system").put("content", systemPrompt()))
            .put(JSONObject().put("role", "user").put("content", prompt))
        stream(msgs, {}, onDone, onError, temperature = 1.1)
    }

    /** Write a note (the PC's skills/lists.py WRITER): a title line, then short points. */
    const val WRITER = "You write short, useful notes. Reply with only the note: a short title on the first line (no # or quotes), then 3 to " +
        "8 short points, each on its own line starting with \"• \". Plain text, no intro and no sign-off."

    fun note(ask: String, onDone: (String) -> Unit, onError: (String) -> Unit) {
        val msgs = JSONArray().put(JSONObject().put("role", "system").put("content", WRITER))
            .put(JSONObject().put("role", "user").put("content", ask))
        stream(msgs, {}, { full -> onDone(full.removePrefix("```").removeSuffix("```").trim()) }, onError, temperature = 0.4)
    }

    private fun stream(msgs: JSONArray, onToken: (String) -> Unit, onDone: (String) -> Unit, onError: (String) -> Unit,
                       temperature: Double? = null) {
        Thread {
            val sb = StringBuilder()
            try {
                val conn = URL(Prefs.ollamaUrl + "/api/chat").openConnection() as HttpURLConnection
                conn.requestMethod = "POST"
                conn.connectTimeout = 6000
                conn.readTimeout = 120000
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json")
                val body = JSONObject().put("model", Prefs.ollamaModel).put("messages", msgs).put("stream", true)
                temperature?.let { body.put("options", JSONObject().put("temperature", it)) }
                conn.outputStream.use { it.write(body.toString().toByteArray()) }
                if (conn.responseCode != 200) throw RuntimeException("server said ${conn.responseCode}")
                conn.inputStream.bufferedReader().useLines { lines ->
                    for (line in lines) {
                        if (line.isBlank()) continue
                        val o = JSONObject(line)
                        val piece = o.optJSONObject("message")?.optString("content") ?: ""
                        if (piece.isNotEmpty()) {
                            sb.append(piece)
                            val snap = sb.toString()
                            main.post { onToken(snap) }
                        }
                        if (o.optBoolean("done")) break
                    }
                }
                val full = sb.toString().trim()
                main.post { onDone(full) }
            } catch (e: Exception) {
                val msg = "I can't reach my brain at ${Prefs.ollamaUrl}. Are you on the same Wi-Fi? (${e.message})"
                main.post { onError(msg) }
            }
        }.start()
    }

    /** For the setup screen: list models on the server, or throw. */
    fun test(): String {
        val conn = URL(Prefs.ollamaUrl + "/api/tags").openConnection() as HttpURLConnection
        conn.connectTimeout = 5000
        conn.readTimeout = 8000
        val o = JSONObject(conn.inputStream.bufferedReader().readText())
        val models = o.getJSONArray("models")
        return List(models.length()) { models.getJSONObject(it).getString("name") }.joinToString(", ")
    }
}
