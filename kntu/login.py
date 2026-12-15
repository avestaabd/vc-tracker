"""Generic Moodle login: the normal Moodle form, or a university account (OAuth2 / SSO / Keycloak / CAS) page.

Two flavours share one strategy:
  * requests_login(session, base, user, pw, mode)  - used by sync (fast, no browser)
  * browser_login(page, base, user, pw, mode)      - used by the class auto-joiner (Playwright)
mode: "auto" tries the university-account button first when the site has one, then the Moodle form.
"""
import re
import time
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

SSO_SEL = 'a[href*="auth/oauth2/login.php"], a[href*="auth/cas"], a[href*="auth/shibboleth"], a[href*="auth/saml2"]'
USER_NAMES = ("username", "user", "email", "login", "j_username", "uname", "userid")


def logged_in(url, base):
    u, b = urlparse(url), urlparse(base)
    return u.hostname == b.hostname and "/login/" not in u.path


def _order(mode, has_sso, pref=None):
    if mode == "moodle" or not has_sso:
        return ["moodle"]
    if mode == "sso":
        return ["sso"]
    return ["moodle", "sso"] if pref == "moodle" else ["sso", "moodle"]   # auto: the way that worked last time first


def probe(base, session=None):
    """Which ways in a Moodle site offers: {"moodle": bool, "sso": bool, "sso_label": text on the SSO button}."""
    import requests
    s = session or requests.Session()
    s.headers.setdefault("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0 Safari/537.36")
    r = s.get(f"{base}/login/index.php", timeout=30)
    soup = BeautifulSoup(r.text, "html.parser")
    sso = soup.select_one(SSO_SEL)
    return {"moodle": bool(soup.select_one("input[name=password], input[type=password]")),
            "sso": bool(sso), "sso_label": sso.get_text(" ", strip=True)[:60] if sso else ""}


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


def _requests_login(s, base, user, pw, mode, pref):
    r = s.get(f"{base}/login/index.php", timeout=30)
    if logged_in(r.url, base):
        return r
    soup = BeautifulSoup(r.text, "html.parser")
    sso = soup.select_one(SSO_SEL)
    tried = []
    for way in _order(mode, bool(sso), pref):
        if way == "sso":
            r2 = s.get(urljoin(r.url, sso["href"]), timeout=30)
            form = next((f for f in BeautifulSoup(r2.text, "html.parser").find_all("form")
                         if f.find("input", attrs={"type": "password"})), None)
            if not form:
                tried.append("university-account page has no password form")
                continue
            action, data = _fill_form(form, r2.url, user, pw)
            r2 = _autosubmit(s, s.post(action, data=data, timeout=30))
        else:
            page = s.get(f"{base}/login/index.php", timeout=30)
            token = BeautifulSoup(page.text, "html.parser").select_one("input[name=logintoken]")
            r2 = s.post(f"{base}/login/index.php", timeout=30, data={
                "username": user, "password": pw, "logintoken": token["value"] if token else ""})
        if logged_in(r2.url, base):
            s.login_way = way                  # which method worked: "sso" or "moodle"
            return r2
        tried.append(f"{'university account' if way == 'sso' else 'Moodle form'} rejected the username/password")
    raise RuntimeError("VC login failed: " + "; ".join(tried))


# ---------------------------------------------------------------- browser (Playwright)
def browser_login(page, base, user, pw, mode="auto"):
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
