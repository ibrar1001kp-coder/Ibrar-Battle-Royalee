
[app]

title = Nerma AI
package.name = nermaai
package.domain = org.nerma

source.dir = .
source.include_exts = py,kv,png,jpg,jpeg,json,txt
source.exclude_dirs = .git,.venv,venv,bin,__pycache__
source.exclude_patterns = p4a_hook.py

version = 0.1.0

orientation = portrait
fullscreen = 0

icon.filename = %(source.dir)s/nerma_logo.png

requirements = python3,kivy==2.3.0,plyer,sqlite3,openssl,certifi,filetype

android.permissions = INTERNET,RECORD_AUDIO

android.api = 34
android.minapi = 24
android.ndk_api = 24
android.archs = arm64-v8a

android.accept_sdk_license = True

p4a.branch = v2024.01.21
p4a.hook = p4a_hook.py

[buildozer]

log_level = 2
warn_on_root = 1
