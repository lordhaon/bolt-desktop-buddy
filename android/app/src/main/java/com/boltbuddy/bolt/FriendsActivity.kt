package com.boltbuddy.bolt

import android.app.Activity
import android.app.AlertDialog
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

/** Bot friends: your friends (online dots), bots nearby, add by IP, send files, auto-accept. */
class FriendsActivity : Activity() {
    companion object {
        private const val REQ_PICK = 41

        /** Copy the files, then hand them to Bolt's service to send. Shared by this screen and "Share → Bolt". */
        fun sendUris(act: Activity, fid: String, uris: List<Uri>, done: () -> Unit) {
            val who = BotLink.friend(fid)?.display ?: "your friend"
            val wait = AlertDialog.Builder(act).setMessage("Getting ${uris.size} file${if (uris.size == 1) "" else "s"} ready for $who…")
                .setCancelable(false).show()
            val main = Handler(Looper.getMainLooper())
            Thread {
                val res = try { Result.success(SendPrep.copy(act, uris)) } catch (e: Exception) { Result.failure(e) }
                ensureService(act)
                main.post {
                    try { wait.dismiss() } catch (_: Exception) {}
                    res.onSuccess { files ->
                        val ui = BoltService.instance?.linkUi
                        if (ui == null) Toast.makeText(act, "Bolt isn't running. Open the Bolt app first.", Toast.LENGTH_LONG).show()
                        else { ui.send(fid, files); Toast.makeText(act, "Sending to $who… (see notifications)", Toast.LENGTH_SHORT).show() }
                    }.onFailure { Toast.makeText(act, "Couldn't read that file: ${it.message}", Toast.LENGTH_LONG).show() }
                    done()
                }
            }.start()
        }

        /** Make sure Bolt's service (which runs the bot link) is up. Blocking, off the main thread. */
        fun ensureService(ctx: Context) {
            if (BoltService.instance != null) return
            Handler(Looper.getMainLooper()).post { BoltService.start(ctx) }
            repeat(40) { if (BoltService.instance != null) return; Thread.sleep(100) }
        }

        fun ensureServiceAsync(act: Context, then: () -> Unit) {
            if (BoltService.instance != null && BotLink.running) return then()
            val main = Handler(Looper.getMainLooper())
            Thread { ensureService(act); main.post(then) }.start()
        }

        /** "Nick (BotName on host)" when you've given them a nickname, else "BotName · host". */
        fun fullName(f: BotLink.Friend) = if (f.nick.isNotEmpty()) "${f.nick} (${f.name}${if (f.host.isNotEmpty()) " on ${f.host}" else ""})"
            else f.name + if (f.host.isNotEmpty()) "  ·  ${f.host}" else ""
    }

    private lateinit var list: LinearLayout
    private val main = Handler(Looper.getMainLooper())
    private var pendingFid: String? = null
    private val watcher: () -> Unit = { main.post { refresh() } }
    private var ipField: EditText? = null          // kept across refreshes, so what you type isn't wiped every 3 s
    private val ticker = object : Runnable { override fun run() { refresh(); main.postDelayed(this, 3000) } }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this); DMs.init(this)
        val bg = Theme.col("#1e222b")
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(bg)
        }
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(2), 0, dp(2), dp(24)); isFocusableInTouchMode = true }   // takes focus off the address box
        root.addView(ScrollView(this).apply { addView(list) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        Ui.screen(this, root)
        setContentView(root)
        Theme.dress(root)
        Thread { ensureService(this); main.post { refresh() } }.start()
    }

    override fun onStart() { super.onStart(); BotLink.watchers.add(watcher); DMs.watchers.add(watcher); main.post(ticker) }
    override fun onStop() { BotLink.watchers.remove(watcher); DMs.watchers.remove(watcher); main.removeCallbacks(ticker); super.onStop() }

    private fun label(t: String, size: Float = 14f, color: String = "#cfd6e4", bold: Boolean = false) = TextView(this).apply {
        text = t; textSize = size; setTextColor(Theme.col(color)); paint.isFakeBoldText = bold
    }

    private fun header(t: String) = list.addView(Ui.section(this, t, 18))

    private fun button(t: String, on: () -> Unit) = Button(this).apply { text = t; isAllCaps = false; setOnClickListener { on() } }

    private fun card() = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL; setPadding(dp(12), dp(10), dp(12), dp(8))
        background = Ui.card(this@FriendsActivity)
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(8) }
    }

    private fun letGo(v: View) {                   // done typing: hide the keyboard and let the list refresh again
        (getSystemService(Context.INPUT_METHOD_SERVICE) as android.view.inputmethod.InputMethodManager).hideSoftInputFromWindow(v.windowToken, 0)
        v.clearFocus()
    }

    private fun refresh() {
        if (isFinishing) return
        if (ipField?.hasFocus() == true) return    // typing an address: don't rebuild under the keyboard
        list.removeAllViews()
        list.addView(Ui.header(this, "👥", "Bot friends").view.apply { layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(8) } })
        if (!BotLink.running) {
            list.addView(label("Starting up…", 14f, "#8f98a8")); return
        }
        list.addView(label("Pair ${Prefs.name} with your PC's Bolt (or a friend's) to send files back and forth. " +
                "Both need to be on the same Wi-Fi — or both on Tailscale, then use Add by IP.", 14f, "#8f98a8"))
        val on = CheckBox(this).apply {
            text = "Bot friends on (let bots find and message ${Prefs.name})"; setTextColor(Color.WHITE); isChecked = Prefs.linkEnabled
            setOnCheckedChangeListener { _, c -> Prefs.linkEnabled = c }
        }
        list.addView(on)

        // ---- friends
        header("Your friends")
        val friends = BotLink.friends().sortedWith(compareBy({ !BotLink.isOnline(it.id) }, { it.display.lowercase() }))
        if (friends.isEmpty()) list.addView(label("No friends yet. Pick a bot below, or add one by IP.", 14f, "#8f98a8"))
        for (f in friends) {
            val c = card()
            val online = BotLink.isOnline(f.id)
            c.addView(label((if (online) "🟢 " else "⚪ ") + fullName(f), 16f, "#ffffff", true))
            c.addView(label(if (online) "Online · ${f.ip}" else "Offline · last seen at ${f.ip.ifEmpty { "?" }}", 13f, "#8f98a8"))
            val n = DMs.unread(f.id)
            if (n > 0) c.addView(label("💬 $n new", 14f, "#ffd84a", true))
            c.setOnClickListener { openChat(f) }
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            row.addView(button(if (n > 0) "💬 Message ($n)" else "💬 Message") { openChat(f) })
            row.addView(button("📤 Send files") { pendingFid = f.id; pick() })
            c.addView(row)
            val row2 = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            row2.addView(button("✏ Nickname") { nickname(f) })
            row2.addView(button("✕ Unfriend") { confirmRemove(f) })
            c.addView(row2)
            c.addView(button("🤝 Pair again (if it stops working)") { pair(BotLink.nearby[f.id]?.ip ?: f.ip, f.port) })
            c.addView(CheckBox(this).apply {
                text = "Auto-accept files from ${f.display} (risky types like .apk still ask)"; setTextColor(Theme.col("#cfd6e4"))
                isChecked = f.autoAccept; setOnCheckedChangeListener { _, ch -> BotLink.setAutoAccept(f.id, ch) }
            })
            c.addView(CheckBox(this).apply {
                text = "This is my own PC: share its bot with this phone"; setTextColor(Theme.col("#cfd6e4"))
                isChecked = Prefs.shareHome == f.id
                setOnClickListener { if (isChecked) { isChecked = false; confirmShare(f) } else { Sync.setHome(""); refresh() } }
            })
            if (Prefs.shareHome == f.id) {
                val host = Sync.hostId()
                val me = host == Prefs.linkId
                c.addView(label("👑 Host: " + if (me) "this phone" else if (host == f.id) f.display else "another device", 14f, "#cfd6e4"))
                if (Sync.status.isNotEmpty()) c.addView(label(Sync.status, 13f, "#8f98a8"))
                c.addView(button(if (me) "👑 Make ${f.display} the host" else "👑 Make this phone the host") { confirmHost(f, if (me) f.id else Prefs.linkId) })
            }
            list.addView(c)
        }

        // ---- nearby
        header("Bots nearby")
        val near = BotLink.nearby.values.filter { BotLink.friend(it.id) == null }.sortedBy { it.name.lowercase() }
        if (near.isEmpty()) list.addView(label("Looking… (none found yet on this Wi-Fi)", 14f, "#8f98a8"))
        for (n in near) {
            val c = card()
            c.addView(label("🤖 ${n.name}" + if (n.host.isNotEmpty()) "  ·  ${n.host}" else "", 16f, "#ffffff", true))
            c.addView(label(n.ip, 13f, "#8f98a8"))
            c.addView(button("🤝 Be friends") { pair(n.ip, n.port) })
            list.addView(c)
        }

        // ---- add by IP
        header("Add by IP")
        val ip = ipField ?: EditText(this).apply {
            hint = "e.g. 192.168.2.5 or 100.x.x.x (Tailscale)"; setTextColor(Color.WHITE); setHintTextColor(Theme.col("#8f98a8"))
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI; setSingleLine()
            imeOptions = android.view.inputmethod.EditorInfo.IME_ACTION_DONE
            setOnEditorActionListener { v, _, _ -> letGo(v); false }
            setOnFocusChangeListener { _, has -> if (!has) main.post { refresh() } }
        }.also { ipField = it }
        (ip.parent as? ViewGroup)?.removeView(ip)
        list.addView(ip)
        list.addView(button("🤝 Be friends") {
            val t = ip.text.toString().trim()
            letGo(ip)
            if (t.isEmpty()) return@button
            val host = t.substringBeforeLast(':').takeIf { t.count { it == ':' } == 1 } ?: t
            val port = if (t.count { it == ':' } == 1) t.substringAfterLast(':').toIntOrNull() ?: BotLink.TCP_PORT else BotLink.TCP_PORT
            pair(host, port)
        })
        val mine = BotLink.myIps()
        list.addView(label("This phone: ${mine.joinToString(", ").ifEmpty { "no network" }}  (type this into the PC's \"Add by IP\")", 13f, "#8f98a8")
            .apply { setPadding(0, dp(6), 0, 0) })
        Theme.skin(list)
    }

    // ------------------------------------------------------------ actions
    private fun pair(ip: String, port: Int) {
        val dlg = AlertDialog.Builder(this).setTitle("Asking…").setMessage("Contacting $ip…").setCancelable(false)
            .setNegativeButton("Hide", null).show()
        Thread {
            val (ok, msg, _) = BotLink.requestPair(ip, port) { code, name ->
                main.post {
                    dlg.setTitle("Check the code on $name")
                    dlg.setMessage("$name should be showing:\n\n${code.chunked(3).joinToString(" ")}\n\nIf it matches, accept on $name. " +
                            "Waiting up to 90 seconds…")
                }
            }
            main.post {
                try { dlg.dismiss() } catch (_: Exception) {}
                AlertDialog.Builder(this).setTitle(if (ok) "🎉 Friends!" else "Not paired").setMessage(msg).setPositiveButton("OK", null).show()
                refresh()
                if (ok) BoltService.instance?.say(msg, 4, speak = false)
            }
        }.start()
    }

    private fun openChat(f: BotLink.Friend) = startActivity(Intent(this, DMActivity::class.java).putExtra("fid", f.id))

    private fun nickname(f: BotLink.Friend) {
        val e = EditText(this).apply {
            setText(f.nick); hint = f.name; setSingleLine(); setSelection(text.length)
            filters = arrayOf(android.text.InputFilter.LengthFilter(40))
        }
        val box = LinearLayout(this).apply {
            setPadding(dp(20), dp(8), dp(20), 0)
            addView(e, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        }
        AlertDialog.Builder(this).setTitle("Nickname for ${f.name}")
            .setMessage("Only you see this. Leave it blank to use their bot's name.").setView(box)
            .setPositiveButton("Save") { _, _ -> BotLink.setNick(f.id, e.text.toString()); refresh() }
            .setNegativeButton("Cancel", null).show()
    }

    private fun confirmShare(f: BotLink.Friend) {
        AlertDialog.Builder(this).setTitle("Share ${f.display}'s bot?")
            .setMessage("Only do this for your own PC. This phone takes on that bot's name, look, theme and personality, and your reminders " +
                "are combined and stay the same on both.\n\nAlso turn sharing on over there: right-click him → Menu → Friends → Bot friends, pick this phone, " +
                "and tick \"This is my own device\".")
            .setPositiveButton("Share") { _, _ -> Sync.setHome(f.id); refresh() }
            .setNegativeButton("Cancel", null).show()
    }

    private fun confirmHost(f: BotLink.Friend, fid: String) {
        val who = if (fid == Prefs.linkId) "this phone" else f.display
        AlertDialog.Builder(this).setTitle("Make $who the host?")
            .setMessage("Your other devices keep in step with the host, and its copy wins when two changes tie. Nothing is lost: " +
                "everything is shared first." + if (fid == Prefs.linkId) "\n\nKeep Bolt running on this phone so your PC can reach it." else "")
            .setPositiveButton("Make it the host") { _, _ -> Sync.makeHost(fid); refresh() }
            .setNegativeButton("Cancel", null).show()
    }

    private fun confirmRemove(f: BotLink.Friend) {
        AlertDialog.Builder(this).setTitle("Unfriend ${f.display}?")
            .setMessage("You'd need to pair again (and compare codes) to send files later.")
            .setPositiveButton("Unfriend") { _, _ -> BotLink.removeFriend(f.id); refresh() }
            .setNegativeButton("Cancel", null).show()
    }

    private fun pick() {
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
            .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true), REQ_PICK)
    }

    @Deprecated("old API, fine for this")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        val fid = pendingFid ?: return
        if (req != REQ_PICK || res != RESULT_OK || data == null) return
        val uris = ArrayList<Uri>()
        data.clipData?.let { cd -> for (i in 0 until cd.itemCount) uris.add(cd.getItemAt(i).uri) } ?: data.data?.let { uris.add(it) }
        if (uris.isNotEmpty()) sendUris(this, fid, uris) {}
    }
}

/** "Share → Bolt" from any app: pick a friend, and Bolt delivers it. */
class ShareActivity : Activity() {
    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    @Suppress("DEPRECATION")
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        val uris = ArrayList<Uri>()
        when (intent.action) {
            Intent.ACTION_SEND -> (intent.getParcelableExtra<Uri>(Intent.EXTRA_STREAM))?.let { uris.add(it) }
            Intent.ACTION_SEND_MULTIPLE -> intent.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM)?.let { uris.addAll(it) }
        }
        if (uris.isEmpty()) {
            Toast.makeText(this, "Bolt can only pass along files (not plain text) for now.", Toast.LENGTH_LONG).show()
            return finish()
        }
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(18), dp(16), dp(18), dp(12))
            background = GradientDrawable().apply { setColor(Theme.col("#1e222b")); cornerRadius = dp(14).toFloat(); setStroke(dp(2), Theme.border) }
        }
        col.addView(TextView(this).apply {
            text = "📦 Send ${if (uris.size == 1) SendPrep.displayName(this@ShareActivity, uris[0]) else "${uris.size} files"} to…"
            textSize = 18f; setTextColor(Color.WHITE); paint.isFakeBoldText = true
        })
        setContentView(col)
        Theme.dress(col)
        window.setLayout(dp(330), ViewGroup.LayoutParams.WRAP_CONTENT)
        val main = Handler(Looper.getMainLooper())
        Thread {
            FriendsActivity.ensureService(this)
            main.post {
                val friends = BotLink.friends().sortedWith(compareBy({ !BotLink.isOnline(it.id) }, { it.display.lowercase() }))
                if (friends.isEmpty()) {
                    col.addView(TextView(this).apply {
                        text = "No bot friends yet. Open Bolt → 👥 Friends to pair with your PC first."
                        textSize = 15f; setTextColor(Theme.col("#cfd6e4")); setPadding(0, dp(8), 0, dp(8))
                    })
                    col.addView(Button(this).apply { text = "Open Friends"; isAllCaps = false
                        setOnClickListener { startActivity(Intent(this@ShareActivity, FriendsActivity::class.java)); finish() } })
                }
                for (f in friends) col.addView(Button(this).apply {
                    text = (if (BotLink.isOnline(f.id)) "🟢 " else "⚪ ") + FriendsActivity.fullName(f)
                    isAllCaps = false; gravity = Gravity.START or Gravity.CENTER_VERTICAL
                    setOnClickListener { _ -> isEnabled = false; FriendsActivity.sendUris(this@ShareActivity, f.id, uris) { finish() } }
                })
                col.addView(Button(this).apply { text = "Cancel"; isAllCaps = false; setOnClickListener { finish() } }.also {
                    it.layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { gravity = Gravity.END }
                })
                Theme.skin(col)
                if (col.visibility != View.VISIBLE) col.visibility = View.VISIBLE
            }
        }.start()
    }
}
