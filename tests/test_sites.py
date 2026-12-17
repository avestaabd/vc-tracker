"""sites.json profiles: schema validation, host matching (exact key and host regex), the loader's
cache-over-bundle preference, the once-a-day remote refresh, and overrides that actually change what
is detected. No network."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_sites.py
from bs4 import BeautifulSoup

from tests import support
from kntu import common, sites
from kntu.vc import link_rooms, page_schedule


def write(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return path


class TestValidate(unittest.TestCase):
    def test_valid_profile(self):
        clean = sites.validate({"vc.kntu.ac.ir": {"notes": "stock moodle"},
                                "x.ac.ir": {"room_url_re": "ourclass", "room_texts": ["پروژه"],
                                            "login_path": "/login/sso.php", "schedule_selector": ".sched",
                                            "username_hint": "student number"}})
        self.assertEqual(clean["vc.kntu.ac.ir"], {"notes": "stock moodle"})
        self.assertEqual(clean["x.ac.ir"]["room_texts"], ["پروژه"])
        self.assertEqual(clean["x.ac.ir"]["login_path"], "/login/sso.php")
        self.assertEqual(clean["x.ac.ir"]["username_hint"], "student number")

    def test_bad_files_rejected(self):
        for bad in ([], "text", 5, {"k": []}, {"k": {"nope": 1}}, {"k": {"room_url_re": 5}},
                    {"k": {"room_texts": "x"}}, {"k": {"room_texts": [1]}}, {"k": {"notes": ""}},
                    {"": {"notes": "x"}}, {"k": {"notes": "ok", "extra": 1}},
                    {"k": {"username_hint": 5}}, {"k": {"username_hint": ""}}):
            self.assertIsNone(sites.validate(bad), bad)


class TestProfileFor(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.bundle = write(Path(self.dir.name) / "bundle.json",
                            {"vc.kntu.ac.ir": {"notes": "b"}, "^vadana\\d+\\.ec\\.iau\\.ir$": {"notes": "v"}})
        self.cache = Path(self.dir.name) / "cache.json"

    def tearDown(self):
        self.dir.cleanup()

    def test_exact_host_and_host_regex(self):
        self.assertEqual(sites.profile_for("vc.kntu.ac.ir", bundle=self.bundle, cache=self.cache), {"notes": "b"})
        self.assertEqual(sites.profile_for("vadana12.ec.iau.ir", bundle=self.bundle, cache=self.cache), {"notes": "v"})
        self.assertEqual(sites.profile_for("other.ac.ir", bundle=self.bundle, cache=self.cache), {})

    def test_bad_file_is_ignored(self):
        bad = write(Path(self.dir.name) / "bad.json", {"k": {"nope": 1}})
        self.assertEqual(sites.profile_for("vc.kntu.ac.ir", bundle=bad, cache=self.cache), {})

    def test_valid_cache_wins_over_bundle(self):
        write(self.cache, {"fetched_at": 0, "sites": {"vc.kntu.ac.ir": {"notes": "remote"}}})
        self.assertEqual(sites.profile_for("vc.kntu.ac.ir", bundle=self.bundle, cache=self.cache)["notes"], "remote")

    def test_bad_cache_falls_back_to_bundle(self):
        self.cache.write_text("{ broken", encoding="utf-8")
        self.assertEqual(sites.profile_for("vc.kntu.ac.ir", bundle=self.bundle, cache=self.cache)["notes"], "b")

    def test_seed_file_is_valid_and_has_the_seed_hosts(self):
        clean = sites.validate(json.loads(sites.BUNDLED.read_text(encoding="utf-8")))
        self.assertIsNotNone(clean)
        self.assertIn("vc.kntu.ac.ir", clean)
        vadana = next(prof for k, prof in clean.items() if k.startswith("^vadana"))
        # the Vadana hint comes from the site's own login page (research/vadana/login_page.html
        # labels the username field «شماره دانشجویی»); KNTU stays hintless until we have evidence
        self.assertTrue(vadana.get("username_hint"))
        self.assertNotIn("username_hint", clean["vc.kntu.ac.ir"])


class TestNormalizeSiteUrl(unittest.TestCase):
    """The address a student typed or pasted, cleaned up — the wizard and the settings go through
    this, so a copied login/dashboard URL still lands on the site itself. The cases live in
    tests/vectors/normalize_site_url.json; the Kotlin SitesNormalizeTest reads the same file, so
    the two implementations cannot drift."""

    def test_normalize(self):
        for case in support.vectors("normalize_site_url.json")["cases"]:
            self.assertEqual(sites.normalize_site_url(case["given"]), case["want"], case["given"])


class TestRefresh(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.cache = Path(self.dir.name) / "cache.json"
        self.now = 1_000_000

    def tearDown(self):
        self.dir.cleanup()

    @staticmethod
    def fetch(payload, code=200):
        resp = mock.Mock()
        if code >= 400:
            resp.raise_for_status.side_effect = RuntimeError("500")
        else:
            resp.json.return_value = payload
        return mock.Mock(return_value=resp)

    def test_writes_valid_cache(self):
        with mock.patch("requests.get", self.fetch({"x.ac.ir": {"notes": "n"}})) as g:
            self.assertTrue(sites.refresh(cache_path=self.cache, now=self.now))
        g.assert_called_once_with(sites.REMOTE, timeout=5)
        cached = json.loads(self.cache.read_text(encoding="utf-8"))
        self.assertEqual(cached["fetched_at"], self.now)
        self.assertEqual(cached["sites"], {"x.ac.ir": {"notes": "n"}})

    def test_once_a_day(self):
        write(self.cache, {"fetched_at": self.now - 60, "sites": {}})
        with mock.patch("requests.get", self.fetch({"x": {"notes": "n"}})) as g:
            self.assertFalse(sites.refresh(cache_path=self.cache, now=self.now))
        g.assert_not_called()                                   # refreshed within the last day: no fetch
        with mock.patch("requests.get", self.fetch({"x": {"notes": "n"}})):
            self.assertTrue(sites.refresh(cache_path=self.cache, now=self.now + sites.DAY))

    def test_bad_content_never_written(self):
        with mock.patch("requests.get", self.fetch([1, 2])):
            self.assertFalse(sites.refresh(cache_path=self.cache, now=self.now))
        self.assertFalse(self.cache.exists())

    def test_network_failure_silent(self):
        with mock.patch("requests.get", mock.Mock(side_effect=OSError("down"))):
            self.assertFalse(sites.refresh(cache_path=self.cache, now=self.now))   # no raise
        self.assertFalse(self.cache.exists())


class TestProfileOverrides(unittest.TestCase):
    """A matching profile actually changes what is detected — not just what is parsed."""

    def test_extra_room_url_pattern_makes_a_room(self):
        html = '<a href="/local/ourclass/join">کلاس ما</a>'      # matches no built-in rule
        self.assertEqual(list(link_rooms(BeautifulSoup(html, "html.parser"), 1)), [])
        with mock.patch.object(sites, "profile_for", return_value={"room_url_re": r"ourclass"}):
            rooms = list(link_rooms(BeautifulSoup(html, "html.parser"), 1))
        self.assertEqual(len(rooms), 1)
        self.assertEqual(rooms[0]["url"], common.BASE + "/local/ourclass/join")

    def test_extra_room_text_makes_a_room(self):
        html = '<a href="/local/x/view">پروژه گروهی</a>'
        self.assertEqual(list(link_rooms(BeautifulSoup(html, "html.parser"), 1)), [])
        with mock.patch.object(sites, "profile_for", return_value={"room_texts": ["پروژه گروهی"]}):
            self.assertEqual(len(list(link_rooms(BeautifulSoup(html, "html.parser"), 1))), 1)

    def test_schedule_selector_finds_the_block(self):
        soup = BeautifulSoup('<div class="sched">پنجشنبه ۸ تا ۱۰</div>', "html.parser")
        self.assertEqual(page_schedule(soup)[0], None)           # no «برنامه کلاسی» text to walk
        with mock.patch.object(sites, "profile_for", return_value={"schedule_selector": ".sched"}):
            guess, _ = page_schedule(soup)
        self.assertEqual((guess["days"], guess["start"], guess["minutes"]), (["Thursday"], "08:00", 120))


if __name__ == "__main__":
    unittest.main()