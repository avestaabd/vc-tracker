"""The site report's README.txt: what was saved, the page list, the masking note — and the
doctor's summary appended when there is one, so the developer sees what works right away.
The doctor's lines carry no personal data (test_doctor.py pins that); they go in as they are."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kntu.login import report_readme


class TestReportReadme(unittest.TestCase):
    def test_without_checks(self):
        txt = report_readme("vc.example.ac.ir",
                            ["https://vc.example.ac.ir/my/",
                             "https://vc.example.ac.ir/course/view.php?id=1&token=averyveryverylongtoken"])
        self.assertIn("Hamkelasi site report for vc.example.ac.ir", txt)
        self.assertIn("Pages: 2", txt)
        self.assertIn("https://vc.example.ac.ir/my/", txt)
        self.assertIn("token=[x]", txt)                              # the long token in the url is masked
        self.assertNotIn("averyveryverylongtoken", txt)
        self.assertNotIn("checks saw", txt)                          # no empty section when there are no checks

    def test_with_checks_appended_last(self):
        txt = report_readme("vc.example.ac.ir", ["https://vc.example.ac.ir/"],
                            checks=["سایت Moodle ه.", "نسخه‌اش 4.1 ه."])
        self.assertIn("What the app's own checks saw (no personal data):", txt)
        self.assertIn("سایت Moodle ه.", txt)
        self.assertIn("نسخه‌اش 4.1 ه.", txt)
        self.assertTrue(txt.rstrip().endswith("نسخه‌اش 4.1 ه."))     # the doctor's lines come last

    def test_masking_note_kept_with_checks(self):
        txt = report_readme("vc.example.ac.ir", ["https://vc.example.ac.ir/"], checks=["سایت Moodle ه."])
        self.assertIn("Numbers of 5+ digits, emails and form values are masked. Scripts are removed.", txt)


if __name__ == "__main__":
    unittest.main()