package ir.vctracker.app

import org.json.JSONObject
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Test

/** reuseGuess in Sync.kt — the room-guess refetch skip, mirror of reuse_guess in kntu/vc.py:
 *  an explicit (sure) schedule never changes, a guessed one only within 24 h. */
class SyncReuseGuessTest {
    private val now = 1_000_000L

    private fun room(guess: Any?, guessAt: Long?): JSONObject {
        val o = JSONObject().put("guess_at", guessAt ?: JSONObject.NULL)
        if (guess != null) o.put("guess", guess)
        return o
    }

    @Test fun explicitSureGuessIsKeptForever() {
        val g = JSONObject().put("sure", true)
        assertSame(g, Sync.reuseGuess(room(g, 0), now + 100 * 86400))
    }

    @Test fun freshGuessIsKept() {
        val g = JSONObject().put("sure", false)
        assertSame(g, Sync.reuseGuess(room(g, now - 23 * 3600), now))
    }

    @Test fun exactly24hIsStale() {
        assertNull(Sync.reuseGuess(room(JSONObject().put("sure", false), now - 86400), now))
    }

    @Test fun staleGuessIsRefetched() {
        assertNull(Sync.reuseGuess(room(JSONObject().put("sure", false), now - 25 * 3600), now))
    }

    @Test fun nothingToReuse() {
        assertNull(Sync.reuseGuess(null, now))
        assertNull(Sync.reuseGuess(JSONObject(), now))
        assertNull(Sync.reuseGuess(room(null, now), now))
        assertNull(Sync.reuseGuess(room(JSONObject().put("sure", false), null), now))   // no guess_at: treated as 0
    }
}