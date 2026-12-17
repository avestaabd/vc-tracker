"""vc.sync ends with one INFO line carrying the seconds each step took (login, courses,
activities, assignments, rooms) and no personal data, and warns with the course id when one
course's activities pass 20 s. The clock is faked, so the numbers are exact and no network."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_sync_timing.py

from kntu import common
from kntu import vc as vcm


class FakeClock:
    """Stands in for the time module inside kntu.vc: time() returns fake seconds."""

    def __init__(self):
        self.t = 1_000_000.0

    def time(self):
        return self.t

    def advance(self, s):
        self.t += s


DEFAULT_DETAIL = {"submitted": False, "submitted_at": None, "timing": None, "grade": None, "late_ok": None}


class FakeVc:
    """Every network step just advances the clock by the delay scripted for that method."""

    def __init__(self, clock, delays, courses=(), acts=(), rooms=(), pages=None, details=None):
        self.clock = clock
        self.delays = delays
        self.course_list = list(courses)
        self.acts = [dict(a) for a in acts]
        self.rooms = [dict(r) for r in rooms]      # copies: each sync starts with fresh room dicts
        self.pages = pages or {}
        self.details = details or {}
        self.gets = []                             # paths fetched via .get(), in order
        self.detail_calls = []                     # cmids fetched via .assign_detail(), in order

    def _tick(self, method):
        self.clock.advance(self.delays.get(method, 0.0))

    def get(self, path):
        self.gets.append(path)
        return type("Resp", (), {"text": self.pages.get(path, "")})()

    def login(self):
        self._tick("login")

    def courses(self):
        self._tick("courses")
        return self.course_list

    def due_times(self, semester_start):
        self._tick("due_times")
        return {}

    def activities(self, course_id):
        self._tick("activities")
        return [dict(a) for a in self.acts]

    def assign_detail(self, cmid):
        self._tick("assign_detail")
        self.detail_calls.append(cmid)
        return dict(self.details.get(cmid) or DEFAULT_DETAIL)

    def notifications(self):
        return []

    def calendar_events(self):
        return []


ASSIGN_ACT = {"cmid": 5, "mod": "assign", "name": "تکلیف نمونه", "url": "https://vc.example/mod/assign/view.php?id=5"}


class SyncTiming(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        saved = (common.DATA, common.DB_PATH)
        common.DATA = Path(tmp.name)
        common.DB_PATH = Path(tmp.name) / "tracker.db"
        self.addCleanup(self._restore, saved)
        self.con = common.db()
        self.addCleanup(self.con.close)

    @staticmethod
    def _restore(saved):
        common.DATA, common.DB_PATH = saved

    def run_sync(self, clock, delays, courses=(), acts=()):
        fake = FakeVc(clock, delays, courses, acts)
        with mock.patch.object(vcm, "time", clock), \
                mock.patch.object(vcm, "VC", lambda: fake), \
                mock.patch.object(vcm, "_save_assignment"):
            with self.assertLogs("vc", level="INFO") as logs:
                vcm.sync(self.con)
        return logs.output

    def test_one_info_line_carries_every_step(self):
        clock = FakeClock()
        delays = {"login": 1.5, "courses": 2.5, "activities": 3.0, "due_times": 0.5}
        courses = [{"id": 1, "fullname": "درس نمونه", "startdate": 0}]
        out = self.run_sync(clock, delays, courses)
        timing = [l for l in out if "VC sync timing:" in l]
        self.assertEqual(len(timing), 1, out)
        self.assertIn("login=1.5s courses=2.5s activities=3.0s assignments=0.5s rooms=0.0s total=7.5s",
                      timing[0])

    def test_assignment_details_count_towards_the_assignments_step(self):
        clock = FakeClock()
        delays = {"login": 0.5, "courses": 0.5, "activities": 0.5, "due_times": 0.25, "assign_detail": 0.75}
        courses = [{"id": 1, "fullname": "درس نمونه", "startdate": 0}]
        out = self.run_sync(clock, delays, courses, acts=[ASSIGN_ACT])
        timing = next(l for l in out if "VC sync timing:" in l)
        self.assertIn("assignments=1.0s", timing)          # due_times 0.25 + one assign_detail 0.75

    def test_a_course_over_20s_is_named_by_id(self):
        clock = FakeClock()
        delays = {"login": 0.1, "courses": 0.1, "activities": 25.0, "due_times": 0.1}
        courses = [{"id": 11, "fullname": "درس نمونه ۱", "startdate": 0},
                   {"id": 22, "fullname": "درس نمونه ۲", "startdate": 0}]
        out = self.run_sync(clock, delays, courses)
        for cid in (11, 22):
            self.assertTrue(any(f"course {cid} took 25.0s" in l for l in out), out)
        self.assertTrue(any("VC sync timing:" in l for l in out), out)   # summary still there

    def test_a_course_under_20s_is_not_mentioned(self):
        clock = FakeClock()
        delays = {"login": 0.1, "courses": 0.1, "activities": 19.9, "due_times": 0.1}
        courses = [{"id": 11, "fullname": "درس نمونه", "startdate": 0}]
        out = self.run_sync(clock, delays, courses)
        self.assertFalse(any("course 11" in l for l in out), out)


if __name__ == "__main__":
    unittest.main()