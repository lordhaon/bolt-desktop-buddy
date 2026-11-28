"""
Watches what's playing so Bolt can dance to music and eat popcorn during movies.

Media sessions (Spotify, browsers, Movies & TV, ...) come from media_watch.ps1, which reads the
same info as the Windows media flyout. Browsers often label videos as "music", so a session counts
as a MOVIE when its window is fullscreen, its title looks like a film or episode, or it comes from a
video player. Everything else that is playing counts as MUSIC.
"""
import json
import os
import re
import subprocess
import threading

import psutil
import win32api
import win32gui
import win32process
from PySide6.QtCore import QObject, Signal

from paths import APP_DIR as HERE
NO_WINDOW = 0x08000000

VIDEO_PLAYERS = {"vlc", "mpv", "mpc-hc64", "mpc-hc", "mpc-be64", "potplayermini64", "potplayer",
                 "wmplayer", "video.ui", "jellyfin media player", "jellyfinmediaplayer", "plex",
                 "plex htpc", "kodi", "netflix", "disneyplus", "stremio", "mediaplayer"}
VIDEO_HINT = re.compile(r"\(\d{4}\)|\bS\d{1,2}\s?E\d{1,3}\b|\bepisode\b|\bep\.?\s?\d+\b|\bseason\s\d+|"
                        r"netflix|jellyfin|plex|disney\+|prime video|hulu|crunchyroll|\bmovie\b",
                        re.IGNORECASE)
AUMID_PROC = {"chrome": "chrome", "msedge": "msedge", "308046b0af4a39cb": "firefox",
              "firefox": "firefox", "brave": "brave", "opera": "opera", "vivaldi": "vivaldi"}


def _windows():
    out = []

    def cb(h, _):
        if not win32gui.IsWindowVisible(h) or win32gui.IsIconic(h):
            return
        title = win32gui.GetWindowText(h)
        if not title:
            return
        try:
            _, pid = win32process.GetWindowThreadProcessId(h)
            proc = psutil.Process(pid).name().lower().removesuffix(".exe")
            r = win32gui.GetWindowRect(h)
            mon = win32api.GetMonitorInfo(win32api.MonitorFromWindow(h, 2))["Monitor"]
        except Exception:
            return
        full = all(abs(a - b) <= 2 for a, b in zip(r, mon))
        out.append({"hwnd": h, "title": title, "proc": proc, "rect": r, "monitor": mon, "fullscreen": full})
    win32gui.EnumWindows(cb, None)
    return out


def _proc_for(app_id):
    a = (app_id or "").lower()
    for key, proc in AUMID_PROC.items():
        if key in a:
            return proc
    a = a.split("!")[-1] if "!" in a else a
    return a.removesuffix(".exe").split("\\")[-1]


def _find_window(session, wins):
    proc = _proc_for(session.get("app"))
    title = (session.get("title") or "").lower()
    mine = [w for w in wins if proc and (proc in w["proc"] or w["proc"] in proc)]
    if title:
        titled = [w for w in mine if title[:40] in w["title"].lower()]
        if titled:
            mine = titled
    mine.sort(key=lambda w: not w["fullscreen"])
    return mine[0] if mine else None


def classify(sessions):
    """-> {"mode": "movie"|"music"|None, "monitor": (l,t,r,b) or None, "title": str, "app": str}"""
    wins = None
    playing = [s for s in sessions if s.get("status") == 4]
    music = None
    for s in playing:
        wins = wins if wins is not None else _windows()
        w = _find_window(s, wins)
        title = s.get("title") or ""
        is_video = s.get("type") == 2 or bool(VIDEO_HINT.search(title))
        if w and (w["fullscreen"] or is_video or w["proc"] in VIDEO_PLAYERS):
            return {"mode": "movie", "monitor": w["monitor"], "title": title, "app": s.get("app", "")}
        if not is_video and music is None:
            music = {"mode": "music", "monitor": None, "title": title,
                     "artist": s.get("artist") or "", "app": s.get("app", "")}
    # video players that don't report a media session (VLC, mpv...): fullscreen in front = movie
    fg = win32gui.GetForegroundWindow()
    for w in (wins if wins is not None else _windows()):
        if w["hwnd"] == fg and w["fullscreen"] and w["proc"] in VIDEO_PLAYERS:
            return {"mode": "movie", "monitor": w["monitor"], "title": w["title"], "app": w["proc"]}
    return music or {"mode": None, "monitor": None, "title": "", "app": ""}


class MediaWatcher(QObject):
    changed = Signal(dict)

    def __init__(self):
        super().__init__()
        self.proc = None
        self.last = None
        self.running = False

    def start(self):
        if self.running:
            return
        self.running = True
        threading.Thread(target=self._run, daemon=True).start()

    def stop(self):
        self.running = False
        if self.proc:
            try:
                self.proc.kill()
            except Exception:
                pass

    def _run(self):
        try:
            self.proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "media_watch.ps1"),
                 "-ParentPid", str(os.getpid())],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                errors="replace", creationflags=NO_WINDOW)
        except Exception as e:
            print("media watcher failed to start:", e)
            return
        for line in self.proc.stdout:
            if not self.running:
                break
            try:
                data = json.loads(line)
                if isinstance(data, dict):
                    data = [data]
                info = classify(data or [])
            except Exception:
                continue
            key = (info["mode"], info["monitor"], info["title"])
            if key != self.last:
                self.last = key
                self.changed.emit(info)
