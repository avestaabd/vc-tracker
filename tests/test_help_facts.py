"""The help report's shared facts (tests/vectors/help_facts.json): the doctor side of them —
the four AJAX calls with their args and labels, and the Persian phrases kntu/doctor.py and
HelpReport.kt use word for word. android's HelpReportTest reads the same file for the message
side, so the wording cannot drift. Pure text — no network."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # also runnable as: python tests/test_help_facts.py
from kntu import doctor
from tests import support


class TestHelpFacts(unittest.TestCase):
    def setUp(self):
        self.v = support.vectors("help_facts.json")

    def test_calls_and_labels_match_the_vectors(self):
        self.assertEqual([c["method"] for c in self.v["calls"]], [m for m, _ in doctor.CALLS])
        for c in self.v["calls"]:
            self.assertEqual(doctor.LABELS[c["method"]], (c["fa"], c["en"]), c["method"])

    def test_call_args_match_the_vectors(self):
        for c in self.v["calls"]:
            self.assertEqual(dict(doctor.CALLS)[c["method"]], c["args"], c["method"])

    def test_shared_phrases_are_the_doctors_word_for_word(self):
        for key in ("moodle", "no_saved", "sesskey_none"):
            phrase = self.v["shared_fa"][key]
            line = doctor.FA[key]
            self.assertTrue(line.startswith(phrase),
                            f"doctor's {key} line no longer starts with the shared phrase: {line}")

    def test_case_calls_are_the_vectors_calls(self):
        # every case renders its requests line from its probe's calls — the same four, in order
        methods = [c["method"] for c in self.v["calls"]]
        for case in self.v["cases"]:
            rendered = [c["method"] for c in case["probe"].get("calls", [])]
            self.assertEqual([m for m in methods if m in rendered], rendered, case["name"])


if __name__ == "__main__":
    unittest.main()