"""The rooms step refetched a schedule page (and possibly a session log) for every room on every
sync — 14 s on a real sync. reuse_guess keeps the previous sync's guess when it is an explicit
(sure) schedule or was computed within the last 24 h; the sync-level test proves the refetch
with two consecutive syncs and a stale one."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_rooms_skip.py

from kntu import common
from kntu import vc as vcm
from tests.test_sync_timing import FakeClock, FakeVc

NOW = 1_797_465_600
DAY = 86400
SCHEDULE_URL = "https://x/class_info"
# one held Wednesday session, 14:45-17:45: guess() rounds 14:45 into the 14:30 slot, sure=False
SESSIONS = ("<table><tr><th>روز</th><th>از ساعت</th><th>تا ساعت</th><th>وضعیت</th></tr>"
            "<tr><td>چهارشنبه</td><td>14:45</td><td>17:45</td><td>برگزار شده</td></tr></table>")


def room():
    return {"course_id": 1, "cmid": -1, "mod": "link", "name": "کلاس", "url": "", "schedule_url": SCHEDULE_URL}


class TestReuseGuess(unittest.TestCase):
    def test_explicit_sure_guess_is_kept_forever(self):
        g = {"sure": True, "days": ["Monday"]}
        self.assertIs(vcm.reuse_guess({"guess": g, "guess_at": 0}, NOW + 100 * DAY), g)

    def test_fresh_guess_is_kept(self):
        g = {"sure": False}
        self.assertIs(vcm.reuse_guess({"guess": g, "guess_at": NOW - 23 * 3600}, NOW), g)

    def test_exactly_24h_is_stale(self):
        self.assertIsNone(vcm.reuse_guess({"guess": {"sure": False}, "guess_at": NOW - DAY}, NOW))

    def test_stale_guess_is_refetched(self):
        self.assertIsNone(vcm.reuse_guess({"guess": {"sure": False}, "guess_at": NOW - 25 * 3600}, NOW))

    def test_nothing_to_reuse(self):
        for prev in (None, {}, {"guess_at": NOW}, {"guess": None}):
            self.assertIsNone(vcm.reuse_guess(prev, NOW), prev)


class TestSyncSkipsFreshRoomGuesses(unittest.TestCase):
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

    def run_sync(self, clock, rooms):
        fake = FakeVc(clock, {}, courses=[{"id": 1, "fullname": "درس نمونه", "startdate": 0}],
                      rooms=rooms, pages={SCHEDULE_URL: SESSIONS})
        with mock.patch.object(vcm, "time", clock), \
                mock.patch.object(vcm, "VC", lambda: fake), \
                mock.patch.object(vcm, "_save_assignment"):
            vcm.sync(self.con)
        return fake

    def test_a_fresh_guess_is_reused_and_a_stale_one_refetched(self):
        clock = FakeClock()
        clock.t = NOW

        fake1 = self.run_sync(clock, [room()])
        self.assertEqual(fake1.gets, [SCHEDULE_URL])              # first sync: the schedule page is fetched
        saved = common.meta_get(self.con, "online_rooms", [])
        self.assertEqual(saved[0]["guess"]["start"], "14:30")     # one session: guess(), not sure
        self.assertEqual(saved[0]["guess_at"], NOW)

        fake2 = self.run_sync(clock, [room()])
        self.assertEqual(fake2.gets, [])                          # fresh guess: nothing refetched
        saved2 = common.meta_get(self.con, "online_rooms", [])
        self.assertEqual(saved2[0]["guess"]["start"], "14:30")
        self.assertEqual(saved2[0]["guess_at"], NOW)              # the original computation time is kept

        saved[0]["guess_at"] = NOW - 2 * DAY                      # the guess aged past the 24 h window
        common.meta_set(self.con, "online_rooms", saved)
        fake3 = self.run_sync(clock, [room()])
        self.assertEqual(fake3.gets, [SCHEDULE_URL])              # stale: fetched again

    def test_an_explicit_sure_guess_is_never_refetched(self):
        clock = FakeClock()
        clock.t = NOW
        sure = {"sure": True, "days": ["Monday"], "start": "08:00", "minutes": 120}
        common.meta_set(self.con, "online_rooms", [{**room(), "guess": sure, "guess_at": 0}])
        fake = self.run_sync(clock, [room()])
        self.assertEqual(fake.gets, [])                           # sure: kept forever
        self.assertEqual(common.meta_get(self.con, "online_rooms", [])[0]["guess"], sure)