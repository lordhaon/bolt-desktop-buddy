package com.boltbuddy.bolt

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** Bring Bolt back after the phone restarts (if he was running). */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return
        Prefs.init(ctx)
        if (Prefs.running) try { BoltService.start(ctx) } catch (_: Exception) {}
    }
}
