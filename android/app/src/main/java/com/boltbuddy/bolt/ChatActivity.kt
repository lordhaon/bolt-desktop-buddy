package com.boltbuddy.bolt

import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView

/** The chat pop-up (from the notification, or tapping a roaming buddy). The home screen has the same chat box built in. */
class ChatActivity : Activity() {
    private lateinit var chat: ChatPanel
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        Voice.init(this)
        window.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        // In-app Bolt lives at the top of the main screen, so keep the chat low enough to watch him.
        window.setGravity(if (BoltService.instance?.floating == true) Gravity.TOP else Gravity.BOTTOM)
        @Suppress("DEPRECATION")
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE or WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(10), dp(12), dp(10))
            background = GradientDrawable().apply { setColor(Theme.bg); cornerRadius = dp(18).toFloat(); setStroke(dp(2), Theme.border) }
        }
        root.addView(Ui.header(this, "💬", "Chat with ${Prefs.name}").view)
        chat = ChatPanel(this, home = false)
        root.addView(chat.view)
        setContentView(root)
        Theme.dress(root)
        window.setBackgroundDrawable(android.graphics.drawable.ColorDrawable(android.graphics.Color.TRANSPARENT))
        window.setLayout(resources.displayMetrics.widthPixels - dp(16), ViewGroup.LayoutParams.WRAP_CONTENT)
        if (b == null) start(intent)
    }

    override fun onResume() { super.onResume(); BoltService.instance?.setChatOpen(true) }
    override fun onPause() { super.onPause(); BoltService.instance?.setChatOpen(false) }

    override fun onNewIntent(i: Intent) {
        super.onNewIntent(i)
        start(i)
    }

    private fun start(i: Intent?) {
        if (i?.getBooleanExtra("listen", false) == true) chat.listen()
        i?.getStringExtra("type")?.let { chat.type(it) }
        i?.getStringExtra("start")?.let { chat.prefill(it) }
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, got: IntArray) {
        super.onRequestPermissionsResult(code, perms, got)
        chat.onPermission(code, got)
    }

    @Deprecated("old API, fine for this")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        chat.onActivityResult(req, res, data)
    }
}
