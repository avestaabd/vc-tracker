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

    def test_open_is_fetched_at_most_every_3h(self):
        self.assertFalse(vcm.fetch_needed({"last_checked": NOW - 2 * 3600}, NOW + 10 * DAY, NOW))

    def test_exactly_3h_is_fetched(self):
        self.assertTrue(vcm.fetch_needed({"last_checked": NOW - 3 * 3600}, NOW + 10 * DAY, NOW))

    def test_due_within_48h_is_fetched_every_sync(self):
        for due in (NOW + 3600, NOW + 48 * 3600):       # the 48 h mark itself counts as within
            self.assertTrue(vcm.fetch_needed({"last_checked": NOW - 60}, due, NOW), due)

    def test_due_more_than_48h_away_is_throttled(self):
        self.assertFalse(vcm.fetch_needed({"last_checked": NOW - 60}, NOW + 48 * 3600 + 1, NOW))

    def test_overdue_unsubmitted_is_throttled(self):
        self.assertFalse(vcm.fetch_needed({"submitted": 0, "last_checked": NOW - 60}, NOW - DAY, NOW))

    def test_no_last_checked_is_fetched(self):
        self.assertTrue(vcm.fetch_needed({"submitted": 0}, NOW + 10 * DAY, NOW))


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

    def run_sync(self, clock, details, acts=None):
        acts = acts if acts is not None else [self.act(1, NOW - 60 * DAY), self.act(2, NOW - 60 * DAY),
                                              self.act(3, NOW + 5 * 3600)]   # 3: open, due within 48 h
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
                   3: detail()}                                # open, due within 48 h: every sync
        fake1 = self.run_sync(clock, details)
        self.assertEqual(fake1.detail_calls, [1, 2, 3])        # first sync: everything is new

        fake2 = self.run_sync(clock, details)
        self.assertEqual(fake2.detail_calls, [3])              # only the open one is fetched

        # the skipped ones kept their last known state in the DB
        self.assertEqual(self.con.execute("SELECT grade FROM items WHERE cmid=1").fetchone()[0], "18")
        self.assertEqual(self.con.execute("SELECT submitted FROM items WHERE cmid=2").fetchone()[0], 1)

    def test_open_assignment_is_fetched_at_most_every_3h(self):
        clock = FakeClock()
        clock.t = NOW
        acts = [self.act(1, NOW + 10 * DAY)]                   # open, due far away
        fake1 = self.run_sync(clock, {1: detail()}, acts)
        self.assertEqual(fake1.detail_calls, [1])
        self.assertEqual(self.con.execute("SELECT last_checked FROM items WHERE cmid=1").fetchone()[0], NOW)

        fake2 = self.run_sync(clock, {1: detail()}, acts)
        self.assertEqual(fake2.detail_calls, [])               # same hour again: nothing refetched

        self.con.execute("UPDATE items SET last_checked=?", (NOW - 3 * 3600,))
        self.con.commit()
        fake3 = self.run_sync(clock, {1: detail()}, acts)
        self.assertEqual(fake3.detail_calls, [1])              # 3 h old: fetched again