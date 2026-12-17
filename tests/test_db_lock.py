"""Two processes sharing data/tracker.db must not crash on "database is locked" (a real sync hit it
while the installed app was syncing at the same time). Every connection opens in one place —
common.db() — which now turns on WAL (readers never block the writer, the writer never blocks
readers) and a 30 s busy timeout (a second writer waits for the first). And while another sync
holds the lock file for less than 30 minutes, sync.main skips quietly with a log line."""
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_db_lock.py

import sync
from kntu import common


class ScratchDb(unittest.TestCase):
    """A temp DB with every connection tracked and closed before the temp dir goes away
    (Windows keeps a handle on sqlite files until the connection closes)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        saved = (common.DATA, common.DB_PATH)
        common.DATA = Path(tmp.name)
        common.DB_PATH = Path(tmp.name) / "tracker.db"
        self.addCleanup(self._restore, saved)
        self.cons = []
        self.addCleanup(lambda: [c.close() for c in self.cons])

    @staticmethod
    def _restore(saved):
        data, dbp = saved
        common.DATA = data
        common.DB_PATH = dbp

    def con(self):
        c = common.db()
        self.cons.append(c)
        return c


class TestConnectionPragmas(ScratchDb):
    def test_wal_mode_is_on(self):
        con = self.con()
        self.assertEqual(con.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")

    def test_busy_timeout_is_30_seconds(self):
        con = self.con()
        self.assertEqual(con.execute("PRAGMA busy_timeout").fetchone()[0], 30000)


class TestTwoConnections(ScratchDb):
    def test_a_reader_never_blocks_on_an_open_write_transaction(self):
        con1 = self.con()
        con1.execute("BEGIN IMMEDIATE")
        common.meta_set(con1, "reader_test", {"a": 1})     # an open write transaction…
        con2 = self.con()                                  # …must not stop a second connection…
        self.assertIsNone(con2.execute("SELECT value FROM meta WHERE key='reader_test'").fetchone())
        con1.commit()
        self.assertEqual(con2.execute("SELECT value FROM meta WHERE key='reader_test'").fetchone()[0],
                         '{"a": 1}')                       # …and it sees the committed row

    def test_a_second_writer_waits_instead_of_crashing(self):
        con1 = self.con()
        con1.execute("BEGIN IMMEDIATE")
        common.meta_set(con1, "writer_test", 1)
        result = {}

        def write():
            con2 = common.db()                             # opened and closed in this thread (same-thread rule)
            try:
                common.meta_set(con2, "writer_test", 2)    # waits on con1's lock instead of raising
                con2.commit()
                result["ok"] = True
            except Exception as e:
                result["err"] = e
            finally:
                con2.close()

        th = threading.Thread(target=write)
        th.start()
        time.sleep(0.4)                                    # con2 is waiting on the held lock now
        self.assertNotIn("ok", result)                     # still waiting: the lock really was held
        con1.commit()                                      # first writer done: the second one goes on
        th.join(10)
        self.assertNotIn("err", result, result.get("err"))
        self.assertTrue(result.get("ok"))


class TestSyncSkipsWhenAnotherSyncHoldsTheLock(ScratchDb):
    def held_lock(self, age_seconds):
        path = common.DATA / "sync.lock"
        path.write_text("")
        old = time.time() - age_seconds
        os.utime(path, (old, old))
        return path

    def test_a_lock_held_under_15_minutes_makes_sync_skip_quietly(self):
        self.held_lock(age_seconds=60)
        with self.assertLogs("sync", level="INFO") as logs:
            self.assertEqual(sync.main("vc"), 0)           # no exception, no DB touched
        self.assertTrue(any("another sync is running" in m for m in logs.output), logs.output)

    def test_a_fresh_lock_is_not_taken(self):
        self.held_lock(age_seconds=14 * 60)
        with common.file_lock("sync", wait=0) as ok:
            self.assertFalse(ok)

    def test_a_lock_older_than_15_minutes_is_taken_over(self):
        self.held_lock(age_seconds=31 * 60)
        with common.file_lock("sync", wait=0) as ok:
            self.assertTrue(ok)                            # stale: removed and acquired

    def test_a_skipped_sync_leaves_the_holders_lock_file_alone(self):
        path = self.held_lock(age_seconds=60)
        self.assertEqual(sync.main("all"), 0)              # skip: the running sync owns the lock
        self.assertTrue(path.exists())
        path.unlink()