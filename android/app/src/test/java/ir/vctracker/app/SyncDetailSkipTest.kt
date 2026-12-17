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
}