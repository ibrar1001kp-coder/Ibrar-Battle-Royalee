# Nerma AI - ChatGPT-style Kivy Android chat app
# Creator: Abrar Ali Bakhsh

import os
import json
import ssl
import sqlite3
import threading
import time
import urllib.request
import urllib.error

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
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.utils import platform
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

BG = (.055, .063, .075, 1)
SURFACE = (.105, .118, .137, 1)
CARD = (.14, .155, .18, 1)
MUTED = (.58, .62, .68, 1)
ACCENT = (.18, .48, .82, 1)
WHITE = (.94, .95, .97, 1)

SYSTEM = (
    "You are Nerma AI, a helpful multilingual assistant created by Abrar Ali Bakhsh. "
    "If asked who made you, say Abrar Ali Bakhsh created Nerma AI. "
    "Always reply in the same language and script the user uses, including Urdu, "
    "English, Arabic, Hindi, Persian, Bengali, French, German, Spanish, Chinese, "
    "and other languages. If the user mixes languages, respond naturally in the "
    "same mix. Be an expert programming assistant across Python, Java, JavaScript, "
    "TypeScript, C, C++, C#, Kotlin, Swift, Dart, PHP, HTML, CSS, SQL, Go, Rust, "
    "Ruby, and other common languages. Write complete, runnable code when asked, "
    "explain it clearly, and help debug errors. Refuse malware and unauthorized access."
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
    "Persian": "fa-IR",
    "Bengali": "bn-BD",
    "Turkish": "tr-TR",
    "Russian": "ru-RU",
    "Japanese": "ja-JP",
    "Korean": "ko-KR",
    "Portuguese": "pt-BR",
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
        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)
            self.providers.update(saved.get("providers", {}))
            self.selected = saved.get("selected", self.selected)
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
                       "language": self.language}, f, ensure_ascii=False, indent=2)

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


def paint(widget, rgba, radius=0):
    with widget.canvas.before:
        Color(*rgba)
        rect = RoundedRectangle(radius=[radius], pos=widget.pos, size=widget.size)
    widget.bind(pos=lambda w, v: setattr(rect, "pos", v),
                size=lambda w, v: setattr(rect, "size", v))


def button(text, action, color=SURFACE, **kw):
    kw.setdefault("size_hint_y", None)
    kw.setdefault("height", dp(42))
    b = Button(text=text, background_normal="", background_down="",
               background_color=(0, 0, 0, 0), color=WHITE,
               font_size=sp(14), **kw)
    paint(b, color, dp(22))
    b.bind(on_release=lambda *_: action())
    return b


def field(text="", hint="", **kw):
    kw.setdefault("background_color", SURFACE)
    return TextInput(text=text, hint_text=hint, multiline=False,
        size_hint_y=None, height=dp(48), background_normal="",
        background_active="",
        foreground_color=WHITE, hint_text_color=MUTED,
        cursor_color=WHITE, padding=[dp(15), dp(13)], **kw)


def wrapped(text, **kw):
    l = Label(text=text, size_hint_y=None, halign="left", valign="top",
              color=WHITE, font_size=sp(15), **kw)
    l.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
           texture_size=lambda w, v: setattr(w, "height", v[1] + dp(8)))
    return l


def column(**kw):
    kw.setdefault("spacing", dp(8))
    c = BoxLayout(orientation="vertical", size_hint_y=None, **kw)
    c.bind(minimum_height=c.setter("height"))
    return c


def scroller(child):
    s = ScrollView(do_scroll_x=False, bar_width=dp(3))
    s.add_widget(child)
    return s


def sheet(width=.92, height=.85, side=False):
    view = ModalView(size_hint=(width, 1 if side else height),
        background_color=(0, 0, 0, .65),
        pos_hint={"x": 0} if side else {"center_x": .5, "center_y": .5})
    box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(9))
    paint(box, BG, 0 if side else dp(20))
    view.add_widget(box)
    return view, box


class Root(BoxLayout):
    def __init__(self, store, **kw):
        super().__init__(orientation="vertical", padding=[dp(10), dp(8)],
                         spacing=dp(8), **kw)
        self.store = store
        self.chat = store.new_id()
        self.busy = False
        self.speak_next = False
        self.voice = False
        self.engine = None
        self.tts_ready = False
        self.last_answer = ""
        self.feedback = {}
        paint(self, BG)

        top = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        top.add_widget(button("☰", self.drawer, BG, size_hint_x=None, width=dp(44)))
        self.title = Label(text="Nerma AI", bold=True, font_size=sp(18),
                           color=WHITE, halign="left")
        top.add_widget(self.title)
        top.add_widget(button("＋", lambda: self.show(self.store.new_id()),
                              BG, size_hint_x=None, width=dp(42)))
        top.add_widget(button("•••", self.menu, BG,
                              size_hint_x=None, width=dp(48)))
        self.add_widget(top)

        self.list = column(padding=[dp(5), dp(8)], spacing=dp(12))
        self.scroll = scroller(self.list)
        self.add_widget(self.scroll)

        # ChatGPT-style bottom composer: rounded message field with compact icon controls.
        composer_wrap = BoxLayout(size_hint_y=None, height=dp(58), padding=[0, dp(3)])
        paint(composer_wrap, BG)
        self.bar = BoxLayout(spacing=dp(5), padding=[dp(7), dp(5)])
        paint(self.bar, SURFACE, dp(28))
        self.input = field(hint="Message Nerma AI...", background_color=(0, 0, 0, 0))
        self.input.size_hint_y = 1
        self.input.height = dp(44)
        self.input.bind(on_text_validate=lambda *_: self.send(),
                        text=lambda *_: self.refresh_bar())
        self.mic = button("🎙", self.listen, SURFACE, size_hint_x=None, width=dp(42), height=dp(42))
        self.live = button("●", self.toggle_voice, ACCENT, size_hint_x=None, width=dp(42), height=dp(42))
        self.go = button("↑", self.send, ACCENT, size_hint_x=None, width=dp(42), height=dp(42))
        composer_wrap.add_widget(self.bar)
        self.add_widget(composer_wrap)
        self.refresh_bar()
        self.show(self.chat)

    def refresh_bar(self):
        self.bar.clear_widgets()
        self.bar.add_widget(self.input)
        if self.input.text.strip():
            self.bar.add_widget(self.go)
        else:
            self.bar.add_widget(self.mic)
            self.live.text = "■" if self.voice else "●"
            self.bar.add_widget(self.live)

    def show(self, chat):
        self.chat = chat
        self.title.text = "Nerma AI  ·  " + self.store.selected
        self.list.clear_widgets()
        rows = self.store.messages(chat)
        if not rows:
            spacer = BoxLayout(size_hint_y=None, height=dp(65))
            self.list.add_widget(spacer)
            self.list.add_widget(Label(text="✦", color=ACCENT, font_size=sp(38),
                                       size_hint_y=None, height=dp(52)))
            self.list.add_widget(Label(text="What can I help you with?",
                color=WHITE, font_size=sp(21), size_hint_y=None, height=dp(42)))
            self.list.add_widget(Label(text="Ask anything · Write code · Explore ideas",
                color=MUTED, font_size=sp(13), size_hint_y=None, height=dp(28)))
        for role, text in rows:
            self.bubble(role, text)

    def bubble(self, role, text):
        mine = role == "user"
        box = column(padding=[dp(13), dp(10)], spacing=dp(5))
        if mine:
            box.size_hint_x = .88
            paint(box, CARD, dp(18))
        box.add_widget(wrapped(text))
        if not mine:
            actions = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(2))
            actions.add_widget(button("▢", lambda value=text: self.copy_answer(value),
                                      BG, size_hint_x=None, width=dp(42), height=dp(34)))
            actions.add_widget(button("🔊", lambda value=text: self.speak(value),
                                      BG, size_hint_x=None, width=dp(42), height=dp(34)))
            actions.add_widget(button("■", self.stop_speaking,
                                      BG, size_hint_x=None, width=dp(38), height=dp(34)))
            actions.add_widget(button("👍", lambda value=text: self.rate_answer(value, 1),
                                      BG, size_hint_x=None, width=dp(42), height=dp(34)))
            actions.add_widget(button("👎", lambda value=text: self.rate_answer(value, -1),
                                      BG, size_hint_x=None, width=dp(42), height=dp(34)))
            actions.add_widget(button("↗", lambda value=text: self.share_answer(value),
                                      BG, size_hint_x=None, width=dp(38), height=dp(34)))
            box.add_widget(actions)
        row = AnchorLayout(anchor_x="right" if mine else "left", size_hint_y=None)
        box.bind(height=row.setter("height"))
        row.add_widget(box)
        self.list.add_widget(row)
        Clock.schedule_once(lambda *_: setattr(self.scroll, "scroll_y", 0), .1)

    def copy_answer(self, value):
        Clipboard.copy(value)
        self.title.text = "Copied"

    def rate_answer(self, value, rating):
        self.feedback[value] = rating
        self.title.text = "Thanks for your feedback"

    def share_answer(self, value):
        if platform != "android":
            Clipboard.copy(value)
            self.title.text = "Answer copied to share"
            return
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            String = autoclass("java.lang.String")
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            intent = Intent()
            intent.setAction(Intent.ACTION_SEND)
            intent.setType("text/plain")
            intent.putExtra(Intent.EXTRA_TEXT, String(value))
            chooser = Intent.createChooser(intent, String("Share Nerma AI answer"))
            activity.startActivity(chooser)
        except Exception:
            Clipboard.copy(value)
            self.title.text = "Answer copied to share"

    def stop_speaking(self):
        try:
            if self.engine:
                self.engine.stop()
        except Exception:
            pass

    def send(self):
        text = self.input.text.strip()
        if self.busy or not text:
            return
        if not self.store.messages(self.chat):
            self.list.clear_widgets()
        self.input.text = ""
        self.store.add(self.chat, "user", text)
        self.bubble("user", text)
        self.busy = True
        self.title.text = "Nerma AI is thinking…"
        args = (self.chat, dict(self.store.providers[self.store.selected]),
                self.store.messages(self.chat))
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
        self.title.text = "Nerma AI  ·  " + self.store.selected
        if ok:
            self.store.add(chat, "assistant", answer)
            self.last_answer = answer
        if chat == self.chat:
            self.bubble("assistant", answer)
        if not ok:
            self.voice = False
        elif self.speak_next or self.voice:
            self.speak(answer)
        self.refresh_bar()
        self.speak_next = False

    def drawer(self):
        view, box = sheet(.82, side=True)
        def go(chat):
            view.dismiss()
            self.show(chat)
        box.add_widget(button("＋  New chat", lambda: go(self.store.new_id()), ACCENT))
        items = column()
        for chat, first in self.store.chats():
            row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(4))
            def remove(c=chat, r=row):
                self.store.delete(c)
                items.remove_widget(r)
                if c == self.chat:
                    self.show(self.store.new_id())
            row.add_widget(button(first.replace("\n", " ")[:28],
                                  lambda c=chat: go(c), SURFACE))
            row.add_widget(button("×", remove, BG, size_hint_x=None, width=dp(38)))
            items.add_widget(row)
        box.add_widget(scroller(items))
        box.add_widget(button("Close", view.dismiss))
        view.open()

    def menu(self):
        view, box = sheet(height=.78)
        box.add_widget(Label(text="Nerma AI Settings", bold=True, color=WHITE,
                             size_hint_y=None, height=dp(32)))
        items = column()
        for name in self.store.providers:
            mark = "  ✓" if name == self.store.selected else ""
            items.add_widget(button(name + mark,
                lambda n=name: (view.dismiss(), self.settings(n))))
        items.add_widget(button("＋  Add new provider",
                                lambda: (view.dismiss(), self.add_provider()), ACCENT))
        items.add_widget(button("Language and voice",
                                lambda: (view.dismiss(), self.language_settings())))
        items.add_widget(button("Replay last answer", self.speak_last))
        box.add_widget(scroller(items))
        box.add_widget(button("Close", view.dismiss))
        view.open()

    def settings(self, name):
        view, box = sheet()
        cfg = self.store.providers[name]
        form = column()
        inputs = {}
        for k, label in (("key", "API key"), ("model", "Model"), ("url", "API URL")):
            form.add_widget(wrapped(label))
            inputs[k] = field(cfg.get(k, ""), label, password=(k == "key"))
            form.add_widget(inputs[k])
        def save():
            for k, w in inputs.items():
                cfg[k] = w.text.strip()
            self.store.selected = name
            self.store.save()
            self.title.text = "Nerma AI  ·  " + name
            view.dismiss()
        box.add_widget(Label(text=name, bold=True, color=WHITE,
                             size_hint_y=None, height=dp(30)))
        box.add_widget(scroller(form))
        box.add_widget(button("Save", save, ACCENT))
        if name not in PRESETS:
            def remove():
                del self.store.providers[name]
                if self.store.selected == name:
                    self.store.selected = "Google Gemini"
                self.store.save()
                view.dismiss()
                self.show(self.chat)
            box.add_widget(button("Delete provider", remove))
        box.add_widget(button("Cancel", view.dismiss))
        view.open()

    def add_provider(self):
        view, box = sheet()
        form = column()
        form.add_widget(wrapped("OpenAI-compatible API. Use the full HTTPS URL ending in /chat/completions."))
        inputs = {}
        for k, label in (("name", "Provider name"), ("key", "API key"),
                         ("model", "Model"), ("url", "API URL")):
            inputs[k] = field(hint=label, password=(k == "key"))
            form.add_widget(inputs[k])
        error = wrapped("")
        form.add_widget(error)
        def save():
            v = {k: w.text.strip() for k, w in inputs.items()}
            if not all(v.values()) or not v["url"].startswith("https://"):
                error.text = "Fill every box. URL must start with https://"
                return
            if v["name"] in self.store.providers:
                error.text = "That provider name is already used."
                return
            self.store.providers[v["name"]] = dict(P("openai", v["url"], v["model"]), key=v["key"])
            self.store.selected = v["name"]
            self.store.save()
            view.dismiss()
            self.show(self.chat)
        box.add_widget(Label(text="Add new provider", bold=True, color=WHITE,
                             size_hint_y=None, height=dp(30)))
        box.add_widget(scroller(form))
        box.add_widget(button("Save", save, ACCENT))
        box.add_widget(button("Cancel", view.dismiss))
        view.open()

    def language_settings(self):
        view, box = sheet(height=.78)
        box.add_widget(Label(text="Conversation and voice language",
                             color=WHITE, bold=True, size_hint_y=None, height=dp(34)))
        items = column()
        for name in LANGUAGES:
            items.add_widget(button(("✓  " if name == self.store.language else "") + name,
                lambda n=name: self.set_language(n, view)))
        box.add_widget(scroller(items))
        box.add_widget(wrapped("Nerma prefers an installed female voice for the selected language. Voice quality and female voice availability depend on the voices installed on your Android device. For a more natural neural voice, a separate cloud TTS service and its credentials are required; a Gemini chat API key alone does not provide speech generation."))
        box.add_widget(button("Close", view.dismiss))
        view.open()

    def set_language(self, name, view):
        self.store.language = name
        self.store.save()
        if self.engine:
            self.configure_tts()
        view.dismiss()

    def configure_tts(self):
        if not self.engine:
            return
        try:
            from jnius import autoclass
            Locale = autoclass("java.util.Locale")
            code = LANGUAGES.get(self.store.language, "")
            if not code:
                # Best-effort script detection when Language is set to Auto.
                recent = self.store.messages(self.chat)
                sample = recent[-1][1] if recent else ""
                if any("\\u0600" <= ch <= "\\u06ff" for ch in sample):
                    code = "ur-PK"
                elif any("\\u0900" <= ch <= "\\u097f" for ch in sample):
                    code = "hi-IN"
                elif any("\\u0980" <= ch <= "\\u09ff" for ch in sample):
                    code = "bn-BD"
                else:
                    code = "en-US"
            language, region = (code.split("-") + [""])[:2]
            loc = Locale(language, region) if region else Locale(language)
            self.engine.setLanguage(loc)
            # Android device voices vary. Prefer a matching female-labelled voice
            # when installed; otherwise keep the best matching system voice.
            voices = self.engine.getVoices()
            if voices:
                iterator = voices.iterator()
                selected = None
                fallback = None
                target = code.lower().split("-")[0]
                while iterator.hasNext():
                    voice = iterator.next()
                    locale = str(voice.getLocale().toLanguageTag()).lower()
                    if not locale.startswith(target):
                        continue
                    if fallback is None:
                        fallback = voice
                    name = str(voice.getName()).lower()
                    if any(word in name for word in ("female", "woman", "zira", "samantha")):
                        selected = voice
                        break
                chosen = selected or fallback
                if chosen:
                    self.engine.setVoice(chosen)
            self.engine.setSpeechRate(0.94)
            self.engine.setPitch(1.08)
        except Exception:
            pass

    def speak(self, text):
        if platform != "android":
            return
        try:
            if self.engine:
                self.engine.stop()
            from jnius import autoclass
            if self.engine is None:
                activity = autoclass("org.kivy.android.PythonActivity").mActivity
                self.engine = autoclass("android.speech.tts.TextToSpeech")(activity, None)
                # TTS initialization is asynchronous; allow Android time to initialize.
                threading.Thread(target=self._delayed_speak, args=(text[:3500],),
                                 daemon=True).start()
                return
            self.configure_tts()
            threading.Thread(target=self.talk, args=(text[:3500],),
                             daemon=True).start()
        except Exception as e:
            self.voice = False
            self.bubble("assistant", "Voice output not available: %s" % e)

    def _delayed_speak(self, text):
        time.sleep(1.5)
        self.configure_tts()
        self.talk(text)

    def talk(self, text):
        try:
            self.configure_tts()
            self.engine.speak(text, 0, None)
            time.sleep(.4)
            while self.engine and self.engine.isSpeaking():
                time.sleep(.2)
        except Exception:
            pass
        Clock.schedule_once(lambda *_: self.voice and self.listen())

    def toggle_voice(self):
        self.voice = not self.voice
        self.refresh_bar()
        if self.voice:
            self.listen()
        elif self.engine:
            try:
                self.engine.stop()
            except Exception:
                pass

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
        self.input.text = words
        self.speak_next = not self.busy
        self.send()


class NermaAIApp(App):
    title = "Nerma AI"
    def build(self):
        Window.softinput_mode = "below_target"
        Window.clearcolor = BG
        return Root(Store(self.user_data_dir))


if __name__ == "__main__":
    NermaAIApp().run()
