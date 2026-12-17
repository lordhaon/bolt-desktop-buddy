"""The phrases from a real chat: "Close, Jonathan." / "Yes, close, Jelly Finn." / "In Chrome, can you open Jellyfin?".

No windows are opened or closed: open apps, tabs and history are faked.
"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from bot import tidy_command  # noqa: E402
import websites  # noqa: E402
from skills import close_app, web_open  # noqa: E402

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(("ok  " if ok else "FAIL"), name, "->", repr(got), "" if ok else f"(wanted {want!r})")


# speech-to-text clutter
for said, want in [("Yes, close, Jelly Finn.", "close Jelly Finn."), ("Close, Jellyfin.", "Close Jellyfin."),
                   ("Okay, open notepad", "open notepad"), ("yes", "yes"), ("So I was thinking", "So I was thinking"),
                   ("In Chrome, can you open Jellyfin?", "In Chrome can you open Jellyfin?")]:
    check(f"tidy {said!r}", tidy_command(said), want)

# closing: an app with a window, named the way Whisper splits it
JF = {"jellyfinmediaplayer.exe": {"name": "Jellyfin Media Player", "names": {"Jellyfin Media Player", "jellyfinmediaplayer"},
                                  "hwnds": [1], "pids": {1}}}
for q, want in [("jelly fin", "jellyfinmediaplayer.exe"), ("Jelly Finn", "jellyfinmediaplayer.exe"),
                ("jellyfin", "jellyfinmediaplayer.exe"), ("Jonathan", None), ("jelly", "jellyfinmediaplayer.exe"), ("it", None)]:
    check(f"close find {q!r}", close_app.find(q, JF), want)
m = close_app.PATTERN.match("close Jelly Finn.")
check("close pattern after tidy", m and m.group(2), "Jelly Finn")
m = close_app.PATTERN.match("close the Jellyfin tab in Chrome")
check("close tab pattern", m and m.group(2), "Jellyfin")

# a tab is closed only after "yes"
close_app.open_apps = lambda: {"chrome.exe": {"name": "Google Chrome", "names": {"chrome"}, "hwnds": [2], "pids": {2}}}
tab = {"hwnd": 2, "name": "Jellyfin - Google Chrome", "browser": "chrome.exe"}
websites.find_tab = lambda q, browser="": tab if websites.matches(q, "Jellyfin") else None
closed = []
websites.close_tab = lambda t: closed.append(t["name"])
asked = []
ctx = types.SimpleNamespace(bot=types.SimpleNamespace(), confirm=lambda q, fn: (asked.append(q), fn)[1])
m = close_app.PATTERN.match("close Jelly Finn")
check("close tab wanted", close_app.wanted("close Jelly Finn", m, ctx), True)
fn = close_app.run("close Jelly Finn", m, ctx)
check("close tab asks first", (asked[-1], closed), ("🌐 Close the Jellyfin tab in Chrome?", []))
check("close tab on yes", (fn(), closed), ("🌐 Closed the Jellyfin tab.", ["Jellyfin - Google Chrome"]))
m = close_app.PATTERN.match("close Jonathan")
check("unknown name isn't taken", close_app.wanted("close Jonathan", m, ctx), False)

# opening a site in a browser
websites.known_sites = lambda max_age=300: [("Jellyfin", "http://media.home.lan/web/#/home.html", 40),
                                            ("Some video", "https://www.youtube.com/watch?v=1", 9)]
websites.find_tab = lambda q, browser="": None
opened = []
websites.open_url = lambda url, browser="": opened.append((url, browser))
apps = [{"name": "Jellyfin Media Player"}, {"name": "Google Chrome"}]
ctx = types.SimpleNamespace(bot=types.SimpleNamespace(apps=apps))
for text, want_wanted, want_open in [
        ("In Chrome can you open Jellyfin?", True, ("http://media.home.lan/web/#/home.html", "chrome")),
        ("open jelly fin in chrome", True, ("http://media.home.lan/web/#/home.html", "chrome")),
        ("go to youtube", True, ("https://www.youtube.com/", "")),
        ("open jelly fin", False, None),                     # the app comes first
        ("open my menu", False, None)]:
    m = web_open.PATTERN.match(text)
    w = bool(m) and web_open.wanted(text, m, ctx)
    check(f"web wanted {text!r}", w, want_wanted)
    if w:
        opened.clear()
        web_open.run(text, m, ctx)
        check(f"web opens {text!r}", opened[-1] if opened else None, want_open)

print("FAILED" if fails else "all ok", fails)
sys.exit(1 if fails else 0)
