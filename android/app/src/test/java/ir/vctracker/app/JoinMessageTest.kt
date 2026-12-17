package ir.vctracker.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.json.JSONObject
import java.io.File

/** JoinMessage — the one calm sentence per failed-join kind and the exception -> kind mapping.
 *  Strings and cases are shared with the Python suite through tests/vectors/joinmsg.json at the
 *  repo root, which android/app's working directory reaches as ../../tests/vectors/, so the two
 *  implementations cannot drift. */
class JoinMessageTest {

    private val vectors = JSONObject(File("../../tests/vectors/joinmsg.json").readText())
    private val kinds: List<String> = (0 until vectors.getJSONArray("kinds").length()).map { vectors.getJSONArray("kinds").getString(it) }

    private fun texts(lang: String) = vectors.getJSONObject("messages").getJSONObject(lang)

    @Test fun messagesFollowTheSharedVectors() {
        for (lang in listOf("fa", "en"))
            for (kind in kinds)
                assertEquals(texts(lang).getString(kind), JoinMessage.message(kind, lang))
    }

    @Test fun defaultLanguageIsPersianAndUnknownFallsBackToEnglish() {
        assertEquals(texts("fa").getString("login"), JoinMessage.message("login"))
        assertEquals(texts("en").getString("login"), JoinMessage.message("login", "de"))
    }

    @Test fun unknownKindReadsAsThePageCatchAll() {
        assertEquals(texts("fa").getString("page"), JoinMessage.message("whatever", "fa"))
        assertEquals(texts("fa").getString("page"), JoinMessage.message("", "fa"))
    }

    @Test fun everyLineEndsWithTheWayOutThatAlwaysWorks() {
        for (kind in kinds) {
            assertTrue(texts("fa").getString(kind), texts("fa").getString(kind).contains("از خود سایت VC باز کن"))
            assertTrue(texts("en").getString(kind), texts("en").getString(kind).contains("open the class straight from your VC site"))
        }
    }

    @Test fun exceptionMappingFollowsTheSharedVectors() {
        val cases = vectors.getJSONArray("kind_of")
        for (i in 0 until cases.length()) {
            val c = cases.getJSONArray(i)
            assertEquals(c.getString(1), JoinMessage.kindOf(Exception(c.getString(0))))
        }
    }
}