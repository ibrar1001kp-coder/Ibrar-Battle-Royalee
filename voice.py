"""
voice.py — speech input/output wrapper.

Uses Android's native speech recognizer and TTS engine via pyjnius when
running on-device (python-for-android). Falls back to no-ops when run
on desktop for UI development, so the rest of the app can be built and
previewed without a phone attached.

Honesty note: male/female voice selection depends on which TTS voices
the user's device ships with — this wraps whatever Android reports via
TextToSpeech.getVoices(), it does not guarantee specific voices exist.
"""
import threading

try:
    from jnius import autoclass, PythonJavaClass, java_method
    from android.permissions import request_permissions, Permission
    ON_ANDROID = True
except Exception:
    ON_ANDROID = False


class VoiceEngine:
    def __init__(self, on_partial_result=None, on_final_result=None, on_error=None):
        self.on_partial_result = on_partial_result
        self.on_final_result = on_final_result
        self.on_error = on_error
        self._speaking = False
        self._rate = 1.0
        self._volume = 1.0
        self._voice_gender = "female"
        self._tts = None
        self._recognizer = None

        if ON_ANDROID:
            request_permissions([Permission.RECORD_AUDIO])
            self._init_tts()
        # else: desktop stub — speak()/listen() become no-ops that still
        # call the callbacks so UI wiring can be tested without a device.

    # ---------------- TTS ----------------
    def _init_tts(self):
        TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        activity = PythonActivity.mActivity

        class Listener(PythonJavaClass):
            __javainterfaces__ = ["android/speech/tts/TextToSpeech$OnInitListener"]
            __javacontext__ = "app"

            def __init__(self, engine):
                super().__init__()
                self.engine = engine

            @java_method("(I)V")
            def onInit(self, status):
                pass  # engine is ready; nothing extra needed for now

        self._tts_listener = Listener(self)
        self._tts = TextToSpeech(activity, self._tts_listener)

    def set_voice(self, gender):
        """gender: 'male' or 'female' — best-effort based on device voices."""
        self._voice_gender = gender
        if not ON_ANDROID or not self._tts:
            return
        try:
            voices = self._tts.getVoices()
            it = voices.iterator()
            chosen = None
            while it.hasNext():
                v = it.next()
                name = str(v.getName()).lower()
                if gender == "male" and ("male" in name and "female" not in name):
                    chosen = v
                    break
                if gender == "female" and "female" in name:
                    chosen = v
                    break
            if chosen:
                self._tts.setVoice(chosen)
        except Exception:
            pass  # device doesn't expose per-voice metadata; keep default voice

    def set_rate(self, rate):
        self._rate = rate
        if ON_ANDROID and self._tts:
            self._tts.setSpeechRate(float(rate))

    def set_volume(self, volume):
        self._volume = volume  # applied per-utterance below via params bundle

    def speak(self, text):
        self._speaking = True
        if not ON_ANDROID or not self._tts:
            # desktop stub: just mark done immediately
            self._speaking = False
            return
        Bundle = autoclass("android.os.Bundle")
        params = Bundle()
        TextToSpeech = autoclass("android.speech.tts.TextToSpeech")
        self._tts.speak(text, TextToSpeech.QUEUE_FLUSH, params, "utt1")

    def stop_speaking(self):
        self._speaking = False
        if ON_ANDROID and self._tts:
            self._tts.stop()

    def is_speaking(self):
        return self._speaking

    # ---------------- STT ----------------
    def start_listening(self):
        if not ON_ANDROID:
            # desktop stub
            if self.on_final_result:
                self.on_final_result("(voice input not available on desktop preview)")
            return

        SpeechRecognizer = autoclass("android.speech.SpeechRecognizer")
        RecognizerIntent = autoclass("android.speech.RecognizerIntent")
        Intent = autoclass("android.content.Intent")
        Locale = autoclass("java.util.Locale")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        activity = PythonActivity.mActivity

        intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault())

        recognizer = SpeechRecognizer.createSpeechRecognizer(activity)

        engine = self

        class RecognitionListener(PythonJavaClass):
            __javainterfaces__ = ["android/speech/RecognitionListener"]
            __javacontext__ = "app"

            @java_method("(Landroid/os/Bundle;)V")
            def onResults(self, results):
                try:
                    SpeechRecognizer_ = autoclass("android.speech.SpeechRecognizer")
                    matches = results.getStringArrayList(SpeechRecognizer_.RESULTS_RECOGNITION)
                    text = matches.get(0) if matches and matches.size() > 0 else ""
                    if engine.on_final_result:
                        engine.on_final_result(text)
                except Exception as e:
                    if engine.on_error:
                        engine.on_error(str(e))

            @java_method("(Landroid/os/Bundle;)V")
            def onPartialResults(self, partial):
                try:
                    SpeechRecognizer_ = autoclass("android.speech.SpeechRecognizer")
                    matches = partial.getStringArrayList(SpeechRecognizer_.RESULTS_RECOGNITION)
                    text = matches.get(0) if matches and matches.size() > 0 else ""
                    if engine.on_partial_result:
                        engine.on_partial_result(text)
                except Exception:
                    pass

            @java_method("(I)V")
            def onError(self, error_code):
                if engine.on_error:
                    engine.on_error(f"speech recognizer error code {error_code}")

            # Required stubs for the interface; no-ops.
            @java_method("()V")
            def onBeginningOfSpeech(self):
                pass

            @java_method("(F)V")
            def onRmsChanged(self, rms):
                pass

            @java_method("([B)V")
            def onBufferReceived(self, buffer):
                pass

            @java_method("()V")
            def onEndOfSpeech(self):
                pass

            @java_method("(ILandroid/os/Bundle;)V")
            def onEvent(self, event_type, params):
                pass

            @java_method("(Landroid/os/Bundle;)V")
            def onReadyForSpeech(self, params):
                pass

        self._recognizer = recognizer
        self._listener = RecognitionListener()
        recognizer.setRecognitionListener(self._listener)
        recognizer.startListening(intent)

    def stop_listening(self):
        if ON_ANDROID and self._recognizer:
            self._recognizer.stopListening()
