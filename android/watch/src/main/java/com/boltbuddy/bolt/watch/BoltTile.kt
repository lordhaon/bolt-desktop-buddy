package com.boltbuddy.bolt.watch

import androidx.concurrent.futures.CallbackToFutureAdapter
import androidx.wear.protolayout.ActionBuilders
import androidx.wear.protolayout.ColorBuilders.argb
import androidx.wear.protolayout.DimensionBuilders.dp
import androidx.wear.protolayout.DimensionBuilders.sp
import androidx.wear.protolayout.DimensionBuilders.wrap
import androidx.wear.protolayout.LayoutElementBuilders
import androidx.wear.protolayout.ModifiersBuilders
import androidx.wear.protolayout.ResourceBuilders
import androidx.wear.protolayout.TimelineBuilders
import androidx.wear.tiles.RequestBuilders
import androidx.wear.tiles.TileBuilders
import androidx.wear.tiles.TileService
import com.google.common.util.concurrent.ListenableFuture
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** The tile: Bolt's picture, his mood and coins, buttons to talk, feed him or put him to bed, and your next reminder. */
class BoltTile : TileService() {
    private val text = 0xFFE8F2DC.toInt()
    private val muted = 0xFF9DB59A.toInt()
    private val green = 0xFF2F5A35.toInt()
    private val violet = 0xFF6B45C9.toInt()

    override fun onTileRequest(req: RequestBuilders.TileRequest): ListenableFuture<TileBuilders.Tile> {
        when (req.currentState.lastClickableId) {              // a button on the tile was tapped
            "feed" -> Phone.send(this, "/bolt/do", "feed")
            "nap" -> Phone.send(this, "/bolt/do", "nap")
        }
        if (Phone.status(this) == null) Phone.refresh(this)
        return CallbackToFutureAdapter.getFuture { it.set(tile()); "tile" }
    }

    override fun onTileResourcesRequest(req: RequestBuilders.ResourcesRequest): ListenableFuture<ResourceBuilders.Resources> {
        val res = ResourceBuilders.Resources.Builder().setVersion(Phone.version(this).toString())
        Phone.buddyBytes(this)?.let { png ->
            val bmp = Phone.buddy(this)
            res.addIdToImageMapping("bolt", ResourceBuilders.ImageResource.Builder()
                .setInlineResource(ResourceBuilders.InlineImageResource.Builder().setData(png)
                    .setWidthPx(bmp?.width ?: 208).setHeightPx(bmp?.height ?: 272).setFormat(ResourceBuilders.IMAGE_FORMAT_UNDEFINED).build())
                .build())
        }
        return CallbackToFutureAdapter.getFuture { it.set(res.build()); "resources" }
    }

    private fun words(t: String, size: Float, color: Int, bold: Boolean = false) = LayoutElementBuilders.Text.Builder().setText(t)
        .setMaxLines(1)
        .setFontStyle(LayoutElementBuilders.FontStyle.Builder().setSize(sp(size)).setColor(argb(color))
            .setWeight(if (bold) LayoutElementBuilders.FONT_WEIGHT_BOLD else LayoutElementBuilders.FONT_WEIGHT_NORMAL).build())
        .build()

    private fun button(icon: String, click: ModifiersBuilders.Clickable, fill: Int) = LayoutElementBuilders.Box.Builder()
        .setWidth(dp(44f)).setHeight(dp(44f))
        .setModifiers(ModifiersBuilders.Modifiers.Builder()
            .setBackground(ModifiersBuilders.Background.Builder().setColor(argb(fill))
                .setCorner(ModifiersBuilders.Corner.Builder().setRadius(dp(22f)).build()).build())
            .setClickable(click).build())
        .addContent(words(icon, 18f, text))
        .build()

    private fun load(id: String) = ModifiersBuilders.Clickable.Builder().setId(id).setOnClick(ActionBuilders.LoadAction.Builder().build()).build()

    private fun open(talk: Boolean) = ModifiersBuilders.Clickable.Builder().setId(if (talk) "talk" else "open")
        .setOnClick(ActionBuilders.LaunchAction.Builder().setAndroidActivity(
            ActionBuilders.AndroidActivity.Builder().setPackageName(packageName).setClassName(WatchActivity::class.java.name)
                .addKeyToExtraMapping("talk", ActionBuilders.AndroidBooleanExtra.Builder().setValue(talk).build()).build()).build())
        .build()

    private fun gap(h: Float) = LayoutElementBuilders.Spacer.Builder().setHeight(dp(h)).setWidth(dp(6f)).build()

    private fun tile(): TileBuilders.Tile {
        val s = Phone.status(this)
        val col = LayoutElementBuilders.Column.Builder().setWidth(wrap()).setHeight(wrap())
            .setHorizontalAlignment(LayoutElementBuilders.HORIZONTAL_ALIGN_CENTER)
            .setModifiers(ModifiersBuilders.Modifiers.Builder().setClickable(open(false)).build())
        if (Phone.buddyBytes(this) != null)
            col.addContent(LayoutElementBuilders.Image.Builder().setResourceId("bolt").setWidth(dp(52f)).setHeight(dp(68f)).build())
        if (s == null) {
            col.addContent(words("Bolt", 16f, text, bold = true))
            col.addContent(words("Open Bolt on your phone", 12f, muted))
        } else {
            col.addContent(words("${s.optString("name", "Bolt")} · Lv ${s.optInt("level", 1)}", 15f, text, bold = true))
            col.addContent(words("${s.optString("mood")}  🪙 ${s.optInt("coins")}", 12f, muted))
        }
        col.addContent(gap(6f))
        col.addContent(LayoutElementBuilders.Row.Builder()
            .addContent(button("🎙", open(true), violet)).addContent(gap(0f))
            .addContent(button("🍎", load("feed"), green)).addContent(gap(0f))
            .addContent(button(if (s?.optBoolean("napping") == true) "⏰" else "😴", load("nap"), green))
            .build())
        val rem = s?.optJSONArray("reminders")
        if (rem != null && rem.length() > 0) {
            val r = rem.getJSONObject(0)
            val due = r.optLong("due")
            val fmt = if (due - System.currentTimeMillis() < 20 * 3_600_000L) "h:mm a" else "EEE h:mm a"
            col.addContent(gap(4f))
            col.addContent(words("⏰ " + SimpleDateFormat(fmt, Locale.getDefault()).format(Date(due)) + " " + r.optString("text"), 11f, muted))
        }
        val root = LayoutElementBuilders.Box.Builder().setWidth(androidx.wear.protolayout.DimensionBuilders.expand())
            .setHeight(androidx.wear.protolayout.DimensionBuilders.expand())
            .setHorizontalAlignment(LayoutElementBuilders.HORIZONTAL_ALIGN_CENTER)
            .setVerticalAlignment(LayoutElementBuilders.VERTICAL_ALIGN_CENTER)
            .addContent(col.build()).build()
        return TileBuilders.Tile.Builder()
            .setResourcesVersion(Phone.version(this).toString())
            .setFreshnessIntervalMillis(15 * 60_000L)
            .setTileTimeline(TimelineBuilders.Timeline.fromLayoutElement(root))
            .build()
    }
}
