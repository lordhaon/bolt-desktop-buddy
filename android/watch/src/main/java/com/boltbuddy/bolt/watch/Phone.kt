package com.boltbuddy.bolt.watch

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Handler
import android.os.Looper
import androidx.wear.tiles.TileService
import com.google.android.gms.tasks.Tasks
import com.google.android.gms.wearable.Asset
import com.google.android.gms.wearable.DataEventBuffer
import com.google.android.gms.wearable.DataItem
import com.google.android.gms.wearable.DataMapItem
import com.google.android.gms.wearable.MessageEvent
import com.google.android.gms.wearable.Wearable
import com.google.android.gms.wearable.WearableListenerService
import org.json.JSONObject
import java.io.File

/** The Bolt app on the paired phone (its WatchLink.kt): how he's doing, what he answers, and asking him things. */
object Phone {
    private val main = Handler(Looper.getMainLooper())
    /** The open screen, to show his answer and new status. */
    var onSay: ((String) -> Unit)? = null
    var onStatus: (() -> Unit)? = null

    fun status(ctx: Context): JSONObject? = ctx.getSharedPreferences("bolt", 0).getString("status", null)?.let {
        try { JSONObject(it) } catch (_: Exception) { null }
    }

    fun buddy(ctx: Context): Bitmap? = File(ctx.filesDir, "buddy.png").takeIf { it.exists() }?.let { BitmapFactory.decodeFile(it.path) }
    fun buddyBytes(ctx: Context): ByteArray? = File(ctx.filesDir, "buddy.png").takeIf { it.exists() }?.readBytes()
    fun version(ctx: Context) = ctx.getSharedPreferences("bolt", 0).getLong("ver", 0L)

    /** Keep what the phone sent, then refresh the tile and the open screen. */
    fun keep(ctx: Context, item: DataItem) {
        val map = DataMapItem.fromDataItem(item).dataMap
        val json = map.getString("json") ?: return
        map.getAsset("buddy")?.let { a -> bytes(ctx, a)?.let { File(ctx.filesDir, "buddy.png").writeBytes(it) } }
        val prefs = ctx.getSharedPreferences("bolt", 0)
        prefs.edit().putString("status", json).putLong("ver", prefs.getLong("ver", 0L) + 1).putLong("at", System.currentTimeMillis()).apply()
        TileService.getUpdater(ctx).requestUpdate(BoltTile::class.java)
        main.post { onStatus?.invoke() }
    }

    private fun bytes(ctx: Context, a: Asset): ByteArray? = try {
        Tasks.await(Wearable.getDataClient(ctx).getFdForAsset(a)).inputStream.use { it.readBytes() }
    } catch (_: Exception) { null }

    /** Ask for the latest (opening the app or the tile), in case one was missed. */
    fun refresh(ctx: Context) {
        val app = ctx.applicationContext
        Thread {
            try {
                val items = Tasks.await(Wearable.getDataClient(app).dataItems)
                items.forEach { if (it.uri.path == "/bolt/status") keep(app, it) }
                items.release()
            } catch (_: Exception) {}
            send(app, "/bolt/hello", "")
        }.start()
    }

    /** Send to the phone. done(false) when there's no phone to send to. */
    fun send(ctx: Context, path: String, text: String, done: ((Boolean) -> Unit)? = null) {
        val app = ctx.applicationContext
        Thread {
            val ok = try {
                val nodes = Tasks.await(Wearable.getNodeClient(app).connectedNodes)
                val node = nodes.firstOrNull { it.isNearby } ?: nodes.firstOrNull()
                if (node == null) false else { Tasks.await(Wearable.getMessageClient(app).sendMessage(node.id, path, text.toByteArray())); true }
            } catch (_: Exception) { false }
            main.post { done?.invoke(ok) }
        }.start()
    }

    /** His answer, with nobody looking at the screen: a notification. */
    fun notify(ctx: Context, text: String) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel("say", "Bolt's answers", NotificationManager.IMPORTANCE_DEFAULT))
        val open = PendingIntent.getActivity(ctx, 0, Intent(ctx, WatchActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val name = status(ctx)?.optString("name")?.ifEmpty { null } ?: "Bolt"
        nm.notify(5, android.app.Notification.Builder(ctx, "say").setSmallIcon(R.drawable.ic_bolt)
            .setContentTitle(name).setContentText(text).setStyle(android.app.Notification.BigTextStyle().bigText(text))
            .setContentIntent(open).setAutoCancel(true).build())
    }

    fun said(ctx: Context, text: String) = main.post {
        val show = onSay
        if (show != null) show(text) else notify(ctx, text)
    }
}

class PhoneListener : WearableListenerService() {
    override fun onDataChanged(events: DataEventBuffer) {
        events.forEach { if (it.dataItem.uri.path == "/bolt/status") Phone.keep(this, it.dataItem) }
    }

    override fun onMessageReceived(e: MessageEvent) {
        if (e.path == "/bolt/say") Phone.said(this, String(e.data))
    }
}
