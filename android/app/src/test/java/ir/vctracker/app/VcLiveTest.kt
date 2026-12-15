package ir.vctracker.app

import org.junit.Assume.assumeTrue
import org.junit.Test

/** Live check against a real VC. Runs only when VCT_SITE / VCT_USER / VCT_PW are set. */
class VcLiveTest {
    @Test fun loginAndSync() {
        val site = System.getenv("VCT_SITE"); val user = System.getenv("VCT_USER"); val pw = System.getenv("VCT_PW")
        assumeTrue(site != null && user != null && pw != null)
        val vc = Vc(site!!)
        vc.login(user!!, pw!!, "auto")
        println("LOGIN ok sesskey=${vc.sesskey.isNotEmpty()}")
        val courses = vc.courses()
        println("COURSES ${courses.size}: " + courses.joinToString(" | ") { Sync.tidy(it.optString("fullname")) })
        val dues = vc.dueTimes(courses.minOf { it.optLong("startdate") })
        var assigns = 0; var submitted = 0; var withDue = 0
        for (c in courses) for (a in vc.activities(c.getInt("id"))) {
            if (a.optString("mod") != "assign") continue
            assigns++
            val d = vc.assignDetail(a.getInt("cmid"))
            if (d.optBoolean("submitted")) submitted++
            val due = dues[a.getInt("cmid")] ?: a.optLong("due")
            if (due > 0) withDue++
        }
        println("ASSIGN $assigns submitted=$submitted with_due=$withDue rooms=${vc.rooms.size}")
        println("DATE " + Jalali.format(1797696000, "fa") + " | " + Jalali.parse("24 آذر 1405، 11:59 عصر"))
    }
}
