package com.boltbuddy.bolt

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Handler
import android.os.Looper
import com.google.android.gms.wearable.Asset
import com.google.android.gms.wearable.MessageEvent
import com.google.android.gms.wearable.PutDataMapRequest
import com.google.android.gms.wearable.Wearable
import com.google.android.gms.wearable.WearableListenerService
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream

/** Bolt on your watch (the watch app, ../watch). Uses the watch's own link to this phone (Wear OS Data Layer), so it only
 * works with a watch paired to this phone.
 *   phone → watch  data "/bolt/status": json (name, level, coins, needs, the next reminders) and "buddy" (his picture, PNG)
 *                  message "/bolt/say": what he answered
 *   watch → phone  message "/bolt/ask": something you said;  "/bolt/do": feed | nap | trick;  "/bolt/hello": send the status */
object WatchLink {
    private val main = Handler(Looper.getMainLooper())
    private var lastJson = ""
    private var lastLook = ""
    private var png: ByteArray? = null
    private var brain: ChatPanel? = null
    private var replyTo = ""
    @Volatile private var queued = false

    fun status(): JSONObject {
        val s = Pet.now()
        val feel = try { Feelings.now() } catch (_: Exception) { Faces.CONTENT }
        val mood = when {                               // the same mood his face shows (Feelings)
            s.napping -> "Napping 💤"
            feel == "grumpy" -> if (s.full < 12) "Grumpy, hungry 🍎" else "A bit grumpy 😤"
            feel == "sad" -> if (s.full < 30) "Hungry 🍎" else "Missing you 🥺"
            feel == "sleepy" -> "Sleepy 😴"
            feel == "curious" -> "Curious 👀"
            feel == "happy" -> "Happy 😊"
            else -> "Content 🙂"
        }
        val rem = JSONArray()
        Prefs.reminders().sortedBy { it.due }.take(3).forEach { rem.put(JSONObject().put("text", it.text).put("due", it.due)) }
        return JSONObject().put("name", Prefs.name).put("level", s.level).put("xp", s.xp).put("need", s.need()).put("coins", s.coins)
            .put("full", s.full.toInt()).put("energy", s.energy.toInt()).put("happy", s.happy.toInt()).put("napping", s.napping)
            .put("mood", mood).put("reminders", rem)
    }

    /** His picture, standing, with his hat on. */
    private fun picture(): ByteArray {
        val look = Prefs.look
        val feel = try { Feelings.now() } catch (_: Exception) { Faces.CONTENT }
        val key = look.toString() + Pet.hat + feel
        png?.let { if (key == lastLook) return it }
        val s = 8f
        val w = ((Robot.GRID_W + 2 * Robot.PAD_X) * s).toInt()
        val h = ((Robot.GRID_H + Robot.PAD_TOP + Robot.PAD_BOT) * s).toInt()
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val cv = Canvas(bmp)
        cv.translate(Robot.PAD_X * s, Robot.PAD_TOP * s)
        val p = Pose().apply { this.feel = feel; if (feel == "happy" || feel == Faces.CONTENT) arms = "wave" }
        Robot.draw(cv, s, p, look)
        PetArt.hat(cv, s, p, look["animal"] ?: "robot", Pet.hat)
        val out = ByteArrayOutputStream()
        bmp.compress(Bitmap.CompressFormat.PNG, 100, out)
        lastLook = key
        return out.toByteArray().also { png = it }
    }

    /** Send the watch how he's doing, if anything changed (at most every couple of seconds). */
    fun push(ctx: Context, force: Boolean = false) {
        if (queued && !force) return
        queued = true
        val app = ctx.applicationContext
        main.postDelayed({
            queued = false
            try {
                val j = status().toString()
                val pic = picture()
                if (j == lastJson && !force) return@postDelayed
                lastJson = j
                val req = PutDataMapRequest.create("/bolt/status").apply {
                    dataMap.putString("json", j)
                    dataMap.putAsset("buddy", Asset.createFromBytes(pic))
                    dataMap.putLong("at", if (force) System.currentTimeMillis() else 0L)
                }.asPutDataRequest().setUrgent()
                Wearable.getDataClient(app).putDataItem(req)
            } catch (_: Throwable) {}                   // no Google Play services or no watch: nothing to do
        }, if (force) 0L else 2000L)
    }

    fun say(ctx: Context, node: String, text: String) {
        try { Wearable.getMessageClient(ctx.applicationContext).sendMessage(node, "/bolt/say", text.toByteArray()) } catch (_: Throwable) {}
    }

    /** Something you said to the watch: he answers it the way he does in the chat, and the answer goes back to the watch. */
    fun ask(ctx: Context, node: String, text: String) = main.post {
        replyTo = node
        val app = ctx.applicationContext
        val b = brain ?: ChatPanel(app, home = false, out = { said -> say(app, replyTo, said) }).also { brain = it }
        if (b.busy) return@post say(app, node, "Hang on, I'm still thinking…")
        b.type(text)
    }

    fun act(ctx: Context, node: String, what: String) = main.post {
        val app = ctx.applicationContext
        val svc = BoltService.instance
        when (what) {
            "feed" -> {
                val s = Pet.now()
                val f = Pet.FOODS.firstOrNull { s.canEat(it) }
                    ?: return@post say(app, node, if (s.full > 90) "I'm stuffed! Maybe later." else "We don't have enough coins for food.")
                if (svc != null) svc.feed(f) else Pet.earn { eat(f) }
                say(app, node, "${f.emoji} Yum! Thanks!")
            }
            "nap" -> {
                if (svc != null) svc.toggleNap() else Pet.edit { napping = !napping }
                say(app, node, if (Pet.napping) "Goodnight… zzz" else "Good morning!")
            }
            "trick" -> {
                val name = Parse.TRICKS.keys.random()
                svc?.doTrick(name)
                say(app, node, "🤸 ${Parse.TRICKS[name]}!")
            }
        }
        push(app, force = true)
    }
}

/** The watch talking to this phone. */
class WatchListener : WearableListenerService() {
    override fun onMessageReceived(e: MessageEvent) {
        Prefs.init(this)
        if (BoltService.instance == null) try { BoltService.start(this) } catch (_: Exception) {}
        val text = String(e.data)
        when (e.path) {
            "/bolt/ask" -> WatchLink.ask(this, e.sourceNodeId, text)
            "/bolt/do" -> WatchLink.act(this, e.sourceNodeId, text)
            "/bolt/hello" -> WatchLink.push(this, force = true)
        }
    }
}
