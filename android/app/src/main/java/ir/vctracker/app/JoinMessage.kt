package ir.vctracker.app

/**
 * One calm sentence when joining an online class fails — mirror of kntu/joinmsg.py. Keep the
 * sentences identical; the strings and the exception -> kind cases are shared with the Python
 * suite through tests/vectors/joinmsg.json (JoinMessageTest reads the same file), so the two
 * cannot drift. Casual, no hamza; «VC» stays — the app calls the site that everywhere.
 *
 * The kinds: no_room (the class has no room to open), login (the sign-in did not go through),
 * network (the VC site does not answer), page (the join page itself answered with an error —
 * the catch-all). Every line ends with the way out that always works: open the class from the
 * VC site itself. MainActivity.join shows these as toasts when a join cannot start; WebActivity
 * shows the network line when a page never loads, instead of a dead error screen.
 */
object JoinMessage {
    private val FA = mapOf(
        "no_room" to "این کلاس آدرس VC نداره؛ یه بار همگام‌سازی کن یا کلاس رو مستقیم از خود سایت VC باز کن",
        "login" to "انگار وارد VC نیستی؛ یه بار دیگه توی تنظیمات وارد شو یا کلاس رو مستقیم از خود سایت VC باز کن",
        "network" to "سایت VC الان جواب نمی‌ده؛ اینترنتت رو چک کن و بعداً دوباره امتحان کن، یا کلاس رو مستقیم از خود سایت VC باز کن",
        "page" to "صفحه‌ی کلاس خطا داد؛ چند دقیقه بعد دوباره امتحان کن یا کلاس رو مستقیم از خود سایت VC باز کن")
    private val EN = mapOf(
        "no_room" to "This class has no VC address; sync once, or open the class straight from your VC site",
        "login" to "Your VC sign-in didn't go through; sign in again in Settings, or open the class straight from your VC site",
        "network" to "The VC site isn't answering right now; check your internet and try again later, or open the class straight from your VC site",
        "page" to "The class page answered with an error; try again in a few minutes, or open the class straight from your VC site")

    fun message(kind: String, lang: String = "fa"): String {
        val texts = if (lang == "fa") FA else EN
        return texts[kind] ?: texts.getValue("page")
    }

    /** Which kind an exception means — same rules as kntu/joinmsg.py's kind_of. */
    fun kindOf(e: Exception): String {
        val msg = (e.message ?: e.toString()).lowercase()
        return when {
            msg.startsWith("network:") || "net::err" in msg || "timeout" in msg || "connection" in msg -> "network"
            "login failed" in msg || "logged in but" in msg || "credentials" in msg -> "login"
            else -> "page"
        }
    }
}