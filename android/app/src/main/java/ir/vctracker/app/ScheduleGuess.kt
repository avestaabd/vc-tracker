package ir.vctracker.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import org.jsoup.Jsoup
import java.util.Calendar

/** Weekly class time from the session list on a VC room page (same rules as kntu/schedule_guess.py). */
object ScheduleGuess {
    private val DAYS = listOf("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")  // Calendar order
    private val ROW = Regex("""(\d{1,2}):(\d{2})\s+(\d{4})/(\d{1,2})/(\d{1,2})""")
    private val LEN = Regex("""(\d{1,2}):(\d{2}):(\d{2})""")

    data class S(val day: String, val start: Int, val len: Int)

    fun sessions(html: String): List<S> {
        val out = mutableListOf<S>()
        for (tr in Jsoup.parse(html).select("table tr")) {
            val cells = tr.select("th,td").map { it.text().trim() }
            val m = cells.firstNotNullOfOrNull { ROW.matchEntire(it) } ?: continue
            val (hh, mm, jy, jm, jd) = m.destructured
            val (gy, gm, gd) = try { Jalali.toGregorian(jy.toInt(), jm.toInt(), jd.toInt()) } catch (e: Exception) { continue }
            val cal = Calendar.getInstance().apply { clear(); set(gy, gm - 1, gd) }
            val ln = cells.firstNotNullOfOrNull { LEN.matchEntire(it) }
            out.add(S(DAYS[cal.get(Calendar.DAY_OF_WEEK) - 1], hh.toInt() * 60 + mm.toInt(),
                ln?.let { it.groupValues[1].toInt() * 60 + it.groupValues[2].toInt() } ?: 0))
        }
        return out
    }

    // ------------------------------------------------- schedule_text (kntu/schedule_text.py)

    /** weekday name (ZWNJ/spaces removed) -> English */
    private val DAY_EN = linkedMapOf("شنبه" to "Saturday", "یکشنبه" to "Sunday", "دوشنبه" to "Monday",
        "سهشنبه" to "Tuesday", "چهارشنبه" to "Wednesday", "پنجشنبه" to "Thursday", "جمعه" to "Friday")
    private fun dayAlt(fa: String): String {
        val i = fa.indexOf("شنبه")
        return if (i in 1 until fa.length) Regex.escape(fa.substring(0, i)) + "[\\s\\u200c]?" + "شنبه" else Regex.escape(fa)
    }
    // never matches inside a longer name (شنبه within چهارشنبه etc.); Java's \w is ASCII-only, so \p{L}
    private val DAY_RE = Regex(DAY_EN.keys.sortedByDescending { it.length }.joinToString("|") { "(?<![\\p{L}\\p{Nd}])" + dayAlt(it) })
    private val RANGE_RE = Regex("""(\d{1,2})(?::(\d{2}))?\s*(?:تا|الی|to|-|–|—)\s*(\d{1,2})(?::(\d{2}))?""")
    private val TIME_FULL = Regex("""(\d{1,2}):(\d{2})""")
    private val JALALI_RE = Regex("""(\d{4})/(\d{1,2})/(\d{1,2})""")
    private val CANCEL_RE = Regex("لغو|عدم برگزاری")

    /** Persian/Arabic digits -> Latin, ZWNJ -> space (so سه‌شنبه and سه شنبه parse the same). */
    private fun norm(s: String?) = Jalali.latin(s ?: "").replace('\u200c', ' ')

    private fun hhmm(s: String?): Int? {
        val m = TIME_FULL.matchEntire((s ?: "").trim()) ?: return null
        val h = m.groupValues[1].toInt(); val mi = m.groupValues[2].toInt()
        return if (h <= 23 && mi <= 59) h * 60 + mi else null
    }

    /** a table cell's time: 14:45, or a bare hour (8 = 08:00) */
    private fun cellTime(s: String?): Int? {
        val t = norm(s).trim()
        return hhmm(t) ?: if (t.isNotEmpty() && t.all { it.isDigit() }) hhmm("$t:00") else null
    }

    /** [(weekday, start, length)] from free text: «چهارشنبه: از ساعت 14:45 تا 17:45», «شنبه ساعت ۸ تا ۱۰»,
     *  «شنبه و یکشنبه ۸ تا ۱۰». One range with several days puts them all on that time; one range per day
     *  pairs each with the day it follows. */
    fun textSessions(text: String): List<S> {
        val s = norm(text)
        val days = DAY_RE.findAll(s).mapNotNull { m -> DAY_EN[norm(m.value).replace(" ", "")]?.let { Pair(m.range.first, it) } }.toList()
        if (days.isEmpty()) return emptyList()
        val ranges = RANGE_RE.findAll(s).mapNotNull { m ->
            val g = m.groupValues
            val h1 = g[1].toInt(); val m1 = g[2].toIntOrNull() ?: 0
            val h2 = g[3].toInt(); val m2 = g[4].toIntOrNull() ?: 0
            if (h1 > 23 || h2 > 23 || m1 > 59 || m2 > 59) null else Triple(m.range.first, h1 * 60 + m1, h2 * 60 + m2)
        }.toList()
        if (ranges.isEmpty()) return emptyList()
        return if (ranges.size == 1) {
            val (_, start, end) = ranges[0]
            days.map { S(it.second, start, maxOf(30, end - start)) }
        } else {
            ranges.mapNotNull { (pos, start, end) -> days.lastOrNull { it.first <= pos }?.let { S(it.second, start, maxOf(30, end - start)) } }
        }
    }

    /** (sessions, planned) from a sessions table (روز/تاریخ/از ساعت/تا ساعت/وضعیت columns). Rows whose
     *  status says the class is cancelled («لغو», «عدم برگزاری») never count — unless every row is cancelled,
     *  in which case the planned rows are the schedule and planned is true (explicit time, no rounding);
     *  with real held sessions planned is false and guess() applies. */
    fun tableSessions(html: String): Pair<List<S>, Boolean> {
        var header: List<String>? = null
        val rows = mutableListOf<List<String>>()
        for (tr in Jsoup.parse(html).select("table tr")) {
            val cells = tr.select("th,td").map { it.text().trim() }
            if (cells.isEmpty()) continue
            if (header == null && cells.any { it.contains("روز") }) { header = cells; continue }
            rows.add(cells)
        }
        fun colOf(vararg names: String): Int? = header?.indexOfFirst { c -> names.any { c.contains(it) } }
        val dayCol = colOf("روز"); val startCol = colOf("از ساعت", "شروع"); val endCol = colOf("تا ساعت", "پایان")
        val statusCol = colOf("وضعیت", "نتیجه")
        fun cell(cells: List<String>, i: Int?) = i?.let { cells.getOrNull(it) } ?: ""
        val all = mutableListOf<S>(); val real = mutableListOf<S>()
        for (cells in rows) {
            var wd = DAY_EN[norm(cell(cells, dayCol)).replace(" ", "")]
            if (wd == null && dayCol == null) {   // no header: any cell holding a day name is the day
                wd = cells.firstNotNullOfOrNull { DAY_EN[norm(it).replace(" ", "")] }
            }
            if (wd == null) {   // no day value: a Jalali date column works too
                val m = cells.firstNotNullOfOrNull { JALALI_RE.find(norm(it)) }
                if (m != null) try {
                    val (gy, gm, gd) = Jalali.toGregorian(m.groupValues[1].toInt(), m.groupValues[2].toInt(), m.groupValues[3].toInt())
                    val cal = Calendar.getInstance().apply { clear(); set(gy, gm - 1, gd) }
                    wd = DAYS[cal.get(Calendar.DAY_OF_WEEK) - 1]
                } catch (e: Exception) { }
            }
            var start = cellTime(cell(cells, startCol)); var end = cellTime(cell(cells, endCol))
            if (start == null || end == null) {   // no usable columns: first two clock times in the row
                val times = cells.map { it.trim() }.filter { TIME_FULL.matchEntire(it) != null }
                if (times.size >= 2) { start = hhmm(times[0]); end = hhmm(times[1]) }
            }
            if (wd == null || start == null || end == null) continue
            val sess = S(wd, start, maxOf(30, end - start))
            all.add(sess)
            val status = if (statusCol != null) cell(cells, statusCol) else cells.joinToString(" ")
            if (!CANCEL_RE.containsMatchIn(norm(status))) real.add(sess)
        }
        return when {
            real.isNotEmpty() -> Pair(real, false)
            all.isNotEmpty() -> Pair(all, true)
            else -> Pair(emptyList(), false)
        }
    }

    /** explicit_guess in kntu/schedule_guess.py: {"days", "start", "minutes", "sure": true} or null —
     *  for schedules written explicitly (course-page blocks, dashboard badges, planned table rows):
     *  the exact time as written, no rounding. guess()'s half-hour slots exist only for noisy real
     *  session logs. Days are the ones sharing the first session's time, in the order written. */
    fun explicitGuess(s: List<S>): JSONObject? {
        if (s.isEmpty()) return null
        val (_, start, len) = s[0]
        val days = s.filter { it.start == start }.map { it.day }.distinct()
        return JSONObject().put("days", JSONArray(days)).put("start", "%02d:%02d".format(start / 60, start % 60))
            .put("minutes", len).put("sure", true)
    }

    /** Half-hour slot with the most sessions = class time; weekdays with a session in it = class days. */
    fun guess(s: List<S>): JSONObject? {
        if (s.isEmpty()) return null
        val slot = s.groupingBy { it.start / 30 * 30 }.eachCount()
        val best = slot.values.max()
        val start = slot.filter { it.value == best }.keys.min()
        val hits = s.filter { it.start / 30 * 30 == start }
        val week = listOf("Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
        val days = hits.map { it.day }.distinct().sortedBy { week.indexOf(it) }
        val lens = hits.map { it.len }.filter { it != 0 }.sorted()
        val med = if (lens.isEmpty()) 90 else lens[lens.size / 2]
        return JSONObject().put("days", JSONArray(days)).put("start", "%02d:%02d".format(start / 60, start % 60))
            .put("minutes", if (med <= 100) 90 else Math.round(med / 15.0).toInt() * 15).put("sure", hits.size >= 2)
    }

    /** Add a class for each room with a guess that the student hasn't set up or removed. Returns names added. */
    fun fill(ctx: Context, rooms: JSONArray): List<String> {
        val cfg = Store.config(ctx)
        val classes = cfg.optJSONObject("classes") ?: JSONObject()
        val have = classes.keys().asSequence().map { classes.getJSONObject(it).optInt("cmid") }.toSet()
        val gone = cfg.optJSONArray("classes_dismissed")?.let { a -> (0 until a.length()).map { a.optInt(it) }.toSet() } ?: emptySet()
        val added = mutableListOf<String>()
        for (i in 0 until rooms.length()) {
            val r = rooms.getJSONObject(i); val g = r.optJSONObject("guess") ?: continue
            val cmid = r.optInt("cmid")
            if (cmid in have || cmid in gone) continue
            val name = r.optString("course").ifBlank { r.optString("name") }
            val entry = JSONObject().put("name", name).put("cmid", cmid).put("mod", r.optString("mod"))
                .put("days", g.getJSONArray("days")).put("start", g.getString("start")).put("minutes", g.getInt("minutes"))
                .put("remind", true).put("auto", true)
            if (r.optString("url").isNotBlank()) entry.put("url", r.optString("url"))   // generic rooms are opened by their stored url
            classes.put("auto$cmid", entry)
            added.add(name)
        }
        if (added.isNotEmpty()) { cfg.put("classes", classes); Store.saveConfig(ctx, cfg); ClassAlarm.schedule(ctx) }
        return added
    }

    /** Student saved the class list: remember removed rooms, and their classes are no longer automatic. */
    fun onSaved(old: JSONObject?, new: JSONObject, cfg: JSONObject) {
        fun cmids(o: JSONObject?) = o?.keys()?.asSequence()?.map { o.getJSONObject(it).optInt("cmid") }?.filter { it > 0 }?.toSet() ?: emptySet()
        val gone = (cfg.optJSONArray("classes_dismissed")?.let { a -> (0 until a.length()).map { a.optInt(it) } } ?: emptyList()).toMutableSet()
        gone += cmids(old) - cmids(new); gone -= cmids(new)
        cfg.put("classes_dismissed", JSONArray(gone.sorted()))
        for (k in new.keys()) new.getJSONObject(k).remove("auto")
    }
}
