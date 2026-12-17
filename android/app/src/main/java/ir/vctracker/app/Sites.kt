package ir.vctracker.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.URI

/** sites.json profiles — mirror of kntu/sites.py: small schema-checked per-site overrides (an extra
 *  room url pattern/texts, the schedule-block selector, the login path, a username hint, notes) keyed by host name or
 *  host regex. Bad files are ignored: a broken profile can never stop a sync. The bundled copy comes
 *  from assets (copied from kntu/sites.json by the build); a once-a-day background refresh caches the
 *  shared copy in the app files dir, and the valid cache wins over the bundle. */
object Sites {
    val REMOTE = "https://raw.githubusercontent.com/avestaabd/vc-tracker/main/kntu/sites.json"
    private const val DAY = 86400L

    /** normalize_site_url in kntu/sites.py: the VC address a student typed or pasted, cleaned up —
     *  https:// added when there is no scheme, the query and fragment dropped, the path cut at the
     *  first Moodle-root segment (ROOT_SEGMENTS) so a copied page URL becomes the site root, and
     *  trailing slashes removed. Prefix paths are kept — Vadana /CODE paths and /moodle installs.
     *  Empty input stays empty, and so does input with no host. */
    private val ROOT_SEGMENTS = setOf("login", "my", "course", "mod", "local", "user", "admin", "blocks",
        "auth", "calendar", "message", "grade", "pluginfile.php", "index.php")

    fun normalize(url: String): String {
        var s = url.trim()
        if (s.isEmpty()) return ""
        if (!s.contains("://")) s = "https://$s"
        val u = try { URI(s) } catch (e: Exception) { return "" }
        val host = u.host?.lowercase() ?: return ""
        val port = if (u.port != -1) ":${u.port}" else ""
        val keep = ArrayList<String>()
        for (seg in (u.path ?: "").split("/")) {
            if (seg.lowercase() in ROOT_SEGMENTS) break
            keep.add(seg)
        }
        return "${u.scheme}://$host$port${keep.joinToString("/").trimEnd('/')}"
    }

    /** validate in kntu/sites.py: cleaned {key: profile}, or null when the content is not usable
     *  (not an object, a bad key, a field of the wrong type, an unknown field). */
    fun validate(obj: Any?): JSONObject? {
        val src = obj as? JSONObject ?: return null
        val out = JSONObject()
        val keys = src.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            if (key.isBlank()) return null               // an empty key would regex-match every host: reject the file
            val prof = src.optJSONObject(key) ?: return null
            val clean = JSONObject()
            val fields = prof.keys()
            while (fields.hasNext()) {
                val field = fields.next()
                when (field) {
                    "room_texts" -> {
                        val arr = prof.optJSONArray(field) ?: return null
                        val texts = JSONArray()
                        for (i in 0 until arr.length()) {
                            val t = arr.opt(i)
                            if (t !is String || t.isBlank()) return null
                            texts.put(t.trim())
                        }
                        clean.put(field, texts)
                    }
                    "room_url_re", "schedule_selector", "login_path", "notes", "username_hint" -> {
                        val v = prof.opt(field)                 // a real string only: a number must not sneak through optString
                        if (v !is String || v.isBlank()) return null
                        clean.put(field, v.trim())
                    }
                    else -> return null                      // a field we don't know: not our file, ignore it
                }
            }
            out.put(key.trim(), clean)
        }
        return out
    }

    private fun cacheFile(ctx: Context) = File(ctx.filesDir, "sites_cache.json")

    /** sites mapping from a file content — the {"fetched_at","sites"} cache envelope or a bare
     *  mapping — validated, or null when missing/bad. */
    private fun sitesFrom(obj: JSONObject?): JSONObject? {
        obj ?: return null
        val inner = obj.opt("sites")
        return validate(if (inner is JSONObject) inner else obj)
    }

    private fun cached(ctx: Context) =
        sitesFrom(try { JSONObject(cacheFile(ctx).readText()) } catch (e: Exception) { null })

    private fun bundled(ctx: Context) = sitesFrom(try {
        JSONObject(ctx.assets.open("sites.json").bufferedReader().use { it.readText() })
    } catch (e: Exception) { null })

    /** match in kntu/sites.py profile_for: the exact host key first, then the first host-regex key. */
    private fun match(src: JSONObject?, host: String): JSONObject? {
        src ?: return null
        src.optJSONObject(host)?.let { return it }
        val keys = src.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            if (key == host) continue
            try {
                if (Regex(key).containsMatchIn(host)) return src.optJSONObject(key)
            } catch (e: Exception) {
                continue                                   // a key that is not a valid regex: skipped
            }
        }
        return null
    }

    /** profile_for in kntu/sites.py: merged overrides for a host — the valid cache wins over the
     *  bundle, bad files are skipped; an empty object when nothing matches. */
    fun profileFor(ctx: Context, host: String): JSONObject =
        match(cached(ctx), host) ?: match(bundled(ctx), host) ?: JSONObject()

    /** refresh in kntu/sites.py: download REMOTE into the cache, at most once a day, 5 s timeout,
     *  silent on any failure — true when the cache was rewritten. Call from a background thread;
     *  Sync does that after a successful sync. */
    fun refresh(ctx: Context, now: Long = System.currentTimeMillis() / 1000): Boolean {
        val f = cacheFile(ctx)
        val age = try { now - JSONObject(f.readText()).optLong("fetched_at", 0) } catch (e: Exception) { Long.MAX_VALUE }
        if (age in 0 until DAY) return false               // refreshed within the last day
        return try {
            val clean = validate(JSONObject(Http().get(REMOTE, 5000).body))
            if (clean == null) false                       // rejected content: keep the old cache
            else {
                val tmp = File(f.parentFile, "sites_cache.json.tmp")
                tmp.writeText(JSONObject().put("fetched_at", now).put("sites", clean).toString())
                tmp.renameTo(f)                            // a failed rename keeps the old cache; tomorrow tries again
            }
        } catch (e: Exception) {
            false                                          // silent: the bundle keeps working
        }
    }
}