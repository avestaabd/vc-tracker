package ir.vctracker.app

import org.junit.Assert.assertEquals
import org.junit.Test

/** RoomJoin.url — which url a class opens at. A Vadana-style link room carries the stored url
 *  (absolute, on the VC host, so WebActivity keeps it in the in-app WebView with the login
 *  cookies); adobeconnect always gets the join.php with the session key; adobevc without a
 *  stored url falls back to the local join page (link rooms carry cmid = -course_id). */
class RoomJoinTest {

    private val base = "https://vadana22.ec.iau.ir/4051"

    @Test fun adobeconnect_always_gets_the_join_page_with_sesskey() {
        // even when a url is stored, adobeconnect needs the session key in the join url
        assertEquals("$base/mod/adobeconnect/join.php?id=7&sesskey=abc123&groupid=0",
            RoomJoin.url(base, "abc123", "adobeconnect", 7, "https://adobe.example.com/go"))
    }

    @Test fun link_room_opens_the_stored_url() {
        // Vadana-style link rooms: the reader stored an absolute url on the course page
        val stored = "$base/local/adobevc/join.php?courseid=88&token=x"
        assertEquals(stored, RoomJoin.url(base, "abc123", "link", -88, stored))
    }

    @Test fun link_room_without_a_url_falls_back_to_its_view_page() {
        assertEquals("$base/mod/link/view.php?id=5", RoomJoin.url(base, "abc123", "link", 5, ""))
    }

    @Test fun blank_url_is_treated_as_no_url() {
        assertEquals("$base/mod/url/view.php?id=5", RoomJoin.url(base, "abc123", "url", 5, "   "))
    }

    @Test fun adobevc_with_a_stored_url_opens_it() {
        // the Vadana adobevc room found on the course page always carries its join link
        val stored = "$base/local/adobevc/join.php?courseid=88"
        assertEquals(stored, RoomJoin.url(base, "abc123", "adobevc", -88, stored))
    }

    @Test fun adobevc_without_a_url_uses_the_local_join_page_with_the_positive_course_id() {
        // link rooms carry cmid = -course_id; the join page wants the plain course id
        assertEquals("$base/local/adobevc/join.php?courseid=88",
            RoomJoin.url(base, "abc123", "adobevc", -88, ""))
    }

    @Test fun any_other_module_opens_its_view_page() {
        assertEquals("$base/mod/bigbluebuttonbn/view.php?id=9",
            RoomJoin.url(base, "abc123", "bigbluebuttonbn", 9, ""))
    }
}