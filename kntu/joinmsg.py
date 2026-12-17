"""One calm sentence when joining an online class fails — what the student can do next, never an
error code or a traceback. Pure on purpose, like health.py and notices.py: no network, no DB, no
UI, so the wording is covered by tests/test_joinmsg.py and mirrored by
android/app/src/main/java/ir/vctracker/app/JoinMessage.kt. Keep the two identical. Casual, no
hamza; «VC» stays — the app calls the site that everywhere, Android included.

The kinds, and when each one is the right line:

  no_room — the class has no room to open (no VC address stored for it)
  login   — the sign-in did not go through: wrong or missing credentials, or the session died
  network — the VC site does not answer (internet down, site down)
  page    — the join page itself answered with an error

Every line ends with the way out that always works: open the class from the VC site itself."""

FA = {
    "no_room": "این کلاس آدرس VC نداره؛ یه بار همگام‌سازی کن یا کلاس رو مستقیم از خود سایت VC باز کن",
    "login": "انگار وارد VC نیستی؛ یه بار دیگه توی تنظیمات وارد شو یا کلاس رو مستقیم از خود سایت VC باز کن",
    "network": "سایت VC الان جواب نمی‌ده؛ اینترنتت رو چک کن و بعداً دوباره امتحان کن، یا کلاس رو مستقیم از خود سایت VC باز کن",
    "page": "صفحه‌ی کلاس خطا داد؛ چند دقیقه بعد دوباره امتحان کن یا کلاس رو مستقیم از خود سایت VC باز کن",
}
EN = {
    "no_room": "This class has no VC address; sync once, or open the class straight from your VC site",
    "login": "Your VC sign-in didn't go through; sign in again in Settings, or open the class straight from your VC site",
    "network": "The VC site isn't answering right now; check your internet and try again later, or open the class straight from your VC site",
    "page": "The class page answered with an error; try again in a few minutes, or open the class straight from your VC site",
}


def message(kind, lang="fa"):
    """One short sentence telling the student what to do after a failed join. Unknown kinds read
    as "page" (the catch-all: something on the class page went wrong), unknown languages as
    English, like health.py."""
    texts = FA if lang == "fa" else EN
    return texts.get(kind) or texts["page"]


def kind_of(exc):
    """Which kind an exception means: a dropped connection — Playwright's net::ERR_*, timeouts,
    refused connections, and the "network:" wrapper Vc.login raises — is "network"; a sign-in
    problem ("VC login failed", "logged in but no sesskey", missing credentials) is "login";
    anything else the join path raises is "page". Used by vc_join.py so a crashed navigation
    never becomes a traceback in front of the student; mirrored by JoinMessage.kindOf."""
    msg = str(exc).lower()
    if msg.startswith("network:") or "net::err" in msg or "timeout" in msg or "connection" in msg:
        return "network"
    if "login failed" in msg or "logged in but" in msg or "credentials" in msg:
        return "login"
    return "page"