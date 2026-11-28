package com.boltbuddy.bolt

import android.app.Activity
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageInstaller
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import java.io.File

/** "Bolt 1.3.0 is out": what's new, then download it and hand it to Android's own installer. */
class UpdateActivity : Activity() {
    companion object { private const val ACTION = "com.boltbuddy.bolt.INSTALL_STATUS" }

    private lateinit var title: TextView
    private lateinit var body: TextView
    private lateinit var warn: TextView
    private lateinit var bar: ProgressBar
    private lateinit var yes: Button
    private lateinit var later: Button
    private lateinit var skip: Button
    private var info: Updater.Info? = null
    private var apk: File? = null
    private var waitingForPermission = false
    @Volatile private var cancelled = false

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private val status = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            when (val s = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
                PackageInstaller.STATUS_PENDING_USER_ACTION -> {          // Android's "update this app?" question
                    @Suppress("DEPRECATION")
                    val ask = i.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)
                    try { if (ask != null) startActivity(ask) } catch (e: Exception) { fail("Android's installer wouldn't open.") }
                }
                PackageInstaller.STATUS_SUCCESS -> finish()
                PackageInstaller.STATUS_FAILURE_ABORTED -> ready("Not installed. Tap Update to try again.")
                PackageInstaller.STATUS_FAILURE_CONFLICT, PackageInstaller.STATUS_FAILURE_INCOMPATIBLE ->
                    fail("Android says this update doesn't match the ${Prefs.name} on your phone, so it wasn't installed.")
                PackageInstaller.STATUS_FAILURE_STORAGE -> fail("There isn't enough free space on your phone.")
                else -> fail(i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)?.take(160) ?: "Android couldn't install it (code $s).")
            }
        }
    }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(18), dp(20), dp(14))
            background = GradientDrawable().apply { setColor(Theme.col("#1e222b")); cornerRadius = dp(14).toFloat(); setStroke(dp(2), Theme.border) }
        }
        fun text(size: Float, color: Int, bold: Boolean = false) = TextView(this).apply {
            textSize = size; setTextColor(color); paint.isFakeBoldText = bold; setPadding(0, dp(4), 0, dp(4)); col.addView(this)
        }
        title = text(19f, Color.WHITE, true)
        body = text(15f, Theme.col("#cfd6e4"))
        bar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply { max = 1000; visibility = View.GONE }
        col.addView(bar)
        warn = text(13f, Theme.col("#ffd84a")).apply { visibility = View.GONE }
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END; setPadding(0, dp(10), 0, 0) }
        fun btn(t: String, go: Boolean, on: () -> Unit) = Button(this).apply {
            text = t; isAllCaps = false; isSingleLine = true; if (go) tag = "go"; setOnClickListener { on() }; row.addView(this)
        }
        skip = btn("Skip", false) { info?.let { Prefs.updateSkip = it.version }; finish() }
        later = btn("Later", false) { finish() }
        yes = btn("Update", true) { go() }
        col.addView(row)
        setContentView(col)
        Theme.dress(col)
        window.setLayout(dp(340), ViewGroup.LayoutParams.WRAP_CONTENT)
        setFinishOnTouchOutside(false)
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(status, IntentFilter(ACTION), RECEIVER_NOT_EXPORTED)
        else @Suppress("UnspecifiedRegisterReceiverFlag") registerReceiver(status, IntentFilter(ACTION))
        Updater.clearNotification(this)
        val known = Updater.found
        if (known != null) show(known) else look()
    }

    private fun look() {
        title.text = "Checking for updates…"
        body.text = ""
        skip.visibility = View.GONE
        yes.visibility = View.GONE
        Updater.check(this) { i, err ->
            if (isDestroyed) return@check
            later.text = "Close"
            when {
                err != null -> { title.text = "Couldn't check"; body.text = err }
                i == null -> { title.text = "✅ You're up to date"; body.text = "${Prefs.name} ${Updater.installed(this)} is the newest version." }
                else -> show(i)
            }
        }
    }

    private fun show(i: Updater.Info) {
        info = i
        title.text = "⬆ ${Prefs.name} ${i.version} is out!"
        body.text = "You have ${Updater.installed(this)}.\n\n${Updater.shortNotes(i.notes)}".trim()
        later.text = "Later"
        for (v in listOf(skip, later, yes)) v.visibility = View.VISIBLE
    }

    private fun go() {
        val i = info ?: return
        apk?.let { return install(it) }
        yes.isEnabled = false
        skip.visibility = View.GONE
        later.text = "Cancel"
        warn.visibility = View.GONE
        bar.progress = 0
        bar.visibility = View.VISIBLE
        val app = applicationContext
        Thread {
            try {
                var shown = -1
                val f = Updater.download(app, i, { cancelled }) { p ->
                    val v = (p * 1000).toInt()
                    if (v / 10 != shown) { shown = v / 10; runOnUiThread { bar.progress = v } }
                }
                runOnUiThread { if (!isDestroyed) { apk = f; install(f) } }
            } catch (e: Exception) {
                val why = if (e is java.io.IOException) "the connection dropped" else e.message ?: "something went wrong"
                runOnUiThread { if (!isDestroyed && !cancelled) fail("The download didn't work: $why.") }
            }
        }.start()
    }

    private fun install(f: File) {
        if (!packageManager.canRequestPackageInstalls()) {
            waitingForPermission = true
            ready("Android needs your OK first: allow ${Prefs.name} to install apps, then come back here.")
            try {
                startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:$packageName")))
            } catch (_: Exception) { fail("Your phone doesn't let ${Prefs.name} install updates. Get Bolt.apk from GitHub instead.") }
            return
        }
        yes.isEnabled = false
        warn.visibility = View.GONE
        val app = applicationContext
        Thread {
            try {
                val pi = app.packageManager.packageInstaller
                val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
                params.setAppPackageName(app.packageName)
                params.setSize(f.length())
                val id = pi.createSession(params)
                pi.openSession(id).use { s ->
                    s.openWrite("Bolt.apk", 0, f.length()).use { out ->
                        f.inputStream().use { it.copyTo(out) }
                        s.fsync(out)
                    }
                    var flags = PendingIntent.FLAG_UPDATE_CURRENT
                    if (Build.VERSION.SDK_INT >= 31) flags = flags or PendingIntent.FLAG_MUTABLE     // Android fills in the result
                    val back = PendingIntent.getBroadcast(app, id, Intent(ACTION).setPackage(app.packageName), flags)
                    s.commit(back.intentSender)
                }
            } catch (e: Exception) {
                runOnUiThread { if (!isDestroyed) fail("Android's installer didn't start: ${e.message}") }
            }
        }.start()
    }

    /** Downloaded and waiting for you. */
    private fun ready(why: String) {
        bar.visibility = View.GONE
        yes.isEnabled = true
        later.text = "Later"
        warn.text = why
        warn.visibility = View.VISIBLE
    }

    private fun fail(why: String) {
        apk = null
        ready(why)
    }

    override fun onResume() {
        super.onResume()
        if (waitingForPermission && packageManager.canRequestPackageInstalls()) {
            waitingForPermission = false
            apk?.let { install(it) }
        }
    }

    override fun onDestroy() {
        cancelled = true
        try { unregisterReceiver(status) } catch (_: Exception) {}
        super.onDestroy()
    }
}
