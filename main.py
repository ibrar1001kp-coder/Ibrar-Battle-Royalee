import json, os, ssl, threading, urllib.request, urllib.error
import certifi
from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.properties import StringProperty, BooleanProperty

# name: [base URL, default model]
PRESETS = {
    "Google Gemini (free tier)": ["https://generativelanguage.googleapis.com/v1beta/openai", ""],
    "Groq (free tier)": ["https://api.groq.com/openai/v1", "openai/gpt-oss-120b"],
    "OpenRouter (free models)": ["https://openrouter.ai/api/v1", "openrouter/free"],
    "Z.AI (free model)": ["https://api.z.ai/api/paas/v4", "glm-4.7-flash"],
    "Cerebras (trial credit)": ["https://api.cerebras.ai/v1", ""],
    "NVIDIA NIM": ["https://integrate.api.nvidia.com/v1", ""],
    "SambaNova": ["https://api.sambanova.ai/v1", ""],
    "Hugging Face": ["https://router.huggingface.co/v1", ""],
    "Cohere": ["https://api.cohere.ai/compatibility/v1", ""],
    "SiliconFlow": ["https://api.siliconflow.com/v1", ""],
    "Claude (paid)": ["https://api.anthropic.com/v1", "claude-sonnet-5-6"],
    "Mistral": ["https://api.mistral.ai/v1", "mistral-small-latest"],
    "OpenAI": ["https://api.openai.com/v1", ""],
}
SYSTEM = ("You are Chat Ibrar AI, a helpful assistant and coding agent. "
          "When asked to fix a bug: state the cause, give the complete fixed code, "
          "and say how to test it. Ask for the error message if you need it. "
          "Reply in the user's language; write Hindi or Urdu in Roman letters.")

KV = """
<Bubble>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(12)
    spacing: dp(6)
    canvas.before:
        Color:
            rgba: (.18,.19,.22,1) if root.mine else (.09,.10,.12,1)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]
    Label:
        text: root.text
        size_hint_y: None
        height: self.texture_size[1]
        text_size: self.width, None
        font_size: "16sp"
    Button:
        text: "Copy"
        size_hint: None, None
        size: dp(70), 0 if root.mine else dp(30)
        opacity: 0 if root.mine else 1
        disabled: root.mine
        background_normal: ""
        background_color: .2,.21,.25,1
        on_release: root.copy()

BoxLayout:
    orientation: "vertical"
    canvas.before:
        Color:
            rgba: .09,.10,.12,1
        Rectangle:
            pos: self.pos
            size: self.size
    BoxLayout:
        size_hint_y: None
        height: dp(56)
        padding: dp(8)
        spacing: dp(8)
        Label:
            text: "Chat Ibrar AI"
            bold: True
            font_size: "19sp"
        Button:
            text: "AI"
            size_hint_x: None
            width: dp(60)
            on_release: app.settings()
        Button:
            text: "New"
            size_hint_x: None
            width: dp(60)
            on_release: app.new_chat()
    ScrollView:
        id: scroll
        do_scroll_x: False
        BoxLayout:
            id: chat
            orientation: "vertical"
            size_hint_y: None
            height: self.minimum_height
            padding: dp(10)
            spacing: dp(10)
    BoxLayout:
        size_hint_y: None
        height: dp(100)
        padding: dp(8)
        spacing: dp(8)
        TextInput:
            id: box
            hint_text: "Message ya code yahan likhein..."
            background_color: .18,.19,.22,1
            foreground_color: 1,1,1,1
            cursor_color: 1,1,1,1
        Button:
            id: send
            text: "Send"
            size_hint_x: None
            width: dp(70)
            background_normal: ""
            background_color: .35,.4,.95,1
            on_release: app.send()
"""

class Bubble(BoxLayout):
    text = StringProperty()
    mine = BooleanProperty(False)

    def copy(self):
        Clipboard.copy(self.text)

class ChatApp(App):
    title = "Chat Ibrar AI"

    def build(self):
        Window.softinput_mode = "below_target"
        self.history, self.chat_id = [], 0
        self.cfg_file = os.path.join(self.user_data_dir, "providers.json")
        self.cfg = {"current": "Google Gemini (free tier)", "providers": {
            n: {"url": u, "model": m, "key": ""} for n, (u, m) in PRESETS.items()}}
        try:
            with open(self.cfg_file) as f:
                saved = json.load(f)
            self.cfg["providers"].update(saved["providers"])
            self.cfg["current"] = saved["current"]
        except (OSError, ValueError, KeyError):
            pass
        return Builder.load_string(KV)

    def on_start(self):
        if not self.current()["key"]:
            self.settings()

    def current(self):
        return self.cfg["providers"][self.cfg["current"]]

    def save_cfg(self):
        with open(self.cfg_file, "w") as f:
            json.dump(self.cfg, f)

    def settings(self):
        from kivy.uix.popup import Popup
        from kivy.uix.textinput import TextInput
        from kivy.uix.button import Button
        from kivy.uix.spinner import Spinner
        body = BoxLayout(orientation="vertical", spacing=dp(6))
        NEW = "+ Naya provider"
        pick = Spinner(text=self.cfg["current"], values=list(self.cfg["providers"]) + [NEW])
        name, url, model, key = [TextInput(hint_text=h, multiline=False) for h in
                                 ("Naye provider ka naam", "Base URL (https://...)",
                                  "Model ID", "API key")]
        key.password = True
        models = Spinner(text="Models ki list laayein", values=[])
        load = Button(text="Load models")
        save = Button(text="Save")
        for w in (pick, name, url, model, load, models, key, save):
            body.add_widget(w)
        pop = Popup(title="AI Provider", content=body, size_hint=(.95, .85))

        def fill(*_):
            p = self.cfg["providers"].get(pick.text, {})
            name.text = "" if pick.text == NEW else pick.text
            name.disabled = url.disabled = pick.text != NEW
            url.text = p.get("url", "")
            model.text = p.get("model", "")
            key.text = p.get("key", "")

        def fetch(*_):
            base, k = url.text.strip().rstrip("/"), key.text.strip()
            models.text = "Loading..."

            def work():
                try:
                    data = self.request(base, k, "/models")
                    ids = [m["id"] for m in data["data"]]
                    Clock.schedule_once(lambda dt: show(ids, "Model chunein"))
                except Exception as e:
                    msg = "Error: %s" % e
                    Clock.schedule_once(lambda dt: show([], msg[:60]))
            threading.Thread(target=work, daemon=True).start()

        def show(ids, label):
            models.values = ids
            models.text = label

        def chosen(_, text):
            if text in models.values:
                model.text = text

        def done(*_):
            n, u = name.text.strip(), url.text.strip().rstrip("/")
            if not (n and n != NEW and u.startswith("https://")
                    and model.text.strip() and key.text.strip()):
                save.text = "Naam, https URL, model aur key bharein"
                return
            self.cfg["providers"][n] = {"url": u, "model": model.text.strip(),
                                        "key": key.text.strip()}
            self.cfg["current"] = n
            self.save_cfg()
            self.new_chat()
            pop.dismiss()

        pick.bind(text=fill)
        models.bind(text=chosen)
        load.bind(on_release=fetch)
        save.bind(on_release=done)
        fill()
        pop.open()

    def request(self, base, key, path, body=None):
        headers = {"content-type": "application/json", "user-agent": "ChatIbrarAI/1.1"}
        if "api.anthropic.com" in base:
            headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        else:
            headers["authorization"] = "Bearer " + key
        req = urllib.request.Request(
            base + path, headers=headers,
            data=json.dumps(body).encode() if body else None)
        ctx = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(req, context=ctx, timeout=180) as r:
            return json.load(r)

    def add(self, text, mine=False):
        b = Bubble(text=text, mine=mine)
        self.root.ids.chat.add_widget(b)
        Clock.schedule_once(lambda dt: setattr(self.root.ids.scroll, "scroll_y", 0), .1)

    def new_chat(self):
        self.chat_id += 1
        self.history = []
        self.root.ids.chat.clear_widgets()
        self.root.ids.send.disabled = False

    def send(self):
        text = self.root.ids.box.text.strip()
        p = self.current()
        if not (p["key"] and p["model"]):
            return self.settings()
        if not text:
            return
        self.root.ids.box.text = ""
        self.root.ids.send.disabled = True
        self.add(text, True)
        self.history.append({"role": "user", "content": text})
        threading.Thread(target=self.call, daemon=True,
                         args=(dict(p), list(self.history), self.chat_id)).start()

    def call(self, p, messages, chat_id):
        ok = False
        try:
            if "api.anthropic.com" in p["url"]:
                data = self.request(p["url"], p["key"], "/messages", {
                    "model": p["model"], "max_tokens": 8000,
                    "system": SYSTEM, "messages": messages})
                reply = "".join(c.get("text", "") for c in data["content"] if c["type"] == "text")
            else:
                data = self.request(p["url"], p["key"], "/chat/completions", {
                    "model": p["model"],
                    "messages": [{"role": "system", "content": SYSTEM}] + messages})
                reply = data["choices"][0]["message"].get("content") or ""
            ok = bool(reply)
            reply = reply or "Jawab khali aaya, dobara try karein."
        except urllib.error.HTTPError as e:
            reply = "Error %s: %s" % (e.code, e.read().decode(errors="ignore")[:300])
        except Exception as e:
            reply = "Error: %s" % e
        Clock.schedule_once(lambda dt: self.done(reply, ok, chat_id))

    def done(self, reply, ok, chat_id):
        if chat_id != self.chat_id:
            return
        if ok:
            self.history.append({"role": "assistant", "content": reply})
        else:
            self.history.pop()
        self.add(reply)
        self.root.ids.send.disabled = False

ChatApp().run()
