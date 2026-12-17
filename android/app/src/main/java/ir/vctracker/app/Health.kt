package ir.vctracker.app

import org.json.JSONArray
import org.json.JSONObject

/**
 * One calm sentence when the last sync looks wrong, or nothing when it looks fine.
 * Mirror of kntu/health.py — keep the sentences identical; the UI reads health_msg from
 * Bridge.state() and shows it as a dismissable card on Today, and right after the
 * wizard's first sync. The help button on Android opens Telegram (Bridge.helpSite).
 */
object Health {
    private val FA = mapOf(
        "no_courses" to "هیچ درسی از سایت دانشگاهت دیده نشد. اگه فکر می‌کنی باید درس‌هات این‌جا بودن، بگو تا پشتیبانیش کنیم.",
        "no_rooms" to "درس‌هات پیدا شدن ولی کلاس آنلاینی توشون نبود. اگه کلاس آنلاین داری بگو تا پیداش کنیم؛ ساعت کلاس‌هات رو فعلاً می‌تونی خودت توی «کلاس‌ها» وارد کنی.",
        "no_time" to "کلاس‌هات پیدا شدن ولی ساعتشون نه. ساعت کلاس‌هات رو چک کن یا خودت توی «کلاس‌ها» وارد کن.",
        "offline" to "سایت VC الان جواب نمی‌ده؛ اطلاعات قبلی رو نشون می‌دیم.")
    private val EN = mapOf(
        "no_courses" to "No courses showed up from your university site. If you think they should have been here, tell us and we'll add support.",
        "no_rooms" to "Your courses came through but none of them has an online class. If you have one, tell us and we'll find it; meanwhile you can add class times yourself in Classes.",
        "no_time" to "Your classes were found but their times weren't. Check the times or add them yourself in Classes.",
        "offline" to "The VC site isn't answering right now; showing your last saved info.")

    /** courses, activities, rooms, rooms with a weekly time, deadlines, assignments — same keys as kntu/health.py. */
    fun counts(st: JSONObject, cfg: JSONObject): JSONObject {
        val items = st.optJSONObject("items") ?: JSONObject()
        val rooms = st.optJSONArray("rooms") ?: JSONArray()
        val classes = cfg.optJSONObject("classes") ?: JSONObject()
        val have = HashSet<Int>()
        for (k in classes.keys()) try { have.add(classes.getJSONObject(k).optInt("cmid")) } catch (e: Exception) { }
        val gone = cfg.optJSONArray("classes_dismissed")?.let { a -> (0 until a.length()).map { a.optInt(it) }.toSet() } ?: emptySet()
        var withTime = 0
        for (i in 0 until rooms.length()) {
            val r = rooms.getJSONObject(i); val cmid = r.optInt("cmid")
            if ((r.optJSONObject("guess") != null && cmid !in gone) || cmid in have) withTime++
        }
        var deadlines = 0; var assignments = 0
        for (k in items.keys()) {
            val it = items.getJSONObject(k)
            if (it.optString("mod") == "assign") {
                assignments++
                if (it.optLong("due") > 0 && !it.optBoolean("submitted")
                    && it.optString("my_status") !in listOf("done", "ignore")) deadlines++
            }
        }
        return JSONObject().put("courses", st.optJSONArray("courses")?.length() ?: 0)
            .put("activities", items.length()).put("rooms", rooms.length())
            .put("rooms_time", withTime).put("deadlines", deadlines).put("assignments", assignments)
    }

    fun message(counts: JSONObject, lang: String, offline: Boolean = false): String? {
        fun n(key: String): Int = counts.optInt(key, 0)
        val texts = if (lang == "fa") FA else EN
        return when {
            offline -> texts["offline"]   // the site could not be reached: the counts are just old data
            n("courses") <= 0 -> texts["no_courses"]
            n("rooms") <= 0 -> texts["no_rooms"]
            n("rooms_time") <= 0 -> texts["no_time"]
            else -> null
        }
    }

    /** One friendly line after the first successful sync: what was found, in plain words —
     *  «۶ درس، ۶ کلاس آنلاین و ۲۰ تکلیف پیدا شد». Mirror of first_run in kntu/health.py: nothing to
     *  confirm when no course came through (message() covers that case). Missing, null or
     *  non-numeric counts read as 0; unknown languages fall back to English. */
    fun firstRun(counts: JSONObject, lang: String): String? {
        fun n(key: String): Int = counts.optInt(key, 0)
        val courses = n("courses"); val rooms = n("rooms"); val assigns = n("assignments")
        if (courses <= 0) return null
        if (lang == "fa") {
            val parts = mutableListOf("${courses} درس")
            if (rooms > 0) parts.add("${rooms} کلاس آنلاین")
            if (assigns > 0) parts.add("${assigns} تکلیف")
            val line = if (parts.size == 1) parts[0]
                else parts.dropLast(1).joinToString("، ") + " و " + parts.last()
            val fa = StringBuilder()
            for (c in line) fa.append(
                when (c) {
                    '0' -> '۰'; '1' -> '۱'; '2' -> '۲'; '3' -> '۳'; '4' -> '۴'
                    '5' -> '۵'; '6' -> '۶'; '7' -> '۷'; '8' -> '۸'; '9' -> '۹'
                    else -> c
                })
            return fa.toString() + " پیدا شد"
        }
        val words = mutableListOf("${courses} course" + if (courses == 1) "" else "s")
        if (rooms > 0) words.add("${rooms} online class" + if (rooms == 1) "" else "es")
        if (assigns > 0) words.add("${assigns} assignment" + if (assigns == 1) "" else "s")
        val line = if (words.size == 1) words[0] else words.dropLast(1).joinToString(", ") + " and " + words.last()
        return "Found $line"
    }
}