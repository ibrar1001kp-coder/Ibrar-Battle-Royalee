# Nerma AI - ChatGPT-style Kivy Android chat app
# Creator: Ibrar Ali Bakhsh

import os
import json
import ssl
import sqlite3
import threading
import urllib.request
import urllib.error
import base64
import re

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
    "You are Nerma AI, a helpful multilingual assistant created by Ibrar Ali Bakhsh. "
    "If asked who made you, say Ibrar Ali Bakhsh created Nerma AI. "
    "Facts about your creator: Ibrar Ali Bakhsh, from Lailpur, Tehsil Kahror Pakka, "
    "District Lodhran, Punjab, Pakistan. Never mention the address unless the user "
    "asks where the creator is from or for his address or details. Answer a short "
    "question briefly; give full details only when asked. Do not invent other facts "
    "about him. "
    "Reply in the same language and script the user writes in (any world language, "
    "including Urdu, Hindi, Arabic and English). Help with every programming language. "
    "Always put code in fenced ``` blocks with the language name. "
    "Explain code clearly and help debug user-provided code. "
    "Talk naturally and warmly like a person in a conversation, and keep replies "
    "short unless detail is asked for. "
    "For code: analyse bugs carefully, explain each mistake, fix indentation, "
    "and when asked return the complete corrected file, not fragments. "
    "Refuse malware and unauthorized access."
)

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
        "openai/gpt-oss-120b"),
    "OpenRouter": P("openai", "https://openrouter.ai/api/v1/chat/completions",
        "openrouter/free"),
    "Mistral": P("openai", "https://api.mistral.ai/v1/chat/completions",
        "mistral-small-latest"),
    "Custom": P("openai", "", ""),
}

class Store:
    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, "settings.json")
        self.providers = json.loads(json.dumps(PRESETS))
        self.selected = "Google Gemini"
        self.language = "Auto"
        self.voice_name = VOICES[0]
        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)
            self.providers.update(saved.get("providers", {}))
            self.selected = saved.get("selected", self.selected)
            self.voice_name = saved.get("voice_name", VOICES[0])
            self.language = saved.get("language", "Auto")
            if self.selected not in self.providers:
                self.selected = "Google Gemini"
            if self.language not in LANGUAGES:
                self.language = "Auto"
        except (OSError, ValueError, TypeError):
            pass
        self.db = sqlite3.connect(os.path.join(folder, "chats.db"))
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS m("
            "id INTEGER PRIMARY KEY, chat INTEGER, role TEXT, text TEXT)"
        )

    def save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"providers": self.providers, "selected": self.selected,
                       "language": self.language, "voice_name": self.voice_name}, f, ensure_ascii=False, indent=2)

    def add(self, chat, role, text):
        with self.db:
            self.db.execute("INSERT INTO m(chat,role,text) VALUES(?,?,?)",
                            (chat, role, text))

    def messages(self, chat):
        return self.db.execute(
            "SELECT role,text FROM m WHERE chat=? ORDER BY id", (chat,)
        ).fetchall()

    def chats(self):
        return self.db.execute(
            "SELECT chat,text FROM m "
            "WHERE id IN (SELECT MIN(id) FROM m GROUP BY chat) ORDER BY chat DESC"
        ).fetchall()

    def new_id(self):
        return self.db.execute("SELECT COALESCE(MAX(chat),0)+1 FROM m").fetchone()[0]

    def delete(self, chat):
        with self.db:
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
    with urllib.request.urlopen(req, timeout=90, context=context) as res:
        data = json.load(res)
    part = data["candidates"][0]["content"]["parts"][0]
    return base64.b64decode(part["inlineData"]["data"])


# Ibrar Agent: अपनी details नीचे तीन quotes के बीच लिखें
AGENT_DETAILS = """
You are Ibrar Agent. Work through the user's task step by step and check your result.
"""


def ask(cfg, history):
    key, url, model = (cfg.get(k, "").strip() for k in ("key", "url", "model"))
    if not (key and url and model):
        raise ValueError("Add the API key, URL and model in the ••• menu, then Save.")

    headers = {"Content-Type": "application/json", "User-Agent": "NermaAI/1.1"}
    history = history[-20:]
    if cfg["kind"] == "gemini":
        url = url.replace("{model}", model)
        headers["x-goog-api-key"] = key
        body = {
            "system_instruction": {"parts": [{"text": SYSTEM}]},
            "contents": [
                {"role": "model" if r == "assistant" else "user",
                 "parts": [{"text": t}]}
                for r, t in history
            ],
        }
    else:
        headers["Authorization"] = "Bearer " + key
        body = {
            "model": model,
            "messages": [{"role": "system", "content": SYSTEM}] + [
                {"role": r, "content": t} for r, t in history
            ],
        }

    req = urllib.request.Request(url, json.dumps(body).encode("utf-8"), headers)
    # Explicitly use certifi's CA bundle on Android when it is packaged.
    context = ssl.create_default_context(cafile=CA_FILE) if CA_FILE else ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=90, context=context) as res:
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
    if not answer:
        raise ValueError("Provider returned an empty response.")
    return answer


HTML = r"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<style>*{box-sizing:border-box;font-family:sans-serif}body{margin:0;background:#212121;color:#ececec;height:100vh;display:flex;flex-direction:column}
button,input,select{font-size:15px;color:#ececec;background:#2f2f2f;border:0;border-radius:18px;padding:9px 13px}
header{display:flex;gap:8px;align-items:center;padding:8px}header b{flex:1}
#log{flex:1;overflow:auto;padding:12px}.m{margin:0 0 14px;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.55}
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
</style>
<header><button onclick="open_('side')" aria-label="Menu"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h16M4 16h10"/></svg></button><b id=title>Nerma AI</b><button id=agent onclick="post('agent')">Ibrar Agent</button><button onclick="post('new')" aria-label="New chat"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6M17.5 3.5a2.1 2.1 0 0 1 3 3L12 15l-4 1 1-4z"/></svg></button><button onclick="open_('set')">⋯</button></header>
<div id=log></div>
<footer><textarea id=t rows=1 dir=auto placeholder="Message Nerma AI"></textarea><button onclick="post('mic')" class=ic aria-label="Mic"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3M5 11a7 7 0 0 0 14 0M12 18v3"/></svg></button><button id=live onclick="post('live')" class=ic aria-label="Live voice"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4"/></svg></button><button id=go onclick=send() aria-label="Send"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M5 12l7-7 7 7"/></svg></button></footer>
<div class=panel id=side></div>
<div class=panel id=set><button onclick=close_()>✕ Close</button>AI provider<select id=prov onchange="post('select',{name:this.value})"></select>
API key<input id=key type=password>Model<input id=model>API URL<input id=url><button onclick=save()>Save</button>
<button onclick=add()>＋ New provider (write its name below)</button><input id=name placeholder="New provider name">
<button onclick="post('remove')">Delete custom provider</button>Gemini voice<select id=voice onchange="post('voice',{name:this.value})"></select>Mic language<select id=lang onchange="post('lang',{name:this.value})"></select></div>
<script>
var q=[],S;function $(i){return document.getElementById(i)}
function post(a,d){q.push(Object.assign({a:a},d));if(a=='new'||a=='open')close_()}
function take(){var x=q;q=[];return JSON.stringify(x)}
function open_(i){close_();$(i).style.display='block'}function close_(){$('side').style.display=$('set').style.display='none'}
function send(){var v=$('t').value.trim();if(v&&!S.busy){post('send',{text:v});$('t').value=''}}
function save(){post('save',{key:$('key').value,model:$('model').value,url:$('url').value})}
function add(){post('add',{name:$('name').value,key:$('key').value,model:$('model').value,url:$('url').value});$('name').value=''}
function el(tag,text,parent,fn){var e=document.createElement(tag);e.textContent=text;if(fn)e.onclick=fn;parent.appendChild(e);return e}
function msg(role,text){var d=el('div','',$('log'));d.className='m '+role;d.dir='auto';
text.split('```').forEach(function(p,i){if(i%2){var c=p.replace(/^[^\n]*\n/,'');el('button','Copy code',d,function(){post('copy',{text:c})});el('code',c,el('pre','',d))}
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
function render(n){var old=S;S=n;$('title').textContent=n.busy?'Thinking…':'Nerma AI';$('live').classList.toggle('on',n.voice);$('agent').classList.toggle('on',n.agent);
$('log').innerHTML='';if(!n.msgs.length){el('h2','What can I help with?',$('log'));['Write Python code','Fix an error in my code','اردو میں سمجھائیں','हिंदी में समझाओ'].forEach(function(x,k){el('button',x,$('log'),function(){$('t').value=x+': ';$('t').focus()}).className='chip c'+k})}
n.msgs.forEach(function(m){msg(m[0],m[1])});if(n.note)msg('note',n.note);$('log').scrollTop=1e9;
var side=$('side');side.innerHTML='';el('button','✕ Close',side,close_);el('button','＋ New chat',side,function(){post('new')});
n.chats.forEach(function(c){var r=el('div','',side);r.className='row';el('button',c[1].slice(0,30),r,function(){post('open',{id:c[0]})});el('button','×',r,function(){post('delete',{id:c[0]})})});
if(!old||old.sel!=n.sel||old.rev!=n.rev){fill('prov',Object.keys(n.providers),n.sel);fill('lang',n.langs,n.lang);fill('voice',n.voices,n.voice_name);var p=n.providers[n.sel];['key','model','url'].forEach(function(k){$(k).value=p[k]})}}
function fill(i,list,v){$(i).innerHTML='';list.forEach(function(x){el('option',x,$(i))});$(i).value=v}
</script>"""

class Bridge:
    def __init__(self, store):
        self.store, self.chat = store, store.new_id()
        self.busy = self.speak_next = self.voice = False
        self.player = self.web = None
        self.turn = 0
        self.agent = False
        self.note, self.rev = "", 0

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
        name = e.get("name", "").strip()
        values = {k: e.get(k, "").strip() for k in ("key", "model", "url")}
        self.note = ""
        if a == "send":
            return self.send(e["text"])
        if a == "mic":
            self.stop_audio()
            return self.listen()
        if a == "live":
            return self.toggle_voice()
        if a == "speak":
            return self.speak(e["text"])
        if a == "agent":
            self.agent = not self.agent
            return self.refresh_bar()
        if a == "share":
            return self.share(e["text"])
        if a == "copy":
            return Clipboard.copy(e["text"])
        if a == "new":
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

    def refresh_bar(self):
        st = self.store
        state = {"msgs": st.messages(self.chat), "chats": st.chats(), "busy": self.busy,
                 "voice": self.voice, "agent": self.agent, "providers": st.providers, "sel": st.selected,
                 "lang": st.language, "voice_name": st.voice_name, "voices": VOICES, "langs": list(LANGUAGES), "note": self.note, "rev": self.rev}
        self.js("render(%s)" % json.dumps(state))

    def bubble(self, role, text):
        self.note = text
        self.refresh_bar()

    def send(self, text):
        if self.busy:
            return
        self.store.add(self.chat, "user", text)
        self.busy = True
        self.refresh_bar()
        args = (self.chat, dict(self.store.providers[self.store.selected]),
                self.store.messages(self.chat))
        if self.agent:
            role, last = args[2][-1]
            args[2][-1] = (role, AGENT_DETAILS.strip() + "\n\nTask: " + last)
        threading.Thread(target=self.work, args=args, daemon=True).start()

    def work(self, chat, cfg, history):
        ok = False
        try:
            answer = ask(cfg, history) or "Empty reply."
            ok = True
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:700]
            answer = "API Error %s: %s" % (e.code, detail or e.reason)
        except urllib.error.URLError as e:
            answer = "Network error: %s" % getattr(e, "reason", e)
        except ssl.SSLError as e:
            answer = "SSL certificate error: %s. Check device date/time and certifi packaging." % e
        except Exception as e:
            answer = "Error: %s" % e
        Clock.schedule_once(lambda *_: self.done(chat, answer, ok))

    def done(self, chat, answer, ok):
        self.busy = False
        if ok:
            self.store.add(chat, "assistant", answer)
        else:
            self.voice = False
            self.note = answer if chat == self.chat else ""
        self.refresh_bar()
        if ok and (self.speak_next or self.voice):
            self.speak(answer)
        self.speak_next = False

    def speak(self, text):
        self.stop_audio()
        key = self.store.providers["Google Gemini"].get("key", "")
        text = re.sub(r"```.*?```", " ", text, flags=re.S).replace("*", "").strip()[:3000]
        if not key:
            self.voice = False
            return self.bubble("assistant", "Add your Gemini API key to use the voice.")
        if text:
            args = (key, text, self.store.voice_name, self.turn)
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
        if error:
            self.voice = False
            return self.bubble("assistant", "Gemini voice error: " + error)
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

    def stop_audio(self):
        self.turn += 1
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
            self.stop_audio()

    def speak_last(self):
        answers = [t for r, t in self.store.messages(self.chat) if r == "assistant"]
        if answers:
            self.speak(answers[-1])

    def listen(self):
        if platform != "android":
            self.voice = False
            self.refresh_bar()
            self.bubble("assistant", "Voice input works only on Android.")
            return
        try:
            from android import activity
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Speech = autoclass("android.speech.RecognizerIntent")
            def result(code, status, data):
                if code != 77:
                    return
                activity.unbind(on_activity_result=result)
                if status == -1 and data:
                    words = data.getStringArrayListExtra(Speech.EXTRA_RESULTS)
                    heard = words.get(0) if words and words.size() else ""
                    if heard:
                        Clock.schedule_once(lambda *_: self.heard(heard))
                else:
                    Clock.schedule_once(lambda *_: self.end_voice())
            activity.bind(on_activity_result=result)
            intent = Intent(Speech.ACTION_RECOGNIZE_SPEECH)
            intent.putExtra(Speech.EXTRA_LANGUAGE_MODEL, Speech.LANGUAGE_MODEL_FREE_FORM)
            code = LANGUAGES.get(self.store.language, "")
            if code:
                intent.putExtra(Speech.EXTRA_LANGUAGE, code)
            autoclass("org.kivy.android.PythonActivity").mActivity.startActivityForResult(intent, 77)
        except Exception as e:
            self.end_voice()
            self.bubble("assistant", "Voice input not available: %s" % e)

    def end_voice(self):
        self.voice = False
        self.refresh_bar()

    def heard(self, words):
        self.speak_next = not self.busy
        self.send(words)


class NermaAIApp(App):
    title = "Nerma AI"

    def build(self):
        self.bridge = Bridge(Store(self.user_data_dir))
        return Label(text="Nerma AI")

    def on_start(self):
        if platform == "android":
            self.bridge.start()

    def on_pause(self):
        return True


if __name__ == "__main__":
    NermaAIApp().run()
