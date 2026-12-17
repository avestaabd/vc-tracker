"""Shared paths, config, database, credentials, dates and notifications."""
import contextlib
import datetime as dt
import json
import logging
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

# Packaged app (PyInstaller): code and ui/ are unpacked to sys._MEIPASS; the student's data lives in ~/Hamkelasi.
FROZEN = bool(getattr(sys, "frozen", False))
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
ROOT = Path(os.environ.get("HAMKELASI_HOME") or Path.home() / "Hamkelasi") if FROZEN else Path(__file__).resolve().parent.parent
ROOT.mkdir(parents=True, exist_ok=True)
DATA = ROOT / "data"
ASSIGN_DIR = ROOT / "assignments"
LOGS = ROOT / "logs"
for d in (DATA, ASSIGN_DIR, LOGS):
    d.mkdir(exist_ok=True)

CONFIG_FILE = ROOT / "config.json"
GROUPS_FILE = ROOT / "groups.json"
DB_PATH = DATA / "tracker.db"
APP_NAME = "هم‌کلاسی"
TASK_PREFIX = "Hamkelasi - " if FROZEN else "VC Tracker - "

DEFAULT_CONFIG = {
    "lang": "fa",                 # "fa" or "en": interface + summary language
    "site_url": "",               # any Moodle site, e.g. https://vc.kntu.ac.ir
    "login": "auto",              # "auto", "sso" (university account page) or "moodle" (normal Moodle form)
    "student": {"name": "", "id": ""},
    "course_names": {},           # Moodle course id -> short name you prefer
    "join_early_min": 2,
    "stay_after_min": 15,
    "classes": {},                # key -> {name, course_id, cmid, mod, days, start, minutes}
    "summary_ai": "auto",         # "auto" (Claude, else local Ollama), "claude", "local", "off"
    "local_model": "qwen3.5:9b",
    "profiles_refresh": True,     # once-a-day background refresh of the sites.json site profiles (kntu/sites.py)
}


def _migrate():
    """First run on an old install: build config.json from schedule.json + old constants."""
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    old = ROOT / "schedule.json"
    if old.exists():
        o = json.loads(old.read_text(encoding="utf-8"))
        cfg["site_url"] = o.get("base_url", "")
        cfg["join_early_min"] = o.get("join_early_min", 2)
        cfg["stay_after_min"] = o.get("stay_after_min", 15)
        cfg["classes"] = {k: dict(v, mod=v.get("mod", "adobeconnect")) for k, v in o.get("courses", {}).items()}
        if "kntu" in cfg["site_url"]:
            cfg["course_names"] = {"13": "Linear Control", "19": "Power Systems 1", "23": "Digital Systems 2",
                                   "82": "Electronics 1", "165": "Eng. Economics", "961": "Quran"}
    return cfg


def load_config():
    if CONFIG_FILE.exists():
        cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    else:
        cfg = _migrate()
        CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, json.loads(json.dumps(v)))
    return cfg


def progress(con, pct, step, name=""):
    """Sync progress for the app's loading bar (read by get_progress / the first-sync screen)."""
    try:
        meta_set(con, "sync_progress", {"pct": int(pct), "step": step, "name": name, "at": int(time.time())})
        con.commit()
    except Exception:
        pass


def save_config(cfg):
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    global CONFIG, BASE, _CFG_MTIME
    CONFIG = cfg
    BASE = cfg["site_url"].rstrip("/")
    _CFG_MTIME = _mtime()


def _mtime():
    try:
        return CONFIG_FILE.stat().st_mtime_ns
    except OSError:
        return 0


def fresh():
    """CONFIG, re-read if another process (the sync) changed config.json since we last read or wrote it."""
    global CONFIG, BASE, _CFG_MTIME
    m = _mtime()
    if m != _CFG_MTIME:
        CONFIG = load_config()
        BASE = CONFIG["site_url"].rstrip("/")
        _CFG_MTIME = m
    return CONFIG


CONFIG = load_config()
BASE = CONFIG["site_url"].rstrip("/")
_CFG_MTIME = _mtime()


def _keyring_fallback():
    """Linux desktops without a password vault (and build servers) get a private file instead of a crash.
    Windows and macOS always have their own vault, so this never runs there."""
    try:
        import keyring
        from keyring.backends import fail
        if not isinstance(keyring.get_keyring(), fail.Keyring):
            return
        from keyring.backend import KeyringBackend
    except Exception:
        return
    path = ROOT / "data" / ".secrets.json"

    class FileKeyring(KeyringBackend):
        priority = 0.5

        def _all(self):
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                return {}

        def _write(self, d):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(d), encoding="utf-8")
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass

        def get_password(self, service, username):
            return self._all().get(f"{service}\n{username}")

        def set_password(self, service, username, password):
            d = self._all(); d[f"{service}\n{username}"] = password; self._write(d)

        def delete_password(self, service, username):
            d = self._all(); d.pop(f"{service}\n{username}", None); self._write(d)

    keyring.set_keyring(FileKeyring())


_keyring_fallback()


def course_name(course_id, fullname):
    """Short name the student chose, else the Moodle name without the [code] suffix."""
    return CONFIG.get("course_names", {}).get(str(course_id)) or re.sub(r"\s*\[.*", "", fullname or "").strip()


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(LOGS / "tracker.log", encoding="utf-8")]
    + ([logging.StreamHandler(sys.stdout)] if sys.stdout else []),
)

IMPORTANT = re.compile(
    r"(امتحان|میان ?ترم|میان‌ترم|پایان ?ترم|کوی?ی?ز|کوئیز|quiz|exam|midterm|final|تمرین|تکلیف|مهلت|deadline|"
    r"لغو|تعطیل|جبرانی|آنلاین|حضوری|مجازی|پروژه|project|نمره|grade|تحویل)", re.I)


# ---------------------------------------------------------------- credentials
def _service():
    from urllib.parse import urlparse
    return "vc-tracker:" + (urlparse(BASE).hostname or "site")


def get_credentials():
    import keyring
    for svc in (_service(), "kntu-vc"):          # "kntu-vc" = credentials saved by older versions
        user = keyring.get_password(svc, "username")
        pw = keyring.get_password(svc, user) if user else None
        if user and pw:
            return user, pw
    return None, None


def set_credentials(user, pw):
    import keyring
    keyring.set_password(_service(), "username", user)
    keyring.set_password(_service(), user, pw)
    (DATA / "vc_session.json").unlink(missing_ok=True)   # a saved sign-in belongs to the old account: never reuse it


# ---------------------------------------------------------------- database
SCHEMA = """
CREATE TABLE IF NOT EXISTS items(
  cmid INTEGER PRIMARY KEY, course_id INTEGER, course TEXT, mod TEXT, name TEXT, url TEXT,
  opens INTEGER, due INTEGER, submitted INTEGER DEFAULT 0, submitted_at TEXT, late_ok INTEGER DEFAULT 0,
  timing TEXT, grade TEXT, my_status TEXT DEFAULT '', note TEXT DEFAULT '', folder TEXT,
  first_seen INTEGER, updated INTEGER, last_checked INTEGER);
CREATE TABLE IF NOT EXISTS messages(
  id TEXT PRIMARY KEY, source TEXT, chat TEXT, sender TEXT, text TEXT, ts INTEGER,
  important INTEGER DEFAULT 0, first_seen INTEGER, read INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS notifs(
  id INTEGER PRIMARY KEY, subject TEXT, text TEXT, url TEXT, ts INTEGER, read INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
"""


def db():
    # The one place every connection opens (sync.py, app.py, the tests). WAL: a reader never blocks
    # the writer and the writer never blocks readers. busy_timeout: a second writer waits up to 30 s
    # for the first instead of failing with "database is locked" — sync can be slow (network inside
    # transactions), and the scheduled task and the app's Sync button can meet here.
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("PRAGMA journal_mode=WAL")
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    cols = {r[1] for r in con.execute("PRAGMA table_info(messages)")}
    for c in ("reply_name", "reply_text"):  # added in 1.3: who/what a message replies to
        if c not in cols:
            con.execute(f"ALTER TABLE messages ADD COLUMN {c} TEXT")
    icols = {r[1] for r in con.execute("PRAGMA table_info(items)")}
    if "last_checked" not in icols:          # when an assignment's page was last fetched: the 3 h window
        con.execute("ALTER TABLE items ADD COLUMN last_checked INTEGER")
    if "reply_name" not in cols:  # Bale replies used to be stored as a "↪ name: text" first line
        for r in con.execute("SELECT id, text FROM messages WHERE text LIKE '↪ %'").fetchall():
            first, _, rest = r["text"].partition("\n")
            name, _, quote = first[2:].partition(": ")
            con.execute("UPDATE messages SET text=?, reply_name=?, reply_text=? WHERE id=?",
                        (rest or first, name.strip() if quote else "", (quote or name).strip(), r["id"]))
        # Bale used to get a random id per page load, so each sync stored copies: drop them and re-key by content
        con.execute("DELETE FROM messages WHERE rowid NOT IN (SELECT MIN(rowid) FROM messages GROUP BY source, chat, sender, ts, text)")
        import hashlib
        for r in con.execute("SELECT rowid, id, sender, ts, text FROM messages WHERE source='bale'").fetchall():
            prefix = r["id"].split(":client-message")[0] if ":client-message" in r["id"] else ":".join(r["id"].split(":")[:2])
            new = prefix + ":" + hashlib.sha1(f"{r['sender']}|{r['ts']}|{r['text']}".encode()).hexdigest()[:20]
            con.execute("UPDATE OR IGNORE messages SET id=? WHERE rowid=?", (new, r["rowid"]))
        con.commit()
    return con


def meta_get(con, key, default=None):
    r = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return json.loads(r[0]) if r else default


def meta_set(con, key, value):
    con.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (key, json.dumps(value, ensure_ascii=False)))


@contextlib.contextmanager
def file_lock(name, wait=0):
    """Cross-process lock using an exclusive lock file. Yields True if acquired."""
    path = DATA / f"{name}.lock"
    deadline = time.time() + wait
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            # stale lock (held longer than 30 min: a sync with the local AI summary can pass 10 min) -> remove; a sync held for less than that is
            # running, and whoever comes next skips quietly with a log line (sync.main)
            if time.time() - path.stat().st_mtime > 1800:
                path.unlink(missing_ok=True)
                continue
            if time.time() >= deadline:
                yield False
                return
            time.sleep(1)
    try:
        yield True
    finally:
        os.close(fd)
        path.unlink(missing_ok=True)


# ---------------------------------------------------------------- groups config
def load_groups():
    if GROUPS_FILE.exists():
        return json.loads(GROUPS_FILE.read_text(encoding="utf-8"))
    return []


def save_groups(groups):
    GROUPS_FILE.write_text(json.dumps(groups, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- Jalali dates
J_MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
            "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def jalali_to_gregorian(jy, jm, jd):
    jy += 1595
    days = -355668 + (365 * jy) + ((jy // 33) * 8) + (((jy % 33) + 3) // 4) + jd
    days += (jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    for gm, ml in enumerate([31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31], 1):
        if gd <= ml:
            break
        gd -= ml
    return gy, gm, gd


def gregorian_to_jalali(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100) + ((gy2 + 399) // 400) + gd + g_d_m[gm - 1]
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    jm = 1 + days // 31 if days < 186 else 7 + (days - 186) // 30
    jd = 1 + (days % 31 if days < 186 else (days - 186) % 30)
    return jy, jm, jd


DATE_RE = re.compile(r"(\d{1,2})\s+(" + "|".join(J_MONTHS) + r")\s+(\d{4})،?\s*(\d{1,2}):(\d{2})\s*(صبح|عصر)")


def parse_fa_datetime(s):
    """'20 مهر 1405، 11:59 عصر' -> unix timestamp (local time)."""
    m = DATE_RE.search((s or "").translate(FA_DIGITS))
    if not m:
        return None
    d, mon, y, hh, mm, ampm = m.groups()
    hh = int(hh) % 12 + (12 if ampm == "عصر" else 0)
    gy, gm, gd = jalali_to_gregorian(int(y), J_MONTHS.index(mon) + 1, int(d))
    return int(dt.datetime(gy, gm, gd, hh, int(mm)).timestamp())


def parse_activity_dates(text):
    """Return (opens, due) from a Moodle activity-dates block."""
    opens = due = None
    for label, chunk in re.findall(r"(باز شده|باز می‌شود|مهلت|بسته شده|بسته می‌شود|موعد)\s*:\s*([^:]+?\d{1,2}:\d{2}\s*(?:صبح|عصر))", text or ""):
        ts = parse_fa_datetime(chunk)
        if label.startswith("باز"):
            opens = ts
        else:
            due = ts
    return opens, due


def fa_date(ts):
    if not ts:
        return ""
    t = dt.datetime.fromtimestamp(ts)
    jy, jm, jd = gregorian_to_jalali(t.year, t.month, t.day)
    if CONFIG.get("lang", "fa") == "fa":
        wd = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"][t.weekday()]
        return f"{wd} {jd} {J_MONTHS[jm - 1]} {t:%H:%M}".translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
    return f"{t:%a} {jd} {J_MONTHS[jm - 1]} {t:%H:%M}"


# ---------------------------------------------------------------- notifications
def notify(title, body, url=None):
    try:
        from kntu.osutil import notify as _n
        _n(APP_NAME, title, body, url)
    except Exception as e:  # never let a toast failure break a sync
        logging.getLogger("notify").warning("toast failed: %s", e)
