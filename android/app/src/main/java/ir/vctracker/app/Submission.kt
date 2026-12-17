package ir.vctracker.app

import org.jsoup.Jsoup
import org.jsoup.nodes.Element

/**
 * Was the assignment submitted? Without language luck.
 * Mirror of kntu/submission.py — Moodle's own status classes (submissionstatussubmitted,
 * submissionstatusdraft, ...) come first, then .badge elements, then English and Persian labels.
 * A structural class always wins over a text label.
 */
object Submission {
    private val SUBMITTED_CLASSES = setOf("submissionstatussubmitted", "submissionstatusgraded")
    private val NOT_SUBMITTED_CLASSES = setOf("submissionstatusdraft", "submissionstatusunsent", "submissionstatusempty")

    // Checked not-submitted first because "submitted" is a substring of some of them.
    private val NOT_SUBMITTED_TEXT = listOf("nothing submitted", "not submitted", "no submission",
        "چیزی هنوز تحویل داده نشده", "تحویل داده نشده", "ارسال نشده")
    private val SUBMITTED_TEXT = listOf("submitted for grading", "submitted", "graded",
        "تحویل داده شده", "برای تصحیح", "نمره داده شده")

    private fun textSignal(text: String): Boolean {
        val low = text.lowercase()
        return if (NOT_SUBMITTED_TEXT.any { it in low }) false
        else SUBMITTED_TEXT.any { it in low }
    }

    fun submitted(html: String, base: String = ""): Boolean = submittedDoc(Jsoup.parse(html, base))

    fun submittedDoc(doc: org.jsoup.nodes.Document): Boolean {
        // 1. Moodle's own status classes - language-free and unambiguous.
        for (el in doc.select("[class*=submissionstatus]")) {
            for (cls in el.classNames()) {
                if (cls in SUBMITTED_CLASSES) return true
                if (cls in NOT_SUBMITTED_CLASSES) return false
            }
        }
        // 2. Badges in the main area (some themes render the status as a badge).
        val scope: Element = doc.selectFirst("#region-main") ?: doc
        for (badge in scope.select(".badge")) {
            if (textSignal(badge.text())) return true
        }
        // 3. Labels in English or Persian, from the status table or the feedback table.
        for (td in scope.select(".submissionstatustable td, .feedback td")) {
            if (textSignal(td.text())) return true
        }
        return false
    }
}