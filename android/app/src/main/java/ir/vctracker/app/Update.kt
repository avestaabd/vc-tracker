package ir.vctracker.app

import android.content.Context
import org.json.JSONObject

/**
 * "New version" check. Each release publishes latest.json on GitHub Releases:
 *   {"version":"1.2","apk":"https://…/VC-Tracker.apk","zip":"https://…/VC-Tracker.zip","notes_fa":"…","notes_en":"…"}
 * The repo ("owner/name") is in assets/update_repo.txt, written by release.py.
 */
object Update {
    fun repo(ctx: Context) = try { ctx.assets.open("update_repo.txt").bufferedReader().readText().trim() } catch (e: Exception) { "" }
    fun current(ctx: Context): String = ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "0"

    fun newer(a: String, b: String): Boolean {
        val x = a.split('.').map { it.toIntOrNull() ?: 0 }; val y = b.split('.').map { it.toIntOrNull() ?: 0 }
        for (i in 0 until maxOf(x.size, y.size)) {
            val d = x.getOrElse(i) { 0 } - y.getOrElse(i) { 0 }
            if (d != 0) return d > 0
        }
        return false
    }

    /** Returns the manifest if a newer version exists. Checks the network at most every 6 hours unless forced. */
    fun check(ctx: Context, force: Boolean = false): JSONObject? {
        val repo = repo(ctx)
        if (repo.isEmpty()) return null
        val st = Store.state(ctx)
        val now = System.currentTimeMillis() / 1000
        if (force || now - st.optLong("update_checked") > 6 * 3600) {
            try {
                val r = Http().get("https://github.com/$repo/releases/latest/download/latest.json")
                // re-read the state right before saving: a sync may have written fresh items while this fetch ran
                val st2 = Store.state(ctx)
                if (r.code == 200) {
                    val m = JSONObject(r.body)
                    if (newer(m.optString("version"), current(ctx))) st2.put("update", m) else st2.remove("update")
                }
                st2.put("update_checked", now)
                Store.saveState(ctx, st2)
            } catch (e: Exception) { /* offline: try again next time */ }
        }
        return Store.state(ctx).optJSONObject("update")?.takeIf { newer(it.optString("version"), current(ctx)) }
    }

    /** Notify once per new version. */
    fun ping(ctx: Context) {
        val m = check(ctx) ?: return
        val st = Store.state(ctx)
        val v = m.optString("version")
        if (st.optString("update_notified") == v) return
        st.put("update_notified", v); Store.saveState(ctx, st)
        val fa = Store.config(ctx).optString("lang") == "fa"
        Notify.show(ctx, 4000, if (fa) "نسخه جدید هم‌کلاسی ($v)" else "Hamkelasi $v is available",
            m.optString(if (fa) "notes_fa" else "notes_en").ifEmpty { if (fa) "برای دانلود بزن" else "Tap to download" },
            url = m.optString("apk"))
    }
}
