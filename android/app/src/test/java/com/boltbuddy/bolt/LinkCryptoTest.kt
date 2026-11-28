package com.boltbuddy.bolt

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test

/** Vectors generated with the PC's botlink.py / Python "cryptography" (fixed keys and nonce). */
class LinkCryptoTest {
    private fun hex(s: String) = ByteArray(s.length / 2) { s.substring(it * 2, it * 2 + 2).toInt(16).toByte() }

    private val privA = LinkCrypto.unb64("AQIDBAUGBwgJCgsMDQ4PEBESExQVFhcYGRobHB0eHyA=")
    private val privB = LinkCrypto.unb64("ZWZnaGlqa2xtbm9wcXJzdHV2d3h5ent8fX5/gIGCg4Q=")
    private val pubA = "B6N8vBQgk8i3VdwbEOhstCY3StFqqFPtC9/AsrhtHHw="
    private val pubB = "VxR2nRFr92Q2rnS8eT0sMK0ZA8WaxSc4BcfiaYtBDDY="

    @Test fun publicKeys() {
        assertEquals(pubA, LinkCrypto.b64(LinkCrypto.publicKey(privA)))
        assertEquals(pubB, LinkCrypto.b64(LinkCrypto.publicKey(privB)))
    }

    @Test fun sharedSecretBothWays() {
        val want = hex("c9ea6a3f79a000b60b076d4afc990b272f3f0b5aaa3f0b8713c209273e363863")
        assertArrayEquals(want, LinkCrypto.x25519(privA, LinkCrypto.unb64(pubB)))
        assertArrayEquals(want, LinkCrypto.x25519(privB, LinkCrypto.unb64(pubA)))
    }

    @Test fun friendKey() {
        val want = hex("6b01f8d3d6c0992f53c6ebff6bb66333d2c9d6d20f0639c88c4cb80334a4dacc")
        assertArrayEquals(want, LinkCrypto.friendKey(privA, LinkCrypto.unb64(pubB), "aaaa1111", "bbbb2222"))
        assertArrayEquals(want, LinkCrypto.friendKey(privB, LinkCrypto.unb64(pubA), "bbbb2222", "aaaa1111"))
    }

    @Test fun sealMatchesPython() {
        val key = hex("6b01f8d3d6c0992f53c6ebff6bb66333d2c9d6d20f0639c88c4cb80334a4dacc")
        val nonce = ByteArray(12) { it.toByte() }
        val want = hex("000102030405060708090a0b212f5648fddd33efbd57de16f6f344d0a376773a9652bf17")
        assertArrayEquals(want, LinkCrypto.seal(key, "{\"hi\":1}".toByteArray(), "/offer".toByteArray(), nonce))
        assertEquals("{\"hi\":1}", String(LinkCrypto.open(key, want, "/offer".toByteArray())))
    }

    @Test fun pairCode() {
        assertEquals("982595", LinkCrypto.pairCode(pubA, pubB))
        assertEquals("982595", LinkCrypto.pairCode(pubB, pubA))
    }
}
