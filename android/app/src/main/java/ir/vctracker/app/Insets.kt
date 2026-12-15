package ir.vctracker.app

import android.app.Activity
import android.view.View
import android.webkit.WebView
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat

/** Android 15 draws apps under the status and navigation bars. These keep content clear of them. */
object Insets {
    private val TYPES = WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout()

    /** Main app page: pass the bar sizes to CSS (--sat / --sab) so the header colour can fill the status bar area. */
    fun toCss(act: Activity, web: WebView, lightBars: Boolean = false) {
        var css = ""
        WindowCompat.getInsetsController(act.window, web).isAppearanceLightStatusBars = lightBars
        ViewCompat.setOnApplyWindowInsetsListener(web) { v, ins ->
            val b = ins.getInsets(TYPES); val ime = ins.getInsets(WindowInsetsCompat.Type.ime())
            val d = v.resources.displayMetrics.density
            css = "--sat:${b.top / d}px;--sab:${maxOf(b.bottom, ime.bottom) / d}px;--sal:${b.left / d}px;--sar:${b.right / d}px"
            apply(web, css)
            WindowInsetsCompat.CONSUMED
        }
        web.tag = Runnable { apply(web, css) }       // re-applied when the page finishes loading
    }

    fun reapply(web: WebView) = (web.tag as? Runnable)?.run()

    private fun apply(web: WebView, css: String) {
        if (css.isEmpty()) return
        web.evaluateJavascript("document.documentElement.setAttribute('style', '$css')", null)
    }

    /** Pages we don't control (VC, Telegram, Bale): just pad the view. */
    fun pad(v: View) {
        ViewCompat.setOnApplyWindowInsetsListener(v) { view, ins ->
            val b = ins.getInsets(TYPES); val ime = ins.getInsets(WindowInsetsCompat.Type.ime())
            view.setPadding(b.left, b.top, b.right, maxOf(b.bottom, ime.bottom)); WindowInsetsCompat.CONSUMED
        }
    }
}
