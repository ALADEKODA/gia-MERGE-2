"""Gesemville International Academy - ONE app for students, teachers and administrators.

Files:  app/main.py (this)  +  app/design.yaml (all screens)  +  server/server.py (cloud)   [+ app/images/ folder]

Start-up order matters on Android, so this file is deliberately defensive:
  1. crash logging is switched on BEFORE anything heavy is imported
  2. the login screen appears immediately (no network, no database work before it)
  3. only after a successful login is the right portal built:
         student -> student interface     teacher -> teacher interface     admin -> admin interface
"""
import os
import sys

# ============================================================================ SETTINGS - edit here
CLOUD_URL = "http://127.0.0.1:8000"     # PC preview (python server.py --preview).
#                                         For the real app use your server's address: https://...
SCHOOL_NAME = "Gesemville International Academy"
SYNC_SECONDS = 10
LOCAL_DB_FILE = "GESEMVILLE INTERNATIONAL ACADEMY.db"   # if this file is next to main.py, logins are ALSO checked against it
#                                         (PC use; the Android build leaves *.db out). "" turns this off.
ADS = {
    "enabled": False,                    # AdMob (NOT AdSense). See docs/ADS_ADMOB.md
    "use_test_ads": True,
    "roles": ["student", "teacher", "admin"],
    "child_directed": True,
    "app_id": "ca-app-pub-3940256099942544~3347511713",          # Google TEST ids until you go live
    "banner_unit_id": "ca-app-pub-3940256099942544/6300978111",
}
# ================================================================================================

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
try:
    os.chdir(HERE)                      # KV files refer to images/... relative to the app folder
except OSError:
    pass


# ============================================================================
# crash log
# ============================================================================
import threading
import time
import traceback
"""Write any crash to a file the user can send us, instead of the app vanishing silently."""
import os
import sys
import threading
import time
import traceback

_path = None


def crash_install(directory):
    global _path
    os.makedirs(directory, exist_ok=True)
    _path = os.path.join(directory, "crash.log")

    def hook(exc_type, exc, tb):
        crash_write("".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)

    def thread_hook(args):
        crash_write("".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))

    sys.excepthook = hook
    threading.excepthook = thread_hook


def crash_write(text):
    if not _path:
        return
    try:
        with open(_path, "a", encoding="utf-8") as fh:
            fh.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n{text}")
        if os.path.getsize(_path) > 200_000:
            with open(_path, "rb") as fh:
                tail = fh.read()[-100_000:]
            with open(_path, "wb") as fh:
                fh.write(tail)
    except OSError:
        pass


def crash_last(max_chars=1500):
    if _path and os.path.exists(_path):
        try:
            with open(_path, encoding="utf-8", errors="replace") as fh:
                return fh.read()[-max_chars:]
        except OSError:
            pass
    return ""

crash_install(os.path.join(os.environ.get("ANDROID_PRIVATE", HERE), "logs"))


# ============================================================================
# imports
# ============================================================================
import hashlib
import json
import sqlite3
import threading

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.resources import resource_add_path
from kivy.uix.screenmanager import ScreenManager
from kivy.utils import platform
from kivymd.app import MDApp
from kivymd.uix.button import MDFlatButton
from kivymd.uix.dialog import MDDialog
from kivymd.uix.screen import MDScreen

resource_add_path(HERE)
import re
import socket

def load_config():
    """Settings block at the top of this file; the GIA_CLOUD_URL environment variable overrides it."""
    return {"cloud_url": os.environ.get("GIA_CLOUD_URL", CLOUD_URL).rstrip("/"),
            "school_name": SCHOOL_NAME, "sync_seconds": SYNC_SECONDS, "ads": dict(ADS),
            "local_db": LOCAL_DB_FILE}

_DESIGN_PARTS = None


def load_design(section):
    """Load one part of design.yaml (login / teacher / student) into Kivy."""
    global _DESIGN_PARTS
    if _DESIGN_PARTS is None:
        with open(os.path.join(HERE, "design.yaml"), encoding="utf-8") as fh:
            pieces = re.split(r"^#@@SECTION (\w+)[ \t]*$", fh.read(), flags=re.M)
        _DESIGN_PARTS = {pieces[i]: pieces[i + 1] for i in range(1, len(pieces), 2)}
    Builder.load_string(_DESIGN_PARTS[section], filename=f"design.yaml[{section}]")


# ============================================================================
# tablespec
# ============================================================================
from collections import OrderedDict

# table name -> columns that identify one row
KEYS = OrderedDict([
    # people
    ("students",              ("id",)),
    ("staff",                 ("id",)),
    ("staff_auth_ledger",     ("username",)),
    # school structure
    ("sessions",              ("session_name",)),
    ("classes",               ("class_name",)),
    ("subjects",              ("subject_name",)),
    ("class_subjects",        ("class_name", "subject_name")),
    ("teacher_assignments",   ("teacher_id", "class_name", "subject_name")),
    ("session_enrollments",   ("student_id", "session")),
    # academics
    ("student_scores",        ("student_id", "subject", "term", "session")),
    ("attendance",            ("user_id", "date", "role")),
    # money
    ("fees",                  ("student_id", "session_name", "term")),
    ("student_term_bills",    ("student_id", "term", "session")),
    ("student_fees",          ("student_id", "term", "session")),
    ("payment_history",       ("student_id", "amount_paid", "payment_desc", "payment_date")),
    ("tuition_books_fees",    ("class_name", "term", "session")),
    ("scholarship_students",  ("student_id", "session")),
    ("term_pta_summaries",    ("session_name", "term")),
    ("budget",                ("global_id",)),
    ("petty_cashbook",        ("global_id",)),
    ("inventory_records",     ("student_id", "session")),
    ("inventory_stock_config", ("category",)),
    ("inventory_audit_log",   ("timestamp", "action_type", "details")),
    ("sync_audit_ledger",     ("student_id", "field_altered", "previous_value",
                               "current_value", "timestamp")),
    # communication
    ("announcements",         ("global_id",)),
    ("messages",              ("global_id",)),
    ("portal_notifications",  ("student_id", "title", "created_at")),
    # misc
    ("pictures",              ("entity_type", "entity_id", "name")),
    ("school_settings",       ("setting_key",)),
    ("portal_paystack_payments", ("reference",)),
])

# Binary columns travel as base64 text.
BLOBS = {"pictures": ("image_blob",)}

# Tables that exist only on a phone and are never synchronised.
LOCAL_ONLY = ("current_app_state", "schema_migrations", "system_settings")

# Flag columns the old apps used; the app sets them to 1 after a successful push.
FLAG_COLUMNS = ("sync", "synced")

# Columns that must never be sent to a phone (passwords etc.). The server also
# refuses to overwrite a stored password with an empty value.
SECRET_COLUMNS = {
    "students": ("password",),
    "staff": ("password",),
    "staff_auth_ledger": ("password_hash",),
}

# Server-computed, read-only table delivered to students (class average).
VIRTUAL_TABLES = ("portal_class_stats",)


def key_columns(table):
    return KEYS[table]


def is_synced_table(table):
    return table in KEYS


# ============================================================================
# cloud client
# ============================================================================
import json
import ssl
import urllib.error
import urllib.request

try:                                   # certifi gives Android a reliable CA list
    import certifi
    _CTX = ssl.create_default_context(cafile=certifi.where())
except Exception:                      # pragma: no cover
    _CTX = ssl.create_default_context()


class CloudError(Exception):
    def __init__(self, message, status=0, offline=False):
        super().__init__(message)
        self.status = status
        self.offline = offline


class UrllibTransport:
    def __init__(self, base_url, timeout=25):
        local = base_url.lower().startswith(("http://127.0.0.1", "http://localhost"))
        if base_url and not local and not base_url.lower().startswith("https://"):
            raise CloudError("The school server address must start with https://")   # http only for PC preview
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def request(self, method, path, headers=None, body=None):
        req = urllib.request.Request(self.base + path, data=body, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=_CTX) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            raise CloudError("No connection to the school server.", offline=True) from e


class CloudClient:
    def __init__(self, base_url="", transport=None):
        if not base_url and transport is None:
            self.transport = None
        else:
            self.transport = transport or UrllibTransport(base_url)
        self.token = ""

    @property
    def configured(self):
        return self.transport is not None

    def _call(self, method, path, payload=None, raw=None, auth=True, want_bytes=False, content_type=None):
        if not self.transport:
            raise CloudError("The school server address is not set.", offline=True)
        headers = {}
        if auth and self.token:
            headers["Authorization"] = "Bearer " + self.token
        body = raw
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif content_type:
            headers["Content-Type"] = content_type
        status, data = self.transport.request(method, path, headers, body)
        if want_bytes and status == 200:
            return data
        try:
            obj = json.loads(data.decode("utf-8")) if data else {}
        except ValueError:
            obj = {}
        if status in (200,) and obj.get("ok", True) is not False:
            return obj
        if obj.get("ambiguous"):
            return obj
        raise CloudError(obj.get("message") or f"Server error ({status}).", status)

    # ---- account
    def login(self, identifier, password, role=None):
        body = {"identifier": identifier, "password": password}
        if role:
            body["role"] = role
        obj = self._call("POST", "/api/login", body, auth=False)
        if obj.get("ok"):
            self.token = obj["token"]
        return obj

    def change_password(self, old, new):
        return self._call("POST", "/api/password", {"old": old, "new": new})

    # ---- sync
    def schema(self):
        return self._call("GET", "/api/sync/schema")

    def pull(self, since, epoch):
        q = f"/api/sync/pull?since={int(since)}"
        if epoch:
            q += f"&epoch={epoch}"
        return self._call("GET", q)

    def push(self, changes):
        return self._call("POST", "/api/sync/push", {"changes": changes})

    # ---- media
    def put_media(self, name, data):
        return self._call("PUT", f"/api/media/{name}", raw=data, content_type="application/octet-stream")

    def get_media(self, name):
        return self._call("GET", f"/api/media/{name}", want_bytes=True)

    def ack_media(self, name):
        return self._call("POST", f"/api/media/{name}/ack", payload={})

    # ---- payments
    def pay_initialize(self, amount, description):
        return self._call("POST", "/api/pay/initialize", {"amount": amount, "description": description})

    def pay_verify(self, reference):
        return self._call("GET", f"/api/pay/verify/{reference}")

    def admin_status(self):
        return self._call("GET", "/api/admin/status")

    def admin_backup(self):
        return self._call("POST", "/api/admin/backup", {})


# ============================================================================
# sync engine
# ============================================================================
import base64
import os
import re
import sqlite3
import threading


MAX_KEY = 5
BATCH = 200
MEDIA_KINDS = ("image", "voice")


def connect(path):
    conn = sqlite3.connect(path, timeout=20, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=20000")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    return conn


def _q(name):
    return '"' + name.replace('"', '""') + '"'


class LocalSync:
    """One instance per logged-in user. Owns its OWN sqlite connection (safe next to the UI's)."""

    def __init__(self, db_path, cloud, my_sender, media_dir):
        self.db_path = db_path
        self.cloud = cloud
        self.my_sender = my_sender          # 'staff' or 'student' - which side of a chat I am
        self.media_dir = media_dir
        self.conn = connect(db_path)
        self.lock = threading.RLock()
        self.rejected = []                  # (table, message) the server refused - for diagnostics
        self.last_error = ""
        self._index = {}
        os.makedirs(media_dir, exist_ok=True)
        self._infra()

    # ------------------------------------------------------------------ set-up
    def _infra(self):
        c = self.conn
        c.executescript("""
            CREATE TABLE IF NOT EXISTS _gia_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT, tbl TEXT NOT NULL, op TEXT NOT NULL,
                rid INTEGER, k0 TEXT, k1 TEXT, k2 TEXT, k3 TEXT, k4 TEXT);
            CREATE TABLE IF NOT EXISTS _gia_state (k TEXT PRIMARY KEY, v TEXT);
            INSERT OR IGNORE INTO _gia_state(k,v) VALUES ('applying','0');
            UPDATE _gia_state SET v='0' WHERE k='applying';
            CREATE TABLE IF NOT EXISTS portal_class_stats (
                class_name TEXT, session TEXT, term TEXT, avg_total REAL);
        """)
        c.commit()

    def quiet(self):
        """`with sync.quiet():` - writes made by ANY connection inside are not queued for upload
        (used while the app repairs/creates its own tables, so that housekeeping isn't pushed)."""
        import contextlib

        @contextlib.contextmanager
        def cm():
            self.set_state("applying", 1)
            self.conn.commit()
            try:
                yield
            finally:
                self.set_state("applying", 0)
                self.conn.commit()
        return cm()

    def state(self, k, default=None):
        r = self.conn.execute("SELECT v FROM _gia_state WHERE k=?", (k,)).fetchone()
        return r[0] if r else default

    def set_state(self, k, v):
        self.conn.execute("INSERT OR REPLACE INTO _gia_state(k,v) VALUES (?,?)", (k, str(v)))

    def local_tables(self):
        return {r[0] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}

    def columns(self, tbl):
        return [r[1] for r in self.conn.execute(f"PRAGMA table_info({_q(tbl)})")]

    def create_schema(self, tables):
        """tables: {name: CREATE TABLE sql} from the server. Missing columns are added too."""
        have = self.local_tables()
        for name, sql in tables.items():
            if name not in KEYS or not sql:
                continue
            if name not in have:
                sql2 = re.sub(r"^\s*CREATE\s+TABLE\s+", "CREATE TABLE IF NOT EXISTS ", sql, count=1, flags=re.I)
                self.conn.execute(sql2)
            else:
                self._add_missing_columns(name, sql)
        self.conn.commit()
        self.install_triggers()

    def _add_missing_columns(self, name, sql):
        mem = sqlite3.connect(":memory:")
        try:
            mem.execute(sql)
            want = [(r[1], r[2] or "", r[4]) for r in mem.execute(f"PRAGMA table_info({_q(name)})")]
        finally:
            mem.close()
        have = set(self.columns(name))
        for col, typ, default in want:
            if col not in have:
                ddl = f"ALTER TABLE {_q(name)} ADD COLUMN {_q(col)} {typ}"
                if default is not None:
                    ddl += f" DEFAULT {default}"
                try:
                    self.conn.execute(ddl)
                except sqlite3.Error:
                    pass

    def install_triggers(self):
        """Idempotent. Call again after the apps create/alter their own tables."""
        have = self.local_tables()
        for tbl, kc in KEYS.items():
            if tbl not in have or len(kc) > MAX_KEY:
                continue
            cols = set(self.columns(tbl))
            if not set(kc) <= cols:
                continue
            gate = "WHEN (SELECT v FROM _gia_state WHERE k='applying')='0'"
            names = ",".join(f"k{i}" for i in range(len(kc)))

            def vals(ref):
                return ",".join(f"CAST({ref}.{_q(c)} AS TEXT)" for c in kc)
            changed = " OR ".join(f"OLD.{_q(c)} IS NOT NEW.{_q(c)}" for c in kc)
            t = re.sub(r"\W", "_", tbl)
            self.conn.executescript(f"""
                CREATE TRIGGER IF NOT EXISTS _gia_i_{t} AFTER INSERT ON {_q(tbl)} {gate}
                BEGIN INSERT INTO _gia_outbox(tbl,op,rid,{names}) VALUES ('{tbl}','put',NEW.rowid,{vals('NEW')}); END;
                CREATE TRIGGER IF NOT EXISTS _gia_u_{t} AFTER UPDATE ON {_q(tbl)} {gate}
                BEGIN INSERT INTO _gia_outbox(tbl,op,rid,{names}) VALUES ('{tbl}','put',NEW.rowid,{vals('NEW')}); END;
                CREATE TRIGGER IF NOT EXISTS _gia_k_{t} AFTER UPDATE ON {_q(tbl)}
                WHEN (SELECT v FROM _gia_state WHERE k='applying')='0' AND ({changed})
                BEGIN INSERT INTO _gia_outbox(tbl,op,rid,{names}) VALUES ('{tbl}','del',NULL,{vals('OLD')}); END;
                CREATE TRIGGER IF NOT EXISTS _gia_d_{t} AFTER DELETE ON {_q(tbl)} {gate}
                BEGIN INSERT INTO _gia_outbox(tbl,op,rid,{names}) VALUES ('{tbl}','del',NULL,{vals('OLD')}); END;
            """)
        self.conn.commit()

    # --------------------------------------------------------------- row helpers
    def _find_rowid(self, tbl, keytext, rid=None):
        """rowid of the newest row whose key matches (compared as text, type-proof)."""
        kc = KEYS[tbl]
        if rid is not None:
            r = self.conn.execute(f"SELECT * FROM {_q(tbl)} WHERE rowid=?", (rid,)).fetchone()
            if r is not None and all((None if r[c] is None else str(r[c])) == keytext[i]
                                     for i, c in enumerate(kc)):
                return rid
        where = " AND ".join(f"CAST({_q(c)} AS TEXT) IS ?" for c in kc)
        r = self.conn.execute(f"SELECT rowid FROM {_q(tbl)} WHERE {where} ORDER BY rowid DESC LIMIT 1",
                              list(keytext)).fetchone()
        return r[0] if r else None

    def _row_json(self, tbl, rowid):
        r = self.conn.execute(f"SELECT * FROM {_q(tbl)} WHERE rowid=?", (rowid,)).fetchone()
        if r is None:
            return None
        d = {k: r[k] for k in r.keys() if k != "id" or "id" in KEYS[tbl]}
        for c in BLOBS.get(tbl, ()):
            if d.get(c) is not None:
                d[c] = base64.b64encode(bytes(d[c])).decode("ascii")
        return d

    def _set_flags(self, tbl, rowid):
        flags = [f for f in FLAG_COLUMNS if f in self.columns(tbl)]
        if flags:
            self.set_state("applying", 1)
            try:
                self.conn.execute(f"UPDATE {_q(tbl)} SET {', '.join(_q(f) + '=1' for f in flags)} WHERE rowid=?", (rowid,))
            finally:
                self.set_state("applying", 0)

    # ----------------------------------------------------------------------- push
    def pending(self):
        return self.conn.execute("SELECT COUNT(*) FROM _gia_outbox").fetchone()[0]

    def media_path(self, name):
        return os.path.join(self.media_dir, os.path.basename(name or ""))

    def push(self):
        """Send everything queued. Returns number of rows accepted. Raises CloudError if offline."""
        sent = 0
        while True:
            rows = self.conn.execute(
                "SELECT MAX(id) AS maxid, tbl, op, rid, k0,k1,k2,k3,k4 FROM _gia_outbox "
                "GROUP BY tbl, op, k0, k1, k2, k3, k4 ORDER BY MIN(id) LIMIT ?", (BATCH,)).fetchall()
            if not rows:
                return sent
            changes, meta, skipped = [], [], 0
            for r in rows:
                tbl, kc = r["tbl"], KEYS.get(r["tbl"])
                if kc is None or tbl not in self.local_tables():
                    self._drop(r)
                    continue
                keytext = [r[f"k{i}"] for i in range(len(kc))]
                if r["op"] == "del":
                    # a re-created row with the same key wins over the delete
                    if self._find_rowid(tbl, keytext) is not None:
                        self._drop(r)
                        continue
                    changes.append({"t": tbl, "op": "del", "key": dict(zip(kc, keytext))})
                    meta.append((r, None))
                    continue
                rowid = self._find_rowid(tbl, keytext, r["rid"])
                if rowid is None:
                    self._drop(r)
                    continue
                row = self._row_json(tbl, rowid)
                if tbl == "messages" and not self._upload_media_for(row):
                    skipped += 1
                    continue
                changes.append({"t": tbl, "op": "put", "row": row})
                meta.append((r, rowid))
            if not changes:
                if skipped:
                    raise CloudError("Waiting to upload media.", offline=True)
                continue
            resp = self.cloud.push(changes)
            for (r, rowid), res in zip(meta, resp["results"]):
                if res["status"] != "ok":
                    self.rejected.append((r["tbl"], res.get("message", "")))
                    del self.rejected[:-50]
                elif rowid is not None:
                    self._set_flags(r["tbl"], rowid)
                    sent += 1
                self._drop(r)
            self.conn.commit()
            if skipped:
                raise CloudError("Waiting to upload media.", offline=True)

    def _drop(self, r):
        keys = [r[f"k{i}"] for i in range(5)]
        conds = " AND ".join(f"k{i} IS ?" for i in range(5))
        self.conn.execute(f"DELETE FROM _gia_outbox WHERE tbl=? AND op=? AND {conds} AND id<=?",
                          [r["tbl"], r["op"]] + keys + [r["maxid"]])

    def _upload_media_for(self, row):
        """Upload a queued picture/voice note; returns False if it must wait (offline)."""
        if row.get("kind") not in MEDIA_KINDS or row.get("sender") != self.my_sender:
            return True
        if row.get("media_status") not in ("queued", "failed", "", None):
            return True
        path = self.media_path(row.get("media_name"))
        if not os.path.exists(path):
            self._set_media_status(row["global_id"], "failed")
            return True
        with open(path, "rb") as fh:
            data = fh.read()
        try:
            self.cloud.put_media(os.path.basename(path), data)
        except CloudError as e:
            if e.offline:
                return False
            self._set_media_status(row["global_id"], "failed")
            return True
        row["media_status"] = "sent"
        self._set_media_status(row["global_id"], "sent", quiet=True)
        return True

    def _set_media_status(self, gid, status, quiet=False):
        if quiet:
            self.set_state("applying", 1)
        try:
            self.conn.execute("UPDATE messages SET media_status=? WHERE global_id=?", (status, gid))
        finally:
            if quiet:
                self.set_state("applying", 0)
        self.conn.commit()

    # ----------------------------------------------------------------------- pull
    def _key_index(self, tbl):
        if tbl not in self._index:
            kc = KEYS[tbl]
            idx = {}
            sel = ",".join(f"CAST({_q(c)} AS TEXT)" for c in kc)
            for r in self.conn.execute(f"SELECT rowid, {sel} FROM {_q(tbl)} ORDER BY rowid"):
                idx[tuple(r[1:])] = r[0]
            self._index[tbl] = idx
        return self._index[tbl]

    def _dirty(self, tbl, keytext):
        kc = KEYS[tbl]
        conds = " AND ".join(f"k{i} IS ?" for i in range(len(kc)))
        return self.conn.execute(f"SELECT 1 FROM _gia_outbox WHERE tbl=? AND {conds} LIMIT 1",
                                 [tbl] + list(keytext)).fetchone() is not None

    @staticmethod
    def _text(v):
        return None if v is None else str(v)

    def _apply(self, ch):
        tbl = ch["t"]
        if tbl not in KEYS or tbl not in self.local_tables():
            return
        kc = KEYS[tbl]
        idx = self._key_index(tbl)
        keytext = tuple(self._text(ch["key"].get(c)) for c in kc)
        if self._dirty(tbl, keytext):
            return                                   # my own newer edit is waiting to be pushed
        if ch["op"] == "del":
            where = " AND ".join(f"CAST({_q(c)} AS TEXT) IS ?" for c in kc)
            self.conn.execute(f"DELETE FROM {_q(tbl)} WHERE {where}", list(keytext))
            idx.pop(keytext, None)
            return
        row = dict(ch["row"])
        local_cols = set(self.columns(tbl))
        data = {}
        for c, v in row.items():
            if c not in local_cols or (c == "id" and "id" not in kc):
                continue
            if c in BLOBS.get(tbl, ()) and isinstance(v, dict) and "$b64" in v:
                v = base64.b64decode(v["$b64"])
            data[c] = v
        for f in FLAG_COLUMNS:
            if f in local_cols:
                data[f] = 1
        rowid = idx.get(keytext)
        secrets = SECRET_COLUMNS.get(tbl, ())
        if rowid is None:
            names = ",".join(_q(c) for c in data)
            cur = self.conn.execute(f"INSERT INTO {_q(tbl)} ({names}) VALUES ({','.join('?' * len(data))})",
                                    list(data.values()))
            idx[keytext] = cur.lastrowid
        else:
            upd = {c: v for c, v in data.items() if c not in secrets}   # never blank a local value we typed
            if upd:
                sets = ",".join(f"{_q(c)}=?" for c in upd)
                self.conn.execute(f"UPDATE {_q(tbl)} SET {sets} WHERE rowid=?", list(upd.values()) + [rowid])

    def wipe(self):
        self.set_state("applying", 1)
        try:
            for tbl in KEYS:
                if tbl in self.local_tables():
                    self.conn.execute(f"DELETE FROM {_q(tbl)}")
            self.conn.execute("DELETE FROM _gia_outbox")
            self.set_state("rev", 0)
        finally:
            self.set_state("applying", 0)
        self.conn.commit()
        self._index.clear()

    def pull(self):
        """Download and apply server changes. Returns number of rows applied."""
        applied, guard = 0, 0
        self._index.clear()          # the UI writes rows between rounds, so never trust an old index
        while guard < 500:
            guard += 1
            since = int(self.state("rev", 0))
            d = self.cloud.pull(since, self.state("epoch") if since else None)
            if d.get("reset"):
                self.push()
                self.wipe()
                self.set_state("epoch", d["epoch"])
                self.conn.commit()
                continue
            if since == 0 or not self.state("epoch"):
                self.set_state("epoch", d["epoch"])
            self._index.clear()
            self.set_state("applying", 1)
            try:
                for ch in d["changes"]:
                    self._apply(ch)
                    applied += 1
                if "class_stats" in d:
                    self.conn.execute("DELETE FROM portal_class_stats")
                    self.conn.executemany(
                        "INSERT INTO portal_class_stats(class_name,session,term,avg_total) VALUES (?,?,?,?)",
                        [(s["class_name"], s["session"], s["term"], s["avg_total"]) for s in d["class_stats"]])
                self.set_state("rev", d["rev"])
            finally:
                self.set_state("applying", 0)
            self.conn.commit()
            if not d.get("more"):
                break
        return applied

    # ---------------------------------------------------------------- incoming media
    def fetch_media(self, limit=10):
        """Download pictures/voice notes sent TO me that are not on this phone yet."""
        other = "student" if self.my_sender == "staff" else "staff"
        rows = self.conn.execute(
            "SELECT DISTINCT media_name FROM messages WHERE kind IN ('image','voice') "
            "AND sender=? AND COALESCE(media_name,'')<>'' ORDER BY id DESC LIMIT 200", (other,)).fetchall()
        got = 0
        for r in rows:
            name = r[0]
            if os.path.exists(self.media_path(name)):
                continue
            if got >= limit:
                break
            try:
                data = self.cloud.get_media(name)
            except CloudError as e:
                if e.offline:
                    raise
                continue                                    # expired or not for me
            with open(self.media_path(name), "wb") as fh:
                fh.write(data)
            try:
                self.cloud.ack_media(name)
            except CloudError:
                pass
            got += 1
        return got

    # ---------------------------------------------------------------------- round
    def run_round(self):
        """One full cycle. Never raises. Returns a small status dict."""
        with self.lock:
            out = {"online": True, "pushed": 0, "pulled": 0, "error": ""}
            try:
                if not self.state("epoch"):
                    self.create_schema(self.cloud.schema()["tables"])
                out["pushed"] = self.push()
                out["pulled"] = self.pull()
                self.fetch_media()
                self.last_error = ""
            except CloudError as e:
                out["online"] = not e.offline
                out["status"] = e.status
                out["error"] = self.last_error = str(e)
            except sqlite3.OperationalError as e:           # UI is writing; try again next round
                out["error"] = self.last_error = f"database busy: {e}"
            return out

    def close(self):
        try:
            self.conn.close()
        except sqlite3.Error:
            pass


# ============================================================================
# offline login cache
# ============================================================================
import hashlib
import hmac
import json
import os
import secrets


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 120_000).hex()


class SessionStore:
    def __init__(self, directory):
        self.path = os.path.join(directory, "gia_session.json")

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def remember(self, identifier, password, user):
        data = self._load()
        salt = secrets.token_hex(16)
        data[identifier.strip().lower()] = {"salt": salt, "dk": _hash(password, salt), "user": user}
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def verify(self, identifier, password):
        """-> user dict if this phone has seen this exact login before, else None."""
        rec = self._load().get(identifier.strip().lower())
        if not rec:
            return None
        if hmac.compare_digest(_hash(password, rec["salt"]), rec["dk"]):
            return rec["user"]
        return None

    def forget(self, identifier):
        data = self._load()
        if data.pop(identifier.strip().lower(), None) is not None:
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)


# ============================================================================
# local database login
# ============================================================================
import hashlib
import hmac
import os
import re
import shutil
import sqlite3
from pathlib import Path

_LOCAL_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _g(row, key, default=""):
    return row[key] if key in row.keys() and row[key] is not None else default


def local_verify_password(stored, supplied):
    stored = "" if stored is None else str(stored)
    supplied = (supplied or "").strip()
    if not stored or not supplied:
        return False
    if stored.startswith("pbkdf2$"):
        try:
            _, it, salt, dk = stored.split("$")
            return hmac.compare_digest(
                hashlib.pbkdf2_hmac("sha256", supplied.encode(), salt.encode(), int(it)).hex(), dk)
        except ValueError:
            return False
    if hmac.compare_digest(stored.encode(), supplied.encode()):
        return True
    return bool(_LOCAL_SHA256.match(stored.lower())) and hmac.compare_digest(
        stored.lower(), hashlib.sha256(supplied.encode()).hexdigest())


def _open_readonly(path):
    conn = sqlite3.connect(Path(os.path.abspath(path)).as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _table(conn, name):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def local_find_accounts(db_path, identifier, password):
    """Same rules as the server: admin ledger, staff (e-mail or ID), students (ID)."""
    ident, password = (identifier or "").strip(), (password or "").strip()
    if not ident or not password or not db_path or not os.path.exists(db_path):
        return []
    conn = _open_readonly(db_path)
    found = []
    try:
        if _table(conn, "staff_auth_ledger"):
            for r in conn.execute("SELECT * FROM staff_auth_ledger WHERE UPPER(username)=UPPER(?)", (ident,)):
                if local_verify_password(_g(r, "password_hash"), password):
                    found.append({"role": "admin", "uid": f"L{r['id']}", "name": r["username"],
                                  "chat_key": f"admin:{r['id']}", "cls": "",
                                  "srole": _g(r, "clearance_level") or "ADMIN", "source": "ledger", "subjects": "[]"})
        if _table(conn, "staff"):
            for r in conn.execute("SELECT * FROM staff WHERE UPPER(COALESCE(email,''))=UPPER(?) OR UPPER(id)=UPPER(?)",
                                  (ident, ident)):
                if local_verify_password(_g(r, "password"), password):
                    role = "admin" if "ADMIN" in str(_g(r, "role")).upper() else "teacher"
                    found.append({"role": role, "uid": str(r["id"]), "name": _g(r, "name") or "User",
                                  "chat_key": f"staff:{r['id']}", "cls": _g(r, "class_assigned"),
                                  "srole": _g(r, "role") or "STAFF", "source": "staff",
                                  "subjects": _g(r, "subjects_assigned") or "[]"})
        if _table(conn, "students"):
            for r in conn.execute("SELECT * FROM students WHERE UPPER(id)=UPPER(?)", (ident,)):
                if local_verify_password(_g(r, "password"), password):
                    found.append({"role": "student", "uid": str(r["id"]), "name": _g(r, "name"),
                                  "chat_key": "", "cls": _g(r, "class_name"), "srole": "STUDENT",
                                  "source": "student", "subjects": "[]"})
    finally:
        conn.close()
    for a in found:
        a["id"] = a["uid"]
    return found


def local_working_copy(src, dest_path):
    """Private copy the app may freely change; made once, never overwritten."""
    if not os.path.exists(dest_path):
        shutil.copyfile(src, dest_path)
    return dest_path


# ============================================================================
# browser opener
# ============================================================================
import traceback
from urllib.parse import urlparse

ALLOWED_HOSTS = ("paystack.com", "paystack.co")     # checkout pages only; add your own domain if needed


def is_safe_url(url, extra_hosts=()):
    try:
        p = urlparse(url)
    except ValueError:
        return False
    host = (p.hostname or "").lower()
    ok = tuple(ALLOWED_HOSTS) + tuple(extra_hosts)
    return p.scheme == "https" and any(host == h or host.endswith("." + h) for h in ok)


def open_url(url, extra_hosts=()):
    """True if a browser was launched. Refuses anything that is not an https Paystack link."""
    if not is_safe_url(url, extra_hosts):
        return False
    try:
        from kivy.utils import platform
    except Exception:                                   # unit tests / no Kivy
        platform = "other"
    if platform == "android":
        try:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
            intent.addCategory(Intent.CATEGORY_BROWSABLE)
            activity.startActivity(intent)
            return True
        except Exception:
            traceback.print_exc()
            return False
    import webbrowser
    return webbrowser.open(url)


# ============================================================================
# AdMob ads
# ============================================================================
import traceback


class AdBanner:
    BANNER_HEIGHT_DP = 50

    def __init__(self, ads_cfg):
        self.cfg = ads_cfg or {}
        self._view = None
        self._ready = False

    # ---- public API -----------------------------------------------------
    def wanted_for(self, role):
        return bool(self.cfg.get("enabled")) and role in self.cfg.get("roles", [])

    def show(self, role):
        """Returns True if a banner strip is being shown (so the app should leave room for it)."""
        if not self.wanted_for(role):
            self.hide()
            return False
        try:
            from kivy.utils import platform
            if platform != "android":
                return False
            self._show_android()
            return True
        except Exception:
            traceback.print_exc()
            return False

    def hide(self):
        if self._view is None:
            return
        try:
            self._set_visibility(False)
        except Exception:
            traceback.print_exc()

    # ---- android --------------------------------------------------------
    def _show_android(self):
        from android.runnable import run_on_ui_thread
        from jnius import autoclass

        @run_on_ui_thread
        def go():
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            if not self._ready:
                MobileAds = autoclass("com.google.android.gms.ads.MobileAds")
                RC = autoclass("com.google.android.gms.ads.RequestConfiguration")
                rcb = RC.Builder()
                if self.cfg.get("child_directed", True):
                    rcb.setTagForChildDirectedTreatment(RC.TAG_FOR_CHILD_DIRECTED_TREATMENT_TRUE)
                    rcb.setTagForUnderAgeOfConsent(RC.TAG_FOR_UNDER_AGE_OF_CONSENT_TRUE)
                    rcb.setMaxAdContentRating(RC.MAX_AD_CONTENT_RATING_G)
                MobileAds.setRequestConfiguration(rcb.build())
                MobileAds.initialize(activity)
                AdView = autoclass("com.google.android.gms.ads.AdView")
                AdSize = autoclass("com.google.android.gms.ads.AdSize")
                Gravity = autoclass("android.view.Gravity")
                LP = autoclass("android.widget.FrameLayout$LayoutParams")
                view = AdView(activity)
                view.setAdSize(AdSize.BANNER)
                view.setAdUnitId(self.cfg["banner_unit_id"])
                params = LP(LP.MATCH_PARENT, LP.WRAP_CONTENT, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL)
                activity.addContentView(view, params)
                AdRequest = autoclass("com.google.android.gms.ads.AdRequest")
                view.loadAd(AdRequest.Builder().build())
                self._view, self._ready = view, True
            else:
                self._view.setVisibility(0)          # View.VISIBLE
        go()

    def _set_visibility(self, visible):
        from android.runnable import run_on_ui_thread

        @run_on_ui_thread
        def go():
            self._view.setVisibility(0 if visible else 8)    # VISIBLE / GONE
        go()


# ============================================================================
# TEACHER / ADMIN portal
# ============================================================================
import os
import sys
import time
import json
import random
import uuid
import re
import io
import socket
import sqlite3
import shutil
import threading
import tempfile
import subprocess
from datetime import datetime, timezone, date
from kivymd.toast import toast
from kivymd.uix.bottomnavigation import MDBottomNavigationItem
# -----------------------------------------------------------------------------
# 1. KIVY CONFIGURATION (MUST BE BEFORE ANY OTHER KIVY/KIVYMD UI IMPORTS)
# -----------------------------------------------------------------------------
from kivy.config import Config

# -----------------------------------------------------------------------------
# 2. KIVY & KIVYMD IMPORTS
# -----------------------------------------------------------------------------
from kivy.core.window import Window

from kivy.clock import Clock, mainthread
from kivy.factory import Factory
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.properties import StringProperty, ListProperty, NumericProperty, BooleanProperty,DictProperty
from kivy.uix.spinner import Spinner
from kivy.uix.image import Image
from kivy.core.text import Label as CoreLabel
from kivy.core.audio import SoundLoader
from kivy.utils import platform
from collections import OrderedDict
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import ScreenManager
from kivy.uix.recycleview import RecycleView
from kivy.uix.recycleboxlayout import RecycleBoxLayout
from kivy.uix.recycleview.views import RecycleDataViewBehavior
import requests
import webbrowser

import kivymd
import kivymd.icon_definitions
from kivymd.app import MDApp
from kivymd.icon_definitions import md_icons
from kivymd.uix.screen import MDScreen
from kivymd.uix.card import MDCard
from kivymd.uix.dialog import MDDialog
from kivymd.uix.label import MDLabel
from kivymd.uix.textfield import MDTextField
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.gridlayout import MDGridLayout
from kivymd.uix.selectioncontrol import MDCheckbox
from kivymd.uix.snackbar import MDSnackbar
from kivymd.uix.pickers import MDDatePicker, MDTimePicker
from kivymd.uix.button import (
    MDFlatButton,
    MDFillRoundFlatButton,
    MDIconButton,
    MDRaisedButton,
)
from kivymd.uix.list import (
    OneLineAvatarIconListItem,
    TwoLineIconListItem,
    IconLeftWidget,
    IRightBodyTouch,
)

# -----------------------------------------------------------------------------
# 3. THIRD-PARTY DEPENDENCIES
# -----------------------------------------------------------------------------


# Google API

# -----------------------------------------------------------------------------
# 4. CONSTANTS & CONFIGURATION
# -----------------------------------------------------------------------------

school_db_text = ""      # set by main.py before the portal opens
DEFAULT_CLASSES = [
    "PRE-NURSERY", "NURSERY 1", "NURSERY 2", "NURSERY 3",
    "BASIC 1", "BASIC 2", "BASIC 3", "BASIC 4", "BASIC 5",
    "JSS 1", "JSS 2", "JSS 3", "SSS 1", "SSS 2", "SSS 3"
]

DEFAULT_ROLES = [
    "CLASS TEACHER", "SUBJECT TEACHER", "FORM MISTRESS/MASTER", "MINDER",
    "CLEANER", "ADMIN"
]

from kivy.core.image import Image as CoreImage

#Window.fullscreen = 'auto'
#Window.position = 'custom'
def _set_window_size(size):
    """Resizing the window only makes sense on a desktop test run."""
    from kivy.utils import platform as _p
    if _p not in ("android", "ios"):
        Window.size = size


_set_window_size((500, 950))



def _get_staff_attendance_screen():
    """Safely finds StaffAttendanceScreen by checking widget class type."""
    app = MDApp.get_running_app()
    if not app or not app.root:
        return None

    for widget in app.root.walk():
        if isinstance(widget, StaffAttendanceScreen):
            return widget
    return None




def get_teacher_context():
    """Extracts role, class, and assigned subjects from current session state."""
    app = MDApp.get_running_app()
    state = app.get_current_state() or {}
    
    # (val or '') gracefully handles keys that exist but have a None value
    role = (state.get('user_role') or '').upper()
    user_class = (state.get('class_assigned') or '').upper()
    
    raw_subjects = state.get('subjects_assigned', [])
    if isinstance(raw_subjects, str):
        try:
            subjects_assigned = json.loads(raw_subjects)
        except Exception:
            subjects_assigned = []
    else:
        subjects_assigned = raw_subjects or []
        
    return role, user_class, subjects_assigned


# =============================================================================
# CLOUD PHOTOS
# Pictures are fetched from a URL and held in memory only. Nothing is written to
# the device, and CloudPhoto hides the picture whenever the app is offline, so a
# photo is only ever visible while there is an internet connection.
# =============================================================================
def utc_now_text():
    """Current UTC time in the format stored in the messages/announcements tables."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def format_chat_time(utc_text, with_date=False):
    """'2026-11-28 14:05:09' (UTC, as stored) -> local '14:05' / 'Yesterday' / '24 Nov'."""
    try:
        moment = (
            datetime.strptime(str(utc_text), "%Y-%m-%d %H:%M:%S")
            .replace(tzinfo=timezone.utc)
            .astimezone()
        )
    except (ValueError, TypeError):
        return ""
    today = datetime.now().astimezone().date()
    if moment.date() == today:
        return moment.strftime("%H:%M")
    if with_date:
        return moment.strftime("%d %b, %H:%M")
    if (today - moment.date()).days == 1:
        return "Yesterday"
    return moment.strftime("%d %b")


def normalize_photo_url(url):
    """Turns a Google Drive 'share' link into a direct-image link; other URLs pass through."""
    url = (url or "").strip()
    if not url:
        return ""
    match = (
        re.search(r"drive\.google\.com/file/d/([\w-]+)", url)
        or re.search(r"drive\.google\.com/(?:open|uc)\?(?:[^#]*&)?id=([\w-]+)", url)
    )
    if match:
        return f"https://drive.google.com/uc?export=view&id={match.group(1)}"
    return url


class PhotoLoader:
    """Downloads photos on background threads and keeps decoded textures in memory."""

    MAX_CACHED = 150
    RETRY_AFTER = 60                 # seconds before a failed URL is tried again
    MAX_BYTES = 4 * 1024 * 1024

    def __init__(self):
        self._cache = OrderedDict()
        self._pending = {}           # url -> [callbacks waiting for it]
        self._failed = {}            # url -> time of last failure
        self._slots = threading.Semaphore(4)

    def cached(self, url):
        return self._cache.get(url)

    def request(self, url, callback):
        """callback(url, texture_or_None) is always called on the main thread."""
        texture = self._cache.get(url)
        if texture is not None:
            callback(url, texture)
            return
        if time.time() - self._failed.get(url, 0) < self.RETRY_AFTER:
            return
        if url in self._pending:
            self._pending[url].append(callback)
            return
        self._pending[url] = [callback]
        threading.Thread(target=self._download, args=(url,), daemon=True).start()

    def _download(self, url):
        data, ext = None, "jpg"
        with self._slots:
            try:
                resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
                ctype = resp.headers.get("Content-Type", "").lower()
                if (
                    resp.status_code == 200
                    and ctype.startswith("image/")
                    and len(resp.content) <= self.MAX_BYTES
                ):
                    data = resp.content
                    if "png" in ctype:
                        ext = "png"
                    elif "gif" in ctype:
                        ext = "gif"
                    elif "webp" in ctype:
                        ext = "webp"
            except Exception as e:
                print(f"[PHOTO] Could not fetch {url}: {e}")
        # textures must be created on the main (OpenGL) thread
        Clock.schedule_once(lambda dt: self._finish(url, data, ext), 0)

    def _finish(self, url, data, ext):
        texture = None
        if data:
            try:
                texture = CoreImage(io.BytesIO(data), ext=ext).texture
            except Exception as e:
                print(f"[PHOTO] Could not decode {url}: {e}")
        callbacks = self._pending.pop(url, [])
        if texture is not None:
            self._cache[url] = texture
            while len(self._cache) > self.MAX_CACHED:
                self._cache.popitem(last=False)
            self._failed.pop(url, None)
        else:
            self._failed[url] = time.time()
        for callback in callbacks:
            try:
                callback(url, texture)
            except Exception as e:
                print(f"[PHOTO] Callback failed: {e}")


PHOTOS = PhotoLoader()


class CloudPhoto(Image):
    """Round picture loaded from `url`. Invisible unless online AND the photo loaded.

    The matching KV rule binds `online` to app.is_online and clips the image to a circle.
    Whatever sits underneath (the initial-letter avatar) shows through when this is hidden.
    """

    url = StringProperty("")
    online = BooleanProperty(False)
    shown = BooleanProperty(False)

    def on_url(self, *args):
        self._refresh()

    def on_online(self, *args):
        self._refresh()

    def _refresh(self):
        url = (self.url or "").strip()
        if not url or not self.online:
            self.texture = None
            self.shown = False
            return
        texture = PHOTOS.cached(url)
        if texture is not None:
            self.texture = texture
            self.shown = True
            return
        self.texture = None
        self.shown = False
        PHOTOS.request(url, self._on_photo)

    def _on_photo(self, url, texture):
        # RecycleView re-uses widgets, so ignore answers for a URL we no longer show
        if texture is not None and self.online and url == (self.url or "").strip():
            self.texture = texture
            self.shown = True






class StudentFinanceRow(MDCard,):
    student_id = StringProperty("")
    student_name = StringProperty("")
    student_class = StringProperty("")
    bal_bf = StringProperty("₦0.00")
    p1 = StringProperty("₦0.00")
    p2 = StringProperty("₦0.00")
    p3 = StringProperty("₦0.00")
    current_balance = StringProperty("₦0.00")
    balance_text_color = ListProperty([0.1, 0.5, 0.2, 1])
    index = NumericProperty(0)
    
    
    def execute_student_deletion(self):
        app = MDApp.get_running_app()
        if hasattr(self, 'target_delete_student_id'):
            app.db.execute("DELETE FROM students WHERE id = ?", (self.target_delete_student_id,))
            app.db.execute("DELETE FROM fees WHERE student_id = ?", (self.target_delete_student_id,))
            self.delete_dialog.dismiss()
            SchoolFinanceDashboard.fetch_all_student_ledgers()
            MDSnackbar(MDLabel(text="Record dropped clean from database matrix.")).open()



class SchoolFinanceDashboard(MDScreen):
    payment_dialog = None
    admin_dialog = None
    rollover_fee_dialog = None
    loading_dialog = None
    settings_dialog = None
    raw_rv_data_list = []
    prev_term = None
    fee_dialog = None
    
    admin_name = StringProperty("Unknown Admin")
    
    admin_level = StringProperty("Level Unknown")
    
    amount_input = None
    slot_spinner = None
    bbf_input = None
    date_input = None
    new_session_code_input = None
    class_fee_inputs_map = {}

    def on_enter(self):
        #self.show_processing_loading_modal("Analyzing Central Ledger Database Context...")
        print(f"Dashboard loaded for: {self.admin_name}  {self.admin_level}")
        Clock.schedule_once(lambda dt: self.check_and_initialize_dashboard_state(), 0.5)
       

    def open_set_fee_popup(self):
        self.pta_fee_input = MDTextField(hint_text="Enter New PTA Fee Amount")
        self.pta_fee_dialog = MDDialog(
            title=f"PTA Fee:",
            type="custom", content_cls=self.pta_fee_input,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda x: self.pta_fee_dialog.dismiss()),
                MDFillRoundFlatButton(text="CONTINUE", on_release=lambda x: self.validate_and_save_fee())
            ]
        )
        self.pta_fee_dialog.open()



    def validate_and_save_fee(self):
        """Extracts data from fields, validates it, and updates the database."""
        app = MDApp.get_running_app()
        state = app.get_current_state()
        current_term = state['term_name']
        current_session = state['session_name']
        fee_raw = self.pta_fee_input.text

        # 1. Basic validation check
        if not current_session or not current_term or not fee_raw:
            self.ids.fee_input.error = True
            return

        try:
            fee_amount = float(fee_raw)
        except ValueError:
            self.pta_fee_input.error = True
            return
        
       
        db_cursor = app.db # Adjust this to match how you store your cursor instance
        
        try:
            
            
            app.db.execute("INSERT INTO term_pta_summaries (pta_fee, term, session_name) VALUES (?, ?, ?)", 
                        (fee_amount, current_term, current_session))
            
            self.pta_fee_dialog.dismiss()
            
        except Exception as e:
            print(f"Failed to submit new configuration details: {e}")
            
        self.calculate_and_store_pta_summary()



    def launch_bbf_initialization_flow(self):
        """
        Public trigger linked to the UI button. Checks for 
        active session parameters, then loads the fast RecycleView dialog.
        """
        app = MDApp.get_running_app()
        state = app.get_current_state()
        current_session = state.get('session_name')
        current_term = state.get('term_name', 'TERM 1')
        
        if not current_session:
            print("[ERROR] No active school session detected. Initialize a term/session first.")
            return
            
        print(f"[UI TRIGGER] Initializing/Reviewing BBF for Session: {current_session}, Term: {current_term}")
        
        # Call the high-performance RecycleView setup method we created
        self.open_initial_bbf_setup()
    
       
    def check_and_initialize_dashboard_state(self):
        app = MDApp.get_running_app()
        state = app.get_current_state()
        
        current_term = state['term_name']
        current_session = state['session_name']
        
        # 1. Fetch data safely
        students = app.db.fetchall("SELECT DISTINCT student_id FROM fees WHERE session_name = ?", (current_session,))
        session_row = app.db.fetchone("SELECT 1 FROM sessions WHERE session_name = ?", (current_session,))
        unlinked_rows = app.db.fetchall("SELECT id FROM students WHERE id NOT IN (SELECT student_id FROM fees WHERE term = ? AND session_name = ?)", (current_term, current_session))
        
        # 2. Extract boolean states from the Row objects
        # session_exists is True if row is not None
        session_exists = session_row is not None
        
        # unlinked_students is True if the list contains at least one item
        unlinked_students_exist = len(unlinked_rows) > 0
        
        # Update UI Labels
        if 'term_selectorTEXT' in self.ids:
            self.ids.term_selectorTEXT.text = current_term
        if 'session_selectorTEXT' in self.ids:
            self.ids.session_selectorTEXT.text = current_session
        if 'No_of_students' in self.ids:
            self.ids.No_of_students.text = f'{len(students)}'
            
        print(f"DEBUG: Session Exists: {session_exists}, Unlinked: {len(unlinked_rows)}")
        
        # 3. Logic check
        if session_exists is False:
            self.close_processing_loading_modal()
            self.open_class_fee_specification_modal()
        else:
            self.refresh_dashboard_state()


    def refresh_dashboard_state(self):
        self.rebuild_session_selectors()
        self.fetch_all_student_ledgers()
        self.close_processing_loading_modal()

    
    
    def rebuild_session_selectors(self):
        app = MDApp.get_running_app()
        state = app.get_current_state()
        records = app.db.fetchall("SELECT session_name FROM sessions ORDER BY id DESC")
        session_values = [row["session_name"] for row in records]
        current_term = state['term_name']
        if not session_values:
            session_values = ["2025/2026"]
            app.db.execute("INSERT OR IGNORE INTO sessions (session_name, current_term) VALUES ('2025/2026', 'TERM 1')")
            
        if 'classes_filter' in self.ids:
            class_options = ["All Class"] + [c for c in DEFAULT_CLASSES if c != "All Class"]
            self.ids.classes_filter.values = class_options
            
            
        if 'term_selectorTEXT' in self.ids:
            self.ids.term_selectorTEXT.text = current_term



    def fetch_all_student_ledgers(self): 
        """
        Reads and dynamically calculates true chronological waterfall debts 
        across Term 1, Term 2, and Term 3 with accurate down-stream balance propagation.
        """
        app = MDApp.get_running_app()
        state = app.get_current_state()
        current_session = state['session_name']
        
        if self.prev_term == True:
            current_term = self.prev_term
        else:
            current_term = state['term_name']
          
        # Enforce UI Label Updates instantly matching active selections
        if 'term_selectorTEXT' in self.ids:
            self.ids.term_selectorTEXT.text = current_term
        if 'session_selectorTEXT' in self.ids:
            self.ids.session_selectorTEXT.text = current_session
            
            
        # Identify target class filter
        selected_class = "All Class"
        if 'classes_filter' in self.ids and self.ids.classes_filter.text:
            selected_class = self.ids.classes_filter.text.strip()
            
        

        # Build dynamic query: Fetch selected class, else fetch all classes
        query = """
            SELECT f.*, s.name as student_name, s.class_name as assign_class 
            FROM fees f 
            JOIN students s ON f.student_id = s.id 
            WHERE f.session_name = ?
        """
        params = [current_session]

        # Append class condition if a specific class is chosen
        if selected_class not in ["All Class", "All Classes", ""]:
            query += " AND s.class_name = ?"
            params.append(selected_class)

        query += " ORDER BY s.class_name ASC, s.name ASC"

        # Execute query with parameter binding
        ledger_rows = app.db.fetchall(query, tuple(params))
        # Group by student id to look across all terms simultaneously
        student_history_map = {}
       
        for row in ledger_rows:
            sid = row["student_id"]
            sname = row["student_name"]
            if sid not in student_history_map:
                student_history_map[sid] = {}
            student_history_map[sid][row["term"]] = row
    
        class_summary_aggregator = {}
        self.raw_rv_data_list = []
        
        g_bbf, g_bill, g_paid, g_net = 0.0, 0.0, 0.0, 0.0
  
        for s_id, terms in student_history_map.items():
            # Graceful fallback protection if data is missing for specific terms
            t1_row = terms.get("TERM 1", {"bal_bf": 0.0, "total_bal_due": 33500.0, "p1": 0.0, "p2": 0.0, "p3": 0.0})
            t2_row = terms.get("TERM 2", {"bal_bf": 0.0, "total_bal_due": 33500.0, "p1": 0.0, "p2": 0.0, "p3": 0.0})
            t3_row = terms.get("TERM 3", {"bal_bf": 0.0, "total_bal_due": 33500.0, "p1": 0.0, "p2": 0.0, "p3": 0.0})

            # --- RUN DYNAMIC WATERFALL CHRONOLOGICAL MATH ---
            # Term 1 True Base Deficit
            t1_bbf = float(t1_row["bal_bf"] or 0.0)
            t1_bill = float(t1_row["total_bal_due"] or 33500.0)
            t1_paid = float(t1_row["p1"] or 0.0) + float(t1_row["p2"] or 0.0) + float(t1_row["p3"] or 0.0)
            t1_deficit = (t1_bbf + t1_bill) - t1_paid
            
            # Term 2 True Base Deficit (Starting Bal B/F IS Term 1 Deficit)
            t2_bbf = t1_deficit
            t2_bill = float(t2_row["total_bal_due"] or 33500.0)
            t2_paid = float(t2_row["p1"] or 0.0) + float(t2_row["p2"] or 0.0) + float(t2_row["p3"] or 0.0)
            t2_deficit = (t2_bbf + t2_bill) - t2_paid

            # Term 3 True Base Deficit (Starting Bal B/F IS Term 1 Deficit + Term 2 Deficit)
            t3_bbf = t2_deficit
            t3_bill = float(t3_row["total_bal_due"] or 33500.0)
            t3_paid = float(t3_row["p1"] or 0.0) + float(t3_row["p2"] or 0.0) + float(t3_row["p3"] or 0.0)
            t3_deficit = (t3_bbf + t3_bill) - t3_paid
            
            # Assign values based on what term the dashboard filter is looking at
            if current_term == "TERM 1":
                display_bbf = t1_bbf
                display_bill = t1_bill
                display_paid = t1_paid
                display_net = t1_deficit
                active_row = t1_row
            elif current_term == "TERM 2":
                display_bbf = t2_bbf
                display_bill = t2_bill
                display_paid = t2_paid
                display_net = t2_deficit
                active_row = t2_row
            else:  # TERM 3
                display_bbf = t3_bbf
                display_bill = t3_bill
                display_paid = t3_paid
                display_net = t3_deficit
                active_row = t3_row

            s_name = active_row["student_name"]
            s_cls = active_row["class"] if active_row["class"] else active_row["assign_class"]

            # Accumulate global card statistics
            g_bbf += display_bbf
            g_bill += display_bill
            g_paid += display_paid
            g_net += display_net
            
            if s_cls not in class_summary_aggregator:
                class_summary_aggregator[s_cls] = {
                    "pupils": 0, "bill": 0.0, "paid": 0.0, "bbf": 0.0, "net": 0.0, "rows": []
                }
                
            class_summary_aggregator[s_cls]["pupils"] += 1
            class_summary_aggregator[s_cls]["bill"] += display_bill
            class_summary_aggregator[s_cls]["paid"] += display_paid
            class_summary_aggregator[s_cls]["bbf"] += display_bbf
            class_summary_aggregator[s_cls]["net"] += display_net
            
            self.ids.total_remaining.text = str(display_net)
            self.ids.total_collected.text = str(display_paid)
            self.ids.total_expected.text = str(display_bill)
            
            
            class_summary_aggregator[s_cls]["rows"].append((
                s_id, s_name, s_cls, display_bbf, 
                float(active_row["p1"] or 0.0), float(active_row["p2"] or 0.0), float(active_row["p3"] or 0.0), 
                display_net
            ))
        
        # Reconstruct RecycleView payload structure
        for c_title in sorted(class_summary_aggregator.keys()):
            c_data = class_summary_aggregator[c_title]
            
         
            self.raw_rv_data_list.append({
                "viewclass": "ClassSectionHeaderRow",
                "class_title": c_title,
                "pupil_count": f"{c_data['pupils']} Pupils Enrolled",
                "expected_bill": f"₦ {c_data['bill']:,.2f}",
                "credits_collected": f"₦ {c_data['paid']:,.2f}",
                "credit_balance": f"₦ {max(0.0, c_data['net']):,.2f}"
            })
            
            for item_row in c_data["rows"]:
                s_id, s_name, s_cls, bbf_val, p1_val, p2_val, p3_val, net_outstanding = item_row
                row_color = [0.8, 0.2, 0.2, 1] if net_outstanding > 0.0 else [0.1, 0.5, 0.2, 1]
                
                if net_outstanding <= 0:
                    self.raw_rv_data_list.append({
                        "viewclass": "StudentFinanceRow",
                        "student_id": s_id, "student_name": s_name, "student_class": s_cls,
                        "bal_bf": f"₦{bbf_val:,.2f}", "p1": f"₦ {p1_val:,.2f}", "p2": f"₦ {p2_val:,.2f}", "p3": f"₦ {p3_val:,.2f}",
                        "current_balance": f"CLEARED", "balance_text_color": row_color
                    })
                else:
                    self.raw_rv_data_list.append({
                        "viewclass": "StudentFinanceRow",
                        "student_id": s_id, "student_name": s_name, "student_class": s_cls,
                        "bal_bf": f"₦{bbf_val:,.2f}", "p1": f"₦ {p1_val:,.2f}", "p2": f"₦ {p2_val:,.2f}", "p3": f"₦ {p3_val:,.2f}",
                        "current_balance": f"₦ {net_outstanding:,.2f}", "balance_text_color": row_color
                    })
        
        
        total_students_count = len(student_history_map)
        
        self.ids.No_of_students.text = str(total_students_count)
        if selected_class == "All Class":       
            # Update absolute UI Header totals components safely
            if 'total_bf' in self.ids: self.ids.total_bf.text = f"₦{g_bbf:,.2f}"
            if 'total_amt' in self.ids: self.ids.total_amt.text = f"₦{g_bill:,.2f}"
            if 'total_credit' in self.ids: self.ids.total_credit.text = f"₦{g_paid:,.2f}"
            if 'net_remaining_card' in self.ids: self.ids.net_remaining_card.text = f"₦{max(0.0, g_net):,.2f}"
        
        # POPULATE REMAINING / COLLECTED / EXPECTED LABELS DYNAMICALLY
        if 'total_remaining' in self.ids: 
            self.ids.total_remaining.text = f"₦{max(0.0, g_net):,.2f}"
        if 'total_collected' in self.ids: 
            self.ids.total_collected.text = f"₦{g_paid:,.2f}"
        if 'total_expected' in self.ids: 
            self.ids.total_expected.text = f"₦{g_bill:,.2f}"    
        # ==============================================================================
        # ADDED FIX: PUSH THE GENERATED LIST INTO THE RECYCLEVIEW WIDGET
        # NOTE: Ensure 'rv' matches the exact ID you gave your RecycleView in your .kv file. 
        # If your RecycleView id is 'student_rv', change self.ids.rv to self.ids.student_rv
        # ==============================================================================

        if 'finance_rv' in self.ids:
            self.ids.finance_rv.data = self.raw_rv_data_list
        

        search_text = self.ids.search_input.text if 'search_input' in self.ids else ""
        
        # If your filter_student_records method overwrites the rv.data itself using raw_rv_data_list, 
        # that method will now have the fully updated raw_rv_data_list to work with.
        
       # self.calculate_and_store_pta_summary()
        self.filter_student_records(search_text)
        
        #self.refresh_audit_logs_viewport()

    
    
    def show_processing_loading_modal(self, message_str="Processing Request..."):
        self.close_processing_loading_modal()
        content_box = MDBoxLayout(orientation="horizontal", padding="20dp", spacing="15dp", size_hint_y=None, height="80dp")
        content_box.add_widget(MDLabel(text=message_str, font_style="Body1", theme_text_color="Primary", halign="left", valign="middle"))
        self.loading_dialog = MDDialog(title="System Action Pending", type="custom", content_cls=content_box, auto_dismiss=False)
        self.loading_dialog.open()


    def update_and_cascade_term_balances_in_db(self, student_id, current_session):
        """
        Calculates historical term deficits chronologically and writes them permanently 
        into the database as the 'bal_bf' for downstream terms.
        """
        app = MDApp.get_running_app()
        
        # 1. Fetch current transaction entries for ALL terms of this student in the session
        t1_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 1' AND session_name = ?", (student_id, current_session))
        t2_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?", (student_id, current_session))
        t3_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?", (student_id, current_session))
        
        # --- TERM 1 ENGINE ---
        t1_bbf = float(t1_data["bal_bf"] if t1_data else 0.0)
        t1_bill = float(t1_data["total_bal_due"] if t1_data else 33500.0)
        t1_paid = 0.0
        if t1_data:
            t1_paid = float(t1_data["p1"] or 0.0) + float(t1_data["p2"] or 0.0) + float(t1_data["p3"] or 0.0)
        
        # Term 1 Deficit = (Term 1 Bal B/F + Term 1 Bill) - Term 1 Payments
        t1_deficit = (t1_bbf + t1_bill) - t1_paid

        # --- TERM 2 PROPAGATION & UPDATE ---
        # Persist Term 1 Deficit into Term 2's bal_bf database slot
        app.db.execute(
            "UPDATE fees SET bal_bf = ? WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?",
            (t1_deficit, student_id, current_session)
        )
        
        # Recalculate Term 2 Deficit based on the newly written baseline balance
        t2_bill = float(t2_data["total_bal_due"] if t2_data else 33500.0)
        t2_paid = 0.0
        if t2_data:
            t2_paid = float(t2_data["p1"] or 0.0) + float(t2_data["p2"] or 0.0) + float(t2_data["p3"] or 0.0)
            
        t2_deficit = (t1_deficit + t2_bill) - t2_paid

        # --- TERM 3 PROPAGATION & UPDATE ---
        # Persist Term 2 Deficit (which is T1 Deficit + T2 Deficit) into Term 3's bal_bf database slot
        app.db.execute(
            "UPDATE fees SET bal_bf = ? WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?",
            (t2_deficit, student_id, current_session)
        )
        
        # Commit the cascade modifications safely into our database file architecture
        app.db.commit()



    def close_processing_loading_modal(self):
        if self.loading_dialog:
            self.loading_dialog.dismiss()
            self.loading_dialog = None


    def on_term_selected(self, new_term_selection):
        """
        Fires automatically when the user switches terms via the UI layout drop-down.
        """
        app = MDApp.get_running_app()
        state = app.get_current_state()
        current_session = state['session_name']
        
        # Update your runtime system parameters state database row
        app.db.execute("UPDATE current_app_state SET term_name = ? WHERE id = 1", (new_term_selection,))
        app.db.commit()
        
        # Fetch all student IDs recorded in the active academic year session
        students = app.db.fetchall("SELECT DISTINCT student_id FROM fees WHERE session_name = ?", (current_session,))
        
        #print(f"[TERM SWITCH] Recalculating ledger bounds for {len(students)} student rows...")
        
        # Cascade update every student's background table information
        for row in students:
            self.update_and_cascade_term_balances_in_db(row["student_id"], current_session)
            
        # Re-render the user interface to instantly display the updated entries
        self.fetch_all_student_ledgers()



    def record_or_overwrite_payment(self, student_id, current_displayed_bbf):
        """
        Processes inputted payments or applies the waterfall adjustment logic directly 
        to root components, ensuring historical lines clear first.
        """
        global user_name
        app = MDApp.get_running_app()
        state = app.get_current_state()
        current_term = state['term_name']
        current_session = state['session_name']
        raw_amt = self.amount_input.text.strip() if self.amount_input else ""
        discount = self.discount.text.strip() if self.discount else ""
        target_slot = self.slot_spinner.text.strip().lower() if self.slot_spinner else "p1"
        raw_bbf_deduct = self.bbf_input.text.strip() if self.bbf_input else ""
        raw_date = self.date_input.text.strip() if self.date_input else datetime.now().strftime("%Y-%m-%d")
        timestamp_string = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
       
        # Extract existing profile across terms for perfect validation comparisons
        t1_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 1' AND session_name = ?", (student_id, current_session))
        t2_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?", (student_id, current_session))
        t3_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?", (student_id, current_session))
        
        
        
        # 1. PROCESS STANDARD OVERWRITE SLOTS IF FILLED
        
        if raw_amt:
            new_val = float(raw_amt)
            app.db.execute(f"UPDATE fees SET {target_slot} = ? WHERE student_id = ? AND term = ? AND session_name = ?", 
                        (new_val, student_id, current_term, current_session))
            
            app.db.execute("INSERT INTO payment_history (student_id, amount_paid, payment_desc, status, payment_date) VALUES (?, ?, ?, 'COMPLETED', ?)", 
                        (student_id, new_val, f"Overwrote payment slot {target_slot.upper()}", raw_date))
            
            log_desc = f"Slot payment update executed on {target_slot.upper()} for ₦{new_val:,.2f}"
            app.db.execute("INSERT INTO sync_audit_ledger (student_id, field_altered, previous_value, current_value, timestamp) VALUES (?, ?, ?, ?, ?)",
                        (student_id, log_desc, "CHANGED", f"₦{new_val:,.2f}", raw_date,"By",user_name))
        
                
            
            self.payment_dialog.dismiss()
            
            
        if discount:
            t1_bill = float(t1_data["total_bal_due"] if t1_data else 33500.0)
            t2_bill = float(t2_data["total_bal_due"] if t2_data else 33500.0)
            t3_bill = float(t3_data["total_bal_due"] if t3_data else 33500.0)
            
            # TERM 1
            if t1_bill > 0 and current_term == "TERM 1":
                t1_bill -= float(discount)
                
                
                app.db.execute(f"UPDATE fees SET total_bal_due = ? WHERE student_id = ? AND term = ? AND session_name = ?", 
                            (t1_bill, student_id, current_term, current_session))
                
                app.db.execute("INSERT INTO payment_history (student_id, amount_paid, payment_desc, status, payment_date) VALUES (?, ?, ?, 'COMPLETED', ?)", 
                            (student_id, t1_bill, f"discount payment for {student_id}", raw_date))
                
                log_desc = f"discount update executed of ₦{discount}"
                app.db.execute("INSERT INTO sync_audit_ledger (student_id, field_altered, previous_value, current_value, timestamp) VALUES (?, ?, ?, ?, ?)",
                            (student_id, log_desc, "DISCOUNT", f"₦{discount}", raw_date,"By",user_name))
            
            else:
                # TERM 2
                if t2_bill > 0 and current_term == "TERM 2":
                    t2_bill -= float(discount)
                                
                    app.db.execute(f"UPDATE fees SET total_bal_due = ? WHERE student_id = ? AND term = ? AND session_name = ?", 
                                (t2_bill, student_id, current_term, current_session))
                    
                    app.db.execute("INSERT INTO payment_history (student_id, amount_paid, payment_desc, status, payment_date) VALUES (?, ?, ?, 'COMPLETED', ?)", 
                                (student_id, t2_bill, f"discount payment for {student_id}", raw_date))
                    
                    log_desc = f"discount update executed of ₦{discount}"
                    app.db.execute("INSERT INTO sync_audit_ledger (student_id, field_altered, previous_value, current_value, timestamp) VALUES (?, ?, ?, ?, ?)",
                                (student_id, log_desc, "DISCOUNT", f"₦{discount}", raw_date,"By",user_name))
                    
                else:
                    # TERM 3
                    if t3_bill >  0 and current_term == "TERM 3":
                        t3_bill -= float(discount)
                                    
                        app.db.execute(f"UPDATE fees SET total_bal_due = ? WHERE student_id = ? AND term = ? AND session_name = ?", 
                                    (t3_bill, student_id, current_term, current_session))
                        
                        app.db.execute("INSERT INTO payment_history (student_id, amount_paid, payment_desc, status, payment_date) VALUES (?, ?, ?, 'COMPLETED', ?)", 
                                    (student_id, t3_bill, f"discount payment for {student_id}", raw_date))
                        
                        log_desc = f"discount update executed of ₦{discount}"
                        app.db.execute("INSERT INTO sync_audit_ledger (student_id, field_altered, previous_value, current_value, timestamp) VALUES (?, ?, ?, ?, ?)",
                                    (student_id, log_desc, "DISCOUNT", f"₦{discount}", raw_date,"By",user_name))
                        
                        
        
            self.payment_dialog.dismiss()
                        
                        

        # 2. PROCESS WATERFALL BAL B/F DEDUCTION ADJUSTMENT LOGIC
        if raw_bbf_deduct and float(raw_bbf_deduct) <= float(current_displayed_bbf):
            deduct_pool = float(raw_bbf_deduct)
            
            if deduct_pool > 0:
                # Target Term 1 Base BBF record specifically to start clearing debt
                t1_base_bbf = float(t1_data["bal_bf"] if t1_data else 0.0)
                t1_bill = float(t1_data["total_bal_due"] if t1_data else 33500.0)
                t1_paid = float(t1_data["p1"] or 0.0) + float(t1_data["p2"] or 0.0) + float(t1_data["p3"] or 0.0)
                
                # Target Term 2 Base BBF record specifically to start clearing debt
                t2_base_bbf = float(t2_data["bal_bf"] if t2_data else 0.0)
                t2_bill = float(t2_data["total_bal_due"] if t2_data else 33500.0)
                t2_paid = float(t2_data["p1"] or 0.0) + float(t2_data["p2"] or 0.0) + float(t2_data["p3"] or 0.0)
                
                # Target Term 3 Base BBF record specifically to start clearing debt
                t3_base_bbf = float(t3_data["bal_bf"] if t3_data else 0.0)
                t3_bill = float(t3_data["total_bal_due"] if t3_data else 33500.0)
                t3_paid = float(t3_data["p1"] or 0.0) + float(t3_data["p2"] or 0.0) + float(t3_data["p3"] or 0.0)#
         
                
                # TERM 1
                if t1_paid !=  t1_bill:
                    # Deduct from baseline Term 1 debt first
                    if t1_base_bbf >= deduct_pool:
                        new_t1_bbf = t1_base_bbf - deduct_pool
                        deduct_pool = 0.0
                        
                        # If there's an excess remaining in the deduction pool, pass it down to clear the Term 1 Bill allocation
                        if deduct_pool > 0:
                            t1_current_deficit = (new_t1_bbf + t1_bill) - t1_paid
                       
                            
                        app.db.execute("UPDATE fees SET bal_bf = ? WHERE student_id = ? AND term = 'TERM 1' AND session_name = ?", 
                                    (new_t1_bbf, student_id, current_session))
                        
                            
                        log_desc_bbf = f"Deducted ₦{raw_bbf_deduct} via Waterfall. Prior displayed B/F: ₦{current_displayed_bbf:,.2f}"
                        app.db.execute("INSERT INTO sync_audit_ledger (student_id, field_altered, previous_value, current_value, timestamp) VALUES (?, ?, ?, ?, ?)",
                                    (student_id, log_desc_bbf, f"₦{current_displayed_bbf:,.2f}", "UPDATED", raw_date,"By",user_name))
                        
                    else:
                        if t1_base_bbf < deduct_pool:
                            deduct_pool += t1_base_bbf
                            new_t1_bbf = 0.0
                        else:
                            deduct_pool -= t1_base_bbf
                            new_t1_bbf = 0.0
                        
                        
                        # If there's an excess remaining in the deduction pool, pass it down to clear the Term 1 Bill allocation
                        if deduct_pool > 0:
                            t1_current_deficit = (new_t1_bbf + t1_bill) - t1_paid
                            # Apply pool towards remaining Term 1 bill obligation via p1 slot simulation
                            simulated_p1 = float(t1_data["p1"] or 0.0) + deduct_pool
                            app.db.execute("UPDATE fees SET p1 = ? WHERE student_id = ? AND term = 'TERM 1' AND session_name = ?", 
                                        (simulated_p1, student_id, current_session))
                            
                            
                        
                        log_desc_bbf = f"Deducted ₦{raw_bbf_deduct} via Waterfall. Prior displayed B/F: ₦{current_displayed_bbf:,.2f}"
                        app.db.execute("INSERT INTO sync_audit_ledger (student_id, field_altered, previous_value, current_value, timestamp) VALUES (?, ?, ?, ?, ?)",
                                    (student_id, log_desc_bbf, f"₦{current_displayed_bbf:,.2f}", "UPDATED", raw_date,"By",user_name))
                    
                else:
                    # TERM 2
                    if t2_paid !=  t2_bill:
                        
                        ######### TERM 2  ############
                        if t2_base_bbf >= deduct_pool:
                            new_t2_bbf = t2_base_bbf - deduct_pool
                            deduct_pool = 0.0
                            
                                    
                            # Update Term 2 baseline anchor records immediately
                            app.db.execute("UPDATE fees SET bal_bf = ? WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?", 
                                        (new_t2_bbf, student_id, current_session))
                        
                            
                            # If there's an excess remaining in the deduction pool, pass it down to clear the Term 1 Bill allocation
                            if deduct_pool > 0:
                                t2_current_deficit = (new_t2_bbf + t2_bill) - t2_paid
                                print(t2_current_deficit)
                                # Apply pool towards remaining Term 1 bill obligation via p1 slot simulation
                                simulated_p2 = float(t2_data["p1"] or 0.0) + deduct_pool
                                app.db.execute("UPDATE fees SET p1 = ? WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?", 
                                            (simulated_p2, student_id, current_session))
                            
                            log_desc_bbf = f"Deducted ₦{raw_bbf_deduct} via Waterfall. Prior displayed B/F: ₦{current_displayed_bbf:,.2f}"
                            app.db.execute("INSERT INTO sync_audit_ledger (student_id, field_altered, previous_value, current_value, timestamp) VALUES (?, ?, ?, ?, ?)",
                                        (student_id, log_desc_bbf, f"₦{current_displayed_bbf:,.2f}", "UPDATED", raw_date,"By",user_name))
                                    
                            
                        else:
                            if t2_base_bbf < deduct_pool:
                                deduct_pool += t2_base_bbf
                                new_t2_bbf = 0.0
                            else:
                                deduct_pool -= t2_base_bbf
                                new_t2_bbf = 0.0
                            # If there's an excess remaining in the deduction pool, pass it down to clear the Term 1 Bill allocation
                            if deduct_pool > 0:
                                t2_current_deficit = (new_t2_bbf + t2_bill) - t2_paid
                       
                                # Apply pool towards remaining Term 1 bill obligation via p1 slot simulation
                                simulated_p2 = float(t2_data["p1"] or 0.0) + deduct_pool
                                app.db.execute("UPDATE fees SET p1 = ? WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?", 
                                            (simulated_p2, student_id, current_session))
                                
                                
                            
                            log_desc_bbf = f"Deducted ₦{raw_bbf_deduct} via Waterfall. Prior displayed B/F: ₦{current_displayed_bbf:,.2f}"
                            app.db.execute("INSERT INTO sync_audit_ledger (student_id, field_altered, previous_value, current_value, timestamp) VALUES (?, ?, ?, ?, ?)",
                                        (student_id, log_desc_bbf, f"₦{current_displayed_bbf:,.2f}", "UPDATED", raw_date,"By",user_name))
                            
                    else:
                        # TERM 3
                        if t3_paid !=  t3_bill:
                            
                            ####### TERM 3 ########
                            if t3_base_bbf >= deduct_pool:
                                new_t3_bbf = t3_base_bbf - deduct_pool
                                deduct_pool = 0.0
                                
                                
                                # Update Term 2 baseline anchor records immediately
                                app.db.execute("UPDATE fees SET bal_bf = ? WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?", 
                                            (new_t3_bbf, student_id, current_session))
                                
                            
                                
                                # If there's an excess remaining in the deduction pool, pass it down to clear the Term 1 Bill allocation
                                if deduct_pool > 0:
                                    t3_current_deficit = (new_t3_bbf + t3_bill) - t3_paid
                                    print(t3_current_deficit)
                                    # Apply pool towards remaining Term 1 bill obligation via p1 slot simulation
                                    simulated_p3 = float(t3_data["p1"] or 0.0) + deduct_pool
                                    app.db.execute("UPDATE fees SET p1 = ? WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?", 
                                                (simulated_p3, student_id, current_session))
                                    
                                
                                log_desc_bbf = f"Deducted ₦{raw_bbf_deduct} via Waterfall. Prior displayed B/F: ₦{current_displayed_bbf:,.2f}"
                                app.db.execute("INSERT INTO sync_audit_ledger (student_id, field_altered, previous_value, current_value, timestamp) VALUES (?, ?, ?, ?, ?)",
                                            (student_id, log_desc_bbf, f"₦{current_displayed_bbf:,.2f}", "UPDATED", raw_date,"By",user_name))
                                
                            else:
                                if t3_base_bbf < deduct_pool:
                                    deduct_pool += t3_base_bbf
                                    new_t3_bbf = 0.0
                                else:
                                    deduct_pool -= t3_base_bbf
                                    new_t3_bbf = 0.0
                                
                                # If there's an excess remaining in the deduction pool, pass it down to clear the Term 1 Bill allocation
                                if deduct_pool > 0:
                                    t3_current_deficit = (new_t3_bbf + t3_bill) - t3_paid
                               
                                    # Apply pool towards remaining Term 1 bill obligation via p1 slot simulation
                                    simulated_p3= float(t3_data["p1"] or 0.0) + deduct_pool
                                    app.db.execute("UPDATE fees SET p1 = ? WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?", 
                                                (simulated_p3, student_id, current_session))
                                    
                               
                                    
                                log_desc_bbf = f"Deducted ₦{raw_bbf_deduct} via Waterfall. Prior displayed B/F: ₦{current_displayed_bbf:,.2f}"
                                app.db.execute("INSERT INTO sync_audit_ledger (student_id, field_altered, previous_value, current_value, timestamp) VALUES (?, ?, ?, ?, ?)",
                                            (student_id, log_desc_bbf, f"₦{current_displayed_bbf:,.2f}", "UPDATED", raw_date,"By",user_name))
                                
                                
            print(current_displayed_bbf)
            new_bbf = float(current_displayed_bbf) - float(raw_bbf_deduct)
    
            # Extract existing profile across terms for perfect validation comparisons
            t1_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 1' AND session_name = ?", (student_id, current_session))
            t2_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?", (student_id, current_session))
            t3_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?", (student_id, current_session))


            t1_base_bbf = float(t1_data["bal_bf"] if t1_data else 0.0)
            t1_bill = float(t1_data["total_bal_due"] if t1_data else 33500.0)
            t1_paid = float(t1_data["p1"] or 0.0) + float(t1_data["p2"] or 0.0) + float(t1_data["p3"] or 0.0)
            
            # Target Term 2 Base BBF record specifically to start clearing debt
            t2_base_bbf = float(t2_data["bal_bf"] if t2_data else 0.0)
            t2_bill = float(t2_data["total_bal_due"] if t2_data else 33500.0)
            t2_paid = float(t2_data["p1"] or 0.0) + float(t2_data["p2"] or 0.0) + float(t2_data["p3"] or 0.0)
            
            # Target Term 3 Base BBF record specifically to start clearing debt
            t3_base_bbf = float(t3_data["bal_bf"] if t3_data else 0.0)
            t3_bill = float(t3_data["total_bal_due"] if t3_data else 33500.0)
            t3_paid = float(t3_data["p1"] or 0.0) + float(t3_data["p2"] or 0.0) + float(t3_data["p3"] or 0.0)#
        



            #print('term 1',t1_data["p1"],t1_data["p2"],t1_data["p3"],t1_data["bal_bf"])
           # print('term 2',t2_data["p1"],t2_data["p2"],t2_data["p3"],t2_data["bal_bf"])
            #print('term 3',t3_data["p1"],t3_data["p2"],t3_data["p3"],t3_data["bal_bf"])
                        
            if current_term == 'TERM 1':
                self.prev_term = 'TERM 1'
                if [t1_paid < t1_bill]:
                    if t1_data["p1"] > 0 or t1_data["p2"] > 0 or t1_data["p3"] > 0:
                        app.db.execute("UPDATE fees SET bal_bf = ?, p1 = ?, p2 = ?, p3 = ? WHERE student_id = ? AND term = 'TERM 1' AND session_name = ?", 
                                    (new_bbf,0.0,0.0,0.0, student_id, current_session))
                        
                        
                        t1_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 1' AND session_name = ?", (student_id, current_session))
                        t2_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?", (student_id, current_session))
                        t3_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?", (student_id, current_session))
                        
                        #print(f"TERM 2 DATA IS SET BACK TO:")
        
                       # print('term 1',t1_data["p1"],t1_data["p2"],t1_data["p3"],t1_data["bal_bf"])
                       # print('term 2',t2_data["p1"],t2_data["p2"],t2_data["p3"],t2_data["bal_bf"])
                       # print('term 3',t3_data["p1"],t3_data["p2"],t3_data["p3"],t3_data["bal_bf"])
                        
                        
            if current_term == 'TERM 2':
                self.prev_term = 'TERM 1'
                if [t1_paid < t1_bill]:
                    if t2_data["p1"] > 0 or t2_data["p2"] > 0 or t2_data["p3"] > 0:
                        app.db.execute("UPDATE fees SET bal_bf = ?, p1 = ?, p2 = ?, p3 = ? WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?", 
                                    (new_bbf,0.0,0.0,0.0, student_id, current_session))
                        
                        
                        t1_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 1' AND session_name = ?", (student_id, current_session))
                        t2_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?", (student_id, current_session))
                        t3_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?", (student_id, current_session))
                        
                       # print(f"TERM 2 DATA IS SET BACK TO:")
        
                       # print('term 1',t1_data["p1"],t1_data["p2"],t1_data["p3"],t1_data["bal_bf"])
                       # print('term 2',t2_data["p1"],t2_data["p2"],t2_data["p3"],t2_data["bal_bf"])
                       # print('term 3',t3_data["p1"],t3_data["p2"],t3_data["p3"],t3_data["bal_bf"])
                        
        
            
            if current_term == 'TERM 3':
                self.prev_term = 'TERM 2'
                if [t2_paid < t2_bill]:
                    if t3_data["p1"] > 0 or t3_data["p2"] > 0 or t3_data["p3"] > 0:
                        app.db.execute("UPDATE fees SET bal_bf = ?, p1 = ?, p2 = ?, p3 = ? WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?", 
                                    (new_bbf,0.0,0.0,0.0, student_id, current_session))
        
                        t1_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 1' AND session_name = ?", (student_id, current_session))
                        t2_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 2' AND session_name = ?", (student_id, current_session))
                        t3_data = app.db.fetchone("SELECT * FROM fees WHERE student_id = ? AND term = 'TERM 3' AND session_name = ?", (student_id, current_session))
                        
                        #print(f"TERM 3 DATA IS SET BACK TO:")
        
                       # print('term 1',t1_data["p1"],t1_data["p2"],t1_data["p3"],t1_data["bal_bf"])
                       # print('term 2',t2_data["p1"],t2_data["p2"],t2_data["p3"],t2_data["bal_bf"])
                        #print('term 3',t3_data["p1"],t3_data["p2"],t3_data["p3"],t3_data["bal_bf"])
                   
            self.fetch_all_student_ledgers()                      
            self.payment_dialog.dismiss()
                            
        else:
                
            MDSnackbar(MDLabel(text=f"Log {current_displayed_bbf} or less then move excess to p1 "), size_hint=(.5, 1)).open()
   
                
        app.db.commit()
        self.fetch_all_student_ledgers()



    def filter_student_records(self, search_text=""):
        if 'finance_rv' not in self.ids: return
        query = search_text.strip().lower()
        if not query:
            self.ids.finance_rv.data = self.raw_rv_data_list
        else:
            filtered_list = []
            for item in self.raw_rv_data_list:
                if item["viewclass"] == "ClassSectionHeaderRow":
                    filtered_list.append(item)
                else:
                    if query in item["student_name"].lower() or query in item["student_id"].lower():
                        filtered_list.append(item)
            cleaned_view_list = []
            for idx, item in enumerate(filtered_list):
                if item["viewclass"] == "ClassSectionHeaderRow":
                    if idx + 1 < len(filtered_list) and filtered_list[idx + 1]["viewclass"] == "StudentFinanceRow":
                        cleaned_view_list.append(item)
                else:
                    cleaned_view_list.append(item)
            self.ids.finance_rv.data = cleaned_view_list




    def open_payment_modal(self, student_name, student_id, student_class=""):
        if self.payment_dialog: self.payment_dialog.dismiss()
        app = MDApp.get_running_app()
        state = app.get_current_state()
        current_term = state['term_name']
        current_session = state['session_name']
        
        prior = app.db.fetchone("SELECT bal_bf FROM fees WHERE student_id = ? AND term = ? AND session_name = ?", (student_id, current_term, current_session))
       
        current_bbf_amount = float(prior["bal_bf"]) if prior and prior["bal_bf"] is not None else 0.0
       # print("current_bbf_amount,,,current_term",current_bbf_amount,current_term)
        
        if current_bbf_amount > 0:
                
            layout = MDBoxLayout(orientation="vertical", spacing="10dp", size_hint_y=None)
            layout.bind(minimum_height=layout.setter('height'))
            
            
            info_label = MDLabel(text=f":\n:", font_style="Caption", theme_text_color="Secondary")
            layout.add_widget(info_label)
            
            
            self.bbf_input = MDTextField(hint_text=f"Deduct from Bal B/F (Current: ₦{current_bbf_amount:,.2f})", input_filter="float",text=f'{current_bbf_amount}')
            self.date_input = MDTextField(hint_text="Payment Date (YYYY-MM-DD)")  
              
            layout.add_widget(self.bbf_input)
            layout.add_widget(self.date_input)
            
            
        else:
            
            
            layout = MDBoxLayout(orientation="vertical", spacing="10dp", size_hint_y=None)
            layout.bind(minimum_height=layout.setter('height'))
            
            info_label = MDLabel(text=f":\n:", font_style="Caption", theme_text_color="Secondary")
            layout.add_widget(info_label)
            
            self.slot_spinner = Spinner(text="P1", values=["P1", "P2", "P3"], size_hint_y=None, height="40dp", background_color=[0.33, 0.21, 0.11, 1])
            layout.add_widget(self.slot_spinner)

            self.discount = MDTextField(hint_text="Discount(Enter Amount)")  
            
            self.amount_input = MDTextField(hint_text="Overwrite Slot Payment Amount (₦)", input_filter="float")
            self.date_input = MDTextField(hint_text="Payment Date (YYYY-MM-DD)")
            
                 
            layout.add_widget(self.amount_input)
            layout.add_widget(self.discount)
            layout.add_widget(self.date_input)
            
            
        self.payment_dialog = MDDialog(
            title=f"{student_name}",
            size_hint = (1,1),
            type="custom", content_cls=layout,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda x: self.payment_dialog.dismiss()),
                MDFillRoundFlatButton(text="CONFIRM POSTING", on_release=lambda x: self.record_or_overwrite_payment(student_id, current_bbf_amount))
            ]
        )
        self.payment_dialog.open()


    def on_term_selected(self, new_term_selection):
        app = MDApp.get_running_app()
        state = app.get_current_state()
        current_session = state['session_name']

        app.db.execute("UPDATE current_app_state SET term_name = ? WHERE id = 1", (new_term_selection,))
        app.db.commit()

        # Fetch students and refresh state
        students = app.db.fetchall("SELECT id FROM students WHERE session_name = ?", (current_session,))
        self.refresh_dashboard_state()


    def open_class_fee_specification_modal(self):
        if self.admin_dialog: self.admin_dialog.dismiss()
        self.class_fee_inputs_map = {}
        scroll_container = ScrollView(size_hint=(1, None), height=250)
        grid_content = MDGridLayout(cols=1, spacing="10dp", size_hint_y=None)
        grid_content.bind(minimum_height=grid_content.setter('height'))
        
        for c_name in DEFAULT_CLASSES:
            row_box = MDBoxLayout(orientation="horizontal", size_hint_y=None, height="48dp", spacing="15dp")
            class_lbl = MDTextField(text=c_name, size_hint_x=0.4, readonly=True)
            fee_txt_input = MDTextField(hint_text="Term Bill (₦)", input_filter="float", size_hint_x=0.6, text="33500.0")
            row_box.add_widget(class_lbl)
            row_box.add_widget(fee_txt_input)
            grid_content.add_widget(row_box)
            self.class_fee_inputs_map[c_name] = fee_txt_input
            
        scroll_container.add_widget(grid_content)
        outer_layout = MDBoxLayout(orientation="vertical", spacing="8dp", size_hint_y=None, height="340dp")
        self.new_session_code_input = MDTextField(hint_text="New Target Session Title Label Code (e.g., 2026/2027)")
        outer_layout.add_widget(self.new_session_code_input)
        outer_layout.add_widget(scroll_container)
        
        self.rollover_fee_dialog = MDDialog(
            title="Configure Target Specific Class Fees",
            type="custom", content_cls=outer_layout,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda x: self.rollover_fee_dialog.dismiss()),
                MDFillRoundFlatButton(text="BUILD SESSIONS", on_release=lambda x: self.execute_session_rollover())
            ]
        )
        self.rollover_fee_dialog.open()



    def open_initial_bbf_setup(self):
        """
        Triggers an instant-load setup dialog to confirm initial B/F balances.

        Fetches:
            - Student information
            - School fee amount from students.fee_balance
            - Current BBF amount from fees.bal_bf

        Uses an internal RecycleView to smoothly manage 180+ student records.
        """

        app = MDApp.get_running_app()

        # ---------------------------------------------------------
        # GET CURRENT SESSION / TERM
        # ---------------------------------------------------------
        state = app.get_current_state()

        current_term = state.get('term_name', 'TERM 1')
        current_session = state.get('session_name')

        if not current_session:
            print("[ERROR] No current session found.")
            return

        print(
            f"[UI TRIGGER] Initializing/Reviewing BBF for "
            f"Session: {current_session}, Term: {current_term}"
        )
        
        
        try: 
            student_fee_rows = app.db.fetchall(""" SELECT id, fee_balance FROM students """)
            
        except Exception as e: 
            print(f"[DB STUDENT FEE ERROR] {e}") 
            return 
        
        student_fee_map = {} 
        for row in student_fee_rows:
            student_id = str(row["id"])
            fee_balance = float(row["fee_balance"] or 0.0) 
           
            
        try: 
            fee_balance = float(row["fee_balance"] or 0.0) 
        except (TypeError, ValueError): 
            fee_balance = 0.0 
        student_fee_map[student_id] = fee_balance
        print(f"[INFO] Loaded school fee balances for " f"{len(student_fee_map)} students.")


        
        # ---------------------------------------------------------
        # FETCH STUDENT LEDGER INFORMATION
        # ---------------------------------------------------------
        try:
            ledger_rows = app.db.fetchall("""
                SELECT
                    f.*,
                    s.name AS student_name,
                    s.class_name AS assign_class,
                    s.fee_balance AS school_fee
                FROM fees f
                JOIN students s
                    ON f.student_id = s.id
                WHERE f.session_name = ?
                AND f.term = ?
                ORDER BY
                    s.class_name ASC,
                    s.name ASC
            """, (current_session, current_term))

        except Exception as e:
            print(f"[DB FETCHALL ERROR] {e}")
            return

        # ---------------------------------------------------------
        # NO RECORDS FOUND
        # ---------------------------------------------------------
        if not ledger_rows:
            print(
                f"[INFO] No student ledger profiles found for "
                f"{current_session} {current_term}"
            )
            return

        print(
            f"[INFO] Loaded {len(ledger_rows)} student ledger records."
        )

        # ---------------------------------------------------------
        # BUILD RECYCLEVIEW
        # ---------------------------------------------------------
        self.bbf_rv = RecycleView(
            size_hint=(1, None),
            size=(app.root.width, dp(620))
        )

        rv_box = RecycleBoxLayout(
            orientation='vertical',
            default_size=(None, dp(55)),
            default_size_hint=(1, None),
            size_hint_y=None,
            spacing=dp(5)
        )

        rv_box.bind(
            minimum_height=rv_box.setter('height')
        )

        self.bbf_rv.add_widget(rv_box)

        self.bbf_rv.viewclass = 'BBFSetupRow'

        # ---------------------------------------------------------
        # PREPARE RECYCLEVIEW DATA
        # ---------------------------------------------------------
        rv_data_list = []

        for row in ledger_rows:

            # Current BBF / Brought Forward
            carried_bbf = float(
                row['bal_bf'] or 0.0
            )

            # School fee
            school_fee = float(
                row['school_fee'] or 0.0
            )

            rv_data_list.append({
                "student_id": str(row['student_id']),

                "student_name": str(
                    row['student_name'] or ''
                ),

                "bbf_text": f"{carried_bbf:.2f}",

                "school_fee_text": f"{school_fee:.2f}",
            })
            print(school_fee)

        # ---------------------------------------------------------
        # ASSIGN DATA TO RECYCLEVIEW
        # ---------------------------------------------------------
        self.bbf_rv.data = rv_data_list

        # ---------------------------------------------------------
        # OPEN BBF CONFIRMATION DIALOG
        # ---------------------------------------------------------
        self.bbf_dialog = MDDialog(
            title=f"Confirm Carryover BBF for {current_session}",

            type="custom",

            size_hint=(.5, .5),

            auto_dismiss=False,

            content_cls=self.bbf_rv,

            buttons=[
                MDFlatButton(
                    text="DISMISS",
                    on_release=lambda x:
                        self.bbf_dialog.dismiss()
                ),

                MDFillRoundFlatButton(
                    text="SAVE & CONFIRM BALANCES",
                    on_release=lambda x:
                        self.save_initial_bbf_values(
                            current_term,
                            current_session
                        )
                )
            ]
        )

        self.bbf_dialog.open()



    def prompt_approval(self):
        self.auth_pass_input = MDTextField(hint_text="Enter Admin Verification Password", password=True)
        self.auth_dialog = MDDialog(
            title=f"Admin Password:",
            type="custom", content_cls=self.auth_pass_input,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda x: self.auth_dialog.dismiss()),
                MDFillRoundFlatButton(text="CONTINUE", on_release=lambda x: self.process_cashbook_approval())
            ]
        )
        self.auth_dialog.open()



    def save_initial_bbf_values(self, current_term, current_session):
        """
        Saves Beginning Balance Forward (B/F) values.

        IMPORTANT:
            Only records whose B/F value actually changed are updated
            and marked with synced = 0.

            Unchanged records remain synced = 1 and are not uploaded again.
        """

        app = MDApp.get_running_app()
        timestamp_string = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if not hasattr(self, 'bbf_rv') or not self.bbf_rv.data:
            if hasattr(self, 'bbf_dialog') and self.bbf_dialog:
                self.bbf_dialog.dismiss()
            return

        changed_count = 0
        unchanged_count = 0

        for row_data in self.bbf_rv.data:

            stu_id = row_data.get('student_id')
            raw_val = row_data.get('bbf_text', '')
            raw_fee = row_data.get('school_fee_text', '')

            if not stu_id:
                continue

            # ---------------------------------------------------------
            # CONVERT INPUT VALUES
            # ---------------------------------------------------------
            try:
                bbf_value = float(raw_val) if str(raw_val).strip() else 0.0
            except (ValueError, TypeError):
                bbf_value = 0.0

            try:
                fee_value = float(raw_fee) if str(raw_fee).strip() else 0.0
            except (ValueError, TypeError):
                fee_value = 0.0

            # ---------------------------------------------------------
            # GET CURRENT DATABASE VALUE
            # ---------------------------------------------------------
            existing_row = app.db.fetchone(
                """
                SELECT
                    id,
                    bal_bf,
                    synced
                FROM fees
                WHERE student_id = ?
                AND term = ?
                AND session_name = ?
                LIMIT 1
                """,
                (
                    stu_id,
                    current_term,
                    current_session
                )
            )

            # ---------------------------------------------------------
            # NO DATABASE RECORD
            # ---------------------------------------------------------
            if not existing_row:

                print(
                    f"[BBF WARNING] No fees record found for "
                    f"student {stu_id}, "
                    f"{current_session}, {current_term}"
                )

                continue

            existing_bbf = existing_row["bal_bf"]

            try:
                existing_bbf = float(existing_bbf or 0.0)
            except (ValueError, TypeError):
                existing_bbf = 0.0

            # ---------------------------------------------------------
            # CHECK WHETHER VALUE ACTUALLY CHANGED
            # ---------------------------------------------------------
            if abs(existing_bbf - bbf_value) < 0.00001:

                unchanged_count += 1

                continue

            # ---------------------------------------------------------
            # VALUE CHANGED
            # ---------------------------------------------------------
            print(
                f"[BBF CHANGE] Student: {stu_id} | "
                f"Old: ₦{existing_bbf:,.2f} | "
                f"New: ₦{bbf_value:,.2f}"
            )

            # ---------------------------------------------------------
            # UPDATE ONLY THE CHANGED RECORD
            # ---------------------------------------------------------
            result = app.db.execute(
                """
                UPDATE fees
                SET
                    bal_bf = ?,
                    synced = 0
                WHERE student_id = ?
                AND term = ?
                AND session_name = ?
                """,
                (
                    bbf_value,
                    stu_id,
                    current_term,
                    current_session
                )
            )

            if result is None:
                print(
                    f"[BBF ERROR] Failed updating fees record "
                    f"for student {stu_id}"
                )
                continue

            # ---------------------------------------------------------
            # AUDIT ONLY THE CHANGED RECORD
            # ---------------------------------------------------------
            log_msg = (
                "Session Setup: "
                f"Starting B/F changed from "
                f"₦{existing_bbf:,.2f} to "
                f"₦{bbf_value:,.2f}"
            )

            audit_result = app.db.execute(
                """
                INSERT INTO sync_audit_ledger
                (
                    student_id,
                    field_altered,
                    previous_value,
                    current_value,
                    timestamp
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    stu_id,
                    "bal_bf",
                    f"{existing_bbf:.2f}",
                    f"{bbf_value:.2f}",
                    timestamp_string
                )
            )

            if audit_result is None:
                print(
                    f"[BBF WARNING] Audit entry failed for "
                    f"student {stu_id}"
                )

            changed_count += 1

        # -------------------------------------------------------------
        # COMMIT
        # -------------------------------------------------------------
        app.db.commit()

        print(
            f"[BBF SAVE COMPLETE] "
            f"Changed: {changed_count} | "
            f"Unchanged: {unchanged_count}"
        )

        # -------------------------------------------------------------
        # CLOSE DIALOG
        # -------------------------------------------------------------
        if hasattr(self, 'bbf_dialog') and self.bbf_dialog:
            self.bbf_dialog.dismiss()

        # -------------------------------------------------------------
        # REFRESH DASHBOARD
        # -------------------------------------------------------------
        if hasattr(self, 'fetch_all_student_ledgers'):
            self.check_and_initialize_dashboard_state()
            self.fetch_all_student_ledgers()



    def refresh_text_field_values_on_delete_confirmation(self, row_obj):
        self.target_delete_student_id = row_obj.student_id
        self.delete_dialog = MDDialog(
            title="Delete Student Record?",
            text=f"Are you completely sure you want to permanently erase student {row_obj.student_name} ({row_obj.student_id}) from the database registers?",
            buttons=[
                MDFlatButton(text="ABORT", on_release=lambda x: self.delete_dialog.dismiss()),
                MDFillRoundFlatButton(text="ERASE DATA", md_bg_color=[0.8, 0.2, 0.2, 1], on_release=lambda x: self.execute_student_deletion())
            ]
        )
        self.delete_dialog.open()


    def verify_student_deletion_intent(self, student_id, student_name, rv_index):
        """
        Triggers a secure, non-destructive confirmation dialog box 
        before executing the destructive SQL transaction.
        """
        self.deletion_dialog = MDDialog(
            title="⚠️ Confirm Permanent Deletion",
            text=f"Are you absolutely sure you want to remove {student_name} ({student_id})?\n\n"
                 "This will permanently wipe their student profile and all associated "
                 "fee ledger data. This action cannot be undone.",
            buttons=[
                MDFlatButton(
                    text="CANCEL",
                    on_release=lambda x: self.deletion_dialog.dismiss()
                ),
                MDRaisedButton(
                    text="DELETE FOREVER",
                    md_bg_color=[0.85, 0.2, 0.2, 1],  # Alert Red
                    on_release=lambda x: self.execute_atomic_student_deletion(student_id, rv_index)
                )
            ]
        )
        self.deletion_dialog.open()


    def execute_atomic_student_deletion(self, student_id, rv_index):
        """
        Executes a secure atomic transaction to clean out student metadata 
        and parallel fee tables, updating memory workspaces cleanly.
        """
        app = MDApp.get_running_app()
        
        try:
            # 1. Open an atomic pipeline transaction block
            app.db.execute("BEGIN TRANSACTION;")

            # 2. Delete fee ledger associations linked to the target key
            app.db.execute("DELETE FROM fees WHERE student_id = ?;", (student_id,))

            # 3. Clean out primary registration identification profile row
            app.db.execute("DELETE FROM students WHERE id = ?;", (student_id,))

            # 4. Commit changes to disk safely
            app.db.commit()
            MDSnackbar(MDLabel(text=f"[SQL TRANSACTION SUCCESS] Deleted student key: {student_id}"), size_hint=(.5, 1)).open()
            print(f"[SQL TRANSACTION SUCCESS] Deleted student key: {student_id}")

        except Exception as e:
            # Rollback cancels changes if anything goes wrong (e.g., locked database file)
            app.db.execute("ROLLBACK;")
            print(f"[CRITICAL TRANSACTION FAILURE] Deletion aborted & rolled back: {e}")
            self.deletion_dialog.dismiss()
            self.show_alert_dialog("System Error", "Failed to delete student from the local database.")
            return

        # 5. Mutate active memory arrays so the UI updates instantly without restarting
        if rv_index < len(self.ids.finance_rv.data):
            self.ids.finance_rv.data.pop(rv_index)
        
        self.deletion_dialog.dismiss()
        
        MDSnackbar(MDLabel(text=f"Student {student_id} was successfully removed from the system."), size_hint=(.5, 1)).open()
        self.fetch_all_student_ledgers()



class ClassSectionHeaderRow(MDCard):
    class_title = StringProperty("")
    pupil_count = StringProperty("0 Pupils")
    expected_bill = StringProperty("₦0.00")
    credits_collected = StringProperty("₦0.00")
    credit_balance = StringProperty("₦0.00")



class SessionManager:
    
    # =========================
    # CREATE SESSION & PROMOTE
    # =========================
    def create_new_session(self,session_name, term):
        app = MDApp.get_running_app()
        
        try:
            # 1. Create the new session
            app.db.execute("""
                INSERT INTO sessions (session_name, current_term)
                VALUES (?, ?)
            """, (session_name, term))
            
            # 2. Automatically move students up to the next class
            self.move_students_up()
            
            # 3. Commit the transaction to save all changes
            app.db.commit()
            print(f"✅ Successfully created session {session_name} and promoted students.")
            
        except Exception as e:
            app.db.rollback()
            print(f"❌ [DB ERROR] Failed to create session or promote students: {e}")

    # =========================
    # PROMOTE STUDENTS
    # =========================
    def move_students_up(session_name, term):
        app = MDApp.get_running_app()

        # Define the progression path
        mapping = {
            "Basic 1": "Basic 2",
            "Basic 2": "Basic 3",
            "Basic 3": "Basic 4",
            "Basic 4": "Basic 5",
            "Basic 5": "Basic 6",
            "JSS1": "JSS2",
            "JSS2": "JSS3",
            "SS1": "SS2",
            "SS2": "SS3"
        }

        # Fetch all current students
        students = app.db.fetchall("SELECT id, class_name FROM students")

        if not students:
            return

        # Loop through and update classes based on the mapping
        for student_id, current_class in students:
            if current_class in mapping:
                app.db.execute("""
                    UPDATE students
                    SET class_name=?
                    WHERE id=?
                """, (mapping[current_class], student_id))      
      
      
      
class SubjectManager:
      
    def show_school_subjects():
        app = MDApp.get_running_app()

        subjects = app.db.fetchall("""
            SELECT subject_name
            FROM subjects
            ORDER BY subject_name ASC
        """)

        print("\n" + "=" * 60)
        print("📚 SCHOOL SUBJECTS")
        print("=" * 60)

        if not subjects:
            print("NO SUBJECTS FOUND")
            return

        for index, row in enumerate(subjects, start=1):
            print(f"{index}. {row[0]}")

        print("=" * 60 + "\n")
        

    # =====================================
    # ADD SUBJECT TO SCHOOL
    # =====================================
    def add_subject_to_school(self, subject_name):
        app = MDApp.get_running_app()

        subject_name = subject_name.strip().upper()

        app.db.execute("""
            INSERT OR IGNORE INTO subjects(subject_name)
            VALUES (?)
        """, (subject_name,))

        print(f"✅ SUBJECT ADDED TO SCHOOL: {subject_name}")
        app.db.commit()

    # =====================================
    # REMOVE SUBJECT FROM SCHOOL
    # =====================================
    def remove_subject_from_school(self, subject_name):
        app = MDApp.get_running_app()

        subject_name = subject_name.strip().upper()

        # remove from subjects table
        app.db.execute("""
            DELETE FROM subjects
            WHERE subject_name = ?
        """, (subject_name,))

        # remove from class subjects
        app.db.execute("""
            DELETE FROM class_subjects
            WHERE subject_name = ?
        """, (subject_name,))

        # remove from student scores
        app.db.execute("""
            DELETE FROM student_scores
            WHERE subject = ?
        """, (subject_name,))

        print(f"✅ SUBJECT REMOVED FROM SCHOOL: {subject_name}")
        app.db.commit()

    # =====================================
    # SHOW SUBJECTS IN CLASS
    # =====================================
    def show_class_subjects(self, class_name):
        app = MDApp.get_running_app()

        class_name = class_name.strip().upper()

        subjects = app.db.fetchall("""
            SELECT DISTINCT subject
            FROM student_scores
            WHERE UPPER(class_name) = ?
            ORDER BY subject ASC
        """, (class_name,))

        print("\n" + "=" * 60)
        print(f"📘 SUBJECTS FOR {class_name}")
        print("=" * 60)

        if not subjects:
            print("NO SUBJECTS FOUND")
            return

        for index, row in enumerate(subjects, start=1):
            print(f"{index}. {row[0]}")

        print("=" * 60 + "\n")

    # =====================================
    # ADD SUBJECT TO CLASS
    # =====================================
    def add_subject_to_class(
        self,
        class_name,
        subject_name,
        session="2025-2026",
        term="TERM 1"
    ):
        app = MDApp.get_running_app()

        class_name = class_name.strip().upper()
        subject_name = subject_name.strip().upper()

        # ---------------------------------
        # add to school subjects
        # ---------------------------------
        app.db.execute("""
            INSERT OR IGNORE INTO subjects(subject_name)
            VALUES (?)
        """, (subject_name,))

        # ---------------------------------
        # add to class_subjects
        # ---------------------------------
        app.db.execute("""
            INSERT OR IGNORE INTO class_subjects(
                class_name,
                subject_name,
                teacher_id
            )
            VALUES (?, ?, ?)
        """, (
            class_name,
            subject_name,
            None
        ))

        # ---------------------------------
        # get all students in class
        # ---------------------------------
        students = app.db.fetchall("""
            SELECT id, name
            FROM students
            WHERE UPPER(class_name) = ?
        """, (class_name,))

        # ---------------------------------
        # add empty subject score
        # for every student
        # ---------------------------------
        for student in students:

            student_id = student[0]
            student_name = student[1]

            exists = app.db.fetchone("""
                SELECT id
                FROM student_scores
                WHERE student_id = ?
                AND subject = ?
                AND term = ?
                AND session = ?
            """, (
                student_id,
                subject_name,
                term,
                session
            ))

            if exists:
                continue

            app.db.execute("""
                INSERT INTO student_scores(
                    student_id,
                    student_name,
                    subject,
                    term,
                    class_name,
                    test1,
                    test2,
                    exam,
                    total,
                    grade,
                    session,
                    synced
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                student_id,
                student_name,
                subject_name,
                term,
                class_name,
                0.0,
                0.0,
                0.0,
                0.0,
                "F",
                session
            ))

        print(f"✅ SUBJECT ADDED TO CLASS: {subject_name}")

    # =====================================
    # REMOVE SUBJECT FROM CLASS
    # =====================================
    def remove_subject_from_class(
        self,
        class_name,
        subject_name
    ):
        app = MDApp.get_running_app()

        class_name = class_name.strip().upper()
        subject_name = subject_name.strip().upper()

        # ---------------------------------
        # remove from class_subjects
        # ---------------------------------
        app.db.execute("""
            DELETE FROM class_subjects
            WHERE UPPER(class_name) = ?
            AND subject_name = ?
        """, (
            class_name,
            subject_name
        ))

        # ---------------------------------
        # remove from student scores
        # ---------------------------------
        app.db.execute("""
            DELETE FROM student_scores
            WHERE UPPER(class_name) = ?
            AND subject = ?
        """, (
            class_name,
            subject_name
        ))

        print(f"✅ SUBJECT REMOVED FROM CLASS: {subject_name}")
        app.db.commit()

    # =====================================
    # ASSIGN SUBJECT TO TEACHER
    # =====================================
    def assign_subject_to_teacher(
        self,
        class_name,
        subject_name,
        teacher_id
    ):
        app = MDApp.get_running_app()

        class_name = class_name.strip().upper()
        subject_name = subject_name.strip().upper()

        # verify teacher exists
        teacher = app.db.fetchone("""
            SELECT id, name
            FROM staff
            WHERE id = ?
        """, (teacher_id,))

        if not teacher:
            print("❌ Teacher not found")
            return

        # check if subject/class exists
        exists = app.db.fetchone("""
            SELECT id
            FROM class_subjects
            WHERE UPPER(class_name) = ?
            AND subject_name = ?
        """, (
            class_name,
            subject_name
        ))

        if exists:

            app.db.execute("""
                UPDATE class_subjects
                SET teacher_id = ?
                WHERE UPPER(class_name) = ?
                AND subject_name = ?
            """, (
                teacher_id,
                class_name,
                subject_name
            ))

        else:

            app.db.execute("""
                INSERT INTO class_subjects(
                    class_name,
                    subject_name,
                    teacher_id
                )
                VALUES (?, ?, ?)
            """, (
                class_name,
                subject_name,
                teacher_id
            ))

        print(
            f"✅ {teacher[1]} ASSIGNED TO "
            f"{subject_name} ({class_name})"
        )
        app.db.commit()

    # =====================================
    # ASSIGN CLASS TO TEACHER
    # =====================================
    def assign_class_to_teacher(
        self,
        class_name,
        teacher_id
    ):
        app = MDApp.get_running_app()

        class_name = class_name.strip().upper()

        teacher = app.db.fetchone("""
            SELECT id, name
            FROM staff
            WHERE id = ?
        """, (teacher_id,))

        if not teacher:
            print("❌ Teacher not found")
            return

        app.db.execute("""
            UPDATE staff
            SET class_assigned = ?
            WHERE id = ?
        """, (
            class_name,
            teacher_id
        ))

        print(
            f"✅ CLASS {class_name} "
            f"ASSIGNED TO {teacher[1]}"
        )
        app.db.commit()


    def get_class_scores(
        self,
        class_name,
        term=None,
        session=None
    ):
        app = MDApp.get_running_app()

        query = """

            SELECT

                student_name,
                subject,

                test1,
                test2,
                exam,

                total,
                grade

            FROM student_scores

            WHERE class_name=?

        """
        params = [class_name]

        if term:

            query += " AND term=?"
            params.append(term)

        if session:

            query += " AND session=?"
            params.append(session)

        query += """

            ORDER BY
            student_name,
            subject

        """
        
        return app.db.fetchall(
            query,
            tuple(params)
        )




class AuditLogCard(MDCard):
    timestamp = StringProperty("")
    details = StringProperty("")
    meta = StringProperty("")



class FinanceAuditScreen(MDScreen):
    
    def on_enter(self):
        """Fetch and populate students when screen is displayed."""
        self.refresh_audit_logs_viewport()


    
    def refresh_audit_logs_viewport(self):
        if 'audit_rv' not in self.ids: return
        app = MDApp.get_running_app()
        try:
            log_entries = app.db.fetchall("SELECT l.*, s.name as student_name FROM sync_audit_ledger l LEFT JOIN students s ON l.student_id = s.id ORDER BY l.id DESC LIMIT 30")
        except Exception:
            log_entries = []
        self.formatted_logs = []
        for log in log_entries:
            p_name = str(log["student_name"]).title() if log["student_name"] else "System Matrix"
            self.formatted_logs.append({
                "timestamp": str(log["timestamp"]),
                "details": f"[{p_name}] {str(log['field_altered'])}",
                "meta": f"{str(log['previous_value'])} -> {str(log['current_value'])}"
            })
        self.ids.audit_rv.data = self.formatted_logs



    def filter_audit_records(self, search_date=""):
        if 'audit_rv' not in self.ids: return
        query = search_date.strip().lower()
        if not query:
            self.ids.audit_rv.data = self.formatted_logs
        else:
            filtered_list = []
           # print(self.formatted_logs)
            for item in self.formatted_logs:
                if query in item["details"].lower() or query in item["timestamp"].lower():
                    filtered_list.append(item)
            cleaned_view_list = []
            for idx, item in enumerate(filtered_list):
               # print(idx,item)
                if idx + 1 < len(filtered_list) and filtered_list[idx + 1]:
                    cleaned_view_list.append(item)
                else:
                    cleaned_view_list.append(item)
            self.ids.audit_rv.data = cleaned_view_list




class TeacherRootWindowManager(ScreenManager):
    pass



class DashboardScreen(MDScreen):
    announcement_event = None

    def on_enter(self, *args):
        super().on_enter(*args)
        """Triggers data loading and starts auto-slide on screen view."""
        
        self.load_dashboard_data()
        self.calculate_overall_academic_performance()
        self.load_kpi_cards()
        #self.update_kpis()
        self.start_announcement_auto_loop()

    def on_leave(self):
        """Stops the timer when navigating away to conserve resources."""
        self.stop_announcement_auto_loop()




    def setup_attendance_screen(self):
        app = MDApp.get_running_app()
        
        # 1. Safely grab the role from your existing session state
        state = app.get_current_state() or {}
        role = (state.get('user_role') or '').upper()

        # 2. Fix the ID lookup
        try:
            nav_item = app.root.ids.attendance_nav_item
        except AttributeError:
            print("DEBUG: Could not find 'attendance_nav_item' in app.root.ids")
            print("DEBUG: Available IDs are:", app.root.ids.keys())
            return 
        
        # 3. Inject the correct screen based on the evaluated role
        if "CLASS TEACHER" in role:
            if not any(isinstance(child, AttendanceScreen) for child in nav_item.children):
                nav_item.clear_widgets()
                
                # --- FIX: Instantiate the screen first, then add it ---
                attendance_screen = AttendanceScreen(id="attendance_screen")
                nav_item.add_widget(attendance_screen)
                
                # Note: Kivy will automatically call on_enter() when the screen is displayed. 
                # If you absolutely must trigger it immediately, call it on the instance:
                # attendance_screen.on_enter()
        else:
            if not any(isinstance(child, StaffAttendanceScreen) for child in nav_item.children):
                nav_item.clear_widgets()
                nav_item.add_widget(StaffAttendanceScreen(id="staff_attendance_screen"))



    def get_id_widget(self, widget_id):
        """Safely fetches and validates a widget from self.ids."""
      
        if widget_id in self.ids:
            proxy = self.ids[widget_id]
            try:
                # Force dereference to check if the underlying object is still alive
                bool(proxy)
                return proxy
            except ReferenceError:
                # The widget was destroyed; return None safely
                return None
        return None
        


    def start_announcement_auto_loop(self):
        """Starts or resets the 10-second automatic loop."""
        self.stop_announcement_auto_loop()
        self.announcement_event = Clock.schedule_interval(
            self.advance_announcement, 10.0
        )

    def stop_announcement_auto_loop(self):
        """Cancels scheduled updates."""
        if self.announcement_event:
            self.announcement_event.cancel()
            self.announcement_event = None

    def advance_announcement(self,dt):
        """Automatically transitions to the next slide."""
        if "ann_carousel" in self.ids:
            self.ids.ann_carousel.load_next(mode="next")

    def manual_next(self):
        """Handles manual right arrow tap and resets timer."""
        if "ann_carousel" in self.ids:
            self.ids.ann_carousel.load_next()
        self.start_announcement_auto_loop()

    def manual_previous(self):
        """Handles manual left arrow tap and resets timer."""
        if "ann_carousel" in self.ids:
            self.ids.ann_carousel.load_previous()
        self.start_announcement_auto_loop()

    

    def load_dashboard_data(self):
        app = MDApp.get_running_app()
        state = app.get_current_state()
        # =========================================================================
        # 1. SET USERNAME TO logger_name
        # =========================================================================
        
        
        username = state.get('username') or getattr(app, "admin_name", None)
   

        # Fallback to DB query if session state is not populated
        if not username:
            try:
                state_row = app.db.fetchone(
                    "SELECT user_name FROM current_app_state ORDER BY logged_user_id DESC LIMIT 1"
                )
                if state_row:
                    username = state_row[0] if isinstance(state_row, (tuple, list)) else state_row.get('username')
                    
            except Exception as e:
                print(f"[ERROR] Failed to retrieve session username: {e}")

        if "logger_name" in self.ids:
            self.ids.logger_name.text = username if username else "User"

        self.load_header_photo(username)
        self.load_announcements()

        # =========================================================================
        # 2. LOAD STUDENT COUNT TO dash_total_students
        # =========================================================================
        
        role, user_class, subjects_assigned = get_teacher_context()
      
        try:
            # Filter student count by class if logged-in user is a CLASS TEACHER
            if role == "CLASS TEACHER" and user_class:
                count_row = app.db.fetchone(
                    "SELECT COUNT(*) FROM students WHERE UPPER(class_name) = ?", 
                    (user_class,)
                )
                total_students = count_row[0] if count_row else 0
             
            elif role == "SUBJECT TEACHER" and subjects_assigned:
                teacher_classes = sorted(list({item['class'].upper() for item in subjects_assigned if 'class' in item}))
                
                count_row = app.db.fetchone(
                    "SELECT COUNT(*) FROM students WHERE UPPER(class_name) = ?", 
                    (teacher_classes[0],)
                )
                total_students = count_row[0] if count_row else 0
                            
            else:
                # Load overall student count for Admin / General Staff
                count_row = app.db.fetchone("SELECT COUNT(*) FROM students")
                total_students = count_row[0] if count_row else 0

            

            if "dash_total_students" in self.ids:
                self.ids.dash_total_students.text = str(total_students)
   

        except Exception as e:
            print(f"[ERROR] Failed to load student count: {e}")
            if "dash_total_students" in self.ids:
                self.ids.dash_total_students.text = "0"

    
    
        self.subject_content = []
    
        try:
            
            
            if role == "SUBJECT TEACHER" and subjects_assigned:
                self.ids.dash_total_subjects.text = str(len(subjects_assigned))
            
                        
            if role == "CLASS TEACHER":
                subjects = app.db.fetchall("""
                    SELECT DISTINCT subject_name FROM class_subjects WHERE UPPER(class_name) = ?
                    UNION
                    SELECT DISTINCT subject FROM student_scores WHERE UPPER(class_name) = ?
                    ORDER BY subject_name ASC
                """, (user_class.upper(), user_class.upper()))
                
                for row in subjects:
                    self.subject_content.append(row[0])
                    
            
                self.ids.dash_total_subjects.text = str(len(self.subject_content))
               
                                       
            if "ADMIN" in role:
                subjects = app.db.fetchall("SELECT subject_name FROM subjects ORDER BY subject_name ASC")
                
                for row in subjects:
                    self.subject_content.append(row[0])
                    
            
                self.ids.dash_total_subjects.text = str(len(self.subject_content))
                
                            
            

        except Exception as e:
            print(f"[DB ERROR] Could not load subjects into dialog: {e}")
    
    

    def load_header_photo(self, username):
        """Shows the logged-in teacher's cloud picture (initial letter when offline)."""
        app = MDApp.get_running_app()
        photo = ""
        try:
            state = app.get_current_state() or {}
            uid = state.get("logged_user_id")
            if uid and not app.get_chat_user_key().startswith("admin:"):
                row = app.db.fetchone("SELECT photo_url FROM staff WHERE id = ?", (uid,))
                photo = (row[0] if row and row[0] else "")
        except Exception as e:
            print(f"[PHOTO] Header photo lookup failed: {e}")
        if "logger_photo" in self.ids:
            self.ids.logger_photo.letter = (username or "U")[:1].upper()
            self.ids.logger_photo.photo_url = photo

    def load_announcements(self):
        """Fills the carousel with announcements flagged for teachers; admins get an edit button."""
        app = MDApp.get_running_app()
        role, _, _ = get_teacher_context()
        is_admin = "ADMIN" in role
        if "ann_edit_btn" in self.ids:
            self.ids.ann_edit_btn.opacity = 1 if is_admin else 0
            self.ids.ann_edit_btn.disabled = not is_admin
        if "ann_carousel" not in self.ids:
            return

        rows = app.db.fetchall(
            "SELECT title, body FROM announcements "
            "WHERE show_teachers = 1 AND COALESCE(deleted, 0) = 0 ORDER BY id DESC"
        )
        carousel = self.ids.ann_carousel
        for slide in list(carousel.slides):      # clear_widgets() would leave stale slides
            carousel.remove_widget(slide)

        if not rows:
            carousel.add_widget(self._announcement_slide("", "No announcements right now."))
        for row in rows:
            carousel.add_widget(self._announcement_slide(row["title"] or "", row["body"] or ""))
        carousel.index = 0

    @staticmethod
    def _announcement_slide(title, body):
        slide = MDBoxLayout(orientation="vertical", padding=[0, 0, dp(8), 0], spacing=dp(2))
        if title:
            slide.add_widget(
                MDLabel(
                    text=title,
                    bold=True,
                    font_style="Subtitle2",
                    size_hint_y=None,
                    height=dp(22),
                    shorten=True,
                    shorten_from="right",
                )
            )
        slide.add_widget(
            MDLabel(text=body, halign="left", theme_text_color="Secondary", font_style="Body2")
        )
        return slide

    def load_kpi_cards(self):
        """Injects custom KPI cards directly into the kpi_rv RecycleView."""
        print("okkkk")
        
        kpi_rv = self.get_id_widget('kpi_rv')
        if not kpi_rv:
            print("wahala")
            return

        try:
            kpi_rv.data = [
                {"viewclass": "AcademicKPICard"},
                {"viewclass": "AttendanceKPICard"},
                {"viewclass": "StemKPICard"}
            ]
            kpi_rv.refresh_from_data()
            print(kpi_rv)
        except Exception as e:
            print(f"[UI ERROR] Failed to load KPI Cards: {e}")
       
    
    
    def open_students(self):
        # self.manager refers to the 'dashboard_sm' inner ScreenManager
        self.manager.transition.direction = 'left'
        self.manager.current = 'students_subpage'


    def open_subjects(self):
        self.manager.transition.direction = 'left'
        self.manager.current = 'subjects_subpage'
        
         
    def update_kpis(self):
        """Executes the calculation functions and pushes data to UI."""
        # 1. Fetch raw calculated values
        
        role, user_class, _ = get_teacher_context()
        
        att_rate = "0.0%"
        #att_rate = self.calculate_staff_attendance(self.staff_name, self.staff_id)
        perf_data = self.calculate_class_subject_performance(role, user_class, self.staff_subjects)
        
        # 2. Set string properties (Optional, if still used elsewhere in KV)
        self.attendance_score = f"{att_rate:.1f}%"
        self.academic_performance = f"{perf_data['overall']:.1f}%"

        # 3. Directly update the circular layout widgets
        self.connect_circular_layout_objects(att_rate, perf_data)
     
     
    def connect_circular_layout_objects(self, attendance_rate, performance_data):
        """Binds calculated stats to CircularStatWidget instances in KV layout."""

        if isinstance(performance_data, dict):
            t1_rate = performance_data.get("t1", 0.0)
            t2_rate = performance_data.get("t2", 0.0)
            t3_rate = performance_data.get("t3", 0.0)
            overall_perf = performance_data.get("overall", 0.0)
        else:
            t1_rate = t2_rate = t3_rate = overall_perf = float(performance_data or 0.0)

        # 1. Staff Attendance Circular Widgets
        attendance_ids = ["attendance_score", "staff_attendance_stat", "attendance_circle", "staff_attendance_circle"] #[cite: 12]
        for widget_id in attendance_ids: #[cite: 12]
            if widget_id in self.ids: #[cite: 12]
                widget = self.ids[widget_id] #[cite: 12]
                if hasattr(widget, "value_num"): #[cite: 12]
                    widget.value_num = attendance_rate #[cite: 12]
                if hasattr(widget, "value_text"): #[cite: 12]
                    widget.value_text = f"{attendance_rate:.1f}%" #[cite: 12]

        # 2. Overall Class/Subject Delivery Circular Widgets[cite: 12]
        overall_ids = [ 
            "academic_performance", "class_performance_stat", "subject_performance_stat", #[cite: 12]
            "academic_stat", "academic_circle", "performance_circle", "overall_delivery_stat" #[cite: 12]
        ]
        for widget_id in overall_ids: #[cite: 12]
            if widget_id in self.ids: #[cite: 12]
                widget = self.ids[widget_id] #[cite: 12]
                if hasattr(widget, "value_num"): #[cite: 12]
                    widget.value_num = overall_perf #[cite: 12]
                if hasattr(widget, "value_text"): #[cite: 12]
                    widget.value_text = f"{overall_perf:.1f}%" #[cite: 12]
                    
        print(overall_perf,attendance_rate)

        # 3. Term-Specific Delivery Circular Widgets (Term 1, 2, 3)[cite: 12]
        term_widget_mappings = [ #[cite: 12]
            (["t1_stat", "term1_stat", "t1_delivery", "term1_delivery", "delivery_t1"], t1_rate), #[cite: 12]
            (["t2_stat", "term2_stat", "t2_delivery", "term2_delivery", "delivery_t2"], t2_rate), #[cite: 12]
            (["t3_stat", "term3_stat", "t3_delivery", "term3_delivery", "delivery_t3"], t3_rate) #[cite: 12]
        ]

        for widget_ids, val in term_widget_mappings: #[cite: 12]
            for widget_id in widget_ids: #[cite: 12]
                if widget_id in self.ids: #[cite: 12]
                    widget = self.ids[widget_id] #[cite: 12]
                    if hasattr(widget, "value_num"): #[cite: 12]
                        widget.value_num = float(val) #[cite: 12]
                    if hasattr(widget, "value_text"): #[cite: 12]
                        widget.value_text = f"{val:.1f}%" #[cite: 12]
     
    
    def on_attendance_score(self, instance, value):
        """Extracts numeric value from percentage string for circular layout driving."""
        try:
            self.attendance_num = float(value.replace("%", "").strip())
        except (ValueError, AttributeError):
            self.attendance_num = 0.0
     
     
    def on_academic_performance(self, instance, value):
        """Extracts numeric value from percentage string for circular layout driving."""
        try:
            self.academic_num = float(value.replace("%", "").strip())
        except (ValueError, AttributeError):
            self.academic_num = 0.0

    
    
    def calculate_staff_attendance(self, staff_name, staff_id=None):
        """Calculates attendance percentage for the staff member from the attendance database."""
        app = MDApp.get_running_app()
        attendance_rate = 0.0

        try:
            total_days_row = app.db.fetchone(
                "SELECT COUNT(DISTINCT date) FROM attendance WHERE UPPER(role) = 'STAFF'"
            )
            total_days = total_days_row[0] if (total_days_row and total_days_row[0]) else 0

            if total_days == 0:
                total_days_row = app.db.fetchone("SELECT COUNT(DISTINCT date) FROM attendance")
                total_days = total_days_row[0] if (total_days_row and total_days_row[0]) else 0

            if total_days > 0 and (staff_name or staff_id):
                query = """
                    SELECT COUNT(DISTINCT date) 
                    FROM attendance 
                    WHERE (user_id = ? OR UPPER(TRIM(name)) = UPPER(TRIM(?)))
                    AND (time_in IS NOT NULL AND time_in != '')
                """
                present_row = app.db.fetchone(query, (staff_id or "", staff_name or ""))
                days_present = present_row[0] if (present_row and present_row[0]) else 0

                attendance_rate = min(100.0, round((days_present / total_days) * 100.0, 1))

        except Exception as e:
            print(f"[ERROR] Calculating staff attendance: {e}")

        return attendance_rate



    def calculate_overall_academic_performance(self):
        lbl = self.get_id_widget('academic_performance')
        try:
            app = MDApp.get_running_app()
            state = app.get_current_state()
            
            current_term = state.get('term_name') or state.get('term')
            current_session = state.get('session_name') or state.get('session')

            if not current_session or not current_term:
                if lbl: lbl.text = "0.0%"
                return

            query = """
                SELECT AVG(total) 
                FROM student_scores
                WHERE session = ? AND term = ? AND total IS NOT NULL;
            """
            result = app.db.fetchone(query, (current_session, current_term))
            
            display_text = f"{result[0]:.1f}" if result and result[0] is not None else "0.0%"
            if lbl:
                lbl.value = float(display_text)
                print(display_text,lbl)

        except Exception as e:
            print(f"[DB ERROR] Academic performance calculation failed: {e}")
            if lbl:
                lbl.text = "Err"
     
         

class UserProfileScreen(MDScreen):
    staff_id = StringProperty(None, allownone=True)
    current_staff_id = None
    
    # Stores dynamic list of assigned subjects
    assigned_subjects_list = ListProperty([])

    def go_back_to_dashboard(self):
        """Returns user to the SchoolDashboardScreen."""
        app = MDApp.get_running_app()
        try:
            if hasattr(app, 'switch_inner_screen'):
                app.switch_inner_screen('dashboard')
            else:
                app.root.current = 'main_tabs'
        except Exception as e:
            print(f"[ERROR] Failed to return to dashboard: {e}")

    def load_profile_data(self, staff_id=None):
        """Fetches staff details from SQLite DB and populates UI fields and circular stats."""
        app = MDApp.get_running_app()
        subs = []

        self.current_staff_id = staff_id or self.staff_id
        if not self.current_staff_id:
            self.current_staff_id = self._get_logged_in_staff_id(app)

        if not self.current_staff_id:
            return
        

        try:
            row = app.db.fetchone(
                """
                SELECT id, name, role, phone, email, class_assigned, subjects_assigned , password
                FROM staff 
                WHERE id = ?
                """,
                (self.current_staff_id,),
            )

            if row:
                if isinstance(row, dict) or hasattr(row, "keys"):
                    s_id, name, role, phone, email, class_assigned, password, subjects_json = (
                        row["id"], row["name"], row["role"], row["phone"], 
                        row["email"], row["class_assigned"], row["password"], row["subjects_assigned"]
                    )
                else:
                    (s_id, name, role, phone, email, class_assigned, password, subjects_json) = row

                # Update Header Card
                if "prof_header_name" in self.ids:
                    self.ids.prof_header_name.text = name or "N/A"
                if "prof_header_role" in self.ids:
                    self.ids.prof_header_role.text = role or "N/A"
                photo_row = app.db.fetchone("SELECT photo_url FROM staff WHERE id = ?", (self.current_staff_id,))
                photo_url = photo_row[0] if photo_row and photo_row[0] else ""
                if "avatar_placeholder" in self.ids:
                    self.ids.avatar_placeholder.letter = (name or "?")[:1].upper()
                    self.ids.avatar_placeholder.photo_url = photo_url
                if "prof_photo_url" in self.ids:
                    self.ids.prof_photo_url.text = photo_url

                # Update Standard Form Fields
                if "prof_staff_id" in self.ids:
                    self.ids.prof_staff_id.text = str(s_id)
                if "prof_staff_name" in self.ids:
                    self.ids.prof_staff_name.text = name or ""
                if "prof_phone" in self.ids:
                    self.ids.prof_phone.text = phone or ""
                if "prof_email" in self.ids:
                    self.ids.prof_email.text = email or ""
                if "new_password" in self.ids:
                    self.ids.new_password.text = password or ""
                    
                # Update UI Spinners
                if "prof_staff_role" in self.ids:
                    self.ids.prof_staff_role.text = role 
                    
                if "prof_staff_role" in self.ids:
                    self.ids.prof_staff_role.values = DEFAULT_ROLES 
                    
                if "prof_class_assigned" in self.ids:
                    self.ids.prof_class_assigned.text = class_assigned if class_assigned else "Select Class"
                    self.ids.prof_class_assigned.values = DEFAULT_CLASSES 
            
                if "new_subject_class" in self.ids:
                    self.ids.new_subject_class.values = DEFAULT_CLASSES
                  
                if "new_subject_name" in self.ids:
                    all_subjects = app.db.fetchall("SELECT subject_name FROM subjects ORDER BY subject_name ASC")
                    for row in all_subjects:
                        subs.append(row[0])
                        
                    self.ids.new_subject_name.values = subs
                 

                # Format assigned subjects list state
                try:
                    subjects = json.loads(subjects_json) if subjects_json else []
                    self.assigned_subjects_list = subjects
                except Exception:
                    self.assigned_subjects_list = []
                self._update_subject_display()

                # --- CALCULATE KPI STATS ---
                attendance_rate = self.calculate_staff_attendance(name, s_id)
                performance_data = self.calculate_class_subject_performance(role, class_assigned, subjects_json)
                self.connect_circular_layout_objects(attendance_rate, performance_data)

        except Exception as e:
            print(f"[ERROR] Failed to load profile: {e}")

    def add_subject_to_list(self):
        """Adds a subject/class combination from spinners to the current assignment list."""
        cls = self.ids.new_subject_class.text
        subj = self.ids.new_subject_name.text

        if cls == "Select Class" or subj == "Select Subject":
            return

        # Prevent duplicates
        for item in self.assigned_subjects_list:
            if item.get('class') == cls and item.get('subject') == subj:
                return

        self.assigned_subjects_list.append({"class": cls, "subject": subj})
        self._update_subject_display()

    def clear_subjects(self):
        """Clears all subject assignments for the active profile."""
        self.assigned_subjects_list = []
        self._update_subject_display()

    def _update_subject_display(self):
        """Formats the visual representation of assigned subjects inside the multiline textfield."""
        if "prof_assigned_subjects" not in self.ids:
            return

        if not self.assigned_subjects_list:
            self.ids.prof_assigned_subjects.text = "No subjects assigned."
            return

        formatted = "\n".join([f"• {item['subject']} ({item['class']})" for item in self.assigned_subjects_list])
        self.ids.prof_assigned_subjects.text = formatted

    def save_profile_changes(self):
        """Saves edited teacher profile details and spinner selections back to the database."""
        app = MDApp.get_running_app()

        if not self.current_staff_id:
            print("[ERROR] Cannot save changes: No Staff ID active.")
            return

        # Fetch basic text
        name = self.ids.prof_staff_name.text.strip().upper() if "prof_staff_name" in self.ids else ""
        phone = self.ids.prof_phone.text.strip() if "prof_phone" in self.ids else ""
        email = self.ids.prof_email.text.strip().upper() if "prof_email" in self.ids else ""
        password = self.ids.new_password.text.strip() if "new_password" in self.ids else ""
        
        # Fetch data from spinners based on constraints
        role = self.ids.prof_staff_role.text
        if role == "Select Role": 
            role = ""
            
        class_assigned = self.ids.prof_class_assigned.text
        if role != "CLASS TEACHER" or class_assigned == "Select Class":
            class_assigned = ""
            
        # Compile JSON based on role
        subjects_json_str = json.dumps(self.assigned_subjects_list) if role == "SUBJECT TEACHER" else "[]"

        try:
            # We also update 'role' and 'subjects_assigned' columns now to capture spinner data
            app.db.execute(
                """
                UPDATE staff 
                SET name = ?, role = ?, phone = ?, email = ?, class_assigned = ?, subjects_assigned = ?, password = ?
                WHERE id = ?
                """,
                (name, role, phone, email, class_assigned, subjects_json_str, password, self.current_staff_id),
            )

            if "prof_header_name" in self.ids:
                self.ids.prof_header_name.text = name
            if "prof_header_role" in self.ids:
                self.ids.prof_header_role.text = role
                
            if "prof_photo_url" in self.ids:
                new_photo = normalize_photo_url(self.ids.prof_photo_url.text)
                if new_photo and not new_photo.lower().startswith(("http://", "https://")):
                    toast("The photo link must start with https://")
                else:
                    app.db.execute(
                        f"UPDATE staff SET photo_url = ?{app.unsynced_clause('staff')} WHERE id = ?",
                        (new_photo, self.current_staff_id),
                    )
                    if "avatar_placeholder" in self.ids:
                        self.ids.avatar_placeholder.photo_url = new_photo
            app.db.commit()

            toast(f"[SUCCESS] Updated Profile for Staff ID: {self.current_staff_id}")

        except Exception as e:
            print(f"[ERROR] Failed to save profile changes: {e}")

    # =========================================================================
    # KPI METHODS (UNMODIFIED)
    # =========================================================================
    
    def calculate_staff_attendance(self, staff_name, staff_id=None):
        app = MDApp.get_running_app()
        attendance_rate = 0.0

        try:
            total_days_row = app.db.fetchone("SELECT COUNT(DISTINCT date) FROM attendance WHERE UPPER(role) = 'STAFF'")
            total_days = total_days_row[0] if (total_days_row and total_days_row[0]) else 0

            if total_days == 0:
                total_days_row = app.db.fetchone("SELECT COUNT(DISTINCT date) FROM attendance")
                total_days = total_days_row[0] if (total_days_row and total_days_row[0]) else 0

            if total_days > 0 and (staff_name or staff_id):
                query = """
                    SELECT COUNT(DISTINCT date) 
                    FROM attendance 
                    WHERE (user_id = ? OR UPPER(TRIM(name)) = UPPER(TRIM(?)))
                      AND (time_in IS NOT NULL AND time_in != '')
                """
                present_row = app.db.fetchone(query, (staff_id or "", staff_name or ""))
                days_present = present_row[0] if (present_row and present_row[0]) else 0

                attendance_rate = min(100.0, round((days_present / total_days) * 100.0, 1))

        except Exception as e:
            print(f"[ERROR] Calculating staff attendance: {e}")

        return attendance_rate

    def calculate_class_subject_performance(self, role, class_assigned, subjects_json):
        app = MDApp.get_running_app()
        state = app.get_current_state()
        current_session = state['session_name']

        role_upper = (role or "").upper()
        class_assigned_upper = (class_assigned or "").upper()

        assigned_subjects = []
        if isinstance(subjects_json, str) and subjects_json.strip():
            try:
                assigned_subjects = json.loads(subjects_json)
            except Exception:
                assigned_subjects = []
        elif isinstance(subjects_json, list):
            assigned_subjects = subjects_json

        where_clauses = ["session = ?", "total IS NOT NULL"]
        params = [current_session]

        if role_upper == "CLASS TEACHER" and class_assigned_upper and class_assigned_upper != "NONE":
            where_clauses.append("UPPER(TRIM(class_name)) = UPPER(TRIM(?))")
            params.append(class_assigned_upper)
        elif role_upper == "SUBJECT TEACHER" and assigned_subjects:
            conditions = []
            for item in assigned_subjects:
                if isinstance(item, dict):
                    c = item.get("class", "").strip().upper()
                    s = item.get("subject", "").strip().upper()
                    if c and s:
                        conditions.append("(UPPER(TRIM(class_name)) = ? AND UPPER(TRIM(subject)) = ?)")
                        params.extend([c, s])
                    elif s:
                        conditions.append("UPPER(TRIM(subject)) = ?")
                        params.append(s)

            if conditions:
                where_clauses.append(f"({' OR '.join(conditions)})")
        else:
            if class_assigned_upper and class_assigned_upper != "NONE":
                where_clauses.append("UPPER(TRIM(class_name)) = UPPER(TRIM(?))")
                params.append(class_assigned_upper)

        query = f"""
            SELECT 
                IFNULL(ROUND(AVG(CASE WHEN UPPER(term) IN ('TERM 1', 'TERM1', '1ST TERM') THEN total END), 1), 0.0),
                IFNULL(ROUND(AVG(CASE WHEN UPPER(term) IN ('TERM 2', 'TERM2', '2ND TERM') THEN total END), 1), 0.0),
                IFNULL(ROUND(AVG(CASE WHEN UPPER(term) IN ('TERM 3', 'TERM3', '3RD TERM') THEN total END), 1), 0.0),
                IFNULL(ROUND(AVG(total), 1), 0.0)
            FROM student_scores
            WHERE {' AND '.join(where_clauses)}
        """

        try:
            result = app.db.fetchone(query, tuple(params))
            if result:
                return {
                    "t1": float(result[0] or 0.0), "t2": float(result[1] or 0.0),
                    "t3": float(result[2] or 0.0), "overall": float(result[3] or 0.0)
                }
        except Exception as e:
            print(f"[ERROR] Calculating class subject performance: {e}")

        return {"t1": 0.0, "t2": 0.0, "t3": 0.0, "overall": 0.0}

    def connect_circular_layout_objects(self, attendance_rate, performance_data):
        if isinstance(performance_data, dict):
            t1_rate, t2_rate, t3_rate, overall_perf = (
                performance_data.get("t1", 0.0), performance_data.get("t2", 0.0),
                performance_data.get("t3", 0.0), performance_data.get("overall", 0.0)
            )
        else:
            t1_rate = t2_rate = t3_rate = overall_perf = float(performance_data or 0.0)

        for widget_id in ["attendance_stat", "staff_attendance_stat", "attendance_circle", "staff_attendance_circle"]:
            if widget_id in self.ids:
                if hasattr(self.ids[widget_id], "value_num"): self.ids[widget_id].value_num = attendance_rate
                if hasattr(self.ids[widget_id], "value_text"): self.ids[widget_id].value_text = f"{attendance_rate:.1f}%"

        for widget_id in ["performance_stat", "class_performance_stat", "subject_performance_stat", "academic_stat", "academic_circle", "performance_circle", "overall_delivery_stat"]:
            if widget_id in self.ids:
                if hasattr(self.ids[widget_id], "value_num"): self.ids[widget_id].value_num = overall_perf
                if hasattr(self.ids[widget_id], "value_text"): self.ids[widget_id].value_text = f"{overall_perf:.1f}%"

        term_mappings = [
            (["t1_stat", "term1_stat", "t1_delivery", "term1_delivery", "delivery_t1"], t1_rate),
            (["t2_stat", "term2_stat", "t2_delivery", "term2_delivery", "delivery_t2"], t2_rate),
            (["t3_stat", "term3_stat", "t3_delivery", "term3_delivery", "delivery_t3"], t3_rate)
        ]
        for widget_ids, val in term_mappings:
            for w_id in widget_ids:
                if w_id in self.ids:
                    if hasattr(self.ids[w_id], "value_num"): self.ids[w_id].value_num = float(val)
                    if hasattr(self.ids[w_id], "value_text"): self.ids[w_id].value_text = f"{val:.1f}%"

    def _get_logged_in_staff_id(self, app):
        user_id = None
        user_name = getattr(app, "admin_name", None)

        if hasattr(app, "get_current_state"):
            state = app.get_current_state()
            if isinstance(state, dict):
                user_id = state.get("logged_user_id")
                user_name = state.get("user_name") or user_name

        if not user_id and hasattr(app, "db"):
            try:
                state_row = app.db.fetchone("SELECT logged_user_id, user_name FROM current_app_state ORDER BY id DESC LIMIT 1")
                if state_row:
                    if isinstance(state_row, dict) or hasattr(state_row, "keys"):
                        user_id = state_row.get("logged_user_id")
                        user_name = state_row.get("user_name") or user_name
                    else:
                        user_id = state_row[0]
                        user_name = state_row[1] or user_name
            except Exception as e:
                print(f"[DEBUG] Could not read from current_app_state table: {e}")

        if user_id and hasattr(app, "db"):
            staff_row = app.db.fetchone("SELECT id FROM staff WHERE id = ?", (user_id,))
            if staff_row: return user_id

        if user_name and hasattr(app, "db"):
            staff_match = app.db.fetchone("SELECT id FROM staff WHERE name = ? OR email = ?", (user_name, user_name))
            if staff_match:
                return staff_match["id"] if isinstance(staff_match, dict) or hasattr(staff_match, "keys") else staff_match[0]

        return user_id         



class SubjectListRow(RecycleDataViewBehavior, MDCard):
    """Row for viewing and deleting a school subject in the pop-up."""
   
    student_id = StringProperty("")
    student_name = StringProperty("")
    student_class = StringProperty("")
    is_selected = BooleanProperty(False)
    subject_name = StringProperty("")
    target_class = StringProperty("")

    def on_release1(self):
        """Triggered when the user clicks the student card itself."""
        app = MDApp.get_running_app()
        screen = app.get_inner_screen('students_list')
        if hasattr(screen, 'show_student_report_card'):
            screen.show_student_report_card(self.student_id, self.student_name, self.student_class)

    def trigger_delete(self):
        app = MDApp.get_running_app()
        
        role, user_class, subjects_assigned = get_teacher_context()
        try:
            if "ADMIN" in role:
                # 1. Delete from master subjects list
                app.db.execute("""
                    DELETE FROM subjects 
                    WHERE subject_name = ?
                """, (self.subject_name,))
                
                # 2. Delete from all class mappings
                app.db.execute("""
                    DELETE FROM class_subjects 
                    WHERE subject_name = ?
                """, (self.subject_name,))
                
                # 3. Delete from all student score records across every class
                app.db.execute("""
                    DELETE FROM student_scores 
                    WHERE subject = ?
                """, (self.subject_name,))
                
                app.db.commit()
                print(f"✅ [ADMIN] Global wipe: Removed {self.subject_name} from master table, classes, and student scores.")
                toast(f"Deleted {self.subject_name} everywhere")
                
                
            else:
                # 1. Delete from mapping table for this specific class
                app.db.execute("""
                    DELETE FROM class_subjects 
                    WHERE subject_name = ? AND UPPER(class_name) = ?
                """, (self.subject_name, self.target_class.upper()))
                
                # 2. CRITICAL FIX: Delete from student scores so the UNION query stops finding it
                app.db.execute("""
                    DELETE FROM student_scores 
                    WHERE subject = ? AND UPPER(class_name) = ?
                """, (self.subject_name, self.target_class.upper()))
                
                app.db.commit()
                print(f"✅ Completely wiped {self.subject_name} from {self.target_class}")
                toast("Deleted")
            
            # 3. Dynamically locate the GradingScreen and force a UI refresh
            SubjectsScreen.load_subjects_into_screen(self)
                    
                    
        except Exception as e:
            print(f"[DB ERROR] Failed to delete subject: {e}")



class GradingScreen(MDScreen):
    def on_enter(self):
        self.load_classes()

    def on_class_spinner_change(self, spinner, text):
        self.update_subject_spinner(text)

    def on_subject_spinner_change(self, spinner, text):
        self.load_students_for_grading()

    def load_classes(self):
        role, user_class, subjects_assigned = get_teacher_context()

        if role == "CLASS TEACHER" and user_class:
            self.ids.class_spinner.values = [user_class]
            self.ids.class_spinner.text = user_class
        elif role == "SUBJECT TEACHER" and subjects_assigned:
            teacher_classes = sorted(list({item['class'].upper() for item in subjects_assigned if 'class' in item}))
            if teacher_classes:
                self.ids.class_spinner.values = teacher_classes
                self.ids.class_spinner.text = teacher_classes[0]
            else:
                self.ids.class_spinner.values = ["No Classes Assigned"]
                self.ids.class_spinner.text = "No Classes Assigned"
        else:
            self.ids.class_spinner.values = DEFAULT_CLASSES
            self.ids.class_spinner.text = "Select Class"

        self.ids.class_spinner.unbind(text=self.on_class_spinner_change)
        self.ids.class_spinner.bind(text=self.on_class_spinner_change)

        self.ids.subject_spinner.unbind(text=self.on_subject_spinner_change)
        self.ids.subject_spinner.bind(text=self.on_subject_spinner_change)

        self.update_subject_spinner(self.ids.class_spinner.text)

    def update_subject_spinner(self, selected_class):
        app = MDApp.get_running_app()
        role, user_class, subjects_assigned = get_teacher_context()

        if selected_class in ["Select Class", "No Classes Assigned", ""]:
            self.ids.subject_spinner.values = []
            self.ids.subject_spinner.text = "Select Subject"
            return

        try:
            if role == "CLASS TEACHER":
                subjects_data = app.db.fetchall(
                    "SELECT DISTINCT subject FROM student_scores WHERE UPPER(class_name) = UPPER(?) ORDER BY subject ASC", 
                    (user_class,)
                )
                subject_list = [row[0] for row in subjects_data]
            elif role == "SUBJECT TEACHER" and subjects_assigned:
                subject_list = [
                    item['subject'].upper() for item in subjects_assigned 
                    if item.get('class', '').upper() == selected_class.upper()
                ]
            else:
                subjects_data = app.db.fetchall("""
                    SELECT DISTINCT subject_name FROM class_subjects WHERE UPPER(class_name) = UPPER(?)
                    UNION
                    SELECT DISTINCT subject FROM student_scores WHERE UPPER(class_name) = UPPER(?)
                    ORDER BY subject_name ASC
                """, (selected_class, selected_class))
                subject_list = [row[0] for row in subjects_data]

            if subject_list:
                unique_subjects = sorted(list(set(subject_list)))
                self.ids.subject_spinner.values = unique_subjects
                self.ids.subject_spinner.text = unique_subjects[0]
            else:
                self.ids.subject_spinner.values = ["No Subjects Found"]
                self.ids.subject_spinner.text = "No Subjects Found"
        except Exception as e:
            print(f"[DB ERROR] Subject spinner update failed: {e}")

    def load_students_for_grading(self):
        app = MDApp.get_running_app()
        selected_class = self.ids.class_spinner.text
        selected_subject = self.ids.subject_spinner.text

        if selected_class in ["Select Class", "No Classes Assigned", ""]:
            self.ids.grading_rv.data = []
            return

        try:
            state = app.get_current_state() if hasattr(app, 'get_current_state') else {}
            current_term = state.get('term_name', 'TERM 1')
            current_session = state.get('session_name', '2025-2026')
            clean_class = selected_class.strip().upper()

            students = app.db.fetchall(
                "SELECT id, name, photo_url FROM students WHERE UPPER(class_name) = ? ORDER BY name ASC",
                (clean_class,)
            )

            scores_dict = {}
            if selected_subject not in ["Select Subject", "No Subjects Found", ""]:
                clean_subject = selected_subject.strip().upper()

                for student_row in students:
                    student_id, student_name = student_row[0], student_row[1]
                    existing = app.db.fetchone("""
                        SELECT id FROM student_scores 
                        WHERE student_id = ? AND UPPER(subject) = ? AND term = ? AND session = ?
                    """, (student_id, clean_subject, current_term, current_session))

                    if not existing:
                        app.db.execute("""
                            INSERT INTO student_scores 
                            (student_id, student_name, subject, class_name, term, session, test1, test2, exam, total, grade, synced)
                            VALUES (?, ?, ?, ?, ?, ?, 0.0, 0.0, 0.0, 0.0, '-', 0)
                        """, (student_id, student_name, clean_subject, clean_class, current_term, current_session))
                app.db.commit()

                scores = app.db.fetchall("""
                    SELECT student_id, test1, test2, exam, total, grade 
                    FROM student_scores 
                    WHERE UPPER(class_name) = ? AND UPPER(subject) = ? AND term = ? AND session = ?
                """, (clean_class, clean_subject, current_term, current_session))

                for row in scores:
                    scores_dict[str(row[0])] = {
                        "test1": str(row[1]) if row[1] is not None else "",
                        "test2": str(row[2]) if row[2] is not None else "",
                        "exam": str(row[3]) if row[3] is not None else "",
                        "total": str(row[4]) if row[4] is not None else "0.0",
                        "grade": str(row[5]) if row[5] is not None else "-"
                    }

            actual_data = []
            for student in students:
                student_id = str(student[0])
                student_name = str(student[1])
                photo_url = str(student[2] or "")
                s_scores = scores_dict.get(
                    student_id, 
                    {"test1": "", "test2": "", "exam": "", "total": "0.0", "grade": "-"}
                )

                actual_data.append({
                    "viewclass": "GradingRow",
                    "student_id": student_id,
                    "student_name": student_name,
                    "photo_url": photo_url,
                    "test1": s_scores["test1"],
                    "test2": s_scores["test2"],
                    "exam": s_scores["exam"],
                    "total": s_scores["total"],
                    "grade": s_scores["grade"],
                    "class_name": selected_class,
                    "subject": selected_subject
                })

            self.ids.grading_rv.data = actual_data
            self.ids.grading_rv.refresh_from_data()

        except Exception as e:
            print(f"[DATABASE ERROR] Grading fetch failed: {e}")



class ActiveAttendanceCard(RecycleDataViewBehavior, MDCard):
    """Data view behavior for each student card inside the RecycleView."""

    student_id = StringProperty("")
    student_name = StringProperty("")
    student_class = StringProperty("")
    photo_url = StringProperty("")
    am_checked = BooleanProperty(False)
    pm_checked = BooleanProperty(False)
    index = NumericProperty(0)

    def refresh_view_attrs(self, rv, index, data):
        self.index = index
        self.rv = rv
        return super().refresh_view_attrs(rv, index, data)

    def get_rv(self):
        """Recursively traverses parents to find the RecycleView instance."""
        if hasattr(self, "rv") and self.rv:
            return self.rv
        parent = self.parent
        while parent:
            if isinstance(parent, RecycleView):
                return parent
            parent = getattr(parent, "parent", None)
        return None

    def on_am_checkbox_active(self, checkbox, value):
        """Syncs individual AM checkbox state back to the RecycleView data source."""
        self.am_checked = value
        rv = self.get_rv()
        if rv and hasattr(rv, "data") and 0 <= self.index < len(rv.data):
            rv.data[self.index]["am_checked"] = value

    def on_pm_checkbox_active(self, checkbox, value):
        """Syncs individual PM checkbox state back to the RecycleView data source."""
        self.pm_checked = value
        rv = self.get_rv()
        if rv and hasattr(rv, "data") and 0 <= self.index < len(rv.data):
            rv.data[self.index]["pm_checked"] = value


class AttendanceScreen(MDScreen):
    selected_date = StringProperty(str(date.today()))
    all_students_data = ListProperty([])

    def on_enter(self):
        """Automatically called when navigating to AttendanceScreen."""
        if "date_picker_btn" in self.ids:
            self.ids.date_picker_btn.text = self.selected_date
        self.load_attendance_data(self.selected_date)

    def set_auto_defaults(self):
        now = datetime.now()
        if "autoDate" in self.ids:
            self.ids.autoDate.active = True
        if "autoTime" in self.ids:
            self.ids.autoTime.active = True
        if "date_picker_btn" in self.ids:
            self.ids.date_picker_btn.text = now.strftime("%Y-%m-%d")
        if "am_time_btn" in self.ids:
            self.ids.am_time_btn.text = "AM: 08:00"
        if "pm_time_btn" in self.ids:
            self.ids.pm_time_btn.text = "PM: 14:00"

    def load_attendance_data(self, selected_date=None):
        """Fetches students and sets checkbox state based on attendance records (1 point if time logged, 0 if empty)."""
        if not selected_date:
            selected_date = self.selected_date

        app = MDApp.get_running_app()
        state = app.get_current_state() or {}
        user_class = (state.get("class_assigned") or "").upper()

        if not user_class:
            print("[WARNING] No class assigned to the current user.")
            if "attendance_rv" in self.ids:
                self.ids.attendance_rv.data = []
            return

        # Fetch all students belonging to the user's assigned class
        students = app.db.fetchall(
            "SELECT id, name, class_name, photo_url FROM students WHERE UPPER(class_name) = ? ORDER BY name ASC",
            (user_class,),
        )

        rv_data = []

        # Check existing attendance records for each student on the selected date
        for student in students:
            student_id, student_name, student_class, photo_url = student

            record = app.db.fetchone(
                """
                SELECT time_in, time_out
                FROM attendance 
                WHERE name = ? AND date = ?
                """,
                (student_name, selected_date),
            )

            # Set point state: True (1) if time entry exists and is non-empty, False (0) otherwise
            am_checked = True if record and record[0] and str(record[0]).strip() != "" else False
            pm_checked = True if record and record[1] and str(record[1]).strip() != "" else False

            rv_data.append(
                {
                    "viewclass": "ActiveAttendanceCard",
                    "student_id": str(student_id),
                    "student_name": str(student_name),
                    "student_class": str(student_class or ""),
                    "photo_url": str(photo_url or ""),
                    "am_checked": am_checked,
                    "pm_checked": pm_checked,
                }
            )

        self.all_students_data = rv_data

        if not rv_data:
            toast("No Record for Selected Date")

        if "attendance_rv" in self.ids:
            self.ids.attendance_rv.data = rv_data
            self.ids.attendance_rv.refresh_from_data()

    def filter_attendance_list(self, query):
        """Filters student cards in real-time by search query."""
        clean_query = query.strip().lower()
        if not clean_query:
            filtered = self.all_students_data
        else:
            filtered = [
                item
                for item in self.all_students_data
                if clean_query in item["student_name"].lower()
                or clean_query in item["student_class"].lower()
            ]

        if "attendance_rv" in self.ids:
            self.ids.attendance_rv.data = filtered
            self.ids.attendance_rv.refresh_from_data()

    def update_checkbox_state(self, student_id, time_slot, state):
        for item in self.all_students_data:
            if item.get("student_id") == student_id:
                item[time_slot] = state
                break

    def toggle_all_am(self, checkbox, is_active):
        if "attendance_rv" not in self.ids:
            return
        for item in self.ids.attendance_rv.data:
            item["am_checked"] = is_active
            self.update_checkbox_state(item["student_id"], "am_checked", is_active)
        self.ids.attendance_rv.refresh_from_data()

    def toggle_all_pm(self, checkbox, is_active):
        if "attendance_rv" not in self.ids:
            return
        for item in self.ids.attendance_rv.data:
            item["pm_checked"] = is_active
            self.update_checkbox_state(item["student_id"], "pm_checked", is_active)
        self.ids.attendance_rv.refresh_from_data()

    def show_date_picker(self):
        """Opens KivyMD DatePicker to select attendance date."""
        orig_w, orig_h = Window.size
        _set_window_size((400, 600))

        date_dialog = MDDatePicker()
        date_dialog.bind(on_save=self.on_date_selected)
        date_dialog.open()

        _set_window_size((orig_w, orig_h))

    def on_date_selected(self, instance, value, date_range):
        formatted_date = str(value)
        self.selected_date = formatted_date

        if "date_picker_btn" in self.ids:
            self.ids.date_picker_btn.text = formatted_date

        self.load_attendance_data(formatted_date)

    def show_time_picker(self, session_type):
        """Opens KivyMD TimePicker for session tracking."""
        orig_w, orig_h = Window.size
        _set_window_size((400, 600))

        time_dialog = MDTimePicker()
        time_dialog.bind(
            on_save=lambda inst, val: self.on_time_selected(session_type, val)
        )
        time_dialog.open()

        _set_window_size((orig_w, orig_h))

    def on_time_selected(self, session_type, time_val):
        formatted_time = time_val.strftime("%I:%M %p")
        if session_type == "AM" and "am_time_btn" in self.ids:
            self.ids.am_time_btn.text = f"AM: {formatted_time}"
        elif session_type == "PM" and "pm_time_btn" in self.ids:
            self.ids.pm_time_btn.text = f"PM: {formatted_time}"

    def save_attendance_data(self):
        """Saves attendance data matching the 6-parameter schema and binding requirements."""
        app = MDApp.get_running_app()
        date_record = self.selected_date

        try:
            students_data = app.db.fetchall("SELECT name FROM students")
            student_names = [row[0] for row in students_data] if students_data else []

            am_time_val = (
                self.ids.am_time_btn.text.replace("AM: ", "").strip()
                if "am_time_btn" in self.ids
                else "08:00"
            )
            pm_time_val = (
                self.ids.pm_time_btn.text.replace("PM: ", "").strip()
                if "pm_time_btn" in self.ids
                else "14:00"
            )

            saved_count = 0
            current_rv_data = self.ids.attendance_rv.data if "attendance_rv" in self.ids else []

            for item in current_rv_data:
                name = item["student_name"]
                class_name = item.get("student_class", "")
                am_checked = item.get("am_checked", False)
                pm_checked = item.get("pm_checked", False)

                role = "Student" if name in student_names else "Staff"
                time_in = am_time_val if am_checked else ""
                time_out = pm_time_val if pm_checked else ""

                if not am_checked and not pm_checked:
                    app.db.execute(
                        "DELETE FROM attendance WHERE name = ? AND date = ?",
                        (name, date_record),
                    )
                    continue

                existing = app.db.fetchone(
                    "SELECT id FROM attendance WHERE name = ? AND date = ?",
                    (name, date_record),
                )

                if existing:
                    app.db.execute(
                        """
                        UPDATE attendance 
                        SET role = ?, class_name = ?, time_in = ?, time_out = ?, synced = 0
                        WHERE name = ? AND date = ?
                        """,
                        (role, class_name, time_in, time_out, name, date_record),
                    )
                else:
                    app.db.execute(
                        """
                        INSERT INTO attendance (name, role, class_name, time_in, time_out, date, synced)
                        VALUES (?, ?, ?, ?, ?, ?, 0)
                        """,
                        (name, role, class_name, time_in, time_out, date_record),
                    )

                saved_count += 1

            app.db.commit()
            toast(f"✅ Successfully saved {saved_count} attendance records for {date_record}.")

        except Exception as e:
            print(f"[DB ERROR] Failed to save attendance: {e}")



class AddSubjectDialogContent(MDBoxLayout):
    pass


class StemRowCard(MDCard):
    name_text = StringProperty("")
    subject_text = StringProperty("")
    rate_text = StringProperty("")



class StemKPICard(RecycleDataViewBehavior, MDCard):
    # Master list of recognized STEM subjects
    STEM_SUBJECTS = [
        "MATHEMATICS", "PHYSICS", "CHEMISTRY", "BIOLOGY", 
        "COMPUTER STUDIES", "ABACUS", "CODING AND PROGRAMMING", 
        "ROBOTICS", "BASIC SCIENCE", "BASIC TECHNOLOGY"
    ]


    def refresh_view_attrs(self, rv, index, data):
        return super().refresh_view_attrs(rv, index, data)


    def on_kv_post(self, base_widget):
        try:
            role, user_class, subjects_assigned = get_teacher_context()

            # --- 1. Populate Class Filter Spinner ---
            if role == "CLASS TEACHER" and user_class:
                self.ids.class_filter.values = [user_class]
                self.ids.class_filter.text = user_class
            elif role == "SUBJECT TEACHER" and subjects_assigned:
                teacher_classes = sorted(list({item['class'].upper() for item in subjects_assigned if 'class' in item}))
                self.ids.class_filter.values = teacher_classes if teacher_classes else ["No Classes"]
                self.ids.class_filter.text = teacher_classes[0] if teacher_classes else "No Classes"
            else:
                classes = ["All Classes"] + list(DEFAULT_CLASSES)
                self.ids.class_filter.values = classes
                self.ids.class_filter.text = "All Classes"

            # --- 2. Populate Subject Filter Spinner ---
            if role == "SUBJECT TEACHER" and subjects_assigned:
                assigned_stem = sorted(list({
                    item['subject'].upper() for item in subjects_assigned 
                    if item.get('subject', '').upper() in self.STEM_SUBJECTS
                }))
                self.ids.subject_filter.values = ["All Subjects"] + assigned_stem if assigned_stem else ["No Subjects"]
            else:
                self.ids.subject_filter.values = ["All Subjects"] + sorted(self.STEM_SUBJECTS)
                
            self.ids.subject_filter.text = "All Subjects"

            # Initial Data Load
            self.fetch_stem_data()

        except Exception as e:
            print(f"[STEM CARD INIT ERROR] {e}")

    def fetch_stem_data(self, *args):
        """Fetches STEM score averages per student across 3 terms (includes pupils with 0 records)."""
        app = MDApp.get_running_app()

        state = getattr(app, 'get_current_state', lambda: {})() or {}
        current_session = state.get('session_name') or getattr(app, 'current_session', '2025/2026')

        selected_class = self.ids.class_filter.text if "class_filter" in self.ids else "All Classes"
        selected_subject = self.ids.subject_filter.text if "subject_filter" in self.ids else "All Subjects"

        stem_subjects = getattr(self, 'STEM_SUBJECTS', ["MATHS", "SCIENCE", "ICT", "BIOLOGY", "PHYSICS", "CHEMISTRY"])
        placeholders = ",".join(["?"] * len(stem_subjects))

        # Query starts from master 'students' table
        query = f"""
            SELECT 
                TRIM(UPPER(s.name)) AS clean_name, 
                s.id AS student_id,
                IFNULL(ROUND(AVG(CASE WHEN UPPER(sc.term) IN ('TERM 1', 'TERM1', '1ST TERM') THEN sc.total END), 1), 0.0) AS stem_t1,
                IFNULL(ROUND(AVG(CASE WHEN UPPER(sc.term) IN ('TERM 2', 'TERM2', '2ND TERM') THEN sc.total END), 1), 0.0) AS stem_t2,
                IFNULL(ROUND(AVG(CASE WHEN UPPER(sc.term) IN ('TERM 3', 'TERM3', '3RD TERM') THEN sc.total END), 1), 0.0) AS stem_t3,
                IFNULL(ROUND(AVG(sc.total), 1), 0.0) AS stem_overall
            FROM students s
            LEFT JOIN student_scores sc 
                ON s.id = sc.student_id 
                AND sc.session = ?
                AND TRIM(UPPER(sc.subject)) IN ({placeholders})
        """
        params = [current_session] + [s.upper() for s in stem_subjects]
        filters = []

        if selected_class and selected_class not in ["All Classes", "No Classes"]:
            filters.append("UPPER(s.class_name) = UPPER(?)")
            params.append(selected_class)

        if selected_subject and selected_subject not in ["All Subjects", "No Subjects"]:
            filters.append("UPPER(sc.subject) = UPPER(?)")
            params.append(selected_subject)

        if filters:
            query += " WHERE " + " AND ".join(filters)

        query += """ 
            GROUP BY s.id, TRIM(UPPER(s.name))
            ORDER BY clean_name ASC
        """

        try:
            results = app.db.fetchall(query, tuple(params))
            rv_data = []
            total_avg_sum = 0.0

            for row in results:
                t1 = float(row[2]) if row[2] is not None else 0.0
                t2 = float(row[3]) if row[3] is not None else 0.0
                t3 = float(row[4]) if row[4] is not None else 0.0
                overall = float(row[5]) if row[5] is not None else 0.0

                total_avg_sum += overall

                rv_data.append({
                    "name_text": str(row[0]) if row[0] else "UNNAMED PUPIL",
                    "id_text": str(row[1]),
                    "t1_text": f"{t1:.1f}%",
                    "t2_text": f"{t2:.1f}%",
                    "t3_text": f"{t3:.1f}%",
                    "rate_text": f"{overall:.1f}%"
                })

            self.ids.rv.data = rv_data

            if "overall_index" in self.ids:
                overall_avg = (total_avg_sum / len(rv_data)) if rv_data else 0.0
                self.ids.overall_index.text = f"STEM Competency: {overall_avg:.1f}%"

        except Exception as e:
            print(f"[STEM DATA ERROR] {e}")




class StaffAttendanceScreen(MDScreen):

    selected_date = StringProperty(date.today().strftime("%Y-%m-%d"))

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.master_attendance_data = []
        self.current_time_type = "AM"
        self.dialog = None

    def on_enter(self):
        """Schedules screen refresh on the next frame after widget tree binding."""
        Clock.schedule_once(lambda dt: self.refresh_screen(), 0)

    def refresh_screen(self):
        """Loads defaults and fetches database records."""
        self.set_auto_defaults()
        self.load_attendance_data()

    def set_auto_defaults(self):
        today_str = date.today().strftime("%Y-%m-%d")
        is_today = (self.selected_date == today_str)

        # Only activate autoDate if current selected_date is actually today
        if "autoDate" in self.ids:
            self.ids.autoDate.active = is_today
        if "autoTime" in self.ids:
            self.ids.autoTime.active = True
        if "date_picker_btn" in self.ids:
            self.ids.date_picker_btn.text = self.selected_date
        if "am_time_btn" in self.ids:
            self.ids.am_time_btn.text = "AM: 08:00"
        if "pm_time_btn" in self.ids:
            self.ids.pm_time_btn.text = "PM: 14:00"

    def ensure_attendance_schema_and_sync(self, app):
        try:
            cols_info = app.db.fetchall("PRAGMA table_info(attendance)")
            existing_cols = [col[1] for col in cols_info] if cols_info else []

            if "term" not in existing_cols:
                app.db.execute("ALTER TABLE attendance ADD COLUMN term TEXT")
            if "session" not in existing_cols:
                app.db.execute("ALTER TABLE attendance ADD COLUMN session TEXT")
        except Exception as e:
            print(f"[DB SCHEMA ERROR] Could not update attendance schema: {e}")

    def load_attendance_data(self, selected_date=None):
        """Loads all registered staff and pre-fills existing attendance for the selected date."""
        if selected_date:
            self.selected_date = str(selected_date)

        date_record = self.selected_date
        self.master_attendance_data.clear()

        try:
            app = MDApp.get_running_app()
            if hasattr(self, "ensure_attendance_schema_and_sync"):
                self.ensure_attendance_schema_and_sync(app)

            rows = app.db.fetchall("SELECT id, name, role, photo_url FROM staff ORDER BY name ASC")
            if not rows:
                if hasattr(self, "filter_attendance_list"):
                    self.filter_attendance_list("")
                if hasattr(self, "update_attendance_stats"):
                    self.update_attendance_stats()
                return

            existing_records = app.db.fetchall(
                "SELECT name, time_in, time_out FROM attendance WHERE date = ? AND role != 'Student'",
                (date_record,),
            )

            existing_map = {}
            if existing_records:
                for r in existing_records:
                    s_name, time_in, time_out = r[0], r[1], r[2]
                    existing_map[s_name] = {
                        "am": bool(time_in and str(time_in).strip()),
                        "pm": bool(time_out and str(time_out).strip()),
                    }

            for row in rows:
                staff_id = str(row[0])
                staff_name = str(row[1]) if row[1] else ""
                staff_role = str(row[2]) if row[2] else "General"

                rec = existing_map.get(staff_name, {"am": False, "pm": False})

                self.master_attendance_data.append(
                    {
                        "viewclass": "StaffAttendanceRow",
                        "staff_id": staff_id,
                        "staff_name": staff_name,
                        "staff_role": staff_role,
                        "photo_url": str(row[3] or ""),
                        "am_checked": rec["am"],
                        "pm_checked": rec["pm"],
                    }
                )

            if hasattr(self, "filter_attendance_list"):
                self.filter_attendance_list("")
            if hasattr(self, "update_attendance_stats"):
                self.update_attendance_stats()

        except Exception as e:
            print(f"[DATABASE ERROR] Failed to load staff attendance: {e}")

    def filter_attendance_list(self, search_text):
        filtered_data = self.master_attendance_data

        if search_text:
            filtered_data = [
                r
                for r in filtered_data
                if search_text.lower() in str(r.get("staff_name", "")).lower()
            ]

        if "attendance_rv" in self.ids:
            self.ids.attendance_rv.data = filtered_data
            self.ids.attendance_rv.refresh_from_data()

    def update_attendance_stats(self):
        """Calculates attendance percentages for loaded staff."""
        total = len(self.master_attendance_data)
        if total == 0:
            return
        am_count = sum(1 for r in self.master_attendance_data if r.get("am_checked"))
        pm_count = sum(1 for r in self.master_attendance_data if r.get("pm_checked"))
        print(f"[STATS] Total Staff: {total} | AM Present: {am_count} | PM Present: {pm_count}")

    def show_date_picker(self):
        """Opens KivyMD DatePicker to select attendance date."""
        orig_w, orig_h = Window.size
        _set_window_size((400, 600))

        date_dialog = MDDatePicker()
        date_dialog.bind(on_save=self.on_date_selected)
        date_dialog.open()

        _set_window_size((orig_w, orig_h))

    def on_date_selected(self, instance, value, date_range):
        formatted_date = str(value)
        self.selected_date = formatted_date

        # Deactivate autoDate so active listeners don't revert to today's date
        if "autoDate" in self.ids:
            self.ids.autoDate.active = False

        if "date_picker_btn" in self.ids:
            self.ids.date_picker_btn.text = formatted_date

        self.load_attendance_data(formatted_date)

    def show_time_picker(self, session_type):
        """Opens KivyMD TimePicker for session tracking."""
        orig_w, orig_h = Window.size
        _set_window_size((400, 600))

        time_dialog = MDTimePicker()
        time_dialog.bind(
            on_save=lambda inst, val: self.on_time_selected(session_type, val)
        )
        time_dialog.open()

        _set_window_size((orig_w, orig_h))

    def on_time_selected(self, session_type, time_val):
        formatted_time = time_val.strftime("%I:%M %p")
        if session_type == "AM" and "am_time_btn" in self.ids:
            self.ids.am_time_btn.text = f"AM: {formatted_time}"
        elif session_type == "PM" and "pm_time_btn" in self.ids:
            self.ids.pm_time_btn.text = f"PM: {formatted_time}"

    def toggle_all_am(self, checkbox, active):
        """Toggles all AM checkboxes across all staff rows."""
        for row in self.master_attendance_data:
            row["am_checked"] = active
        search_txt = self.ids.search_input.text if "search_input" in self.ids else ""
        self.filter_attendance_list(search_txt)

    def toggle_all_pm(self, checkbox, active):
        """Toggles all PM checkboxes across all staff rows."""
        for row in self.master_attendance_data:
            row["pm_checked"] = active
        search_txt = self.ids.search_input.text if "search_input" in self.ids else ""
        self.filter_attendance_list(search_txt)


class StaffAttendanceRow(RecycleDataViewBehavior, MDBoxLayout):
    staff_id = StringProperty("")
    staff_name = StringProperty("")
    staff_role = StringProperty("")
    photo_url = StringProperty("")
    am_checked = BooleanProperty(False)
    pm_checked = BooleanProperty(False)
    index = None

    def get_staff_screen(self):
        """Walks up the widget hierarchy or searches app.root for StaffAttendanceScreen."""
        curr = self.parent
        while curr:
            if isinstance(curr, StaffAttendanceScreen):
                return curr
            curr = curr.parent
        return _get_staff_attendance_screen()

    def refresh_view_attrs(self, rv, index, data):
        self.index = index
        self.staff_id = data.get("staff_id", "")
        self.staff_name = data.get("staff_name", "")
        self.staff_role = data.get("staff_role", "General")
        self.am_checked = data.get("am_checked", False)
        self.pm_checked = data.get("pm_checked", False)
        self.photo_url = data.get("photo_url", "")
        return super().refresh_view_attrs(rv, index, data)

    def on_am_toggle(self, checkbox, active):
        self.am_checked = active
        screen = self.get_staff_screen()
        if screen and self.index is not None and self.index < len(screen.master_attendance_data):
            screen.master_attendance_data[self.index]["am_checked"] = active

    def on_pm_toggle(self, checkbox, active):
        self.pm_checked = active
        screen = self.get_staff_screen()
        if screen and self.index is not None and self.index < len(screen.master_attendance_data):
            screen.master_attendance_data[self.index]["pm_checked"] = active

    def save_row_data(self):
        """Saves or deletes single staff attendance record using active screen date."""
        app = MDApp.get_running_app()
        screen = self.get_staff_screen()

        # Retrieve date directly from screen instance
        if screen and hasattr(screen, "selected_date") and screen.selected_date:
            date_record = str(screen.selected_date)
        else:
            date_record = date.today().strftime("%Y-%m-%d")

        am_time_val = "08:00"
        pm_time_val = "14:00"
        if screen and hasattr(screen, "ids"):
            if "am_time_btn" in screen.ids:
                am_time_val = screen.ids.am_time_btn.text.replace("AM: ", "").strip()
            if "pm_time_btn" in screen.ids:
                pm_time_val = screen.ids.pm_time_btn.text.replace("PM: ", "").strip()

        time_in = am_time_val if self.am_checked else ""
        time_out = pm_time_val if self.pm_checked else ""
        role = self.staff_role or "Staff"
        class_name = self.staff_role or ""

        try:
            if not self.am_checked and not self.pm_checked:
                app.db.execute(
                    "DELETE FROM attendance WHERE name = ? AND date = ?",
                    (self.staff_name, date_record),
                )
            else:
                existing = app.db.fetchone(
                    "SELECT id FROM attendance WHERE name = ? AND date = ?",
                    (self.staff_name, date_record),
                )

                if existing:
                    app.db.execute(
                        """
                        UPDATE attendance 
                        SET role = ?, class_name = ?, time_in = ?, time_out = ?, synced = 0
                        WHERE name = ? AND date = ?
                        """,
                        (role, class_name, time_in, time_out, self.staff_name, date_record),
                    )
                else:
                    app.db.execute(
                        """
                        INSERT INTO attendance (name, role, class_name, time_in, time_out, date, synced)
                        VALUES (?, ?, ?, ?, ?, ?, 0)
                        """,
                        (self.staff_name, role, class_name, time_in, time_out, date_record),
                    )

            app.db.commit()
            toast(f"✅ Saved attendance for {self.staff_name} on {date_record}")
        except Exception as e:
            print(f"[DB ERROR] Failed to save staff row attendance: {e}")


class AttendanceKPICard(RecycleDataViewBehavior, MDCard):
    
    
    def refresh_view_attrs(self, rv, index, data):
        return super().refresh_view_attrs(rv, index, data)
    
    
    
    def on_kv_post(self, base_widget):
        print("ohhh")
        try:
            role, user_class, subjects_assigned = get_teacher_context()

            if role == "CLASS TEACHER" and user_class:
                self.ids.class_filter.values = [user_class]
                self.ids.class_filter.text = user_class
                self.fetch_attendance_data(user_class)
            elif role == "SUBJECT TEACHER" and subjects_assigned:
                teacher_classes = sorted(
                    list(
                        {
                            item["class"].upper()
                            for item in subjects_assigned
                            if "class" in item
                        }
                    )
                )
                if teacher_classes:
                    self.ids.class_filter.values = teacher_classes
                    self.ids.class_filter.text = teacher_classes[0]
                    self.fetch_attendance_data(teacher_classes[0])
                else:
                    self.ids.class_filter.values = ["No Classes"]
            else:
                classes = ["All Classes"] + list(DEFAULT_CLASSES)
                self.ids.class_filter.values = classes
                self.fetch_attendance_data("All Classes")
        except Exception as e:
            print(f"[ATTENDANCE CARD INIT ERROR] {e}")


    def fetch_attendance_data(self, selected_class):
        app = MDApp.get_running_app()

        state = app.get_current_state()
        current_session = state['session_name']

        # LEFT JOIN ensures every pupil is listed even with 0 attendance rows
        query = """
            SELECT 
                TRIM(UPPER(s.name)) AS student_name, 
                s.id AS student_id, 
                IFNULL(COUNT(CASE WHEN UPPER(a.term) IN ('TERM 1', 'TERM1', '1ST TERM') AND UPPER(a.status) = 'PRESENT' THEN a.id END), 0) AS t1_days,
                IFNULL(COUNT(CASE WHEN UPPER(a.term) IN ('TERM 2', 'TERM2', '2ND TERM') AND UPPER(a.status) = 'PRESENT' THEN a.id END), 0) AS t2_days,
                IFNULL(COUNT(CASE WHEN UPPER(a.term) IN ('TERM 3', 'TERM3', '3RD TERM') AND UPPER(a.status) = 'PRESENT' THEN a.id END), 0) AS t3_days
            FROM students s
            LEFT JOIN attendance a 
                ON s.id = a.user_id 
                AND a.session = ?
        """
        params = [current_session]

        if selected_class and selected_class not in ["All Classes", "No Classes"]:
            query += " WHERE TRIM(UPPER(s.class_name)) = TRIM(UPPER(?))"
            params.append(selected_class)

        query += " GROUP BY s.id, TRIM(UPPER(s.name)) ORDER BY student_name ASC"

        try:
            results = app.db.fetchall(query, tuple(params))
            rv_data = []
            total_days_sum = 0.0

            for row in results:
                name = str(row[0]) if row[0] else "UNNAMED PUPIL"
                user_id = str(row[1]) if row[1] else "N/A"
                
                t1 = float(row[2]) if row[2] is not None else 0.0
                t2 = float(row[3]) if row[3] is not None else 0.0
                t3 = float(row[4]) if row[4] is not None else 0.0
                
                total_student_days = float(t1 + t2 + t3)
                total_days_sum += total_student_days

                rv_data.append({
                    "name_text": name,
                    "id_text": user_id,
                    "t1_text": f"{t1:.1f} days",
                    "t2_text": f"{t2:.1f} days",
                    "t3_text": f"{t3:.1f} days",
                    "rate_text": f"{total_student_days:.1f} days"
                })
            

            self.ids.rv.data = rv_data

            if "overall_index" in self.ids:
                avg_days = (total_days_sum / len(rv_data)) if rv_data else 0.0
                self.ids.overall_index.text = f"Overall Attendance: {avg_days:.1f} days avg"

        except Exception as e:
            print(f"[ATTENDANCE DATA ERROR] {e}")



class AddSubjectContent(MDBoxLayout):
    """Custom content class for the MDDialog"""
    pass


class GradingRow(RecycleDataViewBehavior, MDBoxLayout):
    index = NumericProperty(None)
    student_id = StringProperty("")
    student_name = StringProperty("")
    test1 = StringProperty("")
    test2 = StringProperty("")
    exam = StringProperty("")
    total = StringProperty("0.0")
    grade = StringProperty("-")
    class_name = StringProperty("")
    subject = StringProperty("")
    photo_url = StringProperty("")

    def refresh_view_attrs(self, rv, index, data):
        """Populates widget attributes when recycled during scrolling."""
        self.index = index
        return super().refresh_view_attrs(rv, index, data)

    def update_record(self, field, value):
        """Calculates total and grade locally as inputs change."""
        if field == 'test1':
            self.test1 = value
        elif field == 'test2':
            self.test2 = value
        elif field == 'exam':
            self.exam = value

        try:
            t1 = float(self.test1) if self.test1 else 0.0
            t2 = float(self.test2) if self.test2 else 0.0
            ex = float(self.exam) if self.exam else 0.0

            total_score = t1 + t2 + ex
            self.total = str(total_score)
            self.grade = self.calculate_grade(total_score)
        except ValueError:
            pass

    def calculate_grade(self, total):
        if total >= 80: return "A"
        elif total >= 70: return "B"
        elif total >= 60: return "C"
        elif total >= 50: return "P"
        return "F"

    def save_row_data(self):
        """Saves current row scores directly to SQLite."""
        app = MDApp.get_running_app()
        if self.class_name in ["Select Class", ""] or self.subject in ["Select Subject", "No Subjects Found", ""]:
            toast("❌ Select a valid class and subject first.")
            return

        state = app.get_current_state() if hasattr(app, 'get_current_state') else {}
        term = state.get('term_name', 'TERM 1')
        session = state.get('session_name', '2025-2026')

        def safe_float(val):
            try:
                return float(val) if val else 0.0
            except ValueError:
                return 0.0

        try:
            t1 = safe_float(self.test1)
            t2 = safe_float(self.test2)
            ex = safe_float(self.exam)
            tot = safe_float(self.total)

            exists = app.db.fetchone("""
                SELECT id FROM student_scores 
                WHERE student_id = ? AND subject = ? AND term = ? AND session = ?
            """, (self.student_id, self.subject, term, session))

            if exists:
                record_id = exists['id'] if isinstance(exists, dict) or hasattr(exists, 'keys') else exists[0]
                app.db.execute("""
                    UPDATE student_scores 
                    SET student_name = ?, class_name = ?, test1 = ?, test2 = ?, exam = ?, total = ?, grade = ?, synced = 0
                    WHERE id = ?
                """, (self.student_name, self.class_name, t1, t2, ex, tot, self.grade, record_id))
            else:
                app.db.execute("""
                    INSERT INTO student_scores (
                        student_id, student_name, class_name, subject, test1, test2, exam, total, grade, term, session, synced
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """, (self.student_id, self.student_name, self.class_name, self.subject, t1, t2, ex, tot, self.grade, term, session))

            app.db.commit()
            toast(f"✅ Saved scores for {self.student_name}")
        except Exception as e:
            toast(f"[DB ERROR] Save failed: {e}")



class StudentListRow(RecycleDataViewBehavior, MDCard):
    """Row widget recycled dynamically during scrolling."""
    index = NumericProperty(None)
    student_id = StringProperty("")
    student_name = StringProperty("")
    student_class = StringProperty("")
    photo_url = StringProperty("")
    last_message = StringProperty("")
    last_time = StringProperty("")
    unread = NumericProperty(0)

    def refresh_view_attrs(self, rv, index, data):
        """Called when widget is populated with new data from RV data list."""
        self.index = index
        return super().refresh_view_attrs(rv, index, data)

    def _refresh_parent_list(self):
        """Locates the parent StudentsScreen to re-render the student list."""
        app = MDApp.get_running_app()
        students_screen = None

        try:
            students_screen = app.root.get_screen('students_list')
        except Exception:
            try:
                students_screen = app.get_inner_screen('students_list')
            except Exception as e:
                print(f"[UI ERROR] Could not locate StudentsScreen: {e}")

        if students_screen and hasattr(students_screen, 'load_students'):
            students_screen.load_students()

    def open_chat(self):
        """Tapping the student card opens the teacher <-> student conversation."""
        app = MDApp.get_running_app()
        chat = app.root.get_screen("chat_screen")
        chat.open_for(self.student_id, self.student_name, self.student_class, self.photo_url)

    def trigger_rename(self, student_id=None, current_name=None):
        student_id = student_id or self.student_id
        current_name = current_name or self.student_name
        self.rename_target_id = student_id
        self.rename_input = MDTextField(
            text=current_name,
            hint_text="Enter new name",
            mode="rectangle"
        )
        self.photo_input = MDTextField(
            text=self.photo_url or "",
            hint_text="Photo link (https://...) - optional",
            mode="rectangle"
        )
        form = MDBoxLayout(
            orientation="vertical",
            spacing=dp(12),
            size_hint_y=None,
            height=dp(160),
            padding=[0, dp(4), 0, 0],
        )
        form.add_widget(self.rename_input)
        form.add_widget(self.photo_input)
        self.rename_dialog = MDDialog(
            title="Edit Student",
            type="custom",
            content_cls=form,
            buttons=[
                MDFlatButton(
                    text="CANCEL", 
                    on_release=lambda x: self.rename_dialog.dismiss()
                ),
                MDFlatButton(
                    text="SAVE", 
                    theme_text_color="Custom", 
                    text_color=self.theme_cls.primary_color, 
                    on_release=self.execute_rename
                ),
            ],
        )
        self.rename_dialog.open()

    def execute_rename(self, *args):
        new_name = self.rename_input.text.strip()
        if not new_name:
            return
        photo_url = normalize_photo_url(self.photo_input.text)
        if photo_url and not photo_url.lower().startswith(("http://", "https://")):
            toast("The photo link must start with https://")
            return
        app = MDApp.get_running_app()
        try:
            result = app.db.execute(
                f"UPDATE students SET name = ?, photo_url = ?{app.unsynced_clause('students')} WHERE id = ?",
                (new_name, photo_url, self.rename_target_id)
            )
            if result is None:
                toast("Could not save the changes.")
                return
            app.db.commit()
            self.rename_dialog.dismiss()
            self._refresh_parent_list()
        except Exception as e:
            print(f"[DATABASE ERROR] Rename failed: {e}")

    def trigger_delete(self, student_id=None, current_name=None):
        student_id = student_id or self.student_id
        current_name = current_name or self.student_name
        self.delete_target_id = student_id
        self.delete_dialog = MDDialog(
            title="Confirm Deletion",
            text=f"Are you sure you want to permanently delete {current_name} (ID: {student_id})?",
            buttons=[
                MDFlatButton(
                    text="CANCEL", 
                    on_release=lambda x: self.delete_dialog.dismiss()
                ),
                MDFlatButton(
                    text="DELETE", 
                    theme_text_color="Custom", 
                    text_color=(1, 0, 0, 1), 
                    on_release=self.execute_delete
                ),
            ],
        )
        self.delete_dialog.open()

    def execute_delete(self, *args):
        try:
            conn = sqlite3.connect(school_db_text)
            cursor = conn.cursor()
            cursor.execute(
                "DELETE FROM students WHERE id = ?", 
                (self.delete_target_id,)
            )
            conn.commit()
            conn.close()
            self.delete_dialog.dismiss()
            self._refresh_parent_list()
        except Exception as e:
            print(f"[DATABASE ERROR] Deletion failed: {e}")
            


class AttendanceRowCard(MDCard):
    name_text = StringProperty("")
    rate_text = StringProperty("")



class ClassSubjectAssignRow(RecycleDataViewBehavior, MDBoxLayout):
    """Row with a checkbox to assign school subjects to a specific class."""
    subject_name = StringProperty("")
    is_selected = BooleanProperty(False)
    _index = None  # Tracks the row's position in the RecycleView data

    def refresh_view_attrs(self, rv, index, data):
        """Called by the RecycleView when it creates or reuses a row."""
        self._index = index
        return super().refresh_view_attrs(rv, index, data)

    def on_checkbox_active(self, checkbox, value):
        """Updates the master data array so selections survive scrolling."""
        if self._index is not None and self.parent:
            rv = self.parent.parent
            rv.data[self._index]['is_selected'] = value



class AssignSubjectContent(MDBoxLayout):
    """Container for the Bulk Assignment dialog."""
    pass



class SubjectsScreen(MDScreen):
    dialog = None
    
    def on_pre_enter(self):
        self.load_subjects_into_screen()
    
    

    def go_back_to_dashboard(self):
        # A back button on the Students Screen to return to the hub
        self.manager.transition.direction = 'right'
        self.manager.current = 'dashboard_main'
    
    
    
    def show_add_subject_dialog(self):
        """Creates and opens the Add Subject pop-up with a list of current subjects."""
        self.subject_content = AddSubjectContent()
        if not self.dialog:
            self.dialog = MDDialog(
                title="Manage School Subjects",
                type="custom",
                content_cls=self.subject_content,
                buttons=[
                    MDFlatButton(
                        text="CLOSE",
                        theme_text_color="Custom",
                        text_color=self.theme_cls.error_color,
                        on_release=lambda x: self.dialog.dismiss()
                    ),
                    MDFlatButton(
                        text="ADD NEW",
                        theme_text_color="Custom",
                        text_color=self.theme_cls.primary_color,
                        on_release=self.save_subject
                    ),
                    MDFlatButton(
                        text="ASSIGN TO CLASS",
                        theme_text_color="Custom",
                        text_color=self.theme_cls.primary_color,
                        on_release=self.open_class_assignment_dialog
                    ),
                ],
            )
        #self.load_subjects_into_dialog()
        self.dialog.open()
        
     
     
     
    def load_subjects_into_dialog(self):
        """Populates the RecycleView with subjects specifically mapped to the selected class."""
        app = MDApp.get_running_app()
        role, user_class, _ = get_teacher_context()
        selected_class = user_class
        
        print(self.ids)
        try:
            app.db.execute("""
                CREATE TABLE IF NOT EXISTS class_subjects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    class_name TEXT, 
                    subject_name TEXT, 
                    UNIQUE(class_name, subject_name)
                )
            """)
            
            # ADDED DISTINCT
            subjects = app.db.fetchall("""
                SELECT DISTINCT subject_name FROM class_subjects WHERE UPPER(class_name) = ?
                UNION
                SELECT DISTINCT subject FROM student_scores WHERE UPPER(class_name) = ?
                ORDER BY subject_name ASC
            """, (selected_class.upper(), selected_class.upper()))
            
            print(subjects)
            
            if hasattr(self.subject_content.ids, 'subject_rv'):
                self.subject_content.ids.subject_rv.data = [
                    {"viewclass": "SubjectListRow", "subject_name": row[0], "target_class": selected_class} 
                    for row in subjects
                ]
                
        except Exception as e:
            print(f"[DB ERROR] Could not load subjects into dialog: {e}")

     
     
    def load_subjects_into_screen(self):
        """Populates the RecycleView with subjects specifically mapped to the selected class."""
        app = MDApp.get_running_app()
        self.subject_content = []
        
        role, user_class, subjects_assigned = get_teacher_context()
        selected_class = user_class
        
            
            
        try:
            app.db.execute("""
                CREATE TABLE IF NOT EXISTS class_subjects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, 
                    class_name TEXT, 
                    subject_name TEXT, 
                    UNIQUE(class_name, subject_name)
                )
            """)
            
            
            if role == "SUBJECT TEACHER" and subjects_assigned:
                subjects = subjects_assigned
                print(subjects)
                for row in subjects:
                    print(row["subject"])
                    self.subject_content.append({
                        "viewclass": "SubjectListRow",
                        "subject_name":  row["subject"],
                        "target_class": user_class,
                    })
                                

            
            if role == "CLASS TEACHER":
                # ADDED DISTINCT
                subjects = app.db.fetchall("""
                    SELECT DISTINCT subject_name FROM class_subjects WHERE UPPER(class_name) = ?
                    UNION
                    SELECT DISTINCT subject FROM student_scores WHERE UPPER(class_name) = ?
                    ORDER BY subject_name ASC
                """, (selected_class.upper(), selected_class.upper()))
            
                for row in subjects:
                    self.subject_content.append({
                        "viewclass": "SubjectListRow",
                        "subject_name":  row[0],
                        "target_class": user_class,
                    })
                    
                    
            if "ADMIN" in role:
                try:
                    all_subjects = app.db.fetchall("SELECT subject_name FROM subjects ORDER BY subject_name ASC")

                    for row in all_subjects:
                        self.subject_content.append({
                            "viewclass": "SubjectListRow",
                            "subject_name":  row[0],
                            "target_class": user_class,
                        })
                                        
                except Exception as e:
                    print(f"[DB ERROR] Could not fetch all subjects: {e}")
                

            if "subject_rv" in self.ids:
                self.ids.subject_rv.data = self.subject_content
                self.ids.sub_dash_count.text = str(len(self.subject_content))
                            
            
            
        except Exception as e:
            print(f"[DB ERROR] Could not load subjects into dialog: {e}")
  
       
        
    def save_subject(self, *args):
        """Saves a brand new subject and instantly maps it to the current class."""
        subject_name = self.subject_content.ids.subject_input.text.strip().upper()
        
        role, user_class, _ = get_teacher_context()
        target_class = user_class
        
        if subject_name and target_class != "Select Class":
            app = MDApp.get_running_app()
            
            app.db.execute("CREATE TABLE IF NOT EXISTS subjects(subject_name TEXT UNIQUE)")
            app.db.execute("CREATE TABLE IF NOT EXISTS class_subjects (id INTEGER PRIMARY KEY AUTOINCREMENT, class_name TEXT, subject_name TEXT, UNIQUE(class_name, subject_name))")
            
            app.db.execute("INSERT OR IGNORE INTO subjects(subject_name) VALUES (?)", (subject_name,))
            app.db.execute("INSERT OR IGNORE INTO class_subjects(class_name, subject_name) VALUES (?, ?)", (target_class, subject_name))
            
            app.db.commit()
            
            self.subject_content.ids.subject_input.text = ""
            self.load_subjects_into_dialog() 
            self.update_subject_spinner(target_class) 
        else:
            self.subject_content.ids.subject_input.error = True
            print("❌ Select a class and enter a subject name first.")


    def open_class_assignment_dialog(self, *args):
        """Opens a secondary dialog to assign checked subjects to a class."""
        if self.dialog:
            self.dialog.dismiss()

        app = MDApp.get_running_app()
        role, user_class, _ = get_teacher_context()
        selected_class = user_class
        self.assign_content = AssignSubjectContent()
        self.assign_content.ids.target_class_spinner.text = selected_class
        
        try:
            all_subjects = app.db.fetchall("SELECT subject_name FROM subjects ORDER BY subject_name ASC")
            
            self.assign_content.ids.assign_rv.data = [
                {"subject_name": row[0], "is_selected": False} for row in all_subjects
            ]
        except Exception as e:
            print(f"[DB ERROR] Could not fetch all subjects: {e}")

        self.assign_dialog = MDDialog(
            title="Assign Subjects",
            type="custom",
            content_cls=self.assign_content,
            buttons=[
                MDFlatButton(
                    text="CANCEL",
                    theme_text_color="Custom",
                    text_color=self.theme_cls.error_color,
                    on_release=lambda x: self.assign_dialog.dismiss()
                ),
                MDFlatButton(
                    text="SAVE ASSIGNMENTS",
                    theme_text_color="Custom",
                    text_color=self.theme_cls.primary_color,
                    on_release=self.save_bulk_assignments
                ),
            ],
        )
        self.assign_dialog.open()


    def save_bulk_assignments(self, *args):
        """Reads the selected checkboxes, saves them to the DB, and refreshes the UI."""
        target_class = self.assign_content.ids.target_class_spinner.text
        
        if target_class in ["Select Class", "Select Target Class"]:
            print("❌ Please choose a valid target class from the spinner.")
            return

        selected_subjects = [
            item["subject_name"] for item in self.assign_content.ids.assign_rv.data 
            if item.get("is_selected") is True
        ]

        if not selected_subjects:
            print("❌ No subjects were selected.")
            return

        app = MDApp.get_running_app()
        try:
            app.db.execute("CREATE TABLE IF NOT EXISTS class_subjects (id INTEGER PRIMARY KEY AUTOINCREMENT, class_name TEXT, subject_name TEXT, UNIQUE(class_name, subject_name))")
            
            for subject in selected_subjects:
                app.db.execute("""
                    INSERT OR IGNORE INTO class_subjects (class_name, subject_name) 
                    VALUES (?, ?)
                """, (target_class, subject))
                
            app.db.commit()
            print(f"✅ Successfully assigned {len(selected_subjects)} subjects to {target_class}.")
            
            self.assign_dialog.dismiss()
            
            if self.ids.class_spinner.text == target_class:
                self.load_subjects_into_screen()
            
        except Exception as e:
            print(f"[DATABASE ERROR] Bulk assignment failed: {e}")




# =============================================================================
# CHAT MEDIA  (pictures + voice notes)
# Files travel through the school's Google Drive (the same account the database sync uses)
# as a temporary mailbox and are deleted from Drive once the other device has them. On each device they live only as plain files in
# <app data>/chat_media - the database stores just a small label (kind + file name).
# =============================================================================
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_VOICE_BYTES = 3 * 1024 * 1024




def media_path(name):
    folder = os.path.join(MDApp.get_running_app().user_data_dir, "chat_media")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, os.path.basename(name or ""))


def format_duration(secs):
    secs = max(0, int(secs or 0))
    return f"{secs // 60}:{secs % 60:02d}"



class _AndroidSound:
    """Fallback player (android.media.MediaPlayer) for phones where Kivy's SoundLoader finds no audio provider."""

    def __init__(self, path):
        from jnius import autoclass
        self._mp = autoclass("android.media.MediaPlayer")()
        self._mp.setDataSource(path)
        self._mp.prepare()
        self._cb = None
        self._ev = None

    def bind(self, on_stop=None, **_):
        self._cb = on_stop

    def play(self):
        self._mp.start()
        self._ev = Clock.schedule_interval(self._poll, 0.4)

    def _poll(self, dt):
        try:
            playing = self._mp.isPlaying()
        except Exception:
            playing = False
        if not playing:
            self._release()
            if self._cb:
                self._cb()
            return False

    def stop(self):
        self._release()

    def _release(self):
        if self._ev is not None:
            self._ev.cancel()
            self._ev = None
        mp, self._mp = self._mp, None
        if mp is not None:
            try:
                mp.stop()
            except Exception:
                pass
            try:
                mp.release()
            except Exception:
                pass


def load_sound(path):
    """Return a playable sound for `path`, or None."""
    from kivy.core.audio import SoundLoader
    if not path or not os.path.isfile(path):
        return None
    sound = None
    try:
        sound = SoundLoader.load(path)
    except Exception:
        sound = None
    if sound:
        return sound
    if platform == "android":
        try:
            return _AndroidSound(path)
        except Exception as e:
            print(f"[MEDIA] MediaPlayer fallback failed: {e}")
    return None


class VoicePlayer:
    """Plays one voice note at a time; tapping the playing one stops it."""

    sound = None
    bubble = None

    @classmethod
    def toggle(cls, bubble, path):
        if cls.bubble is bubble:
            cls.stop()
            return
        cls.stop()
        sound = load_sound(path)
        if not sound:
            toast("This device can't play that voice note.")
            return
        cls.sound, cls.bubble = sound, bubble
        bubble.playing = True
        sound.bind(on_stop=lambda *a: cls._ended(sound))
        sound.play()

    @classmethod
    def _ended(cls, sound):
        if cls.sound is sound:          # ignore the stop event of a note we replaced
            cls.stop()

    @classmethod
    def stop(cls):
        sound, bubble = cls.sound, cls.bubble
        cls.sound = cls.bubble = None
        if bubble:
            bubble.playing = False
        if sound:
            sound.stop()


class VoiceRecorder:
    """Thin wrapper over plyer's audio recorder (Android: MediaRecorder, .3gp)."""

    started = 0

    @classmethod
    def start(cls, path):
        from plyer import audio
        audio.file_path = path
        audio.start()
        cls.started = time.time()

    @classmethod
    def stop(cls):
        from plyer import audio
        audio.stop()
        return int(time.time() - cls.started)


class AnnouncementRow(RecycleDataViewBehavior, MDCard):
    """One announcement in the admin list, with its Teachers / Students switches."""

    ann_id = NumericProperty(0)
    title = StringProperty("")
    body = StringProperty("")
    show_teachers = BooleanProperty(True)
    show_students = BooleanProperty(True)

    def _screen(self):
        return MDApp.get_running_app().root.get_screen("announcements_admin")

    def on_toggle(self, audience, value):
        # RecycleView re-applies row data to recycled widgets, which also fires the
        # checkbox. Only a real tap (value differs from the stored flag) is saved.
        current = self.show_teachers if audience == "teachers" else self.show_students
        if bool(value) == bool(current):
            return
        column = "show_teachers" if audience == "teachers" else "show_students"
        app = MDApp.get_running_app()
        app.db.execute(
            f"UPDATE announcements SET {column} = ?, updated_at = ?, synced = 0 WHERE id = ?",
            (1 if value else 0, utc_now_text(), int(self.ann_id)),
        )
        app.db.commit()
        # reload the list next frame so the row data matches the database again
        Clock.schedule_once(lambda dt: self._screen().load_announcements(), 0)

    def edit(self):
        self._screen().open_editor(
            int(self.ann_id), self.title, self.body, self.show_teachers, self.show_students
        )

    def confirm_delete(self):
        self._screen().confirm_delete(int(self.ann_id), self.title or self.body[:40])


class AnnouncementsAdminScreen(MDScreen):
    """Admin-only: write announcements and choose who sees each one."""

    editor_dialog = None
    delete_dialog = None
    _editing_id = None
    _editor_content = None

    def on_pre_enter(self, *args):
        role, _, _ = get_teacher_context()
        if "ADMIN" not in role:
            toast("Only an admin can edit announcements.")
            app = MDApp.get_running_app()
            Clock.schedule_once(lambda dt: setattr(app.root, "current", "main_tabs"), 0)
            return
        self.load_announcements()

    def load_announcements(self):
        app = MDApp.get_running_app()
        rows = app.db.fetchall(
            "SELECT id, title, body, show_teachers, show_students "
            "FROM announcements WHERE COALESCE(deleted, 0) = 0 ORDER BY id DESC"
        )
        self.ids.ann_rv.data = [
            {
                "ann_id": int(r["id"]),
                "title": r["title"] or "",
                "body": r["body"] or "",
                "show_teachers": bool(r["show_teachers"]),
                "show_students": bool(r["show_students"]),
            }
            for r in rows
        ]
        if "ann_empty" in self.ids:
            self.ids.ann_empty.opacity = 0 if rows else 1

    def open_editor(self, ann_id=None, title="", body="", show_teachers=True, show_students=True):
        content = Factory.AnnouncementEditContent()
        content.ids.title_input.text = title or ""
        content.ids.body_input.text = body or ""
        content.ids.teachers_check.active = bool(show_teachers)
        content.ids.students_check.active = bool(show_students)
        self._editing_id = ann_id
        self._editor_content = content
        self.editor_dialog = MDDialog(
            title="Edit announcement" if ann_id else "New announcement",
            type="custom",
            content_cls=content,
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda x: self.editor_dialog.dismiss()),
                MDFillRoundFlatButton(text="SAVE", on_release=lambda x: self.save_announcement()),
            ],
        )
        self.editor_dialog.open()

    def save_announcement(self):
        content = self._editor_content
        title = content.ids.title_input.text.strip()
        body = content.ids.body_input.text.strip()
        if not body:
            content.ids.body_input.error = True
            return
        for_teachers = 1 if content.ids.teachers_check.active else 0
        for_students = 1 if content.ids.students_check.active else 0

        app = MDApp.get_running_app()
        if self._editing_id:
            result = app.db.execute(
                "UPDATE announcements SET title = ?, body = ?, show_teachers = ?, "
                "show_students = ?, updated_at = ?, synced = 0 WHERE id = ?",
                (title, body, for_teachers, for_students, utc_now_text(), self._editing_id),
            )
        else:
            result = app.db.execute(
                "INSERT INTO announcements "
                "(global_id, title, body, show_teachers, show_students, updated_at, synced) "
                "VALUES (?, ?, ?, ?, ?, ?, 0)",
                (str(uuid.uuid4()), title, body, for_teachers, for_students, utc_now_text()),
            )
        if result is None:
            toast("Could not save the announcement.")
            return
        app.db.commit()
        self.editor_dialog.dismiss()
        self.load_announcements()
        toast("Announcement saved")

    def confirm_delete(self, ann_id, label):
        self.delete_dialog = MDDialog(
            title="Delete announcement?",
            text=f"'{label}' will be removed for everyone.",
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda x: self.delete_dialog.dismiss()),
                MDFlatButton(
                    text="DELETE",
                    theme_text_color="Custom",
                    text_color=(0.7, 0.22, 0.18, 1),
                    on_release=lambda x: self._delete(ann_id),
                ),
            ],
        )
        self.delete_dialog.open()

    def _delete(self, ann_id):
        app = MDApp.get_running_app()
        # soft delete: the row stays (flagged for sync) so the deletion reaches the
        # cloud copy too, and both audience switches go off so nobody still sees it
        app.db.execute(
            "UPDATE announcements SET deleted = 1, show_teachers = 0, show_students = 0, "
            "updated_at = ?, synced = 0 WHERE id = ?",
            (utc_now_text(), ann_id),
        )
        app.db.commit()
        self.delete_dialog.dismiss()
        self.load_announcements()


class ChatBubble(MDBoxLayout):
    """One message. `mine` = sent by the logged-in staff member (right-aligned)."""

    text = StringProperty("")
    time_text = StringProperty("")
    mine = BooleanProperty(False)
    bubble_w = NumericProperty(0)
    kind = StringProperty("text")          # 'text', 'image' or 'voice'
    media_path = StringProperty("")
    duration_text = StringProperty("")
    playing = BooleanProperty(False)

    def toggle_play(self):
        VoicePlayer.toggle(self, self.media_path)


class ChatScreen(MDScreen):
    """Conversation between the logged-in teacher/admin and one student."""

    student_id = StringProperty("")
    student_name = StringProperty("")
    student_class = StringProperty("")
    student_photo = StringProperty("")
    recording = BooleanProperty(False)
    rec_text = StringProperty("")
    _rec_event = None
    _rec_path = ""

    _poll_event = None
    _signature = None
    _old_softinput = ""

    # ---- entry point used by the student list -------------------------------
    def open_for(self, student_id, student_name, student_class="", photo_url=""):
        self.student_id = str(student_id)
        self.student_name = student_name or ""
        self.student_class = student_class or ""
        self.student_photo = photo_url or ""
        app = MDApp.get_running_app()
        app.root.transition.direction = "left"
        app.root.current = "chat_screen"

    # ---- screen lifecycle ---------------------------------------------------
    def on_pre_enter(self, *args):
        # keep the message box above the on-screen keyboard (Android)
        self._old_softinput = Window.softinput_mode
        Window.softinput_mode = "below_target"
        self._signature = None
        self.ids.msg_input.text = ""
        self.load_messages(force=True)

    def on_enter(self, *args):
        self._stop_polling()
        self._poll_event = Clock.schedule_interval(self._poll, 5)

    def on_leave(self, *args):
        self._stop_polling()
        if self.recording:
            self._finish_recording(send=False)     # leaving mid-recording discards it
        VoicePlayer.stop()
        Window.softinput_mode = self._old_softinput

    def _stop_polling(self):
        if self._poll_event:
            self._poll_event.cancel()
            self._poll_event = None

    def _poll(self, dt):
        self.load_messages()

    # ---- data ---------------------------------------------------------------
    def load_messages(self, force=False):
        app = MDApp.get_running_app()
        key = app.get_chat_user_key()

        sig_row = app.db.fetchone(
            "SELECT COUNT(*), COALESCE(MAX(id), 0), "
            "COALESCE(SUM(CASE media_status WHEN 'queued' THEN 1 WHEN 'sent' THEN 2 "
            "WHEN 'delivered' THEN 3 WHEN 'failed' THEN 4 ELSE 0 END), 0) FROM messages "
            "WHERE student_id = ? AND staff_key = ?",
            (self.student_id, key),
        )
        signature = (sig_row[0], sig_row[1], sig_row[2]) if sig_row else (0, 0, 0)
        if not force and signature == self._signature:
            return
        self._signature = signature

        rows = app.db.fetchall(
            """
            SELECT body, sender, created_at,
                   COALESCE(kind, 'text') AS kind,
                   COALESCE(media_name, '') AS media_name,
                   COALESCE(media_secs, 0) AS media_secs,
                   COALESCE(media_status, '') AS media_status
            FROM (
                SELECT id, body, sender, created_at, kind, media_name, media_secs, media_status FROM messages
                WHERE student_id = ? AND staff_key = ?
                ORDER BY created_at DESC, id DESC LIMIT 300
            ) ORDER BY created_at ASC, id ASC
            """,
            (self.student_id, key),
        )

        # opening (or being on) the conversation counts as reading it
        cur = app.db.execute(
            "UPDATE messages SET is_read = 1, synced = 0 "
            "WHERE student_id = ? AND staff_key = ? AND sender = 'student' AND is_read = 0",
            (self.student_id, key),
        )
        if cur is not None and cur.rowcount > 0:
            app.db.commit()

        VoicePlayer.stop()
        box = self.ids.chat_box
        box.clear_widgets()
        if not rows:
            box.add_widget(
                MDLabel(
                    text="No messages yet.\nWrite the first one below.",
                    halign="center",
                    theme_text_color="Secondary",
                    font_style="Body2",
                    size_hint_y=None,
                    height=dp(90),
                )
            )
        max_w = max((self.width or Window.width) - dp(16), dp(220)) * 0.78
        for r in rows:
            kind = r["kind"]
            text = str(r["body"])
            path = ""
            if kind in ("image", "voice"):
                path = media_path(r["media_name"])
                if not os.path.exists(path):
                    # media lives only on the device that sent/received it
                    text = "[Photo - not on this device]" if kind == "image" else "[Voice note - not on this device]"
                    kind = "text"
            if kind == "image":
                width = dp(230)
            elif kind == "voice":
                width = dp(210)
            else:
                width = self._bubble_width(text, max_w)
            box.add_widget(
                ChatBubble(
                    text=text,
                    time_text=self._stamp(r),
                    mine=(r["sender"] == "staff"),
                    bubble_w=width,
                    kind=kind,
                    media_path=path,
                    duration_text=format_duration(r["media_secs"]),
                )
            )
        Clock.schedule_once(self._scroll_to_end, 0.1)

    # ---- pictures & voice notes ---------------------------------------------
    def _need_relay(self):
        # Sending never needs the network: it is saved on this phone and queued.
        return True

    def pick_photo(self):
        if not self._need_relay():
            return
        if platform == "android":
            try:
                from android.permissions import request_permissions, Permission
                wanted = [Permission.READ_EXTERNAL_STORAGE]
                if hasattr(Permission, "READ_MEDIA_IMAGES"):
                    wanted.append(Permission.READ_MEDIA_IMAGES)
                request_permissions(wanted)
            except Exception as e:
                print(f"[MEDIA] Permission request failed: {e}")
        try:
            from plyer import filechooser

            def _chosen(selection):
                if selection:
                    Clock.schedule_once(lambda dt: self._photo_chosen(selection[0]), 0)
            filechooser.open_file(on_selection=_chosen, multiple=False, title="Choose a picture",
                                  filters=[("Pictures", "*.jpg", "*.jpeg", "*.png")])
            return
        except Exception:
            pass                                  # no system picker: fall back to the built-in one
        from kivymd.uix.filemanager import MDFileManager
        if getattr(self, "_file_manager", None) is None:
            self._file_manager = MDFileManager(
                exit_manager=self._close_file_manager,
                select_path=self._photo_chosen,
                ext=[".jpg", ".jpeg", ".png"],
            )
        start = "/storage/emulated/0" if platform == "android" else os.path.expanduser("~")
        self._file_manager.show(start)

    def _close_file_manager(self, *args):
        if getattr(self, "_file_manager", None):
            self._file_manager.close()

    def _photo_chosen(self, path):
        self._close_file_manager()
        self._start_send("image", path, 0)

    def _mic_allowed(self):
        if platform != "android":
            return True
        try:
            from android.permissions import check_permission, request_permissions, Permission
            if check_permission(Permission.RECORD_AUDIO):
                return True
            request_permissions([Permission.RECORD_AUDIO])
            toast("Allow the microphone, then tap the mic again.")
            return False
        except Exception as e:
            print(f"[MEDIA] Mic permission check failed: {e}")
            return True

    def toggle_recording(self):
        """Tap once to start recording, tap again to stop and send."""
        if not self.recording:
            if not self._need_relay() or not self._mic_allowed():
                return
            path = os.path.join(tempfile.gettempdir(), f"vn_{uuid.uuid4().hex}.3gp")
            try:
                VoiceRecorder.start(path)
            except Exception as e:
                print(f"[MEDIA] Recording failed to start: {e}")
                toast("Voice recording is not available on this device.")
                return
            self._rec_path = path
            self.recording = True
            self.rec_text = "Recording 0:00  -  tap the red button to send"
            self._rec_event = Clock.schedule_interval(self._tick_recording, 1)
        else:
            self._finish_recording(send=True)

    def _tick_recording(self, dt):
        self.rec_text = f"Recording {format_duration(time.time() - VoiceRecorder.started)}  -  tap the red button to send"

    def _finish_recording(self, send):
        if self._rec_event:
            self._rec_event.cancel()
            self._rec_event = None
        self.recording = False
        self.rec_text = ""
        try:
            secs = VoiceRecorder.stop()
        except Exception as e:
            print(f"[MEDIA] Recording failed to stop: {e}")
            return
        path = self._rec_path
        if not send:
            self._discard(path)
        elif secs < 1 or not os.path.exists(path):
            toast("Voice note too short.")
            self._discard(path)
        else:
            self._start_send("voice", path, secs, delete_source=True)

    @staticmethod
    def _discard(path):
        try:
            os.remove(path)
        except OSError:
            pass

    def _start_send(self, kind, src, secs, delete_source=False):
        """Saves the picture / voice note on THIS phone and queues it for delivery.

        Nothing waits on the network: the message appears in the chat straight away and the
        app puts it in the school Google Drive mailbox as soon as this phone is online. Drive holds
        it until the other side is online and collects it (then it is deleted from Drive).
        """
        if not self._need_relay():
            return
        ext = os.path.splitext(src)[1].lower().lstrip(".")
        if kind == "image" and ext not in ("jpg", "jpeg", "png"):
            toast("Only JPG or PNG pictures can be sent.")
            return
        limit = MAX_IMAGE_BYTES if kind == "image" else MAX_VOICE_BYTES
        try:
            size = os.path.getsize(src)
        except OSError:
            toast("Could not read that file.")
            return
        if size > limit:
            toast(f"File too large (max {limit // (1024 * 1024)} MB).")
            if delete_source:
                self._discard(src)
            return

        app = MDApp.get_running_app()
        item_id = uuid.uuid4().hex
        name = f"{item_id}.{ext}"
        try:
            shutil.copyfile(src, media_path(name))
        except OSError as e:
            print(f"[MEDIA] Could not save a local copy: {e}")
            toast("Could not save the file on this phone.")
            return
        finally:
            if delete_source:
                self._discard(src)

        cur = app.db.execute(
            "INSERT INTO messages (global_id, student_id, staff_key, sender, body, created_at, "
            "is_read, synced, kind, media_name, media_secs, media_status) "
            "VALUES (?, ?, ?, 'staff', ?, ?, 1, 0, ?, ?, ?, 'queued')",
            (item_id, self.student_id, app.get_chat_user_key(),
             "[Photo]" if kind == "image" else "[Voice note]",
             utc_now_text(), kind, name, int(secs)),
        )
        if cur is None:
            toast("Could not save the message.")
            return
        app.db.commit()
        self.load_messages(force=True)
        app.flush_outbox()



    @staticmethod
    def _stamp(row):
        """Time under a bubble; for media you sent it also says where delivery stands."""
        stamp = format_chat_time(row["created_at"], with_date=True)
        if row["sender"] == "staff":
            stamp += {
                "queued": "  -  Waiting to send",
                "sent": "  -  Sent",
                "delivered": "  -  Delivered",
                "failed": "  -  Not sent",
            }.get(row["media_status"], "")
        return stamp

    @staticmethod
    def _bubble_width(text, max_w):
        """Width that hugs short messages and wraps long ones at max_w."""
        padding = dp(24)
        try:
            probe = CoreLabel(text=text, font_size=sp(14), font_name="Roboto")
            probe.refresh()
            natural = probe.texture.size[0] if probe.texture else max_w
        except Exception:
            natural = max_w
        return max(dp(76), min(natural + padding, max_w))

    def _scroll_to_end(self, dt):
        self.ids.chat_scroll.scroll_y = 0

    def send_message(self):
        field = self.ids.msg_input
        text = field.text.strip()[:2000]
        if not text or not self.student_id:
            return
        app = MDApp.get_running_app()
        result = app.db.execute(
            "INSERT INTO messages "
            "(global_id, student_id, staff_key, sender, body, created_at, is_read, synced) "
            "VALUES (?, ?, ?, 'staff', ?, ?, 1, 0)",
            (str(uuid.uuid4()), self.student_id, app.get_chat_user_key(), text, utc_now_text()),
        )
        if result is None:
            toast("Message could not be saved.")
            return
        app.db.commit()
        field.text = ""
        self.load_messages(force=True)
        Clock.schedule_once(lambda dt: setattr(field, "focus", True), 0.05)


class StudentsScreen(MDScreen):
    
    all_students = []  # Store raw tuples for filtering
    
    
    def go_back_to_dashboard(self):
        # A back button on the Students Screen to return to the hub
        self.manager.transition.direction = 'right'
        self.manager.current = 'dashboard_main'
        
    _refresh_event = None
    _message_signature = None

    def on_enter(self):
        """Fetch and populate students when screen is displayed."""
        self.load_students()
        self._stop_refresh()
        # pick up new messages while the list is open (cheap check, reloads only on change)
        self._refresh_event = Clock.schedule_interval(self._refresh_if_new_messages, 10)

    def on_leave(self, *args):
        self._stop_refresh()

    def _stop_refresh(self):
        if self._refresh_event:
            self._refresh_event.cancel()
            self._refresh_event = None

    def _refresh_if_new_messages(self, dt):
        app = MDApp.get_running_app()
        row = app.db.fetchone(
            "SELECT COUNT(*), COALESCE(MAX(id), 0), COALESCE(SUM(is_read), 0) "
            "FROM messages WHERE staff_key = ?",
            (app.get_chat_user_key(),),
        )
        signature = tuple(row) if row else None
        if signature != self._message_signature:
            self.load_students()

    def load_students(self):
        app = MDApp.get_running_app()
        role, user_class, subjects_assigned = get_teacher_context()
        
        try:
            if role == "CLASS TEACHER" and user_class:
                query = "SELECT id, name, class_name, photo_url FROM students WHERE UPPER(class_name) = ? ORDER BY name ASC"
                params = (user_class.upper(),)
                class_title = f"Class: {user_class}"
            elif role == "SUBJECT TEACHER" and subjects_assigned:
                teacher_classes = sorted(list({item['class'].upper() for item in subjects_assigned if 'class' in item}))
                
                query = "SELECT id, name, class_name, photo_url FROM students WHERE UPPER(class_name) = ? ORDER BY name ASC"
                params = (teacher_classes[0].upper(),)
                class_title = f"Class: {teacher_classes[0]}"
                
            else:
                query = "SELECT id, name, class_name, photo_url FROM students ORDER BY name ASC"
                params = ()
                class_title = "Class: All Classes"

            rows = app.db.fetchall(query, params)
            self.all_students = self._with_chat_info(app, rows or [])

            # remember what the message table looked like, so the timer only reloads on change
            sig = app.db.fetchone(
                "SELECT COUNT(*), COALESCE(MAX(id), 0), COALESCE(SUM(is_read), 0) "
                "FROM messages WHERE staff_key = ?",
                (app.get_chat_user_key(),),
            )
            self._message_signature = tuple(sig) if sig else None

            # Update Labels
            if "class_name_lbl" in self.ids:
                self.ids.class_name_lbl.text = class_title
            if "pupil_count_lbl" in self.ids:
                self.ids.pupil_count_lbl.text = f"Total Pupils: {len(self.all_students)}"

            # Populate RecycleView (keeps any text typed in the search box)
            search = self.ids.search_field.text if "search_field" in self.ids else ""
            self.filter_students(search)

        except Exception as e:
            print(f"[DB ERROR] Failed to load student records: {e}")

    def _with_chat_info(self, app, rows):
        """Adds photo / last message / unread count to each student and orders the list.

        Students you have exchanged messages with come first, newest conversation on top
        (a message you send counts too). Everyone else follows alphabetically.
        Tuple layout: (id, name, class, photo_url, last_message, last_at_utc, unread)
        """
        key = app.get_chat_user_key()

        latest = {}
        for m in app.db.fetchall(
            """
            SELECT m.student_id, m.body, m.sender, m.created_at
            FROM messages m
            JOIN (
                SELECT student_id, MAX(id) AS last_id
                FROM messages WHERE staff_key = ? GROUP BY student_id
            ) x ON m.id = x.last_id
            """,
            (key,),
        ):
            latest[str(m["student_id"])] = m

        unread = {
            str(u["student_id"]): int(u["n"])
            for u in app.db.fetchall(
                "SELECT student_id, COUNT(*) AS n FROM messages "
                "WHERE staff_key = ? AND sender = 'student' AND is_read = 0 "
                "GROUP BY student_id",
                (key,),
            )
        }

        with_chat, without_chat = [], []
        for r in rows:
            sid = str(r[0])
            base = (sid, str(r[1]), str(r[2]), str(r[3] or ""))
            m = latest.get(sid)
            if m:
                preview = " ".join(str(m["body"]).split())
                if m["sender"] == "staff":
                    preview = "You: " + preview
                with_chat.append(base + (preview, m["created_at"], unread.get(sid, 0)))
            else:
                without_chat.append(base + ("", "", 0))

        with_chat.sort(key=lambda item: item[5], reverse=True)
        return with_chat + without_chat

    def render_students(self, records):
        """Converts raw database rows into dictionary format required by RecycleView."""
        self.ids.rv.data = [
            {
                "student_id": str(row[0]),
                "student_name": str(row[1]),
                "student_class": str(row[2]),
                "photo_url": row[3],
                "last_message": row[4],
                "last_time": format_chat_time(row[5]) if row[5] else "",
                "unread": int(row[6]),
            }
            for row in records
        ]

    def filter_students(self, search_text=""):
        """Filters cached data list directly."""
        query = search_text.strip().lower()
        if not query:
            self.render_students(self.all_students)
            return

        filtered_results = [
            row for row in self.all_students
            if query in str(row[0]).lower() or query in str(row[1]).lower()
        ]
        self.render_students(filtered_results)
        
  


class AcademicKPICard(RecycleDataViewBehavior, MDCard):
    
    def refresh_view_attrs(self, rv, index, data):
        return super().refresh_view_attrs(rv, index, data)
    
    def on_kv_post(self, base_widget):
        app = MDApp.get_running_app()
        try:
            role, user_class, subjects_assigned = get_teacher_context()

            if role == "CLASS TEACHER" and user_class:
                self.ids.class_filter.values = [user_class]
                self.ids.class_filter.text = user_class
                
                subjects = app.db.fetchall("SELECT DISTINCT subject FROM student_scores WHERE class_name = ?", (user_class,))
                sub_values = ["All Subjects"] + [s[0] for s in subjects] if subjects else ["All Subjects"]
                self.ids.subject_filter.values = sub_values
                self.fetch_academic_data(user_class, "All Subjects")

            elif role == "SUBJECT TEACHER" and subjects_assigned:
                teacher_classes = list({item['class'].upper() for item in subjects_assigned if 'class' in item})
                teacher_subjects = list({item['subject'].upper() for item in subjects_assigned if 'subject' in item})
                
                self.ids.class_filter.values = teacher_classes if teacher_classes else ["No Classes"]
                self.ids.subject_filter.values = ["All Assigned"] + teacher_subjects
                
                default_class = teacher_classes[0] if teacher_classes else "All Classes"
                self.ids.class_filter.text = default_class
                self.fetch_academic_data(default_class, "All Assigned")

            else:
                classes = ["All Classes"] + list(DEFAULT_CLASSES)
                self.ids.class_filter.values = classes
                subjects = app.db.fetchall("SELECT DISTINCT subject FROM student_scores")
                self.ids.subject_filter.values = ["All Subjects"] + [s[0] for s in subjects] if subjects else ["All Subjects"]
                self.fetch_academic_data("All Classes", "All Subjects")
        except Exception as e:
            print(f"[ACADEMIC CARD INIT ERROR] {e}")


    def fetch_academic_data(self, selected_class, selected_subject):
        app = MDApp.get_running_app()
        role, user_class, subjects_assigned = get_teacher_context()
        
        state = getattr(app, 'get_current_state', lambda: {})() or {}
        state = app.get_current_state()
        current_term = state['term_name']
        current_session = state['session_name']

        # Start from master 'students' table to guarantee every pupil is returned
        query = """
            SELECT 
                s.name AS student_name, 
                s.id AS student_id, 
                IFNULL(ROUND(AVG(CASE WHEN UPPER(sc.term) IN ('TERM 1', 'TERM1', '1ST TERM') THEN sc.total END), 1), 0.0) AS t1, 
                IFNULL(ROUND(AVG(CASE WHEN UPPER(sc.term) IN ('TERM 2', 'TERM2', '2ND TERM') THEN sc.total END), 1), 0.0) AS t2, 
                IFNULL(ROUND(AVG(CASE WHEN UPPER(sc.term) IN ('TERM 3', 'TERM3', '3RD TERM') THEN sc.total END), 1), 0.0) AS t3 
            FROM students s
            LEFT JOIN student_scores sc 
                ON s.id = sc.student_id 
                AND sc.session = ?
        """
        filters = []
        params = [current_session]

        # Subject filters applied inside the join or query
        if selected_subject == "All Assigned" and role == "SUBJECT TEACHER":
            assigned_subs = [item['subject'].upper() for item in subjects_assigned]
            if assigned_subs:
                placeholders = ",".join(["?"] * len(assigned_subs))
                filters.append(f"UPPER(sc.subject) IN ({placeholders})")
                params.extend(assigned_subs)
        elif selected_subject and selected_subject not in ["All Subjects", "All Assigned"]:
            filters.append("UPPER(sc.subject) = UPPER(?)")
            params.append(selected_subject)

        if selected_class and selected_class not in ["All Classes", "No Classes"]:
            filters.append("UPPER(s.class_name) = UPPER(?)")
            params.append(selected_class)

        if filters:
            query += " WHERE " + " AND ".join(filters)

        query += " GROUP BY s.id, s.name ORDER BY s.name ASC"

        try:
            results = app.db.fetchall(query, tuple(params))
            rv_data = []

            t1_sum, t2_sum, t3_sum = 0.0, 0.0, 0.0
            total_students = len(results)

            for row in results:
                t1_val = float(row[2]) if row[2] is not None else 0.0
                t2_val = float(row[3]) if row[3] is not None else 0.0
                t3_val = float(row[4]) if row[4] is not None else 0.0

                t1_sum += t1_val
                t2_sum += t2_val
                t3_sum += t3_val

                rv_data.append({
                    "name_text": str(row[0]),
                    "id_text": str(row[1]),
                    "t1_text": f"{t1_val:.1f}%",
                    "t2_text": f"{t2_val:.1f}%",
                    "t3_text": f"{t3_val:.1f}%"
                })

            self.ids.rv.data = rv_data

            # Term averages using explicit float division
            avg_t1 = (t1_sum / total_students) if total_students > 0 else 0.0
            avg_t2 = (t2_sum / total_students) if total_students > 0 else 0.0
            avg_t3 = (t3_sum / total_students) if total_students > 0 else 0.0

            for widget_id, val in [("t1_stat", avg_t1), ("t2_stat", avg_t2), ("t3_stat", avg_t3),
                                   ("term1_stat", avg_t1), ("term2_stat", avg_t2), ("term3_stat", avg_t3)]:
                if widget_id in self.ids:
                    self.ids[widget_id].value_num = float(val)
                    self.ids[widget_id].value_text = f"{val:.1f}%"

            avg_overall = float((avg_t1 + avg_t2 + avg_t3) / 3.0)

            for widget_id in ["overall_stat", "avg_stat", "academic_stat"]:
                if widget_id in self.ids:
                    self.ids[widget_id].value_num = avg_overall
                    self.ids[widget_id].value_text = f"{avg_overall:.1f}%"

        except Exception as e:
            print(f"[ACADEMIC DATA ERROR] {e}")



class ProjectFMD_SplashScreen(MDScreen):
    def __init__(self, **kwargs):
        # Guarantee name is assigned prior to ScreenManager registration
        kwargs.setdefault('name', 'ProjectFMD_SplashScreen')
        super().__init__(**kwargs)
        
        
    def on_enter(self):
        if getattr(MDApp.get_running_app(), 'unified', False):
            return
        Clock.schedule_once(self.prompt_approval, 3.0)
       
    def prompt_approval(self, dt=None):
        self.auth_email_input = MDTextField(hint_text="Enter Email", icon_left="email")
        self.auth_pass_input = MDTextField(hint_text="Enter Password", password=True, icon_left="key")
        
        content_box = MDBoxLayout(orientation="vertical", spacing="10dp", adaptive_height=True)
        content_box.add_widget(self.auth_email_input)
        content_box.add_widget(self.auth_pass_input)

        self.auth_dialog = MDDialog(
            title="SYSTEM LOGIN",
            type="custom",
            auto_dismiss=False,
            content_cls=content_box,
            buttons=[
                MDFillRoundFlatButton(text="Login", on_release=self.verify_and_open_dashboard)
            ]
        )
        self.auth_dialog.open()
  
  
    def verify_and_open_dashboard(self, instance):
        app = MDApp.get_running_app()
        entered_email = self.auth_email_input.text.strip()
        entered_password = self.auth_pass_input.text.strip()

        # 1. FIRST: Check staff_auth_ledger table (Admin / Super Admin)
        auth_record = app.db.fetchone(
            "SELECT id, username, clearance_level FROM staff_auth_ledger WHERE username = ? AND password_hash = ?", 
            (entered_email, entered_password)
        )
        
        if auth_record:
            user_id = auth_record['id']
            user_name = auth_record['username']
            role = auth_record['clearance_level']
            
            # Fetch additional staff info if available
            staff_info = app.db.fetchone(
                "SELECT class_assigned, subjects_assigned FROM staff WHERE email = ? OR name = ?",
                (entered_email, user_name)
            )

            class_assigned = ""
            subjects_assigned = []

            if staff_info:
                staff_dict = dict(staff_info)
                class_assigned = staff_dict.get('class_assigned', '')
                raw_subjects = staff_dict.get('subjects_assigned', '[]')
                if isinstance(raw_subjects, str):
                    try:
                        subjects_assigned = json.loads(raw_subjects)
                    except Exception:
                        subjects_assigned = []
                else:
                    subjects_assigned = raw_subjects or []

            app.chat_user_key = f"admin:{user_id}"
            self._set_and_load_session_state(app, user_id, user_name, role, class_assigned, subjects_assigned)
            self._transition_and_route(app)
            return

        # 2. SECOND: Check staff table (Teachers / Staff)
        staff_record = app.db.fetchone(
            "SELECT id, name, role, class_assigned, subjects_assigned FROM staff WHERE (email = ? OR id = ?) AND password = ?", 
            (entered_email, entered_email, entered_password)
        )
        
        if staff_record:
            staff_dict = dict(staff_record)

            user_id = staff_dict.get('id')
            user_name = staff_dict.get('name') or staff_dict.get('user_name') or 'User'
            role = staff_dict.get('role') or staff_dict.get('clearance_level') or 'STAFF'
            class_assigned = staff_dict.get('class_assigned') or ''

            # Parse subjects assigned safely
            raw_subjects = staff_dict.get('subjects_assigned', '[]')
            if isinstance(raw_subjects, str):
                try:
                    subjects_assigned = json.loads(raw_subjects)
                except Exception:
                    subjects_assigned = []
            else:
                subjects_assigned = raw_subjects or []

            # Save session data directly into current_app_state
            app.chat_user_key = f"staff:{user_id}"
            self._set_and_load_session_state(app, user_id, user_name, role, class_assigned, subjects_assigned)
            self._transition_and_route(app)
        else:
            # 3. Failed Authentication
            self.auth_pass_input.error = True
            self.auth_pass_input.helper_text = "Invalid Email or Password"


    def _set_and_load_session_state(self, app, user_id, username, role, class_assigned, subjects_assigned):
        """Writes context data directly into current_app_state DB table and updates app memory."""
        
        # 1. Update running app properties
        app.admin_name = username
        app.clearance_level = role
        app.assigned_class = class_assigned if class_assigned else "None"

        try:
            # 2. Write to 'current_app_state' table using app.set_current_state method
            if hasattr(app, 'set_current_state'):
                app.set_current_state(
                    logged_user_id=user_id,
                    user_name=username,
                    user_role=role,
                    class_assigned=class_assigned,
                    subjects_assigned=subjects_assigned
                )
            
            # 3. Read back updated state to verify sync
            if hasattr(app, 'get_current_state'):
                app.get_current_state()

            print(f"✅ [SESSION UPDATED] Logged in user '{username}' saved into current_app_state.")

        except Exception as e:
            print(f"[STATE SAVE ERROR] Failed to update current_app_state: {e}")


    def _transition_and_route(self, app):
        if not app.root or not hasattr(app.root, "has_screen"):
            print("❌ [ERROR] Root ScreenManager is not initialized properly.")
            return

        if app.root.has_screen("main_tabs"):
            app.root.current = "main_tabs"
            
            self.auth_dialog.dismiss()
        else:
            print(
                f"❌ [ERROR] Screen 'main_tabs' missing! Registered screens: {app.root.screen_names}"
            )


class CircularProgress(MDBoxLayout):
  

    value_text = StringProperty("0%")
    title_text = StringProperty("Stat")
    value_num = NumericProperty(0)







class SchoolDB:
    def __init__(self, db_path):
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row

        # STEP 1: Implement the Threading Lock
        # self.db_lock = threading.Lock()

        # STEP 2: Establish Device Identity and Merge Schema
        self.device_id = self._get_or_create_device_id()
        self._ensure_merge_schema()

    def _get_or_create_device_id(self):
        """Generates or retrieves a persistent unique ID for this specific installation."""
        device_id_file = os.path.join(os.path.dirname(school_db_text) or ".", "device_identity.txt")

        if os.path.exists(device_id_file):
            with open(device_id_file, "r") as f:
                return f.read().strip()

        else:
            new_id = str(uuid.uuid4())

            with open(device_id_file, "w") as f:
                f.write(new_id)

            return new_id

    def _ensure_merge_schema(self):
        """Alters existing tables to support multi-device row-level syncing."""

        cursor = self.conn.cursor()

        tables_to_upgrade = ['budget', 'petty_cashbook']

        for table in tables_to_upgrade:

            try:
                cursor.execute(
                    f"ALTER TABLE {table} ADD COLUMN global_id TEXT"
                )

                cursor.execute(
                    f"ALTER TABLE {table} ADD COLUMN last_modified REAL"
                )

                cursor.execute(
                    f"ALTER TABLE {table} ADD COLUMN device_id TEXT"
                )

            except sqlite3.OperationalError:
                pass

            try:
                cursor.execute(
                    f"SELECT id FROM {table} WHERE global_id IS NULL"
                )

                untracked_rows = cursor.fetchall()

                for row in untracked_rows:

                    cursor.execute(
                        f"""
                        UPDATE {table}
                        SET global_id = ?,
                            last_modified = ?,
                            device_id = ?
                        WHERE id = ?
                        """,
                        (
                            str(uuid.uuid4()),
                            time.time(),
                            self.device_id,
                            row['id']
                        )
                    )

            except sqlite3.OperationalError:
                pass

        self.conn.commit()

    # ---------------------------------------------------------
    # FETCH ONE
    # ---------------------------------------------------------
    def fetchone(self, query, params=()):
        try:
            cursor = self.conn.cursor()
            cursor.execute(query, params)
            return cursor.fetchone()

        except Exception as e:
            print(f"[DB FETCHONE ERROR] {e}")
            return None

    # ---------------------------------------------------------
    # FETCH ALL
    # ---------------------------------------------------------
    def fetchall(self, query, params=()):
        try:
            cursor = self.conn.cursor()
            cursor.execute(query, params)
            return cursor.fetchall()

        except Exception as e:
            print(f"[DB FETCHALL ERROR] {e}")
            return []

    # ---------------------------------------------------------
    # EXECUTE
    # ---------------------------------------------------------
    def execute(self, query, params=()):
        """
        Executes a SQL statement using a fresh cursor.

        Returns:
            sqlite3.Cursor on success
            None on failure
        """
        try:
            cursor = self.conn.cursor()
            cursor.execute(query, params)
            return cursor

        except sqlite3.Error as e:
            print("\n========== DB EXECUTE ERROR ==========")
            print(f"ERROR  : {e}")
            print(f"QUERY  : {query}")
            print(f"PARAMS : {params}")
            print("======================================\n")
            return None
    # ---------------------------------------------------------
    # COMMIT
    # ---------------------------------------------------------
    def commit(self):
        self.conn.commit()




class TeacherAppMethods:
    dialog = None
    
    
    chat_user_key = ""                   # 'staff:<id>' or 'admin:<id>', set at login
    
    def teacher_init_state(self):
        self.settings_dialog = None
        self.do_layout = True
        self.current_logged_in_admin = "admin" 



    # =========================================================================
    # ONLINE STATUS  (drives whether cloud pictures are shown)
    # =========================================================================
    def flush_outbox(self, *args):
        """Chat screen calls this after sending: wake the sync engine now."""
        self.kick_sync()

    def refresh_online_status(self, *args):
        threading.Thread(target=self._probe_online, daemon=True).start()

    def _probe_online(self):
        # port 443 (not 53): DNS-port connections are blocked on many networks
        online = False
        for host in (("1.1.1.1", 443), ("8.8.8.8", 443)):
            try:
                socket.create_connection(host, timeout=3).close()
                online = True
                break
            except OSError:
                continue
        if not online:
            try:
                online = requests.get("https://www.gstatic.com/generate_204", timeout=4).status_code in (200, 204)
            except Exception:
                online = False
        self._set_online(online)

    @mainthread
    def _set_online(self, online):
        if self.is_online != online:
            self.is_online = online

    # =========================================================================
    # CHAT / ANNOUNCEMENTS / PHOTOS  - schema and small helpers
    # =========================================================================
    def get_chat_user_key(self):
        """Identifies the logged-in staff member in the messages table.

        'staff:<id>' for teachers (staff table), 'admin:<id>' for admins that log in
        through staff_auth_ledger, so the two id spaces can never collide.
        """
        if self.chat_user_key:
            return self.chat_user_key
        state = self.get_current_state() or {}
        return f"staff:{state.get('logged_user_id') or 'unknown'}"

    def unsynced_clause(self, table):
        """', sync = 0' / ', synced = 0' (whichever columns the table has) for UPDATEs."""
        result = self.db.execute(f"PRAGMA table_info({table})")
        columns = {row[1] for row in result.fetchall()} if result else set()
        parts = [f"{c} = 0" for c in ("sync", "synced") if c in columns]
        return (", " + ", ".join(parts)) if parts else ""

    def ensure_chat_and_announcement_schema(self):
        """Creates the messages / announcements tables and the photo_url columns."""
        try:
            self.db.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    global_id TEXT UNIQUE,
                    student_id TEXT NOT NULL,
                    staff_key TEXT NOT NULL,
                    sender TEXT NOT NULL,            -- 'staff' or 'student'
                    body TEXT NOT NULL,
                    created_at TEXT NOT NULL,        -- UTC, 'YYYY-MM-DD HH:MM:SS'
                    is_read INTEGER DEFAULT 0,       -- 1 once the staff member has seen it
                    synced INTEGER DEFAULT 0
                )
                """
            )
            self.db.execute(
                "CREATE INDEX IF NOT EXISTS idx_messages_thread "
                "ON messages(staff_key, student_id, id)"
            )
            self.db.execute(
                """
                CREATE TABLE IF NOT EXISTS announcements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    global_id TEXT,
                    title TEXT DEFAULT '',
                    body TEXT NOT NULL,
                    show_teachers INTEGER DEFAULT 1,
                    show_students INTEGER DEFAULT 1,
                    deleted INTEGER DEFAULT 0,
                    updated_at TEXT,
                    synced INTEGER DEFAULT 0
                )
                """
            )
            self._ensure_column("students", "photo_url", "TEXT")
            self._ensure_column("staff", "photo_url", "TEXT")
            self._ensure_column("messages", "kind", "TEXT DEFAULT 'text'")
            self._ensure_column("messages", "media_name", "TEXT")
            self._ensure_column("messages", "media_secs", "INTEGER DEFAULT 0")
            self._ensure_column("messages", "media_status", "TEXT DEFAULT ''")   # queued/sent/delivered/failed

            # first run: carry over the three announcements that used to be hard-coded
            count = self.db.fetchone("SELECT COUNT(*) FROM announcements")
            if count is not None and count[0] == 0:
                for text in reversed((
                    "Mid-Term Examinations start on Monday. Ensure all continuous assessment scores are synced.",
                    "Parent-Teacher Association (PTA) meeting scheduled for Friday at 3:00 PM.",
                    "Inter-House Sports registration deadline has been extended to Wednesday.",
                )):
                    self.db.execute(
                        "INSERT INTO announcements "
                        "(global_id, title, body, show_teachers, show_students, updated_at, synced) "
                        "VALUES (?, '', ?, 1, 1, ?, 0)",
                        (str(uuid.uuid4()), text, utc_now_text()),
                    )
            self.db.commit()
            print("✅ [SCHEMA] Chat, announcements and photo columns verified.")
        except Exception as e:
            print(f"[SCHEMA ERROR] Chat/announcement setup failed: {e}")

    # =========================================================================
    # DRIVE MAILBOX  (pictures / voice notes: send, collect, delivery ticks)
    # =========================================================================














    def verify_and_open_dashboard(self, *args):
        # Delegate to the transition routing method
        self._transition_and_route()


    def _transition_and_route(self):
        # 'self' refers directly to app here
        if not self.root or not hasattr(self.root, "has_screen"):
            print("❌ [ERROR] Root ScreenManager is not initialized properly.")
            return

        if self.root.has_screen("main_tabs"):
            self.root.current = "main_tabs"
        else:
            print(
                f"❌ [ERROR] Screen 'main_tabs' missing! Registered screens: {self.root.screen_names}"
            )


    def teacher_main_tabs_enter(self, dashboard):
        """Runs when the teacher/admin home opens. Each step is isolated: one failing tab is
        logged (logs/crash.log) and must never stop the person from getting in."""
        import traceback as _tb
        for label, step in (("dashboard", dashboard.on_enter),
                            ("tabs", self.build_bottom_navigation_tabs)):
            try:
                step()
            except Exception:
                crash_write(f"teacher_main_tabs_enter[{label}]\n" + _tb.format_exc())
                print(f"[TEACHER HOME] {label} failed:\n{_tb.format_exc()}")

    def build_bottom_navigation_tabs(self):
        """Dynamically creates and attaches the Attendance tab in Python."""
        state = self.get_current_state() or {}
        role = (state.get("user_role") or "").upper()
       
        
        
        if self.do_layout == True:
            try:
                bottom_nav = self.root.ids.get("bottom_nav")
                if not bottom_nav:
                    return
            except Exception as e:
                print(f"[DEBUG] Error accessing root IDs: {e}")
                return

            # Prevent duplicate tabs
            for child in bottom_nav.children:
                if getattr(child, "name", "") == "attendance":
                    return
                
            try:
                finance_screen = SchoolFinanceDashboard(name="SchoolFinanceDashboard")
            except Exception:
                import traceback as _tb
                crash_write("SchoolFinanceDashboard failed\n" + _tb.format_exc())
                finance_screen = MDScreen(name="SchoolFinanceDashboard")
            
                

            # 1. Instantiate target layout/screen based on role
            attendance_screen = AttendanceScreen(id="attendance_list")
            if "CLASS TEACHER" in role:
                pass
            elif "ADMIN" in role:
                attendance_screen = StaffAttendanceScreen(id="staff_attendance")
                try:
                    finance_item = MDBottomNavigationItem(
                        name="payments",
                        text="Payments",
                        icon="wallet",
                        on_tab_press=lambda instance: finance_screen.on_enter(),
                    )
                    finance_item.add_widget(finance_screen)
                    bottom_nav.add_widget(finance_item)
                except Exception:
                    import traceback as _tb
                    crash_write("payments tab failed\n" + _tb.format_exc())
                
            
            # 2. Bind tab press to trigger screen refresh
            attendance_item = MDBottomNavigationItem(
                name="attendance",
                text="Attendance",
                icon="calendar-check",
                on_tab_press=lambda instance: attendance_screen.on_enter(),
            )
            
            
            try:
                # 3. Mount widgets
                attendance_item.add_widget(attendance_screen)
                bottom_nav.add_widget(attendance_item)

                # 4. Schedule initial data load
                Clock.schedule_once(lambda dt: attendance_screen.on_enter(), 0.1)
                
            except Exception as e:
                toast(f"{e}")
                print(f"{e}")
                
            self.do_layout = False




    def check_and_heal_database_schema(self):
        """
        Creates missing tables and repairs missing columns.

        IMPORTANT:
        The fees table uses ONLY `synced` for cloud synchronization.
        The legacy `sync` column is removed from fees when possible.
        """

        try:

            # =========================================================
            # 1. CREATE TABLES THAT MAY NOT EXIST
            # =========================================================
            tables = [

                """
                CREATE TABLE IF NOT EXISTS staff (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT,
                    role TEXT,
                    subjects_assigned TEXT DEFAULT '[]',
                    sync INTEGER DEFAULT 0
                )
                """,

                """
                CREATE TABLE IF NOT EXISTS inventory_stock_config (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT UNIQUE
                )
                """,

                """
                CREATE TABLE IF NOT EXISTS students (
                    id TEXT PRIMARY KEY,
                    name TEXT,
                    class_name TEXT,
                    parent_phone TEXT,
                    sync INTEGER DEFAULT 0
                )
                """,

                """
                CREATE TABLE IF NOT EXISTS student_scores (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id TEXT,
                    subject TEXT,
                    class_name TEXT,
                    term TEXT,
                    session TEXT,
                    test1 REAL DEFAULT 0,
                    test2 REAL DEFAULT 0,
                    exam REAL DEFAULT 0,
                    total REAL DEFAULT 0,
                    grade TEXT DEFAULT '-',
                    synced INTEGER DEFAULT 0,
                    sync INTEGER DEFAULT 0
                )
                """,


                """
                CREATE TABLE IF NOT EXISTS fees (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id TEXT,
                    session_name TEXT,
                    term TEXT,
                    bal_bf REAL DEFAULT 0,
                    p1 REAL DEFAULT 0,
                    p2 REAL DEFAULT 0,
                    p3 REAL DEFAULT 0,
                    class TEXT,
                    total_bal_due REAL DEFAULT 0,
                    synced INTEGER DEFAULT 0
                )
                """,

                """
                CREATE TABLE IF NOT EXISTS budget (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT,
                    amount REAL,
                    sync INTEGER DEFAULT 0
                )
                """,

                """
                CREATE TABLE IF NOT EXISTS petty_cashbook (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    description TEXT,
                    amount REAL,
                    sync INTEGER DEFAULT 0
                )
                """,

                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_name TEXT UNIQUE
                )
                """,

                """
                CREATE TABLE IF NOT EXISTS staff_auth_ledger (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE,
                    password_hash TEXT,
                    clearance_level TEXT
                )
                """
            ]

            # =========================================================
            # 2. CREATE MISSING TABLES
            # =========================================================
            for statement in tables:
                result = self.db.execute(statement)

                if result is None:
                    print(
                        "[SCHEMA HEAL WARNING] "
                        "A table creation statement failed."
                    )

            # =========================================================
            # 3. ENSURE REQUIRED COLUMNS
            # =========================================================

            # -------------------------
            # STUDENTS
            # -------------------------
            self._ensure_column(
                "students",
                "sync",
                "INTEGER DEFAULT 0"
            )

            # -------------------------
            # STUDENT SCORES
            # -------------------------
            self._ensure_column(
                "student_scores",
                "sync",
                "INTEGER DEFAULT 0"
            )

            self._ensure_column(
                "student_scores",
                "synced",
                "INTEGER DEFAULT 0"
            )

            # -------------------------
            # STUDENT FEES
            # -------------------------
            self._ensure_column(
                "student_fees",
                "sync",
                "INTEGER DEFAULT 0"
            )

            # =========================================================
            # 4. FEES TABLE
            # =========================================================

            # Ensure the NEW synchronization flag exists.
            self._ensure_column(
                "fees",
                "synced",
                "INTEGER DEFAULT 0"
            )

            # Make sure the important BBF columns exist if an older
            # installation has an incomplete fees table.
            self._ensure_column(
                "fees",
                "session_name",
                "TEXT"
            )

            self._ensure_column(
                "fees",
                "term",
                "TEXT"
            )

            self._ensure_column(
                "fees",
                "bal_bf",
                "REAL DEFAULT 0"
            )

            self._ensure_column(
                "fees",
                "p1",
                "REAL DEFAULT 0"
            )

            self._ensure_column(
                "fees",
                "p2",
                "REAL DEFAULT 0"
            )

            self._ensure_column(
                "fees",
                "p3",
                "REAL DEFAULT 0"
            )

            self._ensure_column(
                "fees",
                "class",
                "TEXT"
            )

            self._ensure_column(
                "fees",
                "total_bal_due",
                "REAL DEFAULT 0"
            )

            # =========================================================
            # 5. BUDGET
            # =========================================================
            self._ensure_column(
                "budget",
                "sync",
                "INTEGER DEFAULT 0"
            )

            # =========================================================
            # 6. PETTY CASHBOOK
            # =========================================================
            self._ensure_column(
                "petty_cashbook",
                "sync",
                "INTEGER DEFAULT 0"
            )

            # =========================================================
            # 7. REMOVE LEGACY fees.sync COLUMN
            # =========================================================
       

            self.db.commit()

            print("✅ [SCHEMA HEAL] Database schema verified successfully.")

        except Exception as e:
            print(
                f"[SCHEMA HEAL ERROR] "
                f"Failed to repair database schema: {e}"
            )

            try:
                self.db.rollback()
            except Exception:
                pass


    def _migrate_fees_sync_to_synced(self):
        """
        One-time migration of the fees synchronization flag.

        Old:
            fees.sync = 0 -> pending
            fees.sync = 1 -> synchronized

        New:
            fees.synced = 0 -> pending
            fees.synced = 1 -> synchronized

        The migration only copies sync -> synced when the old
        sync column still exists.
        """

        try:
            # ---------------------------------------------------------
            # Create migration tracking table
            # ---------------------------------------------------------
            self.db.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    migration_name TEXT PRIMARY KEY,
                    applied_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

            # ---------------------------------------------------------
            # Check whether migration has already been completed
            # ---------------------------------------------------------
            migration = self.db.fetchone(
                """
                SELECT migration_name
                FROM schema_migrations
                WHERE migration_name = ?
                """,
                ("fees_sync_to_synced_v1",)
            )

            if migration:
                print(
                    "[MIGRATION] fees_sync_to_synced_v1 "
                    "already completed."
                )
                return

            # ---------------------------------------------------------
            # Inspect fees table
            # ---------------------------------------------------------
            result = self.db.execute(
                "PRAGMA table_info(fees)"
            )

            if result is None:
                print(
                    "[MIGRATION] Could not inspect fees table."
                )
                return

            columns = {
                row["name"]
                if hasattr(row, "keys")
                else row[1]
                for row in result.fetchall()
            }

            # ---------------------------------------------------------
            # Ensure synced exists
            # ---------------------------------------------------------
            if "synced" not in columns:

                print(
                    "[MIGRATION] Adding fees.synced..."
                )

                self.db.execute(
                    """
                    ALTER TABLE fees
                    ADD COLUMN synced INTEGER DEFAULT 0
                    """
                )

                columns.add("synced")

            # ---------------------------------------------------------
            # Copy old sync values BEFORE deleting sync
            # ---------------------------------------------------------
            if "sync" in columns:

                print(
                    "[MIGRATION] Migrating fees.sync -> fees.synced..."
                )

                result = self.db.execute(
                    """
                    UPDATE fees
                    SET synced = CASE
                        WHEN sync = 1 THEN 1
                        ELSE 0
                    END
                    """
                )

                if result is None:
                    raise RuntimeError(
                        "Failed to migrate fees.sync to fees.synced."
                    )

                print(
                    "[MIGRATION] fees synchronization values "
                    "copied successfully."
                )

            else:
                print(
                    "[MIGRATION] fees.sync does not exist. "
                    "No legacy synchronization data to copy."
                )

            # ---------------------------------------------------------
            # Mark migration complete
            # ---------------------------------------------------------
            result = self.db.execute(
                """
                INSERT INTO schema_migrations (
                    migration_name
                )
                VALUES (?)
                """,
                ("fees_sync_to_synced_v1",)
            )

            if result is None:
                raise RuntimeError(
                    "Failed to record migration status."
                )

            self.db.commit()

            print(
                "[MIGRATION] fees_sync_to_synced_v1 "
                "completed successfully."
            )

        except Exception as e:

            print(
                f"[MIGRATION ERROR] fees_sync_to_synced_v1: {e}"
            )

            try:
                self.db.rollback()
            except Exception:
                pass



    def check_and_initialize_application_state(self):
        """Dynamically validates and migrates current_app_state table columns."""
        try:
            self.db.execute("""
                CREATE TABLE IF NOT EXISTS current_app_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    session_name TEXT NOT NULL DEFAULT '2025/2026',
                    term_name TEXT NOT NULL DEFAULT 'TERM 1'
                )
            """)
            self.db.commit()

            pragma_info = self.db.fetchall("PRAGMA table_info(current_app_state)")
            existing_columns = {
                col["name"] if isinstance(col, dict) or hasattr(col, 'keys') else col[1] 
                for col in pragma_info
            }

            # Safe constant defaults for ALTER TABLE statements
            required_columns = {
                "session_name": "TEXT NOT NULL DEFAULT '2025/2026'",
                "term_name": "TEXT NOT NULL DEFAULT 'TERM 1'",
                "logged_user_id": "INTEGER",
                "user_name": "TEXT",
                "user_role": "TEXT",
                "class_assigned": "TEXT",
                "subjects_assigned": "TEXT DEFAULT '[]'",
                "last_active": "TEXT DEFAULT ''"
            }

            for col_name, col_def in required_columns.items():
                if col_name not in existing_columns:
                    print(f"[MIGRATION] Adding missing column '{col_name}' to current_app_state table...")
                    self.db.execute(f"ALTER TABLE current_app_state ADD COLUMN {col_name} {col_def}")

            self.db.commit()

            row = self.db.fetchone("SELECT id FROM current_app_state WHERE id = 1")
            if not row:
                self.set_current_state(
                    session_name="2025/2026",
                    term_name="TERM 1",
                    logged_user_id=None,
                    user_name="Guest",
                    user_role="GUEST",
                    class_assigned=None,
                    subjects_assigned=[]
                )
                
            print("✅ [APP INIT] Application state checked, migrated, and verified successfully.")

        except Exception as e:
            print(f"[APP INIT ERROR] Failed to initialize app state: {e}")


    def _ensure_column(self, table_name, column_name, column_definition):
        """
        Adds a column only when it does not already exist.
        """

        try:

            result = self.db.execute(
                f"PRAGMA table_info({table_name})"
            )

            if result is None:
                return

            existing_columns = {
                row["name"]
                if hasattr(row, "keys")
                else row[1]
                for row in result.fetchall()
            }

            if column_name not in existing_columns:

                print(
                    f"[SCHEMA] Adding {table_name}.{column_name}"
                )

                self.db.execute(
                    f"""
                    ALTER TABLE {table_name}
                    ADD COLUMN {column_name} {column_definition}
                    """
                )

        except Exception as e:

            print(
                f"[SCHEMA ERROR] Could not ensure "
                f"{table_name}.{column_name}: {e}"
            )


    def _remove_fees_sync_column(self):
        """
        Removes the obsolete `sync` column from fees.

        SQLite versions supporting DROP COLUMN can remove it directly.
        If the column doesn't exist, nothing happens.
        """

        try:

            result = self.db.execute(
                "PRAGMA table_info(fees)"
            )

            if result is None:
                return

            columns = {
                row["name"]
                if hasattr(row, "keys")
                else row[1]
                for row in result.fetchall()
            }

            if "sync" not in columns:
                return

            print(
                "[SCHEMA] Removing obsolete fees.sync column..."
            )

            self.db.execute(
                "ALTER TABLE fees DROP COLUMN sync"
            )

            print(
                "[SCHEMA] fees.sync removed successfully."
            )

        except sqlite3.OperationalError as e:

            print(
                "[SCHEMA WARNING] Could not remove "
                f"fees.sync directly: {e}"
            )

            print(
                "[SCHEMA] The column will be ignored and "
                "fees.synced remains the authoritative flag."
            )

        except Exception as e:

            print(
                f"[SCHEMA ERROR] Failed removing "
                f"fees.sync: {e}"
            )


    def get_current_state(self):
        """Retrieves active term, session, and logged-in user state safely from database cache."""
        try:
            row = self.db.fetchone(
                """
                SELECT session_name, term_name, logged_user_id, user_name, 
                    user_role, class_assigned, subjects_assigned 
                FROM current_app_state WHERE id = 1
                """
            )
            if row:
                raw_subjects = row["subjects_assigned"] if "subjects_assigned" in row.keys() else None
                try:
                    subjects_assigned = json.loads(raw_subjects) if raw_subjects else []
                except (json.JSONDecodeError, TypeError):
                    subjects_assigned = raw_subjects if isinstance(raw_subjects, list) else []

                return {
                    "session_name": row["session_name"],
                    "term_name": row["term_name"],
                    "logged_user_id": row["logged_user_id"],
                    "user_name": row["user_name"],
                    "user_role": row["user_role"],
                    "class_assigned": row["class_assigned"],
                    "subjects_assigned": subjects_assigned
                }
        except Exception as e:
            print(f"[STATE READ ERROR] Failed to load app state: {e}")

        return {
            "session_name": "2025/2026",
            "term_name": "TERM 1",
            "logged_user_id": None,
            "user_name": "Guest",
            "user_role": "GUEST",
            "class_assigned": None,
            "subjects_assigned": []
        }


    def set_current_state(self, session_name=None, term_name=None, logged_user_id=None, 
                        user_name=None, user_role=None, class_assigned=None, subjects_assigned=None):
        """Persists global app state inside SQLite cache layer safely."""
        current = self.get_current_state()

        final_session = session_name if session_name is not None else current["session_name"]
        final_term = term_name if term_name is not None else current["term_name"]
        final_user_id = logged_user_id if logged_user_id is not None else current["logged_user_id"]
        final_user_name = user_name if user_name is not None else current["user_name"]
        final_role = user_role if user_role is not None else current["user_role"]
        final_class = class_assigned if class_assigned is not None else current["class_assigned"]
        
        final_subjects_list = subjects_assigned if subjects_assigned is not None else current["subjects_assigned"]
        if isinstance(final_subjects_list, (list, dict)):
            subjects_json = json.dumps(final_subjects_list)
        else:
            subjects_json = final_subjects_list

        self.db.execute(
            """
            INSERT INTO current_app_state (
                id, session_name, term_name, logged_user_id, user_name, 
                user_role, class_assigned, subjects_assigned, last_active
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(id) DO UPDATE SET
                session_name = excluded.session_name,
                term_name = excluded.term_name,
                logged_user_id = excluded.logged_user_id,
                user_name = excluded.user_name,
                user_role = excluded.user_role,
                class_assigned = excluded.class_assigned,
                subjects_assigned = excluded.subjects_assigned,
                last_active = CURRENT_TIMESTAMP
            """,
            (final_session, final_term, final_user_id, final_user_name, final_role, final_class, subjects_json)
        )
        
        self.db.commit() 
        
        if self.root and hasattr(self.root, 'get_screen'):
            try:
                mgr = self._inner_manager()
                if mgr.has_screen('SchoolFinanceDashboard'):
                    dashboard_screen = mgr.get_screen('SchoolFinanceDashboard')
                    if hasattr(dashboard_screen, 'fetch_all_student_ledgers'):
                        dashboard_screen.fetch_all_student_ledgers()
            except Exception as screen_err:
                print(f"[STATE UPDATE WARNING] Dashboard screen update deferred: {str(screen_err)}")      


    def open_settings_modal(self):
        app = MDApp.get_running_app()
        state = app.get_current_state()
        current_term = str(state['term_name'])
        current_session = str(state['session_name'])

        if not self.settings_dialog:
            # 1. Instantiate the layout content once
            content = Factory.SettingsContentLayout()

            # 2. Build the dialog with the instantiated content
            self.settings_dialog = MDDialog(
                title="System Settings & Admin Control",
                type="custom",
                content_cls=content,
                buttons=[
                    MDFlatButton(
                        text="CLOSE",
                        theme_text_color="Custom",
                        text_color=app.theme_cls.primary_color,
                        on_release=lambda x: self.settings_dialog.dismiss()
                    ),
                ],
            )

        # 3. Update the spinners on the content instance every time the modal is opened
        self.settings_dialog.content_cls.ids.session_spinner.text = current_session
        self.settings_dialog.content_cls.ids.term_spinner.text = current_term

        self.settings_dialog.open()


    def change_admin_password(self, admin_username, old_password, new_password):
        if not all([admin_username, old_password, new_password]):
            MDSnackbar(MDLabel(text="All fields are required!")).open()
            return

        try:
            self.db.execute("SELECT password_hash FROM staff_auth_ledger WHERE username = ?", (admin_username,))
            result = self.db.fetchone()

            if result and result[0] == old_password:
                self.db.execute("UPDATE staff_auth_ledger SET password_hash = ? WHERE username = ?", (new_password, admin_username))
                self.db.commit()
                MDSnackbar(MDLabel(text=f"Password for {admin_username} updated successfully!")).open()
            else:
                MDSnackbar(MDLabel(text="Incorrect old password or admin not found!")).open()
                
        except sqlite3.Error as e:
            MDSnackbar(MDLabel(text=f"Database Error: {e}")).open()


    def create_new_admin(self, new_username, new_password, clearance_level):
        if not all([new_username, new_password, clearance_level]):
            MDSnackbar(MDLabel(text="Username, password, and clearance level are required!")).open()
            return
            
        try:
            if_admin_exists = self.db.fetchone("SELECT username FROM staff_auth_ledger WHERE username = ?", (new_username,))
            
            if if_admin_exists:
                MDSnackbar(MDLabel(text=f"The admin username '{new_username}' already exists!")).open()
            else:
                self.db.execute(
                    "INSERT INTO staff_auth_ledger (username, password_hash, clearance_level) VALUES (?, ?, ?)", 
                    (new_username, new_password, clearance_level)
                )
                self.db.commit()
                MDSnackbar(MDLabel(text=f"New admin '{new_username}' created successfully!")).open()
                
        except Exception as e:
            MDSnackbar(MDLabel(text=f"Database Error: {str(e)}")).open()


    def update_system_session_and_term(self, new_session, new_term):
        if not new_session or not new_term:
            MDSnackbar(MDLabel(text="Please select both Session and Term!")).open()
            return

        try:
            state = self.get_current_state()
            state['session_name'] = new_session
            state['term_name'] = new_term
          
            self.db.execute(
                "UPDATE system_settings SET current_session = ?, current_term = ? WHERE id = 1",
                (new_session, new_term)
            )
            self.db.commit()
            MDSnackbar(MDLabel(text=f"System updated to {new_session} - {new_term}")).open()
            
        except sqlite3.Error as e:
            MDSnackbar(MDLabel(text=f"Database Error updating state: {e}")).open()



    def apply_changes(self, new_session, new_term):
        # 1. Normalize session format (e.g., "2025/2026" -> "2025-2026")
        formatted_session = new_session.replace("/", "-").strip()
        
        # 2. Store updated values in app state
        self.set_current_state(formatted_session, new_term)
        
        # 3. Target the correct inner screen inside the nested ScreenManager
        try:
            active_screen = self._inner_manager().current_screen
            
            if hasattr(active_screen, 'load_students_for_grading'):
                active_screen.load_students_for_grading()
            elif hasattr(active_screen, 'fetch_all_student_ledgers'):
                active_screen.fetch_all_student_ledgers()
            elif hasattr(self, 'switch_session_and_repopulate'):
                self.switch_session_and_repopulate(
                    active_screen,
                    getattr(active_screen, 'student_id', None),
                    getattr(active_screen, 'class_name', None),
                    new_term,
                    formatted_session
                )
        except Exception as e:
            print(f"[UI ERROR] Could not refresh active screen: {e}")


    def switch_session_and_repopulate(self, screen, student_id, class_name, new_term, new_session):
        """
        Fetches existing data if present; otherwise, initializes empty records.
        """
        # ---------------------------------------------------------
        # 1. HANDLE STUDENT SCORES (COURSES)
        # ---------------------------------------------------------
        # Use self.db instead of app.db since we are inside the App class
        existing_scores = self.db.fetchall(
            """
            SELECT * FROM student_scores 
            WHERE student_id = ? AND term = ? AND session = ? AND UPPER(class_name) = UPPER(?)
            ORDER BY subject ASC
            """, 
            (student_id, new_term, new_session, class_name)
        )

        if existing_scores:
            print(f"[INFO] Data found for {new_session} ({new_term}). Repopulating UI...")
            # Target the screen's method
            screen.populate_subjects([dict(row) for row in existing_scores])
        else:
            print(f"[INFO] No scores found for {new_session}. Generating template...")
            class_subjects = self.db.fetchall(
                """
                SELECT DISTINCT subject_name FROM class_subjects 
                WHERE UPPER(class_name) = UPPER(?)
                """, 
                (class_name,)
            )
            
            if class_subjects:
                for sub in class_subjects:
                    self.db.execute(
                        """
                        INSERT OR IGNORE INTO student_scores 
                        (student_id, subject, class_name, term, session, test1, test2, exam, total, grade)
                        VALUES (?, ?, ?, ?, ?, 0.0, 0.0, 0.0, 0.0, '-')
                        """,
                        (student_id, sub[0], class_name, new_term, new_session)
                    )
                self.db.commit()
                
                new_scores = self.db.fetchall(
                    """
                    SELECT * FROM student_scores 
                    WHERE student_id = ? AND term = ? AND session = ?
                    ORDER BY subject ASC
                    """, 
                    (student_id, new_term, new_session)
                )
                screen.populate_subjects([dict(row) for row in new_scores])
            else:
                # Target the screen's IDs
                if hasattr(screen.ids, 'rv_subjects'):
                    screen.ids.rv_subjects.data = []

        # ---------------------------------------------------------
        # 2. HANDLE STUDENT FEES
        # ---------------------------------------------------------
        existing_fees = self.db.fetchall(
            """
            SELECT * FROM student_fees 
            WHERE student_id = ? AND term = ? AND session = ?
            """, 
            (student_id, new_term, new_session)
        )

        if existing_fees:
            screen.populate_fees_ui([dict(row) for row in existing_fees])
        else:
            # Initialize default fee records here
            pass

        # Update state labels on the Screen UI
        if hasattr(screen.ids, 'term'):
            screen.ids.term.text = f"TERM: {new_term}"
        if hasattr(screen.ids, 'result_session'):
            screen.ids.result_session.text = f"SESSION: {new_session}"


    def _inner_manager(self):
        """The ScreenManager that holds the portal screens.
        Older builds nested them inside a 'MainAppWindow' screen (ids.inner_sm);
        the merged app uses the root manager directly."""
        root = self.root
        try:
            return root.get_screen('MainAppWindow').ids.inner_sm
        except Exception:
            return root

    def get_inner_screen(self, screen_name):
        return self._inner_manager().get_screen(screen_name)

    def switch_inner_screen(self, screen_name):
        mgr = self._inner_manager()
        # the old 'dashboard' inner screen is now the bottom-navigation page
        if mgr is self.root and screen_name in ('dashboard', 'dashboard_main'):
            mgr.current = 'main_tabs'
            return
        mgr.current = screen_name
    
    
    


# ============================================================================
# STUDENT portal
# ============================================================================
"""
GESEMVILLE INTERNATIONAL ACADEMY - Student Portal

Copy this file to `main.py` in the build folder before running buildozer.
On login every screen is loaded from the signed-in student's own rows.
"""

import csv
import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from kivy.utils import platform
from kivy.config import Config

if platform not in ("android", "ios"):
    Config.set("graphics", "width", "480")
    Config.set("graphics", "height", "900")

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.resources import resource_add_path
from kivy.uix.image import Image
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import ScreenManager

from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDIconButton
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.screen import MDScreen

try:
    from kivymd.toast import toast
except Exception:  # pragma: no cover
    toast = None


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
resource_add_path(str(BASE_DIR))

# First name found next to this file is used. Prefer the short name:
# spaces in file names are a needless risk when packaging.
DB_FILENAMES = ("school.db", "GESEMVILLE INTERNATIONAL ACADEMY.db")

BIRTHDAY_COLUMNS = ("birthday", "date_of_birth", "dob")
ACTIVITY_TYPES = ("Class Work", "Home Work", "Extra Curricula Activity")

PLACEHOLDER_PHOTO = "images/placeholder.JPG"

# ---- Paystack -------------------------------------------------------------
# Production: run paystack_server.py somewhere and put its address here.
# The secret key then lives only on that server, never inside the APK.
# Development ONLY (a test key, sk_test_...). Never ship a live key in the app.
PAYSTACK_EMAIL_DOMAIN = "gesemville.school"   # students have no email on file
PAYSTACK_POLL_SECONDS = 4                      # how often we ask "has it been paid?"
PAYSTACK_POLL_TIMEOUT = 15 * 60                # stop watching after 15 minutes
PAY_DESCRIPTIONS = (
    "School Fee", "Uniform", "Books", "Cardigan", "Sports Wear", "Donation",
)

# ---- Chat -----------------------------------------------------------------
CHAT_STAFF_KEY = "OFFICE"        # staff_key stored on messages the student sends
VOICE_MAX_SECONDS = 120
IMAGE_MAX_SIDE = 1280            # pictures are shrunk to this before sending

# ---- Dashboard announcement carousel ---------------------------------------
ANNOUNCEMENT_SLIDE_SECONDS = 5

# ============================================================
# DATABASE HELPERS
# ============================================================

def resolve_db_path(user_dir=None):
    """
    Desktop: the .db next to this file (or $SCHOOL_DB).
    Android: copy the bundled .db to the app's writable data folder on
    first run, so payments/profile edits survive app updates.
    """
    env = os.environ.get("SCHOOL_DB")
    if env:
        return Path(env)

    bundled = next(
        (BASE_DIR / n for n in DB_FILENAMES if (BASE_DIR / n).exists()),
        BASE_DIR / DB_FILENAMES[0],
    )

    if platform == "android" and user_dir:
        target = Path(user_dir) / "school.db"
        if not target.exists() and bundled.exists():
            shutil.copy(str(bundled), str(target))
        return target

    return bundled


def get_db_connection(path):
    conn = sqlite3.connect(str(path), timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 20000")
    return conn


def table_exists(conn, table_name):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone() is not None


def get_columns(conn, table_name):
    if not table_exists(conn, table_name):
        return set()
    return {
        r["name"]
        for r in conn.execute(f'PRAGMA table_info("{table_name}")')
    }


def safe_float(value, default=0.0):
    try:
        return float(value or 0)
    except (ValueError, TypeError):
        return default


def format_money(value):
    return "₦{:,.2f}".format(safe_float(value))


def current_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_row_value(row, key, default=None):
    if row is None or key not in row.keys():
        return default
    value = row[key]
    return default if value is None else value


def first_existing(columns, candidates):
    for name in candidates:
        if name in columns:
            return name
    return None


def row_total(row):
    """Stored total if present, otherwise test1 + test2 + exam."""
    total = get_row_value(row, "total")
    if total not in (None, ""):
        return safe_float(total)
    return sum(
        safe_float(get_row_value(row, k)) for k in ("test1", "test2", "exam")
    )


def grade_for(score):
    """Same scale printed on the report card screen."""
    score = safe_float(score)
    if score >= 80:
        return "A"
    if score >= 70:
        return "B"
    if score >= 60:
        return "C"
    if score >= 50:
        return "P"
    return "F"


def total_sql(columns, alias):
    """SQL expression for one score row's total, based on columns present."""
    parts = [
        f"COALESCE({alias}.{c}, 0)"
        for c in ("test1", "test2", "exam")
        if c in columns
    ]
    fallback = " + ".join(parts) if parts else "0"
    if "total" in columns:
        return f"COALESCE({alias}.total, {fallback})"
    return fallback


# Passwords: plain text, or a SHA-256 hex digest if that's what the
# school database stores. New passwords keep whichever style is in use.
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def password_matches(stored, supplied):
    stored = "" if stored is None else str(stored)
    supplied = supplied or ""
    if not stored or not supplied:
        return False
    if hmac.compare_digest(stored.encode(), supplied.encode()):
        return True
    if _SHA256.match(stored.lower()):
        digest = hashlib.sha256(supplied.encode()).hexdigest()
        return hmac.compare_digest(stored.lower().encode(), digest.encode())
    return False


def encode_password(old_stored, new_plain):
    if _SHA256.match(str(old_stored or "").lower()):
        return hashlib.sha256(new_plain.encode()).hexdigest()
    return new_plain


# ============================================================
# PORTAL SERVICES (no UI code - photos, Paystack, chat media)
# ============================================================

def utc_now_str():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def utc_to_local(value):
    try:
        naive = datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
        return naive.replace(tzinfo=timezone.utc).astimezone()
    except (ValueError, TypeError):
        return None


def local_to_utc_str(value):
    """A local 'YYYY-MM-DD HH:MM:SS' string -> the UTC string the messages table uses."""
    try:
        naive = datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")
        return naive.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return utc_now_str()


def pretty_date(value):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").strftime("%d %b %Y")
    except (ValueError, TypeError):
        return ""


def format_seconds(total):
    total = max(0, int(total or 0))
    return f"{total // 60}:{total % 60:02d}"




# ---------------- student photo (pictures table) ----------------

STUDENT_TYPES = ("STUDENT", "STUDENTS", "PUPIL")


def _image_ext(blob):
    if blob[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if blob[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return ".webp"
    if blob[:3] == b"GIF":
        return ".gif"
    return None


def load_student_photo(conn, student, cache_dir):
    """
    Find the student's picture and return a file path the UI can show, or "".

    Looks in the `pictures` table: first by entity_id (the student's ID), then
    by name. The picture is stored as a BLOB, so it is written to a cache file
    (the file_path column is a desktop path that will not exist on a phone).
    The cache name contains a hash of the picture, so a changed picture is
    never shown from Kivy's image cache.
    """
    if student is None:
        return ""
    sid = str(get_row_value(student, "id", "")).strip()
    name = str(get_row_value(student, "name", "")).strip()
    cache_dir = Path(cache_dir)

    if table_exists(conn, "pictures"):
        types = ",".join("?" * len(STUDENT_TYPES))
        lookups = []
        if sid:
            lookups.append((
                "SELECT image_blob, file_path FROM pictures "
                "WHERE UPPER(TRIM(entity_id)) = UPPER(?) "
                f"AND UPPER(TRIM(entity_type)) IN ({types}) ORDER BY id DESC",
                (sid, *STUDENT_TYPES),
            ))
        if name:
            lookups.append((
                "SELECT image_blob, file_path FROM pictures "
                "WHERE UPPER(TRIM(name)) = UPPER(?) "
                f"AND UPPER(TRIM(entity_type)) IN ({types}) ORDER BY id DESC",
                (name, *STUDENT_TYPES),
            ))
        for sql, params in lookups:
            for row in conn.execute(sql, params).fetchall():
                blob = row["image_blob"]
                if blob:
                    blob = bytes(blob)
                    ext = _image_ext(blob)
                    if ext:
                        cache_dir.mkdir(parents=True, exist_ok=True)
                        safe = re.sub(r"[^A-Za-z0-9]", "", sid) or "student"
                        digest = hashlib.md5(blob).hexdigest()[:10]
                        target = cache_dir / f"photo_{safe}_{digest}{ext}"
                        if not target.exists():
                            for old in cache_dir.glob(f"photo_{safe}_*"):
                                try:
                                    old.unlink()
                                except OSError:
                                    pass
                            target.write_bytes(blob)
                        return str(target)
                path = row["file_path"]
                if path and os.path.isfile(path):
                    return str(path)

    photo_url = get_row_value(student, "photo_url", "")
    if photo_url and os.path.isfile(str(photo_url)):
        return str(photo_url)
    return ""


# ---------------- Paystack ----------------

def _http_json(url, payload=None, headers=None, timeout=20):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    request = urllib.request.Request(url, data=data, headers=hdrs)
    context = None
    try:
        import ssl
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        try:
            return json.loads(err.read().decode("utf-8"))   # Paystack explains 4xx in JSON
        except Exception:
            raise


def classify_paystack_status(status):
    status = str(status or "").lower()
    if status == "success":
        return "success"
    if status in ("failed", "reversed"):
        return "failed"
    return "pending"        # abandoned / ongoing / pending / queued ...




def apply_successful_payment(conn, ledger, reference, paid_amount, session, term):
    """
    Record a VERIFIED Paystack payment. Safe to call twice for the same
    reference: only the first call writes anything (returns None the second time).

      * payment_history  <- always (status COMPLETED, synced = 0)
      * fees.p1/p2/p3    <- only for "School Fee": the first empty payment slot
                            of the current term takes the amount, so the balance
                            on the Payments page drops. Other descriptions
                            (uniform, books ...) are logged in payment_history only.
    """
    row = conn.execute(
        "SELECT * FROM portal_paystack_payments WHERE reference = ?", (reference,)
    ).fetchone()
    if row is None:
        return None

    now = current_timestamp()
    sid = str(row["student_id"])
    description = row["description"] or "School Fee"
    slot = None

    with conn:   # one transaction: all of it, or none of it
        claimed = conn.execute(
            "UPDATE portal_paystack_payments SET status = 'SUCCESS', completed_at = ? "
            "WHERE reference = ? AND status <> 'SUCCESS'",
            (now, reference),
        ).rowcount
        if not claimed:
            return None

        if table_exists(conn, "payment_history"):
            conn.execute(
                "INSERT INTO payment_history "
                "(student_id, amount_paid, payment_desc, status, payment_date, synced) "
                "VALUES (?, ?, ?, 'COMPLETED', ?, 0)",
                (sid, paid_amount,
                 f"Paystack online payment - {description} (ref {reference})", now),
            )

        if description == "School Fee" and table_exists(conn, "fees") and session and term:
            fee_row = ledger.term_rows(sid, session).get(ledger.normalize_term(term))
            if fee_row is not None:
                for name in ("p1", "p2", "p3"):
                    if name in fee_row.keys() and safe_float(fee_row[name]) == 0:
                        conn.execute(
                            f"UPDATE fees SET {name} = ?, synced = 0 WHERE id = ?",
                            (paid_amount, fee_row["id"]),
                        )
                        slot = name
                        break

        conn.execute(
            "UPDATE portal_paystack_payments SET applied = ?, note = ? WHERE reference = ?",
            (1 if slot else 0,
             f"applied to {slot}" if slot else "logged in payment history only",
             reference),
        )

    return {"amount": paid_amount, "reference": reference,
            "description": description, "slot": slot, "date": now}


# ---------------- chat media ----------------

def sniff_image_type(head):
    if head[:3] == b"\xff\xd8\xff":
        return "jpg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def store_chat_image(src, out_dir, max_side=IMAGE_MAX_SIDE, max_bytes=8 * 1024 * 1024):
    """
    Validate that `src` really is a picture (by content, not by file name),
    shrink it, and save a copy in out_dir. Returns the new file name.
    Raises ValueError with a message that is fit to show the student.
    """
    src = Path(str(src))
    if not src.is_file():
        raise ValueError("That file could not be found.")
    with open(src, "rb") as fh:
        kind = sniff_image_type(fh.read(16))
    if kind is None:
        raise ValueError("Only pictures can be sent here.")

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = uuid.uuid4().hex

    try:
        from PIL import Image as PILImage, ImageOps
    except ImportError:
        PILImage = None

    if PILImage is not None:
        with PILImage.open(src) as im:
            im = ImageOps.exif_transpose(im)
            im.thumbnail((max_side, max_side))
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            dest = out_dir / f"{base}.jpg"
            im.save(dest, "JPEG", quality=82, optimize=True)
        return dest.name

    if src.stat().st_size > max_bytes:
        raise ValueError("That picture is too large (limit 8 MB).")
    dest = out_dir / f"{base}.{kind}"
    shutil.copyfile(src, dest)
    return dest.name


class StuVoiceRecorder:
    """Android: MediaRecorder (.m4a/AAC). Desktop: sounddevice (.wav), if installed."""

    def __init__(self, out_dir):
        self.out_dir = Path(out_dir)
        self.path = None
        self._started = 0.0
        self._recorder = None
        self._stream = None
        self._frames = []

    def start(self):
        self.out_dir.mkdir(parents=True, exist_ok=True)
        name = uuid.uuid4().hex

        if platform == "android":
            from jnius import autoclass
            MediaRecorder = autoclass("android.media.MediaRecorder")
            AudioSource = autoclass("android.media.MediaRecorder$AudioSource")
            OutputFormat = autoclass("android.media.MediaRecorder$OutputFormat")
            AudioEncoder = autoclass("android.media.MediaRecorder$AudioEncoder")
            self.path = str(self.out_dir / f"{name}.m4a")
            rec = MediaRecorder()
            rec.setAudioSource(AudioSource.MIC)
            rec.setOutputFormat(OutputFormat.MPEG_4)
            rec.setAudioEncoder(AudioEncoder.AAC)
            rec.setAudioEncodingBitRate(64000)
            rec.setAudioSamplingRate(44100)
            rec.setOutputFile(self.path)
            rec.prepare()
            rec.start()
            self._recorder = rec
        else:
            try:
                import sounddevice as sd
            except ImportError:
                raise RuntimeError(
                    "Voice notes on a PC need the 'sounddevice' package "
                    "(pip install sounddevice)."
                )
            self.path = str(self.out_dir / f"{name}.wav")
            self._frames = []

            def callback(indata, frames, time_info, status):
                self._frames.append(bytes(indata))

            self._stream = sd.RawInputStream(
                samplerate=16000, channels=1, dtype="int16", callback=callback
            )
            self._stream.start()

        self._started = time.monotonic()
        return self.path

    def stop(self):
        """Returns (path or None, seconds)."""
        seconds = int(round(time.monotonic() - self._started))
        ok = True
        if self._recorder is not None:
            try:
                self._recorder.stop()
            except Exception:
                ok = False           # Android throws if the clip was too short
            try:
                self._recorder.release()
            except Exception:
                pass
            self._recorder = None
        elif self._stream is not None:
            import wave
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None
            with wave.open(self.path, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(16000)
                wav.writeframes(b"".join(self._frames))
        return (self.path if ok else None), seconds

    def discard(self):
        path, _ = self.stop()
        for candidate in (path, self.path):
            if candidate and os.path.isfile(candidate):
                try:
                    os.remove(candidate)
                except OSError:
                    pass


# ============================================================
# CUSTOM UI COMPONENTS
# ============================================================

class StuChatBubble(MDBoxLayout):
    msg_text = StringProperty("")
    time_text = StringProperty("")
    seen = StringProperty("")
    is_sender = BooleanProperty(False)

    def _unavailable(self, text):
        self.ids.media_box.add_widget(MDLabel(
            text=text, adaptive_height=True,
            font_style="Caption", theme_text_color="Secondary",
        ))

    def add_image(self, path):
        if not path or not os.path.isfile(path):
            self._unavailable("[Picture not available on this device]")
            return
        picture = Factory.ChatImage(
            source=path, size_hint=(1, None), height=dp(190), radius=[dp(12)]
        )
        picture.bind(
            on_release=lambda *_: MDApp.get_running_app().view_chat_image(path)
        )
        self.ids.media_box.add_widget(picture)

    def add_voice(self, path, seconds):
        if not path or not os.path.isfile(path):
            self._unavailable("[Voice note not available on this device]")
            return
        app = MDApp.get_running_app()
        row = MDBoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        button = MDIconButton(
            icon="play-circle", theme_text_color="Custom",
            text_color=app.theme_cls.primary_color,
        )
        button.bind(on_release=lambda b: app.toggle_voice_playback(path, b))
        row.add_widget(button)
        row.add_widget(MDLabel(
            text=f"Voice note  {format_seconds(seconds)}",
            font_style="Body2", theme_text_color="Primary",
        ))
        self.ids.media_box.add_widget(row)


class PaymentResultCard(MDCard):
    ok = BooleanProperty(True)
    title = StringProperty("")
    amount = StringProperty("")
    message = StringProperty("")
    reference = StringProperty("")
    _modal = None

    def close(self):
        if self._modal is not None:
            self._modal.dismiss()


class NotificationCard(MDCard):
    notification_id = NumericProperty(0)
    title = StringProperty("")
    description = StringProperty("")
    when = StringProperty("")
    unread = BooleanProperty(False)


class ReportRows(MDBoxLayout):
    subject = StringProperty("")
    ca = StringProperty("0")
    exam = StringProperty("0")
    total = StringProperty("0")
    grade = StringProperty("-")


class ActivityCard(MDCard):
    title = StringProperty("")
    due_date = StringProperty("")
    subject = StringProperty("")
    max_point = StringProperty("")
    score = StringProperty("")


class PaymentRow(MDCard):
    student_name = StringProperty("")
    description = StringProperty("")
    when = StringProperty("")
    amount = StringProperty("")
    status = StringProperty("")


for _cls in (StuChatBubble, NotificationCard, ReportRows, ActivityCard, PaymentRow,
             PaymentResultCard):
    Factory.register(_cls.__name__, cls=_cls)


# ============================================================
# DASHBOARD
# ============================================================

class StuDashboardScreen(MDScreen):

    def load(self):
        app = MDApp.get_running_app()
        sid = app.current_student_id
        student = app.get_student(sid)
        if not student:
            return

        session, term = app.get_current_context()
        scores = app.get_student_scores(sid, term, session)
        totals = [row_total(r) for r in scores]
        average = sum(totals) / len(totals) if totals else None

        attendance = app.get_attendance_rate(sid, term, session)
        class_avg = app.get_class_average(student, term, session)

        hour = datetime.now().hour
        greeting = (
            "Good morning," if hour < 12
            else "Good afternoon," if hour < 17
            else "Good evening,"
        )

        def pct(v):
            return "—" if v is None else f"{v:.1f}%"

        values = {
            "dash_greeting": greeting,
            "dash_student_name": str(get_row_value(student, "name", "Student")),
            "dash_student_class": app.student_class(student) or "—",
            "dash_session": (
                f"SESSION: {session or '—'}  •  TERM: {term or '—'}"
            ),
            "dash_subjects_count": str(len(scores)),
            "dash_avg_score": pct(average),
            "dash_attendance": pct(attendance),
            "dash_class_performance": pct(class_avg),
        }
        for widget_id, text in values.items():
            if widget_id in self.ids:
                self.ids[widget_id].text = text

        self.load_announcements()

    # ---------- announcement carousel ----------

    _ann_event = None
    _ann_last_touch = 0.0
    _ann_bound = False

    def _make_slide(self, title, body, when):
        slide = MDBoxLayout(orientation="vertical", spacing=dp(2))
        if title:
            slide.add_widget(MDLabel(
                text=title, bold=True, font_style="Body2",
                size_hint_y=None, height=dp(20),
            ))
        text = MDLabel(
            text=body, font_style="Body2", theme_text_color="Secondary",
            halign="left", valign="top", max_lines=2 if title else 3,
        )
        text.bind(size=lambda inst, size: setattr(inst, "text_size", size))
        slide.add_widget(text)
        if when:
            slide.add_widget(MDLabel(
                text=when, font_style="Caption", theme_text_color="Hint",
                size_hint_y=None, height=dp(16),
            ))
        return slide

    def load_announcements(self):
        if "dash_ann_carousel" not in self.ids:
            return
        app = MDApp.get_running_app()
        carousel = self.ids.dash_ann_carousel
        for slide in carousel.slides[:]:
            carousel.remove_widget(slide)

        slides = app.get_announcement_slides(app.current_student_id)
        if not slides:
            slides = [("", "No new notices.", "")]
        for title, body, when in slides:
            carousel.add_widget(self._make_slide(title, body, when))
        carousel.index = 0

        if not self._ann_bound:
            carousel.bind(index=self._on_ann_index)
            carousel.bind(on_touch_down=self._on_ann_touch)
            self._ann_bound = True
        self._on_ann_index(carousel, 0)

        self.stop_announcements()
        if len(slides) > 1:
            self._ann_event = Clock.schedule_interval(
                self._advance_announcement, ANNOUNCEMENT_SLIDE_SECONDS
            )

    def _on_ann_touch(self, *args):
        self._ann_last_touch = Clock.get_time()   # returns None: touch carries on

    def _on_ann_index(self, carousel, index):
        total = len(carousel.slides)
        if "dash_ann_index" in self.ids:
            self.ids.dash_ann_index.text = f"{index + 1} / {total}" if total > 1 else ""

    def _advance_announcement(self, dt):
        carousel = self.ids.dash_ann_carousel
        if len(carousel.slides) < 2:
            return
        if Clock.get_time() - self._ann_last_touch < 8:   # student is reading / swiping
            return
        carousel.load_next()

    def stop_announcements(self):
        if self._ann_event is not None:
            self._ann_event.cancel()
            self._ann_event = None


# ============================================================
# PROFILE (view + edit)
# ============================================================

class ProfileScreen(MDScreen):

    def load(self):
        app = MDApp.get_running_app()
        student = app.get_student(app.current_student_id)
        if not student:
            return

        cols = get_columns(app.conn, "students")
        birthday_col = first_existing(cols, BIRTHDAY_COLUMNS)
        session, term = app.get_current_context()

        values = {
            "pf_header_name": str(get_row_value(student, "name", "")),
            "pf_header_meta": (
                f"{app.student_class(student) or '—'} • "
                f"ID {get_row_value(student, 'id', '')}"
            ),
            "pf_name": str(get_row_value(student, "name", "")),
            "pf_parent_name": str(get_row_value(student, "parent_name", "")),
            "pf_parent_phone": str(get_row_value(student, "parent_phone", "")),
            "pf_birthday": str(
                get_row_value(student, birthday_col, "") if birthday_col else ""
            ),
            "pf_password": "",  # never pre-fill a password
        }
        for widget_id, text in values.items():
            if widget_id in self.ids:
                self.ids[widget_id].text = text

        gender = str(get_row_value(student, "gender", "") or "").strip().title()
        self.ids.pf_gender.text = (
            gender if gender in ("Male", "Female") else "Select Gender"
        )

    def save_profile(self):
        app = MDApp.get_running_app()
        conn = app.conn
        sid = app.current_student_id
        student = app.get_student(sid)
        if not student:
            app.notify("Student not found.")
            return False

        name = self.ids.pf_name.text.strip()
        if not name:
            app.notify("Student name cannot be empty.")
            return False

        phone = self.ids.pf_parent_phone.text.strip()
        if phone and not re.fullmatch(r"[+\d][\d\s-]{5,19}", phone):
            app.notify("Enter a valid parent phone number.")
            return False

        new_password = self.ids.pf_password.text
        if new_password and len(new_password) < 4:
            app.notify("Password must be at least 4 characters.")
            return False

        gender = self.ids.pf_gender.text
        cols = get_columns(conn, "students")
        birthday_col = first_existing(cols, BIRTHDAY_COLUMNS)

        # Column names below come from this fixed whitelist only.
        updates = {"name": name}
        if "parent_name" in cols:
            updates["parent_name"] = self.ids.pf_parent_name.text.strip()
        if "parent_phone" in cols:
            updates["parent_phone"] = phone
        if "gender" in cols and gender in ("Male", "Female"):
            updates["gender"] = gender
        if birthday_col:
            updates[birthday_col] = self.ids.pf_birthday.text.strip()
        if new_password and "password" in cols:
            updates["password"] = encode_password(
                get_row_value(student, "password"), new_password
            )

        try:
            assignments = ", ".join(f"{c} = ?" for c in updates)
            conn.execute(
                f"UPDATE students SET {assignments} "
                "WHERE CAST(id AS TEXT) = ?",
                list(updates.values()) + [str(sid)],
            )
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            app.notify(f"Could not update profile: {exc}")
            return False

        app.current_student_name = name
        app.notify("Profile updated.")
        app.refresh_pages()
        return True


# ============================================================
# FEE LEDGER  (read-only port of the finance dashboard's maths)
# ============================================================

class StudentFinanceLedger:
    """
    Read-only, single-student version of SchoolFinanceDashboard's fee logic:

      * fetch_all_student_ledgers   -> ledger()           term-by-term balance carry-forward
      * total_paid_update_sql       -> total_paid()       THE one total_paid formula (SELECT only)
      * calculate_books_and_tuition -> books_and_tuition() books first, then tuition
      * scholarship_students        -> is_scholarship()

    Nothing here writes to the database. Payments, discounts, old-debt edits,
    rollovers and fee setup stay in the school's admin app.

    fees.total_bal_due is the TERM BILL (not the outstanding balance):
        TERM 1 balance = (bal_bf + bill) - (p1+p2+p3 + bf_to_bill - bf_from_slots)
        TERM 2 balance = (TERM 1 balance + bill) - (p1+p2+p3)
        TERM 3 balance = (TERM 2 balance + bill) - (p1+p2+p3)
    """

    TERMS = ("TERM 1", "TERM 2", "TERM 3")

    def __init__(self, conn):
        self.conn = conn

    # ---------- normalising ----------

    @staticmethod
    def normalize_session(session):
        return str(session or "").replace("-", "/").strip()

    @staticmethod
    def normalize_term(term):
        return str(term or "").strip().upper()

    # ---------- small lookups ----------

    def is_scholarship(self, student_id):
        if not table_exists(self.conn, "scholarship_students"):
            return False
        return self.conn.execute(
            "SELECT 1 FROM scholarship_students WHERE CAST(student_id AS TEXT) = ?",
            (str(student_id),),
        ).fetchone() is not None

    def latest_period(self, student_id):
        """(session, term) of the student's newest fee row - used only when
        the school's sessions table gives no current session/term."""
        cols = get_columns(self.conn, "fees")
        if not {"student_id", "session_name", "term"} <= cols:
            return "", ""
        order = "id" if "id" in cols else "rowid"
        row = self.conn.execute(
            "SELECT session_name, term FROM fees "
            f"WHERE CAST(student_id AS TEXT) = ? ORDER BY {order} DESC LIMIT 1",
            (str(student_id),),
        ).fetchone()
        return (row["session_name"], row["term"]) if row else ("", "")

    def term_rows(self, student_id, session):
        """{TERM: fee row}. If a term has duplicate rows, the newest wins
        (same as the dashboard, where the last row read replaces the earlier)."""
        cols = get_columns(self.conn, "fees")
        if not {"student_id", "session_name", "term"} <= cols:
            return {}
        slash = self.normalize_session(session)
        order = "id" if "id" in cols else "rowid"
        rows = self.conn.execute(
            "SELECT * FROM fees WHERE CAST(student_id AS TEXT) = ? "
            f"AND session_name IN (?, ?) ORDER BY {order}",
            (str(student_id), slash, slash.replace("/", "-")),
        ).fetchall()
        return {self.normalize_term(r["term"]): r for r in rows}

    # ---------- THE one total_paid formula (SELECT version) ----------

    def total_paid(self, student_id):
        """
        total_paid = (P1+P2+P3 of every term) + B/F paid - B/F taken from slots
                     + old-B/F payments that belong to the term bill
        Duplicate rows for the same student/session/term/class count once (MAX).
        Same formula as total_paid_update_sql(); this one only reads.
        """
        cols = get_columns(self.conn, "fees")
        if not {"student_id", "session_name", "term"} <= cols:
            return 0.0

        def mx(name):
            return f"MAX(COALESCE({name}, 0))" if name in cols else "0"

        slots = " + ".join(
            f"COALESCE({c}, 0)" for c in ("p1", "p2", "p3") if c in cols
        ) or "0"
        class_expr = 'COALESCE("class", \'\')' if "class" in cols else "''"

        row = self.conn.execute(
            f"""
            WITH term_totals AS (
                SELECT session_name, term, {class_expr} AS class_name,
                       MAX({slots}) + {mx('bf_paid')}
                       - {mx('bf_from_slots')} + {mx('bf_to_bill')} AS term_paid
                FROM fees
                WHERE CAST(student_id AS TEXT) = ?
                GROUP BY session_name, term, {class_expr}
            )
            SELECT COALESCE(SUM(term_paid), 0) AS total FROM term_totals
            """,
            (str(student_id),),
        ).fetchone()
        return safe_float(row["total"])

    # ---------- the ledger for one term ----------

    def ledger(self, student_id, session, term):
        session = self.normalize_session(session)
        term = self.normalize_term(term)

        out = {
            "session": session, "term": term,
            "has_record": False, "scholarship": False,
            "bal_bf": 0.0, "bf_paid": 0.0, "bill": 0.0,
            "total_due": 0.0, "paid": 0.0, "balance": 0.0,
            "p1": 0.0, "p2": 0.0, "p3": 0.0,
            "total_paid": self.total_paid(student_id),
            "class_name": "", "status": "NO RECORD",
        }

        rows = self.term_rows(student_id, session)
        active = rows.get(term)
        out["has_record"] = active is not None

        if self.is_scholarship(student_id):
            out.update(scholarship=True, status="SCHOLARSHIP")
            return out

        def num(row, key):
            return safe_float(get_row_value(row, key)) if row is not None else 0.0

        def slots(row):
            return num(row, "p1") + num(row, "p2") + num(row, "p3")

        t1, t2, t3 = (rows.get(t) for t in self.TERMS)

        # Missing earlier terms count as zero (nothing is invented).
        t1_bbf, t1_bill = num(t1, "bal_bf"), num(t1, "total_bal_due")
        t1_paid = slots(t1) + num(t1, "bf_to_bill") - num(t1, "bf_from_slots")
        t1_deficit = (t1_bbf + t1_bill) - t1_paid

        t2_bbf, t2_bill, t2_paid = t1_deficit, num(t2, "total_bal_due"), slots(t2)
        t2_deficit = (t2_bbf + t2_bill) - t2_paid

        t3_bbf, t3_bill, t3_paid = t2_deficit, num(t3, "total_bal_due"), slots(t3)
        t3_deficit = (t3_bbf + t3_bill) - t3_paid

        if term == "TERM 1":
            bbf, bill, net = t1_bbf, t1_bill, t1_deficit
            bf_paid = num(t1, "bf_paid")
            collected = t1_paid + bf_paid
        elif term == "TERM 2":
            bbf, bill, net = t2_bbf, t2_bill, t2_deficit
            bf_paid, collected = 0.0, t2_paid
        elif term == "TERM 3":
            bbf, bill, net = t3_bbf, t3_bill, t3_deficit
            bf_paid, collected = 0.0, t3_paid
        else:
            return out

        class_name = (
            get_row_value(active, "class") if active is not None else ""
        ) or ""

        out.update(
            bal_bf=bbf, bf_paid=bf_paid, bill=bill,
            total_due=bbf + bf_paid + bill,   # original B/F + bill, before B/F payments
            paid=collected, balance=net,
            p1=num(active, "p1"), p2=num(active, "p2"), p3=num(active, "p3"),
            class_name=class_name,
            status=("CLEARED" if net <= 0 else "OWING") if out["has_record"]
            else "NO RECORD",
        )
        return out

    # ---------- books first, then tuition ----------

    def books_and_tuition(self, class_name, session, term, total_paid, student_id):
        """Same rule as the dashboard: BOOKS FIRST, then TUITION. Money that
        cleared a registered old debt is not counted. Each part is credited
        once fully covered (as the dashboard does)."""
        if not class_name or not table_exists(self.conn, "tuition_books_fees"):
            return None
        session = self.normalize_session(session)
        term = self.normalize_term(term)

        cfg = self.conn.execute(
            "SELECT books_cost, tuition_fee FROM tuition_books_fees "
            "WHERE class_name = ? AND session = ? AND term = ? LIMIT 1",
            (class_name, session, term),
        ).fetchone()
        if not cfg:
            return None

        old_debt_paid = 0.0
        fee_cols = get_columns(self.conn, "fees")
        if {"bf_paid", "old_debt_set"} <= fee_cols:
            row = self.conn.execute(
                "SELECT COALESCE(MAX(bf_paid), 0) AS v FROM fees "
                "WHERE CAST(student_id AS TEXT) = ? AND session_name IN (?, ?) "
                "AND COALESCE(old_debt_set, 0) = 1",
                (str(student_id), session, session.replace("/", "-")),
            ).fetchone()
            old_debt_paid = safe_float(row["v"])

        books = safe_float(cfg["books_cost"])
        tuition = safe_float(cfg["tuition_fee"])
        pool = max(0.0, safe_float(total_paid) - old_debt_paid)

        books_paid = tuition_paid = remaining = 0.0
        if pool >= books:
            remaining = pool - books
            books_paid = books
        if remaining >= tuition:
            remaining -= tuition
            tuition_paid = tuition

        return {
            "books_cost": books, "books_paid": books_paid,
            "tuition_fee": tuition, "tuition_paid": tuition_paid,
            "overpayment": remaining,
        }


# ============================================================
# FEES / PAYMENTS (read-only)
# ============================================================

class FeePaymentScreen(MDScreen):

    def load(self):
        app = MDApp.get_running_app()
        sid = app.current_student_id
        student = app.get_student(sid)
        session, term = app.get_current_context()

        if not session or not term:
            session, term = app.ledger.latest_period(sid)

        data = app.ledger.ledger(sid, session, term)
        klass = data["class_name"] or (
            app.student_class(student) if student else ""
        )

        if student:
            self.ids.fee_student.text = str(get_row_value(student, "name", ""))
        self.ids.fee_context.text = (
            f"{klass or '—'} • {data['session'] or '—'} • {data['term'] or '—'}"
        )

        self._bind_finance(data)
        self._bind_books_tuition(
            app.ledger.books_and_tuition(
                klass, data["session"], data["term"], data["total_paid"], sid
            ) if not data["scholarship"] else None
        )
        self.load_payment_history(sid)
        return data

    def _bind_finance(self, d):
        money = format_money
        status = d["status"]
        if d["scholarship"]:
            balance_text = "SCHOLARSHIP"
        elif not d["has_record"]:
            balance_text = "No fee record"
        elif d["balance"] < 0:
            balance_text = f"CLEARED (credit {money(-d['balance'])})"
        elif d["balance"] == 0:
            balance_text = "CLEARED"
        else:
            balance_text = money(d["balance"])

        values = {
            "fee_total": money(d["total_due"]),
            "fee_paid": money(d["paid"]),
            "fee_balance": balance_text,
            "fee_bbf": money(d["bal_bf"]),
            "fee_bill": money(d["bill"]),
            "fee_p1": money(d["p1"]),
            "fee_p2": money(d["p2"]),
            "fee_p3": money(d["p3"]),
            "fee_total_paid": money(d["total_paid"]),
            "fee_status": status,
        }
        for widget_id, text in values.items():
            widget = self.ids[widget_id]
            if hasattr(widget, "value"):
                widget.value = text      # FeeLine rows
            else:
                widget.text = text       # plain labels

        total = d["total_due"]
        pct = min(100, max(0, d["paid"] / total * 100)) if total > 0 else 0
        self.ids.fee_progress.value = pct
        self.ids.fee_progress_label.text = f"Payment Progress: {pct:.0f}%"

    def _bind_books_tuition(self, bt):
        books = tuition = "—"
        if bt:
            books = f"{format_money(bt['books_paid'])} of {format_money(bt['books_cost'])}"
            tuition = (
                f"{format_money(bt['tuition_paid'])} of "
                f"{format_money(bt['tuition_fee'])}"
            )
        self.ids.fee_books.value = books
        self.ids.fee_tuition.value = tuition

    # ---------- history (with the student's name) ----------

    def load_payment_history(self, student_id):
        app = MDApp.get_running_app()
        conn = app.conn
        box = self.ids.payment_history
        box.clear_widgets()

        cols = get_columns(conn, "payment_history")
        if "student_id" not in cols:
            return []

        has_students = table_exists(conn, "students")
        name_sql = "s.name" if has_students else "NULL"
        join = (
            "LEFT JOIN students s "
            "ON CAST(s.id AS TEXT) = CAST(ph.student_id AS TEXT)"
            if has_students else ""
        )
        rows = conn.execute(
            f"SELECT ph.*, {name_sql} AS joined_name "
            f"FROM payment_history ph {join} "
            "WHERE CAST(ph.student_id AS TEXT) = ? "
            "ORDER BY ph.rowid DESC LIMIT 50",
            (str(student_id),),
        ).fetchall()

        if not rows:
            box.add_widget(MDLabel(
                text="No payments recorded yet.",
                adaptive_height=True,
                theme_text_color="Secondary",
            ))
            return []

        for r in rows:
            name = (
                get_row_value(r, "joined_name")
                or get_row_value(r, "student_name")
                or app.current_student_name
            )
            box.add_widget(PaymentRow(
                student_name=str(name),
                description=str(get_row_value(r, "payment_desc", "Payment")),
                when=str(get_row_value(r, "payment_date", "")),
                amount=format_money(get_row_value(r, "amount_paid")),
                status=str(get_row_value(r, "status", "")),
            ))
        return [dict(r) for r in rows]


# ============================================================
# CLASS ACTIVITIES (read-only for students)
# ============================================================

class ClassActivityScreen(MDScreen):

    def load(self, activity_type=None):
        app = MDApp.get_running_app()
        if activity_type not in ACTIVITY_TYPES:
            activity_type = None

        rows = app.get_student_activities(app.current_student_id, activity_type)
        box = self.ids.activity_list
        box.clear_widgets()

        earned = possible = 0.0
        for r in rows:
            score = get_row_value(r, "score_achieved")
            max_score = safe_float(get_row_value(r, "max_score"))
            if score is not None:
                earned += safe_float(score)
                possible += max_score
            box.add_widget(ActivityCard(
                title=str(get_row_value(r, "activity_name", "")),
                subject=str(get_row_value(r, "subject", "")),
                due_date=str(get_row_value(r, "due_date", "")),
                max_point=f"{max_score:g}",
                score="—" if score is None else f"{safe_float(score):g}",
            ))

        self.ids.activity_count.text = str(len(rows))
        self.ids.activity_average.text = (
            f"{earned / possible * 100:.1f}%" if possible else "—"
        )


# ============================================================
# REPORT CARD / RESULT
# ============================================================

class ReportCardScreen(MDScreen):

    def load(self):
        app = MDApp.get_running_app()
        sid = app.current_student_id
        student = app.get_student(sid)
        session, term = app.get_current_context()
        rows = app.get_student_scores(sid, term, session)

        if student:
            self.ids.report_student.text = str(get_row_value(student, "name", ""))
            self.ids.report_meta.text = (
                f"{app.student_class(student) or '—'} • "
                f"{session or '—'} • {term or '—'}"
            )

        box = self.ids.report_rows
        box.clear_widgets()

        total_sum = 0.0
        for r in rows:
            total = row_total(r)
            total_sum += total
            box.add_widget(ReportRows(
                subject=str(get_row_value(r, "subject", "")),
                ca=f"{safe_float(get_row_value(r, 'test1')) + safe_float(get_row_value(r, 'test2')):g}",
                exam=f"{safe_float(get_row_value(r, 'exam')):g}",
                total=f"{total:g}",
                grade=str(get_row_value(r, "grade") or grade_for(total)),
            ))

        count = len(rows)
        average = total_sum / count if count else 0
        self.ids.report_total.text = f"{total_sum:g}" if count else "—"
        self.ids.report_average.text = f"{average:.1f}%" if count else "—"
        self.ids.report_grade.text = grade_for(average) if count else "—"

    def export_report(self):
        app = MDApp.get_running_app()
        sid = app.current_student_id
        student = app.get_student(sid)
        if not student:
            app.notify("Please sign in first.")
            return None

        session, term = app.get_current_context()
        rows = app.get_student_scores(sid, term, session)
        safe_session = (session or "session").replace("/", "-")
        safe_term = (term or "term").replace(" ", "_")
        path = Path(app.export_dir) / f"report_{sid}_{safe_session}_{safe_term}.csv"

        try:
            with path.open("w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["Student", get_row_value(student, "name", ""),
                            "Student ID", sid])
                w.writerow(["Session", session, "Term", term])
                w.writerow(["Subject", "Test 1", "Test 2", "Exam",
                            "Total", "Grade"])
                for r in rows:
                    total = row_total(r)
                    w.writerow([
                        get_row_value(r, "subject", ""),
                        get_row_value(r, "test1", ""),
                        get_row_value(r, "test2", ""),
                        get_row_value(r, "exam", ""),
                        total,
                        get_row_value(r, "grade") or grade_for(total),
                    ])
        except OSError as exc:
            app.notify(f"Could not export report: {exc}")
            return None

        app.notify(f"Report saved: {path}")
        return str(path)


# ============================================================
# CHATS / NOTIFICATIONS (portal-owned tables)
# ============================================================

class ChatsScreen(MDScreen):

    VOICE_KINDS = ("voice", "audio")

    def load(self):
        app = MDApp.get_running_app()
        box = self.ids.chat_list
        box.clear_widgets()

        self.ids.teacher_name.text = app.chat_peer_name

        for r in app.get_chat_messages(app.current_student_id):
            mine = r["sender"] == "student"
            kind = str(get_row_value(r, "kind", "text") or "text").lower()
            media = kind == "image" or kind in self.VOICE_KINDS
            local = utc_to_local(r["created_at"])
            bubble = StuChatBubble(
                msg_text="" if media else str(r["body"]),
                time_text=local.strftime("%H:%M") if local else str(r["created_at"])[11:16],
                seen="✓" if mine else "",
                is_sender=mine,
            )
            path = app.chat_media_path(get_row_value(r, "media_name", ""))
            if kind == "image":
                bubble.add_image(path)
            elif kind in self.VOICE_KINDS:
                bubble.add_voice(path, get_row_value(r, "media_secs", 0))
            box.add_widget(bubble)

        Clock.schedule_once(
            lambda dt: setattr(self.ids.chat_scroll, "scroll_y", 0), 0.1
        )

    def send(self):
        app = MDApp.get_running_app()
        if app.is_recording:
            return False
        text = self.ids.chat_input.text.strip()
        if not text:
            return False
        app.add_chat_message("text", text)
        self.ids.chat_input.text = ""
        self.load()
        return True


class NotificationsScreen(MDScreen):

    def load(self):
        app = MDApp.get_running_app()
        box = self.ids.notification_list
        box.clear_widgets()

        rows = app.conn.execute(
            "SELECT * FROM portal_notifications "
            "WHERE student_id IN (?, 'ALL') ORDER BY id DESC LIMIT 50",
            (str(app.current_student_id),),
        ).fetchall()

        if not rows:
            box.add_widget(MDLabel(
                text="No notifications.",
                adaptive_height=True,
                theme_text_color="Secondary",
            ))
            return

        for r in rows:
            box.add_widget(NotificationCard(
                notification_id=r["id"],
                title=r["title"],
                description=r["description"] or "",
                when=str(r["created_at"]),
                unread=not r["is_read"],
            ))


# ============================================================
# LOGIN / SETTINGS / ROOT
# ============================================================

class LoginScreen(MDScreen):

    def authenticate_user(self):
        app = MDApp.get_running_app()
        student_id = self.ids.student_id_input.text.strip()
        password = self.ids.password_input.text

        if not student_id or not password:
            app.notify("Enter your student ID and password.")
            return False

        student = app.authenticate_student(student_id, password)
        if not student:
            app.notify("Invalid student ID or password.")
            return False

        app.current_student_id = str(student["id"])
        app.current_student_name = str(get_row_value(student, "name", ""))
        self.ids.password_input.text = ""

        app.root.current = "main_tabs"
        try:
            app.root.ids.bottom_nav.switch_tab("home")
        except Exception:
            pass
        app.refresh_pages()
        app.resume_pending_payment()
        return True


class SettingsScreen(MDScreen):

    def logout(self):
        app = MDApp.get_running_app()
        app.reset_session_state()
        app.current_student_id = ""
        app.current_student_name = ""
        login = app.root.get_screen("login")
        login.ids.student_id_input.text = ""
        login.ids.password_input.text = ""
        app.logout_to_login()
        app.notify("Logged out.")


class StuRootWindowManager(ScreenManager):
    pass


# ============================================================
# MAIN APPLICATION
# ============================================================

class StudentAppMethods:



    pending_payment = None
    media_dir = None
    photo_dir = None
    _poll_event = None
    _recorder = None
    _rec_event = None
    _rec_started = 0.0
    _sound = None
    _playing_btn = None
    _file_manager = None


    def student_on_start(self):
        """Called by main.py after login + first download. self.db_path is already set."""
        self.export_dir = self.user_data_dir if platform == "android" else str(BASE_DIR)
        self.conn = get_db_connection(self.db_path)
        self.ledger = StudentFinanceLedger(self.conn)
        self.media_dir = Path(self.user_data_dir) / "chat_media"
        self.photo_dir = Path(self.user_data_dir) / "photos"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.photo_dir.mkdir(parents=True, exist_ok=True)
        self._ensure_portal_tables()

    def _ensure_portal_tables(self):
        """Portal tables, plus `messages` / its media columns if an older DB lacks them."""
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS portal_notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                is_read INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS portal_paystack_payments (
                reference TEXT PRIMARY KEY,
                student_id TEXT NOT NULL,
                amount REAL NOT NULL,
                description TEXT,
                status TEXT DEFAULT 'PENDING',
                created_at TEXT,
                completed_at TEXT,
                applied INTEGER DEFAULT 0,
                note TEXT
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                global_id TEXT UNIQUE,
                student_id TEXT NOT NULL,
                staff_key TEXT NOT NULL,
                sender TEXT NOT NULL,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL,
                is_read INTEGER DEFAULT 0,
                synced INTEGER DEFAULT 0,
                kind TEXT DEFAULT 'text',
                media_name TEXT,
                media_secs INTEGER DEFAULT 0
            );
        """)
        cols = get_columns(self.conn, "messages")
        for name, ddl in (("kind", "TEXT DEFAULT 'text'"),
                          ("media_name", "TEXT"),
                          ("media_secs", "INTEGER DEFAULT 0")):
            if name not in cols:
                self.conn.execute(f"ALTER TABLE messages ADD COLUMN {name} {ddl}")
        self._migrate_old_chat()
        self.conn.commit()

    def _migrate_old_chat(self):
        """One-off: move text chats from the old portal_chat_messages table."""
        if not table_exists(self.conn, "portal_chat_messages"):
            return
        for r in self.conn.execute("SELECT * FROM portal_chat_messages").fetchall():
            self.conn.execute(
                "INSERT OR IGNORE INTO messages "
                "(global_id, student_id, staff_key, sender, body, created_at, kind) "
                "VALUES (?, ?, ?, ?, ?, ?, 'text')",
                (str(uuid.uuid4()), str(r["student_id"]), CHAT_STAFF_KEY,
                 "student" if r["sender"] == "student" else "staff",
                 r["message"], local_to_utc_str(r["created_at"])),
            )
        self.conn.execute(
            "ALTER TABLE portal_chat_messages RENAME TO portal_chat_messages_migrated"
        )

    # ---------------- authentication ----------------

    def authenticate_student(self, student_id, password):
        if not self.conn or not table_exists(self.conn, "students"):
            self.notify("Student database is not available.")
            return None
        row = self.get_student(student_id)
        if row and password_matches(get_row_value(row, "password"), password):
            return row
        return None

    # ---------------- shared queries ----------------

    def get_student(self, student_id):
        if not self.conn or not student_id or not table_exists(self.conn, "students"):
            return None
        return self.conn.execute(
            "SELECT * FROM students WHERE CAST(id AS TEXT) = ?",
            (str(student_id),),
        ).fetchone()

    @staticmethod
    def student_class(student):
        return (
            get_row_value(student, "current_class")
            or get_row_value(student, "class_name")
            or ""
        )

    def get_current_context(self):
        session = term = ""
        cols = get_columns(self.conn, "sessions")
        if {"session_name", "current_term"} <= cols:
            row = self.conn.execute(
                "SELECT session_name, current_term FROM sessions "
                "ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            if row:
                session = row["session_name"] or ""
                term = row["current_term"] or ""
        return session, term

    def get_student_scores(self, student_id, term, session):
        cols = get_columns(self.conn, "student_scores")
        if "student_id" not in cols:
            return []
        where, params = ["CAST(student_id AS TEXT) = ?"], [str(student_id)]
        if "session" in cols and session:
            where.append("session = ?")
            params.append(session)
        if "term" in cols and term:
            where.append("term = ?")
            params.append(term)
        order = "subject" if "subject" in cols else "rowid"
        return self.conn.execute(
            f"SELECT * FROM student_scores WHERE {' AND '.join(where)} "
            f"ORDER BY {order}",
            params,
        ).fetchall()

    def get_attendance_rate(self, student_id, term, session):
        """Percentage present, or None when there are no records."""
        cols = get_columns(self.conn, "attendance")
        id_col = first_existing(cols, ("student_id", "user_id"))
        if not id_col or "status" not in cols:
            return None
        where, params = [f"CAST({id_col} AS TEXT) = ?"], [str(student_id)]
        if "term" in cols and term:
            where.append("term = ?")
            params.append(term)
        if "session" in cols and session:
            where.append("session = ?")
            params.append(session)
        row = self.conn.execute(
            "SELECT COUNT(*) AS total_days, "
            "SUM(CASE WHEN LOWER(status) = 'present' THEN 1 ELSE 0 END) AS present "
            f"FROM attendance WHERE {' AND '.join(where)}",
            params,
        ).fetchone()
        days = safe_float(row["total_days"])
        return safe_float(row["present"]) / days * 100 if days else None

    def get_class_average(self, student, term, session):
        """Average subject total for every student in the same class."""
        scols = get_columns(self.conn, "student_scores")
        tcols = get_columns(self.conn, "students")
        class_col = first_existing(tcols, ("current_class", "class_name"))
        klass = self.student_class(student)
        if not class_col or not klass or "student_id" not in scols:
            return None
        where, params = [f"st.{class_col} = ?"], [klass]
        if "session" in scols and session:
            where.append("ss.session = ?")
            params.append(session)
        if "term" in scols and term:
            where.append("ss.term = ?")
            params.append(term)
        row = self.conn.execute(
            f"SELECT AVG({total_sql(scols, 'ss')}) AS avg_total "
            "FROM student_scores ss JOIN students st "
            "ON CAST(st.id AS TEXT) = CAST(ss.student_id AS TEXT) "
            f"WHERE {' AND '.join(where)}",
            params,
        ).fetchone()
        return None if row["avg_total"] is None else float(row["avg_total"])

    def get_latest_notice(self, student_id):
        row = self.conn.execute(
            "SELECT title, description FROM portal_notifications "
            "WHERE student_id IN (?, 'ALL') ORDER BY id DESC LIMIT 1",
            (str(student_id),),
        ).fetchone()
        if not row:
            return ""
        return f"{row['title']}: {row['description']}" if row["description"] else row["title"]

    def get_student_activities(self, student_id, activity_type=None):
        if not table_exists(self.conn, "class_activities"):
            return []
        params, where = [], ""
        if table_exists(self.conn, "activity_scores"):
            select = ("SELECT a.*, s.score_achieved FROM class_activities a "
                      "LEFT JOIN activity_scores s ON s.activity_id = a.id "
                      "AND CAST(s.student_id AS TEXT) = ?")
            params.append(str(student_id))
        else:
            select = "SELECT a.*, NULL AS score_achieved FROM class_activities a"
        if activity_type:
            where = " WHERE a.activity_name = ?"
            params.append(activity_type)
        return self.conn.execute(
            f"{select}{where} ORDER BY a.id DESC", params
        ).fetchall()

    # ---------------- refresh every screen after login ----------------

    def refresh_pages(self):
        if not self.current_student_id or not self.conn:
            return
        self.student_photo = self.find_student_photo()
        targets = (
            ("dashboard", lambda: self.root.ids.dashboard_screen),
            ("payments", lambda: self.root.ids.payment_screen),
            ("chats", lambda: self.root.ids.chats_screen),
            ("profile", lambda: self.root.get_screen("profile")),
            ("result", lambda: self.root.get_screen("result")),
            ("notification", lambda: self.root.get_screen("notification")),
            ("activity", lambda: self.root.get_screen("activity")),
        )
        for label, getter in targets:
            try:
                getter().load()
            except Exception:
                print(f"[REFRESH ERROR] {label}")
                traceback.print_exc()

    # ---------------- student photo ----------------

    def find_student_photo(self):
        try:
            path = load_student_photo(
                self.conn, self.get_student(self.current_student_id), self.photo_dir
            )
        except Exception:
            traceback.print_exc()
            path = ""
        return path or PLACEHOLDER_PHOTO

    # ---------------- announcements ----------------

    def get_announcement_slides(self, student_id, limit=8):
        """[(title, body, date)] - school announcements first, then this student's notices."""
        slides = []
        if table_exists(self.conn, "announcements"):
            cols = get_columns(self.conn, "announcements")
            where = ["body IS NOT NULL", "TRIM(body) <> ''"]
            if "deleted" in cols:
                where.append("COALESCE(deleted, 0) = 0")
            if "show_students" in cols:
                where.append("COALESCE(show_students, 1) = 1")
            title = "title" if "title" in cols else "'' AS title"
            when = "updated_at" if "updated_at" in cols else "'' AS updated_at"
            order = "COALESCE(updated_at, '') DESC, id DESC" if "updated_at" in cols else "id DESC"
            for r in self.conn.execute(
                f"SELECT {title}, body, {when} FROM announcements "
                f"WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ?", (limit,)
            ).fetchall():
                slides.append((str(r["title"] or "").strip(),
                               str(r["body"]).strip(),
                               pretty_date(r["updated_at"])))
        for r in self.conn.execute(
            "SELECT title, description, created_at FROM portal_notifications "
            "WHERE student_id IN (?, 'ALL') ORDER BY id DESC LIMIT ?",
            (str(student_id), limit),
        ).fetchall():
            slides.append((str(r["title"] or "").strip(),
                           str(r["description"] or "").strip(),
                           pretty_date(r["created_at"])))
        return slides[:limit]

    # ---------------- chat ----------------

    def get_chat_messages(self, student_id):
        return self.conn.execute(
            "SELECT * FROM messages WHERE CAST(student_id AS TEXT) = ? AND staff_key = ? ORDER BY id",
            (str(student_id), self.chat_peer_key),
        ).fetchall()

    def chat_media_path(self, media_name):
        if not media_name or self.media_dir is None:
            return ""
        return str(self.media_dir / Path(str(media_name)).name)   # no path tricks

    def add_chat_message(self, kind, body, media_name=None, media_secs=0):
        self.conn.execute(
            "INSERT INTO messages (global_id, student_id, staff_key, sender, body, "
            "created_at, is_read, synced, kind, media_name, media_secs, media_status) "
            "VALUES (?, ?, ?, 'student', ?, ?, 0, 0, ?, ?, ?, ?)",
            (str(uuid.uuid4()), str(self.current_student_id), self.chat_peer_key,
             body, utc_now_str(), kind, media_name, int(media_secs or 0),
             "queued" if media_name else ""),
        )
        self.conn.commit()
        self.kick_sync()

    def _reload_chat(self):
        self.root.ids.chats_screen.load()

    # ----- pictures -----

    def pick_chat_image(self):
        if self.is_recording:
            return
        try:
            from plyer import filechooser

            def chosen(selection):
                Clock.schedule_once(lambda dt: self._on_image_chosen(selection), 0)

            filechooser.open_file(
                on_selection=chosen, multiple=False, title="Choose a picture",
                filters=[("Pictures", "*.jpg", "*.jpeg", "*.png", "*.webp")],
            )
            return
        except Exception:
            pass                       # plyer missing / unsupported -> built-in picker
        self._open_file_manager()

    def _open_file_manager(self):
        try:
            from kivymd.uix.filemanager import MDFileManager
        except Exception:
            self.notify("No file picker available. Add 'plyer' to the app requirements.")
            return
        if self._file_manager is None:
            self._file_manager = MDFileManager(
                exit_manager=self._close_file_manager,
                select_path=self._file_manager_selected,
                ext=[".jpg", ".jpeg", ".png", ".webp"],
            )
        start = (os.environ.get("EXTERNAL_STORAGE", "/sdcard")
                 if platform == "android" else str(Path.home()))
        self._file_manager.show(start)

    def _close_file_manager(self, *args):
        if self._file_manager is not None:
            self._file_manager.close()

    def _file_manager_selected(self, path):
        self._close_file_manager()
        self._on_image_chosen([path])

    def _on_image_chosen(self, selection):
        if not selection:
            return
        path = selection[0] if isinstance(selection, (list, tuple)) else selection
        try:
            name = store_chat_image(path, self.media_dir)
        except ValueError as err:
            self.notify(str(err))
            return
        except Exception:
            traceback.print_exc()
            self.notify("Could not read that picture.")
            return
        self.add_chat_message("image", "[Picture]", name)
        self._reload_chat()

    def view_chat_image(self, path):
        from kivy.uix.floatlayout import FloatLayout
        view = ModalView(size_hint=(1, 1), background="",
                         background_color=(0, 0, 0, 1), auto_dismiss=True)
        layout = FloatLayout()
        layout.add_widget(Image(source=path, allow_stretch=True, keep_ratio=True,
                                size_hint=(1, 1), pos_hint={"x": 0, "y": 0}))
        close = MDIconButton(icon="arrow-left", theme_text_color="Custom",
                             text_color=(1, 1, 1, 1), md_bg_color=(0, 0, 0, .55),
                             pos_hint={"x": .02, "top": .98})
        close.bind(on_release=lambda *_: view.dismiss())
        layout.add_widget(close)
        view.add_widget(layout)
        view.open()

    # ----- voice notes -----

    def toggle_voice_recording(self):
        if not self.current_student_id:
            return
        if self.is_recording:
            self._finish_recording()
            return

        if platform == "android":
            from android.permissions import Permission, check_permission, request_permissions
            if not check_permission(Permission.RECORD_AUDIO):
                request_permissions([Permission.RECORD_AUDIO])
                self.notify("Allow microphone access, then tap the mic again.")
                return

        self._stop_playback()
        try:
            recorder = StuVoiceRecorder(self.media_dir)
            recorder.start()
        except Exception as err:
            traceback.print_exc()
            self.notify(str(err) or "Could not start recording.")
            return
        self._recorder = recorder
        self._rec_started = time.monotonic()
        self.is_recording = True
        self._update_recording_label()
        self._rec_event = Clock.schedule_interval(self._update_recording_label, 0.5)

    def _update_recording_label(self, dt=0):
        elapsed = int(time.monotonic() - self._rec_started)
        self.recording_label = f"Recording {format_seconds(elapsed)} - tap stop to send"
        if elapsed >= VOICE_MAX_SECONDS:
            self._finish_recording()

    def _end_recording_state(self):
        if self._rec_event is not None:
            self._rec_event.cancel()
            self._rec_event = None
        recorder, self._recorder = self._recorder, None
        self.is_recording = False
        self.recording_label = ""
        return recorder

    def _finish_recording(self):
        recorder = self._end_recording_state()
        if recorder is None:
            return
        try:
            path, seconds = recorder.stop()
        except Exception:
            traceback.print_exc()
            self.notify("Could not save the voice note.")
            return
        if not path or seconds < 1 or not os.path.isfile(path):
            if path and os.path.isfile(path):
                os.remove(path)
            self.notify("Voice note too short - hold on a little longer.")
            return
        self.add_chat_message("voice", "[Voice note]", os.path.basename(path), seconds)
        self._reload_chat()

    def _cancel_recording(self):
        recorder = self._end_recording_state()
        if recorder is not None:
            try:
                recorder.discard()
            except Exception:
                traceback.print_exc()

    def toggle_voice_playback(self, path, button):
        if self._playing_btn is button and self._sound is not None:
            self._stop_playback()
            return
        self._stop_playback()
        sound = load_sound(path)
        if not sound:
            self.notify("This voice note cannot be played on this device.")
            return
        sound.bind(on_stop=lambda *_: Clock.schedule_once(
            lambda dt: self._playback_ended(sound), 0))
        self._sound, self._playing_btn = sound, button
        button.icon = "pause-circle"
        sound.play()

    def _playback_ended(self, sound):
        if sound is self._sound:
            self._stop_playback()

    def _stop_playback(self):
        sound, button = self._sound, self._playing_btn
        self._sound = self._playing_btn = None
        if button is not None:
            button.icon = "play-circle"
        if sound is not None:
            try:
                sound.stop()
            except Exception:
                pass

    # ---------------- Paystack ----------------

    def set_pay_status(self, text):
        try:
            self.root.ids.payment_screen.ids.pay_status.text = text
        except Exception:
            pass



    # ---------------- online payment (the SERVER holds the Paystack secret) ----------------

    def pay_with_paystack(self):
        if not self.current_student_id or not self.conn or self.paystack_busy:
            return
        screen = self.root.ids.payment_screen
        amount = safe_float(screen.ids.pay_amount.text)
        if amount <= 0:
            self.notify("Enter the amount you want to pay.")
            return
        if not self.cloud.configured:
            self.notify("Online payment is not set up yet. Please pay at the school office.")
            return
        description = screen.ids.pay_desc.text
        if description not in PAY_DESCRIPTIONS:
            description = "School Fee"
        pending = self.pending_payment
        if (pending and pending.get("url") and abs(pending["amount"] - amount) < 0.005
                and pending["description"] == description):
            open_url(pending["url"])           # same checkout still open: bring the browser back
            self.set_pay_status("Complete your payment in the browser, then come back here.")
            self._ensure_polling()
            return
        self._stop_polling()
        self.pending_payment = {
            "reference": "", "student_id": str(self.current_student_id), "amount": amount,
            "description": description, "url": None, "checking": False, "resumed": False,
            "deadline": time.monotonic() + PAYSTACK_POLL_TIMEOUT,
        }
        self.paystack_busy = True
        self.set_pay_status("Connecting to Paystack...")
        threading.Thread(target=self._paystack_init_worker, args=(amount, description), daemon=True).start()

    def _paystack_init_worker(self, amount, description):
        try:
            res = self.cloud.pay_initialize(amount, description)
        except Exception as err:
            message = str(err) or "Could not reach the school server. Check your internet connection."
            Clock.schedule_once(lambda dt: self._paystack_init_failed("", message), 0)
            return
        Clock.schedule_once(lambda dt: self._paystack_opened(res["reference"], res["authorization_url"]), 0)

    def _paystack_opened(self, reference, url):
        self.paystack_busy = False
        pending = self.pending_payment
        if not pending:
            return
        pending["reference"], pending["url"] = reference, url
        if not open_url(url):               # opens the phone's DEFAULT BROWSER on Paystack's page
            self.notify("Could not open the browser.")
        self.set_pay_status("Complete your payment in the browser, then come back here.")
        self._ensure_polling()

    def _paystack_verify_worker(self, reference):
        try:
            res = self.cloud.pay_verify(reference)
            state, kobo = res.get("state", "pending"), int(res.get("amount_kobo") or 0)
        except Exception:
            state, kobo = "error", 0          # offline for a moment: try again next tick
        Clock.schedule_once(lambda dt: self._paystack_verified(reference, state, kobo), 0)

    def _paystack_verified(self, reference, state, kobo):
        pending = self.pending_payment
        if not pending or pending["reference"] != reference:
            return
        pending["checking"] = False
        if state == "success":
            self._payment_succeeded(pending, kobo)
        elif state == "failed":
            self._payment_failed(pending)
        elif state == "mismatch":
            self._stop_polling()
            self.pending_payment = None
            self.set_pay_status("")
            self.show_payment_result(
                False, "Payment needs checking", format_money(kobo / 100.0),
                "The amount received does not match the amount requested. "
                "Please show this reference at the school office.", reference)

    def _payment_succeeded(self, pending, kobo):
        """The server has already credited the books; fetch them and show the receipt."""
        self._stop_polling()
        self.pending_payment = None
        self.set_pay_status("")
        reference = pending["reference"]
        paid = (kobo or int(pending["amount"] * 100)) / 100.0
        screen = self.root.ids.payment_screen
        screen.ids.pay_amount.text = ""
        screen.ids.pay_desc.text = "Select Payment Description"
        self.sync_now(then=self.refresh_pages)
        self.show_payment_result(
            True, "Payment Successful", format_money(paid),
            f"{pending['description']} - {pretty_date(current_timestamp())}", reference)

    def _payment_failed(self, pending):
        self._stop_polling()
        self.pending_payment = None
        self.set_pay_status("")
        self.show_payment_result(
            False, "Payment not completed", format_money(pending["amount"]),
            "Paystack did not complete this payment. If money left your account, "
            "show the reference below at the school office.", pending["reference"])

    # ---------------- chat: who am I talking to? ----------------

    chat_peer_key = CHAT_STAFF_KEY
    chat_peer_name = "School Office"

    def get_chat_contacts(self):
        """School office + the class teacher + every teacher of this student's subjects."""
        contacts = [{"key": CHAT_STAFF_KEY, "name": "School Office", "info": "Administration"}]
        sid = str(self.current_student_id)
        student = self.get_student(sid)
        cls = get_row_value(student, "class_name", "") if student else ""
        seen = set()
        try:
            rows = self.conn.execute(
                "SELECT st.id, st.name, st.role, st.class_assigned FROM staff st WHERE st.class_assigned = ? "
                "OR st.id IN (SELECT teacher_id FROM teacher_assignments WHERE class_name = ?) "
                "ORDER BY CASE WHEN st.class_assigned = ? THEN 0 ELSE 1 END, st.name",
                (cls, cls, cls)).fetchall()
        except sqlite3.Error:
            rows = []
        for r in rows:
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            info = "Class teacher" if r["class_assigned"] == cls else (r["role"] or "Teacher").title()
            contacts.append({"key": f"staff:{r['id']}", "name": r["name"] or "Teacher", "info": info})
        return contacts

    def choose_chat_contact(self, *_):
        from kivymd.uix.list import OneLineListItem, TwoLineListItem
        from kivymd.uix.dialog import MDDialog
        contacts = self.get_chat_contacts()

        def pick(c):
            def _go(*_a):
                self.chat_peer_key, self.chat_peer_name = c["key"], c["name"]
                if self._contact_dialog:
                    self._contact_dialog.dismiss()
                self.root.ids.chats_screen.load()
            return _go

        items = [TwoLineListItem(text=c["name"], secondary_text=c["info"], on_release=pick(c)) for c in contacts]
        self._contact_dialog = MDDialog(title="Chat with", type="simple", items=items)
        self._contact_dialog.open()

    _contact_dialog = None

    def _paystack_init_failed(self, reference, message):
        self.paystack_busy = False
        self.pending_payment = None
        self.conn.execute(
            "UPDATE portal_paystack_payments SET status = 'FAILED', note = ? "
            "WHERE reference = ? AND status = 'PENDING'",
            ("could not start: " + message[:150], reference),
        )
        self.conn.commit()
        self.set_pay_status("")
        self.notify(message)


    def _ensure_polling(self):
        if self._poll_event is None:
            self._poll_event = Clock.schedule_interval(
                self._poll_paystack, PAYSTACK_POLL_SECONDS)

    def _stop_polling(self):
        if self._poll_event is not None:
            self._poll_event.cancel()
            self._poll_event = None

    def _poll_paystack(self, dt):
        pending = self.pending_payment
        if not pending:
            self._stop_polling()
            return False
        if time.monotonic() > pending["deadline"]:
            self._stop_polling()
            self.pending_payment = None
            self.set_pay_status(
                "" if pending["resumed"] else
                "No confirmation yet. If you paid, it will appear automatically "
                "the next time you sign in.")
            return False
        if pending["checking"] or not (pending["url"] or pending["resumed"]):
            return
        pending["checking"] = True
        threading.Thread(
            target=self._paystack_verify_worker, args=(pending["reference"],), daemon=True
        ).start()





    def resume_pending_payment(self):
        """After sign-in: re-check a payment that was started but never confirmed."""
        if self.pending_payment or not self.conn or not self.cloud.configured:
            return
        cutoff = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        row = self.conn.execute(
            "SELECT * FROM portal_paystack_payments WHERE student_id = ? "
            "AND status = 'PENDING' AND created_at >= ? ORDER BY created_at DESC LIMIT 1",
            (str(self.current_student_id), cutoff),
        ).fetchone()
        if not row:
            return
        self.pending_payment = {
            "reference": row["reference"], "student_id": str(row["student_id"]),
            "amount": safe_float(row["amount"]), "description": row["description"],
            "url": None, "checking": False, "resumed": True,
            "deadline": time.monotonic() + 120,
        }
        self.set_pay_status("Checking your recent payment...")
        self._ensure_polling()
        self._poll_paystack(0)

    def record_payment(self):
        # "I paid elsewhere" would let a student change their own balance with
        # no proof, so it is deliberately not wired to the database.
        self.notify("Use PAY WITH PAYSTACK, or pay at the school office.")

    def show_payment_result(self, ok, title, amount, message, reference):
        card = PaymentResultCard(
            ok=ok, title=title, amount=amount, message=message, reference=reference)
        modal = ModalView(
            size_hint=(.9, None), height=card.height, background="",
            background_color=(0, 0, 0, 0), overlay_color=(0, 0, 0, .5),
            auto_dismiss=False)
        card._modal = modal
        modal.add_widget(card)
        modal.open()

    # ---------------- app lifecycle ----------------

    def student_on_pause(self):
        return True            # Android: stay alive while the browser / Paystack is open

    def student_on_resume(self):
        if self.pending_payment:
            self._ensure_polling()
            self._poll_paystack(0)   # back from the browser: check straight away

    def reset_session_state(self):
        self._cancel_recording()
        self._stop_playback()
        self._stop_polling()
        self.pending_payment = None
        self.paystack_busy = False
        self.student_photo = PLACEHOLDER_PHOTO
        try:
            self.root.ids.dashboard_screen.stop_announcements()
        except Exception:
            pass

    # ---------------- actions called from the KV file ----------------

    def update_profile(self):
        self.root.get_screen("profile").save_profile()

    def export_report(self):
        return self.root.get_screen("result").export_report()

    def filter_activities(self, text):
        if self.root and self.current_student_id:
            self.root.get_screen("activity").load(text)

    def send_chat_message(self):
        self.root.ids.chats_screen.send()

    def mark_notification_read(self, notification_id):
        self.conn.execute(
            "UPDATE portal_notifications SET is_read = 1 WHERE id = ?",
            (notification_id,),
        )
        self.conn.commit()
        self.root.get_screen("notification").load()

    def mark_all_notifications_read(self):
        self.conn.execute(
            "UPDATE portal_notifications SET is_read = 1 "
            "WHERE student_id = ?",
            (str(self.current_student_id),),
        )
        self.conn.commit()
        self.root.get_screen("notification").load()

    def notify(self, message):
        message = str(message)
        try:
            if toast:
                toast(message)
            else:
                print(message)
        except Exception:
            print(message)

    def student_on_stop(self):
        if self.conn:
            try:
                self.conn.close()
            except sqlite3.Error:
                pass


# ============================================================================
# the portals live in this same file
# ============================================================================
tp = sp = sys.modules[__name__]       # old code said tp.SchoolDB / sp.StuRootWindowManager
# =============================================================================== login UI
class GiaLoginRoot(ScreenManager):
    pass


class GiaLoadingScreen(MDScreen):
    status_text = StringProperty("")


class GiaLoginScreen(MDScreen):
    def submit(self, role=None):
        app = MDApp.get_running_app()
        ident = self.ids.ident.text.strip()
        password = self.ids.pw.text.strip()     # the old apps trimmed what was typed
        if not ident or not password:
            self.ids.msg.text = "Enter your ID / e-mail and your password."
            return
        self.ids.msg.text = ""
        self.ids.go.disabled = True
        threading.Thread(target=app.login_worker, args=(ident, password, role, self), daemon=True).start()

    def fail(self, message):
        self.ids.msg.text = message
        self.ids.go.disabled = False

    def reset_form(self):
        self.ids.pw.text = ""
        self.ids.msg.text = ""
        self.ids.go.disabled = False


# ===================================================================================== app
class GiaApp(TeacherAppMethods, StudentAppMethods, MDApp):
    # Kivy properties of BOTH portals must be declared on the real App class
    # --- teacher/admin portal
    admin_name = StringProperty("")
    school_name = StringProperty("")
    clearance_level = StringProperty("")
    active_menu = StringProperty('dashboard')
    is_online = BooleanProperty(False)
    # --- student portal
    current_student_id = StringProperty("", allownone=True)
    current_student_name = StringProperty("", allownone=True)
    conn = ObjectProperty(None, allownone=True)
    db_path = ObjectProperty(None, allownone=True)
    export_dir = StringProperty("")
    ledger = ObjectProperty(None, allownone=True)
    student_photo = StringProperty(PLACEHOLDER_PHOTO)
    is_recording = BooleanProperty(False)
    recording_label = StringProperty("")
    paystack_busy = BooleanProperty(False)
    # --- shared by the merged app
    role = StringProperty("")
    school_title = StringProperty("")
    connection_hint = StringProperty("")
    sync_status = StringProperty("")
    unified = True                       # tells the old teacher splash screen not to show its own login

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.cfg = load_config()
        self.school_title = self.cfg["school_name"].upper()
        try:
            self.cloud = CloudClient(self.cfg["cloud_url"])
        except CloudError as e:                 # e.g. an http:// address: refuse, but still start
            self.cloud = CloudClient("")
            self.connection_hint = str(e)
        self.ads = AdBanner(self.cfg["ads"])
        self.sync = None
        self.user = {}
        self._cred = None
        self._sync_event = None
        self._online_event = None
        self._sync_busy = False
        self._ad_px = 0
        self._exit_dialog = None
        self.session_store = None
        self.db_path_local = ""
        self.local_mode = False
        self._kv_loaded = set()
        self.teacher_init_state()

    # ------------------------------------------------------------------ start-up
    def build(self):
        self.title = self.cfg["school_name"]
        self.theme_cls.theme_style = "Light"
        self.theme_cls.primary_palette = "Brown"
        self.session_store = SessionStore(self.user_data_dir)
        crash_install(os.path.join(self.user_data_dir, "logs"))
        load_design("login")
        if not self.cfg["cloud_url"]:
            self.connection_hint = "School server not configured (CLOUD_URL at the top of main.py)."
        Window.bind(on_keyboard=self._on_key, height=lambda *_: self._apply_ad_space())
        root = GiaLoginRoot()
        root.current = "login"
        return root

    def on_start(self):
        previous = crash_last(600)
        if previous and os.environ.get("GIA_SHOW_CRASH"):
            self.connection_hint = "Last crash logged - see logs/crash.log"
        if platform == "android":
            try:
                from android.permissions import Permission, request_permissions
                request_permissions([Permission.RECORD_AUDIO])
            except Exception:
                crash_write("permission request failed (voice notes)")

    # ------------------------------------------------------------------------- login
    def _local_db_file(self):
        """The school database FILE beside the app (PC use). Phones never have it."""
        name = self.cfg.get("local_db", "")
        if not name:
            return ""
        for cand in (name, name.replace(" ", "_"), name.replace("_", " ")):
            path = os.path.join(HERE, cand)
            if os.path.exists(path):
                return path
        return ""

    def _try_local_database(self, ident, password, role, screen):
        """Check the typed details against the database file. Returns True if it handled the login."""
        db_file = self._local_db_file()
        if not db_file:
            return False
        accounts = local_find_accounts(db_file, ident, password)
        if role:
            accounts = [a for a in accounts if a["role"] == role]
        if len(accounts) > 1:
            choices = [{"role": a["role"], "name": a["name"]} for a in accounts]
            Clock.schedule_once(lambda dt: self._ask_role(choices, screen))
            return True
        if accounts:
            Clock.schedule_once(lambda dt: self.enter_portal(accounts[0], ident, password, offline=True, local=db_file))
            return True
        return False

    def login_worker(self, ident, password, role, screen):
        ident, password = ident.strip(), password.strip()
        try:
            res = self.cloud.login(ident, password, role)
        except CloudError as e:
            if e.status == 401 and self._try_local_database(ident, password, role, screen):
                return                      # the server refused, but the database file on this PC knows you
            if not e.offline:
                Clock.schedule_once(lambda dt: screen.fail(str(e)))
                return
            # school server unreachable: 1) a login remembered on this phone  2) the database file
            user = self.session_store.verify(ident, password)
            if user and (not role or user.get("role") == role):
                Clock.schedule_once(lambda dt: self.enter_portal(user, ident, password, offline=True))
                return
            if self._try_local_database(ident, password, role, screen):
                return
            url = self.cfg["cloud_url"]
            if self._local_db_file():
                msg = "Wrong ID/e-mail or password (checked in the database file on this computer)."
            elif url.startswith(("http://127.0.0.1", "http://localhost")):
                msg = f"Cannot reach the school server at {url}. Start it first:  python server/server.py --preview"
            elif url:
                msg = "No internet connection. The first login on a phone needs the internet."
            else:
                msg = "School server address is not set (CLOUD_URL at the top of main.py)."
            Clock.schedule_once(lambda dt: screen.fail(msg))
            return
        if res.get("ambiguous"):
            Clock.schedule_once(lambda dt: self._ask_role(res["choices"], screen))
            return
        user = res["user"]
        self.session_store.remember(ident, password, user)
        Clock.schedule_once(lambda dt: self.enter_portal(user, ident, password))

    def _ask_role(self, choices, screen):
        """Same ID and password matched more than one account (rare): let the person pick."""
        titles = {"student": "Student", "teacher": "Teacher", "admin": "Administrator"}
        dialog = None

        def pick(role):
            def go(*_):
                dialog.dismiss()
                screen.submit(role)
            return go

        dialog = MDDialog(title="Who is logging in?", buttons=[
            MDFlatButton(text=f"{titles.get(c['role'], c['role'])}: {c['name']}"[:34], on_release=pick(c["role"]))
            for c in choices])
        screen.ids.go.disabled = False
        dialog.open()

    def _quiet(self):
        import contextlib
        return self.sync.quiet() if self.sync else contextlib.nullcontext()

    def _install_triggers(self):
        if self.sync:
            self.sync.install_triggers()

    def _db_path_for(self, user):
        tag = hashlib.sha1(f"{user['role']}:{user['uid']}".encode()).hexdigest()[:12]
        return os.path.join(self.user_data_dir, f"school_{tag}.db")

    def enter_portal(self, user, ident, password, offline=False, local=""):
        self.user = user
        self.role = user["role"]
        self._cred = (ident, password)
        self.local_mode = bool(local)
        loading = self.root.get_screen("loading")
        if local:
            # Database-file mode: work on a private COPY, no cloud sync. The original file is never touched.
            tag = hashlib.sha1(f"{user['role']}:{user['uid']}".encode()).hexdigest()[:12]
            self.db_path_local = local_working_copy(local, os.path.join(self.user_data_dir, f"local_{tag}.db"))
            self.sync = None
            self.sync_status = "Local database mode - not connected to the school server"
            print("[LOGIN] Opened from the database file on this computer (no cloud sync).")
            loading.status_text = "Opening the school database..."
            self.root.current = "loading"
            Clock.schedule_once(lambda dt: self._after_initial_sync({}), 0.2)
            return
        self.db_path_local = self._db_path_for(user)
        media_dir = os.path.join(self.user_data_dir, "chat_media")
        sender = "student" if self.role == "student" else "staff"
        self.sync = LocalSync(self.db_path_local, self.cloud, sender, media_dir)
        loading.status_text = "Loading your school data..."
        self.root.current = "loading"
        threading.Thread(target=self._initial_sync, args=(offline,), daemon=True).start()

    def _initial_sync(self, offline):
        out = {} if offline else self.sync.run_round()
        Clock.schedule_once(lambda dt: self._after_initial_sync(out))

    def _after_initial_sync(self, out):
        if not self.local_mode and not self.sync.state("epoch"):   # never completed a download on this phone
            self._back_to_login("Could not download your school data: " +
                                (out.get("error") or "no connection") + "  Please try again.")
            return
        try:
            self._open_portal()
        except Exception:
            import traceback
            err = traceback.format_exc()
            crash_write(err)
            print(err)
            last = [ln for ln in err.strip().splitlines() if ln.strip()]
            where = ""
            for ln in reversed(last):
                if ln.strip().startswith("File "):
                    where = ln.strip().replace(HERE, "")[:110]
                    break
            self._back_to_login("Sorry, something went wrong opening the app. It was logged.\n"
                                f"{last[-1][:150]}\n{where}")

    def _back_to_login(self, message):
        self.role = ""
        self.local_mode = False
        if self.sync:
            self.sync.close()
            self.sync = None
        self._swap_root(self._new_login_root(message))

    def _new_login_root(self, message=""):
        root = GiaLoginRoot()
        root.current = "login"
        if message:
            root.get_screen("login").ids.msg.text = message
        return root

    # ---------------------------------------------------------------------- portals
    def _swap_root(self, new_root):
        old = self.root
        if old is not None:
            Window.remove_widget(old)
        self.root = new_root
        Window.add_widget(new_root)
        self._apply_ad_space()

    def _load_kv_once(self, name):
        if name not in self._kv_loaded:
            load_design(name)
            self._kv_loaded.add(name)

    def _open_portal(self):
        self._install_triggers()
        if self.role == "student":
            self._open_student()
        else:
            self._open_teacher()
        self._start_loops()
        self._update_ads()

    def _open_student(self):
        self.db_path = self.db_path_local
        with self._quiet():
            self.student_on_start()
        self._install_triggers()
        self.current_student_id = str(self.user["uid"])
        self.current_student_name = str(self.user.get("name") or "")
        self.pending_payment = None
        self._load_kv_once("student")
        root = sp.StuRootWindowManager()
        self._swap_root(root)
        root.current = "main_tabs"
        try:
            root.ids.bottom_nav.switch_tab("home")
        except Exception:
            pass
        self.refresh_pages()
        self.resume_pending_payment()

    def _open_teacher(self):
        tp.school_db_text = self.db_path_local
        self.teacher_init_state()
        self.db = tp.SchoolDB(self.db_path_local)
        with self._quiet():             # the app repairing its own tables must not be uploaded
            self.check_and_heal_database_schema()
            self._migrate_fees_sync_to_synced()
            self._remove_fees_sync_column()
            self.ensure_chat_and_announcement_schema()
            # this phone-only table is never downloaded from the server, so create it here
            self.check_and_initialize_application_state()
        self._install_triggers()
        self.school_name = self.cfg["school_name"]
        current = self.db.fetchone("SELECT session_name, current_term FROM sessions ORDER BY rowid DESC LIMIT 1")
        session_name = current["session_name"] if current else None
        term_name = current["current_term"] if current else None

        u = self.user
        ledger = u.get("source") == "ledger"
        user_id = int(str(u["uid"])[1:]) if ledger else u["uid"]
        class_assigned, subjects = u.get("cls") or "", []
        try:
            raw = u.get("subjects") or "[]"
            subjects = json.loads(raw) if isinstance(raw, str) else raw
        except ValueError:
            subjects = []
        if ledger:                           # administrators may also have a staff record
            info = self.db.fetchone("SELECT class_assigned, subjects_assigned FROM staff WHERE email = ? OR name = ?",
                                    (self._cred[0], u["name"]))
            if info:
                class_assigned = info["class_assigned"] or ""
                try:
                    subjects = json.loads(info["subjects_assigned"] or "[]")
                except ValueError:
                    subjects = []
        self.chat_user_key = u["chat_key"]
        self.admin_name = u["name"]
        self.clearance_level = u["srole"]
        self.assigned_class = class_assigned or "None"
        self.set_current_state(session_name=session_name, term_name=term_name, logged_user_id=user_id, user_name=u["name"], user_role=u["srole"],
                               class_assigned=class_assigned, subjects_assigned=subjects)
        self.get_current_state()
        self._load_kv_once("teacher")
        root = tp.TeacherRootWindowManager()
        self._swap_root(root)
        root.current = "main_tabs"
        self._online_event = Clock.schedule_interval(self.refresh_online_status, 15)
        Clock.schedule_once(self.refresh_online_status, 0.5)

    def logout_to_login(self, *_):
        self._stop_loops()
        old_sync, role = self.sync, self.role
        try:
            if role == "student":
                self.reset_session_state()
                if self.conn:
                    self.conn.close()
                    self.conn = None
            elif role:
                self.db.conn.close()
        except Exception:
            crash_write("logout cleanup failed")
        self.role = ""
        self.sync = None
        if old_sync is not None:             # one last upload in the background, then close
            def finish():
                old_sync.run_round()
                old_sync.close()
            threading.Thread(target=finish, daemon=True).start()
        self.ads.hide()
        self._ad_px = 0
        self._swap_root(self._new_login_root())

    # ------------------------------------------------------------------------- sync
    def _start_loops(self):
        self._stop_loops()
        self._sync_event = Clock.schedule_interval(lambda dt: self.kick_sync(), self.cfg["sync_seconds"])

    def _stop_loops(self):
        for ev in (self._sync_event, self._online_event):
            if ev is not None:
                ev.cancel()
        self._sync_event = self._online_event = None

    def kick_sync(self, then=None):
        """Run one upload+download round in the background (never blocks the screen)."""
        if self._sync_busy or not self.sync:
            if then:
                Clock.schedule_once(lambda dt: then(), 0.5)
            return
        self._sync_busy = True
        threading.Thread(target=self._sync_worker, args=(self.sync, then), daemon=True).start()

    def sync_now(self, then=None):
        self.kick_sync(then)

    def _sync_worker(self, sync, then):
        try:
            out = sync.run_round()
            if out.get("status") == 401 and self._cred:       # token expired / offline login: sign in again
                try:
                    self.cloud.login(*self._cred)
                    out = sync.run_round()
                except CloudError as e:
                    out["error"] = str(e)
        except Exception:
            import traceback
            crash_write(traceback.format_exc())
            out = {"error": "sync failed", "pulled": 0}
        finally:
            self._sync_busy = False
        Clock.schedule_once(lambda dt: self._after_sync(sync, out, then))

    def _after_sync(self, sync, out, then):
        if sync is not self.sync:
            return
        self.sync_status = "Up to date" if not out.get("error") else "Offline - will sync later"
        if out.get("pulled") and self.role == "student":
            try:
                self.refresh_pages()
            except Exception:
                crash_write("refresh_pages failed")
        if then:
            then()

    # ------------------------------------------------- student: class average from server
    def get_class_average(self, student, term, session):
        klass = self.student_class(student)
        try:
            row = self.conn.execute(
                "SELECT avg_total FROM portal_class_stats WHERE class_name = ? AND session = ? AND term = ?",
                (klass, session, term)).fetchone()
            if row is not None and row["avg_total"] is not None:
                return float(row["avg_total"])
        except sqlite3.Error:
            pass
        return StudentAppMethods.get_class_average(self, student, term, session)

    # ------------------------------------------------------------------------- ads
    def _update_ads(self):
        shown = self.ads.show(self.role)
        self._ad_px = dp(AdBanner.BANNER_HEIGHT_DP) if shown else 0
        self._apply_ad_space()

    def _apply_ad_space(self):
        """Leave a strip at the bottom for the banner so it never covers the navigation bar."""
        root = self.root
        if root is None:
            return
        px = self._ad_px
        if px:
            root.size_hint = (1, None)
            root.pos = (0, px)
            root.height = max(0, Window.height - px)
        else:
            root.size_hint = (1, 1)
            root.pos = (0, 0)

    # ------------------------------------------------------------- Android back button
    def _on_key(self, window, key, *args):
        if key != 27 or not self.role:
            return False
        for child in Window.children[:]:          # a picture viewer or dialog is on top: close it
            if isinstance(child, ModalView):
                child.dismiss()
                return True
        root = self.root
        try:
            cur = root.current
            if cur not in ("main_tabs", "login", "loading"):
                root.transition.direction = "right"
                root.current = "main_tabs"
                return True
        except Exception:
            pass
        self._confirm_exit()
        return True

    def _confirm_exit(self):
        if self._exit_dialog:
            self._exit_dialog.dismiss()
        self._exit_dialog = MDDialog(
            title="Leave the app?",
            buttons=[
                MDFlatButton(text="CANCEL", on_release=lambda *_: self._exit_dialog.dismiss()),
                MDFlatButton(text="LOG OUT", on_release=lambda *_: (self._exit_dialog.dismiss(), self.logout_to_login())),
                MDFlatButton(text="EXIT", on_release=lambda *_: self.stop()),
            ])
        self._exit_dialog.open()

    # ----------------------------------------------------------------- lifecycle
    def on_pause(self):
        self._stop_loops()
        return True                          # stay alive while the browser / Paystack page is open

    def on_resume(self):
        if self.role:
            self._start_loops()
            self.kick_sync()
            if self.role == "student":
                self.student_on_resume()

    def on_stop(self):
        self._stop_loops()
        try:
            if self.role == "student":
                self.student_on_stop()
            elif self.role and getattr(self, "db", None):
                self.db.conn.close()
            if self.sync:
                self.sync.close()
        except Exception:
            pass


if __name__ == "__main__":
    try:
        GiaApp().run()
    except Exception:
        import traceback
        crash_write(traceback.format_exc())
        raise
