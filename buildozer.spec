[app]
title = Nerma AI
package.name = nermaai
package.domain = org.ibrar
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json,txt
source.exclude_dirs = .git,.venv,venv,bin,__pycache__
version = 0.3
icon.filename = %(source.dir)s/nerma_logo.png
presplash.filename = %(source.dir)s/nerma_splash.png
android.presplash_color = #111827
requirements = python3,kivy,certifi,sqlite3,openssl
orientation = portrait
fullscreen = 0
android.permissions = INTERNET,RECORD_AUDIO
android.api = 33
android.minapi = 24
android.ndk_api = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.extra_manifest_xml = ./queries.xml
p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
