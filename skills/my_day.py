"""My day: "what did I do today?", your streak, and the routines Bolt thinks you'd like (from things you do often, when
"Spot things I do often" is on). The counting is in day_log.py and habit_watch.py; this is just what you can say."""
import re

from skills import clean

NAME = "My day"
DESCRIPTION = "What you did today, your streak, and routine ideas from things you do often."
EXAMPLES = ["what did I do today", "how was my day", "what did I do yesterday", "what's my streak", "any routine ideas",
            "make it a routine", "no thanks", "start spotting my habits", "stop spotting my habits", "forget what you've seen"]
PATTERN = re.compile(r"\b(?:day|today|yesterday|streak|routine|habits?|thanks|seen|spot(?:ting)?|ideas?|often)\b", re.I)
PRIORITY = 17
FIRST = True                     # asked before anything else, so wanted() has to be sure

TODAY = re.compile(r"^(?:what (?:did|have) i (?:do|done|get done|achieve)|how (?:was|is|'?s) my day(?: going)?|"
                   r"(?:give me a |a )?(?:recap|summary|sum up|rundown)(?: of)? my day|my day(?: so far)?|day recap|"
                   r"what did i do)(?:\s+(?P<when>today|yesterday|so far))?$", re.I)
YESTERDAY = re.compile(r"^(?:what did i do|how was my day|recap)\s+yesterday$", re.I)
STREAK = re.compile(r"^(?:what'?s|what is|how long is|how'?s|show(?: me)?)\s+my\s+(?:day\s+|daily\s+)?streak$|^my streak$", re.I)
IDEAS = re.compile(r"^(?:any|got any|give me|suggest(?: a| some)?|what are some)\s+(?:routine\s+)?(?:ideas|suggestions|routines)(?:\s+for me)?$|"
                   r"^what do i do (?:a lot|often)$|^suggest a routine$|^what (?:routines|habits) (?:could|should) i (?:make|automate)$", re.I)
MAKE = re.compile(r"^(?:yes,?\s+)?(?:make (?:it|that|this) (?:a|into a) routine|make (?:that|the) routine|do it|yes,? make (?:it|that|one))$", re.I)
NO = re.compile(r"^(?:no,? thanks?(?: you)?|not (?:that|this) one|don'?t suggest that(?: again)?|no,? don'?t)$", re.I)
ON = re.compile(r"^(?:start|turn on)\s+(?:spotting|watching|learning)\s+(?:my\s+)?(?:habits|what i do)$", re.I)
OFF = re.compile(r"^(?:stop|turn off)\s+(?:spotting|watching|learning)\s+(?:my\s+)?(?:habits|what i do)$", re.I)
FORGET = re.compile(r"^forget (?:what you'?ve seen|my (?:pc )?habits|what i do)$", re.I)


def _t(text):
    return clean(text).strip().rstrip(".!?").strip()


def wanted(text, match, ctx):
    t = _t(text)
    if ctx.phone and not (TODAY.match(t) or YESTERDAY.match(t) or STREAK.match(t)):
        return False
    if (MAKE.match(t) or NO.match(t)) and not getattr(ctx.bot, "habit_offer", None):
        return False                     # a "no thanks" to something else
    return any(r.match(t) for r in (TODAY, YESTERDAY, STREAK, IDEAS, MAKE, NO, ON, OFF, FORGET))


def run(text, match, ctx):
    from datetime import date, timedelta
    b = ctx.bot
    if not hasattr(b, "day_log"):
        return "I'm still waking up. Ask me again in a moment."
    t = _t(text)
    m = TODAY.match(t)
    if YESTERDAY.match(t) or (m and (m.group("when") or "").lower() == "yesterday"):
        return ctx.call_ui(lambda: b.day_summary(date.today() - timedelta(days=1)))
    if m:
        return ctx.call_ui(lambda: b.day_summary())
    if STREAK.match(t):
        s, best = b.day_log.streak(), b.day_log.data["best"]
        if not s:
            return "No streak yet. Do one real thing today (a focus session, a reminder, a habit or a note) and it starts!"
        nxt = next((n for n in sorted(__import__("day_log").MILESTONES) if n > s), None)
        return (f"🔥 {s} day{'s' * (s != 1)} in a row" + (" (your best!)" if s >= best else f" (best: {best})") + "."
                + (f" {nxt - s} more for a bonus." if nxt else ""))
    if ON.match(t) or OFF.match(t):
        on = bool(ON.match(t))
        b.cfg["habit_watch"] = on
        ctx.call_ui(lambda: b._save_cfg(b.cfg))
        return ("👀 Okay! I'll notice which apps you open and when (only on this PC: no window titles, nothing you type). "
                "After a few days I'll suggest routines." if on else "Okay, I've stopped. Say \"forget what you've seen\" to wipe it too.")
    if FORGET.match(t):
        b.habit_watch.forget()
        return "🧹 Forgotten: the apps I'd seen you open, and your time in each."
    if MAKE.match(t):
        s = b.habit_offer
        try:
            name = ctx.call_ui(lambda: b.make_habit_routine(s))
        except Exception as e:
            return f"I couldn't make it: {e}"
        how = {"time": "It runs by itself then.", "unlock": "It runs when you unlock the PC."}.get(s["kind"], f"Say \"{name}\" to run it.")
        return f"✅ Made a routine called \"{name}\". {how} Change it in Menu → Routines."
    if NO.match(t):
        b.no_habit(b.habit_offer)
        return "Okay, I won't suggest that one again."
    if IDEAS.match(t):
        if not b.cfg.get("habit_watch"):
            return ("I'm not watching for habits. Say \"start spotting my habits\" (or turn on Menu → Settings → "
                    "Spot things I do often) and after a few days I'll have ideas.")
        ideas = b.habit_watch.suggestions()
        if not ideas:
            opens, days = b.habit_watch.count()
            return f"Nothing yet: I've seen {opens} app{'s' * (opens != 1)} opened over {days} day{'s' * (days != 1)}. I need a few more days."
        b.habit_offer = ideas[0]
        more = "".join(f"\n• {s['text']}" for s in ideas[1:4])
        return f"💡 {ideas[0]['text']} Say \"make it a routine\" or \"no thanks\"." + (f"\nOther ideas (in Menu → Settings):{more}" if more else "")
    return None
