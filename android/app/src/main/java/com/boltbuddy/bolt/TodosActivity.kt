package com.boltbuddy.bolt

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Paint
import android.os.Bundle
import android.view.Gravity
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

/** Your to-dos (Todos.kt): add one with a size, tap one to tick it off and earn its XP, long-press to resize or remove it. */
class TodosActivity : Activity() {
    private lateinit var list: LinearLayout
    private lateinit var count: TextView
    private lateinit var level: TextView
    private lateinit var bar: ProgressBar
    private val sizeChips = LinkedHashMap<String, TextView>()
    private var size = "normal"
    private val redraw: () -> Unit = { fill() }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        Ui.screen(this, root)
        val top = Ui.header(this, "✅", "To-dos", " ")
        count = top.sub
        root.addView(top.view)
        level = TextView(this).apply { textSize = 17f; setTextColor(Theme.text); setPadding(dp(4), dp(10), dp(4), dp(4)) }
        root.addView(level)
        bar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            progressTintList = android.content.res.ColorStateList.valueOf(android.graphics.Color.parseColor("#2f7d4f"))
        }
        root.addView(bar, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(10)).apply { setMargins(dp(4), 0, dp(4), dp(8)) })

        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val box = EditText(this).apply {
            hint = "Something to get done…"; setSingleLine(); textSize = 15f
            setTextColor(Theme.text); setHintTextColor(Theme.muted); imeOptions = EditorInfo.IME_ACTION_DONE
        }
        fun add() {
            val t = box.text.toString().trim()
            if (t.isNotEmpty() && !Todos.add(t, size)) Toast.makeText(this, "That's already on your list.", Toast.LENGTH_SHORT).show()
            box.setText("")
            fill()
        }
        box.setOnEditorActionListener { _, _, _ -> add(); true }
        row.addView(box, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        row.addView(Ui.round(this, "＋", "Add it", go = true) { add() }, Ui.roundLp(this, 44))
        root.addView(row)

        val sizes = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, dp(6), 0, dp(2)) }
        for ((z, xp) in SharedCore.SIZES) {
            val chip = TextView(this).apply {
                text = "${SharedCore.SIZE_ICONS[z]} +$xp"; textSize = 13f; gravity = Gravity.CENTER; setPadding(dp(4), dp(7), dp(4), dp(7))
                contentDescription = "$z, $xp XP"
                setOnClickListener { size = z; paintChips() }
            }
            sizeChips[z] = chip
            sizes.addView(chip, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply { setMargins(dp(3), 0, dp(3), 0) })
        }
        root.addView(sizes)
        paintChips()

        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(6), 0, dp(8)) }
        root.addView(ScrollView(this).apply { addView(list) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        root.addView(TextView(this).apply {
            text = "Tap one when it's done. ⚡ quick +10 · 🔧 normal +20 · 💪 big +35 · 🏔️ huge +70 XP. Each pays once, after it's been " +
                "on the list a couple of minutes. Long-press to change its size or remove it."
            textSize = 12f; setTextColor(Theme.muted); setPadding(dp(4), dp(6), dp(4), dp(10))
        })
        Theme.dress(root)
        fill()
    }

    override fun onResume() { super.onResume(); Todos.listen(redraw); Pet.listen(redraw); fill() }
    override fun onPause() { super.onPause(); Todos.unlisten(redraw); Pet.unlisten(redraw) }

    private fun paintChips() = sizeChips.forEach { (z, chip) ->
        val on = z == size
        chip.setTextColor(if (on) android.graphics.Color.WHITE else Theme.text)
        chip.background = if (on) Ui.shape(this, android.graphics.Color.parseColor("#2f7d4f"), android.graphics.Color.parseColor("#2f7d4f"), 18)
                          else Ui.card(this, 18)
    }

    private fun fill() {
        val p = Pet.now()
        level.text = "⭐ Level ${p.level}"
        bar.max = p.need(); bar.progress = p.xp
        bar.contentDescription = "${p.xp} of ${p.need()} XP to level ${p.level + 1}"
        val (n, xp) = Todos.today()
        val open = Todos.open().size
        count.text = (if (open > 0) "$open to do" else if (n > 0) "All done! 🎉" else "Nothing yet") + if (n > 0) " · $n done today, +$xp XP" else ""
        list.removeAllViews()
        val all = Todos.all()
        if (all.isEmpty()) list.addView(TextView(this).apply {
            text = "Add something you need to do. Ticking it off levels ${Prefs.name} up!"; textSize = 14f; setTextColor(Theme.muted)
            setPadding(dp(4), dp(12), dp(4), dp(12))
        })
        for (t in all) list.addView(TextView(this).apply {
            val done = t.d > 0
            text = (if (done) "☑  " else "☐  ") + "${SharedCore.SIZE_ICONS[t.z]}  ${t.t}" + if (done) "" else "   +${SharedCore.SIZES[t.z]} XP"
            textSize = 15f; setPadding(dp(12), dp(11), dp(12), dp(11))
            setTextColor(if (done) Theme.muted else Theme.text)
            if (done) paintFlags = paintFlags or Paint.STRIKE_THRU_TEXT_FLAG
            background = Ui.card(this@TodosActivity)
            contentDescription = t.t + if (done) ", done" else ", ${t.z}, ${SharedCore.SIZES[t.z]} XP, tap when it's done"
            setOnClickListener {
                if (done) Todos.untick(t.id)
                else Todos.tick(t.id).takeIf { it.isNotEmpty() }?.let { said ->
                    BoltService.instance?.say(said, 6)
                    Toast.makeText(this@TodosActivity, said, Toast.LENGTH_SHORT).show()
                }
                fill()
            }
            setOnLongClickListener { options(t); true }
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(6) })
    }

    private fun options(t: SharedCore.TodoItem) {
        val sizes = SharedCore.SIZES.keys.toList()
        val items = (if (t.d == 0L) sizes.map { "${SharedCore.SIZE_ICONS[it]} Make it $it (+${SharedCore.SIZES[it]} XP)" } else emptyList()) + "🗑 Remove"
        AlertDialog.Builder(this).setTitle(t.t).setItems(items.toTypedArray()) { _, i ->
            if (t.d == 0L && i < sizes.size) Todos.resize(t.id, sizes[i]) else Todos.remove(t.id)
            fill()
        }.setNegativeButton("Cancel", null).show()
    }
}
