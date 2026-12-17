package ir.vctracker.app

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebView
import org.json.JSONArray
import org.json.JSONObject
import java.net.URI
import kotlin.concurrent.thread

private const val HELP_PROBE_TIMEOUT_MS = 10_000   // per request; the desktop wizard caps the same doctor facts at 10 s

class MainActivity : Activity() {
    lateinit var web: WebView
    private var pageReady = false
    private var pendingJoin: String? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Notify.channels(this)
        SyncWorker.schedule(this)
        ClassAlarm.schedule(this)
        web = WebView(this)
        web.setBackgroundColor(0xFF0B0E1D.toInt())
        setContentView(web)
        Insets.toCss(this, web)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.webChromeClient = WebChromeClient()
        web.addJavascriptInterface(Bridge(), "Android")
        web.loadUrl("file:///android_asset/index.html")
        if (Build.VERSION.SDK_INT >= 33) requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1)
        pendingJoin = intent.getStringExtra("join")
        thread { if (Update.check(this, force = true) != null) emit("update", "") }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.getStringExtra("join")?.let { if (pageReady) join(it) else pendingJoin = it }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        web.evaluateJavascript("window.goBack ? goBack() : false") { r -> if (r != "true") finish() }
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, res: IntArray) {
        super.onRequestPermissionsResult(code, perms, res)
        if (code == 7) emit("gcal", if (GCal.canRead(this) && GCal.canWrite(this)) "granted" else "denied")
    }

    fun emit(ev: String, data: String) = runOnUiThread {
        web.evaluateJavascript("window.onNative && onNative(${JSONObject.quote(ev)}, ${JSONObject.quote(data)})", null)
    }

    /** Log in (or reuse the session), copy its cookies into the WebView, then open the page in WebActivity.
     *  onFail turns a failure into whatever the caller wants to show — join() maps it to one calm
     *  JoinMessage line; plain browsing keeps the short message. */
    fun openLoggedIn(url: (Vc) -> String, onFail: (Exception) -> Unit = { emit("error", it.message ?: it.toString()) }) = thread {
        try {
            val vc = Session.get(this)
            val target = url(vc)
            runOnUiThread {
                val cm = android.webkit.CookieManager.getInstance()
                val baseHost = URI(vc.base).host
                for (c in vc.http.cookies.cookieStore.cookies) {
                    val d = c.domain?.trimStart('.')?.ifEmpty { null } ?: baseHost
                    cm.setCookie("https://$d", "${c.name}=${c.value}; path=${c.path ?: "/"}")
                }
                cm.flush()
                startActivity(Intent(this, WebActivity::class.java).putExtra("url", target).putExtra("base", vc.base))
            }
        } catch (e: Exception) { onFail(e) }
    }

    fun join(key: String) {
        val cfg = Store.config(this)
        val lang = cfg.optString("lang")
        val c = cfg.optJSONObject("classes")?.optJSONObject(key)
        if (c == null || c.optInt("cmid") == 0) { emit("error", JoinMessage.message("no_room", lang)); return }
        val cmid = c.optInt("cmid"); val mod = c.optString("mod", "adobeconnect"); val url = c.optString("url")
        emit("toast", c.optString("name"))
        openLoggedIn({ vc -> RoomJoin.url(vc.base, vc.sesskey, mod, cmid, url) }) { e ->
            // Session.get's IllegalStateException means the VC address or the sign-in is missing in Settings
            emit("error", JoinMessage.message(if (e is IllegalStateException) "login" else JoinMessage.kindOf(e), lang))
        }
    }

    inner class Bridge {
        @JavascriptInterface fun setLightBars(light: Boolean) = runOnUiThread {
            androidx.core.view.WindowCompat.getInsetsController(window, web).apply { isAppearanceLightStatusBars = light; isAppearanceLightNavigationBars = light }
            web.setBackgroundColor(if (light) 0xFFF3F4F9.toInt() else 0xFF0B0E1D.toInt())
        }
        @JavascriptInterface fun gcalCalendars(): String = GCal.calendars(ctx).toString()
        @JavascriptInterface fun gcalAsk() = runOnUiThread {
            if (GCal.canRead(ctx) && GCal.canWrite(ctx)) emit("gcal", "granted")
            else requestPermissions(arrayOf(android.Manifest.permission.READ_CALENDAR, android.Manifest.permission.WRITE_CALENDAR), 7)
        }
        @JavascriptInterface fun gcalSet(id: Long) { thread {
            val cfg = Store.config(ctx)
            if (id <= 0) { GCal.clear(ctx); cfg.put("gcal_calendar", 0) } else cfg.put("gcal_calendar", id)
            Store.saveConfig(ctx, cfg)
            emit("gcal", if (id > 0) GCal.push(ctx) else "off")
        } }
        private val ctx get() = this@MainActivity

        @JavascriptInterface fun ready() {
            runOnUiThread { Insets.reapply(web) }
            pageReady = true
            pendingJoin?.let { pendingJoin = null; join(it) }
        }

        @JavascriptInterface fun state(): String {
            val cfg = Store.config(ctx); val st = Store.state(ctx); val lang = cfg.optString("lang")
            val counts = Health.counts(st, cfg)
            val items = JSONArray()
            st.optJSONObject("items")?.let { all ->
                for (k in all.keys()) {
                    val it = all.getJSONObject(k)
                    it.put("due_fa", Jalali.format(it.optLong("due"), lang))
                    items.put(it)
                }
            }
            val login = Store.login(ctx)
            val hmsg = Health.message(counts, lang, st.optBoolean("offline"))
            return JSONObject().put("config", cfg).put("items", items)
                .put("rooms", st.optJSONArray("rooms") ?: JSONArray()).put("courses", st.optJSONArray("courses") ?: JSONArray())
                .put("health", counts).put("health_msg", hmsg ?: JSONObject.NULL)
                // the friendly "what the first sync found" line; the health sentence wins when something looks wrong
                .put("first_run_msg", if (hmsg == null) Health.firstRun(counts, lang) ?: JSONObject.NULL else JSONObject.NULL)
                .put("vc_events", st.optJSONArray("vc_events") ?: JSONArray()).put("gcal", GCal.events(ctx))
                .put("last_sync", st.optLong("last_sync")).put("last_sync_fa", Jalali.format(st.optLong("last_sync"), lang))
                .put("error", st.optString("error")).put("syncing", Sync.running).put("now", System.currentTimeMillis() / 1000)
                .put("user", login?.first ?: "").put("version", Update.current(ctx))
                .put("repo", Update.repo(ctx)).put("device", "Android ${Build.VERSION.RELEASE} · ${Build.MANUFACTURER} ${Build.MODEL}")
                .put("update", Update.check(ctx) ?: JSONObject.NULL)
                .put("night", (resources.configuration.uiMode and android.content.res.Configuration.UI_MODE_NIGHT_MASK) == android.content.res.Configuration.UI_MODE_NIGHT_YES)
                .put("summary", st.optJSONObject("summary") ?: JSONObject.NULL).put("summarizing", Summary.running).put("setup_needed", login == null || cfg.optString("site_url").isEmpty())
                .toString()
        }

        @JavascriptInterface fun saveSettings(patch: String) {
            val cfg = Store.config(ctx); val p = JSONObject(patch)
            p.optJSONObject("classes")?.let { ScheduleGuess.onSaved(cfg.optJSONObject("classes"), it, cfg) }
            for (k in p.keys()) cfg.put(k, p.get(k))
            val site = cfg.optString("site_url").trim()
            if (site.isNotEmpty()) {
                val n = Sites.normalize(site)
                if (n.isNotEmpty()) cfg.put("site_url", n)
            }
            Store.saveConfig(ctx, cfg)
            if (p.has("classes") || p.has("exams") || p.has("lang")) thread { try { GCal.push(ctx) } catch (e: Exception) { } }
            if (p.has("site_url") || p.has("login")) Session.reset()
            if (p.has("course_names")) {          // rename courses in the stored items right away
                synchronized(Sync) {              // the lock Sync.run holds: fresh items must not be clobbered
                    val st = Store.state(ctx); val items = st.optJSONObject("items") ?: JSONObject()
                    val full = HashMap<Int, String>()
                    st.optJSONArray("courses")?.let { a -> for (i in 0 until a.length()) a.getJSONObject(i).let { full[it.optInt("course_id")] = it.optString("full") } }
                    for (k in items.keys()) items.getJSONObject(k).let { it.put("course", Sync.courseName(cfg, it.optInt("course_id"), full[it.optInt("course_id")] ?: it.optString("course"))) }
                    st.optJSONArray("courses")?.let { a -> for (i in 0 until a.length()) a.getJSONObject(i).let { it.put("course", Sync.courseName(cfg, it.optInt("course_id"), it.optString("full"))) } }
                    Store.saveState(ctx, st)
                }
            }
            if (p.has("classes") || p.has("class_early_min") || p.has("lang")) ClassAlarm.schedule(ctx)
        }

        @JavascriptInterface fun setLogin(user: String, pw: String) { Store.setLogin(ctx, user.trim(), pw); Session.reset() }

        @JavascriptInterface fun progress(): String = Sync.progress

        @JavascriptInterface fun linkIphone() { thread {
            try { emit("iphone", "ok:" + Session.get(ctx, fresh = true).mobileKey()) }
            catch (e: Exception) { emit("iphone", "err:" + (e.message ?: e.toString())) }
        } }

        @JavascriptInterface fun probeLogin(site: String) { thread {
            try {
                val n = Sites.normalize(site)
                emit("probe", if (n.isEmpty()) "{}" else Vc(n, ctx).probe().toString())
            } catch (e: Exception) { emit("probe", "{}") }
        } }

        /** Tiny live check for the wizard's address step: does the site answer, does it look like a
         *  Moodle VC — the same yes/no facts as site_check in app.py, capped at 10 s so the wizard
         *  never waits longer than that. */
        @JavascriptInterface fun siteCheck(site: String) { thread {
            val n = Sites.normalize(site)
            if (n.isEmpty()) { emit("sitecheck", """{"ok":false,"reachable":false,"moodle":false,"error":"no_site"}"""); return@thread }
            val latch = java.util.concurrent.CountDownLatch(1)
            val box = java.util.concurrent.atomic.AtomicReference<JSONObject?>(null)
            thread {
                try {
                    val p = Vc(n, ctx).probe()
                    box.set(JSONObject().put("ok", p.optBoolean("moodle_site")).put("reachable", true)
                        .put("moodle", p.optBoolean("moodle_site")).put("error", JSONObject.NULL))
                } catch (e: Exception) {
                    box.set(JSONObject().put("ok", false).put("reachable", false).put("moodle", false)
                        .put("error", "unreachable"))
                }
                latch.countDown()
            }
            emit("sitecheck", if (latch.await(10, java.util.concurrent.TimeUnit.SECONDS))
                (box.get() ?: JSONObject()).toString()
                else """{"ok":false,"reachable":false,"moodle":false,"error":"slow"}""")
        } }

        /** username_hint in app.py: one small grey line under the wizard's username field — what
         *  the student types as the username on this site (sites.json), or "" when it has none.
         *  A pure local lookup: no network, no session, nothing personal. */
        @JavascriptInterface fun usernameHint(site: String): String {
            val n = Sites.normalize(site)
            if (n.isEmpty()) return ""
            val host = try { URI(n).host ?: "" } catch (e: Exception) { "" }
            return Sites.profileFor(ctx, host).optString("username_hint")
        }

        @JavascriptInterface fun testLogin() { thread {
            try { emit("login", "ok:" + Session.get(ctx, fresh = true).courses().size) }
            catch (e: Exception) { emit("login", e.message ?: e.toString()) }
        } }

        @JavascriptInterface fun sync() {
            if (Sync.running) return
            thread {
                try {
                    Sync.run(ctx)
                    Sync.reminders(ctx).forEach { (t, b) -> Notify.show(ctx, 2000 + (t + b).hashCode() % 100000, t, b) }
                    emit("synced", "ok")
                } catch (e: Exception) { emit("synced", e.message ?: e.toString()) }
            }
        }

        @JavascriptInterface fun setItem(cmid: Int, field: String, value: String) {
            if (field !in listOf("my_status", "note")) return
            synchronized(Sync) {                           // the lock Sync.run holds: this write must not
                val st = Store.state(ctx)                  // clobber fresh items a sync saves meanwhile
                st.optJSONObject("items")?.optJSONObject(cmid.toString())?.put(field, value)
                Store.saveState(ctx, st)
            }
            if (field == "my_status") thread { try { GCal.push(ctx) } catch (e: Exception) { } }
        }

        @JavascriptInterface fun open(url: String) {
            val base = Store.config(ctx).optString("site_url")
            if (base.isNotEmpty() && URI(url).host == URI(base).host) openLoggedIn({ url })
            else runOnUiThread { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url))) }
        }

        @JavascriptInterface fun joinClass(key: String) = runOnUiThread { join(key) }

        /** Health card's help button: no report file on Android, so open Telegram with the
         *  doctor's facts prefilled — reachable, Moodle, login kinds, which AJAX calls answer,
         *  the app version and the counts. HelpReport reads whitelisted keys only, so no
         *  username, cookie or sesskey can get in. The probe takes a couple of seconds. */
        @JavascriptInterface fun helpSite() = runOnUiThread {
            val u = Store.config(ctx).optString("site_url").trim()
            thread {
                val facts = helpFacts(u)
                runOnUiThread {
                    val host = try { URI(u).host ?: u } catch (e: Exception) { u }
                    val text = HelpReport.message(host, Update.current(ctx), Store.config(ctx).optString("lang"), Store.state(ctx), Store.config(ctx), facts)
                    val opened = try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(HelpReport.telegramUrl(text)))); true }
                                 catch (e: Exception) { false }
                    if (!opened) try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://t.me/AvestaAbd"))) } catch (e: Exception) { }
                }
            }
        }

        /** The doctor's live facts for the help message, best-effort — anything that fails just
         *  reads as "does not answer". Same steps and the same four AJAX calls as kntu/doctor.py:
         *  probe, then the saved sign-in, then the calls, the courseformat courseid coming from
         *  the timeline call like the doctor's. */
        private fun helpFacts(site: String): JSONObject {
            val out = JSONObject().put("reachable", false).put("moodle", false)
            if (site.isEmpty()) return out
            val vc = Vc(site, ctx)
            val p = try { vc.probe(HELP_PROBE_TIMEOUT_MS) } catch (e: Exception) { return out }
            out.put("reachable", true).put("moodle", p.optBoolean("moodle_site"))
                .put("version", p.optString("version")).put("login_form", p.optBoolean("moodle"))
                .put("sso", p.optBoolean("sso"))
            if (!p.optBoolean("moodle_site")) return out
            if (!vc.trySavedSession(ctx, HELP_PROBE_TIMEOUT_MS)) return out.put("saved", false)
            out.put("saved", true)
            if (vc.sesskey.isEmpty()) return out.put("sesskey", false)
            out.put("sesskey", true)
            val calls = JSONArray()
            var cid = 0L
            for ((method, args) in HelpReport.CALLS) {
                val c = JSONObject().put("method", method).put("ok", false).put("skipped", false)
                calls.put(c)
                var a = args
                if (method == "core_courseformat_get_state") {
                    if (cid == 0L) { c.put("skipped", true); continue }
                    a = JSONObject().put("courseid", cid)
                }
                try {
                    val data = vc.ajax(method, a, HELP_PROBE_TIMEOUT_MS)
                    c.put("ok", true)
                    if (method == "core_course_get_enrolled_courses_by_timeline_classification" && data is JSONObject) {
                        val arr = data.optJSONArray("courses") ?: JSONArray()
                        c.put("n", arr.length())
                        cid = arr.optJSONObject(0)?.optLong("id") ?: 0L
                    }
                } catch (e: Exception) { }
            }
            out.put("calls", calls)
            return out
        }

        // ---- AI summary
        @JavascriptInterface fun aiInfo(): String {
            val ps = Ai.providers(ctx); val has = JSONObject()
            for (i in 0 until ps.length()) ps.getJSONObject(i).optString("id").let { has.put(it, Ai.key(ctx, it).isNotEmpty()) }
            return JSONObject().put("providers", ps).put("has_key", has).toString()
        }
        @JavascriptInterface fun aiSave(id: String, key: String, model: String, base: String) {
            val cfg = Store.config(ctx); val all = cfg.optJSONObject("ai") ?: JSONObject()
            all.put(id, JSONObject().put("model", model.trim()).put("base", base.trim()))
            cfg.put("ai", all).put("summary_ai", id); Store.saveConfig(ctx, cfg)
            if (key.isNotBlank() && key != "********") Ai.setKey(ctx, id, key)
        }
        @JavascriptInterface fun aiModels(id: String, key: String, base: String) { thread {
            try { emit("ai_models", JSONArray(Ai.models(ctx, id, base, if (key == "********") "" else key)).toString()) }
            catch (e: Exception) { emit("ai_error", e.message ?: e.toString()) }
        } }
        @JavascriptInterface fun aiTest(id: String) { thread {
            try { val out = Ai.chat(ctx, id, "Reply with JSON only.", "Return {\"ok\": true}"); emit("ai_test", if (out.isNotBlank()) "ok" else "empty reply") }
            catch (e: Exception) { emit("ai_test", e.message ?: e.toString()) }
        } }
        @JavascriptInterface fun summarize() { if (Summary.running) return; thread {
            try { Summary.build(ctx); emit("summary", "ok") } catch (e: Exception) { emit("summary", e.message ?: e.toString()) }
        } }

        @JavascriptInterface fun copy(text: String) = runOnUiThread {
            getSystemService(android.content.ClipboardManager::class.java)
                .setPrimaryClip(android.content.ClipData.newPlainText("VC Tracker", text))
        }
    }
}
