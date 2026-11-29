"""TEMPLATE: copy this file to a name without the leading underscore (e.g. greet_dog.py),
edit it, then right-click Bolt -> Menu… -> Skills -> Reload skills.

Files starting with "_" are ignored, so this one does nothing until you copy it.
"""
import random
import re

NAME = "Dog greeter"                                   # shown in the Skills window
DESCRIPTION = "Says hi to your dog."                    # one line about what it does
EXAMPLES = ["say hi to the dog", "greet my dog"]        # what to say to use it
PATTERN = re.compile(r"\b(?:say hi|greet)\b.*\bdog\b", re.I)   # when to run
PRIORITY = 50                                           # lower runs first if several skills match


def run(text, match, ctx):
    """Runs on a background thread. Return what Bolt should say, or None to let the chat AI answer instead.

    ctx.settings   -> dict stored in config.json for this skill (call ctx.save() after changing it)
    ctx.ask_ai(p)  -> ask the AI a one-off question and get the text back
    ctx.on_ui(fn)  -> run fn on the UI thread (to make Bolt do something, e.g. ctx.on_ui(lambda: ctx.bot.do_trick("dance")))
    ctx.data_dir   -> a folder for your skill's files
    """
    name = ctx.settings.get("dog_name", "good doggo")
    if random.random() < 0.3:
        ctx.on_ui(lambda: ctx.bot.do_trick("dance"))
    return random.choice([f"Hi {name}! *beep boop wag*", f"Who's a good {name}? You are!"])
