package ir.vctracker.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** normalize in Sites.kt — mirror of normalize_site_url in kntu/sites.py and normSite in the UI:
 *  the VC address as a student typed it, cleaned up. The cases live in
 *  tests/vectors/normalize_site_url.json at the repo root, which the Python suite reads too, so
 *  the two implementations cannot drift. Gradle runs unit tests with the module dir (android/app)
 *  as the working directory, hence ../../tests/vectors/. */
class SitesNormalizeTest {

    @Test fun normalize() {
        val cases = JSONObject(File("../../tests/vectors/normalize_site_url.json").readText())
            .getJSONArray("cases")
        var checked = 0
        for (i in 0 until cases.length()) {
            val case = cases.getJSONObject(i)
            if (case.isNull("given")) continue     // Python-only case: normalize_site_url takes None
            val given = case.getString("given")
            assertEquals(case.optString("note", given), case.getString("want"), Sites.normalize(given))
            checked++
        }
        assertEquals("the vector file should carry cases", true, checked > 0)
    }
}