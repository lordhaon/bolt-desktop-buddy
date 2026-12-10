# Writing plugins for Bolt

This guide is for whoever writes a plugin: you, or an AI you paste it to.

**The one rule: never change Bolt's own files.** Not `bot.py`, not `skills/__init__.py`, not `connections.py`, none of them. Updating Bolt replaces all of them, so a change there is lost, and the installed app doesn't even have them as files. Everything a plugin needs goes in the plugin. If something truly can't be done from a plugin, say so instead of sending a patch.

## Where it goes

`%APPDATA%\Bolt\skills\`. Updates never touch that folder.

- `my_plugin.py`, or
- a folder `my_plugin\` with an `__init__.py` (it can `from . import other_file`).

Names are letters, numbers and `_`. Ones starting with `_` are ignored, and `data` and `lib` are taken. To add one: Menu → Skills → **Add a plugin…** (a `.py`, or a `.zip` of the folder). After changing one: **Reload skills**. A plugin with the same name as a built-in skill replaces it.

Bolt is Python 3.11 with PySide6, on Windows. Everything in Python's standard library works. There's no pip in the installed app: use the standard library, or put a pure Python package in `skills\lib\`. `requests` isn't there; use `urllib.request`.

## The smallest one

```python
import re

NAME = "Dog greeter"
DESCRIPTION = "Says hi to your dog."
EXAMPLES = ["say hi to the dog"]
PATTERN = re.compile(r"\bsay hi\b.*\bdog\b", re.I)

def run(text, match, ctx):          # on a background thread
    return "Hi doggo!"              # what Bolt says, or None to let something else answer
```

## What a plugin can have

All optional. A plugin that only uses hooks can leave out `PATTERN` and `run`.

| name | what it is |
|---|---|
| `NAME`, `DESCRIPTION`, `EXAMPLES`, `VERSION`, `AUTHOR` | shown on the Skills page |
| `NEEDS = "2.2.0"` | the oldest Bolt it works on; on an older one he says so instead of failing |
| `PATTERN`, `run(text, match, ctx)` | what to say to use it, and what it does |
| `wanted(text, match, ctx)` | return False to pass on something PATTERN matched. Quick: it runs on the window's thread |
| `PRIORITY = 50` | lower is tried first |
| `FIRST = True` | tried before Home Assistant |
| `SETTINGS` | a settings form (below) |
| `MENU = [("Label", fn)]` | items in the full right-click list (the tray icon, Shift+right-click on him, or clicking him in the middle of the quick wheel); `fn(ctx)`, on a background thread. What it returns is said |
| `COMMANDS = {"todo": fn}` | `/todo buy milk` in the chat calls `fn("buy milk", ctx)`. Bolt's own commands win |
| `make_page(ctx)` | returns a QWidget, shown as a page in the menu. `PAGE = "Title"`, `ICON = "📦"`. Runs on the window's thread |
| `refresh_page(ctx)` | called each time that page is shown |
| `EVENTS = {"dm": "a new DM"}` | things it can say happened (with `ctx.fire`), offered when a routine is set to start "When a plugin says so" |
| `ROUTINE_ACTIONS = {"post": {...}}` | actions a routine step can do (below) |

### Hooks

| hook | when | thread |
|---|---|---|
| `on_load(ctx)` | Bolt has started, skills were reloaded, or it was turned on | background |
| `on_unload(ctx)` | before a reload, when it's turned off, when Bolt quits | window: be quick |
| `on_message(text, source, ctx)` | the user said or typed something (`source`: `"chat"` or `"voice"`) | background |
| `on_say(text, ctx)` | Bolt said something (not what plugins say with `ctx.say`) | background |
| `on_action(ev, ctx)` | Bolt did something for the user | background |
| `on_cancel()` | the user said "cancel" or "never mind" out loud | window: be quick |
| `on_settings(ctx)` | its settings were saved | background |

`ev` in `on_action` always has `at` (a time) and `source` (`chat`, `voice`, `menu` or `phone`), and is one of:

- `{"skill": key, "text": asked, "reply": said}`: a skill ran. Asking "are you sure?" doesn't count; saying yes does, with the first request as `text`
- `{"kind": "app", "name": ...}`: an app was opened
- `{"kind": "ha", "text": ..., "reply": ...}`: Home Assistant did something
- `{"kind": "reminder", "what": ..., "due": ..., "repeat": ...}`: a reminder was made
- `{"kind": "run", "what": "app" | "routine" | "script" | "shortcut", "name": ...}`: a phone started something
- `{"kind": "routine", "name": ..., "trigger": kind, "why": ...}` with `source` `"trigger"`: a routine started by itself
- `{"kind": "event", "name": "plugin:what", "text": ...}` with `source` `"plugin"`: a plugin called `ctx.fire`

### ctx

| | |
|---|---|
| `ctx.settings`, `ctx.save()` | a dict kept for this plugin; call save after changing it |
| `ctx.data_dir` | a folder for its files (`skills\data`); name them after the plugin |
| `ctx.text`, `ctx.phone`, `ctx.who`, `ctx.auto` | what was asked; whether a phone asked; which one ("" = at the PC); whether nobody did (a routine, a timer, a hook) |
| `ctx.say(text)` | Bolt says it, any time, from any thread |
| `ctx.confirm(question, fn)` | return this from `run` to ask first; `fn()` runs on yes and returns what to say. Use it for anything that deletes, sends or can't be undone |
| `ctx.ask_ai(prompt, system=None)` | one question to the user's AI (slow: not on the window's thread) |
| `ctx.every(secs, fn)`, `ctx.after(secs, fn)` | timers on a background thread, gone when it's reloaded or turned off. Call them in `on_load` |
| `ctx.secret(name)` | one of its saved secrets |
| `ctx.on_ui(fn)`, `ctx.call_ui(fn)` | run something on the window's thread (call_ui waits and returns its result). Anything that touches Qt or `ctx.bot`'s windows needs this |
| `ctx.bot` | Bolt himself. His methods can change between versions, so use the things above where they do the job |
| `ctx.wrap(name, fn, target=None)` | change what one of Bolt's methods does, from `on_load` |
| `ctx.effect(name, secs=None)` | play a pixel effect over him: `confetti`, `poof`, `zap`, `hearts`, `sleep`, `alert`, `sparkle`, `dizzy` or `halo`. The looping ones (hearts, sleep, dizzy, halo) go on for `secs`. Nothing shows if he's hidden or effects are turned off. Any thread. (From [pixelfx](https://github.com/patch-gg/pixelfx), MIT: THIRD_PARTY.md) |
| `ctx.add_effects(folder)` | the plugin's own pixel effects: a folder with `effects.json` and a PNG sprite sheet for each (see *Your own effects and themes* below). Then `ctx.effect("name")` plays one. Gone when it stops. Bolt 2.5.0 |
| `ctx.add_theme(name, spec)` | a theme for the panels, menus, cards and portals, listed in Customize (see below). Gone when it stops. Bolt 2.5.0 |
| `ctx.fire(name, text="")` | something happened (like `"dm"`): routines set to start on `"<plugin>:<name>"` start. `name` is letters, numbers and `_`; `text` is a short note shown with it (never run as a step). Any thread. Check `getattr(ctx, "fire", None)` to work on older Bolts |

### Your own effects and themes

[`buddies/emberwing`](buddies/emberwing) does both: a dragon with fire powers baked from
[pixelfx](https://github.com/patch-gg/pixelfx), and a Dragonfire theme. Copy from it.

**Effects.** `effects.json` has one entry per effect, and each has a sprite sheet `<name>.png` next to it:

| Field | What it is |
| --- | --- |
| `w`, `h`, `n`, `cols`, `fps` | the frame size, how many frames, how many across the sheet, frames a second |
| `loop` | true if it repeats (then `ctx.effect(name, secs)` keeps it going for `secs`) |
| `ox`, `oy` | the point in a frame that sits on him |
| `where` | `"feet"`, `"middle"` or `"head"` |
| `cell` | `[x, y]` on his 18×22 grid instead (as he faces right) |
| `flip` | turn it round when he faces left |
| `move` | `[x, y]`: it travels this many effect pixels a second (a fireball) |

Effects are drawn at the same pixel size as Bolt's own, where pixelfx's 38-pixel stock character is as tall as he is.

**Themes.** `ctx.add_theme("dragonfire", spec)`, where `spec` has:

- `label`, the name shown in Customize.
- `colors`, 21 colours in the same order as the built-in themes (`themes._ROLES`): backgrounds, borders, accents, text,
  buttons.
- `panel`, the speech bubble and panel colours (`border`, `accent`, `text`, `muted`, `name_color`, `bubble`, `bubble_text`,
  `bubble_line`).
- `scene`, 3 colours, and `glows`, 5 colours.
- `portal`, how portals look: `glow`, `hole`, `rings`, `rim` and `spark`.
- `menu`, the app menu: `border`, `search`, `text`, `muted`, `hover`, `press`, plus the words `title`, `prompt`, `typed`,
  `empty` and `footer`.
- `like`, the built-in theme friends and phones see instead.
- `buddies`, the looks (`"animal"`) that "Match buddy" picks it for.
- Optionally, painting hooks that take a QPainter, to replace the built-in decorations:
  - `ground(p, rect, t)`
  - `motes(p, rect, t, flies)`
  - `corners(p, rect, size, top_only)`
  - `sprig(p, w)`
  - `bit(p, x, y, size, angle, k)`
  - `sprout(p, x, y, size, k)`

Phones only have the built-in themes and effects. There, a plugin theme shows as its `like` theme, and its effects don't play.

### Routine actions

A routine step can do something your plugin offers. Menu → Routines → **+ Action…** lists each one as "🧩 Your plugin: label".

```python
ROUTINE_ACTIONS = {
    "post": {"label": "Post to my feed", "ask": "What to post", "changes": True, "run": post_it},   # post_it(value, ctx) -> what to say
    "peek": {"label": "How many new", "changes": False, "run": lambda value, ctx: f"{count()} new"},
}
```

- `run(value, ctx)` runs on a background thread with `ctx.auto` True (and `ctx.phone` when a phone started the routine). Return what to say, or `""`.
- `ask`: the label for a text box the user fills in when adding the step (its `value`); leave it out for none.
- `changes` (default True): it changes or sends something. Then Bolt asks the first time the routine runs it, and leaves it out
  when the routine starts by itself or from a phone unless the user ticked **Allow…** for that routine. Say False only for reading.

`ctx.wrap` is the replacement for patching Bolt:

```python
def on_load(ctx):
    def louder(original, text, *a, **kw):
        return original(text.upper(), *a, **kw)
    ctx.wrap("say", louder)             # ctx.bot.say; pass target= for another object
```

It's undone when the plugin is reloaded or turned off. If it raises, Bolt's own version runs instead, and after three errors it's left out. Methods already connected to a Qt signal may not notice being wrapped; `on_user_message`, `on_heard` and `say` do.

## Settings

Never put a password or key in the file, and never ask the user to type one in the chat. Use a `secret`: it's kept in Windows Credential Manager.

```python
SETTINGS = [
    {"type": "note", "label": "Make a key in your account page, then paste it here."},
    {"key": "url", "label": "Address", "placeholder": "https://help.example.com"},
    {"type": "secret", "secret": "helpdesk_token", "label": "API token"},
    {"key": "watch", "type": "check", "label": "Tell me about new ones", "default": True},
    {"key": "minutes", "type": "number", "label": "Check every", "default": 5, "min": 1, "max": 120, "suffix": " min"},
    {"key": "level", "type": "choice", "label": "Priority", "choices": ["low", "normal", "high"], "default": "normal"},
    {"key": "stores", "type": "multiline", "label": "Stores, one per line"},
]

def check_settings(values, ctx):        # optional: return what's wrong, or None
    if values["url"] and not values["url"].startswith("https://"):
        return "The address should start with https://"

def test_settings(values, ctx):         # optional: adds a Test button (background thread)
    return True, "Connected."           # values["helpdesk_token"] is the saved one if the box is blank
```

They're a tab in Menu → Settings → **Connections…**, and behind **⚙ Settings…** on the Skills page. Values land in `ctx.settings[key]`. Add `"config": "name"` to keep one at the top of config.json instead (not one of Bolt's own settings). Any text or multiline value is a plain string. Any setting may have `help` (a tooltip).

## On the phone

Plugins run on the PC, but one can have a page on the user's Android phone (a game board, a list, a remote). The phone gets it by itself over the encrypted bot link once the plugin is ticked **for phones** on the Skills page, and shows it under **Plugins** (long-press Bolt). A ticked plugin without a page is listed there too, with its `EXAMPLES` as buttons that ask it in the chat.

**Don't run a web server or open a port for this, and don't hand out links.** Use:

```python
NEEDS = "2.3.0"
PHONE_OFFLINE = True                    # optional: the page is any use when the PC can't be reached
PHONE_KIND = "game"                     # optional: a game's page is also under 🎮 Games on the phone's home screen

def phone_page(ctx):                    # the page: one self-contained HTML string, at most 900 KB
    return PAGE_HTML

def phone_call(name, data, ctx):        # the page called Bolt.call(name, data): return something JSON can hold
    if name == "move":
        return play(data["square"], who=ctx.who)
```

The page is plain HTML, CSS and JavaScript in one string. It can't load anything (no scripts, fonts, images or fetches from elsewhere; use inline `<script>`, `<style>`, SVG and `data:` images), can't read files, and can't follow links. It gets a `Bolt` object:

| | |
|---|---|
| `await Bolt.call(name, data)` | ask `phone_call` on the PC. Rejects with an Error if the PC can't be reached or it raised |
| `Bolt.say(text)` | Bolt says it on the phone |
| `Bolt.save(key, value)`, `Bolt.load(key)` | keep something on the phone for this plugin (any JSON, 200 KB in all). `localStorage` doesn't work |
| `Bolt.online()` | whether the PC was reachable a moment ago |
| `Bolt.vibrate(ms)` | a short buzz, up to 200 ms |
| `Bolt.effect(name, secs)` | play a pixel effect over Bolt on the phone, the same names as `ctx.effect` (needs Bolt 2.4.0 on the phone) |
| `Bolt.name` | what the user calls their Bolt |
| `Bolt.close()` | close the page |

Use these CSS variables so it matches the theme: `--bg`, `--deep`, `--field`, `--line`, `--border`, `--accent`, `--text`, `--muted`, `--head` (section headings). Make it work at 360px wide with fingers: big targets, no hover. If it can do its work in JavaScript (a game against the computer), do that and set `PHONE_OFFLINE`, so it plays anywhere; use `Bolt.call` for what needs the PC. `phone_page` is called often, so return the same string each time unless the page really changed (get changing things with `Bolt.call`). It runs on a background thread, and so does `phone_call`; a phone can send anything, so check `data`. `ctx.who` says which phone it is, to keep games apart.

### On Bolt Assist

[Bolt Assist](assist/README.md), the smart-display app, gets the same pages over the same link. Two more kinds are made
for it:

```python
PHONE_KIND = "display"    # a tab of its own on the display, next to Reminders, Today and Home
PHONE_KIND = "face"       # a clock face drawn over the top of Bolt's stage, instead of the built-in clock
```

- **Display pages** sit in the page card on the right, so they get about 380×300 CSS pixels on a phone on its side and
  more on a tablet. Their background is see-through, so the card shows round them. The display flips to them along with its
  own pages every 30 s when nobody's touching it, so make them readable at a glance. `Bolt.close()` goes back to Reminders.
- **Faces** fill the top 58% of the stage, above Bolt, with a see-through background. They're only looked at: a tap on
  one goes to the display, which shows the next face (long-press still dims it at night). Draw with `var(--text)`,
  `var(--muted)` and `var(--accent)`, and keep things moving with `requestAnimationFrame` or `setInterval`.
- Both should set `PHONE_OFFLINE = True` and work things out in JavaScript, so they keep going with the PC off. Put
  settings into the page itself (`phone_page` is called again when they change, and the display fetches the new page
  within 5 minutes).
- On the phone, both kinds are listed under Plugins like any other page.

[`assist/plugins`](assist/plugins) has four to copy from: `analog_face` and `word_clock` (faces), and `countdowns` and
`world_clocks` (pages).

Custom buddies and themes reach Bolt Assist the way they reach the phone: a buddy plugin's look comes over with his
look when the display syncs, and a plugin theme shows as its `like` theme.

## Getting along

- Don't hold up the window's thread: no network, files or sleeping in `wanted`, `make_page`, `on_cancel` or `on_unload`.
- Don't start threads or connect to anything when the file is imported. Do it in `on_load`.
- A reload loads the file again, so keep what matters in files or `ctx.settings`, not module variables. Stop your own threads in `on_unload` (timers stop themselves).
- Give network calls a timeout, and say something useful when they fail.
- Errors are caught and shown on the Skills page under the plugin. If Bolt stops while a plugin is loading, it's left out of the next start; `Bolt.exe --safe` starts without any of them.
- A question Bolt asks out loud should end with `?`: he then keeps listening for the answer without "hey Bolt".
- Don't use names starting with `_` on `ctx` or the bot; they can change.

## When you're done

Give the user one `.py` file (or one `.zip` with the folder), and say: Menu → Skills → Add a plugin…, then ⚙ Settings… if it has any. No edits to Bolt, no diffs.
