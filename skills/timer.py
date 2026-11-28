"""Kitchen timers (they pop up like reminders and survive restarts) and a stopwatch."""
import re
import time

from reminders import DURATION, parse_duration

NAME = "Timers & stopwatch"
DESCRIPTION = "Countdown timers that pop up when done, plus a stopwatch."
EXAMPLES = ["set a timer for 10 minutes", "pizza timer 12 minutes", "how long is left on my timer",
            "cancel the timer", "start the stopwatch", "stop the stopwatch"]
PATTERN = re.compile(r"\b(?:timers?|stop ?watch|count ?down)\b", re.I)
PRIORITY = 20
MARK = "⏲️ "
_stopwatch = {"start": None}


def _fmt(secs):
    secs = int(round(secs))
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    parts = [f"{h} hour{'s' * (h != 1)}" if h else "", f"{m} minute{'s' * (m != 1)}" if m else "",
             f"{s} second{'s' * (s != 1)}" if s and not h else ""]
    return " ".join(p for p in parts if p) or "0 seconds"


def run(text, match, ctx):
    t = text.lower()
    bot = ctx.bot
    if re.search(r"stop ?watch", t):
        if re.search(r"\b(?:stop|end|pause|how long|time)\b", t) and _stopwatch["start"]:
            el = time.time() - _stopwatch["start"]
            if re.search(r"\b(?:stop|end|pause)\b", t):
                _stopwatch["start"] = None
                return f"⏱️ Stopwatch stopped at {_fmt(el)}."
            return f"⏱️ {_fmt(el)} so far."
        _stopwatch["start"] = time.time()
        return "⏱️ Stopwatch started. Say \"stop the stopwatch\" when you're done."

    timers = [r for r in bot.reminders if r.get("text", "").startswith(MARK)]
    if re.search(r"\b(?:cancel|stop|delete|clear|remove|kill)\b", t):
        if not timers:
            return "There's no timer running."

        def drop():
            bot.reminders = [r for r in bot.reminders if not r.get("text", "").startswith(MARK)]
            bot.save_reminders()
        ctx.on_ui(drop)
        return f"Cancelled {len(timers)} timer{'s' * (len(timers) != 1)}."
    if re.search(r"\b(?:left|remaining|how (?:long|much))\b", t) and not re.search(DURATION, t, re.I):
        if not timers:
            return "No timers running."
        return " ".join(f"{r['text'][len(MARK):].replace(' is done!', '')}: {_fmt(r['due'] - time.time())} left."
                        for r in sorted(timers, key=lambda r: r["due"]))

    m = re.search(DURATION, t, re.I)
    if not m:
        return "How long? Try \"set a timer for 10 minutes\"."
    d = parse_duration(m.group(0))
    if not d:
        return None
    secs = d.total_seconds()
    label = re.sub(rf"\b(?:set|start|make|a|an|the|for|timer|count ?down|{DURATION})\b", " ", t, flags=re.I)
    label = re.sub(r"\b(?:hey|ok|okay|please|can you|could you|me|my|\w+'s)\b", " ", label)
    label = " ".join(w for w in re.sub(r"[^a-z ]", " ", label).split() if w not in (ctx.bot_name.lower(),))
    label = label.title() if label and len(label) < 25 else ""
    name = f"{label} timer" if label else "Timer"

    def add():
        bot.reminders.append({"due": time.time() + secs, "text": f"{MARK}{name} is done!"})
        bot.reminders.sort(key=lambda r: r["due"])
        bot.save_reminders()
    ctx.on_ui(add)
    return f"⏲️ {name} set for {_fmt(secs)}."
