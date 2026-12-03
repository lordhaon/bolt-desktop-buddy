package com.boltbuddy.bolt

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** Bring Bolt back after the phone restarts or he's been updated (if he was running). */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED && intent.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        Prefs.init(ctx)
        if (intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) { Updater.cleanOld(ctx); Updater.clearNotification(ctx) }
        try { Routines.schedule(ctx) } catch (_: Exception) {}
        if (Prefs.running) try { BoltService.start(ctx) } catch (_: Exception) {}
    }
}
