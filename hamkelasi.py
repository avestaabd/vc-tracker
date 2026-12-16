"""Entry point of the packaged app (Windows exe, macOS .app, Linux AppImage).

  Hamkelasi                     open the app
  Hamkelasi --sync [all|vc|msgs] background sync (scheduled task / launchd)
  Hamkelasi --join <class> [--now] join an online class
  Hamkelasi --msgs-login <telegram|bale> sign in to a messenger's web page
  Hamkelasi --vc-login <site>   sign in to VC in a Chrome window (sites with a captcha or an unusual login)
  Hamkelasi --vc-report <site> <folder>  save a redacted copy of an unsupported site's pages (student's choice)
  Hamkelasi --selftest          check the bundle loads (used by the build workflow), then exit
"""
import os
import sys

# windowed builds have no console: give print/logging somewhere to write
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")


def main():
    a = sys.argv[1:]
    if a[:1] == ["--sync"]:
        import sync
        sys.exit(sync.main(a[1] if len(a) > 1 else "all"))
    if a[:1] == ["--join"]:
        sys.argv = ["vc_join.py", *a[1:]]
        import vc_join
        sys.exit(vc_join.main() or 0)
    if a[:1] == ["--msgs-login"]:
        from kntu import msgs
        msgs.login(a[1])
        return
    if a[:1] == ["--vc-report"]:
        from kntu import login
        print(login.site_report(a[1].rstrip("/"), a[2]))
        return
    if a[:1] == ["--vc-login"]:
        from kntu import login
        sys.exit(0 if login.browser_signin(a[1].rstrip("/")) else 1)
    if a[:1] == ["--selftest"]:
        import app, sync, vc_join                      # noqa: F401  (all three must import from the bundle)
        from kntu import common, osutil, login, gcal   # noqa: F401
        st = app.Api().get_state()
        ui = common.RES / "ui" / "index.html"
        print("selftest ok", st["version"], st["os"], "ui" if ui.exists() else "NO UI", common.ROOT)
        sys.exit(0 if ui.exists() else 1)
    import app
    app.main()


if __name__ == "__main__":
    main()
