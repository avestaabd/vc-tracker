package ir.vctracker.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject

/** AI digest of VC work and notices, same rules as the desktop app (kntu/summary.py). */
object Summary {
    private const val SYSTEM = """You summarise a university student's course updates. Input: VC (Moodle) data: open work, deadlines and notices.
{LANG_RULE}
Output ONLY JSON: {"urgent": [..], "deadlines": [..], "exams": [..], "classes": [..], "other": [..]}.
Each item: {"course": str, "text": str (one short sentence, include the date/time if known), "source": "VC"}.
- urgent: notices that need action today/tomorrow (NOT homework deadlines: those are added automatically).
- exams: exam/quiz dates and rules found in notices.
- classes: cancellations, online/in-person changes, make-up sessions, recordings.
- other: grades posted, answer keys, anything else useful.
Work listed under "ALREADY SUBMITTED / DONE" is finished: never list it as due or pending.
Merge duplicates. Newer info overrides older. Max 6 items per list. Empty lists are fine."""

    @Volatile var running = false

    private fun system(fa: Boolean) = SYSTEM.replace("{LANG_RULE}",
        if (fa) "Write every text field in Persian (Farsi); keep course names as given." else "Write the digest in English, keep course names as given.")

    private fun parse(t: String): JSONObject {
        val s = t.indexOf('{'); val e = t.lastIndexOf('}')
        return JSONObject(t.substring(s, e + 1))
    }

    fun build(ctx: Context): JSONObject {
        val cfg = Store.config(ctx); val st = Store.state(ctx)
        val id = cfg.optString("summary_ai")
        if (id.isEmpty() || id == "off") throw IllegalStateException(if (cfg.optString("lang") == "fa") "اول در تنظیمات یک سرویس هوش مصنوعی انتخاب کن" else "Pick an AI service in Settings first")
        running = true
        try {
            val lang = cfg.optString("lang"); val fa = lang == "fa"
            val now = System.currentTimeMillis() / 1000
            val items = st.optJSONObject("items") ?: JSONObject()
            val open = StringBuilder(); val done = StringBuilder()
            for (k in items.keys()) {
                val it = items.getJSONObject(k)
                if (it.optString("mod") != "assign") continue
                val due = it.optLong("due")
                val finished = it.optBoolean("submitted") || it.optString("my_status") in listOf("done", "ignore")
                if (finished && due > now - 21 * 86400) done.append("- ${it.optString("course")}: ${it.optString("name")}\n")
                else if (!finished && due > now - 14 * 86400)
                    open.append("${it.optString("course")}: ${it.optString("name")} | due ${Jalali.format(due, lang)} | ${if (due < now) "overdue" else "open"}\n")
            }
            val notifs = st.optJSONArray("notifs") ?: JSONArray()
            for (i in 0 until notifs.length()) notifs.getJSONObject(i).let {
                if (it.optLong("ts") > now - 7 * 86400) open.append("VC notice ${Jalali.format(it.optLong("ts"), lang)}: ${it.optString("subject")}\n")
            }
            val prompt = "Now: ${Jalali.format(now, lang)}\n\n## VC open/overdue work and notices\n$open\nALREADY SUBMITTED / DONE:\n$done"
            val text = Ai.chat(ctx, id, system(fa), prompt)
            val digest = try { parse(text) } catch (e: Exception) { parse(Ai.chat(ctx, id, system(fa), "$prompt\n\nReturn ONLY valid JSON.")) }
            val merged = mergeVc(ctx, normalize(digest), fa, lang, now)
            val model = Ai.settings(ctx, id)[2] as String
            val res = JSONObject().put("at", now).put("at_fa", Jalali.format(now, lang)).put("digest", merged)
                .put("model", "${Ai.provider(ctx, id)?.optString("name")} · $model")
            val st2 = Store.state(ctx); st2.put("summary", res); Store.saveState(ctx, st2)
            return res
        } finally { running = false }
    }

    private fun normalize(d: JSONObject): JSONObject {
        val out = JSONObject()
        for (k in listOf("urgent", "deadlines", "exams", "classes", "other")) {
            val src = d.opt(k); val arr = JSONArray()
            val list = when (src) { is JSONArray -> (0 until src.length()).map { src.get(it) }; null -> emptyList(); else -> listOf(src) }
            for (x in list) {
                val o = if (x is JSONObject) x else JSONObject().put("text", x.toString())
                if (o.optString("text").isNotBlank()) arr.put(JSONObject().put("course", o.optString("course")).put("text", o.optString("text")).put("source", o.optString("source")))
            }
            out.put(k, arr)
        }
        return out
    }

    private fun isHomework(o: JSONObject) = o.optString("text").lowercase().let { t ->
        listOf("homework", "exercise", "project", "assignment", "hw", "تمرین", "پروژه", "تکلیف").any { t.contains(it) } }

    /** Exact, unsubmitted VC deadlines replace any deadline the AI guessed. */
    private fun mergeVc(ctx: Context, d: JSONObject, fa: Boolean, lang: String, now: Long): JSONObject {
        val items = Store.state(ctx).optJSONObject("items") ?: JSONObject()
        val urgent = JSONArray(); val dl = JSONArray()
        val rows = items.keys().asSequence().map { items.getJSONObject(it) }
            .filter { it.optString("mod") == "assign" && !it.optBoolean("submitted") && it.optString("my_status") !in listOf("done", "ignore") && it.optLong("due") > 0 }
            .sortedBy { it.optLong("due") }
        for (r in rows) {
            val left = r.optLong("due") - now
            if (left < 0 && !r.optBoolean("late_ok")) continue
            val txt = "${r.optString("name")}: " + (if (fa) (if (left < 0) "گذشته ولی هنوز قبول می‌شود " else "مهلت ") else (if (left < 0) "overdue, still accepted " else "due ")) + Jalali.format(r.optLong("due"), lang)
            val o = JSONObject().put("course", r.optString("course")).put("source", "VC").put("text", txt)
            if (left < 2 * 86400) urgent.put(o) else if (left < 10 * 86400) dl.put(o)
        }
        for ((k, base) in listOf("urgent" to urgent, "deadlines" to dl)) {
            val ai = d.optJSONArray(k) ?: JSONArray()
            for (i in 0 until ai.length()) ai.getJSONObject(i).let { if (!isHomework(it)) base.put(it) }
            d.put(k, base)
        }
        return d
    }

    /** After a background sync: refresh if a service is set and the last summary is older than 6 hours. */
    fun maybeAuto(ctx: Context) {
        val id = Store.config(ctx).optString("summary_ai")
        if (id.isEmpty() || id == "off") return
        val at = Store.state(ctx).optJSONObject("summary")?.optLong("at") ?: 0
        if (System.currentTimeMillis() / 1000 - at < 6 * 3600) return
        try { build(ctx) } catch (e: Exception) { }
    }
}
