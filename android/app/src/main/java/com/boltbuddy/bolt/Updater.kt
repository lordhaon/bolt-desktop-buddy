package com.boltbuddy.bolt

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * Updates, like the PC's updater.py: look at the newest GitHub release, offer its Bolt.apk, download it (checked against
 * GitHub's size and SHA-256) and hand it to Android's installer, which asks before installing and refuses anything that
 * isn't signed like the Bolt already on the phone. Only the version check itself happens without being asked.
 */
object Updater {
    private const val REPO = "lordhaon/bolt-desktop-buddy"
    private const val API = "https://api.github.com/repos/$REPO/releases/latest"
    private const val DOWNLOADS = "https://github.com/$REPO/releases/download/"
    private val ASSET = BuildConfig.UPDATE_ASSET          // Bolt.apk, or BoltAssist.apk for Bolt Assist
    private const val MAX_BYTES = 200L shl 20
    private const val DAY = 20 * 3_600_000L
    private const val CH_UPDATE = "bolt_update"
    private const val NOTE_ID = 2

    class Info(val version: String, val notes: String, val url: String, val size: Long, val sha256: String)

    private val main by lazy { Handler(Looper.getMainLooper()) }
    /** The newer version we know about (null = none, or not checked yet). */
    @Volatile var found: Info? = null
        private set

    // ------------------------------------------------------------ plain helpers (unit tested)
    fun vtuple(v: String): List<Int> = Regex("\\d+").findAll(v).take(3).map { it.value.take(6).toInt() }.toList().ifEmpty { listOf(0) }

    fun newer(a: String, b: String): Boolean {
        val x = vtuple(a)
        val y = vtuple(b)
        for (i in 0 until 3) {
            val d = x.getOrElse(i) { 0 } - y.getOrElse(i) { 0 }
            if (d != 0) return d > 0
        }
        return false
    }

    /** The "What's new" part of the release notes, without markdown clutter. */
    fun shortNotes(md: String, limit: Int = 600): String {
        val text = md.replace("\r\n", "\n")
        val m = Regex("^#+\\s*what'?s new\\s*$(.*?)(?=^#|\\Z)",
            setOf(RegexOption.IGNORE_CASE, RegexOption.MULTILINE, RegexOption.DOT_MATCHES_ALL)).find(text)
        val part = m?.groupValues?.get(1) ?: text.trim().split("\n\n").first()
        val out = part.lines().map { it.replace(Regex("[*_`#>]"), "").trim() }.filter { it.isNotEmpty() }.joinToString("\n")
        return if (out.length <= limit) out else out.take(limit).substringBeforeLast(' ') + "…"
    }

    /** The release GitHub described, or null if it isn't a finished release with a Bolt.apk in it. */
    fun parse(json: String): Info? {
        val rel = JSONObject(json)
        if (rel.optBoolean("draft") || rel.optBoolean("prerelease")) return null
        val assets = rel.optJSONArray("assets") ?: return null
        for (i in 0 until assets.length()) {
            val a = assets.getJSONObject(i)
            if (a.optString("name") != ASSET) continue
            val url = a.optString("browser_download_url")
            if (!url.startsWith(DOWNLOADS)) return null
            val digest = a.optString("digest")
            return Info(rel.getString("tag_name").trimStart('v', 'V'), rel.optString("body"), url, a.optLong("size"),
                if (digest.startsWith("sha256:")) digest.substringAfter(':').lowercase() else "")
        }
        return null
    }

    // ------------------------------------------------------------ checking
    fun installed(ctx: Context): String = try { ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "0" } catch (_: Exception) { "0" }

    private fun open(url: String): HttpURLConnection = (URL(url).openConnection() as HttpURLConnection).apply {
        connectTimeout = 15_000
        readTimeout = 30_000
        setRequestProperty("User-Agent", "Bolt-desktop-buddy-updater")
    }

    /** done(new version or null, error or null) on the main thread. */
    fun check(ctx: Context, done: (Info?, String?) -> Unit) {
        val app = ctx.applicationContext
        Thread {
            try {
                val c = open(API).apply { setRequestProperty("Accept", "application/vnd.github+json") }
                if (c.responseCode != 200) throw RuntimeException("GitHub said ${c.responseCode}")
                val info = parse(c.inputStream.bufferedReader().use { it.readText() })?.takeIf { newer(it.version, installed(app)) }
                main.post {
                    Prefs.init(app)
                    Prefs.updateChecked = System.currentTimeMillis()
                    found = info
                    done(info, null)
                }
            } catch (e: Exception) {
                val why = if (e is java.io.IOException) "I couldn't reach GitHub. Are you online?" else e.message ?: "It didn't work."
                main.post { done(null, why) }
            }
        }.start()
    }

    /** About once a day while Bolt is running: a notification (and Bolt says so) if there's a new version you haven't skipped. */
    fun dailyCheck(svc: BoltService) {
        val age = System.currentTimeMillis() - Prefs.updateChecked
        if (!Prefs.updateCheck || age in 0 until DAY) return
        check(svc) { info, _ ->
            if (info == null || info.version == Prefs.updateSkip || BoltService.instance !== svc) return@check
            notifyUpdate(svc, info)
            if (svc.stage != null || svc.floating) svc.say("Psst! There's a new me: version ${info.version}. Look in your notifications.", 8)
        }
    }

    private fun notifyUpdate(ctx: Context, info: Info) {
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel(CH_UPDATE, "Updates", NotificationManager.IMPORTANCE_DEFAULT))
        val open = PendingIntent.getActivity(ctx, 20, Intent(ctx, UpdateActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        nm.notify(NOTE_ID, Notification.Builder(ctx, CH_UPDATE).setSmallIcon(R.drawable.ic_bolt)
            .setContentTitle("⬆ ${Prefs.name} ${info.version} is out").setContentText("Tap to see what's new and update.")
            .setContentIntent(open).setAutoCancel(true).build())
    }

    fun clearNotification(ctx: Context) = ctx.getSystemService(NotificationManager::class.java).cancel(NOTE_ID)

    // ------------------------------------------------------------ downloading
    private fun dir(ctx: Context) = File(ctx.cacheDir, "update")

    /** Remove downloads from earlier updates. */
    fun cleanOld(ctx: Context) { dir(ctx).listFiles()?.forEach { it.delete() } }

    /** Blocking: download and verify the APK. Throws with a readable reason. cancelled() is checked as it goes. */
    fun download(ctx: Context, info: Info, cancelled: () -> Boolean, progress: (Float) -> Unit): File {
        if (info.size !in 1..MAX_BYTES) throw RuntimeException("that download doesn't look right")
        if (info.sha256.isEmpty()) throw RuntimeException("GitHub didn't give a checksum for it")
        cleanOld(ctx)
        dir(ctx).mkdirs()
        val part = File(dir(ctx), "Bolt.apk.part")
        try {
            val sha = MessageDigest.getInstance("SHA-256")
            var got = 0L
            val c = open(info.url)
            if (c.responseCode != 200) throw RuntimeException("GitHub said ${c.responseCode}")
            c.inputStream.use { inp ->
                part.outputStream().use { out ->
                    val buf = ByteArray(1 shl 16)
                    while (true) {
                        if (cancelled()) throw RuntimeException("cancelled")
                        val n = inp.read(buf)
                        if (n < 0) break
                        got += n
                        if (got > info.size) throw RuntimeException("the download is bigger than it should be")
                        out.write(buf, 0, n)
                        sha.update(buf, 0, n)
                        progress(got / info.size.toFloat())
                    }
                }
            }
            if (got != info.size) throw RuntimeException("the download was incomplete")
            val hex = sha.digest().joinToString("") { "%02x".format(it) }
            if (hex != info.sha256) throw RuntimeException("the download doesn't match GitHub's checksum")
            val apk = File(dir(ctx), "Bolt-update.apk")
            if (!part.renameTo(apk)) throw RuntimeException("I couldn't save the download")
            val pkg = ctx.packageManager.getPackageArchiveInfo(apk.path, 0)
            if (pkg == null || pkg.packageName != ctx.packageName) throw RuntimeException("that file isn't ${Prefs.name}")
            @Suppress("DEPRECATION")
            val mine = ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionCode
            @Suppress("DEPRECATION")
            if (pkg.versionCode <= mine) throw RuntimeException("that release's phone app isn't newer than yours")
            return apk
        } catch (e: Exception) {
            cleanOld(ctx)
            throw e
        }
    }
}
