package com.boltbuddy.bolt

import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.content.res.ColorStateList
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.GridLayout
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** Long-press Bolt: his menu. Big round buttons for the everyday things (like the PC's quick wheel), then the rest in groups. */
class MenuActivity : Activity() {
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private lateinit var col: LinearLayout
    private lateinit var tricks: GridLayout

    private fun ripple(fill: Int, line: Int, radius: Float, oval: Boolean = false) = RippleDrawable(
        ColorStateList.valueOf(Color.argb(70, 255, 255, 255)),
        GradientDrawable().apply {
            if (oval) shape = GradientDrawable.OVAL else cornerRadius = radius
            setColor(fill); setStroke(dp(1).coerceAtLeast(1), line)
        }, null)

    /** Do it and close the menu. stage: it needs to see him (a trick), so bring the app up first if he lives in there. */
    private fun run(stage: Boolean = false, act: () -> Unit) {
        if (stage && BoltService.instance?.needsStage() == true)
            startActivity(Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT))
        act(); finish()
    }

    private fun open(cls: Class<*>, fill: Intent.() -> Unit = {}) = run { startActivity(Intent(this, cls).apply(fill)) }

    /** A round button with a label under it. */
    private fun tile(grid: GridLayout, icon: String, label: String, on: View.OnClickListener) {
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL; setPadding(0, dp(4), 0, dp(4))
            isClickable = true; setOnClickListener(on); contentDescription = label
        }
        box.addView(TextView(this).apply {
            text = icon; textSize = 24f; gravity = Gravity.CENTER
            background = ripple(Theme.btn, Theme.accent, 0f, oval = true)
            isClickable = false; isDuplicateParentStateEnabled = true
        }, LinearLayout.LayoutParams(dp(56), dp(56)))
        box.addView(TextView(this).apply {
            text = label; textSize = 12f; setTextColor(Theme.text); gravity = Gravity.CENTER; maxLines = 2
            setPadding(0, dp(4), 0, 0)
        }, LinearLayout.LayoutParams(dp(70), ViewGroup.LayoutParams.WRAP_CONTENT))
        grid.addView(box, GridLayout.LayoutParams(GridLayout.spec(GridLayout.UNDEFINED), GridLayout.spec(GridLayout.UNDEFINED, 1f)).apply {
            width = 0
        })
    }

    private fun head(text: String) = col.addView(TextView(this).apply {
        this.text = text.uppercase(); textSize = 11f; setTextColor(Theme.muted); letterSpacing = .08f; paint.isFakeBoldText = true
        setPadding(dp(4), dp(14), 0, dp(4))
    })

    /** A row in a group: icon, name, a line about it, a count if there is one, and ›. */
    private fun row(icon: String, title: String, about: String, count: Int = 0, act: () -> Unit) {
        val r = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(9), dp(12), dp(9))
            background = ripple(Theme.field, Theme.line, dp(10).toFloat())
            isClickable = true; setOnClickListener { act() }; contentDescription = title
        }
        r.addView(TextView(this).apply {
            text = icon; textSize = 18f; gravity = Gravity.CENTER
            background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(Theme.deep) }
        }, LinearLayout.LayoutParams(dp(38), dp(38)))
        val words = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(12), 0, dp(6), 0) }
        words.addView(TextView(this).apply { text = title; textSize = 15f; setTextColor(Theme.text); paint.isFakeBoldText = true })
        words.addView(TextView(this).apply { text = about; textSize = 12f; setTextColor(Theme.muted); maxLines = 1; ellipsize = android.text.TextUtils.TruncateAt.END })
        r.addView(words, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        if (count > 0) r.addView(TextView(this).apply {
            text = count.toString(); textSize = 12f; setTextColor(Color.WHITE); gravity = Gravity.CENTER; setPadding(dp(8), dp(1), dp(8), dp(1))
            background = GradientDrawable().apply { cornerRadius = dp(10).toFloat(); setColor(Theme.go) }
        })
        r.addView(TextView(this).apply { text = "›"; textSize = 22f; setTextColor(Theme.muted); setPadding(dp(8), 0, 0, dp(2)) })
        col.addView(r, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(5) })
    }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        val svc = BoltService.instance
        col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(14), dp(12), dp(14), dp(14))
            background = GradientDrawable().apply { setColor(Theme.bg); cornerRadius = dp(16).toFloat(); setStroke(dp(2), Theme.border) }
        }
        // his name, and close
        val top = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        top.addView(TextView(this).apply { text = "⚡ ${Prefs.name}"; setTextColor(Theme.text); textSize = 19f; paint.isFakeBoldText = true },
            LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        top.addView(TextView(this).apply {
            text = "✕"; textSize = 18f; setTextColor(Theme.muted); setPadding(dp(12), dp(4), dp(4), dp(4)); contentDescription = "Close"
            setOnClickListener { finish() }
        })
        col.addView(top)

        // the everyday things, as round buttons
        val quick = GridLayout(this).apply { columnCount = 4; setPadding(0, dp(8), 0, 0) }
        tile(quick, "💬", "Chat") { open(ChatActivity::class.java) }
        tile(quick, "🎙", "Talk") { open(ChatActivity::class.java) { putExtra("listen", true) } }
        tile(quick, "📒", "Take a note") { run { startActivity(NotepadActivity.open(this, new = true)) } }
        tile(quick, "⏰", "Remind me") { open(ChatActivity::class.java) { putExtra("start", "remind me ") } }
        tile(quick, "📝", "Notes") { open(NotesActivity::class.java) }
        tile(quick, "📋", "Routines") { open(RoutinesActivity::class.java) }
        tile(quick, "🎲", "Tricks") { tricks.visibility = if (tricks.visibility == View.VISIBLE) View.GONE else View.VISIBLE }
        tile(quick, "⚙", "Settings") { open(SettingsActivity::class.java) }
        col.addView(quick)

        // tricks: hidden until you tap Tricks
        tricks = GridLayout(this).apply { columnCount = 3; visibility = View.GONE; setPadding(0, dp(4), 0, 0) }
        val all = mutableListOf("🎉 Show off" to "showoff", "🎲 Surprise" to "random")
        Parse.TRICKS.forEach { (key, label) -> all.add(label to key) }
        all.forEach { (label, key) ->
            tricks.addView(TextView(this).apply {
                text = label; textSize = 13f; setTextColor(Theme.text); gravity = Gravity.CENTER; maxLines = 1
                setPadding(dp(6), dp(9), dp(6), dp(9)); background = ripple(Theme.btn, Theme.line, dp(18).toFloat())
                isClickable = true; setOnClickListener { run(stage = true) { svc?.doTrick(key) } }
            }, GridLayout.LayoutParams(GridLayout.spec(GridLayout.UNDEFINED), GridLayout.spec(GridLayout.UNDEFINED, 1f)).apply {
                width = 0; setMargins(dp(3), dp(3), dp(3), dp(3))
            })
        }
        col.addView(tricks)
        if (intent.getBooleanExtra("tricks", false)) tricks.visibility = View.VISIBLE     // the app's Tricks button

        val notes = Prefs.notes().size
        val reminders = try { Prefs.reminders().size } catch (_: Exception) { 0 }
        head("Every day")
        row("📒", "Notepad", if (notes == 0) "A paper pad for your notes" else "Flip through $notes page${if (notes == 1) "" else "s"}") {
            run { startActivity(NotepadActivity.open(this)) }
        }
        row("📝", "Notes", "Find, edit and share your notes", notes) { open(NotesActivity::class.java) }
        val todos = Todos.open().size
        row("✅", "To-dos", if (todos == 0) "Tick things off to level ${Prefs.name} up" else "$todos to do · tick them off for XP", todos) {
            open(TodosActivity::class.java)
        }
        row("⏰", "Reminders", if (reminders == 0) "Say \"remind me in 10 minutes to…\"" else "$reminders coming up", reminders) {
            open(ChatActivity::class.java) { putExtra("type", "what are my reminders") }
        }
        head("Do things")
        row("👥", "Bot friends", "Message friends' Bolts · send files") { open(FriendsActivity::class.java) }
        row("📋", "Routines", "Times, phone events and the PC's steps") { open(RoutinesActivity::class.java) }
        if (Sync.on) row("🧩", "Plugins", "Things the PC added") { open(PluginsActivity::class.java) }
        row("🕹️", "Game Boy", "Play your RomM games with ${Prefs.name}") { open(GameBoyActivity::class.java) }
        row("📡", "Nearby signals", "Wi-Fi and Bluetooth around you") { open(SignalsActivity::class.java) }
        head(Prefs.name)
        val mems = Chats.memories().size
        row("🧠", "Memories", if (mems == 0) "What he remembers about you" else "$mems thing${if (mems == 1) "" else "s"} he remembers about you") {
            open(MemoriesActivity::class.java)
        }
        row("⚙", "Settings", "His look, name, voice and theme") { open(SettingsActivity::class.java) }
        if (svc?.floating == true) {
            row("🏠", "Open the app", "His home screen") { open(MainActivity::class.java) }
            row("↩", "Send ${Prefs.name} back into the app", "He stops floating over other apps") { run { Prefs.floating = false; BoltService.restart(this) } }
        }

        val sc = ScrollView(this).apply { addView(col); isVerticalScrollBarEnabled = false }
        setContentView(sc)
        Theme.dress(sc)
        window.setLayout((resources.displayMetrics.widthPixels - dp(24)).coerceAtMost(dp(380)), ViewGroup.LayoutParams.WRAP_CONTENT)
        window.setGravity(Gravity.TOP)
        window.setBackgroundDrawable(android.graphics.drawable.ColorDrawable(Color.TRANSPARENT))
        window.attributes = window.attributes.apply { y = dp(32) }
    }
}
