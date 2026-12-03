# Bolt on a View Assist display

Bolt on a wall tablet or an Echo Show-style screen that runs [View Assist](https://dinki.github.io/View-Assist/), or on
any Home Assistant dashboard. The screen shows:

- A big clock and the date above him, from the screen's own clock.
- Bolt himself, drawn from the same pictures your phone gets, with his look and theme. He idles, blinks and wanders, and
  talks when he answers.
- His speech bubble, and the chat between the screen and him.
- Your upcoming reminders.
- A box and quick buttons to ask him things. You can also say "ask Bolt …" to the View Assist device.

![Bolt on a 1280×800 tablet](screenshots/tablet-1280x800.jpg)

| Echo Show 5 (960×480) | Portrait, Galaxy theme | PC asleep |
| --- | --- | --- |
| ![](screenshots/echo-show-5-960x480.jpg) | ![](screenshots/portrait-galaxy-600x960.jpg) | ![](screenshots/pc-asleep-1024x600.jpg) |

## How it connects

Nothing new is opened on your PC. Bolt already talks to Home Assistant (Menu → Settings → Connections → Home Assistant),
and this uses that same link, from the PC out to Home Assistant:

```
 View Assist screen ──(HA dashboard)──▶ Home Assistant ◀──(Bolt's HA token, REST + WebSocket)── Bolt on your PC
   bolt-card.js        reads sensor.bolt, sensor.bolt_art                     plugin: bolt_display
                       writes input_text.bolt_ask
```

- **PC → HA.** The plugin keeps `sensor.bolt` up to date: his name, theme colours, what he just said, the chat with the
  screen and your next 8 reminders. It sends a heartbeat every 45 s, so the card can tell when the PC is off.
  `sensor.bolt_art` holds his pictures, about 2 KB, and is only sent again when his look changes or Home Assistant restarts.
- **HA → PC.** The card writes questions into `input_text.bolt_ask`. Any dashboard user can do that; firing an event
  needs an admin. The plugin hears the change over Home Assistant's WebSocket. Admins and automations can also fire an
  event `bolt_ask` with `text`.
- **Answers** go into `sensor.bolt` as `answer` and `answer_id`, which also lets Assist read his answer out.

### What the screen may ask

It's all **off until you tick "Let the display ask me things"**. When it's on, a question from the screen is handled
like one from your phone:

- **Reminders:** "remind me at 6 pm to feed the cat". They go off on the PC, and on your phone if you share with it.
- **Skills that are safe for phones:** weather, calendar, clock, lists, timer and so on. That's the same list as Bot
  friends → your phone → *Let it use my skills*. Skills that act on the PC (lock, volume, closing apps, scripts) answer
  "doesn't work from this screen".
- **Home Assistant devices:** "turn off the kitchen light". Unlocking doors and opening garage doors stay blocked unless
  you allowed them in Connections.
- **Everything else goes to Bolt's chat AI**, with his personality, and the screen keeps its own conversation.

Anyone who can use your Home Assistant dashboards can ask once it's on, so only turn it on if you trust everyone who
uses your Home Assistant.

## Set it up

You need Bolt connected to Home Assistant first: Menu → Settings → **Connections…** → *Home Assistant*.

### 1. Add the plugin to Bolt

1. Zip the `bolt_display` folder, so the zip has `bolt_display/__init__.py` inside.
2. Menu → Skills → **Add a plugin…** and pick the zip.
3. On the Skills page, open **⚙ Settings…** for *View Assist display*:
   - **Let the display ask me things:** tick it to ask from the screen.
   - **Show my upcoming reminders on the display:** on by default.
   - **Show my chats here at the PC on the display too:** off by default. When on, what you type or say at the PC and
     his answers show there too.
   - **Also say the display's answers out loud here:** off by default.
   - **Entity name:** `bolt` gives `sensor.bolt`, `sensor.bolt_art` and `input_text.bolt_ask`. Change it for a second
     Bolt.
4. Press **Test**. It should say `Sent sensor.bolt. input_text.bolt_ask is there.` (that second part comes after step 2).

Type `/display` in Bolt's chat any time to see whether it's sending and listening.

### 2. Add the Home Assistant side

1. Copy [`packages/bolt.yaml`](packages/bolt.yaml) to `/config/packages/bolt.yaml`. If you don't use packages yet, add
   this to `configuration.yaml`:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
   It adds `input_text.bolt_ask` and an automation for "ask Bolt …" / "tell Bolt …" by voice. Assist reads out his answer.
2. Optional, but recommended: keep Bolt's chat out of Home Assistant's history database. In `configuration.yaml`:
   ```yaml
   recorder:
     exclude:
       entities:
         - sensor.bolt
         - sensor.bolt_art
         - input_text.bolt_ask
   ```
   (If you already have a `recorder:` section, add the three entities to it.)
3. Restart Home Assistant.

### 3. Add the card

1. Copy [`www/bolt-card.js`](www/bolt-card.js) to `/config/www/bolt-card.js`.
2. Settings → Dashboards → ⋮ → **Resources** → **Add resource**: URL `/local/bolt-card.js`, type *JavaScript module*. If
   you don't see Resources, turn on *Advanced mode* in your profile first.
3. Refresh the browser (on a View Assist device, restart its app or browser).

### 4. Put it on the View Assist screen

Edit the View Assist dashboard and add a view:

- **URL:** `bolt`, which makes the path `/view-assist/bolt`.
- **View type:** *Panel (single card)*, so the card fills the screen.
- **Card:**
  ```yaml
  type: custom:bolt-card
  ```

To switch a device to it from an automation, use View Assist's navigate action:

```yaml
action: view_assist.navigate
data:
  device: sensor.viewassist_livingroom     # your View Assist device's sensor
  path: /view-assist/bolt
```

The voice automation in `bolt.yaml` has this step commented out. Put your device in and uncomment it to have "ask Bolt …"
bring his screen up.

On a normal dashboard, use `full_screen: false`.

### Card options

| option | default | what it is |
| --- | --- | --- |
| `entity` | `sensor.bolt` | his state |
| `art_entity` | `sensor.bolt_art` | his pictures |
| `ask_entity` | `input_text.bolt_ask` | where questions go |
| `full_screen` | `true` | fill the screen (a View Assist view); `false` in a normal dashboard |
| `quick` | weather, calendar, joke, reminders | the quick-ask buttons |
| `show_chat`, `show_reminders` | `true` | hide either panel |
| `show_clock` | `true` | the clock and date above him |
| `clock_24h` | the screen's language | `true` for 13:45, `false` for 1:45 PM |

## Try it without Home Assistant

[`dev/fake_ha.py`](dev/fake_ha.py) is a tiny stand-in for Home Assistant (it needs `aiohttp`), for trying the card and
plugin on one PC:

```powershell
python view_assist/dev/fake_ha.py --port 8124
```

Then point a **test copy** of Bolt at `http://127.0.0.1:8124`, with the token `dev-token`, and open
`http://127.0.0.1:8124/preview`. It also stands in for Ollama at the same address, so the test Bolt can answer. Don't
point your everyday Bolt at it: the plugin would send your real Home Assistant token there.

## Good to know

- **Home Assistant restarts:** `sensor.bolt` and `sensor.bolt_art` come back within a few seconds of Bolt reconnecting.
- **PC off or asleep:** the card shows him dozing and says "PC is asleep or off" after about 2½ minutes without a heartbeat.
  Asking does nothing until the PC is back, and the voice automation says "Bolt isn't answering".
- **Questions are limited:** 240 characters from the card, 255 through `input_text`.
- **What isn't shown:** his random remarks and chatter at the PC aren't mirrored, only chat, answers and alerts. Pixel
  effects and plugin themes don't play on the screen; a plugin theme shows in its colours only.
- **Files:** `bolt_display/` (the plugin), `www/bolt-card.js` (the card, plain JavaScript, nothing loaded from the
  internet), `packages/bolt.yaml` (the Home Assistant side), and `dev/` (the stand-in and its preview page).
