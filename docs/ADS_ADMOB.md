# Ads: AdSense vs AdMob (important)

**AdSense cannot show ads inside an Android app** - it is for websites. Google's product for apps is **AdMob**
(same Google account; sign up at admob.google.com). I built the ad code for AdMob. Your AdSense account is not used.

## Turn it on
1. admob.google.com -> Apps -> Add app (Android) -> note the **App ID** (`ca-app-pub-xxxx~yyyy`).
2. Create a **Banner** ad unit -> note its ID (`ca-app-pub-xxxx/zzzz`).
3. In `app/main.py`, SETTINGS block, `ADS = {...}`: set `"enabled": True`, your `app_id` and `banner_unit_id`.
4. `buildozer.spec`: replace the test App ID in `android.meta_data` with your real App ID.
5. Rebuild. Keep the Google **test IDs** until everything works. Never click your own live ads (accounts get banned).

## Children
Your users are pupils. The code tags ads as child-directed and G-rated (`"child_directed": True`). Under Google's rules for
child-directed apps, personalised ads are off and revenue will be lower. In Play Console's Data Safety / Families
declarations you must say the app is used by children. Consider showing ads only to teachers/admins:
`"roles": ["teacher", "admin"]` (in `ADS` in app/main.py).

## Honest status
`gia/ads.py` could not be tested on a device here (no Android SDK). It is a thin, defensive wrapper: if anything fails,
the app keeps running without ads. A 50dp strip is reserved at the bottom so the banner never covers the navigation bar.
