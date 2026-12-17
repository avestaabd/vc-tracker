package ir.vctracker.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import org.jsoup.Jsoup

object Sync {
    @Volatile var running = false
    /** Progress of the running sync for the first-sync loading screen: {"pct","step","name","at"}. */
    @Volatile var progress = "{}"
    private fun prog(pct: Int, step: String, name: String = "") {
        progress = JSONObject().put("pct", pct).put("step", step).put("name", name).put("at", System.currentTimeMillis() / 1000).toString()
    }

    /** Clean up a VC course name: drop "[4051-12-…]" codes and use Persian ی/ک. */
    fun tidy(s: String) = s.replace(Regex("\\s*\\[[^\\]]*]"), "").replace('ي', 'ی').replace('ك', 'ک').trim()

    fun courseName(cfg: JSONObject, id: Int, full: String) =
        cfg.optJSONObject("course_names")?.optString(id.toString())?.takeIf { it.isNotBlank() } ?: tidy(full)

    /** True when an assignment's page must be re-fetched: never seen before, not already graded,
     *  not (submitted with the due date more than 30 days in the past), and — for an open one —
     *  not fetched within the last 3 hours unless the due date is within 48 h. One page per
     *  assignment per sync was the slowest step of a real sync. Mirror of fetch_needed in kntu/vc.py. */
    fun needsDetail(prev: JSONObject?, due: Long, now: Long): Boolean {
        if (prev == null) return true
        if (prev.optString("grade").isNotEmpty()) return false      // graded: the grade will not change on its own
        if (prev.optBoolean("submitted") && due > 0 && now - due > 30 * 86400) return false   // submitted long ago
        val last = prev.optLong("last_checked")
        val soon = due > now && due - now <= 48 * 3600              // due within the next 48 h: watch it closely
        return !(last > 0 && now - last < 3 * 3600 && !soon)
    }

    /** The previous sync's guess for this room when it is still worth keeping: an explicit
     *  (sure) schedule never changes, a guessed one only within 24 h — refetching the session
     *  log for every room on every sync was the slow part of the rooms step.
     *  Mirror of reuse_guess in kntu/vc.py. */
    fun reuseGuess(prevRoom: JSONObject?, now: Long): JSONObject? {
        if (prevRoom == null) return null
        val guess = prevRoom.optJSONObject("guess") ?: return null
        return if (guess.optBoolean("sure") || now - prevRoom.optLong("guess_at", 0) < 86400) guess else null
    }

    private val DETAIL_KEYS = listOf("submitted", "grade", "late_ok")   // what Vc.assignDetail returns

    /** Pull everything from VC. Returns (title, body) pairs worth a notification. */
    @Synchronized fun run(ctx: Context): List<Pair<String, String>> {
        running = true
        val st = Store.state(ctx)
        val cfg = Store.config(ctx)
        val lang = cfg.optString("lang")
        try {
            prog(3, "login")
            val vc = Session.get(ctx, fresh = true)
            prog(8, "courses")
            val now = System.currentTimeMillis() / 1000
            val news = mutableListOf<Pair<String, String>>()
            val old = st.optJSONObject("items") ?: JSONObject()
            val firstRun = !st.optBoolean("synced_once")
            val courses = vc.courses()
            val starts = courses.map { it.optLong("startdate") }.filter { it > 0 }   // 0 = no date: ignore it
            val dues = vc.dueTimes(if (starts.isNotEmpty()) starts.min() else now - 200 * 86400)
            val items = JSONObject()
            val names = JSONArray()
            for ((ci, c) in courses.withIndex()) {
                val cid = c.getInt("id")
                val cname = courseName(cfg, cid, c.optString("fullname"))
                prog(10 + 70 * ci / maxOf(courses.size, 1), "course", cname)
                names.put(JSONObject().put("course_id", cid).put("course", cname).put("full", tidy(c.optString("fullname"))))
                for (act in vc.activities(cid)) {
                    val cmid = act.getInt("cmid")
                    val prev = old.optJSONObject(cmid.toString())
                    act.put("course_id", cid).put("course", cname)
                    dues[cmid]?.let { act.put("due", it) }
                    if (act.optString("mod") == "assign") {
                        val due = if (act.has("due")) act.optLong("due") else prev?.optLong("due", 0) ?: 0
                        if (needsDetail(prev, due, now)) {   // skip the fetch when the status cannot have changed
                            val d = vc.assignDetail(cmid)
                            for (k in d.keys()) act.put(k, d.get(k))
                            act.put("last_checked", now)     // when its page was last fetched: the 3 h window
                            if (prev != null && d.optString("grade").isNotEmpty() && d.optString("grade") != prev.optString("grade"))
                                news.add((Notices.text("grade_posted", lang, mapOf<String, Any>("course" to cname)) to "${act.optString("name")}: ${d.optString("grade")}"))
                            if (prev != null && prev.optLong("due") > 0 && act.optLong("due") > 0 && prev.optLong("due") != act.optLong("due"))
                                news.add((Notices.text("deadline_changed", lang, mapOf<String, Any>("course" to cname)) to act.optString("name") + " → " + Jalali.format(act.optLong("due"), lang)))
                        } else {
                            for (k in DETAIL_KEYS) prev?.opt(k)?.let { v -> if (v !== JSONObject.NULL) act.put(k, v) }   // keep the last known state
                            prev?.opt("due")?.let { v -> if (v !== JSONObject.NULL && !act.has("due")) act.put("due", v) }
                        }
                    }
                    act.put("first_seen", prev?.optLong("first_seen") ?: now)
                    act.put("my_status", prev?.optString("my_status") ?: "")
                    act.put("note", prev?.optString("note") ?: "")
                    if (act.optBoolean("submitted") && act.optString("my_status") == "doing") act.put("my_status", "done")
                    if (prev == null && !firstRun) news.add((Notices.text("new_on_vc", lang, mapOf<String, Any>("course" to cname)) to act.optString("name")))
                    items.put(cmid.toString(), act)
                }
            }
            val rooms = JSONArray()
            prog(80, "classes")
            val prevRooms = st.optJSONArray("rooms")?.let { arr ->
                (0 until arr.length()).map { arr.getJSONObject(it) }.associateBy { it.optInt("cmid") }
            } ?: emptyMap()
            var badges: List<Triple<Int?, String, String>>? = null   // /my/ schedule badges, fetched once per sync if any room needs them
            for (r in vc.rooms) {
                val c = courses.firstOrNull { it.getInt("id") == r.getInt("course_id") }
                r.put("course", if (c != null) courseName(cfg, c.getInt("id"), c.optString("fullname")) else "")
                val prevRoom = prevRooms[r.optInt("cmid")]
                val kept = reuseGuess(prevRoom, now)   // explicit schedule or a fresh guess: do not refetch
                if (kept != null) {
                    r.put("guess", kept)
                    r.put("guess_at", prevRoom?.optLong("guess_at", now))   // keep the original computation time
                } else if (!r.has("guess")) try {   // weekly time: block guess -> linked schedule page -> room sessions -> the /my/ badge
                    val schedUrl = r.optString("schedule_url")
                    if (schedUrl.isNotEmpty()) {   // fetched only when the course page links one, once per room
                        val (sess, planned) = ScheduleGuess.tableSessions(vc.http.get(schedUrl).body)
                        val g = if (planned) ScheduleGuess.explicitGuess(sess) else ScheduleGuess.guess(sess)   // planned rows: as written; real sessions: noisy-log rounding
                        g?.let { r.put("guess", it).put("guess_at", now) }   // when the guess was computed: the 24 h window above
                    }
                    if (!r.has("guess") && r.optInt("cmid") > 0)   // link rooms have a negative cmid and no mod page
                        ScheduleGuess.guess(ScheduleGuess.sessions(vc.http.get("${vc.base}/mod/${r.optString("mod")}/view.php?id=${r.optInt("cmid")}").body))
                            ?.let { r.put("guess", it).put("guess_at", now) }
                    if (!r.has("guess") && (r.optString("mod") == "link" || r.optString("mod") == "adobevc")) {   // last resort: the /my/ badge
                        if (badges == null)
                            badges = try { Vc.dashboardBadges(Jsoup.parse(vc.http.get("${vc.base}/my/").body, vc.base)) }
                            catch (e: Exception) { emptyList() }   // failed: don't retry within this sync
                        Vc.badgeFor(badges!!, r.optInt("course_id"), r.optString("course"))?.let { text ->
                            ScheduleGuess.explicitGuess(ScheduleGuess.textSessions(text))?.let { r.put("guess", it).put("guess_at", now) }
                        }
                    }
                } catch (e: Exception) { }
                rooms.put(r)
            }
            val added = ScheduleGuess.fill(ctx, rooms)
            if (added.isNotEmpty()) news.add((Notices.text("classes_added", lang) to added.joinToString("، ") +
                Notices.text("classes_added_note", lang)))
            val notifs = JSONArray()
            prog(84, "notifs")
            try {
                for (n in vc.notifications()) notifs.put(JSONObject().put("subject", n.optString("subject"))
                    .put("ts", n.optLong("timecreated")).put("url", n.optString("contexturl")))
            } catch (e: Exception) { st.optJSONArray("notifs")?.let { for (i in 0 until it.length()) notifs.put(it.get(i)) } }
            st.put("notifs", notifs)
            prog(92, "calendar")
            try {
                val byId = HashMap<Int, String>(); for (i in 0 until names.length()) names.getJSONObject(i).let { byId[it.optInt("course_id")] = it.optString("course") }
                val ev = vc.calendarEvents(); for (i in 0 until ev.length()) ev.getJSONObject(i).let { it.put("course", byId[it.optInt("course_id")] ?: "") }
                st.put("vc_events", ev)
            } catch (e: Exception) { }
            st.put("items", items).put("rooms", rooms).put("courses", names).put("synced_once", true)
                .put("last_sync", now).put("error", "").put("offline", false)
            Store.saveState(ctx, st)
            try { GCal.push(ctx) } catch (e: Exception) { }
            if (cfg.optBoolean("profiles_refresh", true))     // ON by default
                Thread { try { Sites.refresh(ctx) } catch (e: Exception) { } }
                    .start()                                  // once-a-day remote site-profile refresh, in the background
            prog(100, "done")
            return news
        } catch (e: Exception) {
            // site unreachable (timeout or down): keep the last good data untouched, don't surface the
            // raw error — health_msg shows one calm line instead — and the next scheduled run retries.
            // Any other error is a real problem and is shown as usual.
            if (isOffline(e)) st.put("offline", true).put("error", "")
            else st.put("offline", false).put("error", e.message ?: e.toString())
            Store.saveState(ctx, st)
            throw e
        } finally {
            running = false
        }
    }

    /** True when an exception means the site could not be reached at all — a timeout, a dead or
     *  refused connection, a name that won't resolve. Vadana is often down at night; sync keeps the
     *  last good data then. Mirror of is_offline in kntu/vc.py. */
    fun isOffline(e: Exception): Boolean = e is java.io.IOException

    /** Deadline reminders: once at <= remind_hours and once at <= 3 h, for unsubmitted work.
     *  @Synchronized like run(): it reads and saves the whole state, so it must never overlap a
     *  sync — the same guarantee the desktop gives with its sync lock file. */
    @Synchronized fun reminders(ctx: Context): List<Pair<String, String>> {
        val st = Store.state(ctx); val cfg = Store.config(ctx)
        val lang = cfg.optString("lang")
        val hours = cfg.optInt("remind_hours", 24)
        if (hours <= 0) return emptyList()
        val warned = st.optJSONObject("warned") ?: JSONObject()
        val items = st.optJSONObject("items") ?: return emptyList()
        val now = System.currentTimeMillis() / 1000
        val out = mutableListOf<Pair<String, String>>()
        for (k in items.keys()) {
            val it = items.getJSONObject(k)
            if (it.optString("mod") != "assign" || it.optBoolean("submitted") || it.optString("my_status") in listOf("done", "ignore")) continue
            val left = it.optLong("due") - now
            if (left <= 0) continue
            // most urgent level first: the 3 h warning supersedes the early one, so an item that
            // first shows up inside the last 3 h is warned about once, not twice; an early warning
            // keeps the 3 h one available for later
            for ((tag, limit) in listOf("b" to 3 * 3600L, "a" to hours * 3600L)) {
                val key = "$tag:$k:${it.optLong("due")}"
                if (left <= limit && !warned.has(key)) {
                    warned.put(key, now)
                    if (tag == "b") warned.put("a:$k:${it.optLong("due")}", now)
                    val h = ((left + 1800) / 3600).coerceAtLeast(1)   // whole hours, at least one: «۰ ساعت مانده» helps nobody
                    out.add((Notices.text("reminder", lang, mapOf<String, Any>("course" to it.optString("course"), "hours" to h)) to
                        it.optString("name") + " · " + Jalali.format(it.optLong("due"), lang)))
                    break
                }
            }
        }
        st.put("warned", warned); Store.saveState(ctx, st)
        return out
    }
}
