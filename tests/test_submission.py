"""assign_detail submitted detection: Moodle's own status classes first, then badges, then
English and Persian labels - no reliance on the site's language."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kntu import submission
from tests import support


def page(body):
    return f"<html><body><div id='region-main'>{body}</div></body></html>"


def status_table(td_class, text):
    return (f"<div class='submissionstatustable'><table><tbody>"
            f"<tr><th>وضعیت تحویل</th><td class='{td_class}'>{text}</td></tr>"
            f"</tbody></table></div>")


class TestSubmittedDetection(unittest.TestCase):
    def test_kntu_fixture_is_submitted(self):
        self.assertTrue(submission.submitted(support.fixture("kntu_assign_view.html")))

    def test_moodle_status_classes_win(self):
        self.assertTrue(submission.submitted(page(status_table("submissionstatussubmitted cell",
                                                                "برای تصحیح تحویل داده شده است"))))
        self.assertTrue(submission.submitted(page(status_table("submissionstatusgraded", "Graded"))))
        self.assertFalse(submission.submitted(page(status_table("submissionstatusdraft",
                                                                "پیش‌نویس"))))
        self.assertFalse(submission.submitted(page(status_table("submissionstatusunsent",
                                                                "ارسال نشده"))))

    def test_class_beats_a_contradicting_label(self):
        # A draft class is structural: even odd text cannot make it submitted.
        self.assertFalse(submission.submitted(page(status_table("submissionstatusdraft",
                                                                "تحویل داده شده است"))))

    def test_english_labels_without_classes(self):
        self.assertTrue(submission.submitted(page(status_table("cell", "Submitted for grading"))))
        self.assertTrue(submission.submitted(page(status_table("cell", "Submitted"))))
        self.assertFalse(submission.submitted(page(status_table("cell", "Nothing submitted yet"))))
        self.assertFalse(submission.submitted(page(status_table("cell", "Not submitted"))))

    def test_persian_labels_without_classes(self):
        self.assertTrue(submission.submitted(page(status_table("cell", "تحویل داده شده است"))))
        self.assertFalse(submission.submitted(page(status_table("cell",
                                                                "هنوز چیزی تحویل داده نشده است"))))

    def test_not_submitted_patterns_checked_before_submitted(self):
        # "Nothing submitted yet" contains "submitted"; the not-submitted match must win.
        self.assertFalse(submission.submitted(page(status_table("cell", "Nothing submitted yet"))))

    def test_badge_signal(self):
        self.assertTrue(submission.submitted(page(
            "<span class='badge bg-primary'>Submitted for grading</span>")))
        # A badge counter is noise; the real status text still decides.
        self.assertFalse(submission.submitted(page(
            "<span class='badge'>3</span>" + status_table("cell", "Nothing submitted yet"))))

    def test_no_signals_means_not_submitted(self):
        self.assertFalse(submission.submitted(page("<p>تکلیف هنوز باز نشده است</p>")))
        self.assertFalse(submission.submitted("<html><body></body></html>"))

    def test_badges_outside_region_main_are_ignored(self):
        # A notification counter outside the main area must not flip the verdict.
        html = ("<html><body><div id='drawer'><span class='badge'>submitted</span></div>"
                + page(status_table("cell", "Nothing submitted yet")) + "</body></html>")
        self.assertFalse(submission.submitted(html))


if __name__ == "__main__":
    unittest.main()