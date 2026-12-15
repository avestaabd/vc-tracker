"""Chat with any AI provider in kntu/ai_providers.json (OpenAI-compatible or Anthropic), using the user's own API key.
Keys live in the OS password store (Windows Credential Manager / macOS Keychain), never in config.json."""
import json
from pathlib import Path

import keyring
import requests

from . import common

PROVIDERS = json.loads((Path(__file__).with_name("ai_providers.json")).read_text(encoding="utf-8"))
BY_ID = {p["id"]: p for p in PROVIDERS}
SERVICE = "vc-tracker"


def get_key(pid):
    return keyring.get_password(SERVICE, f"ai:{pid}") or ""


def set_key(pid, key):
    if key:
        keyring.set_password(SERVICE, f"ai:{pid}", key.strip())
    else:
        try:
            keyring.delete_password(SERVICE, f"ai:{pid}")
        except Exception:
            pass


def settings(pid=None):
    """(provider, base_url, model, key) for pid (default: the configured one)."""
    cfg = common.CONFIG
    pid = pid or cfg.get("summary_ai")
    p = BY_ID.get(pid)
    if not p:
        raise RuntimeError(f"unknown AI provider {pid}")
    over = (cfg.get("ai") or {}).get(pid, {})
    base = (over.get("base") or p["base"]).rstrip("/")
    model = over.get("model") or p["model"]
    if not base:
        raise RuntimeError("Enter the service address (base URL) in Settings")
    if not model:
        raise RuntimeError("Choose a model in Settings")
    return p, base, model, get_key(pid)


def _err(r):
    try:
        j = r.json()
        msg = (j.get("error") or {}).get("message") if isinstance(j.get("error"), dict) else j.get("error") or j.get("message")
    except Exception:
        msg = r.text[:200]
    return f"{r.status_code}: {msg or r.reason}"[:300]


def chat(system, prompt, pid=None, json_mode=True, timeout=180):
    p, base, model, key = settings(pid)
    if p["kind"] == "anthropic":
        r = requests.post(f"{base}/messages", timeout=timeout, headers={
            "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": model, "max_tokens": 4000, "system": system, "messages": [{"role": "user", "content": prompt}]})
        if r.status_code != 200:
            raise RuntimeError(_err(r))
        j = r.json()
        if j.get("stop_reason") == "refusal":
            raise RuntimeError("the model declined this request")
        return "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if p["id"] == "openrouter":
        headers.update({"HTTP-Referer": "https://github.com/avestaabd/vc-tracker", "X-Title": "VC Tracker"})
    body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    tries = [dict(body, temperature=0.2, **({"response_format": {"type": "json_object"}} if json_mode else {})), body]
    last = None
    for b in tries:  # some models reject temperature or JSON mode: retry plain
        r = requests.post(f"{base}/chat/completions", headers=headers, json=b, timeout=timeout)
        if r.status_code == 200:
            msg = r.json()["choices"][0]["message"]
            return msg.get("content") or ""
        last = _err(r)
        if r.status_code not in (400, 422):
            break
    raise RuntimeError(last)


def models(pid, base=None, key=None):
    """Model ids the provider offers (for the Settings picker)."""
    p = BY_ID[pid]
    base = (base or (common.CONFIG.get("ai") or {}).get(pid, {}).get("base") or p["base"]).rstrip("/")
    key = key if key is not None else get_key(pid)
    if p["kind"] == "anthropic":
        r = requests.get(f"{base}/models?limit=100", timeout=30, headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
    else:
        r = requests.get(f"{base}/models", timeout=30, headers={"Authorization": f"Bearer {key}"} if key else {})
    if r.status_code != 200:
        raise RuntimeError(_err(r))
    data = r.json().get("data") or r.json().get("models") or []
    ids = sorted({(m.get("id") or m.get("name") or "").removeprefix("models/") for m in data})
    skip = ("embed", "tts", "whisper", "dall-e", "image", "audio", "moderation", "transcribe", "realtime", "rerank", "vision-preview")
    return [i for i in ids if i and not any(s in i.lower() for s in skip)]


def test(pid):
    out = chat('Reply with JSON only.', 'Return {"ok": true}', pid=pid)
    if not out.strip():
        raise RuntimeError("the service answered with an empty reply")
    return "ok"
