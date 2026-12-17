package ir.vctracker.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Health.firstRun, mirror of health.first_run (tests/test_first_run.py). */
class FirstRunTest {
    private fun c(courses: Int, rooms: Int, assignments: Int) =
        JSONObject().put("courses", courses).put("rooms", rooms).put("assignments", assignments)

    @Test fun fullLine() = assertEquals("۶ درس، ۶ کلاس آنلاین و ۲۰ تکلیف پیدا شد", Health.firstRun(c(6, 6, 20), "fa"))
    @Test fun zeroPartsLeftOut() = assertEquals("۳ درس و ۴ تکلیف پیدا شد", Health.firstRun(c(3, 0, 4), "fa"))
    @Test fun noCourse() = assertNull(Health.firstRun(c(0, 2, 0), "fa"))
    @Test fun english() = assertEquals("Found 1 course, 2 online classes and 1 assignment", Health.firstRun(c(1, 2, 1), "en"))
}
