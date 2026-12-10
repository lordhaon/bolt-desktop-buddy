"""The shared pet: XP, level, coins, hats and decorations, the same on every device. No Qt (the phone has these rules in Pet.kt).

Each device only ever adds to its own counters (XP earned, coins earned, coins spent), and merging keeps the bigger of
each, so nothing is counted twice or lost however often, or in whatever order, devices sync. Level and coins are worked out:
  {"led": {device: {"x": xp, "c": coins earned, "s": coins spent}},  "own": [things bought],
   "hat": {"v": key, "u": when}, "decos": {"v": [keys], "u": when}, "best": {game: score}, "gift": "2026-11-28"}
"""
import re

START_COINS = 20
HATS = [("bow", "Bow", "🎀", 30), ("flower", "Flower", "🌼", 40), ("party", "Party hat", "🎉", 50),
        ("cap", "Cap", "🧢", 70), ("top", "Top hat", "🎩", 120), ("crown", "Crown", "👑", 300)]
_DEV = re.compile(r"[0-9a-z]{4,40}")
_KEY = re.compile(r"[a-z_]{1,20}")
_DAY = re.compile(r"\d{4}-\d\d-\d\d")
_MAX = 10 ** 7


def need(level):
    """XP to get from this level to the next."""
    return 40 + level * 20


def level_of(total):
    """(level, XP into it) for all the XP ever earned."""
    level = 1
    while total >= need(level):
        total -= need(level)
        level += 1
    return level, total


def bonus(level):
    """Coins paid out by every level up so far: 10 x the new level each time."""
    return 5 * level * (level + 1) - 10


def empty():
    return {"led": {}, "own": [], "best": {}, "gift": ""}


def _int(v):
    return min(v, _MAX) if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0


def _ms(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 10 ** 14 else None


def _keys(v):
    return sorted({k for k in v if isinstance(k, str) and _KEY.fullmatch(k)})[:100] if isinstance(v, list) else []


def clean(v):
    out = empty()
    if not isinstance(v, dict):
        return out
    for dev, e in (list(v["led"].items()) if isinstance(v.get("led"), dict) else []):
        if _DEV.fullmatch(str(dev)) and isinstance(e, dict) and len(out["led"]) < 30:
            out["led"][dev] = {k: _int(e.get(k)) for k in ("x", "c", "s")}
    out["own"] = _keys(v.get("own"))
    for k in ("hat", "decos"):
        e = v.get(k)
        if isinstance(e, dict) and _ms(e.get("u")) is not None:
            val = e.get("v")
            if k == "decos":
                out[k] = {"v": _keys(val), "u": e["u"]}
            elif val == "" or (isinstance(val, str) and _KEY.fullmatch(val)):
                out[k] = {"v": val, "u": e["u"]}
    if isinstance(v.get("best"), dict):
        out["best"] = {k: _int(n) for k, n in list(v["best"].items())[:50] if isinstance(k, str) and _KEY.fullmatch(k)}
    if isinstance(v.get("gift"), str) and _DAY.fullmatch(v["gift"]):
        out["gift"] = v["gift"]
    return out


def merge(mine, theirs, theirs_win=False):
    out = {"led": {k: dict(e) for k, e in mine["led"].items()}, "own": sorted(set(mine["own"]) | set(theirs["own"])),
           "best": dict(mine["best"]), "gift": max(mine["gift"], theirs["gift"])}
    for dev, e in theirs["led"].items():
        m = out["led"].get(dev, {})
        out["led"][dev] = {k: max(m.get(k, 0), e[k]) for k in ("x", "c", "s")}
    for k, n in theirs["best"].items():
        out["best"][k] = max(out["best"].get(k, 0), n)
    for k in ("hat", "decos"):
        m, t = mine.get(k), theirs.get(k)
        pick = t if t and (not m or t["u"] > m["u"] or (theirs_win and t["u"] == m["u"])) else m
        if pick:
            out[k] = pick
    return out


def total_xp(pet):
    return sum(e["x"] for e in pet["led"].values())


def status(pet):
    """(level, XP into it, XP needed, coins)."""
    level, into = level_of(total_xp(pet))
    coins = START_COINS + bonus(level) + sum(e["c"] - e["s"] for e in pet["led"].values())
    return level, into, need(level), max(0, coins)


def _mine(pet, dev):
    return pet["led"].setdefault(dev, {"x": 0, "c": 0, "s": 0})


def earn(pet, dev, xp):
    """Returns the level if that was a level up, else 0."""
    before = status(pet)[0]
    _mine(pet, dev)["x"] += xp
    after = status(pet)[0]
    return after if after > before else 0


def give(pet, dev, coins):
    """Coins for something you did (a streak), counted as this device's coins earned."""
    if coins > 0:
        _mine(pet, dev)["c"] += int(coins)


def buy(pet, dev, key, price):
    if key in pet["own"] or status(pet)[3] < price:
        return False
    _mine(pet, dev)["s"] += price
    pet["own"] = sorted(set(pet["own"]) | {key})
    return True


def wear(pet, key, now):
    if key and key not in pet["own"]:
        return
    pet["hat"] = {"v": key, "u": max(now, (pet.get("hat") or {}).get("u", 0) + 1)}


def hat(pet):
    return (pet.get("hat") or {}).get("v", "")
