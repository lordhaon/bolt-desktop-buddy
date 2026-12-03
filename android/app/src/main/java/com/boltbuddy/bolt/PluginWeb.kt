package com.boltbuddy.bolt

import android.annotation.SuppressLint
import android.app.Activity
import android.graphics.Color
import android.os.VibrationEffect
import android.os.Vibrator
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import org.json.JSONObject
import org.json.JSONTokener
import java.io.ByteArrayInputStream
import java.util.concurrent.Executors

/**
 * A plugin's page, shut in. It came from your own PC: it can't load or send anything anywhere, read files or open other
 * apps. What it can do is the few things in Bridge, with its own plugin on that PC. Used by the phone's plugin screen and
 * by Bolt Assist's pages and clock faces.
 *
 * transparent: drawn over something (a clock face over Bolt's stage), so the page's own background is see-through.
 * Returns null from [make] if the phone has no working WebView.
 */
class PluginWeb private constructor(private val act: Activity, val key: String, private val home: String, private val onClose: () -> Unit) {
    lateinit var view: WebView; private set
    private val pool = Executors.newFixedThreadPool(2)
    private var dead = false

    companion object {
        private fun hex(c: Int) = String.format("#%06x", c and 0xffffff)

        fun colors(): Map<String, String> = mapOf("bg" to Theme.bg, "deep" to Theme.deep, "field" to Theme.field, "line" to Theme.line,
            "border" to Theme.border, "accent" to Theme.accent, "text" to Theme.text, "muted" to Theme.muted, "head" to Theme.head).mapValues { (_, c) -> hex(c) }

        @SuppressLint("SetJavaScriptEnabled")
        fun make(act: Activity, item: Plugins.Item, html: String, transparent: Boolean = false, onClose: () -> Unit = {}): PluginWeb? {
            val p = PluginWeb(act, item.key, Prefs.shareHome, onClose)
            val w = try { WebView(act) } catch (_: Exception) { return null }
            p.view = w
            w.setBackgroundColor(if (transparent) Color.TRANSPARENT else Theme.bg)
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
            w.addJavascriptInterface(p.Bridge(), "BoltNative")
            w.loadDataWithBaseURL(null, Plugins.wrap(html, colors(), Prefs.name, Plugins.load(act, item.key), transparent), "text/html", "utf-8", null)
            return p
        }
    }

    fun pause() { if (!dead) view.onPause() }
    fun resume() { if (!dead) view.onResume() }

    fun destroy() {
        if (dead) return
        dead = true
        pool.shutdownNow()
        (view.parent as? ViewGroup)?.removeView(view)
        view.destroy()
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
        fun say(t: String) { act.runOnUiThread { if (!dead) BoltService.instance?.say(t.take(300), 6) ?: Voice.say(t.take(300)) } }

        @JavascriptInterface
        fun save(json: String): Boolean = Plugins.save(act, key, json)

        @JavascriptInterface
        fun online(): Boolean = BotLink.isOnline(home)

        @JavascriptInterface
        fun close() { act.runOnUiThread { if (!dead) onClose() } }

        @JavascriptInterface
        fun effect(name: String, secs: Double) { act.runOnUiThread { if (!dead) BoltService.instance?.effect(name.take(20), if (secs > 0) secs.coerceAtMost(60.0) else null) } }

        @JavascriptInterface
        fun vibrate(ms: Int) {
            @Suppress("DEPRECATION") val v = act.getSystemService(Activity.VIBRATOR_SERVICE) as Vibrator
            try { v.vibrate(VibrationEffect.createOneShot(ms.coerceIn(1, 200).toLong(), VibrationEffect.DEFAULT_AMPLITUDE)) } catch (_: Exception) {}
        }
    }

    private fun answer(id: Int, ok: Boolean, s: String) {
        act.runOnUiThread { if (!dead) view.evaluateJavascript("__bolt($id,$ok,${JSONObject.quote(s)})", null) }
    }
}
