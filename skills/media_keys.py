"""Play/pause, skip and volume, by pressing the media keys for you (works with Spotify, YouTube, etc.)."""
import ctypes
import re
import time

from skills import clean

NAME = "Music & volume"
DESCRIPTION = "Pause/play, next/previous track, volume up/down, mute, set volume."
EXAMPLES = ["pause the music", "next song", "previous track", "turn it up", "volume down", "mute",
            "set the volume to 30"]
PATTERN = re.compile(r"\b(?:pause|resume|play|next|skip|previous|volume|louder|quieter|softer|mute|unmute|turn (?:it|the volume) (?:up|down))\b", re.I)
PRIORITY = 30

VK = {"play": 0xB3, "next": 0xB0, "prev": 0xB1, "mute": 0xAD, "down": 0xAE, "up": 0xAF}
FULL = re.compile(
    r"^(?P<play>(?:pause|resume|play|unpause|stop)(?: (?:the )?(?:music|song|video|track|playback|it|spotify|audio))?)$"
    r"|^(?P<next>(?:next|skip)(?: (?:this )?(?:song|track|one|it))?|skip (?:this|it))$"
    r"|^(?P<prev>(?:previous|last|go back)(?: (?:a )?(?:song|track|one))?)$"
    r"|^(?P<up>(?:turn (?:it|the volume|volume|the music) up|volume up|louder|(?:make it |a bit |little )?louder|crank it(?: up)?))$"
    r"|^(?P<down>(?:turn (?:it|the volume|volume|the music) down|volume down|quieter|softer|(?:make it |a bit |little )?(?:quieter|softer)))$"
    r"|^(?P<mute>(?:un)?mute(?: (?:the )?(?:sound|audio|volume|music|pc|computer))?)$"
    r"|^set (?:the )?volume (?:to |at )?(?P<set>\d{1,3})\s*(?:%|percent)?$", re.I)


def press(vk, times=1):
    for _ in range(times):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        if times > 1:
            time.sleep(0.01)


def run(text, match, ctx):
    t = clean(text).lower().strip(" .!?")
    m = FULL.match(t)
    if not m:
        return None                       # "play some jazz", "what's next?" ... not a key press
    if m.group("set"):
        n = max(0, min(100, int(m.group("set"))))
        press(VK["down"], 50)             # each key press is 2%
        press(VK["up"], round(n / 2))
        return f"🔊 Volume set to {n}%."
    for key, line in (("play", "⏯️ Play/pause."), ("next", "⏭️ Next!"), ("prev", "⏮️ Going back."),
                      ("up", "🔊 Louder!"), ("down", "🔉 Quieter."), ("mute", "🔇 Mute toggled.")):
        if m.group(key):
            press(VK[key], 5 if key in ("up", "down") else 1)
            return line
    return None
