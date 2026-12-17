"""courses() robustness: the current-semester pick, the /my/ fallback parser, and the VC wiring.

The old rule kept only `startdate == max(startdate)`, which on Vadana turned 6 courses into 1
(mixed or zero startdates). NOW is a fixed timestamp (Dec 2026) so results are deterministic."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_courses_pick.py
from tests import support
from kntu.vc import VC, courses_from_my_html, pick_current_courses

NOW = 1797465600          # fixed "now"; the fixture dates are relative to it
GRACE = 45 * 86400


def course(id, sd, ed):
    return {"id": id, "fullname": f"c{id}", "startdate": sd, "enddate": ed}


class TestPickCurrentCourses(unittest.TestCase):
    def test_vadana_like_mix_keeps_everything_current(self):
        cs = support.fixture_json("timeline_all.json")["courses"]
        kept = {c["id"] for c in pick_current_courses(cs, now=NOW)}
        # the 6 "current" courses (mixed/zero startdates, one enddate-less), the recently finished
        # one and next semester's; only last year's course is dropped
        self.assertEqual(kept, {1634, 1595, 1579, 1554, 1526, 1509, 1470, 1480})

    def test_old_rule_would_have_failed(self):
        cs = support.fixture_json("timeline_all.json")["courses"]
        latest = max(c["startdate"] for c in cs)
        old = [c for c in cs if c["startdate"] == latest]
        self.assertEqual(len(old), 1)          # documents the bug this fix removes

    def test_grace_boundary(self):
        # an anchor course started today pins the anchor, so the two old courses are judged by grace alone
        cs = [course(0, NOW, NOW + 86400),
              course(1, NOW - 100 * 86400, NOW - 44 * 86400),   # ended 44 days ago
              course(2, NOW - 102 * 86400, NOW - 46 * 86400)]   # ended 46 days ago
        kept = {c["id"] for c in pick_current_courses(cs, now=NOW)}
        self.assertEqual(kept, {0, 1})

    def test_kntu_short_enddate_course_kept(self):
        # live KNTU regression: five courses run 2026-09-19..2027-01-02, course 6 has a teacher-set
        # short enddate (2026-10-31) and must survive; two older-semester courses must be dropped
        sem_start = 1789776000        # 2026-09-19
        sem_end = 1801440000          # 2027-01-02
        short_end = 1793404800        # 2026-10-31
        old_sd, old_ed = 1769904000, 1780099200    # an older semester, long over
        cs = ([course(i, sem_start, sem_end) for i in range(1, 6)]
              + [course(6, sem_start, short_end), course(7, old_sd, old_ed), course(8, old_sd, old_ed)])
        kept = {c["id"] for c in pick_current_courses(cs, now=NOW)}
        self.assertEqual(kept, {1, 2, 3, 4, 5, 6})

    def test_no_dates_and_missing_keys_kept(self):
        self.assertEqual(pick_current_courses([{"id": 1}], now=NOW), [{"id": 1}])
        self.assertEqual(pick_current_courses([{"id": 2, "startdate": 0}], now=NOW),
                         [{"id": 2, "startdate": 0}])

    def test_empty_in_empty_out(self):
        self.assertEqual(pick_current_courses([], now=NOW), [])


class TestCoursesFromMyHtml(unittest.TestCase):
    def test_dashboard_fixture(self):
        cs = courses_from_my_html(support.fixture("vadana_dashboard.html"))
        self.assertEqual([c["id"] for c in cs], [1634, 1595, 1579, 1554, 1526, 1509])
        self.assertEqual(cs[0]["fullname"], "درس نمونه ۱")
        self.assertEqual(cs[0]["startdate"], 0)

    def test_id_after_other_params_and_duplicates(self):
        html = ('<a href="/course/view.php?lang=en&id=42">A</a>'
                '<a href="/course/view.php?id=42">A again</a>'
                '<a href="/mod/forum/view.php?id=7">not a course</a>')
        cs = courses_from_my_html(html)
        self.assertEqual([c["id"] for c in cs], [42])

    def test_page_without_courses(self):
        self.assertEqual(courses_from_my_html("<html><body><a href='/my/'>x</a></body></html>"), [])


class TestVcCoursesWiring(unittest.TestCase):
    """VC.courses(): API first, /my/ fallback on error or empty, dedupe by id. No network."""

    def vc_with(self, ajax, get):
        vc = VC()
        vc.ajax = ajax
        vc.get = get
        return vc

    def test_api_result_used_and_my_not_called(self):
        data = support.fixture_json("timeline_all.json")
        vc = self.vc_with(lambda m, a: data, lambda p: (_ for _ in ()).throw(AssertionError("get() must not be called")))
        kept = {c["id"] for c in vc.courses()}
        self.assertEqual(kept, {1634, 1595, 1579, 1554, 1526, 1509, 1470, 1480})

    def test_api_error_falls_back_to_my(self):
        class Resp: text = support.fixture("vadana_dashboard.html")
        vc = self.vc_with(lambda m, a: (_ for _ in ()).throw(RuntimeError("servicenotavailable")), lambda p: Resp())
        self.assertEqual([c["id"] for c in vc.courses()], [1634, 1595, 1579, 1554, 1526, 1509])

    def test_api_empty_falls_back_to_my(self):
        class Resp: text = support.fixture("vadana_dashboard.html")
        vc = self.vc_with(lambda m, a: {"courses": []}, lambda p: Resp())
        self.assertEqual(len(vc.courses()), 6)

    def test_my_then_courses_php(self):
        class Resp: text = support.fixture("vadana_dashboard.html")
        def get(path):
            if path == "/my/":
                raise RuntimeError("404")
            return Resp()
        self.assertEqual(len(self.vc_with(lambda m, a: {"courses": []}, get).courses()), 6)

    def test_duplicates_removed(self):
        data = {"courses": [course(5, NOW, NOW + 86400), course(5, NOW, NOW + 86400), course(6, NOW, NOW + 86400)]}
        vc = self.vc_with(lambda m, a: data, lambda p: None)
        self.assertEqual([c["id"] for c in vc.courses()], [5, 6])


if __name__ == "__main__":
    unittest.main()