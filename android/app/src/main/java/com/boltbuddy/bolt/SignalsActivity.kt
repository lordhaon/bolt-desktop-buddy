package com.boltbuddy.bolt

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.location.LocationManager
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.ViewGroup
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** The Wi-Fi and Bluetooth around you, and what can be done with them. With "pick", choosing one for a routine instead ("wifi", "bt" or "seebt"). */
@SuppressLint("MissingPermission")
class SignalsActivity : Activity() {
    private class Found(val sk: String, val sig: String, val name: String, var dbm: Int, val about: String, val dev: BluetoothDevice? = null, val ble: Boolean = false)

    private val main = Handler(Looper.getMainLooper())
    private lateinit var col: LinearLayout
    private val found = LinkedHashMap<String, Found>()          // Bluetooth nearby, by address
    private var pick = ""
    private var scanning = false
    private var meter: ((String, Int) -> Unit)? = null           // whose strength is being shown
    private var redraw = false

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        pick = intent.getStringExtra("pick") ?: ""
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setBackgroundColor(Theme.bg)
            setOnApplyWindowInsetsListener { v, ins -> @Suppress("DEPRECATION") v.setPadding(0, ins.systemWindowInsetTop, 0, ins.systemWindowInsetBottom); ins }
        }
        col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(12), dp(16), dp(24)) }
        root.addView(ScrollView(this).apply { addView(col) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)
        Theme.dress(root)
        window.statusBarColor = Theme.bg; window.navigationBarColor = Theme.bg
    }

    override fun onStart() {
        super.onStart()
        Signals.listen(this, rx, IntentFilter().apply {
            addAction(WifiManager.SCAN_RESULTS_AVAILABLE_ACTION); addAction(BluetoothDevice.ACTION_FOUND); addAction(BluetoothDevice.ACTION_BOND_STATE_CHANGED)
            addAction(BluetoothDevice.ACTION_ACL_CONNECTED); addAction(BluetoothDevice.ACTION_ACL_DISCONNECTED); addAction(BluetoothAdapter.ACTION_STATE_CHANGED)
        })
        show()
        look()
    }

    override fun onStop() { super.onStop(); stop(); try { unregisterReceiver(rx) } catch (_: Exception) {} }

    private val rx = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            if (i.action == BluetoothDevice.ACTION_FOUND) {
                @Suppress("DEPRECATION") val d: BluetoothDevice? = i.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE)
                if (d != null) add(d, i.getShortExtra(BluetoothDevice.EXTRA_RSSI, -100).toInt(), null, false)
            }
            soon()
        }
    }

    // ------------------------------------------------------------ permissions
    private val wantWifi get() = pick == "" || pick == "wifi"
    private val wantBt get() = pick != "wifi"

    private fun has(p: String) = checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED
    private fun missing(): List<String> = listOfNotNull(
        Manifest.permission.ACCESS_FINE_LOCATION.takeIf { wantWifi || Build.VERSION.SDK_INT < 31 },
        Manifest.permission.BLUETOOTH_SCAN.takeIf { wantBt && Build.VERSION.SDK_INT >= 31 },
        Manifest.permission.BLUETOOTH_CONNECT.takeIf { wantBt && Build.VERSION.SDK_INT >= 31 }).filter { !has(it) }

    private fun allow() {
        val m = missing()
        requestPermissions((m + if (Manifest.permission.ACCESS_FINE_LOCATION in m) listOf(Manifest.permission.ACCESS_COARSE_LOCATION) else emptyList()).toTypedArray(), 61)
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, got: IntArray) {
        super.onRequestPermissionsResult(code, perms, got)
        if (missing().isNotEmpty() && missing().none { shouldShowRequestPermissionRationale(it) })
            say("Android isn't asking any more. You can allow it in the phone's Settings → Apps → Bolt → Permissions (Location and Nearby devices).")
        show(); look()
    }

    // ------------------------------------------------------------ looking
    private val ble = object : ScanCallback() {
        override fun onScanResult(t: Int, r: ScanResult) { add(r.device, r.rssi, r.scanRecord?.deviceName, true) }
    }

    private fun add(d: BluetoothDevice, dbm: Int, said: String?, le: Boolean) {
        val name = (try { d.name } catch (_: Exception) { null }) ?: said ?: found[d.address]?.name ?: ""
        val old = found[d.address]
        if (old != null && old.name == name && (old.ble || !le)) old.dbm = dbm
        else found[d.address] = Found("bt", d.address, name, dbm, "", d, le || old?.ble == true)
        meter?.invoke(d.address, dbm)
        if (meter == null) soon()
    }

    private fun look() {
        if (wantWifi && has(Manifest.permission.ACCESS_FINE_LOCATION)) @Suppress("DEPRECATION") try { Signals.wifi(this).startScan() } catch (_: Exception) {}
        val ad = Signals.adapter(this)
        if (wantBt && pick != "bt" && ad != null && ad.isEnabled && Signals.mayScanBt(this)) {
            stop()
            scanning = true
            try { ad.bluetoothLeScanner?.startScan(null, ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), ble) } catch (_: Exception) {}
            if (pick == "") try { ad.startDiscovery() } catch (_: Exception) {}
            main.postDelayed(stopper, 15_000)
        }
        soon()
    }

    private val stopper = Runnable { if (meter == null) stop(); soon() }

    private fun stop() {
        main.removeCallbacks(stopper)
        scanning = false
        val ad = Signals.adapter(this) ?: return
        if (!Signals.mayScanBt(this)) return
        try { ad.bluetoothLeScanner?.stopScan(ble) } catch (_: Exception) {}
        try { ad.cancelDiscovery() } catch (_: Exception) {}
    }

    private fun soon() { if (!redraw) { redraw = true; main.postDelayed({ redraw = false; if (!isFinishing && meter == null) show() }, 700) } }

    // ------------------------------------------------------------ the list
    private fun label(t: String, size: Float = 14f, color: Int = Theme.text, bold: Boolean = false) = TextView(this).apply { text = t; textSize = size; setTextColor(color); paint.isFakeBoldText = bold }
    private fun head(t: String) = col.addView(label(t, 17f, Theme.head, true).apply { setPadding(0, dp(16), 0, dp(4)) })
    private fun button(t: String, go: Boolean = false, on: () -> Unit) = Button(this).apply { text = t; isAllCaps = false; if (go) tag = "go"; setOnClickListener { on() } }
    private fun say(t: String) { if (!isFinishing) AlertDialog.Builder(this).setMessage(t).setPositiveButton("OK", null).show() }
    private fun open(action: String) { try { startActivity(Intent(action)) } catch (_: Exception) { try { startActivity(Intent(Settings.ACTION_SETTINGS)) } catch (_: Exception) {} } }

    private fun item(f: Found, state: String) {
        val c = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(12), dp(8), dp(12), dp(8)); isClickable = true
            background = GradientDrawable().apply { setColor(Theme.field); cornerRadius = dp(10).toFloat(); setStroke(dp(1), Theme.line) }
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(6) }
            setOnClickListener { chose(f, state) }
        }
        c.addView(label(f.name.ifEmpty { if (f.sk == "wifi") "(hidden network)" else "(no name)" }, 16f, Color.WHITE, true))
        val line = listOf(if (f.dbm > -127) "${Signals.meter(f.dbm)} ${f.dbm} dBm" else "", state, f.about).filter { it.isNotEmpty() }.joinToString("  ·  ")
        c.addView(label(line, 13f, Theme.accent))
        col.addView(c)
    }

    private fun show() {
        if (isFinishing) return
        col.removeAllViews()
        col.addView(label("📡 Nearby signals", 22f, Color.WHITE, true))
        col.addView(label(if (pick == "") "The Wi-Fi and Bluetooth around you. Tap one to start routines with it, check how strong it is, or connect." else "Tap the one your routine should watch for.", 14f, Theme.muted))
        if (missing().isNotEmpty()) {
            col.addView(label("⚠ Android needs you to allow this first. ${if (wantWifi) "Wi-Fi names count as location. " else ""}What's found stays on this phone.", 14f, Theme.head).apply { setPadding(0, dp(8), 0, 0) })
            col.addView(button("Allow", true) { allow() })
        }
        col.addView(button(if (scanning) "Looking…" else "↻ Look again") { look() })
        if (wantWifi) wifis()
        if (wantBt) blues()
        Theme.skin(col)
    }

    private fun wifis() {
        head("Wi-Fi")
        val wm = Signals.wifi(this)
        val lm = getSystemService(LOCATION_SERVICE) as LocationManager
        if (!wm.isWifiEnabled) col.addView(button("Wi-Fi is off. Turn it on") { open(if (Build.VERSION.SDK_INT >= 29) Settings.Panel.ACTION_WIFI else Settings.ACTION_WIFI_SETTINGS) })
        if (Build.VERSION.SDK_INT >= 28 && !lm.isLocationEnabled) col.addView(label("The phone's Location is off, so Android won't list networks.", 14f, Theme.muted))
        if (!has(Manifest.permission.ACCESS_FINE_LOCATION)) return
        val on = Signals.currentWifi(this)
        @Suppress("DEPRECATION") val list = try { wm.scanResults.sortedByDescending { it.level }.distinctBy { it.SSID.ifEmpty { it.BSSID } } } catch (_: Exception) { emptyList() }
        if (on.isNotEmpty() && list.none { it.SSID == on }) item(Found("wifi", on, on, -127, ""), "✓ connected")
        for (r in list.sortedByDescending { it.SSID == on }.take(40)) {
            @Suppress("DEPRECATION") val ssid = r.SSID
            if (ssid.isEmpty() && pick != "") continue
            val lock = if (Regex("WPA|WEP|SAE|RSN|EAP").containsMatchIn(r.capabilities)) "🔒" else "open"
            val band = if (r.frequency < 3000) "2.4 GHz" else if (r.frequency < 5925) "5 GHz" else "6 GHz"
            item(Found("wifi", ssid, ssid, r.level, "$band  $lock"), if (ssid == on && on.isNotEmpty()) "✓ connected" else "")
        }
        if (list.isEmpty() && on.isEmpty()) col.addView(label("None found yet.", 14f, Theme.muted))
    }

    private fun blues() {
        val ad = Signals.adapter(this) ?: return
        if (!Signals.mayConnect(this)) return
        if (!ad.isEnabled) { head("Bluetooth"); col.addView(button("Bluetooth is off. Turn it on") { open(Settings.ACTION_BLUETOOTH_SETTINGS) }); return }
        val mine = Signals.bonded(this)
        if (pick != "seebt") {
            head("My Bluetooth devices")
            if (mine.isEmpty()) col.addView(label("Nothing is paired with this phone.", 14f, Theme.muted))
            for (d in mine.sortedByDescending { Signals.connected(this, it.address) == true }) {
                val b = Signals.battery(d)
                item(Found("bt", d.address, d.name ?: d.address, found[d.address]?.dbm ?: -127, if (b in 0..100) "🔋 $b%" else "", d), if (Signals.connected(this, d.address) == true) "✓ connected" else "paired")
            }
        }
        if (pick == "bt") return
        head("Bluetooth nearby")
        val paired = mine.map { it.address }.toSet()
        val list = found.values.filter { if (pick == "seebt") it.ble else it.sig !in paired }.sortedWith(compareBy({ it.name.isEmpty() }, { -it.dbm }))
        if (list.isEmpty()) col.addView(label(if (scanning) "Looking…" else "None found.", 14f, Theme.muted))
        for (f in list.take(40)) item(Found("bt", f.sig, f.name, f.dbm, f.sig.takeLast(5), f.dev, f.ble), if (f.sig in paired) "paired" else "")
    }

    // ------------------------------------------------------------ what to do with one
    private fun chose(f: Found, state: String) {
        val wont = f.sk == "bt" && f.dev != null && Signals.changesAddress(f.dev) == true
        val hides = "${f.name.ifEmpty { "This one" }} keeps changing its address for privacy, so it can't be recognised later. A paired device works when it connects instead."
        if (pick != "") {
            if (pick == "seebt" && wont) return say(hides)
            setResult(RESULT_OK, Intent().putExtra("sk", f.sk).putExtra("sig", f.sig).putExtra("name", f.name.ifEmpty { f.sig }).putExtra("near", f.dbm > -127))
            return finish()
        }
        val bonded = f.dev != null && Signals.bonded(this).any { it.address == f.sig }
        val acts = ArrayList<Pair<String, () -> Unit>>()
        if (f.sk == "wifi") {
            if (f.sig.isNotEmpty()) {
                acts.add("📋 Start a routine when I connect" to { routine(f, "wifi") })
                acts.add("📋 Start a routine when I disconnect" to { routine(f, "wifioff") })
                acts.add("📋 Start a routine when it's in range" to { routine(f, "see") })
            }
            if (f.dbm > -127) acts.add("📶 How strong is it?" to { strength(f) })
            acts.add((if (state.isEmpty()) "🔗 Connect…" else "⚙ Wi-Fi settings…") to { open(if (Build.VERSION.SDK_INT >= 29) Settings.Panel.ACTION_WIFI else Settings.ACTION_WIFI_SETTINGS) })
        } else {
            if (bonded) {
                acts.add("📋 Start a routine when it connects" to { routine(f, "bt") })
                acts.add("📋 Start a routine when it disconnects" to { routine(f, "btoff") })
            }
            if (f.ble) acts.add("📋 Start a routine when it's in range" to { if (wont) say(hides) else routine(f, "see") })
            if (f.dbm > -127) acts.add("📶 How close is it?" to { strength(f) })
            if (f.dev != null && Signals.mine(this, f.sig)) acts.add("🔔 Make it beep" to { beep(f.dev) })
            if (f.dev != null && !bonded) acts.add("🔗 Pair with it" to { pair(f.dev) })
            acts.add((if (bonded && state == "paired") "🔗 Connect…" else "⚙ Bluetooth settings…") to { open(Settings.ACTION_BLUETOOTH_SETTINGS) })
        }
        AlertDialog.Builder(this).setTitle(f.name.ifEmpty { f.sig.ifEmpty { "Hidden network" } }).setItems(acts.map { it.first }.toTypedArray<CharSequence>()) { _, i -> acts[i].second() }.show()
    }

    private fun routine(f: Found, at: String) = startActivity(Intent(this, RoutinesActivity::class.java).putExtra("at", at).putExtra("sk", f.sk).putExtra("sig", f.sig)
        .putExtra("name", f.name.ifEmpty { f.sig }).putExtra("near", f.dbm > -127))

    private fun pair(d: BluetoothDevice) {
        stop()
        val ok = try { d.createBond() } catch (_: Exception) { false }
        if (!ok) say("Android wouldn't start pairing. Put it in pairing mode and try again, or use Bluetooth settings.")
    }

    private fun beep(d: BluetoothDevice) {
        stop()
        val wait = AlertDialog.Builder(this).setMessage("Asking it to beep…").setNegativeButton("Close", null).show()
        Signals.beep(this, d) { t -> if (!isFinishing && wait.isShowing) wait.setMessage(t) }
    }

    /** A live meter, for finding it: bigger is closer. */
    private fun strength(f: Found) {
        val text = label("", 26f, Color.WHITE, true).apply { gravity = android.view.Gravity.CENTER; setPadding(dp(16), dp(24), dp(16), dp(8)) }
        val tip = label("", 14f, Theme.muted).apply { gravity = android.view.Gravity.CENTER; setPadding(dp(16), 0, dp(16), dp(16)) }
        var smooth = 0f
        var at = 0L
        fun put(dbm: Int) {
            smooth = if (smooth == 0f) dbm.toFloat() else smooth * .7f + dbm * .3f
            at = System.currentTimeMillis()
            text.text = "${"█".repeat(((smooth + 100) / 6).toInt().coerceIn(0, 10))}\n${smooth.toInt()} dBm"
            tip.text = if (f.sk == "wifi") listOf("Very weak", "Weak", "Okay", "Good", "Very strong")[Signals.bars(smooth.toInt())]
                else listOf("Far away", "Across the house", "In the next room or so", "In the room", "Right here")[Signals.bars(smooth.toInt())]
        }
        put(f.dbm)
        val tick = object : Runnable {
            override fun run() {
                if (f.sk == "wifi") {
                    val wm = Signals.wifi(this@SignalsActivity)
                    @Suppress("DEPRECATION") if (Signals.currentWifi(this@SignalsActivity) == f.sig) try { put(wm.connectionInfo.rssi) } catch (_: Exception) {}
                    else try { wm.scanResults.filter { it.SSID == f.sig }.maxOfOrNull { it.level }?.let { if (it != smooth.toInt()) put(it) } } catch (_: Exception) {}
                } else if (System.currentTimeMillis() - at > 8000) tip.text = "I can't hear it right now."
                main.postDelayed(this, 1000)
            }
        }
        meter = { a, dbm -> if (a == f.sig) put(dbm) }
        val ad = Signals.adapter(this)
        if (f.sk == "bt" && ad != null && Signals.mayScanBt(this)) {
            stop()
            try { ad.bluetoothLeScanner?.startScan(null, ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), ble) } catch (_: Exception) {}
        }
        main.post(tick)
        AlertDialog.Builder(this).setTitle(f.name.ifEmpty { f.sig })
            .setView(LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; addView(text); addView(tip) })
            .setPositiveButton("Done", null).setOnDismissListener { meter = null; main.removeCallbacks(tick); stop(); soon() }.show()
    }
}
