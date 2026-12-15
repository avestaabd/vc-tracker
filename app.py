"""VC Tracker: desktop window for VC (Moodle) assignments, classes and course groups."""
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import webview
from kntu import update

from kntu import common
from kntu.common import ROOT, db, fa_date, get_credentials, load_groups, meta_get, save_groups

from kntu import osutil
from kntu.osutil import PYW


class Api:
    def __init__(self):
        self._syncing = False

    # ---------------------------------------------------------------- state
    def get_state(self):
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
        return {
            "now": now,
            "items": items,
            "messages": msgs,
            "notifs": notifs,
            "groups": load_groups(),
            "schedule": common.CONFIG.get("classes", {}),
            "config": {k: v for k, v in common.CONFIG.items()},
            "rooms": meta_get(con, "online_rooms", []),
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
        cfg = dict(common.CONFIG)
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
                osutil.run([sys.executable, str(ROOT / "sync.py"), what], cwd=ROOT)
            finally:
                self._syncing = False
        threading.Thread(target=run, daemon=True).start()
        return True

    def is_syncing(self):
        return self._syncing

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
        subprocess.Popen([PYW, str(ROOT / "vc_join.py"), key, "--now"], cwd=ROOT)
        return True

    # ---------------------------------------------------------------- settings
    def save_settings(self, patch):
        cfg = dict(common.CONFIG)
        for k in ("lang", "site_url", "login", "student", "summary_ai", "local_model", "course_names",
                  "join_early_min", "stay_after_min"):
            if k in patch:
                cfg[k] = patch[k]
        if cfg.get("site_url"):
            u = cfg["site_url"].strip().rstrip("/")
            if not u.startswith("http"):
                u = "https://" + u
            cfg["site_url"] = u
        common.save_config(cfg)
        return cfg

    def set_login(self, user, pw):
        if not user or not pw:
            return "empty"
        common.set_credentials(user.strip(), pw)
        return "ok"

    def test_login(self):
        try:
            from kntu.vc import VC
            v = VC()
            v.login()
            return "ok:" + str(len(v.courses()))
        except Exception as e:
            return str(e)[:300]

    def save_classes(self, classes):
        cfg = dict(common.CONFIG)
        cfg["classes"] = classes
        common.save_config(cfg)
        return self.install_tasks()

    def install_tasks(self):
        return osutil.install_tasks(dict(common.CONFIG))

    # ---------------------------------------------------------------- groups
    def save_groups(self, groups):
        save_groups(groups)
        return load_groups()

    def messenger_login(self, source):
        subprocess.Popen([PYW, "-m", "kntu.msgs", "login", source], cwd=ROOT)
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
    webview.create_window(common.APP_NAME, str(ROOT / "ui" / "index.html"), js_api=api,
                          width=1320, height=880, min_size=(980, 640))
    webview.start()


if __name__ == "__main__":
    main()
