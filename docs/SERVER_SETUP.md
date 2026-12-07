# Server setup

The server is a small Python/Flask program: login, role-based sync, chat + voice/picture storage,
Paystack, and the Drive backup. Any host with HTTPS and a **persistent disk** works
(a small VPS, Render with a disk, Railway with a volume, PythonAnywhere paid...).

1. Copy `server/server.py` and `GESEMVILLE INTERNATIONAL ACADEMY.db` to the host (private: the database has student data and passwords - never publish it). Install: `pip install flask requests gunicorn google-api-python-client google-auth`.
2. Set environment variables: `GIA_SECRET` (long random text: `python -c "import secrets;print(secrets.token_urlsafe(48))"`), `GIA_DATA_DIR` (persistent disk), plus the PAYSTACK_/GDRIVE_ ones from the other guides.
3. Run: `pip install -r requirements.txt` then
   `gunicorn -w 1 --threads 8 -b 0.0.0.0:8000 "server:create_app()"`  (ONE worker on purpose).
4. Put HTTPS in front (most hosts do this for you). Open `https://your-server/health` - you should see `{"ok":true,...}`.
5. Put that address in `CLOUD_URL` in the SETTINGS block at the top of `app/main.py`. **It must start with https://** (the app refuses http, except for 127.0.0.1 preview).
6. First start copies the .db file into `GIA_DATA_DIR`. After that the live database is in `GIA_DATA_DIR`.

Backups: Drive (see GOOGLE_DRIVE_SETUP.md). Also back up `GIA_DATA_DIR/media` if you want chat pictures/voice notes kept long-term
(they are deleted after `MEDIA_TTL_DAYS`, default 180; message text is kept forever).

Who sees what: the `Scope` class in `server/server.py` - students only their own records; teachers academic data (finance only for
their own class); admins everything. Passwords are never sent to any phone.
