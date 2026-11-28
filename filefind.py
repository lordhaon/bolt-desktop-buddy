"""Finding a file you ask for ("find the insurance PDF and send it to me"), in the folders that are allowed. No Qt.

It looks at names, types and dates, never inside files, and never follows links out of the allowed folders.
Hidden and system files, program folders, keys and password files are left out completely.
"""
import heapq
import os
import re
import stat
import time
from datetime import datetime, timedelta

MAX_SIZE = 4 << 30
LIMIT = 5
TYPES = {
    "pdf": (".pdf",),
    "photo": (".jpg", ".jpeg", ".png", ".heic", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".raw", ".dng"),
    "video": (".mp4", ".mov", ".mkv", ".avi", ".webm", ".wmv", ".m4v"),
    "music": (".mp3", ".m4a", ".wav", ".flac", ".ogg", ".wma", ".aac"),
    "document": (".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md", ".pages"),
    "word": (".doc", ".docx", ".odt", ".rtf"),
    "spreadsheet": (".xls", ".xlsx", ".csv", ".ods", ".xlsm"),
    "slides": (".ppt", ".pptx", ".odp", ".key"),
    "zip": (".zip", ".7z", ".rar", ".tar", ".gz"),
    "text": (".txt", ".md", ".log"),
}
TYPE_WORDS = {
    "pdf": "pdf", "pdfs": "pdf", "photo": "photo", "photos": "photo", "picture": "photo", "pictures": "photo",
    "pic": "photo", "pics": "photo", "image": "photo", "images": "photo", "screenshot": "photo", "screenshots": "photo",
    "video": "video", "videos": "video", "movie": "video", "movies": "video", "clip": "video", "recording": None,
    "song": "music", "songs": "music", "mp3": "music", "audio": "music",
    "document": "document", "documents": "document", "doc": "document", "docs": "document",
    "word": "word", "spreadsheet": "spreadsheet", "spreadsheets": "spreadsheet", "excel": "spreadsheet", "csv": "spreadsheet",
    "powerpoint": "slides", "presentation": "slides", "slides": "slides", "slideshow": "slides",
    "zip": "zip", "archive": "zip", "file": None, "files": None, "download": None, "downloads": None, "downloaded": None,
}
STOP = set("""a an the my me i it its to for of on in at and or from with that this is was were be been please can could you would
will just some any one ones thing things called named about by which have had got get saved made send sent find over
phone pc computer desktop's laptop here there file files latest last newest recent recently most new today yesterday
week month year ago there's i've up back new's who what whats where whose when again now im i'm""".split())
MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"), 1)}
# never offered, whatever the folder
NO_EXT = {".kdbx", ".kdb", ".pem", ".pfx", ".p12", ".ppk", ".ovpn", ".gpg", ".asc", ".wallet", ".env", ".keystore", ".jks",
          ".rdp", ".lnk", ".url", ".ini", ".tmp", ".part", ".crdownload", ".psafe3", ".agilekeychain", ".1pux", ".opvault", ".pgp", ".crt", ".cer"}
NO_NAME = re.compile(r"passw|passcode|credential|secret|seed.?phrase|recovery.?(?:code|key|phrase)|private.?key|id_(?:rsa|dsa|ecdsa|ed25519)"
                     r"|\bwallet\b|bitlocker|api.?key|backup.?codes?|keychain|logins?\.(?:csv|json|txt)", re.I)
NO_DIR = {"node_modules", "__pycache__", "appdata", "venv", "site-packages", "$recycle.bin", "system volume information",
          "windows", "program files", "program files (x86)", "programdata"}
# offered, but the phone asks for your fingerprint or PIN first
PRIVATE = re.compile(r"tax|w-?2\b|1099|passport|licen[cs]e|\bssn\b|social.?security|bank|statement|insurance|medical|health|prescription"
                     r"|lab.?result|payslip|pay.?stub|payroll|salary|contract|lease|mortgage|loan|divorce|custody|\bwill\b|birth.?cert|"
                     r"certificate|invoice|legal|diary|journal|credit|visa|immigra|resume|\bcv\b", re.I)
_VERB = re.compile(r"^(?:find|get|grab|fetch|locate|look\s+for|search(?:\s+my\s+(?:pc|computer))?\s+for|dig\s+up|pull\s+up|send|share|bring)\b(?:\s+me\b)?\s*", re.I)
_TAIL = re.compile(r"[,\s]*\b(?:and|then)?\s*(?:send|share|bring|get|give|text|transfer)\s+(?:it|that|them|one)\s*(?:over\s*)?(?:to\s+(?:me|my\s+phone)|here|over)?\W*$", re.I)
_TOWARD = re.compile(r"\b(?:to\s+my\s+phone|to\s+me)\b|\b(?:from|on|off)\s+(?:my|the)\s+(?:pc|computer|desktop|laptop)\b", re.I)
_FRONT = re.compile(r"^(?:(?:hey|ok|okay|hi)\s+\w+[,\s]+)?(?:(?:please|can\s+you|could\s+you|would\s+you|will\s+you|i\s+need\s+you\s+to|go)\s+)*", re.I)
_EXT = re.compile(r"(?<!\w)\*?\.([a-z0-9]{2,5})\b", re.I)


def parse(text, now=None):
    """What a request is asking for, or None if it isn't about a file."""
    now = now or datetime.now()
    t = _FRONT.sub("", " ".join(str(text).split())[:300]).strip()
    m = _VERB.match(t)
    if not m:
        return None
    body = t[m.end():]
    tail = bool(_TAIL.search(body))
    body = _TAIL.sub("", body)
    toward = bool(_TOWARD.search(body))
    body = _TOWARD.sub(" ", body)
    low = body.lower()
    words = re.findall(r"[\w'&-]+", low)
    type_word = next((w for w in words if w in TYPE_WORDS), None)
    dotted = [e.lower() for e in _EXT.findall(low)] + [e for e in re.findall(r"\w\.([a-z0-9]{2,5})\b", low) if "." + e in _ALL_EXT]
    pulled = re.search(r"\b(?:i|we)\s+(?:just\s+)?download", low)
    if not (type_word or dotted or tail or toward or pulled):
        return None
    if t.lower().startswith(("send", "share", "bring", "get")) and not (tail or toward or dotted or type_word or pulled):
        return None
    q = {"terms": [], "exts": None, "since": None, "until": None, "latest": False, "folder": None, "shot": False}
    kinds = [TYPE_WORDS[w] for w in words if TYPE_WORDS.get(w)]
    if dotted:
        q["exts"] = tuple("." + e for e in dotted)
    elif kinds:
        q["exts"] = tuple(sorted({e for k in kinds for e in TYPES[k]}))
        if "pdf" in kinds:
            q["exts"] = TYPES["pdf"]
    q["shot"] = any(w.startswith("screenshot") for w in words)
    if re.search(r"\bdownload", low):
        q["folder"] = "downloads"
    elif re.search(r"\b(?:on|from|in)\s+(?:my\s+|the\s+)?desktop\b", low):
        q["folder"] = "desktop"
    elif re.search(r"\b(?:from|in)\s+(?:my\s+|the\s+)?(documents|pictures|videos)\b", low):
        q["folder"] = re.search(r"\b(documents|pictures|videos)\b", low).group(1)
    q["latest"] = bool(re.search(r"\b(?:latest|last|newest|most\s+recent|recent)\b", low))
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    since = until = None
    used = set()
    if "today" in words:
        since = day
    elif "yesterday" in words:
        since, until = day - timedelta(days=1), day
    elif re.search(r"\bthis\s+week\b", low):
        since = day - timedelta(days=day.weekday())
    elif re.search(r"\b(?:last|past)\s+week\b", low):
        since = day - timedelta(days=day.weekday() + 7)
        until = day - timedelta(days=day.weekday()) if "last" in words else None
    elif re.search(r"\bthis\s+month\b", low):
        since = day.replace(day=1)
    elif re.search(r"\b(?:last|past)\s+month\b", low):
        until = day.replace(day=1)
        since = (until - timedelta(days=1)).replace(day=1)
    else:
        mo = re.search(r"\b(?:from|in|since|of)\s+(" + "|".join(MONTHS) + r")(?:\s+(20\d\d))?\b", low)
        if mo:
            n = MONTHS[mo.group(1)]
            y = int(mo.group(2)) if mo.group(2) else (now.year if n <= now.month else now.year - 1)
            since = datetime(y, n, 1)
            until = datetime(y + n // 12, n % 12 + 1, 1)
            used |= {mo.group(1), mo.group(2)}
    if since and re.search(r"\b(?:last|past)\s+(?:week|month)\b", low):
        q["latest"] = False
    q["since"], q["until"] = since and since.timestamp(), until and until.timestamp()
    place = {q["folder"]} if q["folder"] else set()
    ext_words = {e.lstrip(".") for e in (q["exts"] or ())} if dotted else set()
    for w in re.findall(r"[a-z0-9]+", re.sub(r"'s\b|'", "", _EXT.sub(" ", low))):
        if w in STOP or w in TYPE_WORDS or w in used or w in place or w in ext_words or w in q["terms"]:
            continue
        q["terms"].append(w)
    if not (q["terms"] or q["exts"] or q["since"] or q["latest"] or q["folder"]):
        q["vague"] = True
    return q


_ALL_EXT = {e for v in TYPES.values() for e in v}


def usual_folders():
    """Desktop, Documents, Downloads, Pictures and Videos, wherever Windows really keeps them (OneDrive, another drive...)."""
    out = {}
    try:
        from win32com.shell import shell, shellcon
        for name, fid in (("desktop", shellcon.FOLDERID_Desktop), ("documents", shellcon.FOLDERID_Documents),
                          ("downloads", shellcon.FOLDERID_Downloads), ("pictures", shellcon.FOLDERID_Pictures),
                          ("videos", shellcon.FOLDERID_Videos)):
            try:
                out[name] = shell.SHGetKnownFolderPath(fid, 0, 0)
            except Exception:
                pass
    except Exception:
        pass
    for name in ("desktop", "documents", "downloads", "pictures", "videos"):
        out.setdefault(name, os.path.join(os.path.expanduser("~"), name.title()))
    return {k: v for k, v in out.items() if os.path.isdir(v)}


def _hidden(st):
    return bool(getattr(st, "st_file_attributes", 0) & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))


def _link(st):
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) == 0xA0000003      # symlink or junction


def allowed_name(name):
    return not (name.startswith((".", "~$")) or ":" in name or os.path.splitext(name)[1].lower() in NO_EXT or NO_NAME.search(name))


def allowed_dir(name):
    return not (name.startswith((".", "$")) or name.lower() in NO_DIR or NO_NAME.search(name))


def _norm(p):
    return os.path.normcase(os.path.realpath(p))


def inside(path, roots, skip=()):
    """Is this really (links resolved) a file in one of the allowed folders, with nothing off limits on the way to it?"""
    real = _norm(path)
    if any(real == s or real.startswith(s + os.sep) for s in map(_norm, skip)):
        return False
    for root in map(_norm, roots):
        base = root.rstrip(os.sep) + os.sep
        if real.startswith(base):
            parts = real[len(base):].split(os.sep)
            return all(allowed_dir(d) for d in parts[:-1]) and allowed_name(parts[-1])
    return False


def _walk(root, skip, deadline):
    stack = [root]
    while stack:
        if time.time() > deadline:
            return
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for e in entries:
            try:
                st = e.stat(follow_symlinks=False)
                if _link(st) or _hidden(st):
                    continue
                if stat.S_ISDIR(st.st_mode):
                    if allowed_dir(e.name) and os.path.normcase(e.path) not in skip:
                        stack.append(e.path)
                elif stat.S_ISREG(st.st_mode) and allowed_name(e.name):
                    yield e, st
            except OSError:
                continue


def _hits(terms, text):
    n = 0
    for w in terms:
        if w in text or (len(w) > 3 and w.endswith("s") and w[:-1] in text):
            n += 1
    return n


def search(q, folders, skip=(), seconds=8, limit=LIMIT, now=None):
    """The best few files: [{path, name, folder, size, when, private}], and whether time ran out first."""
    now = now or time.time()
    deadline = time.time() + seconds
    roots = [folders[q["folder"]]] if q.get("folder") in folders else list(folders.values())
    skip_n = {os.path.normcase(os.path.abspath(s)) for s in skip}
    terms, best, seen, n = q["terms"], [], set(), 0
    for root in roots:
        for e, st in _walk(root, skip_n, deadline):
            ext = os.path.splitext(e.name)[1].lower()
            if q["exts"] and ext not in q["exts"]:
                continue
            when = max(st.st_mtime, st.st_ctime if os.name == "nt" else 0)
            when = min(when, now)
            if q["since"] and when < q["since"] or q["until"] and when >= q["until"]:
                continue
            name = e.name.lower()
            rel = os.path.relpath(e.path, root).lower()
            if q["shot"] and "screenshot" not in rel and "screen shot" not in rel:
                continue
            in_name, anywhere = _hits(terms, name), _hits(terms, rel)
            if terms and anywhere * 2 < len(terms) or terms and not anywhere:
                continue
            key = os.path.normcase(e.path)
            if key in seen:
                continue
            seen.add(key)
            score = (anywhere, in_name, when) if not q["latest"] else (anywhere, 0, when)
            n += 1
            item = (score, n, e.path, st.st_size, when)
            (heapq.heappush if len(best) < limit else heapq.heappushpop)(best, item)
    late = time.time() > deadline
    best.sort(reverse=True)
    if best and best[0][0][0] == len(terms):              # some match every word: leave out the half matches
        best = [b for b in best if b[0][0] == len(terms)]
    out = []
    for _, _, path, size, when in best:
        root = next((r for r in roots if os.path.normcase(path).startswith(os.path.normcase(r) + os.sep)), roots[0])
        rel = os.path.dirname(os.path.relpath(path, os.path.dirname(root)))
        out.append({"path": path, "name": os.path.basename(path), "folder": rel.replace(os.sep, " › "), "size": size,
                    "when": when, "private": bool(PRIVATE.search(os.path.relpath(path, root)))})
    return out, late
