package com.boltbuddy.bolt

import android.animation.Animator
import android.animation.AnimatorListenerAdapter
import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognizerIntent
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.Gravity
import android.view.MotionEvent
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import kotlin.math.abs

/** Your notes as pages of a lined paper pad: swipe (or ◀ ▶) to flip, write on a page to add to it, ＋ for a new page.
 *  The same notes as the Notes screen and the PC. Extras: "id" opens on that note, "new" on a blank page. */
class NotepadActivity : Activity() {
    companion object {
        /** The note on the page that's open (for "add to this note: …"), or null when the pad is closed. */
        @Volatile var showing: String? = null
        private const val REQ_SAY = 41
        private const val PAPER = "#fdf8e4"
        private const val INK = "#25324a"

        fun open(ctx: Context, id: String? = null, new: Boolean = false): Intent =
            Intent(ctx, NotepadActivity::class.java).putExtra("id", id).putExtra("new", new)
                .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or (if (ctx is Activity) 0 else Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    /** Oldest first, so a page stays where it is when you write on it. */
    private var pages: List<NoteItem> = emptyList()
    private var i = 0
    /** The note on this page, or null for a new page nothing's been written on yet. */
    private var cur: String? = null
    private var loading = false
    private lateinit var sheet: FrameLayout
    private lateinit var paper: Paper
    private lateinit var where: TextView
    private lateinit var saved: TextView
    private lateinit var prev: Button
    private lateinit var next: Button
    private val main = Handler(Looper.getMainLooper())
    private var typing = false
    private val saver = Runnable { save() }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    /** The paper: ruled lines that follow the text as it scrolls, a red margin, and the holes along the top. */
    inner class Paper(ctx: Context) : EditText(ctx) {
        private val p = Paint(Paint.ANTI_ALIAS_FLAG)
        init {
            setBackgroundColor(Color.TRANSPARENT)
            setTextColor(Color.parseColor(INK)); setHintTextColor(Color.parseColor("#9a9a88"))
            textSize = 19f
            typeface = Typeface.create("casual", Typeface.NORMAL)
            gravity = Gravity.TOP or Gravity.START
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            isSingleLine = false; setHorizontallyScrolling(false)
            setPadding(dp(46), dp(30), dp(14), dp(16))
            setLineSpacing(dp(4).toFloat(), 1f)
            tag = "noskin"
        }

        override fun onDraw(cv: Canvas) {
            val step = lineHeight.toFloat()
            p.strokeWidth = dp(1).toFloat()
            p.color = Color.parseColor("#cdd8e6")
            val first = layout?.getLineBaseline(0)?.toFloat()?.plus(totalPaddingTop + dp(5)) ?: (paddingTop + step)
            var y = first
            val bottom = scrollY + height.toFloat() + step
            while (y < bottom) { cv.drawLine(0f, y, width.toFloat(), y, p); y += step }
            p.color = Color.parseColor("#f0a3a3")
            cv.drawLine(dp(36).toFloat(), scrollY.toFloat(), dp(36).toFloat(), scrollY + height.toFloat(), p)
            super.onDraw(cv)
        }
    }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE or WindowManager.LayoutParams.SOFT_INPUT_STATE_HIDDEN)
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(Theme.bg)
            setOnApplyWindowInsetsListener { v, ins ->
                @Suppress("DEPRECATION") v.setPadding(dp(12), ins.systemWindowInsetTop + dp(6), dp(12), ins.systemWindowInsetBottom + dp(8)); ins
            }
        }
        // header: title, saved, close
        val top = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(4), 0, 0, dp(6)) }
        top.addView(TextView(this).apply { text = "📒 Notepad"; textSize = 19f; setTextColor(Theme.text); paint.isFakeBoldText = true })
        saved = TextView(this).apply { textSize = 13f; setTextColor(Theme.muted); setPadding(dp(10), 0, 0, 0) }
        top.addView(saved, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        top.addView(small("🎙", "Say a line") { say() }, LinearLayout.LayoutParams(dp(52), dp(46)))
        top.addView(small("✕", "Close") { finish() }, LinearLayout.LayoutParams(dp(52), dp(46)))
        root.addView(top)

        // the page
        sheet = object : FrameLayout(this) {
            private val p = Paint(Paint.ANTI_ALIAS_FLAG)
            override fun dispatchDraw(cv: Canvas) {
                super.dispatchDraw(cv)
                val n = 7; val gap = width / (n + 1f)
                for (k in 1..n) {                                     // the holes and the rings through them
                    val x = gap * k
                    p.style = Paint.Style.FILL; p.color = Theme.bg
                    cv.drawCircle(x, dp(14).toFloat(), dp(5).toFloat(), p)
                    p.style = Paint.Style.STROKE; p.strokeWidth = dp(3).toFloat(); p.color = Color.parseColor("#b9bec8")
                    cv.drawArc(RectF(x - dp(7), dp(1).toFloat(), x + dp(7), dp(27).toFloat()), 180f, 180f, false, p)
                }
            }
        }.apply {
            background = GradientDrawable().apply { setColor(Color.parseColor(PAPER)); cornerRadius = dp(10).toFloat(); setStroke(dp(1), Color.parseColor("#e6dcb8")) }
            elevation = dp(6).toFloat(); clipToOutline = true
        }
        paper = Paper(this)
        sheet.addView(paper, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        root.addView(sheet, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f).apply { setMargins(dp(2), dp(4), dp(2), dp(8)) })
        paper.addTextChangedListener(object : TextWatcher {
            override fun afterTextChanged(s: Editable?) {
                if (loading) return
                saved.text = "…"; typing = true; main.removeCallbacks(saver); main.postDelayed(saver, 700)
            }
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
        })
        // swipe sideways to flip; the paper still scrolls and takes taps
        var downX = 0f; var downY = 0f; var downT = 0L
        @Suppress("ClickableViewAccessibility")
        paper.setOnTouchListener { _, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> { downX = e.rawX; downY = e.rawY; downT = e.eventTime }
                MotionEvent.ACTION_UP -> {
                    val dx = e.rawX - downX; val dy = e.rawY - downY
                    if (abs(dx) > dp(80) && abs(dx) > abs(dy) * 1.5f && e.eventTime - downT < 600) {
                        flip(if (dx < 0) 1 else -1)
                        e.action = MotionEvent.ACTION_CANCEL               // a flip, not a tap or a text selection
                    }
                }
            }
            false
        }

        // footer: ◀ page ▶, new page, tear out
        val foot = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        prev = small("◀", "Previous page") { flip(-1) }
        next = small("▶", "Next page") { flip(1) }
        where = TextView(this).apply { textSize = 14f; setTextColor(Theme.muted); gravity = Gravity.CENTER; maxLines = 1 }
        val sq = { LinearLayout.LayoutParams(dp(52), dp(46)) }
        foot.addView(prev, sq())
        foot.addView(where, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        foot.addView(next, sq())
        foot.addView(small("＋ Page", "New page") { newPage() }.apply { tag = "go" }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(46)))
        foot.addView(small("🗑", "Tear out this page") { tearOut() }, sq())
        root.addView(foot)
        setContentView(root)
        Theme.dress(root)
        go(intent)
    }

    /** A compact button (the theme's buttons are wide). */
    private fun small(label: String, about: String, on: () -> Unit) = Button(this).apply {
        text = label; contentDescription = about; isAllCaps = false; minWidth = 0; minimumWidth = 0; setOnClickListener { on() }
    }

    override fun onNewIntent(i: Intent) { super.onNewIntent(i); save(); go(i) }

    private fun go(it: Intent?) {
        load()
        val id = it?.getStringExtra("id")
        i = when {
            it?.getBooleanExtra("new", false) == true -> pages.size
            !id.isNullOrEmpty() -> pages.indexOfFirst { p -> p.id == id }.takeIf { k -> k >= 0 } ?: (pages.size - 1)
            else -> (pages.size - 1).coerceAtLeast(0)
        }
        show(i, 0)
        if (cur == null) { paper.requestFocus(); window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE or WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE) }
    }

    override fun onResume() {
        super.onResume()
        showing = cur
        Prefs.notesChanged = { runOnUiThread { outside() } }          // the PC or the chat changed one
    }

    override fun onPause() {
        super.onPause()
        save()
        showing = null
        Prefs.notesChanged = null
    }

    private fun load() { pages = Prefs.notes().sortedBy { it.c } }

    /** Show page k (pages.size = a new blank page). way: -1 back, 1 forward, 0 no turning. */
    private fun show(k: Int, way: Int) {
        val put = {
            i = k.coerceIn(0, pages.size)
            val n = pages.getOrNull(i)
            cur = n?.id
            showing = cur
            loading = true
            paper.setText(n?.text.orEmpty()); paper.setSelection(paper.text.length)
            loading = false
            paper.hint = if (n == null) "Write something…" else null
            paper.scrollTo(0, 0)
            val total = pages.size + if (n == null) 1 else 0
            where.text = "Page ${i + 1} of $total" + if (n == null) " · new" else ""
            prev.isEnabled = i > 0; prev.alpha = if (i > 0) 1f else .35f
            next.isEnabled = i < pages.size - 1; next.alpha = if (next.isEnabled) 1f else .35f
            saved.text = ""
        }
        if (way == 0 || sheet.width == 0) return put()
        val w = sheet.width.toFloat()
        sheet.animate().translationX(-way * w * .6f).rotationY(way * 18f).alpha(0f).setDuration(150)
            .setListener(object : AnimatorListenerAdapter() {
                override fun onAnimationEnd(a: Animator) {
                    sheet.animate().setListener(null)
                    put()
                    sheet.translationX = way * w * .6f; sheet.rotationY = -way * 18f
                    sheet.animate().translationX(0f).rotationY(0f).alpha(1f).setDuration(170).start()
                }
            }).start()
    }

    private fun flip(way: Int) {
        save()
        val k = i + way
        if (k < 0 || k > pages.size - 1) return            // nothing past the last page: ＋ Page makes a new one
        show(k, way)
    }

    private fun newPage() {
        save()
        if (cur == null && paper.text.isBlank()) { paper.requestFocus(); return }
        show(pages.size, 1)
        paper.requestFocus()
        (getSystemService(INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager).showSoftInput(paper, 0)
    }

    /** Write the page down: a new note, or the change to this one. A page you rubbed out completely isn't saved (tear it out instead). */
    private fun save() {
        main.removeCallbacks(saver)
        typing = false
        val text = NoteItem.clean(paper.text.toString())
        val id = cur
        if (text.isEmpty()) { if (id == null) saved.text = ""; return }
        when {
            id == null -> { val made = Prefs.addNote(text); cur = made.id; showing = cur; load() }
            pages.firstOrNull { it.id == id }?.text != text -> { Prefs.editNote(id, text); load() }
            else -> { saved.text = ""; return }
        }
        i = pages.indexOfFirst { it.id == cur }.coerceAtLeast(0)
        where.text = "Page ${i + 1} of ${pages.size}"
        prev.isEnabled = i > 0; prev.alpha = if (i > 0) 1f else .35f
        saved.text = "Saved"
        if (Sync.on) Sync.kick()
    }

    private fun tearOut() {
        val id = cur
        if (id == null) { loading = true; paper.setText(""); loading = false; return show((pages.size - 1).coerceAtLeast(0), -1) }
        AlertDialog.Builder(this).setTitle("Tear out this page?")
            .setMessage(pages.firstOrNull { it.id == id }?.title.orEmpty())
            .setPositiveButton("Tear it out") { _, _ ->
                main.removeCallbacks(saver)
                Prefs.deleteNote(id); load()
                if (Sync.on) Sync.kick()
                show(i.coerceAtMost(pages.size - 1).coerceAtLeast(0), -1)
            }
            .setNegativeButton("Keep it", null).show()
    }

    /** Changed somewhere else: follow along, unless you're in the middle of writing. */
    private fun outside() {
        load()
        if (typing) return
        val id = cur ?: return
        val n = pages.firstOrNull { it.id == id }
        if (n == null) return show(i.coerceAtMost(pages.size - 1).coerceAtLeast(0), 0)
        if (n.text != paper.text.toString()) { val at = paper.selectionStart; loading = true; paper.setText(n.text); loading = false; paper.setSelection(at.coerceIn(0, paper.text.length)) }
        i = pages.indexOf(n)
        where.text = "Page ${i + 1} of ${pages.size}"
        next.isEnabled = i < pages.size - 1; next.alpha = if (next.isEnabled) 1f else .35f
    }

    /** 🎙: say a line and it goes at the end of the page. */
    private fun say() {
        val it = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
            .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            .putExtra(RecognizerIntent.EXTRA_PROMPT, "Say what to add")
        try { @Suppress("DEPRECATION") startActivityForResult(it, REQ_SAY) } catch (_: Exception) { saved.text = "Speech isn't available" }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        @Suppress("DEPRECATION") super.onActivityResult(req, res, data)
        if (req != REQ_SAY || res != RESULT_OK) return
        val said = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.trim().orEmpty()
        if (said.isEmpty()) return
        val now = paper.text.toString()
        val line = if (now.isBlank()) said.replaceFirstChar { it.uppercase() } else NoteItem.added(now, said).removePrefix(now.trimEnd())
        paper.setText(now.trimEnd() + line); paper.setSelection(paper.text.length)
        save()
    }
}
