# Bolt Assist: a smart display around Bolt

Bolt Assist turns an Android tablet, an old phone or a wall screen into a smart display built around Bolt. It works
like a View Assist screen, but in Bolt's own style, and it connects to your PC the same way the phone app does.

- **Home:** Bolt on his stage, with a big clock and the date above him. A chip shows whether the PC is online. He idles,
  wanders, talks and plays his effects, just like in the phone app.
- **⏰ Reminders:** your upcoming reminders, plus kitchen timers. Tap 1, 5, 10, 15 or 30 minutes, or say "timer for 12
  minutes". When a timer finishes, it beeps and Bolt tells you.
- **☀ Today:** the weather now, the next 4 days, and what's coming up on your calendar.
- **🏠 Home:** what's playing on the PC, with ⏮ ⏯ ⏭, and buttons for the Home Assistant devices you pick.
- **Chat:** the same chat as the phone app. Type or talk to Bolt; he answers like he does on your phone.

![Bolt Assist on a Galaxy S10 on its side: Today page](screenshots/s10-today.jpg)

| Reminders and timers | Calendar | Home |
| --- | --- | --- |
| ![](screenshots/s10-reminders.jpg) | ![](screenshots/s10-calendar.jpg) | ![](screenshots/s10-home.jpg) |

The pages take turns every 30 s when nobody's touching the screen. The screen stays on, dims from 10 pm to 7 am
after a minute untouched (long-press the clock to turn the dimming off or on), and hides Android's bars.

## How it connects

Nothing new is opened on your PC. Bolt Assist is a second app built from the phone app's code
(`android/`, the `assist` flavor), so it uses the same encrypted bot link:

```
 Bolt Assist (tablet) ──(bot link: paired, encrypted, LAN)──▶ Bolt on your PC
   reminders, look, theme  ◀── sync, like the phone app
   weather, calendar,      ◀── plugin call "dash" every 30 s   plugin: bolt_assist
   music, devices          ──▶ plugin calls "ha" / "media"     (only if you allow them)
```

- **Pairing and sync** are the phone app's: same 6-digit code, same keys, same "This is my own device" sharing. Your
  reminders, his look and his theme arrive the way they do on your phone.
- **Everything else** comes from the `bolt_assist` plugin through the link's plugin calls (`PLUGINS.md`, "On the
  phone"). The PC only answers a device you marked as your own **and** ticked "Let it use my skills" for, and only once
  the plugin is ticked "📱 Also works from my phone".
- **Switching devices and the music buttons are off** until you allow them in the plugin's settings. Even then it can
  only toggle lights, switches, fans, scenes, scripts and media players that are **on your list**. Locks, doors and
  garages are shown but never switched from the display.
- Weather comes from open-meteo, like the Weather skill, and is fetched at most every 10 minutes.

## Set it up

### 1. Add the plugin to Bolt

1. Download `bolt_assist.zip` from the [latest release](https://github.com/lordhaon/bolt-desktop-buddy/releases/latest)
   (or zip the `bolt_assist` folder yourself, so the zip has `bolt_assist/__init__.py` inside).
2. Menu → Skills → **Add a plugin…** and pick the zip.
3. Select *Bolt Assist* on the Skills page and tick **📱 Also works from my phone**.
4. Open **⚙ Settings…** for it:
   - **Weather for:** a city, "city, state" or ZIP. Leave it empty to use the Weather skill's city.
   - **Home Assistant devices on the display:** entity ids, one per line, like `light.kitchen`. Leave it empty for the
     first 8 lights and switches. Needs Bolt connected to Home Assistant (Settings → Connections).
   - **Let the display switch those devices:** off by default.
   - **Let the display play, pause and skip music on this PC:** off by default.

### 2. Install the app

Download `BoltAssist.apk` from the [latest release](https://github.com/lordhaon/bolt-desktop-buddy/releases/latest), copy it to the tablet and open it, allowing "install unknown apps" when asked. Or, with USB debugging on:

```powershell
adb install -r BoltAssist.apk
```

It installs next to the phone app (they're separate apps, `com.boltbuddy.boltassist` and `com.boltbuddy.bolt`), so one
device can have both. The display listens on port 5017 and the phone app on 5007, so they don't get in each other's way.

### 3. Pair it

1. On the display, tap **👥** (Bot friends), pick your PC and accept the code on both sides.
2. On the display, tick **This is my own PC**.
3. On the PC, in Bot friends, select the display and tick **This is my own device** and **Let it use my skills**.

The status chip turns to "● Bolt · PC online" and the pages fill in. Until then each page says what's missing.

### 4. Make it a display (optional)

- Android asks which Home app to use the first time you press Home. Pick **Bolt Assist** and *Always* to have it come
  back after every restart. Switch back any time in Android's Settings → Apps → Default apps → Home app.
- Leave it plugged in. It keeps the screen on while it's open.
- 🐾 opens the full phone app view (pet, games, his room). ⚙ opens the same settings as the phone app, such as voice,
  wake word and his size.

## Plugins for the display

Plugins on your PC can add to the display. They come over the same link, once they're ticked
**📱 Also works from my phone** on the Skills page:

- **Pages:** a tab of their own next to Reminders, Today and Home.
- **Clock faces:** **tap the clock** to go through them. The built-in clock is first, then each plugin's face.
- **Buddies and themes:** a custom buddy shows on the display like on the phone, and so does his theme.

![The analog face and the Countdowns page, with a custom buddy](screenshots/s10-plugins-analog-countdowns.jpg)

![The word clock and the World clocks page](screenshots/s10-plugins-wordclock-worldclocks.jpg)

Four come with it, in [`plugins/`](plugins), and each is a zip on the [latest release](https://github.com/lordhaon/bolt-desktop-buddy/releases/latest)
(or zip a folder yourself, so the zip has `analog_face/__init__.py` inside). Add it with Menu → Skills → **Add a plugin…**:

| plugin | what it is | settings |
| --- | --- | --- |
| `analog_face` | a round clock face with a sweeping second hand | second hand, numbers |
| `word_clock` | tells the time in lit-up words: "it is twenty past seven in the evening" | |
| `countdowns` | days until the dates you pick | one per line: `Halloween = 10-31` (every year) or `Beach trip = 2027-07-04` |
| `world_clocks` | the time in other places, with ☀ or 🌙 | one per line: `Tokyo = Asia/Tokyo` |

They all keep working with the PC off. To write your own, see "On Bolt Assist" in [`PLUGINS.md`](../PLUGINS.md).

## Build it

Both apps are built from `android/`. Set `JAVA_HOME` to Android Studio's `jbr` folder first.

```powershell
cd android; .\gradlew.bat assembleAssistDebug
```

The APK lands in `android/app/build/outputs/apk/assist/debug/app-assist-debug.apk`. `assemblePhoneDebug` builds the
phone app, and `assembleDebug` builds both. The display's code is `android/app/src/assist/`. Everything else is shared
with the phone app, so fixes to pairing, sync, voice or his art reach both apps.

**Updates:** the display looks for `BoltAssist.apk` on the GitHub release, and the phone app for `Bolt.apk`. Attach
both to a release to update both.

## Good to know

- **PC off or asleep:** the chip says "PC away". Bolt, the clock, reminders and timers keep working; weather, calendar,
  music and devices wait for the PC.
- **Timers live on the display**, so they keep running when the PC is off, and they survive restarting the app.
- **What isn't on it:** the PC-only skills (locking the PC, volume, closing apps, scripts) answer "doesn't work from
  here", just as on the phone.
- **Files:** `bolt_assist/` (the PC plugin), `plugins/` (pages and faces for the display) and `../android/app/src/assist/` (the display: `DisplayActivity.kt` and its
  manifest).
- For a View Assist screen you already have, see [`../view_assist/`](../view_assist/README.md) instead. That one is a
  Home Assistant card, not an app.
