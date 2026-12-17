package ir.vctracker.app

import org.json.JSONArray
import org.json.JSONObject
import java.net.URLEncoder

/**
 * The doctor's facts as one short Telegram message — the Android stand-in for the desktop's
 * report file, built by Bridge.helpSite. Mirror of kntu/doctor.py's facts: reachable, Moodle
 * (with the version), the login kinds the site offers and which of its four AJAX calls answer,
 * plus the app version and the saved counts. Reads whitelisted keys only, so no username,
 * cookie or sesskey can reach the text — HelpReportTest proves that. Telegram trims a prefilled
 * ?text= to message_length_max (4096) codepoints (core.telegram.org/api/links), so the text is
 * capped well under that and the URL is only ever cut where no %XX escape is sliced.
 */
object HelpReport {
    const val MAX_TEXT = 400
    const val MAX_URL = 4096
    private const val BOT = "AvestaAbd"

    /** The four AJAX calls kntu/doctor.py makes after sign-in, in the same order with the same
     *  args (that side is pinned by tests/test_doctor.py; keep this list in step with doctor.CALLS). */
    val CALLS: List<Pair<String, JSONObject>> = listOf(
        "core_course_get_enrolled_courses_by_timeline_classification" to JSONObject()
            .put("classification", "all").put("limit", 1).put("offset", 0).put("sort", "fullname"),
        "core_courseformat_get_state" to JSONObject(),
        "core_calendar_get_action_events_by_timesort" to JSONObject().put("timesortfrom", 0).put("limitnum", 1),
        "message_popup_get_popup_notifications" to JSONObject()
            .put("useridto", 0).put("newestfirst", true).put("limit", 1).put("offset", 0))

    private val FA_LABELS = mapOf(
        "core_course_get_enrolled_courses_by_timeline_classification" to "لیست درس‌ها",
        "core_courseformat_get_state" to "تگ‌ها و فعالیت‌های درس",
        "core_calendar_get_action_events_by_timesort" to "رویدادها و تقویم",
        "message_popup_get_popup_notifications" to "اعلان‌های سایت")
    private val EN_LABELS = mapOf(
        "core_course_get_enrolled_courses_by_timeline_classification" to "Course list",
        "core_courseformat_get_state" to "Course activities",
        "core_calendar_get_action_events_by_timesort" to "Calendar events",
        "message_popup_get_popup_notifications" to "Notifications")

    /** One short message in fa or en. st and cfg only feed the counts (Health.counts reads ids
     *  and numbers); probe holds the live facts Bridge.helpFacts gathered. Names, course titles
     *  and sign-in data are never read, so they can never appear. */
    fun message(host: String, appVersion: String, lang: String, st: JSONObject, cfg: JSONObject, probe: JSONObject): String {
        val fa = lang == "fa"
        val lines = mutableListOf<String>()
        lines += if (fa) "سلام — درخواست پشتیبانی هم‌کلاسی" else "Hello — Hamkelasi support request"
        lines += if (fa) "نسخه‌ی برنامه: $appVersion" else "App version: $appVersion"
        if (host.isEmpty()) {
            lines += if (fa) "آدرس سایت خالیه یا درست نیست." else "The site address is empty or not usable."
            return lines.joinToString("\n")
        }
        lines += if (fa) "سایت: $host" else "Site: $host"
        when {
            !probe.optBoolean("reachable") -> lines += if (fa) "سایت پاسخ نمی‌ده." else "The site does not answer."
            !probe.optBoolean("moodle") -> lines += if (fa) "سایت پاسخ می‌ده ولی شبیه سایت VC نیست." else "The site answers but does not look like a VC site."
            else -> {
                val v = probe.optString("version")
                lines += if (fa) "سایت Moodle ه" + if (v.isNotEmpty()) "، نسخه‌ی ${faDigits(v)}" else ""
                else "It is a Moodle site" + if (v.isNotEmpty()) ", version $v" else ""
            }
        }
        val ways = mutableListOf<String>()
        if (probe.optBoolean("login_form")) ways += if (fa) "رمز عبور" else "password"
        if (probe.optBoolean("sso")) ways += if (fa) "حساب دانشگاهی" else "university account"
        if (ways.isNotEmpty()) lines += (if (fa) "ورود: " else "Login: ") + ways.joinToString(if (fa) " و " else " + ")
        if (probe.optBoolean("reachable") && probe.optBoolean("moodle")) lines += ajaxLine(probe, fa)
        lines += countsLine(Health.counts(st, cfg), fa)
        lines += if (fa) "ممنون می‌شم اضافه کنید." else "Please add support for this site."
        return lines.joinToString("\n")
    }

    /** The AJAX section: one line, the same four calls as the doctor — ✓ answers, ✗ does not, —
     *  was not checked; the course list also carries its count, like the doctor's "{n} courses". */
    private fun ajaxLine(probe: JSONObject, fa: Boolean): String {
        if (!probe.optBoolean("saved"))
            return if (fa) "ورودی ذخیره نشده — درخواست‌های سایت چک نشد." else "No sign-in saved — the site's requests were not checked."
        if (!probe.optBoolean("sesskey"))
            return if (fa) "کلید امنیتی سایت پیدا نشد." else "No session key found on the site."
        val labels = if (fa) FA_LABELS else EN_LABELS
        val parts = mutableListOf<String>()
        val calls = probe.optJSONArray("calls") ?: JSONArray()
        for (i in 0 until calls.length()) {
            val c = calls.getJSONObject(i)
            val method = c.optString("method")
            val label = labels[method] ?: method
            val mark = if (c.optBoolean("skipped")) "—" else if (c.optBoolean("ok")) "✓" else "✗"
            val n = c.optInt("n", -1)
            parts += if (n >= 0) "$label $mark" + if (fa) " (${faDigits(n.toString())} درس)" else " ($n courses)"
            else "$label $mark"
        }
        return (if (fa) "درخواست‌ها: " else "Requests: ") + parts.joinToString(if (fa) "، " else ", ")
    }

    /** The saved counts, in the words Health.firstRun uses — a count is the most personal thing
     *  there is, and that is all that goes in. */
    private fun countsLine(counts: JSONObject, fa: Boolean): String {
        val courses = counts.optInt("courses"); val rooms = counts.optInt("rooms"); val assigns = counts.optInt("assignments")
        if (fa) {
            if (courses + rooms + assigns == 0) return "در برنامه هنوز چیزی ذخیره نشده."
            val parts = mutableListOf("$courses درس")
            if (rooms > 0) parts += "$rooms کلاس آنلاین"
            if (assigns > 0) parts += "$assigns تکلیف"
            val line = if (parts.size == 1) parts[0] else parts.dropLast(1).joinToString("، ") + " و " + parts.last()
            return "در برنامه: " + faDigits(line)
        }
        if (courses + rooms + assigns == 0) return "Nothing saved in the app yet."
        val words = mutableListOf("$courses course" + if (courses == 1) "" else "s")
        if (rooms > 0) words += "$rooms online class" + if (rooms == 1) "" else "es"
        if (assigns > 0) words += "$assigns assignment" + if (assigns == 1) "" else "s"
        return "In the app: " + (if (words.size == 1) words[0] else words.dropLast(1).joinToString(", ") + " and " + words.last())
    }

    /** tg://resolve with the message prefilled: the text is cut to MAX_TEXT codepoints (never
     *  mid-surrogate-pair) and the URL to MAX_URL chars, never inside a %XX escape. */
    fun telegramUrl(text: String): String =
        capUrl("tg://resolve?domain=$BOT&text=" + URLEncoder.encode(capText(text, MAX_TEXT), "UTF-8"), MAX_URL)

    internal fun capText(s: String, max: Int): String =
        if (s.codePointCount(0, s.length) <= max) s else s.substring(0, s.offsetByCodePoints(0, max))

    internal fun capUrl(url: String, max: Int): String {
        if (url.length <= max) return url
        var end = max.coerceAtLeast(0)
        if (end >= 2 && url[end - 2] == '%') end -= 2        // an escape that would be sliced: cut before it
        else if (end >= 1 && url[end - 1] == '%') end -= 1   // a lone % would dangle at the cut
        return url.substring(0, end)
    }

    private fun faDigits(s: String): String {
        val out = StringBuilder()
        for (c in s) out.append(when (c) {
            '0' -> '۰'; '1' -> '۱'; '2' -> '۲'; '3' -> '۳'; '4' -> '۴'
            '5' -> '۵'; '6' -> '۶'; '7' -> '۷'; '8' -> '۸'; '9' -> '۹'
            else -> c
        })
        return out.toString()
    }
}