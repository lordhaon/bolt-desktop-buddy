package com.boltbuddy.bolt

import android.Manifest
import android.annotation.SuppressLint
import android.app.PendingIntent
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothManager
import android.bluetooth.le.BluetoothLeScanner
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.Uri
import android.net.wifi.WifiInfo
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import org.json.JSONObject
import java.util.Calendar
import java.util.UUID

/**
 * Wi-Fi and Bluetooth that start routines: connecting, disconnecting, coming in range and going out of it.
 * Only the names and addresses used by your routines are kept, and they stay on the phone.
 */
@SuppressLint("MissingPermission")
object Signals {
    private const val COOL_DOWN = 2 * 60_000L
    private const val WOBBLE = 45_000L               // a connection can drop and come straight back
    private const val WIFI_GONE = 8 * 60_000L
    private const val WIFI_LOOK = 4 * 60_000L
    private val main by lazy { Handler(Looper.getMainLooper()) }

    /** Why watching for Bluetooth in range doesn't work, or "". */
    @Volatile var problem = ""

    // ------------------------------------------------------------ which routine wants what
    /** What a routine watches: "wifi:Home", "bt:AA:BB…", "see:wifi:Home" or "see:bt:AA:BB…"; "" if it isn't a signal. */
    fun key(r: Routine): String = if (!r.signalled) "" else when (r.at) {
        "wifi", "wifioff" -> "wifi:${r.sig}"
        "bt", "btoff" -> "bt:${r.sig}"
        else -> "see:${r.sk}:${r.sig}"
    }

    fun wantsOn(r: Routine) = r.at == "wifi" || r.at == "bt" || r.at == "see"

    /** Whether a routine should start, given what was known before. Pure, so it can be tested. */
    fun shouldRun(r: Routine, key: String, was: Boolean, on: Boolean, lastRun: Long, now: Calendar) =
        r.on && r.signalled && key(r) == key && was != on && wantsOn(r) == on && (now.timeInMillis - lastRun > COOL_DOWN || lastRun > now.timeInMillis) && r.allowed(now)

    private fun wanted(prefix: String) = Routines.all().filter { it.on && key(it).startsWith(prefix) }

    // ------------------------------------------------------------ what's known
    private fun states() = try { JSONObject(Prefs.signalState) } catch (_: Exception) { JSONObject() }
    private fun known(key: String) = states().optBoolean(key, false)
    @Synchronized private fun note(key: String, on: Boolean) { Prefs.signalState = states().put(key, on).toString() }

    /** When a routine is made: how things are right now, so it waits for a change. */
    fun baseline(ctx: Context, r: Routine, inRange: Boolean) {
        val k = key(r)
        when {
            k.startsWith("wifi:") -> note(k, currentWifi(ctx) == r.sig)
            k.startsWith("bt:") -> note(k, connected(ctx, r.sig) == true)
            k.startsWith("see:") -> note(k, inRange)
        }
    }

    private fun changed(ctx: Context, key: String, on: Boolean) {
        val rs: List<Routine>
        val was: Boolean
        synchronized(this) {
            rs = Routines.all().filter { key(it) == key }
            if (rs.isEmpty()) return
            was = known(key)
            if (was == on) return
            note(key, on)
        }
        val now = Calendar.getInstance()
        for (r in rs) {
            val ran = try { JSONObject(Prefs.routineRan) } catch (_: Exception) { JSONObject() }
            if (!shouldRun(r, key, was, on, ran.optLong(r.id), now)) continue
            Prefs.routineRan = ran.put(r.id, now.timeInMillis).toString()
            Routines.run(ctx, r, why(r))
        }
    }

    fun why(r: Routine): String {
        val n = r.sigName.ifEmpty { r.sig }
        return when (r.at) {
            "wifi", "bt" -> "connected to $n"
            "wifioff", "btoff" -> "disconnected from $n"
            "see" -> "$n is in range"
            else -> "$n is out of range"
        }
    }

    // ------------------------------------------------------------ "gone" waits a moment first
    private val leaving = HashMap<String, Runnable>()

    private fun back(key: String) { leaving.remove(key)?.let { main.removeCallbacks(it) } }

    private fun gone(app: Context, key: String, wait: Long, still: () -> Boolean) {
        if (leaving.containsKey(key) || !known(key)) return
        val wake = (app.getSystemService(Context.POWER_SERVICE) as PowerManager).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "bolt:signal")
        wake.acquire(wait + 5000)
        val r = Runnable { leaving.remove(key); if (still()) changed(app, key, false) }
        leaving[key] = r
        main.postDelayed(r, wait)
    }

    /** These are all things only Android itself can send, some of them from its Bluetooth app. */
    fun listen(ctx: Context, rx: BroadcastReceiver, f: IntentFilter) {
        if (Build.VERSION.SDK_INT >= 33) ctx.registerReceiver(rx, f, Context.RECEIVER_EXPORTED) else ctx.registerReceiver(rx, f)
    }

    // ------------------------------------------------------------ permissions
    private fun has(ctx: Context, p: String) = ctx.checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED
    fun mayConnect(ctx: Context) = Build.VERSION.SDK_INT < 31 || has(ctx, Manifest.permission.BLUETOOTH_CONNECT)
    fun mayScanBt(ctx: Context) = if (Build.VERSION.SDK_INT < 31) has(ctx, Manifest.permission.ACCESS_FINE_LOCATION)
        else has(ctx, Manifest.permission.BLUETOOTH_SCAN) && mayConnect(ctx)

    /** May this routine's signal be watched while the app is closed? */
    fun may(ctx: Context, r: Routine): Boolean {
        val k = key(r)
        return when {
            k.startsWith("bt:") -> mayConnect(ctx)
            k.startsWith("see:bt:") -> mayScanBt(ctx) && (Build.VERSION.SDK_INT >= 31 || Routines.mayWatch(ctx))
            else -> Routines.mayWatch(ctx)
        }
    }

    // ------------------------------------------------------------ looking
    fun adapter(ctx: Context): BluetoothAdapter? = (ctx.applicationContext.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager)?.adapter
    fun wifi(ctx: Context) = ctx.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager

    fun tidy(ssid: String?): String = (ssid ?: "").let { if (it.length > 1 && it.startsWith("\"") && it.endsWith("\"")) it.substring(1, it.length - 1) else it }
        .let { if (it == WifiManager.UNKNOWN_SSID || it.startsWith("0x")) "" else it }

    /** The Wi-Fi the phone is on, or "". */
    fun currentWifi(ctx: Context): String {
        synchronized(onNow) { onNow.values.firstOrNull { it.isNotEmpty() } }?.let { return it }
        @Suppress("DEPRECATION") return try { tidy(wifi(ctx).connectionInfo?.ssid) } catch (_: Exception) { "" }
    }

    fun bonded(ctx: Context): List<BluetoothDevice> = try { if (mayConnect(ctx)) adapter(ctx)?.bondedDevices?.toList() ?: emptyList() else emptyList() } catch (_: Exception) { emptyList() }

    /** Null if Android won't say. */
    fun connected(ctx: Context, address: String): Boolean? = try {
        val d = adapter(ctx)!!.getRemoteDevice(address)
        BluetoothDevice::class.java.getMethod("isConnected").invoke(d) as Boolean
    } catch (_: Exception) { null }

    /** Percent, or -1. */
    fun battery(d: BluetoothDevice): Int = try { BluetoothDevice::class.java.getMethod("getBatteryLevel").invoke(d) as Int } catch (_: Exception) { -1 }

    /** Phones, watches and many tags change their address every few minutes, so they can't be recognised later. type: null if Android doesn't say. */
    fun changesAddress(address: String, type: Int?): Boolean? {
        val top = (address.take(2).toIntOrNull(16) ?: return null) shr 6
        return when (type) { null -> null; 1 -> top != 3; else -> false }       // 1 = random; its top bits 11 = stays the same
    }
    fun changesAddress(d: BluetoothDevice): Boolean? = changesAddress(d.address, if (Build.VERSION.SDK_INT >= 35) d.addressType else null)

    /** 0 to 4 bars, for Wi-Fi or Bluetooth. */
    fun bars(dbm: Int) = when { dbm >= -55 -> 4; dbm >= -67 -> 3; dbm >= -78 -> 2; dbm >= -90 -> 1; else -> 0 }
    fun meter(dbm: Int) = "▮".repeat(bars(dbm)) + "▯".repeat(4 - bars(dbm))

    // ------------------------------------------------------------ watching
    private val onNow = HashMap<Network, String>()
    private var netCb: ConnectivityManager.NetworkCallback? = null
    private var scanRx: BroadcastReceiver? = null
    private var btRx: BroadcastReceiver? = null
    private val lastSeen = HashMap<String, Long>()
    private val matched = HashSet<String>()
    private var look: Runnable? = null
    private var settle: Runnable? = null

    private fun bleIntent(app: Context) = PendingIntent.getBroadcast(app, 1, Intent(app, RoutineReceiver::class.java).setData(Uri.parse("bolt:ble")),
        PendingIntent.FLAG_UPDATE_CURRENT or if (Build.VERSION.SDK_INT >= 31) PendingIntent.FLAG_MUTABLE else 0)      // Android adds what it saw

    /** Start watching for what the routines want, and stop watching for the rest. */
    fun arm(ctx: Context) {
        val app = ctx.applicationContext
        if (Looper.myLooper() != Looper.getMainLooper()) { main.post { arm(app) }; return }
        forget()
        try { armWifi(app) } catch (_: Exception) {}
        try { armScans(app) } catch (_: Exception) {}
        try { armBluetooth(app) } catch (_: Exception) {}
    }

    /** Drop what's known about signals no routine uses any more. */
    @Synchronized private fun forget() {
        val keep = Routines.all().map { key(it) }.toSet()
        val s = states()
        for (k in s.keys().asSequence().toList()) if (k !in keep) s.remove(k)
        Prefs.signalState = s.toString()
    }

    private fun armWifi(app: Context) {
        val cm = app.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        netCb?.let { try { cm.unregisterNetworkCallback(it) } catch (_: Exception) {} }
        netCb = null
        synchronized(onNow) { onNow.clear() }
        if (wanted("wifi:").isEmpty() || !Routines.mayWatch(app)) return
        fun joined(n: Network, c: NetworkCapabilities) {
            val info = if (Build.VERSION.SDK_INT >= 31) c.transportInfo as? WifiInfo else null
            @Suppress("DEPRECATION") val name = tidy(info?.ssid).ifEmpty { try { tidy(wifi(app).connectionInfo?.ssid) } catch (_: Exception) { "" } }
            if (name.isEmpty()) return
            val old = synchronized(onNow) { onNow.put(n, name) }
            if (old == name) return
            main.post {
                back("wifi:$name")
                if (old != null) gone(app, "wifi:$old", WOBBLE) { currentWifi(app) != old }
                changed(app, "wifi:$name", true)
            }
        }
        fun lost(n: Network) {
            val name = synchronized(onNow) { onNow.remove(n) } ?: return
            main.post { gone(app, "wifi:$name", WOBBLE) { synchronized(onNow) { name !in onNow.values } } }
        }
        val cb = if (Build.VERSION.SDK_INT >= 31) object : ConnectivityManager.NetworkCallback(FLAG_INCLUDE_LOCATION_INFO) {
            override fun onCapabilitiesChanged(n: Network, c: NetworkCapabilities) = joined(n, c)
            override fun onLost(n: Network) = lost(n)
        } else object : ConnectivityManager.NetworkCallback() {
            override fun onCapabilitiesChanged(n: Network, c: NetworkCapabilities) = joined(n, c)
            override fun onLost(n: Network) = lost(n)
        }
        cm.registerNetworkCallback(NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build(), cb)
        netCb = cb
        // If it was left while Bolt wasn't running, note it, or the next connection would look like nothing new.
        settle?.let { main.removeCallbacks(it) }
        settle = Runnable { for (r in wanted("wifi:")) if (currentWifi(app) != r.sig && !leaving.containsKey(key(r))) note(key(r), false) }.also { main.postDelayed(it, 15_000) }
    }

    private fun armScans(app: Context) {
        scanRx?.let { try { app.unregisterReceiver(it) } catch (_: Exception) {} }
        scanRx = null
        look?.let { main.removeCallbacks(it) }
        look = null
        if (wanted("see:wifi:").isEmpty() || !Routines.mayWatch(app)) return
        val start = SystemClock.elapsedRealtime()
        for (r in wanted("see:wifi:")) lastSeen.getOrPut(key(r)) { start }
        val rx = object : BroadcastReceiver() { override fun onReceive(c: Context, i: Intent) { if (i.getBooleanExtra(WifiManager.EXTRA_RESULTS_UPDATED, true)) wifiSeen(app) } }
        listen(app, rx, IntentFilter(WifiManager.SCAN_RESULTS_AVAILABLE_ACTION))
        scanRx = rx
        look = object : Runnable {
            override fun run() { @Suppress("DEPRECATION") try { wifi(app).startScan() } catch (_: Exception) {}; main.postDelayed(this, WIFI_LOOK) }
        }.also { main.postDelayed(it, 3000) }
    }

    private fun wifiSeen(app: Context) {
        val now = SystemClock.elapsedRealtime()
        @Suppress("DEPRECATION") val names = try { wifi(app).scanResults.filter { now - it.timestamp / 1000 < 120_000 }.map { it.SSID }.toSet() } catch (_: Exception) { return }
        if (names.isEmpty()) return                      // nothing at all is more likely a failed look than an empty street
        for (k in wanted("see:wifi:").map { key(it) }.toSet()) {
            if (k.removePrefix("see:wifi:") in names) { lastSeen[k] = now; changed(app, k, true) }
            else if (now - (lastSeen[k] ?: now.also { lastSeen[k] = now }) > WIFI_GONE) changed(app, k, false)
        }
    }

    private fun armBluetooth(app: Context) {
        btRx?.let { try { app.unregisterReceiver(it) } catch (_: Exception) {} }
        btRx = null
        problem = ""
        if (mayConnect(app)) for (r in wanted("bt:")) if (connected(app, r.sig) == false && !leaving.containsKey(key(r))) note(key(r), false)
        val ad = adapter(app) ?: return
        val see = wanted("see:bt:")
        if (!mayScanBt(app)) { if (see.isNotEmpty()) problem = "Bluetooth isn't allowed yet."; return }
        try { ad.bluetoothLeScanner?.stopScan(bleIntent(app)) } catch (_: Exception) {}
        if (see.isEmpty()) return
        val rx = object : BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) { if (i.getIntExtra(BluetoothAdapter.EXTRA_STATE, 0) == BluetoothAdapter.STATE_ON) main.postDelayed({ try { armBluetooth(app) } catch (_: Exception) {} }, 2000) }
        }
        listen(app, rx, IntentFilter(BluetoothAdapter.ACTION_STATE_CHANGED))
        btRx = rx
        if (!ad.isEnabled) return
        if (!ad.isOffloadedFilteringSupported) { problem = "This phone can't watch for Bluetooth in the background."; return }
        matched.clear()
        val filters = see.map { it.sig }.distinct().mapNotNull { try { ScanFilter.Builder().setDeviceAddress(it).build() } catch (_: Exception) { null } }
        val how = ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_POWER)
            .setCallbackType(ScanSettings.CALLBACK_TYPE_FIRST_MATCH or ScanSettings.CALLBACK_TYPE_MATCH_LOST).setMatchMode(ScanSettings.MATCH_MODE_AGGRESSIVE).setNumOfMatches(ScanSettings.MATCH_NUM_ONE_ADVERTISEMENT).build()
        val code = try { ad.bluetoothLeScanner?.startScan(filters, how, bleIntent(app)) ?: -1 } catch (_: Exception) { -1 }
        if (code != 0) problem = "Android wouldn't watch for Bluetooth ($code)."
        else main.postDelayed({ for (r in see) if (r.sig !in matched && !leaving.containsKey(key(r))) note(key(r), false) }, 90_000)
    }

    /** Android saw a Bluetooth device a routine is waiting for, or lost it. */
    fun bleSeen(ctx: Context, i: Intent) {
        val app = ctx.applicationContext
        val code = i.getIntExtra(BluetoothLeScanner.EXTRA_ERROR_CODE, 0)
        if (code != 0) { problem = "Android stopped watching for Bluetooth ($code)."; return }
        @Suppress("DEPRECATION") val list: List<ScanResult> = i.getParcelableArrayListExtra(BluetoothLeScanner.EXTRA_LIST_SCAN_RESULT) ?: return
        val lost = i.getIntExtra(BluetoothLeScanner.EXTRA_CALLBACK_TYPE, 0) == ScanSettings.CALLBACK_TYPE_MATCH_LOST
        for (a in list.map { it.device.address }.distinct()) {
            val k = "see:bt:$a"
            if (lost) { matched.remove(a); gone(app, k, 2 * WOBBLE) { a !in matched } }
            else { matched.add(a); back(k); changed(app, k, true) }
        }
    }

    /** A Bluetooth device connected or disconnected. */
    fun acl(ctx: Context, address: String, on: Boolean) {
        val app = ctx.applicationContext
        val k = "bt:$address"
        if (wanted("bt:").none { key(it) == k }) return
        if (on) { back(k); changed(app, k, true) } else gone(app, k, WOBBLE / 3) { connected(app, address) != true }
    }

    // ------------------------------------------------------------ making one of your own beep
    private val ALERT: UUID = UUID.fromString("00001802-0000-1000-8000-00805f9b34fb")
    private val LEVEL: UUID = UUID.fromString("00002a06-0000-1000-8000-00805f9b34fb")

    /** Only for what's paired with this phone or used by one of its routines. */
    fun mine(ctx: Context, address: String) = bonded(ctx).any { it.address == address } || Routines.all().any { it.sig == address }

    /** Ask a key finder, watch or the like to beep, if it knows how. done(what happened), on the main thread. */
    fun beep(ctx: Context, d: BluetoothDevice, done: (String) -> Unit) {
        val app = ctx.applicationContext
        if (!mayConnect(app) || !mine(app, d.address)) return done("That only works for your own devices.")
        var over = false
        var gatt: BluetoothGatt? = null
        fun end(t: String) { main.post { if (!over) { over = true; try { gatt?.disconnect(); gatt?.close() } catch (_: Exception) {}; done(t) } } }
        val cb = object : BluetoothGattCallback() {
            override fun onConnectionStateChange(g: BluetoothGatt, status: Int, state: Int) {
                if (state == 2) { if (!g.discoverServices()) end("It didn't answer.") } else end("I couldn't connect to it.")
            }
            override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
                val ch = g.getService(ALERT)?.getCharacteristic(LEVEL) ?: return end("This one doesn't know how to beep when asked.")
                val ok = if (Build.VERSION.SDK_INT >= 33) g.writeCharacteristic(ch, byteArrayOf(2), BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE) == android.bluetooth.BluetoothStatusCodes.SUCCESS
                    else @Suppress("DEPRECATION") { ch.value = byteArrayOf(2); ch.writeType = BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE; g.writeCharacteristic(ch) }
                if (!ok) return end("It wouldn't beep.")
                main.postDelayed({ end("🔔 Asked it to beep.") }, 8000)       // it stops when the phone lets go
            }
        }
        gatt = try { d.connectGatt(app, false, cb, BluetoothDevice.TRANSPORT_LE) } catch (_: Exception) { null }
        if (gatt == null) return end("I couldn't connect to it.")
        main.postDelayed({ end("I couldn't reach it. Is it close by?") }, 20_000)
    }
}

/** Bluetooth connections, from Android itself (no other app can send these). */
class SignalReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, i: Intent) {
        val on = when (i.action) { BluetoothDevice.ACTION_ACL_CONNECTED -> true; BluetoothDevice.ACTION_ACL_DISCONNECTED -> false; else -> return }
        Prefs.init(ctx)
        @Suppress("DEPRECATION") val d: BluetoothDevice = i.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE) ?: return
        Signals.acl(ctx, d.address, on)
    }
}
