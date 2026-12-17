"""Per-site overrides, one small schema-checked file (sites.json): extra room URL patterns and strong
link texts, the schedule-block CSS selector, the login path, a username hint for the wizard, and
notes — keyed by host name or host regex. The loader merges the profile matching the current VC host into room detection and schedule
lookup; a bad file is ignored, so a broken profile can never stop a sync. The bundled copy ships with
the app (kntu/sites.json, mirrored into the Android assets by the build); a once-a-day background
refresh downloads the shared copy into data/sites_cache.json, and the valid cache wins over the bundle."""
import json
import logging
import re
import time
from pathlib import Path
from urllib.parse import urlparse

from . import common

log = logging.getLogger("sites")
BUNDLED = common.RES / "kntu" / "sites.json"
CACHE = common.DATA / "sites_cache.json"
REMOTE = "https://raw.githubusercontent.com/avestaabd/vc-tracker/main/kntu/sites.json"
DAY = 86400

# profile fields that hold one string each; anything else in an entry makes the whole file unusable
TEXT_FIELDS = ("room_url_re", "schedule_selector", "login_path", "notes", "username_hint")


def current_host():
    """Host of the configured VC site ("" when none is configured yet)."""
    try:
        return urlparse(common.BASE).hostname or ""
    except Exception:
        return ""


# path segments that mean "inside the site": a student who copies the address of any page pastes
# a URL whose path starts or ends with one of these, so the path is cut at the first of them and
# the site root remains (case-insensitive; exact segments only, so /mycourse is kept)
ROOT_SEGMENTS = {"login", "my", "course", "mod", "local", "user", "admin", "blocks", "auth",
                 "calendar", "message", "grade", "pluginfile.php", "index.php"}


def normalize_site_url(s):
    """The VC address a student typed or pasted, cleaned up: https:// added when there is no
    scheme, the query and fragment dropped, the path cut at the first Moodle-root segment
    (ROOT_SEGMENTS) so a copied page URL becomes the site root, and trailing slashes removed.
    Prefix paths are kept — Vadana sites live at /CODE paths like vadana01.ec.iau.ir/4051 and
    /moodle installs keep their /moodle. Empty input stays empty, and so does input with no
    host."""
    s = (s or "").strip()
    if not s:
        return ""
    if "://" not in s:
        s = "https://" + s
    p = urlparse(s)
    host = p.hostname or ""
    if not host:
        return ""
    try:
        port = p.port
    except ValueError:
        return ""
    keep = []
    for seg in (p.path or "").split("/"):
        if seg.lower() in ROOT_SEGMENTS:
            break
        keep.append(seg)
    netloc = f"{host}:{port}" if port else host
    return f"{p.scheme}://{netloc}{'/'.join(keep).rstrip('/')}"


def validate(obj):
    """sites.json content -> cleaned {key: profile}, or None when it is not usable (not an object,
    a bad key, a field of the wrong type, an unknown field). Keys are host names or host regexes;
    every field is optional."""
    if not isinstance(obj, dict):
        return None
    out = {}
    for key, prof in obj.items():
        if not isinstance(key, str) or not key.strip() or not isinstance(prof, dict):
            return None
        clean = {}
        for field, value in prof.items():
            if field == "room_texts":
                if not isinstance(value, list) or any(not isinstance(t, str) or not t.strip() for t in value):
                    return None
                clean[field] = [t.strip() for t in value]
            elif field in TEXT_FIELDS:
                if not isinstance(value, str) or not value.strip():
                    return None
                clean[field] = value.strip()
            else:
                return None                      # a field we don't know: not our file, ignore it
        out[key.strip()] = clean
    return out


def _read(path):
    """Validated sites mapping from a file — a bare mapping, or the {"fetched_at", "sites"} cache
    envelope — or None when missing/bad: a bad file is simply skipped."""
    try:
        obj = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None
    if isinstance(obj, dict) and "sites" in obj:
        obj = obj["sites"]
    return validate(obj)


def profile_for(host, bundle=BUNDLED, cache=CACHE):
    """Merged overrides for a host: the exact host key first, then the first host-regex key that
    matches the host. The valid cache wins over the bundle (it comes from the remote and is newer);
    a bad file is skipped. Returns {} when nothing matches."""
    for src in (_read(cache), _read(bundle)):
        if src is None:
            continue
        if host in src:
            return src[host]
        for key, prof in src.items():
            try:
                if re.search(key, host):
                    return prof
            except re.error:
                continue
    return {}


def refresh(cache_path=CACHE, remote=REMOTE, now=None):
    """Download the shared sites.json into the cache, at most once a day, 5 s timeout, silent on
    any failure. Returns True when the cache was rewritten."""
    now = int(time.time()) if now is None else int(now)
    try:
        old = json.loads(Path(cache_path).read_text(encoding="utf-8"))
        age = now - int(old.get("fetched_at", 0)) if isinstance(old, dict) else DAY
        if 0 <= age < DAY:
            return False                          # refreshed within the last day
    except Exception:
        pass
    try:
        import requests
        r = requests.get(remote, timeout=5)
        r.raise_for_status()
        clean = validate(r.json())
        if clean is None:
            log.warning("remote sites.json rejected (bad content); keeping the old cache")
            return False
        tmp = Path(cache_path).with_suffix(".tmp")
        tmp.write_text(json.dumps({"fetched_at": now, "sites": clean}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(cache_path)
        return True
    except Exception as e:
        log.warning("sites refresh failed: %s", e)   # silent to the user; the bundle keeps working
        return False