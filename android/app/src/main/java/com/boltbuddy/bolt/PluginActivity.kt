package com.boltbuddy.bolt

import android.app.Activity
import android.os.Bundle
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView

/** A plugin's page on the phone, full screen. The page itself, and what it may do, is PluginWeb. */
class PluginActivity : Activity() {
    private var web: PluginWeb? = null
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        Plugins.init(this)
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
        title = item.name
        val w = PluginWeb.make(this, item, html) { finish() } ?: return sorry("This phone can't show it: Android's WebView is missing or updating.")
        web = w
        root.addView(w.view, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        FriendsActivity.ensureServiceAsync(this) {}
    }

    override fun onPause() { web?.pause(); super.onPause() }
    override fun onResume() { super.onResume(); web?.resume() }

    override fun onDestroy() {
        web?.destroy()
        web = null
        super.onDestroy()
    }
}
