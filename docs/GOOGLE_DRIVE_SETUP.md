# Google Drive: how it works now, and how to connect it

**Phones never talk to Google.** Your server keeps the master database and copies a snapshot
to the school's Google Drive every few minutes after a change. If the server's disk is lost,
it restores itself from Drive on start-up (tested). Phones talk only to your server.

Why: the old design put a Google login *inside every APK* (anyone could unzip it and read the
whole school Drive) and copied the entire database file in both directions, so two people
saving at once overwrote each other. Now only changed rows travel.

## One-time setup (about 15 minutes, on a PC)
1. https://console.cloud.google.com -> your existing project -> **APIs & Services -> Library -> Google Drive API -> Enable**.
2. **OAuth consent screen -> Publish app -> "In production".** (The `drive.file` scope needs no Google review.
   If you leave it in *Testing*, the connection dies every 7 days. This was probably why the old sync stopped.)
3. **Credentials -> Create credentials -> OAuth client ID -> Desktop app.** Note the Client ID and Secret.
   **Delete the OLD client** that was inside your old APKs (its secret has been exposed).
4. In your Google Account -> Security -> Third-party access, **remove the old app's access** (this revokes the old `token.json`).
5. On your PC run `pip install google-auth-oauthlib`, then this tiny script (save as get_token.py: `python get_token.py <client_id> <client_secret>`), sign in, press Allow:
```python
import sys
from google_auth_oauthlib.flow import InstalledAppFlow
cid, secret = sys.argv[1:]
flow = InstalledAppFlow.from_client_config({"installed": {"client_id": cid, "client_secret": secret,
    "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token",
    "redirect_uris": ["http://localhost"]}}, scopes=["https://www.googleapis.com/auth/drive.file"])
c = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("GDRIVE_CLIENT_ID=" + cid); print("GDRIVE_CLIENT_SECRET=" + secret); print("GDRIVE_REFRESH_TOKEN=" + c.refresh_token)
```
6. Put the 3 printed lines (`GDRIVE_CLIENT_ID/SECRET/REFRESH_TOKEN`) in the server's environment.
   Optional: `GDRIVE_FOLDER_ID` = the ID of a Drive folder (the part after `/folders/` in its URL).

Check: log in as admin, `POST /api/admin/backup`, then look for `GESEMVILLE INTERNATIONAL ACADEMY.db` in Drive.
`GET /health` shows `drive_last_ok`.

Service accounts are supported (`GDRIVE_AUTH=service_account`) but only work with a Shared Drive (Google Workspace).

## Limits to know
* Drive is the **backup/cloud copy**, not the thing phones query. That is deliberate (speed, privacy, no data loss).
* If your **desktop** school software also edits the Drive file directly, those edits do NOT flow to phones.
  Move the desktop software to the server too, or tell me and I will add a "reload from Drive" admin action.
