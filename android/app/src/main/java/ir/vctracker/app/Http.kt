package ir.vctracker.app

import java.io.IOException
import java.net.CookieManager
import java.net.CookiePolicy
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.net.URLEncoder

/** Tiny HTTP client with its own cookie jar; follows redirects by hand so cookies set on every hop are kept. */
class Http {
    val cookies = CookieManager(null, CookiePolicy.ACCEPT_ALL)

    class Resp(val url: String, val code: Int, val body: String)

    fun get(url: String, timeoutMs: Int = 0) = request(url, null, null, timeoutMs)
    fun postForm(url: String, data: Map<String, String>) = request(url,
        data.entries.joinToString("&") { URLEncoder.encode(it.key, "UTF-8") + "=" + URLEncoder.encode(it.value, "UTF-8") },
        "application/x-www-form-urlencoded")
    fun postJson(url: String, json: String, timeoutMs: Int = 0) = request(url, json, "application/json", timeoutMs)

    /** One GET without following redirects: (code, Location header or "", body). */
    fun once(url: String): Triple<Int, String, String> {
        val c = URL(url).openConnection() as HttpURLConnection
        c.instanceFollowRedirects = false; c.connectTimeout = 30000; c.readTimeout = 60000
        c.setRequestProperty("User-Agent", UA)
        cookies.get(URI(url), emptyMap())["Cookie"]?.takeIf { it.isNotEmpty() }?.let { c.setRequestProperty("Cookie", it.joinToString("; ")) }
        val code = c.responseCode
        cookies.put(URI(url), c.headerFields.filterKeys { it != null })
        val loc = c.getHeaderField("Location") ?: ""
        val text = if (code in 300..399) "" else ((if (code >= 400) c.errorStream else c.inputStream)?.bufferedReader()?.use { it.readText() } ?: "")
        c.disconnect()
        return Triple(code, loc, text)
    }

    private fun request(start: String, body0: String?, type0: String?, timeoutMs: Int = 0): Resp {
        var url = start; var body = body0; var type = type0
        for (hop in 0 until 12) {
            val c = URL(url).openConnection() as HttpURLConnection
            c.instanceFollowRedirects = false
            c.connectTimeout = if (timeoutMs > 0) timeoutMs else 30000
            c.readTimeout = if (timeoutMs > 0) timeoutMs else 90000
            c.setRequestProperty("User-Agent", UA)
            c.setRequestProperty("Accept-Language", "fa,en;q=0.8")
            cookies.get(URI(url), emptyMap())["Cookie"]?.takeIf { it.isNotEmpty() }
                ?.let { c.setRequestProperty("Cookie", it.joinToString("; ")) }
            if (body != null) {
                c.requestMethod = "POST"; c.doOutput = true
                c.setRequestProperty("Content-Type", type)
                c.outputStream.use { it.write(body!!.toByteArray()) }
            }
            val code = c.responseCode
            cookies.put(URI(url), c.headerFields.filterKeys { it != null })
            if (code in 300..399) {
                val loc = c.getHeaderField("Location"); c.disconnect()
                if (loc == null) return Resp(url, code, "")
                url = URL(URL(url), loc).toString()
                if (code != 307 && code != 308) { body = null; type = null }
                continue
            }
            val text = (if (code >= 400) c.errorStream else c.inputStream)?.bufferedReader()?.use { it.readText() } ?: ""
            c.disconnect()
            return Resp(url, code, text)
        }
        throw IOException("too many redirects")
    }

    companion object {
        const val UA = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
    }
}
