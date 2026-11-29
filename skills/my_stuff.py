"""Open my stuff: your own names for apps, folders, files and websites. Saved in skills/data/my_stuff.json."""
import difflib
import json
import os
import re
import webbrowser

import apps as applib
from skills import clean

NAME = "Open my stuff"
DESCRIPTION = "Your own names for apps, folders, files and websites (one name can open several)."
EXAMPLES = ["when I say work mode, open Spotify, Notepad and github.com", "remember what I copied as my game folder",
            "open my game folder", "start work mode", "what can you open", "forget the shortcut work mode"]
PATTERN = re.compile(r"\w")
PRIORITY = 15
FIRST = True                     # asked before anything else, so wanted() has to be sure

OPEN = re.compile(r"^(?:open|start|launch|run|pull up|show(?: me)?|go to)\s+(?:up\s+)?(.+)$", re.I)
WHEN = re.compile(r"^when(?:ever)? i say\s+(.+?)[\"”']?\s*[,:]?\s+(?:then\s+)?(?:you\s+)?(?:should\s+)?(?:open|launch|start|go to)\s+(.+)$", re.I | re.S)
MAKE = re.compile(r"^(?:make|create|add|set up)\s+(?:a\s+|me a\s+)?(?:new\s+)?shortcut\s+(?:called\s+|named\s+|for\s+)?(.+?)\s*"
                  r"(?:\bto\b|\bthat opens\b|\bwhich opens\b|\bfor\b|:|=)\s+(?:open\s+)?(.+)$", re.I | re.S)
COPIED = re.compile(r"^(?:remember|save|call|keep)\s+(?:this|that|what i(?:'ve)?(?: just)? copied|the copied (?:file|folder|link|path)|"
                    r"(?:what'?s on )?my clipboard)\s+as\s+(.+)$", re.I)
FORGET = re.compile(r"^(?:forget|delete|remove)\s+(?:the\s+|my\s+)?shortcut\s+(?:called\s+|named\s+)?(.+)$", re.I)
LIST = re.compile(r"^(?:what can you open(?: for me)?|(?:what are|list|show)(?: me)? my (?:shortcuts|stuff)|my shortcuts)$", re.I)
THIS = re.compile(r"^(?:this|that|it|what i(?:'ve)?(?: just)? copied|my clipboard)$", re.I)
URL = re.compile(r"^https?://\S+$", re.I)
DOMAIN = re.compile(r"^(?:[a-z0-9-]+\.)+(?:com|org|net|io|gov|edu|dev|app|tv|co|me|gg|ai|uk|ca|us|eu|de|info)(?:/\S*)?$", re.I)
MAX = 12


def norm(s):
    s = re.sub(r"[\"“”'‘’.!?,]+", "", s.lower())
    s = re.sub(r"\b(?:please|for me)\b", "", s)
    return re.sub(r"^(?:(?:my|the)\s+)+", "", re.sub(r"\s+", " ", s).strip())


def _path(ctx):
    return ctx.data_dir / "my_stuff.json"


def load(ctx):
    try:
        d = json.loads(_path(ctx).read_text(encoding="utf-8"))
        return {k: v for k, v in d.items() if isinstance(v, list)} if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(ctx, data):
    p = _path(ctx)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def find(name, data):
    n = norm(name)
    if n in data:
        return n
    close = difflib.get_close_matches(n, data, 1, 0.88)      # said out loud, a word can come out a little different
    return close[0] if close else None


def _t(text):
    return clean(text).strip().rstrip(".!?").strip()


def _called(t, ctx, data):
    """What to open: "open work mode", or just "work mode"."""
    alone = re.sub(rf"\s+{re.escape(norm(ctx.bot_name))}$", "", norm(t))
    if alone in data:
        return alone
    m = OPEN.match(t)
    return find(m.group(1), data) if m else None


def wanted(text, match, ctx):
    t = _t(text)
    if WHEN.match(t) or MAKE.match(t) or COPIED.match(t) or FORGET.match(t) or LIST.match(t):
        return True
    return _called(t, ctx, load(ctx)) is not None


def target(s, ctx, data):
    """One thing to open, from what was said: {"kind", "v"} or None."""
    s = s.strip().strip("\"“”'").strip()
    if os.path.isabs(s) and os.path.exists(s):
        return {"kind": "path", "v": os.path.normpath(s)}
    if URL.match(s):
        return {"kind": "url", "v": s}
    if DOMAIN.match(s):
        return {"kind": "url", "v": "https://" + s}
    if norm(s) in data:
        return {"kind": "name", "v": norm(s)}
    app = applib.find_app(norm(s), ctx.bot.apps) if ctx.bot.apps and norm(s) else None
    return {"kind": "app", "v": app["name"]} if app else None


def targets(s, ctx, data):
    """Everything in "Spotify, Notepad and github.com". Returns (found, the ones that weren't)."""
    if os.path.isabs(s.strip().strip("\"“”'")) or not re.search(r",|;|\band\b", s):
        one = target(s, ctx, data)                           # a path may well have "and" or a comma in it
        if one:
            return [one], []
    good, bad = [], []
    for part in re.split(r"\s*[,;]\s*(?:and\s+)?|\s+and\s+", s):
        part = re.sub(r"^(?:open|launch|start|go to)\s+", "", part.strip(), flags=re.I)
        if part:
            x = target(part, ctx, data)
            good.append(x) if x else bad.append(part)
    return good, bad


def show(x):
    if x["kind"] == "path":
        return os.path.basename(x["v"].rstrip("\\/")) or x["v"]
    return re.sub(r"^https?://(?:www\.)?", "", x["v"])[:40]


def _copied(ctx):
    """A copied file, folder, link or path."""
    def grab():
        from PySide6.QtGui import QGuiApplication
        md = QGuiApplication.clipboard().mimeData()
        if md is None:
            return [], ""
        urls = [u.toLocalFile() for u in md.urls() if u.isLocalFile()] if md.hasUrls() else []
        return urls, (md.text() or "")[:2000] if md.hasText() else ""
    urls, text = ctx.call_ui(grab)
    if urls:
        return [{"kind": "path", "v": os.path.normpath(p)} for p in urls[:MAX] if os.path.exists(p)]
    s = text.strip().strip('"')
    if URL.match(s) or (os.path.isabs(s) and os.path.exists(s)):
        x = target(s, ctx, {})
        return [x] if x else []
    return []


def launch(name, ctx, data, seen=None):
    """Open everything under a name. Returns (opened, failed) as things to read out."""
    seen = set() if seen is None else seen
    if name in seen:
        return [], []
    seen.add(name)
    ok, bad = [], []
    for x in data.get(name, []):
        try:
            kind, v = x["kind"], x["v"]
            if kind == "name":
                a, b = launch(v, ctx, data, seen)
                ok += a
                bad += b if v in data else [v]
                continue
            if kind == "url":
                if not URL.match(v):
                    raise ValueError(v)
                webbrowser.open(v)
            elif kind == "path":
                os.startfile(v)
            else:
                app = next((a for a in ctx.bot.apps if a["name"] == v), None) or applib.find_app(v, ctx.bot.apps)
                applib.launch(app)
            ok.append(show(x))
        except Exception as e:
            print("couldn't open", x, e)
            bad.append(show(x) if isinstance(x, dict) and x.get("v") and x.get("kind") else "something")
    return ok, bad


def _join(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _teach(name, found, bad, ctx, data):
    n = norm(name)
    if not n or len(n) > 40:
        return "Give it a short name, like \"work mode\"."
    if bad:
        return (f"I couldn't find {_join([b[:40] for b in bad])}. I can open apps from your Start menu, websites (github.com) "
                "and full paths (C:\\…). For a file or folder, copy it and say \"remember what I copied as …\".")
    found = [x for x in found if not (x["kind"] == "name" and x["v"] == n)][:MAX]
    if not found:
        return "What should it open?"
    had = n in data
    data[n] = found
    _save(ctx, data)
    return f"📌 {'Changed' if had else 'Got it'}: \"{n}\" opens {_join([show(x) for x in found])}."


def run(text, match, ctx):
    t = _t(text)
    data = load(ctx)
    if LIST.match(t):
        if not data:
            return "No shortcuts yet. Try: \"when I say work mode, open Spotify and github.com\"."
        return "📌 I can open " + "; ".join(f"{k} ({_join([show(x) for x in v])})" for k, v in data.items() if v) + "."
    teach = WHEN.match(t) or MAKE.match(t)
    copied = None if teach else COPIED.match(t)
    forget = FORGET.match(t)
    if (teach or copied or forget) and ctx.phone:
        return "You can only change those at the PC."
    if teach and THIS.match(teach.group(2)):
        copied, teach = teach, None
    if teach:
        found, bad = targets(teach.group(2), ctx, data)
        return _teach(teach.group(1), found, bad, ctx, data)
    if copied:
        found = _copied(ctx)
        if not found:
            return "Copy a file, folder, link or path first, then tell me again."
        return _teach(copied.group(1), found, [], ctx, data)
    if forget:
        k = find(forget.group(1), data)
        if not k:
            return f"I don't have a shortcut called {norm(forget.group(1))}."

        def drop():
            d = load(ctx)
            d.pop(k, None)
            _save(ctx, d)
            return f"🗑️ Forgot {k}."
        return ctx.confirm(f"🗑️ Forget the shortcut {k}?", drop)
    k = _called(t, ctx, data)
    if not k:
        return None
    ok, bad = launch(k, ctx, data)
    if not ok and not bad:
        return f"There's nothing left in {k}."
    if not bad:
        return f"📂 Opening {k}" + ("." if len(ok) == 1 else f": {_join(ok)}.")
    return (f"📂 Opening {_join(ok)}, but" if ok else "Hmm,") + f" I couldn't open {_join(bad)}. Was it moved or removed?"
