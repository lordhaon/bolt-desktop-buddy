package com.boltbuddy.bolt

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import kotlin.math.abs
import kotlin.math.min
import kotlin.random.Random

/** The mini-games: Star Catch (steer and catch) and Copy Me (remember his moves). Scores turn into coins. */
class GameActivity : Activity() {
    companion object {
        const val CATCH = "catch"
        const val COPY = "copy"
        fun open(ctx: Context, game: String) = ctx.startActivity(Intent(ctx, GameActivity::class.java).putExtra("game", game))
    }

    private var game = CATCH
    private lateinit var root: FrameLayout
    private var catchView: CatchView? = null
    private var copyView: CopyView? = null
    private var over: View? = null
    fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        game = if (intent.getStringExtra("game") == COPY) COPY else CATCH
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        root = FrameLayout(this).apply {
            setBackgroundColor(Theme.deep)
            setOnApplyWindowInsetsListener { v, ins ->
                @Suppress("DEPRECATION")
                v.setPadding(0, ins.systemWindowInsetTop, 0, ins.systemWindowInsetBottom); ins
            }
        }
        setContentView(root)
        begin()
    }

    private fun begin() {
        root.removeAllViews()
        over = null; catchView = null; copyView = null
        val match = FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        if (game == CATCH) catchView = CatchView(this).also { root.addView(it, match) }
        else {
            val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            val v = CopyView(this)
            copyView = v
            col.addView(v, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
            for (pair in CopyView.MOVES.indices.chunked(2)) {
                val row = LinearLayout(this)
                for (i in pair) row.addView(Button(this).apply {
                    text = CopyView.MOVES[i]; isAllCaps = false; textSize = 18f; setOnClickListener { v.press(i) }
                }, LinearLayout.LayoutParams(0, dp(76), 1f))
                col.addView(row)
            }
            root.addView(col, match)
            Theme.skin(col)
        }
    }

    /** The round is over: pay out and show how it went. */
    fun finished(score: Int, coins: Int) {
        if (over != null || isFinishing) return
        val old = Pet.now().best[game] ?: 0
        Pet.earn { finishGame(game, score, coins) }
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL; setPadding(dp(24), dp(20), dp(24), dp(16)); isClickable = true
            background = GradientDrawable().apply { setColor(Theme.bg); cornerRadius = dp(16).toFloat(); setStroke(dp(2), Theme.border) }
        }
        fun line(t: String, size: Float, col: Int = Color.WHITE, bold: Boolean = false) = box.addView(TextView(this).apply {
            text = t; textSize = size; setTextColor(col); paint.isFakeBoldText = bold; gravity = Gravity.CENTER; setPadding(0, dp(3), 0, dp(3))
        })
        line(if (score > old) "🏆 New best!" else if (score == 0) "Good try!" else "Nice one!", 22f, Theme.head, true)
        line(if (game == CATCH) "Score $score" else "You copied $score ${if (score == 1) "move" else "moves"}", 18f)
        line("Best ${maxOf(score, old)}   ·   +$coins 🪙", 16f, Theme.text)
        val row = LinearLayout(this).apply { gravity = Gravity.CENTER; setPadding(0, dp(10), 0, 0) }
        val tired = Pet.now().energy < Pet.GAME_ENERGY
        if (tired) line("${Prefs.name} is too tired to go again. Nap time!", 14f, Theme.muted)
        row.addView(Button(this).apply { text = "Done"; setOnClickListener { finish() } })
        if (!tired) row.addView(Button(this).apply { text = "Again"; tag = "go"; setOnClickListener { begin() } })
        box.addView(row)
        Theme.skin(box)
        over = box
        root.addView(box, FrameLayout.LayoutParams(dp(300), ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER))
    }

    override fun onPause() { super.onPause(); catchView?.pause(); copyView?.pause() }
    override fun onResume() { super.onResume(); copyView?.resume() }
}

/** Drag to steer him. Stars +1, batteries +3, hearts +1 life; zaps cost a heart. */
@SuppressLint("ViewConstructor")
class CatchView(private val act: GameActivity) : View(act) {
    private class Drop(val kind: Int, var x: Float, var y: Float, val v: Float)     // 0 star, 1 battery, 2 zap, 3 heart
    private val d = resources.displayMetrics.density
    private val drops = ArrayList<Drop>()
    private val pose = Pose()
    private val look = Prefs.look
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE; textSize = 20 * d; isFakeBoldText = true }
    private var x = -1f
    private var goal = -1f
    private var facing = 1
    private var last = 0L
    private var time = 0f
    private var nextDrop = 0.6f
    private var lives = 3
    private var score = 0
    private var combo = 0
    private var hurt = 0f
    private var cheer = 0f
    private var t = 0
    private var running = false
    private var started = false
    private var done = false
    private val s = 4f * d
    private val q = 2.4f * d

    fun pause() { running = false; last = 0; if (started && !done) invalidate() }

    private fun mult() = min(4, 1 + combo / 10)

    @SuppressLint("ClickableViewAccessibility")
    override fun onTouchEvent(e: MotionEvent): Boolean {
        if (done) return false
        if (e.actionMasked == MotionEvent.ACTION_DOWN && !running) { running = true; started = true; last = 0; invalidate() }
        if (e.actionMasked == MotionEvent.ACTION_DOWN || e.actionMasked == MotionEvent.ACTION_MOVE) goal = e.x
        return true
    }

    private fun step(dt: Float, w: Float, floor: Float) {
        time += dt
        t = (time * 30).toInt()
        hurt = maxOf(0f, hurt - dt); cheer = maxOf(0f, cheer - dt)
        val half = Robot.GRID_W * s / 2
        val by = (goal - x).coerceIn(-620 * d * dt, 620 * d * dt)
        if (abs(goal - x) > 4 * d) facing = if (by > 0) 1 else -1
        x = (x + by).coerceIn(half, w - half)
        pose.t = t
        pose.legs = if (abs(by) > d * 0.4f) (t / 4) % 4 else 1
        pose.by = if (pose.legs == 0 || pose.legs == 2) 1 else 0
        pose.eyes = if (hurt > 0) "x" else if (cheer > 0) "happy" else null
        pose.arms = if (hurt > 0) "flop" else "up"
        nextDrop -= dt
        if (nextDrop <= 0) {
            nextDrop = maxOf(0.28f, 0.85f - time * 0.008f) * (0.7f + Random.nextFloat() * 0.6f)
            val r = Random.nextFloat()
            val bad = min(0.42f, 0.16f + time * 0.004f)
            val kind = when { r < bad -> 2; r < bad + 0.08f -> 1; r < bad + 0.10f && lives < 3 -> 3; else -> 0 }
            val m = 22 * d
            drops.add(Drop(kind, m + Random.nextFloat() * (w - 2 * m), -20 * d, (190 + min(330f, time * 5) + Random.nextFloat() * 70) * d))
        }
        val top = floor - Robot.GRID_H * s
        val i = drops.iterator()
        while (i.hasNext()) {
            val o = i.next()
            o.y += o.v * dt
            if (o.y > top - 2 * s && o.y < floor && abs(o.x - x) < half + 6 * d) {
                i.remove()
                when (o.kind) {
                    0 -> { combo++; score += mult(); cheer = 0.4f }
                    1 -> { combo++; score += 3 * mult(); cheer = 0.6f }
                    3 -> { lives = min(3, lives + 1); cheer = 0.6f }
                    else -> { combo = 0; lives--; hurt = 0.7f; performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS) }
                }
            } else if (o.y > floor + 10 * d) { i.remove(); if (o.kind == 0) combo = 0 }
        }
        if (lives <= 0) {
            done = true; running = false
            act.finished(score, min(60, score / 2))
        }
    }

    override fun onDraw(cv: Canvas) {
        val w = width.toFloat(); val h = height.toFloat()
        if (w <= 0) return
        val floor = h - 10 * d
        if (x < 0) { x = w / 2; goal = x }
        val now = System.nanoTime()
        if (running) {
            if (last != 0L) step(min(0.05f, (now - last) / 1e9f), w, floor)
            last = now
        }
        Theme.paintStage(cv, w, h, d)
        for (o in drops) when (o.kind) {
            0 -> PetArt.star(cv, o.x, o.y, q)
            1 -> PetArt.battery(cv, o.x, o.y, q)
            3 -> PetArt.heart(cv, o.x, o.y, q)
            else -> PetArt.zap(cv, o.x, o.y, q, t)
        }
        cv.save()
        cv.translate(x - Robot.GRID_W * s / 2, floor - Robot.GRID_H * s)
        if (facing < 0) cv.scale(-1f, 1f, Robot.GRID_W * s / 2, 0f)
        Robot.draw(cv, s, pose, look)
        PetArt.hat(cv, s, pose, look["animal"]!!, Pet.hat)
        cv.restore()
        text.textAlign = Paint.Align.LEFT; text.textSize = 22 * d
        cv.drawText("$score", 16 * d, 34 * d, text)
        if (mult() > 1) { text.textSize = 15 * d; cv.drawText("×${mult()} combo", 16 * d, 56 * d, text) }
        for (k in 0 until 3) PetArt.heart(cv, w - (24 + k * 26) * d, 26 * d, 3 * d, if (k < lives) Color.parseColor("#e0533d") else Color.argb(90, 255, 255, 255))
        if (!running && !done) {
            text.textAlign = Paint.Align.CENTER; text.textSize = 24 * d
            cv.drawText(if (started) "Paused" else "Star Catch", w / 2, h * 0.36f, text)
            text.textSize = 16 * d
            cv.drawText(if (started) "Touch to carry on" else "Drag to steer. Catch stars, dodge zaps!", w / 2, h * 0.36f + 30 * d, text)
            if (!started) cv.drawText("Touch to start", w / 2, h * 0.36f + 56 * d, text)
        }
        if (running) postInvalidateOnAnimation()
    }
}

/** He shows you some moves; press them back in the same order. One more each round. */
@SuppressLint("ViewConstructor")
class CopyView(private val act: GameActivity) : View(act) {
    companion object { val MOVES = listOf("👋  Wave", "🙌  Arms up", "🪑  Sit", "😊  Smile") }
    private val d = resources.displayMetrics.density
    private val look = Prefs.look
    private val text = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE; textAlign = Paint.Align.CENTER; isFakeBoldText = true }
    private val seq = ArrayList<Int>()
    private val pose = Pose()
    private var at = 0                         // next one you have to press
    private var showing = -1                   // the move he's doing right now
    private var yours = false
    private var done = false
    private var msg = "Watch closely…"
    private var tick = 0
    private val frames = object : Runnable { override fun run() { tick++; invalidate(); postDelayed(this, 33) } }

    override fun onAttachedToWindow() { super.onAttachedToWindow(); post(frames); postDelayed({ nextRound() }, 900) }
    override fun onDetachedFromWindow() { done = true; removeCallbacks(frames); super.onDetachedFromWindow() }

    fun pause() { removeCallbacks(frames) }
    fun resume() { removeCallbacks(frames); post(frames) }

    private fun nextRound() {
        if (done) return
        seq.add(Random.nextInt(MOVES.size))
        yours = false; at = 0; msg = "Watch closely…"
        val gap = maxOf(420L, 820L - seq.size * 25)
        for ((i, m) in seq.withIndex()) {
            postDelayed({ if (!done) showing = m }, 500 + i * gap)
            postDelayed({ if (!done) showing = -1 }, 500 + i * gap + gap * 7 / 10)
        }
        postDelayed({ if (!done) { yours = true; msg = "Your turn!" } }, 500 + seq.size * gap)
    }

    fun press(i: Int) {
        if (!yours || done) return
        showing = i
        val token = at
        postDelayed({ if (!done && yours && at == token + 1) showing = -1 }, 380)
        if (i != seq[at]) {
            done = true; yours = false; msg = "Oops! It was “${MOVES[seq[at]].substringAfter("  ")}”."
            performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS)
            val score = seq.size - 1
            act.window.decorView.postDelayed({ act.finished(score, min(60, score * (score + 1) / 2)) }, 1300)
            return
        }
        at++
        if (at == seq.size) {
            yours = false; msg = listOf("Got it!", "Yes!", "Perfect!").random()
            postDelayed({ showing = -1 }, 400)
            postDelayed({ nextRound() }, 900)
        }
    }

    override fun onDraw(cv: Canvas) {
        val w = width.toFloat(); val h = height.toFloat()
        Theme.paintStage(cv, w, h, d)
        val s = min(w / 26, h / 40)
        pose.t = tick; pose.legs = 1; pose.by = if (showing < 0 && (tick / 30) % 2 == 1) 1 else 0
        pose.arms = "down"; pose.eyes = if (done) "x" else null
        when (showing) {
            0 -> pose.arms = if ((tick / 5) % 2 == 1) "wave" else "wave2"
            1 -> pose.arms = "up"
            2 -> { pose.legs = Pose.SIT; pose.by = 2 }
            3 -> { pose.eyes = "happy"; pose.mouth = true }
        }
        if (showing != 3) pose.mouth = false
        cv.save()
        cv.translate(w / 2 - Robot.GRID_W * s / 2, h - 10 * d - Robot.GRID_H * s)
        Robot.draw(cv, s, pose, look)
        PetArt.hat(cv, s, pose, look["animal"]!!, Pet.hat)
        cv.restore()
        text.textSize = 24 * d
        cv.drawText("Copy Me  ·  round ${maxOf(1, seq.size)}", w / 2, 40 * d, text)
        text.textSize = 18 * d
        cv.drawText(msg, w / 2, 70 * d, text)
        if (showing >= 0) cv.drawText(MOVES[showing], w / 2, 100 * d, text)
    }
}
