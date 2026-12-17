package ir.vctracker.app

import kotlin.math.abs

/** Which url a class opens at — the join path, as a pure function so it can be unit-tested
 *  (RoomJoinTest). Adobe Connect rooms get the join.php with the session key. Every other room
 *  that has a stored url uses it: Vadana-style link rooms and the adobevc join link found on the
 *  course page. adobevc without a stored url falls back to the local join page with the absolute
 *  course id (link rooms carry -course_id), and anything else opens the module's view page. */
object RoomJoin {
    fun url(base: String, sesskey: String, mod: String, cmid: Int, url: String): String = when {
        mod == "adobeconnect" -> "$base/mod/adobeconnect/join.php?id=$cmid&sesskey=$sesskey&groupid=0"
        url.isNotBlank() -> url                                   // generic rooms: the url the reader stored
        mod == "adobevc" -> "$base/local/adobevc/join.php?courseid=${abs(cmid)}"
        else -> "$base/mod/$mod/view.php?id=$cmid"
    }
}