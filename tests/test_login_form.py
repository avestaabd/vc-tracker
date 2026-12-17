"""Generic form login: the password form is found wherever /login/index.php lands (a custom
page like /local/vadanalogin/ included), filled by the usual names, hidden fields kept, and
posted to the form's own action. Fixtures are scrubbed copies of the research samples."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bs4 import BeautifulSoup

from kntu import login
from tests import support

BASE = "https://site.example"


class FakeResp:
    def __init__(self, url, text=""):
        self.url, self.text = url, text


class FakeSession:
    """Records what the login code sends; get() serves canned pages, post() a canned result."""

    def __init__(self, pages, post_url=BASE + "/my/"):
        self.pages = pages            # requested url -> (final url, page text)
        self.post_url = post_url
        self.calls = []               # ("GET"|"POST", url, data|None)
        self.headers = {}             # probe() sets a User-Agent on it

    def get(self, url, timeout=None):
        self.calls.append(("GET", url, None))
        final, text = self.pages[url]
        return FakeResp(final, text)

    def post(self, url, data=None, timeout=None):
        self.calls.append(("POST", url, data or {}))
        return FakeResp(self.post_url)


def soup_of(html):
    return BeautifulSoup(html, "html.parser")


class TestPasswordFormFinder(unittest.TestCase):
    def test_skips_forms_without_a_password_box(self):
        page = soup_of("""<html><body>
            <form id="search" action="/search"><input name="q"><button>go</button></form>
            <form id="login" action="/login/index.php">
              <input type="hidden" name="logintoken" value="t">
              <input name="username" type="text"><input name="password" type="password">
            </form></body></html>""")
        form = login._password_form(page)
        self.assertIsNotNone(form)
        self.assertEqual(form.get("id"), "login")

    def test_none_when_no_password_form(self):
        page = soup_of("<html><body><form action='/search'><input name='q'></form></body></html>")
        self.assertIsNone(login._password_form(page))


class TestMoodleFormLogin(unittest.TestCase):
    def test_custom_page_form_is_filled_and_posted_to_its_action(self):
        # /login/index.php redirected to the custom vadana-style page; the password form there
        # posts to the site's /4051/login/index.php, not to the page it was served from.
        s = FakeSession({BASE + "/4051/login/index.php":
                         (BASE + "/4051/local/vadanalogin/",
                          support.fixture("vadana_login_page.html"))})
        login._moodle_form_login(s, BASE + "/4051", "/login/index.php", "stu1", "pw1")
        self.assertEqual([c[:2] for c in s.calls],
                         [("GET", BASE + "/4051/login/index.php"),
                          ("POST", BASE + "/4051/login/index.php")])
        data = s.calls[1][2]
        self.assertEqual(data["username"], "stu1")
        self.assertEqual(data["password"], "pw1")
        self.assertEqual(data["logintoken"], "[x]")          # hidden field kept
        self.assertNotIn("modal_op", data)                   # the decoy form was not used

    def test_stock_moodle_form_posts_username_password_logintoken(self):
        s = FakeSession({BASE + "/login/index.php":
                         (BASE + "/login/index.php", support.fixture("kntu_login_page.html"))})
        login._moodle_form_login(s, BASE, "/login/index.php", "stu1", "pw1")
        self.assertEqual([c[:2] for c in s.calls],
                         [("GET", BASE + "/login/index.php"), ("POST", BASE + "/login/index.php")])
        data = s.calls[1][2]
        self.assertEqual(data, {"logintoken": "[x]", "username": "stu1", "password": "pw1"})

    def test_falls_back_to_plain_post_without_a_parseable_form(self):
        page = "<html><body><input type='hidden' name='logintoken' value='tok'></body></html>"
        s = FakeSession({BASE + "/login/index.php": (BASE + "/login/index.php", page)})
        login._moodle_form_login(s, BASE, "/login/index.php", "stu1", "pw1")
        self.assertEqual([c[:2] for c in s.calls], [("GET", BASE + "/login/index.php"),
                                                    ("POST", BASE + "/login/index.php")])
        self.assertEqual(s.calls[1][2], {"username": "stu1", "password": "pw1", "logintoken": "tok"})


class TestFillForm(unittest.TestCase):
    def fill(self, html, page_url=BASE + "/login/index.php"):
        form = soup_of(html).find("form")
        return login._fill_form(form, page_url, "stu1", "pw1")

    def test_username_by_common_name(self):
        _, data = self.fill("<form><input name='user' type='text'>"
                            "<input name='password' type='password'></form>")
        self.assertEqual(data["user"], "stu1")
        self.assertEqual(data["password"], "pw1")

    def test_unrecognised_username_field_gets_the_first_text_box(self):
        _, data = self.fill("<form><input name='karnam' type='text'>"
                            "<input name='password' type='password'></form>")
        self.assertEqual(data["karnam"], "stu1")

    def test_hidden_fields_kept_and_relative_action_resolved(self):
        action, data = self.fill("<form action='login/index.php'>"
                                 "<input type='hidden' name='logintoken' value='t1'>"
                                 "<input type='hidden' name='anchor' value='#top'>"
                                 "<input name='username' type='text'>"
                                 "<input name='password' type='password'></form>",
                                 page_url="https://site.example/local/vadanalogin/")
        self.assertEqual(action, "https://site.example/local/vadanalogin/login/index.php")
        self.assertEqual(data["logintoken"], "t1")
        self.assertEqual(data["anchor"], "#top")


class TestRequestsLoginMoodleWay(unittest.TestCase):
    def test_end_to_end_on_a_custom_login_page(self):
        s = FakeSession({BASE + "/login/index.php":
                         (BASE + "/local/vadanalogin/", support.fixture("vadana_login_page.html"))})
        r = login.requests_login(s, BASE, "stu1", "pw1", mode="moodle")
        self.assertTrue(login.logged_in(r.url, BASE))
        self.assertEqual(s.login_way, "moodle")
        data = [c for c in s.calls if c[0] == "POST"][0][2]
        self.assertEqual(data["username"], "stu1")
        self.assertEqual(data["password"], "pw1")
        self.assertIn("logintoken", data)


class TestProbeMoodleSite(unittest.TestCase):
    """probe's moodle_site: whether the address looks like a Moodle VC at all — a form or an SSO
    button on the login page, or M.cfg on that page or the home page. No network."""

    SSO_PAGE = """<html><body><a href="/auth/oauth2/login.php">ورود با حساب دانشگاهی</a></body></html>"""
    NOT_MOODLE_PAGE = "<html><head><title>404</title></head><body>Not Found</body></html>"
    PLAIN_HOME = "<html><body>University portal</body></html>"
    MCFG_HOME = """<html><script>var M = {}; M.cfg = {"wwwroot": "https://site.example"};</script></html>"""

    def get_urls(self, s):
        return [u for _m, u, _d in s.calls]

    def test_moodle_login_page_needs_no_home_fetch(self):
        s = FakeSession({BASE + "/login/index.php": (BASE + "/login/index.php",
                                                     support.fixture("kntu_login_page.html"))})
        r = login.probe(BASE, s)
        self.assertTrue(r["moodle_site"])
        self.assertTrue(r["moodle"])
        self.assertEqual(self.get_urls(s), [BASE + "/login/index.php"])   # answered by the login page alone

    def test_sso_button_alone_counts(self):
        s = FakeSession({BASE + "/login/index.php": (BASE + "/login/index.php", self.SSO_PAGE)})
        r = login.probe(BASE, s)
        self.assertTrue(r["moodle_site"])
        self.assertFalse(r["moodle"])
        self.assertTrue(r["sso"])

    def test_plain_site_is_not_moodle_and_checks_the_home_page(self):
        s = FakeSession({BASE + "/login/index.php": (BASE + "/login/index.php", self.NOT_MOODLE_PAGE),
                         BASE: (BASE, self.PLAIN_HOME)})
        r = login.probe(BASE, s)
        self.assertFalse(r["moodle_site"])
        self.assertEqual(self.get_urls(s), [BASE + "/login/index.php", BASE])

    def test_m_cfg_on_the_home_page_counts(self):
        s = FakeSession({BASE + "/login/index.php": (BASE + "/login/index.php", self.NOT_MOODLE_PAGE),
                         BASE: (BASE, self.MCFG_HOME)})
        self.assertTrue(login.probe(BASE, s)["moodle_site"])

    def test_m_cfg_on_the_login_page_counts_without_a_home_fetch(self):
        page = self.NOT_MOODLE_PAGE + '<script>M.cfg = {"wwwroot": "x"};</script>'
        s = FakeSession({BASE + "/login/index.php": (BASE + "/login/index.php", page)})
        self.assertTrue(login.probe(BASE, s)["moodle_site"])
        self.assertEqual(self.get_urls(s), [BASE + "/login/index.php"])

    def test_home_fetch_failure_is_not_fatal(self):
        class NoHome(FakeSession):
            def get(self, url, timeout=None):
                if url == BASE:
                    raise OSError("home fetch failed")
                return super().get(url, timeout=timeout)

        s = NoHome({BASE + "/login/index.php": (BASE + "/login/index.php", self.NOT_MOODLE_PAGE)})
        self.assertFalse(login.probe(BASE, s)["moodle_site"])


if __name__ == "__main__":
    unittest.main()