package com.boltbuddy.bolt

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream

class AskTest {
    private val key = ByteArray(32) { it.toByte() }
    private fun read(b: ByteArray, size: Long, token: String = "abc") =
        ByteArrayOutputStream().also { BotLink.readFrames(DataInputStream(ByteArrayInputStream(b)), key, token, size, it) }.toByteArray()

    private fun frames(parts: List<ByteArray>, order: List<Int> = parts.indices.toList()) = ByteArrayOutputStream().also { o ->
        val d = DataOutputStream(o)
        for (n in order) {
            val f = LinkCrypto.seal(key, parts[n], "fetch|abc|$n|${if (n == parts.size - 1) 1 else 0}".toByteArray())
            d.writeInt(f.size); d.write(f)
        }
    }.toByteArray()

    @Test fun readsWhatThePcSends() {           // made with Python's cryptography, like botlink.py
        val b = LinkCrypto.unb64("AAAALQABAgMEBQYHCAkKCy9nuneqxaRp4iy3/9mMWD3AVCoc6chl+x4YPuV/FL11/Q==")
        assertEquals("hello from the PC", String(read(b, 17)))
        assertThrows(Exception::class.java) { read(b, 16) }
        assertThrows(Exception::class.java) { read(b, 18) }
        assertThrows(Exception::class.java) { read(b, 17, "other") }
        assertThrows(Exception::class.java) { read(b.copyOf(b.size - 1), 17) }
    }

    @Test fun bigFilesComeInPieces() {
        val parts = listOf(ByteArray(BotLink.CHUNK) { 1 }, ByteArray(BotLink.CHUNK) { 2 }, ByteArray(9) { 3 })
        val size = 2L * BotLink.CHUNK + 9
        val got = read(frames(parts), size)
        assertEquals(size, got.size.toLong()); assertEquals(2, got[BotLink.CHUNK].toInt()); assertEquals(3, got.last().toInt())
        assertThrows(Exception::class.java) { read(frames(parts, listOf(1, 0, 2)), size) }      // swapped
        assertThrows(Exception::class.java) { read(frames(parts, listOf(0, 2)), size) }         // one missing
        assertEquals(0, read(frames(listOf(ByteArray(0))), 0).size)                             // an empty file
    }

    @Test fun endsAVoiceChat() {
        for (t in listOf("Bye", "Goodbye Bolt!", "that's all", "Okay, that’s it, thanks.", "Never mind", "stop listening", "thank you, bye bye", "good night Bolt", "no that's all for now"))
            assertTrue(t, Parse.goodbye(t))
        for (t in listOf("thanks", "what does bye mean", "remind me to stop at the store", "say goodbye to Sam", "stop the timer", "cancel reminder 2", "Bolt", "never mind that, what's the weather"))
            assertFalse(t, Parse.goodbye(t))
    }

    @Test fun soundsLikeAFile() {
        for (t in listOf("find the insurance PDF and send it to me", "Hey Bolt, can you please get my latest screenshot", "send me the last thing I downloaded",
            "send me roof quote.docx", "find roof quote and send it to me", "grab the budget from my pc")) assertTrue(t, Parse.fileAsk(t))
        for (t in listOf("tell me a joke", "send me a joke", "what's the weather", "find me a good restaurant", "remind me to send the file", "take a picture")) assertFalse(t, Parse.fileAsk(t))
    }
}
