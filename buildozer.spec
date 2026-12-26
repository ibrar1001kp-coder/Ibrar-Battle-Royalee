[app]
title = Nerma AI
package.name = nermaai
package.domain = org.nerma
source.dir = .
source.include_exts = py,kv,png,jpg,jpeg,json,txt
source.exclude_dirs = .git,.venv,venv,bin,__pycache__
version = 0.1.0
orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/nerma_logo.png
requirements = python3,kivy,plyer
android.permissions = INTERNET,RECORD_AUDIO
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.gradle_dependencies =
android.add_src =

[buildozer]
log_level = 2
warn_on_root = 1
