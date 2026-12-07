# Making Android accept the app (Play Protect / "unsafe app" warnings)

Nobody can *guarantee* Google will never warn. What I changed removes the genuine reasons an app gets flagged,
and below is what only you can do.

## Done in the code
* Minimal permissions: `INTERNET`, `RECORD_AUDIO` (voice notes). The old storage read/write permissions are gone.
* No bundled Google credentials, tokens, or databases in the APK. No cleartext (http) traffic: the app refuses it.
* Modern `targetSdk` (34), backups off, private storage, pinned library versions.
* No hidden code loading, no obfuscation, no "install other apps" permissions.

## What YOU must do
1. **Sign a release build with your own key** (debug-signed apps are what Play Protect distrusts most):
   `keytool -genkey -v -keystore gesemville.jks -alias gesemville -keyalg RSA -keysize 2048 -validity 10000`
   Back it up safely - lose it and you can never update the app. Then build with
   `P4A_RELEASE_KEYSTORE=... P4A_RELEASE_KEYSTORE_PASSWD=... P4A_RELEASE_KEYALIAS=... P4A_RELEASE_KEYALIAS_PASSWD=... buildozer android release`
2. **Publish through Google Play** (closed testing is enough for a school; 25 USD one-time fee). Apps from Play carry no warning.
   Build an `aab` (`android.release_artifact = aab`). Play requires a recent target API level for new apps - the Play Console
   tells you the current number; raise `android.api` in `buildozer.spec` to match (needs a current python-for-android).
3. If you sideload instead: **register as an Android developer** (Google is rolling out developer verification for sideloaded
   apps - already enforced in some countries in 2026, wider in 2027; check developer.android.com/developer-verification for
   Nigeria's date), and use the same signing key for every release. Tell users: Settings -> Install unknown apps -> allow for the browser/file app.
4. If Play Protect still shows "send for scanning", choose it once; for a clean signed app this usually clears.
5. Complete the Play Console **Data safety** and **Families/children** forms honestly (student data, ads, microphone).
