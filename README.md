# Taskbar Bot

A little pixel robot that walks along your taskbar, pops alerts, and chats through
Ollama on the media server (or a cloud AI API).

## Install (the easy way)
Run **BoltSetup.exe**. It installs for just you (no admin prompt) into `%LOCALAPPDATA%\Programs\Bolt`,
adds Bolt to the Start menu, and starts him. The first start opens a setup wizard:

1. **Welcome:** what your buddy does.
2. **Your buddy:** animal or robot, colours, name, personality and voice (the same editor as Customize…).
3. **Brain:** Ollama (free; **Find Ollama** searches this PC and your home network and lists its models),
   OpenAI, Claude, or "No AI for now". **Test it** asks the AI a quick question. API keys go into Windows
   Credential Manager, not into `config.json`.
4. **Extras:** listen for "Hey <name>" (downloads ~185 MB of offline speech models, with a progress bar and a
   Skip button), pass on notifications, right-click → Send with <name>, bot friends, start with Windows.
5. **Done:** click Finish and a portal opens above the network icon. Your buddy drops out of it onto the taskbar.

Run the wizard again any time: right-click → **Menu** → Settings → **Setup…** (Bolt restarts to pick up the changes), or the Start
menu's **Bolt setup**. Installed, your settings, reminders, messages and voice models live in `%APPDATA%\Bolt`.
Uninstalling removes the right-click entries and autostart, and asks whether to delete that folder too.

## Updates
Bolt checks this repo's GitHub releases 90 seconds after starting and then every 6 hours. When there's a newer
version he dings and shows a card with what's new: **Update now**, **Later**, or **Skip this one**.
Update now downloads `BoltSetup.exe` (with a progress bar), checks it against GitHub's SHA-256 checksum,
installs it quietly, and the new version drops back in through the portal. Your settings and data are kept.
- Right-click → **Menu** → Settings → **Check for updates** checks right away. When one is waiting, Settings says so, and the full list (Shift+right-click) shows **⬆ Update to x.y.z…**.
- `"update_check": false` in config turns the automatic check off. `skip_version` remembers a skipped version.
- Running from source, the card links to GitHub instead (update with `git pull`).

## Run from source
Double-click **Start Bot.vbs** (no console window), or run `python bot.py` to see errors.
From source everything stays in this folder. `python bot.py --setup` opens the setup wizard.
To start it with Windows, put a shortcut to `Start Bot.vbs` in `shell:startup` (or tick it in the wizard).

## Building the installer
```
.\build.ps1
```
It runs PyInstaller and Inno Setup with the version from `version.py`. That makes `dist\Bolt\` (the app) and `dist\BoltSetup.exe`. The voice models aren't bundled; the wizard
downloads them. `dist\Bolt\Bolt.exe --selftest` writes a check of every bundled library to `%APPDATA%\Bolt\selftest.txt`.

To ship an update: bump `VERSION` in `version.py`, run `.\build.ps1`, and publish a GitHub release tagged
`vX.Y.Z` with `BoltSetup.exe` attached. Start the notes with a `## What's new` section: that's what the update
card shows.

## Using it
- **Move your mouse near him:** he turns to you, smiles and waves, and sometimes says hi.
  He waves at most once every 12 seconds. Set the distance with `wave_radius` (0 = off) and how
  often he speaks with `wave_talk_chance`.
- **Sneaking up on him** sometimes gives him a fright instead (`scare_chance`, default 0.25; at most one scare
  every `scare_cooldown` = 45 seconds):
  - **Laser zap:** he jumps, charges his eye, and fires 1–3 laser shots at the pointer. Each one leaves a glowing,
    smoking burn mark on the screen that cools to a charred scorch and fades after `burn_secs` (14) seconds.
    Animals fire a pink magic beam and leave a sparkly scorch. The marks are click-through.
  - **Fright jump:** "AAH!" and a big leap straight up.
  - **Faint:** goes stiff, keels over with X eyes while his little ghost floats out, then gets back up.
  - Right-click → **Menu** → **Play** → Zap the mouse pointer / Jump scare / Faint does them on demand.
- **Left-click** the bot: open or close the chat. If it's showing an alert, clicking dismisses the alert.
- **Right-click** the bot: the **quick wheel**. Eight choices fan out around him (in an arc above him when he's on the
  taskbar): Chat, Talk, Take a note, Remind me, Focus, Menu, Come here and Tricks (which opens a wheel of tricks).
  Point and click, or press 1–8. Esc goes back or closes it. Take a note opens the notepad on a fresh page. Click him in the middle, or Shift+right-click, for the
  full list (mute, plugin items, Quit). Turn the wheel off in Settings to get the plain list back.
- **The menu window** (wheel → **Menu**): pages grouped into *Every day* (Reminders, Notes, Focus, Habits, Calendar),
  *Do things* (Routines, Shortcuts, Scripts, Clipboard) and *Bolt* (Look and voice, Skills, Play, Friends & phone,
  Settings), plus your plugins' pages. Counts show beside Reminders and Notes. Type in **Find a page or setting**
  (Ctrl+K) to jump to one, like "theme" or "wheel". Settings are switches that save at once, with the theme right there.
- **Drag** the bot to pick it up. When you let go, it falls back onto the taskbar.
  How badly the landing goes depends on the height:
  - **Low:** a little "oof".
  - **Middle of the screen:** it squashes, throws sparks and gets dizzy stars.
  - **Top of the screen:** it bounces, goes flat, its screen cracks and its antenna bends,
    and it limps and smokes for a minute.

  Each drop is a coin flip (`catch_chance`, default 0.5): his rocket boots may fire in time,
  so he brakes mid-air and lands softly instead of crashing.
  Each time it says something about it, either a canned line or one the AI writes, and it
  counts repeat drops. Flick sideways as you let go to throw it. Clicking it while it's
  down gets a complaint. To add your own lines, edit `OUCH`, `OUCH_REPEAT`, `POKE` and `PICKUP` in `bot.py`.
- **The tray icon** (right-click): the full list: Menu…, Chat, Listen now, Come here, Muted and Quit. **Menu…** opens the menu window. (Also `/menu`, or "open your menu".)
- **Chat tabs:** the pop-up chat has a tab for each conversation. **Chat** and **Watch** (what you say on your watch) are
  always there; **+** starts a new one. Each tab is its own conversation for the AI, and it's saved (the newest 80 messages),
  so it's still there after a restart. Double-click a tab to rename it; right-click to clear or close it. `/clear` starts
  the open tab over. With sharing on, your phone has the same tabs. The code: `chats.py`.
- **Memories:** say "remember that my dog is called Max" and he keeps it, and uses it when you chat. "What do you remember
  about me" lists them; "forget my dog" forgets. He also picks up lasting facts on his own after a few messages (the AI
  reads the chat and notes things like the names of your pets or what you like). See, add and delete them in
  **Menu → Memories**, where you can also turn the learning off. With sharing on, your phone knows them too.
- **To-dos that level him up:** tick something off and he earns XP by its size: ⚡ quick +10, 🔧 normal +20, 💪 big +35,
  🏔️ huge +70. Say "add a big to-do: edit the video", "add call the plumber to my to-do list", "I did call the plumber",
  "what's on my to-do list" or "what level am I", or use **Menu → To-dos** (tick the box when it's done). A to-do pays
  once, and only after it's been on the list a couple of minutes, so it's for doing, not typing. A reminder you tick off
  pays +10, and focus sessions and habits pay too. With sharing on, your phone has the same to-dos and XP. The code:
  `todos.py`, and the shared rules in `sync_core.py`.
- Chat commands: `/remind 10m stretch`, `/remind 3:30pm call mom`, `/reminders`,
  `/model qwen2.5:7b`, `/clear`, `/mute`, `/help`.
  Plain English also works, for example:
  - "remind me in 20 minutes to check the oven"
  - "remind me to call mom at 5pm"
  - "set a reminder for half an hour"
  - "remind me tomorrow at 9am about the dentist"
  - "remind me every day at 9am to take my meds" (also "daily at 2pm", "every morning",
    "every night", "every weekday at 8:30am", "every monday at 6pm")

  Repeating reminders come back on their next day after they fire. Type `/reminders` to see a
  numbered list, then `/forget 2` (or `/forget meds`) to delete one.
  If the pop-up sits there while you're away from the PC (no mouse or keyboard) for 30 minutes
  (`reminder_idle_dismiss_minutes`, 0 = never), Bolt puts it away and tells you what it was when you get back.

  When a reminder is due, he flies to your main screen (from any monitor). A reminder card
  pops up there, and he lands on top of it and waves until you click **Done** or **Snooze**
  (`snooze_minutes`, default 10). Then his boots carry him back down to the taskbar. You can drag
  the card around and he rides along on top.
  Reminders are saved in `reminders.json` and survive restarts. If a reminder comes due while
  the bot is closed, he tells you about it as soon as he starts again.
- **Random conversations:** about every 20 minutes the bot hops and blurts out
  something off the wall. Click the bubble to answer and the chat picks up from there.
  To get one right away, type `/random` or choose *Start a random conversation* from the menu.
  To add your own topics or tones, edit `CONVO_SEEDS` and `CONVO_MOODS` in `bot.py`.

## Customizing your bot (robot or cute animal)
To open the editor, right-click the bot and choose **Menu** → **Look and voice**. It shows a live preview that walks,
waves and flies. You can change:
- **Name** and **personality**. The AI uses both.
- **Buddy:** pick what lives on your taskbar. Everything works the same for all of them: chat, voice, reminders, tricks, deliveries and so on.
  - **Robot** (Bolt). Head: Box / Round / Dome · Body: Classic / Barrel / Slim · Legs: Rocket boots / Springs / Mech feet · Antenna: Ball / Twin / Propeller · Color: Sky blue / Cherry red / Toxic lime
  - **Axolotl**, with wiggly gills. Colors: Pink / Wild / Gold / White
  - **Bunny**, with floppy ears and a cotton tail. Colors: Cream / Gray / Cocoa
  - **Frog**, with bulgy eyes and a puffy throat. Colors: Leaf / Blue / Berry

  Animals fly on tiny wings and leave a trail of magic sparkles instead of rocket flames. Animals use magic, not robot gadgets: when you send a file, they cast a sparkly **magic peek** at it (instead of the red laser scan), and a gold star means it's checked. They have magic-themed lines for deliveries and tricks. They eat real popcorn at the movies, juggle bubbles, and get a bandage instead of a cracked screen. They also have their own lines when dropped, dancing or hopping screens, and the AI is told what kind of animal it is. **Surprise me** picks a random buddy and colors.
- **Theme**: *Match buddy* (default), *Tech*, *Enchanted forest*, *Mushroom*, *Ocean* or *Galaxy*. It changes every panel around the buddy: chat box, speech bubble, reminder card, delivery cards, the app menu, right-click menus and the windows (Friends, Skills, Customize…). It also changes the portals. Tech has circuit traces and blinking LEDs, and its portals are glowing gates with chasing lights. The forest has vines, leaves, pine trees, mushrooms and fireflies, and its portals are fairy rings of leaves and sparkles. Mushroom is a village of spotted caps and spores, Ocean a reef with seaweed, shells, fish and bubbles, and Galaxy has stars, planets and a moon. They're on the phone too, and shared if you share the bot. A visiting friend's portal matches *their* buddy, so an axolotl arrives through a fairy ring and a robot through a tech gate.
- **Voice**: David or Zira, pitch, speed and, for the robot only, a robot voice effect. Animals always use a plain voice. **Test voice** lets you hear it before saving.

- **Scout:** a curious explorer bot with one big lens, a dish ear, a backpack and bird legs, in four colors. He peeks in for a closer look, taps his toes when he's happy, and perks his ear up when he's listening. He counts as a robot: lasers, jets, the tech theme and the robot voice. Friends on versions without the Scout see a regular robot. (Drawn in `scout.py`; `kinds.py` lists which buddies are robots.)
- **More robots:** Kettle (a teapot that puffs steam), Gyro (balances on one big wheel), Orbit (a floating orb with a ring and a tiny moon), Crab (stalk eyes and snapping pincers) and Tele (a walking retro TV). Each comes in four colors with its own greetings and personality, and all count as robots. Friends on older versions see a regular robot. (Drawn in `robots.py`.)

**Pixel effects:** confetti when he levels up, a bouncing **!** for reminders, sparkles when you tick one off, a lightning zap
for alerts, a poof when he gets a new look, hearts when you're nice to him and floating Zs when he naps while you're away. Turn
them off in Menu → Settings (or on the phone: Settings → Extras). Plugins can play them too (`ctx.effect`, PLUGINS.md). They
come from [pixelfx](https://github.com/patch-gg/pixelfx) by Patch and Hugo Duprez (MIT): see [THIRD_PARTY.md](THIRD_PARTY.md).

**More buddies as plugins:** [`buddies/`](buddies/) has Cinder (a lava newt), Nimbus (a floating cloud whale) and Wisp (a
lantern ghost). Add one in Menu → Skills → Add a plugin, then pick it in Customize. Each one is a single file you can copy and
redraw: `ROWS` is the picture, one letter per cell, and `PALETTES` are its colours.

**Emberwing** ([`buddies/emberwing`](buddies/emberwing)) is a bigger buddy plugin: an original fire dragon who comes with his own
**Dragonfire theme** (ember panels, a dragon's-lair app menu, fiery portals) and **fire powers**. Say "breathe fire",
"fireball", "fire ring", "fire tornado", "meteor", "power up", "flame pillar" or "fire portal". He's drawn in code with
[pixelfx](https://github.com/patch-gg/pixelfx)'s painter, and his powers are baked from its fire effects. Its README shows how to
redraw him. Zip the folder to add it.

Your choices are saved in `config.json` under `look` (for example `{"animal": "axolotl", "color": "pink"}`). An older look with no `animal` stays a robot.

Friends see your buddy too. A friend's axolotl comes through the portal as an axolotl.

To add robot parts, add them to `PARTS` / `PALETTES` in `bot.py` and draw them in `draw_classic_robot`. To add an animal, give it a shape in `ANIMALS` and colors in `COLORS` in `animals.py`.

### His face and moods

Every buddy has bigger, clearer eyes and shows gentle moods (never anything extreme):
**content** most of the time, **happy** after you wave, chat, play or feed him, **curious** when something new turns up,
**sleepy** late at night or while dozing, **a little sad** when he's missing you (on the phone: hungry or bored) and
**a bit grumpy** for a moment after a crash (on the phone: very hungry). On the PC his mood comes from the time and what's
happening (`feelings.py`); on the phone his food, energy and fun count too (`Feelings.kt`). The faces are drawn in
`faces.py` / `Faces.kt` for the robot and the animals, and in each buddy plugin's own drawing code. Turning off
Settings → Your day → *Moods* keeps the event moods but drops the sleepy-at-night and missing-you ones.

## Talking out loud
Bolt speaks everything he says: bubbles, alerts, drop reactions, conversation starters and chat replies.
His voice is the built-in Windows voice (David or Zira) run through a robot filter, and his mouth moves while he talks.
Each line is ready in about 0.2 s, works offline, and needs no installs.

- To toggle it, use **Talk out loud** in **Menu** → Settings, or type `/voice on` / `/voice off`. **Muted** also silences him.
- To switch voices, type `/voice zira` or `/voice david`. Type `/voice` on its own to list voices.
- Tune it in `config.json` with `voice_pitch`, `voice_rate` and `voice_robot` (0 = normal, 1 = full tin can).
  To stop him reading chat replies aloud, set `speak_chat` to false.
- For a more natural neural voice, download Piper (piper.exe plus a `.onnx` voice), then set
  `"voice_engine": "piper"`, `piper_exe` and `piper_model`.

## A free AI on your PC
**Menu → Settings → Setup… → Ollama → Install a free AI on this PC** does it all in one go:
- It downloads Ollama from ollama.com, and only runs it if Windows confirms it's signed by Ollama.
- It installs Ollama just for you, with no admin needed.
- It downloads a model sized for your PC's memory: `qwen3.5:0.8b` under 8 GB, `qwen3.5:2b` under 16 GB, and `qwen3.5:4b`
  above that.

Then everything you ask stays on your PC, for free. You can stop the install part way and carry on later
(`ollama_install.py`). Already have Ollama, or have it on another computer at home? **Find Ollama** looks for it.

## Talking to him (voice input)
Say **"Hey Bolt"**, **"Okay Bolt"** or **"Hi Bolt"** (it uses whatever name you gave him). He plays a rising chime,
pulls out a microphone, and blue sound bars bounce as you talk. When you stop, he thinks for a second
(about 0.5 s), plays a falling chime, and answers out loud in his bubble.
- Say it in two steps ("Hey Bolt" … "remind me in 10 minutes to check the oven") or in one breath
  ("Okay Bolt, open spotify"). Anything you can type works: reminders, opening apps, chat.
- To back out, say "never mind" or "cancel".
- **Talk** on the quick wheel, the 🎙 button beside the chat box (or `/listen`) skips the wake word. The button turns red
  while he listens and yellow while he works out what you said.
- Turn it off with **Listen for "Hey Bolt"** in the menu or `/listen off`.
- Mic: pick one in **Menu → Settings → Microphone**, where a bar shows how loud he hears you. Or type `/listen mics` to list
  them, and `/listen mic razer` to pick one. `mic_device` in config holds the choice, and empty means the Windows default.
  He follows the mics as they change: plug in a headset (or Windows picks a new default) and he switches to it, and if
  the mic is unplugged he goes back to another one. If the mic sends nothing at all, he tells you: it's muted, or
  Windows is blocking it (Settings → Privacy & security → Microphone → "Let desktop apps access your microphone").
- If he wakes up by accident, raise `wake_sensitivity` (default 0.6). If he misses you, lower it.
- He doesn't listen for the wake word while he's talking, so he can't wake himself up.

Everything runs offline on your PC. [Vosk](https://alphacephei.com/vosk/) (small English model) listens for the wake word,
and Whisper `base.en` (faster-whisper, CPU) writes down what you said. Both models live in `models/` (about 210 MB;
`%APPDATA%\Bolt\models` when installed, downloaded by the setup wizard), and nothing you say leaves the computer.

### Voice ID: he only answers you
Teach him your voice and he ignores everyone else: the TV, a video, a coworker, a voice note someone plays.
- Say **"learn my voice"**, or press **Learn my voice** in **Menu → Settings → Microphone**. He shows you three short
  sentences, one at a time, to read out loud. The first time, he downloads a 27 MB voice model.
- After that, a "Hey Bolt" in someone else's voice is ignored. So is a reply while he's waiting for your answer. Settings
  shows how many voices he has ignored.
- **How strict** (Settings): *strict* lets fewer other people through. *Relaxed* is for when he sometimes misses you, for
  example on a different mic from the one you used to teach him (`voice_id_strict` in config).
- Say **"voice ID off"** or **"listen to everyone"** to pause it, and **"only listen to me"** to turn it back on. Say
  **"forget my voice"** to delete your voiceprint.
- **Talk**, 🎙 and `/listen` skip the check: you pressed the button, so it's you. A "Hey Bolt" too short to tell is let
  through, and then what you say after it is checked.
- How it works (`voice_id.py`): the [WeSpeaker](https://github.com/wenet-e2e/wespeaker) ResNet34 model (from the
  [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) model releases, checked by its SHA-256) turns your voice into 256
  numbers that describe how it sounds, not what you said. Only that voiceprint is kept (`voiceprint.json` in Bolt's data
  folder). No recordings are saved, and nothing leaves your PC.

## Tricks
Ask out loud ("Hey Bolt, do a backflip"), type it in the chat, use `/trick <name>`, or use **Menu** → **Play**.

| say… | he… |
|---|---|
| "dance" / "boogie" | runs through all four dance moves with music notes, no music needed |
| "do a backflip" / "flip" | crouches, flips through the air, and sticks the landing |
| "loop de loop" | fires his rocket boots and flies a full vertical loop |
| "barrel roll" / "spin" | rockets up and spins twice in mid-air |
| "draw a heart" / "skywrite" | flies up and traces a big pink heart in smoke that slowly fades |
| "moonwalk" | glides backwards across the taskbar |
| "play dead" | keels over with X eyes, then springs up: "Just kidding!" |
| "juggle" | juggles three bolts over his head |
| "take a bow" | bows |
| "do a trick" | picks one at random |
| "show off" / "do all your tricks" | three random tricks in a row, then a bow |

`/tricks` lists them. He won't do tricks while he's busy (flying to an app, on a reminder card, falling…).

He also shows off on his own: about every 15 minutes (`trick_minutes`, 0 = off) he does a random trick.
His lines show in the bubble without being spoken. He only does this while he's just hanging around: not while the chat is open,
music or a movie is playing, a reminder is up, or you've been away from the PC for 5+ minutes. **Muted** stops it too.

## Opening apps (rocket boots)
To ask Bolt to open an app, use any of these:
- Say "open spotify", "launch chrome" or "can you open notepad" in the chat.
- Type `/open discord`.
- Right-click Bolt, **Menu**, and choose **Open an app…** on the Home page.

He fires up his rocket boots and flies to the Start button, where his own app menu pops
open. He hovers beside it and checks a few apps with a magnifying glass, then types your
search letter by letter. Finally he flies onto the right tile and presses it to launch the
app. If the app isn't installed, the menu shakes and he complains.

Apps come from the Windows Start menu (`Get-StartApps`), so Store apps and Steam games
are included. Short names work too ("calc", "vs code", "explorer"); edit `ALIASES` in `apps.py` to add more.
Grabbing him mid-flight cancels the mission.

### Websites and browser tabs
- "open Jellyfin in Chrome", "in Chrome, open YouTube" or "go to github" opens the site. If its tab is already open, he switches to it.
- "close the Jellyfin tab" (or just "close Jellyfin" when no app by that name is open) asks first, then closes the tab.
- Sites come from your bookmarks and history in Chrome, Edge, Brave, Vivaldi, Opera and Firefox. They're read on your PC
  and never sent to the AI. You can also say an address: "open 192.168.1.5:8096 in Chrome".
- Plain "open Jellyfin" opens the Jellyfin app if you have one; otherwise the site.

### Names he hears right
Bolt tells the speech-to-text the names of your apps and the sites you use most, so "Jellyfin" isn't heard as
"jelly fin". Add your own with `"stt_words": ["CasaOS", "Jellyseerr"]` in `config.json`, or turn it off with
`"stt_hotwords": false`.

## Hopping between monitors
If you have more than one monitor, Bolt moves to a random other screen every ~12 minutes
(`screen_hop_minutes`, 0 = off). He travels one of three ways, picked at random:
- **Fly:** he rockets up and across, then lands softly.
- **Jump:** he crouches, then makes one giant leap across to the other screen.
- **Portal:** a swirling portal opens beside him, he walks in and gets sucked through, and he
  steps out of a second portal on the other screen.

To send him yourself, type `/hop` or `/hop portal`, or use **Menu** → **Play**.
Grabbing him mid-trip cancels it.

## Music and movies
Bolt watches the Windows media controls (Spotify, browsers, Movies & TV, and so on) through `media_watch.ps1`.
- **Music playing:** he dances, cycling through bouncing, a robot dance, spins and hops while music notes float up.
- **Movie playing on his screen:** he sits down with a popcorn bucket full of bolts and munches through it.
  If the movie is on a different monitor, he just carries on as normal.

Something counts as a movie when its window is fullscreen, its title looks like a film or
episode ("(2003)", "S01E04", Netflix, Jellyfin...), or it's a video player like VLC or mpv.
Everything else that's playing counts as music.
He stays quiet while you're listening or watching: his comments show in bubbles only, with no voice.
To turn this off, set `react_to_media` to false.

## Windows notifications
Bolt passes on your Windows notifications (Discord, Outlook, Teams, browsers, anything that shows a toast).
He hops and flashes his antenna, shows "📨 App: title" plus the message in his bubble (or in the chat if it's open),
and reads it out loud. He stays quiet while he's muted or while music or a movie is playing.
The normal Windows pop-up still appears too.

- To toggle it, use **Pass on Windows notifications** in **Menu** → Settings, or type `/notify on` / `/notify off`.
- To pick which apps to ignore, use **Ignore notifications from** → **Choose…** in **Menu** → Settings, or type `/notify ignore`.
  You get a checklist of your apps, with the ones that have sent notifications at the top, plus a search box.
  Tick the apps to ignore and click **Save**.
- You can also type it: `/notify ignore nvidia`, and `/notify unignore nvidia` to undo. The list is saved as `notify_ignore`.
- Type `/notifications` to see the last 10.
- To read titles only, set `notify_read_body` to false. To skip the voice for notifications, set `notify_speak` to false.

It works by reading Windows' own notification list (`wpndatabase.db`) read-only, so it needs no extra permissions.
Notifications from apps whose Windows notifications are turned off won't show up.

## Keeps listening
When you talk to Bolt and he answers with a question, he keeps listening for 12 seconds so you can just answer, no "hey Bolt" needed. If you say nothing he stops quietly; "thanks" or "that's all" ends it too.
**Menu** → **Settings** → *Keep listening*: when he asks something, after every answer, or never, and for how long (4 to 30 seconds). He waits until he's finished talking, so he doesn't hear himself.
On the phone, the voice chat always listens again after he answers, for about 15 seconds.

## Skills
Skills are add-on abilities. Just say ("Hey Bolt, …") or type them. Right-click → **Menu** → **Skills** to turn them on or off and see examples.

| skill | try saying |
|---|---|
| Weather | "what's the weather", "weather in Chicago", "will it rain tomorrow" (remembers your city; °F by default) |
| Timers & stopwatch | "set a timer for 10 minutes", "pizza timer 12 minutes", "how long is left on my timer", "start the stopwatch" |
| Calculator & conversions | "what's 15% of 80", "12 times 7", "convert 5 miles to km", "72 f to c", "3 cups in ml" |
| PC status | "how's my pc doing", "what's using my cpu", "disk space", "uptime", "what's my ip address" |
| Music & volume | "pause the music", "next song", "turn it up", "mute", "set the volume to 30" |
| Lists & notes | "add milk and eggs to my shopping list", "what's on my shopping list", "take a note: call the plumber", "make notes on photosynthesis" |
| Web search | "search for cheap flights", "youtube lofi beats", "look up Nikola Tesla on wikipedia" |
| Time & date | "what time is it", "what's the date", "how many days until christmas" |
| Games of chance | "flip a coin", "roll a d20", "pick a number between 1 and 50", "magic 8 ball…", "rock paper scissors" |
| Open my stuff | "when I say work mode, open Spotify, Notepad and github.com", "remember what I copied as my game folder", "open my game folder", "what can you open" |
| Routines | "good morning", "good night", "make a routine called movie time: turn off the lights, set volume to 30, open Netflix", "add lock my pc to my good night routine" |
| Focus timer | "focus for 25 minutes", "focus for 50 minutes on taxes with a 10 minute break", "start a pomodoro", "pause focus", "how much did I focus this week" |
| Habits | "I drank water", "I worked out", "track reading every day", "track workouts 3 times a week", "how are my habits", "what's my water streak" |
| Clipboard helper | "summarize what I copied", "fix the spelling of what I copied", "translate what I copied to Spanish", "read my clipboard", "undo the clipboard" |
| Close apps | "close Chrome", "force close Excel", "what apps are open", "close the top one" (after "what's using my CPU") |
| Scripts | "run backup", "what scripts do you have" |
| Calendar | "what's next today", "when's my next meeting", "what's on my calendar tomorrow", "what meetings do I have today" |
| PC actions | "lock my pc", "take a screenshot", "open task manager", "open my downloads" |

Timers pop up like reminders (Bolt flies to the card) and survive restarts. Lists are saved in `skills/data/lists.json`.

**Notes 📝:** say "take a note: call the plumber" or "jot this down: …" and he writes it down word for word. He can write notes for you too,
with your AI:
- "make notes on photosynthesis" (or "write me a note about …"): a title, then a few short points.
- "make notes on what I copied" (or "summarize my clipboard into a note"): notes on the text you copied.
- "save that as a note": keeps what he just said.

Then "read my notes" lists them, "show my note about the plumber" reads one, and "delete my note about the plumber" asks before
it goes. Notes are saved in `notes.json` and are on your phone too (with sharing on), where you can read, search and edit them.

**The notepad 📒:** your notes as pages of a lined paper pad that pops up beside him.
- It opens on its own when he makes a note, on that note's page. Turn that off with `"notepad_popup": false` in config.
- "open my notepad", **Open notepad** on the Notes page, or **Take a note** on the quick wheel (a fresh page).
- Flip with ◀ ▶ (or Alt+Left/Right, Ctrl+PgUp/PgDn, or the mouse wheel over the arrows). Page 1 is your oldest note.
- Write on any page to add to it; it saves as you type. **＋** (Ctrl+N) starts a new page and 🗑 tears one out.
- Or say it: "add to my note about the plumber: he's coming at 10", "add bring the ladder to my note about the plumber",
  or "add to this note: …" (the page that's open, or your newest note). On a list of points it adds a point.
- It's the same notes as the Notes page and your phone, and follows along when they change.
- **Share a page with a bot friend:** 👥 on the notepad, or "share this page with Sam". You both see it and can both write on it;
  the latest change wins. Pick 👥 again (or "stop sharing this page") to stop: they keep their copy. Only pages you share go,
  never your other notes, and a friend who's away gets it when they're back. Edits from your phone go too (through the PC).

**Your day 🔥:** Bolt keeps count of the real things you get done: focus sessions, reminders ticked off, habits and notes.
- **Streaks:** a day with one of those keeps your streak going. 3, 7, 14, 30, 60 and 100 days in a row pay coins and XP for the pet
  game (the same coins as on your phone). "what's my streak".
- **"what did I do today?"** (or "how was my day", "what did I do yesterday"): what you got done, your streak, what's still to come.
  He also looks back on your day by himself at 9 pm (Menu → Settings → Your day → *Evening recap*; `day_summary_at` in minutes). Menu → **Habits** shows your streak and today at the top.
- **Moods:** a good morning the first time you're at the PC (with your streak and today's reminders), sleepy late at night
  (yawns and more naps), a stretch break after two hours straight, and a worry when the laptop's battery is low. Never during a
  focus session. Turn them off in Settings → Your day → *Moods*.
- **Spot things I do often** (off until you turn it on in Menu → **Habits**, or say "start spotting my habits"): he notices
  which apps you open and when, and after a few days suggests routines, like "You open Spotify around 9:00 am on weekdays.
  Want me to open it for you then?", "…right after unlocking the PC", or two apps you open together. Say "make it a routine"
  (or **Make it** on the Habits page) and it's a normal routine you can change in Menu → Routines; "no thanks" and he won't ask again.
  "any routine ideas" lists them. It stays on this PC (`habit_watch.json`, 28 days): app names and times only, never window
  titles, websites or anything you type. With it on, the recap also says which apps you spent most time in.
  "forget what you've seen" wipes it; "stop spotting my habits" turns it off.
Anything no skill handles goes to the chat AI as usual.

- **Open my stuff:** a name can open several apps, websites, folders and files. Set them up in **Menu** → **Shortcuts**, or by voice (for a file or folder, copy it in Explorer first). Your names are in `skills/data/my_stuff.json`.
- **Routines:** say the name by itself (or "run …"). A step is anything you'd ask him to do: another skill, a Home Assistant device, a trick, an app or one of your shortcuts, plus "say …" and "wait 5 seconds".
  - **+ Action…** (Menu → Routines) adds steps you can't say: run a program or script you pick (.ps1, .bat, .cmd, .exe, .py; arguments, working folder, time limit, and whether he says its output or just if it worked), a Home Assistant service (like `light.turn_on` with entities and JSON data), a scene or script, or how something is ("Office is 21 °C"), open a website, file or folder, call a webhook (GET or POST), say or show something, run another routine (up to 3 deep), wait (up to 10 minutes), or an action a plugin adds. Double-click one to change it. Home Assistant uses the address and token from **Connections…**.
  - Steps that **change things** (programs, Home Assistant services, scenes and scripts, POST webhooks, plugin actions) ask first the first time, and again when a program's file changes. When a routine starts by itself or from your phone they're left out, unless you tick **Allow … when it starts by itself or from my phone** for that routine. Reading a state, GET webhooks and opening a website aren't asked about.
  - **Starts by itself** (+ Trigger…): at a time on the days you pick; every so many minutes or hours (within hours you pick); when Bolt starts; when you unlock or lock the PC; when it wakes from sleep; when you've been away N minutes, or come back after that; when your phone connects or goes away (with sharing on); or when a plugin says so (like `my_plugin:dm`). Each one can have days and hours (its quiet hours) and be "quietly" (shown, not said). He doesn't speak them while muted or focusing.
  - A time missed while the PC was off or asleep runs once when it's back, if that's within an hour (`routine_grace_minutes`); never a pile of them. Untick **Let routines start by themselves** to pause them all. Triggers are in `skills/data/routine_triggers.json`.
  Good morning starts as the date, weather, today's reminders and your to-do list, and good night as tomorrow's reminders and rain. Change either one in **Menu** → **Routines**; "reset my good night routine" brings it back. They're in `skills/data/routines.json`.
- **Focus timer:** he sits still and holds back chatter, tricks, dancing, app notifications and email until you're done, then tells you what came in and calls a break (5 minutes, or 10 for a session of 45 or more).
  Reminders, alerts and messages from friends still come through. A finished session of 5 minutes or more earns XP (25 minutes is 10, up to 24). It's also in **Menu** → **Focus timer**, and a running session survives a restart.
- **Habits:** water, workouts, walks, reading, meditation, vitamins, stretching and journaling work right away; add your own with "track …". Goals are per day or per week, with streaks. Each one earns 2 XP (up to 8 a day per habit) and reaching the goal 5 more. **Menu** → **Habits** shows them, with a button to log each. They're in `skills/data/habits.json`. Put "my habits" in a routine to hear them.
- **Are you sure?** Closing an app, running a script, clearing a list or your notes, and deleting a routine, shortcut or habit ask first. Say **yes** within a minute; saying anything else leaves it alone. In a routine they just happen, since you put them there.
- **Close apps:** like pressing the X, so an app can still offer to save. "Force close" ends one that's stuck. It only closes apps with a window open, never Windows itself.
- **Scripts:** pick your own `.bat`, `.cmd` or `.ps1` files in **Menu** → **Scripts** and give each a name. Only those can run; nothing said in chat can add one. He tells you when one finishes, or if it failed.
  To run one in a routine, press **Add to a routine…** there, pick it from the steps list, or say "add run backup to my good night routine". Routines don't wait for a script to finish.
  Tick **Routines on my phone may run it** to let a phone's routine start that one (it needs **Let it start things here** too).
  If a script's file changes after you added it, he asks again, and routines leave it alone until you've said it's okay. Their names are in `skills/data/scripts.json`.
- **Calendar:** paste your calendar's private link (Google's *Secret address in iCal format* or Outlook's published *ICS* link) in **Menu** → **Calendar**. He reads it every 10 minutes and flies up 5 minutes before a meeting (change the minutes there).
  He can't change your calendar. The link is kept in Windows Credential Manager, and what's on your calendar is only kept in memory. Google can take a while (sometimes hours) to show a change in that link.
- **Clipboard helper:** rewritten text goes back on the clipboard, ready to paste. It only looks when you ask, saves nothing, and leaves alone what a password manager marked private. The text goes to your chat AI (so it leaves the PC only if you use a cloud one).
- **From the phone**, routines run the steps that are allowed there, and nothing can be added or changed. Open my stuff is off for phones until you turn it on, and so are closing apps and scripts. The clipboard stays on the PC.

**Make your own:** each skill is one small Python file in the `skills` folder. Copy `skills/_example_skill.py`
to a new name (no leading `_`), set `NAME`, `EXAMPLES`, a `PATTERN` regex for when it should run, and a
`run(text, match, ctx)` that returns what Bolt should say (or `None` to let the AI answer). Then click **Reload skills** in the
menu's Skills page. The template explains `ctx`: settings, asking the AI, making Bolt do tricks, and so on.

**Plugins:** a skill can do more: have its own settings (in **Connections…**, with passwords kept in Windows Credential Manager), a page in the menu, right-click items, `/commands`, timers, notice what you say and what Bolt does, and change how he does it. All from its own file, so nothing in Bolt has to be edited and updating him leaves it alone.
- **Having an AI make one?** **Menu** → **Skills** → **Copy guide for an AI**, paste it there and say what you want. Then **Add a plugin…** with the `.py` or `.zip` you get back. The guide is [PLUGINS.md](PLUGINS.md).
- A plugin is a program: it can do anything you can do on your PC, so only add ones you trust. Replacing one keeps the old one next to it as a backup.
- One that fails is left out and says why on the Skills page. If Bolt ever won't start because of one, it's skipped the next time, and `Bolt.exe --safe` starts without any of them.
- **On the phone:** tick a plugin for phones in **Skills** and it comes to your phone by itself within a few minutes (the phone shares this bot and may use its skills). Long-press Bolt → **Plugins**, or say its name. One made with a page for the phone opens right there, like a game board, and some work without the PC. One without is used from the chat.
  Pages come from your own PC over the encrypted link and are shut in: they can't load anything from the internet, read files or open other apps, and can only talk to their own plugin.

## Home Assistant
Right-click Bolt → **Menu** → Settings → **Connections (Home Assistant, email)…** → *Home Assistant* tab:
1. Tick **Connect to Home Assistant**, then enter its URL (e.g. `http://192.168.2.x:8123`).
2. In Home Assistant, click your profile → **Security** → **Long-lived access tokens** → **Create token**, and paste it in.
3. Click **Test connection**, then **Save**.

Then just say or type it:
- "turn off the living room lights", "turn the coffee maker on", "toggle the fan", "turn off all the lights"
- "set the bedroom light to 30%", "set the thermostat to 70", "dim the kitchen light"
- "lock the front door", "open the blinds", "activate movie time" (scenes and scripts)
- "what's the temperature outside", "is the garage door open", "what's the thermostat at"
- `/ha <anything>` forces it to go to Home Assistant.

Devices are matched by their names in Home Assistant, and close is good enough. Anything that doesn't match a device goes to
the normal chat / app opener, so "open spotify" still opens Spotify.
For safety, **unlocking doors and opening garage doors/gates is blocked** unless you tick *Allow unlocking doors* in the
same window.

**Make Bolt talk from Home Assistant:** in an automation, add the action *Event: fire* with event type `bolt_say` and
data `text: The washer is done!` (add `ai: true` to let him say it in his own words). He hops and announces it.

**Bolt on a View Assist screen or dashboard:** the [`view_assist`](view_assist/README.md) folder has a plugin and a
dashboard card that put him on a wall tablet or Echo Show-style display: his look, speech bubble, chat, your upcoming
reminders, and a box to ask him things (or say "ask Bolt …"). It goes through this same Home Assistant connection, so no
port is opened on the PC, and asking from the screen is off until you turn it on.

## Email
Same window, *Email* tab. Pick your provider, then enter your address and an **app password**
(Gmail: myaccount.google.com/apppasswords; Yahoo, iCloud and AOL have the same thing in their security settings). Click **Test login**, then **Save**.
- He checks every 5 minutes (adjustable) and announces new mail: "📧 New email from Mom: Dinner Sunday?" Mail you've
  already read on your phone isn't announced, and the first check never reads out your whole inbox.
- Ask "check my email", "any new emails?" or `/email` for the unread count and the latest senders.
- He doesn't mark anything as read, move it or delete it.
- Outlook.com / Hotmail accounts usually refuse password logins over IMAP (Microsoft requires OAuth), so those may not work.

### Reading, replying and writing email
- **Read:** "read my latest email", "read the email from Sam", "what did Sam email me about", or "summarize my last email"
  (with a chat AI).
- **Reply:** "reply to Sam saying I'll be there at 3" sends your words as they are. "Write a reply to Sam saying yes, and
  thanks" or "reply to Sam about moving it to Friday" has the AI write it.
- **New email:** "email Sam saying the files are ready", or "write an email to Alex about moving our meeting". He finds
  the address in the mail you've had from them (or sent them), or you can say the address.
- Every email he writes is saved in your **Drafts** first, so you can see it on your phone too. Then he shows it and
  asks **"Send it now?"**. Nothing is sent without your "yes", and routines only make drafts.
- What he sends is listed in **Settings → Safety → What he's done** (`skills/email.py`, `mail_send.py`).

### Adding to your calendar
"add dentist to my calendar tomorrow at 3pm", "put lunch with Sam on my calendar friday at 12:30 for 90 minutes" or
"schedule a meeting with Alex on monday at 10am". He opens **Google Calendar** (or **Outlook**, if your email is Outlook,
or set `calendar_app`) with the event filled in, and you press **Save**. No sign-in or Google project is needed, and
nothing is added until you save it (`skills/calendar_add.py`). Reading your calendar uses the links in **Menu → Calendar**.

## Telegram: talk to him from anywhere
Text or send a voice note to your own Telegram bot, and Bolt answers from your PC: questions, reminders, to-dos, lists,
email, your skills.
1. In Telegram, message **@BotFather**, send `/newbot`, pick a name, and copy the token.
2. **Menu → Settings → Connections → Telegram**: paste the token, tick **Talk to me on Telegram**, and Save.
3. Send your bot the code shown there (`/start 123456`). That chat is now the only one he listens to. Anyone else who
   finds your bot is ignored, and that's written in the Safety log. **Unlink** there to change chats.
- Voice notes are turned into text on your PC (Whisper, the same model as "Hey Bolt"), and he replies with what he heard.
- Questions that need a "yes" (sending an email, clearing a list) are asked in the chat, and you answer there.
- He doesn't talk out loud at home while he's answering Telegram, and Pilot can't be started from there.
- The token is kept in Windows Credential Manager. Bolt asks Telegram for new messages, so nothing on your PC is opened
  to the internet. Your messages go through Telegram's servers, like any Telegram chat (`telegram_bot.py`).

## Discord: talk to him in a DM
The same as Telegram, but in a private Discord message (DM) to your own Discord bot.
1. At **discord.com/developers/applications** press **New Application**, name it, open **Bot**, press **Reset Token**
   and copy it. No "Privileged Gateway Intents" are needed.
2. **Menu → Settings → Connections → Discord**: paste the token, tick **Talk to me on Discord**, press **Test token**,
   then **Add to my server** and pick a server you're in. (Discord only lets a bot DM people it shares a server with.)
3. Save. In Discord, click your bot in that server's member list, press **Message**, and send it the code shown in Bolt.
   You're now the only one he listens to. Messages in servers, and DMs from anyone else, are ignored and logged.
- Voice messages work (turned into text on your PC), "yes?" questions are asked in the DM, and Pilot can't be started
  from Discord.
- The token is kept in Windows Credential Manager. Bolt connects out to Discord, so nothing on your PC is opened to the
  internet. Your messages go through Discord's servers, like any DM (`discord_bot.py`).

## Pilot: he uses your PC for you
Say or type **"pilot: open Calculator and add 12 and 30"**, or "pilot: in Notepad, write a shopping list", and a red
dart flies to each button and clicks it while you watch.
- He works on the window you're using (never his own), reuses windows and browser tabs that are already open, and can
  open apps, switch windows, type, press keys and scroll.
- **Press Esc twice, or move your mouse, and he stops at once.**
- Before anything that sends, posts, buys, deletes, installs, closes or shuts down, he stops and asks **"yes?"**.
- He never types into password boxes, or types anything that looks like a password, code or card number. He asks you
  to do those bits.
- At most 30 steps, and every step is in the Safety log. It can't be started from your phone, Telegram or a routine.
- How it works (`pilot.py`): Windows' accessibility interface (UI Automation, the one screen readers use) lists the
  buttons, boxes and links in the window. The AI picks one step at a time, and Bolt does it with the real mouse and
  keyboard. The AI sees those controls' names and contents, so with an AI on the internet they go there, with secrets
  hidden. A bigger AI does much better than a small local one. Turn it off with `"pilot_enabled": false`.

## Safety
**Menu → Settings → Safety** (`safety.py`):
- **Hide secrets from AIs online** (on by default): card numbers, one-time codes, passwords, API keys and tokens, ID
  numbers and private keys are swapped for "[… hidden]" before your words go to OpenAI, Claude or any AI on the internet.
  An AI on this PC or your home network sees what you typed.
- **He asks "yes?" first** before anything that sends, buys, deletes or shuts down: email, Pilot, closing apps, clearing
  lists, deleting routines.
- **What he's done**: every skill, routine, reminder, email sent, Telegram message and Pilot step, newest first, with
  secrets hidden (`actions.jsonl` in Bolt's data folder, the last 2000 kept).

The Home Assistant token and the email password are stored in **Windows Credential Manager**
(entries named `TaskbarBot:…`), not in `config.json`.

## Bot friends (send files between PCs)

Bolts on other computers can be friends and hand each other files.

- **Make friends:** right-click → **Menu** → Friends & phone → **Bot friends…**. Bots on your network show up under *Bots nearby*; pick one and click **Be friends**. For a PC on another network (like Tailscale), type its address under *Add by address*. Both screens show the same 6-digit code. Only accept if they match.
- **Right-click a file → Send with Bolt** (on Windows 11 it's under *Show more options*). Your bot flies over to the file, scans it with his laser and tells you what it is, then asks which friend it's for. He carries the parcel up into a portal above the network icon. Once it's delivered he drops back out empty-handed. If your friend says no, or doesn't answer within 2 minutes, he comes back still holding it. You can turn the right-click entry off in Bot friends….
- **Send:** drag files onto your bot, use **Send files to a friend…**, or say "send a file to Sparky" (`/send sparky`). He grabs the parcel, flies to the network icon, a portal opens above it, and once your friend says yes he flies up into the portal with the parcel and drops back out empty-handed.
- **Receive:** a portal swirls open above the network icon and your friend's bot drops out of it, holding the parcel. Your bot flies over to meet it, and you get an Accept / Decline card. Then the parcel gets handed over and the visitor flies back up into the portal. Files land in `Downloads\Bolt Inbox\<friend>`, with **Open** and **Show in folder** buttons.
- **Their bot looks like their bot:** every delivery and message carries the sender's current buddy and portal theme. If your friend switches from the robot to an axolotl, or from Tech to Enchanted forest, their next visit drops out of *their* kind of portal looking like their *current* buddy, not the one they had when you paired.
- **Nicknames:** in Bot friends…, pick a friend and click **Nickname…** (for example "Mom's laptop"). The nickname shows everywhere: the friends list, delivery cards, and who a message is from.
- **Messages (DMs):** click **Message…** or double-click a friend to open a chat. Or just tell your bot, by typing or with "Hey Bolt": "tell Lotl I'm on my way", "let Lotl know dinner's ready", "ask Lotl what's for dinner", "send Lotl a message saying love you", "say hi to Lotl", "message sam: pizza?", `/dm sam see you soon`. Your bot waves the letter off and it flies up into a portal above the network icon. Incoming letters drop out of a portal from the sender's world: a fairy ring for animals, a tech gate for robots. If it doesn't know the name, it says so and lists your bot friends. Incoming messages then pop up in a bubble with a ding (read out loud if talking is on), and Bot friends… shows how many are unread. History is kept locally in `dm_history.json`.
- **Auto-accept:** tick it per friend in Bot friends…. Programs and scripts (`.exe`, `.bat`, `.ps1`, `.js`, …) always ask anyway. Anything you receive is marked as downloaded from the internet, so Windows still warns before running it.
- **Safety:** only friends can send you files. Everything is end-to-end encrypted (X25519 + AES-GCM), and replayed or tampered messages get dropped. The limit is 4 GB per delivery (`link_max_gb`).
- **Over a VPN:** once you're friends, it doesn't matter where you are. Bots tell each other all their addresses (home network, Wi-Fi, Tailscale/VPN). When sending, your bot tries them all and uses the first one that answers, so a friend you paired at home still works when you're away on Tailscale. Their dot shows online over the VPN too.
- **Firewall:** the first time, Windows asks whether to let Python talk on the network. Allow it on **private** networks. Ports: UDP 5006 to find nearby bots, TCP 5007 for transfers.
- **If a friend stops answering:** pair again (no need to remove them first). With the same device, nicknames and what you ticked for it stay.
- Turn the whole thing off with `"link_enabled": false`.

## Bolt on your phone (Android)
`Bolt.apk` (in this folder) puts Bolt on your Android phone. He lives **inside the app** (on a little stage at the top of
the screen) and in your **notification bar**, where his icon shows your next reminder with quick Chat/Talk buttons.
If you want him roaming over your other apps too, tick **Also let Bolt roam on my screen** in the app (off by default).
- **Install:** copy `Bolt.apk` to the phone and open it (allow "install unknown apps" when asked), or with USB debugging: `adb install -r Bolt.apk`.
- **Copy your PC setup:** on the PC, right-click Bolt → **Menu** → Friends & phone → **Share setup to phone (QR)…**. In the phone app, tap **Scan setup from PC**.
  This copies his name, look (robot or animal), personality, AI server/model, voice (male/female, pitch, speed and the robot effect)
  and (optionally) your reminders. The phone uses Google's voices, so it sounds close to the PC but not identical.
  It never copies API keys, the Home Assistant token or the email password.
- **One bot on both (sharing):** one device is the host and the other keeps in step with it: reminders, notes, chat tabs,
  what he remembers about you, your lists and weather city, name, look, theme and personality.
  - **Turn it on in both places:** on the PC, **Bot friends…** → pick your phone → **This is my own device**. On the phone, **Friends** → your PC → **This is my own PC**.
  - The phone takes on the PC's bot to begin with, and the two reminder lists are combined. After that the latest change wins, and a deleted reminder stays deleted.
  - It syncs about every 20 seconds and right after a change on the phone, at home or over a VPN. Out of reach, each keeps its own copy and catches up later.
  - A reminder goes off on both. Pressing **Done** on one doesn't close it on the other; **Snooze** adds it again on both.
  - **The host:** the PC, unless you pick another. Change it on the PC in **Bot friends…** (**Make it the host** / **Make
    this PC the host**) or on the phone in **Friends** → your PC (**Make this phone the host**). The others sync with the host,
    its copy wins when two changes tie, and a device you add takes on its bot. Nothing is lost when you switch: everything
    is shared first. With the phone as host, keep Bolt running on it so the PC can reach it.
  - It goes over the encrypted bot link, and only to a device you've ticked. Keys, passwords and voice aren't shared, and
    neither is anything that opens or runs things ("open my stuff" names, routines, scripts), so another device can't change
    what your PC runs.
  - **The pet game comes along:** XP, level, coins, hats, decorations you own and best scores are one total on both, even when both earned some while apart. He wears the same hat on the PC.
    On the PC, the Home page of **Menu…** shows his level and lets you wear or buy hats. Spending time with him there earns XP too: clicking him (1), chatting (2), picking him up and throwing him (2), asking for a trick (3) and ticking off a reminder (4), each with a short rest in between.
    Food, energy and mood, the mini-games and putting out decorations stay on the phone.
  - **Any buddy, even a custom one:** the phone draws the built-in buddies itself. For one it doesn't know (a plugin's character, or one added to the PC's files), the PC sends pictures of him in about 40 poses, and the phone shows those instead of the default robot. They're only sent when he changes. `buddy_art.py` on the PC, `Art.kt` and `ArtCore.kt` on the phone. Picking a different buddy on the phone's Look screen and saving it changes both, as before.
  - The code: `sync_core.py` (the rules, no Windows or Qt in it), `sharing.py`, `pet_core.py` and `pet_game.py`, and `Sync.kt` and `Pet.kt` on the phone.
- **Ask your PC from the phone:** for a phone you share the bot with, tick either of these in **Bot friends…** on the PC (both start off):
  - **Let it use my skills:** lists, weather, timers, your calendar, PC status, calculator and so on, from the phone's chat box. Skills that act on the PC (lock, volume, opening things) are off for phones until you turn them on in **Skills…**.
  - **Allow file requests:** "find the insurance PDF and send it to me", "send me the last thing I downloaded", "get my latest screenshot". You get up to five matches to pick from, and the one you tap lands in `Downloads/Bolt Inbox`.
    It looks at names, types and dates (not inside files) in Desktop, Documents, Downloads, Pictures and Videos, or in the folders you list as `file_request_folders` in `config.json`.
    It can only find and send. Hidden and system files, links out of those folders, password files, keys and Bolt's own data are never offered, and the limit is 4 GB.
    Private-looking files ask for your fingerprint or PIN on the phone first. **Sent files…** on the PC lists what was handed over.
  - The phone opens the connection, so it also works over a VPN that only goes one way. The code: `asking.py` and `filefind.py`.
- **Home screen:** his stage is a little pet game, the chat box is underneath, and everything you can set is behind the **⚙ gear**.
  - **Look after him:** 🍎 food, ⚡ energy and 💛 mood fade slowly (never to zero, and nothing bad happens). **Feed** him, throw the **Ball**, let him **Nap**, or tap him for a pat. Tap the stage to call him over.
  - **Games:** *Star Catch* (drag to steer, catch stars, dodge zaps) and *Copy Me* (repeat his moves).
  - **🕹️ Game Boy:** play Game Boy, Game Boy Color and Game Boy Advance games on the phone, with him watching and
    cheering you on (Menu → **Game Boy**, or the games button). Connect your **RomM** server once (its address and a client
    API token with `roms.read`, `platforms.read`, `assets.read` and `assets.write`) to browse and download your games, or add
    a `.gba` / `.gb` / `.gbc` / `.zip` file with **＋**. Bring your own games.
    - **Saves sync with RomM:** before a game starts, the newest save and save state on RomM come down (whatever they're
      called, so the web player's `.srm` saves count); when you stop, what changed goes up as a new, dated save. Nothing on
      RomM is ever overwritten, and a phone save that would be replaced is kept as `<game>.sav.before-romm`.
    - **Controls:** an on-screen D-pad (8 ways), A, B, L, R, Start and Select, plus ✕, pause, 💾 save state, 📂 load state and
      hold ⏩ to fast-forward. Turn the phone sideways for a bigger picture. A Bluetooth controller works too (right trigger
      fast-forwards).
    - **He comments** on what happens (fades, flashes, new places, button mashing, being stuck) through your Ollama server,
      and looks at the screen if it has a vision model (like `qwen2.5vl:3b`). Set how chatty he is at the bottom of the list.
    - **Pet XP for playing together:** 2 every 5 minutes you're actually playing, +5 for a new game, +5 at half an hour, 40 a
      day at most (the same as the PC's Game Boy plugin).
    - The emulator is mGBA (see `THIRD_PARTY.md`), run through JNA (`GbaCore.kt`, `GbaRomm.kt`, `GbaBuddy.kt`,
      `GameBoyActivity.kt`).
  - **Coins and levels:** earn coins in the games, by tapping coins that drop on the stage, from a daily gift and by levelling up. Spend them in the **Shop** on food, hats and decorations.
  - It's saved on the phone, and shared with your PC if you turn that on (`Pet.kt`, `PetArt.kt`, `GameActivity.kt`, `ShopActivity.kt`).
- **On the phone:**
  - **Chat** by typing or with the 🎙 button. Replies show in his bubble and are spoken. (When he's roaming, tap him to chat.)
    Tabs above the chat work like the PC's: **Chat**, **Watch**, and **+** for more; long-press a tab to rename, clear or
    close it. "Remember that…" works here too, and **Menu → 🧠 Memories** shows what he remembers (`Chats.kt`, `Shared.kt`).
  - **Menu → ✅ To-dos:** add one with a size, tap it when it's done for its XP, long-press to resize or remove it. "I did …"
    and "add a big to-do: …" work in the chat too, and ticking off a reminder pays +10 XP (`Todos.kt`, `TodosActivity.kt`).
  - **Long-press** for his menu: round buttons for Chat, Talk, Take a note, Remind me, Notes, Routines, Tricks and Settings,
    then the rest in groups (Every day, Do things, and his own), with counts for your notes and reminders. Tap **Tricks** to show them.
  - **Drag and drop** him: he crashes, or catches himself with the rocket boots.
- **Robot or animal:** under **3. Look**, pick a **Buddy**: the robot, Scout, Kettle, Gyro, Orbit, Crab, Tele, an axolotl, a bunny or a frog, each in the PC's colors.
  Animals look and act like they do on the PC: tiny fairy wings and a sparkle trail instead of rocket boots, a magic wand, their own lines when dropped or caught, a plain voice, and the AI knows what kind of animal it is.
- **Theme:** *Match buddy* (default: robot → Tech, animals → Enchanted forest), *Tech* or *Enchanted forest*, like the PC.
  Tech is navy panels with circuit traces and blinking LEDs over a starry stage. The forest is mossy green panels with leafy corners, a dusky stage with pines, mushrooms and drifting fireflies, a parchment speech bubble and a fairy-ring portal. It applies to every screen (Friends, Messages, Chat, the menu and pop-ups).
- **Reminders:** say "remind me every day at 9am to take my meds" the same way as on the PC. It pops up as a notification with **Snooze** and **Done** buttons, even when the app is closed.
  If the app is open, Bolt waves and shows it in his bubble. (In roaming mode he also flies onto a reminder card.)
- **Updates:** about once a day the app asks GitHub if there's a newer release and tells you (turn it off under **7. Updates**, or tap **Check for updates** there any time).
  **Update** downloads `Bolt.apk`, checks it against GitHub's size and SHA-256, and hands it to Android's installer, which asks first and refuses anything not signed like your copy.
  The first time, Android asks you to allow Bolt to install apps. The phone's version number comes from `version.py`, the same as the PC's, so rebuild the APK for every release.
- **Make him the phone's assistant:** app **Settings** → *Hold the side button to talk* → **Make Bolt my phone's assistant**, and pick Bolt (Samsung: *Digital assistant app → Other apps → Bolt*, then *Advanced features → Side button → Long press → Digital assistant*).
  - Holding the button opens a voice chat (`AssistActivity.kt`): he listens, answers out loud and listens again. He stops when you go quiet, or say "that's all" or "bye". Tap the mic to cut in. You can also type.
  - Everything the chat box does works: questions, reminders, messages to bot friends, your PC's skills. It doesn't read your screen, the microphone is only on while the voice chat is open, and a locked phone asks you to unlock first.
- **Notes (📝):** long-press Bolt → **Notes**, or say "show my notes". Read, search, edit and delete them, or tap **+ New**. With sharing on
  they're the same notes as the PC's: change one on either and the other follows (the latest change wins, and a deleted note stays deleted).
  In **💬 Chat**: "take a note: …" works even away from the PC. "make notes on volcanoes" and "make notes on what I copied" (the phone's
  clipboard) are written by the PC's AI when it's in reach, otherwise by the phone's.
- **Notepad (📒):** your notes as pages of a lined paper pad, the same as the PC's notepad. Long-press Bolt → **Take a note**
  (a fresh page) or **Notepad**, tap **📒 Notepad** on the Notes screen, or say "open my notepad".
  - Swipe sideways (or tap ◀ ▶) to flip. Page 1 is your oldest note. Write on a page to add to it; it saves as you type.
  - **＋ Page** starts a new one, 🗑 tears one out, and 🎙 adds a line you say.
  - It opens on its own on the note he just made, typed in Chat. Turn that off in Settings (*Open the notepad when he makes a note*).
  - In Chat: "add to my note about the plumber: he's coming at 10", "add bring cash to my note about the plumber", or
    "add to this note: …" (the page open on the pad, or your newest note). On a list of points it adds a point.
- **Nearby signals (📡):** long-press Bolt → **Nearby signals**, or ask "what Wi-Fi is nearby". It lists the Wi-Fi and Bluetooth around you with their strength, your paired devices and their battery.
  Tap one to start a routine with it, see a live strength meter (for finding a lost device), pair, connect (Android's own panel does that), or make your own device beep if it knows how (many key finders do).
- **Routines on the phone (📋):** several things in one go, started by name, or by themselves (with days and hours if you like, and **Quietly** to show them without saying them):
  - **At a time** (like 7:30 AM on weekdays) or **every so often** (every 15 minutes to every day, within the hours you pick). These work even when Bolt isn't running, because Android wakes him. Android batches these wake-ups, so one can be a few minutes late. A time missed while the phone was off still runs once if it's back within an hour.
  - When you **arrive** somewhere or **leave**.
  - When you **unlock** the phone or its **screen goes off**, **plug in** or **unplug** the charger, when **Bolt starts**, or when **your PC comes on** or **goes away**. These need Bolt running. Each one waits 5 minutes before it can start the same routine again. "Goes away" waits until the PC has been gone 3 minutes.
  - They can also start when you **connect to** or **disconnect from** a Wi-Fi network or a paired Bluetooth device (your car, earbuds, a speaker), or when one **comes in range** or **goes out of range**.
    Bolt has to be running for Wi-Fi and for anything in range; Bluetooth connections work either way. In range can take a few minutes to notice. Phones, watches and some tags keep changing their Bluetooth address, so they can't be watched for.
    A network's name or a device's address can be copied by someone else, so don't start anything private with one. What's used stays on the phone.
  - Steps:
    - say something, or show it without saying it;
    - the weather, or today's reminders;
    - message a bot friend;
    - open an app or a website on the phone;
    - call a webhook (GET, or POST with what you write);
    - set the ringer (sound, vibrate or silent) or the media volume;
    - wait (up to 10 minutes), or run another routine (up to 3 deep);
    - do something on a PC: run one of its routines or ticked scripts, or open its shortcuts and apps.
  - **Anything you'd ask him** is a step too: "remind me in an hour to stretch", "do a backflip", "will it rain today", "tell Sam I'm on my way". The phone does those itself. Anything else goes to your PC's skills, the same way the chat box asks it (lights, music, volume, Home Assistant…), so the PC's rules for phones apply.
  - Silent, or changing the ringer while Do Not Disturb is on, needs Android's **Do Not Disturb access** for Bolt. Adding that step offers to open the setting.
  - **On that PC** (home or work, with its own Bolt, paired with the phone): Bot friends… → pick the phone → tick **This is my own device** and **Let it start things here** (off to begin with). Only names of things already on the PC are sent, so the phone can't send commands. If the PC can't be reached when you arrive, the phone keeps trying for 20 minutes.
  - Places need location **Allow all the time**. They're watched by Android and stay on the phone (an address you type is looked up by Android). Arriving can take a few minutes to be noticed. You have to leave and come back for "arrive" to start if you were already there. The code: `Routines.kt`, `RoutinesActivity.kt`, and `/run` in `asking.py`.
- **Weather on the phone:** "what's the weather", "will it rain tomorrow", "weather in Tifton Georgia", "weather 31793". The phone looks it up itself (`Weather.kt`, Open-Meteo), so it works away from your PC. For "here" it can use the phone's rough location: Android asks the first time, and it's a tick box in **Settings → Extras**. Say no and it uses the first city you give it.
- **Chat needs your Ollama server**, so the phone has to be on the same Wi-Fi (`ollama_url`, e.g. `http://192.168.2.5:11434`).
- **Bot friends (files to and from the phone):** tap **👥 Friends** in the app.
  - **Pair:** your PC's Bolt shows up under *Bots nearby*. Tap **Be friends**, then accept on the PC. Both screens show the same 6-digit code; only accept if they match.
  - **Network:** pair on the same Wi-Fi, or put both on Tailscale and use **Add by IP** (the Friends screen shows the phone's addresses so you can type them into the PC's *Add by address*).
    Once paired, the phone and PC swap all their addresses (Wi-Fi and Tailscale/VPN). Sending tries each one and uses whichever answers, so files still go through when you're away from home on Tailscale.
  - **Send from the phone:** use **Send files** on a friend, or **Share → Bolt** from any app (Photos, Files, …).
  - **Receive:** you get an Accept / Decline pop-up (or notification). Files land in `Downloads/Bolt Inbox/<friend>/`. Tap the notification to open them.
  - **Auto-accept:** tick it per friend. Risky types like `.apk` always ask anyway.
  - **Messages:** tap a friend (or **💬 Message**) to chat. Messages can be up to 1000 characters, with line breaks. Incoming ones pop up as a notification that opens the chat, and Bolt waves if the app is open. The list shows a "💬 N new" badge, and anything that didn't get through is marked "not delivered". The chat history stays on the phone.
    Or just ask Bolt in **💬 Chat**, like on the PC: "tell Lotl I'm on my way", "hey bolt, can you let Lotl know dinner's ready, please", "ask Lotl what's for dinner", "send Lotl a message saying love you", "say hi to Lotl", "message sam: pizza?". Bolt replies "💬 Sent to Lotl: …". If he doesn't know the name, he says so and lists your bot friends. Ordinary requests like "tell me a joke" still go to the AI.
    While the app is open, Bolt waves and a letter flies up from him into a portal. An incoming message drops out of a portal from the sender's world before its bubble shows: a parchment letter with a heart seal through a fairy ring from an animal, a white letter with a blue seal through a tech gate from a robot.
  - **Nicknames:** **✏ Nickname** sets a name only you see (leave it blank to clear it). It's used everywhere that friend's name shows.
  - **Bolt's animation:** while the app is open, a portal opens above Bolt and he flies up to hand off or catch the parcel. Otherwise the progress shows as a notification.
    When a friend sends you something, *their* bot drops out of the portal, as it looks right now (robot or animal) and through their kind of portal (tech gate or fairy ring), hands the parcel down to Bolt, waves and goes back. Every file and message carries the sender's current look and theme, so this stays up to date when a friend switches buddies.
  - **Security:** the phone's secret key is kept in the Android Keystore.
- The source is in `android/`. To rebuild, set `JAVA_HOME` to Android Studio's `jbr` folder, then run `gradlew assemblePhoneDebug` inside `android/` (the APK lands in `app/build/outputs/apk/phone/debug/`).
- **Bolt Assist** is a second app from the same code: a smart display around Bolt for a tablet or wall screen, with a big clock, reminders and timers, weather and calendar, music and Home Assistant buttons. It pairs like the phone. See [`assist/README.md`](assist/README.md).

## Bolt on your watch (Wear OS)

`BoltWatch.apk` puts Bolt on a Wear OS watch (Pixel Watch, Galaxy Watch 4 and newer…). It works through the Bolt app on the
phone the watch is paired with, so that phone needs Bolt 2.10.3 or newer.
- **The tile:** swipe to it from the watch face. His picture, name, level, mood and coins; 🎙 to talk, 🍎 to feed him,
  😴 to put him to bed (⏰ wakes him), and your next reminder.
- **The app:** his needs, a big 🎙 to talk, 🍎 feed, 😴 nap, 🤸 a trick, ⌨ type, his answer in a bubble, and your next reminders.
- **Talking:** say anything you'd say in the phone's chat (reminders, notes, questions, your PC's skills, the AI). The phone
  answers and the answer comes back to the watch (as a notification if you've closed the app).
- **Its chats** are kept in the **Watch** tab of the phone's chat (and the PC's, with sharing on).
- **His voice:** he reads his answer out loud (the first couple of sentences) after you ask him something. 🔊 / 🔇 in
  the app turns it on or off.
- **Reminders** already reach the watch as phone notifications, with Snooze and Done.

Installing it: watches don't open APK files, so it goes on from a PC with adb. On the watch: Settings → System → About →
tap the build number 7 times, then Developer options → turn on **ADB debugging** and **Wireless debugging** → **Pair new
device**. On the PC (Android SDK platform-tools):
```
adb pair <watch-ip>:<pairing-port>        (type the 6-digit code from the watch)
adb connect <watch-ip>:<port shown on the Wireless debugging screen>
adb install BoltWatch.apk
```
Then add the tile: press and hold the watch face's tiles, scroll to the end, tap **+**, pick **Bolt**.

## Sending alerts from anything
The bot listens on `http://127.0.0.1:5005/alert` (only this PC can reach it).

```powershell
.\send_alert.ps1 "Render finished"
.\send_alert.ps1 "Disk D: is 95% full" -AI      # bot rephrases it in character
curl.exe -X POST http://127.0.0.1:5005/alert -d "Build done"
curl.exe "http://127.0.0.1:5005/alert?text=Hello"
```
JSON body: `{"text": "...", "ai": true}`.

## Config (`config.json`, created on first run)
| key | meaning |
|---|---|
| `provider` | `ollama`, `openai` (any OpenAI-compatible API) or `anthropic` |
| `ollama_url` / `ollama_model` | default `http://192.168.2.5:11434`, `qwen2.5:3b` |
| `openai_key` / `anthropic_key` | API keys (or use the `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` env vars) |
| `name`, `personality` | who the bot is |
| `conversation_minutes` | how often it starts a random conversation, `0` turns them off |
| `creativity` | temperature for those (higher = weirder, ~1.3 gets unhinged) |
| `conversation_model` | Ollama model for starters (`qwen2.5:7b` is funnier), `""` = use the chat model |
| `ai_ouch_chance` | chance (0–1) the AI writes its reaction to a drop instead of a canned line |
| `chatter_minutes` | random remarks every ~N minutes, `0` turns them off |
| `scale`, `walk_speed` | size and speed of the robot |
| `effects` | pixel effects over him (`true`), from pixelfx: see THIRD_PARTY.md |

After you edit the file, choose **Reload config** from the menu.
