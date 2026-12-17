"""Harness self-test: every fixture exists, is non-empty, parses, keeps the structure
the reader relies on, and carries no personal data (the brief's rule)."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_harness.py
from tests import support

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# national ids are 10 digits starting with 0, phones 11+; unix timestamps (10 digits, start with 1) are fine
LONG_DIGITS = re.compile(r"\b0\d{9}\b|\d{11,}")


class TestFixturesExist(unittest.TestCase):
    def test_expected_files_present(self):
        names = {p.name for p in support.all_fixtures()}
        for want in ("kntu_state.json", "vadana_course_page.html", "vadana_dashboard.html",
                     "vadana_class_info.html", "vadana_login_page.html", "kntu_login_page.html",
                     "kntu_assign_view.html", "course_page_moodle3.html"):
            self.assertIn(want, names)

    def test_no_personal_data(self):
        for p in support.all_fixtures():
            text = p.read_text(encoding="utf-8")
            self.assertTrue(text.strip(), f"{p.name} is empty")
            self.assertIsNone(EMAIL.search(text), f"email found in {p.name}")
            self.assertIsNone(LONG_DIGITS.search(text), f"long digit run found in {p.name}")


class TestKntuState(unittest.TestCase):
    def setUp(self):
        self.state = support.fixture_json("kntu_state.json")

    def test_shape(self):
        self.assertEqual(self.state["course"]["id"], "165")
        self.assertEqual(len(self.state["section"]), 16)     # section 0 + 15 weeks
        self.assertEqual(len(self.state["cm"]), 13)

    def test_has_one_adobeconnect_room(self):
        rooms = [c for c in self.state["cm"] if c["module"] == "adobeconnect"]
        self.assertEqual(len(rooms), 1)
        self.assertIn("adobeconnect/view.php?id=217", rooms[0]["url"])
        self.assertTrue(rooms[0]["uservisible"])

    def test_has_assigns_and_a_bale_link(self):
        mods = [c["module"] for c in self.state["cm"]]
        self.assertEqual(mods.count("assign"), 7)
        self.assertIn("url", mods)      # «لینک گروه بله»: a negative case for room detection


class TestVadanaCoursePage(unittest.TestCase):
    def test_schedule_block(self):
        soup = support.fixture_soup("vadana_course_page.html")
        p = next(x for x in soup.select("p.vci-item") if "برنامه کلاسی" in x.get_text())
        self.assertIn("چهارشنبه 14:45 الی 17:45", p.get_text())

    def test_class_link_and_archive(self):
        soup = support.fixture_soup("vadana_course_page.html")
        self.assertIsNotNone(soup.select_one('a[href*="/local/adobevc/join.php"]'))
        self.assertIsNotNone(soup.select_one('a[href*="class_info.php"]'))


class TestVadanaDashboard(unittest.TestCase):
    def setUp(self):
        self.soup = support.fixture_soup("vadana_dashboard.html")

    def test_six_course_links(self):
        links = self.soup.select('a[href*="course/view.php?id="]')
        self.assertEqual(len(links), 6)
        self.assertEqual({a["href"].split("id=")[1] for a in links},
                         {"1634", "1595", "1579", "1554", "1526", "1509"})

    def test_schedule_badges(self):
        badges = [b.get_text() for b in self.soup.select(".custom-schedule-badge")]
        self.assertEqual(len(badges), 5)                      # one course has no schedule
        self.assertTrue(any(re.search(r"[۰-۹]", b) for b in badges), "no Persian-digit badge")
        self.assertTrue(any("از ساعت" in b and "تا" in b for b in badges))
        self.assertTrue(any("الی" in b for b in badges))


class TestVadanaClassInfo(unittest.TestCase):
    def test_session_rows(self):
        soup = support.fixture_soup("vadana_class_info.html")
        rows = soup.select("table.generaltable tbody tr")
        self.assertEqual(len(rows), 5)
        cancelled = [r for r in rows if "عدم برگزاری" in r.get_text()]
        self.assertEqual(len(cancelled), 2)
        wed = [r for r in rows if "چهارشنبه" in r.get_text()]
        self.assertEqual(len(wed), 3)


if __name__ == "__main__":
    unittest.main()