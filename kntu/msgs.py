"""Read course groups from Telegram Web and Bale Web using a browser profile only this app uses.

  python -m kntu.msgs login telegram   # opens a window: scan the QR code with your phone, then close it
  python -m kntu.msgs login bale
  python -m kntu.msgs debug telegram "<chat title>"   # dumps page HTML to logs/ for troubleshooting
"""
import hashlib
import logging
import re
import sys
import time

from playwright.sync_api import sync_playwright

from .common import DATA, IMPORTANT, LOGS, file_lock, load_groups, save_groups

log = logging.getLogger("msgs")
PROFILE = DATA / "web-profile"
URLS = {"telegram": "https://web.telegram.org/k/", "bale": "https://web.bale.ai/"}
KEEP = 40  # newest messages to read per chat per sync


def _browser(p, headless=True):
    return p.chromium.launch_persistent_context(
        str(PROFILE), channel="chrome", headless=headless, no_viewport=not headless,
        viewport={"width": 1400, "height": 1000} if headless else None,
        args=["--disable-blink-features=AutomationControlled"])


def login(source):
    """Open a visible window for the user to log in; returns when they close it."""
    with file_lock("web-profile", wait=120) as ok:
        if not ok:
            raise RuntimeError("A sync is using the messenger profile; try again in a minute.")
        with sync_playwright() as p:
            ctx = _browser(p, headless=False)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(URLS[source])
            page.wait_for_event("close", timeout=0)
            ctx.close()


# ------------------------------------------------------------------ Telegram Web K
TG_READ_JS = r"""
(keep) => {
  const out = []; let lastName = '';
  const bubbles = [...document.querySelectorAll('.bubbles .bubble[data-mid]')].slice(-keep);
  for (const b of bubbles) {
    if (b.classList.contains('service')) continue;
    const nameEl = [...b.querySelectorAll('.name .peer-title, .colored-name .peer-title, .name')].find(e => !e.closest('.reply, .quote'));
    if (nameEl && nameEl.innerText.trim()) lastName = nameEl.innerText.trim().replace(/^Forwarded from\s*/i, 'fwd: ').replace(/\s+/g, ' ');
    let msg = b.querySelector('.translatable-message') || b.querySelector('.message');
    const rep = b.querySelector('.reply');
    const repName = rep ? ((rep.querySelector('.reply-title, .name') || {}).innerText || '').trim() : '';
    const repText = rep ? ((rep.querySelector('.reply-subtitle, .reply-content') || {}).innerText || '').trim() : '';
    if (msg) { msg = msg.cloneNode(true); msg.querySelectorAll('.time, .reactions, .reply-markup, .bubble-call, .reply').forEach(x => x.remove()); }
    let text = msg ? msg.innerText : '';
    text = text.replace(/\n?\d{1,2}:\d{2}\s*(AM|PM)?\s*$/i, '').trim();
    const doc = b.querySelector('.document-name, .audio-title');
    if (doc) text = (text ? text + '\n' : '') + '[file] ' + doc.innerText.trim();
    if (!text && b.querySelector('img.media-photo, .media-photo')) text = '[photo]';
    if (!text) continue;
    out.push({mid: b.dataset.mid, ts: parseInt(b.dataset.timestamp || '0'), sender: lastName, text,
              reply_name: repName, reply_text: repText.slice(0, 300)});
  }
  const pin = document.querySelector('.pinned-message .pinned-message-subtitle, .pinned-container .pinned-message-subtitle');
  if (pin && pin.innerText.trim()) out.push({mid: 'pin:' + pin.innerText.trim().slice(0, 60), ts: 0, sender: '📌 pinned', text: pin.innerText.trim()});
  return out;
}
"""


def tg_open_chat(page, g):
    page.goto("about:blank")  # force a real reload; hash-only navigation keeps the previous chat's bubbles
    if g.get("peer"):
        page.goto(URLS["telegram"] + "#" + g["peer"])
    else:
        page.goto(URLS["telegram"])
        page.wait_for_selector(".chatlist-chat", timeout=60000)
        box = page.locator(".input-search input").first
        box.click()
        box.fill(g["title"])
        page.wait_for_timeout(2500)
        page.locator(".search-super-content-chats .chatlist-chat, .chatlist-chat", has_text=g["title"]).first.click()
    page.wait_for_selector(".bubbles .bubble[data-mid]", timeout=60000)
    page.wait_for_timeout(1500)
    m = re.search(r"#(-?\d+|@\w+)", page.url)
    if m and not g.get("peer"):
        g["peer"] = m.group(1)
    return page.evaluate(TG_READ_JS, KEEP)


# ------------------------------------------------------------------ Bale Web
BALE_READ_JS = r"""
(keep) => {
  const C = n => `[data-sentry-component="${n}"]`;
  const out = []; let lastSender = '';
  for (const m of [...document.querySelectorAll('.message-item[data-sid]')].slice(-keep)) {
    const s = m.querySelector(C('SenderFC'));
    if (s && s.innerText.trim()) lastSender = s.innerText.trim();
    const quote = m.querySelector(C('Preview'));
    const parts = [...m.querySelectorAll(C('NewTextContainerFC'))].filter(t => !(quote && quote.contains(t))).map(t => t.innerText.trim());
    let text = parts.join('\n');
    if (!text && m.querySelector('img, video')) text = '[media]';
    if (!text && m.querySelector('[data-sentry-component*="File"], [data-sentry-component*="Document"]')) text = '[file]';
    if (!text) continue;
    let repName = '', repText = '';
    if (quote) { const q = quote.innerText.trim().split(/\n+/); repName = q.length > 1 ? q[0].trim() : ''; repText = (q.length > 1 ? q.slice(1) : q).join(' ').trim().slice(0, 300); }
    out.push({mid: m.dataset.sid, ts: Math.floor(parseInt(m.dataset.date || '0') / 1000), sender: lastSender, text,
              reply_name: repName, reply_text: repText});
  }
  const pin = document.querySelector(C('PinPeerToolbarFC'));
  if (pin) {
    const t = [...pin.querySelectorAll(C('NewTextContainerFC'))].map(x => x.innerText.trim()).join('\n');
    if (t) out.push({mid: 'pin:' + t.slice(0, 60), ts: 0, sender: '📌 pinned', text: t});
  }
  return out;
}
"""


def bale_open_chat(page, g):
    if g.get("peer"):
        page.goto(g["peer"])
    else:
        page.goto(URLS["bale"])
        page.wait_for_timeout(5000)
        page.get_by_text(g["title"], exact=False).first.click()
    page.wait_for_selector(".message-item[data-sid]", timeout=60000)
    page.wait_for_timeout(2000)
    if "uid=" in page.url and not g.get("peer"):
        g["peer"] = page.url
    return page.evaluate(BALE_READ_JS, KEEP)


# ------------------------------------------------------------------ sync
def sync(con):
    groups = [g for g in load_groups() if g.get("enabled", True)]
    if not groups:
        return []
    news = []
    with file_lock("web-profile", wait=0) as ok:
        if not ok:
            log.info("messenger profile busy, skipping")
            return []
        with sync_playwright() as p:
            ctx = _browser(p, headless=True)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for g in groups:
                opener = tg_open_chat if g["source"] == "telegram" else bale_open_chat
                try:
                    try:
                        msgs = opener(page, g)
                    except Exception:
                        if not g.get("peer"):
                            raise
                        g.pop("peer")  # saved link stopped working: find the chat by name again
                        msgs = opener(page, g)
                except Exception as e:
                    log.warning("%s/%s failed: %s", g["source"], g["title"], str(e).splitlines()[0])
                    g["error"] = str(e).splitlines()[0][:200]
                    continue
                g.pop("error", None)
                g["last_ok"] = int(time.time())
                for m in msgs:
                    mid = m["mid"]
                    if not mid or mid.startswith("client-message") or g["source"] == "bale":
                        # Bale gives messages a random id on every page load: identify by sender + time + text
                        mid = hashlib.sha1(f"{m['sender']}|{m['ts']}|{m['text']}".encode()).hexdigest()[:20]
                    key = f"{g['source']}:{g['title']}:{mid}"
                    rn, rt = m.get("reply_name") or "", m.get("reply_text") or ""
                    old = con.execute("SELECT reply_name, reply_text FROM messages WHERE id=?", (key,)).fetchone()
                    if old:
                        if (rn or rt) and not (old["reply_name"] or old["reply_text"]):  # backfill replies on older rows
                            con.execute("UPDATE messages SET reply_name=?, reply_text=?, text=? WHERE id=?", (rn, rt, m["text"], key))
                        continue
                    imp = 1 if IMPORTANT.search(m["text"]) else 0
                    con.execute("INSERT INTO messages(id, source, chat, sender, text, ts, important, first_seen, read, reply_name, reply_text) "
                                "VALUES(?,?,?,?,?,?,?,?,0,?,?)",
                                (key, g["source"], g.get("label") or g["title"], m["sender"], m["text"],
                                 m["ts"] or int(time.time()), imp, int(time.time()), rn, rt))
                    if g.get("seeded"):  # don't flood notifications on the first read of a chat
                        if imp or g.get("notify_all"):
                            news.append((f"{g.get('label') or g['title']}", f"{m['sender']}: {m['text']}", None))
                g["seeded"] = True
                con.commit()
            ctx.close()
    # persist peers / status back to groups.json
    allg = load_groups()
    for g in allg:
        for s in groups:
            if g["source"] == s["source"] and g["title"] == s["title"]:
                g.update(s)
    save_groups(allg)
    return news


def debug(source, title):
    with sync_playwright() as p:
        ctx = _browser(p, headless=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(URLS[source])
        page.wait_for_timeout(8000)
        try:
            page.get_by_text(title, exact=False).first.click()
            page.wait_for_timeout(5000)
        except Exception as e:
            print("click failed:", e)
        (LOGS / f"debug_{source}.html").write_text(page.content(), encoding="utf-8")
        page.screenshot(path=str(LOGS / f"debug_{source}.png"))
        ctx.close()
    print("wrote", LOGS / f"debug_{source}.html")


if __name__ == "__main__":
    cmd, src = sys.argv[1], sys.argv[2]
    if cmd == "login":
        login(src)
    elif cmd == "debug":
        debug(src, sys.argv[3])
