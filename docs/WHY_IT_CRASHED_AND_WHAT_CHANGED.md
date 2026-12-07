# Why the teacher app crashed, and what changed

I could not run the app on a phone here, so these are causes found by reading the code and
build files. Each is a real defect; together they explain a crash on launch.

| # | Cause (teacher app) | Fix |
|---|---|---|
| 1 | `build()` ran the Google Drive download **on the main thread before any screen existed**, using `InstalledAppFlow.run_local_server()` - a desktop-only login that cannot work on Android. Any failure (no network, expired token) = crash/hang. | Google code removed from the phone. Login screen appears instantly; nothing heavy runs before it. |
| 2 | `credentials.json` + `token.json` were bundled. The token was probably dead: Google expires refresh tokens after 7 days while the OAuth consent screen is in *Testing*. That alone breaks the old Drive sync. | Credentials no longer ship in the app. Server holds them (see GOOGLE_DRIVE_SETUP.md). |
| 3 | `kivy` and `kivymd` were **unpinned** - any new release can break the build/launch. | Pinned: kivy 2.2.1, kivymd 1.1.1 (the combination the student app used). |
| 4 | `icon.filename = images/icon.png` but only `icon.ico` existed. The spec file was also named `buildozer.spec.txt`. | `icon.png` generated; file is `buildozer.spec`. |
| 5 | Database, `device_identity.txt` and sync files used **relative paths** (current folder). On Android that folder is not reliably writable. | Everything lives in the app's private storage. |
| 6 | `plyer` (voice notes) was used but missing from requirements; `RECORD_AUDIO` was not declared. | Added both. |
| 7 | `reportlab`, 4 Google libraries and `hostpython3` pinning: heavy, unused or fragile. | Removed (smaller APK, fewer build failures). |
| 8 | A stray `@mainthread` above `_stamp` in the chat screen broke message times. | Removed. |
| 9 | `Window.size = ...` calls (several) resize the window - desktop only. | Guarded; skipped on phones. |
| 10 | Photo picker browsed `/storage/emulated/0`, which is empty on Android 11+. | Uses the system picker (no permission needed). |

Also: a crash log is now written to `logs/crash.log` in the app's private folder, so any future crash leaves evidence.
