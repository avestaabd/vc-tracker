package ir.vctracker.app

import java.net.URLDecoder
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** HelpReport — the doctor's facts as a prefilled Telegram message. The doctor side is pinned by
 *  tests/test_doctor.py; this covers the message, the URL caps and the no-personal-data rule. */
class HelpReportTest {

    /** A full probe result: reachable Moodle 4.1, password login, saved sign-in with a sesskey,
     *  and the four doctor calls — the calendar one failing, the rest answering. */
    private fun fullProbe(version: String = "4.1") = JSONObject()
        .put("reachable", true).put("moodle", true).put("version", version)
        .put("login_form", true).put("sso", false).put("saved", true).put("sesskey", true)
        .put("calls", JSONArray()
            .put(JSONObject().put("method", "core_course_get_enrolled_courses_by_timeline_classification").put("ok", true).put("skipped", false).put("n", 1))
            .put(JSONObject().put("method", "core_courseformat_get_state").put("ok", true).put("skipped", false))
            .put(JSONObject().put("method", "core_calendar_get_action_events_by_timesort").put("ok", false).put("skipped", false))
            .put(JSONObject().put("method", "message_popup_get_popup_notifications").put("ok", true).put("skipped", false)))

    /** A saved state with the given counts — Health.counts reads only ids and numbers from it. */
    private fun state(courses: Int, rooms: Int, assigns: Int): JSONObject {
        fun arr(n: Int): JSONArray { val a = JSONArray(); repeat(n) { a.put(JSONObject()) }; return a }
        val items = JSONObject()
        repeat(assigns) { items.put(it.toString(), JSONObject().put("mod", "assign")) }
        return JSONObject().put("courses", arr(courses)).put("rooms", arr(rooms)).put("items", items)
    }

    @Test fun unreachableSaysSo() {
        val m = HelpReport.message("vc.test.ac.ir", "2.0", "fa", JSONObject(), JSONObject(), JSONObject().put("reachable", false))
        assertTrue(m.contains("سایت پاسخ نمی‌ده."))
        assertTrue(m.contains("2.0"))
    }

    @Test fun factsAndCountsInFa() {
        val m = HelpReport.message("vc.test.ac.ir", "2.0", "fa", state(6, 2, 1), JSONObject(), fullProbe())
        assertTrue(m.contains("سایت: vc.test.ac.ir"))
        assertTrue(m.contains("سایت Moodle ه، نسخه‌ی ۴.۱"))
        assertTrue(m.contains("ورود: رمز عبور"))
        assertTrue(m.contains("لیست درس‌ها ✓ (۱ درس)"))
        assertTrue(m.contains("تگ‌ها و فعالیت‌های درس ✓"))
        assertTrue(m.contains("رویدادها و تقویم ✗"))
        assertTrue(m.contains("اعلان‌های سایت ✓"))
        assertTrue(m.contains("در برنامه: ۶ درس، ۲ کلاس آنلاین و ۱ تکلیف"))
    }

    @Test fun english() {
        val m = HelpReport.message("vc.test.ac.ir", "2.0", "en", state(2, 1, 3), JSONObject(), fullProbe())
        assertTrue(m.contains("It is a Moodle site, version 4.1"))
        assertTrue(m.contains("Login: password"))
        assertTrue(m.contains("Course list ✓ (1 courses)"))
        assertTrue(m.contains("Calendar events ✗"))
        assertTrue(m.contains("In the app: 2 courses, 1 online class and 3 assignments"))
    }

    /** The rule the desktop report file follows: nothing personal may reach the text — no
     *  username, no cookie, no sesskey value, no name, no course title, only counts. */
    @Test fun noUsernameCookieOrSesskeyCanAppear() {
        val st = state(1, 1, 1).put("user", "student-x123").put("cookies", "MoodleSession=SECRET_COOKIE")
            .put("sesskey", "SECRET_KEY")
            .put("courses", JSONArray().put(JSONObject().put("fullname", "ریاضی عمومی")))
            .put("items", JSONObject().put("7", JSONObject().put("mod", "assign").put("name", "پروژه پایانی")))
        val cfg = JSONObject().put("user", "student-x123")
        val p = fullProbe().put("username", "student-x123").put("cookies", "MoodleSession=SECRET_COOKIE")
        val m = HelpReport.message("vc.test.ac.ir", "2.0", "fa", st, cfg, p) +
            HelpReport.message("vc.test.ac.ir", "2.0", "en", st, cfg, p)
        assertFalse(m.contains("student-x123"))
        assertFalse(m.contains("MoodleSession"))
        assertFalse(m.contains("SECRET_COOKIE"))
        assertFalse(m.contains("SECRET_KEY"))
        assertFalse(m.contains("ریاضی"))
        assertFalse(m.contains("پروژه پایانی"))
    }

    @Test fun noSavedSignin() {
        val p = JSONObject().put("reachable", true).put("moodle", true).put("version", "").put("saved", false)
        val m = HelpReport.message("vc.test.ac.ir", "2.0", "fa", JSONObject(), JSONObject(), p)
        assertTrue(m.contains("ورودی ذخیره نشده"))
        assertFalse(m.contains("✓"))
    }

    @Test fun expiredSignin() {
        val p = JSONObject().put("reachable", true).put("moodle", true).put("saved", true).put("sesskey", false)
        val m = HelpReport.message("vc.test.ac.ir", "2.0", "fa", JSONObject(), JSONObject(), p)
        assertTrue(m.contains("کلید امنیتی سایت پیدا نشد."))
    }

    @Test fun skippedCallIsMarked() {
        val p = fullProbe().put("calls", JSONArray()
            .put(JSONObject().put("method", "core_courseformat_get_state").put("ok", false).put("skipped", true)))
        val m = HelpReport.message("vc.test.ac.ir", "2.0", "fa", JSONObject(), JSONObject(), p)
        assertTrue(m.contains("تگ‌ها و فعالیت‌های درس —"))
    }

    @Test fun emptyHost() {
        val m = HelpReport.message("", "2.0", "fa", JSONObject(), JSONObject(), JSONObject())
        assertTrue(m.contains("آدرس سایت خالیه"))
    }

    /** Same order and same four methods as CALLS in kntu/doctor.py (that side: test_doctor.py). */
    @Test fun callListMatchesTheDoctor() {
        assertEquals(listOf("core_course_get_enrolled_courses_by_timeline_classification",
            "core_courseformat_get_state", "core_calendar_get_action_events_by_timesort",
            "message_popup_get_popup_notifications"), HelpReport.CALLS.map { it.first })
    }

    @Test fun telegramUrlPrefillsAndDecodes() {
        val url = HelpReport.telegramUrl("سلام")
        assertTrue(url.startsWith("tg://resolve?domain=AvestaAbd&text="))
        assertEquals("سلام", URLDecoder.decode(url.substringAfter("&text="), "UTF-8"))
    }

    /** Over the caps: the URL stays under MAX_URL and decodes (no sliced escape) to at most
     *  MAX_TEXT codepoints. */
    @Test fun telegramUrlStaysUnderTheLimits() {
        val url = HelpReport.telegramUrl("پ".repeat(5000))
        assertTrue(url.length <= HelpReport.MAX_URL)
        val decoded = URLDecoder.decode(url.substringAfter("&text="), "UTF-8")
        assertTrue(decoded.codePointCount(0, decoded.length) <= HelpReport.MAX_TEXT)
    }

    @Test fun textCutNeverSplitsASurrogatePair() {
        assertEquals("😀", HelpReport.capText("😀😀", 1))
        val cut = HelpReport.capText("ا".repeat(1000), HelpReport.MAX_TEXT)
        assertEquals(HelpReport.MAX_TEXT, cut.codePointCount(0, cut.length))
    }

    @Test fun urlIsNeverCutInsideAnEscape() {
        assertEquals("", HelpReport.capUrl("%20", 0))
        assertEquals("", HelpReport.capUrl("%20", 1))            // a lone % would dangle at the cut
        assertEquals("%20", HelpReport.capUrl("%20%20", 3))
        assertEquals("ab", HelpReport.capUrl("ab%20c", 4))
        assertEquals("abc", HelpReport.capUrl("abc%20", 3))
        assertEquals("abcdefgh", HelpReport.capUrl("abcdefgh", 10))
    }
}