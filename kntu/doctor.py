"""python -m kntu.doctor [site] — a quick health check of a VC site, for support.

What it looks at, in order: whether the site answers at all, whether it is a Moodle VC (and which
version, when a page says so), what its login page offers, and — when the student has a saved
browser sign-in for it — which of the AJAX calls the app uses actually answer. It only ever prints
what works or does not: no names, no course titles, no user data — a course count is the most
personal thing you will see.

    python -m kntu.doctor                          # the site configured in the app
    python -m kntu.doctor https://vc.example.ac.ir
    python -m kntu.doctor --en                     # English lines
    python -m kntu.doctor --json                   # the same facts as JSON, for the app
"""
import json
import re
import sys

import requests
from bs4 import BeautifulSoup

from . import common, login, sites

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36"
VERSION_RE = re.compile(r"Moodle\s+(\d+\.\d+)")

# the AJAX calls the app makes after sign-in, in the order they are useful; courseformat's
# courseid comes from the timeline call that runs before it
CALLS = [
    ("core_course_get_enrolled_courses_by_timeline_classification",
     {"classification": "all", "limit": 1, "offset": 0, "sort": "fullname"}),
    ("core_courseformat_get_state", {}),
    ("core_calendar_get_action_events_by_timesort", {"timesortfrom": 0, "limitnum": 1}),
    ("message_popup_get_popup_notifications", {"useridto": 0, "newestfirst": True, "limit": 1, "offset": 0}),
]
LABELS = {
    "core_course_get_enrolled_courses_by_timeline_classification": ("لیست درس‌ها", "Course list"),
    "core_courseformat_get_state": ("تگ‌ها و فعالیت‌های درس", "Course activities"),
    "core_calendar_get_action_events_by_timesort": ("رویدادها و تقویم", "Calendar events"),
    "message_popup_get_popup_notifications": ("اعلان‌های سایت", "Notifications"),
}

FA = {
    "no_site": "آدرس خالیه یا درست نیست.",
    "unreachable": "سایت در دسترس نیست — آدرس رو چک کن یا یه بار دیگه امتحان کن.",
    "not_moodle": "این آدرس شبیه سایت VC نیست.",
    "moodle": "سایت Moodle ه.",
    "version": "نسخه‌اش {v} ه.",
    "no_version": "نسخه‌اش توی صفحه‌ها نوشته نشده بود.",
    "way_form": "ورود با رمز عبور معمولی داره.",
    "way_sso": "ورود با حساب دانشگاهی هم داره.",
    "no_saved": "ورودی ذخیره نشده؛ برای بررسی قدم بعدی، اول توی برنامه وارد سایت شو (ورود مرورگریه).",
    "saved_used": "با همون ورودی ذخیره‌شده، درخواست‌های سایت رو چک می‌کنم…",
    "sesskey_none": "کلید امنیتی سایت پیدا نشد — احتمالاً ورودت منقضی شده.",
    "ajax_ok": "{label}: باز می‌شه",
    "ajax_bad": "{label}: باز نمی‌شه",
    "ajax_courses": "{label}: باز می‌شه ({n} درس)",
    "ajax_skip": "تگ درس چک نشد (درسی پیدا نشد که چک بشه).",
}
EN = {
    "no_site": "The address is empty or not usable.",
    "unreachable": "The site does not answer — check the address or try again.",
    "not_moodle": "This does not look like a VC site.",
    "moodle": "It is a Moodle site.",
    "version": "Version {v}.",
    "no_version": "The version is not written on the pages.",
    "way_form": "It has the normal password login.",
    "way_sso": "It also has the university-account login.",
    "no_saved": "No sign-in saved yet; to check the next step, sign in from the app first (browser sign-in).",
    "saved_used": "Checking the site's requests with that saved sign-in…",
    "sesskey_none": "No session key found on the site — the saved sign-in may have expired.",
    "ajax_ok": "{label}: answers",
    "ajax_bad": "{label}: does not answer",
    "ajax_courses": "{label}: answers ({n} courses)",
    "ajax_skip": "Course activities not checked (no course to check with).",
}


def _ajax(s, site, sesskey, method, args):
    """(ok, data) of one service.php call — the same call vc.py makes. Never raises; the data is
    only ever read for a course id or a count, never printed."""
    try:
        r = s.post(f"{site}/lib/ajax/service.php?sesskey={sesskey}&info={method}", timeout=30,
                   data=json.dumps([{"index": 0, "methodname": method, "args": args}]))
        res = r.json()[0]
        return (False, None) if res.get("error") else (True, res.get("data"))
    except Exception:
        return False, None


def inspect(site, session=None):
    """Structured facts about a VC site, for --json and for the app: normalized site, reachable,
    Moodle, version, what the login page offers, whether the saved sign-in still works and which
    AJAX calls answer (method, ok, skipped, course count). Machine-readable only — the sesskey
    value itself is never stored, and no personal data ever lands here. session can be injected
    for tests."""
    f = {"site": "", "error": None, "ok": False, "reachable": False, "moodle": False, "version": None,
         "login_form": False, "login_sso": False, "saved": False, "sesskey": False,
         "courses": None, "calls": []}
    site = sites.normalize_site_url(site)
    f["site"] = site
    if not site:
        f["error"] = "no_site"
    else:
        _scan(f, site, session or requests.Session())
    f["ok"] = f["error"] is None
    return f


def _scan(f, site, s):
    """Fills f by visiting the site — the steps of the old check(), as facts instead of lines."""
    if getattr(s, "headers", None) is not None:
        s.headers.setdefault("User-Agent", UA)
    try:                                            # 1) does it answer at all
        home = s.get(site, timeout=30)
    except Exception:
        f["error"] = "unreachable"
        return f
    f["reachable"] = True
    try:
        lr = s.get(site + "/login/index.php", timeout=30)
    except Exception:
        lr = None
    pages = [home.text] + ([lr.text] if lr is not None else [])
    soup = BeautifulSoup(lr.text if lr is not None else home.text, "html.parser")
    f["login_form"] = soup.select_one("input[name=password], input[type=password]") is not None
    f["login_sso"] = soup.select_one(login.SSO_SEL) is not None
    if not (f["login_form"] or f["login_sso"] or any("M.cfg" in p for p in pages)):   # 2) is it a Moodle VC
        f["error"] = "not_moodle"
        return f
    f["moodle"] = True
    f["version"] = next((m.group(1) for p in pages if (m := VERSION_RE.search(p))), None)
    if not login.load_cookies(s, site):             # 3) the AJAX calls, with the saved sign-in
        return f
    f["saved"] = True
    sesskey = ""
    try:
        m = re.search(r'"sesskey":"([^"]+)"', s.get(site + "/my/", timeout=30).text)
        if m:
            sesskey = m.group(1)
    except Exception:
        pass
    if not sesskey:
        return f
    f["sesskey"] = True                             # the value stays here, never in the facts
    cid = None
    for method, args in CALLS:
        call = {"method": method, "ok": False, "skipped": False, "n": None}
        f["calls"].append(call)
        if method == "core_courseformat_get_state":
            if cid is None:
                call["skipped"] = True
                continue
            args = {"courseid": cid}
        ok, data = _ajax(s, site, sesskey, method, args)
        call["ok"] = ok
        if ok and method == CALLS[0][0] and isinstance(data, dict):
            cs = data.get("courses") or []
            if cs and isinstance(cs[0], dict) and cs[0].get("id") is not None:
                cid = cs[0]["id"]
            call["n"] = len(cs)
            f["courses"] = len(cs)
    return f


def check(site, session=None, lang="fa"):
    """The health-check lines for a VC site. Returns (lines, ok): ok is True when the address
    answers and looks like a Moodle VC — whether or not the AJAX calls could be checked.
    session can be injected for tests; nothing personal is ever in the lines."""
    T = EN if lang == "en" else FA
    f = inspect(site, session)
    if f["error"]:
        return [T[f["error"]]], False
    out = [T["moodle"]]
    out.append(T["version"].format(v=f["version"]) if f["version"] else T["no_version"])
    if f["login_form"]:                             # what the login page offers
        out.append(T["way_form"])
    if f["login_sso"]:
        out.append(T["way_sso"])
    if not f["saved"]:
        return out + [T["no_saved"]], True
    out.append(T["saved_used"])
    if not f["sesskey"]:
        return out + [T["sesskey_none"]], True
    for call in f["calls"]:
        label = LABELS[call["method"]][1 if lang == "en" else 0]
        if call["skipped"]:
            out.append(T["ajax_skip"])
        elif call["n"] is not None:
            out.append(T["ajax_courses"].format(label=label, n=call["n"]))
        else:
            out.append((T["ajax_ok"] if call["ok"] else T["ajax_bad"]).format(label=label))
    return out, True


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    lang = "en" if "--en" in argv else common.CONFIG.get("lang", "fa")
    as_json = "--json" in argv
    argv = [a for a in argv if a not in ("--en", "--json")]
    site = argv[0] if argv else common.BASE
    if as_json:                       # the same facts the lines are made of, for the app to read
        f = inspect(site)
        print(json.dumps(f, ensure_ascii=False))
        return 0 if f["ok"] else 1
    lines, ok = check(site, lang=lang)
    for line in lines:
        print(line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())