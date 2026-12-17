"""One calm sentence when a VC sync looks wrong, or nothing when it looks fine.

The readers gather the counts after each sync (desktop: app.py from the tracker DB; Android:
Health.kt from state.json + config.json) and ask this module for the sentence. Pure on purpose:
no network, no DB, no UI, so the mapping is covered by tests/test_health.py and mirrored by
android/app/src/main/java/ir/vctracker/app/Health.kt. The caller adds the help button; the
sentence itself stays casual, has no technical words, no error codes and no hamza."""

# counts keys: courses, activities, rooms, rooms_time (rooms with a weekly time), deadlines,
# assignments (first_run only).
FA = {
    "no_courses": "هیچ درسی از سایت دانشگاهت دیده نشد. اگه فکر می‌کنی باید درس‌هات این‌جا بودن، بگو تا پشتیبانیش کنیم.",
    "no_rooms": "درس‌هات پیدا شدن ولی کلاس آنلاینی توشون نبود. اگه کلاس آنلاین داری بگو تا پیداش کنیم؛ ساعت کلاس‌هات رو فعلاً می‌تونی خودت توی «کلاس‌ها» وارد کنی.",
    "no_time": "کلاس‌هات پیدا شدن ولی ساعتشون نه. ساعت کلاس‌هات رو چک کن یا خودت توی «کلاس‌ها» وارد کن.",
    "offline": "سایت VC الان جواب نمی‌ده؛ اطلاعات قبلی رو نشون می‌دیم.",
}
EN = {
    "no_courses": "No courses showed up from your university site. If you think they should have been here, tell us and we'll add support.",
    "no_rooms": "Your courses came through but none of them has an online class. If you have one, tell us and we'll find it; meanwhile you can add class times yourself in Classes.",
    "no_time": "Your classes were found but their times weren't. Check the times or add them yourself in Classes.",
    "offline": "The VC site isn't answering right now; showing your last saved info.",
}


def message(counts, lang="fa", offline=False):
    """One short sentence for what looks wrong with the last sync, or None when it looks fine.

    counts: a mapping with the keys courses, activities, rooms, rooms_time, deadlines (missing,
    None or non-numeric counts read as 0). The three broken cases, in order of importance: nothing
    came through at all, courses but no online class room, rooms but no weekly time for any of
    them. Unknown languages fall back to English.

    offline: the last sync could not reach the site at all (it timed out or is down) — then the one
    sentence is the calm «the site isn't answering, showing your last info», whatever the counts
    say, because the counts are just the old saved data."""
    def n(key):
        try:
            return int(counts.get(key) or 0)
        except (AttributeError, TypeError, ValueError):
            return 0

    texts = FA if lang == "fa" else EN
    if offline:
        return texts["offline"]
    if n("courses") <= 0:
        return texts["no_courses"]
    if n("rooms") <= 0:
        return texts["no_rooms"]
    if n("rooms_time") <= 0:
        return texts["no_time"]
    return None


def first_run(counts, lang="fa"):
    """One friendly line after the first successful sync: what was found, in plain words —
    «۶ درس، ۶ کلاس آنلاین و ۲۰ تکلیف پیدا شد». Nothing to confirm when no course came through
    (message() covers that case). counts needs courses, rooms and assignments; missing, None or
    non-numeric counts read as 0. Unknown languages fall back to English."""
    def n(key):
        try:
            return int(counts.get(key) or 0)
        except (AttributeError, TypeError, ValueError):
            return 0

    courses, rooms, assigns = n("courses"), n("rooms"), n("assignments")
    if courses <= 0:
        return None
    if lang == "fa":
        parts = [f"{courses} درس"]
        if rooms > 0:
            parts.append(f"{rooms} کلاس آنلاین")
        if assigns > 0:
            parts.append(f"{assigns} تکلیف")
        line = parts[0] if len(parts) == 1 else "، ".join(parts[:-1]) + " و " + parts[-1]
        return line.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")) + " پیدا شد"
    words = [f"{courses} course" + ("" if courses == 1 else "s")]
    if rooms > 0:
        words.append(f"{rooms} online class" + ("" if rooms == 1 else "es"))
    if assigns > 0:
        words.append(f"{assigns} assignment" + ("" if assigns == 1 else "s"))
    line = words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]
    return "Found " + line