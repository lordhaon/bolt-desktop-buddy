"""Coin flips, dice, random numbers, magic 8-ball, rock-paper-scissors."""
import random
import re

NAME = "Games of chance"
DESCRIPTION = "Flip a coin, roll dice, pick a number, magic 8-ball, rock-paper-scissors."
EXAMPLES = ["flip a coin", "roll a d20", "roll 2 dice", "pick a number between 1 and 50",
            "magic 8 ball, will I win the lottery", "rock paper scissors"]
PATTERN = re.compile(r"\b(?:flip a coin|coin ?(?:flip|toss)|heads or tails|roll (?:a |an |the |\d+ )?(?:d\d+|dic?e)|"
                     r"pick a (?:random )?number|random number|magic ?8|8[- ]?ball|eight ball|rock,? paper,? scissors?)\b", re.I)
PRIORITY = 30

EIGHT = ["It is certain.", "Without a doubt.", "You may rely on it.", "Yes, definitely.", "Most likely.",
         "Outlook good.", "Signs point to yes.", "Reply hazy, try again.", "Ask again later.",
         "Better not tell you now.", "Cannot predict now.", "Don't count on it.", "My sources say no.",
         "Outlook not so good.", "Very doubtful.", "My circuits say… absolutely not."]


def run(text, match, ctx):
    t = text.lower()
    if re.search(r"coin|heads or tails", t):
        side = random.choice(["Heads", "Tails"])
        return f"🪙 *flip* … {side}!" if random.random() > 0.01 else "🪙 It landed on its EDGE. That never happens!"
    m = re.search(r"roll (?:(\d+) |a |an |the )?(?:d(\d+)|dic?e)", t)
    if m:
        n = min(int(m.group(1) or 1), 20)
        sides = int(m.group(2) or 6)
        rolls = [random.randint(1, sides) for _ in range(n)]
        if n == 1:
            extra = " Natural 20!" if sides == 20 and rolls[0] == 20 else " Ouch, a 1." if rolls[0] == 1 and sides >= 6 else ""
            return f"🎲 You rolled a {rolls[0]}.{extra}"
        return f"🎲 {' + '.join(map(str, rolls))} = {sum(rolls)}"
    m = re.search(r"(?:between|from)\s+(-?\d+)\s+(?:and|to)\s+(-?\d+)", t)
    if re.search(r"number", t):
        lo, hi = (int(m.group(1)), int(m.group(2))) if m else (1, 100)
        lo, hi = min(lo, hi), max(lo, hi)
        return f"🔢 {random.randint(lo, hi)}"
    if re.search(r"8|eight", t):
        return "🎱 " + random.choice(EIGHT)
    if "rock" in t:
        mine = random.choice(["rock", "paper", "scissors"])
        yours = next((w for w in ("rock", "paper", "scissors") if re.search(rf"\bi (?:pick|choose|play|go with)? ?{w}\b", t)), None)
        if not yours:
            return f"✊✋✌️ I pick {mine}! (Next time tell me yours: \"rock paper scissors, I pick rock\".)"
        beats = {"rock": "scissors", "paper": "rock", "scissors": "paper"}
        result = "Tie!" if mine == yours else "You win!" if beats[yours] == mine else "I win! Beep boop."
        return f"✊✋✌️ You: {yours}, me: {mine}. {result}"
    return None
