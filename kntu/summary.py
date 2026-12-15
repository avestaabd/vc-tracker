"""AI digest of what matters: group messages + VC deadlines/news -> short summary.

Runs through the Claude Code CLI (`claude -p`) on the user's existing Claude login, so no API key is needed.
Model: Claude Haiku 5.5. It understands informal Persian well and is the cheapest current model.
Change MODEL to "sonnet" for deeper reading at about 20x the cost.
"""
import json
from pathlib import Path
import sys
import logging
import shutil
import subprocess
import tempfile
import time

from . import common
from .common import db, fa_date, meta_get, meta_set

log = logging.getLogger("summary")
MODEL = "haiku"
MIN_GAP = 2 * 3600  # auto-refresh at most every 2 h, and only when something new arrived

SYSTEM = """You summarise a university student's course updates. Input: Persian/English messages from course Telegram/Bale groups and VC (Moodle) data.
{LANG_RULE}
Output ONLY JSON: {"urgent": [..], "deadlines": [..], "exams": [..], "classes": [..], "other": [..]}.
Each item: {"course": str, "text": str (one short sentence, include the date/time if known), "source": "professor"|"TA"|"student"|"VC"}.
- urgent: announcements that need action today/tomorrow (NOT homework deadlines: those are added from VC automatically).
- deadlines: only submission RULES or format changes announced in groups (never restate a homework due date).
- exams: exam/quiz dates, format, allowed materials, grading rules.
- classes: cancellations, online/in-person changes, make-up sessions, recordings.
- other: grades posted, answer keys, anything else useful.
Rules: an exam/class date must come from the NEWEST official message; ignore PINNED lines when a newer message gives a different date. The course is the one in [brackets] of the message, never another course. Official info (professor/TA/channel/pinned/VC) beats student chatter; mark student-only claims as unconfirmed.
Work listed under "ALREADY SUBMITTED / DONE" is finished: never list it as due, urgent or pending, even if group messages talk about its deadline or extension.
Drop greetings, thanks, jokes, repeated questions. Merge duplicates. Newer info overrides older. Max 6 items per list. Empty lists are fine."""


def _collect(con):
    now = int(time.time())
    msgs = con.execute(
        "SELECT chat, sender, ts, text FROM messages WHERE ts > ? ORDER BY ts", (now - 4 * 86400,)).fetchall()
    def who(m):
        snd = m["sender"] or "channel"
        return "PINNED (old, may be outdated)" if "pinned" in snd.lower() else snd
    lines = [f"[{m['chat']}] {fa_date(m['ts'])} {who(m)}: {m['text'][:500]}" for m in msgs]
    due = con.execute(
        "SELECT course, name, due, submitted, late_ok FROM items WHERE mod='assign' AND submitted=0 "
        "AND COALESCE(my_status,'') NOT IN ('done','ignore') AND due > ? ORDER BY due",
        (now - 14 * 86400,)).fetchall()
    done = con.execute(
        "SELECT course, name FROM items WHERE mod='assign' AND (submitted=1 OR my_status IN ('done','ignore')) AND due > ?",
        (now - 21 * 86400,)).fetchall()
    vc = [f"{d['course']}: {d['name']} | due {fa_date(d['due'])} | "
          f"{'OVERDUE, still accepted' if d['due'] < now and d['late_ok'] else 'overdue, closed' if d['due'] < now else 'open'}"
          for d in due]
    notifs = con.execute("SELECT subject, ts FROM notifs WHERE ts > ? ORDER BY ts", (now - 4 * 86400,)).fetchall()
    vc += [f"VC notice {fa_date(n['ts'])}: {n['subject']}" for n in notifs]
    vc += ["", "ALREADY SUBMITTED / DONE (do not list as pending):"] + [f"- {d['course']}: {d['name']}" for d in done]
    return lines, vc


def _state_key(con):
    """Changes whenever a submission or a my_status changes, so the summary is rebuilt."""
    rows = con.execute("SELECT cmid, submitted, COALESCE(my_status,'') FROM items WHERE mod='assign' ORDER BY cmid").fetchall()
    import hashlib
    return hashlib.md5(repr([tuple(r) for r in rows]).encode()).hexdigest()


LOCAL_MODEL = "qwen3.5:9b"   # default; config.json "local_model" overrides


def _parse(text):
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


def _via_claude(prompt):
    import os
    import keyring
    claude = shutil.which("claude") or shutil.which("claude.cmd")
    if not claude:
        raise RuntimeError("Claude CLI not found")
    env = dict(os.environ)
    token = keyring.get_password("vc-tracker", "claude-oauth-token") or keyring.get_password("kntu-vc", "claude-oauth-token")
    if token:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    with tempfile.TemporaryDirectory() as tmp:  # neutral folder: no project files loaded
        r = subprocess.run(
            [claude, "-p", "--model", MODEL, "--output-format", "json", "--system-prompt", _system(),
             "--disallowedTools", "Bash,Edit,Write,Read,WebFetch,WebSearch,Glob,Grep,Task"],
            input=prompt, capture_output=True, text=True, encoding="utf-8", cwd=tmp, timeout=240,
            creationflags=0x08000000 if sys.platform == "win32" else 0, env=env)
    out = json.loads(r.stdout.lstrip("\ufeff"))
    if out.get("is_error"):
        raise RuntimeError(out.get("result", "")[:300])
    return _parse(out.get("result", "")), out.get("total_cost_usd")


def _local_model():
    return common.CONFIG.get("local_model") or LOCAL_MODEL


def _system():
    rule = ("Write every text field in Persian (Farsi); keep course names as given."
            if common.CONFIG.get("lang", "fa") == "fa" else
            "Write the digest in English, keep course names as given, quote key Persian phrases only when the exact wording matters.")
    return SYSTEM.replace("{LANG_RULE}", rule)


def _start_ollama():
    """Ollama is installed but not running: start it hidden and wait until it answers."""
    import requests
    exe = shutil.which("ollama") or next((str(p) for p in (Path(r"C:/tools/Ollama/ollama.exe"),
          Path.home() / "AppData/Local/Programs/Ollama/ollama.exe") if p.exists()), None)
    if not exe:
        return False
    subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=0x08000000 if sys.platform == "win32" else 0)
    for _ in range(30):
        time.sleep(1)
        try:
            requests.get("http://127.0.0.1:11434/api/tags", timeout=2)
            return True
        except Exception:
            pass
    return False


def _via_ollama(prompt):
    import requests
    body = {"model": _local_model(), "stream": False, "format": "json", "think": False,
            "options": {"num_ctx": 16384, "temperature": 0.2},
            "messages": [{"role": "system", "content": _system()}, {"role": "user", "content": prompt[-40000:]}]}
    try:
        r = requests.post("http://127.0.0.1:11434/api/chat", timeout=600, json=body)
    except requests.ConnectionError:
        if not _start_ollama():
            raise RuntimeError("no AI available: Claude is signed out and Ollama is not installed or would not start")
        r = requests.post("http://127.0.0.1:11434/api/chat", timeout=600, json=body)
    if r.status_code == 404:
        raise RuntimeError(f"local model {_local_model()} is not downloaded (ollama pull {_local_model()})")
    r.raise_for_status()
    try:
        return _parse(r.json()["message"]["content"])
    except ValueError:                     # small models occasionally emit broken JSON: ask once more
        r = requests.post("http://127.0.0.1:11434/api/chat", timeout=600, json={
            "model": _local_model(), "stream": False, "format": "json", "think": False,
            "options": {"num_ctx": 16384, "temperature": 0.0},
            "messages": [{"role": "system", "content": _system()}, {"role": "user", "content": prompt[-40000:]}]})
        return _parse(r.json()["message"]["content"])



def _merge_vc(con, digest):
    """Replace AI deadline guesses with exact, unsubmitted VC deadlines."""
    now = int(time.time())
    rows = con.execute(
        "SELECT course, name, due, late_ok FROM items WHERE mod='assign' AND submitted=0 "
        "AND COALESCE(my_status,'') NOT IN ('done','ignore') AND due IS NOT NULL ORDER BY due").fetchall()
    urgent, dl = [], []
    for r in rows:
        left = r["due"] - now
        if left < 0 and not r["late_ok"]:
            continue                                  # closed: nothing to do any more
        item = {"course": r["course"], "source": "VC",
                "text": (f"{r['name']}: {'گذشته ولی هنوز قبول می‌شود' if left < 0 else 'مهلت'} {fa_date(r['due'])}" if common.CONFIG.get("lang", "fa") == "fa"
                         else f"{r['name']}: {'overdue, still accepted' if left < 0 else 'due'} {fa_date(r['due'])}")}
        (urgent if left < 2 * 86400 else dl if left < 10 * 86400 else []).append(item)
    digest = _normalize(digest)
    digest["urgent"] = urgent + [x for x in digest.get("urgent", []) if not _is_homework(x)]
    digest["deadlines"] = dl + [x for x in digest.get("deadlines", []) if not _is_homework(x)]
    return digest


def _normalize(digest):
    """Small local models sometimes return strings or odd keys; coerce to {section: [{course,text,source}]}."""
    out = {}
    for k in ("urgent", "deadlines", "exams", "classes", "other"):
        items = digest.get(k, []) if isinstance(digest, dict) else []
        if isinstance(items, (str, dict)):
            items = [items]
        norm = []
        for it in items or []:
            if isinstance(it, str):
                it = {"course": "", "text": it, "source": ""}
            if isinstance(it, dict) and it.get("text"):
                norm.append({"course": str(it.get("course", "")), "text": str(it["text"]), "source": str(it.get("source", ""))})
        out[k] = norm
    return out


def _is_homework(x):
    t = (x.get("text") or "").lower()
    return any(w in t for w in ("homework", "exercise", "project", "assignment", "hw", "set ", "تمرین", "پروژه", "تکلیف"))


def build(force=False):
    con = db()
    newest = con.execute("SELECT MAX(first_seen) FROM messages").fetchone()[0] or 0
    last = meta_get(con, "summary", {})
    key = _state_key(con)
    changed = last.get("state") != key
    if not force and last and not changed and (time.time() - last.get("at", 0) < MIN_GAP or newest <= last.get("newest", 0)):
        return last
    lines, vc = _collect(con)
    today = fa_date(int(time.time()))
    prompt = (f"Now: {today}\n\n## VC (Moodle) open/overdue work and notices\n" + "\n".join(vc) +
              "\n\n## Group messages, last 4 days (oldest first)\n" + "\n".join(lines))
    mode = common.CONFIG.get("summary_ai", "auto")
    note = ""
    if mode == "off":
        digest, cost, model = {}, 0, "off"
    elif mode == "local":
        digest, cost, model = _via_ollama(prompt), 0, "local " + _local_model()
    elif mode not in ("auto", "claude"):            # an API provider from ai_providers.json
        from . import ai
        _, _, model, _ = ai.settings(mode)
        text = ai.chat(_system(), prompt[-60000:], pid=mode)
        try:
            digest = _parse(text)
        except ValueError:
            digest = _parse(ai.chat(_system(), prompt[-60000:] + "\n\nReturn ONLY valid JSON.", pid=mode))
        cost, model = None, f"{ai.BY_ID[mode]['name']} · {model}"
    else:
        try:
            (digest, cost), model = _via_claude(prompt), MODEL
        except Exception as e:  # login expired / CLI missing -> local model, no login needed
            if mode == "claude":
                raise
            log.warning("Claude summary unavailable (%s); using local Ollama %s", str(e)[:120], _local_model())
            try:
                digest, cost, model = _via_ollama(prompt), 0, "local " + _local_model()
            except Exception as e2:          # nothing reachable: still show the exact VC deadlines
                log.warning("local summary unavailable too: %s", e2)
                digest, cost, model, note = {}, 0, "none", str(e2)[:200]
    digest = _merge_vc(con, digest)
    res = {"at": int(time.time()), "at_fa": today, "newest": newest, "digest": digest,
           "cost": cost, "model": model, "state": key, "note": note}
    meta_set(con, "summary", res)
    con.commit()
    log.info("summary built (%s msgs, cost %s)", len(lines), res["cost"])
    return res


if __name__ == "__main__":
    import sys
    if "--set-token" in sys.argv:
        import getpass
        import keyring
        keyring.set_password("vc-tracker", "claude-oauth-token", getpass.getpass("Paste the token from `claude setup-token` (hidden): ").strip())
        print("Saved. Test with: python -m kntu.summary --force")
        sys.exit(0)
    print(json.dumps(build(force="--force" in sys.argv), ensure_ascii=False, indent=1))
