# Adds the Android 11+ Text-to-Speech query to the manifest before Gradle runs.
from pathlib import Path

def before_apk_assemble(toolchain):
    path = Path("src/main/AndroidManifest.xml")
    text = path.read_text(encoding="utf-8")
    if "android.intent.action.TTS_SERVICE" not in text:
        query = ('<queries><intent><action android:name="android.intent.action.TTS_SERVICE"/>'
                 '</intent></queries>\n    <application')
        path.write_text(text.replace("<application", query, 1), encoding="utf-8")
