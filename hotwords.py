"""Names Whisper should expect, so "Jellyfin" isn't heard as "jelly fin" or "Jonathan".

From your apps (Start menu), the sites you use most (bookmarks and history, websites.py), Bolt's name and anything you
add in config ("stt_words": ["Jellyseerr", "CasaOS"]). They're given to Whisper as "hotwords" on this PC only.
Turn it off with "stt_hotwords": false.
"""
import re

COMMON = set("""
a an and the of for to in on at by with from my your our new old pro plus lite free beta app apps application desktop
microsoft windows google apple adobe office update updater updates setup install installer uninstall uninstaller remove
help readme documentation docs manual guide release notes license settings control panel tool tools toolkit utility
utilities manager center centre service services system file files folder explorer player media video audio music
photo photos image images viewer editor reader studio launcher client server web online home page sign login account
version edition x64 x86 bit runtime driver drivers support assistant agent helper command prompt shell terminal console
store game games network connection remote browser chrome edge firefox mozilla internet mail email calendar notes
camera clock calculator maps weather news phone your welcome dashboard discover search youtube watch
""".split())


def words_from(names, limit):
    out, seen = [], set()
    for n in names:
        for w in re.findall(r"[A-Za-z][A-Za-z'+]{3,}", n or ""):
            k = w.lower()
            if k in COMMON or k in seen or len(k) > 20:
                continue
            seen.add(k)
            out.append(w)
            if len(out) >= limit:
                return out
    return out


def build(bot_name, apps, sites, extra=()):
    """One string of names for Whisper (about 100 words at most)."""
    picked = list(extra) + [bot_name]
    short = [t for t, u, v in sorted(sites, key=lambda s: -s[2]) if t and len(t.split()) <= 3 and v >= 3]   # site names, not page titles
    picked += words_from(short[:300], 40)
    picked += words_from([a["name"] for a in apps], 60)
    seen, out = set(), []
    for w in picked:
        if w and w.lower() not in seen:
            seen.add(w.lower())
            out.append(w)
    return " ".join(out[:100])
