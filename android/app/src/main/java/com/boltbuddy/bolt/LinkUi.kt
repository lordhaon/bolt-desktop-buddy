package com.boltbuddy.bolt

import android.app.DownloadManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import android.os.Handler
import android.os.Looper
import java.io.File
import java.util.concurrent.ConcurrentHashMap

/** Bot-friends notifications, prompts and Bolt's little delivery animations. Lives inside BoltService. */
class LinkUi(private val svc: BoltService) : BotLink.Listener {
    companion object {
        const val CH_ASK = "bolt_link_ask"
        const val CH_XFER = "bolt_link_xfer"

        fun size(b: Long): String = when {
            b >= 1L shl 30 -> "%.1f GB".format(b / (1L shl 30).toDouble())
            b >= 1L shl 20 -> "%.1f MB".format(b / (1L shl 20).toDouble())
            b >= 1L shl 10 -> "%.0f KB".format(b / 1024.0)
            else -> "$b bytes"
        }
    }

    private val main = Handler(Looper.getMainLooper())
    private val nm = svc.getSystemService(NotificationManager::class.java)
    private val tokenFriend = ConcurrentHashMap<String, String>()     // incoming token -> friend name
    private val jobFiles = ConcurrentHashMap<String, List<File>>()    // outgoing job -> cache copies to delete

    init {
        nm.createNotificationChannel(NotificationChannel(CH_ASK, "Bot friends: requests", NotificationManager.IMPORTANCE_HIGH))
        nm.createNotificationChannel(NotificationChannel(CH_XFER, "Bot friends: transfers", NotificationManager.IMPORTANCE_LOW))
    }

    private fun nid(token: String) = 1000 + (token.hashCode() and 0xffff)

    private fun decideIntent(token: String, yes: Boolean) = PendingIntent.getService(svc, nid(token) * 2 + if (yes) 1 else 0,
        Intent(svc, BoltService::class.java).setAction("link_decide").putExtra("token", token).putExtra("yes", yes),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    private fun promptIntent(extras: Intent.() -> Unit) = Intent(svc, LinkPromptActivity::class.java)
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_MULTIPLE_TASK).apply(extras)

    private fun base(ch: String, title: String, text: String) = Notification.Builder(svc, ch)
        .setSmallIcon(R.drawable.ic_bolt).setContentTitle(title).setContentText(text)
        .setStyle(Notification.BigTextStyle().bigText(text))

    /** Show the prompt as a dialog too when Bolt is visible (app open, or roaming). */
    private fun popPrompt(i: Intent) {
        if (svc.stage == null && !svc.floating) return
        try { svc.startActivity(i) } catch (_: Exception) {}
    }

    // ------------------------------------------------------------ incoming
    override fun onPairRequest(r: BotLink.PairReq) = main.post {
        val text = "From ${r.host.ifEmpty { r.ip }}. Code: ${r.code}\nOnly say yes if ${r.name} shows the same code."
        nm.notify(nid(r.token), base(CH_ASK, "🤝 ${r.name} wants to be friends", text)
            .setCategory(Notification.CATEGORY_MESSAGE).setTimeoutAfter(90_000)
            .setContentIntent(PendingIntent.getActivity(svc, nid(r.token), promptIntent {
                putExtra("kind", "pair"); putExtra("token", r.token); putExtra("name", r.name); putExtra("code", r.code); putExtra("host", r.host)
            }, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
            .addAction(Notification.Action.Builder(null, "Be friends", decideIntent(r.token, true)).build())
            .addAction(Notification.Action.Builder(null, "No", decideIntent(r.token, false)).build()).build())
        popPrompt(promptIntent { putExtra("kind", "pair"); putExtra("token", r.token); putExtra("name", r.name); putExtra("code", r.code); putExtra("host", r.host) })
        svc.say("${r.name} wants to be friends! Code ${r.code}.", 6, speak = svc.stage != null || svc.floating)
    }.let {}

    override fun onOffer(o: BotLink.Offer) = main.post {
        val what = if (o.files.size == 1) o.files[0].name else "${o.files.size} files"
        if (o.reason != null) {
            nm.notify(nid(o.token), base(CH_XFER, "${o.name} tried to send $what", "Couldn't take it: ${o.reason}").build())
            return@post
        }
        tokenFriend[o.token] = o.name
        if (o.auto) { progress(o.token, 0f); return@post }
        val list = o.files.take(6).joinToString("\n") { "• ${it.name} (${size(it.size)})" } + if (o.files.size > 6) "\n…" else ""
        val warn = if (o.risky.isNotEmpty()) "\n⚠ ${o.risky.joinToString()} could change or harm your phone. Only accept if you expected it." else ""
        val text = "$list$warn"
        nm.notify(nid(o.token), base(CH_ASK, "📦 ${o.name} wants to send $what (${size(o.total)})", text)
            .setCategory(Notification.CATEGORY_MESSAGE).setTimeoutAfter(120_000)
            .setContentIntent(PendingIntent.getActivity(svc, nid(o.token), promptIntent {
                putExtra("kind", "offer"); putExtra("token", o.token); putExtra("name", o.name); putExtra("text", text)
                putExtra("title", "${o.name} wants to send $what (${size(o.total)})")
            }, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
            .addAction(Notification.Action.Builder(null, "Accept", decideIntent(o.token, true)).build())
            .addAction(Notification.Action.Builder(null, "Decline", decideIntent(o.token, false)).build()).build())
        popPrompt(promptIntent {
            putExtra("kind", "offer"); putExtra("token", o.token); putExtra("name", o.name); putExtra("text", text)
            putExtra("title", "${o.name} wants to send $what (${size(o.total)})")
        })
        svc.say("${o.name} wants to send you $what!", 5, speak = false)
    }.let {}

    /** Called when the user answers from the notification or the dialog. */
    fun answered(token: String, yes: Boolean) {
        BotLink.decide(token, yes)
        nm.cancel(nid(token))
        LinkPromptActivity.closeFor(token)
        if (yes && tokenFriend.containsKey(token)) progress(token, 0f)
    }

    private fun progress(token: String, frac: Float) {
        val who = tokenFriend[token] ?: "a friend"
        nm.notify(nid(token), Notification.Builder(svc, CH_XFER).setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle("Receiving from $who").setContentText("${(frac * 100).toInt()}%")
            .setProgress(100, (frac * 100).toInt(), frac <= 0f).setOngoing(true).setOnlyAlertOnce(true).build())
    }

    override fun onProgress(token: String, frac: Float) = main.post { progress(token, frac) }.let {}

    override fun onReceived(r: BotLink.Received) = main.post {
        tokenFriend.remove(r.token)
        val first = r.uris.first()
        val open = Intent(Intent.ACTION_VIEW).setDataAndType(first, Inbox.mimeOf(r.names.first()))
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        val what = if (r.names.size == 1) r.names[0] else "${r.names.size} files"
        // watching Bolt in the app? no heads-up banner (it would cover the portal); it still lands in the shade
        val b = base(if (svc.stage != null) CH_XFER else CH_ASK, "📥 Got $what from ${r.name}", r.names.joinToString("\n") + "\nSaved in Downloads › Bolt Inbox")
            .setAutoCancel(true)
            .setContentIntent(PendingIntent.getActivity(svc, nid(r.token), open, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
            .addAction(Notification.Action.Builder(null, "Downloads", PendingIntent.getActivity(svc, nid(r.token) + 1,
                Intent(DownloadManager.ACTION_VIEW_DOWNLOADS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE)).build())
        nm.cancel(nid(r.token))
        nm.notify(nid(r.token) + 7, b.build())
        svc.linkReceiveAnim(r.fid, r.name, what)
    }.let {}

    override fun onReceiveFailed(token: String, msg: String) = main.post {
        val who = tokenFriend.remove(token) ?: "a friend"
        nm.cancel(nid(token))
        nm.notify(nid(token) + 7, base(CH_XFER, "Receiving from $who failed", msg).setAutoCancel(true).build())
    }.let {}

    override fun onMessage(fid: String, name: String, text: String) {
        DMs.add(fid, "them", text)
        main.post {
            if (DMs.openFid != fid) {
                val open = Intent(svc, DMActivity::class.java).putExtra("fid", fid).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                val n = DMs.unread(fid)
                nm.notify(DMActivity.notifId(fid), base(CH_ASK, "💬 $name" + if (n > 1) " ($n new)" else "", text)
                    .setCategory(Notification.CATEGORY_MESSAGE).setAutoCancel(true)
                    .setContentIntent(PendingIntent.getActivity(svc, DMActivity.notifId(fid), open,
                        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)).build())
            }
            svc.dmArrived(fid, name, text)
        }
    }

    // ------------------------------------------------------------ outgoing
    /** Send already-copied files (they get deleted afterwards). */
    fun send(fid: String, files: List<File>) {
        val job = "job" + System.nanoTime()
        jobFiles[job] = files
        val items = files.map { f -> BotLink.SendItem(f.name, f.length()) { f.inputStream() } }
        Thread({ BotLink.sendFiles(fid, items, job) }, "bolt-link-send").start()
    }

    override fun onSendStatus(job: String, fid: String, state: String, frac: Float, msg: String) = main.post {
        val who = BotLink.display(fid)
        val id = nid(job)
        when (state) {
            "waiting", "sending" -> {
                if (state == "waiting") svc.linkSendAnim(who)
                nm.notify(id, Notification.Builder(svc, CH_XFER).setSmallIcon(android.R.drawable.stat_sys_upload)
                    .setContentTitle(if (state == "waiting") "Waiting for $who to accept…" else "Sending to $who")
                    .setContentText(if (state == "waiting") "They need to tap Accept" else "${(frac * 100).toInt()}% · $msg")
                    .setProgress(100, (frac * 100).toInt(), state == "waiting").setOngoing(true).setOnlyAlertOnce(true).build())
            }
            else -> {
                jobFiles.remove(job)?.forEach { it.delete() }
                val ok = state == "done"
                nm.notify(id, base(CH_XFER, if (ok) "✅ Delivered to $who" else if (state == "declined") "$who didn't take it" else "Sending to $who failed",
                    if (ok) msg else msg.replaceFirstChar { it.uppercase() }).setAutoCancel(true).build())
                svc.linkSendEnd(ok, if (ok) "Delivered to $who!" else if (state == "declined") "$who said no thanks." else "Couldn't deliver it: $msg")
            }
        }
    }.let {}
}
