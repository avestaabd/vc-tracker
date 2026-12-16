package ir.vctracker.app

import org.json.JSONArray
import org.json.JSONObject
import org.jsoup.Jsoup
import org.jsoup.nodes.Element
import java.io.IOException
import java.net.URI
import java.net.URL

/** Moodle "VC" client: generic login (Moodle form or university SSO page) + scraping. Port of kntu/login.py and kntu/vc.py. */
class Vc(base0: String) {
    val base = base0.trimEnd('/')
    val http = Http()
    var sesskey = ""
    val rooms = mutableListOf<JSONObject>()

    private fun host(u: String) = try { URI(u).host ?: "" } catch (e: Exception) { "" }
    fun loggedIn(url: String) = host(url) == host(base) && (URI(url).path ?: "").lowercase().let { !it.contains("login") && !it.contains("/cas/") }   // also /local/vadanalogin/

    var way: String? = null      // which sign-in worked: "sso" or "moodle"

    /** Which ways in the site's login page offers. */
    fun probe(): JSONObject {
        val r = http.get("$base/login/index.php")
        val d = Jsoup.parse(r.body, r.url)
        val sso = d.selectFirst(SSO_SEL)
        return JSONObject().put("moodle", d.selectFirst("input[type=password]") != null).put("sso", sso != null)
            .put("sso_label", sso?.text()?.take(60) ?: "")
    }

    /** Logs in; a dropped connection is retried once and reported as "network: ..." rather than as a wrong password. */
    fun login(user: String, pw: String, mode: String, pref: String? = null) {
        for (attempt in 1..2) {
            try { loginOnce(user, pw, mode, pref); return }
            catch (e: IOException) {
                val m = e.message ?: ""
                if (m.startsWith("VC login failed") || m.startsWith("logged in but")) throw e
                if (attempt == 2) throw IOException("network: could not reach ${host(base)} (${e.javaClass.simpleName})")
                Thread.sleep(2000)
            }
        }
    }

    private fun loginOnce(user: String, pw: String, mode: String, pref: String?) {
        var r = http.get("$base/login/index.php")
        if (!loggedIn(r.url)) {
            val sso = Jsoup.parse(r.body, r.url).selectFirst(SSO_SEL)
            val order = when {
                mode == "moodle" || sso == null -> listOf("moodle")
                mode == "sso" -> listOf("sso")
                pref == "moodle" -> listOf("moodle", "sso")
                else -> listOf("sso", "moodle")
            }
            val tried = mutableListOf<String>()
            var ok = false
            for (way in order) {
                var r2: Http.Resp
                if (way == "sso") {
                    r2 = http.get(sso!!.absUrl("href"))
                    val form = Jsoup.parse(r2.body, r2.url).select("form").firstOrNull { it.selectFirst("input[type=password]") != null }
                    if (form == null) { tried.add("university-account page has no password form"); continue }
                    val (action, data) = fillForm(form, r2.url, user, pw)
                    r2 = autosubmit(http.postForm(action, data))
                } else {
                    val page = http.get("$base/login/index.php")
                    val token = Jsoup.parse(page.body).selectFirst("input[name=logintoken]")?.attr("value") ?: ""
                    r2 = http.postForm("$base/login/index.php", mapOf("username" to user, "password" to pw, "logintoken" to token))
                }
                if (loggedIn(r2.url)) { r = r2; ok = true; this.way = way; break }
                tried.add(if (way == "sso") "university account rejected the username/password" else "Moodle form rejected the username/password")
            }
            if (!ok) throw IOException("VC login failed: " + tried.joinToString("; "))
        }
        val html = if (r.body.contains("sesskey")) r.body else http.get("$base/my/").body
        sesskey = Regex("\"sesskey\":\"([^\"]+)\"").find(html)?.groupValues?.get(1) ?: throw IOException("logged in but no sesskey")
    }

    private fun fillForm(form: Element, pageUrl: String, user: String, pw: String): Pair<String, Map<String, String>> {
        val data = LinkedHashMap<String, String>()
        for (inp in form.select("input")) {
            val name = inp.attr("name"); if (name.isEmpty()) continue
            val t = inp.attr("type").ifEmpty { "text" }.lowercase()
            val known = name.lowercase() in USER_NAMES
            when {
                t == "password" -> data[name] = pw
                (t == "text" || t == "email") && (known || USER_NAMES.none { it in data }) -> data[name] = if (known || t == "email") user else inp.attr("value")
                t == "checkbox" -> {}
                t == "hidden" || t == "submit" || inp.hasAttr("value") -> data[name] = inp.attr("value")
            }
        }
        if (data.values.none { it == user }) {
            form.select("input").firstOrNull { it.attr("type").lowercase() in listOf("", "text", "email") && it.attr("name").isNotEmpty() }
                ?.let { data[it.attr("name")] = user }
        }
        val action = form.attr("action").let { if (it.isEmpty()) pageUrl else URL(URL(pageUrl), it).toString() }
        return action to data
    }

    /** Follow SAML-style pages that only hold hidden fields (off the VC host). */
    private fun autosubmit(r0: Http.Resp): Http.Resp {
        var r = r0
        repeat(3) {
            if (host(r.url) == host(base)) return r
            val form = Jsoup.parse(r.body, r.url).selectFirst("form") ?: return r
            if (form.selectFirst("input[type=password]") != null || form.selectFirst("input[type=hidden]") == null) return r
            r = http.postForm(form.absUrl("action").ifEmpty { r.url }, form.select("input[name]").associate { it.attr("name") to it.attr("value") })
        }
        return r
    }

    /** Moodle mobile-app key for the iPhone web app, asked for like the official Moodle app does. "token" or "token:private". */
    fun mobileKey(): String {
        val passport = java.util.UUID.randomUUID().toString().take(12)
        var url = "$base/admin/tool/mobile/launch.php?service=moodle_mobile_app&passport=$passport&urlscheme=hamkelasi"
        val re = Regex("hamkelasi://token=([A-Za-z0-9+/=]+)")
        repeat(8) {
            val (_, loc, body) = http.once(url)
            val m = re.find(loc) ?: re.find(body)
            if (m != null) {
                val parts = String(android.util.Base64.decode(m.groupValues[1], android.util.Base64.DEFAULT)).split(":::")
                return parts[1] + (if (parts.size > 2 && parts[2].isNotEmpty()) ":" + parts[2] else "")
            }
            if (loc.isNotEmpty()) { url = URL(URL(url), loc).toString(); return@repeat }
            val c = Regex("href=\"([^\"]*launch\\.php[^\"]*confirmed=1[^\"]*)\"").find(body)
                ?: throw IOException("VC did not give a mobile key (its mobile app may be switched off)")
            url = URL(URL(url), c.groupValues[1].replace("&amp;", "&")).toString()
        }
        throw IOException("VC did not give a mobile key")
    }

    fun ajax(method: String, args: JSONObject): Any {
        val body = JSONArray().put(JSONObject().put("index", 0).put("methodname", method).put("args", args)).toString()
        val r = http.postJson("$base/lib/ajax/service.php?sesskey=$sesskey&info=$method", body)
        val res = JSONArray(r.body).getJSONObject(0)
        if (res.optBoolean("error")) throw IOException("$method: " + (res.optJSONObject("exception")?.optString("errorcode") ?: "error"))
        return res.get("data")
    }

    /** Recent VC notifications (forum posts, grading, new activities). */
    fun notifications(): List<JSONObject> {
        val d = ajax("message_popup_get_popup_notifications",
            JSONObject().put("useridto", 0).put("newestfirst", true).put("limit", 30).put("offset", 0)) as JSONObject
        val a = d.optJSONArray("notifications") ?: return emptyList()
        return (0 until a.length()).map { a.getJSONObject(it) }
    }

    fun courses(): List<JSONObject> {
        val arr = (ajax("core_course_get_enrolled_courses_by_timeline_classification",
            JSONObject().put("classification", "all").put("limit", 0).put("offset", 0).put("sort", "fullname")) as JSONObject).getJSONArray("courses")
        val all = (0 until arr.length()).map { arr.getJSONObject(it) }
        val latest = all.maxOfOrNull { it.optLong("startdate") } ?: return emptyList()
        return all.filter { it.optLong("startdate") == latest }        // current semester only
    }

    fun activities(courseId: Int): List<JSONObject> {
        val doc = Jsoup.parse(http.get("$base/course/view.php?id=$courseId").body, base)
        val out = mutableListOf<JSONObject>()
        if (doc.selectFirst("a[href*=/local/adobevc/join.php]") != null)   // Azad (Vadana): class link on the course page
            rooms.add(JSONObject().put("course_id", courseId).put("cmid", -courseId).put("mod", "adobevc").put("name", "کلاس آنلاین")
                .apply { vadanaSchedule(doc)?.let { put("guess", it) } })
        for (li in doc.select("li.activity")) {
            val mod = li.classNames().firstOrNull { it.startsWith("modtype_") }?.substring(8) ?: continue
            if (mod == "label") continue
            val a = li.selectFirst(".activityname a, a.aalink")
            val inst = li.selectFirst(".instancename")
            inst?.select(".accesshide")?.remove()
            val name = (inst?.text() ?: a?.text() ?: "").trim()
            val cmid = li.attr("data-id").toIntOrNull()
                ?: a?.attr("href")?.let { Regex("id=(\\d+)").find(it)?.groupValues?.get(1)?.toInt() } ?: continue
            if (mod in ONLINE_MODS) {
                rooms.add(JSONObject().put("course_id", courseId).put("cmid", cmid).put("mod", mod).put("name", name)); continue
            }
            val (opens, due) = Jalali.activityDates(li.selectFirst("[data-region=activity-dates]")?.text() ?: "")
            out.add(JSONObject().put("cmid", cmid).put("mod", mod).put("name", name)
                .put("url", a?.absUrl("href")?.ifEmpty { null } ?: "$base/mod/$mod/view.php?id=$cmid")
                .put("opens", opens ?: 0).put("due", due ?: 0))
        }
        return out
    }

    /** Weekly time from Vadana's «برنامه کلاسی: چهارشنبه 14:45 الی 17:45» line. */
    private fun vadanaSchedule(doc: org.jsoup.nodes.Document): JSONObject? {
        val text = doc.select("p.vci-item").firstOrNull { it.text().contains("برنامه کلاسی") }?.text()?.replace('\u200c', ' ') ?: return null
        val names = mapOf("یکشنبه" to "Sunday", "دوشنبه" to "Monday", "سهشنبه" to "Tuesday", "چهارشنبه" to "Wednesday",
            "پنجشنبه" to "Thursday", "جمعه" to "Friday", "شنبه" to "Saturday")
        val slots = Regex("(یکشنبه|دوشنبه|سه ?شنبه|چهارشنبه|پنج ?شنبه|جمعه|شنبه)\\s*(\\d{1,2}):(\\d{2})\\s*(?:الی|تا|-)\\s*(\\d{1,2}):(\\d{2})")
            .findAll(text).map { m -> val g = m.groupValues
                Triple(g[1].replace(" ", ""), g[2].toInt() * 60 + g[3].toInt(), g[4].toInt() * 60 + g[5].toInt()) }.toList()
        if (slots.isEmpty()) return null
        val (_, start, end) = slots[0]
        val days = slots.filter { it.second == start }.mapNotNull { names[it.first] }.distinct()
        return JSONObject().put("days", JSONArray(days)).put("start", "%02d:%02d".format(start / 60, start % 60))
            .put("minutes", maxOf(30, end - start)).put("sure", true)
    }

    fun assignDetail(cmid: Int): JSONObject {
        val doc = Jsoup.parse(http.get("$base/mod/assign/view.php?id=$cmid").body, base)
        val rows = HashMap<String, String>()
        for (tr in doc.select(".submissionstatustable tr, .feedback tr")) {
            val th = tr.selectFirst("th"); val td = tr.selectFirst("td")
            if (th != null && td != null) rows[th.text().trim()] = td.text().trim()
        }
        val status = rows["وضعیت تحویل"] ?: rows["Submission status"] ?: ""
        val submitted = listOf("تحویل داده شده", "Submitted", "submitted for grading").any { it in status }
        val buttons = doc.select("#region-main .btn, #region-main input[type=submit]").joinToString(" ") { it.text() + " " + it.attr("value") }
        val lateOk = listOf("تحویل تکلیف", "ویرایش", "Add submission", "Edit submission").any { it in buttons }
        return JSONObject().put("submitted", submitted)
            .put("grade", rows["نمره"] ?: rows["Grade"] ?: "")
            .put("late_ok", lateOk && !submitted)
    }

    /** Every VC calendar event from last month to a few months ahead. Moodle reads year/month in the
     *  user's calendar type (Jalali on most Iranian sites), so Jalali is tried first. */
    fun calendarEvents(back: Int = 1, ahead: Int = 3): JSONArray {
        val now = System.currentTimeMillis() / 1000
        val c = java.util.Calendar.getInstance()
        val (jy, jm, _) = Jalali.fromGregorian(c.get(java.util.Calendar.YEAR), c.get(java.util.Calendar.MONTH) + 1, c.get(java.util.Calendar.DAY_OF_MONTH))
        fun month(y: Int, m: Int): Pair<List<JSONObject>, List<JSONObject>> {
            val r = ajax("core_calendar_get_calendar_monthly_view", JSONObject().put("year", y).put("month", m).put("courseid", 1)
                .put("categoryid", 0).put("includenavigation", false).put("mini", true).put("day", 1)) as JSONObject
            val days = ArrayList<JSONObject>(); val evs = ArrayList<JSONObject>()
            val weeks = r.getJSONArray("weeks")
            for (i in 0 until weeks.length()) { val ds = weeks.getJSONObject(i).getJSONArray("days")
                for (j in 0 until ds.length()) { val d = ds.getJSONObject(j); days.add(d)
                    d.optJSONArray("events")?.let { for (k in 0 until it.length()) evs.add(it.getJSONObject(k)) } } }
            return days to evs
        }
        var start: Pair<Int, Int>? = null
        for ((y, m) in listOf(jy to jm, c.get(java.util.Calendar.YEAR) to c.get(java.util.Calendar.MONTH) + 1)) {
            val days = try { month(y, m).first } catch (e: Exception) { emptyList() }
            if (days.isNotEmpty() && days.first().optLong("timestamp") - 40 * 86400 < now && now < days.last().optLong("timestamp") + 40 * 86400) { start = y to m; break }
        }
        val out = LinkedHashMap<Int, JSONObject>()
        val s0 = start ?: return JSONArray()
        for (k in -back..ahead) {
            var y = s0.first; var m = s0.second + k
            while (m < 1) { y--; m += 12 }; while (m > 12) { y++; m -= 12 }
            val evs = try { month(y, m).second } catch (e: Exception) { continue }
            for (e in evs) {
                val cm = Regex("[?&]id=(\\d+)").find(e.optString("url"))?.groupValues?.get(1)?.toIntOrNull()
                out[e.optInt("id")] = JSONObject().put("id", e.optInt("id")).put("name", e.optString("name")).put("type", e.optString("eventtype"))
                    .put("mod", e.optString("modulename")).put("start", e.optLong("timestart")).put("dur", e.optLong("timeduration"))
                    .put("course_id", e.optJSONObject("course")?.optInt("id") ?: 0).put("url", e.optString("url")).put("cmid", cm ?: 0)
            }
        }
        return JSONArray(out.values.sortedBy { it.optLong("start") })
    }

    fun dueTimes(since: Long): Map<Int, Long> {
        val ev = (ajax("core_calendar_get_action_events_by_timesort",
            JSONObject().put("timesortfrom", since).put("limitnum", 50)) as JSONObject).getJSONArray("events")
        val out = HashMap<Int, Long>()
        for (i in 0 until ev.length()) {
            val e = ev.getJSONObject(i)
            Regex("id=(\\d+)").find(e.optString("url"))?.let { out[it.groupValues[1].toInt()] = e.optLong("timesort") }
        }
        return out
    }

    companion object {
        const val SSO_SEL = "a[href*=auth/oauth2/login.php], a[href*=auth/cas], a[href*=auth/shibboleth], a[href*=auth/saml2]"
        val USER_NAMES = listOf("username", "user", "email", "login", "j_username", "uname", "userid")
        val ONLINE_MODS = setOf("adobeconnect", "bigbluebuttonbn", "skyroom", "zoom", "jitsi", "webinar")
    }
}
