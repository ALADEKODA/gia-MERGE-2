# Gesemville International Academy – School App

One Android/PC app for **students, teachers and administrators** (the login decides which portal opens) plus the cloud server it syncs with.

```
.
├── app/                    The Android / PC app (this folder is what goes into the APK)
│   ├── main.py             App code (Kivy / KivyMD)
│   ├── design.yaml         All screen designs (Kivy language; ignore IDE "invalid YAML" warnings)
│   ├── images/             Icon, splash screen, placeholder pictures
│   └── requirements.txt    Packages for running the app on a PC
├── server/                 The cloud server (never packed into the APK)
│   ├── server.py           Login, sync, chat, Paystack, Google Drive backup
│   └── requirements.txt
├── docs/                   Setup guides (server, Google Drive, Paystack, ads, signing, security)
├── .github/workflows/      build-apk.yml - builds the APK on GitHub
├── buildozer.spec          Android build settings (source.dir = app)
├── .gitignore / .gitattributes
└── README.md
```

> **Never commit the school database (`*.db`).** It holds real student data and passwords. `.gitignore` already blocks it, along with keys and keystores. Keep this repository **private**.

## Get the Android APK from GitHub (no setup on your PC)

1. Create a **private** repository on GitHub and push this folder to the `main` branch.
2. In the repository go to **Settings → Secrets and variables → Actions → Variables → New repository variable**:
   * `CLOUD_URL` = your server address, e.g. `https://school.example.com` (must be `https://`).
3. Open the **Actions** tab. The **Build Android APK** workflow starts on every push (or press **Run workflow**).
   The first build takes 30–60 minutes; later ones are faster because the Android tools are cached.
4. When it finishes, open the run and download **gesemville-apk-debug** from *Artifacts*. Unzip it and install the `.apk` on the phone
   (Settings → Install unknown apps).

### Signed release APK (recommended for real use – see `docs/PLAY_PROTECT_AND_SIGNING.md`)

Create a keystore once and keep a backup (if you lose it you can never update the app):

```
keytool -genkey -v -keystore gesemville.jks -alias gesemville -keyalg RSA -keysize 2048 -validity 10000
base64 -w0 gesemville.jks        # on Windows PowerShell: [Convert]::ToBase64String([IO.File]::ReadAllBytes("gesemville.jks"))
```

Add these **Secrets** (Settings → Secrets and variables → Actions → Secrets):

| Secret | Value |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | the base64 text from above |
| `ANDROID_KEYSTORE_PASSWORD` | keystore password |
| `ANDROID_KEY_ALIAS` | `gesemville` |
| `ANDROID_KEY_PASSWORD` | key password |

Then either press **Run workflow** and tick *release*, or publish a version tag. A tag build also attaches the APK to a GitHub Release:

```
git tag v1.0.1
git push origin v1.0.1
```

Raise `version = ` in `buildozer.spec` for every release you hand out.

## Run on a PC (preview)

```
pip install -r app/requirements.txt
python server/server.py --preview   # terminal 1: prints test logins, leave it running
python app/main.py                 # terminal 2: the app
```

To test the real school data on your PC, put `GESEMVILLE INTERNATIONAL ACADEMY.db` next to `app/main.py` (it is git-ignored). If the server is not running,
the app then checks logins against that file directly ("local database mode").
Crash details are written to `logs/crash.log` in the app's data folder.

## Server

`pip install -r server/requirements.txt`, then follow `docs/SERVER_SETUP.md`. Secrets (Paystack, Google Drive) are **environment variables on the server**, never in the repository.
