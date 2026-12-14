package com.boltbuddy.bolt

import android.app.Activity
import android.app.AlertDialog
import android.os.Bundle
import android.view.Gravity
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** What he remembers about you (Chats.kt): add one, tap one to forget it, and whether he picks things up on his own. */
class MemoriesActivity : Activity() {
    private lateinit var list: LinearLayout
    private lateinit var count: TextView
    private val redraw: () -> Unit = { fill() }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        Ui.screen(this, root)
        val top = Ui.header(this, "🧠", "Memories", " ")
        count = top.sub
        root.addView(top.view)
        root.addView(TextView(this).apply {
            text = "Things ${Prefs.name} remembers about you, and uses when you chat. Say \"remember that my dog is called Max\", " +
                "or let him pick things up. With sharing on, your PC knows them too."
            textSize = 13f; setTextColor(Theme.muted); setPadding(dp(4), dp(10), dp(4), dp(4))
        })
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val box = EditText(this).apply {
            hint = "Something to remember…"; setSingleLine(); textSize = 15f
            setTextColor(Theme.text); setHintTextColor(Theme.muted); imeOptions = EditorInfo.IME_ACTION_DONE
        }
        fun add() {
            val t = box.text.toString().trim()
            if (t.isNotEmpty() && !Chats.remember(t)) android.widget.Toast.makeText(this, "He already knows that.", android.widget.Toast.LENGTH_SHORT).show()
            box.setText("")
            fill()
        }
        box.setOnEditorActionListener { _, _, _ -> add(); true }
        row.addView(box, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        row.addView(Ui.round(this, "＋", "Remember it", go = true) { add() }, Ui.roundLp(this, 44))
        root.addView(row)
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(6), 0, dp(8)) }
        root.addView(ScrollView(this).apply { addView(list) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        root.addView(CheckBox(this).apply {
            text = "Learn about me on his own (after a few messages he notes anything worth keeping)"
            setTextColor(Theme.text); isChecked = Prefs.learnOnOwn
            setOnCheckedChangeListener { _, on -> Prefs.learnOnOwn = on }
        })
        root.addView(TextView(this).apply {
            text = "Forget all"; textSize = 14f; setTextColor(Theme.muted); gravity = Gravity.CENTER; setPadding(0, dp(10), 0, dp(10))
            setOnClickListener {
                val n = Chats.memories().size
                if (n > 0) AlertDialog.Builder(this@MemoriesActivity).setTitle("Forget all $n?")
                    .setMessage("This can't be undone, and your other devices forget them too.")
                    .setPositiveButton("Forget all") { _, _ -> Chats.forgetAll(); fill() }.setNegativeButton("Cancel", null).show()
            }
        })
        Theme.dress(root)
        fill()
    }

    override fun onResume() { super.onResume(); Chats.listen(redraw); fill() }
    override fun onPause() { super.onPause(); Chats.unlisten(redraw) }

    private fun fill() {
        val mems = Chats.memories()
        count.text = if (mems.isEmpty()) "Nothing yet" else "${mems.size} · 🧠 you told him · ✨ he picked up"
        list.removeAllViews()
        if (mems.isEmpty()) list.addView(TextView(this).apply {
            text = "${Prefs.name} doesn't remember anything about you yet."; textSize = 14f; setTextColor(Theme.muted)
            setPadding(dp(4), dp(12), dp(4), dp(12))
        })
        for (m in mems.reversed()) list.addView(TextView(this).apply {
            text = (if (m.s == "auto") "✨  " else "🧠  ") + m.t
            textSize = 15f; setTextColor(Theme.text); setPadding(dp(12), dp(10), dp(12), dp(10))
            background = Ui.card(this@MemoriesActivity)
            contentDescription = m.t + if (m.s == "auto") ", he picked this up" else ", you told him"
            setOnClickListener {
                AlertDialog.Builder(this@MemoriesActivity).setTitle("Forget this?").setMessage(m.t)
                    .setPositiveButton("Forget") { _, _ -> Chats.forget(m.id); fill() }.setNegativeButton("Keep", null).show()
            }
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(6) })
    }
}
