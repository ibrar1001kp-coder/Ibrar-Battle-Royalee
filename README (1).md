# Ibrar Assistant (Kivy / Android)

Two things in one app, both running on AI providers **you** configure
with **your own** API keys:

1. **Bug Checker** — open/paste Python code, run a local syntax check
   (ast/py_compile — 100% reliable, no network), and optionally ask a
   configured AI provider to find bugs and propose a fix. You review
   and tap "Apply AI fix" yourself — nothing is auto-applied.
2. **Chat** — type or speak (🎤) to whichever AI provider is active;
   replies can be spoken back automatically (toggle in the Chat screen).

## Multi-provider automatic fallback
Add as many providers as you have working keys for, in Settings. The
app tries the active one first; if it errors out (bad key, quota hit,
network issue), it automatically tries your next configured provider.
This only works across providers **you've actually added** — it can't
discover or use a provider you haven't configured, and it makes no
promises about any provider's free-tier limits, uptime, or accuracy.

## Files
- `main.py` — app entry point / UI logic for both screens
- `main.kv` — Kivy layout (Bug Checker, Chat, Settings screens)
- `analyzer.py` — static check + AI code review (single + fallback versions)
- `storage.py` — local JSON storage for providers/settings/history
- `providers.py` — multi-provider chat client used by the Chat screen
- `voice.py` — Android SpeechRecognizer (STT) + TextToSpeech (TTS) wrapper
- `buildozer.spec` — Android build config
- `.github/workflows/build.yml` — builds the debug APK on GitHub's servers

## Build without a computer
Push these files to a GitHub repo (root of the repo, `.github/workflows/build.yml`
at that exact path) — GitHub Actions will build the APK for you; download
it from the run's "Artifacts" section. See the chat history for exact
mobile-only steps (GitHub app → New repo → Upload files → Actions tab).

## Known limitations / things to verify yourself
- Not run on a real device from here — test with
  `buildozer android debug deploy run logcat` or via the Actions build,
  and watch logcat for anything wired incorrectly for your exact
  Android version.
- Voice quality depends entirely on the voices/language packs already
  installed on the device; this app doesn't install new ones.
- "Save file" writes to the app's private storage
  (`saved/corrected.py`), not back to the original picked file's URI —
  writing back needs `takePersistableUriPermission` in write mode,
  which isn't wired yet.
- Neither the bug-checker's AI review nor the chat assistant can be
  claimed "100% accurate" — both depend on whichever model/provider
  you've configured, and both can be wrong. Review before trusting.
