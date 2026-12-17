package ir.vctracker.app

/**
 * The notices a student gets from a sync — grade posted, deadline changed, new work, classes
 * added, the deadline reminders, needs attention — in the student's own language, in one place.
 * Mirror of kntu/notices.py: keep the sentences identical. Casual, no technical words, no error
 * codes, no hamza; «VC» stays — the app calls the site that everywhere.
 */
object Notices {
    private val FA = mapOf(
        "grade_posted" to "نمره اومد: {course}",
        "deadline_changed" to "مهلت عوض شد: {course}",
        "new_on_vc" to "چیز جدید توی VC: {course}",
        "classes_added" to "کلاس‌ها اضافه شدن",
        "classes_added_note" to " (از VC؛ ساعتشون رو توی «کلاس‌ها» چک کن)",
        "reminder" to "مهلت {course}: {hours} ساعت مونده",
        "needs_attention" to "یه نگاه بنداز")
    private val EN = mapOf(
        "grade_posted" to "Grade posted: {course}",
        "deadline_changed" to "Deadline changed: {course}",
        "new_on_vc" to "New on VC: {course}",
        "classes_added" to "Classes added",
        "classes_added_note" to " (from VC; check times in Classes)",
        "reminder" to "{course} due in {hours}h",
        "needs_attention" to "Needs attention")

    /** Same keys and fields as notices.text in kntu/notices.py; unknown languages read as English. */
    fun text(key: String, lang: String, fields: Map<String, Any> = emptyMap()): String {
        var s = (if (lang == "fa") FA else EN)[key] ?: return ""
        for ((k, v) in fields) s = s.replace("{$k}", v.toString())
        return s
    }
}