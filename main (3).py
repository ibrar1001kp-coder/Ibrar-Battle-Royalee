"""
main.py — Ibrar Assistant (Kivy/Android app)

Two screens' worth of function, both running on AI providers YOU
configure with YOUR OWN API keys — nothing here is "built-in AI",
and no provider's free access is guaranteed by this app:

1. Bug Checker (main screen): open/paste Python code, run a 100%-local
   syntax check (ast + py_compile), and optionally ask a configured AI
   provider to find bugs and propose a fix. You review and apply the
   fix yourself — nothing is auto-applied.

2. Chat (chat screen): a voice-or-text conversation with whichever AI
   provider is active, with automatic fallback to your next configured
   provider if the active one errors out (e.g. hits a quota limit).

Honesty notes (please read before relying on this for anything important):
- "Automatic fallback" only works across providers YOU have added with
  YOUR OWN working keys in Settings — it cannot find or use a provider
  you haven't configured, and it can't guarantee any provider's uptime,
  accuracy, or free-tier limits.
- Voice input/output uses Android's own SpeechRecognizer/TextToSpeech;
  quality depends on the voices/language packs already on the device.
- This has NOT been run on a real Android device from here — I don't
  have one. Treat this as a solid starting point to build and test
  yourself with `buildozer android debug deploy run logcat`.
- File picking uses Android's ACTION_OPEN_DOCUMENT; works per the
  standard pattern but still worth testing on your exact Android version.
"""
import os
import time

from kivy.app import App
from kivy.properties import StringProperty, DictProperty, BooleanProperty, ListProperty
from kivy.lang import Builder
from kivy.clock import mainthread
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.metrics import dp

import analyzer
import storage
import providers
import voice

try:
    from jnius import autoclass
    from android import activity as android_activity
    ON_ANDROID = True
except Exception:
    ON_ANDROID = False


class IbrarAssistantApp(App):
    title = "Ibrar Assistant"

    code_text = StringProperty("")
    status_text = StringProperty("Open or paste a .py file, then run a check.")
    results_text = StringProperty("")
    has_pending_fix = BooleanProperty(False)

    chat_log_text = StringProperty("")
    chat_input_text = StringProperty("")
    chat_status_text = StringProperty("")
    auto_speak_replies = BooleanProperty(True)

    def build(self):
        self._pending_fix_code = None
        self._current_path = None
        self._chat_history = []  # list of {"role": "user"/"assistant", "content": str}

        settings = storage.load_settings()
        self.auto_speak_replies = settings.get("auto_speak_replies", True)

        self.voice_engine = voice.VoiceEngine(
            on_final_result=self._on_voice_result,
            on_error=self._on_voice_error,
        )

        if ON_ANDROID:
            android_activity.bind(on_activity_result=self.on_activity_result)

        root = Builder.load_file("main.kv")
        self._refresh_provider_list(root)
        return root

    # ---------------- TTS (bug-checker screen) ----------------
    def read_aloud(self):
        spoken = (self.status_text or "").strip()
        if self.results_text.strip():
            spoken += ". " + self.results_text.strip()
        if not spoken:
            spoken = "No results to read yet."
        self.voice_engine.speak(spoken)

    def stop_speaking(self):
        self.voice_engine.stop_speaking()

    # ---------------- file open/save ----------------
    def pick_file(self):
        if not ON_ANDROID:
            self.status_text = "File picker only works on-device; paste code directly here on desktop."
            return
        Intent = autoclass("android.content.Intent")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.setType("text/x-python")
        PythonActivity.mActivity.startActivityForResult(intent, 7001)

    @mainthread
    def on_activity_result(self, request_code, result_code, intent):
        if request_code != 7001 or intent is None:
            return
        try:
            uri = intent.getData()
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            resolver = PythonActivity.mActivity.getContentResolver()
            stream = resolver.openInputStream(uri)
            BufferedReader = autoclass("java.io.BufferedReader")
            InputStreamReader = autoclass("java.io.InputStreamReader")
            reader = BufferedReader(InputStreamReader(stream))
            lines = []
            line = reader.readLine()
            while line is not None:
                lines.append(line)
                line = reader.readLine()
            self.code_text = "\n".join(lines)
            self._current_path = str(uri.toString())
            self.status_text = f"Loaded file. {len(lines)} lines."
        except Exception as e:
            self.status_text = f"Could not read file: {e}"

    def save_file(self):
        if not self.code_text.strip():
            self.status_text = "Nothing to save."
            return
        out_dir = os.path.join(self.user_data_dir, "saved")
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "corrected.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.code_text)
        self.status_text = f"Saved to {path}"

    # ---------------- bug checks ----------------
    def run_static_check(self):
        if not self.code_text.strip():
            self.status_text = "Paste or open some code first."
            return
        result = analyzer.static_check(self.code_text)
        if result.ok:
            self.status_text = "✅ Static check: no syntax errors."
        else:
            line_info = f" (line {result.line})" if result.line else ""
            self.status_text = f"❌ Syntax error{line_info}: {result.message}"
        self.results_text = ""
        self.has_pending_fix = False

    def run_ai_review(self):
        if not self.code_text.strip():
            self.status_text = "Paste or open some code first."
            return
        if not storage.load_providers():
            self.status_text = "Add at least one AI provider in Settings first."
            return

        self.status_text = "Asking configured AI provider(s) to review the code…"
        from threading import Thread
        Thread(target=self._ai_review_worker, args=(self.code_text,), daemon=True).start()

    def _ai_review_worker(self, code_text):
        try:
            result, used_provider = analyzer.ai_review_with_fallback(code_text)
        except analyzer.AnalyzerError as e:
            self._ai_review_done_error(str(e))
            return
        self._ai_review_done_ok(result, used_provider)

    @mainthread
    def _ai_review_done_error(self, message):
        self.status_text = f"AI review failed: {message}"
        self.results_text = ""
        self.has_pending_fix = False

    @mainthread
    def _ai_review_done_ok(self, result, used_provider):
        bugs = result.get("bugs_found") or []
        notes = result.get("notes") or ""
        corrected = result.get("corrected_code")
        prefix = f"(via {used_provider}) "

        if not bugs and not corrected:
            self.status_text = prefix + "AI review done — no bugs reported."
            self.results_text = notes
            self.has_pending_fix = False
            return

        lines = [f"Line {b.get('line', '?')}: {b.get('description', '')}" for b in bugs]
        self.results_text = "\n".join(lines) + (f"\n\nNotes: {notes}" if notes else "")

        if corrected and corrected.strip() != self.code_text.strip():
            self._pending_fix_code = corrected
            self.has_pending_fix = True
            self.status_text = prefix + f"AI found {len(bugs)} issue(s). Review below, then tap 'Apply AI fix' if it looks right."
        else:
            self._pending_fix_code = None
            self.has_pending_fix = False
            self.status_text = prefix + f"AI found {len(bugs)} issue(s) but proposed no code change — see notes."

    def apply_fix(self):
        if not self._pending_fix_code:
            return
        self.code_text = self._pending_fix_code
        self._pending_fix_code = None
        self.has_pending_fix = False
        self.status_text = "Applied. Run 'Check (static)' again to confirm it still parses."

    # ---------------- settings: multi-provider list ----------------
    def _refresh_provider_list(self, root=None):
        root = root or self.root
        try:
            box = root.get_screen("settings").ids.provider_list_box
        except Exception:
            return  # screen not built yet; called again once it is
        box.clear_widgets()
        settings = storage.load_settings()
        active = settings.get("active_provider")

        for pid, cfg in storage.load_providers().items():
            row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
            label = cfg.get("label", pid)
            marker = "✅ " if pid == active else ""
            row.add_widget(Label(text=f"{marker}{label} ({cfg.get('api_style')})", halign="left"))
            use_btn = Button(text="Use", size_hint_x=None, width=dp(60))
            use_btn.bind(on_release=lambda btn, p=pid: self.set_active_provider(p))
            row.add_widget(use_btn)
            del_btn = Button(text="Remove", size_hint_x=None, width=dp(80))
            del_btn.bind(on_release=lambda btn, p=pid: self.remove_provider(p))
            row.add_widget(del_btn)
            box.add_widget(row)

    def add_provider_from_form(self, api_style, label, base_url, api_key, model):
        if not base_url.strip() or not model.strip():
            self.status_text = "Base URL and model are required."
            return
        pid = (label.strip() or f"{api_style}-{int(time.time())}").lower().replace(" ", "-")
        providers.add_provider(pid, label.strip() or pid, api_style, base_url.strip(), api_key.strip(), model.strip())
        settings = storage.load_settings()
        if not settings.get("active_provider"):
            settings["active_provider"] = pid
            storage.save_settings(settings)
        self._refresh_provider_list()
        self.status_text = f"Provider '{label or pid}' added."

    def set_active_provider(self, pid):
        settings = storage.load_settings()
        settings["active_provider"] = pid
        storage.save_settings(settings)
        self._refresh_provider_list()

    def remove_provider(self, pid):
        providers.remove_provider(pid)
        self._refresh_provider_list()

    # ---------------- chat screen ----------------
    def _render_chat_log(self):
        lines = []
        for turn in self._chat_history:
            who = "You" if turn["role"] == "user" else "Assistant"
            lines.append(f"{who}: {turn['content']}")
        self.chat_log_text = "\n\n".join(lines)

    def set_auto_speak(self, value):
        self.auto_speak_replies = value
        settings = storage.load_settings()
        settings["auto_speak_replies"] = value
        storage.save_settings(settings)

    def start_voice_input(self):
        self.chat_status_text = "Listening…"
        self.voice_engine.start_listening()

    def _on_voice_result(self, text):
        self._set_chat_status("")
        if text:
            self.chat_input_text = text
            self.send_chat_message()

    def _on_voice_error(self, message):
        self._set_chat_status(f"Voice input error: {message}")

    @mainthread
    def _set_chat_status(self, text):
        self.chat_status_text = text

    def send_chat_message(self):
        text = self.chat_input_text.strip()
        if not text:
            return
        if not storage.load_providers():
            self.chat_status_text = "Add at least one AI provider in Settings first."
            return

        self._chat_history.append({"role": "user", "content": text})
        self.chat_input_text = ""
        self._render_chat_log()
        self.chat_status_text = "Thinking…"

        from threading import Thread
        Thread(target=self._chat_worker, args=(list(self._chat_history),), daemon=True).start()

    def _chat_worker(self, history):
        try:
            provider_id, reply = providers.chat(
                history,
                system="You are a helpful, concise voice assistant. Keep replies short enough to speak naturally.",
            )
        except providers.ProviderError as e:
            self._chat_done_error(str(e))
            return
        self._chat_done_ok(provider_id, reply)

    @mainthread
    def _chat_done_error(self, message):
        self.chat_status_text = f"Failed: {message}"

    @mainthread
    def _chat_done_ok(self, provider_id, reply):
        self._chat_history.append({"role": "assistant", "content": reply})
        self._render_chat_log()
        self.chat_status_text = f"(via {provider_id})"
        if self.auto_speak_replies:
            self.voice_engine.speak(reply)


if __name__ == "__main__":
    IbrarAssistantApp().run()
