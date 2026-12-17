"""VC Tracker auto-joiner.

Logs in to your Moodle VC, opens a course's online class (Adobe Connect or BigBlueButton) in Chrome,
stays until the class ends, then closes the browser.

Usage:
  python vc_join.py --set-credentials      # store username/password in the OS password store (you type them)
  python vc_join.py --check                # test login only
  python vc_join.py <course_key>           # join if a slot for this course is running now / starts soon (used by scheduled tasks)
  python vc_join.py <course_key> --now     # join right now for <minutes> regardless of the schedule
"""
import argparse
import datetime as dt
import getpass
import logging
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kntu import common, joinmsg                           # noqa: E402
from kntu.login import browser_login                       # noqa: E402
CFG = common.CONFIG
BASE = common.BASE
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # a cp1252 pipe must not crash on the Persian lines
(HERE / "logs").mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(HERE / "logs" / "vc_join.log", encoding="utf-8"), logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("vc")


def say(kind):
    """One calm sentence to the console and as a desktop notification, so a failed join never
    ends as a traceback in front of the student; the wording lives in kntu/joinmsg.py."""
    line = joinmsg.message(kind, CFG.get("lang", "fa"))
    log.info("%s", line)
    common.notify("کلاس آنلاین", line)

# Text that shows up when an Adobe Connect meeting is over / you were removed.
END_PATTERNS = re.compile(
    r"(meeting (has )?ended|host has ended|session has ended|you have been removed|"
    r"جلسه (به )?پایان|کلاس (به )?پایان|ended this meeting)",
    re.I,
)
OPEN_IN_BROWSER = re.compile(r"(open in browser|join in browser|مرورگر)", re.I)


def set_credentials():
    user = input("VC username: ").strip()
    pw = getpass.getpass("VC password (hidden): ")
    common.set_credentials(user, pw)
    print("Saved to the system password store (Credential Manager / Keychain).")


def get_credentials():
    if CFG.get("login") == "browser":          # signed in through Chrome: cookies, no password
        return None, None
    user, pw = common.get_credentials()
    if not user:
        say("login")          # one calm line: sign in again, or open the class from the VC site
        sys.exit(2)
    return user, pw


def todays_slot(course, now):
    """Return (start, end) datetimes of the slot for this course that is current or about to start, else None."""
    h, m = map(int, course["start"].split(":"))
    if DAYS[now.weekday()] not in course["days"]:
        return None
    start = now.replace(hour=h, minute=m, second=0, microsecond=0)
    end = start + dt.timedelta(minutes=course["minutes"])
    if start - dt.timedelta(minutes=30) <= now < end:
        return start, end
    return None


def login(page, user, pw):
    ok = browser_login(page, BASE, user, pw, CFG.get("login", "auto"))
    log.info("login %s", "ok" if ok else "FAILED")     # the guidance for the student is say("login")
    return ok


def click_open_in_browser(page, seconds=60):
    """Adobe Connect may show a launcher page asking app vs browser; pick browser."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        for frame in page.frames:
            try:
                btn = frame.get_by_role("button", name=OPEN_IN_BROWSER).or_(frame.get_by_role("link", name=OPEN_IN_BROWSER))
                if btn.count():
                    btn.first.click()
                    log.info("clicked 'Open in Browser'")
                    return True
            except Exception:
                pass
        time.sleep(2)
    return False


def meeting_over(page):
    try:
        for frame in page.frames:
            txt = frame.evaluate("() => document.body ? document.body.innerText : ''")
            if END_PATTERNS.search(txt or ""):
                return True
    except Exception:
        pass
    return False


def run(course_key, until):
    course = CFG["classes"][course_key]
    user, pw = get_credentials()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                channel="chrome",
                headless=False,
                args=["--autoplay-policy=no-user-gesture-required", "--start-maximized"],
            )
            try:
                ctx = browser.new_context(no_viewport=True, permissions=[])  # mic/camera stay off
                page = ctx.new_page()
                if not login(page, user, pw):
                    say("login")
                    return 1

                mod = course.get("mod", "adobeconnect")
                log.info("joining %s (%s)", course["name"], mod)
                if mod == "adobeconnect":
                    page.goto(f"{BASE}/mod/adobeconnect/view.php?id={course['cmid']}", wait_until="domcontentloaded")
                    sesskey = page.evaluate("() => window.M && M.cfg && M.cfg.sesskey")
                    page.goto(f"{BASE}/mod/adobeconnect/join.php?id={course['cmid']}&sesskey={sesskey}&groupid=0",
                              wait_until="domcontentloaded", timeout=60000)
                    click_open_in_browser(page)
                elif mod == "bigbluebuttonbn":
                    page.goto(f"{BASE}/mod/bigbluebuttonbn/view.php?id={course['cmid']}", wait_until="domcontentloaded")
                    btn = page.locator("#join_button_input, a.bbb-btn-action, button:has-text('Join'), a:has-text('Join'), "
                                       "button:has-text('ورود'), a:has-text('ورود')").first
                    with ctx.expect_page(timeout=60000) as new_page:
                        btn.click()
                    page = new_page.value
                    listen = page.get_by_role("button", name=re.compile("listen only|فقط شنیدن|Listen", re.I))
                    try:
                        listen.first.click(timeout=30000)
                    except Exception:
                        pass
                else:   # adobevc, link rooms and anything else: the room's stored url, or rebuild from mod/cmid
                    url = course.get("url")
                    if not url:
                        url = (f"{BASE}/local/adobevc/join.php?courseid={abs(int(course['cmid']))}" if mod == "adobevc"
                               else f"{BASE}/mod/{mod}/view.php?id={course['cmid']}")
                    page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    click_open_in_browser(page, seconds=15)
                log.info("in class at %s; staying until %s", page.url.split("?")[0], until.strftime("%H:%M"))

                ended_since = None
                while dt.datetime.now() < until:
                    if page.is_closed():
                        log.info("class window was closed")
                        break
                    if meeting_over(page):
                        ended_since = ended_since or time.time()
                        if time.time() - ended_since > 60:  # stays 'ended' for a minute -> leave
                            log.info("meeting ended")
                            break
                    else:
                        ended_since = None
                    time.sleep(30)
                log.info("leaving %s", course["name"])
                return 0
            finally:
                try:
                    browser.close()
                except Exception:
                    pass
    except Exception as e:
        say(joinmsg.kind_of(e))     # a crashed navigation becomes one calm line, not a traceback
        return 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("course", nargs="?", choices=list(CFG["classes"]) or None)
    ap.add_argument("--set-credentials", action="store_true")
    ap.add_argument("--check", action="store_true", help="test login only")
    ap.add_argument("--now", action="store_true", help="join immediately, ignore the schedule")
    a = ap.parse_args()

    if a.set_credentials:
        return set_credentials()
    if a.check:
        user, pw = get_credentials()
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome", headless=True)
            ok = login(b.new_page(), user, pw)
            b.close()
        print("Login OK" if ok else "Login FAILED")
        return 0 if ok else 1
    if not a.course:
        ap.error("give a course key or --check / --set-credentials")

    course = CFG["classes"][a.course]
    now = dt.datetime.now()
    if a.now:
        until = now + dt.timedelta(minutes=course["minutes"] + CFG["stay_after_min"])
    else:
        slot = todays_slot(course, now)
        if not slot:
            log.info("%s: no slot running now, nothing to do", a.course)
            return 0
        start, end = slot
        wait = (start - dt.timedelta(minutes=CFG["join_early_min"]) - now).total_seconds()
        if wait > 0:
            time.sleep(wait)
        until = end + dt.timedelta(minutes=CFG["stay_after_min"])
    return run(a.course, until)


if __name__ == "__main__":
    sys.exit(main() or 0)
