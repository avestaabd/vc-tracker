"""One assign_detail page per assignment per sync made assignments the slowest step of a real
sync (22 s). A page is only worth fetching when the status can still change: never seen before,
not already graded, and not (submitted with the due date more than 30 days in the past).
fetch_needed decides; the sync-level test proves it with two consecutive syncs."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_assign_skip.py

from kntu import common
from kntu import vc as vcm
from tests.test_sync_timing import FakeClock, FakeVc

NOW = 1_797_465_600
DAY = 86400


def detail(submitted=False, grade="", **kw):
    d = {"submitted": submitted, "submitted_at": "", "timing": "", "grade": grade, "late_ok": 0}
    d.update(kw)
    return d


class TestFetchNeeded(unittest.TestCase):
    def test_never_seen_before(self):
        self.assertTrue(vcm.fetch_needed(None, NOW + DAY, NOW))

    def test_graded_is_skipped(self):
        self.assertFalse(vcm.fetch_needed({"grade": "18", "submitted": 0}, NOW - DAY, NOW))
        self.assertFalse(vcm.fetch_needed({"grade": "18", "submitted": 1}, NOW + 10 * DAY, NOW))

    def test_submitted_long_ago_is_skipped(self):
        self.assertFalse(vcm.fetch_needed({"grade": "", "submitted": 1}, NOW - 31 * DAY, NOW))

    def test_exactly_30_days_is_still_fetched(self):
        self.assertTrue(vcm.fetch_needed({"submitted": 1}, NOW - 30 * DAY, NOW))

    def test_submitted_recently_is_fetched(self):
        self.assertTrue(vcm.fetch_needed({"submitted": 1}, NOW - 29 * DAY, NOW))

    def test_due_in_the_future_is_fetched(self):
        self.assertTrue(vcm.fetch_needed({"submitted": 1}, NOW + 10 * DAY, NOW))

    def test_unsubmitted_is_fetched(self):
        self.assertTrue(vcm.fetch_needed({"submitted": 0}, NOW - 60 * DAY, NOW))

    def test_submitted_without_due_is_fetched(self):
        self.assertTrue(vcm.fetch_needed({"submitted": 1}, None, NOW))


class TestSyncSkipsStaleAssignments(unittest.TestCase):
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

    def act(self, cmid, due):
        return {"cmid": cmid, "mod": "assign", "name": f"تکلیف {cmid}",
                "url": f"https://vc.example/mod/assign/view.php?id={cmid}", "due": due}

    def run_sync(self, clock, details):
        acts = [self.act(1, NOW - 60 * DAY), self.act(2, NOW - 60 * DAY), self.act(3, NOW + 5 * DAY)]
        fake = FakeVc(clock, {}, courses=[{"id": 1, "fullname": "درس نمونه", "startdate": 0}],
                      acts=acts, details=details)
        with mock.patch.object(vcm, "time", clock), \
                mock.patch.object(vcm, "VC", lambda: fake), \
                mock.patch.object(vcm, "_save_assignment"):
            vcm.sync(self.con)
        return fake

    def test_second_sync_fetches_only_what_can_still_change(self):
        clock = FakeClock()
        clock.t = NOW
        details = {1: detail(submitted=True, grade="18"),      # graded: never worth fetching again
                   2: detail(submitted=True),                  # submitted, due 60 days ago
                   3: detail()}                                # open, due in the future
        fake1 = self.run_sync(clock, details)
        self.assertEqual(fake1.detail_calls, [1, 2, 3])        # first sync: everything is new

        fake2 = self.run_sync(clock, details)
        self.assertEqual(fake2.detail_calls, [3])              # only the open one is fetched

        # the skipped ones kept their last known state in the DB
        self.assertEqual(self.con.execute("SELECT grade FROM items WHERE cmid=1").fetchone()[0], "18")
        self.assertEqual(self.con.execute("SELECT submitted FROM items WHERE cmid=2").fetchone()[0], 1)