package com.boltbuddy.bolt

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.SeekBar
import android.widget.Spinner
import android.widget.TextView
import android.widget.Toast
import com.google.zxing.integration.android.IntentIntegrator

/** Settings (the gear): scan the PC's QR code, customize, AI server, voice, updates. He's on a little stage on top so you see changes. */
class SettingsActivity : Activity() {
    private lateinit var status: TextView
    private lateinit var assist: TextView
    private lateinit var stage: StageView
    private lateinit var floatBox: CheckBox
    private lateinit var nameEdit: EditText
    private lateinit var urlEdit: EditText
    private lateinit var modelEdit: EditText
    private lateinit var aiResult: TextView
    private val spinners = HashMap<String, Spinner>()
    private val partRows = HashMap<String, View>()
    private var colorKeys = listOf<String>()
    private lateinit var themeSpin: Spinner
    private lateinit var updateBtn: Button
    private val main = Handler(Looper.getMainLooper())

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        Prefs.init(this)
        Voice.init(this)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(4), dp(6), dp(4), dp(30)) }
        val bg = Theme.bg
        fun header(t: String) = col.addView(Ui.section(this, t.replace(Regex("^\\d+\\.\\s*"), ""), 20))
        fun label(t: String, color: String = "#cfd6e4") = TextView(this).apply { text = t; setTextColor(Theme.col(color)); textSize = 14f }
        fun button(t: String, on: () -> Unit) = Button(this).apply { text = t; isAllCaps = false; setOnClickListener { on() } }
        fun edit(v: String, hintText: String) = EditText(this).apply {
            setText(v); hint = hintText; setTextColor(Color.WHITE); setHintTextColor(Theme.muted); setSingleLine()
        }

        stage = StageView(this)
        status = label("", "#8f98a8").apply { gravity = Gravity.CENTER; textSize = 13f }
        col.addView(status)

        updateBtn = button("") { startActivity(Intent(this, UpdateActivity::class.java)) }.apply { tag = "go"; visibility = View.GONE }
        col.addView(updateBtn)

        header("1. Copy your PC setup")
        col.addView(label("On the PC: right-click Bolt → Menu → Friends → Share setup to phone (QR)…  Then scan it here."))
        col.addView(button("📷  Scan setup from PC") { scan() })

        header("2. Where ${Prefs.name} lives")
        col.addView(label("${Prefs.name} lives here in the app and in your notification bar, where your reminders pop up."))
        if (Build.VERSION.SDK_INT >= 33) col.addView(button("Allow reminder notifications") {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 3)
        })
        floatBox = CheckBox(this).apply {
            text = "Also let ${Prefs.name} roam on my screen (over other apps)"; setTextColor(Color.WHITE); isChecked = Prefs.floating
        }
        floatBox.setOnCheckedChangeListener { _, c -> setFloating(c) }
        col.addView(floatBox)

        header("3. Look")
        nameEdit = edit(Prefs.name, "Name")
        col.addView(label("Name")); col.addView(nameEdit)
        val look = Prefs.look
        Robot.PARTS.forEach { (part, options) ->
            val sp = Spinner(this)
            if (part == "color") setColorChoices(sp, look["animal"]!!, look["color"])
            else {
                sp.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, options.values.toList())
                sp.setSelection(options.keys.indexOf(look[part]).coerceAtLeast(0))
            }
            sp.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
                override fun onItemSelected(p: AdapterView<*>?, v: View?, pos: Int, id: Long) {
                    if (part == "animal") animalPicked()
                    BoltService.instance?.let { it.look = currentLook(); stage.invalidate() }
                }
                override fun onNothingSelected(p: AdapterView<*>?) {}
            }
            spinners[part] = sp
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            row.addView(label(if (part == "animal") "Buddy" else part.replaceFirstChar { it.uppercase() }), LinearLayout.LayoutParams(dp(90), ViewGroup.LayoutParams.WRAP_CONTENT))
            row.addView(sp, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            partRows[part] = row
            col.addView(row)
        }
        showParts(look["animal"]!!)
        themeSpin = Spinner(this).apply {
            adapter = ArrayAdapter(this@SettingsActivity, android.R.layout.simple_spinner_dropdown_item, Theme.CHOICES.values.toList())
            setSelection(Theme.CHOICES.keys.indexOf(Prefs.theme).coerceAtLeast(0))
        }
        val themeRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        themeRow.addView(label("Theme"), LinearLayout.LayoutParams(dp(90), ViewGroup.LayoutParams.WRAP_CONTENT))
        themeRow.addView(themeSpin, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        col.addView(themeRow)
        val sizeBar = SeekBar(this).apply { max = 30; progress = ((Prefs.size - 2f) * 10).toInt().coerceIn(0, 30) }
        col.addView(label("Size")); col.addView(sizeBar)
        val lookRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        lookRow.addView(button("🎲 Randomize") {
            val sp = spinners["animal"]!!
            sp.setSelection((0 until sp.count).random())
            animalPicked()
            spinners.forEach { (part, x) -> if (part != "animal") x.setSelection((0 until x.count).random()) }
        })
        lookRow.addView(button("💾 Save look") {
            val oldTheme = Theme.name()
            Prefs.name = nameEdit.text.toString().trim().ifEmpty { "Bolt" }
            Prefs.look = currentLook()
            Prefs.theme = Theme.CHOICES.keys.toList()[themeSpin.selectedItemPosition.coerceAtLeast(0)]
            Prefs.size = 2f + sizeBar.progress / 10f
            Sync.kick()
            BoltService.instance?.reloadLook()
            BoltService.instance?.say("New look! How do I seem?", 4)
            refresh()
            if (Theme.name() != oldTheme) recreate()          // repaint every panel in the new theme
        }.apply { tag = "go" })
        col.addView(lookRow)

        header("4. Brain (AI server)")
        col.addView(label("Your Ollama server. The phone must be on the same Wi-Fi."))
        urlEdit = edit(Prefs.ollamaUrl, "http://192.168.x.x:11434"); col.addView(urlEdit)
        modelEdit = edit(Prefs.ollamaModel, "qwen2.5:3b"); col.addView(modelEdit)
        aiResult = label("", "#8f98a8"); col.addView(aiResult)
        col.addView(button("Save + test connection") {
            Prefs.ollamaUrl = urlEdit.text.toString().trim(); Prefs.ollamaModel = modelEdit.text.toString().trim()
            aiResult.text = "Testing…"
            Thread {
                val msg = try { "✅ Connected. Models: " + Ai.test() } catch (e: Exception) { "❌ Can't reach it: ${e.message}" }
                main.post { aiResult.text = msg }
            }.start()
        })

        header("5. Voice")
        val voiceOn = CheckBox(this).apply { text = "Talk out loud"; setTextColor(Color.WHITE); isChecked = Prefs.voiceOn }
        voiceOn.setOnCheckedChangeListener { _, c -> Prefs.voiceOn = c }
        col.addView(voiceOn)
        val female = CheckBox(this).apply { text = "Female voice (if your phone has one)"; setTextColor(Color.WHITE); isChecked = Prefs.female }
        col.addView(female)
        val pitch = SeekBar(this).apply { max = 20; progress = Prefs.pitch + 10 }
        val rate = SeekBar(this).apply { max = 20; progress = Prefs.rate + 10 }
        val robot = SeekBar(this).apply { max = 100; progress = (Prefs.robot * 100).toInt() }
        col.addView(label("Pitch")); col.addView(pitch); col.addView(label("Speed")); col.addView(rate)
        col.addView(label("Robot effect")); col.addView(robot)
        col.addView(button("🔊  Save + test voice") {
            Prefs.female = female.isChecked; Prefs.pitch = pitch.progress - 10; Prefs.rate = rate.progress - 10
            Prefs.robot = robot.progress / 100f
            Voice.applySettings(); Voice.say(if (Robot.isPet(Prefs.look)) "Hiya! I'm ${Prefs.name}, and this is my voice." else "Beep boop! I'm ${Prefs.name}, and this is my voice.")
        })

        header("6. Hold the side button to talk")
        assist = label("")
        col.addView(assist)
        col.addView(button("🎙  Make ${Prefs.name} my phone's assistant") {
            if (!AssistActivity.openChooser(this)) Toast.makeText(this, "Open the phone's Settings and search for \"digital assistant\".", Toast.LENGTH_LONG).show()
        })
        col.addView(button("Try the voice chat") { startActivity(Intent(this, AssistActivity::class.java)) })

        header("7. Extras")
        col.addView(button("📋  Routines") { startActivity(Intent(this, RoutinesActivity::class.java)) })
        col.addView(button("🧩  Plugins from your PC") { startActivity(Intent(this, PluginsActivity::class.java)) })
        col.addView(button("📡  Nearby signals (Wi-Fi and Bluetooth)") { startActivity(Intent(this, SignalsActivity::class.java)) })
        val tricks = CheckBox(this).apply { text = "Do a random trick every ~15 minutes"; setTextColor(Color.WHITE); isChecked = Prefs.trickMinutes > 0 }
        tricks.setOnCheckedChangeListener { _, c -> Prefs.trickMinutes = if (c) 15 else 0 }
        col.addView(tricks)
        val fxBox = CheckBox(this).apply { text = "Pixel effects (confetti, sparkles, hearts…)"; setTextColor(Color.WHITE); isChecked = Prefs.effects }
        fxBox.setOnCheckedChangeListener { _, c -> Prefs.effects = c; if (c) BoltService.instance?.effect("sparkle") }
        col.addView(fxBox)
        col.addView(TextView(this).apply { text = Fx.CREDIT; textSize = 11f; setTextColor(Theme.muted) })
        val padBox = CheckBox(this).apply { text = "Open the notepad when he makes a note"; setTextColor(Color.WHITE); isChecked = Prefs.notepadPopup }
        padBox.setOnCheckedChangeListener { _, c -> Prefs.notepadPopup = c }
        col.addView(padBox)

        val here = CheckBox(this).apply { text = "Use my location for the weather"; setTextColor(Color.WHITE); isChecked = Prefs.weatherHere && Weather.mayLocate(this@SettingsActivity) }
        here.setOnCheckedChangeListener { _, c ->
            Prefs.weatherHere = c
            if (c && !Weather.mayLocate(this)) requestPermissions(arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION), ChatPanel.REQ_PLACE)
        }
        col.addView(here)
        col.addView(label("Only when you ask, and only roughly where you are (about a kilometre). It goes to Open-Meteo for the forecast and to Android for the town's name, not to your PC.", "#8f98a8"))

        header("8. Updates")
        col.addView(label("${Prefs.name} ${Updater.installed(this)}. Updates come from GitHub, and Android always asks before installing one."))
        val upd = CheckBox(this).apply { text = "Check for updates once a day"; setTextColor(Color.WHITE); isChecked = Prefs.updateCheck }
        upd.setOnCheckedChangeListener { _, c -> Prefs.updateCheck = c }
        col.addView(upd)
        col.addView(button("⬆  Check for updates") { startActivity(Intent(this, UpdateActivity::class.java)) })

        val sc = ScrollView(this).apply { setBackgroundColor(bg); addView(col); isVerticalScrollBarEnabled = false }
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        Ui.screen(this, root)
        root.addView(Ui.header(this, "⚙", "Settings", "${Prefs.name}'s look, name, voice and more").view)
        val frame = android.widget.FrameLayout(this).apply {           // his stage, in a rounded frame like the home screen's
            background = Ui.shape(this@SettingsActivity, Theme.deep, 0, 18)
            outlineProvider = android.view.ViewOutlineProvider.BACKGROUND; clipToOutline = true
            foreground = Ui.shape(this@SettingsActivity, Color.TRANSPARENT, Theme.border, 18)
            addView(stage, android.widget.FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        }
        root.addView(frame, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(170)).apply { topMargin = dp(8) })
        root.addView(sc, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)
        Theme.dress(root)
        if (BoltService.instance == null) BoltService.start(this)
        refresh()
    }

    override fun onStart() { super.onStart(); stage.activate() }
    override fun onStop() { stage.deactivate(); super.onStop() }

    override fun onResume() {
        super.onResume()
        // Came back from the "display over other apps" screen with permission granted? Turn floating on now.
        if (Prefs.floating && Settings.canDrawOverlays(this) && BoltService.instance?.floating == false) BoltService.restart(this)
        if (Prefs.floating && !Settings.canDrawOverlays(this)) { Prefs.floating = false; floatBox.isChecked = false }
        refresh()
    }

    private fun setFloating(on: Boolean) {
        if (on == Prefs.floating) return
        Prefs.floating = on
        if (on && !Settings.canDrawOverlays(this)) {
            Toast.makeText(this, "Allow ${Prefs.name} to display over other apps, then come back.", Toast.LENGTH_LONG).show()
            startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:$packageName")))
            return
        }
        stage.deactivate()
        BoltService.restart(this)
        main.postDelayed({ stage.activate(); refresh() }, 700)
    }

    private fun currentLook(): Map<String, String> {
        val picked = spinners.mapValues { (part, sp) ->
            val keys = if (part == "color") colorKeys else Robot.PARTS[part]!!.keys.toList()
            keys[sp.selectedItemPosition.coerceIn(0, keys.size - 1)]
        }
        // showing the PC's pictures of a buddy this app can't draw (Art.kt): they stay until you pick a different buddy
        return Prefs.look["art"]?.let { Robot.fullLook(picked + ("art" to it)) } ?: picked
    }

    /** The colour list only shows colours for the chosen buddy (robot palettes, or that animal's colours). */
    private fun setColorChoices(sp: Spinner, animal: String, pick: String?) {
        colorKeys = Robot.colorsFor(animal)
        sp.adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, colorKeys.map { Robot.PARTS["color"]!![it]!! })
        sp.setSelection(colorKeys.indexOf(pick).coerceAtLeast(0))
    }

    private fun showParts(animal: String) {
        val keep = Robot.partsFor(animal)
        partRows.forEach { (part, row) -> row.visibility = if (part in keep) View.VISIBLE else View.GONE }
    }

    private fun animalPicked() {
        val animal = Robot.PARTS["animal"]!!.keys.toList()[spinners["animal"]!!.selectedItemPosition.coerceAtLeast(0)]
        val cs = spinners["color"] ?: return
        if (Robot.colorsFor(animal) != colorKeys) setColorChoices(cs, animal, null)
        showParts(animal)
    }

    private fun refresh() {
        assist.text = if (AssistActivity.isDefault(this) == true) "✅ ${Prefs.name} is your phone's assistant. On a Samsung, set Side button → Long press to Digital assistant, then hold it to talk."
            else "Pick Bolt as the phone's digital assistant, and holding the side button opens a voice chat. " +
                "Samsung: tap Digital assistant app → Other apps → Bolt. Then Settings → Advanced features → Side button → Long press → Digital assistant."
        val up = Updater.found?.takeIf { it.version != Prefs.updateSkip }
        updateBtn.visibility = if (up != null) View.VISIBLE else View.GONE
        if (up != null) updateBtn.text = "⬆  Update to ${up.version}"
        status.text = if (Prefs.floating && Settings.canDrawOverlays(this)) "${Prefs.name} is roaming your screen" else "⚙ ${Prefs.name}'s settings"
    }

    private fun scan() {
        IntentIntegrator(this).setDesiredBarcodeFormats(IntentIntegrator.QR_CODE)
            .setPrompt("Point at the QR code on your PC")
            .setBeepEnabled(false).setOrientationLocked(false).initiateScan()
    }

    @Deprecated("old API, fine for this")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        val r = IntentIntegrator.parseActivityResult(req, res, data)
        if (r == null) { super.onActivityResult(req, res, data); return }
        val contents = r.contents ?: return
        try {
            val summary = Prefs.applySetup(contents)
            Toast.makeText(this, summary, Toast.LENGTH_LONG).show()
            recreate()
            BoltService.instance?.reloadLook()
            BoltService.instance?.say("I feel like a whole new ${if (Robot.isPet(Prefs.look)) "me" else "robot"}! Hi, I'm ${Prefs.name}.", 5)
        } catch (e: Exception) {
            Toast.makeText(this, e.message ?: "That isn't a Bolt setup code.", Toast.LENGTH_LONG).show()
        }
    }
}
