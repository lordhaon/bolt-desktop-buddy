package com.boltbuddy.bolt

import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.WindowInsets
import android.view.WindowManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.random.Random

class BoltService : Service() {

    companion object {
        var instance: BoltService? = null
            private set
        const val CH_STATUS = "bolt_status"
        const val CH_REM = "bolt_reminders"

        fun start(ctx: Context) {
            Prefs.init(ctx)
            Prefs.running = true
            val i = Intent(ctx, BoltService::class.java)
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i)
        }

        fun stop(ctx: Context) {
            Prefs.init(ctx)
            Prefs.running = false
            ctx.stopService(Intent(ctx, BoltService::class.java))
        }

        /** Restart so a change to "float on screen" takes effect. */
        fun restart(ctx: Context) {
            ctx.stopService(Intent(ctx, BoltService::class.java))
            Handler(Looper.getMainLooper()).postDelayed({ start(ctx) }, 300)
        }
    }

    private val ROBOT_OUCH_LIGHT = listOf("Oof.", "Hey! Careful!", "I'm okay! I'm okay.", "Graceful as always.")
    private val ROBOT_OUCH_MED = listOf("OW! My circuits!", "That's gonna leave a dent.", "Who put the floor there?!",
        "I saw my whole boot sequence flash before my eyes.")
    private val ROBOT_OUCH_BIG = listOf("CRITICAL DAMAGE! …just kidding. Mostly.", "Everything hurts. Even my firmware.",
        "My screen! You cracked my SCREEN!", "Do you know how much a replacement antenna costs?!")
    private val ROBOT_CATCH = listOf("Rocket boots, ACTIVATE!", "Nice try, gravity.", "Stuck the landing!", "Whoa! Saved it!")
    // what an animal buddy says instead (the PC's PET_FLAVOR lines)
    private val PET_OUCH_LIGHT = listOf("Oof.", "Graceful. Totally meant that.", "Stuck the landing! ...mostly.",
        "Hey, careful with the merchandise.", "Blub. I'm fine.", "A little warning next time?", "My tiny toe beans say hi.")
    private val PET_OUCH_MED = listOf("OW. My gills!", "I think I bit my tail.", "Who moved the floor?!", "Rude. Very rude.",
        "That's going in my incident report.", "I'm fine. I'm FINE. Everything's spinning, but I'm fine.",
        "I can taste my own pond water.", "Three out of ten. The landing was not my best work.")
    private val PET_OUCH_BIG = listOf("WHO TURNED ON GRAVITY?!", "I saw my whole life flash before my eyes. It was mostly naps.",
        "I need a BANDAGE. Do you know how expensive cute bandages are?", "I can hear colors now. Is that normal?",
        "Is this... is this the big pond in the sky?", "Everything hurts and my ears are all tangled.",
        "My wings chose violence today. Against ME.", "Note to self: flap the wings BEFORE the ground.")
    private val PET_CATCH = listOf("Tiny wings, don't fail me now!", "Not today, gravity!", "FLAP! FLAP! FLAP!",
        "Wings! WINGS!", "Emergency fluffy landing!", "Nailed it.", "Smooth. Like a bubble.")
    val pet get() = Robot.isPet(look)
    private val OUCH_LIGHT get() = if (pet) PET_OUCH_LIGHT else ROBOT_OUCH_LIGHT
    private val OUCH_MED get() = if (pet) PET_OUCH_MED else ROBOT_OUCH_MED
    private val OUCH_BIG get() = if (pet) PET_OUCH_BIG else ROBOT_OUCH_BIG
    private val CATCH get() = if (pet) PET_CATCH else ROBOT_CATCH
    private val POKE = listOf("Let me lie here a minute.", "Too soon.", "Ow, don't poke the injured.")
    private val PICKUP = listOf("Wheee!", "Put me down!", "Where are we going?", "I'm flying! Sort of.")

    // ------------------------------------------------------------ windows
    private lateinit var wm: WindowManager
    private var botView: BotView? = null
    private var botLp: WindowManager.LayoutParams? = null
    private var fxView: View? = null                      // floating: the see-through window effects play in
    private var fxLp: WindowManager.LayoutParams? = null
    private var fxAt = android.graphics.RectF()
    val effects = LinkedHashMap<String, Fx.Playing>()
    private lateinit var bubble: TextView
    private var bubbleLp: WindowManager.LayoutParams? = null
    /** true: Bolt floats over other apps. false: he only appears on the app's stage. */
    var floating = false
        private set
    var stage: StageView? = null
        private set
    private var statusText = ""
    var linkUi: LinkUi? = null
        private set
    /** Holding a parcel (bot-friends delivery). */
    var carrying = false
    /** Delivery portal above Bolt (in-app stage), like the PC's portal above the network icon. */
    var portalX = 0f; var portalY = 0f; var portalOpenAt = 0L; var portalCloseAt = 0L
    /** The portal's style (a theme's name): ours when sending, the friend's when they deliver. */
    private var portalTheme: String? = null
    /** A friend's bot dropping out of the portal to hand over a parcel (their current look). */
    private var visitorLook: Map<String, String>? = null
    private var visitorAt = 0L; private var visitorLeaveAt = 0L; private var visitorHanded = false
    private val visitorPose = Pose()
    private var card: LinearLayout? = null
    private var cardLp: WindowManager.LayoutParams? = null
    private val main = Handler(Looper.getMainLooper())

    // ------------------------------------------------------------ state
    var s = 9f; var u = 3f                    // px per art cell, px per PC pixel
    var winW = 0; var winH = 0
    var fx = 0f; var fy = 0f; var vx = 0f; var vy = 0f
    var facing = 1
    var state = "idle"; var stateTicks = 60
    var t = 0; var frame = 0; var blinkTicks = 0
    var squash = floatArrayOf(1f, 1f, 0f); var spinMid = false
    var look = Robot.DEFAULT_LOOK
    var crash: IntArray? = null                // tier(0 light 1 med 2 big), t, splat, dizzy
    var damagedUntil = 0L
    var alertTicks = 0
    var talkUntil = 0L
    private var dropY = 0f; private var willCatch = false; private var bounced = false
    private var flyTarget = floatArrayOf(0f, 0f, 16f); private var flyCb: (() -> Unit)? = null
    private var trick: Trick? = null; private val trickQueue = ArrayList<String>()
    private var perchDx = 0.6f
    private var chatOpen = false
    private var nextTrickTick = 0
    private var bubbleHideAt = 0L
    private var screenW = 1080; private var screenH = 2400; private var floor = 2300f
    val particles = ArrayList<Particle>()
    private var screenOn = true
    private var lastItems = listOf<String>()

    /** Something on the stage: "food", "ball" or "coin" (stage coordinates, y = its bottom). */
    class Item(val kind: String, var x: Float, var y: Float, var vx: Float, var vy: Float, val food: Pet.Food? = null) { var life = 0 }
    val items = ArrayList<Item>()
    private var walkTo: Float? = null
    private var eating: Pet.Food? = null
    private var lastPat = 0L
    private var nextCoin = 900

    class Particle(var x: Float, var y: Float, val vx: Float, var vy: Float, val g: Float, var life: Float,
                   val size: Float, val color: Int, val kind: Int) { val max = life }

    class Trick(val name: String, val dur: Int, val x0: Float, val f: Int, val quiet: Boolean) { var t = 0 }

    private val tickRunnable = object : Runnable {
        override fun run() {
            tick()
            if (if (floating) screenOn else stage != null) main.postDelayed(this, 33)
        }
    }
    private val reminderRunnable = object : Runnable {
        override fun run() {
            checkReminders()
            try { Routines.tick(this@BoltService) } catch (_: Exception) {}
            main.postDelayed(this, 1000)
        }
    }
    private val updateRunnable = object : Runnable {
        override fun run() {
            Updater.dailyCheck(this@BoltService)
            main.postDelayed(this, 3_600_000)       // the check itself runs about once a day
        }
    }
    private val screenReceiver = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            screenOn = i.action != Intent.ACTION_SCREEN_OFF
            if (!floating) return
            main.removeCallbacks(tickRunnable)
            if (screenOn) main.post(tickRunnable)
        }
    }

    /** Unlocking, the screen going off, and the charger: routines can start with them. */
    private val routineEvents = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            val kind = when (i.action) { Intent.ACTION_USER_PRESENT -> "unlock"; Intent.ACTION_SCREEN_OFF -> "lock"
                Intent.ACTION_POWER_CONNECTED -> "plug"; Intent.ACTION_POWER_DISCONNECTED -> "unplug"; else -> return }
            try { Routines.event(this@BoltService, kind) } catch (_: Exception) {}
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        Prefs.init(this)
        Plugins.init(this)
        Voice.init(this)
        instance = this
        channels()
        Pet.listen { WatchLink.push(this) }              // coins, food, naps: the watch's tile keeps up
        WatchLink.push(this, force = true)
        floating = Prefs.floating && Settings.canDrawOverlays(this)
        statusText = statusLine()
        if (Build.VERSION.SDK_INT >= 34) startForeground(1, statusNotification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        else startForeground(1, statusNotification())

        wm = getSystemService(WINDOW_SERVICE) as WindowManager
        computeSize()
        setupBubble()
        if (floating) setupBot()
        registerReceiver(screenReceiver, IntentFilter().apply {
            addAction(Intent.ACTION_SCREEN_OFF); addAction(Intent.ACTION_SCREEN_ON)
        })
        registerReceiver(routineEvents, IntentFilter().apply {
            addAction(Intent.ACTION_USER_PRESENT); addAction(Intent.ACTION_SCREEN_OFF); addAction(Intent.ACTION_POWER_CONNECTED); addAction(Intent.ACTION_POWER_DISCONNECTED)
        })
        screenOn = (getSystemService(POWER_SERVICE) as PowerManager).isInteractive
        nextTrickTick = trickInterval()
        if (floating) main.post(tickRunnable)
        main.post(reminderRunnable)
        main.postDelayed(updateRunnable, 15_000)
        linkUi = LinkUi(this).also { BotLink.listener = it }
        try { BotLink.start(this) } catch (_: Exception) {}
        Sync.start()
        try { Routines.arm(this) } catch (_: Exception) {}
        main.postDelayed({ try { Routines.event(this, "start") } catch (_: Exception) {} }, 5000)
        if (floating) main.postDelayed({ say(listOf("Hi! I'm ${Prefs.name}. Tap me to chat!", "${Prefs.name}, reporting for duty!",
            "Ooh, a new screen to explore!").random(), 5) }, 800)
    }

    override fun onDestroy() {
        instance = null
        BotLink.listener = null
        Sync.stop()
        BotLink.stop()
        main.removeCallbacksAndMessages(null)
        try { unregisterReceiver(screenReceiver) } catch (_: Exception) {}
        try { unregisterReceiver(routineEvents) } catch (_: Exception) {}
        stage?.let { detachStage(it) }
        if (floating) for (v in listOfNotNull(botView, bubble, card)) try { wm.removeView(v) } catch (_: Exception) {}
        effects.clear(); fxTick()
        Voice.stop()
        super.onDestroy()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {            // buttons on the reminder notification
            "snooze" -> closeCard(snooze = true)
            "done" -> closeCard(snooze = false)
            "link_decide" -> linkUi?.answered(intent.getStringExtra("token") ?: "", intent.getBooleanExtra("yes", false))
        }
        return START_STICKY
    }

    private fun channels() {
        val nm = getSystemService(NotificationManager::class.java)
        nm.deleteNotificationChannel("bolt_running")
        nm.createNotificationChannel(NotificationChannel(CH_STATUS, "Bolt (always there)", NotificationManager.IMPORTANCE_LOW).apply {
            setShowBadge(false)
        })
        nm.createNotificationChannel(NotificationChannel(CH_REM, "Reminders", NotificationManager.IMPORTANCE_HIGH).apply {
            enableVibration(true)
        })
    }

    private fun activityIntent(cls: Class<*>, code: Int, listen: Boolean = false) = PendingIntent.getActivity(this, code,
        Intent(this, cls).putExtra("listen", listen).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    /** The quiet notification that keeps Bolt in your notification bar. */
    private fun statusNotification(): Notification = Notification.Builder(this, CH_STATUS)
        .setSmallIcon(R.drawable.ic_bolt)
        .setContentTitle(Prefs.name)
        .setContentText(statusText)
        .setContentIntent(activityIntent(MainActivity::class.java, 0))
        .addAction(Notification.Action.Builder(null, "💬 Chat", activityIntent(ChatActivity::class.java, 10)).build())
        .addAction(Notification.Action.Builder(null, "🎙 Talk", activityIntent(ChatActivity::class.java, 11, listen = true)).build())
        .setShowWhen(false).setOngoing(true).build()

    private fun statusLine(): String {
        val next = Prefs.reminders().minByOrNull { it.due } ?: return "No reminders set. Tap to see me."
        val fmt = if (next.due - System.currentTimeMillis() < 20 * 3_600_000L) "h:mm a" else "EEE h:mm a"
        return "Next: " + SimpleDateFormat(fmt, Locale.getDefault()).format(Date(next.due)) + " – " + next.text
    }

    private fun updateStatus() {
        WatchLink.push(this)                             // the watch's tile shows his needs and the next reminders too
        val line = statusLine()
        if (line == statusText) return
        statusText = line
        getSystemService(NotificationManager::class.java).notify(1, statusNotification())
    }

    // ------------------------------------------------------------ in-app stage
    fun attachStage(v: StageView) {
        if (floating || stage === v) return
        stage = v
        (bubble.parent as? android.view.ViewGroup)?.removeView(bubble)
        v.addView(bubble, android.widget.FrameLayout.LayoutParams(android.widget.FrameLayout.LayoutParams.WRAP_CONTENT,
            android.widget.FrameLayout.LayoutParams.WRAP_CONTENT))
        v.setOnTouchListener(TouchHandler(raw = false))
        measureScreen()
        if (fx < leftEdge() || fx > rightEdge() || t == 0) fx = (screenW - winW) / 2f
        if (state !in listOf("trick", "alert")) { fy = groundY(); if (state != "talk") setState("idle", 60) }
        main.removeCallbacks(tickRunnable)
        main.post(tickRunnable)
    }

    fun detachStage(v: StageView) {
        if (stage !== v) return
        stage = null
        main.removeCallbacks(tickRunnable)
        v.setOnTouchListener(null)
        (bubble.parent as? android.view.ViewGroup)?.removeView(bubble)
    }

    /** True when nobody would see a trick right now (in-app mode with the app closed). */
    fun needsStage() = !floating && stage == null

    private fun launch(cls: Class<*>) {
        val ctx: Context = stage?.context ?: this
        val i = Intent(ctx, cls)
        if (ctx !is android.app.Activity) i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        ctx.startActivity(i)
    }

    private fun overlayParams(w: Int, h: Int, touchable: Boolean = true) = WindowManager.LayoutParams(
        w, h, WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
        WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS or
            WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
            (if (touchable) 0 else WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE),
        PixelFormat.TRANSLUCENT
    ).apply {
        gravity = Gravity.TOP or Gravity.START
        if (Build.VERSION.SDK_INT >= 28) layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
    }

    private fun dp(v: Float) = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, resources.displayMetrics)

    // ------------------------------------------------------------ bot window
    private fun computeSize() {
        look = Prefs.look
        s = dp(Prefs.size)
        u = s / 3f
        winW = ((Robot.GRID_W + 2 * Robot.PAD_X) * s).toInt()
        winH = ((Robot.GRID_H + Robot.PAD_TOP + Robot.PAD_BOT) * s).toInt()
    }

    private fun setupBot() {
        measureScreen()
        val v = BotView(this)
        val lp = overlayParams(winW, winH)
        fx = screenW * 0.6f
        fy = groundY()
        lp.x = fx.toInt(); lp.y = fy.toInt()
        wm.addView(v, lp)
        v.setOnTouchListener(TouchHandler(raw = true))
        botView = v; botLp = lp
        bubbleLp = overlayParams(WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT)
        wm.addView(bubble, bubbleLp)
    }

    fun reloadLook() {
        val oldS = s
        computeSize()
        if (s != oldS) {
            botLp?.let { lp -> lp.width = winW; lp.height = winH; try { wm.updateViewLayout(botView, lp) } catch (_: Exception) {} }
            measureScreen(); fy = groundY()
        }
        stage?.invalidate()
        effect("poof")
        Voice.applySettings()
    }

    @Suppress("DEPRECATION")
    private fun measureScreen() {
        if (!floating) {
            val st = stage ?: return
            if (st.width <= 0) return
            screenW = st.width; screenH = st.height; floor = st.height - dp(10f)
            return
        }
        var navBottom: Int
        if (Build.VERSION.SDK_INT >= 30) {
            val m = wm.currentWindowMetrics
            screenW = m.bounds.width(); screenH = m.bounds.height()
            navBottom = m.windowInsets.getInsets(WindowInsets.Type.navigationBars()).bottom
        } else {
            val dm = android.util.DisplayMetrics()
            wm.defaultDisplay.getRealMetrics(dm)
            screenW = dm.widthPixels; screenH = dm.heightPixels
            val id = resources.getIdentifier("navigation_bar_height", "dimen", "android")
            navBottom = if (id > 0) resources.getDimensionPixelSize(id) else 0
        }
        floor = (screenH - navBottom).toFloat()
    }

    fun groundY() = floor - (Robot.PAD_TOP + Robot.GRID_H) * s
    private fun leftEdge() = -Robot.PAD_X * s
    private fun rightEdge() = screenW - winW + Robot.PAD_X * s

    // ------------------------------------------------------------ touch
    /** raw = true for the floating window (screen coordinates); false for the in-app stage (stage coordinates). */
    inner class TouchHandler(private val raw: Boolean) : View.OnTouchListener {
        private var downX = 0f; private var downY = 0f; private var offX = 0f; private var offY = 0f
        private var dragging = false; private var longPressed = false
        private val trail = ArrayList<FloatArray>()
        private val slop = ViewConfiguration.get(this@BoltService).scaledTouchSlop * 1.5f
        private var view: View? = null
        private val longPress = Runnable {
            longPressed = true
            view?.performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS)
            launch(MenuActivity::class.java)
        }

        private fun hit(x: Float, y: Float) =
            x >= fx + Robot.PAD_X * s - 2 * s && x <= fx + winW - Robot.PAD_X * s + 2 * s && y >= fy + Robot.PAD_TOP * s - 3 * s && y <= fy + winH

        @SuppressLint("ClickableViewAccessibility")
        override fun onTouch(v: View, e: MotionEvent): Boolean {
            val ex = if (raw) e.rawX else e.x
            val ey = if (raw) e.rawY else e.y
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> {
                    if (!raw && !hit(ex, ey)) { stageTap(ex, ey); return false }
                    v.parent?.requestDisallowInterceptTouchEvent(true)
                    view = v
                    downX = ex; downY = ey; offX = ex - fx; offY = ey - fy
                    dragging = false; longPressed = false; trail.clear()
                    main.postDelayed(longPress, 550)
                }
                MotionEvent.ACTION_MOVE -> {
                    if (!dragging && hypot(ex - downX, ey - downY) > slop && !longPressed) {
                        dragging = true
                        main.removeCallbacks(longPress)
                        abortAll()
                        if (Pet.napping) Pet.edit { napping = false }
                        setState("drag")
                        if (Random.nextFloat() < 0.35f) say(PICKUP.random(), 3)
                    }
                    if (dragging) {
                        fx = ex - offX; fy = ey - offY
                        if (!raw) { fx = fx.coerceIn(leftEdge(), rightEdge()); fy = fy.coerceIn(-Robot.PAD_TOP * s, groundY()) }
                        trail.add(floatArrayOf(e.eventTime.toFloat(), ex))
                        while (trail.size > 6) trail.removeAt(0)
                        moveBot()
                    }
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    main.removeCallbacks(longPress)
                    if (dragging) {
                        var throwVx = 0f
                        if (trail.size >= 2) {
                            val a = trail.first(); val b = trail.last()
                            if (b[0] > a[0]) throwVx = ((b[1] - a[1]) / (b[0] - a[0]) * 33f).coerceIn(-25 * u, 25 * u)
                        }
                        startFall(throwVx)
                    } else if (!longPressed && e.actionMasked == MotionEvent.ACTION_UP) tap()
                }
            }
            return true
        }
    }

    private fun tap() {
        when {
            state == "crash" -> say(POKE.random(), 3)
            state == "perch" -> say(listOf("Don't forget!", "Tap Done when you've done it!", "This is important!").random(), 3)
            state == "alert" -> { alertTicks = 0; setState("idle", 60); hideBubble() }
            trick != null -> say("Hey, I'm performing here!", 2)
            stage != null -> pat()
            else -> openChat()
        }
    }

    fun openChat() = launch(ChatActivity::class.java)

    fun setChatOpen(open: Boolean) {
        chatOpen = open
        if (open && state in listOf("idle", "walk", "sit", "alert")) {
            facing = if (fx + winW / 2 < screenW / 2) 1 else -1
            setState("talk", 1_000_000)
            hideBubble()
        } else if (!open && state == "talk") setState("idle", 60)
    }

    // ------------------------------------------------------------ speech bubble
    private fun setupBubble() {
        bubble = TextView(this).apply {
            textSize = 14f
            setPadding(dp(10f).toInt(), dp(7f).toInt(), dp(10f).toInt(), dp(7f).toInt())
            maxWidth = dp(250f).toInt()
            visibility = View.GONE
            setOnClickListener { hideBubble(); if (state == "alert") { alertTicks = 0; setState("idle", 60) } }
        }
    }

    /** Paper bubble for tech, parchment with a mossy edge for the forest (PC PANEL bubble colours). */
    private var bubbleTheme = ""
    private fun styleBubble() {
        val th = Theme.name()
        if (th == bubbleTheme) return
        bubbleTheme = th
        bubble.setTextColor(Theme.bubbleText)
        bubble.background = GradientDrawable().apply {
            setColor(Theme.bubble); cornerRadius = dp(12f); setStroke(dp(2f).toInt(), Theme.bubbleLine)
        }
    }

    fun say(text: String, secs: Int = 6, speak: Boolean = true) {
        styleBubble()
        bubble.text = text
        bubble.visibility = View.VISIBLE
        bubbleHideAt = System.currentTimeMillis() + max(secs * 1000L, text.length * 60L)
        placeBubble()
        if (speak) {
            Voice.say(text)
            talkUntil = System.currentTimeMillis() + (text.length * 70L).coerceAtMost(8000)
        }
    }

    fun sayStream(text: String) {        // AI reply growing word by word
        styleBubble()
        bubble.text = text
        bubble.visibility = View.VISIBLE
        bubbleHideAt = System.currentTimeMillis() + 15000
        placeBubble()
    }

    fun hideBubble() { bubble.visibility = View.GONE }

    private fun placeBubble() {
        if (bubble.visibility != View.VISIBLE) return
        bubble.measure(View.MeasureSpec.makeMeasureSpec(dp(250f).toInt(), View.MeasureSpec.AT_MOST),
            View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED))
        val bw = bubble.measuredWidth; val bh = bubble.measuredHeight
        val x = (fx + winW / 2 - bw / 2).coerceIn(dp(4f), screenW - bw - dp(4f))
        var y = fy + Robot.PAD_TOP * s - bh - dp(4f)
        if (y < dp(if (floating) 30f else 2f)) y = if (floating) fy + winH else dp(2f)
        val lp = bubbleLp
        if (lp == null) { bubble.x = x; bubble.y = y; return }
        if (lp.x != x.toInt() || lp.y != y.toInt()) {
            lp.x = x.toInt(); lp.y = y.toInt()
            try { wm.updateViewLayout(bubble, lp) } catch (_: Exception) {}
        }
    }

    // ------------------------------------------------------------ main loop
    fun setState(st: String, ticks: Int = 60) { state = st; stateTicks = ticks; Feelings.happened(st) }

    /** His mood for his face, worked out about once a second (Feelings). */
    private var feel = Faces.CONTENT
    private var feelAt = -1000
    private fun feelNow(): String {
        if (t - feelAt >= 30 || t < feelAt) { feelAt = t; feel = try { Feelings.now() } catch (_: Exception) { Faces.CONTENT } }
        return feel
    }

    private fun damaged() = System.currentTimeMillis() < damagedUntil

    private fun tick() {
        t++
        if (t % 30 == 0) measureScreen()
        val ground = groundY()
        squash = floatArrayOf(1f, 1f, 0f); spinMid = false
        when (state) {
            "drag" -> {}
            "fall" -> {
                vy += 1.4f * u; fy += vy; fx += vx; vx *= 0.99f
                if (fx <= leftEdge() || fx >= rightEdge()) vx = -vx * 0.5f
                if (willCatch && !bounced && vy > 6 * u && ground - fy <= vy * vy / (2 * 1.1f * u) + 25 * s) {
                    setState("catch"); say(CATCH.random(), 3)
                } else if (fy >= ground) { fy = ground; land() }
            }
            "catch" -> {
                vy = max(vy - 1.1f * u, 1.2f * u); fy += vy; fx += vx; vx *= 0.9f
                if (t % 2 == 0) spawn("exhaust", 2)
                if (fy >= ground) { fy = ground; spawn("dust", 6); setState("idle", 60) }
            }
            "crash" -> { fy = ground; crashTick() }
            "fly" -> flyTick()
            "hover" -> { fy = flyTarget[1] + sin(t * 0.15f) * 1.5f * s; if (t % 3 == 0) spawn("exhaust", 1) }
            "perch" -> perchTick()
            "trick" -> trickTick(ground)
            "chase" -> { fy = ground; chaseTick() }
            "eat" -> {
                fy = ground
                if (--stateTicks <= 0) {
                    eating = null; spawn("heart", 3); setState("patted", 40)
                    say(listOf("Yum!", "Mmm, delicious!", "More please!", "That hit the spot.").random(), 2)
                }
            }
            "nap" -> {
                fy = ground
                if (t % 45 == 0) spawn("z", 1)
                if (t % 30 == 0 && !Pet.napping) { setState("idle", 60); say("*yaaawn* That was a good nap!", 3) }
            }
            "alert" -> {
                fy = ground - abs(sin(t * 0.25f)) * 4 * s
                if (--alertTicks <= 0) setState("idle", 60)
            }
            else -> {
                fy = ground
                if (state == "walk") {
                    var speed = 1.5f * u
                    if (damaged()) speed *= if (frame < 2) 0.4f else 0.8f
                    fx += speed * facing
                    if (fx <= leftEdge()) facing = 1 else if (fx >= rightEdge()) facing = -1
                }
                if (state != "talk" && --stateTicks <= 0) pickNext()
                if (stage != null && state in listOf("idle", "walk", "sit")) {
                    if (items.any { it.kind != "coin" }) setState("chase")
                    else if (t % 15 == 0 && Pet.napping) setState("nap")
                }
                if (state in listOf("idle", "walk", "sit") && !chatOpen && Prefs.trickMinutes > 0 && t >= nextTrickTick) {
                    nextTrickTick = t + trickInterval()
                    doTrick("random", quiet = true)
                }
            }
        }
        itemsTick()
        if (state !in listOf("fly", "hover", "perch", "trick", "drag")) fx = fx.coerceIn(leftEdge(), rightEdge())
        if (blinkTicks > 0) blinkTicks-- else if (Random.nextFloat() < 0.012f) blinkTicks = 5
        if (t % 6 == 0) frame = (frame + 1) % 4
        if (damaged() && t % 25 == 0) spawn("smoke", 1)
        updateParticles()
        if (bubble.visibility == View.VISIBLE && System.currentTimeMillis() > bubbleHideAt) hideBubble()
        moveBot()
        fxTick()
        botView?.invalidate()
    }

    // ------------------------------------------------------------ pixel effects (Fx.kt)
    /** Play one over him: confetti, poof, zap, hearts, sleep, alert, sparkle, dizzy, halo. Loops go on for secs. */
    fun effect(name: String, secs: Double? = null): Boolean {
        if (!Prefs.effects || !visible()) return false
        val p = Fx.start(this, name, secs) ?: return false
        effects.remove(name); effects[name] = p
        fxTick()
        return true
    }

    private fun fxBox(p: Fx.Playing) = Fx.box(p, fx + winW / 2f, fy, s, Robot.PAD_TOP, Robot.GRID_H)

    private fun fxTick() {
        val now = System.currentTimeMillis()
        effects.entries.removeAll { it.value.frame(now) == null }
        if (!floating || effects.isEmpty()) {
            fxView?.let { try { wm.removeView(it) } catch (_: Exception) {} }
            fxView = null; fxLp = null
            return
        }
        val u = android.graphics.RectF()
        for (p in effects.values) fxBox(p).let { u.union(it[0], it[1], it[2], it[3]) }
        fxAt = u
        val lp = fxLp ?: overlayParams(1, 1, touchable = false).apply { alpha = 0.8f }    // ≤ 0.8: touches go through it
        val v = fxView ?: object : View(this) { override fun onDraw(cv: Canvas) { cv.translate(-fxAt.left, -fxAt.top); drawEffects(cv) } }
        val nx = u.left.toInt(); val ny = u.top.toInt(); val nw = u.width().toInt() + 1; val nh = u.height().toInt() + 1
        try {
            if (fxView == null) { lp.x = nx; lp.y = ny; lp.width = nw; lp.height = nh; wm.addView(v, lp); fxView = v; fxLp = lp }
            else if (lp.x != nx || lp.y != ny || lp.width != nw || lp.height != nh) { lp.x = nx; lp.y = ny; lp.width = nw; lp.height = nh; wm.updateViewLayout(v, lp) }
        } catch (_: Exception) { effects.clear(); fxView = null; fxLp = null; return }
        v.invalidate()
    }

    /** Effects in his coordinates (the stage's, or the screen's when floating). */
    fun drawEffects(cv: Canvas) {
        val now = System.currentTimeMillis()
        for (p in effects.values) Fx.draw(this, cv, p, p.frame(now) ?: continue, fxBox(p))
    }

    private fun moveBot() {
        val lp = botLp
        if (lp != null && (lp.x != fx.toInt() || lp.y != fy.toInt())) {
            lp.x = fx.toInt(); lp.y = fy.toInt()
            try { wm.updateViewLayout(botView, lp) } catch (_: Exception) {}
        }
        stage?.invalidate()
        placeBubble()
    }

    private fun trickInterval() = (Prefs.trickMinutes * 60 * 30 * Random.nextDouble(0.6, 1.4)).toInt().coerceAtLeast(600)

    private fun pickNext() {
        val r = Random.nextFloat()
        when {
            r < 0.45f -> { facing = if (Random.nextBoolean()) 1 else -1; setState("walk", Random.nextInt(60, 240)) }
            r < 0.8f -> setState("idle", Random.nextInt(60, 150))
            else -> setState("sit", Random.nextInt(150, 450))
        }
    }

    // ------------------------------------------------------------ falling and crashing
    private fun startFall(throwVx: Float) {
        vx = throwVx; vy = 0f; dropY = fy; bounced = false
        val height = groundY() - fy
        willCatch = height > 120 * u && Random.nextFloat() < Prefs.catchChance
        setState("fall")
    }

    private fun land() {
        val frac = ((groundY() - dropY) / max(1f, groundY())).coerceIn(0f, 1f)
        val tier = when { frac < 0.25f -> 0; frac < 0.6f -> 1; else -> 2 }
        if (tier == 2 && !bounced && vy > 10 * u) { bounced = true; vy = -vy * 0.3f; fy = groundY() - 1; spawn("dust", 8); return }
        vx = 0f; vy = 0f
        spawn("dust", 6 + tier * 4)
        if (tier >= 1) spawn("sparks", 6 + tier * 6)
        crash = intArrayOf(tier, 0, if (tier == 2) 70 else 30, if (tier == 0) 0 else if (tier == 1) 90 else 150)
        if (tier == 2) damagedUntil = System.currentTimeMillis() + 60_000
        setState("crash")
        say(when (tier) { 0 -> OUCH_LIGHT.random(); 1 -> OUCH_MED.random(); else -> OUCH_BIG.random() }, 4)
    }

    private fun crashTick() {
        val c = crash ?: return setState("idle", 60)
        c[1]++
        if (c[1] < c[2] && c[0] == 2 && c[1] < 10) squash = floatArrayOf(1.25f, 0.7f, 0f)
        if (c[1] >= c[2] + c[3]) { crash = null; setState("idle", 60) }
    }

    // ------------------------------------------------------------ rocket boots
    fun flyTo(x: Float, y: Float, speed: Float = 16f, cb: (() -> Unit)? = null) {
        flyTarget = floatArrayOf(x, y, speed); flyCb = cb; crash = null; setState("fly")
    }

    private fun flyTick() {
        val dx = flyTarget[0] - fx; val dy = flyTarget[1] - fy
        val dist = hypot(dx, dy)
        val speed = min(flyTarget[2] * u, max(2.5f * u, dist * 0.18f))
        if (abs(dx) > 3) facing = if (dx > 0) 1 else -1
        if (dist <= speed) {
            fx = flyTarget[0]; fy = flyTarget[1]; setState("hover")
            val cb = flyCb; flyCb = null; cb?.invoke()
        } else { fx += dx / dist * speed; fy += dy / dist * speed }
        if (t % 2 == 0) spawn("exhaust", 1)
    }

    private fun landSoftly(cb: (() -> Unit)? = null) {
        val gx = fx.coerceIn(leftEdge(), rightEdge())
        flyTo(gx, groundY() - 20 * s, 14f) { flyTo(gx, groundY(), 6f) { spawn("dust", 6); setState("idle", 60); cb?.invoke() } }
    }

    private fun abortAll() {
        trick = null; trickQueue.clear(); flyCb = null
    }

    // ------------------------------------------------------------ the pet game
    fun petChanged() { stage?.invalidate(); botView?.invalidate() }

    fun levelUp(level: Int) {
        if (!visible()) return
        spawn("sparks", 14); spawn("heart", 4); effect("confetti")
        say("Level $level! I got ${10 * level} coins!", 5)
        if (state in listOf("idle", "walk", "sit", "patted")) setState("wave", 70)
    }

    private fun busyNow() = state in listOf("drag", "fall", "catch", "crash", "fly", "hover", "perch", "trick", "alert")

    /** A pat on the head. */
    private fun pat() {
        if (state == "eat") return
        if (Pet.napping) { Pet.edit { napping = false }; setState("idle", 40); return say(listOf("Mmh? Five more minutes…", "I'm up, I'm up!").random(), 3) }
        spawn("heart", 2)
        if (!busyNow()) { setState("patted", 45); effect("hearts", 2.5) }
        val now = System.currentTimeMillis()
        if (now - lastPat < 4000) return                // lots of pats are lovely, but they only count now and then
        lastPat = now
        Pet.earn { cheer(3, 0, 1) }
        if (Random.nextFloat() < 0.35f) say(listOf("Hehe!", "That tickles!", "You're my favourite.", "Aww.").random(), 2)
    }

    fun feed(f: Pet.Food) {
        if (Pet.napping) Pet.edit { napping = false }
        val s0 = Pet.now()
        if (!s0.canEat(f)) return say(if (s0.coins < f.price) "We don't have enough coins for that." else "I'm stuffed! Maybe later.", 3)
        if (stage == null || busyNow()) {               // roaming (or mid-flip): he just eats it
            Pet.earn { eat(f) }
            return say("${f.emoji} Yum!", 2)
        }
        if (items.any { it.kind == "food" }) return say("One bite at a time!", 2)
        items.add(Item("food", rnd(0.15f, 0.85f) * screenW, -4 * u, 0f, 0f, f))
    }

    fun throwBall() {
        if (stage == null) return say("Let's play ball at home, in the app!", 3)
        if (Pet.napping) Pet.edit { napping = false }
        if (Pet.now().energy < 12) return say("I'm too tired to play ball. Nap time?", 3)
        if (items.any { it.kind == "ball" }) return
        val left = fx + winW / 2 > screenW / 2
        items.add(Item("ball", if (left) screenW * 0.9f else screenW * 0.1f, screenH * 0.25f, (if (left) -1 else 1) * rnd(4f, 9f) * u, -6 * u))
        say(listOf("Ball! Ball! BALL!", "I got it, I got it!", "Catch time!").random(), 2)
    }

    fun toggleNap() {
        val was = Pet.napping
        if (!was && Pet.now().energy > 95) return say("I'm wide awake!", 2)
        if (!was && busyNow()) return say("Hang on, I'm busy!", 2)
        Pet.edit { napping = !was }
        if (was) { if (state == "nap") setState("idle", 60); say("Good morning!", 2) }
        else { if (stage != null) setState("nap"); effect("sleep", 10.0); say("Goodnight… zzz", 2) }
    }

    /** A tap on the stage that isn't on him: pick up a coin, or call him over. */
    private fun stageTap(x: Float, y: Float) {
        val c = items.firstOrNull { it.kind == "coin" && abs(it.x - x) < dp(30f) && abs(it.y - dp(8f) - y) < dp(36f) }
        if (c != null) {
            items.remove(c)
            val n = Random.nextInt(1, 4)
            Pet.edit { coins += n }
            return say("+$n 🪙", 1, speak = false)
        }
        if (state in listOf("idle", "walk", "sit", "chase", "patted") && !Pet.napping) { walkTo = x; setState("chase") }
    }

    private fun chaseTick() {
        val it = items.firstOrNull { i -> i.kind == "food" } ?: items.firstOrNull { i -> i.kind == "ball" }
        val x = it?.x ?: walkTo ?: return setState("idle", 60)
        val dx = x - (fx + winW / 2)
        if (abs(dx) > s) facing = if (dx > 0) 1 else -1
        val reach = if (it == null) 2 * s else 6 * s
        val edge = (dx < 0 && fx <= leftEdge() + 1) || (dx > 0 && fx >= rightEdge() - 1)
        if (abs(dx) > reach && !edge) { fx += (3.2f * u).coerceAtMost(abs(dx)) * facing; return }
        if (it == null) { walkTo = null; return setState("idle", 60) }
        if (it.y < groundY() + (Robot.PAD_TOP + 4) * s) return            // still up in the air: wait under it
        items.remove(it)
        val f = it.food
        if (f != null) {
            if (Pet.now().canEat(f)) Pet.earn { eat(f) }
            eating = f
            setState("eat", 70)
        } else {
            spawn("heart", 3); spawn("sparks", 6)
            setState("wave", 60)
            say(listOf("Got it!", "Caught it!", "Again, again!").random(), 2)
            Pet.earn { cheer(8, -5, 4) }
        }
    }

    private fun itemsTick() {
        if (stage == null) { items.clear(); return }
        val it = items.iterator()
        while (it.hasNext()) {
            val i = it.next()
            i.life++
            i.vy += 0.7f * u
            i.x += i.vx; i.y += i.vy
            if (i.y >= floor) { i.y = floor; i.vy = if (i.kind == "ball" && i.vy > 2 * u) -i.vy * 0.62f else 0f; i.vx *= 0.94f }
            val m = 5 * s
            if (i.x < m) { i.x = m; i.vx = abs(i.vx) } else if (i.x > screenW - m) { i.x = screenW - m; i.vx = -abs(i.vx) }
            if (i.kind == "coin" && i.life > 900) it.remove()
        }
        if (--nextCoin <= 0) {
            nextCoin = Random.nextInt(1200, 3000)
            if (items.count { c -> c.kind == "coin" } < 2) items.add(Item("coin", rnd(0.1f, 0.9f) * screenW, -4 * u, 0f, 0f))
        }
    }

    /** Stage coordinates. */
    fun drawItems(cv: Canvas) {
        for (i in items) when (i.kind) {
            "food" -> PetArt.food(cv, i.x, i.y, 8 * s, i.food?.emoji ?: "🍎")
            "ball" -> PetArt.ball(cv, i.x, i.y, s, t)
            else -> if (i.life < 780 || (i.life / 6) % 2 == 0) PetArt.coin(cv, i.x, i.y, s * 0.8f, t)
        }
    }

    // ------------------------------------------------------------ tricks
    fun doTrick(nameIn: String?, quiet: Boolean = false) {
        if (Pet.napping) { Pet.edit { napping = false }; if (state == "nap") setState("idle", 60) }
        var name = nameIn ?: "random"
        if (name == "showoff") {
            val pick = Parse.TRICKS.keys.filter { it != "bow" && it != "dance" }.shuffled().take(3) + "bow"
            trickQueue.clear(); trickQueue.addAll(pick.drop(1)); name = pick[0]
            say("Ladies and gentlemen… the amazing ${Prefs.name}!", 4, !quiet)
        } else if (name == "random") name = Parse.TRICKS.keys.filter { it != "bow" }.random()
        if (name !in Parse.TRICKS) return say("I don't know that one yet!", 3)
        if (state in listOf("drag", "fall", "catch", "crash", "fly", "hover", "perch")) return say("Can't do tricks right now, I'm busy!", 3)
        val mid = screenW / 2f
        if (name == "loop" || name == "moonwalk") {
            facing = if (fx + winW / 2 < mid) 1 else -1
            if (name == "moonwalk") facing = -facing
        }
        val dur = mapOf("dance" to 270, "backflip" to 52, "loop" to 125, "spin" to 95, "moonwalk" to 130,
            "playdead" to 160, "juggle" to 170, "bow" to 45)[name]!!
        trick = Trick(name, dur, fx, facing, quiet)
        fy = groundY()
        setState("trick", 1_000_000)
        val intro = mapOf("dance" to "Hit it!", "backflip" to "Watch this!", "loop" to if (pet) "Wings, flap flap!" else "Rocket boots, engage!",
            "spin" to "Do a barrel roll!", "moonwalk" to "Hee-hee!", "playdead" to "Oh no… I've been hit…",
            "juggle" to "Juggling!", "bow" to "Thank you, thank you.")[name]!!
        if (!(trickQueue.isNotEmpty() && name == "bow")) say(intro, 3, !quiet)
    }

    private fun finishTrick() {
        val tr = trick ?: return
        trick = null
        setState("idle", 90)
        if (trickQueue.isNotEmpty()) {
            val nxt = trickQueue.removeAt(0)
            main.postDelayed({ doTrick(nxt, tr.quiet) }, 500)
        } else {
            val outro = mapOf("dance" to "Nailed it.", "backflip" to "Stuck the landing!", "loop" to "Wheee! Again?",
                "spin" to "Whoa… dizzy.", "moonwalk" to "Smooth.", "playdead" to "Just kidding! I'm fine!",
                "juggle" to "Didn't drop a single one!")[tr.name]
            outro?.let { say(it, 3, !tr.quiet) }
        }
    }

    private fun trickTick(g: Float) {
        val tr = trick ?: return setState("idle", 60)
        tr.t++
        val tt = tr.t; val f = tr.f; val x0 = tr.x0
        facing = if (tr.name == "dance") facing else f
        when (tr.name) {
            "dance" -> {
                fy = g
                val beat = t / 8; val move = (tt / 68) % 4
                if (move == 1) squash = floatArrayOf(1f, 1f, if (beat % 2 == 1) 7f else -7f)
                else if (move == 2 && t % 8 == 0) facing = -facing
                else if (move == 3) {
                    val hop = abs(sin(t * PI.toFloat() / 16)); fy = g - hop * 5 * s
                    if (hop < 0.15f) squash = floatArrayOf(1.12f, 0.88f, 0f)
                }
                if (t % 18 == 0) spawn("note", 1)
            }
            "backflip" -> when {
                tt < 10 -> { fy = g; squash = floatArrayOf(1.1f, 0.88f, 0f) }
                tt < 40 -> {
                    val p = (tt - 10) / 30f
                    fy = g - sin(PI.toFloat() * p) * 30 * s; fx = x0 - f * sin(PI.toFloat() * p) * 4 * s
                    spinMid = true; squash = floatArrayOf(0.9f, 0.9f, -360 * p * f)
                }
                else -> {
                    fy = g; fx = x0; if (tt == 40) spawn("dust", 8)
                    if (tt < 45) squash = floatArrayOf(1.15f, 0.85f, 0f)
                }
            }
            "loop" -> {
                val r = 22 * s; val top = 18 * s
                when {
                    tt < 20 -> { fy = g - top * (tt / 20f); fx = x0 }
                    tt < 100 -> {
                        val a = 2 * PI.toFloat() * (tt - 20) / 80
                        fx = x0 + sin(a) * r * f; fy = g - top - (1 - cos(a)) * r
                        spinMid = true; squash = floatArrayOf(0.92f, 0.92f, -Math.toDegrees(a.toDouble()).toFloat() * f)
                    }
                    else -> { fx = x0; fy = g - top * max(0f, (tr.dur - tt) / (tr.dur - 100f)); if (tt == tr.dur - 1) spawn("dust", 6) }
                }
                if (tt % 2 == 0) spawn("exhaust", 1)
            }
            "spin" -> {
                val h = 26 * s
                when {
                    tt < 20 -> fy = g - h * (tt / 20f)
                    tt < 75 -> {
                        val p = (tt - 20) / 55f
                        fy = g - h + sin(p * PI.toFloat() * 2) * 2 * s
                        spinMid = true; squash = floatArrayOf(0.92f, 0.92f, 720 * p * f)
                    }
                    else -> { fy = g - h * max(0f, (tr.dur - tt) / (tr.dur - 75f)); if (tt == tr.dur - 1) spawn("dust", 6) }
                }
                if (tt % 2 == 0) spawn("exhaust", 1)
            }
            "moonwalk" -> {
                fy = g
                val nx = fx - f * 0.4f * s
                if (nx > leftEdge() && nx < rightEdge()) fx = nx
                if (tt % 20 == 0) spawn("dust", 1)
            }
            "playdead" -> {
                spinMid = true
                when {
                    tt < 14 -> { val p = tt / 14f; squash = floatArrayOf(1f, 1f, -88 * p * p * f); fy = g + 2 * s * p }
                    tt < 115 -> { squash = floatArrayOf(1f, 1f, -90f * f); fy = g + 2 * s; if (tt == 14) spawn("dust", 6) }
                    tt < 125 -> { val p = (tt - 115) / 10f; squash = floatArrayOf(1f, 1f, -90 * (1 - p) * f); fy = g - sin(PI.toFloat() * p) * 14 * s }
                    else -> { spinMid = false; fy = g - abs(sin((tt - 125) * PI.toFloat() / 9)) * 4 * s }
                }
            }
            "juggle" -> fy = g - if ((tt / 8) % 2 == 1) 1 else 0
            "bow" -> { fy = g; squash = floatArrayOf(1f, 1f, 28 * sin(PI.toFloat() * min(1f, tt / 40f)) * f) }
        }
        if (tt >= tr.dur) { fy = g; squash = floatArrayOf(1f, 1f, 0f); finishTrick() }
    }

    // ------------------------------------------------------------ particles
    fun spawn(kind: String, n: Int) {
        val feetY = (Robot.PAD_TOP + Robot.GRID_H) * s
        val cx = winW / 2f
        repeat(n) {
            val p = when (kind) {
                "dust" -> { val side = if (Random.nextBoolean()) 1 else -1
                    Particle(cx + side * rnd(3f, 7f) * s, feetY - s, side * rnd(0.8f, 2.5f) * u, rnd(-1.6f, -0.4f) * u, 0.08f * u, rnd(14f, 24f), s, 0xffb9a58c.toInt(), 0) }
                "sparks" -> Particle(cx + rnd(-4f, 4f) * s, (Robot.PAD_TOP + 6) * s, rnd(-3.5f, 3.5f) * u, rnd(-4.5f, -1f) * u, 0.3f * u, rnd(8f, 18f), max(1f, s - u), listOf(0xffffd84a, 0xffffffff, 0xffffb02e).random().toInt(), 0)
                "exhaust" -> { val bx = (Robot.PAD_X + listOf(7, 12).random()) * s
                    Particle((if (facing > 0) bx else winW - bx) + rnd(-s, s), (Robot.PAD_TOP + Robot.GRID_H + 1) * s, rnd(-0.4f, 0.4f) * u, rnd(1.5f, 3f) * u, 0f, rnd(5f, 9f), s,
                        // animals leave a trail of fairy sparkles instead of rocket flame
                        (if (pet) listOf(0xfffff27a, 0xffffffff, 0xffc9b2ff, 0xffff9be6) else listOf(0xffff8a1f, 0xffffe066, 0xffff5a1f)).random().toInt(), 0) }
                "smoke" -> Particle(cx + rnd(-3f, 3f) * s, (Robot.PAD_TOP + 3) * s, rnd(-0.3f, 0.3f) * u, rnd(-0.9f, -0.5f) * u, -0.005f * u, rnd(30f, 45f), s * 2,
                    if (pet) 0xffc9b2ff.toInt() else 0xff8a8f98.toInt(), 1)     // a puff of magic dust, not engine smoke
                "heart" -> Particle(cx + rnd(-6f, 6f) * s, (Robot.PAD_TOP + 2) * s, rnd(-0.4f, 0.4f) * u, rnd(-1.6f, -0.9f) * u, 0f, rnd(26f, 40f), s, 0xffff5c8d.toInt(), 3)
                "z" -> Particle(cx + 5 * s, (Robot.PAD_TOP + 4) * s, rnd(0.2f, 0.6f) * u, rnd(-0.9f, -0.6f) * u, 0f, rnd(40f, 60f), s, 0xffcfe9ff.toInt(), 4)
                else -> { val side = if (Random.nextBoolean()) 1 else -1   // music note
                    Particle(cx + side * rnd(5f, 9f) * s, (Robot.PAD_TOP + 6) * s, side * rnd(0.2f, 0.7f) * u, rnd(-1.6f, -1f) * u, 0f, rnd(24f, 36f), s, listOf(0xffffd84a, 0xffff7ad9, 0xff7dffb0, 0xff6ec6ff).random().toInt(), 2) }
            }
            particles.add(p)
        }
    }

    private fun rnd(a: Float, b: Float) = a + Random.nextFloat() * (b - a)

    private fun updateParticles() {
        val it = particles.iterator()
        while (it.hasNext()) {
            val p = it.next()
            p.x += p.vx; p.y += p.vy; p.vy += p.g; p.life -= 1
            if (p.life <= 0) it.remove()
        }
    }

    // ------------------------------------------------------------ pose
    fun pose(): Pose {
        val p = Pose()
        p.t = t; p.blink = blinkTicks > 0; p.legs = 1; p.arms = "down"
        p.feel = if (state == "sit" || state == "nap") "sleepy" else feelNow()
        if (damaged()) { p.crack = true; p.bent = true }
        val c = crash
        when (state) {
            "crash" -> if (c != null) {
                if (c[1] < c[2]) { p.eyes = if (c[0] != 0) "x" else "dazed"; p.arms = "flop"; if (c[0] == 2) p.legs = Pose.SPLAT }
                else { p.eyes = "dazed"; p.arms = if (c[0] == 2) "flop" else "down" }
            }
            "patted" -> { p.eyes = "happy"; p.by = (t / 8) % 2 }
            "eat" -> { p.arms = "eat"; p.snack = true; p.mouth = (t / 5) % 2 == 0; p.eyes = if ((t / 20) % 2 == 1) "happy" else null }
            "nap" -> { p.legs = Pose.SIT; p.by = 2; p.blink = true }
            "chase" -> { p.legs = if (chasing()) frame else 1; p.by = if (p.legs == 0 || p.legs == 2) 1 else 0; p.arms = if (items.any { it.kind == "ball" }) "up" else "down" }
            "walk" -> { p.legs = frame; p.by = if (frame == 0 || frame == 2) 1 else 0 }
            "wave" -> { p.arms = if ((t / 6) % 2 == 1) "wave" else "wave2"; p.eyes = "happy" }
            "sit" -> { p.legs = Pose.SIT; p.by = 2; p.blink = p.blink || (t / 90) % 4 == 3 }
            "alert" -> { p.alert = true; p.flash = (t / 4) % 2 == 1; p.arms = if ((t / 8) % 2 == 1) "up" else "wave" }
            "catch" -> { p.flame = 3; p.arms = "up"; p.alert = true; p.flash = (t / 3) % 2 == 1 }
            "fly", "hover" -> { p.flame = if (state == "fly") 2 else 1; p.arms = if (state == "fly") "up" else "down" }
            "drag", "fall" -> { p.arms = "up"; p.alert = true; p.flash = true }
            "talk" -> p.arms = if (System.currentTimeMillis() < talkUntil && (t / 10) % 2 == 1) "wave" else "down"
            "perch" -> when ((t / 45) % 4) {
                0 -> { p.arms = if ((t / 6) % 2 == 1) "wave" else "wave2"; p.eyes = "happy" }
                2 -> { p.alert = true; p.flash = (t / 4) % 2 == 1; p.arms = "up"; p.by = if ((t / 5) % 2 == 1) 1 else 0 }
                else -> p.by = if ((t / 30) % 2 == 1) 1 else 0
            }
            "trick" -> trick?.let { tr ->
                val tt = tr.t
                when (tr.name) {
                    "dance" -> {
                        val beat = t / 8; p.eyes = "happy"
                        when ((tt / 68) % 4) {
                            0 -> { p.by = if (beat % 2 == 1) 2 else 0; p.arms = if (beat % 2 == 1) "up" else "down"; p.legs = beat % 4 }
                            1 -> { p.arms = if (beat % 2 == 1) "wave" else "wave2"; p.mouth = beat % 2 == 0 }
                            2 -> { p.arms = "up"; p.legs = beat % 4 }
                            else -> p.arms = if (beat % 2 == 1) "up" else "wave"
                        }
                    }
                    "backflip" -> { p.arms = if (tt < 10 || tt >= 42) "down" else "up"; p.eyes = "happy"; p.by = if (tt < 10) 2 else 0 }
                    "loop", "spin" -> { p.flame = if (tt > 2 && tt < tr.dur - 2) 2 else 0; p.arms = "up"; p.eyes = "happy" }
                    "moonwalk" -> { p.legs = (tt / 7) % 4; p.arms = if ((tt / 14) % 2 == 1) "wave2" else "down"; p.eyes = "happy"; p.by = (tt / 7) % 2 }
                    "playdead" -> if (tt < 115) { p.arms = "flop"; p.eyes = "x" } else { p.arms = "up"; p.alert = true; p.flash = (tt / 3) % 2 == 1; p.eyes = "happy" }
                    "juggle" -> { p.arms = if ((tt / 8) % 2 == 1) "up" else "wave"; p.eyes = "happy" }
                    "bow" -> p.eyes = "happy"
                }
            }
            else -> p.by = if ((t / 30) % 2 == 1) 1 else 0
        }
        if (carrying && state != "crash") p.arms = "up"
        if (!p.mouth) p.mouth = (System.currentTimeMillis() < talkUntil || Voice.speaking) && (t / 4) % 2 == 0
        return p
    }

    private var lastFx = 0f
    private fun chasing(): Boolean { val m = abs(fx - lastFx) > 0.1f; lastFx = fx; return m }

    fun juggleInfo(): IntArray? = trick?.takeIf { it.name == "juggle" }?.let { intArrayOf(it.t, it.dur) }

    // ------------------------------------------------------------ reminders
    private fun checkReminders() {
        val now = System.currentTimeMillis()
        val all = Prefs.reminders()
        val due = all.filter { it.due <= now }
        if (due.isEmpty()) return updateStatus()
        val keep = all.filter { it.due > now }.toMutableList()
        due.forEach { r -> r.repeat?.let { keep.add(r.copy(due = Prefs.nextDue(r.due, it, now))) } }
        Prefs.saveReminders(keep)
        val items = due.map { r ->
            val late = now - r.due
            r.text to if (late > 120_000) "Missed earlier, it was due " + SimpleDateFormat("EEE h:mm a", Locale.getDefault()).format(Date(r.due)) else ""
        }
        showReminder(items)
        updateStatus()
    }

    fun remindersChanged() = updateStatus()

    fun showReminder(items: List<Pair<String, String>>) {
        if (!floating) lastItems = lastItems + items.map { it.first }
        notifyReminder((if (floating) items.map { it.first } else lastItems).joinToString("\n"))
        Voice.say("Reminder! " + items.joinToString(". ") { it.first })
        effect("alert")
        if (!floating) {                       // in-app: the notification is the reminder; Bolt waves if the app is open
            if (stage != null && state !in listOf("drag", "fall", "catch")) {
                abortAll(); alertTicks = 150; setState("alert")
                say("⏰ " + lastItems.joinToString(" · "), 10, speak = false)
            }
            return
        }
        if (card != null) { appendCard(items); return }
        buildCard(items)
        if (state in listOf("drag", "fall")) return
        abortAll()
        perchDx = Random.nextFloat() * 0.5f + 0.25f
        say(listOf("Reminder incoming!", "Special delivery!", "Don't forget this one!").random(), 3, speak = false)
        main.postDelayed({
            val (tx, ty) = perchSpot()
            flyTo(fx, fy - 30 * s, 16f) { flyTo(tx, ty - 40 * s, 26f) { flyTo(tx, ty, 10f) { setState("perch"); spawn("dust", 6) } } }
        }, 120)
    }

    private fun notifyReminder(text: String) {
        val nm = getSystemService(NotificationManager::class.java)
        fun act(a: String, code: Int) = PendingIntent.getService(this, code, Intent(this, BoltService::class.java).setAction(a),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        nm.notify(2, Notification.Builder(this, CH_REM).setSmallIcon(R.drawable.ic_bolt)
            .setContentTitle("⏰ ${Prefs.name}: Reminder").setContentText(text).setStyle(Notification.BigTextStyle().bigText(text))
            .setContentIntent(activityIntent(MainActivity::class.java, 20))
            .addAction(Notification.Action.Builder(null, "Snooze ${Prefs.snoozeMinutes} min", act("snooze", 21)).build())
            .addAction(Notification.Action.Builder(null, "Done", act("done", 22)).build())
            .setCategory(Notification.CATEGORY_REMINDER).setAutoCancel(false).build())
    }

    private val cardItems = ArrayList<Pair<String, String>>()

    private fun buildCard(items: List<Pair<String, String>>) {
        cardItems.clear(); cardItems.addAll(items)
        val pad = dp(14f).toInt()
        val c = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad)
            background = GradientDrawable().apply {
                setColor(Theme.bg); cornerRadius = dp(10f); setStroke(dp(3f).toInt(), Theme.head)
            }
        }
        val title = TextView(this).apply { text = "⏰  Reminder"; setTextColor(Theme.head); textSize = 16f
            paint.isFakeBoldText = true }
        val body = TextView(this).apply { tag = "body"; setTextColor(Color.WHITE); textSize = 18f; setPadding(0, dp(6f).toInt(), 0, dp(10f).toInt()) }
        c.addView(title); c.addView(body)
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END }
        fun btn(label: String, bg: String, on: () -> Unit) = Button(this).apply {
            text = label; setTextColor(Color.WHITE); isAllCaps = false
            background = GradientDrawable().apply { setColor(Theme.col(bg)); cornerRadius = dp(6f) }
            setPadding(dp(14f).toInt(), 0, dp(14f).toInt(), 0)
            setOnClickListener { on() }
        }
        row.addView(btn("Snooze ${Prefs.snoozeMinutes} min", "#3a4150") { closeCard(snooze = true) })
        row.addView(View(this), LinearLayout.LayoutParams(dp(8f).toInt(), 1))
        row.addView(btn("Done", "#2f7d4f") { closeCard(snooze = false) })
        c.addView(row)
        val w = min(dp(320f).toInt(), screenW - dp(32f).toInt())
        val lp = overlayParams(w, WindowManager.LayoutParams.WRAP_CONTENT)
        lp.x = (screenW - w) / 2
        lp.y = (screenH * 0.38f).toInt()
        card = c; cardLp = lp
        renderCardBody()
        wm.addView(c, lp)
        try { wm.removeView(botView); wm.addView(botView, botLp!!) } catch (_: Exception) {}     // keep Bolt on top of the card
        try { wm.removeView(bubble); wm.addView(bubble, bubbleLp!!) } catch (_: Exception) {}
    }

    private fun appendCard(items: List<Pair<String, String>>) { cardItems.addAll(items); renderCardBody() }

    private fun renderCardBody() {
        val body = card?.findViewWithTag<TextView>("body") ?: return
        body.text = cardItems.joinToString("\n") { (txt, note) ->
            (if (cardItems.size > 1) "• " else "") + txt + if (note.isNotEmpty()) "\n   ($note)" else ""
        }
        lastItems = cardItems.map { it.first }
    }

    private fun perchSpot(): Pair<Float, Float> {
        val c = card ?: return fx to groundY()
        val lp = cardLp!!
        val cw = if (c.width > 0) c.width else lp.width
        return (lp.x + cw * perchDx - winW / 2f) to (lp.y - (Robot.PAD_TOP + Robot.GRID_H) * s + u)
    }

    private fun perchTick() { val (x, y) = perchSpot(); fx = x; fy = y }

    private fun closeCard(snooze: Boolean) {
        val items = lastItems
        lastItems = emptyList()
        card?.let { try { wm.removeView(it) } catch (_: Exception) {} }
        card = null; cardLp = null; cardItems.clear()
        getSystemService(NotificationManager::class.java).cancel(2)
        if (snooze && items.isNotEmpty()) {
            val due = System.currentTimeMillis() + Prefs.snoozeMinutes * 60_000L
            val list = Prefs.reminders(); items.forEach { list.add(Reminder(due, it)) }; Prefs.saveReminders(list)
        }
        updateStatus()
        if (!snooze) { effect("sparkle"); if (items.isNotEmpty()) Pet.earn { addXp(10) } }      // a reminder done: +10 XP, as on the PC
        val line = if (snooze) "Okay, I'll bug you again in ${Prefs.snoozeMinutes} minutes." else
            listOf("Nice work!", "Checked off! Proud of you.", "Mission accomplished!").random()
        if (floating || stage != null) say(line, 4)
        if (state == "alert") setState("idle", 60)
        if (state in listOf("perch", "fly", "hover")) { abortAll(); landSoftly() }
    }

    /** A DM came in: wave (if he's free) and show it in his bubble. The notification makes the ding. */
    fun dmArrived(fid: String, name: String, text: String) {
        if (!visible()) return
        val show = {
            if (state in listOf("idle", "walk", "sit")) setState("wave", 60)
            say("💬 $name: ${if (text.length > 140) text.take(140) + "…" else text}", minOf(20, 6 + text.length / 15), speak = false)
        }
        // the letter comes from *their* world: forest if their buddy is an animal, tech if it's a robot
        val look = BotLink.friend(fid)?.let { BotLink.friendLook(it) }
        val style = if (look != null && Robot.isPet(look)) "forest" else "tech"
        if (!flyLetter(false, style, show)) show()
    }

    /** Sending a DM: wave, and a letter flies from his head up into a portal in our own theme. */
    fun dmSending(fid: String) {
        if (!flyLetter(true, Theme.name(), null)) return
        if (state in listOf("idle", "walk", "sit")) setState("wave", 40)
        say(listOf("✉️ Off it goes!", "✉️ Sending!", "✉️ To ${BotLink.display(fid)}!").random(), 2, speak = false)
    }

    // ------------------------------------------------------------ letters (port of visitor.py Letter)
    private var letterUp = false; private var letterStyle = "tech"; private var letterAt = 0L
    private var letterDone: (() -> Unit)? = null
    private val letterA = FloatArray(2); private val letterB = FloatArray(2); private val letterC = FloatArray(2)
    private val letterP = Paint(Paint.ANTI_ALIAS_FLAG)

    /** Up into / down out of a portal above him. False (nothing shown) with no stage or when he's busy. */
    private fun flyLetter(up: Boolean, style: String, done: (() -> Unit)?): Boolean {
        if (stage == null || carrying || portalOpenAt != 0L || letterAt != 0L || state in listOf("drag", "fall", "perch")) return false
        openPortal(style)
        val hx = fx + winW / 2f; val hy = fy + (Robot.PAD_TOP + 2) * s
        if (up) {
            letterA[0] = hx; letterA[1] = hy; letterC[0] = portalX; letterC[1] = portalY - 2 * s
            letterB[0] = (hx + portalX) / 2; letterB[1] = min(hy, portalY) - 12.5f * s
        } else {
            letterA[0] = portalX; letterA[1] = portalY; letterC[0] = hx; letterC[1] = hy
            letterB[0] = (portalX + hx) / 2 + 30 * u; letterB[1] = (portalY + hy) / 2 - 20 * u
        }
        val at = System.currentTimeMillis()
        letterUp = up; letterStyle = style; letterDone = done; letterAt = at
        main.postDelayed({                              // the stage closed mid-flight: finish anyway so the message still shows
            if (letterAt == at) { letterAt = 0L; closePortal(); val cb = letterDone; letterDone = null; cb?.invoke() }
        }, 3000)
        return true
    }

    /** Stage coordinates. A short wait while the portal opens, then an eased curve with a flutter on the way down. */
    fun drawLetter(cv: Canvas) {
        if (letterAt == 0L) return
        val ms = System.currentTimeMillis() - letterAt - 260
        if (ms < 0) return
        val dur = if (letterUp) 1520f else 1450f
        val f = (ms / dur).coerceAtMost(1f)
        val e = f * f * (3 - 2 * f)
        var x = (1 - e) * (1 - e) * letterA[0] + 2 * (1 - e) * e * letterB[0] + e * e * letterC[0]
        val y = (1 - e) * (1 - e) * letterA[1] + 2 * (1 - e) * e * letterB[1] + e * e * letterC[1]
        val tt = ms / 33f
        if (!letterUp) x += sin(tt * 0.25f) * 6 * u * (1 - f)          // flutter side to side as it falls
        val size = if (letterUp) 1 - max(0f, (f - 0.8f) / 0.2f) * 0.9f else min(1f, 0.2f + f * 4)
        val forest = letterStyle == "forest"
        val p = letterP
        cv.save(); cv.translate(x, y); cv.rotate(sin(tt * 0.2f) * 10); cv.scale(size, size)
        val ew = 11 * s; val eh = 7.5f * s
        p.style = Paint.Style.FILL; p.color = Color.parseColor(if (forest) "#f6ecd0" else "#ffffff")
        cv.drawRect(-ew / 2, -eh / 2, ew / 2, eh / 2, p)
        p.style = Paint.Style.STROKE; p.strokeWidth = max(1f, s * 0.35f); p.color = Color.parseColor(if (forest) "#8a6236" else "#3a4a5e")
        cv.drawRect(-ew / 2, -eh / 2, ew / 2, eh / 2, p)
        cv.drawLine(-ew / 2, -eh / 2, 0f, eh * 0.12f, p); cv.drawLine(ew / 2, -eh / 2, 0f, eh * 0.12f, p)   // the flap
        p.style = Paint.Style.FILL
        if (forest) {                                                   // heart seal, a leaf and orbiting sparkles
            p.color = Color.parseColor("#ff7ad9")
            cv.drawCircle(-0.6f * s, 0.6f * s, 0.8f * s, p); cv.drawCircle(0.6f * s, 0.6f * s, 0.8f * s, p)
            Theme.leaf(cv, p, ew / 2 - s, -eh / 2, 3.5f * s, -40f, Color.parseColor("#5fb35a"))
            val glow = intArrayOf(Color.parseColor("#fff7a8"), Color.parseColor("#d6ff78"), Color.WHITE)
            for (k in 0 until 3) {
                val a = tt * 0.3f + k * 2.1f
                Theme.star(cv, p, cos(a) * ew * 0.7f, sin(a) * eh * 0.8f, s * 0.8f, glow[k])
            }
        } else {                                                        // blue seal and speed lines
            p.color = Color.parseColor("#3a8fd1"); cv.drawCircle(0f, 0.9f * s, s, p)
            p.style = Paint.Style.STROKE; p.strokeWidth = max(1f, s * 0.3f); p.color = Color.argb(160, 110, 198, 255)
            for (k in 0 until 3) {
                val ly = -eh / 3 + k * eh / 3
                val off = (tt * 2 * u + k * 5 * u) % (3 * s)
                cv.drawLine(-ew / 2 - 1.2f * s - off, ly, -ew / 2 - 3.5f * s - off, ly, p)
            }
        }
        cv.restore()
        if (f >= 1f) {
            letterAt = 0L; closePortal()
            val cb = letterDone; letterDone = null
            cb?.let { main.post(it) }
        }
    }

    // ------------------------------------------------------------ bot-friends deliveries
    private fun visible() = floating || stage != null
    private fun skyY() = max(-Robot.PAD_TOP * s + 2 * s, groundY() - 34 * s)

    private fun openPortal(theme: String? = null, visitor: Boolean = false) {
        if (stage == null) return
        portalTheme = theme
        portalX = fx + winW / 2f
        // keep the whole ring on screen for letters (a visitor must stay right above Bolt to hand over)
        if (!visitor) portalX = portalX.coerceIn(15 * s, max(15 * s, screenW - 15 * s))
        portalY = if (visitor) 5 * s else max(6 * s, skyY() + Robot.PAD_TOP * s - 5 * s)
        portalOpenAt = System.currentTimeMillis(); portalCloseAt = 0L
    }
    private fun closePortal(delayMs: Long = 0) {
        if (portalOpenAt != 0L && portalCloseAt == 0L) portalCloseAt = System.currentTimeMillis() + delayMs
    }

    /** Stage coordinates. A swirling ring of pixels that grows open, spins, and shrinks shut. */
    fun drawPortal(cv: Canvas) {
        if (portalOpenAt == 0L) return
        val now = System.currentTimeMillis()
        var k = ((now - portalOpenAt) / 400f).coerceIn(0f, 1f)
        if (portalCloseAt != 0L && now >= portalCloseAt) {
            k = minOf(k, 1f - (now - portalCloseAt) / 400f)
            if (k <= 0f) { portalOpenAt = 0L; portalCloseAt = 0L; visitorLook = null; return }
        }
        drawVisitor(cv, now)
        val rx = 13 * s * k; val ry = 4 * s * k
        pp.alpha = 255
        val (hole, cols) = Theme.portalColors(portalTheme)
        pp.color = hole; cv.drawOval(portalX - rx, portalY - ry, portalX + rx, portalY + ry, pp)
        val spin = (now % 1600) / 1600f * 2 * Math.PI
        for (i in 0 until 22) {
            val a = spin + i * 2 * Math.PI / 22
            val x = portalX + (Math.cos(a) * rx).toFloat(); val y = portalY + (Math.sin(a) * ry).toFloat()
            pp.color = cols[i % 3]; val q = s * (if (i % 3 == 2) 0.8f else 1.2f) * k
            cv.drawRect(x - q, y - q, x + q, y + q, pp)
        }
    }

    /** Sending: grab the parcel and rocket up, holding it out for the friend. */
    fun linkSendAnim(who: String) {
        if (!visible() || state in listOf("drag", "fall", "perch")) return
        abortAll(); crash = null; carrying = true
        say("Delivering to $who! 📦", 4, speak = false)
        openPortal(); main.postDelayed({ closePortal() }, 160_000)
        flyTo(fx, skyY(), 12f)
    }

    fun linkSendEnd(ok: Boolean, msg: String) {
        val wasCarrying = carrying
        carrying = false
        if (!visible()) return
        if (ok && wasCarrying) spawn("sparks", 10)
        closePortal(if (ok) 250 else 0)
        say(msg, 4, speak = false)
        if (state in listOf("fly", "hover")) { abortAll(); landSoftly() }
    }

    /** Receiving: fly up, catch the parcel, bring it down. */
    fun linkReceiveAnim(fid: String, who: String, what: String) {
        if (!visible() || state in listOf("drag", "fall", "perch")) { say("Got $what from $who!", 5, speak = false); return }
        abortAll(); crash = null
        say("Incoming from $who!", 3, speak = false)
        // their bot (as it looks right now) drops out of a portal in *their* theme and hands the parcel down
        val f = BotLink.friend(fid)
        val inStage = stage != null && f != null
        if (inStage) {
            openPortal(BotLink.friendTheme(f!!), visitor = true)
            visitorLook = BotLink.friendLook(f); visitorAt = System.currentTimeMillis(); visitorLeaveAt = 0L; visitorHanded = false
        } else openPortal()
        main.postDelayed({ leaveVisitor(); closePortal(600) }, 9000)
        // in the stage, his overhead parcel spot lines up under their feet
        val meetY = if (inStage) min(groundY(), portalY + Robot.GRID_H * s - 0.5f * s) else skyY()
        val go = {
            flyTo(fx, meetY, if (inStage) 9f else 14f) {
                carrying = true; visitorHanded = true; spawn("sparks", 6)
                if (inStage) { setState("hover", 40); main.postDelayed({ leaveVisitor(); closePortal(500) }, 1100) }
                else closePortal(500)
                main.postDelayed({
                    flyTo(fx, groundY(), 8f) {
                        spawn("dust", 6); setState("idle", 90)
                        say("Special delivery from $who: $what!", 5, speak = false)
                        main.postDelayed({ carrying = false }, 3500)
                    }
                }, if (inStage) 900L else 0L)
            }
        }
        if (inStage) main.postDelayed(go, 900) else go()    // let their bot pop out of the portal first
    }

    private fun leaveVisitor() { if (visitorLook != null && visitorLeaveAt == 0L) visitorLeaveAt = System.currentTimeMillis() }

    /** The friend's bot hanging out of the portal: slides down, holds the parcel out, waves, and pulls back up. */
    private fun drawVisitor(cv: Canvas, now: Long) {
        val vl = visitorLook ?: return
        var k = ((now - visitorAt - 250) / 450f).coerceIn(0f, 1f)
        if (visitorLeaveAt != 0L) k = minOf(k, 1f - (now - visitorLeaveAt) / 450f)
        if (k <= 0f) return
        val w = Robot.GRID_W * s; val h = Robot.GRID_H * s
        val left = portalX - w / 2f
        val top = portalY - h * (1f - k)
        val p = visitorPose
        p.t = t; p.by = 0; p.legs = 1; p.flame = 0; p.alert = false; p.flash = false; p.mouth = false; p.crack = false; p.bent = false
        p.eyes = if (visitorHanded) "happy" else null; p.blink = false
        p.arms = if (visitorHanded) (if ((t / 6) % 2 == 1) "wave" else "wave2") else "hold"
        cv.save()
        cv.clipRect(portalX - w, portalY, portalX + w, portalY + h + 8 * s)      // only what's come out of the hole
        cv.translate(left, top)
        Robot.draw(cv, s, p, vl)
        if (!visitorHanded) {                                                   // the parcel, held out under its feet
            pp.alpha = 255
            val bx = w / 2f - 3 * s; val byy = h + 0.5f * s
            pp.color = Color.parseColor("#b07a43"); cv.drawRect(bx, byy, bx + 6 * s, byy + 5 * s, pp)
            pp.color = Color.parseColor("#7a4f25"); cv.drawRect(bx, byy, bx + 6 * s, byy + s, pp)
            pp.color = Color.parseColor("#e8d6a8"); cv.drawRect(bx + 2.5f * s, byy, bx + 3.5f * s, byy + 5 * s, pp)
        }
        cv.restore()
    }

    // ------------------------------------------------------------ drawing (window-local coordinates)
    private val pp = Paint()
    private val HEART = listOf(Triple(-3, -2, 2), Triple(1, -2, 2), Triple(-3, -1, 6), Triple(-3, 0, 6), Triple(-2, 1, 4), Triple(-1, 2, 2))
    private val ZED = listOf(Triple(-2, -2, 4), Triple(1, -1, 1), Triple(0, 0, 1), Triple(-1, 1, 1), Triple(-2, 2, 4))

    fun drawBot(cv: Canvas) {
        cv.save()
        if (facing < 0) cv.scale(-1f, 1f, winW / 2f, 0f)
        cv.translate(Robot.PAD_X * s, Robot.PAD_TOP * s)
        val sq = squash
        if (sq[0] != 1f || sq[1] != 1f || sq[2] != 0f) {
            val px = Robot.GRID_W * s / 2f
            val py = if (spinMid) Robot.GRID_H * s / 2f else Robot.GRID_H * s
            cv.translate(px, py); cv.rotate(sq[2]); cv.scale(sq[0], sq[1]); cv.translate(-px, -py)
        }
        val p = pose()
        Robot.draw(cv, s, p, look)
        PetArt.hat(cv, s, p, look["animal"] ?: "robot", Pet.hat)
        juggleInfo()?.let { Robot.drawJuggle(cv, s, it[0], it[1], p.by) }
        cv.restore()
        if (carrying) {                       // a little brown parcel held overhead
            val px = winW / 2f - 3 * s; val py = s + p.by * s
            pp.alpha = 255
            pp.color = Color.parseColor("#b07a43"); cv.drawRect(px, py, px + 6 * s, py + 5 * s, pp)
            pp.color = Color.parseColor("#7a4f25"); cv.drawRect(px, py, px + 6 * s, py + s, pp)
            pp.color = Color.parseColor("#e8d6a8"); cv.drawRect(px + 2.5f * s, py, px + 3.5f * s, py + 5 * s, pp)
        }
        for (pt in particles) {
            val a = (pt.life / pt.max).coerceIn(0f, 1f)
            pp.color = pt.color; pp.alpha = (a * 255).toInt()
            val size = if (pt.kind == 1) pt.size * (1 + (1 - a) * 1.5f) else pt.size
            if (pt.kind == 3) {      // heart
                val q = s * 0.8f
                for ((hx, hy, hw) in HEART) cv.drawRect(pt.x + hx * q, pt.y + hy * q, pt.x + (hx + hw) * q, pt.y + (hy + 1) * q, pp)
            } else if (pt.kind == 4) {      // z
                val q = s * 0.8f
                for ((hx, hy, hw) in ZED) cv.drawRect(pt.x + hx * q, pt.y + hy * q, pt.x + (hx + hw) * q, pt.y + (hy + 1) * q, pp)
            } else if (pt.kind == 2) {      // music note
                cv.drawRect(pt.x, pt.y, pt.x + s * 2, pt.y + s * 2, pp)
                cv.drawRect(pt.x + s, pt.y - s * 4, pt.x + s * 2, pt.y, pp)
                cv.drawRect(pt.x + s, pt.y - s * 4, pt.x + s * 3, pt.y - s * 3, pp)
            } else cv.drawRect(pt.x - size / 2, pt.y - size / 2, pt.x + size / 2, pt.y + size / 2, pp)
        }
    }
}

/** The view inside Bolt's little overlay window (floating mode). */
class BotView(private val svc: BoltService) : View(svc) {
    override fun onDraw(cv: Canvas) = svc.drawBot(cv)
}

/** Bolt's home inside the app: he walks, talks and does tricks here. */
class StageView(ctx: Context) : android.widget.FrameLayout(ctx) {
    private val h = Handler(Looper.getMainLooper())
    private var active = false
    private val hook = object : Runnable {        // the service may start a moment after the screen opens
        override fun run() {
            if (!active) return
            val svc = BoltService.instance
            if (svc == null || svc.floating) { invalidate(); h.postDelayed(this, 300); return }
            if (svc.stage !== this@StageView) svc.attachStage(this@StageView)
        }
    }

    init { setWillNotDraw(false); clipChildren = true }

    fun activate() { active = true; h.removeCallbacks(hook); h.post(hook) }
    fun deactivate() { active = false; h.removeCallbacks(hook); BoltService.instance?.detachStage(this) }

    override fun onSizeChanged(w: Int, hh: Int, ow: Int, oh: Int) {
        super.onSizeChanged(w, hh, ow, oh)
        val svc = BoltService.instance
        if (active && svc != null && svc.stage === this) { svc.detachStage(this); svc.attachStage(this) }
    }

    override fun onDraw(cv: Canvas) {
        val w = width.toFloat(); val hh = height.toFloat()
        val r = resources.displayMetrics.density
        Theme.paintStage(cv, w, hh, r)
        val svc = BoltService.instance ?: run { postInvalidateDelayed(80); return }
        PetArt.decos(cv, w, hh - 10 * r, 1.6f * r, svc.t, Pet.decos)
        if (svc.stage !== this) {
            if (svc.floating) {
                val p = Paint().apply { color = Theme.muted; textSize = 14 * r; textAlign = Paint.Align.CENTER }
                cv.drawText("${Prefs.name} is out floating on your screen.", w / 2, hh / 2, p)
            }
            return
        }
        svc.drawPortal(cv)
        svc.drawLetter(cv)
        cv.save(); cv.translate(svc.fx, svc.fy); svc.drawBot(cv); cv.restore()
        svc.drawItems(cv)
        svc.drawEffects(cv)
    }
}

