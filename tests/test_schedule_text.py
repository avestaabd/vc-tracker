"""Generic weekly-time parsing (kntu/schedule_text.py): free-text schedule lines (course-page block,
dashboard badge) and sessions tables (cancelled rows out), plus VC.page_schedule wiring. No network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_schedule_text.py
from tests import support
from kntu import common
from kntu import schedule_guess
from kntu.schedule_guess import explicit_guess
from kntu.schedule_text import text_sessions, table_sessions
from kntu.vc import page_schedule, dashboard_badges, badge_for, room_guess


class TestTextSessions(unittest.TestCase):
    def test_dashboard_badges(self):
        """Every badge format on the Vadana dashboard: الی/تا, «از ساعت», Latin and Persian digits."""
        soup = support.fixture_soup("vadana_dashboard.html")
        badges = [b.get_text() for b in soup.select(".custom-schedule-badge")]
        self.assertEqual(len(badges), 5)                                  # the sixth course has no badge
        self.assertEqual(text_sessions(badges[0]), [("Wednesday", 14 * 60 + 45, 180)])
        self.assertEqual(text_sessions(badges[1]), [("Monday", 9 * 60 + 45, 120)])
        self.assertEqual(text_sessions(badges[2]), [("Tuesday", 8 * 60, 120)])
        self.assertEqual(text_sessions(badges[3]), [("Saturday", 10 * 60, 120)])   # Persian digits
        self.assertEqual(text_sessions(badges[4]), [("Thursday", 10 * 60 + 30, 120)])   # «پنجشنبه ۱۰:۳۰ الی ۱۲:۳۰»

    def test_variants(self):
        self.assertEqual(text_sessions("شنبه ساعت ۸ تا ۱۰"), [("Saturday", 8 * 60, 120)])       # bare hour
        self.assertEqual(text_sessions("سه‌شنبه ۸:۰۰ الی ۹:۳۰"), [("Tuesday", 8 * 60, 90)])
        self.assertEqual(text_sessions("دوشنبه از ۱۰ تا ۱۲"), [("Monday", 10 * 60, 120)])        # «از» ignored
        self.assertEqual(text_sessions("سه شنبه ۸ تا ۱۰"), text_sessions("سه‌شنبه ۸ تا ۱۰"))     # space == ZWNJ

    def test_multiple_days_one_range_share_the_time(self):
        self.assertEqual(text_sessions("شنبه و یکشنبه ۸ تا ۱۰"),
                         [("Saturday", 8 * 60, 120), ("Sunday", 8 * 60, 120)])

    def test_multiple_ranges_pair_with_the_day_before_each(self):
        self.assertEqual(text_sessions("پنجشنبه ۸ تا ۱۰ و دوشنبه ۱۲ تا ۱۴"),
                         [("Thursday", 8 * 60, 120), ("Monday", 12 * 60, 120)])

    def test_shanbe_never_matches_inside_a_longer_name(self):
        self.assertEqual(text_sessions("چهارشنبه ۸ تا ۱۰"), [("Wednesday", 8 * 60, 120)])
        self.assertEqual(text_sessions("پنجشنبه ۸ تا ۱۰"), [("Thursday", 8 * 60, 120)])

    def test_negatives(self):
        for text in ("برنامه کلاسی", "چهارشنبه کلاس داریم", "از ۱۰ تا ۱۲",          # no day / no time
                     "شنبه ۲۵:۰۰ تا ۲۶:۰۰", ""):                                   # invalid hours
            self.assertEqual(text_sessions(text), [], text)


class TestExplicitGuess(unittest.TestCase):
    """Explicit schedules keep the exact time as written — guess()'s rounding is for session logs only."""

    def test_exact_time_and_multiple_days(self):
        g = explicit_guess(text_sessions("شنبه و یکشنبه ۸ تا ۱۰"))
        self.assertEqual((g["days"], g["start"], g["minutes"], g["sure"]),
                         (["Saturday", "Sunday"], "08:00", 120, True))

    def test_different_times_keep_the_first_slots_days(self):
        g = explicit_guess(text_sessions("پنجشنبه ۸ تا ۱۰ و دوشنبه ۱۲ تا ۱۴"))
        self.assertEqual((g["days"], g["start"], g["minutes"]), (["Thursday"], "08:00", 120))

    def test_no_sessions(self):
        self.assertIsNone(explicit_guess([]))


class TestTableSessions(unittest.TestCase):
    def test_vadana_class_info_skips_cancelled_rows(self):
        sess, planned = table_sessions(support.fixture("vadana_class_info.html"))
        self.assertFalse(planned)                                  # real held sessions exist
        self.assertEqual(sess, [("Wednesday", 14 * 60 + 45, 180), ("Wednesday", 14 * 60 + 45, 180),
                                ("Saturday", 8 * 60, 120)])
        g = schedule_guess.guess(sess)                             # session log: noisy-log rounding applies
        self.assertEqual((g["days"], g["start"], g["minutes"], g["sure"]),
                         (["Wednesday"], "14:30", 180, True))      # 14:45 -> its half-hour slot

    def test_all_cancelled_falls_back_to_planned_rows(self):
        html = ('<table><tr><th>روز</th><th>از ساعت</th><th>تا ساعت</th><th>وضعیت</th></tr>'
                '<tr><td>سه‌شنبه</td><td>10:00</td><td>12:00</td><td>لغو</td></tr>'
                '<tr><td>پنجشنبه</td><td>14:00</td><td>16:00</td><td>عدم برگزاری</td></tr></table>')
        sess, planned = table_sessions(html)
        self.assertTrue(planned)
        self.assertEqual(sess, [("Tuesday", 10 * 60, 120), ("Thursday", 14 * 60, 120)])
        self.assertEqual(explicit_guess(sess)["start"], "10:00")   # planned rows: the exact planned time

    def test_jalali_date_column_works_without_a_day_value(self):
        html = ('<table><tr><th>روز</th><th>تاریخ</th><th>از ساعت</th><th>تا ساعت</th></tr>'
                '<tr><td></td><td>1405/07/1</td><td>14:45</td><td>17:45</td></tr></table>')
        self.assertEqual(table_sessions(html), ([("Wednesday", 14 * 60 + 45, 180)], False))   # as the fixture says

    def test_no_header_first_two_clock_times_are_start_end(self):
        html = "<table><tr><td>چهارشنبه</td><td>14:45</td><td>17:45</td></tr></table>"
        self.assertEqual(table_sessions(html), ([("Wednesday", 14 * 60 + 45, 180)], False))

    def test_negatives(self):
        for html in ("<table></table>", "<table><tr><td>متن</td></tr></table>",
                     "<table><tr><th>روز</th><th>تاریخ</th></tr><tr><td>چهارشنبه</td><td>1405/07/1</td></tr></table>"):
            self.assertEqual(table_sessions(html), ([], False), html)


class TestDashboardBadges(unittest.TestCase):
    def test_fixture_rows_pair_badge_with_course(self):
        badges = dashboard_badges(support.fixture_soup("vadana_dashboard.html"))
        self.assertEqual([(cid, name) for cid, name, _ in badges],
                         [(1634, "درس نمونه ۱"), (1595, "درس نمونه ۲"), (1579, "درس نمونه ۳"),
                          (1554, "درس نمونه ۴"), (1526, "درس نمونه ۵")])   # the sixth row has no badge
        self.assertEqual(badge_for(badges, 1595, ""), "دوشنبه: از ساعت 09:45 تا 11:45")
        self.assertEqual(badge_for(badges, 999, "درس نمونه ۵"), "پنجشنبه ۱۰:۳۰ الی ۱۲:۳۰")   # by name
        self.assertIsNone(badge_for(badges, 999, "درس نامعلوم"))

    def test_badge_text_parses_to_exact_time(self):
        badges = dashboard_badges(support.fixture_soup("vadana_dashboard.html"))
        g = explicit_guess(text_sessions(badge_for(badges, 1634, "")))
        self.assertEqual((g["days"], g["start"], g["minutes"], g["sure"]),
                         (["Wednesday"], "14:45", 180, True))      # as written, no rounding


class TestPageSchedule(unittest.TestCase):
    def test_vadana_block_gives_guess_and_schedule_url(self):
        soup = support.fixture_soup("vadana_course_page.html")
        guess, url = page_schedule(soup)
        self.assertEqual((guess["days"], guess["start"], guess["minutes"], guess["sure"]),
                         (["Wednesday"], "14:45", 180, True))              # explicit block: exact time as written
        self.assertEqual(url, common.BASE + "/local/courseschedule/meetings/class_info.php?courseid=1634")

    def test_kntu_page_has_no_schedule_block(self):
        self.assertEqual(page_schedule(support.fixture_soup("course_page_dates.html")), (None, None))


class TestRoomGuessChain(unittest.TestCase):
    """The sync fallback chain: a step that yields nothing must never block the ones after it."""

    class FakeVC:
        def __init__(self, pages):
            self.pages = pages

        def get(self, path):
            return type("Resp", (), {"text": self.pages[path]})()

    # two Wednesday sessions 14:45–17:45 (1405/07/01 and 1405/07/08 are both Wednesdays)
    SESSIONS = ("<table><tr><td>14:45 1405/07/01</td><td>03:00:00</td></tr>"
                "<tr><td>14:45 1405/07/08</td><td>03:00:00</td></tr></table>")

    def test_empty_schedule_page_falls_through_to_session_table(self):
        vc = TestRoomGuessChain.FakeVC({"https://x/class_info": "<table></table>",
                                        "/mod/adobevc/view.php?id=9": TestRoomGuessChain.SESSIONS})
        rm = {"course_id": 1, "cmid": 9, "mod": "adobevc", "name": "کلاس", "url": "",
              "schedule_url": "https://x/class_info"}
        g = room_guess(vc, rm)
        self.assertEqual((g["days"], g["start"], g["minutes"], g["sure"]),
                         (["Wednesday"], "14:30", 180, True))     # session log: guess() rounds, two hits are sure

    def test_empty_schedule_page_falls_through_to_the_badge(self):
        vc = TestRoomGuessChain.FakeVC({"https://x/class_info": "<table></table>"})
        rm = {"course_id": 1595, "cmid": -1595, "mod": "link", "name": "کلاس", "url": "",
              "course": "درس نمونه ۲", "schedule_url": "https://x/class_info"}
        badges = dashboard_badges(support.fixture_soup("vadana_dashboard.html"))
        g = room_guess(vc, rm, lambda: badges)
        self.assertEqual((g["days"], g["start"], g["minutes"], g["sure"]),
                         (["Monday"], "09:45", 120, True))        # the badge, as written


if __name__ == "__main__":
    unittest.main()