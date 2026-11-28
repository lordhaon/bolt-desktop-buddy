package com.boltbuddy.bolt

import android.app.Activity
import android.app.NotificationManager
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import java.text.DateFormat
import java.util.Calendar
import java.util.Date

/** Chat with one bot friend: history with day separators, mine on the right, theirs on the left. */
class DMActivity : Activity() {
    companion object {
        fun notifId(fid: String) = 3000 + (fid.hashCode() and 0xfff)
    }

    private lateinit var fid: String
    private lateinit var title: TextView
    private lateinit var status: TextView
    private lateinit var list: LinearLayout
    private lateinit var scroll: ScrollView
    private lateinit var input: EditText
    private val main = Handler(Looper.getMainLooper())
    private var shown = -1
    private val watcher: () -> Unit = { main.post { refresh() } }
    private val ticker = object : Runnable { override fun run() { header(); main.postDelayed(this, 3000) } }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this); DMs.init(this)
        fid = intent.getStringExtra("fid") ?: return finish()
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(Theme.col("#1e222b"))
            setOnApplyWindowInsetsListener { v, ins ->
                @Suppress("DEPRECATION") v.setPadding(0, ins.systemWindowInsetTop, 0, ins.systemWindowInsetBottom); ins
            }
        }
        val top = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(10), dp(16), dp(8)); setBackgroundColor(Theme.col("#2a2f3b"))
        }
        title = TextView(this).apply { textSize = 19f; setTextColor(Color.WHITE); paint.isFakeBoldText = true }
        status = TextView(this).apply { textSize = 13f; setTextColor(Theme.col("#8f98a8")) }
        top.addView(title); top.addView(status)
        root.addView(top)
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(10), dp(8), dp(10), dp(8)) }
        scroll = ScrollView(this).apply { addView(list) }
        root.addView(scroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.BOTTOM; setPadding(dp(8), dp(6), dp(8), dp(6))
            setBackgroundColor(Theme.col("#2a2f3b"))
        }
        input = EditText(this).apply {
            hint = "Message…"; setTextColor(Color.WHITE); setHintTextColor(Theme.col("#8f98a8"))
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            maxLines = 5; filters = arrayOf(android.text.InputFilter.LengthFilter(1000))
        }
        bar.addView(input, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        bar.addView(Button(this).apply { text = "Send"; isAllCaps = false; tag = "go"; setOnClickListener { send() } })
        root.addView(bar)
        setContentView(root)
        Theme.dress(root)
        window.statusBarColor = Theme.col("#2a2f3b"); window.navigationBarColor = Theme.col("#2a2f3b")
    }

    override fun onStart() {
        super.onStart()
        DMs.openFid = fid; DMs.markRead(fid)
        getSystemService(NotificationManager::class.java).cancel(notifId(fid))
        DMs.watchers.add(watcher); BotLink.watchers.add(watcher)
        shown = -1; refresh(); main.post(ticker)
    }

    override fun onStop() {
        if (DMs.openFid == fid) DMs.openFid = null
        DMs.watchers.remove(watcher); BotLink.watchers.remove(watcher); main.removeCallbacks(ticker)
        super.onStop()
    }

    private fun header() {
        val f = BotLink.friend(fid) ?: run { title.text = "Not a friend any more"; status.text = ""; return }
        title.text = "💬 " + f.display
        val who = if (f.nick.isNotEmpty()) "${f.name} on ${f.host.ifEmpty { "?" }} · " else if (f.host.isNotEmpty()) "${f.host} · " else ""
        status.text = who + if (BotLink.isOnline(fid)) "🟢 Online" else "⚪ Offline (messages may not get through)"
    }

    private fun refresh() {
        if (isFinishing) return
        header()
        DMs.markRead(fid)
        val msgs = DMs.history(fid)
        val atBottom = !scroll.canScrollVertically(1)
        list.removeAllViews()
        if (msgs.isEmpty()) list.addView(TextView(this).apply {
            text = "No messages yet. Say hi! 👋"; setTextColor(Theme.col("#8f98a8")); gravity = Gravity.CENTER; setPadding(0, dp(24), 0, 0)
        })
        var lastDay = -1L
        val cal = Calendar.getInstance()
        for (m in msgs) {
            val d = Date((m.t * 1000).toLong())
            cal.time = d
            val day = cal.get(Calendar.YEAR) * 1000L + cal.get(Calendar.DAY_OF_YEAR)
            if (day != lastDay) {
                lastDay = day
                list.addView(TextView(this).apply {
                    text = dayLabel(d); textSize = 12f; setTextColor(Theme.col("#8f98a8")); gravity = Gravity.CENTER
                    setPadding(0, dp(10), 0, dp(4))
                }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
            }
            list.addView(bubble(m))
        }
        if (msgs.size != shown || atBottom) scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) }
        shown = msgs.size
    }

    private fun dayLabel(d: Date): String {
        val c = Calendar.getInstance(); val today = c.get(Calendar.YEAR) * 1000 + c.get(Calendar.DAY_OF_YEAR)
        c.add(Calendar.DAY_OF_YEAR, -1); val yest = c.get(Calendar.YEAR) * 1000 + c.get(Calendar.DAY_OF_YEAR)
        c.time = d; val k = c.get(Calendar.YEAR) * 1000 + c.get(Calendar.DAY_OF_YEAR)
        return when (k) { today -> "Today"; yest -> "Yesterday"; else -> DateFormat.getDateInstance(DateFormat.MEDIUM).format(d) }
    }

    private fun bubble(m: DMs.Msg): LinearLayout {
        val mine = m.from == "me"
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(12), dp(8), dp(12), dp(6))
            background = GradientDrawable().apply {
                setColor(Theme.col(if (mine) "#3b6fd8" else "#353b49")); cornerRadius = dp(14).toFloat()
            }
        }
        box.addView(TextView(this).apply { text = m.text; textSize = 16f; setTextColor(Color.WHITE); setTextIsSelectable(true) })
        val time = DateFormat.getTimeInstance(DateFormat.SHORT).format(Date((m.t * 1000).toLong()))
        box.addView(TextView(this).apply {
            text = if (m.failed) "$time · ⚠ not delivered" else time; textSize = 11f
            setTextColor(Theme.col(if (m.failed) "#ffb4a8" else "#c8d0e0")); gravity = Gravity.END
        })
        return LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = if (mine) Gravity.END else Gravity.START
            setPadding(if (mine) dp(48) else 0, dp(3), if (mine) 0 else dp(48), dp(3))
            addView(box, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        }
    }

    private fun send() {
        val t = input.text.toString().trim()
        if (t.isEmpty()) return
        input.setText("")
        FriendsActivity.ensureServiceAsync(this) {
            DMs.send(fid, t) { ok, err ->
                main.post {
                    val who = BotLink.display(fid)
                    if (ok) BoltService.instance?.say("💬 Sent to $who!", 2, speak = false)
                    else android.widget.Toast.makeText(this, "Not delivered: $err", android.widget.Toast.LENGTH_LONG).show()
                }
            }
        }
    }
}
