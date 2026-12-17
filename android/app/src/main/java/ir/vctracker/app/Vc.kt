package ir.vctracker.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import org.jsoup.Jsoup
import org.jsoup.nodes.Element
import java.io.File
import java.io.IOException
import java.net.URI
import java.net.URL
import kotlin.math.abs

/** Moodle "VC" client: generic login (Moodle form or university SSO page) + scraping. Port of kntu/login.py and kntu/vc.py. */
class Vc(base0: String, private val ctx: Context? = null) {
    val base = base0.trimEnd('/')
    val http = Http()
    var sesskey = ""
    val rooms = mutableListOf<JSONObject>()

    /** sites.json overrides for this site (room_url_re, room_texts, schedule_selector, login_path);
     *  empty when no context was given or nothing matches — the built-ins apply. */
    val profile: JSONObject by lazy { ctx?.let { Sites.profileFor(it, host(base)) } ?: JSONObject() }

    private fun host(u: String) = try { URI(u).host ?: "" } catch (e: Exception) { "" }
    fun loggedIn(url: String) = host(url) == host(base) && (URI(url).path ?: "").lowercase().let { !it.contains("login") && !it.contains("/cas/") }   // also /local/vadanalogin/

    var way: String? = null      // which sign-in worked: "sso" or "moodle"

    /** The site's login page: the sites.json profile's login_path when it has one, else Moodle's default. */
    private fun loginPath() = profile.optString("login_path").ifEmpty { "/login/index.php" }

    /** Which ways in the site's login page offers, and whether the address looks like a Moodle VC
     *  at all — mirror of login.probe in kntu/login.py: a form or SSO button on the login page,
     *  or Moodle's M.cfg on that page or the home page. "version" is the doctor's VERSION_RE hit
     *  on the same pages ("" when no page says). */
    fun probe(timeoutMs: Int = 0): JSONObject {
        val r = http.get("$base${loginPath()}", timeoutMs)
        val d = Jsoup.parse(r.body, r.url)
        val sso = d.selectFirst(SSO_SEL)
        val hasPw = d.selectFirst("input[type=password], input[name=password]") != null
        var looks = hasPw || sso != null || r.body.contains("M.cfg")
        var version = VERSION_RE.find(r.body)?.groupValues?.get(1) ?: ""
        if (!looks) {
            try {
                val home = http.get(base, timeoutMs).body   // the home page may still be Moodle
                looks = home.contains("M.cfg")
                if (version.isEmpty()) version = VERSION_RE.find(home)?.groupValues?.get(1) ?: ""
            } catch (e: Exception) { }
        }
        return JSONObject().put("moodle", hasPw).put("sso", sso != null).put("moodle_site", looks)
            .put("sso_label", sso?.text()?.take(60) ?: "").put("version", version)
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

    /** Try the saved sign-in cookies first — one cheap authenticated request instead of the full
     *  SSO login flow, which took 5-6 s of every sync. Mirror of _saved_session in kntu/vc.py.
     *  Cookie values stay in the app's private storage and are never printed or logged. */
    fun trySavedSession(ctx: Context, timeoutMs: Int = 0): Boolean {
        val d = try { JSONObject(File(ctx.filesDir, "vc_session.json").readText()) }
        catch (e: Exception) { return false }
        if (d.optString("base") != base || d.optString("cookies").isEmpty()) return false
        for ((name, value) in parseCookies(d.optString("cookies")))
            http.cookies.cookieStore.add(URI(base), java.net.HttpCookie(name, value).apply { path = "/"; version = 0 })
        val r = try { http.get("$base/my/", timeoutMs) } catch (e: Exception) { return false }
        if (!loggedIn(r.url)) return false               // bounced to a login page: the session died
        Regex("\"sesskey\":\"([^\"]+)\"").find(r.body)?.let { sesskey = it.groupValues[1] }   // none: carried on without one, like the browser sign-in
        return true
    }

    /** Remember this session's cookies so the next sync can try them before the full login flow.
     *  Mirror of save_session_cookies in kntu/login.py. */
    fun saveSession(ctx: Context) {
        val raw = http.cookies.get(URI("$base/my/"), emptyMap())["Cookie"]?.joinToString("; ") ?: return
        try {
            File(ctx.filesDir, "vc_session.json")
                .writeText(JSONObject().put("base", base).put("at", System.currentTimeMillis() / 1000).put("cookies", raw).toString())
        } catch (e: Exception) { }   // never fatal: the next sync just does the full login again
    }

    /** Parse a stored cookie string ("name=value; name2=value2") into pairs; junk entries skipped. */
    fun parseCookies(raw: String): List<Pair<String, String>> =
        raw.split(";").map { it.trim() }
            .filter { it.contains('=') && it.substringBefore('=').isNotEmpty() }
            .map { it.substringBefore('=') to it.substringAfter('=') }

    private fun loginOnce(user: String, pw: String, mode: String, pref: String?) {
        val lp = loginPath()
        var r = http.get("$base$lp")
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
                    val form = passwordForm(r2.body, r2.url)
                    if (form == null) { tried.add("university-account page has no password form"); continue }
                    val (action, data) = fillForm(form, r2.url, user, pw)
                    r2 = autosubmit(http.postForm(action, data))
                } else {
                    r2 = moodleFormLogin(lp, user, pw)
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

    /** The form that really holds the password box; a custom login page may have other forms first. */
    private fun passwordForm(body: String, pageUrl: String): Element? =
        Jsoup.parse(body, pageUrl).select("form").firstOrNull { f ->
            f.select("input").any { (it.attr("type").ifEmpty { "text" }).lowercase() == "password" }
        }

    /** Submit the credentials the way the page itself does: wherever the login URL landed, fill the
     *  form that holds the password box (username by the usual names, every hidden field like
     *  logintoken kept) and post to that form's own action. Port of _moodle_form_login in kntu/login.py. */
    private fun moodleFormLogin(loginPath: String, user: String, pw: String): Http.Resp {
        val page = http.get("$base$loginPath")
        val form = passwordForm(page.body, page.url) ?: return run {
            val token = Jsoup.parse(page.body, page.url).selectFirst("input[name=logintoken]")?.attr("value") ?: ""
            http.postForm("$base$loginPath", linkedMapOf("username" to user, "password" to pw, "logintoken" to token))
        }
        val (action, data) = fillForm(form, page.url, user, pw)
        return http.postForm(action, data)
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

    fun ajax(method: String, args: JSONObject, timeoutMs: Int = 0): Any {
        val body = JSONArray().put(JSONObject().put("index", 0).put("methodname", method).put("args", args)).toString()
        val r = http.postJson("$base/lib/ajax/service.php?sesskey=$sesskey&info=$method", body, timeoutMs)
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

    /** Current-semester courses: timeline API first, /my/ links as fallback, deduped by id.
     *  Port of VC.courses in kntu/vc.py. */
    fun courses(): List<JSONObject> {
        var cs = mutableListOf<JSONObject>()
        try {
            val arr = (ajax("core_course_get_enrolled_courses_by_timeline_classification",
                JSONObject().put("classification", "all").put("limit", 0).put("offset", 0).put("sort", "fullname")) as JSONObject).getJSONArray("courses")
            val all = (0 until arr.length()).map { arr.getJSONObject(it) }
            cs = pickCurrentCourses(all).toMutableList()
        } catch (e: Exception) {
            cs = mutableListOf()
        }
        if (cs.isEmpty()) cs = coursesFromMy().toMutableList()
        val seen = HashSet<Long>(); val out = mutableListOf<JSONObject>()
        for (c in cs) if (seen.add(c.optLong("id"))) out.add(c)
        return out
    }

    private fun coursesFromMy(): List<JSONObject> {
        for (path in listOf("/my/", "/my/courses.php")) {
            val r = try { http.get("$base$path") } catch (e: Exception) { continue }
            val cs = coursesFromMyHtml(r.body)
            if (cs.isNotEmpty()) return cs
        }
        return emptyList()
    }

    /** abs_url in kntu/vc.py: room/activity urls are stored absolute; resolve the rest against the site. */
    fun absUrl(href: String): String =
        if (href.startsWith("http://", ignoreCase = true) || href.startsWith("https://", ignoreCase = true)) href
        else base + (if (href.startsWith("/") || href.startsWith("//")) href else "/$href")

    /** room_rules in kntu/vc.py: ROOM_URL_RE plus the profile's extra room_url_re pattern. */
    private fun roomUrlRe(): Regex {
        val extra = profile.optString("room_url_re")
        return if (extra.isEmpty()) ROOM_URL_RE
        else Regex("(${ROOM_URL_RE.pattern})|(${extra})", RegexOption.IGNORE_CASE)
    }

    /** ROOM_TEXTS_FA plus the profile's extra room_texts (matched against the link text as written). */
    private fun roomTextsFa(): List<String> {
        val arr = profile.optJSONArray("room_texts") ?: return ROOM_TEXTS_FA
        return ROOM_TEXTS_FA + (0 until arr.length()).map { arr.getString(it) }
    }

    /** link_rooms in kntu/vc.py: online-class links on a course page that are not VC modules.
     *  Rooms keyed cmid -courseId; the caller keeps only the first one. */
    fun linkRooms(doc: org.jsoup.nodes.Document, courseId: Int): List<JSONObject> {
        val urlRe = roomUrlRe()
        val textsFa = roomTextsFa()
        val out = mutableListOf<JSONObject>()
        for (a in doc.select("a[href]")) {
            val href = a.attr("href")
            if (href.isEmpty()) continue
            val text = a.text().trim()
            val strong = textsFa.any { text.contains(it) } || ROOM_TEXTS_EN.any { text.lowercase().contains(it) }
            val path = href.substringBefore('?').substringBefore('#')
            val hit = urlRe.containsMatchIn(href) || strong
                || (ROOM_JOIN_RE.containsMatchIn(href) && ROOM_CLASSISH_RE.containsMatchIn(path))
            if (!hit || ROOM_NEVER_RE.containsMatchIn(href)) continue
            out.add(JSONObject().put("course_id", courseId).put("cmid", -courseId).put("mod", "link")
                .put("name", text.ifEmpty { "کلاس آنلاین" }).put("url", absUrl(href)))
        }
        return out
    }

    /** Activities from the courseformat state API, with opens/due merged from the course page
     *  (fetched once per call for dates and the Vadana adobevc link); the HTML scraper is the fallback.
     *  Port of VC.activities in kntu/vc.py. */
    fun activities(courseId: Int): List<JSONObject> {
        var acts: List<JSONObject>? = null
        try {
            // the API can answer with the state as a JSON string, not an object
            acts = stateActivities(courseId, ajax("core_courseformat_get_state", JSONObject().put("courseid", courseId))
                .let { if (it is String) JSONObject(it) else it as JSONObject })
        } catch (e: Exception) {
            acts = null
        }
        if (acts != null) {
            val doc = try { Jsoup.parse(http.get("$base/course/view.php?id=$courseId").body, base) } catch (e: Exception) { null }
            if (doc != null) {
                val (schedGuess, schedUrl) = pageSchedule(doc)
                val join = doc.selectFirst("a[href*=/local/adobevc/join.php]")   // Azad (Vadana): class link on the course page
                if (join != null)
                    rooms.add(JSONObject().put("course_id", courseId).put("cmid", -courseId).put("mod", "adobevc").put("name", "کلاس آنلاین")
                        .put("url", absUrl(join.attr("href"))))
                else
                    linkRooms(doc, courseId).firstOrNull()?.let { rooms.add(it) }   // other link rooms: keep the first
                for (r in rooms) if (r.optInt("course_id") == courseId) {   // the course page's own schedule wins over the room's session list
                    if (schedGuess != null && !r.has("guess")) r.put("guess", schedGuess)
                    if (schedUrl != null && !r.has("schedule_url")) r.put("schedule_url", schedUrl)
                }
                mergeActivityDates(doc, acts)
            }
            return acts
        }
        return activitiesHtml(courseId)
    }

    /** state_activities in kntu/vc.py: ONLINE_MODS cms become rooms, the rest become activity dicts. */
    private fun stateActivities(courseId: Int, state: JSONObject): List<JSONObject> {
        val acts = mutableListOf<JSONObject>()
        val arr = state.optJSONArray("cm") ?: return acts
        for (i in 0 until arr.length()) {
            val c = arr.optJSONObject(i) ?: continue
            val mod = c.optString("module")
            if (mod == "label" || mod.isEmpty()) continue
            if (!c.optBoolean("uservisible", true)) continue
            val cmid = c.optLong("id", 0L)
            if (cmid <= 0L) continue
            val name = c.optString("name").trim()
            if (mod in ONLINE_MODS) {
                rooms.add(JSONObject().put("course_id", courseId).put("cmid", cmid).put("mod", mod).put("name", name)
                    .put("url", c.optString("url")))
                continue
            }
            acts.add(JSONObject().put("cmid", cmid).put("mod", mod).put("name", name)
                .put("url", c.optString("url")).put("opens", 0).put("due", 0))
        }
        return acts
    }

    /** merge_activity_dates in kntu/vc.py: fill opens/due from the activity-dates blocks by data-id
     *  (else the li's id="module-N"); older 3.x pages write class="activity-dates" without data-region. */
    private fun mergeActivityDates(doc: org.jsoup.nodes.Document, acts: List<JSONObject>) {
        val dates = HashMap<String, Pair<Long, Long>>()
        for (li in doc.select("li.activity")) {
            val block = li.selectFirst("[data-region=activity-dates], .activity-dates") ?: continue
            val cid = li.attr("data-id").ifEmpty { Regex("module-(\\d+)").find(li.attr("id"))?.groupValues?.get(1).orEmpty() }
            if (cid.isNotEmpty()) {
                val (o, du) = Jalali.activityDates(block.text())
                dates[cid] = Pair(o ?: 0L, du ?: 0L)
            }
        }
        for (a in acts) {
            dates[a.optLong("cmid").toString()]?.let { a.put("opens", it.first).put("due", it.second) }
        }
    }

    private fun activitiesHtml(courseId: Int): List<JSONObject> {
        val doc = Jsoup.parse(http.get("$base/course/view.php?id=$courseId").body, base)
        val out = mutableListOf<JSONObject>()
        val (schedGuess, schedUrl) = pageSchedule(doc)
        val join = doc.selectFirst("a[href*=/local/adobevc/join.php]")   // Azad (Vadana): class link on the course page
        if (join != null)
            rooms.add(JSONObject().put("course_id", courseId).put("cmid", -courseId).put("mod", "adobevc").put("name", "کلاس آنلاین")
                .put("url", absUrl(join.attr("href"))))
        else
            linkRooms(doc, courseId).firstOrNull()?.let { rooms.add(it) }   // other link rooms: keep the first
        for (li in doc.select("li.activity")) {
            val mod = li.classNames().firstOrNull { it.startsWith("modtype_") }?.substring(8) ?: continue
            if (mod == "label") continue
            // whichever markup generation the site writes: .activityname a (4.x), a.aalink (3.x/4.x),
            // .activityinstance a or its hyphenated spelling (3.x themes), or — older themes with no
            // wrapper at all — the li's first link that is not a screen-reader skip link
            val a = li.selectFirst(".activityname a") ?: li.selectFirst("a.aalink")
                ?: li.selectFirst(".activityinstance a") ?: li.selectFirst(".activity-instance a")
                ?: li.select("a[href]").firstOrNull { it.closest(".accesshide") == null }
            val inst = li.selectFirst(".instancename")
            inst?.select(".accesshide")?.remove()
            val name = inst?.text().orEmpty().trim().ifEmpty { (a?.text() ?: "").trim() }
            // data-id first, then the li's own id="module-N", then the ?id= in the href (an external
            // url module's href carries no id); skipped when nothing identifies the module
            val cmid = li.attr("data-id").toIntOrNull()
                ?: Regex("module-(\\d+)").find(li.attr("id"))?.groupValues?.get(1)?.toIntOrNull()
                ?: a?.attr("href")?.let { Regex("[?&]id=(\\d+)").find(it)?.groupValues?.get(1)?.toIntOrNull() }
                ?: continue
            if (mod in ONLINE_MODS) {
                rooms.add(JSONObject().put("course_id", courseId).put("cmid", cmid).put("mod", mod).put("name", name)
                    .put("url", a?.absUrl("href")?.ifEmpty { null } ?: "$base/mod/$mod/view.php?id=$cmid"))
                continue
            }
            val (opens, due) = Jalali.activityDates(li.selectFirst("[data-region=activity-dates], .activity-dates")?.text() ?: "")
            out.add(JSONObject().put("cmid", cmid).put("mod", mod).put("name", name)
                .put("url", a?.absUrl("href")?.ifEmpty { null } ?: "$base/mod/$mod/view.php?id=$cmid")
                .put("opens", opens ?: 0).put("due", due ?: 0))
        }
        for (r in rooms) if (r.optInt("course_id") == courseId) {   // the course page's own schedule wins over the room's session list
            if (schedGuess != null && !r.has("guess")) r.put("guess", schedGuess)
            if (schedUrl != null && !r.has("schedule_url")) r.put("schedule_url", schedUrl)
        }
        return out
    }

    /** page_schedule in kntu/vc.py: (guess, schedule_url) from the course page's «برنامه کلاسی» block —
     *  the block text (priority 1) and the sessions page it links to (priority 2), both optional. */
    fun pageSchedule(doc: org.jsoup.nodes.Document): Pair<JSONObject?, String?> {
        // a site-specific schedule block, when the site's profile has a schedule_selector; the
        // «برنامه کلاسی» text walk is the fallback
        var block: Element? = null
        val sel = profile.optString("schedule_selector")
        if (sel.isNotEmpty()) try { block = doc.selectFirst(sel) } catch (e: Exception) { block = null }
        if (block == null) {
            val leaf = doc.body().select("*").filter { it.text().contains("برنامه کلاسی") }.minByOrNull { it.text().length }
                ?: return Pair(null, null)
            var el: Element? = leaf
            while (el != null && el.tagName() !in setOf("p", "div", "li", "section")) el = el.parent()
            block = el ?: return Pair(null, null)
        }
        val guess = ScheduleGuess.explicitGuess(ScheduleGuess.textSessions(block.text()))
        val link = block.selectFirst("a[href]")?.attr("href")?.ifEmpty { null }
            ?: doc.selectFirst("a[href*=class_info], a[href*=courseschedule]")?.attr("href")?.ifEmpty { null }
        return Pair(guess, link?.let { absUrl(it) })
    }

    fun assignDetail(cmid: Int): JSONObject {
        val body = http.get("$base/mod/assign/view.php?id=$cmid").body
        val doc = Jsoup.parse(body, base)
        val rows = HashMap<String, String>()
        for (tr in doc.select(".submissionstatustable tr, .feedback tr")) {
            val th = tr.selectFirst("th"); val td = tr.selectFirst("td")
            if (th != null && td != null) rows[th.text().trim()] = td.text().trim()
        }
        // Moodle's own status classes first, then badges, then EN/FA labels (Submission.kt).
        val submitted = Submission.submitted(body, base)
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
        /** dashboard_badges in kntu/vc.py: (course_id, name, badge_text) triples from the /my/ dashboard —
         *  each course row's schedule badge paired with its course link's id and text. */
        fun dashboardBadges(doc: org.jsoup.nodes.Document): List<Triple<Int?, String, String>> {
            val out = mutableListOf<Triple<Int?, String, String>>()
            for (tr in doc.select("tr")) {
                val a = tr.selectFirst("a[href*=course/view.php]") ?: continue
                val badge = tr.selectFirst(".custom-schedule-badge") ?: continue
                val id = Regex("[?&]id=(\\d+)").find(a.attr("href") ?: "")?.groupValues?.get(1)?.toInt()
                out.add(Triple(id, a.text().trim(), badge.text().trim()))
            }
            return out
        }

        /** badge_for in kntu/vc.py: badge text for a course, matched by its dashboard link's id first, then by name. */
        fun badgeFor(badges: List<Triple<Int?, String, String>>, courseId: Int, name: String): String? =
            badges.firstOrNull { (it.first != null && it.first == courseId) || (it.second.isNotEmpty() && it.second == name) }?.third

        const val SSO_SEL = "a[href*=auth/oauth2/login.php], a[href*=auth/cas], a[href*=auth/shibboleth], a[href*=auth/saml2]"
        // VERSION_RE in kntu/doctor.py: the Moodle version a page writes, for the help report
        val VERSION_RE = Regex("Moodle\\s+(\\d+\\.\\d+)")
        val USER_NAMES = listOf("username", "user", "email", "login", "j_username", "uname", "userid")
        val ONLINE_MODS = setOf("adobeconnect", "bigbluebuttonbn", "skyroom", "zoom", "jitsi", "webinar")
        // ROOM_RULES in kntu/vc.py: URL patterns and strong link texts for room links that are not VC
        // modules, and what must never become a room (chat/messenger links, plain url/resource/forum and mod pages).
        val ROOM_URL_RE = Regex("local/adobevc/join|skyroom|bigbluebutton|/bbb/|/webinar|/meeting/join|zoom\\.us/j|zoom/j", RegexOption.IGNORE_CASE)
        // A bare join.php is not a room (enrol/group pages use it too): it only counts under /local/ or
        // /blocks/ and with a class-ish path word (strong link texts are rooms on their own).
        val ROOM_JOIN_RE = Regex("(?:^|/)(?:local|blocks)/[^?#]*join\\.php", RegexOption.IGNORE_CASE)
        val ROOM_CLASSISH_RE = Regex("adobe|connect|vc|bbb|meeting|webinar|class|online|live", RegexOption.IGNORE_CASE)
        val ROOM_TEXTS_FA = listOf("ورود به کلاس", "کلاس آنلاین", "جلسه آنلاین", "ورود به جلسه")
        val ROOM_TEXTS_EN = listOf("join meeting", "join class", "join seminar")
        val ROOM_NEVER_RE = Regex("ble\\.ir|t\\.me|telegram|whatsapp|wa\\.me|eitaa|rubika|mod/(url|resource|forum)/|mod/(adobeconnect|bigbluebuttonbn|skyroom|zoom|jitsi|webinar)/", RegexOption.IGNORE_CASE)

        /** Keeps running / recently-ended / not-yet-started / undated courses, and any course whose startdate
         *  is within anchorDays of the semester anchor (newest startdate among courses that already started,
         *  fallback newest overall); drops old past ones. Port of pick_current_courses in kntu/vc.py. */
        fun pickCurrentCourses(courses: List<JSONObject>, now: Long = System.currentTimeMillis() / 1000,
                               graceDays: Int = 45, anchorDays: Int = 60): List<JSONObject> {
            val grace = graceDays.toLong() * 86400
            val window = anchorDays.toLong() * 86400
            val starts = courses.map { it.optLong("startdate") }
            val anchor = starts.filter { it in 1..now }.maxOrNull() ?: starts.maxOrNull() ?: 0L
            return courses.filter { c ->
                val sd = c.optLong("startdate"); val ed = c.optLong("enddate")
                (sd == 0L && ed == 0L)
                    || (sd > 0L && anchor > 0L && abs(sd - anchor) <= window)
                    || ed >= now - grace
                    || sd > now
                    || (ed == 0L && sd > 0L)
            }
        }

        /** Courses linked from /my/ pages as timeline-shaped dicts (no dates).
         *  Port of courses_from_my_html in kntu/vc.py. */
        fun coursesFromMyHtml(html: String): List<JSONObject> {
            val out = mutableListOf<JSONObject>(); val seen = HashSet<Long>()
            val re = Regex("/course/view\\.php\\?(?:[^&]*&)*id=(\\d+)")
            for (a in Jsoup.parse(html).select("a[href]")) {
                val m = re.find(a.attr("href")) ?: continue
                val id = m.groupValues[1].toLong()
                if (!seen.add(id)) continue
                out.add(JSONObject().put("id", id).put("fullname", a.text().trim().ifEmpty { "course $id" })
                    .put("startdate", 0).put("enddate", 0))
            }
            return out
        }
    }
}
