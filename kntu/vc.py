"""Sync a Moodle VC site: courses, activities, assignment status/grades, files, notifications."""
import json
import logging
import re
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
from bs4 import BeautifulSoup

from . import common
from .login import browser_signin, load_cookies, logged_in, requests_login
from .common import (ASSIGN_DIR, course_name, get_credentials, meta_get, meta_set,
                     parse_activity_dates)

log = logging.getLogger("vc")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
SKIP_MODS = {"label"}
ONLINE_MODS = {"adobeconnect", "bigbluebuttonbn", "skyroom", "zoom", "jitsi", "webinar"}


FA_DAYS = [("یکشنبه", "Sunday"), ("دوشنبه", "Monday"), ("سه شنبه", "Tuesday"), ("چهارشنبه", "Wednesday"),
           ("پنجشنبه", "Thursday"), ("جمعه", "Friday"), ("شنبه", "Saturday")]
SLOT = re.compile(r"(یکشنبه|دوشنبه|سه ?شنبه|چهارشنبه|پنج ?شنبه|جمعه|شنبه)\s*(\d{1,2}):(\d{2})\s*(?:الی|تا|-)\s*(\d{1,2}):(\d{2})")


def vadana_schedule(soup):
    """Weekly time from Vadana's «برنامه کلاسی: چهارشنبه 14:45 الی 17:45» line, as schedule_guess.guess returns it."""
    p = next((x for x in soup.select("p.vci-item") if "برنامه کلاسی" in x.get_text()), None)
    if not p:
        return None
    text = p.get_text(" ", strip=True).replace("\u200c", " ")
    slots = [(m.group(1).replace(" ", ""), int(m.group(2)) * 60 + int(m.group(3)), int(m.group(4)) * 60 + int(m.group(5)))
             for m in SLOT.finditer(text)]
    if not slots:
        return None
    start, end = slots[0][1], slots[0][2]
    names = {fa.replace(" ", ""): en for fa, en in FA_DAYS}
    days = [names[d] for d, st, _ in slots if st == start and d in names]
    return {"days": list(dict.fromkeys(days)), "start": f"{start // 60:02d}:{start % 60:02d}",
            "minutes": max(30, end - start), "sure": True}


class VC:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        self.sesskey = None
        self.rooms = []      # online-class rooms found while reading courses

    # ------------------------------------------------------------ auth
    def login(self, user=None, pw=None, mode=None):
        cfg = common.fresh() if common.BASE == common.CONFIG.get("site_url", "").rstrip("/") else common.CONFIG
        if (mode or cfg.get("login")) == "browser":
            return self._cookie_login()
        if user is None:
            user, pw = get_credentials()
        if not user:
            raise RuntimeError("No VC login saved yet. Open Settings in the app and enter your VC username and password.")
        r = requests_login(self.s, common.BASE, user, pw, mode or cfg.get("login", "auto"), cfg.get("login_way"))
        self.way = getattr(self.s, "login_way", None)
        self._grab_sesskey(r.text if "sesskey" in r.text else self.s.get(f"{common.BASE}/my/", timeout=30).text)
        log.info("logged in")

    def _cookie_login(self):
        """Signed in through the student's own Chrome window: reuse its cookies, refresh them quietly when expired."""
        self.way = "browser"
        for attempt in (1, 2):
            if load_cookies(self.s, common.BASE):
                r = self.s.get(f"{common.BASE}/my/", timeout=30)
                if logged_in(r.url, common.BASE):
                    self._grab_sesskey(r.text)
                    log.info("logged in (browser sign-in)")
                    return
            if attempt == 1 and not browser_signin(common.BASE, headless=True):
                break
        raise RuntimeError("signin: your VC sign-in has expired. Open Hamkelasi and sign in again with Chrome.")

    def mobile_key(self):
        """A Moodle mobile-app key for this account, asked for the way the official Moodle app does (launch.php),
        so the Hamkelasi web app on an iPhone can connect without a password. Returns "token" or "token:privatetoken"."""
        import base64, html as H, secrets
        from urllib.parse import urljoin
        url = (f"{common.BASE}/admin/tool/mobile/launch.php?service=moodle_mobile_app"
               f"&passport={secrets.token_hex(8)}&urlscheme=hamkelasi")
        for _ in range(8):
            r = self.s.get(url, allow_redirects=False, timeout=30)
            loc = r.headers.get("Location", "")
            m = re.match(r"hamkelasi://token=([A-Za-z0-9+/=]+)", loc) or re.search(r"hamkelasi://token=([A-Za-z0-9+/=]+)", r.text)
            if m:
                parts = base64.b64decode(m.group(1)).decode().split(":::")
                return parts[1] + (":" + parts[2] if len(parts) > 2 and parts[2] else "")
            if loc:
                url = urljoin(r.url, loc)
                continue
            c = re.search(r'href="([^"]*launch\.php[^"]*confirmed=1[^"]*)"', r.text)     # "open in the app?" page
            if c:
                url = H.unescape(urljoin(r.url, c.group(1)))
                continue
            break
        raise RuntimeError("VC did not give a mobile key (its mobile app may be switched off)")

    def _grab_sesskey(self, html):
        m = re.search(r'"sesskey":"([^"]+)"', html)
        if m:
            self.sesskey = m.group(1)

    def get(self, url):
        r = self.s.get(url if url.startswith("http") else common.BASE + url, timeout=60)
        r.raise_for_status()
        return r

    def ajax(self, method, args):
        r = self.s.post(f"{common.BASE}/lib/ajax/service.php?sesskey={self.sesskey}&info={method}", timeout=60,
                        data=json.dumps([{"index": 0, "methodname": method, "args": args}]))
        res = r.json()[0]
        if res.get("error"):
            raise RuntimeError(f"{method}: {res.get('exception', {}).get('errorcode')}")
        return res["data"]

    # ------------------------------------------------------------ data
    def courses(self):
        cs = self.ajax("core_course_get_enrolled_courses_by_timeline_classification",
                       {"classification": "all", "limit": 0, "offset": 0, "sort": "fullname"})["courses"]
        latest = max(c["startdate"] for c in cs)  # current semester only
        return [c for c in cs if c["startdate"] == latest]

    def activities(self, course_id):
        soup = BeautifulSoup(self.get(f"/course/view.php?id={course_id}").text, "html.parser")
        out = []
        join = soup.select_one('a[href*="/local/adobevc/join.php"]')   # Azad (Vadana): class link on the course page
        if join:
            self.rooms.append({"course_id": course_id, "cmid": -course_id, "mod": "adobevc", "name": "کلاس آنلاین",
                               "guess": vadana_schedule(soup)})
        for li in soup.select("li.activity"):
            mod = next((c[8:] for c in li.get("class", []) if c.startswith("modtype_")), None)
            if mod in SKIP_MODS or not mod:
                continue
            a = li.select_one(".activityname a, a.aalink")
            inst = li.select_one(".instancename")
            if inst:
                for h in inst.select(".accesshide"):
                    h.decompose()
            name = (inst.get_text(" ", strip=True) if inst else (a.get_text(" ", strip=True) if a else ""))
            cmid = int(li.get("data-id") or re.search(r"id=(\d+)", a["href"]).group(1)) if (li.get("data-id") or a) else None
            if not cmid:
                continue
            if mod in ONLINE_MODS:
                self.rooms.append({"course_id": course_id, "cmid": cmid, "mod": mod, "name": name})
                continue
            dates = li.select_one('[data-region="activity-dates"]')
            opens, due = parse_activity_dates(dates.get_text(" ", strip=True) if dates else "")
            out.append({"cmid": cmid, "mod": mod, "name": name, "url": a["href"] if a else f"{common.BASE}/mod/{mod}/view.php?id={cmid}",
                        "opens": opens, "due": due})
        return out

    def assign_detail(self, cmid):
        soup = BeautifulSoup(self.get(f"/mod/assign/view.php?id={cmid}").text, "html.parser")
        rows = {}
        for tr in soup.select(".submissionstatustable tr, .feedback tr"):
            th, td = tr.find("th"), tr.find("td")
            if th and td:
                rows[th.get_text(" ", strip=True)] = td.get_text(" ", strip=True)
        status = rows.get("وضعیت تحویل") or rows.get("Submission status") or ""
        submitted = any(w in status for w in ("تحویل داده شده", "Submitted", "submitted for grading"))
        buttons = " ".join(b.get_text(" ", strip=True) for b in soup.select("#region-main .btn, #region-main input[type=submit]"))
        late_ok = any(w in buttons for w in ("تحویل تکلیف", "ویرایش", "Add submission", "Edit submission"))
        intro = soup.select_one(".activity-description, #intro")
        files = []
        if intro:
            for a in intro.select('a[href*="pluginfile.php"]'):
                files.append(a["href"])
        return {
            "submitted": int(submitted),
            "submitted_at": rows.get("آخرین تغییر", "") if submitted else "",
            "timing": rows.get("زمان باقیمانده", ""),
            "grade": rows.get("نمره", ""),
            "late_ok": int(late_ok and not submitted),
            "intro_html": str(intro) if intro else "",
            "intro_text": intro.get_text("\n", strip=True) if intro else "",
            "files": files,
        }

    def due_times(self, since):
        """cmid -> due timestamp, from the calendar (exact times for open/overdue work)."""
        ev = self.ajax("core_calendar_get_action_events_by_timesort", {"timesortfrom": since, "limitnum": 50})["events"]
        out = {}
        for e in ev:
            m = re.search(r"id=(\d+)", e.get("url") or "")
            if m:
                out[int(m.group(1))] = e["timesort"]
        return out

    def calendar_events(self, months_back=1, months_ahead=3):
        """Every event on the VC calendar from last month to a few months ahead.
        Moodle reads year/month in the user's calendar type (Jalali on most Iranian sites), so try Jalali first."""
        import time as _t
        from .common import gregorian_to_jalali
        now = int(_t.time()); lt = _t.localtime(now)
        jy, jm, _ = gregorian_to_jalali(lt.tm_year, lt.tm_mon, lt.tm_mday)
        def month(y, m):
            r = self.ajax("core_calendar_get_calendar_monthly_view", {"year": y, "month": m, "courseid": 1, "categoryid": 0,
                                                                       "includenavigation": False, "mini": True, "day": 1})
            days = [d for w in r["weeks"] for d in w["days"]]
            return days, [e for d in days for e in d.get("events", [])]
        start = None
        for y, m in ((jy, jm), (lt.tm_year, lt.tm_mon)):
            days, _ = month(y, m)
            if days and days[0]["timestamp"] - 40 * 86400 < now < days[-1]["timestamp"] + 40 * 86400:
                start = (y, m); break
        if not start:
            return []
        out = {}
        for k in range(-months_back, months_ahead + 1):
            y, m = start[0], start[1] + k
            while m < 1: y, m = y - 1, m + 12
            while m > 12: y, m = y + 1, m - 12
            try:
                _, evs = month(y, m)
            except Exception:
                continue
            for e in evs:
                cm = re.search(r"[?&]id=(\d+)", e.get("url") or "")
                out[e["id"]] = {"id": e["id"], "name": e.get("name", ""), "type": e.get("eventtype", ""), "mod": e.get("modulename") or "",
                                "start": e["timestart"], "dur": e.get("timeduration") or 0, "course_id": (e.get("course") or {}).get("id"),
                                "url": e.get("url") or "", "cmid": int(cm.group(1)) if cm else None}
        return sorted(out.values(), key=lambda e: e["start"])

    def notifications(self):
        return self.ajax("message_popup_get_popup_notifications",
                         {"useridto": 0, "newestfirst": True, "limit": 30, "offset": 0})["notifications"]

    def download(self, url, dest: Path):
        r = self.s.get(url, timeout=120)
        r.raise_for_status()
        name = unquote(Path(urlparse(r.url).path).name) or "file"
        (dest / name).write_bytes(r.content)
        return name


def safe(s):
    return re.sub(r'[<>:"/\\|?*\n\r\t]+', " ", s).strip()[:80]


def sync(con):
    """Pull everything from VC into the DB. Returns a list of (title, body, url) to notify."""
    vc = VC()
    common.progress(con, 3, "login")
    vc.login()
    common.progress(con, 8, "courses")
    news = []
    now = int(time.time())
    courses = vc.courses()
    semester_start = min(c["startdate"] for c in courses)
    dues = vc.due_times(semester_start)
    first_run = meta_get(con, "vc_synced_once", False)

    for ci, c in enumerate(courses):
        cname = course_name(c["id"], c["fullname"])
        common.progress(con, 10 + 70 * ci / max(len(courses), 1), "course", cname)
        for act in vc.activities(c["id"]):
            old = con.execute("SELECT * FROM items WHERE cmid=?", (act["cmid"],)).fetchone()
            row = {**act, "course_id": c["id"], "course": cname, "updated": now}
            if act["cmid"] in dues:
                row["due"] = dues[act["cmid"]]
            if act["mod"] == "assign":
                det = vc.assign_detail(act["cmid"])
                row.update({k: det[k] for k in ("submitted", "submitted_at", "timing", "grade", "late_ok")})
                folder = ASSIGN_DIR / safe(cname) / safe(act["name"])
                row["folder"] = str(folder)
                _save_assignment(vc, folder, cname, act, row, det)
                if old and det["grade"] and det["grade"] != old["grade"]:
                    news.append((f"Grade posted: {cname}", f"{act['name']}: {det['grade']}", act["url"]))
                if old and old["due"] and row.get("due") and row["due"] != old["due"]:
                    news.append((f"Deadline changed: {cname}", act["name"], act["url"]))
            if not old:
                row["first_seen"] = now
                if first_run:
                    news.append((f"New on VC: {cname}", act["name"], act["url"]))
            cols = [k for k in row if k in ITEM_COLS]
            con.execute(
                f"INSERT INTO items({','.join(cols)}) VALUES({','.join('?' * len(cols))}) "
                f"ON CONFLICT(cmid) DO UPDATE SET {','.join(f'{k}=excluded.{k}' for k in cols if k != 'first_seen')}",
                [row[k] for k in cols])
            if row.get("submitted"):
                con.execute("UPDATE items SET my_status='done' WHERE cmid=? AND my_status='doing'", (row["cmid"],))
        con.commit()

    common.progress(con, 82, "notifs")
    for n in vc.notifications():
        if not con.execute("SELECT 1 FROM notifs WHERE id=?", (n["id"],)).fetchone():
            text = BeautifulSoup(n.get("text") or n.get("smallmessage") or "", "html.parser").get_text(" ", strip=True)
            con.execute("INSERT INTO notifs VALUES(?,?,?,?,?,0)",
                        (n["id"], n["subject"], text, n.get("contexturl") or "", n["timecreated"]))
    rooms = []
    common.progress(con, 86, "classes")
    for rm in vc.rooms:
        rm["course"] = next((course_name(c["id"], c["fullname"]) for c in courses if c["id"] == rm["course_id"]), "")
        try:                                  # weekly time, worked out from the room's past sessions
            from . import schedule_guess
            if "guess" not in rm:
                rm["guess"] = schedule_guess.guess(schedule_guess.sessions(vc.get(f"/mod/{rm['mod']}/view.php?id={rm['cmid']}").text))
        except Exception:
            log.exception("schedule guess failed for room %s", rm["cmid"])
        rooms.append(rm)
    meta_set(con, "online_rooms", rooms)
    common.progress(con, 92, "calendar")
    try:
        meta_set(con, "vc_events", vc.calendar_events())
    except Exception as e:
        log.warning("calendar: %s", e)
    from . import schedule_guess
    added = schedule_guess.fill_classes(rooms)
    if added:
        news.append(("Classes added", "، ".join(added) + " (from VC; check times in Classes)", None))
    meta_set(con, "vc_synced_once", True)
    meta_set(con, "vc_last_sync", now)
    con.commit()
    log.info("VC sync done, %d news", len(news))
    return news


ITEM_COLS = {"cmid", "course_id", "course", "mod", "name", "url", "opens", "due", "submitted", "submitted_at",
             "late_ok", "timing", "grade", "folder", "first_seen", "updated"}


def _save_assignment(vc, folder: Path, cname, act, row, det):
    """Keep a local folder per assignment: brief + attachments, ready to work on."""
    folder.mkdir(parents=True, exist_ok=True)
    from .common import fa_date
    brief = (f"# {act['name']}\n\nCourse: {cname}\nVC page: {act['url']}\n"
             f"Due: {fa_date(row.get('due'))}\nSubmitted: {'yes' if row.get('submitted') else 'no'}\n\n"
             f"## Description\n\n{det['intro_text'] or '(no description on VC; see attached files)'}\n")
    (folder / "ASSIGNMENT.md").write_text(brief, encoding="utf-8")
    files_dir = folder / "files"
    have = set(p.name for p in files_dir.iterdir()) if files_dir.exists() else set()
    for url in det["files"]:
        name = unquote(Path(urlparse(url).path).name)
        if name not in have:
            files_dir.mkdir(exist_ok=True)
            try:
                vc.download(url, files_dir)
            except Exception as e:
                log.warning("download failed %s: %s", url, e)
