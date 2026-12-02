package com.boltbuddy.bolt

import android.annotation.SuppressLint
import android.app.Activity
import android.os.Bundle
import android.os.VibrationEffect
import android.os.Vibrator
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.TextView
import org.json.JSONObject
import org.json.JSONTokener
import java.io.ByteArrayInputStream
import java.util.concurrent.Executors

/**
 * A plugin's page. It came from your own PC, and it's shut in: it can't load or send anything anywhere, read files or open other apps.
 * What it can do is the few things in Bridge, with its own plugin on that PC.
 */
class PluginActivity : Activity() {
    private var web: WebView? = null
    private var key = ""
    private var home = ""
    private val pool = Executors.newFixedThreadPool(2)
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun hex(c: Int) = String.format("#%06x", c and 0xffffff)

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        Plugins.init(this)
        home = Prefs.shareHome
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(Theme.bg)
            setOnApplyWindowInsetsListener { v, ins -> @Suppress("DEPRECATION") v.setPadding(0, ins.systemWindowInsetTop, 0, ins.systemWindowInsetBottom); ins }
        }
        window.statusBarColor = Theme.bg; window.navigationBarColor = Theme.bg
        setContentView(root)
        fun sorry(t: String) = root.addView(TextView(this).apply { text = t; textSize = 15f; setTextColor(Theme.text); setPadding(dp(20), dp(20), dp(20), dp(20)) })
        val item = Plugins.get(intent.getStringExtra("key") ?: "")
        val html = item?.let { Plugins.page(it) }
        if (item == null || html == null) return sorry("That plugin isn't on this phone any more.")
        key = item.key
        title = item.name
        val w = try { WebView(this) } catch (_: Exception) { return sorry("This phone can't show it: Android's WebView is missing or updating.") }
        web = w
        w.setBackgroundColor(Theme.bg)
        w.settings.apply {
            javaScriptEnabled = true
            blockNetworkLoads = true
            allowFileAccess = false
            allowContentAccess = false
            domStorageEnabled = false
            setGeolocationEnabled(false)
            setSupportZoom(false)
        }
        w.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(v: WebView, r: WebResourceRequest) = true         // it stays where it is
            override fun shouldInterceptRequest(v: WebView, r: WebResourceRequest): WebResourceResponse? =
                if (r.url.scheme in listOf("data", "blob", "about")) null else WebResourceResponse("text/plain", "utf-8", ByteArrayInputStream(ByteArray(0)))
        }
        w.addJavascriptInterface(Bridge(), "BoltNative")
        root.addView(w, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        val colors = mapOf("bg" to Theme.bg, "deep" to Theme.deep, "field" to Theme.field, "line" to Theme.line, "border" to Theme.border,
            "accent" to Theme.accent, "text" to Theme.text, "muted" to Theme.muted).mapValues { (_, c) -> hex(c) }
        w.loadDataWithBaseURL(null, Plugins.wrap(html, colors, Prefs.name, Plugins.load(this, key)), "text/html", "utf-8", null)
        FriendsActivity.ensureServiceAsync(this) {}
    }

    override fun onPause() { web?.onPause(); super.onPause() }
    override fun onResume() { super.onResume(); web?.onResume() }

    override fun onDestroy() {
        pool.shutdownNow()
        web?.let { (it.parent as? ViewGroup)?.removeView(it); it.destroy() }
        web = null
        super.onDestroy()
    }

    /** Everything a page can do. Not on the main thread. */
    private inner class Bridge {
        @JavascriptInterface
        fun call(id: Int, name: String, data: String) {
            if (name.length > 60 || data.length > 64_000) return answer(id, false, "That's too much to send.")
            try {
                pool.execute {
                    try {
                        val o = BotLink.plugin(home, JSONObject().put("op", "call").put("key", key).put("name", name).put("data", JSONTokener(data).nextValue()))
                        if (!o.optBoolean("ok")) answer(id, false, o.optString("error").ifEmpty { "It didn't work." })
                        else answer(id, true, when (val r = o.opt("result")) { null -> "null"; is String -> JSONObject.quote(r); else -> r.toString() })
                    } catch (_: Exception) { answer(id, false, "I can't reach the PC right now.") }
                }
            } catch (_: Exception) {}
        }

        @JavascriptInterface
        fun say(t: String) { runOnUiThread { if (!isFinishing) BoltService.instance?.say(t.take(300), 6) ?: Voice.say(t.take(300)) } }

        @JavascriptInterface
        fun save(json: String): Boolean = Plugins.save(this@PluginActivity, key, json)

        @JavascriptInterface
        fun online(): Boolean = BotLink.isOnline(home)

        @JavascriptInterface
        fun close() { runOnUiThread { finish() } }

        @JavascriptInterface
        fun effect(name: String, secs: Double) { runOnUiThread { if (!isFinishing) BoltService.instance?.effect(name.take(20), if (secs > 0) secs.coerceAtMost(60.0) else null) } }

        @JavascriptInterface
        fun vibrate(ms: Int) {
            @Suppress("DEPRECATION") val v = getSystemService(VIBRATOR_SERVICE) as Vibrator
            try { v.vibrate(VibrationEffect.createOneShot(ms.coerceIn(1, 200).toLong(), VibrationEffect.DEFAULT_AMPLITUDE)) } catch (_: Exception) {}
        }
    }

    private fun answer(id: Int, ok: Boolean, s: String) {
        runOnUiThread { web?.evaluateJavascript("__bolt($id,$ok,${JSONObject.quote(s)})", null) }
    }
}
