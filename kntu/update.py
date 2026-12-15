"""'New version' check. Each release publishes latest.json on GitHub Releases (see release.py):
  {"version": "1.2", "apk": "...", "zip": "...", "notes_fa": "...", "notes_en": "..."}
"""
import json
import time

import requests

from .common import ROOT, RES, meta_get, meta_set

VERSION = "2.0"


def repo():
    try:
        return json.loads((RES / "release_config.json").read_text(encoding="utf-8")).get("repo", "")
    except Exception:
        return ""


def newer(a, b):
    x = [int(p) if p.isdigit() else 0 for p in str(a).split(".")]
    y = [int(p) if p.isdigit() else 0 for p in str(b).split(".")]
    n = max(len(x), len(y))
    return x + [0] * (n - len(x)) > y + [0] * (n - len(y))


def check(con, force=False):
    """Return the manifest when a newer version exists. Hits the network at most every 6 hours."""
    r = repo()
    if not r:
        return None
    now = int(time.time())
    if force or now - meta_get(con, "update_checked", 0) > 6 * 3600:
        try:
            resp = requests.get(f"https://github.com/{r}/releases/latest/download/latest.json", timeout=20)
            if resp.status_code == 200:
                m = resp.json()
                meta_set(con, "update", m if newer(m.get("version"), VERSION) else None)
            meta_set(con, "update_checked", now)
            con.commit()
        except Exception:
            pass                                     # offline: try next time
    m = meta_get(con, "update", None)
    return m if m and newer(m.get("version"), VERSION) else None


def ping(con, lang="fa"):
    """(title, body, url) once per new version, else None."""
    m = check(con)
    if not m or meta_get(con, "update_notified") == m.get("version"):
        return None
    meta_set(con, "update_notified", m.get("version"))
    con.commit()
    fa = lang == "fa"
    return ((f"نسخه جدید هم‌کلاسی ({m['version']})" if fa else f"Hamkelasi {m['version']} is available"),
            m.get("notes_fa" if fa else "notes_en") or ("برای دانلود بزن" if fa else "Click to download"),
            m.get("zip"))
