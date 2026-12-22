"""
providers.py — multi-provider AI manager.

Supports pluggable providers with an OpenAI-compatible chat/completions
style, plus native Gemini and Anthropic styles. You supply your own
base_url + api_key for each provider — no endpoints are invented here,
and no "unlimited free" access is assumed; free-tier availability
depends entirely on each provider's own terms, which can change.

Add a provider via add_provider(); it is persisted through storage.py.
Automatic fallback: call chat() and it tries the active provider first,
then falls through the configured fallback order on failure.
"""
import json
import urllib.request
import urllib.error

import storage

# Known provider "styles" this manager knows how to talk to.
# label is just for display; nothing here is a guarantee of free access.
KNOWN_STYLES = ("openai", "gemini", "anthropic")


class ProviderError(Exception):
    pass


def _http_post_json(url, headers, payload, timeout=30):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body)
    except urllib.error.HTTPError as e:
        raise ProviderError(f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:300]}")
    except urllib.error.URLError as e:
        raise ProviderError(f"network error: {e.reason}")
    except Exception as e:
        raise ProviderError(str(e))


def add_provider(provider_id, label, api_style, base_url, api_key="", model=""):
    if api_style not in KNOWN_STYLES:
        raise ValueError(f"unknown api_style '{api_style}', expected one of {KNOWN_STYLES}")
    providers = storage.load_providers()
    providers[provider_id] = {
        "label": label,
        "api_style": api_style,
        "base_url": base_url.rstrip("/"),
        "api_key": api_key,
        "model": model,
        "enabled": True,
    }
    storage.save_providers(providers)
    return providers[provider_id]


def remove_provider(provider_id):
    providers = storage.load_providers()
    providers.pop(provider_id, None)
    storage.save_providers(providers)


def list_providers():
    return storage.load_providers()


def test_connection(provider_id):
    """Sends a tiny 'ping' message. Returns (ok: bool, message: str)."""
    providers = storage.load_providers()
    cfg = providers.get(provider_id)
    if not cfg:
        return False, "provider not configured"
    try:
        reply = _call_provider(cfg, [{"role": "user", "content": "ping"}], system="Reply with just 'pong'.")
        return True, reply[:100]
    except ProviderError as e:
        return False, str(e)


def _call_provider(cfg, messages, system=""):
    style = cfg["api_style"]
    base = cfg["base_url"]
    key = cfg.get("api_key", "")
    model = cfg.get("model", "")

    if style == "openai":
        url = f"{base}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        payload = {
            "model": model,
            "messages": ([{"role": "system", "content": system}] if system else []) + messages,
            "temperature": 0.4,
            "max_tokens": 2000,
        }
        result = _http_post_json(url, headers, payload)
        return result["choices"][0]["message"]["content"]

    if style == "anthropic":
        url = f"{base}/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        }
        payload = {
            "model": model,
            "system": system,
            "max_tokens": 2000,
            "messages": messages,
        }
        result = _http_post_json(url, headers, payload)
        return result["content"][0]["text"]

    if style == "gemini":
        url = f"{base}/models/{model}:generateContent?key={key}"
        headers = {"Content-Type": "application/json"}
        contents = [
            {"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]}
            for m in messages
        ]
        payload = {"contents": contents}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        result = _http_post_json(url, headers, payload)
        return result["candidates"][0]["content"]["parts"][0]["text"]

    raise ProviderError(f"unsupported style: {style}")


def chat(messages, system="", fallback_order=None):
    """
    Try the active provider, then fall back through fallback_order
    (a list of provider_ids) on failure. Returns (provider_id, reply_text).
    Raises ProviderError if every candidate fails.
    """
    settings = storage.load_settings()
    providers = storage.load_providers()
    order = []
    if settings.get("active_provider"):
        order.append(settings["active_provider"])
    if fallback_order:
        order += [p for p in fallback_order if p not in order]
    order += [pid for pid in providers if pid not in order and providers[pid].get("enabled", True)]

    errors = []
    for pid in order:
        cfg = providers.get(pid)
        if not cfg or not cfg.get("enabled", True):
            continue
        try:
            reply = _call_provider(cfg, messages, system=system)
            return pid, reply
        except ProviderError as e:
            errors.append(f"{pid}: {e}")
            continue

    raise ProviderError("all providers failed — " + "; ".join(errors) if errors else "no provider configured")
