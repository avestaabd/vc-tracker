"""Work out a class's weekly schedule from the session list on its VC room page.

Adobe Connect rooms list every recorded session (start, end, length). Sessions that
start on the same weekday at about the same time, at least twice, are the regular class;
one-off sessions (problem-solving classes, make-ups) are dropped.
"""
import re
from collections import Counter, defaultdict
from datetime import date

from .common import jalali_to_gregorian

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
ROW = re.compile(r"(\d{1,2}):(\d{2})\s+(\d{4})/(\d{1,2})/(\d{1,2})")
LEN = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})")


def sessions(html):
    """[(weekday, minutes_from_midnight, length_min)] from a room page."""
    from bs4 import BeautifulSoup
    out = []
    for tr in BeautifulSoup(html, "html.parser").select("table tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.select("th,td")]
        when = [c for c in cells if ROW.fullmatch(c)]
        if not when:
            continue
        hh, mm, jy, jm, jd = map(int, ROW.fullmatch(when[0]).groups())     # first date column = start
        try:
            wd = DAYS[date(*jalali_to_gregorian(jy, jm, jd)).weekday()]
        except ValueError:
            continue
        ln = next((LEN.fullmatch(c) for c in cells if LEN.fullmatch(c)), None)
        length = int(ln.group(1)) * 60 + int(ln.group(2)) if ln else 0
        out.append((wd, hh * 60 + mm, length))
    return out


def guess(sess):
    """{"days": [...], "start": "HH:MM", "minutes": n, "sure": bool} or None.

    Classes start on the hour or half hour and teachers join a few minutes late, so each
    session counts for the half-hour slot it began in. The slot with the most sessions is
    the class time; every weekday with a session in that slot is a class day.
    """
    if not sess:
        return None
    slot = Counter((start // 30) * 30 for _, start, _ in sess)
    best = max(slot.values())
    start = min(t for t, n in slot.items() if n == best)
    hits = [(wd, ln) for wd, st, ln in sess if (st // 30) * 30 == start]
    days = sorted({wd for wd, _ in hits}, key=lambda d: (DAYS.index(d) + 2) % 7)   # week starts Saturday
    lengths = sorted(ln for _, ln in hits if ln)
    med = lengths[len(lengths) // 2] if lengths else 90
    return {"days": days, "start": f"{start // 60:02d}:{start % 60:02d}",
            "minutes": 90 if med <= 100 else int(round(med / 15) * 15), "sure": len(hits) >= 2}


def explicit_guess(sess):
    """{"days": [...], "start": "HH:MM", "minutes": n, "sure": True} or None — for schedules written
    explicitly (course-page blocks, dashboard badges, planned table rows): the exact time as written,
    no rounding. guess()'s half-hour slots exist only for noisy real session logs. Days are the ones
    sharing the first session's time, in the order written."""
    if not sess:
        return None
    _, start, minutes = sess[0]
    days = list(dict.fromkeys(wd for wd, st, _ in sess if st == start))
    return {"days": days, "start": f"{start // 60:02d}:{start % 60:02d}", "minutes": minutes, "sure": True}


def fill_classes(rooms):
    """Add a class for every room with a guessed schedule that the student hasn't set up or removed.
    Returns the names of classes added. Classes the student entered or edited are never changed."""
    from . import common, osutil
    cfg = common.load_config()
    classes = cfg.setdefault("classes", {})
    have = {c.get("cmid") for c in classes.values()}
    dismissed = set(cfg.get("classes_dismissed", []))
    added = []
    for rm in rooms:
        g = rm.get("guess")
        if not g or rm["cmid"] in have or rm["cmid"] in dismissed:
            continue
        entry = {"name": rm.get("course") or rm["name"], "cmid": rm["cmid"], "mod": rm["mod"],
                 "days": g["days"], "start": g["start"], "minutes": g["minutes"],
                 "remind": True, "auto": True}
        if rm.get("url"):                     # generic rooms (link rooms) are opened by their stored url
            entry["url"] = rm["url"]
        classes[f"auto{rm['cmid']}"] = entry
        added.append(rm.get("course") or rm["name"])
    if added:
        common.save_config(cfg)
        try:
            osutil.install_tasks(cfg)
        except Exception:
            common.logging.getLogger("vc").exception("could not schedule auto-join for new classes")
    return added
