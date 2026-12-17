package ir.vctracker.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The saved-session part of Vc that can be judged without a network: the stored cookie string
 *  parses into pairs (base64 padding and junk entries included), and the cheap /my/ check only
 *  counts as a live session when the final URL is still signed in. The HTTP round trip itself
 *  mirrors _saved_session in kntu/vc.py, which the Python suite covers with a mocked session. */
class SavedSessionTest {
    private val vc = Vc("https://vc.example")

    @Test fun parseCookieString() {
        assertEquals(listOf("MoodleSession" to "abc", "MoodleSessionPref" to "1"),
            vc.parseCookies("MoodleSession=abc; MoodleSessionPref=1"))
    }

    @Test fun parseCookieKeepsBase64Padding() {
        assertEquals(listOf("token" to "a+b/c=="), vc.parseCookies("token=a+b/c=="))
    }

    @Test fun parseCookieSkipsJunk() {
        assertEquals(listOf("a" to "b"), vc.parseCookies("garbage; =novalue; ; a=b"))
        assertEquals(emptyList<Pair<String, String>>(), vc.parseCookies(""))
    }

    @Test fun loggedInGatesTheSavedSession() {
        assertTrue(vc.loggedIn("https://vc.example/my/"))                 // still signed in: cheap check passes
        assertFalse(vc.loggedIn("https://vc.example/login/index.php"))    // bounced to login: session dead
        assertFalse(vc.loggedIn("https://sso.example/dashboard"))         // different host: not ours
    }
}