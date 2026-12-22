[app]
title = Ibrar Assistant
package.name = ibrarassistant
package.domain = org.example
source.dir = .
source.include_exts = py,kv,atlas
version = 0.1
requirements = python3,kivy==2.3.0,pyjnius
orientation = portrait
fullscreen = 0

android.permissions = INTERNET, RECORD_AUDIO
android.api = 34
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a

[buildozer]
log_level = 2
warn_on_root = 1
