package ir.vctracker.app

import org.junit.Assert.assertEquals
import org.junit.Test

/** normalize in Sites.kt — mirror of normalize_site_url in kntu/sites.py and normSite in the UI:
 *  the VC address as a student typed it, cleaned up. */
class SitesNormalizeTest {

    private val cases = listOf(
        "vc.kntu.ac.ir" to "https://vc.kntu.ac.ir",                       // no scheme: https://
        "https://vc.kntu.ac.ir" to "https://vc.kntu.ac.ir",
        "http://lms2.iaun.ac.ir" to "http://lms2.iaun.ac.ir",             // an existing http stays http
        "  https://vc.kntu.ac.ir  " to "https://vc.kntu.ac.ir",           // surrounding whitespace
        "https://vc.kntu.ac.ir/" to "https://vc.kntu.ac.ir",              // trailing slashes
        "https://vc.kntu.ac.ir///" to "https://vc.kntu.ac.ir",
        "https://vc.kntu.ac.ir/login/index.php" to "https://vc.kntu.ac.ir",
        "https://vc.kntu.ac.ir/login/index.php?redirect=1" to "https://vc.kntu.ac.ir",   // query gone
        "https://vc.kntu.ac.ir/LOGIN/index.php" to "https://vc.kntu.ac.ir",               // case-insensitive
        "https://vc.kntu.ac.ir/login/" to "https://vc.kntu.ac.ir",
        "https://vc.kntu.ac.ir/my/" to "https://vc.kntu.ac.ir",
        "https://vc.kntu.ac.ir/my/courses.php?id=5" to "https://vc.kntu.ac.ir",
        "https://vc.kntu.ac.ir/my" to "https://vc.kntu.ac.ir",
        "https://vc.kntu.ac.ir/#top" to "https://vc.kntu.ac.ir",          // fragment gone
        "https://vadana01.ec.iau.ir/4051" to "https://vadana01.ec.iau.ir/4051",           // Vadana CODE kept
        "https://vadana01.ec.iau.ir/4051/login/index.php" to "https://vadana01.ec.iau.ir/4051",
        "https://vadana01.ec.iau.ir/4051/my/" to "https://vadana01.ec.iau.ir/4051",
        "https://vadana01.ec.iau.ir/4051/local/vadanalogin/" to "https://vadana01.ec.iau.ir/4051",   // cut at local
        "vadana22.ec.iau.ir/4051/local/vadanalogin/index.php" to "https://vadana22.ec.iau.ir/4051",
        "vadana22.ec.iau.ir/4051/course/view.php?id=5" to "https://vadana22.ec.iau.ir/4051",
        "https://lms.x.ac.ir/moodle/mod/assign/view.php?id=9" to "https://lms.x.ac.ir/moodle",       // /moodle kept
        "https://lms.x.ac.ir/moodle" to "https://lms.x.ac.ir/moodle",
        "https://lms.x.ac.ir/Moodle/MOD/assign/view.php" to "https://lms.x.ac.ir/Moodle",            // cut is case-insensitive
        "https://vc.kntu.ac.ir/my/courses.php" to "https://vc.kntu.ac.ir",
        "https://site.example:8443/my/" to "https://site.example:8443",   // port kept
        "" to "", ("   " to ""), ("https://" to "")                        // nothing usable
    )

    @Test fun normalize() {
        for ((given, want) in cases) assertEquals(given, want, Sites.normalize(given))
    }
}