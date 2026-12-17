package ir.vctracker.app

import org.json.JSONObject
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** needsDetail in Sync.kt — the assign_detail fetch skip, mirror of fetch_needed in kntu/vc.py:
 *  a page is only worth fetching when the status can still change. */
class SyncDetailSkipTest {
    private val now = 1_800_000_000L   // a real 2027 timestamp, so now - 31 days stays positive
    private fun prev(vararg kv: Pair<String, Any>) = JSONObject().apply { for ((k, v) in kv) put(k, v) }

    @Test fun neverSeenBefore() { assertTrue(Sync.needsDetail(null, 0, now)) }

    @Test fun gradedIsSkipped() {
        assertFalse(Sync.needsDetail(prev("grade" to "18", "submitted" to 0), now - 86400, now))
        assertFalse(Sync.needsDetail(prev("grade" to "18", "submitted" to true), now + 10 * 86400, now))
    }

    @Test fun submittedLongAgoIsSkipped() {
        assertFalse(Sync.needsDetail(prev("grade" to "", "submitted" to true), now - 31 * 86400, now))
    }

    @Test fun exactly30DaysIsStillFetched() {
        assertTrue(Sync.needsDetail(prev("submitted" to true), now - 30 * 86400, now))
    }

    @Test fun submittedRecentlyIsFetched() {
        assertTrue(Sync.needsDetail(prev("submitted" to true), now - 29 * 86400, now))
    }

    @Test fun dueInTheFutureIsFetched() {
        assertTrue(Sync.needsDetail(prev("submitted" to true), now + 10 * 86400, now))
    }

    @Test fun unsubmittedIsFetched() {
        assertTrue(Sync.needsDetail(prev("submitted" to 0), now - 60 * 86400, now))
    }

    @Test fun submittedWithoutDueIsFetched() {
        assertTrue(Sync.needsDetail(prev("submitted" to true), 0, now))
    }

    @Test fun openIsFetchedAtMostEvery3h() {
        assertFalse(Sync.needsDetail(prev("last_checked" to (now - 2 * 3600L)), now + 10 * 86400L, now))
    }

    @Test fun exactly3hIsFetched() {
        assertTrue(Sync.needsDetail(prev("last_checked" to (now - 3 * 3600L)), now + 10 * 86400L, now))
    }

    @Test fun dueWithin48hIsFetchedEverySync() {
        assertTrue(Sync.needsDetail(prev("last_checked" to (now - 60)), now + 3600, now))
        assertTrue(Sync.needsDetail(prev("last_checked" to (now - 60)), now + 48 * 3600L, now))   // the mark itself
    }

    @Test fun dueMoreThan48hAwayIsThrottled() {
        assertFalse(Sync.needsDetail(prev("last_checked" to (now - 60)), now + 48 * 3600L + 1, now))
    }

    @Test fun overdueUnsubmittedIsThrottled() {
        assertFalse(Sync.needsDetail(prev("submitted" to false, "last_checked" to (now - 60)), now - 86400L, now))
    }

    @Test fun noLastCheckedIsFetched() {
        assertTrue(Sync.needsDetail(prev("submitted" to false), now + 10 * 86400L, now))
    }
}