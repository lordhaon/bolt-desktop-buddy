"""Reading a calendar link (iCalendar, .ics): what's on between two times, repeating events included.

No network here (calendar_watch.py fetches). Times come out as epoch seconds. Time zones are Windows' own, through Qt.
"""
import calendar
import re
from datetime import date, datetime, timedelta, timezone

from PySide6.QtCore import QDate, QDateTime, QTime, QTimeZone

PLAIN = str.maketrans("<>", "‹›")      # anyone can send you an invitation, so its text must never pass for formatting
MAX_EVENTS, MAX_REPEATS = 20000, 20000
DAYS = {d: i for i, d in enumerate(("MO", "TU", "WE", "TH", "FR", "SA", "SU"))}


# ------------------------------------------------------------ time zones
def zone(name):
    """A zone from a calendar ("America/New_York", or Outlook's "Eastern Standard Time"); None = this PC's."""
    name = (name or "").strip().strip('"')
    if not name:
        return None
    if name.upper() in ("UTC", "GMT", "Z", "ETC/UTC"):
        return timezone.utc
    z = QTimeZone(name.encode())
    if not z.isValid():
        iana = QTimeZone.windowsIdToDefaultIanaId(name.encode())
        z = QTimeZone(iana) if iana and not iana.isEmpty() else z
    if not z.isValid():
        m = re.search(r"([A-Za-z_]+/[A-Za-z_]+(?:/[A-Za-z_]+)?)$", name)      # "/freeassociation.sourceforge.net/Europe/Paris"
        z = QTimeZone(m.group(1).encode()) if m else z
    return z if z.isValid() else None


def to_epoch(naive, z):
    if z is timezone.utc:
        return naive.replace(tzinfo=timezone.utc).timestamp()
    if z is None:
        return naive.timestamp()
    q = QDateTime(QDate(naive.year, naive.month, naive.day), QTime(naive.hour, naive.minute, naive.second), z)
    return float(q.toSecsSinceEpoch())


def from_epoch(secs, z):
    if z is timezone.utc:
        return datetime.fromtimestamp(secs, timezone.utc).replace(tzinfo=None)
    if z is None:
        return datetime.fromtimestamp(secs)
    q = QDateTime.fromSecsSinceEpoch(int(secs), z)
    return datetime(q.date().year(), q.date().month(), q.date().day(), q.time().hour(), q.time().minute(), q.time().second())


# ------------------------------------------------------------ the file
def _unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text.lstrip("﻿")).splitlines()


def _line(s):
    """NAME;PARAM=x;PARAM="a:b":value -> (name, {params}, value)"""
    m = re.match(r'([A-Za-z0-9-]+)((?:;[^=;:]+=(?:"[^"]*"|[^;:]*)(?:,(?:"[^"]*"|[^;:]*))*)*):(.*)$', s, re.S)
    if not m:
        return None
    params = {k.upper(): v.strip('"') for k, v in re.findall(r';([^=;:]+)=("[^"]*"|[^;:]*)', m.group(2))}
    return m.group(1).upper(), params, m.group(3)


def _text(s):
    return re.sub(r"\\([nN,;\\])", lambda m: " " if m.group(1) in "nN" else m.group(1), s).translate(PLAIN).strip()


def _when(value, params, default):
    """(naive datetime in its own zone, zone, all day?)"""
    v = value.strip()
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", v):
        return datetime.strptime(v[:8], "%Y%m%d"), None, True
    z = timezone.utc if v.endswith("Z") else (zone(params.get("TZID")) or default)
    return datetime.strptime(v.rstrip("Z")[:15], "%Y%m%dT%H%M%S"), z, False


def _duration(s):
    m = re.fullmatch(r"([+-]?)P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", s.strip())
    if not m:
        return None
    w, d, h, mi, sec = (int(x or 0) for x in m.groups()[1:])
    return timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=sec)


def parse(text):
    """Events, as dicts. Raises ValueError if it isn't a calendar."""
    if "BEGIN:VCALENDAR" not in text[:2000].upper():
        raise ValueError("that isn't a calendar")
    default, events, ev, depth = None, [], None, []
    for raw in _unfold(text):
        ln = _line(raw)
        if not ln:
            continue
        name, params, value = ln
        if name == "BEGIN":
            depth.append(value.strip().upper())
            if depth[-1] == "VEVENT":
                ev = {"ex": [], "extra": []}
            continue
        if name == "END":
            if depth:
                depth.pop()
            if value.strip().upper() == "VEVENT" and ev is not None:
                if "start" in ev and ev.get("status") != "CANCELLED":
                    events.append(ev)
                elif "rid" in ev:                 # one of a series, called off
                    events.append({**ev, "gone": True})
                ev = None
                if len(events) >= MAX_EVENTS:
                    break
            continue
        if name == "X-WR-TIMEZONE":
            default = zone(value)
        if ev is None or not depth or depth[-1] != "VEVENT":
            continue                              # an alarm inside an event, say
        try:
            if name == "DTSTART":
                ev["start"], ev["z"], ev["all"] = _when(value, params, default)
            elif name == "DTEND":
                ev["end"], ev["endz"], _ = _when(value, params, default)
            elif name == "DURATION":
                ev["dur"] = _duration(value)
            elif name == "RECURRENCE-ID":
                d, z, _ = _when(value, params, default)
                ev["rid"] = to_epoch(d, z)
            elif name == "EXDATE" or name == "RDATE":
                for v in value.split(","):
                    d, z, _ = _when(v.split("/")[0], params, default)
                    ev["ex" if name == "EXDATE" else "extra"].append(to_epoch(d, z))
            elif name == "RRULE":
                ev["rule"] = dict(x.split("=", 1) for x in value.upper().strip().split(";") if "=" in x)
            elif name == "SUMMARY":
                ev["title"] = _text(value)[:200]
            elif name == "LOCATION":
                ev["where"] = _text(value)[:200]
            elif name in ("UID", "STATUS"):
                ev[name.lower()] = value.strip().upper() if name == "STATUS" else value.strip()
        except (ValueError, OverflowError):
            if name == "DTSTART":
                ev.pop("start", None)
    return events


# ------------------------------------------------------------ repeating
def _month_days(y, m, rule, start):
    last = calendar.monthrange(y, m)[1]
    mdays = rule.get("BYMONTHDAY")
    out = set(range(1, last + 1))
    if mdays:
        out &= {d if d > 0 else last + 1 + d for d in (int(x) for x in mdays.split(","))}
    if "BYDAY" in rule:
        ok = set()
        for x in rule["BYDAY"].split(","):
            n, wd = re.fullmatch(r"([+-]?\d+)?([A-Z]{2})", x).groups()
            all_ = [d for d in range(1, last + 1) if date(y, m, d).weekday() == DAYS[wd]]
            if not n:
                ok.update(all_)
            elif -len(all_) <= int(n) <= len(all_) and int(n):
                ok.add(all_[int(n) - 1 if int(n) > 0 else int(n)])
        out &= ok
    elif not mdays:
        out &= {start.day}
    return sorted(out)


def _periods(start, rule):
    """Days it could be on, one period (day, week, month, year) at a time, in order."""
    freq, step = rule["FREQ"], max(1, int(rule.get("INTERVAL", 1)))
    months = {int(x) for x in rule["BYMONTH"].split(",")} if "BYMONTH" in rule else None
    days = {DAYS[x[-2:]] for x in rule["BYDAY"].split(",")} if "BYDAY" in rule else None
    day = start.date()
    if freq == "DAILY":
        mdays = {int(x) for x in rule["BYMONTHDAY"].split(",")} if "BYMONTHDAY" in rule else None
        while True:
            yield [day] if (not months or day.month in months) and (days is None or day.weekday() in days) and (not mdays or day.day in mdays) else []
            day += timedelta(days=step)
    elif freq == "WEEKLY":
        first = DAYS.get(rule.get("WKST", "MO"), 0)
        week = day - timedelta(days=(day.weekday() - first) % 7)
        want = days if days is not None else {day.weekday()}
        while True:
            yield [d for d in (week + timedelta(days=i) for i in range(7)) if d.weekday() in want and (not months or d.month in months)]
            week += timedelta(weeks=step)
    elif freq == "MONTHLY":
        y, m = day.year, day.month
        while y < 9998:
            yield [date(y, m, d) for d in _month_days(y, m, rule, start)] if not months or m in months else []
            y, m = y + (m - 1 + step) // 12, (m - 1 + step) % 12 + 1
    elif freq == "YEARLY":
        if any(k in rule for k in ("BYWEEKNO", "BYYEARDAY")):
            raise ValueError("unusual repeat")
        y = day.year
        while y < 9998:
            yield [date(y, m, d) for m in sorted(months or {start.month}) for d in _month_days(y, m, rule, start)]
            y += step
    else:
        raise ValueError("unusual repeat")


def starts(ev, lo, hi):
    """When an event starts, as naive times in its own zone, as far as `hi` (epoch)."""
    start, rule, z = ev["start"], ev.get("rule"), ev["z"]
    if not rule:
        return [start]
    until = rule.get("UNTIL")
    if until:
        u, uz, whole = _when(until, {}, z)
        until = u + timedelta(days=1, seconds=-1) if whole else from_epoch(to_epoch(u, uz), z)
    count = int(rule["COUNT"]) if "COUNT" in rule else None
    setpos = [int(x) for x in rule["BYSETPOS"].split(",")] if "BYSETPOS" in rule else None
    stop, out, n, spins = from_epoch(hi, z) + timedelta(days=1), [], 0, 0
    try:
        for days in _periods(start, rule):
            spins += 1
            if spins > MAX_REPEATS:
                break
            if setpos:
                days = sorted({days[p - 1 if p > 0 else p] for p in setpos if p and -len(days) <= p <= len(days)})
            for d in days:
                t = datetime.combine(d, start.time())
                if t < start:
                    continue
                if (until and t > until) or t > stop or (count is not None and n >= count):
                    return out
                n += 1
                out.append(t)
            if days and datetime.combine(days[0], start.time()) > stop:
                break
            if not days and spins > 800 and not out:
                break
    except (ValueError, KeyError, AttributeError, OverflowError):
        return out or [start]
    return out


def between(events, lo, hi):
    """What's on from lo to hi (epoch): [{uid, title, where, start, end, all}], soonest first."""
    moved = {(e.get("uid"), e["rid"]) for e in events if "rid" in e}
    out = []
    early, late = datetime.fromtimestamp(lo) - timedelta(days=2), datetime.fromtimestamp(hi) + timedelta(days=2)
    for e in events:
        if e.get("gone") or (e["start"] > late and not e["extra"]):
            continue
        last = e.get("end") or e["start"] + (e.get("dur") or timedelta(days=1))
        if not e["extra"]:
            if "rule" not in e and last < early:
                continue
            u = re.match(r"\d{8}", e.get("rule", {}).get("UNTIL", ""))
            if u and u.group() < (early - (last - e["start"])).strftime("%Y%m%d"):      # ended long ago
                continue
        if "end" in e:
            length = to_epoch(e["end"], e.get("endz")) - to_epoch(e["start"], e["z"])
        else:
            length = e["dur"].total_seconds() if e.get("dur") else 86400 if e["all"] else 0
        when = {to_epoch(t, e["z"]) for t in starts(e, lo, hi)} if "rid" not in e else {to_epoch(e["start"], e["z"])}
        when |= set(e["extra"])
        for s in when:
            if s in e["ex"] or ("rid" not in e and (e.get("uid"), s) in moved):
                continue
            if s < hi and (s + length > lo or s >= lo):
                out.append({"uid": e.get("uid", ""), "title": e.get("title") or "Busy", "where": e.get("where", ""),
                            "start": s, "end": s + max(0, length), "all": e["all"]})
    out.sort(key=lambda x: (x["start"], not x["all"], x["title"]))
    return out
