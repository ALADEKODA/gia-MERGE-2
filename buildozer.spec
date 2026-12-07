[app]
title = Gesemville Academy
package.name = gesemvilleacademy
package.domain = org.gesemville
version = 1.0.0

# The Android app lives in app/ ; server/ and docs/ are never packed into the APK.
source.dir = app
source.include_exts = py,yaml,png,jpg,jpeg,JPG,webp,atlas
source.include_patterns = images/*
source.exclude_dirs = docs,tests,bin,.buildozer,__pycache__,.git
# server.py, the database and Google files must NEVER be packed into the APK.
source.exclude_patterns = server.py,*.db,*.db-wal,*.db-shm,*.sqlite3,credentials*.json,token*.json,*.txt,*.md,*.zip

icon.filename = %(source.dir)s/images/icon.png
presplash.filename = %(source.dir)s/images/presplash.png
presplash.color = #5C4037

# Pin python-for-android to the release that built the teacher app (Python 3.11).
# WITHOUT this, Buildozer pulls the newest p4a (Python 3.14) and kivy 2.2.1 / Pillow fail to build.
p4a.branch = v2024.01.21

# Same proven set as the teacher build. kivymd MUST be 1.2.0: main.py imports MDSnackbar, which 1.1.1 does not have.
# hostpython3 + sqlite3 + openssl are required recipes. sdl2_ttf pin and the extra "android" entry removed.
requirements = python3,hostpython3,sqlite3,openssl,kivy==2.2.1,kivymd==1.2.0,pillow,pyjnius,plyer,requests,urllib3,idna,charset-normalizer,certifi,pygments,docutils

orientation = portrait
fullscreen = 0
android.permissions = INTERNET,RECORD_AUDIO
# API 33 = the level the pinned python-for-android release supports (API 34 needs a newer Gradle toolchain).
android.api = 33
android.minapi = 24
android.ndk = 25b
android.ndk_api = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = False
android.private_storage = True
android.release_artifact = apk

# AdMob is OFF in main.py (ADS enabled = False), so its Gradle library is not packed.
# To turn ads on later (docs/ADS_ADMOB.md) add back:
#   android.enable_androidx = True
#   android.gradle_dependencies = com.google.android.gms:play-services-ads:22.6.0
#   android.meta_data = com.google.android.gms.ads.APPLICATION_ID=YOUR_ADMOB_APP_ID

[buildozer]
log_level = 2
warn_on_root = 1
