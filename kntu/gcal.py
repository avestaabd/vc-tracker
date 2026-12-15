"""Google Calendar on the desktop, without a Google login or API key.

Read: the student pastes their calendar's "secret address in iCal format" (Google Calendar > Settings >
the calendar > Integrate calendar). We fetch it each sync and keep the next ~90 days of events.
Write: export_ics() writes deadlines, exams and weekly classes to an .ics file the student imports into
Google Calendar once; stable UIDs mean importing again updates events instead of duplicating them.
"""
import datetime as dt
import hashlib
import logging
import re
import time
from pathlib import Path

import requests

from . import common

log = logging.getLogger("gcal")
BACK, AHEAD = 30 * 86400, 90 * 86400
WD = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def _unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def _parse_dt(value, params):
    """iCal date or date-time -> (unix seconds, all_day)."""
    v = value.strip()
    if "VALUE=DATE" in params or re.fullmatch(r"\d{8}", v):
        d = dt.datetime.strptime(v[:8], "%Y%m%d")
        return int(d.timestamp()), True
    if v.endswith("Z"):
        d = dt.datetime.strptime(v, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
        return int(d.timestamp()), False
    d = dt.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
    tz = re.search(r"TZID=([^;:]+)", params)
    if tz:
        try:
            from zoneinfo import ZoneInfo
            return int(d.replace(tzinfo=ZoneInfo(tz.group(1))).timestamp()), False
        except Exception:
            pass
    return int(d.timestamp()), False        # floating time: treat as local


def _text(v):
    return v.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\").strip()


def parse_ics(text, now=None):
    """Events overlapping [now-30d, now+90d], with simple DAILY/WEEKLY repeats expanded."""
    now = now or int(time.time())
    lo, hi = now - BACK, now + AHEAD
    out, ev, cal_name = [], None, ""
    for line in _unfold(text):
        if ":" not in line:
            continue
        head, value = line.split(":", 1)
        name, _, params = head.partition(";")
        name = name.upper()
        if name == "X-WR-CALNAME":
            cal_name = _text(value)
        elif name == "BEGIN" and value.strip() == "VEVENT":
            ev = {"exdate": set()}
        elif name == "END" and value.strip() == "VEVENT" and ev is not None:
            if "start" in ev and ev.get("status") != "CANCELLED":
                out.extend(_expand(ev, lo, hi))
            ev = None
        elif ev is not None:
            if name == "SUMMARY":
                ev["title"] = _text(value)
            elif name == "DTSTART":
                ev["start"], ev["allday"] = _parse_dt(value, params)
            elif name == "DTEND":
                ev["end"], _ = _parse_dt(value, params)
            elif name == "DURATION":
                m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value.strip())
                if m:
                    d, h, mi, s = (int(x or 0) for x in m.groups())
                    ev["dur"] = d * 86400 + h * 3600 + mi * 60 + s
            elif name == "RRULE":
                ev["rrule"] = dict(p.split("=", 1) for p in value.strip().split(";") if "=" in p)
            elif name == "EXDATE":
                for x in value.split(","):
                    try:
                        ev["exdate"].add(_parse_dt(x, params)[0])
                    except ValueError:
                        pass
            elif name == "STATUS":
                ev["status"] = value.strip().upper()
            elif name == "DESCRIPTION" and "#hamkelasi" in value:
                ev["ours"] = True
    for e in out:
        e["cal"] = cal_name
    return sorted(out, key=lambda e: e["start"])


def _expand(ev, lo, hi):
    if ev.get("ours"):
        return []
    start = ev["start"]
    dur = ev.get("end", start + ev.get("dur", 3600 if not ev.get("allday") else 86400)) - start
    base = {"title": ev.get("title", ""), "allday": ev.get("allday", False)}
    rr = ev.get("rrule")
    if not rr:
        return [dict(base, start=start, end=start + dur)] if start < hi and start + dur > lo else []
    freq, step = rr.get("FREQ"), int(rr.get("INTERVAL", 1))
    count = int(rr["COUNT"]) if "COUNT" in rr else None
    until = _parse_dt(rr["UNTIL"], "")[0] if "UNTIL" in rr else hi
    days = [WD[d[-2:]] for d in rr.get("BYDAY", "").split(",") if d[-2:] in WD]
    t0 = dt.datetime.fromtimestamp(start)
    out, n, i = [], 0, 0
    while i < 3000:
        if freq == "DAILY":
            cands = [t0 + dt.timedelta(days=i * step)]
        elif freq == "WEEKLY":
            wk = t0 + dt.timedelta(weeks=i * step)
            monday = wk - dt.timedelta(days=wk.weekday())
            cands = sorted(monday + dt.timedelta(days=d) for d in (days or [t0.weekday()]))
            cands = [c.replace(hour=t0.hour, minute=t0.minute, second=t0.second) for c in cands]
        else:
            return [dict(base, start=start, end=start + dur)] if lo < start < hi else []
        stop = False
        for c in cands:
            s = int(c.timestamp())
            if s < start:
                continue
            if s > until or s > hi or (count is not None and n >= count):
                stop = True
                break
            n += 1
            if s + dur > lo and s not in ev["exdate"]:
                out.append(dict(base, start=s, end=s + dur))
        if stop:
            break
        i += 1
    return out


def refresh(con):
    """Fetch the student's Google calendar (if they linked one) into meta 'gcal_events'."""
    url = (common.CONFIG.get("gcal_ics") or "").strip()
    if not url:
        common.meta_set(con, "gcal_events", [])
        return 0
    r = requests.get(url.replace("webcal://", "https://"), timeout=30, headers={"User-Agent": "Hamkelasi"})
    r.raise_for_status()
    if "BEGIN:VCALENDAR" not in r.text:
        raise ValueError("not an iCal address")
    ev = parse_ics(r.text)
    common.meta_set(con, "gcal_events", ev)
    common.meta_set(con, "gcal_fetched", int(time.time()))
    return len(ev)


# ------------------------------------------------------------------ export

def _esc(s):
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _utc(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def export_ics(con, dest: Path):
    cfg = common.CONFIG
    fa = cfg.get("lang", "fa") == "fa"
    now = int(time.time())
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Hamkelasi//FA", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:" + ("هم‌کلاسی" if fa else "Hamkelasi")]

    def add(uid, title, start, minutes, desc="", rrule=None):
        lines.extend(["BEGIN:VEVENT", f"UID:{uid}@hamkelasi", f"DTSTAMP:{_utc(now)}", f"DTSTART:{_utc(start)}",
                      f"DTEND:{_utc(start + minutes * 60)}", "SUMMARY:" + _esc(title),
                      "DESCRIPTION:" + _esc((desc + "\n\n" if desc else "") + "#hamkelasi")])
        if rrule:
            lines.append("RRULE:" + rrule)
        lines.append("END:VEVENT")

    rows = con.execute("SELECT * FROM items").fetchall()
    quizzes = {}
    for r in rows:
        r = dict(r)
        if r["mod"] == "assign" and r.get("due") and r["due"] > now - 86400 and not r.get("submitted") \
                and r.get("my_status") not in ("done", "ignore"):
            add(f"a{r['cmid']}", ("مهلت: " if fa else "Due: ") + f"{r['name']} · {r['course']}", r["due"] - 1800, 30, r.get("url") or "")
        elif r["mod"] == "quiz":
            at = r.get("opens") or r.get("due")
            if at and at > now - 3600:
                base = re.sub(r"\(.*?\)", "", re.sub(r"\s*[-–].*$", "", r["name"])).strip() or r["name"]
                quizzes.setdefault((r["course"], at, base), r.get("url") or "")
    for (course, at, base), url in quizzes.items():
        add("q" + hashlib.md5(f"{course}|{at}|{base}".encode()).hexdigest()[:12], ("امتحان: " if fa else "Exam: ") + f"{base} · {course}", at, 90, url)
    for e in cfg.get("exams") or []:
        if e.get("at", 0) > now - 3600:
            add(f"x{e['id']}", ("امتحان: " if fa else "Exam: ") + f"{e.get('title', '')} · {e.get('course', '')}", e["at"], 90)
    code = {"Saturday": "SA", "Sunday": "SU", "Monday": "MO", "Tuesday": "TU", "Wednesday": "WE", "Thursday": "TH", "Friday": "FR"}
    pyday = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6}
    for k, c in (cfg.get("classes") or {}).items():
        days = [d for d in c.get("days") or [] if d in code]
        if not days:
            continue
        h, m = (int(x) for x in (c.get("start") or "08:00").split(":")[:2])
        today = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
        first = min(today + dt.timedelta(days=(pyday[d] - today.weekday()) % 7) for d in days)
        add(f"c{k}", ("کلاس: " if fa else "Class: ") + c.get("name", ""), int(first.timestamp()), int(c.get("minutes") or 90), "",
            f"FREQ=WEEKLY;BYDAY={','.join(code[d] for d in days)};COUNT={18 * len(days)}")
    lines.append("END:VCALENDAR")
    dest.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    return dest
