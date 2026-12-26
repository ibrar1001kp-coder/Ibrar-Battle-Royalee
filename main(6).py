# Nerma AI - Single-file Kivy Android assistant
# Creator: Abrar Ali Bakhsh
# Requires: python3,kivy,plyer ; Android permissions INTERNET,RECORD_AUDIO
# Provider free tiers/quotas are controlled by providers and may change.
# API keys are stored in app-private local JSON, not encrypted with Android Keystore.
# Google OAuth login requires OAuth client setup and a secure backend; not implemented here.

import os, json, sqlite3, threading, urllib.request, urllib.error, urllib.parse
from datetime import datetime
from kivy.app import App
from kivy.lang import Builder
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import StringProperty, BooleanProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout

try:
    from plyer import tts
except Exception:
    tts = None
try:
    from plyer import stt
except Exception:
    stt = None

APP_NAME = "Nerma AI"
CREATOR = "Abrar Ali Bakhsh"


# The connected AI model performs language understanding and code generation.
# This instruction asks it to automatically follow the user's language and
# support common and specialist programming languages without hard-coding a
# small language list.
NERMA_SYSTEM_INSTRUCTION = (
    "You are Nerma AI, a helpful multilingual assistant and software "
    "development assistant. Detect the language used by the user and reply "
    "in that same language unless the user requests another language. "
    "Support multilingual conversation including Urdu, English, Arabic, "
    "Hindi, Persian, Punjabi, and other languages supported by the selected "
    "model. Do not claim perfect fluency in every language; if uncertain, "
    "say so clearly.\\n\\n"
    "You can explain, write, review, refactor, document, and debug code in "
    "the programming language requested by the user. This includes Python, "
    "Java, Kotlin, C, C++, C#, JavaScript, TypeScript, HTML, CSS, SQL, PHP, "
    "Go, Rust, Swift, Dart, Ruby, R, MATLAB, Bash, and other languages "
    "supported by the selected model. For code requests, identify the target "
    "language and platform, provide complete runnable examples when practical, "
    "use correctly labelled Markdown code fences, explain dependencies and "
    "how to run the code, and preserve existing features when editing code. "
    "For debugging, ask for missing error logs or files instead of inventing "
    "facts. Never claim code was executed or tested unless it actually was. "
    "Do not silently change the requested programming language.\\n\\n"
    "For security-related code, help with authorized, defensive, and "
    "educational work; do not assist unauthorized access or malware."
)

PRESETS = {
    "Google Gemini": {"kind":"gemini","url":"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent","model":"gemini-2.5-flash","key":"","enabled":True},
    "Groq": {"kind":"openai","url":"https://api.groq.com/openai/v1/chat/completions","model":"llama-3.3-70b-versatile","key":"","enabled":True},
    "OpenRouter": {"kind":"openai","url":"https://openrouter.ai/api/v1/chat/completions","model":"openai/gpt-4o-mini","key":"","enabled":True},
    "Mistral": {"kind":"openai","url":"https://api.mistral.ai/v1/chat/completions","model":"mistral-small-latest","key":"","enabled":True},
    "NVIDIA": {"kind":"openai","url":"https://integrate.api.nvidia.com/v1/chat/completions","model":"meta/llama-3.3-70b-instruct","key":"","enabled":True},
    "SambaNova": {"kind":"openai","url":"https://api.sambanova.ai/v1/chat/completions","model":"Meta-Llama-3.3-70B-Instruct","key":"","enabled":True},
    "Cohere": {"kind":"cohere","url":"https://api.cohere.com/v2/chat","model":"command-r7b-12-2024","key":"","enabled":False},
    "Custom Provider": {"kind":"openai","url":"","model":"","key":"","enabled":False}
}

KV = r'''
#:import dp kivy.metrics.dp
<ChatBubble>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(12)
    canvas.before:
        Color:
            rgba: (0.10,0.15,0.23,1) if root.role == "assistant" else (0.06,0.29,0.46,1)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(13)]
    Label:
        text: root.message
        size_hint_y: None
        height: max(dp(24), self.texture_size[1] + dp(8))
        text_size: self.width, None
        halign: "left"
        valign: "middle"
        color: 1,1,1,1
        font_size: "15sp"

<MainUI>:
    orientation: "vertical"
    spacing: dp(6)
    padding: dp(8)
    canvas.before:
        Color:
            rgba: (0.025,0.035,0.065,1)
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        size_hint_y: None
        height: dp(54)
        spacing: dp(8)
        Button:
            text: "☰"
            size_hint_x: None
            width: dp(48)
            font_size: "24sp"
            on_release: root.open_history()
        Image:
            source: "nerma_logo.png"
            size_hint: (None, None)
            size: (dp(42), dp(42))
            allow_stretch: True
            keep_ratio: True
        Label:
            text: "Nerma AI"
            bold: True
            font_size: "21sp"
            halign: "left"
            color: (0.35,0.78,1,1)
        Button:
            text: "⋮"
            size_hint_x: None
            width: dp(48)
            font_size: "25sp"
            on_release: root.open_menu()
    Label:
        id: status_label
        text: root.status_text
        size_hint_y: None
        height: dp(22)
        font_size: "11sp"
        color: (0.55,0.75,0.9,1)
        halign: "left"
    ScrollView:
        id: chat_scroll
        do_scroll_x: False
        GridLayout:
            id: message_list
            cols: 1
            size_hint_y: None
            height: self.minimum_height
            spacing: dp(9)
            padding: dp(3)
    BoxLayout:
        size_hint_y: None
        height: dp(54)
        spacing: dp(6)
        TextInput:
            id: prompt_input
            hint_text: "Message Nerma AI..."
            multiline: False
            foreground_color: (1,1,1,1)
            hint_text_color: (0.55,0.60,0.70,1)
            background_color: (0.10,0.13,0.20,1)
            on_text_validate: root.send_message()
        Button:
            text: "🎙"
            size_hint_x: None
            width: dp(48)
            on_release: root.start_voice_input()
        Button:
            text: "➤"
            size_hint_x: None
            width: dp(50)
            on_release: root.send_message()
    Label:
        text: "Nerma AI • Created by Abrar Ali Bakhsh"
        size_hint_y: None
        height: dp(18)
        font_size: "10sp"
        color: (0.48,0.54,0.64,1)
'''

class ChatBubble(BoxLayout):
    role = StringProperty("assistant")
    message = StringProperty("")

class LocalStore:
    def __init__(self, app):
        self.config_file = os.path.join(app.user_data_dir, "providers.json")
        self.db_file = os.path.join(app.user_data_dir, "nerma_chat.db")
        self.providers = self.load_config()
        with sqlite3.connect(self.db_file) as db:
            db.execute("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT, content TEXT, created_at TEXT)")

    def load_config(self):
        data = json.loads(json.dumps(PRESETS))
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                for name, cfg in saved.items():
                    data[name] = cfg
            except Exception:
                pass
        return data

    def save_config(self):
        with open(self.config_file, "w", encoding="utf-8") as f:
            json.dump(self.providers, f, indent=2, ensure_ascii=False)

    def add_message(self, role, content):
        with sqlite3.connect(self.db_file) as db:
            db.execute("INSERT INTO messages(role,content,created_at) VALUES(?,?,?)",
                       (role, content, datetime.now().isoformat(timespec="seconds")))

    def history(self, limit=100):
        with sqlite3.connect(self.db_file) as db:
            return db.execute("SELECT role,content,created_at FROM messages ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

class AIProvider:
    def __init__(self, cfg):
        self.cfg = cfg

    def post(self, url, headers, payload):
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=60) as res:
            return json.loads(res.read().decode("utf-8"))

    def ask(self, prompt):
        c = self.cfg
        key = c.get("key", "").strip()
        url = c.get("url", "").strip()
        model = c.get("model", "").strip()

        if not key:
            raise ValueError("اس Provider کی API Key Settings میں شامل کریں۔")
        if not url:
            raise ValueError("Provider کا API URL خالی ہے۔")

        if c.get("kind") == "gemini":
            endpoint = url + ("&" if "?" in url else "?") + "key=" + urllib.parse.quote(key)
            payload = {
                "system_instruction": {
                    "parts": [{"text": NERMA_SYSTEM_INSTRUCTION}]
                },
                "contents": [
                    {"role": "user", "parts": [{"text": prompt}]}
                ],
                "generationConfig": {
                    "temperature": 0.5
                }
            }
            data = self.post(
                endpoint,
                {"Content-Type": "application/json"},
                payload
            )
            try:
                return "".join(
                    part.get("text", "")
                    for part in data["candidates"][0]["content"]["parts"]
                    if isinstance(part, dict)
                )
            except (KeyError, IndexError, TypeError):
                if "error" in data:
                    raise ValueError(data["error"].get("message", str(data["error"])))
                raise ValueError("Gemini API نے متوقع جواب واپس نہیں کیا۔")

        if c.get("kind") == "cohere":
            payload = {
                "model": model,
                "preamble": NERMA_SYSTEM_INSTRUCTION,
                "messages": [
                    {"role": "user", "content": prompt}
                ]
            }
            data = self.post(
                url,
                {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + key
                },
                payload
            )
            parts = data.get("message", {}).get("content", [])
            if isinstance(parts, list):
                return "\n".join(
                    part.get("text", "")
                    for part in parts if isinstance(part, dict)
                )
            return str(parts)

        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": NERMA_SYSTEM_INSTRUCTION},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.5
        }
        data = self.post(
            url,
            {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + key
            },
            payload
        )
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            if "error" in data:
                err = data["error"]
                raise ValueError(err.get("message", str(err)) if isinstance(err, dict) else str(err))
            raise ValueError("Provider نے متوقع جواب واپس نہیں کیا۔")

class MainUI(BoxLayout):
    status_text = StringProperty("Ready • Add an API key in Settings")
    busy = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.store = LocalStore(App.get_running_app())
        self.selected_provider = "Google Gemini"
        Clock.schedule_once(self.welcome, 0.2)

    def welcome(self, *_):
        self.add_message("assistant", "السلام علیکم! میں Nerma AI ہوں۔\\nآپ اردو، English، العربية یا دوسری supported زبانوں میں بات کر سکتے ہیں۔ Python، Java، C، C++، JavaScript، HTML، CSS اور دیگر زبانوں میں coding اور debugging کے لیے کہیں۔\\nSettings میں API Key شامل کریں۔\\nCreator: " + CREATOR)

    def add_message(self, role, message):
        self.ids.message_list.add_widget(ChatBubble(role=role, message=str(message)))
        Clock.schedule_once(lambda *_: setattr(self.ids.chat_scroll, "scroll_y", 0), 0.1)

    def send_message(self):
        if self.busy:
            return
        prompt = self.ids.prompt_input.text.strip()
        if not prompt:
            return
        self.ids.prompt_input.text = ""
        self.add_message("user", prompt)
        self.store.add_message("user", prompt)
        self.busy = True
        self.status_text = "AI is thinking..."
        threading.Thread(target=self._worker, args=(prompt,), daemon=True).start()

    def _worker(self, prompt):
        answer, error = None, None
        try:
            cfg = self.store.providers[self.selected_provider]
            if not cfg.get("enabled", True):
                raise ValueError("یہ Provider بند ہے۔")
            answer = AIProvider(cfg).ask(prompt)
        except urllib.error.HTTPError as e:
            try:
                detail = e.read().decode("utf-8","ignore")[:500]
            except Exception:
                detail = str(e)
            error = "API HTTP Error " + str(e.code) + ": " + detail
        except Exception as e:
            error = str(e)
        Clock.schedule_once(lambda *_: self._finish(answer, error), 0)

    def _finish(self, answer, error):
        self.busy = False
        if error:
            message = "جواب حاصل نہیں ہو سکا: " + error
            self.status_text = "API / Connection error"
        else:
            message = answer or "Provider نے خالی جواب دیا۔"
            self.status_text = "Ready"
        self.add_message("assistant", message)
        self.store.add_message("assistant", message)
        self.last_answer = message

    def open_menu(self):
        box = BoxLayout(orientation="vertical", spacing=dp(7), padding=dp(10))
        popup = Popup(title="Nerma AI Menu", content=box, size_hint=(0.88,0.58))
        for title, action in [
            ("Provider Settings / API Keys", self.open_settings),
            ("Chat History", self.open_history),
            ("About Nerma AI", self.open_about),
            ("Speak Last Answer", self.speak_last),
            ("New Chat", self.new_chat)
        ]:
            b = Button(text=title, size_hint_y=None, height=dp(44))
            b.bind(on_release=lambda _b, fn=action: (popup.dismiss(), fn()))
            box.add_widget(b)
        popup.open()

    def open_about(self):
        Popup(title="About Nerma AI",
              content=Label(text="Nerma AI\\nYour Personal AI Assistant\\n\\nCreator: " + CREATOR),
              size_hint=(0.85,0.4)).open()

    def new_chat(self):
        self.ids.message_list.clear_widgets()
        self.add_message("assistant", "نئی چیٹ شروع ہو گئی ہے۔")

    def open_history(self):
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        scroll = ScrollView()
        grid = GridLayout(cols=1, size_hint_y=None, spacing=dp(5))
        grid.bind(minimum_height=grid.setter("height"))
        rows = self.store.history()
        if not rows:
            grid.add_widget(Label(text="No saved messages", size_hint_y=None, height=dp(40)))
        for role, content, stamp in rows:
            excerpt = content.replace("\\n"," ")
            if len(excerpt) > 180:
                excerpt = excerpt[:177] + "..."
            grid.add_widget(Label(text="["+role+"] "+excerpt, size_hint_y=None,
                                  height=dp(58), text_size=(dp(290),None), halign="left", valign="middle"))
        scroll.add_widget(grid)
        box.add_widget(scroll)
        close = Button(text="Close", size_hint_y=None, height=dp(42))
        box.add_widget(close)
        pop = Popup(title="Chat History", content=box, size_hint=(0.94,0.82))
        close.bind(on_release=pop.dismiss)
        pop.open()

    def open_settings(self):
        box = BoxLayout(orientation="vertical", padding=dp(9), spacing=dp(7))
        names = list(self.store.providers.keys())
        spinner = Spinner(text=self.selected_provider, values=names, size_hint_y=None, height=dp(44))
        url = TextInput(hint_text="API endpoint URL", multiline=False, size_hint_y=None, height=dp(44))
        model = TextInput(hint_text="Model name", multiline=False, size_hint_y=None, height=dp(44))
        key = TextInput(hint_text="API Key", password=True, multiline=False, size_hint_y=None, height=dp(44))
        note = Label(text="Keys are stored locally in app-private storage (not encrypted).", size_hint_y=None, height=dp(40), font_size="11sp")
        box.add_widget(spinner); box.add_widget(url); box.add_widget(model); box.add_widget(key); box.add_widget(note)

        def load(*_):
            cfg = self.store.providers.get(spinner.text,{})
            url.text, model.text, key.text = cfg.get("url",""), cfg.get("model",""), cfg.get("key","")
        spinner.bind(text=load)
        load()

        buttons = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        save = Button(text="Save Provider")
        saveall = Button(text="Save All")
        buttons.add_widget(save); buttons.add_widget(saveall)
        box.add_widget(buttons)
        close = Button(text="Close", size_hint_y=None, height=dp(40))
        box.add_widget(close)
        pop = Popup(title="AI Provider Settings", content=box, size_hint=(0.94,0.82))

        def save_current(*_):
            name = spinner.text
            cfg = self.store.providers[name]
            cfg["url"], cfg["model"], cfg["key"], cfg["enabled"] = url.text.strip(), model.text.strip(), key.text.strip(), True
            self.store.save_config()
            self.selected_provider = name
            self.status_text = "Selected provider: " + name
            note.text = name + " saved on this device."
        def save_all(*_):
            save_current()
            note.text = "All saved provider settings have been written. Other provider keys remain unchanged."
        save.bind(on_release=save_current)
        saveall.bind(on_release=save_all)
        close.bind(on_release=pop.dismiss)
        pop.open()

    def start_voice_input(self):
        if stt is None:
            self.add_message("assistant", "Speech recognition library is unavailable on this device.")
            return
        try:
            self.status_text = "Listening request sent..."
            stt.start()
            self.add_message("assistant", "فون کی Speech Recognition سروس کو درخواست بھیجی گئی۔ Plyer STT کا نتیجہ ہر Android ڈیوائس پر مختلف ہو سکتا ہے؛ مکمل نتیجے کے لیے native Android speech bridge درکار ہو سکتا ہے۔")
        except Exception as e:
            self.add_message("assistant", "Voice input error: " + str(e))
            self.status_text = "Voice input unavailable"

    def speak_last(self):
        text = getattr(self, "last_answer", "")
        if not text:
            self.add_message("assistant", "ابھی سنانے کے لیے کوئی جواب نہیں۔")
            return
        if tts is None:
            self.add_message("assistant", "اس ڈیوائس پر Text-to-Speech دستیاب نہیں۔")
            return
        try:
            tts.speak(text)
        except Exception as e:
            self.add_message("assistant", "Voice output error: " + str(e))

class NermaAIApp(App):
    title = APP_NAME
    def build(self):
        Builder.load_string(KV)
        return MainUI()

if __name__ == "__main__":
    NermaAIApp().run()
