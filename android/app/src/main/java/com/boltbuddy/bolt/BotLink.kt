package com.boltbuddy.bolt

import android.content.ContentValues
import android.content.Context
import android.net.Uri
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Environment
import android.os.StatFs
import android.provider.MediaStore
import android.provider.Settings
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.webkit.MimeTypeMap
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.File
import java.io.FileOutputStream
import java.io.InputStream
import java.io.OutputStream
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.HttpURLConnection
import java.net.Inet4Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.NetworkInterface
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketTimeoutException
import java.net.URL
import java.security.KeyStore
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class LinkError(msg: String) : Exception(msg)

/**
 * "Bot friends": find nearby bots, pair with them, and send files bot-to-bot.
 * A faithful port of the PC's botlink.py (same ports, same JSON, same crypto), so phone and PC can talk.
 */
object BotLink {
    const val UDP_PORT = 5006
    const val TCP_PORT = 5007                          // a PC's port
    val MY_PORT = BuildConfig.LINK_PORT                 // this app's own: 5007, or 5017 for Bolt Assist so both apps fit on one device
    const val CHUNK = 1 shl 20
    val THEMES get() = Theme.NAMES
    private const val MAX_GB = 4.0
    val RISKY = setOf(".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf",
        ".wsh", ".hta", ".lnk", ".reg", ".jar", ".dll", ".cpl", ".msc", ".pif", ".appx", ".msix", ".apk", ".url",
        ".iso", ".img", ".vhd", ".vhdx", ".docm", ".xlsm", ".pptm")

    data class Friend(val id: String, var name: String, var host: String, val pub: String, var look: JSONObject,
                      var ip: String, var port: Int, var autoAccept: Boolean, val added: Double,
                      @Volatile var addrs: List<String> = emptyList(), var nick: String = "", var theme: String = "") {
        /** What you call this friend: your nickname for them (local only, never sent), else their bot's name. */
        val display get() = nick.ifEmpty { name }
    }
    data class Near(val id: String, val name: String, val host: String, val ip: String, val port: Int, val seen: Long)
    data class PairReq(val token: String, val id: String, val name: String, val host: String, val ip: String, val code: String)
    data class FileInfo(val name: String, val size: Long)
    data class Offer(val token: String, val fid: String, val name: String, val files: List<FileInfo>, val total: Long,
                     val risky: List<String>, val auto: Boolean, val reason: String?)
    data class Received(val token: String, val fid: String, val name: String, val uris: List<Uri>, val names: List<String>)
    /** Something to send: a name, an exact size, and a way to read it. */
    class SendItem(val name: String, val size: Long, val open: () -> InputStream)

    interface Listener {
        fun onPairRequest(r: PairReq) {}
        fun onOffer(o: Offer) {}
        fun onProgress(token: String, frac: Float) {}
        fun onReceived(r: Received) {}
        fun onReceiveFailed(token: String, msg: String) {}
        fun onSendStatus(job: String, fid: String, state: String, frac: Float, msg: String) {}
        /** A direct message (sealed /hello), up to 1000 characters. name = the friend's display name. */
        fun onMessage(fid: String, name: String, text: String) {}
    }

    private lateinit var app: Context
    var listener: Listener? = null
    /** Screens that want to redraw when friends / nearby / online change. */
    val watchers = CopyOnWriteArrayList<() -> Unit>()

    lateinit var id: String; private set
    private lateinit var priv: ByteArray
    lateinit var pub: String; private set
    private val friendMap = LinkedHashMap<String, Friend>()
    private val keys = ConcurrentHashMap<String, ByteArray>()
    val nearby = ConcurrentHashMap<String, Near>()
    private val online = ConcurrentHashMap<String, Long>()
    private class Wait { val latch = CountDownLatch(1); @Volatile var answer: Boolean? = null }
    private val waits = ConcurrentHashMap<String, Wait>()
    private class Upload(val fid: String, val files: List<FileInfo>, val folder: String) {
        val uris = ArrayList<Uri>(); val names = ArrayList<String>(); var bytes = 0L
        val total = maxOf(1L, files.sumOf { it.size })
    }
    private val uploads = ConcurrentHashMap<String, Upload>()
    private val seenNonces = ConcurrentHashMap<String, Long>()
    @Volatile private var pairBusy = false
    @Volatile var running = false; private set
    private var server: ServerSocket? = null
    private var udp: DatagramSocket? = null
    private var mlock: WifiManager.MulticastLock? = null
    @Volatile private var lastProgress = 0L

    // ------------------------------------------------------------ identity
    val name get() = Prefs.name
    val host: String get() = try {
        Settings.Global.getString(app.contentResolver, "device_name") ?: Build.MODEL
    } catch (_: Exception) { Build.MODEL }

    fun me(withLook: Boolean = true) = JSONObject().apply {
        put("id", id); put("name", name); put("host", host); put("pub", pub); put("port", MY_PORT)
        if (withLook) put("look", JSONObject(Prefs.look - "art"))
        put("theme", Theme.name())
        put("addrs", JSONArray(myIps()))
    }

    /** A friend's look as they sent it: at most 10 keys, short plain values (they may switch robot -> axolotl any time). */
    private fun cleanLook(v: Any?): JSONObject? {
        val o = v as? JSONObject ?: return null
        val out = JSONObject()
        for (k in o.keys().asSequence().take(10)) {
            val x = o.opt(k)
            if (x is String || x is Int || x is Long) out.put(k.take(20), x.toString().take(20))
        }
        return if (out.length() > 0) out else null
    }

    /** Keep a friend's look and portal theme current. Returns true if anything changed. */
    private fun updateLook(f: Friend, o: JSONObject): Boolean {
        var changed = false
        cleanLook(o.opt("look"))?.let { l -> if (l.toString() != f.look.toString()) { f.look = l; changed = true } }
        val th = o.optString("theme")
        if (th in THEMES && th != f.theme) { f.theme = th; changed = true }
        return changed
    }

    /** The portal style a friend's bot comes through: what they told us, else a guess from their buddy. */
    fun friendTheme(f: Friend) = f.theme.takeIf { it in THEMES }
        ?: if (!Robot.isRobotKind(f.look.optString("animal", "robot"))) "forest" else "tech"

    /** A friend's current look as a map (for Robot.draw). */
    fun friendLook(f: Friend): Map<String, String> {
        val raw = f.look.keys().asSequence().associateWith { f.look.optString(it) } - "art"
        return if (f.id == Prefs.shareHome) Art.lookFor(raw) else Robot.fullLook(raw)     // your PC: its pictures too (Art.kt)
    }

    /** Keep only plain, usable IPv4 addresses (no loopback / link-local / multicast), max 12, no repeats. */
    fun cleanAddrs(v: Any?): List<String> {
        val arr = v as? JSONArray ?: return emptyList()
        val out = ArrayList<String>()
        for (i in 0 until minOf(arr.length(), 12)) {
            val a = arr.opt(i)?.toString()?.trim() ?: continue
            val o = a.split('.').mapNotNull { it.toIntOrNull()?.takeIf { n -> n in 0..255 && it.length <= 3 } }
            if (o.size != 4 || a.split('.').size != 4) continue
            if (o[0] == 127 || o[0] == 0 || (o[0] == 169 && o[1] == 254) || o[0] in 224..255) continue
            val ip = o.joinToString(".")
            if (ip !in out) out.add(ip)
        }
        return out
    }

    private fun mergeAddrs(f: Friend, addrs: List<String>, ip: String): Boolean {
        var a = addrs
        if (ip.isNotEmpty() && ip !in a) a = (a + ip).takeLast(12)
        if (a == f.addrs) return false
        f.addrs = a; return true
    }

    private fun loadIdentity() {
        if (Prefs.linkId.isEmpty()) Prefs.linkId = UUID.randomUUID().toString().replace("-", "")
        id = Prefs.linkId
        priv = try { if (Prefs.linkKeyEnc.isNotEmpty()) unwrap(Prefs.linkKeyEnc) else null } catch (_: Exception) { null }
            ?: LinkCrypto.newPrivateKey().also { Prefs.linkKeyEnc = wrap(it) }
        pub = LinkCrypto.b64(LinkCrypto.publicKey(priv))
        loadFriends()
    }

    // The private key never sits in plain prefs: it's encrypted with an AES key that lives in Android Keystore.
    private fun wrapKey(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey("bolt_link_wrap", null) as? SecretKey)?.let { return it }
        val g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        g.init(KeyGenParameterSpec.Builder("bolt_link_wrap", KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256).build())
        return g.generateKey()
    }

    private fun wrap(raw: ByteArray): String {
        val c = Cipher.getInstance("AES/GCM/NoPadding"); c.init(Cipher.ENCRYPT_MODE, wrapKey())
        return LinkCrypto.b64(c.iv + c.doFinal(raw))
    }

    private fun unwrap(s: String): ByteArray {
        val b = LinkCrypto.unb64(s)
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, wrapKey(), GCMParameterSpec(128, b, 0, 12))
        return c.doFinal(b, 12, b.size - 12)
    }

    // ------------------------------------------------------------ friends
    private fun loadFriends() = synchronized(friendMap) {
        friendMap.clear()
        val o = try { JSONObject(Prefs.linkFriends) } catch (_: Exception) { JSONObject() }
        for (k in o.keys()) {
            val f = o.getJSONObject(k)
            friendMap[k] = Friend(k, f.optString("name", "Bot"), f.optString("host"), f.getString("pub"),
                f.optJSONObject("look") ?: JSONObject(), f.optString("ip"), f.optInt("port", TCP_PORT),
                f.optBoolean("auto_accept"), f.optDouble("added", 0.0), cleanAddrs(f.optJSONArray("addrs")),
                f.optString("nick"), f.optString("theme").takeIf { it in THEMES } ?: "")
        }
    }

    private fun saveFriends() {
        synchronized(friendMap) {
            val o = JSONObject()
            for (f in friendMap.values) o.put(f.id, JSONObject().apply {
                put("name", f.name); put("host", f.host); put("pub", f.pub); put("look", f.look); put("ip", f.ip)
                put("port", f.port); put("auto_accept", f.autoAccept); put("added", f.added)
                put("addrs", JSONArray(f.addrs))
                if (f.nick.isNotEmpty()) put("nick", f.nick)
                if (f.theme.isNotEmpty()) put("theme", f.theme)
            })
            Prefs.linkFriends = o.toString()
        }
        changed()
    }

    fun friends(): List<Friend> = synchronized(friendMap) { friendMap.values.toList() }
    fun friend(fid: String) = synchronized(friendMap) { friendMap[fid] }
    fun isOnline(fid: String) = System.currentTimeMillis() - (online[fid] ?: 0L) < 20_000

    /** Blank (or the same as their bot's name) clears it. */
    fun setNick(fid: String, nick: String) {
        val f = friend(fid) ?: return
        val n = nick.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ").take(40)
        f.nick = if (n.isEmpty() || n == f.name) "" else n
        saveFriends()
    }

    fun display(fid: String) = friend(fid)?.display ?: "a friend"

    fun setAutoAccept(fid: String, on: Boolean) { friend(fid)?.autoAccept = on; saveFriends() }

    fun removeFriend(fid: String) {
        synchronized(friendMap) { friendMap.remove(fid) }
        keys.remove(fid); online.remove(fid); saveFriends()
        DMs.forget(fid)   // their chat history and unread count go with them
    }

    private fun addFriend(o: JSONObject, ip: String, port: Int): Friend {
        val old = friend(o.getString("id"))?.takeIf { it.pub == o.getString("pub") }     // same device: keep what you set for it
        val f = Friend(o.getString("id"), o.optString("name", "Bot").take(40), o.optString("host").take(60), o.getString("pub"),
            cleanLook(o.opt("look")) ?: JSONObject(), ip, port, old?.autoAccept ?: false, System.currentTimeMillis() / 1000.0, nick = old?.nick ?: "",
            theme = o.optString("theme").takeIf { it in THEMES } ?: "")
        mergeAddrs(f, cleanAddrs(o.optJSONArray("addrs")), ip)
        synchronized(friendMap) { friendMap[f.id] = f }
        keys.remove(f.id)
        online[f.id] = System.currentTimeMillis()
        saveFriends()
        return f
    }

    private fun keyFor(fid: String): ByteArray {
        val f = friend(fid) ?: throw LinkError("not a friend")
        return keys.getOrPut(fid) { LinkCrypto.friendKey(priv, LinkCrypto.unb64(f.pub), id, fid) }
    }

    private fun changed() = watchers.forEach { try { it() } catch (_: Exception) {} }

    // ------------------------------------------------------------ start / stop
    @Synchronized fun start(ctx: Context) {
        if (running) return
        app = ctx.applicationContext
        Prefs.init(app)
        DMs.init(app)
        loadIdentity()
        running = true
        try {
            mlock = (app.getSystemService(Context.WIFI_SERVICE) as WifiManager).createMulticastLock("bolt-link").apply {
                setReferenceCounted(false); acquire()
            }
        } catch (_: Exception) {}
        Thread({ serve() }, "bolt-link-http").start()
        Thread({ udpListen() }, "bolt-link-udp").start()
        Thread({ beaconLoop() }, "bolt-link-beacon").start()
    }

    @Synchronized fun stop() {
        running = false
        try { server?.close() } catch (_: Exception) {}
        try { udp?.close() } catch (_: Exception) {}
        try { mlock?.release() } catch (_: Exception) {}
        server = null; udp = null; mlock = null
        waits.values.forEach { it.latch.countDown() }
    }

    /** This phone's IPv4 addresses (to type into the PC's "add by IP"). */
    fun myIps(): List<String> = try {
        NetworkInterface.getNetworkInterfaces().toList().filter { it.isUp && !it.isLoopback }
            .flatMap { it.interfaceAddresses }.mapNotNull { (it.address as? Inet4Address)?.hostAddress }
            .filter { !it.startsWith("169.254.") && !it.startsWith("127.") }.distinct().take(12)
    } catch (_: Exception) { emptyList() }

    // ------------------------------------------------------------ discovery
    private fun broadcastAddresses(): Set<String> {
        val out = mutableSetOf("255.255.255.255")
        try {
            for (ni in NetworkInterface.getNetworkInterfaces()) {
                if (!ni.isUp || ni.isLoopback) continue
                for (a in ni.interfaceAddresses) {
                    val b = a.broadcast ?: continue
                    if (a.address is Inet4Address && a.networkPrefixLength < 31) b.hostAddress?.let { out.add(it) }
                }
            }
        } catch (_: Exception) {}
        return out
    }

    private fun beaconLoop() {
        val s = try { DatagramSocket().apply { broadcast = true } } catch (_: Exception) { return }
        while (running) {
            if (Prefs.linkEnabled) {
                val msg = JSONObject().apply {
                    put("bolt", 1); put("id", id); put("name", name); put("host", host); put("port", MY_PORT)
                }.toString().toByteArray()
                // Friends' known addresses too, so "online" works over Tailscale/VPN where broadcasts don't reach.
                val targets = broadcastAddresses() + friends().flatMap { it.addrs + it.ip }.filter { it.isNotEmpty() }
                for (addr in targets) try {
                    s.send(DatagramPacket(msg, msg.size, InetAddress.getByName(addr), UDP_PORT))
                } catch (_: Exception) {}
            }
            val now = System.currentTimeMillis()
            val gone = nearby.filterValues { now - it.seen > 20_000 }.keys
            gone.forEach { nearby.remove(it) }
            changed()                                   // also refreshes the online dots
            try { Thread.sleep(5000) } catch (_: InterruptedException) {}
        }
        s.close()
    }

    private fun udpListen() {
        val s = try {
            DatagramSocket(null).apply { reuseAddress = true; broadcast = true; bind(InetSocketAddress(UDP_PORT)); soTimeout = 1000 }
        } catch (e: Exception) { return }
        udp = s
        val buf = ByteArray(2048)
        while (running) {
            val p = DatagramPacket(buf, buf.size)
            try { s.receive(p) } catch (_: SocketTimeoutException) { continue } catch (_: Exception) { if (!running) break else continue }
            val b = try { JSONObject(String(p.data, 0, p.length)) } catch (_: Exception) { continue }
            val bid = b.optString("id")
            if (b.optInt("bolt") != 1 || bid.isEmpty() || bid == id) continue
            val ip = p.address.hostAddress ?: continue
            val port = b.optInt("port", TCP_PORT)
            val isNew = !nearby.containsKey(bid)
            nearby[bid] = Near(bid, b.optString("name", "Bot").take(40), b.optString("host").take(60), ip, port, System.currentTimeMillis())
            friend(bid)?.let { f ->
                online[bid] = System.currentTimeMillis()
                val newName = b.optString("name").take(40)
                val moved = f.ip != ip || f.port != port || (newName.isNotEmpty() && newName != f.name)
                f.ip = ip; f.port = port
                if (newName.isNotEmpty()) f.name = newName
                if (mergeAddrs(f, f.addrs, ip) || moved) saveFriends()
            }
            if (isNew) changed()
        }
        try { s.close() } catch (_: Exception) {}
    }

    // ------------------------------------------------------------ tiny HTTP server
    private class Req(val path: String, val headers: Map<String, String>, val input: DataInputStream, val ip: String) {
        val length get() = headers["content-length"]?.toLongOrNull() ?: 0L
    }

    private fun serve() {
        val ss = try { ServerSocket().apply { reuseAddress = true; bind(InetSocketAddress(MY_PORT)) } } catch (e: Exception) { return }
        server = ss
        while (running) {
            val sock = try { ss.accept() } catch (_: Exception) { if (!running) break else continue }
            Thread({ handleConn(sock) }, "bolt-link-conn").start()
        }
    }

    private fun readLine(ins: InputStream): String {
        val b = ByteArrayOutputStream()
        while (true) {
            val c = ins.read()
            if (c < 0 || c == '\n'.code) break
            if (c != '\r'.code) b.write(c)
            if (b.size() > 8192) throw LinkError("header too long")
        }
        return b.toString("UTF-8")
    }

    private fun reply(sock: Socket, code: Int, body: ByteArray, json: Boolean) {
        val reason = mapOf(200 to "OK", 400 to "Bad Request", 403 to "Forbidden", 404 to "Not Found", 429 to "Too Many Requests")[code] ?: "Error"
        val head = "HTTP/1.1 $code $reason\r\nContent-Length: ${body.size}\r\nContent-Type: " +
                (if (json) "application/json" else "application/octet-stream") + "\r\nConnection: close\r\n\r\n"
        val out = sock.getOutputStream()
        out.write(head.toByteArray()); out.write(body); out.flush()
    }

    private fun replyJson(sock: Socket, code: Int, o: JSONObject) = reply(sock, code, o.toString().toByteArray(), true)
    private fun replyErr(sock: Socket, code: Int, msg: String) = replyJson(sock, code, JSONObject().put("error", msg))

    private fun handleConn(sock: Socket) {
        try {
            sock.soTimeout = 130_000
            val ins = DataInputStream(BufferedInputStream(sock.getInputStream(), 65536))
            val line = readLine(ins).split(" ")
            val headers = HashMap<String, String>()
            while (true) {
                val h = readLine(ins)
                if (h.isEmpty()) break
                val i = h.indexOf(':')
                if (i > 0) headers[h.substring(0, i).trim().lowercase()] = h.substring(i + 1).trim()
            }
            if (line.size < 2 || line[0] != "POST") return replyErr(sock, 404, "unknown")
            val req = Req(line[1], headers, ins, sock.inetAddress.hostAddress ?: "")
            try { route(sock, req) } catch (e: Exception) { try { replyErr(sock, 400, e.message ?: "error") } catch (_: Exception) {} }
        } catch (_: Exception) {
        } finally {
            try { sock.close() } catch (_: Exception) {}
        }
    }

    private fun body(r: Req, limit: Long = 1L shl 20): ByteArray {
        if (r.length > limit) throw LinkError("too big")
        return ByteArray(r.length.toInt()).also { r.input.readFully(it) }
    }

    private fun fresh(o: JSONObject) {
        val now = System.currentTimeMillis()
        seenNonces.entries.removeIf { now - it.value > 300_000 }
        val n = o.optString("n")
        if (Math.abs(now / 1000.0 - o.optDouble("ts", 0.0)) > 120 || n.isEmpty() || seenNonces.putIfAbsent(n, now) != null)
            throw LinkError("stale or replayed request")
    }

    private fun route(sock: Socket, r: Req) {
        if (r.path == "/hi") { body(r, 4096); return replyJson(sock, 200, me(withLook = false)) }
        if (r.path == "/pair") return srvPair(sock, r)
        val fid = r.headers["x-bolt-id"] ?: ""
        val f = friend(fid) ?: return replyErr(sock, 403, "not friends")
        val key = keyFor(fid)
        online[fid] = System.currentTimeMillis()
        if (f.ip != r.ip) { f.ip = r.ip; saveFriends() }
        if (r.path.startsWith("/upload/")) return srvUpload(sock, r, fid, key)
        val o = JSONObject(String(LinkCrypto.open(key, body(r, if (r.path == "/sync") 8L shl 20 else 1L shl 20), r.path.toByteArray())))
        fresh(o)
        val moved = o.has("addrs") && mergeAddrs(f, cleanAddrs(o.optJSONArray("addrs")), r.ip)
        if (updateLook(f, o) or moved) saveFriends()
        when (r.path) {
            "/hello" -> {
                listener?.onMessage(f.id, f.display, o.optString("text", "Hi!").take(1000))
                reply(sock, 200, LinkCrypto.seal(key, JSONObject().put("ok", true).toString().toByteArray(), r.path.toByteArray()), false)
            }
            "/offer" -> srvOffer(sock, f, key, o)
            "/sync" -> {                                  // this phone is the host, and your PC asks (Sync.serve)
                val ans = Sync.serve(f.id, o)
                if (ans.has("error")) replyErr(sock, if (ans.optString("error") == "sharing is off") 403 else 400, ans.optString("error"))
                else reply(sock, 200, LinkCrypto.seal(key, ans.toString().toByteArray(), r.path.toByteArray()), false)
            }
            else -> replyErr(sock, 404, "unknown")
        }
    }

    private fun waitFor(token: String, secs: Long): Boolean? {
        val w = waits[token] ?: return null
        w.latch.await(secs, TimeUnit.SECONDS)
        waits.remove(token)
        return w.answer
    }

    /** Answer a pairing request or a file offer (true = yes). */
    fun decide(token: String, answer: Boolean) {
        waits[token]?.let { it.answer = answer; it.latch.countDown() }
    }

    private fun srvPair(sock: Socket, r: Req) {
        val req = JSONObject(String(body(r, 64 shl 10)))
        if (pairBusy || req.optString("pub").isEmpty() || req.optString("id") == id) return replyErr(sock, 429, "busy")
        if (!Prefs.linkEnabled) return replyErr(sock, 403, "this bot isn't accepting friends")
        pairBusy = true
        try {
            val token = LinkCrypto.randomHex(8)
            waits[token] = Wait()
            listener?.onPairRequest(PairReq(token, req.getString("id"), req.optString("name", "Bot").take(40),
                req.optString("host").take(60), r.ip, LinkCrypto.pairCode(req.getString("pub"), pub)))
            if (waitFor(token, 90) != true) return replyErr(sock, 403, "declined")
            addFriend(req, r.ip, req.optInt("port", TCP_PORT))
            replyJson(sock, 200, me().put("ok", true))
        } finally { pairBusy = false }
    }

    fun safeName(n: String): String {
        var name = n.replace('\\', '/').substringAfterLast('/')
        name = name.replace(Regex("[<>:\"/\\\\|?*\\x00-\\x1f]"), "_").trim(' ', '.').ifEmpty { "file" }
        val dot = name.lastIndexOf('.')
        val stem = if (dot > 0) name.substring(0, dot) else name
        val ext = if (dot > 0) name.substring(dot) else ""
        return (stem.take(120) + ext.take(20)).ifEmpty { "file" }
    }

    private fun ext(n: String) = n.lastIndexOf('.').let { if (it >= 0) n.substring(it).lowercase() else "" }

    private fun freeBytes(): Long = try { StatFs(Environment.getExternalStorageDirectory().path).availableBytes } catch (_: Exception) { Long.MAX_VALUE }

    private fun srvOffer(sock: Socket, f: Friend, key: ByteArray, o: JSONObject) {
        val arr = o.optJSONArray("files") ?: JSONArray()
        val files = (0 until minOf(arr.length(), 50)).map {
            val x = arr.getJSONObject(it); FileInfo(safeName(x.optString("name", "file")), maxOf(0L, x.optLong("size", 0)))
        }
        val total = files.sumOf { it.size }
        val risky = files.map { it.name }.filter { ext(it) in RISKY }
        val token = LinkCrypto.randomHex(12)
        val reason = when {
            files.isEmpty() -> "no files"
            total > MAX_GB * (1L shl 30) -> "too big (limit ${MAX_GB.toInt()} GB)"
            freeBytes() < total + (500L shl 20) -> "not enough space on the phone"
            else -> null
        }
        val auto = f.autoAccept && risky.isEmpty() && reason == null
        val sealOffer = { j: JSONObject -> reply(sock, 200, LinkCrypto.seal(key, j.toString().toByteArray(), "/offer".toByteArray()), false) }
        if (reason != null) {
            listener?.onOffer(Offer(token, f.id, f.display, files, total, risky, false, reason))
            return sealOffer(JSONObject().put("accept", false).put("reason", reason))
        }
        if (!auto) waits[token] = Wait()
        listener?.onOffer(Offer(token, f.id, f.display, files, total, risky, auto, null))
        val ok: Boolean? = if (auto) true else waitFor(token, 120)
        if (ok == true) uploads[token] = Upload(f.id, files, safeName(f.name + if (f.host.isNotEmpty()) " (${f.host})" else ""))
        sealOffer(JSONObject().put("accept", ok == true).put("token", if (ok == true) token else JSONObject.NULL)
            .put("reason", if (ok == true) JSONObject.NULL else if (ok == false) "declined" else "no answer"))
    }

    private fun srvUpload(sock: Socket, r: Req, fid: String, key: ByteArray) {
        val parts = r.path.split("/")
        if (parts.size != 4) return replyErr(sock, 404, "no such transfer")
        val token = parts[2]
        val up = uploads[token]
        if (up == null || up.fid != fid) return replyErr(sock, 404, "no such transfer")
        val i = parts[3].toIntOrNull() ?: return replyErr(sock, 404, "no such transfer")
        val meta = up.files.getOrNull(i) ?: return replyErr(sock, 404, "no such transfer")
        val (uri, out) = Inbox.create(app, up.folder, meta.name)
        var remaining = r.length
        var got = 0L; var n = 0
        try {
            out.use {
                while (remaining > 0) {
                    val ln = r.input.readInt()
                    if (ln < 28 || ln > CHUNK + 64) throw LinkError("bad frame")
                    val frame = ByteArray(ln); r.input.readFully(frame)
                    remaining -= 4 + ln
                    val final = remaining <= 0
                    val data = LinkCrypto.open(key, frame, "$token|$i|$n|${if (final) 1 else 0}".toByteArray())
                    it.write(data)
                    got += data.size; n++
                    if (got > meta.size) throw LinkError("more data than offered")
                    up.bytes += data.size
                    val now = System.currentTimeMillis()
                    if (now - lastProgress > 300) { lastProgress = now; listener?.onProgress(token, minOf(1f, up.bytes.toFloat() / up.total)) }
                }
            }
            if (got != meta.size) throw LinkError("file was cut short")
            Inbox.publish(app, uri)
        } catch (e: Exception) {
            Inbox.discard(app, uri)
            uploads.remove(token)
            listener?.onReceiveFailed(token, e.message ?: "failed")
            return replyErr(sock, 400, e.message ?: "failed")
        }
        up.uris.add(uri); up.names.add(meta.name)
        reply(sock, 200, LinkCrypto.seal(key, JSONObject().put("ok", true).toString().toByteArray(), r.path.toByteArray()), false)
        if (up.uris.size == up.files.size) {
            uploads.remove(token)
            listener?.onReceived(Received(token, fid, display(fid), up.uris.toList(), up.names.toList()))
        }
    }

    // ------------------------------------------------------------ client side
    /** Where to reach a friend: where we last heard their beacon, else try every address they've told us about
     *  (LAN, Tailscale/VPN, ...) at once and use the first one, in order, that answers. */
    private fun addr(fid: String): Pair<String, Int> {
        nearby[fid]?.let { if (System.currentTimeMillis() - it.seen < 20_000) return it.ip to it.port }
        val f = friend(fid) ?: throw LinkError("not a friend")
        val cands = (listOf(f.ip) + f.addrs).filter { it.isNotEmpty() }.distinct()
        if (cands.isEmpty()) throw LinkError("I don't know where ${f.display} is")
        val res = arrayOfNulls<Boolean>(cands.size)
        val lock = Object()
        cands.forEachIndexed { i, ip ->
            Thread({
                val ok = try { Socket().use { it.connect(InetSocketAddress(ip, f.port), 2500) }; true } catch (_: Exception) { false }
                synchronized(lock) { res[i] = ok; lock.notifyAll() }
            }, "bolt-link-probe").start()
        }
        val end = System.currentTimeMillis() + 2800
        synchronized(lock) {
            while (true) {
                // best = the first in order that answered, once every one before it has failed
                for (i in cands.indices) {
                    if (res[i] == true) return cands[i] to f.port
                    if (res[i] == null) break
                }
                val left = end - System.currentTimeMillis()
                if (left <= 0 || res.all { it == false }) break
                lock.wait(left)
            }
            res.indexOfFirst { it == true }.takeIf { it >= 0 }?.let { return cands[it] to f.port }
        }
        throw LinkError("Couldn't reach ${f.display}. Is their bot running, and are you on the same network or VPN?")
    }

    private fun open(ip: String, port: Int, path: String, timeoutSec: Int): HttpURLConnection {
        val host = if (ip.contains(':')) "[$ip]" else ip
        return (URL("http://$host:$port$path").openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"; doOutput = true; useCaches = false
            connectTimeout = 8000; readTimeout = timeoutSec * 1000
            setRequestProperty("Connection", "close")
        }
    }

    private fun finish(c: HttpURLConnection): ByteArray {
        val code = c.responseCode
        val data = (if (code >= 400) c.errorStream else c.inputStream)?.use { it.readBytes() } ?: ByteArray(0)
        c.disconnect()
        if (code != 200) {
            val msg = try { JSONObject(String(data)).optString("error", code.toString()) } catch (_: Exception) { code.toString() }
            throw LinkError(msg)
        }
        return data
    }

    private fun post(ip: String, port: Int, path: String, body: ByteArray, headers: Map<String, String> = emptyMap(), timeoutSec: Int = 150): ByteArray {
        val c = open(ip, port, path, timeoutSec)
        headers.forEach { (k, v) -> c.setRequestProperty(k, v) }
        c.setFixedLengthStreamingMode(body.size)
        c.outputStream.use { it.write(body) }
        return finish(c)
    }

    private fun call(fid: String, path: String, obj: JSONObject, timeoutSec: Int = 150, at: Pair<String, Int>? = null): JSONObject {
        val key = keyFor(fid)
        val (ip, port) = at ?: addr(fid)
        obj.put("ts", System.currentTimeMillis() / 1000.0).put("n", LinkCrypto.randomHex(8)).put("addrs", JSONArray(myIps()))
            .put("look", JSONObject(Prefs.look - "art")).put("theme", Theme.name())       // so they see our current buddy and portal
        val raw = post(ip, port, path, LinkCrypto.seal(key, obj.toString().toByteArray(), path.toByteArray()), mapOf("X-Bolt-Id" to id), timeoutSec)
        online[fid] = System.currentTimeMillis()
        return JSONObject(String(LinkCrypto.open(key, raw, path.toByteArray())))
    }

    /** Ask another bot to be friends. Blocking: run off the main thread. onCode(code, theirName) fires once the code is known. */
    fun requestPair(ip: String, port: Int = TCP_PORT, onCode: (String, String) -> Unit): Triple<Boolean, String, Friend?> {
        return try {
            val hi = JSONObject(String(post(ip, port, "/hi", "{}".toByteArray(), timeoutSec = 8)))
            if (hi.optString("pub").isEmpty() || hi.optString("id") == id) throw LinkError("that isn't another bot")
            friend(hi.getString("id"))?.let { if (it.pub == hi.getString("pub") && stillFriends(it.id)) return Triple(true, "You're already friends with ${it.display}.", it) }
            onCode(LinkCrypto.pairCode(pub, hi.getString("pub")), hi.optString("name", "Bot"))
            val them = JSONObject(String(post(ip, port, "/pair", me().toString().toByteArray(), timeoutSec = 100)))
            if (them.optString("pub") != hi.getString("pub") || them.optString("id") != hi.getString("id"))
                throw LinkError("the other bot's key changed mid-pairing. Not safe, stopping")
            val f = addFriend(them, ip, them.optInt("port", port))
            Triple(true, "You're now friends with ${f.name}!", f)
        } catch (e: Exception) {
            var msg = e.message ?: e.javaClass.simpleName
            if ("declined" in msg) msg = "They said no (or didn't answer in time)."
            else if (e is java.net.ConnectException || e is SocketTimeoutException || "refused" in msg.lowercase() || "timed out" in msg.lowercase())
                msg = "Couldn't reach that bot. Is it running, on the same Wi-Fi, and allowed through the PC's firewall?"
            Triple(false, msg, null)
        }
    }

    /** Does the pairing really work, or does the other side have an old key for us (or none)? */
    private fun stillFriends(fid: String) = try { call(fid, "/ping", JSONObject(), 8); true } catch (e: LinkError) { e.message == "unknown" } catch (_: Exception) { false }

    fun sayHello(fid: String, text: String = "Hi!") = call(fid, "/hello", JSONObject().put("text", text), 10)

    /** Blocking. Compare notes with the bot on your own PC (see Sync). */
    fun sync(fid: String, req: JSONObject) = call(fid, "/sync", req, 25)

    /** Blocking. Ask the bot on your own PC for something: a skill's answer, or files to pick from (the PC's asking.py). */
    fun ask(fid: String, text: String) = call(fid, "/ask", JSONObject().put("text", text), 25)

    /** Blocking. Plugins on your PC that are ticked for phones (see Plugins.kt, and the PC's asking.py). */
    fun plugin(fid: String, req: JSONObject) = call(fid, "/plugin", req, 30)

    /** Blocking. What a PC will start for this phone: {ok, routines, shortcuts, apps}. */
    fun pcMenu(fid: String) = call(fid, "/run", JSONObject().put("list", true), 15)

    /** Blocking. Have a PC run its own routines, or open its shortcuts and apps. Only names are sent. */
    fun pcRun(fid: String, id: String, name: String, why: String, steps: List<Step>) = call(fid, "/run", JSONObject().put("id", id).put("name", name).put("why", why)
        .put("do", JSONArray(steps.map { JSONObject().put("k", it.p).put("n", it.v) })), 15)

    /** Blocking. Get a file the PC found (one of ask()'s tokens) into Downloads/Bolt Inbox. Throws LinkError if it can't. */
    fun fetch(fid: String, token: String, fileName: String, size: Long) {
        val f = friend(fid) ?: throw LinkError("not a friend")
        if (freeBytes() < size + (500L shl 20)) throw LinkError("There's not enough space on the phone.")
        val key = keyFor(fid)
        val (ip, port) = addr(fid)
        val o = JSONObject().put("token", token).put("ts", System.currentTimeMillis() / 1000.0).put("n", LinkCrypto.randomHex(8))
        val body = LinkCrypto.seal(key, o.toString().toByteArray(), "/fetch".toByteArray())
        val c = open(ip, port, "/fetch", 60)
        c.setRequestProperty("X-Bolt-Id", id)
        c.setFixedLengthStreamingMode(body.size)
        c.outputStream.use { it.write(body) }
        if (c.responseCode != 200) finish(c)                       // throws with the PC's reason
        val name = safeName(fileName)
        val l = listener
        l?.onOffer(Offer(token, fid, f.display, listOf(FileInfo(name, size)), size, emptyList(), true, null))
        val (uri, out) = Inbox.create(app, safeName(f.name + if (f.host.isNotEmpty()) " (${f.host})" else ""), name)
        try {
            out.use { o2 -> DataInputStream(BufferedInputStream(c.inputStream, 65536)).use { readFrames(it, key, token, size, o2) { p -> l?.onProgress(token, p) } } }
            Inbox.publish(app, uri)
        } catch (e: Exception) {
            Inbox.discard(app, uri)
            l?.onReceiveFailed(token, "It was cut off. Ask for it again.")
            throw LinkError("That got cut off. Ask for it again.")
        } finally { c.disconnect() }
        l?.onReceived(Received(token, fid, f.display, listOf(uri), listOf(name)))
    }

    /** The sealed frames of a fetched file. Anything missing, extra, reordered or tampered with throws. */
    fun readFrames(ins: DataInputStream, key: ByteArray, token: String, size: Long, out: OutputStream, progress: (Float) -> Unit = {}) {
        val count = maxOf(1L, (size + CHUNK - 1) / CHUNK)
        var got = 0L
        var last = 0L
        for (n in 0 until count) {
            val ln = ins.readInt()
            if (ln < 28 || ln > CHUNK + 64) throw LinkError("bad frame")
            val frame = ByteArray(ln); ins.readFully(frame)
            val data = LinkCrypto.open(key, frame, "fetch|$token|$n|${if (n == count - 1) 1 else 0}".toByteArray())
            got += data.size
            if (got > size) throw LinkError("more data than expected")
            out.write(data)
            val now = System.currentTimeMillis()
            if (now - last > 300) { last = now; progress(minOf(1f, got.toFloat() / maxOf(1L, size))) }
        }
        if (got != size) throw LinkError("file was cut short")
    }

    /** Blocking. Reports progress through listener.onSendStatus(job, fid, state, fraction, message). */
    fun sendFiles(fid: String, items: List<SendItem>, job: String) {
        val l = listener
        val fname = friend(fid)?.display ?: "your friend"
        try {
            val files = JSONArray()
            items.forEach { files.put(JSONObject().put("name", it.name).put("size", it.size)) }
            l?.onSendStatus(job, fid, "waiting", 0f, "Waiting for $fname to accept…")
            val where = addr(fid)
            val ans = call(fid, "/offer", JSONObject().put("files", files), 150, where)
            if (!ans.optBoolean("accept")) {
                return l?.onSendStatus(job, fid, "declined", 0f, ans.optString("reason").takeIf { it.isNotEmpty() && it != "null" } ?: "declined") ?: Unit
            }
            val token = ans.getString("token")
            val key = keyFor(fid)
            val (ip, port) = where
            val total = maxOf(1L, items.sumOf { it.size })
            var sent = 0L; var lastUi = 0L
            items.forEachIndexed { i, item ->
                val nchunks = maxOf(1L, (item.size + CHUNK - 1) / CHUNK)
                val length = item.size + nchunks * (4 + 12 + 16)
                val path = "/upload/$token/$i"
                val c = open(ip, port, path, 120)
                c.setRequestProperty("X-Bolt-Id", id)
                c.setFixedLengthStreamingMode(length)
                c.outputStream.use { out ->
                    item.open().use { src ->
                        val buf = ByteArray(CHUNK)
                        for (n in 0 until nchunks) {
                            var got = 0
                            while (got < CHUNK) { val k = src.read(buf, got, CHUNK - got); if (k < 0) break; got += k }
                            val expect = minOf(CHUNK.toLong(), item.size - n * CHUNK).toInt()
                            if (got != expect) throw LinkError("${item.name} changed while sending")
                            val frame = LinkCrypto.seal(key, buf.copyOf(got), "$token|$i|$n|${if (n == nchunks - 1) 1 else 0}".toByteArray())
                            out.write(byteArrayOf((frame.size ushr 24).toByte(), (frame.size ushr 16).toByte(), (frame.size ushr 8).toByte(), frame.size.toByte()))
                            out.write(frame)
                            sent += got
                            val now = System.currentTimeMillis()
                            if (now - lastUi > 300) { lastUi = now; l?.onSendStatus(job, fid, "sending", sent.toFloat() / total, item.name) }
                        }
                    }
                }
                val reply = finish(c)
                LinkCrypto.open(key, reply, path.toByteArray())
            }
            l?.onSendStatus(job, fid, "done", 1f, "Delivered to $fname!")
        } catch (e: Exception) {
            l?.onSendStatus(job, fid, "failed", 0f, e.message ?: e.javaClass.simpleName)
        }
    }
}

/** Received files land in Downloads/Bolt Inbox/<friend>/ (MediaStore, so other apps can open them). */
object Inbox {
    private fun mime(name: String) = MimeTypeMap.getSingleton()
        .getMimeTypeFromExtension(name.substringAfterLast('.', "").lowercase()) ?: "application/octet-stream"

    fun create(ctx: Context, folder: String, name: String): Pair<Uri, OutputStream> {
        if (Build.VERSION.SDK_INT >= 29) {
            val v = ContentValues().apply {
                put(MediaStore.MediaColumns.DISPLAY_NAME, name)
                put(MediaStore.MediaColumns.MIME_TYPE, mime(name))
                put(MediaStore.MediaColumns.RELATIVE_PATH, "${Environment.DIRECTORY_DOWNLOADS}/Bolt Inbox/$folder")
                put(MediaStore.MediaColumns.IS_PENDING, 1)
            }
            val uri = ctx.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v) ?: throw LinkError("can't save to Downloads")
            val out = ctx.contentResolver.openOutputStream(uri) ?: throw LinkError("can't save to Downloads")
            return uri to out
        }
        // Android 8/9: keep it in the app's own Downloads folder (no storage permission needed).
        val dir = File(ctx.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), "Bolt Inbox/$folder").apply { mkdirs() }
        var f = File(dir, name); var k = 2
        while (f.exists()) { f = File(dir, name.substringBeforeLast('.', name) + " ($k)" + name.substring(name.substringBeforeLast('.', name).length)); k++ }
        return Uri.fromFile(f) to FileOutputStream(f)
    }

    fun publish(ctx: Context, uri: Uri) {
        if (Build.VERSION.SDK_INT >= 29 && uri.scheme == "content")
            ctx.contentResolver.update(uri, ContentValues().apply { put(MediaStore.MediaColumns.IS_PENDING, 0) }, null, null)
    }

    fun discard(ctx: Context, uri: Uri) {
        try { if (uri.scheme == "content") ctx.contentResolver.delete(uri, null, null) else uri.path?.let { File(it).delete() } } catch (_: Exception) {}
    }

    fun mimeOf(name: String) = mime(name)
}
