"""kntu/doctor.py — the site health check. Every line is mocked HTTP: no network, no disk reads
for the site itself. The saved-sign-in path is driven by patching login.saved_cookies, so the
cookie-present and cookie-absent branches are both covered. Nothing personal may appear in a
line — these tests assert that too."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kntu import doctor, login


BASE = "https://vc.example.ac.ir"


class FakeResp:
    def __init__(self, text="", obj=None, url=BASE):
        self.text = text
        self.url = url
        self._obj = obj

    def json(self):
        if self._obj is None:
            raise ValueError("no json")
        return self._obj


class FakeSession:
    """Routes GETs by URL and POSTs to the AJAX endpoint by method name; records every call."""

    def __init__(self, pages, ajax=None, cookies=()):
        self.pages = pages                 # url -> text (or an Exception to raise)
        self.ajax = ajax or {}             # methodname -> (ok, data) or an Exception to raise
        self.cookies_seen = []
        self.calls = []                    # ("GET"|"POST", url)
        self.headers = {}
        self.cookies = self                # login.load_cookies does s.cookies.set(...)

    # login.load_cookies does s.cookies.set(name, value, domain=, path=)
    def set(self, name, value, domain="", path="/"):
        self.cookies_seen.append(name)

    def get(self, url, timeout=None):
        self.calls.append(("GET", url))
        page = self.pages.get(url)
        if isinstance(page, Exception):
            raise page
        if page is None:
            raise KeyError(url)
        return FakeResp(text=page, url=url)

    def post(self, url, timeout=None, data=None):
        self.calls.append(("POST", url))
        method = next((m for m in self.ajax if f"&info={m}" in url), None)
        if method is None:
            raise KeyError(url)
        res = self.ajax[method]
        if isinstance(res, Exception):
            raise res
        ok, payload = res
        body = [{"index": 0, "error": "sitedown"}] if not ok else [{"index": 0, "data": payload}]
        return FakeResp(obj=body)


MOODLE_LOGIN = """<html><body>
<p>Moodle 4.1 (Build: 20231016)</p>
<form action="/login/index.php" method="post">
  <input name="username" type="text"><input name="password" type="password">
</form></body></html>"""
SSO_LOGIN = """<html><body><a href="/auth/oauth2/login.php">ورود با حساب دانشگاهی</a></body></html>"""
PLAIN_HOME = "<html><body>University portal</body></html>"


def patched_saved(cookies):
    return mock.patch.object(login, "saved_cookies", return_value=cookies)


class TestReachability(unittest.TestCase):
    def test_unreachable_site(self):
        s = FakeSession({BASE: ConnectionError("down")})
        lines, ok = doctor.check(BASE, session=s)
        self.assertFalse(ok)
        self.assertIn(doctor.FA["unreachable"], lines)

    def test_no_site(self):
        lines, ok = doctor.check("", session=FakeSession({}))
        self.assertFalse(ok)
        self.assertEqual(lines, [doctor.FA["no_site"]])

    def test_not_a_moodle_site(self):
        s = FakeSession({BASE: PLAIN_HOME, BASE + "/login/index.php": PLAIN_HOME})
        lines, ok = doctor.check(BASE, session=s)
        self.assertFalse(ok)
        self.assertIn(doctor.FA["not_moodle"], lines)

    def test_input_is_normalized_before_any_fetch(self):
        s = FakeSession({BASE: PLAIN_HOME, BASE + "/login/index.php": PLAIN_HOME})
        doctor.check(BASE + "/login/index.php?redirect=1", session=s)
        self.assertEqual(s.calls[0], ("GET", BASE))          # the junk path is gone before the first fetch


class TestSiteShape(unittest.TestCase):
    def test_moodle_form_version_and_no_cookies(self):
        s = FakeSession({BASE: PLAIN_HOME, BASE + "/login/index.php": MOODLE_LOGIN})
        with patched_saved([]):
            lines, ok = doctor.check(BASE, session=s)
        self.assertTrue(ok)
        self.assertIn(doctor.FA["moodle"], lines)
        self.assertTrue(any("4.1" in x for x in lines))       # version from the login page
        self.assertIn(doctor.FA["way_form"], lines)
        self.assertIn(doctor.FA["no_saved"], lines)
        self.assertFalse(any(u.endswith("/my/") for _m, u in s.calls))   # stopped before the AJAX step

    def test_sso_button_counts(self):
        s = FakeSession({BASE: PLAIN_HOME, BASE + "/login/index.php": SSO_LOGIN})
        with patched_saved([]):
            lines, _ok = doctor.check(BASE, session=s)
        self.assertIn(doctor.FA["way_sso"], lines)

    def test_version_absent_is_said_plainly(self):
        s = FakeSession({BASE: PLAIN_HOME, BASE + "/login/index.php": SSO_LOGIN})
        with patched_saved([]):
            lines, _ok = doctor.check(BASE, session=s)
        self.assertIn(doctor.FA["no_version"], lines)

    def test_english_lines(self):
        s = FakeSession({BASE: PLAIN_HOME, BASE + "/login/index.php": MOODLE_LOGIN})
        with patched_saved([]):
            lines, _ok = doctor.check(BASE, session=s, lang="en")
        self.assertIn(doctor.EN["moodle"], lines)
        self.assertIn(doctor.EN["no_saved"], lines)


class TestAjaxChecks(unittest.TestCase):
    COOKIE = [{"name": "MoodleSession", "value": "x", "domain": "vc.example.ac.ir", "path": "/"}]

    def session(self, ajax, my_page='{"sesskey":"abc"}'):
        return FakeSession({BASE: PLAIN_HOME, BASE + "/login/index.php": MOODLE_LOGIN,
                            BASE + "/my/": my_page}, ajax=ajax)

    def test_saved_signin_runs_the_calls(self):
        ajax = {
            "core_course_get_enrolled_courses_by_timeline_classification": (True, {"courses": [{"id": 7}]}),
            "core_courseformat_get_state": (True, {}),
            "core_calendar_get_action_events_by_timesort": (True, {"events": []}),
            "message_popup_get_popup_notifications": (True, {"notifications": []}),
        }
        s = self.session(ajax)
        with patched_saved(self.COOKIE):
            lines, ok = doctor.check(BASE, session=s)
        self.assertTrue(ok)
        self.assertIn(doctor.FA["saved_used"], lines)
        self.assertTrue(any("لیست درس‌ها" in x and "باز می‌شه" in x for x in lines))
        posted = [u for m, u in s.calls if m == "POST"]
        self.assertTrue(any("core_courseformat_get_state" in u for u in posted))   # cid from the timeline call
        self.assertEqual(s.cookies_seen, ["MoodleSession"])

    def test_course_count_is_the_only_number_shown(self):
        ajax = {
            "core_course_get_enrolled_courses_by_timeline_classification": (True, {"courses": [{"id": 7}, {"id": 9}]}),
            "core_courseformat_get_state": (True, {}),
            "core_calendar_get_action_events_by_timesort": (True, {"events": []}),
            "message_popup_get_popup_notifications": (True, {"notifications": []}),
        }
        with patched_saved(self.COOKIE):
            lines, _ok = doctor.check(BASE, session=self.session(ajax))
        course_line = next(x for x in lines if "لیست درس‌ها" in x)
        self.assertIn("2 درس", course_line)                 # a count, never a course name or id

    def test_a_failing_call_is_said_plainly(self):
        ajax = {
            "core_course_get_enrolled_courses_by_timeline_classification": (True, {"courses": []}),
            "core_calendar_get_action_events_by_timesort": (False, None),
            "message_popup_get_popup_notifications": (True, {"notifications": []}),
        }
        with patched_saved(self.COOKIE):
            lines, ok = doctor.check(BASE, session=self.session(ajax))
        self.assertTrue(ok)                                  # the site itself is fine
        self.assertTrue(any("رویدادها و تقویم" in x and "باز نمی‌شه" in x for x in lines))

    def test_no_course_to_check_the_activities_with(self):
        ajax = {
            "core_course_get_enrolled_courses_by_timeline_classification": (True, {"courses": []}),
            "core_calendar_get_action_events_by_timesort": (True, {"events": []}),
            "message_popup_get_popup_notifications": (True, {"notifications": []}),
        }
        with patched_saved(self.COOKIE):
            lines, _ok = doctor.check(BASE, session=self.session(ajax))
        self.assertIn(doctor.FA["ajax_skip"], lines)

    def test_no_courseformat_post_when_there_is_no_course(self):
        ajax = {
            "core_course_get_enrolled_courses_by_timeline_classification": (True, {"courses": []}),
            "core_calendar_get_action_events_by_timesort": (True, {"events": []}),
            "message_popup_get_popup_notifications": (True, {"notifications": []}),
        }
        s = self.session(ajax)
        with patched_saved(self.COOKIE):
            doctor.check(BASE, session=s)
        self.assertFalse(any("core_courseformat_get_state" in u for m, u in s.calls if m == "POST"))

    def test_expired_signin_without_a_sesskey(self):
        s = self.session({}, my_page="<html><body>please log in again</body></html>")
        with patched_saved(self.COOKIE):
            lines, ok = doctor.check(BASE, session=s)
        self.assertTrue(ok)
        self.assertIn(doctor.FA["sesskey_none"], lines)
        self.assertFalse(any(m == "POST" for m, _u in s.calls))

    def test_no_line_carries_a_cookie_or_session_value(self):
        ajax = {
            "core_course_get_enrolled_courses_by_timeline_classification": (True, {"courses": [{"id": 7}]}),
            "core_courseformat_get_state": (True, {}),
            "core_calendar_get_action_events_by_timesort": (True, {"events": []}),
            "message_popup_get_popup_notifications": (True, {"notifications": []}),
        }
        with patched_saved(self.COOKIE):
            lines, _ok = doctor.check(BASE, session=self.session(ajax))
        joined = " ".join(lines)
        self.assertNotIn("MoodleSession", joined)
        self.assertNotIn("abc", joined)                      # the sesskey never leaks into a line


class TestFactsAndJson(unittest.TestCase):
    """inspect() and --json: the same facts the lines are made of, machine-readable for the app —
    and never holding anything personal (the sesskey value itself is never stored)."""

    COOKIE = [{"name": "MoodleSession", "value": "x", "domain": "vc.example.ac.ir", "path": "/"}]

    def ajax(self):
        return {
            "core_course_get_enrolled_courses_by_timeline_classification": (True, {"courses": [{"id": 7}, {"id": 9}]}),
            "core_courseformat_get_state": (True, {}),
            "core_calendar_get_action_events_by_timesort": (True, {"events": []}),
            "message_popup_get_popup_notifications": (True, {"notifications": []}),
        }

    def test_full_facts(self):
        s = FakeSession({BASE: PLAIN_HOME, BASE + "/login/index.php": MOODLE_LOGIN,
                         BASE + "/my/": '{"sesskey":"abc"}'}, ajax=self.ajax())
        with patched_saved(self.COOKIE):
            f = doctor.inspect(BASE, session=s)
        self.assertTrue(f["ok"])
        self.assertEqual(f["site"], BASE)
        self.assertTrue(f["reachable"] and f["moodle"] and f["saved"] and f["sesskey"])
        self.assertEqual(f["version"], "4.1")
        self.assertTrue(f["login_form"])
        self.assertEqual(f["courses"], 2)
        self.assertEqual([(c["method"], c["ok"], c["skipped"]) for c in f["calls"]],
                         [("core_course_get_enrolled_courses_by_timeline_classification", True, False),
                          ("core_courseformat_get_state", True, False),
                          ("core_calendar_get_action_events_by_timesort", True, False),
                          ("message_popup_get_popup_notifications", True, False)])

    def test_facts_never_hold_the_sesskey_or_a_cookie(self):
        s = FakeSession({BASE: PLAIN_HOME, BASE + "/login/index.php": MOODLE_LOGIN,
                         BASE + "/my/": '{"sesskey":"supersecret"}'}, ajax=self.ajax())
        with patched_saved(self.COOKIE):
            blob = json.dumps(doctor.inspect(BASE, session=s))
        self.assertNotIn("supersecret", blob)                # only a yes/no, never the value
        self.assertNotIn("MoodleSession", blob)

    def test_facts_when_unreachable(self):
        f = doctor.inspect(BASE, session=FakeSession({BASE: ConnectionError("down")}))
        self.assertFalse(f["ok"])
        self.assertEqual(f["error"], "unreachable")
        self.assertFalse(f["moodle"])
        self.assertEqual(f["calls"], [])

    def test_facts_when_no_site(self):
        f = doctor.inspect("", session=FakeSession({}))
        self.assertEqual(f["error"], "no_site")
        self.assertFalse(f["ok"])

    def test_main_json_flag(self):
        import io
        from contextlib import redirect_stdout
        s = FakeSession({BASE: PLAIN_HOME, BASE + "/login/index.php": MOODLE_LOGIN})
        with patched_saved([]), mock.patch.object(doctor.requests, "Session", return_value=s):
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = doctor.main(["--json", BASE])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(buf.getvalue())["moodle"])


if __name__ == "__main__":
    unittest.main()