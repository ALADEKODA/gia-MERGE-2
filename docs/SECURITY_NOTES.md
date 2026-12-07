# Security notes - please read

1. **Your uploaded zips contained a live Google OAuth client secret and refresh token** (`credentials.json`, `token.json`).
   I did not copy them anywhere. Treat them as leaked: delete that OAuth client and revoke access (see GOOGLE_DRIVE_SETUP.md steps 3-4).
2. **Passwords are stored in plain text** in the school database (staff and students; short, e.g. 5-6 characters).
   The old APKs shipped that database, so anyone could read every password. Now the database is never in the APK and
   phones never receive passwords. But plain-text storage on the server remains. The server already accepts the stronger
   `pbkdf2$...` format (`hash_password` in `server/server.py`) so you can migrate later without logging anyone out.
   Do NOT migrate while a desktop program still reads the same database.
3. Logins are rate-limited (8 wrong tries / 15 min), tokens are signed and expire in 30 days.
4. Chat: students can only write to their own conversations; teachers/admins only see their own chats (admins also the shared "OFFICE" inbox).
5. The `.db` file is real student data. Keep it off GitHub/public places.
