"""kntu/health.py: the post-sync counts map to one calm sentence per broken case, or to nothing.
Pure function, so these tests need no DB, no network and no UI."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_health.py

from kntu import health


def counts(courses=2, activities=8, rooms=2, rooms_time=1, deadlines=3, assignments=0):
    return {"courses": courses, "activities": activities, "rooms": rooms,
            "rooms_time": rooms_time, "deadlines": deadlines, "assignments": assignments}


class TestMessage(unittest.TestCase):
    def test_all_fine_is_nothing(self):
        for lang in ("fa", "en"):
            self.assertIsNone(health.message(counts(), lang))
            self.assertIsNone(health.message(counts(deadlines=0), lang))    # no deadlines yet is fine
            self.assertIsNone(health.message(counts(activities=0), lang))   # courses without activities yet is fine
            self.assertIsNone(health.message(counts(rooms_time=2), lang))

    def test_each_broken_case_maps_to_its_own_sentence(self):
        cases = [
            (counts(courses=0, activities=0, rooms=0, rooms_time=0, deadlines=0), "no_courses"),
            (counts(courses=2, activities=8, rooms=0, rooms_time=0), "no_rooms"),
            (counts(courses=2, activities=8, rooms=2, rooms_time=0), "no_time"),
        ]
        for c, key in cases:
            for lang in ("fa", "en"):
                texts = health.FA if lang == "fa" else health.EN
                self.assertEqual(health.message(c, lang), texts[key])

    def test_the_three_sentences_are_distinct(self):
        fa = {health.message(counts(courses=0), "fa"),
              health.message(counts(rooms=0), "fa"),
              health.message(counts(rooms_time=0), "fa")}
        self.assertEqual(len(fa), 3)

    def test_default_language_is_persian_and_unknown_falls_back_to_english(self):
        self.assertEqual(health.message(counts(courses=0)), health.FA["no_courses"])
        self.assertEqual(health.message(counts(courses=0), "de"), health.EN["no_courses"])

    def test_missing_or_bad_counts_read_as_zero(self):
        self.assertEqual(health.message({}, "fa"), health.FA["no_courses"])
        self.assertEqual(health.message({"courses": None, "rooms": None, "rooms_time": None}, "fa"),
                         health.FA["no_courses"])
        self.assertEqual(health.message({"courses": "x", "rooms": 3}, "fa"), health.FA["no_courses"])
        self.assertIsNone(health.message({"courses": 1, "rooms": 1, "rooms_time": 1}, "fa"))


class TestFirstRun(unittest.TestCase):
    """first_run: the one friendly line after the first successful sync — what was found."""

    def test_fa_line_with_persian_digits(self):
        self.assertEqual(health.first_run(counts(courses=6, rooms=6, assignments=20)),
                         "۶ درس، ۶ کلاس آنلاین و ۲۰ تکلیف پیدا شد")

    def test_en_line(self):
        self.assertEqual(health.first_run(counts(courses=6, rooms=6, assignments=20), "en"),
                         "Found 6 courses, 6 online classes and 20 assignments")

    def test_singular_forms(self):
        self.assertEqual(health.first_run(counts(courses=1, rooms=1, assignments=1), "en"),
                         "Found 1 course, 1 online class and 1 assignment")
        self.assertEqual(health.first_run(counts(courses=1, rooms=1, assignments=1)),
                         "۱ درس، ۱ کلاس آنلاین و ۱ تکلیف پیدا شد")

    def test_zero_parts_are_dropped(self):
        self.assertEqual(health.first_run(counts(courses=3, rooms=0, assignments=0)),
                         "۳ درس پیدا شد")
        self.assertEqual(health.first_run(counts(courses=3, rooms=0, assignments=0), "en"),
                         "Found 3 courses")
        self.assertEqual(health.first_run(counts(courses=3, rooms=2, assignments=0), "en"),
                         "Found 3 courses and 2 online classes")

    def test_no_courses_is_nothing(self):
        # the health sentence (no_courses) covers that case instead
        for lang in ("fa", "en"):
            self.assertIsNone(health.first_run(counts(courses=0, rooms=0, assignments=0), lang))
            self.assertIsNone(health.first_run({}, lang))

    def test_missing_or_bad_counts_read_as_zero(self):
        self.assertIsNone(health.first_run({"courses": None, "rooms": None, "assignments": None}))
        self.assertEqual(health.first_run({"courses": "2", "rooms": "x"}, "fa"), "۲ درس پیدا شد")

    def test_default_language_is_persian_and_unknown_falls_back_to_english(self):
        c = counts(courses=6, rooms=6, assignments=20)
        self.assertEqual(health.first_run(c), health.first_run(c, "fa"))
        self.assertEqual(health.first_run(c, "de"), health.first_run(c, "en"))

    def test_fa_line_is_clean(self):
        line = health.first_run(counts(courses=6, rooms=6, assignments=20))
        for ch in "\u0621\u0623\u0624\u0625\u0654":   # ء أ ؤ إ ٔ
            self.assertNotIn(ch, line)
        self.assertIsNone(re.search(r"[A-Za-z]", line))
        self.assertIsNone(re.search(r"[0-9]", line))   # Persian digits only, no ASCII


class TestPersianText(unittest.TestCase):
    def test_no_hamza_beyond_persian_alef(self):
        # U+0654 and the non-Persian hamza forms never appear; آ (U+0622) is standard Persian
        # (آدرس, آنلاین) and the app already uses it everywhere.
        for m in health.FA.values():
            for ch in "\u0621\u0623\u0624\u0625\u0654":   # ء أ ؤ إ ٔ
                self.assertNotIn(ch, m)

    def test_no_english_letters(self):
        for m in health.FA.values():
            # «VC» is the one established English word the app uses for the site (Android too)
            self.assertIsNone(re.search(r"[A-Za-z]", re.sub(r"VC", "", m)), m)

    def test_persian_yeh_and_kaf_not_arabic(self):
        for m in health.FA.values():
            self.assertNotIn("\u064a", m)   # Arabic ي
            self.assertNotIn("\u0643", m)   # Arabic ك

    def test_sentences_stay_short(self):
        for texts in (health.FA, health.EN):
            for m in texts.values():
                self.assertLess(len(m), 260)


if __name__ == "__main__":
    unittest.main()