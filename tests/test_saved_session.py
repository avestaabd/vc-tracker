"""The full SSO login ran on every sync (5-6 s of it) even when the student's session was still
alive. login() now tries the saved cookies with one cheap authenticated request first and only
goes through the full login flow when that fails; after a full login the cookies are saved again.
Cookie values must never be printed or logged. HTTP is mocked with FakeSession below."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_saved_session.py

from kntu import common
from kntu import vc as vcm

BASE = "https://vc.example"
PAGE = '{"sesskey":"tok123"}'


class FakeCookies:
    """Just enough of requests' cookie jar for load/save_session_cookies."""

    def __init__(self):
        self.items = []

    def set(self, name, value, domain=None, path=None):
        self.items.append(SimpleNamespace(name=name, value=value, domain=domain or "", path=path or "/"))

    def __iter__(self):
        return iter(self.items)


class FakeSession:
    """Records the GETs; /my/ answers with whatever the test scripted."""

    def __init__(self, my_url=BASE + "/my/", text=PAGE):
        self.cookies = FakeCookies()
        self.gets = []
        self.my_url = my_url
        self.text = text

    def get(self, url, timeout=None, **kw):
        self.gets.append(url)
        return SimpleNamespace(url=self.my_url, text=self.text)


def write_saved(value="old", base=BASE):
    (common.DATA / "vc_session.json").write_text(
        json.dumps({"base": base, "at": 0,
                    "cookies": [{"name": "MoodleSession", "value": value, "domain": base, "path": "/"}]}),
        encoding="utf-8")


class TestSavedSession(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        saved = (common.DATA, common.BASE, common.CONFIG, common.fresh)
        common.DATA = Path(tmp.name)
        common.BASE = BASE
        common.CONFIG = {"site_url": BASE, "lang": "fa"}
        common.fresh = lambda: common.CONFIG
        self.addCleanup(self._restore, saved)
        self.login_calls = []

    @staticmethod
    def _restore(saved):
        common.DATA, common.BASE, common.CONFIG, common.fresh = saved

    def fake_requests_login(self, s, base, user, pw, mode="auto", pref=None):
        self.login_calls.append((user, pw))
        s.cookies.items.append(SimpleNamespace(name="MoodleSession", value="fresh", domain=base, path="/"))
        return SimpleNamespace(url=BASE + "/my/", text=PAGE)

    def run_login(self, session=None):
        vc = vcm.VC()
        if session is not None:
            vc.s = session
        with mock.patch.object(vcm, "requests_login", self.fake_requests_login), \
                mock.patch.object(vcm, "get_credentials", lambda: ("stu", "pw")):
            vc.login()
        return vc

    def test_a_live_saved_session_skips_the_full_login(self):
        write_saved()
        s = FakeSession()
        vc = self.run_login(s)
        self.assertEqual(self.login_calls, [])             # no full login flow at all
        self.assertEqual(s.gets, [BASE + "/my/"])          # exactly one cheap request
        self.assertEqual(vc.sesskey, "tok123")
        self.assertEqual([c.value for c in s.cookies.items], ["old"])   # the saved cookie was used

    def test_an_expired_saved_session_falls_back_to_the_full_login(self):
        write_saved()
        s = FakeSession(my_url=BASE + "/login/index.php", text="<form>log in</form>")   # bounced to the login page
        vc = self.run_login(s)
        self.assertEqual(self.login_calls, [("stu", "pw")])
        self.assertEqual(vc.sesskey, "tok123")
        self.assertIn("fresh", [c.value for c in s.cookies.items])   # the new cookies are in the jar

    def test_a_dead_connection_falls_back_to_the_full_login(self):
        write_saved()

        class Dead(FakeSession):
            def get(self, url, timeout=None, **kw):
                self.gets.append(url)
                raise requests.exceptions.ConnectionError("no route")

        vc = self.run_login(Dead())
        self.assertEqual(self.login_calls, [("stu", "pw")])   # the cheap check failed quietly

    def test_no_saved_session_logs_in_and_saves_the_cookies(self):
        s = FakeSession()
        self.run_login(s)
        self.assertEqual(self.login_calls, [("stu", "pw")])
        d = json.loads((common.DATA / "vc_session.json").read_text(encoding="utf-8"))
        self.assertEqual(d["base"], BASE)
        self.assertEqual([c["name"] for c in d["cookies"]], ["MoodleSession"])

    def test_cookies_of_another_site_are_ignored(self):
        write_saved(base="https://other.example")
        s = FakeSession()
        self.run_login(s)
        self.assertEqual(self.login_calls, [("stu", "pw")])   # the file is for another site: full login

    def test_cookie_values_are_never_logged(self):
        with self.assertLogs("vc", level="DEBUG") as cm:
            write_saved(value="secret-old")
            self.run_login(FakeSession())                    # saved-session path
            s2 = FakeSession(my_url=BASE + "/login/index.php")
            self.login_calls.clear()
            self.run_login(s2)                               # full-login path
        joined = " ".join(cm.output)
        for secret in ("secret-old", "fresh", "MoodleSession"):
            self.assertNotIn(secret, joined)


if __name__ == "__main__":
    unittest.main()

class TestAccountSwitch(unittest.TestCase):
    def test_new_credentials_drop_the_saved_session(self):
        """Switching account on the same site must never keep signing in as the old student."""
        import sys, tempfile, types
        from pathlib import Path
        from unittest import mock
        from kntu import common
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "vc_session.json"
            f.write_text("{}", encoding="utf-8")
            fake = types.SimpleNamespace(set_password=lambda *a: None)
            with mock.patch.object(common, "DATA", Path(d)), mock.patch.dict(sys.modules, {"keyring": fake}):
                common.set_credentials("other-student", "x")
            self.assertFalse(f.exists())
