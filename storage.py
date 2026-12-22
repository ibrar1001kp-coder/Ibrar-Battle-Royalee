"""
storage.py — simple JSON-backed persistence for providers, settings and task history.
No external DB needed; keeps everything in the app's private data dir.
"""
import json
import os
from pathlib import Path

try:
    from android.storage import app_storage_path  # type: ignore
    DATA_DIR = Path(app_storage_path())
except Exception:
    DATA_DIR = Path(os.path.expanduser("~")) / ".ibrar_assistant"

DATA_DIR.mkdir(parents=True, exist_ok=True)

PROVIDERS_FILE = DATA_DIR / "providers.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
HISTORY_FILE = DATA_DIR / "history.json"

DEFAULT_SETTINGS = {
    "active_provider": None,
    "active_model": None,
    "voice_gender": "female",
    "speech_rate": 1.0,
    "speech_volume": 1.0,
    "auto_speak_replies": True,
}


def _read(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_providers():
    """Returns dict: {provider_id: {label, base_url, api_style, api_key, model, enabled}}"""
    return _read(PROVIDERS_FILE, {})


def save_providers(data):
    _write(PROVIDERS_FILE, data)


def load_settings():
    data = _read(SETTINGS_FILE, {})
    merged = dict(DEFAULT_SETTINGS)
    merged.update(data)
    return merged


def save_settings(data):
    _write(SETTINGS_FILE, data)


def load_history():
    return _read(HISTORY_FILE, [])


def append_history(entry):
    hist = load_history()
    hist.append(entry)
    # keep last 500 entries only
    hist = hist[-500:]
    _write(HISTORY_FILE, hist)
    return hist
