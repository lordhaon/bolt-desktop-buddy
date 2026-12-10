"""Your day without Qt: streaks and their coins (day_log.py), spotting habits (habit_watch.py), and two bot friends sharing a
notepad page (page_share.py, with a pretend link between them). Run: python tests/buddy_day_unit.py"""
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import day_log, habit_watch as hw, notes as N, page_share, pet_core

tmp = Path(tempfile.mkdtemp())

# ---------------------------------------------------------------- streaks
today = [date(2026, 12, 1)]
log = day_log.DayLog(tmp / "day_log.json", today=lambda: today[0])
assert log.streak() == 0
assert log.add("dm") is None and log.streak() == 0, "a message isn't a real thing for the streak"
assert log.add("focus") is None and log.streak() == 1
log.add("focus_min", 25)
today[0] += timedelta(days=1)
assert log.streak() == 1, "yesterday counts until today's done"
assert log.add("reminder") is None and log.streak() == 2
today[0] += timedelta(days=1)
hit = log.add("note")
assert hit == (3, 10, 15), hit                  # 3 days: 10 coins, 15 XP
assert log.add("note") is None, "paid once"
today[0] += timedelta(days=2)
assert log.streak() == 0, "a day missed: back to nothing"
log.add("habit")
assert log.streak() == 1 and log.data["best"] == 3
s = log.summary(date(2026, 12, 3))
assert "2 notes written" in s, s
s = log.summary(date(2026, 12, 1))
assert "1 focus session (25 min)" in s, s
log.app_minutes("VS Code", 95)
log.app_minutes("Spotify", 20)
assert "VS Code (1h 35m)" in log.summary(), log.summary()
log.forget_apps()
assert "VS Code" not in log.summary()
again = day_log.DayLog(tmp / "day_log.json", today=lambda: today[0])
assert again.streak() == 1 and again.data["best"] == 3, "saved"

pet = pet_core.empty()
c0 = pet_core.status(pet)[3]
pet_core.give(pet, "pc", 10)
assert pet_core.status(pet)[3] == c0 + 10
merged = pet_core.merge(pet, pet_core.empty())
assert pet_core.status(merged)[3] == c0 + 10, "coins from a streak survive a sync"

# ---------------------------------------------------------------- spotting habits
_d = date.today() - timedelta(days=16)
_d -= timedelta(days=_d.weekday())
mon = datetime(_d.year, _d.month, _d.day).timestamp()   # a Monday, a couple of weeks ago
DAY = 86400
ev = []
for d in range(10):                                     # two weeks of weekdays
    t0 = mon + (d + 2 * (d // 5)) * DAY
    ev.append([t0 + 8 * 3600 + 55 * 60 + d * 60, "unlock"])
    ev.append([t0 + 8 * 3600 + 57 * 60 + d * 60, "open", "slack.exe"])          # right after unlocking
    ev.append([t0 + 9 * 3600 + (d % 3) * 300, "open", "spotify.exe"])           # around 9
    ev.append([t0 + 14 * 3600, "open", "code.exe"])
    ev.append([t0 + 14 * 3600 + 90, "open", "chrome.exe"])                      # together
    ev.append([t0 + 15 * 3600 + d * 997, "open", "explorer.exe"])               # Windows' own: never
for d in range(2):
    ev.append([mon + d * 7 * DAY + 20 * 3600, "open", "steam.exe"])              # only twice: not a habit
now = mon + 13 * DAY + 23 * 3600
got = hw.suggest(ev, now=now)
keys = {s["key"]: s for s in got}
print(" ", [s["text"] for s in got])
assert "unlock:slack.exe" in keys, keys
sp = next(s for s in got if s["apps"] == ["spotify.exe"])
assert sp["kind"] == "time" and sp["days"] == "1111100" and 8 * 60 + 50 <= sp["at"] <= 9 * 60 + 5, sp
assert "weekdays" in sp["text"] and "Spotify" in sp["text"]
both = [s for s in got if set(s["apps"]) == {"chrome.exe", "code.exe"}]
assert len(both) == 1 and both[0]["kind"] == "time" and "VS Code and Chrome" in both[0]["text"], got     # opened at the same time: one routine
assert not any("explorer.exe" in s["apps"] or "steam.exe" in s["apps"] for s in got)
assert not any(s["kind"] == "time" and s["apps"] == ["slack.exe"] for s in got), "one kind per app"
assert "unlock:slack.exe" not in {s["key"] for s in hw.suggest(ev, no=["unlock:slack.exe"], now=now)}
name, steps, trig = hw.routine_for(sp, [{"name": "Spotify"}])
assert steps == ["open Spotify"] and trig["kind"] == "time" and trig["at"] == sp["at"] and trig["days"] == "1111100", (name, trig)
name, steps, trig = hw.routine_for(keys["unlock:slack.exe"])
assert steps == ["open Slack"] and trig["kind"] == "unlock" and name == "open Slack when I unlock"
assert hw.suggest(ev[:8], now=now) == [], "not enough days yet"
assert both[0]["key"] not in {s["key"] for s in hw.suggest(ev, no=[both[0]["key"]], now=now)}, "a merged idea turned down stays down"

w = hw.HabitWatch(tmp / "habit_watch.json", log)
w.data["ev"] = [e for e in ev]
w._save()
assert w.count()[0] > 30
w.drop("unlock:slack.exe")
assert "unlock:slack.exe" not in {s["key"] for s in hw.HabitWatch(tmp / "habit_watch.json").suggestions()}
w.forget()
assert w.count() == (0, 0)

# ---------------------------------------------------------------- two friends sharing a page
class Link:
    """A pretend bot link: _call() hands the request straight to the other friend (with their notes file in place)."""
    def __init__(self, me, name):
        self.id, self.name, self.friends, self.peers, self.up = me, name, {}, {}, True

    def display(self, fid):
        return self.peers[fid][2]

    def is_online(self, fid):
        return self.up

    def _call(self, fid, path, obj, timeout=0):
        if not self.up:
            raise OSError("away")
        share, notes_path, _ = self.peers[fid]
        mine = N.PATH
        N.PATH = notes_path
        try:
            return share.receive(self.id, obj)
        finally:
            N.PATH = mine


def as_(who):
    N.PATH = who[1]


A = (Link("aaaa", "Alex"), tmp / "a_notes.json")
B = (Link("bbbb", "Sam"), tmp / "b_notes.json")
events = []
sa = page_share.PageShare(tmp / "a_shared.json", A[0], on_event=lambda *e: events.append(("A",) + (e[0], e[2])))
sb = page_share.PageShare(tmp / "b_shared.json", B[0], on_event=lambda *e: events.append(("B",) + (e[0], e[2])))
A[0].friends = {"bbbb": {}, "phone": {"share": True}}
B[0].friends = {"aaaa": {}}
A[0].peers = {"bbbb": (sb, B[1], "Sam")}
B[0].peers = {"aaaa": (sa, A[1], "Alex")}
assert set(sa.friends()) == {"bbbb"}, "not your own devices"
assert sa.find_friend("sam") == "bbbb"

as_(A)
groceries = N.add("Groceries\n• eggs")
private = N.add("My diary")
sa.share(groceries["id"], "bbbb")
assert sa.tick() == 1
as_(B)
got = {n["id"]: n for n in N.everything()}
assert got[groceries["id"]]["text"] == "Groceries\n• eggs" and private["id"] not in got
assert ("B", "new", "Alex") in events and sb.who(groceries["id"]) == "Alex"
assert sb.tick() == 0, "nothing to send back"
time.sleep(0.01)
N.update(groceries["id"], "Groceries\n• eggs\n• milk")           # Sam writes on it
assert sb.tick() == 1
as_(A)
assert next(n for n in N.everything() if n["id"] == groceries["id"])["text"].endswith("milk")
assert ("A", "changed", "Sam") in events
assert sa.tick() == 0, "no echo"
# Sam can't write on Alex's other notes
r = sa.receive("bbbb", {"page": {"id": private["id"], "text": "hacked", "c": 1, "u": 10 ** 13}})
assert r["ok"] is False and next(n for n in N.everything() if n["id"] == private["id"])["text"] == "My diary"
# Sam's away: Alex's change waits, then goes
A[0].up = False
time.sleep(0.01)
N.update(groceries["id"], "Groceries\n• eggs\n• milk\n• bread")
assert sa.tick() == 0
A[0].up = True
assert sa.tick() == 1
as_(B)
assert next(n for n in N.everything() if n["id"] == groceries["id"])["text"].endswith("bread")
# Alex stops sharing: Sam keeps the copy
as_(A)
sa.unshare(groceries["id"])
time.sleep(0.3)
as_(B)
assert groceries["id"] in {n["id"] for n in N.everything()} and not sb.shared_with(groceries["id"])
assert ("B", "left", "Alex") in events
# a page torn out stops being shared
as_(A)
p2 = N.add("Trip plan")
sa.share(p2["id"], "bbbb")
sa.tick()
N.delete(p2["id"])
sa.tick()
assert p2["id"] not in sa.data
print("BUDDY DAY UNIT OK")
