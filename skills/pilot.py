"""Pilot: "pilot: open Calculator and add 12 and 30". A red pointer clicks through it on your PC (pilot.py at the top level).

Esc twice or moving your mouse stops it. He asks "yes?" before anything that sends, buys, deletes or shuts down. Not from
your phone, Telegram or Discord, and not from routines.
"""
import re

NAME = "Pilot"
DESCRIPTION = "Does things on your PC for you: a red pointer clicks and types while you watch (Esc twice stops it)."
EXAMPLES = ["pilot: open Calculator and add 12 and 30", "pilot: open Notepad and write a shopping list",
            "take over and turn on dark mode in Settings"]
FIRST = True
PRIORITY = 10
PATTERN = re.compile(r"^(?:please\s+)?(?:(?:pilot|autopilot)(?:\s+mode)?|take\s+(?:over|control)(?:\s+of\s+my\s+pc)?)"
                     r"(?:\s*[:,]\s*|\s+(?:and\s+|to\s+)?)(?P<goal>.{3,})$|^(?:pilot|autopilot)(?:\s+mode)?\W*$", re.I)


def run(text, match, ctx):
    goal = (match.group("goal") or "").strip()
    bot = ctx.bot
    if not bot.cfg.get("pilot_enabled", True):
        return "Pilot is off (\"pilot_enabled\" in config)."
    if not goal:
        return ("🎯 Pilot: tell me what to do on your PC and I'll do it while you watch. Say \"pilot: open Calculator and "
                "add 12 and 30\". Press Esc twice or move your mouse to stop me.")
    if ctx.phone or ctx.auto or getattr(bot, "_tg", None) is not None:
        return "🎯 I only take over your PC when you ask me at the PC itself."
    if bot.cfg.get("provider") == "none":
        return "Pilot needs a chat AI. Right-click me → Menu → Settings → Setup… to pick one."
    import pilot
    import safety
    safety.log_action("pilot", f"started: {goal}", "you")
    try:
        p = pilot.Pilot(bot, goal, ctx.call_ui, ctx.confirm, lambda t: ctx.on_ui(lambda: bot.say(t, 4, voice=False)))
    except Exception as e:
        return f"Pilot can't see your windows on this PC: {e}"
    ctx.on_ui(lambda: bot.say("🎯 Taking over! Press Esc twice or move your mouse to stop me.", 4))
    return p.run()
