"""Your calendars: read-only links (Google's "secret address in iCal format", Outlook's published ICS link), and a nudge before a meeting.

A link works like a password, so it's kept in Windows Credential Manager and never shown, logged or shared.
What's on your calendar is only kept in memory.
"""
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

from PySide6.QtCore import QTimer

import calfeed

EVERY, MAX_SIZE, MAX_CALENDARS = 600, 15 << 20, 6


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise urllib.error.URLError("not https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def good_link(url):
    """The link, tidied, or None."""
    url = url.strip()
    if url.lower().startswith("webcal://"):
        url = "https://" + url[9:]
    return url if url.lower().startswith("https://") and len(url) < 1200 and not any(c.isspace() for c in url) else None


def fetch(url):
    """Blocking. The calendar's events. Raises ValueError with something fit to show (never the link)."""
    from skills import ssl_context
    opener = urllib.request.build_opener(_HttpsOnly, urllib.request.HTTPSHandler(context=ssl_context()))
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
            raw = r.read(MAX_SIZE + 1)
    except urllib.error.HTTPError as e:
        raise ValueError("that link doesn't work any more" if e.code in (401, 403, 404, 410) else f"the calendar's site said {e.code}") from None
    except Exception:
        raise ValueError("I couldn't reach it") from None
    if len(raw) > MAX_SIZE:
        raise ValueError("it's too big")
    try:
        return calfeed.parse(raw.decode("utf-8", "replace"))
    except ValueError:
        raise ValueError("that link isn't a calendar (it needs the iCal / ICS one)") from None
    except Exception:
        raise ValueError("I couldn't read it") from None


class CalendarMixin:
    def init_calendar(self, get_secret, set_secret, save):
        self._cal_get, self._cal_set, self._cal_save = get_secret, set_secret, save
        self.cal_events, self.cal_status, self._cal_told, self._cal_at, self.cal_ahead = {}, {}, {}, 0.0, []
        self._cal_busy = threading.Lock()
        self._cal_timer = QTimer(self)
        self._cal_timer.timeout.connect(self._cal_tick)
        self._cal_timer.start(15_000)
        QTimer.singleShot(5000, self._cal_tick)

    def calendars(self):
        return [c for c in (self.cfg.get("calendars") or []) if isinstance(c, dict) and c.get("id")]

    def add_calendar(self, name, url):
        """What went wrong, or None."""
        url = good_link(url)
        if not url:
            return "That needs to be a link starting with https:// (or webcal://)."
        if len(self.calendars()) >= MAX_CALENDARS:
            return f"I can keep {MAX_CALENDARS} calendars. Remove one first."
        cid = os.urandom(6).hex()
        try:
            self._cal_set("calendar_" + cid, url)
        except Exception as e:
            print("couldn't save the calendar link:", type(e).__name__)
            return "Windows wouldn't save the link."
        self.cfg["calendars"] = self.calendars() + [{"id": cid, "name": " ".join(name.split())[:40] or "Calendar"}]
        self._cal_save(self.cfg)
        self.refresh_calendars()
        return None

    def remove_calendar(self, cid):
        self.cfg["calendars"] = [c for c in self.calendars() if c["id"] != cid]
        self._cal_save(self.cfg)
        self._cal_set("calendar_" + cid, "")
        self.cal_events.pop(cid, None)
        self.cal_status.pop(cid, None)
        self.refresh_calendars()

    def refresh_calendars(self):
        self._cal_at = time.time()
        threading.Thread(target=self._cal_fetch, args=(self.calendars(),), daemon=True).start()

    def _cal_fetch(self, cals):
        with self._cal_busy:
            for c in cals:
                cid = c["id"]
                try:
                    url = self._cal_get("calendar_" + cid)
                    if not url:
                        raise ValueError("the link is missing. Remove it and add it again")
                    ev = fetch(url)
                    if any(x["id"] == cid for x in self.calendars()):
                        self.cal_events[cid] = ev
                        self.cal_status[cid] = f"✓ checked {datetime.now():%I:%M %p}".replace(" 0", " ")
                except Exception as e:             # what it had before stays
                    self.cal_status[cid] = "⚠ " + (str(e) if isinstance(e, ValueError) else "that didn't work")
            now = time.time()                      # working out the repeats takes a moment, so it's done here
            self.cal_ahead = self.events_between(now - 3600, now + 7 * 86400)

    def events_between(self, lo, hi):
        out, seen = [], set()
        for cid, events in list(self.cal_events.items()):
            for e in calfeed.between(events, lo, hi):
                k = (e["title"], e["start"], e["end"])
                if k not in seen:                  # the same meeting on two calendars
                    seen.add(k)
                    out.append(e)
        return sorted(out, key=lambda x: (x["start"], not x["all"]))

    def _cal_tick(self):
        if not self.calendars():
            return
        now = time.time()
        if now - self._cal_at > EVERY:
            self.refresh_calendars()
        mins = self.calendar_minutes()
        if not mins:
            return
        self._cal_told = {k: t for k, t in self._cal_told.items() if now - t < 86400}
        soon = []
        for e in list(self.cal_ahead):
            k = (e["uid"], e["title"], e["start"])
            if e["all"] or not now <= e["start"] <= now + mins * 60 or k in self._cal_told:
                continue
            self._cal_told[k] = now
            left = max(1, round((e["start"] - now) / 60))
            soon.append((f"📅 {e['title']} in {left} minute{'s' * (left != 1)}", e["where"][:80]))
        if soon:
            self.show_reminder(soon)

    def calendar_minutes(self):
        try:
            return max(0, min(60, int(self.cfg.get("calendar_minutes", 5))))
        except (TypeError, ValueError):
            return 5

    def set_calendar_minutes(self, n):
        self.cfg["calendar_minutes"] = int(n)
        self._cal_save(self.cfg)
