"""
analyzer.py — Python code checker.

Two layers:
1. Local static check (ast.parse + py_compile) — catches real syntax
   errors instantly, no network needed, 100% reliable for syntax itself.
2. AI review — sends the code to the user's configured provider
   (their own API key) asking for logic bugs, exceptions, and a
   corrected version. This layer is a suggestion, not a guarantee:
   the model can miss bugs or suggest something that doesn't actually
   fix the issue, so the app always shows the AI's fix as a diff for
   the user to review before applying it — it is never auto-applied.
"""
import ast
import io
import json
import tempfile
import py_compile
import urllib.request
import urllib.error

import storage


class SyntaxCheckResult:
    def __init__(self, ok, message, line=None):
        self.ok = ok
        self.message = message
        self.line = line


def static_check(code_text):
    """Returns SyntaxCheckResult. Reliable, local, no AI involved."""
    try:
        ast.parse(code_text)
    except SyntaxError as e:
        return SyntaxCheckResult(False, f"{e.msg}", line=e.lineno)

    # py_compile catches a few things ast.parse doesn't (e.g. some
    # encoding issues) and gives a second, independent confirmation.
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code_text)
        path = f.name
    try:
        py_compile.compile(path, doraise=True)
        return SyntaxCheckResult(True, "no syntax errors found")
    except py_compile.PyCompileError as e:
        return SyntaxCheckResult(False, str(e.exc_value))


ANALYSIS_SYSTEM_PROMPT = """You are a careful Python code reviewer.
You will be given one Python file's full contents.
Reply with ONLY a JSON object, no other text, shaped like:
{
  "bugs_found": [{"line": <int or null>, "description": "<what's wrong>"}],
  "corrected_code": "<the full corrected file, or null if no changes needed>",
  "notes": "<anything the user should know, e.g. untestable assumptions>"
}
Keep existing functionality and structure; only fix genuine bugs
(syntax errors, exceptions, logic errors). Do not invent new features.
If you are not confident a change is a real bug, leave it out rather
than guessing.
"""


class AnalyzerError(Exception):
    pass


def ai_review(code_text, provider_cfg):
    """
    provider_cfg: one entry from storage.load_providers(), i.e.
    {"label": ..., "base_url": ..., "api_key": ..., "model": ..., "api_style": "openai"|"anthropic"|"gemini", "enabled": True}
    Returns dict matching the JSON shape above.
    Raises AnalyzerError on any failure (network, bad key, bad JSON back) —
    callers should show this to the user rather than pretend it succeeded.
    Note: this does its own HTTP call rather than going through
    providers.chat(), because the bug-review prompt/response shape here
    is different (structured JSON) from the free-form chat in providers.py.
    """
    style = provider_cfg.get("api_style", "openai")
    base = provider_cfg["base_url"].rstrip("/")
    key = provider_cfg.get("api_key", "")
    model = provider_cfg.get("model", "")

    try:
        if style == "openai":
            url = f"{base}/chat/completions"
            headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": ANALYSIS_SYSTEM_PROMPT},
                    {"role": "user", "content": code_text},
                ],
                "temperature": 0.2,
                "max_tokens": 4000,
            }
            raw = _post(url, headers, payload)
            text = raw["choices"][0]["message"]["content"]

        elif style == "anthropic":
            url = f"{base}/messages"
            headers = {"Content-Type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"}
            payload = {
                "model": model,
                "system": ANALYSIS_SYSTEM_PROMPT,
                "max_tokens": 4000,
                "messages": [{"role": "user", "content": code_text}],
            }
            raw = _post(url, headers, payload)
            text = raw["content"][0]["text"]

        elif style == "gemini":
            url = f"{base}/models/{model}:generateContent?key={key}"
            headers = {"Content-Type": "application/json"}
            payload = {
                "systemInstruction": {"parts": [{"text": ANALYSIS_SYSTEM_PROMPT}]},
                "contents": [{"role": "user", "parts": [{"text": code_text}]}],
            }
            raw = _post(url, headers, payload)
            text = raw["candidates"][0]["content"]["parts"][0]["text"]

        else:
            raise AnalyzerError(f"unsupported provider style: {style}")

    except (urllib.error.URLError, KeyError, IndexError) as e:
        raise AnalyzerError(f"provider call failed: {e}")

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Model didn't follow the JSON format — surface raw text rather
        # than silently discarding or guessing at structure.
        return {"bugs_found": [], "corrected_code": None, "notes": "AI did not return valid JSON:\n" + text[:1000]}


def ai_review_with_fallback(code_text):
    """
    Tries the active provider first, then every other enabled configured
    provider in storage, in order, stopping at the first one that
    succeeds. This is what gives "if one provider's free limit runs out,
    the next one picks up automatically" — it only works across
    providers you've actually added and given working keys for; it
    can't invent access to a provider you haven't configured.
    Raises AnalyzerError only if every configured provider failed.
    """
    settings = storage.load_settings()
    providers_cfg = storage.load_providers()
    if not providers_cfg:
        raise AnalyzerError("no AI provider configured yet — add one in Settings")

    order = []
    if settings.get("active_provider") in providers_cfg:
        order.append(settings["active_provider"])
    order += [pid for pid in providers_cfg if pid not in order]

    errors = []
    for pid in order:
        cfg = providers_cfg[pid]
        if not cfg.get("enabled", True):
            continue
        try:
            return ai_review(code_text, cfg), pid
        except AnalyzerError as e:
            errors.append(f"{cfg.get('label', pid)}: {e}")
            continue

    raise AnalyzerError("every configured provider failed — " + "; ".join(errors))


def _post(url, headers, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=45) as resp:
        return json.loads(resp.read().decode("utf-8"))
