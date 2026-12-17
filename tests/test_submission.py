"""assign_detail submitted detection: Moodle's own status classes first, then badges, then
English and Persian labels - no reliance on the site's language."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kntu import common, submission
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


class TestAssignDetailRows(unittest.TestCase):
    """VC.assign_detail reads the submission-status rows: Persian and English labels both work
    (an English site's rows are not Persian), and attachment links are stored absolute."""

    @staticmethod
    def vc_with(html):
        from kntu.vc import VC

        class Resp:
            def __init__(self, t):
                self.text = t

        vc = VC()
        vc.get = lambda p: Resp(html)
        return vc

    def test_persian_rows(self):
        det = self.vc_with(page(
            "<div class='submissionstatustable'><table><tbody>"
            "<tr><th>وضعیت تحویل</th><td class='submissionstatussubmitted'>برای تصحیح تحویل داده شده است</td></tr>"
            "<tr><th>نمره</th><td>18.5</td></tr>"
            "<tr><th>زمان باقیمانده</th><td>تکلیف 7 ساعت زود تحویل داده شد</td></tr>"
            "<tr><th>آخرین تغییر</th><td>دوشنبه، 27 مهر 1405</td></tr>"
            "</tbody></table></div>")).assign_detail(1)
        self.assertEqual(det["submitted"], 1)
        self.assertEqual(det["grade"], "18.5")
        self.assertEqual(det["timing"], "تکلیف 7 ساعت زود تحویل داده شد")
        self.assertEqual(det["submitted_at"], "دوشنبه، 27 مهر 1405")

    def test_english_rows(self):
        det = self.vc_with(page(
            "<div class='submissionstatustable'><table><tbody>"
            "<tr><th>Submission status</th><td>Submitted for grading</td></tr>"
            "<tr><th>Grade</th><td>18.5</td></tr>"
            "<tr><th>Time remaining</th><td>Submitted 7 hours early</td></tr>"
            "<tr><th>Last modified</th><td>Monday, 19 October 2026</td></tr>"
            "</tbody></table></div>")).assign_detail(1)
        self.assertEqual(det["submitted"], 1)
        self.assertEqual(det["grade"], "18.5")
        self.assertEqual(det["timing"], "Submitted 7 hours early")
        self.assertEqual(det["submitted_at"], "Monday, 19 October 2026")

    def test_submitted_at_empty_when_not_submitted(self):
        det = self.vc_with(page(
            "<div class='submissionstatustable'><table><tbody>"
            "<tr><th>Last modified</th><td>Monday, 19 October 2026</td></tr>"
            "</tbody></table></div>")).assign_detail(1)
        self.assertEqual(det["submitted"], 0)
        self.assertEqual(det["submitted_at"], "")

    def test_attachment_links_are_absolute(self):
        from unittest import mock
        with mock.patch.object(common, "BASE", "https://vc.example.ac.ir"):   # independent of the machine's config
            det = self.vc_with(page(
                "<div id='intro'><a href='pluginfile.php/9/mod_assign/introattachment/0/x.pdf'>x.pdf</a></div>"
            )).assign_detail(1)
        self.assertEqual(det["files"], ["https://vc.example.ac.ir/pluginfile.php/9/mod_assign/introattachment/0/x.pdf"])


if __name__ == "__main__":
    unittest.main()