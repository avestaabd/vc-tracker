"""Was the assignment submitted? Without language luck.

Moodle marks the submission-status cell with its own classes (submissionstatussubmitted,
submissionstatusdraft, submissionstatusgraded, ...) that do not depend on the site language, so
those come first. When the markup carries no such class, .badge elements and the English and
Persian labels are tried. A structural class always wins over a text label."""
import re

from bs4 import BeautifulSoup

# Moodle's own status classes: the word after "submissionstatus" says whether it is in.
SUBMITTED_CLASSES = ("submissionstatussubmitted", "submissionstatusgraded")
NOT_SUBMITTED_CLASSES = ("submissionstatusdraft", "submissionstatusunsent", "submissionstatusempty")

# Text signals, checked not-submitted first because "submitted" is a substring of some of them.
NOT_SUBMITTED_TEXT = ("nothing submitted", "not submitted", "no submission",
                      "چیزی هنوز تحویل داده نشده", "تحویل داده نشده", "ارسال نشده")
SUBMITTED_TEXT = ("submitted for grading", "submitted", "graded",
                  "تحویل داده شده", "برای تصحیح", "نمره داده شده")


def _text_signal(text):
    low = text.lower()
    if any(w in low for w in NOT_SUBMITTED_TEXT):
        return False
    return any(w in low for w in SUBMITTED_TEXT)


def submitted(html):
    """True when the assignment page shows the student's work as submitted."""
    return submitted_soup(BeautifulSoup(html, "html.parser"))


def submitted_soup(soup):
    # 1. Moodle's own status classes - language-free and unambiguous.
    for el in soup.select("[class*='submissionstatus']"):
        for cls in el.get("class") or []:
            if cls in SUBMITTED_CLASSES:
                return True
            if cls in NOT_SUBMITTED_CLASSES:
                return False
    # 2. Badges in the main area (some themes render the status as a badge).
    scope = soup.select_one("#region-main") or soup
    for badge in scope.select(".badge"):
        if _text_signal(badge.get_text(" ", strip=True)):
            return True
    # 3. Labels in English or Persian, from the status table or the feedback table.
    for td in scope.select(".submissionstatustable td, .feedback td"):
        if _text_signal(td.get_text(" ", strip=True)):
            return True
    return False