package ir.vctracker.app

import android.Manifest
import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.content.pm.PackageManager
import android.provider.CalendarContract.Calendars
import android.provider.CalendarContract.Events
import android.provider.CalendarContract.Instances
import org.json.JSONArray
import org.json.JSONObject
import java.util.Calendar
import java.util.TimeZone

/**
 * Two-way link with the phone's calendars, which Android keeps in sync with Google Calendar.
 * Writes deadlines, exams and weekly classes into the calendar the student picks (config "gcal_calendar"),
 * and reads the student's other events so the in-app calendar shows them too. No Google login or API key:
 * the phone's own Google account does the syncing.
 */
object GCal {
    private const val TAG = "hamkelasi"           // stored in each event we write, so we never read our own events back

    fun canRead(ctx: Context) = ctx.checkSelfPermission(Manifest.permission.READ_CALENDAR) == PackageManager.PERMISSION_GRANTED
    fun canWrite(ctx: Context) = ctx.checkSelfPermission(Manifest.permission.WRITE_CALENDAR) == PackageManager.PERMISSION_GRANTED

    /** Calendars the student can write to, Google ones first. */
    fun calendars(ctx: Context): JSONArray {
        val out = JSONArray(); if (!canRead(ctx)) return out
        val rows = ArrayList<JSONObject>()
        ctx.contentResolver.query(Calendars.CONTENT_URI,
            arrayOf(Calendars._ID, Calendars.CALENDAR_DISPLAY_NAME, Calendars.ACCOUNT_NAME, Calendars.ACCOUNT_TYPE, Calendars.CALENDAR_COLOR, Calendars.CALENDAR_ACCESS_LEVEL),
            null, null, null)?.use { c ->
            while (c.moveToNext()) {
                if (c.getInt(5) < Calendars.CAL_ACCESS_CONTRIBUTOR) continue
                rows.add(JSONObject().put("id", c.getLong(0)).put("name", c.getString(1) ?: "").put("account", c.getString(2) ?: "")
                    .put("google", c.getString(3) == "com.google").put("color", String.format("#%06X", 0xFFFFFF and c.getInt(4))))
            }
        }
        rows.sortedByDescending { it.optBoolean("google") }.forEach { out.put(it) }
        return out
    }

    /** The student's own events, 30 days back to 90 days ahead, for the in-app calendar. */
    fun events(ctx: Context): JSONArray {
        val out = JSONArray()
        if (!canRead(ctx) || !Store.config(ctx).optBoolean("gcal_read", true)) return out
        val now = System.currentTimeMillis()
        val uri = Instances.CONTENT_URI.buildUpon().also { ContentUris.appendId(it, now - 30L * 86400000); ContentUris.appendId(it, now + 90L * 86400000) }.build()
        try {
            ctx.contentResolver.query(uri, arrayOf(Instances.TITLE, Instances.BEGIN, Instances.END, Instances.ALL_DAY, Instances.CALENDAR_DISPLAY_NAME,
                Instances.DISPLAY_COLOR, Instances.DESCRIPTION, Instances.VISIBLE), null, null, Instances.BEGIN)?.use { c ->
                while (c.moveToNext() && out.length() < 400) {
                    if (c.getInt(7) == 0 || (c.getString(6) ?: "").contains(TAG)) continue
                    out.put(JSONObject().put("title", c.getString(0) ?: "").put("start", c.getLong(1) / 1000).put("end", c.getLong(2) / 1000)
                        .put("allday", c.getInt(3) == 1).put("cal", c.getString(4) ?: "").put("color", String.format("#%06X", 0xFFFFFF and c.getInt(5))))
                }
            }
        } catch (e: Exception) { }
        return out
    }

    /** What the app wants in the student's calendar right now, keyed so repeat syncs update instead of duplicating. */
    private fun wanted(ctx: Context): Map<String, ContentValues> {
        val cfg = Store.config(ctx); val st = Store.state(ctx); val fa = cfg.optString("lang", "fa") == "fa"
        val now = System.currentTimeMillis() / 1000
        val out = LinkedHashMap<String, ContentValues>()
        fun ev(title: String, start: Long, mins: Int, desc: String) = ContentValues().apply {
            put(Events.TITLE, title); put(Events.DTSTART, start * 1000); put(Events.DTEND, (start + mins * 60) * 1000)
            put(Events.EVENT_TIMEZONE, TimeZone.getDefault().id); put(Events.DESCRIPTION, "$desc\n\n#$TAG"); put(Events.HAS_ALARM, 0)
        }
        val items = st.optJSONObject("items") ?: JSONObject()
        val quizzes = LinkedHashMap<String, Pair<JSONObject, Int>>()
        for (k in items.keys()) {
            val it = items.getJSONObject(k)
            if (it.optString("mod") == "assign") {
                val due = it.optLong("due")
                if (due < now - 86400 || it.optBoolean("submitted") || it.optString("my_status") in setOf("done", "ignore")) continue
                out["a$k"] = ev((if (fa) "مهلت: " else "Due: ") + it.optString("name") + " · " + it.optString("course"), due - 1800, 30, it.optString("url"))
            } else if (it.optString("mod") == "quiz") {
                val at = it.optLong("opens").takeIf { x -> x > 0 } ?: it.optLong("due")
                if (at < now - 3600) continue
                val base = it.optString("name").replace(Regex("\\s*[-–].*$"), "").replace(Regex("\\(.*?\\)"), "").trim().ifEmpty { it.optString("name") }
                val key = it.optString("course") + "|" + at + "|" + base
                quizzes[key] = (quizzes[key]?.first ?: JSONObject().put("t", base).put("c", it.optString("course")).put("at", at).put("url", it.optString("url"))) to ((quizzes[key]?.second ?: 0) + 1)
            }
        }
        for ((k, v) in quizzes) out["q" + k.hashCode()] = ev((if (fa) "امتحان: " else "Exam: ") + v.first.optString("t") + " · " + v.first.optString("c"), v.first.optLong("at"), 90, v.first.optString("url"))
        cfg.optJSONArray("exams")?.let { a -> for (i in 0 until a.length()) a.getJSONObject(i).let { e ->
            if (e.optLong("at") > now - 3600) out["x" + e.optLong("id")] = ev((if (fa) "امتحان: " else "Exam: ") + e.optString("title") + " · " + e.optString("course"), e.optLong("at"), 90, "") } }
        // weekly classes as one repeating event each, for the next 18 weeks
        val days = listOf("Saturday" to "SA", "Sunday" to "SU", "Monday" to "MO", "Tuesday" to "TU", "Wednesday" to "WE", "Thursday" to "TH", "Friday" to "FR")
        cfg.optJSONObject("classes")?.let { cls -> for (k in cls.keys()) { val c = cls.getJSONObject(k)
            val ds = c.optJSONArray("days") ?: continue; if (ds.length() == 0) continue
            val (h, m) = c.optString("start", "08:00").split(":").let { (it[0].toIntOrNull() ?: 8) to (it.getOrNull(1)?.toIntOrNull() ?: 0) }
            val by = (0 until ds.length()).mapNotNull { i -> days.firstOrNull { it.first == ds.getString(i) }?.second }
            if (by.isEmpty()) continue
            val cal = Calendar.getInstance().apply { set(Calendar.HOUR_OF_DAY, h); set(Calendar.MINUTE, m); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0) }
            val codes = listOf(Calendar.SATURDAY, Calendar.SUNDAY, Calendar.MONDAY, Calendar.TUESDAY, Calendar.WEDNESDAY, Calendar.THURSDAY, Calendar.FRIDAY)
            for (step in 0..7) { val dow = codes.indexOf(cal.get(Calendar.DAY_OF_WEEK)); if (days[dow].second in by && cal.timeInMillis > System.currentTimeMillis() - 3600000) break; cal.add(Calendar.DAY_OF_MONTH, 1) }
            val mins = c.optInt("minutes", 90)
            out["c$k"] = ContentValues().apply {
                put(Events.TITLE, (if (fa) "کلاس: " else "Class: ") + c.optString("name")); put(Events.DTSTART, cal.timeInMillis)
                put(Events.DURATION, "PT${mins}M"); put(Events.RRULE, "FREQ=WEEKLY;BYDAY=${by.joinToString(",")};COUNT=${18 * by.size}")
                put(Events.EVENT_TIMEZONE, TimeZone.getDefault().id); put(Events.DESCRIPTION, "#$TAG"); put(Events.HAS_ALARM, 0)
            }
        } }
        return out
    }

    /** Make the chosen calendar match what the app wants: insert new, update changed, delete gone. */
    @Synchronized fun push(ctx: Context): String {
        val cal = Store.config(ctx).optLong("gcal_calendar", 0)
        val prefs = ctx.getSharedPreferences("gcal", Context.MODE_PRIVATE)
        val map = JSONObject(prefs.getString("map", "{}") ?: "{}")
        if (cal <= 0 || !canWrite(ctx)) return "off"
        if (prefs.getLong("cal", 0) != cal) { clear(ctx, map); map.keys().asSequence().toList().forEach { map.remove(it) } }
        val want = wanted(ctx); val cr = ctx.contentResolver
        var n = 0
        for ((k, v) in want) {
            v.put(Events.CALENDAR_ID, cal)
            val sig = v.toString().hashCode().toString()
            val old = map.optJSONObject(k)
            try {
                if (old == null) {
                    val uri = cr.insert(Events.CONTENT_URI, v) ?: continue
                    map.put(k, JSONObject().put("id", ContentUris.parseId(uri)).put("sig", sig)); n++
                } else if (old.optString("sig") != sig) {
                    if (v.containsKey(Events.RRULE)) v.putNull(Events.DTEND) else { v.putNull(Events.DURATION); v.putNull(Events.RRULE) }
                    val rows = cr.update(ContentUris.withAppendedId(Events.CONTENT_URI, old.optLong("id")), v, null, null)
                    if (rows == 0) { val uri = cr.insert(Events.CONTENT_URI, v) ?: continue; old.put("id", ContentUris.parseId(uri)) }
                    old.put("sig", sig); n++
                }
            } catch (e: Exception) { }
        }
        for (k in map.keys().asSequence().toList()) if (k !in want) {
            try { cr.delete(ContentUris.withAppendedId(Events.CONTENT_URI, map.getJSONObject(k).optLong("id")), null, null) } catch (e: Exception) { }
            map.remove(k)
        }
        prefs.edit().putString("map", map.toString()).putLong("cal", cal).apply()
        return "ok:$n"
    }

    /** Remove everything the app wrote (when the student turns the link off or picks another calendar). */
    @Synchronized fun clear(ctx: Context, map0: JSONObject? = null) {
        val prefs = ctx.getSharedPreferences("gcal", Context.MODE_PRIVATE)
        val map = map0 ?: JSONObject(prefs.getString("map", "{}") ?: "{}")
        if (canWrite(ctx)) for (k in map.keys()) try {
            ctx.contentResolver.delete(ContentUris.withAppendedId(Events.CONTENT_URI, map.getJSONObject(k).optLong("id")), null, null)
        } catch (e: Exception) { }
        prefs.edit().putString("map", "{}").putLong("cal", 0).apply()
    }
}
