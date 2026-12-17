"""Background sync: VC + course groups -> data/tracker.db, with desktop notifications.

Run by the 'VC Tracker - sync' scheduled task every 30 minutes, or from the app's Sync button.
  python sync.py            # everything
  python sync.py vc         # VC only
  python sync.py msgs       # Telegram/Bale only
"""
import logging
import sys
import threading
import time

from kntu import common, notices
from kntu.common import db, file_lock, meta_set, notify, fa_date, progress as common_progress

log = logging.getLogger("sync")


def deadline_reminders(con):
    """Once at <= remind_hours and once at <= 3 h, for unsubmitted work — the same warning Android
    gives, in the student's language. The warning key carries the due date, so a moved deadline
    warns again; done/ignore work stays quiet."""
    now = int(time.time())
    lang = common.CONFIG.get("lang", "fa")
    try:
        window = int(common.CONFIG.get("remind_hours", 24))
    except (TypeError, ValueError):
        window = 24
    if window <= 0:
        return []
    out = []
    rows = con.execute("SELECT * FROM items WHERE mod='assign' AND submitted=0 AND due>? "
                       "AND COALESCE(my_status,'') NOT IN ('done','ignore')", (now,)).fetchall()
    for r in rows:
        left = r["due"] - now
        # most urgent level first: the 3 h warning supersedes the early one, so an item that first
        # shows up inside the last 3 h is warned about once, not twice; an early warning keeps the
        # 3 h one available for later
        for tag, limit in (("b", 3 * 3600), ("a", window * 3600)):
            key = f"remind:{tag}:{r['cmid']}:{r['due']}"
            if left <= limit and not con.execute("SELECT 1 FROM meta WHERE key=?", (key,)).fetchone():
                meta_set(con, key, now)
                if tag == "b":
                    meta_set(con, f"remind:a:{r['cmid']}:{r['due']}", now)
                h = max(1, (left + 1800) // 3600)   # whole hours, at least one: «۰ ساعت مانده» helps nobody
                out.append((notices.text("reminder", lang, course=r["course"], hours=h),
                            f"{r['name']} · {fa_date(r['due'])}", r["url"]))
                break
    con.commit()
    return out


def main(what="all"):
    with file_lock("sync", wait=0) as ok:
        if not ok:
            log.info("another sync is running")
            return 0
        con = db()
        news, errors = [], []
        if what in ("all", "vc"):
            from kntu import vc
            try:
                news += vc.sync(con)
                meta_set(con, "vc_offline", None)          # site answered: the calm offline line retires
            except Exception as e:
                log.exception("VC sync failed")
                if vc.is_offline(e):
                    # down or timed out (Vadana often is at night): keep the last good data, show one
                    # calm line, and the next scheduled run tries again — no raw error in the student's face
                    meta_set(con, "vc_offline", int(time.time()))
                else:
                    meta_set(con, "vc_offline", None)
                    errors.append(f"VC: {e}")
        if what in ("all", "msgs"):
            try:
                from kntu import msgs
                common_progress(con, 95, "groups")
                news += msgs.sync(con)
            except Exception as e:
                log.exception("messages sync failed")
                errors.append(f"Groups: {e}")
        news += deadline_reminders(con)
        if what == "all":
            try:
                from kntu import gcal
                gcal.refresh(con)
            except Exception as e:
                log.warning("Google calendar: %s", e)
        if what in ("all", "msgs"):
            try:
                from kntu import summary
                s = summary.build()  # only re-runs when new messages arrived and 2 h have passed
                urgent = s.get("digest", {}).get("urgent", []) if s else []
                if s and s.get("at", 0) > time.time() - 60 and urgent:
                    news.insert(0, (notices.text("needs_attention", common.CONFIG.get("lang", "fa")),
                                    " • ".join(f"{u['course']}: {u['text']}" for u in urgent[:3]), None))
            except Exception as e:
                log.warning("summary failed: %s", e)   # shown inside the summary card, not as a sync error
                from kntu.common import meta_get
                prev = meta_get(con, "summary", {}) or {}
                prev["note"] = str(e)[:200]
                meta_set(con, "summary", prev)
        try:
            from kntu import update, common
            u = update.ping(con, common.CONFIG.get("lang", "fa"))
            if u:
                news.insert(0, u)
        except Exception as e:
            log.warning("update check failed: %s", e)
        common_progress(con, 100, "done")
        meta_set(con, "last_sync", int(time.time()))
        meta_set(con, "last_errors", errors)
        con.commit()
        for title, body, url in news[:8]:
            notify(title, body, url)
        if len(news) > 8:
            notify("VC Tracker", f"{len(news) - 8} more updates; open the app")
        log.info("sync finished: %d updates, errors=%s", len(news), errors)
        if what in ("all", "vc"):
            try:
                from kntu import common, sites
                if common.CONFIG.get("profiles_refresh", True):     # ON by default
                    threading.Thread(target=sites.refresh, name="sites-refresh").start()   # once-a-day remote profile refresh, in the background
            except Exception:
                log.warning("sites profile refresh could not start", exc_info=True)
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "all"))
