
from pathlib import Path


def before_apk_build(toolchain):
    manifest = Path("src/main/AndroidManifest.xml")

    if not manifest.is_file():
        candidates = list(
            Path(".").glob("**/src/main/AndroidManifest.xml")
        )

        if not candidates:
            print("WARNING: AndroidManifest.xml not found.")
            return

        manifest = candidates[0]

    content = manifest.read_text(encoding="utf-8")

    if "android.intent.action.TTS_SERVICE" in content:
        print("TTS query already exists.")
        return

    query = (
        '    <queries>\n'
        '        <intent>\n'
        '            <action android:name="android.intent.action.TTS_SERVICE" />\n'
        '        </intent>\n'
        '    </queries>\n'
    )

    if "<application" not in content:
        print("WARNING: Application tag not found.")
        return

    content = content.replace(
        "<application",
        query + "    <application",
        1
    )

    manifest.write_text(content, encoding="utf-8")

    print("Android TTS visibility query added.")
