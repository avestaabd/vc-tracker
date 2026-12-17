package ir.vctracker.app

import android.app.Activity
import android.app.DownloadManager
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Environment
import android.webkit.CookieManager
import android.webkit.URLUtil
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast

/** VC pages with the app's login cookies. Anything off the VC site (Adobe Connect / BigBlueButton rooms, outside links) opens in the phone's browser or app. */
class WebActivity : Activity() {
    private lateinit var web: WebView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val base = Uri.parse(intent.getStringExtra("base") ?: "")
        web = WebView(this)
        val box = android.widget.FrameLayout(this).apply { setBackgroundColor(0xFFFFFFFF.toInt()); addView(web) }
        setContentView(box)
        androidx.core.view.WindowCompat.getInsetsController(window, box).isAppearanceLightStatusBars = true
        Insets.pad(box)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.builtInZoomControls = true; web.settings.displayZoomControls = false
        web.webChromeClient = WebChromeClient()
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                val u = req.url
                if ((u.scheme == "http" || u.scheme == "https") && u.host == base.host) return false
                // the VC's own login page (session expired) and its SSO pages stay inside
                if ((u.scheme == "http" || u.scheme == "https") && (u.path ?: "").contains("/auth/")) return false
                try {
                    val i = if (u.scheme == "intent") Intent.parseUri(u.toString(), Intent.URI_INTENT_SCHEME) else Intent(Intent.ACTION_VIEW, u)
                    startActivity(i)
                    if (intent.getStringExtra("url")?.contains("join.php") == true) finish()
                } catch (e: Exception) { Toast.makeText(this@WebActivity, u.toString(), Toast.LENGTH_LONG).show() }
                return true
            }

            override fun onReceivedError(view: WebView, req: WebResourceRequest, error: WebResourceError) {
                if (!req.isForMainFrame) return
                // the page never loaded: one calm line, then back to the app — never a dead error screen
                Toast.makeText(this@WebActivity, JoinMessage.message("network", Store.config(this@WebActivity).optString("lang")), Toast.LENGTH_LONG).show()
                finish()
            }
        }
        web.setDownloadListener { url, ua, disposition, mime, _ ->
            val name = URLUtil.guessFileName(url, disposition, mime)
            val r = DownloadManager.Request(Uri.parse(url))
                .addRequestHeader("Cookie", CookieManager.getInstance().getCookie(url) ?: "")
                .addRequestHeader("User-Agent", ua)
                .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name)
            getSystemService(DownloadManager::class.java).enqueue(r)
            Toast.makeText(this, "⬇ $name", Toast.LENGTH_SHORT).show()
        }
        web.loadUrl(intent.getStringExtra("url") ?: return finish())
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() { if (web.canGoBack()) web.goBack() else finish() }
}
