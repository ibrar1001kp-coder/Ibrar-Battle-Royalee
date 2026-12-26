# Nerma AI - Kivy Android chat app
# Creator: Abrar Ali Bakhsh

import os
import json
import sqlite3
import threading
import time
import urllib.request
import urllib.error

try:
    import certifi
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass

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
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput


BG = (.07, .09, .13, 1)
SIDE = (.05, .06, .09, 1)
CARD = (.14, .17, .23, 1)
ACCENT = (.16, .55, .85, 1)

SYSTEM = (
    "You are Nerma AI, a helpful assistant created by Abrar Ali Bakhsh. "
    "If asked who made you, say Abrar Ali Bakhsh created Nerma AI. "
    "Reply in the user's language. Help with code. "
    "Refuse malware and unauthorized access."
)


def P(kind, url, model):
    return {
        "kind": kind,
        "url": url,
        "model": model,
        "key": ""
    }


PRESETS = {
    "Google Gemini": P(
        "gemini",
        "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        "gemini-3.8-flash"
    ),
    "Groq": P(
        "openai",
        "https://api.groq.com/openai/v1/chat/completions",
        "openai/gpt-oss-120b"
    ),
    "OpenRouter": P(
        "openai",
        "https://openrouter.ai/api/v1/chat/completions",
        "openrouter/free"
    ),
    "Mistral": P(
        "openai",
        "https://api.mistral.ai/v1/chat/completions",
        "mistral-small-latest"
    ),
    "Custom": P("openai", "", ""),
}


class Store:

    def __init__(self, folder):
        os.makedirs(folder, exist_ok=True)

        self.path = os.path.join(folder, "settings.json")
        self.providers = json.loads(json.dumps(PRESETS))
        self.selected = "Google Gemini"

        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)

            self.providers.update(saved["providers"])
            self.selected = saved["selected"]

            if self.selected not in self.providers:
                self.selected = "Google Gemini"

        except (OSError, ValueError, KeyError, TypeError):
            pass

        self.db = sqlite3.connect(
            os.path.join(folder, "chats.db")
        )

        self.db.execute(
            "CREATE TABLE IF NOT EXISTS "
            "m(id INTEGER PRIMARY KEY, chat INTEGER, role TEXT, text TEXT)"
        )

    def save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "providers": self.providers,
                    "selected": self.selected
                },
                f
            )

    def add(self, chat, role, text):
        with self.db:
            self.db.execute(
                "INSERT INTO m(chat,role,text) VALUES(?,?,?)",
                (chat, role, text)
            )

    def messages(self, chat):
        return self.db.execute(
            "SELECT role,text FROM m WHERE chat=? ORDER BY id",
            (chat,)
        ).fetchall()

    def chats(self):
        return self.db.execute(
            "SELECT chat,text FROM m "
            "WHERE id IN (SELECT MIN(id) FROM m GROUP BY chat) "
            "ORDER BY chat DESC"
        ).fetchall()

    def new_id(self):
        return self.db.execute(
            "SELECT COALESCE(MAX(chat),0)+1 FROM m"
        ).fetchone()[0]

    def delete(self, chat):
        with self.db:
            self.db.execute(
                "DELETE FROM m WHERE chat=?",
                (chat,)
            )


def ask(cfg, history):

    key, url, model = (
        cfg[k].strip()
        for k in ("key", "url", "model")
    )

    if not (key and url and model):
        raise ValueError(
            "Add the API key, URL and model in the ••• menu, then Save."
        )

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "NermaAI/1.0"
    }

    history = history[-20:]

    if cfg["kind"] == "gemini":

        url = url.replace("{model}", model)
        headers["x-goog-api-key"] = key

        body = {
            "system_instruction": {
                "parts": [{"text": SYSTEM}]
            },
            "contents": [
                {
                    "role": "model" if r == "assistant" else "user",
                    "parts": [{"text": t}]
                }
                for r, t in history
            ]
        }

    else:

        headers["Authorization"] = "Bearer " + key

        body = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": SYSTEM
                }
            ] + [
                {
                    "role": r,
                    "content": t
                }
                for r, t in history
            ]
        }

    req = urllib.request.Request(
        url,
        json.dumps(body).encode(),
        headers
    )

    with urllib.request.urlopen(req, timeout=90) as res:
        data = json.load(res)

    if cfg["kind"] == "gemini":

        candidates = data.get("candidates") or []

        if not candidates:
            detail = data.get(
                "promptFeedback", {}
            ).get(
                "blockReason",
                "No response candidate returned"
            )

            raise ValueError("Gemini: " + str(detail))

        parts = candidates[0].get(
            "content", {}
        ).get("parts", [])

        answer = "".join(
            p.get("text", "")
            for p in parts
            if isinstance(p, dict)
        )

        if not answer:
            raise ValueError(
                "Gemini returned an empty response."
            )

        return answer

    choices = data.get("choices") or []

    if not choices:
        raise ValueError(
            "Provider returned no response choices."
        )

    message = choices[0].get("message") or {}
    answer = message.get("content", "")

    if isinstance(answer, list):
        answer = "".join(
            part.get("text", "")
            for part in answer
            if isinstance(part, dict)
        )

    if not answer:
        raise ValueError(
            "Provider returned an empty response."
        )

    return answer


def paint(widget, rgba, radius=0):

    with widget.canvas.before:
        Color(*rgba)
        rect = RoundedRectangle(
            radius=[radius],
            pos=widget.pos,
            size=widget.size
        )

    widget.bind(
        pos=lambda w, v: setattr(rect, "pos", v),
        size=lambda w, v: setattr(rect, "size", v)
    )


def button(text, action, color=CARD, **kw):

    kw.setdefault("size_hint_y", None)
    kw.setdefault("height", dp(46))

    b = Button(
        text=text,
        background_normal="",
        background_color=(0, 0, 0, 0),
        font_size=sp(15),
        **kw
    )

    paint(b, color, dp(12))

    b.bind(
        on_release=lambda *_: action()
    )

    return b


def field(text="", hint="", **kw):

    return TextInput(
        text=text,
        hint_text=hint,
        multiline=False,
        size_hint_y=None,
        height=dp(48),
        background_normal="",
        background_active="",
        background_color=CARD,
        foreground_color=(1, 1, 1, 1),
        cursor_color=(1, 1, 1, 1),
        padding=[dp(12), dp(13)],
        **kw
    )


def wrapped(text, **kw):

    l = Label(
        text=text,
        size_hint_y=None,
        halign="left",
        valign="middle",
        font_size=sp(15),
        **kw
    )

    l.bind(
        width=lambda w, v: setattr(w, "text_size", (v, None)),
        texture_size=lambda w, v: setattr(
            w, "height", v[1] + dp(8)
        )
    )

    return l


def column(**kw):

    c = BoxLayout(
        orientation="vertical",
        size_hint_y=None,
        spacing=dp(8),
        **kw
    )

    c.bind(minimum_height=c.setter("height"))

    return c


def scroller(child):

    s = ScrollView(do_scroll_x=False)
    s.add_widget(child)

    return s


def sheet(width=.92, height=.85, side=False):

    view = ModalView(
        size_hint=(width, 1 if side else height),
        background_color=(0, 0, 0, .6),
        pos_hint={"x": 0} if side else {
            "center_x": .5,
            "center_y": .5
        }
    )

    box = BoxLayout(
        orientation="vertical",
        padding=dp(12),
        spacing=dp(8)
    )

    paint(box, SIDE, 0 if side else dp(18))
    view.add_widget(box)

    return view, box


class Root(BoxLayout):

    def __init__(self, store, **kw):

        super().__init__(
            orientation="vertical",
            padding=dp(8),
            spacing=dp(6),
            **kw
        )

        self.store = store
        self.chat = store.new_id()
        self.busy = False
        self.speak_next = False
        self.voice = False
        self.engine = None

        paint(self, BG)

        top = BoxLayout(
            size_hint_y=None,
            height=dp(48),
            spacing=dp(8)
        )

        top.add_widget(
            button(
                "Chats",
                self.drawer,
                BG,
                size_hint_x=None,
                width=dp(58)
            )
        )

        self.title = Label(
            bold=True,
            font_size=sp(17)
        )

        top.add_widget(self.title)

        top.add_widget(
            button(
                "•••",
                self.menu,
                BG,
                size_hint_x=None,
                width=dp(58)
            )
        )

        self.add_widget(top)

        self.list = column(
            padding=[dp(4), dp(8)]
        )

        self.scroll = scroller(self.list)
        self.add_widget(self.scroll)

        self.bar = BoxLayout(
            size_hint_y=None,
            height=dp(48),
            spacing=dp(6)
        )

        self.input = field(
            hint="Ask Nerma AI",
            text_validate_unfocus=False
        )

        self.input.bind(
            on_text_validate=lambda *_: self.send(),
            text=lambda *_: self.refresh_bar()
        )

        self.mic = button(
            "Mic",
            self.listen,
            size_hint_x=None,
            width=dp(52),
            height=dp(48)
        )

        self.live = button(
            "Voice",
            self.toggle_voice,
            ACCENT,
            size_hint_x=None,
            width=dp(66),
            height=dp(48)
        )

        self.go = button(
            "Send",
            self.send,
            ACCENT,
            size_hint_x=None,
            width=dp(66),
            height=dp(48)
        )

        self.add_widget(self.bar)

        self.refresh_bar()
        self.show(self.chat)

    def refresh_bar(self):

        """Typing shows Send; an empty box shows Mic and Voice."""

        self.bar.clear_widgets()
        self.bar.add_widget(self.input)

        if self.input.text.strip():

            self.bar.add_widget(self.go)

        else:

            self.bar.add_widget(self.mic)

            self.live.text = (
                "Stop" if self.voice else "Voice"
            )

            self.bar.add_widget(self.live)

    def show(self, chat):

        self.chat = chat

        self.title.text = (
            "Nerma AI  |  " + self.store.selected
        )

        self.list.clear_widgets()

        rows = self.store.messages(chat)

        if not rows:

            self.list.add_widget(
                Image(
                    source="nerma_logo.png",
                    size_hint_y=None,
                    height=dp(110)
                )
            )

            self.list.add_widget(
                Label(
                    text="How can I help you today?",
                    font_size=sp(20),
                    size_hint_y=None,
                    height=dp(50)
                )
            )

        for role, text in rows:
            self.bubble(role, text)

    def bubble(self, role, text):

        mine = role == "user"

        box = column(padding=dp(10))

        if mine:

            box.size_hint_x = .82
            paint(box, CARD, dp(16))

        box.add_widget(wrapped(text))

        if not mine:

            actions = BoxLayout(
                size_hint_y=None,
                height=dp(34),
                spacing=dp(6)
            )

            actions.add_widget(
                button(
                    "Copy",
                    lambda value=text: Clipboard.copy(value),
                    size_hint_x=None,
                    width=dp(76),
                    height=dp(32)
                )
            )

            actions.add_widget(
                button(
                    "Replay voice",
                    lambda value=text: self.speak(value),
                    size_hint_x=None,
                    width=dp(118),
                    height=dp(32)
                )
            )

            box.add_widget(actions)

        row = AnchorLayout(
            anchor_x="right" if mine else "left",
            size_hint_y=None
        )

        box.bind(height=row.setter("height"))
        row.add_widget(box)

        self.list.add_widget(row)

        Clock.schedule_once(
            lambda *_: setattr(
                self.scroll,
                "scroll_y",
                0 if self.list.height > self.scroll.height else 1
            ),
            .1
        )

    def send(self):

        text = self.input.text.strip()

        if self.busy or not text:
            return

        if not self.store.messages(self.chat):
            self.list.clear_widgets()

        self.input.text = ""

        self.store.add(
            self.chat,
            "user",
            text
        )

        self.bubble("user", text)

        self.busy = True
        self.title.text = "Thinking..."

        args = (
            self.chat,
            dict(self.store.providers[self.store.selected]),
            self.store.messages(self.chat)
        )

        threading.Thread(
            target=self.work,
            args=args,
            daemon=True
        ).start()

    def work(self, chat, cfg, history):

        ok = False

        try:

            answer = ask(cfg, history) or "Empty reply."
            ok = True

        except urllib.error.HTTPError as e:

            detail = e.read().decode(
                "utf-8", "ignore"
            )[:500]

            answer = "API Error %s: %s" % (
                e.code,
                detail or e.reason
            )

        except urllib.error.URLError as e:

            answer = "Network error: %s" % (
                getattr(e, "reason", e)
            )

        except Exception as e:

            answer = "Error: %s" % e

        Clock.schedule_once(
            lambda *_: self.done(chat, answer, ok)
        )

    def done(self, chat, answer, ok):

        self.busy = False

        self.title.text = (
            "Nerma AI  |  " + self.store.selected
        )

        if ok:
            self.store.add(chat, "assistant", answer)

        if chat == self.chat:
            self.bubble("assistant", answer)

        if not ok:
            self.voice = False

        elif self.speak_next or self.voice:
            self.speak(answer)

        self.refresh_bar()
        self.speak_next = False

    def drawer(self):

        view, box = sheet(.8, side=True)

        def go(chat):
            view.dismiss()
            self.show(chat)

        box.add_widget(
            button(
                "+  New chat",
                lambda: go(self.store.new_id()),
                ACCENT
            )
        )

        items = column()

        for chat, first in self.store.chats():

            row = BoxLayout(
                size_hint_y=None,
                height=dp(46),
                spacing=dp(4)
            )

            def remove(c=chat, r=row):

                self.store.delete(c)
                items.remove_widget(r)

                if c == self.chat:
                    self.show(self.store.new_id())

            row.add_widget(
                button(
                    first.replace("\n", " ")[:26],
                    lambda c=chat: go(c)
                )
            )

            row.add_widget(
                button(
                    "X",
                    remove,
                    SIDE,
                    size_hint_x=None,
                    width=dp(40)
                )
            )

            items.add_widget(row)

        box.add_widget(scroller(items))
        view.open()

    def menu(self):

        view, box = sheet(height=.7)

        box.add_widget(
            Label(
                text="Choose AI provider",
                size_hint_y=None,
                height=dp(32),
                bold=True
            )
        )

        items = column()

        for name, cfg in self.store.providers.items():

            mark = (
                "  (selected)"
                if name == self.store.selected
                else ""
            )

            def pick(n=name):
                view.dismiss()
                self.settings(n)

            items.add_widget(
                button(name + mark, pick)
            )

        def add():
            view.dismiss()
            self.add_provider()

        items.add_widget(
            button(
                "+  Add new provider",
                add,
                ACCENT
            )
        )

        items.add_widget(
            button(
                "Speak last answer",
                self.speak_last
            )
        )

        box.add_widget(scroller(items))

        box.add_widget(
            button("Close", view.dismiss)
        )

        view.open()

    def settings(self, name):

        view, box = sheet()

        cfg = self.store.providers[name]
        form = column()
        inputs = {}

        for k, label in (
            ("key", "API key"),
            ("model", "Model"),
            ("url", "API URL")
        ):

            form.add_widget(wrapped(label))

            inputs[k] = field(
                cfg[k],
                label,
                password=(k == "key")
            )

            form.add_widget(inputs[k])

        def save():

            for k, w in inputs.items():
                cfg[k] = w.text.strip()

            self.store.selected = name
            self.store.save()

            self.title.text = (
                "Nerma AI  |  " + name
            )

            view.dismiss()

        box.add_widget(
            Label(
                text=name,
                bold=True,
                size_hint_y=None,
                height=dp(32)
            )
        )

        box.add_widget(scroller(form))

        box.add_widget(
            button("Save", save, ACCENT)
        )

        if name not in PRESETS:

            def remove():

                del self.store.providers[name]

                if self.store.selected == name:
                    self.store.selected = "Google Gemini"

                self.store.save()

                self.title.text = (
                    "Nerma AI  |  " + self.store.selected
                )

                view.dismiss()

            box.add_widget(
                button("Delete provider", remove)
            )

        box.add_widget(
            button("Cancel", view.dismiss)
        )

        view.open()

    def add_provider(self):

        view, box = sheet()

        form = column()

        form.add_widget(
            wrapped(
                "Works with OpenAI-compatible APIs. "
                "Use the full URL ending in /chat/completions."
            )
        )

        inputs = {}

        for k, label in (
            ("name", "Provider name"),
            ("key", "API key"),
            ("model", "Model"),
            ("url", "API URL")
        ):

            inputs[k] = field(
                hint=label,
                password=(k == "key")
            )

            form.add_widget(inputs[k])

        error = wrapped("")
        form.add_widget(error)

        def save():

            v = {
                k: w.text.strip()
                for k, w in inputs.items()
            }

            if not all(v.values()) or not v["url"].startswith("https://"):

                error.text = (
                    "Fill every box. The URL must start with https://"
                )

                return

            if v["name"] in self.store.providers:

                error.text = "That name is already used."
                return

            self.store.providers[v["name"]] = dict(
                P("openai", v["url"], v["model"]),
                key=v["key"]
            )

            self.store.selected = v["name"]
            self.store.save()

            self.title.text = (
                "Nerma AI  |  " + v["name"]
            )

            view.dismiss()

        box.add_widget(
            Label(
                text="Add new provider",
                bold=True,
                size_hint_y=None,
                height=dp(32)
            )
        )

        box.add_widget(scroller(form))

        box.add_widget(
            button("Save", save, ACCENT)
        )

        box.add_widget(
            button("Cancel", view.dismiss)
        )

        view.open()

    def speak(self, text):

        if platform != "android":
            return

        try:

            from jnius import autoclass

            if self.engine is None:

                activity = autoclass(
                    "org.kivy.android.PythonActivity"
                ).mActivity

                self.engine = autoclass(
                    "android.speech.tts.TextToSpeech"
                )(activity, None)

            threading.Thread(
                target=self.talk,
                args=(text[:3500],),
                daemon=True
            ).start()

        except Exception as e:

            self.voice = False

            self.bubble(
                "assistant",
                "Voice output not available: %s" % e
            )

    def talk(self, text):

        """Speak, wait until finished, then listen again in voice mode."""

        import jnius

        try:

            for _ in range(50):

                if self.engine.speak(text, 0, None) == 0:
                    break

                time.sleep(.1)

            time.sleep(.5)

            while self.engine.isSpeaking():
                time.sleep(.2)

        finally:

            jnius.detach()

        Clock.schedule_once(
            lambda *_: self.voice and self.listen()
        )

    def toggle_voice(self):

        self.voice = not self.voice
        self.refresh_bar()

        if self.voice:
            self.listen()

        elif self.engine:
            self.engine.stop()

    def speak_last(self):

        answers = [
            t
            for r, t in self.store.messages(self.chat)
            if r == "assistant"
        ]

        if answers:
            self.speak(answers[-1])

    def listen(self):

        """Android speech dialog: speech is sent and reply is read aloud."""

        if platform != "android":

            self.voice = False
            self.refresh_bar()

            self.bubble(
                "assistant",
                "Voice input works only on Android."
            )

            return

        try:

            from android import activity
            from jnius import autoclass

            Intent = autoclass("android.content.Intent")
            Speech = autoclass(
                "android.speech.RecognizerIntent"
            )

            def result(code, status, data):

                if code != 77:
                    return

                activity.unbind(
                    on_activity_result=result
                )

                if status == -1 and data:

                    words = data.getStringArrayListExtra(
                        Speech.EXTRA_RESULTS
                    )

                    heard = words.get(0)

                    Clock.schedule_once(
                        lambda *_: self.heard(heard)
                    )

                else:

                    Clock.schedule_once(
                        lambda *_: self.end_voice()
                    )

            activity.bind(
                on_activity_result=result
            )

            intent = Intent(
                Speech.ACTION_RECOGNIZE_SPEECH
            )

            intent.putExtra(
                Speech.EXTRA_LANGUAGE_MODEL,
                Speech.LANGUAGE_MODEL_FREE_FORM
            )

            autoclass(
                "org.kivy.android.PythonActivity"
            ).mActivity.startActivityForResult(
                intent,
                77
            )

        except Exception as e:

            self.end_voice()

            self.bubble(
                "assistant",
                "Voice input not available: %s" % e
            )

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

        return Root(
            Store(self.user_data_dir)
        )


if __name__ == "__main__":
    NermaAIApp().run()
