package com.boltbuddy.bolt

import android.app.Activity
import android.app.AlertDialog
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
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

/** Your notes: the ones you said, and the ones Bolt wrote. The same notes as on the PC (Sync). "find" (extra): show only these. */
class NotesActivity : Activity() {
    private lateinit var root: LinearLayout
    private lateinit var count: TextView
    private lateinit var find: EditText
    private lateinit var list: LinearLayout
    private lateinit var browse: LinearLayout
    private lateinit var editor: LinearLayout
    private lateinit var edit: EditText
    private lateinit var editInfo: TextView
    /** The note being edited ("" = a new one), or null while browsing. */
    private var editing: String? = null
    private var editStart = ""

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(Theme.col("#1e222b"))
            setOnApplyWindowInsetsListener { v, ins ->
                @Suppress("DEPRECATION") v.setPadding(0, ins.systemWindowInsetTop, 0, ins.systemWindowInsetBottom); ins
            }
        }
        browse = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        val top = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16), dp(10), dp(10), dp(8)); setBackgroundColor(Theme.col("#2a2f3b"))
        }
        val heads = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        heads.addView(TextView(this).apply { text = "📝 Notes"; textSize = 19f; setTextColor(Theme.text); paint.isFakeBoldText = true })
        count = TextView(this).apply { textSize = 13f; setTextColor(Theme.muted) }
        heads.addView(count)
        top.addView(heads, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        top.addView(Button(this).apply { text = "📒 Notepad"; isAllCaps = false; setOnClickListener { startActivity(NotepadActivity.open(this@NotesActivity)) } })
        top.addView(Button(this).apply { text = "+ New"; isAllCaps = false; tag = "go"; setOnClickListener { open(null) } })
        browse.addView(top)
        find = EditText(this).apply {
            hint = "🔎 Find a note…"; setSingleLine(); textSize = 15f
            setTextColor(Theme.text); setHintTextColor(Theme.muted)
            setText(intent.getStringExtra("find").orEmpty())
            addTextChangedListener(object : TextWatcher {
                override fun afterTextChanged(s: Editable?) = fill()
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            })
        }
        browse.addView(find, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            setMargins(dp(10), dp(6), dp(10), 0)
        })
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(10), dp(6), dp(10), dp(12)) }
        browse.addView(ScrollView(this).apply { addView(list) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))

        editor = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; visibility = View.GONE }
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(8), dp(6), dp(8), dp(6)); setBackgroundColor(Theme.col("#2a2f3b"))
        }
        bar.addView(Button(this).apply { text = "‹ Notes"; isAllCaps = false; setOnClickListener { close(save = true) } })
        editInfo = TextView(this).apply { textSize = 13f; setTextColor(Theme.muted); gravity = Gravity.CENTER }
        bar.addView(editInfo, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        bar.addView(Button(this).apply { text = "🗑"; setOnClickListener { askDelete() } })
        bar.addView(Button(this).apply { text = "Save"; isAllCaps = false; tag = "go"; setOnClickListener { close(save = true) } })
        editor.addView(bar)
        edit = EditText(this).apply {
            gravity = Gravity.TOP or Gravity.START; textSize = 16f; setTextColor(Theme.text); setHintTextColor(Theme.muted)
            hint = "Title on the first line\nthen anything you like…"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            isSingleLine = false; filters = arrayOf(android.text.InputFilter.LengthFilter(SyncCore.NOTE_LEN))
            background = null; setPadding(dp(16), dp(12), dp(16), dp(12))
        }
        editor.addView(ScrollView(this).apply { isFillViewport = true; addView(edit) },
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))

        root.addView(browse, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        root.addView(editor, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)
        Theme.dress(root)
        window.statusBarColor = Theme.col("#2a2f3b"); window.navigationBarColor = Theme.col("#2a2f3b")
        fill()
    }

    override fun onStart() {
        super.onStart()
        Prefs.notesChanged = { runOnUiThread { if (editing == null) fill() else stillThere() } }
        fill()
    }

    override fun onStop() {
        if (editing != null) save()          // leaving the app: keep what you typed
        Prefs.notesChanged = null
        super.onStop()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        if (editing != null) close(save = true) else @Suppress("DEPRECATION") super.onBackPressed()
    }

    private fun fill() {
        val all = Prefs.notes()
        val shown = Parse.findNotes(find.text.toString(), all)
        count.text = when {
            all.isEmpty() -> "None yet"
            shown.size == all.size -> "${all.size} note${if (all.size == 1) "" else "s"}" + if (Sync.on) " · on your PC too" else ""
            else -> "${shown.size} of ${all.size}"
        }
        list.removeAllViews()
        if (all.isEmpty()) {
            list.addView(TextView(this).apply {
                text = "Tap + New, or tell ${Prefs.name} in Chat:\n\n“take a note: call the plumber”\n“make notes on volcanoes”\n" +
                    "“make notes on what I copied”\n“save that as a note”" + if (Sync.on) "\n\nNotes on your PC show up here too." else ""
                textSize = 15f; setTextColor(Theme.muted); setPadding(dp(8), dp(24), dp(8), dp(8))
            })
            return
        }
        if (shown.isEmpty()) list.addView(TextView(this).apply {
            text = "No notes match."; textSize = 15f; setTextColor(Theme.muted); setPadding(dp(8), dp(16), dp(8), dp(8))
        })
        for (n in shown) list.addView(card(n), LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            setMargins(0, dp(6), 0, 0)
        })
    }

    private fun card(n: NoteItem) = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(14), dp(10), dp(14), dp(10)); tag = "noskin"
        background = GradientDrawable().apply { setColor(Theme.col("#2a2f3a")); cornerRadius = dp(10).toFloat(); setStroke(dp(1), Theme.col("#3d4452")) }
        addView(TextView(context).apply { text = n.title; textSize = 16f; setTextColor(Theme.text); paint.isFakeBoldText = true; maxLines = 2 })
        if (n.rest.isNotEmpty()) addView(TextView(context).apply {
            text = n.rest; textSize = 14f; setTextColor(Theme.col("#cfd6e4")); maxLines = 3
            ellipsize = android.text.TextUtils.TruncateAt.END; setPadding(0, dp(3), 0, 0)
        })
        addView(TextView(context).apply { text = whenText(n.u); textSize = 12f; setTextColor(Theme.muted); setPadding(0, dp(4), 0, 0) })
        setOnClickListener { open(n) }
    }

    private fun whenText(ms: Long): String {
        val then = Calendar.getInstance().apply { timeInMillis = ms }
        val now = Calendar.getInstance()
        val time = DateFormat.getTimeInstance(DateFormat.SHORT).format(Date(ms))
        return when {
            then.get(Calendar.YEAR) == now.get(Calendar.YEAR) && then.get(Calendar.DAY_OF_YEAR) == now.get(Calendar.DAY_OF_YEAR) -> "Today, $time"
            else -> DateFormat.getDateInstance(DateFormat.MEDIUM).format(Date(ms)) + ", " + time
        }
    }

    private fun open(n: NoteItem?) {
        editing = n?.id ?: ""
        editStart = n?.text.orEmpty()
        edit.setText(editStart)
        editInfo.text = if (n == null) "New note" else "Changed ${whenText(n.u)}"
        browse.visibility = View.GONE; editor.visibility = View.VISIBLE
        edit.requestFocus()
        if (n == null) window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE or WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE)
    }

    /** Save what's in the editor, if it changed. */
    private fun save() {
        val id = editing ?: return
        val text = NoteItem.clean(edit.text.toString())
        if (text == NoteItem.clean(editStart)) return
        when {
            id.isEmpty() && text.isNotEmpty() -> editing = Prefs.addNote(text).id
            id.isNotEmpty() && text.isEmpty() -> { Prefs.deleteNote(id); editing = "" }
            id.isNotEmpty() -> Prefs.editNote(id, text)
        }
        editStart = text
    }

    private fun close(save: Boolean) {
        if (save) save()
        editing = null
        (getSystemService(INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager).hideSoftInputFromWindow(edit.windowToken, 0)
        editor.visibility = View.GONE; browse.visibility = View.VISIBLE
        fill()
    }

    private fun askDelete() {
        val id = editing ?: return
        if (id.isEmpty()) return close(save = false)
        AlertDialog.Builder(this).setTitle("Delete this note?")
            .setMessage(if (Sync.on) "It goes from your PC too." else null)
            .setPositiveButton("Delete") { _, _ -> Prefs.deleteNote(id); close(save = false) }
            .setNegativeButton("Keep it", null).show()
    }

    /** The PC changed the notes while you're editing one: if it was deleted there, say so (what you typed is kept). */
    private fun stillThere() {
        val id = editing ?: return
        if (id.isNotEmpty() && Prefs.notes().none { it.id == id }) {
            editing = ""; editStart = ""
            editInfo.text = "Deleted on the PC · Save keeps it"
        }
    }
}
