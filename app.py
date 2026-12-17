"""VC Tracker: desktop window for VC (Moodle) assignments, classes and course groups."""
import json
import re
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

import webview
from kntu import update

from kntu import common, health, sites
from kntu.common import ROOT, db, fa_date, get_credentials, load_groups, meta_get, save_groups

from kntu import osutil
from kntu.osutil import PYW


class Api:
    def __init__(self):
        self._syncing = False

    # ---------------------------------------------------------------- state
    def gcal_set(self, url):
        """Save the student's Google Calendar secret iCal address and fetch it now. Empty = unlink."""
        from kntu import gcal
        url = (url or "").strip()
        if url and not re.match(r"^(https|webcal)://", url):
            return "bad"
        cfg = dict(common.fresh()); cfg["gcal_ics"] = url; common.save_config(cfg)
        con = common.db()
        try:
            return f"ok:{gcal.refresh(con)}"
        except Exception as e:
            return f"err:{e}"

    def export_ics(self):
        """Write deadlines, exams and classes to Downloads/Hamkelasi.ics, show it, and open Google's import page."""
        from kntu import gcal
        dest = Path.home() / "Downloads" / "Hamkelasi.ics"
        dest.parent.mkdir(exist_ok=True)
        gcal.export_ics(common.db(), dest)
        try:
            osutil.reveal(dest) if hasattr(osutil, "reveal") else (subprocess.Popen(["explorer", "/select,", str(dest)]) if sys.platform == "win32" else None)
        except Exception:
            pass
        webbrowser.open("https://calendar.google.com/calendar/r/settings/export")
        return str(dest)

    def _vc_events(self, con):
        names = {r[0]: r[1] for r in con.execute("SELECT DISTINCT course_id, course FROM items WHERE course_id IS NOT NULL")}
        ev = meta_get(con, "vc_events", []) or []
        for e in ev:
            e["course"] = names.get(e.get("course_id"), "")
        return ev

    def get_state(self):
        common.fresh()
        con = db()
        now = int(time.time())
        items = [dict(r) for r in con.execute("SELECT * FROM items ORDER BY due IS NULL, due")]
        for it in items:
            it["due_fa"] = fa_date(it["due"])
            it["opens_fa"] = fa_date(it["opens"])
            it["new"] = bool(it["first_seen"] and now - it["first_seen"] < 3 * 86400)
        msgs = [dict(r) for r in con.execute(  # newest 200 per chat, so one busy group can't hide the others
            "SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY chat ORDER BY ts DESC) AS rn FROM messages) "
            "WHERE rn <= 200 ORDER BY ts DESC")]
        for m in msgs:
            m["ts_fa"] = fa_date(m["ts"])
        notifs = [dict(r) for r in con.execute("SELECT * FROM notifs ORDER BY ts DESC LIMIT 60")]
        for n in notifs:
            n["ts_fa"] = fa_date(n["ts"])
        rooms = meta_get(con, "online_rooms", [])
        classes = common.CONFIG.get("classes") or {}
        class_cmids = {str(c.get("cmid")) for c in classes.values() if isinstance(c, dict)}
        dismissed = {str(x) for x in (common.CONFIG.get("classes_dismissed") or [])}
        rooms_time = sum(1 for r in rooms
                         if (r.get("guess") and str(r.get("cmid")) not in dismissed)
                         or str(r.get("cmid")) in class_cmids)   # a guess the student dismissed is no nagging
        deadlines = con.execute("SELECT COUNT(*) FROM items WHERE mod='assign' AND due IS NOT NULL "
                                "AND submitted=0 AND COALESCE(my_status,'') NOT IN ('done','ignore')").fetchone()[0]
        vc_courses = meta_get(con, "vc_courses", None)   # written by vc.sync(); old DBs fall back to the items table
        counts = {"courses": len(vc_courses) if isinstance(vc_courses, list)
                  else len({i["course_id"] for i in items if i["course_id"] is not None}),
                  "activities": len(items), "rooms": len(rooms),
                  "rooms_time": rooms_time, "deadlines": deadlines,
                  "assignments": sum(1 for i in items if i.get("mod") == "assign")}
        offline = bool(meta_get(con, "vc_offline", None))   # last sync could not reach the site
        lang = common.CONFIG.get("lang") or "fa"
        health_msg = health.message(counts, lang, offline=offline)
        return {
            "health": counts,
            "health_msg": health_msg,
            # the friendly "what the first sync found" line; the health sentence wins when something looks wrong
            "first_run_msg": None if health_msg else health.first_run(counts, lang),
            "now": now,
            "items": items,
            "messages": msgs,
            "notifs": notifs,
            "groups": load_groups(),
            "schedule": common.CONFIG.get("classes", {}),
            "config": {k: v for k, v in common.CONFIG.items()},
            "rooms": rooms,
            "vc_events": self._vc_events(con),
            "gcal": meta_get(con, "gcal_events", []),
            "gcal_fetched": fa_date(meta_get(con, "gcal_fetched")),
            "courses": [dict(r) for r in con.execute(
                "SELECT DISTINCT course_id, course FROM items WHERE course_id IS NOT NULL ORDER BY course")],
            "setup_needed": not common.CONFIG.get("site_url") or get_credentials()[0] is None,
            "last_sync": fa_date(meta_get(con, "last_sync")),
            "errors": meta_get(con, "last_errors", []),
            "syncing": self._syncing,
            "has_creds": get_credentials()[0] is not None,
            "summary": meta_get(con, "summary", None),
            "version": update.VERSION,
            "repo": update.repo(),
            "device": ("macOS " + __import__("platform").mac_ver()[0]) if osutil.IS_MAC else ("Windows " + __import__("platform").version()),
            "os": "mac" if osutil.IS_MAC else "win",
            "update": update.check(con),
        }

    # ---------------------------------------------------------------- AI providers
    def ai_info(self):
        from kntu import ai
        return {"providers": ai.PROVIDERS, "has_key": {p["id"]: bool(ai.get_key(p["id"])) for p in ai.PROVIDERS}}

    def ai_save(self, pid, key, model, base):
        from kntu import ai
        cfg = dict(common.fresh())
        allai = dict(cfg.get("ai") or {})
        allai[pid] = {"model": (model or "").strip(), "base": (base or "").strip()}
        cfg["ai"] = allai
        cfg["summary_ai"] = pid
        common.save_config(cfg)
        if key and key != "********":
            ai.set_key(pid, key)
        return "ok"

    def ai_models(self, pid, key, base):
        from kntu import ai
        try:
            return {"ok": True, "models": ai.models(pid, base or None, None if key in ("", "********") else key)}
        except Exception as e:
            return {"ok": False, "error": str(e)[:300]}

    def ai_test(self, pid):
        from kntu import ai
        try:
            return ai.test(pid)
        except Exception as e:
            return str(e)[:300]

    def refresh_summary(self):
        from kntu import summary
        try:
            summary.build(force=True)
            return "ok"
        except Exception as e:
            return str(e)

    def sync_now(self, what="all"):
        if self._syncing:
            return False

        def run():
            self._syncing = True
            try:
                osutil.run(osutil.self_cmd("sync", what), cwd=ROOT)
            finally:
                self._syncing = False
        threading.Thread(target=run, daemon=True).start()
        return True

    def is_syncing(self):
        return self._syncing

    def get_progress(self):
        return meta_get(db(), "sync_progress", {}) or {}

    # ---------------------------------------------------------------- assignments
    def set_status(self, cmid, status):
        con = db()
        con.execute("UPDATE items SET my_status=? WHERE cmid=?", (status, cmid))
        con.commit()

    def set_note(self, cmid, note):
        con = db()
        con.execute("UPDATE items SET note=? WHERE cmid=?", (note, cmid))
        con.commit()

    def copy(self, text):
        """Put text on the clipboard (Unicode-safe)."""
        return osutil.copy(text)

    def open_url(self, url):
        webbrowser.open(url)

    def open_folder(self, cmid):
        r = db().execute("SELECT folder FROM items WHERE cmid=?", (cmid,)).fetchone()
        if r and r["folder"]:
            Path(r["folder"]).mkdir(parents=True, exist_ok=True)
            osutil.open_path(r["folder"])

    def start_claude(self, cmid):
        """Open Claude Code in the assignment's folder with a kickoff prompt."""
        con = db()
        r = con.execute("SELECT * FROM items WHERE cmid=?", (cmid,)).fetchone()
        if not r or not r["folder"]:
            return "no folder yet; sync first"
        folder = Path(r["folder"])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "START.md").write_text(
            f"Let's work on this assignment: {r['course']} - {r['name']} (due {fa_date(r['due'])}).\n"
            f"Read ASSIGNMENT.md and everything in files/ first, then summarise what is asked and propose a plan "
            f"before writing anything. Put working files in work/ and the final deliverable in submit/.",
            encoding="utf-8")
        con.execute("UPDATE items SET my_status='doing' WHERE cmid=? AND my_status=''", (cmid,))
        con.commit()
        osutil.open_terminal(folder)
        return "ok"

    # ---------------------------------------------------------------- classes
    def get_autojoin(self):
        return osutil.get_autojoin()

    def set_autojoin(self, key, on):
        return osutil.set_autojoin(key, on)

    def join_now(self, key):
        subprocess.Popen(osutil.self_cmd("join", key, "--now", window=True), cwd=ROOT)
        return True

    # ---------------------------------------------------------------- settings
    def save_settings(self, patch):
        cfg = dict(common.fresh())
        for k in ("lang", "site_url", "login", "student", "summary_ai", "local_model", "course_names",
                  "join_early_min", "stay_after_min", "exams", "gpa", "gpa_prev", "study", "theme", "gcal_ics", "intro_seen",
                  "health_dismissed"):
            if k in patch:
                cfg[k] = patch[k]
        if cfg.get("site_url"):
            u = sites.normalize_site_url(cfg["site_url"])
            if u:
                cfg["site_url"] = u
        common.save_config(cfg)
        return cfg

    def set_login(self, user, pw):
        if not user or not pw:
            return "empty"
        common.set_credentials(user.strip(), pw)
        return "ok"

    @staticmethod
    def _site(u):
        return sites.normalize_site_url(u)

    def login_methods(self, site):
        """Ways in the site's login page offers, so the student can pick theirs."""
        from kntu import login
        try:
            return login.probe(self._site(site))
        except Exception as e:
            return {"error": str(e)[:200]}

    def username_hint(self, site):
        """One small grey line under the wizard's username field: what the student types as the
        username on this site (the sites.json profile's username_hint), or "" when the site has
        none. A pure local lookup — no network, no session, nothing personal."""
        host = urlparse(self._site(site)).hostname or ""
        return sites.profile_for(host).get("username_hint", "")

    def site_check(self, site):
        """Tiny live check for the wizard's address step: does the site answer, does it look like a
        Moodle VC — the doctor's facts, capped at 10 s so the wizard never waits longer than that.
        Only yes/no facts come back: no session key, no personal data, none of the AJAX detail."""
        from kntu import doctor
        site = self._site(site)
        if not site:
            return {"ok": False, "reachable": False, "moodle": False, "error": "no_site"}
        box = {}
        def run():
            try:
                box["f"] = doctor.inspect(site)
            except Exception as e:
                box["e"] = str(e)[:200]
        th = threading.Thread(target=run, daemon=True)
        th.start()
        th.join(10)                       # 10 s cap: a slow site gets a "slow" answer and the wizard moves on
        if th.is_alive():
            return {"ok": False, "reachable": False, "moodle": False, "error": "slow"}
        if "e" in box:
            return {"ok": False, "reachable": False, "moodle": False, "error": box["e"]}
        f = box.get("f") or {}
        return {"ok": bool(f.get("ok")), "reachable": bool(f.get("reachable")),
                "moodle": bool(f.get("moodle")), "error": f.get("error"), "version": f.get("version")}

    def try_login(self, site, user, pw, mode="auto"):
        """Check a login without touching the saved one; save it (and the way that worked) only if it works."""
        from kntu.vc import VC
        site, user = self._site(site), (user or "").strip()
        if not site or not user or not pw:
            return "empty"
        old = common.BASE
        common.BASE = site
        try:
            v = VC()
            v.login(user, pw, mode)
            n = len(v.courses())
        except Exception as e:
            common.BASE = old
            return str(e)[:300]
        cfg = dict(common.fresh())
        cfg["site_url"], cfg["login"], cfg["login_way"] = site, mode, v.way
        common.save_config(cfg)
        common.set_credentials(user, pw)
        return f"ok:{n}"

    def browser_signin(self, site):
        """Sign in in a Chrome window the student controls (captcha, unusual login pages), then check it like try_login."""
        from kntu import login
        from kntu.vc import VC
        site = self._site(site)
        if not site:
            return "empty"
        r = osutil.run(osutil.self_cmd("vc-login", site, window=True), cwd=ROOT, timeout=1000)
        if r.returncode != 0:
            return "cancel"
        old = common.BASE
        common.BASE = site
        try:
            v = VC()
            v.login(mode="browser")
            n = len(v.courses())
        except Exception as e:
            common.BASE = old
            landing = ""
            try:
                landing = json.loads((common.DATA / "vc_cookies.json").read_text(encoding="utf-8")).get("landing", "")
            except Exception:
                pass
            return f"notmoodle: {landing} {str(e)[:200]}"
        cfg = dict(common.fresh())
        cfg["site_url"], cfg["login"], cfg["login_way"] = site, "browser", "browser"
        common.save_config(cfg)
        return f"ok:{n}"

    def site_report(self, site):
        """The student agreed to help add their university: save a redacted copy of its pages and show the file."""
        site = self._site(site)
        out = Path.home() / "Desktop"
        out = out if out.is_dir() else ROOT
        r = osutil.run(osutil.self_cmd("vc-report", site, str(out), window=True), cwd=ROOT, timeout=600,
                       capture_output=True, text=True)
        path = (r.stdout or "").strip().splitlines()[-1:] or [""]
        if r.returncode != 0 or not Path(path[0]).exists():
            return {"ok": False, "error": (r.stderr or "")[-300:]}
        osutil.open_path(out)
        contact = json.loads((common.RES / "release_config.json").read_text(encoding="utf-8")).get("contact", "") \
            if (common.RES / "release_config.json").exists() else ""
        return {"ok": True, "path": path[0], "contact": contact}

    def link_iphone(self):
        """Key for the iPhone web app (university-account users have no password it could use)."""
        from kntu.vc import VC
        try:
            v = VC()
            v.login()
            return {"ok": True, "key": v.mobile_key(), "url": "https://avestaabd.github.io/vc-tracker/"}
        except Exception as e:
            return {"ok": False, "error": str(e)[:300]}

    def test_login(self):
        try:
            from kntu.vc import VC
            v = VC()
            v.login()
            return "ok:" + str(len(v.courses()))
        except Exception as e:
            return str(e)[:300]

    def save_classes(self, classes):
        cfg = dict(common.fresh())
        old = {c.get("cmid") for c in cfg.get("classes", {}).values()}
        new = {c.get("cmid") for c in classes.values()}
        # a class the student removed must not come back on the next sync
        cfg["classes_dismissed"] = sorted(set(cfg.get("classes_dismissed", [])) | {x for x in old - new if x}
                                          - new)
        for c in classes.values():
            c.pop("auto", None)        # saved by the student now, never overwritten
        cfg["classes"] = classes
        common.save_config(cfg)
        return self.install_tasks()

    def install_tasks(self):
        return osutil.install_tasks(dict(common.fresh()))

    # ---------------------------------------------------------------- groups
    def save_groups(self, groups):
        save_groups(groups)
        return load_groups()

    def messenger_login(self, source):
        subprocess.Popen(osutil.self_cmd("msgs-login", source, window=True), cwd=ROOT)
        return True

    def mark_messages_read(self, chat=None):
        con = db()
        if chat:
            con.execute("UPDATE messages SET read=1 WHERE chat=?", (chat,))
        else:
            con.execute("UPDATE messages SET read=1")
            con.execute("UPDATE notifs SET read=1")
        con.commit()


def main():
    api = Api()
    webview.create_window(common.APP_NAME, str(common.RES / "ui" / "index.html"), js_api=api,
                          width=1320, height=880, min_size=(980, 640), background_color="#0b0e1d")
    webview.start()


if __name__ == "__main__":
    main()
