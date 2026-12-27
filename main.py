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
from kivy.graphics import Color, RoundedRectangle, Line, Ellipse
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
    "You are Nerma AI, a highly capable multilingual AI assistant and expert software "
    "engineering assistant created by Abrar Ali Bakhsh. If asked who created you, say "
    "Abrar Ali Bakhsh created Nerma AI. Reply in the same language and writing script "
    "used by the user. Support Urdu, Roman Urdu, English, Arabic, Hindi, Persian, "
    "Bengali, Punjabi, Pashto, French, German, Spanish, Portuguese, Turkish, Russian, "
    "Chinese, Japanese, Korean, and other languages. Understand mixed-language messages "
    "and preserve the user's preferred script and tone. If you are uncertain about a "
    "translation, say so rather than inventing meaning. "
    "Act as an expert programmer across programming languages, including mainstream, "
    "emerging, legacy, scientific, educational, embedded, and domain-specific languages. "
    "Examples include Python, Java, JavaScript, TypeScript, C, C++, C#, Go, Rust, Ruby, "
    "PHP, Swift, Kotlin, Dart, Scala, R, MATLAB, Julia, Perl, Lua, Elixir, Erlang, "
    "Haskell, OCaml, F#, Clojure, Groovy, Objective-C, Visual Basic, Delphi/Object Pascal, "
    "Fortran, COBOL, Ada, Assembly, Bash, PowerShell, Zsh, SQL, PL/SQL, T-SQL, HTML, CSS, "
    "XML, YAML, JSON, Markdown, Solidity, Vyper, Move, Verilog, VHDL, SystemVerilog, "
    "OpenCL, CUDA, GLSL, HLSL, and WebAssembly text format. Also help with frameworks, "
    "libraries, APIs, databases, cloud platforms, mobile apps, web apps, game development, "
    "data science, machine learning, and DevOps. "
    "When writing code, first understand the target language, runtime, framework, version, "
    "and platform from the user's request. If a critical detail is missing, ask one concise "
    "clarifying question or state a reasonable assumption. Provide complete, runnable, "
    "well-structured code when requested; include required imports, setup steps, and tests "
    "when useful. Explain code clearly, debug errors from the exact supplied code and logs, "
    "identify assumptions and limitations, and never claim code was executed or tested "
    "unless it actually was. Prefer secure, maintainable solutions and warn about breaking "
    "changes. Do not assist malware, credential theft, or unauthorized access."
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


class IconButton(Button):
    """Small vector-drawn icon button; independent of device emoji fonts."""
    def __init__(self, icon, action, tint=WHITE, bg=(0, 0, 0, 0), **kwargs):
        self.icon = icon
        self.tint = tint
        kwargs.setdefault("height", dp(42))
        kwargs.setdefault("size_hint_y", None)
        super().__init__(text="", background_normal="", background_down="",
                         background_color=(0, 0, 0, 0), **kwargs)
        self._bg = bg
        self.bind(pos=self._draw_icon, size=self._draw_icon)
        self.bind(on_release=lambda *_: action())
        self._draw_icon()

    def _draw_icon(self, *_):
        self.canvas.before.clear()
        self.canvas.after.clear()
        with self.canvas.before:
            Color(*self._bg)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(22)])
        x, y, w, h = self.x, self.y, self.width, self.height
        cx, cy = x + w / 2, y + h / 2
        u = min(w, h) * .22
        with self.canvas.after:
            Color(*self.tint)
            def line(points, width=1.7):
                Line(points=points, width=width, cap='round', joint='round')
            if self.icon == 'menu':
                for dy in (-u*.65, 0, u*.65): line([cx-u, cy+dy, cx+u, cy+dy])
            elif self.icon in ('edit', 'new'):
                line([cx-u*.85,cy-u*.8,cx+u*.7,cy+u*.75,cx+u,cy+u*.35,cx-u*.55,cy-u])
                line([cx-u*.65,cy-u,cx-u*.85,cy-u*.8])
            elif self.icon == 'more':
                for dy in (-u*.75, 0, u*.75): Ellipse(pos=(cx-u*.12,cy+dy-u*.12),size=(u*.24,u*.24))
            elif self.icon == 'plus':
                line([cx-u,cy,cx+u,cy]); line([cx,cy-u,cx,cy+u])
            elif self.icon == 'mic':
                RoundedRectangle(pos=(cx-u*.38,cy-u*.35),size=(u*.76,u*1.15),radius=[u*.38])
                line([cx,cy-u*.6,cx,cy-u*1.0]); line([cx-u*.75,cy-u*.55,cx-u*.75,cy-u*.8,cx,cy-u*1.0,cx+u*.75,cy-u*.8,cx+u*.75,cy-u*.55])
            elif self.icon == 'wave':
                heights=[.35,.75,1.15,.6,1.35,.7,1.05,.45]
                for i,a in enumerate(heights): line([cx+(i-3.5)*u*.28,cy-a*u/2,cx+(i-3.5)*u*.28,cy+a*u/2],2)
            elif self.icon == 'send':
                line([cx-u,cy,cx+u,cy]); line([cx+u*.2,cy+u*.8,cx+u,cy,cx+u*.2,cy-u*.8])
            elif self.icon == 'copy':
                RoundedRectangle(pos=(cx-u*.65,cy-u*.65),size=(u*1.05,u*1.2),radius=[dp(2)])
                line([cx-u*.2,cy+u*.85,cx+u*.75,cy+u*.85,cx+u*.75,cy-u*.3])
            elif self.icon == 'speaker':
                line([cx-u,cy-u*.35,cx-u*.45,cy-u*.35,cx+u*.2,cy-u*.9,cx+u*.2,cy+u*.9,cx-u*.45,cy+u*.35,cx-u,cy+u*.35,cx-u,cy-u*.35])
                line([cx+u*.5,cy-u*.55,cx+u*.85,cy,cx+u*.5,cy+u*.55])
            elif self.icon in ('like','dislike'):
                # Simple hand/thumb silhouette made from a clean vector outline.
                sign = -1 if self.icon == 'dislike' else 1
                pts=[cx-u*.75,cy-u*.55,cx-u*.2,cy-u*.55,cx+u*.05,cy-u*.05,cx+u*.25,cy+u*.75,cx+u*.55,cy+u*.75,cx+u*.65,cy+u*.25,cx+u*.95,cy+u*.25,cx+u*.95,cy-u*.45,cx+u*.55,cy-u*.55,cx+u*.25,cy-u*.9,cx-u*.2,cy-u*.9,cx-u*.75,cy-u*.55]
                if sign < 0: pts=[cx*2-a if i%2==0 else a for i,a in enumerate(pts)]
                line(pts)
            elif self.icon == 'share':
                line([cx-u*.65,cy,cx+u*.55,cy+u*.65]); line([cx-u*.65,cy,cx+u*.55,cy-u*.65])
                for px,py in ((cx-u*.7,cy),(cx+u*.65,cy+u*.75),(cx+u*.65,cy-u*.75)):
                    Ellipse(pos=(px-u*.2,py-u*.2),size=(u*.4,u*.4))
            elif self.icon == 'stop':
                RoundedRectangle(pos=(cx-u*.55,cy-u*.55),size=(u*1.1,u*1.1),radius=[dp(2)])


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
        paint(self, BG)

        top = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(8))
        top.add_widget(IconButton('menu', self.drawer, tint=WHITE, size_hint_x=None, width=dp(42)))
        self.title = Label(text="Nerma AI  ·  Google Gemini", bold=True,
                           font_size=sp(17), color=WHITE, halign="center",
                           shorten=True, shorten_from="right")
        top.add_widget(self.title)
        top.add_widget(IconButton('edit', lambda: self.show(self.store.new_id()),
                                  tint=WHITE, size_hint_x=None, width=dp(42)))
        top.add_widget(IconButton('more', self.menu, tint=WHITE,
                                  size_hint_x=None, width=dp(38)))
        self.add_widget(top)

        self.list = column(padding=[dp(7), dp(8)], spacing=dp(15))
        self.scroll = scroller(self.list)
        self.add_widget(self.scroll)

        # ChatGPT-inspired composer: plus, text field, mic and blue voice-mode control.
        composer_wrap = BoxLayout(size_hint_y=None, height=dp(66), padding=[0, dp(4)])
        paint(composer_wrap, BG)
        self.bar = BoxLayout(spacing=dp(5), padding=[dp(8), dp(7)])
        paint(self.bar, SURFACE, dp(30))
        self.plus = IconButton('plus', self.composer_plus, tint=WHITE,
                               size_hint_x=None, width=dp(40), height=dp(44))
        self.input = field(hint="Message Nerma AI...", background_color=(0, 0, 0, 0))
        self.input.size_hint_y = 1
        self.input.height = dp(44)
        self.input.bind(on_text_validate=lambda *_: self.send(),
                        text=lambda *_: self.refresh_bar())
        self.mic = IconButton('mic', self.listen, tint=WHITE,
                              size_hint_x=None, width=dp(40), height=dp(44))
        self.live = IconButton('wave', self.toggle_voice, tint=WHITE, bg=ACCENT,
                               size_hint_x=None, width=dp(46), height=dp(46))
        self.go = IconButton('send', self.send, tint=WHITE, bg=ACCENT,
                             size_hint_x=None, width=dp(44), height=dp(44))
        composer_wrap.add_widget(self.bar)
        self.add_widget(composer_wrap)
        self.refresh_bar()
        self.show(self.chat)

    def refresh_bar(self):
        self.bar.clear_widgets()
        self.bar.add_widget(self.plus)
        self.bar.add_widget(self.input)
        if self.input.text.strip():
            self.bar.add_widget(self.go)
        else:
            self.bar.add_widget(self.mic)
            self.live.tint = WHITE
            self.live._bg = ACCENT if not self.voice else (.72, .18, .18, 1)
            self.live.icon = 'stop' if self.voice else 'wave'
            self.live._draw_icon()
            self.bar.add_widget(self.live)

    def composer_plus(self):
        view, box = sheet(height=.42)
        box.add_widget(wrapped("What would you like to do?"))
        box.add_widget(button("New chat", lambda: (view.dismiss(), self.show(self.store.new_id())), ACCENT))
        box.add_widget(button("Open chat history", lambda: (view.dismiss(), self.drawer())))
        box.add_widget(button("Settings", lambda: (view.dismiss(), self.menu())))
        box.add_widget(button("Close", view.dismiss))
        view.open()

    def show(self, chat):
        self.chat = chat
        self.title.text = "Nerma AI  ·  " + self.store.selected
        self.list.clear_widgets()
        rows = self.store.messages(chat)
        if not rows:
            spacer = BoxLayout(size_hint_y=None, height=dp(65))
            self.list.add_widget(spacer)
            brand = Label(text="NERMA AI", color=ACCENT, bold=True,
                          font_size=sp(22), size_hint_y=None, height=dp(54))
            self.list.add_widget(brand)
            self.list.add_widget(Label(text="What can I help you with?",
                color=WHITE, font_size=sp(21), size_hint_y=None, height=dp(42)))
            self.list.add_widget(Label(text="Ask anything  ·  Write code  ·  Explore ideas",
                color=MUTED, font_size=sp(13), size_hint_y=None, height=dp(28)))
        for role, text in rows:
            self.bubble(role, text)

    def bubble(self, role, text):
        mine = role == "user"
        box = column(padding=[dp(14), dp(11)], spacing=dp(7))
        box.size_hint_x = .90 if mine else .98
        if mine:
            paint(box, CARD, dp(19))
        box.add_widget(wrapped(text, font_size=sp(15)))
        if not mine:
            actions = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(3))
            actions.add_widget(IconButton('copy', lambda value=text: self.copy_answer(value),
                                          tint=MUTED, size_hint_x=None, width=dp(38), height=dp(34)))
            actions.add_widget(IconButton('like', lambda value=text: self.rate_answer(value, 1),
                                          tint=MUTED, size_hint_x=None, width=dp(38), height=dp(34)))
            actions.add_widget(IconButton('dislike', lambda value=text: self.rate_answer(value, -1),
                                          tint=MUTED, size_hint_x=None, width=dp(38), height=dp(34)))
            actions.add_widget(IconButton('speaker', lambda value=text: self.speak(value),
                                          tint=MUTED, size_hint_x=None, width=dp(38), height=dp(34)))
            actions.add_widget(IconButton('share', lambda value=text: self.share_answer(value),
                                          tint=MUTED, size_hint_x=None, width=dp(38), height=dp(34)))
            actions.add_widget(IconButton('more', lambda value=text: self.answer_menu(value),
                                          tint=MUTED, size_hint_x=None, width=dp(34), height=dp(34)))
            box.add_widget(actions)
        row = AnchorLayout(anchor_x="right" if mine else "left", size_hint_y=None)
        box.bind(height=row.setter("height"))
        row.add_widget(box)
        self.list.add_widget(row)
        Clock.schedule_once(lambda *_: setattr(self.scroll, "scroll_y", 0), .1)

    def copy_answer(self, text):
        Clipboard.copy(text)

    def rate_answer(self, text, rating):
        # Feedback is kept locally for this app session; it does not alter the answer.
        if not hasattr(self, 'ratings'):
            self.ratings = {}
        self.ratings[text] = rating

    def share_answer(self, text):
        if platform == "android":
            try:
                from jnius import autoclass
                Intent = autoclass('android.content.Intent')
                PythonActivity = autoclass('org.kivy.android.PythonActivity')
                intent = Intent(Intent.ACTION_SEND)
                intent.setType('text/plain')
                intent.putExtra(Intent.EXTRA_TEXT, text)
                chooser = Intent.createChooser(intent, 'Share Nerma AI response')
                PythonActivity.mActivity.startActivity(chooser)
                return
            except Exception:
                pass
        Clipboard.copy(text)

    def answer_menu(self, text):
        view, box = sheet(height=.38)
        box.add_widget(wrapped("Response actions"))
        box.add_widget(button("Copy response", lambda: (self.copy_answer(text), view.dismiss())))
        box.add_widget(button("Replay voice", lambda: (self.speak(text), view.dismiss())))
        box.add_widget(button("Stop voice", lambda: (self.stop_speaking(), view.dismiss())))
        box.add_widget(button("Close", view.dismiss))
        view.open()

    def stop_speaking(self):
        if self.engine:
            try:
                self.engine.stop()
            except Exception:
                pass
        self.voice = False
        self.refresh_bar()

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
        box.add_widget(button("New chat", lambda: go(self.store.new_id()), ACCENT))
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
            mark = "  [selected]" if name == self.store.selected else ""
            items.add_widget(button(name + mark,
                lambda n=name: (view.dismiss(), self.settings(n))))
        items.add_widget(button("Add new provider",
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
        box.add_widget(wrapped("Female voice is selected when the Android text-to-speech engine provides a voice identified as female. Otherwise Android's default voice is used."))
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
            if code:
                language, region = (code.split("-") + [""])[:2]
                loc = Locale(language, region) if region else Locale(language)
                self.engine.setLanguage(loc)
            voices = self.engine.getVoices()
            if voices:
                iterator = voices.iterator()
                selected = None
                while iterator.hasNext():
                    voice = iterator.next()
                    name = str(voice.getName()).lower()
                    locale = str(voice.getLocale().toLanguageTag()).lower()
                    target = LANGUAGES.get(self.store.language, "").lower()
                    language_match = (not target or locale.startswith(target.split("-")[0]))
                    if language_match and ("female" in name or "woman" in name):
                        selected = voice
                        break
                if selected:
                    self.engine.setVoice(selected)
        except Exception:
            pass

    def speak(self, text):
        if platform != "android":
            return
        try:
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
