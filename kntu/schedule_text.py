"""One pure parser for weekly class times written as text or as a sessions table.

Iranian sites write the schedule in three shapes: the course-page block «برنامه کلاسی:
چهارشنبه 14:45 الی 17:45», the dashboard badge «چهارشنبه: از ساعت 14:45 تا 17:45», and a
sessions table with روز/تاریخ/از ساعت/تا ساعت/وضعیت columns where cancelled rows («لغو»,
«عدم برگزاری») must not count. Everything here ends as the session tuples schedule_guess.guess
consumes: (weekday, minutes_from_midnight, length_minutes).
"""
import re
from datetime import date

from .common import FA_DIGITS, jalali_to_gregorian
from .schedule_guess import DAYS

# weekday name (ZWNJ/spaces removed) -> English
DAY_EN = {"شنبه": "Saturday", "یکشنبه": "Sunday", "دوشنبه": "Monday", "سهشنبه": "Tuesday",
          "چهارشنبه": "Wednesday", "پنجشنبه": "Thursday", "جمعه": "Friday"}


def _day_alt(fa):
    """Regex for one weekday name with an optional ZWNJ or space inside it (سه‌شنبه/سه شنبه),
    never matching inside a longer name (شنبه within چهارشنبه/پنجشنبه/یکشنبه/دوشنبه/سه‌شنبه)."""
    i = fa.find("شنبه")
    if 0 < i < len(fa):
        return re.escape(fa[:i]) + r"[\s\u200c]?" + re.escape("شنبه")
    return re.escape(fa)


DAY_RE = re.compile("|".join(f"(?<!\\w){_day_alt(fa)}" for fa in sorted(DAY_EN, key=len, reverse=True)))
TIME = r"(\d{1,2})(?::(\d{2}))?"
TIME_FULL = re.compile(r"(\d{1,2}):(\d{2})")
RANGE_RE = re.compile(rf"{TIME}\s*(?:تا|الی|to|-|–|—)\s*{TIME}")
JALALI_RE = re.compile(r"(\d{4})/(\d{1,2})/(\d{1,2})")
CANCEL_RE = re.compile(r"لغو|عدم برگزاری")


def norm(s):
    """Persian/Arabic digits -> Latin, ZWNJ -> space (so سه‌شنبه and سه شنبه parse the same)."""
    return (s or "").translate(FA_DIGITS).replace("\u200c", " ")


def _weekday(fa):
    return DAY_EN.get(re.sub(r"[\s\u200c]", "", fa or ""))


def _hhmm(s):
    m = TIME_FULL.fullmatch((s or "").strip())
    if not m:
        return None
    h, mm = int(m.group(1)), int(m.group(2))
    return h * 60 + mm if h <= 23 and mm <= 59 else None


def _cell_time(s):
    """A table cell's time: 14:45, or a bare hour (8 = 08:00)."""
    t = norm(s).strip()
    return _hhmm(t) if ":" in t else (_hhmm(f"{t}:00") if t.isdigit() else None)


def text_sessions(text):
    """[(weekday, start, length)] from free text: «چهارشنبه: از ساعت 14:45 تا 17:45»,
    «شنبه ساعت ۸ تا ۱۰», «چهارشنبه ۸:۰۰ الی ۹:۳۰», «شنبه و یکشنبه ۸ تا ۱۰», «پنجشنبه ۱۰:۳۰ الی ۱۲:۳۰».
    One range with several days puts them all on the same time; one range per day pairs each with
    the day it follows."""
    s = norm(text)
    days = [(m.start(), wd) for m in DAY_RE.finditer(s) if (wd := _weekday(m.group(0)))]
    ranges = []
    for m in RANGE_RE.finditer(s):
        h1, m1, h2, m2 = m.groups()
        start, end = int(h1) * 60 + (int(m1) if m1 else 0), int(h2) * 60 + (int(m2) if m2 else 0)
        if int(h1) <= 23 and int(h2) <= 23 and (not m1 or int(m1) <= 59) and (not m2 or int(m2) <= 59):
            ranges.append((m.start(), start, end))
    if not days or not ranges:
        return []
    if len(ranges) == 1:                       # one range, possibly several days: they all share it
        _, start, end = ranges[0]
        return [(wd, start, max(30, end - start)) for _, wd in days]
    out = []                                   # each range belongs to the last day it follows
    for pos, start, end in ranges:
        wd = next((wd for p, wd in reversed(days) if p <= pos), None)
        if wd:
            out.append((wd, start, max(30, end - start)))
    return out


def table_sessions(html):
    """(sessions, planned) from a sessions table (روز/تاریخ/از ساعت/تا ساعت/وضعیت columns).

    Rows whose status says the class is cancelled («لغو», «عدم برگزاری») never count — unless every
    row is cancelled, in which case the planned rows are the schedule and planned is True (explicit
    time, no rounding); with real held sessions planned is False and guess() applies. Without a
    header, the first two clock times of a row are start/end and any cell with a day name is the day."""
    from bs4 import BeautifulSoup
    header, rows = None, []
    for tr in BeautifulSoup(html, "html.parser").select("table tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.select("th,td")]
        if not cells:
            continue
        if header is None and any("روز" in c for c in cells):
            header = cells
            continue
        rows.append(cells)

    def col_of(*names):
        return next((i for i, h in enumerate(header or []) if any(n in h for n in names)), None)

    day_col = col_of("روز")
    start_col = col_of("از ساعت", "شروع")
    end_col = col_of("تا ساعت", "پایان")
    status_col = col_of("وضعیت", "نتیجه")

    def cell(cells, i):
        return cells[i] if i is not None and i < len(cells) else ""

    all_rows, real = [], []
    for cells in rows:
        wd = _weekday(cell(cells, day_col))
        if wd is None and day_col is None:               # no header: any cell holding a day name is the day
            wd = next((w for w in map(_weekday, cells) if w), None)
        if wd is None:                                   # no day value: a Jalali date column works too
            m = next((JALALI_RE.search(norm(c)) for c in cells if JALALI_RE.search(norm(c))), None)
            if m:
                try:
                    wd = DAYS[date(*jalali_to_gregorian(*(int(g) for g in m.groups()))).weekday()]
                except ValueError:
                    pass
        start, end = _cell_time(cell(cells, start_col)), _cell_time(cell(cells, end_col))
        if start is None or end is None:                 # no usable columns: first two clock times in the row
            times = [t for t in (norm(c) for c in cells) if TIME_FULL.fullmatch(t)]
            if len(times) >= 2:
                start, end = _hhmm(times[0]), _hhmm(times[1])
        if wd is None or start is None or end is None:
            continue
        sess = (wd, start, max(30, end - start))
        all_rows.append(sess)
        status = cell(cells, status_col) if status_col is not None else " ".join(cells)
        if not CANCEL_RE.search(norm(status)):
            real.append(sess)
    if real:
        return real, False
    return (all_rows, True) if all_rows else ([], False)