"""Generic Moodle login: the normal Moodle form, or a university account (OAuth2 / SSO / Keycloak / CAS) page.

Two flavours share one strategy:
  * requests_login(session, base, user, pw, mode)  - used by sync (fast, no browser)
  * browser_login(page, base, user, pw, mode)      - used by the class auto-joiner (Playwright)
mode: "auto" tries the university-account button first when the site has one, then the Moodle form.
mode "browser": the student signs in themself in a Chrome window (captcha, odd login pages); the app keeps
that window's cookies in data/vc_cookies.json and refreshes them from the same Chrome profile when they expire.

  python -m kntu.login <site>    # opens the Chrome window for that sign-in
"""
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

SSO_SEL = 'a[href*="auth/oauth2/login.php"], a[href*="auth/cas"], a[href*="auth/shibboleth"], a[href*="auth/saml2"]'
USER_NAMES = ("username", "user", "email", "login", "j_username", "uname", "userid")


def logged_in(url, base):
    u, b = urlparse(url), urlparse(base)
    p = u.path.lower()
    return u.hostname == b.hostname and "login" not in p and "/cas/" not in p   # also custom pages like /local/vadanalogin/


def _order(mode, has_sso, pref=None):
    if mode == "moodle" or not has_sso:
        return ["moodle"]
    if mode == "sso":
        return ["sso"]
    return ["moodle", "sso"] if pref == "moodle" else ["sso", "moodle"]   # auto: the way that worked last time first


def probe(base, session=None):
    """Which ways in a Moodle site offers: {"moodle": bool, "sso": bool, "sso_label": text on the
    SSO button, "moodle_site": bool}. moodle_site says whether the address looks like a Moodle VC
    at all: the login page offers a form or an SSO button, or Moodle's M.cfg is on the page — the
    login page itself usually carries it, and so does the home page."""
    import requests
    s = session or requests.Session()
    s.headers.setdefault("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36")
    r = s.get(f"{base}/login/index.php", timeout=30)
    soup = BeautifulSoup(r.text, "html.parser")
    sso = soup.select_one(SSO_SEL)
    has_pw = bool(soup.select_one("input[name=password], input[type=password]"))
    looks = has_pw or sso is not None or "M.cfg" in r.text
    if not looks:
        try:                                          # no form on the login page: the home page may still be Moodle
            looks = "M.cfg" in s.get(base, timeout=30).text
        except Exception:
            pass
    return {"moodle": has_pw, "sso": bool(sso),
            "sso_label": sso.get_text(" ", strip=True)[:60] if sso else "",
            "moodle_site": looks}


# ---------------------------------------------------------------- requests
def _fill_form(form, page_url, user, pw):
    data = {}
    for inp in form.find_all("input"):
        name = inp.get("name")
        if not name:
            continue
        t = (inp.get("type") or "text").lower()
        if t == "password":
            data[name] = pw
        elif t in ("text", "email") and (name.lower() in USER_NAMES or not any(k in data for k in USER_NAMES)):
            data[name] = user if (name.lower() in USER_NAMES or t == "email") else inp.get("value", "")
        elif t in ("hidden", "submit") or inp.get("value") is not None:
            if t != "checkbox":
                data[name] = inp.get("value", "")
    if not any(v == user for v in data.values()):          # no recognised name: first text field is the username
        first = form.find("input", attrs={"type": re.compile("text|email", re.I)})
        if first and first.get("name"):
            data[first["name"]] = user
    return urljoin(page_url, form.get("action") or page_url), data


def _password_form(soup):
    """The form that really holds the password box. /login/index.php can redirect to a custom page
    (like /local/vadanalogin/) that wraps Moodle's form in its own markup, and the page may hold
    other forms before it (guest login, search)."""
    for f in soup.find_all("form"):
        if any((i.get("type") or "text").lower() == "password" for i in f.find_all("input")):
            return f
    return None


def _moodle_form_login(s, base, login_path, user, pw):
    """Submit the credentials the way the page itself does: wherever the login URL landed, fill the
    form that holds the password box (username by the usual names, every hidden field like
    logintoken kept) and post to that form's own action. Falls back to the plain Moodle POST when
    the page has no parseable form."""
    page = s.get(f"{base}{login_path}", timeout=30)
    soup = BeautifulSoup(page.text, "html.parser")
    form = _password_form(soup)
    if not form:
        token = soup.select_one("input[name=logintoken]")
        return s.post(f"{base}{login_path}", timeout=30, data={
            "username": user, "password": pw, "logintoken": token["value"] if token else ""})
    action, data = _fill_form(form, page.url, user, pw)
    return s.post(action, data=data, timeout=30)


def _autosubmit(s, r):
    """Follow up to 3 SAML/redirect pages that only contain hidden fields."""
    for _ in range(3):
        soup = BeautifulSoup(r.text, "html.parser")
        form = soup.find("form")
        if not form or form.find("input", attrs={"type": "password"}) or not form.find("input", attrs={"type": "hidden"}):
            return r
        action = urljoin(r.url, form.get("action") or r.url)
        r = s.post(action, data={i["name"]: i.get("value", "") for i in form.find_all("input") if i.get("name")}, timeout=30)
    return r


def requests_login(s, base, user, pw, mode="auto", pref=None):
    """Log a requests.Session in. Returns the final response; raises RuntimeError on failure.
    A dropped connection is retried once and reported as "network: ..." so the app never calls it a wrong password."""
    import requests
    for attempt in (1, 2):
        try:
            return _requests_login(s, base, user, pw, mode, pref)
        except requests.RequestException as e:
            if attempt == 2:
                raise RuntimeError(f"network: could not reach {urlparse(base).hostname} ({type(e).__name__})")
            time.sleep(2)


def _login_path(base):
    """The site's login page: the sites.json profile's login_path when it has one, else Moodle's default."""
    from . import sites
    return sites.profile_for(urlparse(base).hostname or "").get("login_path", "/login/index.php")


def _requests_login(s, base, user, pw, mode, pref):
    login_path = _login_path(base)
    r = s.get(f"{base}{login_path}", timeout=30)
    if logged_in(r.url, base):
        return r
    soup = BeautifulSoup(r.text, "html.parser")
    sso = soup.select_one(SSO_SEL)
    tried = []
    for way in _order(mode, bool(sso), pref):
        if way == "sso":
            r2 = s.get(urljoin(r.url, sso["href"]), timeout=30)
            form = _password_form(BeautifulSoup(r2.text, "html.parser"))
            if not form:
                tried.append("university-account page has no password form")
                continue
            action, data = _fill_form(form, r2.url, user, pw)
            r2 = _autosubmit(s, s.post(action, data=data, timeout=30))
        else:
            r2 = _moodle_form_login(s, base, login_path, user, pw)
        if logged_in(r2.url, base):
            s.login_way = way                  # which method worked: "sso" or "moodle"
            return r2
        tried.append(f"{'university account' if way == 'sso' else 'Moodle form'} rejected the username/password")
    raise RuntimeError("VC login failed: " + "; ".join(tried))


# ---------------------------------------------------------------- browser (Playwright)
def browser_login(page, base, user, pw, mode="auto"):
    if mode == "browser":                      # cookies from the student's own Chrome sign-in
        page.context.add_cookies(saved_cookies(base))
        page.goto(f"{base}/my/", wait_until="domcontentloaded")
        return logged_in(page.url, base)
    page.goto(f"{base}/login/index.php", wait_until="domcontentloaded")
    if logged_in(page.url, base):
        return True
    has_sso = page.locator(SSO_SEL).count() > 0
    for way in _order(mode, has_sso):
        if way == "sso":
            page.locator(SSO_SEL).first.click()
        else:
            page.goto(f"{base}/login/index.php", wait_until="domcontentloaded")
        pwd = page.locator("input[type=password]").first
        pwd.wait_for(timeout=60000)
        usr = page.locator(",".join(f"input[name={n}]" for n in USER_NAMES) + ",input[type=email]").first
        if not usr.count():
            usr = page.locator("input[type=text]").first
        usr.fill(user)
        pwd.fill(pw)
        pwd.press("Enter")
        try:
            page.wait_for_url(lambda u: logged_in(u, base), timeout=60000)
            return True
        except Exception:
            continue
    return False


# ---------------------------------------------------------------- the student's own sign-in in Chrome
def _paths():
    from .common import DATA
    return DATA / "vc-profile", DATA / "vc_cookies.json"


def _open(p, headless):
    """Chrome if it is installed, else Edge, else Playwright's own Chromium."""
    profile, _ = _paths()
    err = None
    for channel in ("chrome", "msedge", None):
        try:
            return p.chromium.launch_persistent_context(
                str(profile), channel=channel, headless=headless, no_viewport=not headless,
                args=["--disable-blink-features=AutomationControlled"])
        except Exception as e:
            err = e
    raise RuntimeError(f"nobrowser: install Google Chrome, then try again ({type(err).__name__})")


def _save(ctx, base, page):
    _, path = _paths()
    path.write_text(json.dumps({"base": base, "at": int(time.time()), "landing": page.url,
                                "cookies": ctx.cookies()}), encoding="utf-8")


def saved_cookies(base):
    _, path = _paths()
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return d["cookies"] if d.get("base") == base else []


def load_cookies(s, base):
    """Put the saved Chrome sign-in into a requests.Session. False when there is none for this site."""
    ck = saved_cookies(base)
    for c in ck:
        s.cookies.set(c["name"], c["value"], domain=c.get("domain", "").lstrip("."), path=c.get("path", "/"))
    return bool(ck)


# ------------------------------------------------------- the requests login's own session
def _session_path():
    from .common import DATA
    return DATA / "vc_session.json"


def save_session_cookies(s, base):
    """Remember a requests login's cookies, so the next sync can try them with one cheap
    authenticated request before going through the full login flow again. The values stay in the
    app's data folder — like the browser sign-in's vc_cookies.json — and are never logged."""
    _session_path().write_text(json.dumps({"base": base, "at": int(time.time()),
                                           "cookies": [{"name": c.name, "value": c.value,
                                                         "domain": c.domain, "path": c.path}
                                                        for c in s.cookies]}), encoding="utf-8")


def load_session_cookies(s, base):
    """Put the saved requests-login cookies into a requests.Session. False when there is none for
    this site. Cookie values are never printed or logged."""
    try:
        d = json.loads(_session_path().read_text(encoding="utf-8"))
    except Exception:
        return False
    if d.get("base") != base or not d.get("cookies"):
        return False
    for c in d["cookies"]:
        s.cookies.set(c["name"], c["value"], domain=(c.get("domain") or "").lstrip("."), path=c.get("path") or "/")
    return True


def browser_signin(base, headless=False, wait=900):
    """Open the site's login page in Chrome and wait until the student is signed in (or closes the window).
    headless=True: a quiet retry with the same profile, for when the saved session has expired."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = _open(p, headless)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            r = page.goto(f"{base}/login/index.php", wait_until="domcontentloaded", timeout=60000)
            if r is not None and r.status == 404:           # not Moodle: its own front page has the login
                page.goto(base, wait_until="domcontentloaded", timeout=60000)
        except Exception:
            pass
        end = time.time() + (25 if headless else wait)
        ok = False
        while time.time() < end:
            try:
                if page.is_closed():
                    break
                if logged_in(page.url, base) and page.locator("input[type=password]").count() == 0:
                    page.wait_for_load_state("networkidle", timeout=15000)
                    ok = True
                    break
                page.wait_for_timeout(1000)    # lets Playwright see the page move on (time.sleep would not)
            except Exception:
                time.sleep(1)
        if ok:
            _save(ctx, base, page)
        try:
            ctx.close()
        except Exception:
            pass
        return ok


# ---------------------------------------------------------------- site report (only when the student agrees)
_KEYS = re.compile(r"class|course|lesson|exam|assign|calendar|schedule|lms|vc|virtual|کلاس|درس|تکلیف|آزمون|امتحان|برنامه|مجازی|تقویم|فعالیت", re.I)


def _redact(html):
    """Keep the page's structure and labels; mask what identifies the student."""
    html = re.sub(r"<script\b.*?</script>", "", html, flags=re.S | re.I)
    html = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email]", html)
    html = re.sub(r"[0-9\u06F0-\u06F9\u0660-\u0669]{5,}", lambda m: "#" * len(m.group()), html)   # IDs, phones
    html = re.sub(r'(value|data-[\w-]+)="[^"]{3,}"', r'\1="[x]"', html)
    html = re.sub(r"([?&][\w.-]+=)[^&\"'\s]{16,}", r"\1[x]", html)                                  # tokens in links
    return html


def report_readme(host, urls, checks=None):
    """The site report's README.txt: what was saved and the page list, the masking note, and —
    when given — what the app's own doctor checks saw, so the developer sees right away what
    works on the site. checks are the doctor's lines: no personal data in them."""
    txt = (f"Hamkelasi site report for {host}\nPages: {len(urls)}\n" +
           "\n".join(re.sub(r"([?&][\w.-]+=)[^&]{16,}", r"\1[x]", u) for u in urls) +
           "\n\nNumbers of 5+ digits, emails and form values are masked. Scripts are removed.\n")
    if checks:
        txt += "\nWhat the app's own checks saw (no personal data):\n" + "\n".join(checks) + "\n"
    return txt


def site_report(base, out_dir, pages=12):
    """Signed in already (browser_signin): save the landing page and the class/course pages it links to, redacted,
    into one zip the student can send to the developer. Returns the zip's path."""
    import zipfile
    from playwright.sync_api import sync_playwright
    _, path = _paths()
    landing = json.loads(path.read_text(encoding="utf-8")).get("landing") or base
    host = urlparse(base).hostname
    out = Path(out_dir) / f"Hamkelasi-site-{host}-{time.strftime('%Y%m%d')}.zip"
    with sync_playwright() as p, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        ctx = _open(p, True)
        ctx.add_cookies(saved_cookies(base))
        page = ctx.new_page()
        seen, queue, urls = set(), [landing], []
        while queue and len(urls) < pages:
            u = queue.pop(0)
            if u in seen:
                continue
            seen.add(u)
            try:
                page.goto(u, wait_until="networkidle", timeout=45000)
            except Exception:
                continue
            if not logged_in(page.url, base):
                continue
            n = len(urls)
            urls.append(page.url)
            z.writestr(f"page{n:02d}.html", _redact(page.content()))
            for frame in page.frames[1:4]:               # many portals put the real page in an iframe
                try:
                    z.writestr(f"page{n:02d}_frame{page.frames.index(frame)}.html", _redact(frame.content()))
                except Exception:
                    pass
            links = page.eval_on_selector_all("a[href]", "as => as.map(a => [a.href, (a.innerText||'').trim()])")
            for href, text in links:
                if urlparse(href).hostname == host and href not in seen and _KEYS.search(href + " " + text):
                    queue.append(href.split("#")[0])
        from . import common, doctor                  # lazy: doctor imports this module
        try:                                          # the doctor's quiet summary, for the developer
            checks = doctor.check(base, lang=common.CONFIG.get("lang", "fa"))[0]
        except Exception:
            checks = []
        z.writestr("README.txt", report_readme(host, urls, checks))
        ctx.close()
    return out


if __name__ == "__main__":
    import sys
    if sys.argv[1] == "--report":
        print(site_report(sys.argv[2].rstrip("/"), sys.argv[3]))
        sys.exit(0)
    sys.exit(0 if browser_signin(sys.argv[1].rstrip("/")) else 1)
