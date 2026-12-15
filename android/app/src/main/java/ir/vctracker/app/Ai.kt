package ir.vctracker.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

/** Chat with the AI service the student picked (assets/ai_providers.json), using their own API key (Keystore-encrypted). */
object Ai {
    fun providers(ctx: Context): JSONArray =
        JSONArray(ctx.assets.open("ai_providers.json").bufferedReader().use { it.readText() })

    fun provider(ctx: Context, id: String): JSONObject? {
        val a = providers(ctx)
        for (i in 0 until a.length()) if (a.getJSONObject(i).optString("id") == id) return a.getJSONObject(i)
        return null
    }

    fun setKey(ctx: Context, id: String, key: String) {
        val p = ctx.getSharedPreferences("ai", 0).edit()
        if (key.isBlank()) p.remove(id) else p.putString(id, Store.encrypt(key.trim()))
        p.apply()
    }
    fun key(ctx: Context, id: String): String =
        ctx.getSharedPreferences("ai", 0).getString(id, null)?.let { try { Store.decrypt(it) } catch (e: Exception) { "" } } ?: ""

    /** (provider, base, model, key) for id, with the student's overrides from config "ai". */
    fun settings(ctx: Context, id: String): Array<Any> {
        val p = provider(ctx, id) ?: throw IOException("unknown AI service $id")
        val o = Store.config(ctx).optJSONObject("ai")?.optJSONObject(id) ?: JSONObject()
        val base = o.optString("base").ifBlank { p.optString("base") }.trimEnd('/')
        val model = o.optString("model").ifBlank { p.optString("model") }
        if (base.isEmpty()) throw IOException("Enter the service address in Settings")
        if (model.isEmpty()) throw IOException("Choose a model in Settings")
        return arrayOf(p, base, model, key(ctx, id))
    }

    private class R(val code: Int, val body: String)

    private fun call(url: String, headers: Map<String, String>, body: String?): R {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 30000; c.readTimeout = 180000
        headers.forEach { (k, v) -> c.setRequestProperty(k, v) }
        if (body != null) {
            c.requestMethod = "POST"; c.doOutput = true
            c.setRequestProperty("Content-Type", "application/json")
            c.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
        }
        val code = c.responseCode
        val text = (if (code >= 400) c.errorStream else c.inputStream)?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
        c.disconnect()
        return R(code, text)
    }

    private fun err(r: R): String {
        val msg = try {
            val j = JSONObject(r.body)
            j.optJSONObject("error")?.optString("message") ?: j.optString("error").ifBlank { j.optString("message") }
        } catch (e: Exception) { r.body.take(200) }
        return "${r.code}: $msg".take(300)
    }

    fun chat(ctx: Context, id: String, system: String, prompt: String, json: Boolean = true): String {
        val (p0, base0, model0, key0) = settings(ctx, id)
        return chatWith(p0 as JSONObject, base0 as String, model0 as String, key0 as String, system, prompt, json)
    }

    fun chatWith(p: JSONObject, base: String, model: String, key: String, system: String, prompt: String, json: Boolean = true): String {
        if (p.optString("kind") == "anthropic") {
            val body = JSONObject().put("model", model).put("max_tokens", 4000).put("system", system)
                .put("messages", JSONArray().put(JSONObject().put("role", "user").put("content", prompt)))
            val r = call("$base/messages", mapOf("x-api-key" to key, "anthropic-version" to "2023-06-01"), body.toString())
            if (r.code != 200) throw IOException(err(r))
            val j = JSONObject(r.body)
            if (j.optString("stop_reason") == "refusal") throw IOException("the model declined this request")
            val c = j.optJSONArray("content") ?: JSONArray()
            return (0 until c.length()).map { c.getJSONObject(it) }.filter { it.optString("type") == "text" }.joinToString("") { it.optString("text") }
        }
        val h = mutableMapOf<String, String>()
        if (key.isNotEmpty()) h["Authorization"] = "Bearer $key"
        if (p.optString("id") == "openrouter") { h["HTTP-Referer"] = "https://github.com/avestaabd/vc-tracker"; h["X-Title"] = "VC Tracker" }
        val msgs = JSONArray().put(JSONObject().put("role", "system").put("content", system))
            .put(JSONObject().put("role", "user").put("content", prompt))
        val plain = JSONObject().put("model", model).put("messages", msgs)
        val rich = JSONObject(plain.toString()).put("temperature", 0.2)
        if (json) rich.put("response_format", JSONObject().put("type", "json_object"))
        var last = ""
        for (b in listOf(rich, plain)) {               // some models reject temperature / JSON mode: retry plain
            val r = call("$base/chat/completions", h, b.toString())
            if (r.code == 200) return JSONObject(r.body).getJSONArray("choices").getJSONObject(0).getJSONObject("message").optString("content")
            last = err(r)
            if (r.code != 400 && r.code != 422) break
        }
        throw IOException(last)
    }

    fun models(ctx: Context, id: String, base0: String?, key0: String?): List<String> {
        val p = provider(ctx, id) ?: return emptyList()
        val o = Store.config(ctx).optJSONObject("ai")?.optJSONObject(id) ?: JSONObject()
        val base = (base0?.ifBlank { null } ?: o.optString("base").ifBlank { p.optString("base") }).trimEnd('/')
        val key = key0?.ifBlank { null } ?: key(ctx, id)
        val r = if (p.optString("kind") == "anthropic")
            call("$base/models?limit=100", mapOf("x-api-key" to key, "anthropic-version" to "2023-06-01"), null)
        else call("$base/models", if (key.isNotEmpty()) mapOf("Authorization" to "Bearer $key") else emptyMap(), null)
        if (r.code != 200) throw IOException(err(r))
        val j = JSONObject(r.body)
        val data = j.optJSONArray("data") ?: j.optJSONArray("models") ?: JSONArray()
        val skip = listOf("embed", "tts", "whisper", "dall-e", "image", "audio", "moderation", "transcribe", "realtime", "rerank")
        return (0 until data.length()).map { data.getJSONObject(it).let { m -> m.optString("id").ifBlank { m.optString("name") }.removePrefix("models/") } }
            .filter { id2 -> id2.isNotBlank() && skip.none { id2.lowercase().contains(it) } }.distinct().sorted()
    }
}
