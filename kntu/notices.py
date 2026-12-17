"""The notices a student gets from a sync — grade posted, deadline changed, new work, classes
added, the deadline reminders, needs attention — in the student's own language, in one place.
Pure on purpose, like health.py: no network, no DB, no UI, so the wording is covered by
tests/test_notices.py and mirrored by android/app/src/main/java/ir/vctracker/app/Notices.kt.
Keep the two identical. Casual, no technical words, no error codes, no hamza; «VC» stays — the
app calls the site that everywhere, Android included."""

FA = {
    "grade_posted": "نمره اومد: {course}",
    "deadline_changed": "مهلت عوض شد: {course}",
    "new_on_vc": "چیز جدید توی VC: {course}",
    "classes_added": "کلاس‌ها اضافه شدن",
    "classes_added_note": " (از VC؛ ساعتشون رو توی «کلاس‌ها» چک کن)",
    "reminder": "مهلت {course}: {hours} ساعت مونده",
    "needs_attention": "یه نگاه بنداز",
}
EN = {
    "grade_posted": "Grade posted: {course}",
    "deadline_changed": "Deadline changed: {course}",
    "new_on_vc": "New on VC: {course}",
    "classes_added": "Classes added",
    "classes_added_note": " (from VC; check times in Classes)",
    "reminder": "{course} due in {hours}h",
    "needs_attention": "Needs attention",
}


def text(key, lang="fa", **fields):
    """One notice line in the student's language with its fields filled in; unknown languages
    read as English, like health.py."""
    texts = FA if lang == "fa" else EN
    return texts[key].format(**fields)