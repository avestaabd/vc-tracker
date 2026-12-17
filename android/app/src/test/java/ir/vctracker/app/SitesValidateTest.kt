package ir.vctracker.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** validate in Sites.kt — mirror of validate in kntu/sites.py: cleaned {key: profile}, or null
 *  when the content is not usable (not an object, a bad key, a field of the wrong type, an unknown
 *  field). username_hint is one of the accepted text fields. */
class SitesValidateTest {

    @Test fun validProfilesAreCleaned() {
        val clean = Sites.validate(JSONObject("""{"vc.kntu.ac.ir":{"notes":"stock moodle"},
            "x.ac.ir":{"room_url_re":"ourclass","room_texts":["پروژه"],
            "login_path":"/login/sso.php","schedule_selector":".sched","username_hint":"student number"}}"""))
        assertEquals("stock moodle", clean!!.getJSONObject("vc.kntu.ac.ir").optString("notes"))
        val x = clean.getJSONObject("x.ac.ir")
        assertEquals("ourclass", x.optString("room_url_re"))
        assertEquals("student number", x.optString("username_hint"))
    }

    @Test fun badFilesRejected() {
        for (bad in listOf<Any>(
                "text", 5,
                JSONObject("""{"k":[]}"""),
                JSONObject("""{"k":{"nope":1}}"""),
                JSONObject("""{"k":{"room_url_re":5}}"""),
                JSONObject("""{"k":{"room_texts":[1]}}"""),
                JSONObject("""{"k":{"username_hint":5}}"""),
                JSONObject("""{"k":{"username_hint":""}}"""),
                JSONObject("""{"":{"notes":"x"}}"""),
                JSONObject("""{"k":{"notes":"ok","extra":1}}"""))) {
            assertNull(bad.toString(), Sites.validate(bad))
        }
    }
}