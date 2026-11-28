package com.boltbuddy.bolt

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import java.io.File

/**
 * Copies picked / shared files into the app's cache before sending. Shared links can stop working once the
 * share screen closes, and the protocol needs each file's exact size up front.
 */
object SendPrep {
    fun displayName(ctx: Context, uri: Uri): String {
        try {
            ctx.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                if (c.moveToFirst()) c.getString(0)?.let { if (it.isNotBlank()) return it }
            }
        } catch (_: Exception) {}
        return uri.lastPathSegment?.substringAfterLast('/')?.takeIf { it.isNotBlank() } ?: "file"
    }

    /** Blocking. Returns the cache copies (caller hands them to LinkUi.send, which deletes them afterwards). */
    fun copy(ctx: Context, uris: List<Uri>, onProgress: (Int, Int) -> Unit = { _, _ -> }): List<File> {
        val dir = File(ctx.cacheDir, "send/" + System.nanoTime()).apply { mkdirs() }
        val used = HashSet<String>()
        return uris.mapIndexed { i, uri ->
            onProgress(i, uris.size)
            var name = BotLink.safeName(displayName(ctx, uri))
            var k = 2
            val base = name.substringBeforeLast('.', name); val ext = name.removePrefix(base)
            while (!used.add(name.lowercase())) name = "$base ($k)$ext".also { k++ }
            val f = File(dir, name)
            ctx.contentResolver.openInputStream(uri).use { src ->
                requireNotNull(src) { "Can't read $name" }
                f.outputStream().use { src.copyTo(it, 1 shl 16) }
            }
            f
        }
    }
}
