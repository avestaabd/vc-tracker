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
            classes.put("auto$cmid", JSONObject().put("name", name).put("cmid", cmid).put("mod", r.optString("mod"))
                .put("days", g.getJSONArray("days")).put("start", g.getString("start")).put("minutes", g.getInt("minutes"))
                .put("remind", true).put("auto", true))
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
