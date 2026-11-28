package com.boltbuddy.bolt

import java.math.BigInteger
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.Mac
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * The crypto for "bot friends", matching the PC's botlink.py exactly:
 * X25519 key agreement, HKDF-SHA256, AES-256-GCM with 12-byte nonces, and the 6-digit pairing code.
 * Pure Kotlin/JVM so it runs on every Android version and can be unit-tested on the PC.
 */
object LinkCrypto {
    private val rng = SecureRandom()

    fun b64(b: ByteArray): String = Base64.getEncoder().encodeToString(b)
    fun unb64(s: String): ByteArray = Base64.getDecoder().decode(s)
    fun randomBytes(n: Int) = ByteArray(n).also { rng.nextBytes(it) }
    fun randomHex(n: Int) = randomBytes(n).joinToString("") { "%02x".format(it) }

    // ------------------------------------------------------------ X25519 (RFC 7748)
    private val P: BigInteger = BigInteger.ONE.shiftLeft(255).subtract(BigInteger.valueOf(19))
    private val A24: BigInteger = BigInteger.valueOf(121665)
    private val BASE = ByteArray(32).also { it[0] = 9 }

    private fun decodeLE(b: ByteArray) = BigInteger(1, b.reversedArray())
    private fun encodeLE(x: BigInteger): ByteArray {
        val be = x.toByteArray()
        val out = ByteArray(32)
        for (i in 0 until minOf(32, be.size)) out[i] = be[be.size - 1 - i]
        return out
    }

    fun x25519(scalar: ByteArray, u: ByteArray): ByteArray {
        require(scalar.size == 32 && u.size == 32)
        val k = scalar.copyOf()
        k[0] = (k[0].toInt() and 248).toByte()
        k[31] = ((k[31].toInt() and 127) or 64).toByte()
        val kInt = decodeLE(k)
        val uu = u.copyOf(); uu[31] = (uu[31].toInt() and 127).toByte()
        val x1 = decodeLE(uu).mod(P)
        var x2 = BigInteger.ONE; var z2 = BigInteger.ZERO
        var x3 = x1; var z3 = BigInteger.ONE
        var swap = 0
        for (t in 254 downTo 0) {
            val kt = if (kInt.testBit(t)) 1 else 0
            swap = swap xor kt
            if (swap == 1) { val a = x2; x2 = x3; x3 = a; val b = z2; z2 = z3; z3 = b }
            swap = kt
            val a = x2.add(z2).mod(P); val aa = a.multiply(a).mod(P)
            val b = x2.subtract(z2).mod(P); val bb = b.multiply(b).mod(P)
            val e = aa.subtract(bb).mod(P)
            val c = x3.add(z3).mod(P); val d = x3.subtract(z3).mod(P)
            val da = d.multiply(a).mod(P); val cb = c.multiply(b).mod(P)
            val s1 = da.add(cb).mod(P); x3 = s1.multiply(s1).mod(P)
            val s2 = da.subtract(cb).mod(P); z3 = x1.multiply(s2.multiply(s2)).mod(P)
            x2 = aa.multiply(bb).mod(P)
            z2 = e.multiply(aa.add(A24.multiply(e))).mod(P)
        }
        if (swap == 1) { x2 = x3; z2 = z3 }
        return encodeLE(x2.multiply(z2.modPow(P.subtract(BigInteger.valueOf(2)), P)).mod(P))
    }

    fun newPrivateKey(): ByteArray = randomBytes(32)
    fun publicKey(priv: ByteArray): ByteArray = x25519(priv, BASE)

    // ------------------------------------------------------------ HKDF-SHA256 (salt None = 32 zero bytes)
    private fun hmac(key: ByteArray, data: ByteArray): ByteArray =
        Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(key, "HmacSHA256")) }.doFinal(data)

    fun hkdf(ikm: ByteArray, info: ByteArray, length: Int = 32): ByteArray {
        val prk = hmac(ByteArray(32), ikm)
        val out = ByteArray(length)
        var t = ByteArray(0); var pos = 0; var i = 1
        while (pos < length) {
            t = hmac(prk, t + info + byteArrayOf(i.toByte()))
            val n = minOf(t.size, length - pos)
            System.arraycopy(t, 0, out, pos, n); pos += n; i++
        }
        return out
    }

    /** The shared AES key for a pair of bots, same as BotLink.key_for() on the PC. */
    fun friendKey(myPriv: ByteArray, friendPub: ByteArray, myId: String, friendId: String): ByteArray {
        val shared = x25519(myPriv, friendPub)
        require(shared.any { it.toInt() != 0 }) { "bad public key" }
        val info = ("bolt-link-v1|" + listOf(myId, friendId).sorted().joinToString("|")).toByteArray()
        return hkdf(shared, info)
    }

    // ------------------------------------------------------------ AES-GCM "sealed" blobs
    fun seal(key: ByteArray, data: ByteArray, aad: ByteArray, nonce: ByteArray = randomBytes(12)): ByteArray {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce))
        c.updateAAD(aad)
        return nonce + c.doFinal(data)
    }

    fun open(key: ByteArray, blob: ByteArray, aad: ByteArray): ByteArray {
        require(blob.size >= 28) { "message too short" }
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, blob, 0, 12))
        c.updateAAD(aad)
        return c.doFinal(blob, 12, blob.size - 12)
    }

    // ------------------------------------------------------------ 6-digit pairing code
    fun pairCode(pubA: String, pubB: String): String {
        val a = unb64(pubA); val b = unb64(pubB)
        val (first, second) = if (compareBytes(a, b) <= 0) a to b else b to a
        val h = MessageDigest.getInstance("SHA-256").digest(first + second)
        val v = ((h[0].toLong() and 0xff) shl 24) or ((h[1].toLong() and 0xff) shl 16) or
                ((h[2].toLong() and 0xff) shl 8) or (h[3].toLong() and 0xff)
        return "%06d".format(v % 1_000_000)
    }

    /** Python's bytes ordering: unsigned, lexicographic. */
    private fun compareBytes(a: ByteArray, b: ByteArray): Int {
        for (i in 0 until minOf(a.size, b.size)) {
            val d = (a[i].toInt() and 0xff) - (b[i].toInt() and 0xff)
            if (d != 0) return d
        }
        return a.size - b.size
    }
}
