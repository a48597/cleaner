[app]
title = Smart Cleaner
package.name = smartcleaner
package.domain = org.example
source.dir = .
source.include_exts = py
version = 1.0
requirements = python3,kivy==2.3.0,pyjnius,android,pillow,arabic-reshaper,future,python-bidi==0.4.2,six
orientation = portrait
fullscreen = 0
android.api = 33
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_VIDEO,MANAGE_EXTERNAL_STORAGE,KILL_BACKGROUND_PROCESSES,QUERY_ALL_PACKAGES

[buildozer]
log_level = 2
warn_on_root = 1
