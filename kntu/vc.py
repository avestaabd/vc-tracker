"""Sync a Moodle VC site: courses, activities, assignment status/grades, files, notifications."""
import json
import logging
import re
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
from bs4 import BeautifulSoup

from . import common, notices, sites, submission
from .login import (browser_signin, load_cookies, load_session_cookies, logged_in,
                    requests_login, save_session_cookies)
from .common import (ASSIGN_DIR, course_name, get_credentials, meta_get, meta_set,
                     parse_activity_dates)

log = logging.getLogger("vc")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
SKIP_MODS = {"label"}


def is_offline(e):
    """True when an exception means the site could not be reached at all — a timeout, a refused or
    dead connection, a name that won't resolve — as opposed to the site answering with an error.
    Vadana is often down at night; sync uses this to keep the last good data and say the calm line
    instead of surfacing a raw error."""
    return isinstance(e, (requests.exceptions.ConnectionError, requests.exceptions.Timeout))
# One place for what counts as an online-class room: VC modules that are rooms, URL patterns and
# strong link texts for room links that are not VC modules (local plugins, meeting services), and
# what must never become a room (chat/messenger links, plain url/resource/forum and mod pages).
ROOM_RULES = {
    "mods": {"adobeconnect", "bigbluebuttonbn", "skyroom", "zoom", "jitsi", "webinar"},
    "url_re": re.compile(r"local/adobevc/join|skyroom|bigbluebutton|/bbb/|/webinar|/meeting/join|zoom\.us/j|zoom/j", re.I),
    # A bare join.php is not a room (enrol/group pages use it too): it only counts under /local/ or
    # /blocks/ and with a class-ish path word (strong link texts are rooms on their own).
    "join_re": re.compile(r"(?:^|/)(?:local|blocks)/[^?#]*join\.php", re.I),
    "classish_re": re.compile(r"adobe|connect|vc|bbb|meeting|webinar|class|online|live", re.I),
    "texts_fa": ("ورود به کلاس", "کلاس آنلاین", "جلسه آنلاین", "ورود به جلسه"),
    "texts_en": ("join meeting", "join class", "join seminar"),
    "never_re": re.compile(r"ble\.ir|t\.me|telegram|whatsapp|wa\.me|eitaa|rubika|"
                           r"mod/(url|resource|forum)/|mod/(adobeconnect|bigbluebuttonbn|skyroom|zoom|jitsi|webinar)/", re.I),
}
ONLINE_MODS = ROOM_RULES["mods"]


def room_rules():
    """ROOM_RULES plus the current site's sites.json overrides: an extra room url pattern
    (room_url_re) OR'd into url_re, and extra strong link texts (room_texts) appended to texts_fa.
    Without a matching profile — or with a bad sites file — this is ROOM_RULES itself."""
    prof = sites.profile_for(sites.current_host())
    extra_url, extra_texts = prof.get("room_url_re"), prof.get("room_texts")
    if not extra_url and not extra_texts:
        return ROOM_RULES
    return {**ROOM_RULES,
            "url_re": (re.compile(f"(?:{ROOM_RULES['url_re'].pattern})|(?:{extra_url})", re.I)
                       if extra_url else ROOM_RULES["url_re"]),
            "texts_fa": ROOM_RULES["texts_fa"] + tuple(extra_texts or ())}





def pick_current_courses(courses, now=None, grace_days=45, anchor_days=60):
    """The current semester's courses from a core_course_get_enrolled_courses_by_timeline_classification result.

    Keeps courses that are running, ended within grace_days, not started yet (next semester), or have no
    dates at all; also keeps any course whose startdate is within anchor_days of the semester anchor —
    the newest startdate among courses that already started (fallback: newest startdate overall) — so a
    teacher-set short enddate cannot drop a current course. Drops old past courses. The old rule
    "startdate == the latest startdate" dropped whole courses whose startdate differed or was 0 (on
    Vadana 6 courses became 1)."""
    now = int(time.time()) if now is None else int(now)
    grace = grace_days * 86400
    window = anchor_days * 86400
    starts = [int(c.get("startdate") or 0) for c in courses]
    past = [s for s in starts if 0 < s <= now]
    anchor = max(past) if past else max(starts, default=0)
    out = []
    for c in courses:
        sd = int(c.get("startdate") or 0)
        ed = int(c.get("enddate") or 0)
        if sd == 0 and ed == 0:
            out.append(c)                      # the site gives no dates at all: trust it
        elif sd > 0 and anchor > 0 and abs(sd - anchor) <= window:
            out.append(c)                      # started within the semester window (short enddate, etc.)
        elif ed >= now - grace:
            out.append(c)                      # running, or ended recently
        elif sd > now:
            out.append(c)                      # starts later (next semester)
        elif ed == 0 and sd > 0:
            out.append(c)                      # running with no end date
    return out


def courses_from_my_html(html):
    """Courses linked from /my/ or /my/courses.php as timeline-shaped dicts (no dates).
    Fallback for sites where the timeline AJAX fails or comes back empty (Vadana's custom /my/ dashboard)."""
    out, seen = [], set()
    for a in BeautifulSoup(html, "html.parser").select("a[href]"):
        m = re.search(r"/course/view\.php\?(?:[^&]*&)*id=(\d+)", a.get("href") or "")
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        out.append({"id": int(m.group(1)), "fullname": a.get_text(" ", strip=True) or f"course {m.group(1)}",
                    "startdate": 0, "enddate": 0})
    return out


def abs_url(href):
    """Room/activity urls are stored absolute: leave absolute hrefs alone, resolve the rest against the VC site."""
    if href.startswith(("http://", "https://")):
        return href
    return common.BASE + (href if href.startswith(("/", "//")) else "/" + href)


def dashboard_badges(soup):
    """[(course_id, name, badge_text)] from the /my/ dashboard: each course row's schedule badge,
    paired with its course link's id and text. Rows without a badge are skipped."""
    out = []
    for tr in soup.select("tr"):
        a = tr.select_one('a[href*="course/view.php"]')
        badge = tr.select_one(".custom-schedule-badge")
        if a is None or badge is None:
            continue
        m = re.search(r"[?&]id=(\d+)", a["href"] or "")
        out.append((int(m.group(1)) if m else None, a.get_text(" ", strip=True), badge.get_text(" ", strip=True)))
    return out


def badge_for(badges, course_id, name):
    """Badge text for a course: matched by its dashboard link's id first, then by name."""
    return next((t for cid, n, t in badges if (cid is not None and cid == course_id) or (n and n == name)), None)


def room_guess(vc, rm, get_badges=None):
    """rm["guess"] for a room that has none yet, trying in order: the linked schedule page (real held
    sessions -> guess(), planned-only rows -> explicit_guess()), the room's own session table, then the
    dashboard badge. Each step runs only while the guess is still empty, so a step that yields nothing
    never blocks the ones after it. get_badges: callable returning the parsed /my/ badge rows — the
    caller fetches them once per sync; skipped when None."""
    from . import schedule_guess, schedule_text
    if rm.get("guess"):
        return rm["guess"]
    if rm.get("schedule_url"):                # fetched only when the course page links one, once per room
        sess, planned = schedule_text.table_sessions(vc.get(rm["schedule_url"]).text)
        # real held sessions -> guess()'s noisy-log rounding; planned-only rows -> the planned time, as written
        g = schedule_guess.explicit_guess(sess) if planned else schedule_guess.guess(sess)
        if g:
            rm["guess"] = g
    if not rm.get("guess") and rm.get("cmid", 0) > 0:   # link rooms (negative cmid) have no mod page to read
        g = schedule_guess.guess(schedule_guess.sessions(vc.get(f"/mod/{rm['mod']}/view.php?id={rm['cmid']}").text))
        if g:
            rm["guess"] = g
    if not rm.get("guess") and rm.get("mod") in ("link", "adobevc") and get_badges is not None:
        text = badge_for(get_badges(), rm["course_id"], rm.get("course", ""))   # last resort: the /my/ badge
        if text:
            g = schedule_guess.explicit_guess(schedule_text.text_sessions(text))
            if g:
                rm["guess"] = g
    return rm.get("guess")


def link_rooms(soup, course_id):
    """Online-class links on a course page that are not VC modules (Vadana-style local plugins,
    external meeting services): URL pattern or strong link text, excluding chat/messenger links and
    plain url/resource/forum/mod pages (ROOM_RULES). A bare join.php needs the /local//blocks/
    prefix plus a class-ish path word; strong link texts are rooms on their own. Yields rooms keyed cmid -course_id —
    the caller keeps only the first one, since two link rooms would otherwise share that cmid."""
    rules = room_rules()
    for a in soup.select("a[href]"):
        href = a.get("href") or ""
        if not href:
            continue
        text = a.get_text(" ", strip=True)
        strong = (any(t in text for t in rules["texts_fa"])
                  or any(t in text.lower() for t in rules["texts_en"]))
        path = href.split("?", 1)[0].split("#", 1)[0]
        url_hit = (rules["url_re"].search(href) is not None or strong
                   or (rules["join_re"].search(href) is not None
                       and rules["classish_re"].search(path) is not None))
        if not url_hit or rules["never_re"].search(href):
            continue
        yield {"course_id": course_id, "cmid": -course_id, "mod": "link", "name": text or "کلاس آنلاین",
               "url": abs_url(href)}


def state_activities(state):
    """core_courseformat_get_state response -> (activities, room_cms).

    Activities carry the same keys the HTML scraper produces (cmid/mod/name/url/opens/due; opens/due stay
    None until merge_activity_dates fills them from the course page). Room_cms are the ONLINE_MODS course
    modules, which VC.activities turns into rooms exactly like the scraper does."""
    if isinstance(state, (str, bytes)):
        state = json.loads(state)      # the API can answer with the state as a JSON string, not an object
    acts, room_cms = [], []
    for c in state.get("cm", []):
        mod = c.get("module") or ""
        if mod in SKIP_MODS or not mod:
            continue
        if not c.get("uservisible", True):
            continue
        try:
            cmid = int(c["id"])
        except (KeyError, TypeError, ValueError):
            continue
        name = (c.get("name") or "").strip()
        if mod in ONLINE_MODS:
            room_cms.append({"cmid": cmid, "mod": mod, "name": name, "url": c.get("url") or ""})
            continue
        acts.append({"cmid": cmid, "mod": mod, "name": name, "url": c.get("url") or "",
                     "opens": None, "due": None})
    return acts, room_cms


def activity_link(li):
    """The activity's link, whichever markup generation the site writes: .activityname a (Moodle 4),
    a.aalink (3.x/4.x), .activityinstance a or its hyphenated spelling (3.x themes), or — older
    themes with no wrapper at all — the li's first link that is not a screen-reader skip link."""
    for sel in (".activityname a", "a.aalink", ".activityinstance a", ".activity-instance a"):
        a = li.select_one(sel)
        if a is not None:
            return a
    for cand in li.find_all("a", href=True):
        if cand.find_parent(class_="accesshide") is None:
            return cand
    return None


def activity_cmid(li, a):
    """The module id of an activity li: data-id first, then the li's own id="module-N", then the
    ?id= in the link's href (an external url module's href carries no id). None when nothing
    identifies the module — the caller skips the activity instead of crashing on it."""
    cid = str(li.get("data-id") or "").strip()
    if cid.isdigit():
        return int(cid)
    m = re.search(r"module-(\d+)", li.get("id") or "")
    if m:
        return int(m.group(1))
    if a is not None:
        m = re.search(r"[?&]id=(\d+)", a.get("href") or "")
        if m:
            return int(m.group(1))
    return None


def merge_activity_dates(soup, acts):
    """Fill opens/due of activities from the course page's activity-dates blocks, matched by data-id
    (else by the li's id="module-N"). Older 3.x pages write class="activity-dates" without the
    data-region attribute, so both spellings are accepted."""
    dates = {}
    for li in soup.select("li.activity"):
        block = li.select_one('[data-region="activity-dates"], .activity-dates')
        m = re.search(r"module-(\d+)", li.get("id") or "")
        cid = str(li.get("data-id") or "").strip() or (m.group(1) if m else "")
        if block is not None and cid:
            dates[cid] = parse_activity_dates(block.get_text(" ", strip=True))
    for a in acts:
        opens, due = dates.get(str(a["cmid"]), (None, None))
        a["opens"], a["due"] = opens, due


def page_schedule(soup):
    """(guess, schedule_url) from the course page's «برنامه کلاسی» block — the two schedule sources a
    room can have before its own session list: the block text itself (priority 1) and the sessions
    page it links to, a table like Vadana's class_info (priority 2). guess is schedule_guess.guess-
    shaped or None; schedule_url is absolute or None. A sites.json schedule_selector for this site,
    when it has one, picks the block; the «برنامه کلاسی» text walk is the fallback."""
    from . import schedule_guess, schedule_text
    block = None
    selector = sites.profile_for(sites.current_host()).get("schedule_selector")
    if selector:
        try:
            block = soup.select_one(selector)
        except Exception:
            block = None                          # a bad selector must not break the text walk
    if block is None:
        node = soup.find(string=re.compile("برنامه کلاسی"))
        if node is None:
            return None, None
        block = node.parent
        while block is not None and block.name is not None and block.name not in ("p", "div", "li", "section"):
            block = block.parent
    if block is None or block.name is None:
        return None, None
    guess = schedule_guess.explicit_guess(schedule_text.text_sessions(block.get_text(" ", strip=True)))
    link = block.find("a", href=True)
    if link is None:
        link = soup.select_one("a[href*='class_info'], a[href*='courseschedule']")   # e.g. «مشاهده آرشیو جلسات»
    return guess, (abs_url(link["href"]) if link is not None else None)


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
        if user is None and self._saved_session():
            return                                 # the saved sign-in is still alive: no login flow needed
        if user is None:
            user, pw = get_credentials()
        if not user:
            raise RuntimeError("No VC login saved yet. Open Settings in the app and enter your VC username and password.")
        r = requests_login(self.s, common.BASE, user, pw, mode or cfg.get("login", "auto"), cfg.get("login_way"))
        self.way = getattr(self.s, "login_way", None)
        self._grab_sesskey(r.text if "sesskey" in r.text else self.s.get(f"{common.BASE}/my/", timeout=30).text)
        save_session_cookies(self.s, common.BASE)   # next sync: one cheap request instead of the full login
        log.info("logged in")

    def _saved_session(self):
        """Try the saved sign-in cookies before any login flow: one cheap authenticated request.
        The full SSO login took 5-6 s of every sync; a session that is still alive answers in that
        one request. Cookie values are never printed or logged."""
        if not load_session_cookies(self.s, common.BASE):
            return False
        try:
            r = self.s.get(f"{common.BASE}/my/", timeout=30)
        except requests.RequestException:
            return False
        if not logged_in(r.url, common.BASE):
            return False
        self._grab_sesskey(r.text)
        log.info("logged in (saved session)")
        return True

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
        """Current-semester courses: timeline API first, /my/ links as fallback, deduped by id."""
        try:
            cs = pick_current_courses(self.ajax("core_course_get_enrolled_courses_by_timeline_classification",
                                                {"classification": "all", "limit": 0, "offset": 0, "sort": "fullname"})["courses"])
        except Exception as e:
            log.warning("course list API failed (%s); trying /my/", e)
            cs = []
        if not cs:
            cs = self._courses_from_my()
        seen, out = set(), []
        for c in cs:
            cid = str(c.get("id"))
            if cid not in seen:
                seen.add(cid)
                out.append(c)
        return out

    def _courses_from_my(self):
        for path in ("/my/", "/my/courses.php"):
            try:
                cs = courses_from_my_html(self.get(path).text)
            except Exception:
                continue
            if cs:
                return cs
        return []

    def activities(self, course_id):
        """Activities from the courseformat state API, with opens/due merged from the course page
        (fetched once per call for dates and the Vadana adobevc link); the HTML scraper is the fallback
        for sites where the API fails."""
        acts = None
        try:
            acts, room_cms = state_activities(self.ajax("core_courseformat_get_state", {"courseid": int(course_id)}))
        except Exception as e:
            log.warning("courseformat state failed (%s); scraping the course page", e)
        if acts is None:
            return self._activities_html(course_id)
        for r in room_cms:
            self.rooms.append({"course_id": course_id, **r})
        try:
            soup = BeautifulSoup(self.get(f"/course/view.php?id={course_id}").text, "html.parser")
        except Exception as e:
            log.warning("course page fetch failed (%s); activities without dates", e)
            soup = None
        if soup is not None:
            sched_guess, sched_url = page_schedule(soup)
            join = soup.select_one('a[href*="/local/adobevc/join.php"]')   # Azad (Vadana): class link on the course page
            if join:
                self.rooms.append({"course_id": course_id, "cmid": -course_id, "mod": "adobevc", "name": "کلاس آنلاین",
                                   "url": abs_url(join["href"])})
            else:
                rm = next(link_rooms(soup, course_id), None)   # other link rooms: keep the first
                if rm:
                    self.rooms.append(rm)
            for rm in self.rooms:                  # the course page's own schedule wins over the room's session list
                if rm["course_id"] == course_id:
                    if sched_guess and "guess" not in rm:
                        rm["guess"] = sched_guess
                    if sched_url and "schedule_url" not in rm:
                        rm["schedule_url"] = sched_url
            merge_activity_dates(soup, acts)
        return acts

    def _activities_html(self, course_id):
        soup = BeautifulSoup(self.get(f"/course/view.php?id={course_id}").text, "html.parser")
        out = []
        sched_guess, sched_url = page_schedule(soup)
        join = soup.select_one('a[href*="/local/adobevc/join.php"]')   # Azad (Vadana): class link on the course page
        if join:
            self.rooms.append({"course_id": course_id, "cmid": -course_id, "mod": "adobevc", "name": "کلاس آنلاین",
                               "url": abs_url(join["href"])})
        else:
            rm = next(link_rooms(soup, course_id), None)   # other link rooms: keep the first
            if rm:
                self.rooms.append(rm)
        for li in soup.select("li.activity"):
            mod = next((c[8:] for c in li.get("class", []) if c.startswith("modtype_")), None)
            if mod in SKIP_MODS or not mod:
                continue
            a = activity_link(li)
            inst = li.select_one(".instancename")
            if inst:
                for h in inst.select(".accesshide"):
                    h.decompose()
            name = (inst.get_text(" ", strip=True) if inst else "") or (a.get_text(" ", strip=True) if a else "")
            cmid = activity_cmid(li, a)
            if not cmid:
                continue
            if mod in ONLINE_MODS:
                self.rooms.append({"course_id": course_id, "cmid": cmid, "mod": mod, "name": name,
                                   "url": abs_url(a["href"]) if a else f"{common.BASE}/mod/{mod}/view.php?id={cmid}"})
                continue
            dates = li.select_one('[data-region="activity-dates"], .activity-dates')
            opens, due = parse_activity_dates(dates.get_text(" ", strip=True) if dates else "")
            out.append({"cmid": cmid, "mod": mod, "name": name,
                        "url": abs_url(a["href"]) if a else f"{common.BASE}/mod/{mod}/view.php?id={cmid}",
                        "opens": opens, "due": due})
        for rm in self.rooms:                  # the course page's own schedule wins over the room's session list
            if rm["course_id"] == course_id:
                if sched_guess and "guess" not in rm:
                    rm["guess"] = sched_guess
                if sched_url and "schedule_url" not in rm:
                    rm["schedule_url"] = sched_url
        return out

    def assign_detail(self, cmid):
        html = self.get(f"/mod/assign/view.php?id={cmid}").text
        soup = BeautifulSoup(html, "html.parser")
        rows = {}
        for tr in soup.select(".submissionstatustable tr, .feedback tr"):
            th, td = tr.find("th"), tr.find("td")
            if th and td:
                rows[th.get_text(" ", strip=True)] = td.get_text(" ", strip=True)
        # Moodle's own status classes first, then badges, then EN/FA labels (kntu/submission.py).
        submitted = submission.submitted(html)
        buttons = " ".join(b.get_text(" ", strip=True) for b in soup.select("#region-main .btn, #region-main input[type=submit]"))
        late_ok = any(w in buttons for w in ("تحویل تکلیف", "ویرایش", "Add submission", "Edit submission"))
        intro = soup.select_one(".activity-description, #intro")
        files = []
        if intro:
            for a in intro.select('a[href*="pluginfile.php"]'):
                files.append(abs_url(a["href"]))     # some sites write the attachment link relative
        return {
            "submitted": int(submitted),
            # the row labels are tried in both languages: an English site's rows are not Persian
            "submitted_at": (rows.get("آخرین تغییر") or rows.get("Last modified", "")) if submitted else "",
            "timing": rows.get("زمان باقیمانده") or rows.get("Time remaining", ""),
            "grade": rows.get("نمره") or rows.get("Grade", ""),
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


def fetch_needed(old, due, now):
    """True when an assignment's page must be re-fetched: never seen before, not already graded,
    and not (submitted with the due date more than 30 days in the past). An open assignment is
    fetched at most every 3 hours unless its due date is within 48 h (then every sync); a skipped
    one keeps its last known state."""
    if not old:
        return True
    if old.get("grade"):
        return False                        # graded: the grade will not change on its own
    if old.get("submitted") and due and now - due > 30 * 86400:
        return False                        # submitted long ago: nothing left to wait for
    last = old.get("last_checked") or 0
    soon = bool(due) and 0 < due - now <= 48 * 3600   # due within the next 48 h: watch it closely
    return not (now - last < 3 * 3600 and not soon)


GUESS_TTL = 24 * 3600                       # a room guess is fresh for this long


def reuse_guess(prev_room, now):
    """The previous sync's guess for this room when it is still worth keeping: an explicit
    (sure) schedule never changes, a guessed one only within 24 h — refetching the session
    log for every room on every sync was the slow part of the rooms step."""
    prev_room = prev_room or {}
    guess = prev_room.get("guess")
    if not guess:
        return None
    if guess.get("sure") or now - prev_room.get("guess_at", 0) < GUESS_TTL:
        return guess
    return None


def sync(con):
    """Pull everything from VC into the DB. Returns a list of (title, body, url) to notify."""
    t0 = time.time()
    steps = {}                                    # seconds per step, for the one timing line at the end
    act_t = assign_t = 0.0
    vc = VC()
    common.progress(con, 3, "login")
    t = time.time()
    vc.login()
    steps["login"] = time.time() - t
    common.progress(con, 8, "courses")
    news = []
    lang = common.CONFIG.get("lang", "fa")   # the notices speak the student's language
    now = int(time.time())
    t = time.time()
    courses = vc.courses()
    steps["courses"] = time.time() - t
    starts = [c["startdate"] for c in courses if c.get("startdate")]   # 0 = no date: ignore it
    semester_start = min(starts) if starts else now - 200 * 86400
    t = time.time()
    dues = vc.due_times(semester_start)
    steps["assignments"] = time.time() - t
    first_run = meta_get(con, "vc_synced_once", False)

    for ci, c in enumerate(courses):
        cname = course_name(c["id"], c["fullname"])
        common.progress(con, 10 + 70 * ci / max(len(courses), 1), "course", cname)
        t = time.time()
        acts = vc.activities(c["id"])
        took = time.time() - t
        act_t += took
        if took > 20:
            log.warning("course %s took %.1fs for its activities (over the 20 s mark)", c["id"], took)
        for act in acts:
            old = con.execute("SELECT * FROM items WHERE cmid=?", (act["cmid"],)).fetchone()
            old = dict(old) if old else None      # a plain dict: fetch_needed and the news checks read it by key
            row = {**act, "course_id": c["id"], "course": cname, "updated": now}
            if act["cmid"] in dues:
                row["due"] = dues[act["cmid"]]
            # one page per assignment per sync was the slowest step: skip the fetch when the
            # status cannot have changed (fetch_needed) — the DB keeps the last known state
            if act["mod"] == "assign" and fetch_needed(old, row.get("due") or (old.get("due") if old else None), now):
                t = time.time()
                det = vc.assign_detail(act["cmid"])
                assign_t += time.time() - t
                row.update({k: det[k] for k in ("submitted", "submitted_at", "timing", "grade", "late_ok")})
                row["last_checked"] = now    # when its page was last fetched: the 3 h window above
                folder = ASSIGN_DIR / safe(cname) / safe(act["name"])
                row["folder"] = str(folder)
                _save_assignment(vc, folder, cname, act, row, det)
                if old and det["grade"] and det["grade"] != old["grade"]:
                    news.append((notices.text("grade_posted", lang, course=cname), f"{act['name']}: {det['grade']}", act["url"]))
                if old and old["due"] and row.get("due") and row["due"] != old["due"]:
                    news.append((notices.text("deadline_changed", lang, course=cname), act["name"], act["url"]))
            if not old:
                row["first_seen"] = now
                if first_run:
                    news.append((notices.text("new_on_vc", lang, course=cname), act["name"], act["url"]))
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
    badges = None                             # /my/ schedule badges, fetched once per sync if any room needs them

    def get_badges():
        nonlocal badges
        if badges is None:
            try:
                badges = dashboard_badges(BeautifulSoup(vc.get("/my/").text, "html.parser"))
            except Exception:
                log.warning("dashboard badges unavailable; skipping the badge fallback")
                badges = []                   # failed: don't retry within this sync
        return badges

    t = time.time()
    prev_rooms = {r.get("cmid"): r for r in (meta_get(con, "online_rooms", []) or [])}
    for rm in vc.rooms:
        rm["course"] = next((course_name(c["id"], c["fullname"]) for c in courses if c["id"] == rm["course_id"]), "")
        prev_room = prev_rooms.get(rm["cmid"]) or {}
        guess = reuse_guess(prev_room, now)
        if guess:
            rm["guess"] = guess               # explicit schedule or a fresh guess: do not refetch
            rm["guess_at"] = prev_room.get("guess_at", now)   # keep the original computation time
        else:
            try:                              # weekly time: block guess (set while reading) -> room_guess chain
                if not rm.get("guess"):
                    room_guess(vc, rm, get_badges)
                    if rm.get("guess"):
                        rm["guess_at"] = now  # when the guess was computed: the 24 h window above
            except Exception:
                log.exception("schedule guess failed for room %s", rm["cmid"])
        rooms.append(rm)
    steps["rooms"] = time.time() - t
    meta_set(con, "online_rooms", rooms)
    common.progress(con, 92, "calendar")
    try:
        meta_set(con, "vc_events", vc.calendar_events())
    except Exception as e:
        log.warning("calendar: %s", e)
    from . import schedule_guess
    added = schedule_guess.fill_classes(rooms)
    if added:
        news.append((notices.text("classes_added", lang), "، ".join(added) + notices.text("classes_added_note", lang), None))
    meta_set(con, "vc_courses", [{"id": c["id"], "name": c.get("fullname", "")} for c in courses])   # health counts courses even before any activity lands
    meta_set(con, "vc_synced_once", True)
    meta_set(con, "vc_last_sync", now)
    con.commit()
    log.info("VC sync done, %d news", len(news))
    steps["activities"] = act_t
    steps["assignments"] += assign_t
    log.info("VC sync timing: login=%.1fs courses=%.1fs activities=%.1fs assignments=%.1fs rooms=%.1fs total=%.1fs",
             steps.get("login", 0.0), steps.get("courses", 0.0), steps["activities"],
             steps["assignments"], steps.get("rooms", 0.0), time.time() - t0)
    return news


ITEM_COLS = {"cmid", "course_id", "course", "mod", "name", "url", "opens", "due", "submitted", "submitted_at",
             "late_ok", "timing", "grade", "folder", "first_seen", "updated", "last_checked"}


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
