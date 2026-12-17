package ir.vctracker.app

import java.io.File
import java.net.URLDecoder
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** HelpReport — the doctor's facts as a prefilled Telegram message. The wording lives in one
 *  place: tests/vectors/help_facts.json at the repo root (android/app's working directory
 *  reaches it as ../../tests/vectors/), which tests/test_help_facts.py reads for the doctor's
 *  side too, so the two implementations cannot drift. The doctor's own behavior is pinned by
 *  tests/test_doctor.py; this covers the message, the URL caps and the no-personal-data rule. */
class HelpReportTest {

    private val vectors = JSONObject(File("../../tests/vectors/help_facts.json").readText())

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

    /** The four calls in order with their args and labels — the same ones as CALLS and LABELS
     *  in kntu/doctor.py (that side: tests/test_help_facts.py). */
    @Test fun callsAndArgsFollowTheSharedVectors() {
        val calls = vectors.getJSONArray("calls")
        assertEquals(calls.length(), HelpReport.CALLS.size)
        for (i in 0 until calls.length()) {
            val c = calls.getJSONObject(i)
            val (method, args) = HelpReport.CALLS[i]
            assertEquals(c.getString("method"), method)
            val want = c.getJSONObject("args")
            assertEquals(want.length(), args.length())
            for (k in want.keys()) assertEquals("$method/$k", want.get(k), args.get(k))
        }
    }

    /** Every probe case: the message body — everything after the greeting and version lines —
     *  must be exactly the fa lines the vector expects, wording included. */
    @Test fun faMessagesFollowTheSharedVectors() {
        val cases = vectors.getJSONArray("cases")
        for (i in 0 until cases.length()) {
            val c = cases.getJSONObject(i)
            val counts = c.getJSONArray("counts")
            val fa = c.getJSONArray("fa")
            val want = (0 until fa.length()).map { fa.getString(it) }
            val got = HelpReport.message(c.getString("host"), "2.0", "fa",
                state(counts.getInt(0), counts.getInt(1), counts.getInt(2)), JSONObject(),
                c.getJSONObject("probe")).split("\n").drop(2)
            assertEquals(c.getString("name"), want, got)
        }
    }

    @Test fun english() {
        val m = HelpReport.message("vc.test.ac.ir", "2.0", "en", state(2, 1, 3), JSONObject(), fullProbe())
        assertTrue(m.contains("It is a Moodle site, version 4.1"))
        assertTrue(m.contains("Login: password"))
        assertTrue(m.contains("Course list ✓ (1 courses)"))
        assertTrue(m.contains("Calendar events ✗"))
        assertTrue(m.contains("In the app: 2 courses, 1 online class and 3 assignments"))
    }

    /** The English labels come from the same vector — fullProbe carries all four calls. */
    @Test fun englishLabelsFollowTheSharedVectors() {
        val m = HelpReport.message("vc.test.ac.ir", "2.0", "en", state(1, 0, 0), JSONObject(), fullProbe())
        val calls = vectors.getJSONArray("calls")
        for (i in 0 until calls.length())
            assertTrue(m, m.contains(calls.getJSONObject(i).getString("en")))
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