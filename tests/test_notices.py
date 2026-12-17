"""The sync's notice wording (kntu/notices.py) and the deadline reminder that fires it: pure text
rules plus the reminder logic on a scratch DB. No network, no real data dir."""
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_notices.py
import sync
from kntu import common, notices

FORBIDDEN_HAMZA = "\u0621\u0623\u0624\u0625\u0654"   # ء أ ؤ إ ٔ


class TestNoticeText(unittest.TestCase):
    def test_fa_and_en_have_the_same_keys(self):
        self.assertEqual(set(notices.FA), set(notices.EN))

    def test_fields_fill_in(self):
        self.assertEqual(notices.text("grade_posted", "fa", course="فیزیک"), "نمره اومد: فیزیک")
        self.assertEqual(notices.text("reminder", "en", course="Physics", hours=3), "Physics due in 3h")
        self.assertEqual(notices.text("reminder", "fa", course="فیزیک", hours=3), "مهلت فیزیک: 3 ساعت مونده")

    def test_default_language_is_persian_and_unknown_falls_back_to_english(self):
        self.assertEqual(notices.text("needs_attention"), notices.FA["needs_attention"])
        self.assertEqual(notices.text("needs_attention", "de"), notices.EN["needs_attention"])

    def test_persian_notices_stay_casual_and_clean(self):
        for m in notices.FA.values():
            for ch in FORBIDDEN_HAMZA:
                self.assertNotIn(ch, m)
            self.assertNotIn("\u064a", m)   # Arabic ي
            self.assertNotIn("\u0643", m)   # Arabic ك
            self.assertLess(len(m), 260)
            # «VC» is the one established English word the app uses for the site (Android too);
            # {course}/{hours} are template placeholders, ASCII by design
            bare = re.sub(r"\{[a-z_]+\}", "", re.sub(r"VC", "", m))
            self.assertIsNone(re.search(r"[A-Za-z]", bare), m)


class TestDeadlineReminders(unittest.TestCase):
    """The reminder logic mirrors Android's Sync.reminders: one warning at <= remind_hours and
    one at <= 3 h, in the student's language, and a moved deadline warns again."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        saved = (common.DB_PATH, common.CONFIG.get("lang"), common.CONFIG.get("remind_hours"))
        common.DB_PATH = Path(tmp.name) / "tracker.db"
        common.CONFIG["lang"] = "fa"
        common.CONFIG["remind_hours"] = 24
        self.addCleanup(self._restore, saved)
        self.con = common.db()
        self.addCleanup(self.con.close)
        self.now = int(time.time())

    @staticmethod
    def _restore(saved):
        db_path, lang, rh = saved
        common.DB_PATH = db_path
        for key, value in (("lang", lang), ("remind_hours", rh)):
            if value is None:
                common.CONFIG.pop(key, None)
            else:
                common.CONFIG[key] = value

    def add_item(self, cmid, course="فیزیک", name="تکلیف", due_offset=3600, submitted=0, status=""):
        self.con.execute(
            "INSERT OR REPLACE INTO items(cmid, course, mod, name, due, submitted, my_status) VALUES(?,?,?,?,?,?,?)",
            (cmid, course, "assign", name, self.now + due_offset, submitted, status))
        self.con.commit()

    def titles(self):
        return [t for t, _b, _u in sync.deadline_reminders(self.con)]

    def test_warns_once_per_item_in_the_students_language(self):
        self.add_item(1, due_offset=2 * 3600)
        self.add_item(2, due_offset=20 * 3600)
        self.assertEqual(self.titles(), ["مهلت فیزیک: 2 ساعت مونده", "مهلت فیزیک: 20 ساعت مونده"])
        self.assertEqual(self.titles(), [])                       # warned: quiet the next time

    def test_body_names_the_work_and_its_date(self):
        self.add_item(3, name="تمرین دوم")
        title, body, _url = sync.deadline_reminders(self.con)[0]
        self.assertTrue(body.startswith("تمرین دوم · "), body)

    def test_submitted_done_ignored_and_past_due_stay_quiet(self):
        self.add_item(4, submitted=1)
        self.add_item(5, status="done")
        self.add_item(6, status="ignore")
        self.add_item(7, due_offset=-60)                          # already past: no warning for the past
        self.assertEqual(self.titles(), [])

    def test_remind_hours_off_says_nothing(self):
        common.CONFIG["remind_hours"] = 0
        self.add_item(8, due_offset=60)
        self.assertEqual(self.titles(), [])

    def test_short_time_says_at_least_one_hour(self):
        self.add_item(9, due_offset=10 * 60)                      # ten minutes left
        self.assertEqual(self.titles(), ["مهلت فیزیک: 1 ساعت مونده"])

    def test_moved_deadline_warns_again(self):
        self.add_item(10, due_offset=2 * 3600)
        self.assertEqual(len(self.titles()), 1)
        self.assertEqual(self.titles(), [])
        self.con.execute("UPDATE items SET due=? WHERE cmid=10", (self.now + 5 * 3600,))
        self.con.commit()
        self.assertEqual(self.titles(), ["مهلت فیزیک: 5 ساعت مونده"])

    def test_english_when_config_says_so(self):
        common.CONFIG["lang"] = "en"
        self.add_item(11, course="Physics", due_offset=2 * 3600)
        self.assertEqual(self.titles(), ["Physics due in 2h"])


if __name__ == "__main__":
    unittest.main()