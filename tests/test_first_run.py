"""health.first_run: the one friendly line after the first sync (mirrored by Health.firstRun)."""
import unittest

from kntu import health


class TestFirstRun(unittest.TestCase):
    def test_full_line_in_persian_digits(self):
        self.assertEqual(health.first_run({"courses": 6, "rooms": 6, "assignments": 20}, "fa"),
                         "۶ درس، ۶ کلاس آنلاین و ۲۰ تکلیف پیدا شد")

    def test_parts_left_out_when_zero(self):
        self.assertEqual(health.first_run({"courses": 3, "rooms": 0, "assignments": 4}, "fa"), "۳ درس و ۴ تکلیف پیدا شد")
        self.assertEqual(health.first_run({"courses": 1}, "fa"), "۱ درس پیدا شد")

    def test_nothing_when_no_course(self):
        self.assertIsNone(health.first_run({"courses": 0, "rooms": 2}, "fa"))
        self.assertIsNone(health.first_run({}, "fa"))

    def test_english(self):
        self.assertEqual(health.first_run({"courses": 1, "rooms": 2, "assignments": 1}, "en"),
                         "Found 1 course, 2 online classes and 1 assignment")

    def test_no_hamza(self):
        self.assertNotIn("ٔ", health.first_run({"courses": 6, "rooms": 6, "assignments": 20}, "fa"))
