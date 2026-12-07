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

# Versions PINNED (the old teacher spec left kivy/kivymd unpinned = launch crashes).
requirements = python3,kivy==2.2.1,kivymd==1.1.1,pillow,sdl2_ttf==2.0.15,pyjnius,android,plyer,requests,urllib3,idna,charset-normalizer,certifi,openssl,sqlite3,pygments,docutils

orientation = portrait
fullscreen = 0
android.permissions = INTERNET,RECORD_AUDIO
android.api = 34
android.minapi = 24
# Pin stable build-tools: without this the SDK may pick a release candidate (e.g. 38.0.0rc1) that cannot be installed.
android.build_tools_version = 34.0.0
android.ndk = 25b
android.ndk_api = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
# SDK + build-tools 34.0.0 are installed by the workflow step, so Buildozer must not try to "update" to a release candidate.
android.skip_update = True
android.allow_backup = False
android.private_storage = True
android.enable_androidx = True

# AdMob (docs/ADS_ADMOB.md) - replace the TEST app id with yours before going live
android.gradle_dependencies = com.google.android.gms:play-services-ads:23.6.0
android.meta_data = com.google.android.gms.ads.APPLICATION_ID=ca-app-pub-3940256099942544~3347511713

android.release_artifact = apk

[buildozer]
log_level = 2
warn_on_root = 1
