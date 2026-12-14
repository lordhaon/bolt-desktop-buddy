"""How Bolt feels, for his face: gentle moods only, never extreme.

    content   the usual: soft eyes and a small smile
    happy     after you wave, chat, play or he does a trick (a big smile, ^ ^ eyes)
    curious   just after something new turns up: a reminder, a message, an alert (one eye wider)
    sleepy    late at night, or dozing (half-closed eyes)
    sad       you're at the PC but haven't said hi in hours (droopy brows, a small frown)
    grumpy    for a bit after being dropped or crashing (lowered brows, a flat mouth)

The drawing code shows one of these when nothing else (blinking, being dizzy, a special pose) sets his eyes:
pose["feel"] = one of FEELS. The phone picks the same moods from his food, energy and fun (Pet.kt).
"""
FEELS = ("content", "happy", "curious", "sleepy", "sad", "grumpy")

HAPPY_SECS = 45          # how long a nice moment keeps him smiling
CURIOUS_SECS = 10
GRUMPY_SECS = 15
LONELY_SECS = 3 * 3600   # no hello for this long, while you're at the PC


def pick(now, hour, idle_secs, last_hello, happy_until=0.0, curious_until=0.0, grumpy_until=0.0,
         dozing=False, moods=True):
    """The feel for right now. idle_secs: how long since you touched the mouse or keyboard."""
    if dozing:
        return "sleepy"
    if now < grumpy_until:
        return "grumpy"
    if now < curious_until:
        return "curious"
    if now < happy_until:
        return "happy"
    if moods:                                   # the "Moods" setting: sleepy at night, missing you
        if hour >= 23 or hour < 6:
            return "sleepy"
        if now - last_hello > LONELY_SECS and idle_secs < 600:
            return "sad"
    return "content"


class Feelings:
    """Keeps the moments that change his mood; bot.py tells it what happened."""

    def __init__(self, now):
        self.last_hello = now
        self.happy_until = self.curious_until = self.grumpy_until = 0.0

    def happened(self, what, now):
        if what in ("wave", "dance", "trick", "popcorn", "talk", "pet", "listen"):
            self.last_hello = now
            self.happy_until = now + HAPPY_SECS
            self.grumpy_until = 0.0                # a nice moment cheers him up
        elif what == "alert":
            self.curious_until = now + CURIOUS_SECS
        elif what in ("crash", "drop"):
            self.last_hello = now
            self.grumpy_until = now + GRUMPY_SECS
            self.happy_until = 0.0

    def now(self, now, hour, idle_secs, dozing=False, moods=True):
        return pick(now, hour, idle_secs, self.last_hello, self.happy_until, self.curious_until, self.grumpy_until,
                    dozing, moods)
