"""kntu/health.py: the post-sync counts map to one calm sentence per broken case, or to nothing.
Pure function, so these tests need no DB, no network and no UI."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_health.py

from kntu import health


def counts(courses=2, activities=8, rooms=2, rooms_time=1, deadlines=3):
    return {"courses": courses, "activities": activities, "rooms": rooms,
            "rooms_time": rooms_time, "deadlines": deadlines}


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