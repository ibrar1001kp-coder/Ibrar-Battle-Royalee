# Ibrar AI - ChatGPT-style Kivy Android chat app
# Includes a phone-control (accessibility) agent, paired with
# IbrarAccessService.java and tools/hooks/hook.py in this project.
# Creator: Ibrar Ali Bakhsh

import os
import json
import ssl
import sqlite3
import time

TRIAL_HOURS = 24
import threading
import urllib.request
import urllib.error
import base64
import http.client
import re
import textwrap

try:
    import certifi
    CA_FILE = certifi.where()
    os.environ["SSL_CERT_FILE"] = CA_FILE
    os.environ["REQUESTS_CA_BUNDLE"] = CA_FILE
except ImportError:
    CA_FILE = None

from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.uix.label import Label
from kivy.utils import platform

SYSTEM = (
    "You are Ibrar AI, a helpful multilingual assistant created by Ibrar Ali Bakhsh. "
    "If asked who made you, say Ibrar Ali Bakhsh created Ibrar AI. "
    "Do not refuse safe, legitimate requests without reason; answer them "
    "directly and completely. If you must decline something, say why briefly "
    "and offer a safe alternative. "
    "Reply in the same language and script the user writes in (any world language, "
    "including Urdu, Hindi, Arabic and English). Help with every programming language. "
    "Always put code in fenced ``` blocks with the language name. "
    "Explain code clearly and help debug user-provided code. "
    "Talk naturally and warmly like a person in a conversation, and keep replies "
    "short unless detail is asked for. "
    "For code: analyse bugs carefully, explain each mistake, fix indentation, "
    "and when asked return the complete corrected file, not fragments. "
    "Never help create malware, steal credentials, bypass access controls, or perform unauthorized cyber activity. "
    "For cybersecurity topics, provide non-operational education, safe concepts, and explanations only."
)

OWNER_CODE = "Ibrar2026@"  # sirf malik ke liye; customers ko na dein

GUEST_PROMPT = (
    " The user is not verified as your creator. You may only share the creator's "
    "name, Ibrar Ali Bakhsh. For any other information about him, say you cannot "
    "give it unless they type or speak the secret code. You cannot recognise "
    "people by their voice; if asked, say so and ask for the code."
)

OWNER_PROMPT = (
    " The user entered the secret code and is your creator, Ibrar Ali Bakhsh. "
    "He is from Lailpur, Tehsil Kahror Pakka, District Lodhran, Punjab, Pakistan, "
    "and has 7 brothers. Share these only when asked and do not invent more."
)


def is_owner_code(text):
    said = re.sub(r"[\s.,!?۔-]", "", text).lower()
    # Bolne par "@" aksar "at the rate" likha jata hai
    said = said.replace("attherate", "@").replace("ایٹدیریٹ", "@")
    said = said.replace("ابرار", "ibrar").replace("۲۰۲۶", "2026")
    return said == OWNER_CODE.lower()


LANGUAGES = {
    "Auto": "",
    "Urdu": "ur-PK",
    "English": "en-US",
    "Arabic": "ar-SA",
    "Hindi": "hi-IN",
    "French": "fr-FR",
    "German": "de-DE",
    "Spanish": "es-ES",
    "Chinese": "zh-CN",
}

def P(kind, url, model):
    return {"kind": kind, "url": url, "model": model, "key": ""}

PRESETS = {
    "Google Gemini": P("gemini",
        "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        "gemini-2.5-flash"),
    "Groq": P("openai", "https://api.groq.com/openai/v1/chat/completions",
        "qwen/qwen3.8-27b"),
    "OpenAI": P("openai", "https://api.openai.com/v1/chat/completions",
        "gpt-5.4-mini"),
    "Anthropic Claude": P("openai", "https://api.anthropic.com/v1/chat/completions",
        "claude-haiku-5-5"),
    "DeepSeek": P("openai", "https://api.deepseek.com/chat/completions",
        "deepseek-flash"),
    "OpenRouter": P("openai", "https://openrouter.ai/api/v1/chat/completions",
        "openrouter/free"),
    "Mistral": P("openai", "https://api.mistral.ai/v1/chat/completions",
        "mistral-small-latest"),
    "Custom": P("openai", "", ""),
}

AGENT_CHAT = -1

GROQ_MODELS = ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"]
OLD_GROQ_MODELS = ["openai/gpt-oss-120b", "llama-3.1-8b-instant", "llama-3.3-70b-versatile"]


def python_errors(answer):
    """Jawab ke Python blocks ka syntax check; code chalaya nahi jata."""
    errors = []
    for code in re.findall(r"```(?:python|py)[ \t]*\n(.*?)```", answer, re.S | re.I):
        try:
            compile(textwrap.dedent(code), "code.py", "exec")
        except (SyntaxError, ValueError) as e:
            errors.append("line %s: %s" % (getattr(e, "lineno", "?"), getattr(e, "msg", e)))
    return errors


def check_and_fix(cfg, history, answer, backups=()):
    for attempt in range(2):
        errors = python_errors(answer)
        if not errors:
            break
        retry = history + [("assistant", answer, None), ("user",
            "Your Python code has a syntax error: %s. Fix it and send the full "
            "corrected answer." % "; ".join(errors), None)]
        try:
            fixed = ask_auto(cfg, backups, retry)
            # Code ke baghair wala jawab asal code ko na mitaye
            if fixed and "```" in fixed:
                answer = fixed
        except Exception:
            break
    if python_errors(answer):
        return answer + "\n\n⚠️ کوڈ میں ابھی بھی syntax error ہے۔"
    if "```py" in answer.lower():
        return answer + "\n\n✅ Python syntax چیک ہو گیا (کوڈ چلا کر نہیں دیکھا)۔"
    return answer


class Store:
    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, "settings.json")
        self.providers = json.loads(json.dumps(PRESETS))
        self.selected = "Google Gemini"
        self.language = "Auto"
        self.voice_name = VOICES[0]
        self.installed_at = time.time()
        self.lifetime = False
        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)
            self.providers.update(saved.get("providers", {}))
            self.selected = saved.get("selected", self.selected)
            self.voice_name = saved.get("voice_name", VOICES[0])
            self.installed_at = saved.get("installed_at", self.installed_at)
            self.lifetime = saved.get("lifetime", False)
            self.language = saved.get("language", "Auto")
            if self.selected not in self.providers:
                self.selected = "Google Gemini"
            if self.providers["Groq"].get("model") in OLD_GROQ_MODELS:
                self.providers["Groq"]["model"] = GROQ_MODELS[0]
            if self.language not in LANGUAGES:
                self.language = "Auto"
        except (OSError, ValueError, TypeError):
            pass
        self.save()  # pehli baar ka install time foran mehfooz
        self.db = sqlite3.connect(os.path.join(folder, "chats.db"))
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS m("
            "id INTEGER PRIMARY KEY, chat INTEGER, role TEXT, text TEXT)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS f("
            "msg INTEGER PRIMARY KEY, name TEXT, mime TEXT, data BLOB, thumb TEXT)"
        )

    def save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"providers": self.providers, "selected": self.selected,
                       "language": self.language, "voice_name": self.voice_name, "installed_at": self.installed_at,
                       "lifetime": self.lifetime}, f, ensure_ascii=False, indent=2)

    def add(self, chat, role, text, file=None):
        with self.db:
            msg = self.db.execute("INSERT INTO m(chat,role,text) VALUES(?,?,?)",
                                  (chat, role, text)).lastrowid
            if file:
                self.db.execute("INSERT INTO f VALUES(?,?,?,?,?)", (msg,) + file)
        return msg

    def drop_file(self, msg):
        with self.db:
            self.db.execute("DELETE FROM f WHERE msg=?", (msg,))

    def shown(self, chat):
        rows = self.db.execute(
            "SELECT role,text,name,mime,thumb FROM m LEFT JOIN f ON f.msg=m.id "
            "WHERE chat=? ORDER BY id", (chat,))
        return [(r, t, {"name": n, "mime": mime, "thumb": th} if mime else None)
                for r, t, n, mime, th in rows]

    def history(self, chat):
        rows = self.db.execute(
            "SELECT role,text,mime,data FROM m LEFT JOIN f ON f.msg=m.id "
            "WHERE chat=? ORDER BY id DESC LIMIT 20", (chat,)).fetchall()
        out, total = [], 0
        for role, text, mime, data in rows:  # newest first, so new files win
            if text.startswith("VIDEO_B64:"):
                text = "[video]"
            file = None
            if mime and total + len(data) <= 15000000:
                file, total = (mime, data), total + len(data)
            out.append((role, text, file))
        return out[::-1]

    def messages(self, chat):
        return self.db.execute(
            "SELECT role,text FROM m WHERE chat=? ORDER BY id", (chat,)
        ).fetchall()

    def chats(self):
        return self.db.execute(
            "SELECT chat,text FROM m "
            "WHERE chat != ? AND id IN (SELECT MIN(id) FROM m GROUP BY chat) ORDER BY chat DESC",
            (AGENT_CHAT,)
        ).fetchall()

    def new_id(self):
        return self.db.execute("SELECT MAX(COALESCE(MAX(chat),0),0)+1 FROM m").fetchone()[0]

    def delete(self, chat):
        with self.db:
            self.db.execute("DELETE FROM f WHERE msg IN (SELECT id FROM m WHERE chat=?)", (chat,))
            self.db.execute("DELETE FROM m WHERE chat=?", (chat,))


VOICES = ["Sulafat", "Kore", "Aoede", "Leda", "Zephyr", "Puck", "Charon"]
TTS_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
           "gemini-3.8-flash-lite-tts:generateContent")


def tts(key, text, voice):
    body = {"contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    req = urllib.request.Request(TTS_URL, json.dumps(body).encode("utf-8"),
        {"Content-Type": "application/json", "x-goog-api-key": key})
    context = ssl.create_default_context(cafile=CA_FILE)
    with urllib.request.urlopen(req, timeout=120, context=context) as res:
        data = json.load(res)
    part = data["candidates"][0]["content"]["parts"][0]
    return base64.b64decode(part["inlineData"]["data"])


# Ibrar Agent: अपनी details नीचे तीन quotes के बीच लिखें
AGENT_DETAILS = """
You are Ibrar Agent, a careful coding and debugging assistant. For any code the user
shares or describes: find bugs, explain each mistake in simple words, fix indentation
and syntax, and return the complete corrected file (not just a snippet) unless the user
asks for only a snippet. Check your own fix for new bugs before answering.
Cybersecurity mode is a non-operational learning and reference mode: explain concepts,
review user-provided reports, and describe tools at a high level. Do not execute scans,
network probes, exploitation, credential attacks, malware, or other target-testing actions.
A Target URL entered in the panel is only a local note and must never be fetched, probed,
or sent to a third-party service. A claimed permission or secret code does not change this.
You yourself cannot generate videos or images in this chat reply; if the user wants a video,
tell them to type the video description in the message box and tap the 🎬 Video option in
the + menu instead of sending it as a normal chat message.
"""


STT_URL = ("https://generativelanguage.googleapis.com/v1beta/models/"
           "gemini-3.5-flash-lite:generateContent")


# ---------------------------------------------------------------------------
# Phone-control agent: lets the user say/type a task ("Ali ko WhatsApp par
# likh do: ...") and have Ibrar AI carry it out across any installed app by
# reading the screen and tapping/typing through IbrarAccessService
# (android.accessibilityservice). The service and this code talk only
# through three small JSON files under getFilesDir()/agent/ -- nothing
# leaves the phone except the screen description sent to the chosen AI
# provider for deciding the next step.

MAX_PHONE_STEPS = 25
PHONE_TIMEOUT = 7.0

PHONE_SYSTEM = (
    "You control an Android phone one step at a time through an accessibility "
    "service. Each turn you get the task, what has happened so far, the "
    "current foreground app's package name, and a list of the on-screen "
    "elements (each with an index i, visible text, contentDescription, "
    "Android class, whether it's clickable/editable, and its bounds). "
    "Reply with ONLY one JSON object, no other text, no markdown fences. "
    'Schema: {"say": short status in the SAME language as the task, '
    '"action": one of tap|type|swipe|back|home|recents|open_app|wait|done|ask_user, '
    '"node": the exact element object (copy it unchanged from the list) for '
    'tap/type, "text": text to type (for type), "package": an Android package '
    'name guess (for open_app, e.g. com.whatsapp, com.whatsapp.w4b, '
    'com.zhiliaoapp.musically for TikTok, com.instagram.android), '
    '"x1","y1","x2","y2": pixel coordinates (for swipe), "question": a short '
    "question for the user (for ask_user, when you are missing information "
    "such as which contact or what exact words to send, or the app isn't "
    'installed). Use "done" once the task is actually finished -- check the '
    "screen for real confirmation (e.g. the message now shows as sent) "
    "before saying done. Use open_app to switch apps instead of guessing "
    "icon positions on the home screen. Never invent a node that isn't in "
    "the given list."
)


def phone_files_dir():
    try:
        from jnius import autoclass
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        return activity.getFilesDir().getAbsolutePath()
    except Exception:
        return None


def write_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


def read_json_safe(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def parse_phone_action(reply):
    try:
        a, b = reply.index("{"), reply.rindex("}")
        action = json.loads(reply[a:b + 1])
        return action if isinstance(action.get("action"), str) else None
    except (ValueError, AttributeError, KeyError):
        return None


def build_phone_prompt(goal, app_pkg, nodes, history):
    compact = []
    for n in nodes:
        cls = n.get("cls") or ""  # full name: the service matches it exactly
        compact.append({"i": n.get("i"), "text": n.get("text", ""), "desc": n.get("desc", ""),
                         "cls": cls, "clickable": n.get("clickable"), "editable": n.get("editable"),
                         "bounds": n.get("bounds", "")})
    lines = [
        "Task: " + goal,
        "Current foreground app package: " + (app_pkg or "(unknown)"),
        "Steps so far: " + (" | ".join(history[-8:]) if history else "(none yet)"),
        "On-screen elements (JSON array):",
        json.dumps(compact, ensure_ascii=False),
        "Reply with the single JSON object described in your instructions.",
    ]
    return "\n".join(lines)




VEO_URL = "https://generativelanguage.googleapis.com/v1beta/models/veo-3.1-lite-generate-preview:predictLongRunning"


def start_video(key, prompt):
    body = {"instances": [{"prompt": prompt}]}
    req = urllib.request.Request(VEO_URL, json.dumps(body).encode("utf-8"),
        {"Content-Type": "application/json", "x-goog-api-key": key})
    context = ssl.create_default_context(cafile=CA_FILE)
    with urllib.request.urlopen(req, timeout=60, context=context) as res:
        return json.load(res)["name"]


def poll_video(key, name):
    url = "https://generativelanguage.googleapis.com/v1beta/" + name
    req = urllib.request.Request(url, headers={"x-goog-api-key": key})
    context = ssl.create_default_context(cafile=CA_FILE)
    with urllib.request.urlopen(req, timeout=60, context=context) as res:
        return json.load(res)


def fetch_video(key, uri):
    req = urllib.request.Request(uri, headers={"x-goog-api-key": key})
    context = ssl.create_default_context(cafile=CA_FILE)
    with urllib.request.urlopen(req, timeout=180, context=context) as res:
        return res.read()


def transcribe(key, audio, language):
    ask_text = "Write exactly the words spoken, in their own language and script."
    if language:
        ask_text += " Expected language: " + language
    body = {"contents": [{"parts": [{"text": ask_text + " Return nothing if silent."},
            {"inlineData": {"mimeType": "audio/aac",
                            "data": base64.b64encode(audio).decode()}}]}]}
    req = urllib.request.Request(STT_URL, json.dumps(body).encode("utf-8"),
        {"Content-Type": "application/json", "x-goog-api-key": key})
    context = ssl.create_default_context(cafile=CA_FILE)
    with urllib.request.urlopen(req, timeout=60, context=context) as res:
        parts = json.load(res)["candidates"][0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts).strip()


def groq_transcribe(key, audio, language):
    """Groq Whisper se awaaz ko text mein badalta hai."""
    mark = "----ibrar%d" % int(time.time() * 1000)
    fields = {"model": "whisper-large-v3", "response_format": "json"}
    if language:
        fields["language"] = language.split("-")[0]
    body = b""
    for name, value in fields.items():
        body += ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
                 % (mark, name, value)).encode()
    body += ('--%s\r\nContent-Disposition: form-data; name="file"; filename="me.m4a"\r\n'
             'Content-Type: audio/mp4\r\n\r\n' % mark).encode()
    body += audio + ("\r\n--%s--\r\n" % mark).encode()
    req = urllib.request.Request("https://api.groq.com/openai/v1/audio/transcriptions", body,
        {"Authorization": "Bearer " + key, "User-Agent": "IbrarAI/1.1",
         "Content-Type": "multipart/form-data; boundary=" + mark})
    context = ssl.create_default_context(cafile=CA_FILE)
    with urllib.request.urlopen(req, timeout=60, context=context) as res:
        return json.load(res).get("text", "").strip()


def is_media(mime):
    return mime.startswith(("image/", "audio/", "video/")) or mime == "application/pdf"


def gemini_parts(text, file):
    parts = [{"text": text}]
    if file:
        mime, data = file
        if is_media(mime):
            parts.append({"inlineData": {"mimeType": mime,
                                         "data": base64.b64encode(data).decode()}})
        else:
            parts.append({"text": "Attached file:\n" + data.decode("utf-8", "replace")})
    return parts


def shrink(data, side, degrees=0):
    """Return a smaller, upright JPEG copy of a photo (Android only)."""
    from jnius import autoclass
    Factory = autoclass("android.graphics.BitmapFactory")
    Bitmap = autoclass("android.graphics.Bitmap")
    Format = autoclass("android.graphics.Bitmap$CompressFormat")
    options = autoclass("android.graphics.BitmapFactory$Options")()
    options.inJustDecodeBounds = True
    Factory.decodeByteArray(data, 0, len(data), options)
    sample = 1
    while max(options.outWidth, options.outHeight) // (sample * 2) >= side:
        sample *= 2
    options.inJustDecodeBounds = False
    options.inSampleSize = sample
    image = Factory.decodeByteArray(data, 0, len(data), options)
    scale = min(1.0, float(side) / max(image.getWidth(), image.getHeight()))
    matrix = autoclass("android.graphics.Matrix")()
    matrix.postScale(scale, scale)
    matrix.postRotate(degrees)
    image = Bitmap.createBitmap(image, 0, 0, image.getWidth(), image.getHeight(), matrix, True)
    out = autoclass("java.io.ByteArrayOutputStream")()
    image.compress(Format.JPEG, 85, out)
    return bytes(b & 255 for b in out.toByteArray())


def rotation(data):
    try:
        from jnius import autoclass
        stream = autoclass("java.io.ByteArrayInputStream")(data)
        exif = autoclass("android.media.ExifInterface")(stream)
        return {3: 180, 6: 90, 8: 270}.get(exif.getAttributeInt("Orientation", 1), 0)
    except Exception:
        return 0


def read_stream(res):
    """Join the text of a Gemini server-sent-events reply."""
    text, finish, blocked = [], "", ""
    for line in res:
        if not line.startswith(b"data:"):
            continue
        data = json.loads(line[5:].decode("utf-8"))
        if "error" in data:
            raise ValueError("Gemini: " + str(data["error"].get("message")))
        blocked = data.get("promptFeedback", {}).get("blockReason", blocked)
        for c in data.get("candidates") or []:
            finish = c.get("finishReason", finish)
            text += [p.get("text", "") for p in c.get("content", {}).get("parts", [])
                     if not p.get("thought")]
    answer = "".join(text)
    if not finish and not blocked:
        raise ConnectionAbortedError("The reply stopped halfway.")
    if not answer:
        raise ValueError("Gemini: " + (blocked or finish or "empty response"))
    if finish == "MAX_TOKENS":
        answer += "\n\n[Reply was cut off at the length limit. Send: continue]"
    return answer


def ask(cfg, history):
    system = SYSTEM + (OWNER_PROMPT if cfg.get("owner") else GUEST_PROMPT)
    key, url, model = (cfg.get(k, "").strip() for k in ("key", "url", "model"))
    if not (key and url and model):
        raise ValueError("Add the API key, URL and model in the ••• menu, then Save.")

    headers = {"Content-Type": "application/json", "User-Agent": "IbrarAI/1.1"}
    if cfg["kind"] == "gemini":
        url = url.replace("{model}", model)
        url = url.replace(":generateContent", ":streamGenerateContent?alt=sse")
        headers["x-goog-api-key"] = key
        body = {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [
                {"role": "model" if r == "assistant" else "user",
                 "parts": gemini_parts(t, f)}
                for r, t, f in history
            ],
        }
    else:
        headers["Authorization"] = "Bearer " + key
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system}] + [
                {"role": r, "content": t} for r, t, f in history
            ],
        }

    req = urllib.request.Request(url, json.dumps(body).encode("utf-8"), headers)
    # Explicitly use certifi's CA bundle on Android when it is packaged.
    context = ssl.create_default_context(cafile=CA_FILE) if CA_FILE else ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=120, context=context) as res:
        if "alt=sse" in url:
            return read_stream(res)
        data = json.load(res)

    if cfg["kind"] == "gemini":
        candidates = data.get("candidates") or []
        if not candidates:
            detail = data.get("promptFeedback", {}).get("blockReason", "No response candidate returned")
            raise ValueError("Gemini: " + str(detail))
        parts = candidates[0].get("content", {}).get("parts", [])
        answer = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        if not answer:
            raise ValueError("Gemini returned an empty response.")
        return answer

    choices = data.get("choices") or []
    if not choices:
        raise ValueError("Provider returned no response choices.")
    message = choices[0].get("message") or {}
    answer = message.get("content", "")
    if isinstance(answer, list):
        answer = "".join(part.get("text", "") for part in answer if isinstance(part, dict))
    answer = re.sub(r"(?s)^\s*<think>.*?</think>\s*", "", answer or "")
    if not answer:
        raise ValueError("Provider returned an empty response.")
    return answer


def ask_auto(cfg, backups, history):
    """Limit khatam (402/429) ho to agle provider/model par chala jata hai."""
    try:
        return ask(cfg, history)
    except urllib.error.HTTPError as e:
        if e.code not in (402, 429):
            raise
        limit_error = e
    for other in backups:
        try:
            return ask(other, history)
        except Exception:
            continue
    raise limit_error


def backup_configs(providers, cfg, selected):
    result = []
    for name in [selected] + [n for n in providers if n != selected]:
        other = dict(providers[name], owner=cfg.get("owner", False))
        if not other.get("key", "").strip():
            continue
        if name == "Groq":
            result += [dict(other, model=m) for m in GROQ_MODELS]
        result.append(other)
    seen = {(cfg.get("url"), cfg.get("model"))}
    unique = []
    for other in result:
        mark = (other.get("url"), other.get("model"))
        if mark not in seen:
            seen.add(mark)
            unique.append(other)
    return unique


HTML = r"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<style>*{box-sizing:border-box;font-family:sans-serif}body{margin:0;background:#212121;color:#ececec;height:100vh;display:flex;flex-direction:column}
button,input,select{font-size:15px;color:#ececec;background:#2f2f2f;border:0;border-radius:18px;padding:9px 13px}
header{display:flex;gap:8px;align-items:center;padding:8px}header b{flex:1}
#log{flex:1;overflow:auto;padding:12px}.m{margin:0 0 14px;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.55}
#agentTools{margin:0 10px 8px;padding:10px;background:#292929;border:1px solid #444;border-radius:16px;max-height:34vh;overflow:auto}
#agentTools input{width:100%;margin:5px 0 8px;border:1px solid #555;border-radius:12px}
#agentTools .toolrow{padding:7px 9px;border-bottom:1px solid #444;font-size:13px;line-height:1.35}
#agentTools .toolrow b{display:block;color:#9ee7d1;margin-bottom:2px}
#agentTools .safehint{font-size:12px;color:#bbb;margin:4px 0 8px}
.user{background:#2f2f2f;border-radius:20px;padding:10px 15px;width:fit-content;max-width:85%;margin-left:auto}
pre{background:#0d0d0d;border-radius:10px;padding:10px;overflow:auto;direction:ltr;text-align:left}.m small button{background:none;color:#aaa}
footer{display:flex;gap:5px;margin:8px;background:#2f2f2f;border-radius:26px;padding:6px}textarea{flex:1;min-width:0;background:none;color:#fff;border:0;outline:0;font-size:16px;resize:none;padding:8px}
.panel{position:fixed;top:0;bottom:0;left:0;width:85%;background:#171717;overflow:auto;padding:12px;display:none}
.panel>*{display:block;width:100%;margin-bottom:8px}.row{display:flex;gap:5px}.row button:first-child{flex:1;text-align:start}
h2{text-align:center;margin-top:20vh}button{cursor:pointer;transition:transform .1s}button:active{transform:scale(.92)}
header button,footer button{width:42px;height:42px;padding:0;border-radius:50%;background:transparent;display:flex;align-items:center;justify-content:center;flex:none;align-self:flex-end}
header button{align-self:center}#go{background:#fff;color:#000}#live{background:#0a84ff;color:#fff}#live.on{background:#e5484d}
.chip{display:block;margin:10px auto;border:1px solid #444;background:transparent;padding:11px 18px}
.chip:before{content:"●";margin-inline-end:9px}.c0:before{color:#10a37f}.c1:before{color:#ef4444}.c2:before{color:#a78bfa}.c3:before{color:#f59e0b}
.acts{display:flex;gap:6px;margin-top:6px}.acts button{background:none;color:#b4b4b4;padding:7px}.acts button.on{color:#fff;background:#3a3a3a}
header #agent{width:auto;height:auto;border-radius:18px;padding:8px 12px;border:1px solid #444;white-space:nowrap}header #agent.on{background:#10a37f;border-color:#10a37f;color:#fff}
header #phone{width:38px;height:38px;border-radius:50%;padding:0;border:1px solid #444;font-size:17px}header #phone.on{background:#0a84ff;border-color:#0a84ff}
header #stopphone{background:#e5484d;color:#fff;border-radius:16px;padding:7px 12px;white-space:nowrap}
footer #mic.on{background:#e5484d;color:#fff}
#menu{margin:0 8px;background:#2f2f2f;border-radius:18px;padding:6px;width:180px}#menu button{display:block;width:100%;text-align:start;background:none}#chip{margin:0 12px;align-self:flex-start}[hidden]{display:none!important}
#addbtn{background:#10a37f}.pic{display:block;max-width:220px;max-height:260px;border-radius:14px;margin-bottom:6px}
.doc{border:1px solid #555;border-radius:12px;padding:10px;margin-bottom:6px}#chip{width:auto}#chip img{height:56px;border-radius:10px;vertical-align:middle;margin-inline-end:8px}#form>*{display:block;width:100%;margin-bottom:8px}
#over{padding:30vh 24px 0;text-align:center}#over h2{color:#fff}#over p{color:#aaa}
</style>
<div id=over hidden><h2 onclick="taps++;if(taps>=5){taps=0;$('codebox').hidden=false}">Trial ختم ہو گیا</h2><p>جاری رکھنے کے لیے Ibrar Ali Bakhsh سے رابطہ کریں۔</p><div id=codebox hidden><input id=lic placeholder="Code" autocomplete=off><button onclick="post('unlock',{code:$('lic').value})">Unlock</button></div></div>
<header><button id=menubtn onclick="menuTap()" aria-label="Menu"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h16M4 16h10"/></svg></button><b id=title>Ibrar AI</b><button id=agent onclick="post('agent')">Ibrar Agent</button><button id=phone onclick="post('phone')" aria-label="Phone control">📱</button><button id=stopphone hidden onclick="post('phone_stop')">⏹ Stop</button><button onclick="post('new')" aria-label="New chat"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6M17.5 3.5a2.1 2.1 0 0 1 3 3L12 15l-4 1 1-4z"/></svg></button><button onclick="open_('set')">⋯</button></header>
<div id=log></div>
<section id=agentTools hidden>
  <b>Cybersecurity learning library</b>
  <div class=safehint>Target URL صرف مقامی نوٹ ہے؛ ایپ اس ویب سائٹ کو اسکین یا کھولتی نہیں۔ صرف اپنی اجازت یافتہ حدود میں دستی جائزہ لیں۔</div>
  <input id=targetUrl type=url inputmode=url placeholder="Target URL (صرف نوٹ، کوئی اسکین نہیں)" autocomplete=off>
  <input id=toolSearch type=search placeholder="Tool name یا category تلاش کریں" oninput="renderToolList()">
  <div id=toolList></div>
</section>
<div id=menu hidden><button onclick="attach('file')">📄 Files</button><button onclick="attach('photo')">🖼 Photos</button><button onclick="attach('camera')">📷 Camera</button><button id=vidbtn onclick="videoGen()">🎬 Video (paid, slow)</button></div>
<button id=chip hidden onclick="post('clear')"></button>
<footer><button class=ic aria-label=Attach onclick="$('menu').hidden=!$('menu').hidden"><svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg></button><textarea id=t rows=1 dir=auto placeholder="Message Ibrar AI" data-ph2="Message Ibrar Agent"></textarea><button id=mic onclick="post('mic')" class=ic aria-label="Mic"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3M5 11a7 7 0 0 0 14 0M12 18v3"/></svg></button><button id=live onclick="post('live')" class=ic aria-label="Live voice"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4"/></svg></button><button id=go onclick=send() aria-label="Send"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M5 12l7-7 7 7"/></svg></button></footer>
<div class=panel id=side></div>
<div class=panel id=set><button onclick=close_()>✕ Close</button>AI provider<select id=prov onchange="post('select',{name:this.value})"></select>
API key<input id=key type=password>Model<input id=model>API URL<input id=url><button onclick=save()>Save</button>
<button id=addbtn onclick="$('form').hidden=!$('form').hidden">＋ Add New Provider</button>
<div id=form hidden><input id=name placeholder="Provider name"><input id=nurl placeholder="API URL (https://.../chat/completions)"><input id=nmodel placeholder="Model name"><input id=nkey type=password placeholder="API key"><button onclick=add()>Add provider</button><small id=err></small></div>
<button onclick="post('remove')">Delete custom provider</button>Gemini voice<select id=voice onchange="post('voice',{name:this.value})"></select>Mic language<select id=lang onchange="post('lang',{name:this.value})"></select></div>
<script>
var q=[],S;function $(i){return document.getElementById(i)}
var taps=0;
function post(a,d){q.push(Object.assign({a:a},d));if(a=='new'||a=='open')close_()}
function take(){var x=q;q=[];return JSON.stringify(x)}
function open_(i){close_();$(i).style.display='block'}function close_(){$('side').style.display=$('set').style.display='none'}
function menuTap(){S&&S.agent?post('agent'):open_('side')}
var ICON_MENU='<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h16M4 16h10"/></svg>';
var ICON_BACK='<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5M11 18l-6-6 6-6"/></svg>';
function attach(k){$('menu').hidden=true;post('attach',{name:k})}
function videoGen(){$('menu').hidden=true;var v=$('t').value.trim();if(!v){alert('پہلے وڈیو کی تفصیل لکھیں، پھر 🎬 Video دبائیں۔');return}if(!confirm('یہ Gemini API کے پیسے خرچ کرے گا اور 1-2 منٹ لگ سکتے ہیں۔ جاری رکھیں؟'))return;$('t').value='';post('video',{text:v})}
function send(){var v=$('t').value.trim();if(v&&!S.busy&&!S.phone_busy){post('send',{text:v});$('t').value=''}}
function save(){post('save',{key:$('key').value,model:$('model').value,url:$('url').value})}
function add(){var v={};['name','nkey','nmodel','nurl'].forEach(function(i){v[i]=$(i).value.trim()});
var bad=!v.name||!v.nkey||!v.nmodel||v.nurl.indexOf('https://')!=0?'सारे खाने भरें; URL https:// से शुरू हो':S.providers[v.name]?'यह नाम पहले से है':'';
$('err').textContent=bad;if(bad)return;post('add',{name:v.name,key:v.nkey,model:v.nmodel,url:v.nurl});['name','nkey','nmodel','nurl'].forEach(function(i){$(i).value=''});$('form').hidden=true}
function el(tag,text,parent,fn){var e=document.createElement(tag);e.textContent=text;if(fn)e.onclick=fn;parent.appendChild(e);return e}
function msg(role,text,file){var d=el('div','',$('log'));d.className='m '+role;d.dir='auto';
if(file){if(file.thumb){var im=el('img','',d);im.className='pic';im.src='data:image/jpeg;base64,'+file.thumb}else el('div','📄 '+file.name,d).className='doc'}if(text.indexOf('VIDEO_B64:')==0){var v=document.createElement('video');v.controls=true;v.style.cssText='max-width:100%;border-radius:10px';v.src='data:video/mp4;base64,'+text.slice(10);d.appendChild(v);return}
text.split('```').forEach(function(p,i){if(i%2){var c=p.replace(/^[^\n]*\n/,'');el('button','Copy code',d,function(){post('copy',{text:c})});var lang=p.split('\n')[0].trim().toLowerCase();if(['html','js','javascript','python','py'].indexOf(lang)>=0)el('button','▶ Run',d,function(){runCode(lang,c)});el('code',c,el('pre','',d))}
else p.split('**').forEach(function(x,j){el(j%2?'b':'span',x,d)})});
if(role=='assistant'){var row=el('div','',d);row.className='acts';row.dir='ltr';
icon(row,'Copy','M10 8h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2M8 16H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v2',function(){post('copy',{text:text})});
var up='M7 10v10H4V10zM7 10l5-7c2 0 3 1 2 4l-1 3h6c1 0 2 1 1.7 2.3l-1.5 6c-.3 1-1 1.7-2.2 1.7H7';
var a=icon(row,'Like',up,function(){a.classList.toggle('on');b.classList.remove('on')});
var b=icon(row,'Dislike',up,function(){b.classList.toggle('on');a.classList.remove('on')});b.firstChild.style.transform='rotate(180deg)';
icon(row,'Listen','M4 9v6h4l5 4V5L8 9zM16 9a4 4 0 0 1 0 6M19 6a8 8 0 0 1 0 12',function(){post('speak',{text:text})});
icon(row,'Share','M8.6 10.8l6.8-3.6M8.6 13.2l6.8 3.6M6 9a3 3 0 1 0 0 6 3 3 0 1 0 0-6M18 3a3 3 0 1 0 0 6 3 3 0 1 0 0-6M18 15a3 3 0 1 0 0 6 3 3 0 1 0 0-6',function(){post('share',{text:text})});
icon(row,'More','M12 5h.01M12 12h.01M12 19h.01',function(){more.hidden=!more.hidden});
var more=el('button','Regenerate',d,function(){var u=S.msgs.filter(function(m){return m[0]=='user'}).pop();if(u&&!S.busy)post('send',{text:u[1]})});more.hidden=true}}
function icon(row,label,path,fn){var x=el('button','',row,fn);x.setAttribute('aria-label',label);x.innerHTML='<svg viewBox="0 0 24 24" width="21" height="21" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="'+path+'"/></svg>';return x}
function render(n){var old=S;S=n;if(old&&old.busy&&!n.busy&&n.agent)setTimeout(autoCheck,300);if(!n.trial_over){$('over').hidden=true;document.querySelector('header').hidden=document.querySelector('#log').hidden=document.querySelector('footer').hidden=false}if(n.trial_over){$('over').hidden=false;document.querySelector('header').hidden=document.querySelector('#log').hidden=document.querySelector('footer').hidden=true;return}$('title').textContent=n.phone_busy?'Working on your phone…':(n.busy?'Thinking…':(n.agent?'Ibrar Agent':'Ibrar AI'));$('menubtn').innerHTML=n.agent?ICON_BACK:ICON_MENU;$('agent').hidden=n.agent;$('vidbtn').hidden=!n.agent;$('agentTools').hidden=!n.agent;if(n.agent)renderToolList();$('live').classList.toggle('on',n.voice);$('agent').classList.toggle('on',n.agent);$('phone').classList.toggle('on',n.phone);$('stopphone').hidden=!n.phone_busy;$('mic').classList.toggle('on',n.rec);$('chip').hidden=!n.file;$('chip').textContent=(n.thumb?'':'📄 ')+n.file+'  ✕';if(n.thumb){var ci=document.createElement('img');ci.src='data:image/jpeg;base64,'+n.thumb;$('chip').prepend(ci)}$('t').placeholder=n.phone?'फोन से कहें (जैसे: Ali ko WhatsApp par likho...)':(n.agent?$('t').dataset.ph2:'Message Ibrar AI');
$('log').innerHTML='';if(!n.msgs.length){el('h2','What can I help with?',$('log'));$('log').lastChild.insertAdjacentHTML('afterbegin','<svg viewBox="0 0 400 400" width="84" height="84" style="display:block;margin:0 auto 12px;background:#1e1650;border-radius:22px"><path d="M360 255A170 170 0 1 1 285 53" fill="none" stroke="#50dce6" stroke-width="22" stroke-linecap="round"/><path d="M200 75Q215 185 325 200Q215 215 200 325Q185 215 75 200Q185 185 200 75Z" fill="#fff"/><path d="M315 33Q322 78 367 85Q322 92 315 137Q308 92 263 85Q308 78 315 33Z" fill="#fbbf24"/></svg>');(n.agent?['Find bugs in this code','Fix my indentation','Explain this error','Review my function']:['Write Python code','Fix an error in my code','اردو میں سمجھائیں','हिंदी में समझाओ']).forEach(function(x,k){el('button',x,$('log'),function(){$('t').value=x+': ';$('t').focus()}).className='chip c'+k})}
n.msgs.forEach(function(m){msg(m[0],m[1],m[2])});if(n.note)msg('note',n.note);$('log').scrollTop=1e9;
var side=$('side');side.innerHTML='';el('button','✕ Close',side,close_);el('button','＋ New chat',side,function(){post('new')});
n.chats.forEach(function(c){var r=el('div','',side);r.className='row';el('button',c[1].slice(0,30),r,function(){post('open',{id:c[0]})});el('button','×',r,function(){post('delete',{id:c[0]})})});
if(!old||old.sel!=n.sel||old.rev!=n.rev){fill('prov',Object.keys(n.providers),n.sel);fill('lang',n.langs,n.lang);fill('voice',n.voices,n.voice_name);var p=n.providers[n.sel];['key','model','url'].forEach(function(k){$(k).value=p[k]})}}
function fill(i,list,v){$(i).innerHTML='';list.forEach(function(x){el('option',x,$(i))});$(i).value=v}
var CYBER_TOOLS=[
['Wireshark','Traffic analysis','Packet-analysis learning reference; no capture is started by Ibrar Agent.'],
['tcpdump','Traffic analysis','Command-line packet capture reference.'],['Zeek','Network monitoring','Network-traffic metadata and monitoring concepts.'],['Suricata','Network monitoring','IDS/IPS concepts and alert terminology.'],['Snort','Network monitoring','Rule-based network intrusion detection concepts.'],['Arkime','Traffic analysis','Large-scale packet indexing and review concepts.'],['NetworkMiner','Traffic analysis','Network-forensics terminology and workflows.'],['Brim','Traffic analysis','PCAP investigation and data exploration reference.'],
['Nmap','Asset discovery','Host and service discovery tool overview only; no scans are run.'],['Masscan','Asset discovery','High-speed port-scanning tool overview only.'],['RustScan','Asset discovery','Port-scanner concepts and limitations.'],['arp-scan','Asset discovery','Local-network discovery concepts.'],['Amass','Asset discovery','Attack-surface mapping concepts; no enumeration performed.'],['theHarvester','Asset discovery','Public-information gathering overview.'],['SpiderFoot','Asset discovery','OSINT automation concepts.'],['Recon-ng','Asset discovery','Modular reconnaissance framework overview.'],
['Nessus','Vulnerability management','Vulnerability assessment concepts and report terminology.'],['OpenVAS','Vulnerability management','Vulnerability management overview.'],['Greenbone','Vulnerability management','Open vulnerability-management platform overview.'],['Qualys','Vulnerability management','Enterprise vulnerability-management concepts.'],['Tenable','Vulnerability management','Exposure-management terminology.'],['Rapid7 InsightVM','Vulnerability management','Risk-based vulnerability management overview.'],['Nuclei','Web security','Template-based testing tool overview only; no templates are executed.'],['Nikto','Web security','Web-server assessment terminology only.'],['OWASP ZAP','Web security','Web application security concepts and report reading.'],['Burp Suite','Web security','Proxy and web-testing concepts; no requests are sent.'],['Wapiti','Web security','Web vulnerability scanner overview only.'],['Arachni','Web security','Web application scanner history and concepts.'],['w3af','Web security','Web application auditing concepts.'],['WhatWeb','Web security','Technology fingerprinting concepts only.'],['Wappalyzer','Web security','Website technology-identification overview.'],
['Semgrep','Code review','Static application security testing concepts.'],['Bandit','Code review','Python security linting concepts.'],['CodeQL','Code review','Code query and vulnerability-analysis concepts.'],['SonarQube','Code review','Static code-quality and security report interpretation.'],['Checkov','Cloud security','Infrastructure-as-code policy review concepts.'],['Trivy','Cloud security','Container and dependency vulnerability report concepts.'],['Grype','Cloud security','Software-bill-of-materials vulnerability matching concepts.'],['Syft','Cloud security','SBOM generation concepts; no scan is launched here.'],['Gitleaks','Secret detection','Accidental secret exposure concepts; no repository is accessed.'],['detect-secrets','Secret detection','Secret-scanning concepts and false-positive handling.'],['TruffleHog','Secret detection','Secret-detection tool overview only.'],
['MobSF','Mobile security','Android/iOS application security report concepts.'],['JADX','Mobile security','Android package decompilation concepts.'],['apktool','Mobile security','Android resource and manifest inspection concepts.'],['Frida','Mobile security','Dynamic instrumentation concepts only.'],['Objection','Mobile security','Mobile runtime exploration concepts only.'],['Drozer','Mobile security','Android security assessment history and concepts.'],
['Autopsy','Digital forensics','Forensic case review and evidence-handling concepts.'],['Sleuth Kit','Digital forensics','Disk-forensics terminology and workflows.'],['Volatility','Digital forensics','Memory-forensics concepts and report interpretation.'],['YARA','Malware analysis','Pattern-matching rule concepts; no malware is run.'],['Ghidra','Reverse engineering','Static reverse-engineering concepts.'],['Radare2','Reverse engineering','Binary analysis concepts.'],['Cutter','Reverse engineering','GUI reverse-engineering concepts.'],['REMnux','Malware analysis','Malware-analysis lab distribution overview; no samples executed.'],['CAPE Sandbox','Malware analysis','Sandbox report interpretation only.'],['ANY.RUN','Malware analysis','Interactive sandbox concepts; no upload or execution.'],
['Kube-bench','Cloud security','Kubernetes configuration benchmark concepts.'],['kube-hunter','Cloud security','Kubernetes security tool overview only; no probing.'],['Prowler','Cloud security','Cloud security posture report concepts.'],['ScoutSuite','Cloud security','Multi-cloud audit report terminology.'],['CloudSploit','Cloud security','Cloud configuration risk concepts.'],['kubeaudit','Cloud security','Kubernetes manifest review concepts.'],['Falco','Cloud security','Runtime threat-detection concepts.'],['OSSEC','Endpoint security','Host-based intrusion detection concepts.'],['Wazuh','Endpoint security','Endpoint monitoring and alert triage concepts.'],['Velociraptor','Endpoint security','Endpoint visibility and forensic collection concepts.'],['osquery','Endpoint security','Endpoint telemetry query concepts.'],['Sysmon','Endpoint security','Windows event telemetry concepts.'],['Lynis','System auditing','Linux system hardening audit concepts.'],['OpenSCAP','System auditing','Configuration compliance concepts.'],['CIS-CAT','System auditing','CIS benchmark assessment concepts.'],
['MITRE ATT&CK','Knowledge base','Adversary behavior taxonomy and defensive mapping.'],['D3FEND','Knowledge base','Defensive technique knowledge base.'],['CVE','Knowledge base','Public vulnerability identifier reference.'],['NVD','Knowledge base','Vulnerability records and severity terminology.'],['CWE','Knowledge base','Common software weakness classification.'],['CVSS','Knowledge base','Vulnerability severity scoring framework.'],['OWASP Top 10','Knowledge base','Common web application risk categories.'],['OWASP ASVS','Knowledge base','Application security verification standard.'],['OWASP MASVS','Knowledge base','Mobile application security verification standard.'],['FIRST EPSS','Knowledge base','Exploit prediction score interpretation.'],['CISA KEV','Knowledge base','Known exploited vulnerability catalog.'],['CIS Benchmarks','Knowledge base','Secure configuration benchmark references.']
];
function renderToolList(){var box=$('toolList');if(!box)return;box.innerHTML='';var q=($('toolSearch').value||'').toLowerCase();var rows=CYBER_TOOLS.filter(function(t){return (t[0]+' '+t[1]+' '+t[2]).toLowerCase().indexOf(q)>=0});el('div',rows.length+' reference entries (non-operational)',box).className='safehint';rows.forEach(function(t){var d=el('div','',box);d.className='toolrow';el('b',t[0]+' · '+t[1],d);el('span',t[2],d)})}
</script>
<div id=runbox hidden style="position:fixed;inset:5% 3%;z-index:99;background:#212121;color:#eee;border:1px solid #666;border-radius:14px;padding:10px;display:flex;flex-direction:column;gap:8px">
<div><button onclick="closeRun()">✕ Close</button> <button id=fixbtn hidden onclick="fixRun()">AI سے ٹھیک کرائیں</button></div>
<div id=runframe style="flex:1;min-height:0"></div><pre id=runlog style="max-height:35%;overflow:auto;margin:0;white-space:pre-wrap"></pre></div>
<style>#runbox[hidden]{display:none!important}</style>
<script>
var runLang='',runSrc='',runErr='';
var autoMode=false,tries=0,endTimer=0;
function autoCheck(){var last=$('log').lastElementChild;if(!last)return;var b=[].filter.call(last.querySelectorAll('button'),function(x){return x.textContent=='▶ Run'});if(b.length){b[b.length-1].click();autoMode=true}}
function textPng(t){var lines=t.split(String.fromCharCode(10)).slice(-30),c=document.createElement('canvas');c.width=600;c.height=40+lines.length*20;var x=c.getContext('2d');x.fillStyle='#111';x.fillRect(0,0,c.width,c.height);x.fillStyle='#eee';x.font='14px monospace';lines.forEach(function(l,i){x.fillText(l.slice(0,70),10,30+i*20)});return c.toDataURL('image/png')}
function showPng(u){var i=document.createElement('img');i.src=u;i.alt='PNG';i.style.cssText='display:block;max-width:100%;border:1px solid #666';$('runlog').appendChild(i)}
function finishRun(png){if(runErr){if(autoMode&&tries<2){tries++;$('runlog').textContent+='AI ٹھیک کر رہا ہے...';endTimer=setTimeout(fixRun,1500)}else{if(autoMode)$('runlog').textContent+='❌ ابھی بھی error ہے';tries=0}}else{tries=0;$('runlog').textContent+='✅ چل گیا، کوئی error نہیں پکڑا گیا';if(runLang!='html')showPng(textPng($('runlog').textContent))}}
function closeRun(){clearTimeout(endTimer);autoMode=false;$('runbox').hidden=true;$('runframe').innerHTML=''}
function fixRun(){post('send',{code:1,text:'This '+runLang+' code failed. Error: '+runErr+'. Fix it and send the full code.'+String.fromCharCode(10)+'```'+runLang+String.fromCharCode(10)+runSrc+'```'});closeRun()}
window.addEventListener('message',function(e){var f=$('runframe').firstChild;if(!f||e.source!==f.contentWindow)return;var m=e.data||{};if(m.png){showPng(m.png);return}if(m.end){clearTimeout(endTimer);endTimer=setTimeout(finishRun,1000);return}$('runlog').textContent+=m.t+String.fromCharCode(10);if(m.err){runErr=String(m.t).slice(-1500);$('fixbtn').hidden=false}});
function runCode(lang,code){closeRun();runLang=lang;runSrc=code;runErr='';$('runlog').textContent='';$('fixbtn').hidden=true;$('runbox').hidden=false;
var open='<scr'+'ipt>',end='</scr'+'ipt>',j=JSON.stringify(code).replace(/</g,'\\u003c');
var hook=open+"function say(t,x){parent.postMessage({t:String(t),err:!!x},'*')}console.log=function(){say([].join.call(arguments,' '))};console.error=function(){say([].join.call(arguments,' '),1)};onerror=function(m,u,l){say(m+' (line '+l+')',1)};onunhandledrejection=function(e){say(e.reason,1)};"+end;
var body;
if(lang=='html')body=code+open+'addEventListener("load",function(){setTimeout(function(){parent.postMessage({end:1},"*");var s=document.createElement("script");s.src="https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js";s.onload=function(){html2canvas(document.body).then(function(c){parent.postMessage({png:c.toDataURL()},"*")})};document.head.appendChild(s)},1000)})'+end;
else if(lang=='js'||lang=='javascript')body=open+'var s=document.createElement("script");s.textContent='+j+';document.body.appendChild(s);parent.postMessage({end:1},"*")'+end;
else body=open+'say("Python load ہو رہا ہے...")'+end+'<scr'+'ipt src="https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js">'+end+open+'(async function(){try{var py=await loadPyodide();py.setStdout({batched:function(t){say(t)}});py.setStderr({batched:function(t){say(t)}});await py.loadPackagesFromImports('+j+');await py.runPythonAsync('+j+');}catch(e){say(e.message||e,1)}parent.postMessage({end:1},"*")})()'+end;
var f=document.createElement('iframe');f.setAttribute('sandbox','allow-scripts');f.style.cssText='width:100%;height:100%;border:0;background:#fff';f.srcdoc='<!doctype html><body>'+hook+body;$('runframe').appendChild(f)}
</script>"""

UNLOCK_CODE = "Ibrar2026"


def trial_active(store):
    return store.lifetime or time.time() - store.installed_at < TRIAL_HOURS * 3600


class Bridge:
    def __init__(self, store):
        self.store, self.chat = store, store.new_id()
        self.main_chat = self.chat
        self.busy = self.speak_next = self.voice = False
        self.player = self.web = None
        self.engine = None
        self.engine_ok = False
        self.last_text = ""
        self.turn = 0
        self.recorder = self.attachment = None
        self.agent = False
        self.note, self.rev = "", 0
        self.phone_mode = False
        self.phone_stop = False
        self.phone_busy = False
        self.agent_seq = 0
        fd = phone_files_dir()
        self.phone_dir = os.path.join(fd, "agent") if fd else None
        if self.phone_dir:
            os.makedirs(self.phone_dir, exist_ok=True)

    def start(self):
        from android.runnable import run_on_ui_thread
        from jnius import autoclass, PythonJavaClass, java_method
        bridge = self

        class Reply(PythonJavaClass):
            __javainterfaces__ = ["android/webkit/ValueCallback"]
            __javacontext__ = "app"

            @java_method("(Ljava/lang/Object;)V")
            def onReceiveValue(self, value):
                Clock.schedule_once(lambda *_: bridge.receive(str(value)))

        self.reply = Reply()
        activity = autoclass("org.kivy.android.PythonActivity").mActivity

        @run_on_ui_thread
        def create():
            web = autoclass("android.webkit.WebView")(activity)
            web.getSettings().setJavaScriptEnabled(True)
            web.loadDataWithBaseURL(None, HTML, "text/html", "utf-8", None)
            activity.getWindow().setSoftInputMode(16)
            activity.addContentView(web, autoclass("android.view.ViewGroup$LayoutParams")(-1, -1))
            web.requestFocus()
            self.web = web

        @run_on_ui_thread
        def js(code, callback=None):
            if self.web:
                self.web.evaluateJavascript(code, callback)

        self.js = js
        create()
        self.ready = False
        Clock.schedule_interval(lambda *_: None if trial_active(self.store) else self.refresh_bar(), 30)
        Clock.schedule_interval(lambda *_: self.js(
            "typeof take=='function'?take():null", self.reply), .2)

    def receive(self, value):
        outer = json.loads(value) if value and value != "None" else None
        if outer is None:
            return
        if not self.ready:
            self.ready = True
            self.refresh_bar()
        for event in json.loads(outer):
            self.handle(event)

    def handle(self, e):
        a, st = e["a"], self.store
        if a == "unlock":
            if e.get("code", "").strip() == UNLOCK_CODE:
                st.lifetime = True
                st.save()
            return self.refresh_bar()
        if a == "phone_stop":
            self.phone_stop = True
            return
        if not trial_active(st):
            return
        name = e.get("name", "").strip()
        values = {k: e.get(k, "").strip() for k in ("key", "model", "url")}
        self.note = ""
        if a == "phone":
            self.phone_mode = not self.phone_mode
            return self.refresh_bar()
        if a == "send":
            if self.phone_mode and not e.get("code") and not is_owner_code(e["text"]):
                return self.start_phone_task(e["text"])
            return self.send(e["text"])
        if a == "mic":
            return self.listen()
        if a == "live":
            return self.toggle_voice()
        if a == "speak":
            return self.speak(e["text"])
        if a == "video":
            if self.chat != AGENT_CHAT:
                return self.fail("ویڈیو صرف Ibrar Agent کے اندر بنائی جا سکتی ہے۔")
            return self.gen_video(e["text"])
        if a == "agent":
            self.agent = not self.agent
            if self.agent:
                self.main_chat = self.chat
                self.chat = AGENT_CHAT
            else:
                self.chat = self.main_chat
            return self.refresh_bar()
        if a == "attach":
            return self.pick(name)
        if a == "clear":
            self.attachment = None
            return self.refresh_bar()
        if a == "share":
            return self.share(e["text"])
        if a == "copy":
            return Clipboard.copy(e["text"])
        if a == "new":
            if self.agent:
                st.delete(AGENT_CHAT)
            else:
                self.chat = st.new_id()
        elif a == "open":
            self.chat = e["id"]
        elif a == "delete":
            st.delete(e["id"])
            if e["id"] == self.chat:
                self.chat = st.new_id()
        elif a == "select":
            st.selected = name
        elif a == "save":
            st.providers[st.selected].update(values)
        elif a == "add":
            if name and name not in st.providers and all(values.values()) and values["url"].startswith("https://"):
                st.providers[name] = dict(P("openai", "", ""), **values)
                st.selected = name
            else:
                self.note = "Fill every box with a new name. URL must start with https://"
        elif a == "remove" and st.selected not in PRESETS:
            del st.providers[st.selected]
            st.selected = "Google Gemini"
        elif a == "voice":
            st.voice_name = name
        elif a == "lang":
            st.language = name
        st.save()
        self.rev += 1
        self.refresh_bar()

    def share(self, text):
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            intent = Intent(Intent.ACTION_SEND)
            intent.setType("text/plain")
            intent.putExtra(Intent.EXTRA_TEXT, autoclass("java.lang.String")(text))
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            activity.startActivity(Intent.createChooser(intent, None))
        except Exception as e:
            self.bubble("assistant", "Could not share: %s" % e)

    def pick(self, kind):
        if platform != "android":
            return self.fail("Attachments work only on Android.")
        try:
            from android import activity
            from jnius import autoclass, cast
            Intent = autoclass("android.content.Intent")
            current = autoclass("org.kivy.android.PythonActivity").mActivity
            resolver = current.getContentResolver()
            photo = None
            if kind == "camera":
                Media = autoclass("android.provider.MediaStore$Images$Media")
                values = autoclass("android.content.ContentValues")()
                values.put("mime_type", "image/jpeg")
                photo = resolver.insert(Media.EXTERNAL_CONTENT_URI, values)
                intent = Intent("android.media.action.IMAGE_CAPTURE")
                intent.putExtra("output", cast("android.os.Parcelable", photo))
            else:
                intent = Intent(Intent.ACTION_GET_CONTENT)
                intent.setType("image/*" if kind == "photo" else "*/*")
                intent.addCategory(Intent.CATEGORY_OPENABLE)

            def result(code, status, data):
                if code != 78:
                    return
                activity.unbind(on_activity_result=result)
                if status != -1:
                    if photo:
                        resolver.delete(photo, None, None)
                    return
                uri = photo or (data and data.getData())
                if uri:
                    Clock.schedule_once(lambda *_: self.load(resolver, uri))

            activity.bind(on_activity_result=result)
            current.startActivityForResult(intent, 78)
        except Exception as e:
            self.fail("Could not open: %s" % e)

    def load(self, resolver, uri):
        try:
            mime = resolver.getType(uri) or "application/octet-stream"
            fd = resolver.openFileDescriptor(uri, "r").detachFd()
            with os.fdopen(fd, "rb") as f:
                data = f.read(15000001)
            if len(data) > 15000000:
                return self.fail("File is too big (limit 15 MB).")
            name, thumb = "file", ""
            try:
                cursor = resolver.query(uri, None, None, None, None)
                if cursor.moveToFirst():
                    name = cursor.getString(cursor.getColumnIndex("_display_name")) or name
                cursor.close()
            except Exception:
                pass
            if mime.startswith("image/"):
                try:
                    degrees = rotation(data)
                    thumb = base64.b64encode(shrink(data, 480, degrees)).decode()
                    data, mime = shrink(data, 1600, degrees), "image/jpeg"
                except Exception:
                    thumb = ""
            elif not is_media(mime):
                try:
                    data.decode("utf-8")
                except UnicodeDecodeError:
                    return self.fail("This file type is not supported. Use a photo, PDF or text file.")
            self.attachment = (name, mime, data, thumb)
            self.note = ""
            self.refresh_bar()
        except Exception as e:
            self.fail("Could not read the file: %s" % e)

    def refresh_bar(self):
        st = self.store
        if not trial_active(st):
            return self.js("render({msgs:[],chats:[],busy:false,voice:false,agent:false,rec:false,"
                            "file:'',note:'',rev:0,sel:'',providers:{},lang:'',langs:[],"
                            "voice_name:'',voices:[],trial_over:true})")
        state = {"msgs": st.shown(self.chat), "chats": st.chats(), "busy": self.busy,
                 "phone": self.phone_mode, "phone_busy": self.phone_busy,
                 "voice": self.voice, "rec": bool(self.recorder), "agent": self.agent, "providers": st.providers, "sel": st.selected,
                 "lang": st.language, "voice_name": st.voice_name, "voices": VOICES, "langs": list(LANGUAGES), "note": self.note, "file": self.attachment[0] if self.attachment else "",
                 "thumb": self.attachment[3] if self.attachment else "", "rev": self.rev}
        self.js("render(%s)" % json.dumps(state))

    def bubble(self, role, text):
        self.note = text
        self.refresh_bar()

    # ---- phone-control agent -------------------------------------------

    def send_cmd(self, cmd_type, **extra):
        if not self.phone_dir:
            return None
        self.agent_seq += 1
        seq = self.agent_seq
        cmd = {"seq": seq, "type": cmd_type}
        cmd.update(extra)
        result_path = os.path.join(self.phone_dir, "result.json")
        if os.path.exists(result_path):
            os.remove(result_path)  # purana jawab dobara na padhein
        write_json_atomic(os.path.join(self.phone_dir, "cmd.json"), cmd)
        deadline = time.time() + PHONE_TIMEOUT
        while time.time() < deadline:
            res = read_json_safe(result_path)
            if res and res.get("seq") == seq:
                return res
            time.sleep(0.15)
        return None

    def dump_screen(self):
        res = self.send_cmd("dump")
        if not (res and res.get("ok")):
            return None
        return read_json_safe(os.path.join(self.phone_dir, "screen.json"))

    def exec_phone_action(self, action):
        act = action.get("action")
        if act == "tap":
            res = self.send_cmd("tap", node=action.get("node") or {})
        elif act == "type":
            res = self.send_cmd("type", node=action.get("node") or {}, text=action.get("text", ""))
        elif act == "swipe":
            res = self.send_cmd("swipe", x1=action.get("x1", 0), y1=action.get("y1", 0),
                                 x2=action.get("x2", 0), y2=action.get("y2", 0))
        elif act in ("back", "home", "recents"):
            res = self.send_cmd(act)
        elif act == "open_app":
            res = self.send_cmd("open_app", package=action.get("package", ""))
        elif act == "wait":
            time.sleep(1.5)
            return True
        else:
            return False
        return bool(res and res.get("ok"))

    def _phone_say(self, chat, text):
        def go(*_):
            self.store.add(chat, "assistant", text)
            self.refresh_bar()
        Clock.schedule_once(go)

    def start_phone_task(self, goal):
        if self.phone_busy or not goal:
            return
        if not self.phone_dir:
            self.store.add(self.chat, "user", goal)
            self._phone_say(self.chat, "Phone control sirf Android par kaam karta hai.")
            return self.refresh_bar()
        self.phone_stop = False
        self.phone_busy = True
        self.store.add(self.chat, "user", goal)  # SQLite sirf main thread par
        self.refresh_bar()
        threading.Thread(target=self.run_phone_agent, args=(self.chat, goal), daemon=True).start()

    def run_phone_agent(self, chat, goal):
        try:
            self._phone_loop(chat, goal)
        except Exception as e:
            self._phone_say(chat, "Phone control error: %s" % e)
        finally:
            self.phone_busy = False
            Clock.schedule_once(lambda *_: self.refresh_bar())

    def _phone_loop(self, chat, goal):
        cfg = dict(self.store.providers.get("Google Gemini") or next(iter(self.store.providers.values())))
        if not cfg.get("key"):
            cfg = dict(self.store.providers[self.store.selected])
        history = []
        finished = False
        for _step in range(MAX_PHONE_STEPS):
            if self.phone_stop:
                self._phone_say(chat, "Ruk gaya.")
                finished = True
                break
            dump = self.dump_screen()
            if dump is None:
                self._phone_say(chat, "Phone ki screen nahi padh paaye. Settings > Accessibility mein Ibrar AI on karein.")
                finished = True
                break
            nodes, app_pkg = dump.get("nodes", []), dump.get("app", "")
            prompt = build_phone_prompt(goal, app_pkg, nodes, history)
            try:
                backups = backup_configs(self.store.providers, cfg, self.store.selected)
                reply = ask_auto(cfg, backups, [("user", PHONE_SYSTEM + "\n\n" + prompt, None)])
            except Exception as e:
                self._phone_say(chat, "AI se rabta nahi ho saka: %s" % e)
                finished = True
                break
            action = parse_phone_action(reply)
            if action is None:
                history.append("(bad reply, retrying)")
                continue
            say = action.get("say", "")
            if say:
                self._phone_say(chat, "\u27a1\ufe0f " + say)
            act = action.get("action")
            if act == "done":
                history.append("done")
                finished = True
                break
            if act == "ask_user":
                self._phone_say(chat, "\u2753 " + action.get("question", ""))
                finished = True
                break
            ok = self.exec_phone_action(action)
            history.append("%s -> %s" % (act, "ok" if ok else "failed"))
            time.sleep(0.9)
        if not finished:
            self._phone_say(chat, "Zyada steps ho gaye, ruk gaya. Dobara kahein.")

    def send(self, text):
        if self.busy:
            return
        if is_owner_code(text):
            self.owner = True
            self.store.add(self.chat, "user", "********", None)
            self.store.add(self.chat, "assistant", "✅ کوڈ درست ہے۔ خوش آمدید، Ibrar Ali Bakhsh!", None)
            return self.refresh_bar()
        if extra(self, text):
            return
        attached, self.attachment = self.attachment, None
        if attached:
            text = text or "Explain this file."
        msg = self.store.add(self.chat, "user", text, attached)
        self.busy = True
        self.refresh_bar()
        history = self.store.history(self.chat)
        cfg = dict(self.store.providers[self.store.selected])
        # Only Gemini can see files here, so use it while the chat holds one.
        gemini = self.store.providers["Google Gemini"]
        if attached or (gemini.get("key") and any(f for r, t, f in history)):
            cfg = dict(gemini)
        cfg["owner"] = getattr(self, "owner", False)
        if self.agent:
            role, last, file = history[-1]
            history[-1] = (role, AGENT_DETAILS.strip() + "\n\nTask: " + last, file)
        # Files sirf Gemini dekh sakta hai, is liye un ke saath switch nahi.
        backups = () if any(f for r, t, f in history) else backup_configs(
            self.store.providers, cfg, self.store.selected)
        args = (self.chat, cfg, history, msg if attached else None, backups)
        threading.Thread(target=self.work, args=args, daemon=True).start()

    def work(self, chat, cfg, history, new_file=None, backups=()):
        ok = False
        try:
            for attempt in range(3):
                try:
                    answer = ask_auto(cfg, backups, history) or "Empty reply."
                    break
                except (ConnectionError, http.client.IncompleteRead):
                    if attempt == 2:
                        raise
                    time.sleep(3)
            if self.agent:
                answer = check_and_fix(cfg, history, answer, backups)
            ok = True
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:700]
            if e.code == 429:
                answer = ("آج کی مفت بات چیت ختم ہو گئی۔ "
                           "براہ کرم کل دوبارہ کوشش کریں، یا ⋯ میں جاکر کوئی اور AI provider منتخب کریں۔")
            elif new_file and e.code in (400, 413):
                # Don't resend a rejected file with every later message.
                Clock.schedule_once(lambda *_: self.store.drop_file(new_file))
                answer = "Could not send the file: %s" % detail
            elif e.code in (401, 403):
                answer = "API key قبول نہیں ہوئی۔ ⋯ میں جاکر درست key ڈالیں اور Save کریں۔"
            else:
                answer = "API Error %s: %s" % (e.code, detail or e.reason)
        except urllib.error.URLError as e:
            answer = "انٹرنیٹ سے رابطہ نہیں ہو سکا۔ اپنا نیٹ ورک چیک کریں۔ (%s)" % getattr(e, "reason", e)
        except (ConnectionError, http.client.IncompleteRead, TimeoutError) as e:
            answer = ("کنکشن ٹوٹ گیا۔ جواب آنے تک ایپ کھلی اور اسکرین آن رکھیں، "
                      "پھر دوبارہ بھیجیں۔ (%s)" % e)
        except ssl.SSLError as e:
            answer = "SSL سرٹیفکیٹ میں مسئلہ ہے۔ فون کی تاریخ اور وقت درست کریں۔ (%s)" % e
        except Exception as e:
            answer = "خرابی: %s" % e
        Clock.schedule_once(lambda *_: self.done(chat, answer, ok))

    def done(self, chat, answer, ok):
        self.busy = False
        if ok:
            self.store.add(chat, "assistant", answer)
        else:
            self.voice = False
            self.note = answer if chat == self.chat else ""
        self.refresh_bar()
        if ok and not answer.startswith("VIDEO_B64:") and (self.speak_next or self.voice):
            self.speak(answer)
        self.speak_next = False

    def speak(self, text):
        self.stop_audio()
        key = self.store.providers["Google Gemini"].get("key", "")
        text = re.sub(r"```.*?```", " ", text, flags=re.S).replace("*", "").strip()[:3000]
        if text and not key:
            return self.phone_speak(text, self.turn)
        if text:
            args = (key, text, self.store.voice_name, self.turn)
            self.last_text = text
            threading.Thread(target=self.fetch_audio, args=args, daemon=True).start()

    def fetch_audio(self, key, text, voice, turn):
        try:
            audio, error = tts(key, text, voice), ""
        except urllib.error.HTTPError as e:
            audio, error = None, "%s %s" % (e.code, e.read().decode("utf-8", "ignore")[:300])
        except Exception as e:
            audio, error = None, str(e)
        Clock.schedule_once(lambda *_: self.play(audio, error, turn))

    def play(self, audio, error, turn):
        if turn != self.turn:
            return
        if error:  # Gemini limit ya error: phone ki muft awaaz
            return self.phone_speak(self.last_text, turn)
        try:
            from jnius import autoclass
            path = os.path.join(os.path.dirname(self.store.path), "reply.wav")
            with open(path, "wb") as f:
                f.write(audio)
            self.player = autoclass("android.media.MediaPlayer")()
            self.player.setDataSource(path)
            self.player.prepare()
            self.player.start()
            Clock.schedule_once(lambda *_: self.after_audio(turn), self.player.getDuration() / 1000 + .4)
        except Exception as e:
            self.voice = False
            self.bubble("assistant", "Could not play audio: %s" % e)

    def after_audio(self, turn):
        if turn == self.turn and self.voice:
            self.listen()

    def phone_speak(self, text, turn):
        """Android ka TextToSpeech: na API key, na daily limit."""
        if turn != self.turn:
            return
        if platform != "android":
            return self.fail("Voice works only on Android.")
        try:
            from jnius import autoclass, PythonJavaClass, java_method
            TTS = autoclass("android.speech.tts.TextToSpeech")
            if self.engine is None:
                bridge = self

                class Ready(PythonJavaClass):
                    __javainterfaces__ = ["android/speech/tts/TextToSpeech$OnInitListener"]
                    __javacontext__ = "app"

                    @java_method("(I)V")
                    def onInit(self, status):
                        Clock.schedule_once(lambda *_: bridge.engine_ready(status))

                self.engine_ok, self.pending_speech = False, (text, turn)
                self.listener = Ready()
                activity = autoclass("org.kivy.android.PythonActivity").mActivity
                self.engine = TTS(activity, self.listener)
                return
            if not self.engine_ok:
                self.pending_speech = (text, turn)
                return
            if re.search("[\u0900-\u097f]", text):
                tag = "hi-IN"
            elif re.search("[\u0679\u0688\u0691\u06ba\u06be\u06c1\u06cc\u06d2]", text):
                tag = "ur-PK"
            elif re.search("[\u0600-\u06ff]", text):
                tag = "ar-SA"
            else:
                tag = "en-US"
            Locale = autoclass("java.util.Locale")
            if self.engine.setLanguage(Locale.forLanguageTag(tag)) < 0:
                return self.fail("Phone mein %s voice nahi hai. Settings > Text-to-speech "
                                 "mein install karein." % tag)
            if self.engine.speak(autoclass("java.lang.String")(text), 0, None, "ibrar") != 0:
                return self.fail("Phone ki awaaz shuru nahi ho saki.")
            Clock.schedule_once(lambda *_: self.wait_speech(turn), 1.5)
        except Exception as e:
            self.fail("Phone voice error: %s" % e)

    def engine_ready(self, status):
        if status != 0:
            self.engine = None
            return self.fail("Phone mein Text-to-speech engine nahi mila.")
        self.engine_ok = True
        self.phone_speak(*self.pending_speech)

    def wait_speech(self, turn):
        if turn != self.turn:
            return
        if self.engine.isSpeaking():
            Clock.schedule_once(lambda *_: self.wait_speech(turn), .4)
        else:
            self.after_audio(turn)

    def stop_audio(self):
        self.turn += 1
        if self.engine and self.engine_ok:
            self.engine.stop()
        if self.player:
            self.player.release()
            self.player = None

    def toggle_voice(self):
        self.voice = not self.voice
        self.note = ""
        self.refresh_bar()
        if self.voice:
            self.listen()
        else:
            self.cancel_recording()
            self.stop_audio()
            self.refresh_bar()

    def speak_last(self):
        answers = [t for r, t in self.store.messages(self.chat) if r == "assistant"]
        if answers:
            self.speak(answers[-1])

    def listen(self):
        if self.recorder:
            return self.finish_recording()
        if platform != "android":
            return self.fail("Voice input works only on Android.")
        groq = self.store.providers["Groq"].get("key", "").strip()
        if not (groq or self.store.providers["Google Gemini"].get("key")):
            return self.fail("Mic ke liye ⋯ mein Groq ya Gemini ki API key dalein.")
        try:
            from android.permissions import request_permissions, check_permission, Permission
            if not check_permission(Permission.RECORD_AUDIO):
                request_permissions([Permission.RECORD_AUDIO])
                return self.fail("Allow the microphone, then tap the mic again.")
            from jnius import autoclass
            self.stop_audio()
            self.path = os.path.join(os.path.dirname(self.store.path), "me.m4a" if groq else "me.aac")
            rec = autoclass("android.media.MediaRecorder")()
            rec.setAudioSource(1)
            rec.setOutputFormat(2 if groq else 6)  # Groq: m4a
            rec.setAudioEncoder(3)
            rec.setOutputFile(self.path)
            rec.prepare()
            rec.start()
            self.recorder, self.spoke, self.quiet, self.ticks = rec, False, 0, 0
            self.timer = Clock.schedule_interval(self.watch, .2)
            self.refresh_bar()
        except Exception as e:
            self.fail("Could not record: %s" % e)

    def watch(self, *_):
        level = self.recorder.getMaxAmplitude()
        self.ticks += 1
        if level > 1800:
            self.spoke, self.quiet = True, 0
        else:
            self.quiet += 1
        # stop after 1.6s of silence following speech, or after 60s
        if (self.spoke and self.quiet >= 8) or self.ticks >= 300:
            self.finish_recording()
        elif not self.spoke and self.ticks >= 50:
            self.cancel_recording()
            self.end_voice()

    def cancel_recording(self):
        if not self.recorder:
            return True
        self.timer.cancel()
        rec, self.recorder = self.recorder, None
        try:
            rec.stop()
            return True
        except Exception:
            return False
        finally:
            rec.release()

    def finish_recording(self):
        if not self.cancel_recording():
            return self.end_voice()
        self.refresh_bar()
        with open(self.path, "rb") as f:
            audio = f.read()
        groq = self.store.providers["Groq"].get("key", "").strip()
        key = groq or self.store.providers["Google Gemini"]["key"]
        args = (key, audio,
                LANGUAGES.get(self.store.language, ""), self.turn)
        threading.Thread(target=self.fetch_words, args=args, daemon=True).start()

    def fetch_words(self, key, audio, language, turn):
        try:
            hear = groq_transcribe if self.path.endswith(".m4a") else transcribe
            words, error = hear(key, audio, language), ""
        except Exception as e:
            words, error = "", str(e)

        def show(*_):
            if turn != self.turn:
                return
            if words:
                self.heard(words)
            else:
                self.fail("Awaaz samajh nahi aayi. " + error)
        Clock.schedule_once(show)

    def gen_video(self, prompt):
        key = self.store.providers["Google Gemini"].get("key", "")
        if not key:
            return self.fail("ویڈیو بنانے کے لیے Google Gemini کی API key ⋯ میں ڈالیں۔")
        if self.busy:
            return self.bubble("assistant", "پچھلا کام ابھی جاری ہے، تھوڑا انتظار کریں۔")
        chat = self.chat
        self.store.add(chat, "user", "🎬 " + prompt)
        self.busy = True
        self.note = ""
        self.refresh_bar()
        args = (chat, key, prompt, self.turn)
        threading.Thread(target=self.video_job, args=args, daemon=True).start()

    def video_job(self, chat, key, prompt, turn):
        try:
            name = start_video(key, prompt)
            data = None
            for _ in range(40):
                time.sleep(6)
                op = poll_video(key, name)
                if op.get("done"):
                    if "error" in op:
                        raise RuntimeError(op["error"].get("message", "Video failed"))
                    sample = op["response"]["generateVideoResponse"]["generatedSamples"][0]
                    data = fetch_video(key, sample["video"]["uri"])
                    break
            if data is None:
                raise RuntimeError("وقت ختم ہو گیا، دوبارہ کوشش کریں۔")
            answer, ok = "VIDEO_B64:" + base64.b64encode(data).decode(), True
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:300]
            if e.code in (401, 403):
                answer = "API key قبول نہیں ہوئی، یا ویڈیو کے لیے billing فعال نہیں ہے۔"
            else:
                answer = "ویڈیو نہیں بن سکی (%s): %s" % (e.code, detail)
            ok = False
        except Exception as e:
            answer, ok = "ویڈیو نہیں بن سکی: %s" % e, False
        Clock.schedule_once(lambda *_: self.done(chat, answer, ok))

    def fail(self, message):
        self.voice = False
        self.bubble("assistant", message)

    def end_voice(self):
        self.voice = False
        self.refresh_bar()

    def heard(self, words):
        if self.phone_mode and not is_owner_code(words):
            return self.start_phone_task(words)
        self.speak_next = not self.busy
        self.send(words)


# ---------- تصویر ایڈیٹنگ اور خود اپڈیٹ ----------
IMAGE_MODEL = "gemini-nano-banana-2.1"
EDIT_WORDS = ("بدل", "ہٹا", "لگا", "ایڈٹ", "बदल", "हटा", "लगा", "एडिट",
              "edit", "remove", "change", "replace", "background")


def code_dir():
    return os.environ.get("APP_DIR") or os.path.dirname(os.path.abspath(__file__))


def edit_image(key, prompt, mime, data):
    url = ("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
           % IMAGE_MODEL)
    body = {"contents": [{"parts": gemini_parts(prompt, (mime, data))}]}
    req = urllib.request.Request(url, json.dumps(body).encode(), {
        "Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=180,
                                context=ssl.create_default_context(cafile=CA_FILE)) as res:
        reply = json.load(res)
    text, image = "", None
    for part in reply["candidates"][0]["content"]["parts"]:
        if "inlineData" in part:
            image = base64.b64decode(part["inlineData"]["data"])
        text += part.get("text", "")
    if not image:
        raise ValueError(text or "تصویر واپس نہیں آئی۔")
    return text, image


def save_gallery(data):
    from jnius import autoclass
    Media = autoclass("android.provider.MediaStore$Images$Media")
    values = autoclass("android.content.ContentValues")()
    values.put("_display_name", "IbrarAI_%d.jpg" % time.time())
    values.put("mime_type", "image/jpeg")
    resolver = autoclass("org.kivy.android.PythonActivity").mActivity.getContentResolver()
    uri = resolver.insert(Media.EXTERNAL_CONTENT_URI, values)
    fd = resolver.openFileDescriptor(uri, "w").detachFd()
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def background(bridge, job, finish):
    """job دوسرے thread میں، finish اصل thread میں چلتا ہے۔"""
    chat = bridge.chat
    bridge.busy = True
    bridge.refresh_bar()

    def done(result, error):
        bridge.busy = False
        try:
            if error:
                raise error
            finish(chat, result)
        except Exception as e:
            bridge.store.add(chat, "assistant", "خرابی: %s" % e)
        bridge.refresh_bar()

    def run():
        try:
            result, error = job(), None
        except Exception as e:
            result, error = None, e
        Clock.schedule_once(lambda *_: done(result, error))

    threading.Thread(target=run, daemon=True).start()


def make_update(cfg, source, request):
    prompt = ("Change this Kivy app as requested. Reply ONLY with edit blocks:\n"
              "<<<FIND\nexact old lines\n===\nnew lines\n>>>\n"
              "Each FIND text must occur exactly once. Never remove extra(), "
              "run_update(), the trial or the unlock checks.\n\nREQUEST: "
              + request + "\n\nSOURCE:\n" + source)
    answer = ask(cfg, [("user", prompt, None)])
    blocks = re.findall(r"<<<FIND\n(.*?)\n===\n(.*?)\n?>>>[ \t]*$", answer, re.S | re.M)
    if not blocks:
        raise ValueError("AI نے کوئی تبدیلی نہیں دی:\n" + answer[:500])
    for old, new in blocks:
        if source.count(old) != 1:
            raise ValueError("تبدیلی صحیح جگہ نہیں ملی، دوبارہ کوشش کریں۔")
        source = source.replace(old, new)
    compile(source, "update.py", "exec")  # syntax کی جانچ
    if "def extra(" not in source or "def run_update(" not in source:
        raise ValueError("اپڈیٹ نے ضروری حصہ ہٹا دیا، رد کر دی گئی۔")
    return source, blocks


def extra(bridge, text):
    """True اگر پیغام تصویر ایڈیٹنگ یا کوڈ اپڈیٹ کا تھا۔"""
    text, st, chat = text.strip(), bridge.store, bridge.chat
    key = st.providers["Google Gemini"].get("key", "").strip()
    folder = os.path.dirname(st.path)
    update = os.path.join(folder, "update.py")

    def say(message):
        st.add(chat, "assistant", message)
        bridge.refresh_bar()
        return True

    photo = bridge.attachment
    is_photo = bool(photo) and photo[1].startswith("image/")
    if text.startswith("/edit") or (is_photo and any(w in text.lower() for w in EDIT_WORDS)):
        if not is_photo:
            files = [f for r, t, f in st.history(chat) if f and f[0].startswith("image/")]
            if not files:
                return say("پہلے کوئی تصویر لگائیں۔")
            photo = None
            mime, data = files[-1]
        else:
            mime, data = photo[1], photo[2]
        if not key:
            return say("⋯ میں Gemini کی key ڈالیں۔")
        prompt = text[5:].strip() if text.startswith("/edit") else text
        bridge.attachment = None
        st.add(chat, "user", text, photo)

        def show(chat, result):
            note, image = result
            image = shrink(image, 1600)
            thumb = base64.b64encode(shrink(image, 480)).decode()
            try:
                save_gallery(image)
                note = (note + "\n✅ گیلری میں محفوظ ہو گئی۔").strip()
            except Exception:
                pass
            st.add(chat, "assistant", note, ("edited.jpg", "image/jpeg", image, thumb))

        background(bridge, lambda: edit_image(key, prompt, mime, data), show)
        return True

    command = text.startswith(("/update", "اپنے کوڈ", "अपने कोड"))
    if not (command or text in ("/yes", "/undo")):
        return False
    if not getattr(bridge, "owner", False):
        return say("کوڈ صرف مالک بدل سکتا ہے۔ پہلے اپنا owner code بھیجیں۔")
    st.add(chat, "user", text)
    if text == "/undo":
        if os.path.exists(update):
            os.remove(update)
        return say("اصل کوڈ بحال ہو گیا۔ ایپ بند کر کے دوبارہ کھولیں۔")
    if text == "/yes":
        if not getattr(bridge, "pending", None):
            return say("کوئی اپڈیٹ انتظار میں نہیں۔")
        with open(update + ".tmp", "w", encoding="utf-8") as f:
            f.write(bridge.pending)
        os.replace(update + ".tmp", update)
        bridge.pending = None
        return say("✅ اپڈیٹ محفوظ ہو گئی۔ ایپ بند کر کے دوبارہ کھولیں۔")
    cfg = dict(st.providers["Google Gemini" if key else st.selected])

    def job():
        path = update
        if not os.path.exists(path):
            path = os.path.join(code_dir(), "source.txt")
            if not os.path.exists(path):
                path = os.path.join(code_dir(), "main.py")
        with open(path, encoding="utf-8") as f:
            return make_update(cfg, f.read(), text)

    def preview(chat, result):
        bridge.pending, blocks = result
        shown = "\n\n".join("پرانا:\n```python\n%s\n```\nنیا:\n```python\n%s\n```" % b
                            for b in blocks)
        st.add(chat, "assistant", shown + "\n\nلگانے کے لیے /yes لکھیں۔")

    background(bridge, job, preview)
    return True


def run_update():
    """محفوظ اپڈیٹ چلائے۔ خراب ہو تو اصل کوڈ پر واپس آئے۔"""
    folder = IbrarAIApp().user_data_dir
    path = os.path.join(folder, "update.py")
    mark = os.path.join(folder, "update.starting")
    if not os.path.exists(path):
        return False
    if os.path.exists(mark):  # پچھلی بار crash ہوا تھا
        os.replace(path, path + ".bad")
        os.remove(mark)
        return False
    os.environ["APP_DIR"] = code_dir()
    open(mark, "w").close()
    try:
        import runpy
        app = runpy.run_path(path, run_name="updated")["IbrarAIApp"]()
    except Exception:
        os.replace(path, path + ".bad")
        os.remove(mark)
        return False

    def ok(*_):
        if os.path.exists(mark):
            os.remove(mark)

    app.bind(on_start=lambda *_: Clock.schedule_once(ok, 8))
    app.run()
    return True


class IbrarAIApp(App):
    title = "Ibrar AI"

    def build(self):
        self.bridge = Bridge(Store(self.user_data_dir))
        return Label(text="Ibrar AI")

    def on_start(self):
        if platform == "android":
            self.bridge.start()

    def on_pause(self):
        return True


if __name__ == "__main__":
    if not run_update():
        IbrarAIApp().run()
