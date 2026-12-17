package ir.vctracker.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

class ScheduleGuessTest {
    private fun page(rows: List<Triple<String, String, String>>) = "<table><tr><th>#</th><th>t</th><th>s</th><th>e</th><th>l</th></tr>" +
        rows.mapIndexed { i, (s, e, l) -> "<tr><th>${i + 1}</th><td>x</td><td>$s</td><td>$e</td><td>$l</td><td></td></tr>" }.joinToString("") + "</table>"

    @Test fun textSessionsFollowsTheSharedVectors() {   // tests/vectors/text_sessions.json, read by the Python suite too
        val cases = JSONObject(File("../../tests/vectors/text_sessions.json").readText()).getJSONArray("cases")
        var checked = 0
        for (i in 0 until cases.length()) {
            val case = cases.getJSONObject(i)
            val text = case.getString("text")
            val note = case.optString("note", text)
            val want = case.getJSONArray("want")
            val got = ScheduleGuess.textSessions(text)
            assertEquals(note, want.length(), got.size)
            for (j in 0 until want.length()) {
                val w = want.getJSONArray(j)
                val g = got[j]
                assertEquals("$note: day", w.getString(0), g.day)
                assertEquals("$note: start", w.getInt(1), g.start)
                assertEquals("$note: len", w.getInt(2), g.len)
            }
            checked++
        }
        assertEquals(true, checked > 0)
    }

    @Test fun electronics1() {   // real session list of Electronics 1 (Sat + Wed 10:30)
        val html = page(listOf(
            Triple("10:31 1405/6/28", "11:40 1405/6/28", "01:09:21"), Triple("10:31 1405/7/1", "11:55 1405/7/1", "01:24:09"),
            Triple("16:22 1405/7/30", "17:23 1405/7/30", "01:00:51"), Triple("20:13 1405/8/7", "21:22 1405/8/7", "01:09:10"),
            Triple("16:01 1405/8/22", "17:33 1405/8/22", "01:32:03"), Triple("10:33 1405/9/11", "11:45 1405/9/11", "01:12:54"),
            Triple("18:48 1405/9/14", "19:13 1405/9/14", "00:25:18"), Triple("10:40 1405/9/18", "11:57 1405/9/18", "01:16:45")))
        val g = ScheduleGuess.guess(ScheduleGuess.sessions(html))!!
        assertEquals("10:30", g.getString("start"))
        assertEquals("[\"Saturday\",\"Wednesday\"]", g.getJSONArray("days").toString())
        assertEquals(90, g.getInt("minutes"))
    }
}
