"""Join-failure wording (kntu/joinmsg.py): the one calm sentence per failed-join kind and the
exception -> kind mapping the auto-joiner uses. The strings and cases live in
tests/vectors/joinmsg.json, which android's JoinMessageTest reads too, so the two cannot drift.
Pure text — no browser, no network."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_joinmsg.py
from kntu import joinmsg
from tests import support

FORBIDDEN_HAMZA = "\u0621\u0623\u0624\u0625\u0654"   # ء أ ؤ إ ٔ


class TestJoinMessageText(unittest.TestCase):
    def setUp(self):
        self.v = support.vectors("joinmsg.json")

    def test_messages_match_the_shared_vectors(self):
        for lang in ("fa", "en"):
            for kind, text in self.v["messages"][lang].items():
                self.assertEqual(joinmsg.message(kind, lang), text)
        # the module carries exactly the kinds the vectors list
        self.assertEqual(set(joinmsg.FA), set(self.v["kinds"]))
        self.assertEqual(set(joinmsg.EN), set(self.v["kinds"]))

    def test_default_language_is_persian_and_unknown_falls_back_to_english(self):
        self.assertEqual(joinmsg.message("login"), joinmsg.FA["login"])
        self.assertEqual(joinmsg.message("login", "de"), joinmsg.EN["login"])

    def test_unknown_kind_reads_as_the_page_catch_all(self):
        self.assertEqual(joinmsg.message("whatever", "fa"), joinmsg.FA["page"])
        self.assertEqual(joinmsg.message("", "en"), joinmsg.EN["page"])

    def test_every_line_ends_with_the_way_out_that_always_works(self):
        for m in joinmsg.FA.values():
            self.assertIn("از خود سایت VC باز کن", m)
        for m in joinmsg.EN.values():
            self.assertIn("open the class straight from your VC site", m)

    def test_persian_lines_stay_casual_and_clean(self):
        for m in joinmsg.FA.values():
            for ch in FORBIDDEN_HAMZA:
                self.assertNotIn(ch, m)
            self.assertNotIn("\u064a", m)   # Arabic ي
            self.assertNotIn("\u0643", m)   # Arabic ك
            self.assertLess(len(m), 260)
            # «VC» is the one established English word the app uses for the site
            bare = re.sub(r"VC", "", m)
            self.assertIsNone(re.search(r"[A-Za-z]", bare), m)


class TestKindOf(unittest.TestCase):
    def test_exception_mapping_follows_the_shared_vectors(self):
        for msg, kind in support.vectors("joinmsg.json")["kind_of"]:
            self.assertEqual(joinmsg.kind_of(Exception(msg)), kind, msg)


if __name__ == "__main__":
    unittest.main()