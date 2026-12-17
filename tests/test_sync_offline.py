"""Sync's offline resilience: when the VC site times out or is down (Vadana often is at night),
sync keeps the last good data, records the offline flag so the one calm line comes from
health.message, surfaces no raw error, and the next scheduled run simply retries. Mocked timeouts —
no network, no real data dir; the flow runs on a scratch DB with vc.sync replaced."""
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_sync_offline.py
import requests
import sync
from kntu import common, health, vc


class TestOfflineLine(unittest.TestCase):
    """The calm sentence: both languages, and it wins over whatever the counts say."""

    def test_offline_line_is_the_calm_one(self):
        for lang in ("fa", "en"):
            texts = health.FA if lang == "fa" else health.EN
            self.assertEqual(health.message({"courses": 5, "rooms": 2, "rooms_time": 1}, lang, offline=True),
                             texts["offline"])

    def test_offline_wins_even_when_the_counts_look_broken(self):
        # the site is down on a first sync: counts are 0, but the sentence is the calm offline one,
        # not «no courses found» — the counts are just the (absent) saved data
        self.assertEqual(health.message({"courses": 0, "rooms": 0, "rooms_time": 0}, "fa", offline=True),
                         health.FA["offline"])

    def test_offline_line_stays_casual_and_clean(self):
        for ch in "\u0621\u0623\u0624\u0625\u0654":   # ء أ ؤ إ ٔ — no hamza beyond the Persian آ
            self.assertNotIn(ch, health.FA["offline"])
        self.assertNotIn("\u064a", health.FA["offline"])   # Arabic ي
        self.assertNotIn("\u0643", health.FA["offline"])   # Arabic ك
        bare = re.sub(r"VC", "", health.FA["offline"])
        self.assertIsNone(re.search(r"[A-Za-z]", bare))    # «VC» is the one established English word
        self.assertIn("VC", health.FA["offline"])


class TestIsOffline(unittest.TestCase):
    """vc.is_offline: only «couldn't reach the site at all» counts as offline."""

    def test_network_failures_are_offline(self):
        self.assertTrue(vc.is_offline(requests.exceptions.Timeout()))
        self.assertTrue(vc.is_offline(requests.exceptions.ConnectionError()))
        self.assertTrue(vc.is_offline(requests.exceptions.ConnectTimeout()))
        self.assertTrue(vc.is_offline(requests.exceptions.ReadTimeout()))

    def test_other_errors_are_not_offline(self):
        self.assertFalse(vc.is_offline(RuntimeError("nope")))
        self.assertFalse(vc.is_offline(requests.exceptions.HTTPError()))   # the site answered, with an error
        self.assertFalse(vc.is_offline(ValueError("bad json")))


class TestSyncOfflineFlow(unittest.TestCase):
    """The whole sync.main flow on a scratch DB, with vc.sync replaced by a mocked site."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        saved = (common.DATA, common.DB_PATH, common.CONFIG.get("profiles_refresh"), common.CONFIG.get("lang"))
        common.DATA = self.tmp                                  # file_lock lives here: no clash with a real sync
        common.DB_PATH = self.tmp / "tracker.db"
        common.CONFIG["profiles_refresh"] = False               # no background sites.refresh thread
        common.CONFIG["lang"] = "fa"
        self.addCleanup(self._restore, saved)
        # Windows keeps a handle on a sqlite file until its connection closes: track every connection
        # this test opens (sync.main's own included) and close them all before the temp dir goes away
        self.made = []
        real_db = sync.db
        def tracking_db():
            con = real_db()
            self.made.append(con)
            return con
        self.addCleanup(lambda: [c.close() for c in self.made])
        self.db_patch = mock.patch.object(sync, "db", tracking_db)

    @staticmethod
    def _restore(saved):
        data, dbp, prof, lang = saved
        common.DATA = data
        common.DB_PATH = dbp
        common.CONFIG["profiles_refresh"] = prof
        common.CONFIG["lang"] = lang

    def con(self):
        """A tracked connection for the test's own checks, closed with the rest in cleanup."""
        c = common.db()
        self.made.append(c)
        return c

    def seed(self, offline=None):
        """A previous good sync's data — one assignment and the course/room lists — kept untouched
        by a failed fetch. offline: also set the flag, as if an earlier run had already gone down."""
        con = self.con()
        now = int(time.time())
        con.execute("INSERT OR REPLACE INTO items(cmid, course, mod, name, due, submitted, first_seen, updated) "
                    "VALUES(?,?,?,?,?,?,?,?)", (11, "فیزیک", "assign", "تکلیف ۱", now + 10 * 86400, 0, now, now))
        common.meta_set(con, "vc_courses", [{"id": 5, "name": "فیزیک"}])
        common.meta_set(con, "online_rooms", [{"course_id": 5, "cmid": 9, "mod": "adobeconnect", "name": "کلاس"}])
        common.meta_set(con, "synced_once", True)
        if offline is not None:
            common.meta_set(con, "vc_offline", offline)
        con.commit()

    def run_sync(self, side_effect):
        """sync.main('vc') with vc.sync replaced by side_effect (an exception to raise, or a callable)
        and the update check kept offline."""
        with self.db_patch, \
             mock.patch.object(vc, "sync", side_effect=side_effect), \
             mock.patch("kntu.update.ping", return_value=None):
            return sync.main("vc")

    def test_timeout_keeps_the_data_sets_the_flag_and_surfaces_no_error(self):
        self.seed()
        self.run_sync(requests.exceptions.ReadTimeout("the site timed out"))
        con = self.con()
        self.assertTrue(common.meta_get(con, "vc_offline"))               # the calm line will come from this
        self.assertEqual(common.meta_get(con, "last_errors", []), [])     # no raw error in the student's face
        self.assertEqual(con.execute("SELECT COUNT(*) FROM items").fetchone()[0], 1)          # data kept
        self.assertEqual(common.meta_get(con, "vc_courses"), [{"id": 5, "name": "فیزیک"}])    # courses not wiped
        self.assertEqual(len(common.meta_get(con, "online_rooms", [])), 1)                     # rooms not wiped

    def test_connection_error_too(self):
        self.seed()
        self.run_sync(requests.exceptions.ConnectionError("name does not resolve"))
        con = self.con()
        self.assertTrue(common.meta_get(con, "vc_offline"))
        self.assertEqual(common.meta_get(con, "last_errors", []), [])

    def test_a_later_success_clears_the_flag(self):
        self.seed(offline=int(time.time()))          # already marked offline
        self.run_sync(lambda con: [])                # the site is back: a clean sync
        con = self.con()
        self.assertIsNone(common.meta_get(con, "vc_offline"))
        self.assertEqual(common.meta_get(con, "last_errors", []), [])

    def test_a_non_network_error_is_surfaced_as_before(self):
        self.seed()
        self.run_sync(RuntimeError("something else broke"))
        con = self.con()
        self.assertIsNone(common.meta_get(con, "vc_offline"))            # not an offline case
        errs = common.meta_get(con, "last_errors", [])
        self.assertEqual(len(errs), 1)
        self.assertTrue(errs[0].startswith("VC: "), errs[0])


if __name__ == "__main__":
    unittest.main()