# Nerma AI — Android Kivy project

Creator: Abrar Ali Bakhsh

## Files
- `main.py` — Kivy app entry point and AI provider/chat logic.
- `nerma_logo.png` — selected Nerma AI logo; used in the chat header and as the Android launcher icon.
- `buildozer.spec` — Android package/build settings.
- `.github/workflows/build-apk.yml` — GitHub Actions workflow that builds a debug APK.
- `requirements.txt` — Python-side package notes; Buildozer uses the requirements line in `buildozer.spec` for Android.

## Put this project on GitHub
Upload the *contents* of this folder to the root of your repository. Keep the `.github/workflows/build-apk.yml` path exactly as shown. Do not put the files inside an extra nested folder.

## Build the APK
1. Open the repository's **Actions** tab.
2. Select **Build Nerma AI APK**.
3. Choose **Run workflow** (or push a commit to `main`).
4. When the run succeeds, open it and download the `nerma-ai-debug-apk` artifact.

## Notes
- Google account sign-in is not included; the app opens directly to its chat interface. The Google Gemini provider remains available as an API-key provider.
- Add a provider API key inside the app's Provider Settings. Keys are currently stored in app-private local JSON and are not encrypted with Android Keystore; do not treat this prototype as production-secure.
- Voice input currently calls the Plyer STT interface but does not yet reliably feed recognized text into the chat on every Android device. Native Android speech integration may be needed.
- The app sends the current prompt to the provider; local chat history is stored on the device, but prior turns are not currently included in each AI request.
- Provider model names, API availability, and free-tier quotas can change. Check the provider's current documentation.
- Build success depends on the GitHub runner, Android SDK/NDK and dependency compatibility; the workflow has not been run from your repository in this turn.
