#!/usr/bin/env python3
"""Témoin: test app. Accounts (Telegram only), public footage with automatic face
censoring, map/heatmap, "similar reports" grouping (<=300 m and <=90 min). Pure stdlib + OpenCV/ffmpeg.

Safety rules baked in:
- Originals are deleted after processing. Only the censored copy exists. Fail closed.
  Exception: LIVE recordings keep a private original (author only), so evidence survives a seized phone.
- An AI looks at censored frames only; any doubt (or no AI) sends the report to a human moderator.
- Posters must confirm ("Publier") after seeing the censored result.
- Exact coordinates stay private (used only for matching); public coords are rounded (~100 m).
- Text with phone numbers / emails / links is rejected.
- 3 flags auto-hide a report until a moderator looks.
"""
import base64, hashlib, hmac, json, math, os, queue, re, secrets, sqlite3, struct, threading, time, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).parent
STATIC = Path(os.environ.get("WB_STATIC", ROOT / "static"))
DATA = Path(os.environ.get("WB_DATA", ROOT / "data"))
UP, MEDIA, ORIG, LIVE = DATA / "uploads", DATA / "media", DATA / "originals", DATA / "live"
AVATARS = DATA / "avatars"   # profile photos the owner chose to show on their PUBLISHED videos (opt-in)
PTHUMB = ORIG / "thumbs"   # previews made from UNBLURRED originals: owner-only route /pthumb/<id>, never anywhere else
for d in (UP, MEDIA, ORIG, LIVE, PTHUMB, AVATARS):
    d.mkdir(parents=True, exist_ok=True)
DB_PATH = str(DATA / "app.db")
PORT = int(os.environ.get("WB_PORT", "8080"))
DELAY_HOURS = float(os.environ.get("WB_DELAY_HOURS", "0"))  # test app: 0. Prod idea: 24
MAX_UPLOAD = 150 * 1024 * 1024
FLAG_HIDE_AT = 3
FLAG_MIN_AGE = float(os.environ.get("WB_FLAG_MIN_AGE", "86400"))  # accounts must be >=24h old to trigger auto-hide
AUTO_PUBLISH = os.environ.get("WB_AUTO_PUBLISH", "0") == "1"      # fail closed: human moderation unless explicitly opted-in
ALLOW_QUERY_ADMIN_TOKEN = os.environ.get("WB_ALLOW_QUERY_ADMIN_TOKEN", "0") == "1"
SHARE_TTL = float(os.environ.get("WB_SHARE_TTL", str(7 * 86400)))
TRUSTED_PROXIES = {x.strip() for x in os.environ.get("WB_TRUSTED_PROXIES", "").split(",") if x.strip()}
MAX_CONNS = max(16, int(os.environ.get("WB_MAX_CONNS", "128")))
SIM_METERS, SIM_SECONDS = 300, 90 * 60
SESSION_DAYS = 30
# not only police: violence at demonstrations / in public space too (2026-11-12)
INVOLVED = {"police_nationale", "gendarmerie", "police_municipale", "crs_bac", "manifestants", "contre_manif", "securite_privee",
            "individus", "autre", "inconnu"}
TAGS = {"interpellation", "coups", "gaz", "lbd", "plaquage", "etranglement", "manifestation", "controle", "insultes",
        "agression", "projectiles", "menaces", "autre"}
INJ = {"non", "oui", "inconnu"}
ROLES = {"temoin", "victime", "trouve"}
FLAG_REASONS = {"visage", "faux", "choquant", "doxx", "autre"}
DEV = os.environ.get("WB_DEV") == "1"  # enables /dev/login (local screenshots only)
PII = re.compile(r"(\+?\d[\d .-]{7,}\d)|([\w.+-]+@[\w-]+\.[\w.-]+)|(https?://\S+)|(\b[A-Z]{2}[- ]?\d{3}[- ]?[A-Z]{2}\b)", re.I)
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")

VISION_FAKE = os.environ.get("WB_VISION_FAKE", "")      # tests only: "ok" (texts containing AREVOIR -> a_revoir)
LIVE_IDLE = float(os.environ.get("WB_LIVE_IDLE", "600"))  # a live with no new chunk for this long is finalized
LIVE_MAX = 600 * 1024 * 1024
ENGINE_HOST = os.environ.get("WB_ENGINE_HOST", "")          # user@host of a remote blur engine (empty = run locally)
ENGINE_JUMP = os.environ.get("WB_ENGINE_JUMP", "tunnel")    # ssh -J jump host ("" for none)
class WorkQ(queue.PriorityQueue):
    """Blur jobs, smallest "prio" first. prio = time queued minus a head start for people who brought others in
    (REF_STEP seconds per person, at most REF_MAX people): nobody waits more than REF_STEP*REF_MAX longer than in plain order."""
    def put(self, rid, *a, **k):
        try:
            with db() as c:
                r = c.execute("SELECT prio, queued_at FROM reports WHERE id=?", (rid,)).fetchone()
            p = (r["prio"] or r["queued_at"]) if r else None
        except Exception:
            p = None
        super().put((p or time.time(), rid), *a, **k)

    def get(self, *a, **k):
        return super().get(*a, **k)[1]


WORK = WorkQ()
REF_STEP, REF_MAX = 120, 10   # 2 min earlier per person invited, up to 20 min
_rate, _rate_lock = {}, threading.Lock()
_dev_seen, _dev_lock = {}, threading.Lock()
_finish_lock = threading.Lock()
_secret_cache, _secret_lock = {}, threading.Lock()


def secret_lines(name):
    f = ROOT / name
    try:
        return [l.strip() for l in f.read_text().splitlines() if l.strip()]
    except OSError:
        return []


def _admin_token():
    return os.environ.get("WB_ADMIN_TOKEN", "").strip() or (secret_lines(".admin-token") or [""])[0]


ADMIN_TOKEN = _admin_token()


# ---------- db / crypto helpers ----------
class _Conn(sqlite3.Connection):
    """`with db() as c:` must CLOSE the connection on exit (sqlite3's own __exit__ only commits).
    Without this, connections piled up until the 1024-fd limit and the server hung (2026-11-13)."""
    def __exit__(self, *a):
        try:
            return super().__exit__(*a)
        finally:
            self.close()


def db():
    c = sqlite3.connect(DB_PATH, timeout=30, factory=_Conn)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=30000")
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY, email TEXT UNIQUE, salt BLOB, pwhash BLOB,
          totp_secret TEXT, totp_ok INTEGER DEFAULT 0, last_step INTEGER DEFAULT 0, created REAL);
        CREATE TABLE IF NOT EXISTS sessions(
          token_hash TEXT PRIMARY KEY, user_id INTEGER, expires REAL);
        CREATE TABLE IF NOT EXISTS reports(
          id INTEGER PRIMARY KEY, user_id INTEGER, created REAL, event_ts REAL, approx INTEGER,
          lat REAL, lon REAL, place TEXT, involved TEXT, tags TEXT, injured TEXT, role TEXT, text TEXT,
          media_kind TEXT, status TEXT, fail_reason TEXT, group_id INTEGER, flags INTEGER DEFAULT 0,
          hidden INTEGER DEFAULT 0, published REAL);
        CREATE TABLE IF NOT EXISTS flags(report_id INTEGER, user_id INTEGER, PRIMARY KEY(report_id,user_id));
        CREATE INDEX IF NOT EXISTS r_time ON reports(event_ts);
        CREATE TABLE IF NOT EXISTS likes(report_id INTEGER, user_id INTEGER, created REAL, PRIMARY KEY(report_id,user_id));
        CREATE TABLE IF NOT EXISTS views(report_id INTEGER, viewer TEXT, day INTEGER, PRIMARY KEY(report_id,viewer,day));
        CREATE TABLE IF NOT EXISTS comments(id INTEGER PRIMARY KEY AUTOINCREMENT, report_id INTEGER, user_id INTEGER, body TEXT, created REAL,
          hidden INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS comment_flags(comment_id INTEGER, user_id INTEGER, PRIMARY KEY(comment_id,user_id));
        CREATE INDEX IF NOT EXISTS c_report ON comments(report_id);
        CREATE TABLE IF NOT EXISTS tg_alerts(user_id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL, kinds TEXT NOT NULL DEFAULT 'all', last REAL DEFAULT 0, created REAL);
        CREATE TABLE IF NOT EXISTS tg_links(code TEXT PRIMARY KEY, user_id INTEGER, created REAL);
        CREATE TABLE IF NOT EXISTS follows(id INTEGER PRIMARY KEY, user_id INTEGER, label TEXT, lat REAL, lon REAL, radius_km REAL, created REAL);
        CREATE TABLE IF NOT EXISTS notifs(id INTEGER PRIMARY KEY, user_id INTEGER, kind TEXT, report_id INTEGER, thread_id INTEGER,
          text TEXT, created REAL, read INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS n_user ON notifs(user_id, read);
        CREATE TABLE IF NOT EXISTS threads(id INTEGER PRIMARY KEY, report_id INTEGER, author_id INTEGER, witness_id INTEGER,
          filmed INTEGER DEFAULT 0, created REAL, updated REAL, closed INTEGER DEFAULT 0, UNIQUE(report_id, witness_id));
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, thread_id INTEGER, sender_id INTEGER, body TEXT, created REAL,
          read INTEGER DEFAULT 0);
        """)
        for sql in ("ALTER TABLE reports ADD COLUMN duration REAL", "ALTER TABLE flags ADD COLUMN reason TEXT",
                    "ALTER TABLE reports ADD COLUMN views INTEGER DEFAULT 0", "ALTER TABLE reports ADD COLUMN likes INTEGER DEFAULT 0",
                    "ALTER TABLE reports ADD COLUMN upload_total INTEGER",
                    "ALTER TABLE reports ADD COLUMN ai_json TEXT", "ALTER TABLE reports ADD COLUMN ai_verdict TEXT",
                    "ALTER TABLE reports ADD COLUMN ai_text TEXT", "ALTER TABLE reports ADD COLUMN keep_original INTEGER DEFAULT 0",
                    "ALTER TABLE reports ADD COLUMN live_cid TEXT", "ALTER TABLE reports ADD COLUMN live_last REAL",
                    "ALTER TABLE reports ADD COLUMN offtopic INTEGER DEFAULT 0", "ALTER TABLE reports ADD COLUMN appeal INTEGER DEFAULT 0", "ALTER TABLE reports ADD COLUMN live_mime TEXT", "ALTER TABLE reports ADD COLUMN mod_note TEXT",
                    "ALTER TABLE reports ADD COLUMN queued_at REAL", "ALTER TABLE reports ADD COLUMN proc_started REAL",
                    "ALTER TABLE reports ADD COLUMN src_dur REAL", "ALTER TABLE reports ADD COLUMN prio REAL", "ALTER TABLE users ADD COLUMN invited_by INTEGER",
                    "CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v REAL)",
                    "CREATE TABLE IF NOT EXISTS shares(id INTEGER PRIMARY KEY, report_id INTEGER, token_hash TEXT UNIQUE, created REAL, revoked INTEGER DEFAULT 0)",
                    "ALTER TABLE users ADD COLUMN mfa TEXT", "ALTER TABLE users ADD COLUMN provider TEXT",
                    "ALTER TABLE users ADD COLUMN provider_key TEXT",
                    "CREATE UNIQUE INDEX IF NOT EXISTS u_prov ON users(provider_key)",
                    "CREATE TABLE IF NOT EXISTS oauth_states(state_hash TEXT PRIMARY KEY, provider TEXT, created REAL, app INTEGER, challenge TEXT, next TEXT)",
                    "CREATE TABLE IF NOT EXISTS auth_codes(code_hash TEXT PRIMARY KEY, user_id INTEGER, challenge TEXT, expires REAL, next TEXT)",
                    "CREATE TABLE IF NOT EXISTS email_codes(user_id INTEGER, purpose TEXT, code_hash TEXT, expires REAL, tries INTEGER, PRIMARY KEY(user_id, purpose))",
                    "CREATE TABLE IF NOT EXISTS mail_log(addr TEXT, ts REAL)",
                    "ALTER TABLE reports ADD COLUMN orig_until_publish INTEGER DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN avatar_public INTEGER DEFAULT 0",
                    "ALTER TABLE users ADD COLUMN pseudo TEXT", "ALTER TABLE users ADD COLUMN alt_key TEXT", "CREATE UNIQUE INDEX IF NOT EXISTS u_alt ON users(alt_key)",
                    "ALTER TABLE users ADD COLUMN friend_code TEXT",
                    "ALTER TABLE reports ADD COLUMN violence INTEGER DEFAULT 1",   # 1 = with violence (red), 0 = ordinary video
                    "CREATE TABLE IF NOT EXISTS friends(a INTEGER, b INTEGER, status TEXT, created REAL, PRIMARY KEY(a, b))",
                    "CREATE TABLE IF NOT EXISTS bans(id INTEGER PRIMARY KEY, kind TEXT, target TEXT, until REAL, reason TEXT, label TEXT, created REAL, lifted INTEGER DEFAULT 0)",
                    "CREATE INDEX IF NOT EXISTS b_target ON bans(kind, target)",
                    "CREATE TABLE IF NOT EXISTS devices(user_id INTEGER, device_hash TEXT, last_seen REAL, PRIMARY KEY(user_id, device_hash))",
                    "CREATE TABLE IF NOT EXISTS announcements(id INTEGER PRIMARY KEY, title TEXT, body TEXT, urgent INTEGER, created REAL, removed INTEGER DEFAULT 0)",
                    "CREATE TABLE IF NOT EXISTS signals(id INTEGER PRIMARY KEY, user_id INTEGER, kind TEXT, lat REAL, lon REAL, created REAL)",
                    "CREATE TABLE IF NOT EXISTS maintenance(id INTEGER PRIMARY KEY, start REAL, end REAL, message TEXT, created REAL, removed INTEGER DEFAULT 0)",
                    "ALTER TABLE announcements ADD COLUMN lat REAL", "ALTER TABLE announcements ADD COLUMN lon REAL",   # after the CREATE: fresh databases too
                    "ALTER TABLE announcements ADD COLUMN place TEXT",
                    "ALTER TABLE users ADD COLUMN ref_code TEXT",
                    "CREATE UNIQUE INDEX IF NOT EXISTS u_ref ON users(ref_code)",
                    "CREATE UNIQUE INDEX IF NOT EXISTS u_friend ON users(friend_code)",
                    "ALTER TABLE shares ADD COLUMN expires REAL",
                    "CREATE TABLE IF NOT EXISTS tg_replay(hash TEXT PRIMARY KEY, expires REAL)"):
            try:
                c.execute(sql)
            except sqlite3.OperationalError:
                pass  # column already exists
        try:
            c.execute("ALTER TABLE users ADD COLUMN onboarded INTEGER DEFAULT 0")
            c.execute("UPDATE users SET onboarded=1")   # accounts that existed before this column already went through the first-launch screens
        except sqlite3.OperationalError:
            pass
        # a restart kills in-flight processing: requeue when the upload is still there, else fail closed
        again = []
        for r in c.execute("SELECT id FROM reports WHERE status='processing' ORDER BY queued_at").fetchall():
            kept = [f for f in ORIG.glob(f"{r['id']}.*") if f.is_file()]
            if not (UP / f"{r['id']}.orig").exists() and kept:
                prepare_from_original(r["id"], kept[0])
            if (UP / f"{r['id']}.orig").exists():
                again.append(r["id"])
            else:
                c.execute("UPDATE reports SET status='failed', fail_reason='interrompu' WHERE id=?", (r["id"],))
    for rid in again:
        enqueue(rid)


def sha(t):
    return hashlib.sha256(t.encode()).hexdigest()


def _load_or_create_secret(env_var, root_name, data_name):
    """Load a persistent 256-bit secret key (env var -> ROOT/.name -> DATA/.name), creating it atomically with mode 0600."""
    cache_key = (env_var, root_name, data_name)
    with _secret_lock:
        if cache_key in _secret_cache:
            return _secret_cache[cache_key]
        env_path = os.environ.get(env_var, "").strip()
        if env_path:
            fp = Path(env_path)
        elif (ROOT / root_name).is_file():
            fp = ROOT / root_name
        else:
            fp = DATA / data_name
        if not fp.is_file():
            raw = secrets.token_hex(32)
            try:
                fd = os.open(str(fp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                try:
                    os.write(fd, (raw + "\n").encode())
                finally:
                    os.close(fd)
            except FileExistsError:
                pass
        val = fp.read_text().strip().encode()
        if len(val) < 16:
            raise RuntimeError(f"secret file {fp} is too short")
        _secret_cache[cache_key] = val
        return val


def id_pepper():
    return _load_or_create_secret("WB_PEPPER_FILE", ".id-pepper", ".id-pepper")


def dl_key():
    return _load_or_create_secret("WB_DL_KEY_FILE", ".dl-key", ".dl-key")


def hmac_id(raw):
    """Server-side peppered HMAC-SHA256 fingerprint of an identifier (prevents offline reversal of app.db)."""
    return hmac.new(id_pepper(), raw.encode(), hashlib.sha256).hexdigest()


def find_user_by_raw_id(c, raw_id, provider=None):
    """Find user by peppered HMAC key; transparently migrate legacy unsalted SHA-256 keys on match."""
    new_k, old_k = hmac_id(raw_id), sha(raw_id)
    if provider == "email":
        u = c.execute("SELECT * FROM users WHERE (provider='email' AND provider_key=?) OR alt_key=?", (new_k, new_k)).fetchone()
        if u:
            return u
        u = c.execute("SELECT * FROM users WHERE (provider='email' AND provider_key=?) OR alt_key=?", (old_k, old_k)).fetchone()
    else:
        u = c.execute("SELECT * FROM users WHERE provider_key=? OR alt_key=?", (new_k, new_k)).fetchone()
        if u:
            return u
        u = c.execute("SELECT * FROM users WHERE provider_key=? OR alt_key=?", (old_k, old_k)).fetchone()
    if u:
        if u["provider_key"] == old_k:
            c.execute("UPDATE users SET provider_key=? WHERE id=?", (new_k, u["id"]))
        if u["alt_key"] == old_k:
            c.execute("UPDATE users SET alt_key=? WHERE id=?", (new_k, u["id"]))
        u = c.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()
    return u


_SCRYPT_MAXMEM = 64 * 1024 * 1024


def pw_hash(pw, salt):
    return b"s15$" + hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=_SCRYPT_MAXMEM, dklen=32)


def pw_verify(pw, salt, stored):
    """Verify password against s15$ (N=2^15) or legacy 32-byte (N=2^14) scrypt hash. Returns (ok, needs_rehash)."""
    if not salt or not stored:
        hashlib.scrypt(pw.encode(), salt=_DUMMY_SALT, n=2 ** 15, r=8, p=1, maxmem=_SCRYPT_MAXMEM, dklen=32)
        return False, False
    st = bytes(stored)
    if st.startswith(b"s15$") and len(st) == 36:
        good = b"s15$" + hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=_SCRYPT_MAXMEM, dklen=32)
        return hmac.compare_digest(good, st), False
    good = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    ok = hmac.compare_digest(good, st)
    return ok, ok


def totp(secret_b32, step):
    key = base64.b32decode(secret_b32)
    d = hmac.new(key, struct.pack(">Q", step), "sha1").digest()
    o = d[-1] & 15
    return "%06d" % ((struct.unpack(">I", d[o:o + 4])[0] & 0x7FFFFFFF) % 1000000)


def totp_verify(secret, code, last_step):
    """Returns the matched step (> last_step) or None. Window +-1 step, replay-protected."""
    code = re.sub(r"\D", "", code or "")
    if len(code) != 6:
        return None
    now = int(time.time() // 30)
    for s in (-1, 0, 1):
        st = now + s
        if st > (last_step or 0) and hmac.compare_digest(totp(secret, st), code):
            return st
    return None


# ---------- Access gate ----------
# Without a session every request is refused with 401. Inside Telegram Mini App, "/" loads telegram-web-app.js
# on demand and exchanges initData on /auth/telegram; normal browsers redirect straight to /login without contacting telegram.org.
SHARE_OPEN = os.environ.get("WB_SHARE_OPEN", "1") == "1"
SHARE_PATH = re.compile(r"/s/[\w-]{20,60}(/info|/video)?")
GATE_STUB = ("""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><meta name="color-scheme" content="dark light"><title>401</title>
<style>html,body{margin:0;height:100%;background:#0b0c0e;color:#5c616b;font:15px system-ui,sans-serif}body{display:grid;place-items:center}#m{visibility:hidden}</style>
<script nonce="__CSP_NONCE__">try{if(localStorage.getItem("wb_theme")==="light"){document.documentElement.style.background="#f7f7f8";}}catch(e){}</script></head>
<body><p id="m">401</p>
<script nonce="__CSP_NONCE__">(function(){
var m=document.getElementById("m");
function deny(){m.style.visibility="visible"}
var inTG=!!(window.TelegramWebviewProxy||(window.external&&window.external.notify)||/tgWebApp/i.test(location.hash+location.search)||window.parent!==window);
if(!inTG){location.replace("/login");return}
var s=document.createElement("script");
s.src="https://telegram.org/js/telegram-web-app.js";
s.onerror=function(){location.replace("/login")};
s.onload=function(){
var W=window.Telegram&&Telegram.WebApp;
if(!W||!W.initData){location.replace("/login");return}
try{if(sessionStorage.getItem("tgTry")==="1")return deny();sessionStorage.setItem("tgTry","1")}catch(e){}
try{W.ready();W.expand()}catch(e){}
fetch("auth/telegram",{method:"POST",headers:{"Content-Type":"application/json"},credentials:"same-origin",body:JSON.stringify({initData:W.initData})})
.then(function(r){if(!r.ok)throw 0;location.replace("./?s=1")})
.catch(deny);
};
document.head.appendChild(s);
})()</script></body></html>""").encode()


# ---------- sign-in ----------
# Accounts are keyed on HMAC-SHA256(pepper, "<provider>:<id>") only: no email, no name, nothing else is kept.
FINISH = {}   # one-time post-sign-in links: key -> (Set-Cookie headers, expiry)
PUBLIC = os.environ.get("WB_PUBLIC_URL", "https://temoin.eu").rstrip("/")
UA = "Temoin/1.0"


# ---------- Telegram Mini App login ----------
TG_MAX_AGE = 3600
TG_WEB_MAX_AGE = 300   # Telegram Login Widget callback: 5 min max age + single-use replay protection


def tg_token():
    l = secret_lines(".tg-bot-token")
    return l[0] if l else ""


def tg_check(init_data, token=None):
    """Telegram initData -> Telegram user id (int), or None when the signature, the age or the shape is wrong."""
    from urllib.parse import parse_qsl
    token = token or tg_token()
    if not token or not init_data or len(init_data) > 4096:
        return None
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        return None
    d = dict(pairs)
    got = d.pop("hash", "")
    if not got:
        return None
    check = "\n".join(f"{k}={v}" for k, v in sorted(d.items()))
    key = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(hmac.new(key, check.encode(), hashlib.sha256).hexdigest(), got):
        return None
    try:
        age = time.time() - int(d.get("auth_date", "0"))
        if age < -60 or age > TG_MAX_AGE:
            return None
        uid = int(json.loads(d.get("user", "{}")).get("id"))
    except (ValueError, TypeError, json.JSONDecodeError):
        return None
    allow = {l for l in secret_lines(".tg-allow") if l.isdigit()}
    if allow and str(uid) not in allow:
        return None
    return uid


def admin_emails():
    """Legacy moderators: email+password accounts listed in .admins (one per line). Their 2FA protects the role."""
    return {l.lower() for l in secret_lines(".admins")} | {e.strip().lower() for e in os.environ.get("WB_ADMIN_EMAILS", "").split(",") if e.strip()}


# ---------- web sign-in (normal browser): email or pseudo + password ----------
EMAIL_RE = re.compile(r"[^@\s]{1,64}@[^@\s]{1,190}")
PSEUDO_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{2,23}")


def login_raw(raw):
    """Validate login identifier and return canonical '<kind>:<value>' string, or None."""
    v = str(raw or "").strip().lower()
    if "@" in v:
        return "email:" + v if EMAIL_RE.fullmatch(v) and len(v) <= 254 else None
    return "pseudo:" + v if PSEUDO_RE.fullmatch(v) else None


def login_key(raw):
    r = login_raw(raw)
    return hmac_id(r) if r else None


_DUMMY_SALT = os.urandom(16)


def oauth_state_token(nonce):
    return hmac.new(dl_key(), b"oauth-state:" + nonce.encode(), hashlib.sha256).hexdigest()[:32]


def tg_widget_id(q):
    """Telegram Login Widget redirect (query string) -> (uid, replay_hash), or (None, None)."""
    token = tg_token()
    d = {k: v[0] for k, v in q.items() if v}
    got = d.pop("hash", "")
    if not token or not got or len(d) > 12 or not d.get("id", "").isdigit():
        return None, None
    check = "\n".join(f"{k}={v}" for k, v in sorted(d.items()))
    key = hashlib.sha256(token.encode()).digest()
    if not hmac.compare_digest(hmac.new(key, check.encode(), hashlib.sha256).hexdigest(), got):
        return None, None
    try:
        age = time.time() - int(d.get("auth_date", "0"))
        if age < -60 or age > TG_WEB_MAX_AGE:
            return None, None
    except ValueError:
        return None, None
    uid = int(d["id"])
    allow = {l for l in secret_lines(".tg-allow") if l.isdigit()}
    if allow and str(uid) not in allow:
        return None, None
    return uid, sha(got)


LOGIN_HTML = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><meta name="color-scheme" content="dark light"><title>Témoin</title>
<style>
:root{--bg:#0a0a0a;--fg:#f4f4f2;--mut:#8b8f98;--line:#2a2d33;--s1:#141518;--acc:#ff3b30}
@media (prefers-color-scheme:light){:root{--bg:#f7f7f8;--fg:#0a0a0a;--mut:#5c616b;--line:#d5d7dc;--s1:#fff}}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.45 system-ui,-apple-system,sans-serif}
main{max-width:420px;margin:0 auto;padding:44px 20px 40px}
h1{font-size:34px;letter-spacing:-.03em;margin:0 0 6px}h1 i{font-style:normal;color:var(--acc)}
p{color:var(--mut);margin:0 0 18px}
.tabs{display:flex;border:2px solid var(--fg);margin:22px 0 16px}.tabs button{flex:1;height:44px;background:transparent;color:var(--fg);border:0;font:inherit;font-weight:700;cursor:pointer}
.tabs button[aria-pressed=true]{background:var(--fg);color:var(--bg)}
label{display:block;font-size:13px;color:var(--mut);margin:12px 0 5px}
input{width:100%;height:48px;padding:0 12px;background:var(--s1);color:var(--fg);border:1px solid var(--line);border-radius:0;font:inherit}
input:focus{outline:2px solid var(--fg)}
.btn{display:block;width:100%;height:50px;margin-top:18px;background:var(--fg);color:var(--bg);border:0;font:inherit;font-weight:800;letter-spacing:.02em;cursor:pointer}
.btn:disabled{opacity:.5}
#e{min-height:20px;margin-top:12px;color:#ff6b61;font-size:14px}
.note{font-size:13px;color:var(--mut);margin-top:14px}
</style></head><body><main>
<h1>Témoin<i>.</i></h1><p>Filmez, c'est à l'abri. Connectez-vous pour continuer.</p>
<div class="tabs" role="group"><button id="t1" aria-pressed="true" type="button">Connexion</button><button id="t2" aria-pressed="false" type="button">Créer un compte</button></div>
<form id="f" autocomplete="on">
<label for="em">Email ou pseudo</label><input id="em" type="text" inputmode="email" autocapitalize="none" autocorrect="off" spellcheck="false" autocomplete="username" required maxlength="254">
<label for="pw">Mot de passe</label><input id="pw" type="password" autocomplete="current-password" required minlength="8" maxlength="200">
<div id="tf" hidden><label for="cd">Code 2FA</label><input id="cd" inputmode="numeric" autocomplete="one-time-code" maxlength="6"></div>
<button class="btn" id="go" type="submit">Se connecter</button><div id="e" role="alert"></div>
<p class="note" id="n2" hidden>Email ou pseudo, au choix. Avec un pseudo, rien de personnel n'est demandé. Rien n'est envoyé ni vérifié, et l'identifiant n'est pas conservé (seulement une empreinte). Pas de récupération possible : si vous perdez le mot de passe, le compte est perdu.</p>
</form>
<script nonce="__CSP_NONCE__">
var reg=false,f=document.getElementById("f"),e=document.getElementById("e");
function mode(r){reg=r;document.getElementById("t1").setAttribute("aria-pressed",!r);document.getElementById("t2").setAttribute("aria-pressed",r);
document.getElementById("go").textContent=r?"Créer mon compte":"Se connecter";document.getElementById("n2").hidden=!r;
document.getElementById("pw").autocomplete=r?"new-password":"current-password";document.getElementById("tf").hidden=true;e.textContent=""}
document.getElementById("t1").onclick=function(){mode(false)};document.getElementById("t2").onclick=function(){mode(true)};
if(/[?&]e=1/.test(location.search))e.textContent="Connexion Telegram refusée. Réessayez.";
f.onsubmit=function(ev){ev.preventDefault();var b=document.getElementById("go");b.disabled=true;e.textContent="";
var body={email:document.getElementById("em").value.trim(),password:document.getElementById("pw").value};
var cd=document.getElementById("cd");if(!document.getElementById("tf").hidden&&cd.value)body.code=cd.value.trim();
fetch(reg?"auth/web-register":"auth/web-login",{method:"POST",headers:{"Content-Type":"application/json"},credentials:"same-origin",body:JSON.stringify(body)})
.then(function(r){return r.json().then(function(j){return[r.ok,j]})})
.then(function(x){if(x[0]&&x[1].need_totp){document.getElementById("tf").hidden=false;cd.focus();b.disabled=false;return}
if(x[0])location.replace((x[1]&&x[1].next)||"/");else{e.textContent=x[1].error||"Impossible de se connecter.";b.disabled=false}})
.catch(function(){e.textContent="Réseau indisponible. Réessayez.";b.disabled=false})};
</script><a href="https://github.com/gelimorto2/temoin" target="_blank" rel="noopener" style="display:block;margin-top:22px;text-align:center;font-size:13px;color:inherit">Code ouvert : vérifie-le sur GitHub</a>
</main></body></html>"""


def login_page():
    bot = (secret_lines(".tg-bot-name") or [""])[0].lstrip("@")
    tg = ""
    if bot:
        tg = '<p class="note" style="text-align:center"><b>Bot Telegram disponible</b> : <a href="https://t.me/%s" style="color:inherit">@%s</a></p>' % (html_esc(bot), html_esc(bot))
    try:
        page = (ROOT / "login.html").read_text()   # the Témoin landing look; LOGIN_HTML is the plain fallback
    except OSError:
        page = LOGIN_HTML
    return page.replace("__TG__", tg).replace("__BOT__", html_esc(bot or "temoinsbot")).encode()


DL_TTL = 600   # a download link lives 10 minutes: Telegram fetches it itself, without the session cookie


def dl_sig(rid, v, exp):
    key = hashlib.sha256(b"dl-v2:" + dl_key()).digest()
    return hmac.new(key, f"{rid}:{v}:{exp}".encode(), hashlib.sha256).hexdigest()[:40]


def dl_valid(p, q):
    m = re.fullmatch(r"/dl/(\d+)", p)
    try:
        exp, v, k = int((q.get("e") or [""])[0]), (q.get("v") or [""])[0], (q.get("k") or [""])[0]
    except ValueError:
        return False
    return bool(m) and v in ("media", "orig") and exp > time.time() and hmac.compare_digest(dl_sig(int(m.group(1)), v, exp), k)


def dl_file(rid, v):
    """(path, content-type, download name) of the author's copy: the processed one (faces blurred) or the kept original."""
    with db() as c:
        r = c.execute("SELECT user_id,status,keep_original,media_kind FROM reports WHERE id=?", (rid,)).fetchone()
        if not r or active_ban(c, {"id": r["user_id"]}, None):
            return None
    if v == "orig":
        fs = [f for f in ORIG.glob(f"{rid}.*") if f.is_file()] if r["keep_original"] else []
        if not fs:
            return None
        ct = {".mp4": "video/mp4", ".webm": "video/webm", ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}.get(fs[0].suffix, "application/octet-stream")
        return fs[0], ct, f"temoin-{rid}-original{fs[0].suffix}"
    if r["status"] not in ("review", "published", "moderation", "rejected"):
        return None
    ext = "mp4" if r["media_kind"] == "video" else "jpg"
    fp = MEDIA / f"{rid}.{ext}"
    return (fp, "video/mp4" if ext == "mp4" else "image/jpeg", f"temoin-{rid}.{ext}") if fp.is_file() else None


def admin_tg():
    """Telegram moderators: .admins-tg, one per line = numeric Telegram id or precomputed hash (supports both peppered HMAC and legacy sha256)."""
    out = set()
    for l in secret_lines(".admins-tg"):
        if l.isdigit():
            out.add(hmac_id(f"telegram:{l}"))
            out.add(sha(f"telegram:{l}"))
        else:
            out.add(l.lower())
    return out


def is_admin(u):
    if not u:
        return False
    try:
        if u["provider"] == "telegram":
            return bool(u["provider_key"]) and u["provider_key"].lower() in admin_tg()
    except (IndexError, KeyError):   # a row selected without the provider columns: look the account up
        with db() as c:
            r = c.execute("SELECT provider, provider_key FROM users WHERE id=?", (u["id"],)).fetchone()
        return bool(r and r["provider"] == "telegram" and r["provider_key"] and r["provider_key"].lower() in admin_tg())
    return bool(u["email"]) and not u["provider"] and bool(u["totp_ok"]) and u["email"].lower() in admin_emails()


def device_hash(headers):
    """X-Device: a random id made by the app (APK: Android's per-app device id). Best effort: clearing the app makes a new one."""
    d = headers.get("X-Device", "")
    return hmac_id("dev:" + d) if re.fullmatch(r"[A-Za-z0-9_-]{16,64}", d) else None


def active_ban(c, user, dev):
    """The longest active ban on this account or this device, or None."""
    now, rows = time.time(), []
    if user:
        rows += c.execute("SELECT * FROM bans WHERE kind='user' AND target=? AND lifted=0 AND (until IS NULL OR until>?)", (str(user["id"]), now)).fetchall()
    if dev:
        rows += c.execute("SELECT * FROM bans WHERE kind='device' AND target=? AND lifted=0 AND (until IS NULL OR until>?)", (dev, now)).fetchall()
    if not rows:
        return None
    b = max(rows, key=lambda r: r["until"] or float("inf"))
    return {"kind": b["kind"], "until": b["until"], "reason": b["reason"] or "", "created": b["created"]}


def status_payload(c):
    now = time.time()
    return {"announcements": [dict(r) for r in c.execute(
                "SELECT id,title,body,urgent,created,lat,lon,place FROM announcements WHERE removed=0 AND created>? ORDER BY id DESC LIMIT 20", (now - 30 * 86400,))],
            "maintenance": [dict(r) for r in c.execute(
                "SELECT id,start,end,message FROM maintenance WHERE removed=0 AND end>? ORDER BY start LIMIT 5", (now,))]}


def html_esc(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


_busy, _busy_lock = set(), threading.Lock()
STORAGE_LIMIT = 2 * 2 ** 30   # per account: videos that are not published (originals, blurred copies, live pieces, uploads in progress)


def unpublished_bytes(uid):
    with db() as c:
        ids = [r[0] for r in c.execute("SELECT id FROM reports WHERE user_id=? AND status!='published'", (uid,))]
    tot = 0
    for rid in ids:
        files = list(ORIG.glob(f"{rid}.*")) + list(MEDIA.glob(f"{rid}.*")) + [UP / f"{rid}.orig", UP / f"{rid}.part"]
        d = LIVE / str(rid)
        if d.exists():
            files += list(d.glob("*"))
        for f in files:
            try:
                if f.is_file():
                    tot += f.stat().st_size
            except OSError:
                pass
    return tot


MAX_UNSENT = 5   # dossiers created but whose video never arrived, per account and per day


def claim(key):
    with _busy_lock:
        if key in _busy:
            return False
        _busy.add(key)
        return True


def release(key):
    with _busy_lock:
        _busy.discard(key)


SIGNAL_TTL = 60 * 60
SIGNAL_KINDS = ("police", "violence", "arrest", "fire", "accident", "other", "medical", "medic", "gas", "help")


def is_limited(ip, key, n, per):
    now = time.time()
    k = (ip, key)
    with _rate_lock:
        q = [t for t in _rate.get(k, []) if now - t < per]
        if q:
            _rate[k] = q
        return len(q) >= n


def limited(ip, key, n, per):
    now = time.time()
    k = (ip, key)
    with _rate_lock:
        if len(_rate) > 10000:
            stale = [rk for rk, ts in _rate.items() if not ts or now - ts[-1] > 86400]
            for rk in stale:
                _rate.pop(rk, None)
        q = [t for t in _rate.get(k, []) if now - t < per]
        if len(q) >= n:
            _rate[k] = q
            return True
        q.append(now)
        _rate[k] = q
        return False


def haversine(lat1, lon1, lat2, lon2):
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * R * math.asin(min(1.0, math.sqrt(max(0.0, a))))


def is_public_visible(r):
    """True when a report is published, not hidden, and past any configured DELAY_HOURS embargo."""
    if not r or r["status"] != "published" or r["hidden"]:
        return False
    return (r["published"] or 0) <= time.time() - DELAY_HOURS * 3600


def assign_group(c, rid, lat, lon, ts):
    """Group ONLY published, visible reports (never match private/live dossiers to prevent location oracles)."""
    dl = SIM_METERS / 111000
    dn = dl / max(0.2, math.cos(math.radians(lat)))
    rows = c.execute(
        "SELECT id,group_id,lat,lon,event_ts FROM reports WHERE id!=? AND status='published' AND hidden=0 "
        "AND ABS(event_ts-?)<=? AND lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?",
        (rid, ts, SIM_SECONDS, lat - dl, lat + dl, lon - dn, lon + dn)).fetchall()
    gids = {r["group_id"] or r["id"] for r in rows if haversine(lat, lon, r["lat"], r["lon"]) <= SIM_METERS}
    gid = min(gids | {rid})
    if gids:
        c.execute(f"UPDATE reports SET group_id=? WHERE status='published' AND hidden=0 AND (group_id IN ({','.join('?' * len(gids))}) OR id=?)", (gid, *gids, rid))
    else:
        c.execute("UPDATE reports SET group_id=? WHERE id=?", (rid, rid))


def notify(c, user_id, kind, text, report_id=None, thread_id=None):
    c.execute("INSERT INTO notifs(user_id,kind,report_id,thread_id,text,created) VALUES(?,?,?,?,?,?)",
              (user_id, kind, report_id, thread_id, text, time.time()))


CHUNK_MAX = 8 * 1024 * 1024
SIGNAL_LABELS = {"police": "Police", "violence": "Violences", "arrest": "Interpellation", "fire": "Incendie", "accident": "Accident", "other": "Signalement", "medical": "Aide médicale demandée", "medic": "Street medic demandé", "gas": "Gaz lacrymogène", "help": "Besoin d'aide"}
PUBLIC_URL = os.environ.get("WB_PUBLIC_URL", "https://temoin.eu").rstrip("/")


def tg_send(chat_id, text, button=None):
    """Telegram sendMessage. False when the chat is gone (bot blocked / chat deleted) so the caller forgets it."""
    tok = tg_token()
    if not tok:
        return True
    import urllib.request, urllib.error
    body = {"chat_id": chat_id, "text": text, "disable_web_page_preview": True}
    if button:
        body["reply_markup"] = {"inline_keyboard": [[{"text": button[0], "web_app": {"url": button[1]}}]]}
    req = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendMessage", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "Temoin-alerts/1.0"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
        return True
    except urllib.error.HTTPError as e:
        return e.code not in (400, 403)
    except Exception:
        return True


def alert_signal(sender_id, kind, lat, lon):
    """A pin was just put on the map: warn on Telegram the people who opted in and follow a zone around it (never the sender)."""
    try:
        now = time.time(); hit = {}
        with db() as c:
            for f in c.execute("SELECT f.user_id, f.label, f.lat, f.lon, f.radius_km, t.chat_id, t.kinds, t.last FROM follows f "
                               "JOIN tg_alerts t ON t.user_id=f.user_id WHERE f.user_id!=?", (sender_id,)).fetchall():
                if f["user_id"] in hit or now - (f["last"] or 0) < 180:
                    continue
                if f["kinds"] != "all" and kind not in f["kinds"].split(","):
                    continue
                if haversine(f["lat"], f["lon"], lat, lon) <= f["radius_km"] * 1000:
                    hit[f["user_id"]] = f
            for uid in hit:
                c.execute("UPDATE tg_alerts SET last=? WHERE user_id=?", (now, uid))
        for uid, f in hit.items():
            txt = (f"⚠️ {SIGNAL_LABELS.get(kind, 'Signalement')} signalé près de « {f['label']} » (rayon {f['radius_km']:g} km). "
                   "Visible sur la carte pendant 1 h.\n\nPour ne plus recevoir ces alertes : /alertes_off")
            if not tg_send(f["chat_id"], txt, ("Voir la carte", PUBLIC_URL + "/#/map")):
                with db() as c:
                    c.execute("DELETE FROM tg_alerts WHERE user_id=?", (uid,))
    except Exception as e:
        print("[alerts] failed:", type(e).__name__, flush=True)


FOLLOW_RADII = {1, 2, 5, 10, 20, 50}


# ---------- processing ETA ----------
# seconds of work = OVERHEAD + RATE * seconds of video (first 3 min only are published). RATE is learned from real jobs.
OVERHEAD = 20.0 if ENGINE_HOST else 6.0      # copy to the engine, model load, AI review
DEFAULT_RATE = 4.5 if ENGINE_HOST else 8.0
IMAGE_SECONDS = 12.0 if ENGINE_HOST else 6.0


def meta_get(k, d):
    with db() as c:
        r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r["v"] if r else d


def meta_set(k, v):
    with db() as c:
        c.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))


def probe_duration(fp):
    import subprocess, blur
    try:
        ap = os.path.abspath(str(fp))
        blur.check_magic(ap)
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
             "-show_entries", "format=duration", "-of", "csv=p=0", "-i", ap],
            capture_output=True, text=True, timeout=30,
        ).stdout.strip()
        d = float(out)
        return d if math.isfinite(d) and d > 0.5 else None   # still images report ~0.04 s
    except (ValueError, Exception):
        return None


def job_seconds(src_dur):
    if not src_dur:
        return IMAGE_SECONDS
    return OVERHEAD + meta_get("rate", DEFAULT_RATE) * min(src_dur, 180)


def invites(c, uid):
    """People who made their account with this person's link (/r/<code>)."""
    return c.execute("SELECT COUNT(*) FROM users WHERE invited_by=?", (uid,)).fetchone()[0] if uid else 0


def enqueue(rid):
    dur = probe_duration(UP / f"{rid}.orig")
    now = time.time()
    with db() as c:
        r = c.execute("SELECT user_id FROM reports WHERE id=?", (rid,)).fetchone()
        n = invites(c, r["user_id"]) if r else 0
        c.execute("UPDATE reports SET queued_at=?, prio=?, src_dur=?, proc_started=NULL WHERE id=?", (now, now - REF_STEP * min(n, REF_MAX), dur, rid))
    WORK.put(rid)


# ---------- censoring engines (several machines share one queue) ----------
def engines():
    f = DATA / "engines.conf"
    if f.exists():
        out = []
        for line in f.read_text().splitlines():
            parts = line.split("#")[0].split()
            if parts:   # "local" = blur inside this server's own process (the machine the server runs on)
                out.append((None, None) if parts[0] == "local" else (parts[0], parts[1] if len(parts) > 1 else ""))
        return out
    return [(ENGINE_HOST, ENGINE_JUMP)] if ENGINE_HOST else []


ENGINES = engines()
_engine_ok = {}   # host -> (ok, checked_at)


class EngineDown(Exception):
    """The engine machine could not be reached: the job goes back in the queue for another engine."""


def engine_ok(host, jump, fresh=False):
    import subprocess
    ok, at = _engine_ok.get(host, (None, 0))
    if not fresh and ok is not None and time.time() - at < (300 if ok else 60):
        return ok
    try:
        jumps = ["-J", jump] if jump else []
        ok = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", *jumps, "--", host,
                             "command -v ffmpeg >/dev/null && test -x ~/wb-test/.venv/bin/python && test -f ~/wb-test/engine_cli.py"],
                            capture_output=True, timeout=30).returncode == 0
    except Exception:
        ok = False
    if ok != _engine_ok.get(host, (None, 0))[0]:
        print(f"[engine] {host}: {'prêt' if ok else 'indisponible'}", flush=True)
    _engine_ok[host] = (ok, time.time())
    return ok


def engines_up():
    return max(1, sum(1 for h, _ in ENGINES if h is None or _engine_ok.get(h, (False, 0))[0])) if ENGINES else 1


def eta(c, r):
    """(seconds left, jobs ahead) for a report in 'processing'."""
    now = time.time()
    if r["proc_started"]:
        return max(3, job_seconds(r["src_dur"]) - (now - r["proc_started"])), 0
    mine = (r["prio"] if "prio" in r.keys() else None) or r["queued_at"] or now
    ahead = c.execute("SELECT src_dur, proc_started FROM reports WHERE status='processing' AND id!=? AND (proc_started IS NOT NULL OR COALESCE(prio, queued_at) <= ?)",
                      (r["id"], mine)).fetchall()
    left = sum(max(3, job_seconds(a["src_dur"]) - (now - a["proc_started"])) if a["proc_started"] else job_seconds(a["src_dur"]) for a in ahead)
    return left / engines_up() + job_seconds(r["src_dur"]), len(ahead)


# ---------- processing worker ----------
def remote_process(rid, src, host, jump_host):
    """Run the censoring engine on another machine: copy in, process, copy results back, wipe remote.
    Raises EngineDown when the machine can't be reached (ssh/scp exit 255, timeout) so the job can go elsewhere."""
    import subprocess, blur
    blur.kind_of(str(src))   # validate format, magic bytes and dimensions BEFORE copying to remote engine
    jump = ["-J", jump_host] if jump_host else []
    ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", *jump, "--", host]
    jd = f"wb-test/jobs/{rid}"
    def run(cmd, net=True):
        try:
            return subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=1800)
        except subprocess.TimeoutExpired as e:
            raise EngineDown(f"{host}: timeout") from e
        except subprocess.CalledProcessError as e:
            if net and e.returncode == 255 or (cmd[0] == "scp" and "lost connection" in (e.stderr or "")):
                raise EngineDown(f"{host}: connexion perdue") from e
            raise
    try:
        run(ssh + [f"mkdir -p {jd}"])
        run(["scp", "-q", "-o", "ConnectTimeout=10", *jump, "--", str(src), f"{host}:{jd}/in"])
        r = run(ssh + [f"cd ~/wb-test && nice -n 10 .venv/bin/python -I engine_cli.py jobs/{rid}/in jobs/{rid}/{rid}"])
        info = json.loads(r.stdout.strip().splitlines()[-1])
        run(["scp", "-q", "-o", "ConnectTimeout=10", *jump, "--", f"{host}:{jd}/{rid}.*", str(MEDIA) + "/"])
        return info["kind"], info["n"]
    finally:
        try:
            run(ssh + [f"rm -rf {jd}"])
        except Exception:
            pass


def worker(engine=None):
    """One thread per engine machine (or one local thread), all taking jobs from the same queue."""
    host, jump = engine or (None, None)
    import blur
    while True:
        if host and not engine_ok(host, jump):
            time.sleep(30)   # this machine is off: leave the jobs to the others
            continue
        rid = WORK.get()
        if host and not engine_ok(host, jump, fresh=True):   # went down while we waited
            WORK.put(rid); WORK.task_done(); time.sleep(5)
            continue
        src = UP / f"{rid}.orig"
        requeued = False
        t0 = time.time()
        with db() as c:
            row = c.execute("SELECT src_dur FROM reports WHERE id=?", (rid,)).fetchone()
            if not row:
                src.unlink(missing_ok=True)
                WORK.task_done()
                continue
            c.execute("UPDATE reports SET proc_started=? WHERE id=?", (t0, rid))
        src_dur = row["src_dur"]
        try:
            if host:
                kind, n = remote_process(rid, src, host, jump)
            else:
                kind, _, _, n = blur.process(str(src), str(MEDIA / str(rid)))
            dur = None
            if kind == "video":
                try:
                    import subprocess
                    dur = float(subprocess.run(
                        ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                         "-show_entries", "format=duration", "-of", "csv=p=0", "-i", os.path.abspath(str(MEDIA / f"{rid}.mp4"))],
                        capture_output=True, text=True, check=True, timeout=30,
                    ).stdout.strip())
                except Exception:
                    dur = None
            with db() as c:
                # Guard against report/account deletion while blurring was in flight: never leave orphan media on disk
                still = c.execute("SELECT status FROM reports WHERE id=?", (rid,)).fetchone()
                if not still:
                    for f in MEDIA.glob(f"{rid}.*"):
                        f.unlink(missing_ok=True)
                    continue
                c.execute("UPDATE reports SET media_kind=?, duration=? WHERE id=?", (kind, dur, rid))
            print(f"[processed] report {rid}: {kind}, {n} face boxes censored{' on ' + host if host else ''}", flush=True)
            print(f"[ai review] report {rid}: {review_report(rid)}", flush=True)   # before 'review' so the author sees the verdict at once
            with db() as c:
                still = c.execute("UPDATE reports SET status='review' WHERE id=? AND status='processing'", (rid,)).rowcount
                if not still and not c.execute("SELECT 1 FROM reports WHERE id=?", (rid,)).fetchone():
                    for f in MEDIA.glob(f"{rid}.*"):
                        f.unlink(missing_ok=True)
            if src_dur and src_dur > 2:   # learn the real speed (EMA) so the next estimates get closer
                seen = max(0.5, (time.time() - t0 - OVERHEAD) / min(src_dur, 180))
                meta_set("rate", round(0.6 * meta_get("rate", DEFAULT_RATE) + 0.4 * seen, 3))
                print(f"[eta] report {rid}: {time.time() - t0:.0f}s for {src_dur:.0f}s of video, rate now {meta_get('rate', 0)}", flush=True)
        except EngineDown as e:
            print(f"[engine] {e} -> report {rid} remis dans la file", flush=True)
            _engine_ok[host] = (False, time.time())
            for f in MEDIA.glob(f"{rid}.*"):
                f.unlink(missing_ok=True)
            with db() as c:
                c.execute("UPDATE reports SET proc_started=NULL WHERE id=?", (rid,))
            requeued = True
            WORK.put(rid)
        except Exception as e:
            traceback.print_exc()
            try:   # this handler must never raise: a dead worker thread would leave every later video stuck
                err = getattr(e, "stderr", None)
                if isinstance(err, bytes):
                    err = err.decode("utf-8", "replace")
                if err:
                    print("[engine stderr]", err[-2000:], flush=True)
                    lines = [l for l in err.strip().splitlines() if l.strip() and "WARN" not in l]
                    e = RuntimeError(lines[-1] if lines else str(e))
                if "ffprobe" in str(e) or "Invalid data" in str(e) or "moov atom" in str(e) or "unsupported format" in str(e) or "disallowed media" in str(e):
                    e = RuntimeError("Vidéo ou image invalide (format non pris en charge ou fichier abîmé)")
                for f in MEDIA.glob(f"{rid}.*"):
                    f.unlink(missing_ok=True)
                with db() as c:
                    c.execute("UPDATE reports SET status='failed', fail_reason=? WHERE id=?", (str(e)[:120], rid))
            except Exception:
                traceback.print_exc()
        finally:
            if not requeued:
                src.unlink(missing_ok=True)  # never keep the uncensored original
            WORK.task_done()


# ---------- AI review ----------
def frames(rid, kind):
    """Up to 3 JPEG frames of the CENSORED media (never the original)."""
    import subprocess
    if kind == "video":
        src = MEDIA / f"{rid}.mp4"
        try:
            dur = float(subprocess.run(
                ["ffprobe", "-v", "error", "-protocol_whitelist", "file",
                 "-show_entries", "format=duration", "-of", "csv=p=0", "-i", os.path.abspath(str(src))],
                capture_output=True, text=True, check=True, timeout=30,
            ).stdout.strip())
        except Exception:
            dur = 3.0
        ts = [dur * f for f in (0.15, 0.5, 0.85)]
    else:
        src, ts = MEDIA / f"{rid}.jpg", [None]
    out = []
    for t in ts:
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
               *(["-ss", f"{t:.2f}"] if t is not None else []), "-i", os.path.abspath(str(src)),
               "-frames:v", "1", "-vf", "scale='min(640,iw)':-2", "-q:v", "5", "-f", "image2", "pipe:1"]
        b = subprocess.run(cmd, capture_output=True, timeout=60).stdout
        if b:
            out.append(b)
    return out


CITIES_SRV = [["Paris", 48.857, 2.352], ["Marseille", 43.296, 5.37], ["Lyon", 45.764, 4.836], ["Toulouse", 43.605, 1.444], ["Nice", 43.71, 7.262], ["Nantes", 47.218, -1.554], ["Montpellier", 43.611, 3.877], ["Strasbourg", 48.573, 7.752], ["Bordeaux", 44.838, -0.579], ["Lille", 50.629, 3.057], ["Rennes", 48.117, -1.678], ["Reims", 49.258, 4.032], ["Toulon", 43.124, 5.928], ["Saint-Étienne", 45.44, 4.387], ["Le Havre", 49.494, 0.108], ["Grenoble", 45.188, 5.724], ["Dijon", 47.322, 5.041], ["Angers", 47.478, -0.563], ["Nîmes", 43.837, 4.36], ["Villeurbanne", 45.772, 4.89], ["Clermont-Ferrand", 45.778, 3.087], ["Le Mans", 48.006, 0.199], ["Aix-en-Provence", 43.529, 5.447], ["Brest", 48.39, -4.486], ["Tours", 47.394, 0.685], ["Amiens", 49.894, 2.296], ["Limoges", 45.834, 1.261], ["Perpignan", 42.699, 2.895], ["Metz", 49.119, 6.176], ["Besançon", 47.238, 6.024], ["Orléans", 47.903, 1.909], ["Rouen", 49.443, 1.099], ["Mulhouse", 47.75, 7.336], ["Caen", 49.183, -0.371], ["Nancy", 48.692, 6.184], ["Avignon", 43.949, 4.806], ["Poitiers", 46.58, 0.34], ["Pau", 43.295, -0.371], ["La Rochelle", 46.16, -1.151], ["Bayonne", 43.493, -1.475], ["Ajaccio", 41.919, 8.739], ["Bastia", 42.697, 9.451], ["Saint-Denis (Réunion)", -20.882, 55.45], ["Fort-de-France", 14.616, -61.059], ["Pointe-à-Pitre", 16.241, -61.533], ["Cayenne", 4.922, -52.313]]
_JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def nearest_city(lat, lon, maxkm=30):
    best = None
    for n, la, lo in CITIES_SRV:
        d = math.hypot((lat - la) * 111.0, (lon - lo) * 111.0 * math.cos(math.radians(lat)))
        if best is None or d < best[0]:
            best = (d, n)
    return best[1] if best and best[0] <= maxkm else None


def ai_when_where(r):
    """Where and when the person says it was filmed (their own declaration, not something visible). City level only: no coordinates."""
    out = []
    try:
        ts = r["event_ts"]
        if ts:
            from zoneinfo import ZoneInfo
            from datetime import datetime
            dt = datetime.fromtimestamp(ts, ZoneInfo("Europe/Paris"))
            out.append(f"Date et heure déclarées : {_JOURS[dt.weekday()]} {dt.day} {_MOIS[dt.month - 1]} {dt.year}, {dt.hour} h {dt.minute:02d} (heure de Paris)" + (" ; heure approximative" if r["approx"] else ""))
    except Exception:
        pass
    place = (r["place"] or "").strip()
    city_ = nearest_city(r["lat"], r["lon"]) if r["lat"] is not None and r["lon"] is not None else None
    if place or city_:
        out.append("Lieu déclaré : " + ", ".join(x for x in (place, city_) if x))
    return " ; ".join(out)


def ai_seed(r):
    """A plain starting sentence from what the person declared (no AI): used when the image AI is down."""
    try:
        from zoneinfo import ZoneInfo
        from datetime import datetime
        when = ""
        if r["event_ts"]:
            dt = datetime.fromtimestamp(r["event_ts"], ZoneInfo("Europe/Paris"))
            when = f"Le {_JOURS[dt.weekday()]} {dt.day} {_MOIS[dt.month - 1]} {dt.year}" + ("" if r["approx"] else f" vers {dt.hour} h {dt.minute:02d}")
        place = (r["place"] or "").strip()
        city_ = nearest_city(r["lat"], r["lon"]) if r["lat"] is not None and r["lon"] is not None else None
        where = ", ".join(x for x in (city_, place) if x)
        if when and where:
            return f"{when}, à {where} : "
        if when:
            return f"{when} : "
        if where:
            return f"À {where} : "
    except Exception:
        pass
    return ""


def report_fingerprint(r, text_override=None):
    """Hash ALL publishable report metadata so any edit (not just text) invalidates a prior AI verdict."""
    payload = json.dumps({
        "text": (text_override if text_override is not None else (r["text"] or "")).strip(),
        "place": (r["place"] or "").strip(),
        "involved": r["involved"] or "",
        "tags": r["tags"] or "",
        "injured": r["injured"] or "",
        "role": r["role"] or "",
        "violence": r["violence"],
        "lat": round(r["lat"], 3) if r["lat"] is not None else None,
        "lon": round(r["lon"], 3) if r["lon"] is not None else None,
        "event_ts": int(r["event_ts"]) if r["event_ts"] is not None else None,
    }, sort_keys=True)
    return sha(payload)


def review_report(rid):
    """Runs the vision check and stores {ai_json, ai_verdict, ai_text}. Verdict 'indisponible' when the AI can't answer."""
    import ai
    with db() as c:
        r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
    if not r or r["status"] not in ("processing", "review", "moderation"):
        return None
    text = r["text"] or ""
    try:
        if VISION_FAKE:
            a = {"scene": "Test", "forces_visibles": "oui", "correspond_au_texte": "oui", "visage_reconnaissable": "non",
                 "info_perso_lisible": "non", "description": "Description proposée (test).", "tags": ["interpellation"],
                 "pertinent": "non" if "HORSSUJET" in text else "oui", "interet": "Sans rapport avec le sujet (test)." if "HORSSUJET" in text else "Scène utile (test).",
                 "avis": "a_revoir" if ("AREVOIR" in text or "HORSSUJET" in text) else "ok",
                 "raisons": ["test"] if "AREVOIR" in text else ["Sans rapport avec le sujet (test)."] if "HORSSUJET" in text else []}
        else:
            ctx = (f"Type : {'avec violences' if r['violence'] != 0 else 'vidéo normale (pas de violence annoncée)'} ; "
                   f"Impliqués : {r['involved']} ; tags : {r['tags']} ; blessé : {r['injured']} ; rôle : {r['role']} ; " + ai_when_where(r))
            a = ai.verify(frames(rid, r["media_kind"]), text, ctx)
            a["normal"] = r["violence"] == 0
        v = ai.verdict(a)
    except Exception as e:
        print(f"[ai review] report {rid}: {e}", flush=True)
        a, v = None, "indisponible"
    with db() as c:
        c.execute("UPDATE reports SET ai_json=?, ai_verdict=?, ai_text=? WHERE id=?",
                  (json.dumps(a) if a else None, v, report_fingerprint(r), rid))
    return v


def friend_ids(c, uid):
    return [x[0] for x in c.execute("SELECT CASE WHEN a=? THEN b ELSE a END FROM friends WHERE (a=? OR b=?) AND status='ok'", (uid, uid, uid))]


def friend_name(u):
    return (u["pseudo"] if u and u["pseudo"] else None) or f"Ami·e n°{u['id']}"


def tell_friends(c, uid, text, report_id=None):
    u = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    for f in friend_ids(c, uid):
        notify(c, f, "ami", text.format(name=friend_name(u)), report_id=report_id)


def comment_out(x, me, owner, mod):
    """A comment as the viewer sees it. The name is shown only if its writer chose to show their pseudo."""
    uid = me["id"] if me else None
    return {"id": x["id"], "body": x["body"], "created": x["created"], "name": (x["pseudo"] or "Témoin") if x["avatar_public"] else "Anonyme",
            "author": x["user_id"] == owner, "mine": uid is not None and x["user_id"] == uid, "hidden": bool(x["hidden"]),
            "can_delete": mod or (uid is not None and uid in (x["user_id"], owner))}


def do_publish(c, r):
    c.execute("UPDATE reports SET status='published', published=? WHERE id=?", (time.time(), r["id"]))
    if r["lat"] is not None and r["lon"] is not None and r["event_ts"] is not None:
        assign_group(c, r["id"], r["lat"], r["lon"], r["event_ts"])
    # Preserve anonymity: only notify friends about a published report if the author chose to show their public identity
    u = c.execute("SELECT avatar_public FROM users WHERE id=?", (r["user_id"],)).fetchone()
    if u and u["avatar_public"]:
        tell_friends(c, r["user_id"], "{name} a publié une vidéo", report_id=r["id"])
    if r["orig_until_publish"] and not r["live_cid"]:   # imported video kept only until publication: back to the old rule
        for f in list(ORIG.glob(f"{r['id']}.*")) + [PTHUMB / f"{r['id']}.jpg"]:
            f.unlink(missing_ok=True)
        c.execute("UPDATE reports SET keep_original=0, orig_until_publish=0 WHERE id=?", (r["id"],))
    hit = {}
    for f in c.execute("SELECT * FROM follows WHERE user_id!=?", (r["user_id"],)).fetchall():
        if r["lat"] is not None and f["user_id"] not in hit and haversine(f["lat"], f["lon"], r["lat"], r["lon"]) <= f["radius_km"] * 1000:
            hit[f["user_id"]] = f["label"]
    for uid, label in hit.items():
        notify(c, uid, "zone", f"Nouvelle vidéo près de {label}", report_id=r["id"])


# ---------- live ----------
# ---------- blur at publication (data/settings.json {"blur_on_publish": true}) ----------
def settings():
    try:
        return json.loads((DATA / "settings.json").read_text())
    except (OSError, ValueError):
        return {}


PLAY_V = {"h264", "vp8", "vp9", "av1"}
PLAY_I = {"mjpeg": "jpg", "png": "png", "webp": "webp"}


def browser_copy_ext(fp):
    """Extension to keep the original under, if a phone browser can play it as is; None otherwise (HEVC, HEIC, disallowed demuxer...)."""
    import blur
    try:
        kind, info = blur.kind_of(str(fp))
    except Exception:
        return None
    vs = [x for x in info.get("streams", []) if x.get("codec_type") == "video"]
    if not vs:
        return None
    codec, fmt = vs[0].get("codec_name", ""), info.get("format", {}).get("format_name", "")
    if kind == "image" and codec in PLAY_I:
        return PLAY_I[codec]
    if kind == "video" and codec in PLAY_V:
        return "webm" if "webm" in fmt or "matroska" in fmt else "mp4" if "mp4" in fmt or "mov" in fmt else None
    return None


def private_thumb(rid, src):
    """Small preview of the UNBLURRED original, for the owner's list only. Photos and very short clips have no frame
    at 0.5 s (ffmpeg then writes nothing without failing): fall back to the first frame."""
    import subprocess, blur
    ap = os.path.abspath(str(src))
    try:
        blur.check_magic(ap)
    except Exception:
        return
    out = PTHUMB / f"{rid}.jpg"
    for seek in (["-ss", "0.5"], []):
        try:
            subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file",
                 *seek, "-i", ap, "-frames:v", "1", "-vf", "scale=480:-2", "-map_metadata", "-1", str(out)],
                capture_output=True, timeout=60,
            )
        except Exception:
            pass
        if out.exists() and out.stat().st_size > 0:
            return


def blurred_ready(rid):
    """A blurred copy exists and was made after the original (so it is the version the owner checks and publishes)."""
    m = [f for f in MEDIA.glob(f"{rid}.*") if f.suffix in (".mp4", ".jpg") and not f.name.endswith(".thumb.jpg")]
    if not m:
        return False
    o = [f for f in ORIG.glob(f"{rid}.*") if f.is_file()]
    return not o or m[0].stat().st_mtime >= o[0].stat().st_mtime


def keep_for_later(rid):
    """Upload finished with blur-at-publication on: keep the original privately, no engine work now.
    Returns False when the file can't be shown in a browser as is (then it is blurred right away, as before)."""
    src = UP / f"{rid}.orig"
    ext = browser_copy_ext(src)
    if not ext:
        return False
    dst = ORIG / f"{rid}.{ext}"
    import shutil
    shutil.move(str(src), str(dst))   # originals/ may live on another volume: shutil.move works across filesystems
    private_thumb(rid, dst)
    kind = "image" if ext in ("jpg", "png", "webp") else "video"
    with db() as c:
        c.execute("UPDATE reports SET status='review', keep_original=1, orig_until_publish=1, media_kind=?, src_dur=? WHERE id=?",
                  (kind, probe_duration(dst) if kind == "video" else None, rid))
    return True


def live_finish(rid, auto=False):
    """Assembles the received chunks (contiguous from 0), keeps a private original, queues censoring."""
    if not claim(f"livefin:{rid}"):
        return None
    try:
        import shutil
        d = LIVE / str(rid)
        parts = sorted(d.glob("*.bin")) if d.exists() else []
        seqs = [int(x.stem) for x in parts]
        n = 0
        while n in seqs:
            n += 1
        with db() as c:
            r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
            if not r or r["status"] != "live":
                return None
            if n == 0:
                c.execute("UPDATE reports SET status='failed', fail_reason='Aucune image reçue' WHERE id=?", (rid,))
                shutil.rmtree(d, ignore_errors=True)
                return 0
            ext = "mp4" if "mp4" in (r["live_mime"] or "") else "webm"
            orig = ORIG / f"{rid}.{ext}"
            with open(orig, "wb") as out:
                for i in range(n):
                    out.write((d / f"{i:06d}.bin").read_bytes())
            later = bool(settings().get("blur_on_publish"))
            if later:
                c.execute("UPDATE reports SET status='review', media_kind='video' WHERE id=?", (rid,))
            else:
                prepare_from_original(rid, orig)
                c.execute("UPDATE reports SET status='processing' WHERE id=?", (rid,))
            if auto:
                notify(c, r["user_id"], "live", "Votre live s'est arrêté : la vidéo reçue est sauvegardée", report_id=rid)
        shutil.rmtree(d, ignore_errors=True)
        if later:
            private_thumb(rid, orig)
        else:
            enqueue(rid)
        return n
    finally:
        release(f"livefin:{rid}")


def prepare_from_original(rid, orig):
    """MediaRecorder files have no duration/index: remux (no re-encode) so the censoring engine can read them.
    The kept original stays byte-for-byte what the phone sent."""
    import shutil, subprocess, blur
    ap = os.path.abspath(str(orig))
    tmp = UP / f"{rid}.fix{orig.suffix}"
    try:
        blur.check_magic(ap)
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file",
             "-fflags", "+genpts", "-i", ap, "-c", "copy", str(tmp)],
            check=True, capture_output=True, timeout=600,
        )
        tmp.rename(UP / f"{rid}.orig")
    except Exception:
        tmp.unlink(missing_ok=True)
        shutil.copyfile(orig, UP / f"{rid}.orig")


def sanitize_avatar_jpeg(raw):
    """Validate and re-encode an avatar JPEG server-side to strip all EXIF/GPS/camera metadata and cap size."""
    import subprocess
    if len(raw) > 120_000 or raw[:3] != b"\xff\xd8\xff":
        return None
    try:
        p = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "pipe", "-f", "mjpeg", "-i", "pipe:0",
             "-frames:v", "1", "-vf", "scale='min(256,iw)':'min(256,ih)':force_original_aspect_ratio=decrease",
             "-map_metadata", "-1", "-q:v", "4", "-f", "image2", "pipe:1"],
            input=raw, capture_output=True, timeout=15, check=True,
        )
        out = p.stdout
        if out and out[:3] == b"\xff\xd8\xff" and len(out) <= 120_000:
            return out
    except Exception:
        pass
    return None


def live_sweeper():
    while True:
        time.sleep(30)
        try:
            now = time.time()
            with db() as c:
                rows = c.execute("SELECT id FROM reports WHERE status='live' AND live_last < ?", (now - LIVE_IDLE,)).fetchall()
                # Periodic privacy & hygiene cleanup: expired sessions, replay cache, link tokens, and old daily views
                c.execute("DELETE FROM sessions WHERE expires < ?", (now,))
                c.execute("DELETE FROM tg_replay WHERE expires < ?", (now,))
                c.execute("DELETE FROM tg_links WHERE created < ?", (now - 900,))
                c.execute("DELETE FROM views WHERE day < ?", (int(now // 86400) - 2,))
            for r in rows:
                print(f"[live] auto-finish {r['id']}: {live_finish(r['id'], auto=True)} chunks", flush=True)
        except Exception:
            traceback.print_exc()


def check_fields(d, partial=False):
    """Validates report fields. Returns a dict of columns to set (only the given ones when partial)."""
    out = {}
    if not partial or "lat" in d or "lon" in d:
        lat, lon = float(d["lat"]), float(d["lon"])
        if not (math.isfinite(lat) and math.isfinite(lon) and -22 <= lat <= 52 and -180 <= lon <= 180):  # France + DOM-TOM
            raise ValueError("coords")
        out.update(lat=lat, lon=lon)
    if not partial or "event_ts" in d:
        ts = float(d["event_ts"])
        if not math.isfinite(ts) or ts > time.time() + 300 or ts < time.time() - 2 * 365 * 86400:
            raise PermissionError("Date invalide.")
        out["event_ts"] = ts
    if not partial or "text" in d:
        text = str(d.get("text", "")).strip()[:800]
        if 0 < len(text) < 10:
            raise PermissionError("Décrivez ce que vous avez vu (10 caractères minimum), ou laissez vide pour l'instant.")
        if PII.search(text):
            raise PermissionError("Retirez numéros de téléphone, emails, plaques et liens.")
        out["text"] = text
    if not partial or "place" in d:
        place = str(d.get("place", "")).strip()[:80]
        if PII.search(place):
            raise PermissionError("Retirez numéros de téléphone, emails, plaques et liens.")
        out["place"] = place
    for k, allowed, dflt in (("involved", INVOLVED, "inconnu"), ("injured", INJ, "inconnu"), ("role", ROLES, "temoin")):
        if not partial or k in d:
            v = d.get(k, dflt)
            if v not in allowed:
                raise ValueError("enum")
            out[k] = v
    if not partial or "tags" in d:
        out["tags"] = ",".join(t for t in d.get("tags", []) if t in TAGS)
    if not partial or "approx" in d:
        out["approx"] = 1 if d.get("approx") else 0
    if not partial or "violence" in d:   # the app always asks; an old client that doesn't send it gets "with violence"
        out["violence"] = 0 if d.get("violence") is False or d.get("violence") == 0 else 1
    return out


# ---------- serialization ----------
def pub(c, r, viewer):
    sim = 0
    limit = time.time() - DELAY_HOURS * 3600
    if r["group_id"]:
        sim = c.execute("SELECT COUNT(*) FROM reports WHERE group_id=? AND id!=? AND status='published' AND hidden=0 AND published<=?",
                        (r["group_id"], r["id"], limit)).fetchone()[0]
    mine = bool(viewer and viewer["id"] == r["user_id"])
    d = {"id": r["id"], "event_ts": r["event_ts"], "approx": bool(r["approx"]),
         "lat": round(r["lat"], 3) if r["lat"] is not None else None, "lon": round(r["lon"], 3) if r["lon"] is not None else None, "place": r["place"],
         "involved": r["involved"], "tags": [t for t in (r["tags"] or "").split(",") if t],
         "injured": r["injured"], "role": r["role"], "text": r["text"], "kind": r["media_kind"],
         "duration": r["duration"], "published": r["published"],
         "views": r["views"] or 0, "likes": r["likes"] or 0,
         "comments": c.execute("SELECT COUNT(*) FROM comments WHERE report_id=? AND hidden=0", (r["id"],)).fetchone()[0],
         "liked": bool(viewer and c.execute("SELECT 1 FROM likes WHERE report_id=? AND user_id=?", (r["id"], viewer["id"])).fetchone()),
         "similar": sim, "group_id": r["group_id"], "mine": mine, "violence": None if r["violence"] is None else r["violence"] != 0}
    if r["status"] == "published":   # author shown only if they chose to (photo + pseudo); otherwise anonymous
        u = c.execute("SELECT avatar_public, pseudo FROM users WHERE id=?", (r["user_id"],)).fetchone()
        shown = bool(u and u["avatar_public"])
        d["author"] = (u["pseudo"] or "Témoin") if shown else None
        d["avatar"] = shown and (AVATARS / f"{r['user_id']}.jpg").exists()
    if mine:
        d["status"], d["fail_reason"] = r["status"], r["fail_reason"]
        d["ai"] = json.loads(r["ai_json"]) if r["ai_json"] else None
        d["ai_verdict"], d["ai_stale"] = r["ai_verdict"], bool(r["ai_verdict"]) and r["ai_text"] != report_fingerprint(r)
        d["original"] = bool(r["keep_original"]) and any(f.is_file() for f in ORIG.glob(f"{r['id']}.*"))
        d["blurred"] = blurred_ready(r["id"]) if r["status"] in ("review", "moderation", "published", "rejected") else False
        d["pthumb"] = (PTHUMB / f"{r['id']}.jpg").exists()
        d["live"] = bool(r["live_cid"])
        d["mod_note"] = r["mod_note"]
        d["offtopic"], d["appeal"] = bool(r["offtopic"]), bool(r["appeal"])
        d["shares"] = c.execute("SELECT COUNT(*) FROM shares WHERE report_id=? AND revoked=0 AND (expires IS NULL OR expires>?)", (r["id"], time.time())).fetchone()[0]
        d["exact"] = [r["lat"], r["lon"]]
        if r["status"] == "processing":
            left, ahead = eta(c, r)
            d["eta"], d["queue_ahead"], d["src_dur"] = round(left), ahead, r["src_dur"]
            d["eta_total"] = round(time.time() - (r["queued_at"] or time.time()) + left)
    return d


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def setup(self):
        super().setup()
        try:
            self.request.settimeout(30)
        except Exception:
            pass

    def log_message(self, *a):
        pass

    # --- plumbing
    def _cookie_get(self, name):
        m = re.search(rf"(?:^|;\s*){re.escape(name)}=([\w.-]+)", self.headers.get("Cookie", ""))
        return m.group(1) if m else ""

    def _cookie_flags(self, max_age, http_only=True):
        s = "; HttpOnly" if http_only else ""
        sec = "; Secure" if PUBLIC.startswith("https") else ""
        return f"{s}; SameSite=Lax; Path=/; Max-Age={int(max_age)}{sec}"

    def _csp(self, profile, nonce=None):
        n = f" 'nonce-{nonce}'" if nonce else ""
        if profile == "app":
            return (f"default-src 'self'; script-src 'self'{n} https://telegram.org; "
                    "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://tile.openstreetmap.org; "
                    "media-src 'self' blob:; font-src 'self'; connect-src 'self'; worker-src 'self'; "
                    "frame-ancestors 'self' https://web.telegram.org https://*.telegram.org; base-uri 'self'; object-src 'none'")
        if profile == "login":
            return (f"default-src 'self'; script-src 'self'{n}; style-src 'self' 'unsafe-inline'; "
                    "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
                    "frame-ancestors 'none'; base-uri 'self'; object-src 'none'")
        if profile == "admin":
            return (f"default-src 'self'; script-src 'self'{n}; style-src 'self' 'unsafe-inline'; "
                    "img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self'; connect-src 'self'; "
                    "frame-ancestors 'none'; base-uri 'self'; object-src 'none'")
        if profile == "share":
            return (f"default-src 'self'; script-src 'self'{n}; style-src 'self' 'unsafe-inline'; "
                    "img-src 'self'; media-src 'self'; connect-src 'self'; "
                    "frame-ancestors 'none'; base-uri 'self'; object-src 'none'")
        return "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"

    def send_html(self, code, raw_bytes, profile="app", extra=None):
        nonce = secrets.token_urlsafe(16)
        body = raw_bytes.replace(b"__CSP_NONCE__", nonce.encode())
        hdrs = [("Content-Security-Policy", self._csp(profile, nonce))]
        if profile != "app":
            hdrs.append(("X-Frame-Options", "DENY"))
        if extra:
            hdrs.extend(extra)
        return self.send(code, body, "text/html; charset=utf-8", extra=hdrs)

    def send(self, code, obj, ctype="application/json", extra=None):
        body = obj if isinstance(obj, bytes) else json.dumps(obj, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(self), microphone=(self), geolocation=(self), payment=(), usb=()")
        has_csp = any(k.lower() == "content-security-policy" for k, _ in (extra or []))
        if not has_csp:
            if ctype.startswith("image/svg+xml"):
                self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
            elif ctype == "application/json":
                self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def json(self):
        ct = self.headers.get("Content-Type", "")
        if not ct.startswith("application/json"):
            raise ValueError("content-type")
        n = int(self.headers.get("Content-Length") or 0)
        # a profile photo travels as base64 in JSON (up to ~120 KB of JPEG): only that route gets a bigger limit
        limit = 200_000 if urlparse(self.path).path in ("/api/account/profile", "/api/account/avatar") else 20000
        if n < 0 or n > limit:
            raise ValueError("size")
        return json.loads(self.rfile.read(n) or b"{}")

    def origin_ok(self):
        o = self.headers.get("Origin")
        if o:
            return urlparse(o).netloc == self.headers.get("Host")
        sfs = (self.headers.get("Sec-Fetch-Site") or "").lower()
        return sfs not in ("cross-site",)

    def ip(self):
        peer = self.client_address[0]
        if peer in TRUSTED_PROXIES:
            return self.headers.get("X-Real-IP") or peer
        if peer == "127.0.0.1":   # cloudflared (Cloudflare Tunnel) runs on this box and sets the visitor address itself
            return self.headers.get("CF-Connecting-IP") or peer
        return peer

    def user(self):
        tok = self._cookie_get("wb_session")
        if not tok:
            return None
        with db() as c:
            return c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>?",
                             (sha(tok), time.time())).fetchone()

    def start_session(self, uid):
        tok = secrets.token_urlsafe(32)
        with db() as c:
            c.execute("INSERT INTO sessions VALUES(?,?,?)", (sha(tok), uid, time.time() + SESSION_DAYS * 86400))
        return [("Set-Cookie", f"wb_session={tok}" + self._cookie_flags(SESSION_DAYS * 86400))]

    def finish_link(self, cookies):
        """Sign-in by fetch() can lose its cookie on iPhone (Safari / in-app browsers): hand the same cookie again on a real page navigation.
        Bound to an HttpOnly wb_fin cookie set on the POST response to prevent Login CSRF."""
        now = time.time()
        k = secrets.token_urlsafe(18)
        with _finish_lock:
            for old_k in [ok for ok, v in FINISH.items() if v[1] < now]:
                FINISH.pop(old_k, None)
            if len(FINISH) >= 2000:
                FINISH.pop(next(iter(FINISH)), None)
            FINISH[k] = (cookies, now + 120)
        bind_cookie = ("Set-Cookie", f"wb_fin={k}" + self._cookie_flags(120))
        return "/auth/finish?k=" + k, bind_cookie

    def redirect(self, loc, extra=()):
        self.send_response(302)
        for k, v in (extra or ()):
            self.send_header(k, v)
        self.send_header("Location", loc)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def ban_gate(self, me):
        """Returns a ban dict if this account or device is banned. Also remembers which devices an account uses."""
        dev = device_hash(self.headers)
        now = time.time()
        with db() as c:
            if me and dev:
                need_write = False
                with _dev_lock:
                    if len(_dev_seen) > 10000:
                        for dk in [k for k, t in _dev_seen.items() if now - t > 3600]:
                            _dev_seen.pop(dk, None)
                    if _dev_seen.get((me["id"], dev), 0) < now - 600:
                        _dev_seen[(me["id"], dev)] = now
                        need_write = True
                if need_write:
                    c.execute("INSERT OR REPLACE INTO devices VALUES(?,?,?)", (me["id"], dev, now))
            return active_ban(c, me, dev)

    def _provided_admin_token(self, q):
        hdr = (self.headers.get("X-Admin-Token") or "").strip()
        if hdr:
            return hdr
        auth = (self.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        if ALLOW_QUERY_ADMIN_TOKEN:
            return (q.get("t") or [""])[0]
        return ""

    def admin_ok(self, q):
        tok = self._provided_admin_token(q)
        if tok:
            if is_limited(self.ip(), "admin-tok-fail", 10, 900):
                return False
            if ADMIN_TOKEN and secrets.compare_digest(tok, ADMIN_TOKEN):
                return True
            limited(self.ip(), "admin-tok-fail", 10, 900)
            return False
        return is_admin(self.user())

    # --- GET
    def gate_open(self, p, q):
        """True when a visitor with no session may still have this path."""
        if p == "/robots.txt" or (SHARE_OPEN and SHARE_PATH.fullmatch(p)) or (DEV and p.startswith("/dev/")) or dl_valid(p, q) or p in ("/login", "/admin.html", "/auth/telegram-web", "/auth/finish", "/fonts/barlow-condensed-600.woff2", "/fonts/barlow-condensed-700.woff2", "/icons/favicon.svg", "/style.css"):
            return True
        return self.admin_ok(q)

    def gate_refuse(self, p):
        hdr = [("WWW-Authenticate", 'Telegram realm="Temoin"'), ("X-Robots-Tag", "noindex, nofollow")]
        if p in ("/", "/index.html"):
            return self.send_html(401, GATE_STUB, profile="app", extra=hdr)
        return self.send(401, {"error": "Telegram requis."}, extra=hdr)

    def via_http(self):
        """Request came through Cloudflare over plain http: the Secure session cookie would be dropped, so sign-in loops."""
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            return False
        v = (self.headers.get("CF-Visitor", "") + " " + self.headers.get("X-Forwarded-Proto", "")).lower()
        return '"http"' in v or v.strip() == "http"

    def to_https(self):
        # Always redirect to the configured PUBLIC host (never trust the client Host header)
        target_host = urlparse(PUBLIC).netloc or "temoin.eu"
        safe_path = self.path if self.path.startswith("/") and not self.path.startswith("//") else "/"
        self.send_response(308)
        self.send_header("Location", f"https://{target_host}{safe_path}")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def end_headers(self):
        if PUBLIC.startswith("https") and not self.via_http():
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        super().end_headers()

    def ref_new(self, uid, c):
        """A new account opened from someone's /r/<code> link: count it for them (only once, never for oneself)."""
        try:
            m = re.search(r"(?:^|;\s*)wb_ref=([0-9A-F]{8})", self.headers.get("Cookie") or "")
            if not m:
                return
            code = m.group(1)
            r = c.execute("SELECT id FROM users WHERE ref_code=?", (code,)).fetchone()
            if not r:
                # Backwards compatibility for previously printed /r/ links before ref_code separation
                r = c.execute("SELECT id FROM users WHERE ref_code IS NULL AND friend_code=?", (code,)).fetchone()
            if r and r["id"] != uid:
                c.execute("UPDATE users SET invited_by=? WHERE id=? AND invited_by IS NULL", (r["id"], uid))
        except Exception:
            traceback.print_exc()

    def do_GET(self):
        if self.via_http():
            return self.to_https()
        u = urlparse(self.path)
        q, p = parse_qs(u.query), u.path
        if re.fullmatch(r"/[rR]/[0-9A-Fa-f]{8}", p):
            return self.redirect("/", extra=[("Set-Cookie", f"wb_ref={p[3:].upper()}" + self._cookie_flags(2592000, http_only=True))])
        if not self.user() and not self.gate_open(p, q):
            return self.gate_refuse(p)
        if p == "/login":
            if self.user():
                return self.redirect("/")
            nonce = secrets.token_urlsafe(16)
            st_cookie = ("Set-Cookie", f"wb_oauth_state={nonce}.{oauth_state_token(nonce)}" + self._cookie_flags(600))
            return self.send_html(200, login_page(), profile="login", extra=[("X-Robots-Tag", "noindex, nofollow"), st_cookie])
        if p == "/auth/finish":   # one-time link right after a web sign-in, bound to HttpOnly wb_fin cookie
            k = (q.get("k") or [""])[0]
            fin_ck = self._cookie_get("wb_fin")
            clear_fin = ("Set-Cookie", "wb_fin=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax")
            if not k or not fin_ck or not hmac.compare_digest(k, fin_ck):
                return self.redirect("/login" if not self.user() else "/", extra=[clear_fin])
            with _finish_lock:
                ent = FINISH.pop(k, None)
            if not ent or ent[1] < time.time():
                return self.redirect("/login" if not self.user() else "/", extra=[clear_fin])
            return self.redirect("/", extra=list(ent[0]) + [clear_fin])
        if p == "/auth/telegram-web":   # Telegram Login Widget landing (CSRF state + anti-replay + no silent overwrite)
            if self.user():
                return self.redirect("/")
            if limited(self.ip(), "tg-login", 20, 600):
                return self.send(429, {"error": "Trop d'essais."})
            st_raw = self._cookie_get("wb_oauth_state")
            clear_st = ("Set-Cookie", "wb_oauth_state=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax")
            parts = st_raw.split(".", 1)
            if len(parts) != 2 or not hmac.compare_digest(parts[1], oauth_state_token(parts[0])):
                return self.redirect("/login?e=1", extra=[clear_st])
            tid, rhash = tg_widget_id(q)
            if tid is None:
                return self.redirect("/login?e=1", extra=[clear_st])
            with db() as c:
                now = time.time()
                c.execute("DELETE FROM tg_replay WHERE expires < ?", (now,))
                try:
                    c.execute("INSERT INTO tg_replay VALUES(?,?)", (rhash, now + TG_WEB_MAX_AGE + 60))
                except sqlite3.IntegrityError:
                    return self.redirect("/login?e=1", extra=[clear_st])
                u = find_user_by_raw_id(c, f"telegram:{tid}")
                if u and active_ban(c, u, None):
                    return self.redirect("/login?e=1", extra=[clear_st])
                uid = u["id"] if u else c.execute("INSERT INTO users(provider,provider_key,totp_ok,created) VALUES('telegram',?,1,?)",
                                                  (hmac_id(f"telegram:{tid}"), now)).lastrowid
                if not u:
                    self.ref_new(uid, c)
            return self.redirect("/", extra=self.start_session(uid) + [clear_st])
        me = self.user() if p.startswith(("/api", "/media", "/thumb", "/original", "/pthumb", "/favatar", "/ravatar")) else None
        if p == "/api/status":   # announcements + scheduled maintenance: the app keeps a copy for offline use
            with db() as c:
                return self.send(200, status_payload(c))
        if p.startswith(("/api", "/media", "/thumb", "/original", "/pthumb", "/ravatar")):
            b = self.ban_gate(me)
            if b:
                return self.send(403, {"error": "Accès suspendu.", "ban": b})
        # An account is required. Still open: status/me, sign-in routes, private share links (/s/), and moderators using admin auth.
        if not me and (p.startswith(("/api/", "/media/", "/thumb/", "/ravatar/")) and p not in ("/api/status", "/api/me")) and not self.admin_ok(q):
            return self.send(401, {"error": "Connexion requise."})
        if p == "/api/me":
            auth = {"telegram": bool(tg_token()), "bot": (secret_lines(".tg-bot-name") or [""])[0].lstrip("@")}
            if not me:
                return self.send(200, {"user": None, "auth": auth})
            with db() as c:
                un = c.execute("SELECT COUNT(*) FROM notifs WHERE user_id=? AND read=0", (me["id"],)).fetchone()[0]
            who = {"email": me["email"], "provider": me["provider"], "mfa": None if me["provider"] else (me["mfa"] or "totp"),
                   "has_password": me["pwhash"] is not None, "totp_enabled": bool(me["totp_secret"] and me["totp_ok"]),
                   "avatar_public": bool(me["avatar_public"]), "has_avatar": bool(me["avatar_public"]) and (AVATARS / f"{me['id']}.jpg").exists(),
                   "has_login": me["provider"] == "email" or bool(me["alt_key"] and me["pwhash"]), "pseudo": me["pseudo"], "onboarded": bool(me["onboarded"] or me["pseudo"])}
            with db() as c:   # personal invite link /r/<code> (separate from private friend_code)
                code = me["ref_code"]
                if not code:
                    for _ in range(5):
                        cand = secrets.token_hex(4).upper()
                        try:
                            c.execute("UPDATE users SET ref_code=? WHERE id=?", (cand, me["id"]))
                            code = cand
                            break
                        except sqlite3.IntegrityError:
                            continue
                who["ref"], who["invites"] = code, invites(c, me["id"])
                who["ref_step"], who["ref_max"] = REF_STEP, REF_MAX
            with db() as c:   # the first 200 accounts: "Témoin fondateur" on their profile
                rank = c.execute("SELECT COUNT(*) FROM users WHERE id<=?", (me["id"],)).fetchone()[0]
            if rank <= 200:
                who["founder"] = rank
            if is_admin(me):
                with db() as c:
                    who["admin"] = c.execute("SELECT COUNT(*) FROM reports WHERE status='moderation' OR (flags>0 AND status='published')").fetchone()[0]
            return self.send(200, {"user": who, "unread": un, "auth": auth, "storage": {"used": unpublished_bytes(me["id"]), "limit": STORAGE_LIMIT}})
        if p == "/api/reports":
            return self.search(q, me)
        if p == "/api/signals":   # quick pins reported from the camera screen: rounded (~100m) for privacy
            with db() as c:
                c.execute("DELETE FROM signals WHERE created<?", (time.time() - 7200,))
                rows = c.execute("SELECT id,user_id,kind,lat,lon,created FROM signals WHERE created>? ORDER BY id DESC LIMIT 300", (time.time() - SIGNAL_TTL,)).fetchall()
            out = []
            for r in rows:   # "confirmé" = how many different people reported the same thing within 300 m (names never sent)
                rlat, rlon = round(r["lat"], 3), round(r["lon"], 3)
                who = {x["user_id"] for x in rows if x["kind"] == r["kind"] and haversine(rlat, rlon, round(x["lat"], 3), round(x["lon"], 3)) <= 300}
                out.append({"id": r["id"], "kind": r["kind"], "lat": rlat, "lon": rlon, "created": r["created"], "n": len(who)})
            return self.send(200, {"signals": out, "ttl": SIGNAL_TTL, "now": time.time()})
        m = re.fullmatch(r"/api/reports/(\d+)/upload", p)
        if m:
            if not me:
                return self.send(401, {"error": "login"})
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT user_id,status,upload_total FROM reports WHERE id=?", (rid,)).fetchone()
            if not r or r["user_id"] != me["id"]:
                return self.send(404, {"error": "not found"})
            part = UP / f"{rid}.part"
            return self.send(200, {"offset": part.stat().st_size if part.exists() else 0, "total": r["upload_total"], "status": r["status"]})
        if p == "/api/alerts":
            if not me:
                return self.send(401, {"error": "login"})
            with db() as c:
                r = c.execute("SELECT kinds FROM tg_alerts WHERE user_id=?", (me["id"],)).fetchone()
            return self.send(200, {"linked": bool(r), "kinds": (r["kinds"] if r else "all"), "bot": (secret_lines(".tg-bot-name") or [""])[0].lstrip("@")})
        if p == "/api/follows":
            if not me:
                return self.send(401, {"error": "login"})
            with db() as c:
                rows = c.execute("SELECT id,label,lat,lon,radius_km FROM follows WHERE user_id=? ORDER BY created", (me["id"],)).fetchall()
            return self.send(200, {"follows": [dict(r) for r in rows]})
        if p == "/api/friends":
            if not me:
                return self.send(401, {"error": "login"})
            with db() as c:
                code = me["friend_code"]
                if not code:
                    for _ in range(5):
                        cand = secrets.token_hex(4).upper()
                        try:
                            c.execute("UPDATE users SET friend_code=? WHERE id=?", (cand, me["id"]))
                            code = cand
                            break
                        except sqlite3.IntegrityError:
                            continue
                out = []
                for f in c.execute("SELECT * FROM friends WHERE a=? OR b=?", (me["id"], me["id"])).fetchall():
                    other = f["b"] if f["a"] == me["id"] else f["a"]
                    u = c.execute("SELECT * FROM users WHERE id=?", (other,)).fetchone()
                    if not u:
                        continue
                    live = c.execute("SELECT COUNT(*) FROM reports WHERE user_id=? AND status='live' AND live_last>?", (other, time.time() - 120)).fetchone()[0] if f["status"] == "ok" else 0
                    out.append({"id": other, "name": friend_name(u), "status": f["status"], "incoming": f["status"] == "pending" and f["b"] == me["id"],
                                "live": bool(live), "avatar": bool(u["avatar_public"]) and (AVATARS / f"{other}.jpg").exists()})
            return self.send(200, {"code": code, "friends": out})
        if p == "/api/notifs":
            if not me:
                return self.send(401, {"error": "login"})
            with db() as c:
                rows = c.execute("SELECT id,kind,report_id,thread_id,text,created,read FROM notifs WHERE user_id=? "
                                 "ORDER BY created DESC LIMIT 80", (me["id"],)).fetchall()
            return self.send(200, {"notifs": [dict(r) for r in rows]})
        if p == "/api/threads":
            if not me:
                return self.send(401, {"error": "login"})
            with db() as c:
                rows = c.execute("SELECT * FROM threads WHERE author_id=? OR witness_id=? ORDER BY updated DESC", (me["id"], me["id"])).fetchall()
                out = [self.thread_summary(c, t, me) for t in rows]
            return self.send(200, {"threads": out})
        m = re.fullmatch(r"/api/threads/(\d+)", p)
        if m:
            if not me:
                return self.send(401, {"error": "login"})
            with db() as c:
                t = c.execute("SELECT * FROM threads WHERE id=?", (int(m.group(1)),)).fetchone()
                if not t or me["id"] not in (t["author_id"], t["witness_id"]):
                    return self.send(404, {"error": "not found"})
                c.execute("UPDATE messages SET read=1 WHERE thread_id=? AND sender_id!=?", (t["id"], me["id"]))
                c.execute("UPDATE notifs SET read=1 WHERE user_id=? AND thread_id=?", (me["id"], t["id"]))
                msgs = c.execute("SELECT id,sender_id,body,created FROM messages WHERE thread_id=? ORDER BY created", (t["id"],)).fetchall()
                d = self.thread_summary(c, t, me)
                d["messages"] = [{"id": x["id"], "mine": x["sender_id"] == me["id"], "body": x["body"], "created": x["created"]} for x in msgs]
            return self.send(200, d)
        if p == "/api/community":
            with db() as c:
                n = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            return self.send(200, {"n": int(n)})
        if p == "/api/mine":
            if not me:
                return self.send(401, {"error": "login"})
            with db() as c:
                rows = c.execute("SELECT * FROM reports WHERE user_id=? ORDER BY created DESC", (me["id"],)).fetchall()
                return self.send(200, {"reports": [pub(c, r, me) for r in rows]})
        if p == "/api/liked":
            if not me:
                return self.send(401, {"error": "login"})
            limit = time.time() - DELAY_HOURS * 3600
            with db() as c:
                rows = c.execute("SELECT r.* FROM likes l JOIN reports r ON r.id=l.report_id WHERE l.user_id=? AND r.status='published' "
                                 "AND r.hidden=0 AND r.published<=? ORDER BY l.created DESC", (me["id"], limit)).fetchall()
                return self.send(200, {"reports": [pub(c, r, me) for r in rows]})
        if p == "/api/stats":
            limit = time.time() - DELAY_HOURS * 3600
            with db() as c:
                w = time.time() - 7 * 86400
                n7 = c.execute("SELECT COUNT(*) FROM reports WHERE status='published' AND hidden=0 AND published<=? AND event_ts>?", (limit, w)).fetchone()[0]
                tot = c.execute("SELECT COUNT(*) FROM reports WHERE status='published' AND hidden=0 AND published<=?", (limit,)).fetchone()[0]
                grp = c.execute("SELECT COUNT(*) FROM (SELECT group_id FROM reports WHERE status='published' AND hidden=0 AND published<=? "
                                "GROUP BY group_id HAVING COUNT(*)>1)", (limit,)).fetchone()[0]
            return self.send(200, {"week": n7, "total": tot, "multi_groups": grp})
        m = re.fullmatch(r"/api/reports/(\d+)/author", p)
        if m:
            limit = time.time() - DELAY_HOURS * 3600
            with db() as c:
                r = c.execute("SELECT r.user_id, u.pseudo, u.avatar_public FROM reports r JOIN users u ON u.id=r.user_id "
                              "WHERE r.id=? AND r.status='published' AND r.hidden=0 AND r.published<=?", (int(m.group(1)), limit)).fetchone()
                if not r or not r["avatar_public"]:
                    return self.send(404, {"error": "Auteur·rice anonyme."})
                rows = c.execute("SELECT * FROM reports WHERE user_id=? AND status='published' AND hidden=0 AND published<=? ORDER BY event_ts DESC LIMIT 30",
                                 (r["user_id"], limit)).fetchall()
                return self.send(200, {"pseudo": r["pseudo"] or "Témoin", "avatar": (AVATARS / f"{r['user_id']}.jpg").exists(),
                                       "reports": [pub(c, x, me) for x in rows]})
        m = re.fullmatch(r"/api/reports/(\d+)/comments", p)
        if m:
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT user_id,status,hidden,published FROM reports WHERE id=?", (rid,)).fetchone()
                mine = bool(r and me and r["user_id"] == me["id"])
                mod = self.admin_ok(q)
                if not r or (not mine and not mod and not is_public_visible(r)):
                    return self.send(404, {"error": "not found"})
                rows = c.execute("SELECT m.*, u.pseudo, u.avatar_public FROM comments m JOIN users u ON u.id=m.user_id WHERE m.report_id=? "
                                 "ORDER BY m.created DESC LIMIT 200", (rid,)).fetchall()
                uid = me["id"] if me else None
                out = [comment_out(x, me, r["user_id"], mod) for x in reversed(rows) if mod or not x["hidden"] or (uid is not None and x["user_id"] == uid)]
            return self.send(200, {"comments": out})
        if p == "/api/admin/comments":
            if not self.admin_ok(q):
                return self.send(403, {"error": "forbidden"})
            with db() as c:
                rows = c.execute("SELECT m.*, u.pseudo, u.avatar_public, r.user_id AS owner, (SELECT COUNT(*) FROM comment_flags f WHERE f.comment_id=m.id) AS nflags "
                                 "FROM comments m JOIN users u ON u.id=m.user_id JOIN reports r ON r.id=m.report_id "
                                 "WHERE m.id IN (SELECT comment_id FROM comment_flags) ORDER BY m.created DESC LIMIT 100").fetchall()
                out = [dict(comment_out(x, me, x["owner"], True), report_id=x["report_id"], flags=x["nflags"]) for x in rows]
            return self.send(200, {"comments": out})
        m = re.fullmatch(r"/api/reports/(\d+)", p)
        if m:
            limit = time.time() - DELAY_HOURS * 3600
            with db() as c:
                r = c.execute("SELECT * FROM reports WHERE id=?", (int(m.group(1)),)).fetchone()
                mine = bool(r and me and me["id"] == r["user_id"])
                if not r or (not mine and not is_public_visible(r)):
                    return self.send(404, {"error": "not found"})
                if not mine and is_public_visible(r):
                    day = int(time.time() // 86400)
                    raw_viewer = f"u{me['id']}" if me else "a:" + self.ip() + ":" + self.headers.get("User-Agent", "")
                    viewer = hmac_id(f"view:{day}:{raw_viewer}")[:24]
                    cur = c.execute("INSERT OR IGNORE INTO views VALUES(?,?,?)", (r["id"], viewer, day))
                    if cur.rowcount:
                        c.execute("UPDATE reports SET views=views+1 WHERE id=?", (r["id"],))
                        r = c.execute("SELECT * FROM reports WHERE id=?", (r["id"],)).fetchone()
                d = pub(c, r, me)
                sims = c.execute("SELECT * FROM reports WHERE group_id=? AND id!=? AND status='published' AND hidden=0 AND published<=? "
                                 "ORDER BY event_ts", (r["group_id"], r["id"], limit)).fetchall()
                d["similar_reports"] = [pub(c, s, me) for s in sims]
                if me and mine:
                    d["witness_threads"] = c.execute("SELECT COUNT(*) FROM threads WHERE report_id=?", (r["id"],)).fetchone()[0]
                elif me:
                    t = c.execute("SELECT id FROM threads WHERE report_id=? AND witness_id=?", (r["id"], me["id"])).fetchone()
                    d["my_thread"] = t["id"] if t else None
            return self.send(200, d)
        m = re.fullmatch(r"/dl/(\d+)", p)
        if m:   # signed, short-lived link made by /api/reports/<id>/download
            f = dl_file(int(m.group(1)), (q.get("v") or [""])[0]) if dl_valid(p, q) else None
            if not f:
                return self.send(404, {"error": "not found"})
            return self.serve_file(f[0], f[1], private=True, name=f[2])
        m = re.fullmatch(r"/api/reports/(\d+)/download", p)
        if m:
            rid, v = int(m.group(1)), (q.get("v") or ["media"])[0]
            with db() as c:
                r = c.execute("SELECT user_id FROM reports WHERE id=?", (rid,)).fetchone()
            if not r or not me or me["id"] != r["user_id"] or v not in ("media", "orig"):
                return self.send(404, {"error": "not found"})
            f = dl_file(rid, v)
            if not f:
                return self.send(404, {"error": "Pas encore disponible."})
            exp = int(time.time()) + DL_TTL
            return self.send(200, {"url": f"{PUBLIC}/dl/{rid}?v={v}&e={exp}&k={dl_sig(rid, v, exp)}", "name": f[2]})
        m = re.fullmatch(r"/(media|thumb)/(\d+)", p)
        if m:
            return self.serve_media(m.group(1), int(m.group(2)), me)
        m = re.fullmatch(r"/original/(\d+)", p)
        if m:
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT user_id,keep_original FROM reports WHERE id=?", (rid,)).fetchone()
            fs = [f for f in ORIG.glob(f"{rid}.*") if f.is_file()]
            if not r or not me or me["id"] != r["user_id"] or not r["keep_original"] or not fs:
                return self.send(404, {"error": "not found"})
            ct = {".mp4": "video/mp4", ".webm": "video/webm", ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}.get(fs[0].suffix, "application/octet-stream")
            return self.serve_file(fs[0], ct, private=True)
        if p == "/api/account/myavatar":
            if not me:
                return self.send(401, {"error": "login"})
            fp = AVATARS / f"{me['id']}.jpg"
            if not me["avatar_public"] or not fp.is_file():
                return self.send(404, {"error": "not found"})
            return self.serve_file(fp, "image/jpeg", private=True)
        m = re.fullmatch(r"/favatar/(\d+)", p)
        if m:
            uid = int(m.group(1))
            with db() as c:
                ok = me and c.execute("SELECT 1 FROM friends WHERE status='ok' AND ((a=? AND b=?) OR (a=? AND b=?))", (me["id"], uid, uid, me["id"])).fetchone()
                u = c.execute("SELECT avatar_public FROM users WHERE id=?", (uid,)).fetchone()
            fp = AVATARS / f"{uid}.jpg"
            if not ok or not u or not u["avatar_public"] or not fp.is_file():
                return self.send(404, {"error": "not found"})
            return self.serve_file(fp, "image/jpeg", private=True)
        m = re.fullmatch(r"/ravatar/(\d+)", p)
        if m:
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT r.user_id, r.status, r.hidden, r.published, u.avatar_public FROM reports r JOIN users u ON u.id=r.user_id WHERE r.id=?", (rid,)).fetchone()
            fp = AVATARS / f"{r['user_id']}.jpg" if r else None
            if not r or not is_public_visible(r) or not r["avatar_public"] or not fp.is_file():
                return self.send(404, {"error": "not found"})
            return self.serve_file(fp, "image/jpeg")
        m = re.fullmatch(r"/pthumb/(\d+)", p)
        if m:   # preview of an UNBLURRED original: the owner only
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT user_id FROM reports WHERE id=?", (rid,)).fetchone()
            fp = PTHUMB / f"{rid}.jpg"
            if not r or not me or me["id"] != r["user_id"] or not fp.is_file():
                return self.send(404, {"error": "not found"})
            return self.serve_file(fp, "image/jpeg", private=True)
        m = re.fullmatch(r"/s/([\w-]{20,60})(/info|/video)?", p)
        if m:
            return self.share_get(m.group(1), m.group(2) or "")
        if p == "/dev/login" and DEV and self.client_address[0] == "127.0.0.1":
            with db() as c:
                u = c.execute("SELECT id FROM users WHERE email=?", ((q.get("email") or [""])[0],)).fetchone()
            if not u:
                return self.send(404, {"error": "no such user"})
            to = (q.get("to") or ["/"])[0]
            to = to if to.startswith("/") and not to.startswith("//") else "/"
            return self.redirect("/#" + to, extra=self.start_session(u["id"]))
        if p == "/api/admin/bans":
            if not self.admin_ok(q):
                return self.send(403, {"error": "forbidden"})
            with db() as c:
                rows = c.execute("SELECT * FROM bans WHERE lifted=0 AND (until IS NULL OR until>?) ORDER BY created DESC LIMIT 200", (time.time(),)).fetchall()
                return self.send(200, {"bans": [{"id": r["id"], "kind": r["kind"], "until": r["until"], "reason": r["reason"], "label": r["label"], "created": r["created"]} for r in rows]})
        if p == "/api/admin/overview":   # dashboard: counters, users, signals (standalone admin page)
            if not self.admin_ok(q):
                return self.send(403, {"error": "forbidden"})
            now = time.time()
            with db() as c:
                st = dict(c.execute("SELECT status, COUNT(*) FROM reports GROUP BY status").fetchall())
                one = lambda sql, *a: c.execute(sql, a).fetchone()[0]
                stats = {"users": one("SELECT COUNT(*) FROM users WHERE totp_ok=1"),
                         "users_week": one("SELECT COUNT(*) FROM users WHERE totp_ok=1 AND created>?", now - 7 * 86400),
                         "users_day": one("SELECT COUNT(*) FROM users WHERE totp_ok=1 AND created>?", now - 86400),
                         "videos": st, "appeals": one("SELECT COUNT(*) FROM reports WHERE appeal=1 AND status='moderation'"),
                         "flagged": one("SELECT COUNT(*) FROM reports WHERE flags>0 AND status='published'"),
                         "hidden": one("SELECT COUNT(*) FROM reports WHERE hidden=1"),
                         "comments": one("SELECT COUNT(*) FROM comments"),
                         "signals_live": one("SELECT COUNT(*) FROM signals WHERE created>?", now - SIGNAL_TTL),
                         "signals_day": one("SELECT COUNT(*) FROM signals WHERE created>?", now - 86400),
                         "bans": one("SELECT COUNT(*) FROM bans WHERE lifted=0 AND (until IS NULL OR until>?)", now),
                         "queue": one("SELECT COUNT(*) FROM reports WHERE status='moderation'")}
                bans = {}
                for b in c.execute("SELECT id,target,until FROM bans WHERE kind='user' AND lifted=0 AND (until IS NULL OR until>?)", (now,)):
                    bans[b["target"]] = {"id": b["id"], "until": b["until"]}
                users = []
                for u in c.execute("SELECT u.id,u.email,u.provider,u.provider_key,u.alt_key,u.pseudo,u.created,u.totp_ok,"
                                   "(SELECT MAX(expires) FROM sessions s WHERE s.user_id=u.id) AS lastexp,"
                                   "(SELECT COUNT(*) FROM reports r WHERE r.user_id=u.id) AS nall,"
                                   "(SELECT COUNT(*) FROM reports r WHERE r.user_id=u.id AND r.status IN ('moderation','published','rejected')) AS n,"
                                   "(SELECT COUNT(*) FROM reports r WHERE r.user_id=u.id AND r.status='rejected') AS nrej "
                                   "FROM users u WHERE u.totp_ok=1 ORDER BY u.id DESC LIMIT 500"):
                    kind = {"telegram": "Telegram", "email": "Email"}.get(u["provider"], "Compte")
                    if u["alt_key"]:
                        kind += " + " + ("email" if u["provider"] == "telegram" else "Telegram")
                    users.append({"id": u["id"], "label": u["email"] or kind, "total": u["nall"],
                                  "last": (u["lastexp"] - SESSION_DAYS * 86400) if u["lastexp"] else None,
                                  "provider": u["provider"], "pseudo": u["pseudo"], "created": u["created"], "reports": u["n"], "rejected": u["nrej"],
                                  "admin": is_admin(u), "ban": bans.get(str(u["id"]))})
                sig = [dict(r) for r in c.execute("SELECT id,user_id,kind,lat,lon,created FROM signals ORDER BY id DESC LIMIT 100")]
                return self.send(200, {"stats": stats, "users": users, "signals": sig, "ttl": SIGNAL_TTL, "now": now})
        if p == "/api/admin/list":
            if not self.admin_ok(q):
                return self.send(403, {"error": "forbidden"})
            with db() as c:
                # private dossiers ('review', lives, failed uploads) are never listed: moderators only see what was submitted for publication
                rows = c.execute("SELECT * FROM reports WHERE status IN ('moderation','published','rejected') "
                                 "ORDER BY status='moderation' DESC, flags DESC, created DESC LIMIT 300").fetchall()
                reasons, flaggers = {}, {}
                for f in c.execute("SELECT report_id, reason, user_id FROM flags"):
                    reasons.setdefault(f[0], []).append(f[1] or "autre")
                    flaggers.setdefault(f[0], []).append({"user_id": f[2], "reason": f[1] or "autre"})   # account number only, no email
                st = dict(c.execute("SELECT status, COUNT(*) FROM reports GROUP BY status").fetchall())
                stats = {"users": c.execute("SELECT COUNT(*) FROM users WHERE totp_ok=1").fetchone()[0],
                         "users_week": c.execute("SELECT COUNT(*) FROM users WHERE totp_ok=1 AND created>?", (time.time() - 7 * 86400,)).fetchone()[0],
                         "published": st.get("published", 0), "moderation": st.get("moderation", 0), "private": st.get("review", 0),
                         "flagged": c.execute("SELECT COUNT(*) FROM reports WHERE flags>0").fetchone()[0],
                         "hidden": c.execute("SELECT COUNT(*) FROM reports WHERE hidden=1").fetchone()[0]}
                return self.send(200, {"stats": stats, "reports": [dict(pub(c, r, None), status=r["status"], flags=r["flags"], hidden=r["hidden"],
                                                        flag_reasons=reasons.get(r["id"], []), flaggers=flaggers.get(r["id"], []), user_id=r["user_id"],
                                                        ai=json.loads(r["ai_json"]) if r["ai_json"] else None, ai_verdict=r["ai_verdict"], appeal=bool(r["appeal"])) for r in rows]})
        f = "index.html" if p == "/" else p.lstrip("/")
        fp = (STATIC / f).resolve()
        if STATIC.resolve() not in fp.parents or not fp.is_file():
            return self.send(404, {"error": "not found"})
        if fp.suffix == ".html":
            prof = "admin" if fp.name == "admin.html" else "share" if fp.name == "share.html" else "app"
            return self.send_html(200, fp.read_bytes(), profile=prof)
        ct = {".js": "text/javascript", ".css": "text/css", ".json": "application/json",
              ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".webp": "image/webp",
              ".woff2": "font/woff2"}.get(fp.suffix, "application/octet-stream")
        return self.send(200, fp.read_bytes(), ct)

    def admin_action(self, p, d):
        now = time.time()
        with db() as c:
            if p == "/api/admin/ban":
                # target: the author of a report (report_id) or a user id. kind "user" = the account, "device" = every device it used
                uid = int(d["user_id"]) if d.get("user_id") else None
                if d.get("report_id"):
                    r = c.execute("SELECT user_id FROM reports WHERE id=?", (int(d["report_id"]),)).fetchone()
                    uid = r and r["user_id"]
                u = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone() if uid else None
                if not u:
                    return self.send(404, {"error": "Compte introuvable."})
                if is_admin(u):
                    return self.send(400, {"error": "Impossible de bannir un compte modérateur."})
                hours = float(d.get("hours") or 0)
                if not math.isfinite(hours) or hours < 0:
                    raise ValueError("hours")
                until = now + hours * 3600 if hours > 0 else None
                reason = str(d.get("reason", "")).strip()[:200]
                label = u["email"] or f"Compte {(u['provider'] or '').capitalize()} n°{u['id']}"
                if d.get("kind") == "device":
                    devs = [r[0] for r in c.execute("SELECT device_hash FROM devices WHERE user_id=?", (uid,))]
                    if not devs:
                        return self.send(400, {"error": "Aucun appareil connu pour ce compte (il doit avoir ouvert l'appli à jour)."})
                    shared = [x for x in c.execute("SELECT u.* FROM devices d JOIN users u ON u.id=d.user_id WHERE d.device_hash IN (%s)"
                                                   % ",".join("?" * len(devs)), devs).fetchall() if is_admin(x)]
                    if shared:
                        return self.send(400, {"error": "Un de ces appareils sert aussi à un compte modérateur : suspendez plutôt le compte."})
                    for h in devs:
                        c.execute("INSERT INTO bans(kind,target,until,reason,label,created) VALUES('device',?,?,?,?,?)", (h, until, reason, f"Appareil de {label}", now))
                    return self.send(200, {"ok": True, "devices": len(devs)})
                c.execute("INSERT INTO bans(kind,target,until,reason,label,created) VALUES('user',?,?,?,?,?)", (str(uid), until, reason, label, now))
                # sessions are kept on purpose: the open app then gets 403+ban (ban screen) instead of 401 "connexion requise"
                return self.send(200, {"ok": True})
            if p == "/api/admin/signal-delete":
                c.execute("DELETE FROM signals WHERE id=?", (int(d["id"]),))
                return self.send(200, {"ok": True})
            if p == "/api/admin/unban":
                c.execute("UPDATE bans SET lifted=1 WHERE id=?", (int(d["id"]),))
                return self.send(200, {"ok": True})
            if p == "/api/admin/announce":
                if d.get("remove"):
                    c.execute("UPDATE announcements SET removed=1 WHERE id=?", (int(d["remove"]),))
                    return self.send(200, {"ok": True})
                title, body = str(d.get("title", "")).strip()[:80], str(d.get("body", "")).strip()[:600]
                if not title:
                    return self.send(400, {"error": "Titre requis."})
                lat = lon = None
                if d.get("lat") is not None and d.get("lon") is not None:   # optional place (e.g. a demonstration)
                    lat, lon = float(d["lat"]), float(d["lon"])
                    if not (math.isfinite(lat) and math.isfinite(lon) and -22 <= lat <= 52 and -180 <= lon <= 180):
                        return self.send(400, {"error": "Lieu invalide."})
                place = str(d.get("place", "")).strip()[:80] or None
                aid = c.execute("INSERT INTO announcements(title,body,urgent,created,lat,lon,place) VALUES(?,?,?,?,?,?,?)",
                                (title, body, 1 if d.get("urgent") else 0, now, lat, lon, place)).lastrowid
                for (uid,) in c.execute("SELECT id FROM users WHERE totp_ok=1").fetchall():
                    notify(c, uid, "annonce", ("Urgent : " if d.get("urgent") else "") + title)
                return self.send(200, {"ok": True, "id": aid})
            if p == "/api/admin/maintenance":
                if d.get("remove"):
                    c.execute("UPDATE maintenance SET removed=1 WHERE id=?", (int(d["remove"]),))
                    return self.send(200, {"ok": True})
                start, end = float(d["start"]), float(d["end"])
                if not (math.isfinite(start) and math.isfinite(end) and now - 3600 < end and start < end and end - start <= 7 * 86400):
                    return self.send(400, {"error": "Dates invalides (7 jours maximum)."})
                msg = str(d.get("message", "")).strip()[:300] or "Témoin est en maintenance."
                c.execute("INSERT INTO maintenance(start,end,message,created) VALUES(?,?,?,?)", (start, end, msg, now))
                return self.send(200, {"ok": True})
        return self.send(404, {"error": "not found"})

    # --- "Prévenir un proche": a secret, revocable read-only link to one dossier (live or finished)
    def share_get(self, token, what):
        with db() as c:
            s = c.execute("SELECT * FROM shares WHERE token_hash=? AND revoked=0 AND (expires IS NULL OR expires>?)",
                          (sha(token), time.time())).fetchone()
            r = c.execute("SELECT * FROM reports WHERE id=?", (s["report_id"],)).fetchone() if s else None
            if r and active_ban(c, {"id": r["user_id"]}, None):
                r = None
        if not r:
            return self.send_html(404, b"<!doctype html><meta charset=utf-8><title>Lien expir\xc3\xa9</title><body style='font:16px system-ui;background:#0b0c0e;color:#eee;padding:40px'>Ce lien n'existe pas ou a \xc3\xa9t\xc3\xa9 r\xc3\xa9voqu\xc3\xa9.", profile="share")
        rid = r["id"]
        if what == "":
            fp = STATIC / "share.html"
            return self.send_html(200, fp.read_bytes(), profile="share", extra=[("X-Robots-Tag", "noindex")])
        orig = sorted(ORIG.glob(f"{rid}.*"))
        parts = self.live_prefix(rid)
        if what == "/info":
            received = len(parts) * 3 if r["status"] == "live" else (r["src_dur"] or r["duration"])
            has_video = bool(parts or orig or (MEDIA / f"{rid}.mp4").exists() or (MEDIA / f"{rid}.jpg").exists())
            return self.send(200, {"status": r["status"], "live": r["status"] == "live", "started": r["event_ts"],
                                   "last": r["live_last"], "received": received, "lat": r["lat"], "lon": r["lon"],
                                   "place": r["place"], "text": r["text"], "has_video": has_video, "now": time.time(),
                                   "image": (bool(orig) and orig[0].suffix in (".jpg", ".png", ".webp")) or (not (parts or orig) and r["media_kind"] == "image")})
        # video: what reached the server, unblurred (the author chose to send it to this person)
        if orig:
            ct = {".mp4": "video/mp4", ".webm": "video/webm", ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}.get(orig[0].suffix, "application/octet-stream")
            return self.serve_file(orig[0], ct, private=True)
        if parts:
            return self.serve_parts(parts, "video/mp4" if "mp4" in (r["live_mime"] or "") else "video/webm")
        for ext, ct in (("mp4", "video/mp4"), ("jpg", "image/jpeg")):
            fp = MEDIA / f"{rid}.{ext}"
            if fp.exists():
                return self.serve_file(fp, ct, private=True)
        return self.send(404, {"error": "pas encore de vidéo"})

    def live_prefix(self, rid):
        d = LIVE / str(rid)
        if not d.exists():
            return []
        have, out = {x.name for x in d.glob("*.bin")}, []
        while f"{len(out):06d}.bin" in have:
            out.append(d / f"{len(out):06d}.bin")
        return out

    def serve_parts(self, parts, ct):
        sizes = [x.stat().st_size for x in parts]
        self.send_response(200)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(sum(sizes)))
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        try:
            for x in parts:
                self.wfile.write(x.read_bytes())
        except (BrokenPipeError, ConnectionResetError):
            pass

    def serve_media(self, what, rid, me):
        with db() as c:
            r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
        if not r or r["status"] not in ("review", "published", "moderation", "rejected"):
            return self.send(404, {"error": "not found"})
        mine = me and me["id"] == r["user_id"]
        if not mine and not is_public_visible(r) and not (
                r["status"] in ("moderation", "published", "rejected") and self.admin_ok(parse_qs(urlparse(self.path).query))):   # moderators never see private dossiers
            return self.send(404, {"error": "not found"})
        if what == "thumb":
            fp, ct = MEDIA / f"{rid}.thumb.jpg", "image/jpeg"
        else:
            ext = "mp4" if r["media_kind"] == "video" else "jpg"
            fp, ct = MEDIA / f"{rid}.{ext}", "video/mp4" if ext == "mp4" else "image/jpeg"
        if not fp.is_file():
            return self.send(404, {"error": "not found"})
        return self.serve_file(fp, ct)

    def serve_file(self, fp, ct, private=False, name=None):
        size = fp.stat().st_size
        start, end, code = 0, size - 1, 200
        rg = self.headers.get("Range")
        if rg:
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", rg.strip())
            if not m or (m.group(1) == "" and m.group(2) == ""):
                return self.send(416, {"error": "range"}, extra=[("Content-Range", f"bytes */{size}")])
            if m.group(1) == "":
                start = max(0, size - int(m.group(2)))
            else:
                start = int(m.group(1))
                if m.group(2):
                    end = min(end, int(m.group(2)))
            if start > end or start >= size:
                return self.send(416, {"error": "range"}, extra=[("Content-Range", f"bytes */{size}")])
            code = 206
        length = end - start + 1
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "private, no-store" if private else "private, max-age=300")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if name:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with open(fp, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    b = f.read(min(65536, left))
                    if not b:
                        break
                    self.wfile.write(b)
                    left -= len(b)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # --- POST
    def do_POST(self):
        if self.via_http():
            return self.to_https()
        m = re.fullmatch(r"/api/reports/(\d+)/(publish|prepare|retry|describe|media)", urlparse(self.path).path)
        if not m:
            return self.handle_post()
        key = f"r:{m.group(1)}:{m.group(2)}"
        if not claim(key):
            self.close_connection = True
            return self.send(429, {"error": "Déjà en cours."})
        try:
            return self.handle_post()
        finally:
            release(key)

    def handle_post(self):
        u = urlparse(self.path)
        q, p = parse_qs(u.query), u.path
        if not self.origin_ok():
            return self.send(403, {"error": "origin"})
        try:
            return self.post(p, q)
        except (KeyError, ValueError, TypeError, json.JSONDecodeError):
            return self.send(400, {"error": "Entrée invalide."})

    def post(self, p, q):
        ip = self.ip()
        if p not in ("/auth/telegram", "/auth/web-register", "/auth/web-login") and not (DEV and p.startswith("/dev/")) and not self.user() and not self.admin_ok(q):   # admin panel actions carry X-Admin-Token
            return self.gate_refuse(p)
        if p not in ("/api/logout", "/api/account/logout-all") and not p.startswith("/dev/"):
            b = self.ban_gate(self.user())
            if b:
                return self.send(403, {"error": "Accès suspendu.", "ban": b})
        if p == "/auth/telegram":
            if limited(ip, "tg-login", 20, 600):
                return self.send(429, {"error": "Trop d'essais."})
            tid = tg_check(self.json().get("initData", ""))
            if tid is None:
                return self.send(401, {"error": "Connexion Telegram refusée."})
            raw_id = f"telegram:{tid}"
            key = hmac_id(raw_id)
            with db() as c:
                u = find_user_by_raw_id(c, raw_id)
                b = active_ban(c, u, None) if u else None
                if b:
                    return self.send(403, {"error": "Accès suspendu.", "ban": b})
                uid = u["id"] if u else c.execute("INSERT INTO users(provider,provider_key,totp_ok,created) VALUES('telegram',?,1,?)",
                                                  (key, time.time())).lastrowid
                if not u:
                    self.ref_new(uid, c)
            return self.send(200, {"ok": True}, extra=self.start_session(uid))
        if p == "/api/account/email":   # add an email + password to this account (same videos on the website), or connect to an existing email account
            me = self.user()
            if not me:
                return self.send(401, {"error": "login"})
            d = self.json()
            pw = str(d.get("password", ""))
            raw_id = login_raw(d.get("email"))
            key = hmac_id(raw_id) if raw_id else None
            if not key or not 8 <= len(pw) <= 200:
                return self.send(400, {"error": "Email ou pseudo invalide (pseudo : 3 à 24 lettres, chiffres, . _ -), ou mot de passe trop court (8 caractères minimum)."})
            if limited(ip, "web-auth", 15, 900) or limited(f"{ip}:{key[:24]}", "web-auth-acct", 8, 900):
                return self.send(429, {"error": "Trop d'essais, réessayez dans quelques minutes."})
            with db() as c:
                if me["provider"] == "email" or me["alt_key"]:
                    return self.send(409, {"error": "Ce compte a déjà une connexion email ou pseudo."})
                x = find_user_by_raw_id(c, raw_id, provider="email")
                if d.get("mode") != "connect":
                    if x:
                        return self.send(409, {"error": "Un compte existe déjà avec cet identifiant."})
                    salt = os.urandom(16)
                    c.execute("UPDATE users SET alt_key=?, salt=?, pwhash=? WHERE id=?", (key, salt, pw_hash(pw, salt), me["id"]))
                    return self.send(200, {"ok": True})
                ok, rehash = pw_verify(pw, x["salt"] if x else None, x["pwhash"] if x else None)
                if not x or not ok:
                    return self.send(401, {"error": "Identifiant ou mot de passe incorrect."})
                b = active_ban(c, x, None)
                if b:
                    return self.send(403, {"error": "Accès suspendu.", "ban": b})
                if x["totp_secret"]:
                    code = str(d.get("code") or "").strip()
                    if not code:
                        return self.send(200, {"need_totp": True})
                    st = totp_verify(x["totp_secret"], code, x["last_step"])
                    if st is None:
                        return self.send(401, {"error": "Code 2FA invalide."})
                    c.execute("UPDATE users SET last_step=? WHERE id=?", (st, x["id"]))
                if x["provider"] != "email" or x["alt_key"]:
                    return self.send(409, {"error": "Cet identifiant est déjà lié à un compte Telegram."})
                if c.execute("SELECT COUNT(*) FROM reports WHERE user_id=?", (me["id"],)).fetchone()[0]:
                    return self.send(409, {"error": "Ce compte Telegram contient déjà des vidéos : utilisez un autre identifiant."})
                if rehash:
                    ns = os.urandom(16)
                    c.execute("UPDATE users SET salt=?, pwhash=? WHERE id=?", (ns, pw_hash(pw, ns), x["id"]))
                c.execute("DELETE FROM sessions WHERE user_id=?", (me["id"],))   # the new, empty Telegram account is absorbed by the email account
                c.execute("DELETE FROM users WHERE id=?", (me["id"],))
                c.execute("UPDATE users SET alt_key=? WHERE id=?", (me["provider_key"], x["id"]))
                uid = x["id"]
            return self.send(200, {"ok": True, "connected": True}, extra=self.start_session(uid))
        if p in ("/auth/web-register", "/auth/web-login"):
            d = self.json()
            pw = str(d.get("password", ""))
            raw_id = login_raw(d.get("email"))
            key = hmac_id(raw_id) if raw_id else None
            if not key or not 8 <= len(pw) <= 200:
                return self.send(400, {"error": "Email ou pseudo invalide (pseudo : 3 à 24 lettres, chiffres, . _ -), ou mot de passe trop court (8 caractères minimum)."})
            if limited(ip, "web-auth", 15, 900) or limited(f"{ip}:{key[:24]}", "web-auth-acct", 8, 900):
                return self.send(429, {"error": "Trop d'essais, réessayez dans quelques minutes."})
            with db() as c:
                u = find_user_by_raw_id(c, raw_id, provider="email")
                if p == "/auth/web-register":
                    if u:
                        # Same work to avoid timing differences and generic message to reduce account enumeration
                        pw_verify(pw, None, None)
                        return self.send(400, {"error": "Impossible de créer ce compte. Si vous avez déjà un compte, connectez-vous."})
                    salt = os.urandom(16)
                    uid = c.execute("INSERT INTO users(provider,provider_key,salt,pwhash,totp_ok,created) VALUES('email',?,?,?,1,?)",
                                    (key, salt, pw_hash(pw, salt), time.time())).lastrowid
                    self.ref_new(uid, c)
                else:
                    ok, rehash = pw_verify(pw, u["salt"] if u else None, u["pwhash"] if u else None)
                    if not u or not ok:
                        return self.send(401, {"error": "Identifiant ou mot de passe incorrect."})
                    b = active_ban(c, u, None)
                    if b:
                        return self.send(403, {"error": "Accès suspendu.", "ban": b})
                    if u["totp_secret"]:
                        code = str(d.get("code") or "").strip()
                        if not code:
                            return self.send(200, {"need_totp": True})
                        st = totp_verify(u["totp_secret"], code, u["last_step"])
                        if st is None:
                            return self.send(401, {"error": "Code 2FA invalide."})
                        c.execute("UPDATE users SET last_step=? WHERE id=?", (st, u["id"]))
                    if rehash:
                        ns = os.urandom(16)
                        c.execute("UPDATE users SET salt=?, pwhash=? WHERE id=?", (ns, pw_hash(pw, ns), u["id"]))
                    uid = u["id"]
            ck = self.start_session(uid)
            nxt, fin_ck = self.finish_link(ck)
            return self.send(200, {"ok": True, "next": nxt}, extra=ck + [fin_ck])
        m = re.fullmatch(r"/api/reports/(\d+)/media", p)
        if m:
            return self.upload(int(m.group(1)), q)
        m = re.fullmatch(r"/api/live/(\d+)/chunk", p)
        if m:
            return self.live_chunk(int(m.group(1)), q)
        d = self.json()
        if not self.user() and p.startswith("/api/") and limited(ip, "anon", 120, 600):   # logged-out traffic only: bots, not people
            return self.send(429, {"error": "Trop de requêtes, réessayez dans quelques minutes."})
        if p == "/api/logout":
            tok = self._cookie_get("wb_session")
            if tok:
                with db() as c:
                    c.execute("DELETE FROM sessions WHERE token_hash=?", (sha(tok),))
            return self.send(200, {"ok": True}, extra=[("Set-Cookie", "wb_session=" + self._cookie_flags(0))])
        if p == "/api/account/logout-all":
            me = self.user()
            if not me:
                return self.send(401, {"error": "Connexion requise."})
            with db() as c:
                c.execute("DELETE FROM sessions WHERE user_id=?", (me["id"],))
            return self.send(200, {"ok": True}, extra=[("Set-Cookie", "wb_session=" + self._cookie_flags(0))])
        # ---- AI assistant (account required, rate limited)
        if p in ("/api/ai/chat", "/api/ai/describe"):
            if not self.user():
                return self.send(401, {"error": "Connexion requise."})
            return self.ai(p, d)
        # ---- admin
        if p.startswith("/api/admin/") and p.split("/")[3] in ("ban", "unban", "announce", "maintenance", "signal-delete"):
            if not self.admin_ok(q):
                return self.send(403, {"error": "forbidden"})
            return self.admin_action(p, d)
        m = re.fullmatch(r"/api/admin/(\d+)/(hide|show|delete|approve|reject)", p)
        if m:
            if not self.admin_ok(q):
                return self.send(403, {"error": "forbidden"})
            rid, act = int(m.group(1)), m.group(2)
            if act in ("approve", "reject"):
                with db() as c:
                    r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
                    if not r or r["status"] != "moderation":
                        return self.send(400, {"error": "Pas en attente de vérification."})
                    if act == "approve":
                        do_publish(c, r)
                        notify(c, r["user_id"], "mod", "Votre vidéo a été vérifiée et publiée", report_id=rid)
                    else:
                        note = str(d.get("note", "")).strip()[:300] or "Elle ne respecte pas les règles de publication."
                        if r["appeal"]:   # the author asked a human to re-check and the video really is unrelated: 24 h suspension
                            note = "Réanalyse refusée : la vidéo n'a pas de rapport avec Témoin. Compte suspendu 24 h."
                            c.execute("INSERT INTO bans(kind,target,until,reason,label,created) VALUES('user',?,?,?,?,?)",
                                      (str(r["user_id"]), time.time() + 86400, "Demande de réanalyse infondée (vidéo sans rapport avec Témoin)", f"Compte n°{r['user_id']}", time.time()))
                            c.execute("DELETE FROM sessions WHERE user_id=?", (r["user_id"],))
                        c.execute("UPDATE reports SET status='rejected', mod_note=?, appeal=0, offtopic=0 WHERE id=?", (note, rid))
                        notify(c, r["user_id"], "mod", "Votre vidéo n'a pas été publiée après vérification", report_id=rid)
                return self.send(200, {"ok": True})
            if act == "delete":
                self.remove_report(rid)
            else:
                with db() as c:
                    c.execute("UPDATE reports SET hidden=?, flags=CASE WHEN ?=0 THEN 0 ELSE flags END WHERE id=?",
                              (1 if act == "hide" else 0, 1 if act == "hide" else 0, rid))
            return self.send(200, {"ok": True})
        # ---- need login
        me = self.user()
        if not me:
            return self.send(401, {"error": "Connexion requise."})
        m = re.fullmatch(r"/api/friends/(add|accept|remove)", p)
        if m:
            act = m.group(1)
            with db() as c:
                if act == "add":
                    if limited(ip, "friendadd", 20, 3600):
                        return self.send(429, {"error": "Trop d'essais, réessayez plus tard."})
                    code = re.sub(r"[^A-Fa-f0-9]", "", str(d.get("code", ""))).upper()
                    u = c.execute("SELECT * FROM users WHERE friend_code=?", (code,)).fetchone() if len(code) == 8 else None
                    if not u:
                        return self.send(404, {"error": "Aucun compte avec ce code."})
                    if u["id"] == me["id"]:
                        return self.send(400, {"error": "C'est votre propre code."})
                    ex = c.execute("SELECT * FROM friends WHERE (a=? AND b=?) OR (a=? AND b=?)", (me["id"], u["id"], u["id"], me["id"])).fetchone()
                    if ex:
                        if ex["status"] == "pending" and ex["b"] == me["id"]:   # they had asked me: that's a yes
                            c.execute("UPDATE friends SET status='ok' WHERE a=? AND b=?", (ex["a"], ex["b"]))
                            notify(c, u["id"], "ami", f"{friend_name(me)} a accepté votre demande d'ami")
                            return self.send(200, {"ok": True, "status": "ok"})
                        return self.send(200, {"ok": True, "status": ex["status"]})
                    c.execute("INSERT INTO friends VALUES(?,?,'pending',?)", (me["id"], u["id"], time.time()))
                    notify(c, u["id"], "ami", f"{friend_name(me)} veut vous ajouter en ami : acceptez dans Amis")
                    return self.send(200, {"ok": True, "status": "pending"})
                other = int(d["id"])
                if act == "accept":
                    n = c.execute("UPDATE friends SET status='ok' WHERE a=? AND b=? AND status='pending'", (other, me["id"])).rowcount
                    if n:
                        notify(c, other, "ami", f"{friend_name(me)} a accepté votre demande d'ami")
                    return self.send(200 if n else 404, {"ok": bool(n)})
                c.execute("DELETE FROM friends WHERE (a=? AND b=?) OR (a=? AND b=?)", (me["id"], other, other, me["id"]))
                return self.send(200, {"ok": True})
        if p == "/api/account/onboarded":
            with db() as c:
                c.execute("UPDATE users SET onboarded=1 WHERE id=?", (me["id"],))
            return self.send(200, {"ok": True})
        if p == "/api/account/totp":
            if limited(f"u{me['id']}", "totp", 10, 900):
                return self.send(429, {"error": "Trop de tentatives, réessayez plus tard."})
            act = str(d.get("action") or "")
            if act == "setup":
                sec = base64.b32encode(os.urandom(20)).decode("ascii")
                return self.send(200, {"secret": sec, "uri": f"otpauth://totp/Temoin?secret={sec}&issuer=Temoin"})
            if act == "enable":
                if me["pwhash"] is not None:
                    ok, _ = pw_verify(str(d.get("password", "")), me["salt"], me["pwhash"])
                    if not ok:
                        return self.send(401, {"error": "Mot de passe incorrect."})
                sec = re.sub(r"\s+", "", str(d.get("secret", ""))).upper()
                if not re.fullmatch(r"[A-Z2-7]{32}", sec):
                    return self.send(400, {"error": "Secret 2FA invalide."})
                st = totp_verify(sec, str(d.get("code", "")), 0)
                if st is None:
                    return self.send(400, {"error": "Code 2FA invalide."})
                with db() as c:
                    c.execute("UPDATE users SET totp_secret=?, last_step=? WHERE id=?", (sec, st, me["id"]))
                return self.send(200, {"ok": True, "enabled": True})
            if act == "disable":
                if me["pwhash"] is not None:
                    ok, _ = pw_verify(str(d.get("password", "")), me["salt"], me["pwhash"])
                    if not ok:
                        return self.send(401, {"error": "Mot de passe incorrect."})
                if me["totp_secret"]:
                    st = totp_verify(me["totp_secret"], str(d.get("code", "")), me["last_step"])
                    if st is None:
                        return self.send(401, {"error": "Code 2FA invalide."})
                with db() as c:
                    c.execute("UPDATE users SET totp_secret=NULL, last_step=0 WHERE id=?", (me["id"],))
                return self.send(200, {"ok": True, "enabled": False})
            return self.send(400, {"error": "Action invalide."})
        if p in ("/api/account/avatar", "/api/account/profile"):
            # what other people see above the owner's PUBLISHED videos: nothing (default), or pseudo + optional photo
            fp = AVATARS / f"{me['id']}.jpg"
            pub_ = bool(d.get("public")) if "public" in d else bool(me["avatar_public"])
            pseudo = me["pseudo"]
            if "pseudo" in d:
                pseudo = re.sub(r"\s+", " ", str(d.get("pseudo") or "")).strip()[:24] or None
                if pseudo and (len(pseudo) < 2 or PII.search(pseudo) or not re.fullmatch(r"[\w .'-]+", pseudo)):
                    return self.send(400, {"error": "Pseudo : 2 à 24 lettres ou chiffres, sans email ni numéro."})
            if "image" in d:
                img = str(d.get("image") or "")
                if img:
                    if not img.startswith("data:image/jpeg;base64,"):
                        return self.send(400, {"error": "Image invalide."})
                    raw = base64.b64decode(img.split(",", 1)[1], validate=True)
                    if len(raw) > 120_000 or raw[:3] != b"\xff\xd8\xff":
                        return self.send(400, {"error": "Image trop lourde ou invalide."})
                    clean = sanitize_avatar_jpeg(raw)
                    if not clean:
                        return self.send(400, {"error": "Image JPEG invalide."})
                    fp.write_bytes(clean)
                else:
                    fp.unlink(missing_ok=True)
            if not pub_:
                fp.unlink(missing_ok=True)   # the server keeps no photo that nobody is meant to see
            with db() as c:
                c.execute("UPDATE users SET avatar_public=?, pseudo=?, onboarded=1 WHERE id=?", (1 if pub_ else 0, pseudo, me["id"]))
            return self.send(200, {"ok": True, "public": pub_, "pseudo": pseudo})
        if p == "/api/account/delete":
            # Everything goes: dossiers (videos, originals, share links), conversations, likes, zones, alerts, sessions.
            # Telegram accounts confirm by typing SUPPRIMER.
            if limited(ip, "acctdel", 5, 3600):
                return self.send(429, {"error": "Trop de tentatives, réessayez plus tard."})
            if me["pwhash"] is not None:
                ok, _ = pw_verify(str(d.get("password", "")), me["salt"], me["pwhash"])
                if not ok:
                    return self.send(401, {"error": "Mot de passe incorrect."})
            elif str(d.get("confirm", "")).strip().upper() != "SUPPRIMER":
                return self.send(400, {"error": "Tapez SUPPRIMER pour confirmer."})
            if is_admin(me):
                return self.send(400, {"error": "Retirez d'abord ce compte de la liste des modérateurs."})
            uid = me["id"]
            with db() as c:
                rids = [x[0] for x in c.execute("SELECT id FROM reports WHERE user_id=?", (uid,))]
            for rid in rids:
                self.remove_report(rid)
            with db() as c:
                tids = [x[0] for x in c.execute("SELECT id FROM threads WHERE author_id=? OR witness_id=?", (uid, uid))]
                for tid in tids:
                    c.execute("DELETE FROM messages WHERE thread_id=?", (tid,))
                    c.execute("DELETE FROM notifs WHERE thread_id=?", (tid,))
                c.execute("DELETE FROM threads WHERE author_id=? OR witness_id=?", (uid, uid))
                c.execute("UPDATE reports SET likes=MAX(0, likes-1) WHERE id IN (SELECT report_id FROM likes WHERE user_id=?)", (uid,))
                c.execute("UPDATE reports SET flags=MAX(0, flags-1) WHERE id IN (SELECT report_id FROM flags WHERE user_id=?)", (uid,))
                c.execute("DELETE FROM friends WHERE a=? OR b=?", (uid, uid))
                c.execute("DELETE FROM comment_flags WHERE comment_id IN (SELECT id FROM comments WHERE user_id=?) OR user_id=?", (uid, uid))
                c.execute("DELETE FROM bans WHERE kind='user' AND target=?", (str(uid),))
                c.execute("UPDATE users SET invited_by=NULL WHERE invited_by=?", (uid,))
                for t in ("comments", "likes", "flags", "signals", "follows", "tg_alerts", "tg_links", "notifs", "sessions", "devices", "email_codes"):
                    c.execute(f"DELETE FROM {t} WHERE user_id=?", (uid,))
                c.execute("DELETE FROM users WHERE id=?", (uid,))
            (AVATARS / f"{uid}.jpg").unlink(missing_ok=True)
            print(f"[account] user {uid} deleted ({len(rids)} dossiers)", flush=True)
            return self.send(200, {"ok": True}, extra=[("Set-Cookie", "wb_session=" + self._cookie_flags(0))])
        if p == "/api/alerts/link":
            if limited(ip, "alink", 10, 3600):
                return self.send(429, {"error": "Trop de tentatives, réessayez plus tard."})
            code = secrets.token_urlsafe(16)
            with db() as c:
                c.execute("DELETE FROM tg_links WHERE created<? OR user_id=?", (time.time() - 900, me["id"]))
                c.execute("INSERT INTO tg_links(code,user_id,created) VALUES(?,?,?)", (code, me["id"], time.time()))
            return self.send(200, {"code": "al_" + code})
        if p == "/api/alerts/kinds":
            ks = [k for k in (d.get("kinds") or []) if k in SIGNAL_KINDS]
            val = "all" if (not ks or len(ks) == len(SIGNAL_KINDS)) else ",".join(ks)
            with db() as c:
                c.execute("UPDATE tg_alerts SET kinds=? WHERE user_id=?", (val, me["id"]))
            return self.send(200, {"ok": True, "kinds": val})
        if p == "/api/alerts/off":
            with db() as c:
                c.execute("DELETE FROM tg_alerts WHERE user_id=?", (me["id"],))
                c.execute("DELETE FROM tg_links WHERE user_id=?", (me["id"],))
            return self.send(200, {"ok": True})
        if p == "/api/follows":
            label = str(d.get("label", "")).strip()[:40] or "Ma zone"
            lat, lon, rk = float(d["lat"]), float(d["lon"]), float(d["radius_km"])
            if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180) or rk not in FOLLOW_RADII:
                raise ValueError("follow")
            with db() as c:
                if c.execute("SELECT COUNT(*) FROM follows WHERE user_id=?", (me["id"],)).fetchone()[0] >= 10:
                    return self.send(400, {"error": "10 zones maximum."})
                cur = c.execute("INSERT INTO follows(user_id,label,lat,lon,radius_km,created) VALUES(?,?,?,?,?,?)",
                                (me["id"], label, lat, lon, rk, time.time()))
            return self.send(200, {"id": cur.lastrowid})
        m = re.fullmatch(r"/api/follows/(\d+)/delete", p)
        if m:
            with db() as c:
                c.execute("DELETE FROM follows WHERE id=? AND user_id=?", (int(m.group(1)), me["id"]))
            return self.send(200, {"ok": True})
        if p == "/api/notifs/read":
            with db() as c:
                if d.get("all"):
                    c.execute("UPDATE notifs SET read=1 WHERE user_id=?", (me["id"],))
                else:
                    for i in d.get("ids", [])[:200]:
                        c.execute("UPDATE notifs SET read=1 WHERE id=? AND user_id=?", (int(i), me["id"]))
            return self.send(200, {"ok": True})
        m = re.fullmatch(r"/api/reports/(\d+)/witness", p)
        if m:
            if limited(ip, "msg", 40, 3600):
                return self.send(429, {"error": "Trop de messages, réessayez plus tard."})
            rid = int(m.group(1))
            body = str(d.get("message", "")).strip()[:2000]
            if len(body) < 5:
                return self.send(400, {"error": "Écrivez quelques mots."})
            with db() as c:
                r = c.execute("SELECT id,user_id,status,hidden,published FROM reports WHERE id=?", (rid,)).fetchone()
                if not is_public_visible(r):
                    return self.send(404, {"error": "not found"})
                if r["user_id"] == me["id"]:
                    return self.send(400, {"error": "C'est votre propre signalement."})
                t = c.execute("SELECT * FROM threads WHERE report_id=? AND witness_id=?", (rid, me["id"])).fetchone()
                now = time.time()
                if t:
                    tid = t["id"]
                    if t["closed"]:
                        return self.send(400, {"error": "Cette conversation est fermée."})
                    if d.get("filmed"):
                        c.execute("UPDATE threads SET filmed=1 WHERE id=?", (tid,))
                else:
                    tid = c.execute("INSERT INTO threads(report_id,author_id,witness_id,filmed,created,updated) VALUES(?,?,?,?,?,?)",
                                    (rid, r["user_id"], me["id"], 1 if d.get("filmed") else 0, now, now)).lastrowid
                self.add_message(c, tid, me["id"], r["user_id"], body,
                                 ("Un témoin dit avoir été là" + (" (et a filmé)" if d.get("filmed") else "")) if not t else "Nouveau message")
            return self.send(200, {"thread_id": tid})
        m = re.fullmatch(r"/api/threads/(\d+)/(send|close)", p)
        if m:
            with db() as c:
                t = c.execute("SELECT * FROM threads WHERE id=?", (int(m.group(1)),)).fetchone()
                if not t or me["id"] not in (t["author_id"], t["witness_id"]):
                    return self.send(404, {"error": "not found"})
                if m.group(2) == "close":
                    c.execute("UPDATE threads SET closed=1 WHERE id=?", (t["id"],))
                    return self.send(200, {"ok": True})
                if t["closed"]:
                    return self.send(400, {"error": "Cette conversation est fermée."})
                if limited(ip, "msg", 40, 3600):
                    return self.send(429, {"error": "Trop de messages, réessayez plus tard."})
                body = str(d.get("body", "")).strip()[:2000]
                if not body:
                    return self.send(400, {"error": "Message vide."})
                other = t["witness_id"] if me["id"] == t["author_id"] else t["author_id"]
                self.add_message(c, t["id"], me["id"], other, body, "Nouveau message")
            return self.send(200, {"ok": True})
        if p == "/api/reports" and d.get("quick"):
            if limited(ip, "post", 20, 3600) or limited(f"u{me['id']}", "post", 20, 3600):
                return self.send(429, {"error": "Trop de signalements, réessayez plus tard."})
            if unpublished_bytes(me["id"]) >= STORAGE_LIMIT:
                return self.send(413, {"error": "Stockage plein : 2 Go de vidéos non publiées. Publiez ou supprimez des vidéos dans « Mes vidéos »."})
            lat, lon = d.get("lat"), d.get("lon")
            lat, lon = (float(lat), float(lon)) if lat is not None and lon is not None else (None, None)
            if lat is not None and not (math.isfinite(lat) and math.isfinite(lon) and -22 <= lat <= 52 and -180 <= lon <= 180):
                lat = lon = None
            try:
                ts = float(d.get("event_ts") or time.time())
            except (TypeError, ValueError):
                ts = time.time()
            ts = ts if math.isfinite(ts) and time.time() - 2 * 365 * 86400 < ts <= time.time() + 300 else time.time()
            key = f"post:{me['id']}"
            if not claim(key):
                return self.send(429, {"error": "Envoi déjà en cours."})
            try:
                with db() as c:
                    if c.execute("SELECT COUNT(*) FROM reports WHERE user_id=? AND status='awaiting_media' AND created>?", (me["id"], time.time() - 86400)).fetchone()[0] >= MAX_UNSENT:
                        return self.send(429, {"error": "Plusieurs envois sont déjà en attente : terminez-les ou supprimez-les dans « Mes vidéos »."})
                    rid = c.execute("INSERT INTO reports(user_id,created,event_ts,approx,lat,lon,place,involved,tags,injured,role,text,status,violence) "
                                    "VALUES(?,?,?,0,?,?,'','inconnu','','inconnu','temoin','','awaiting_media',NULL)", (me["id"], time.time(), ts, lat, lon)).lastrowid
                return self.send(200, {"id": rid})
            finally:
                release(key)
        if p == "/api/reports":
            try:
                f = check_fields(d)
            except PermissionError as e:
                return self.send(400, {"error": str(e)})
            if unpublished_bytes(me["id"]) >= STORAGE_LIMIT:
                return self.send(413, {"error": "Stockage plein : 2 Go de vidéos non publiées. Publiez ou supprimez des vidéos dans « Mes vidéos »."})
            key = f"post:{me['id']}"
            if not claim(key):
                return self.send(429, {"error": "Envoi déjà en cours."})
            try:
              with db() as c:
                same = c.execute("SELECT id FROM reports WHERE user_id=? AND status='awaiting_media' AND created>? AND event_ts=? AND lat=? AND lon=? AND text=?",
                                 (me["id"], time.time() - 120, f["event_ts"], f["lat"], f["lon"], f["text"])).fetchone()
                if same:   # the same form sent twice: same dossier
                    return self.send(200, {"id": same["id"]})
                if c.execute("SELECT COUNT(*) FROM reports WHERE user_id=? AND status='awaiting_media' AND created>?", (me["id"], time.time() - 86400)).fetchone()[0] >= MAX_UNSENT:
                    return self.send(429, {"error": "Plusieurs envois sont déjà en attente : terminez-les ou supprimez-les dans « Mes vidéos »."})
                if limited(ip, "post", 20, 3600) or limited(f"u{me['id']}", "post", 20, 3600):
                    return self.send(429, {"error": "Trop de signalements, réessayez plus tard."})
                cur = c.execute(
                    "INSERT INTO reports(user_id,created,event_ts,approx,lat,lon,place,involved,tags,injured,role,text,status) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'awaiting_media')",
                    (me["id"], time.time(), f["event_ts"], f["approx"], f["lat"], f["lon"], f["place"], f["involved"], f["tags"],
                     f["injured"], f["role"], f["text"]))
                rid = cur.lastrowid
              return self.send(200, {"id": rid})
            finally:
              release(key)
        m = re.fullmatch(r"/api/reports/(\d+)/edit", p)
        if m:
            rid = int(m.group(1))
            try:
                f = check_fields(d, partial=True)
            except PermissionError as e:
                return self.send(400, {"error": str(e)})
            with db() as c:
                r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
                if not r or r["user_id"] != me["id"]:
                    return self.send(404, {"error": "not found"})
                if r["status"] not in ("live", "awaiting_media", "processing", "review", "failed"):
                    return self.send(400, {"error": "Ce signalement ne peut plus être modifié."})
                if f:
                    c.execute(f"UPDATE reports SET {', '.join(k + '=?' for k in f)} WHERE id=?", (*f.values(), rid))
            return self.send(200, {"ok": True})
        if p == "/api/signal":
            if not me:
                return self.send(401, {"error": "Connexion requise."})
            if limited(ip, "signal", 12, 3600):
                return self.send(429, {"error": "Trop de signalements, réessayez plus tard."})
            kind = str(d.get("kind", ""))
            try:
                lat, lon = float(d.get("lat")), float(d.get("lon"))
            except (TypeError, ValueError):
                return self.send(400, {"error": "Position inconnue."})
            if kind not in SIGNAL_KINDS or not (math.isfinite(lat) and math.isfinite(lon) and -22 <= lat <= 52 and -180 <= lon <= 180):
                return self.send(400, {"error": "Signalement invalide."})
            rlat, rlon = round(lat, 3), round(lon, 3)
            with db() as c:
                if c.execute("SELECT COUNT(*) FROM signals WHERE user_id=? AND created>?", (me["id"], time.time() - 120)).fetchone()[0] >= 3:
                    return self.send(429, {"error": "Déjà signalé, patientez un instant."})
                sid = c.execute("INSERT INTO signals(user_id,kind,lat,lon,created) VALUES(?,?,?,?,?)", (me["id"], kind, rlat, rlon, time.time())).lastrowid
            threading.Thread(target=alert_signal, args=(me["id"], kind, rlat, rlon), daemon=True).start()
            return self.send(200, {"ok": True, "id": sid, "ttl": SIGNAL_TTL})
        if p == "/api/live/start":
            if limited(ip, "live", 30, 3600):
                return self.send(429, {"error": "Trop de lives, réessayez plus tard."})
            cid = re.sub(r"[^\w-]", "", str(d.get("cid", "")))[:40]
            if len(cid) < 8:
                raise ValueError("cid")
            if unpublished_bytes(me["id"]) >= STORAGE_LIMIT:
                return self.send(413, {"error": "Stockage plein : 2 Go de vidéos non publiées. Publiez ou supprimez des vidéos."})
            mime = str(d.get("mime", "video/webm"))[:60]
            lat, lon = d.get("lat"), d.get("lon")
            lat, lon = (float(lat), float(lon)) if lat is not None and lon is not None else (None, None)
            if lat is not None and not (math.isfinite(lat) and math.isfinite(lon) and -22 <= lat <= 52 and -180 <= lon <= 180):
                lat = lon = None
            ts = float(d.get("started") or time.time())
            ts = ts if math.isfinite(ts) and time.time() - 86400 < ts <= time.time() + 300 else time.time()
            with db() as c:
                r = c.execute("SELECT id FROM reports WHERE user_id=? AND live_cid=?", (me["id"], cid)).fetchone()
                if r:
                    return self.send(200, {"id": r["id"]})
                rid = c.execute("INSERT INTO reports(user_id,created,event_ts,approx,lat,lon,place,involved,tags,injured,role,text,status,"
                                "keep_original,live_cid,live_last,live_mime,media_kind,violence) VALUES(?,?,?,0,?,?,'','inconnu','','inconnu','temoin','',"
                                "'live',1,?,?,?,'video',NULL)", (me["id"], time.time(), ts, lat, lon, cid, time.time(), mime)).lastrowid
                tell_friends(c, me["id"], "{name} vient de lancer un live : il ou elle est peut-être en danger")
            return self.send(200, {"id": rid})
        m = re.fullmatch(r"/api/reports/(\d+)/retry", p)
        if m:
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT user_id,status FROM reports WHERE id=?", (rid,)).fetchone()
                fs = list(ORIG.glob(f"{rid}.*"))
                if not r or r["user_id"] != me["id"]:
                    return self.send(404, {"error": "not found"})
                if r["status"] != "failed" or not fs:
                    return self.send(400, {"error": "Rien à relancer."})
                prepare_from_original(rid, fs[0])
                c.execute("UPDATE reports SET status='processing', fail_reason=NULL WHERE id=?", (rid,))
            enqueue(rid)
            return self.send(200, {"ok": True})
        m = re.fullmatch(r"/api/live/(\d+)/finish", p)
        if m:
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT user_id,status FROM reports WHERE id=?", (rid,)).fetchone()
            if not r or r["user_id"] != me["id"]:
                return self.send(404, {"error": "not found"})
            if r["status"] != "live":
                return self.send(200, {"ok": True, "status": r["status"]})
            n = live_finish(rid)
            return self.send(200, {"ok": True, "chunks": n})
        m = re.fullmatch(r"/api/reports/(\d+)/share(/revoke)?", p)
        if m:
            rid = int(m.group(1))
            now = time.time()
            with db() as c:
                r = c.execute("SELECT user_id,status FROM reports WHERE id=?", (rid,)).fetchone()
                if not r or r["user_id"] != me["id"]:
                    return self.send(404, {"error": "not found"})
                if m.group(2):
                    c.execute("UPDATE shares SET revoked=1 WHERE report_id=?", (rid,))
                    return self.send(200, {"ok": True})
                if c.execute("SELECT COUNT(*) FROM shares WHERE report_id=? AND revoked=0 AND (expires IS NULL OR expires>?)", (rid, now)).fetchone()[0] >= 5:
                    return self.send(400, {"error": "5 liens actifs maximum : révoquez-les d'abord."})
                tok = secrets.token_urlsafe(24)
                exp = now + SHARE_TTL
                c.execute("INSERT INTO shares(report_id,token_hash,created,expires) VALUES(?,?,?,?)", (rid, sha(tok), now, exp))
            return self.send(200, {"token": tok, "path": "s/" + tok, "expires": exp})
        m = re.fullmatch(r"/api/reports/(\d+)/like", p)
        if m:
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT status,hidden,published FROM reports WHERE id=?", (rid,)).fetchone()
                if not is_public_visible(r):
                    return self.send(404, {"error": "not found"})
                if c.execute("DELETE FROM likes WHERE report_id=? AND user_id=?", (rid, me["id"])).rowcount:
                    liked = False
                else:
                    c.execute("INSERT INTO likes VALUES(?,?,?)", (rid, me["id"], time.time()))
                    liked = True
                n = c.execute("SELECT COUNT(*) FROM likes WHERE report_id=?", (rid,)).fetchone()[0]
                c.execute("UPDATE reports SET likes=? WHERE id=?", (n, rid))
            return self.send(200, {"liked": liked, "likes": n})
        m = re.fullmatch(r"/api/reports/(\d+)/describe", p)
        if m:   # "IA" in the description: the vision model looks at frames of the BLURRED copy (never the original)
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
            if not r or r["user_id"] != me["id"]:
                return self.send(404, {"error": "not found"})
            if not blurred_ready(rid):
                return self.send(400, {"error": "L'IA ne regarde que la version floutée : lancez d'abord le floutage depuis le dossier."})
            if limited(ip, "aidesc", 12, 3600):
                return self.send(429, {"error": "Trop de demandes, réessayez dans un moment."})
            import ai
            inv = d.get("involved") if d.get("involved") in INVOLVED else r["involved"]
            raw_tags = d.get("tags")
            if isinstance(raw_tags, list):
                tgs = ",".join(t for t in raw_tags if t in TAGS) or r["tags"]
            elif isinstance(raw_tags, str):
                tgs = ",".join(t.strip() for t in raw_tags.split(",") if t.strip() in TAGS) or r["tags"]
            else:
                tgs = r["tags"]
            ctx = f"Impliqués : {inv} ; tags : {tgs} ; rôle : {r['role']} ; " + ai_when_where(r)
            in_text = str(d.get("text") or r["text"] or "")[:2000]
            try:
                desc, a = ai.describe_and_verify(frames(rid, r["media_kind"]), in_text, ctx)
                a["normal"] = r["violence"] == 0
                # the check is done in the same call, silently: stored for the publication step (valid for this exact description + metadata)
                if r["status"] in ("processing", "review", "moderation"):
                    with db() as c:
                        c.execute("UPDATE reports SET ai_json=?, ai_verdict=?, ai_text=? WHERE id=?",
                                  (json.dumps(a), ai.verdict(a), report_fingerprint(r, text_override=desc), rid))
            except Exception as e:
                print(f"[ai describe] {rid}: {type(e).__name__} {str(e)[:80]}", flush=True)
                # the image AI is down (provider side): rewrite what the person wrote, with the date and place they declared;
                # without any text, give the start of a sentence they can finish. The client says the AI did not see the video.
                txt = in_text.strip()
                out = ""
                if len(txt) >= 10:
                    try:
                        out = ai.scrub("".join(ai.stream(ai.describe_messages(txt, ctx), 600, ai.REWRITE_MODELS)).strip())[:800]
                    except Exception:
                        out = ""
                if not out:
                    out = ai_seed(r).strip()
                if not out:
                    return self.send(503, {"error": "L'IA ne peut pas regarder les vidéos pour l'instant (panne chez le fournisseur d'analyse d'images)."})
                return self.send(200, {"text": out, "scene": "", "degraded": True})
            return self.send(200, {"text": desc, "scene": ""})
        m = re.fullmatch(r"/api/reports/(\d+)/comments", p)
        if m:
            rid = int(m.group(1))
            body = re.sub(r"\s+", " ", str(d.get("body", ""))).strip()
            if not 2 <= len(body) <= 300:
                return self.send(400, {"error": "Entre 2 et 300 caractères."})
            if PII.search(body):
                return self.send(400, {"error": "Retirez numéros de téléphone, emails et liens."})
            with db() as c:
                r = c.execute("SELECT status,hidden,published FROM reports WHERE id=?", (rid,)).fetchone()
                if not is_public_visible(r):
                    return self.send(404, {"error": "not found"})
                if c.execute("SELECT 1 FROM comments WHERE report_id=? AND user_id=? AND body=? AND created>?", (rid, me["id"], body, time.time() - 3600)).fetchone():
                    return self.send(200, {"ok": True})   # sent twice
                if limited(f"u{me['id']}", "comment", 10, 600) or limited(ip, "comment", 40, 3600):
                    return self.send(429, {"error": "Trop de commentaires, réessayez dans un moment."})
                c.execute("INSERT INTO comments(report_id,user_id,body,created) VALUES(?,?,?,?)", (rid, me["id"], body, time.time()))
            return self.send(200, {"ok": True})
        m = re.fullmatch(r"/api/comments/(\d+)/(delete|flag|restore)", p)
        if m:
            cid, act = int(m.group(1)), m.group(2)
            with db() as c:
                x = c.execute("SELECT m.user_id, r.user_id AS owner, r.status, r.hidden, r.published FROM comments m JOIN reports r ON r.id=m.report_id WHERE m.id=?", (cid,)).fetchone()
                if not x:
                    return self.send(404, {"error": "not found"})
                if act == "flag":
                    if not is_public_visible(x):
                        return self.send(404, {"error": "not found"})
                    if limited(f"u{me['id']}", "cflag", 30, 3600):
                        return self.send(429, {"error": "Trop de signalements."})
                    c.execute("INSERT OR IGNORE INTO comment_flags VALUES(?,?)", (cid, me["id"]))
                    aged = c.execute("SELECT COUNT(*) FROM comment_flags cf JOIN users u ON u.id=cf.user_id WHERE cf.comment_id=? AND u.created<=?",
                                     (cid, time.time() - FLAG_MIN_AGE)).fetchone()[0]
                    if aged >= FLAG_HIDE_AT:
                        c.execute("UPDATE comments SET hidden=1 WHERE id=?", (cid,))
                    return self.send(200, {"ok": True})
                if act == "restore":
                    if not is_admin(me):
                        return self.send(403, {"error": "forbidden"})
                    c.execute("UPDATE comments SET hidden=0 WHERE id=?", (cid,))
                    c.execute("DELETE FROM comment_flags WHERE comment_id=?", (cid,))
                    return self.send(200, {"ok": True})
                if me["id"] not in (x["user_id"], x["owner"]) and not is_admin(me):
                    return self.send(403, {"error": "forbidden"})
                c.execute("DELETE FROM comment_flags WHERE comment_id=?", (cid,))
                c.execute("DELETE FROM comments WHERE id=?", (cid,))
            return self.send(200, {"ok": True})
        m = re.fullmatch(r"/api/reports/(\d+)/prepare", p)
        if m:   # owner wants to publish a dossier kept unblurred: blur it now
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
            if not r or r["user_id"] != me["id"]:
                return self.send(404, {"error": "not found"})
            kept = [f for f in ORIG.glob(f"{rid}.*") if f.is_file()]
            if r["status"] != "review" or not kept:
                return self.send(400, {"error": "Rien à préparer."})
            if blurred_ready(rid):
                return self.send(200, {"ok": True, "ready": True})
            prepare_from_original(rid, kept[0])
            with db() as c:
                c.execute("UPDATE reports SET status='processing' WHERE id=?", (rid,))
            enqueue(rid)
            return self.send(200, {"ok": True, "queued": True})
        m = re.fullmatch(r"/api/reports/(\d+)/appeal", p)
        if m:
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
                if not r or r["user_id"] != me["id"]:
                    return self.send(404, {"error": "not found"})
                if r["status"] != "rejected" or not r["offtopic"] or r["appeal"]:
                    return self.send(400, {"error": "Réanalyse impossible pour cette vidéo."})
                c.execute("UPDATE reports SET status='moderation', appeal=1 WHERE id=?", (rid,))
            return self.send(200, {"ok": True, "status": "moderation"})
        m = re.fullmatch(r"/api/reports/(\d+)/(publish|delete|flag)", p)
        if m:
            rid, act = int(m.group(1)), m.group(2)
            with db() as c:
                r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
                if not r:
                    return self.send(404, {"error": "not found"})
                if act == "flag":
                    if limited(f"u{me['id']}", "rflag", 20, 3600) or limited(ip, "rflag", 30, 3600):
                        return self.send(429, {"error": "Trop de signalements."})
                    if not is_public_visible(r):
                        return self.send(404, {"error": "not found"})
                    try:
                        reason = d.get("reason") if d.get("reason") in FLAG_REASONS else "autre"
                        c.execute("INSERT INTO flags(report_id,user_id,reason) VALUES(?,?,?)", (rid, me["id"], reason))
                    except sqlite3.IntegrityError:
                        return self.send(200, {"ok": True})
                    c.execute("UPDATE reports SET flags=flags+1 WHERE id=?", (rid,))
                    aged = c.execute("SELECT COUNT(*) FROM flags f JOIN users u ON u.id=f.user_id WHERE f.report_id=? AND u.created<=?",
                                     (rid, time.time() - FLAG_MIN_AGE)).fetchone()[0]
                    if aged >= FLAG_HIDE_AT:
                        c.execute("UPDATE reports SET hidden=1 WHERE id=?", (rid,))
                    return self.send(200, {"ok": True})
                if r["user_id"] != me["id"]:
                    return self.send(403, {"error": "forbidden"})
                if act == "publish":
                    if r["status"] != "review":
                        return self.send(400, {"error": "Pas encore prêt."})
                    if len((r["text"] or "").strip()) < 10:
                        return self.send(400, {"error": "Ajoutez une description (ou utilisez celle proposée par l'IA)."})
                    if r["lat"] is None:
                        return self.send(400, {"error": "Indiquez le lieu avant de publier."})
                    if not blurred_ready(rid):
                        return self.send(400, {"error": "Préparez d'abord la version floutée, puis regardez-la."})
                    if r["violence"] is None:   # a live skips the info form: the type must still be chosen
                        return self.send(400, {"error": "Indiquez d'abord le type de vidéo : normale ou avec violences."})
            if act == "publish":
                if r["ai_verdict"] in (None, "indisponible") or r["ai_text"] != report_fingerprint(r):
                    review_report(rid)   # text or metadata changed since the last check (or the AI was down): check again
                with db() as c:
                    r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
                    if r["status"] != "review":
                        return self.send(400, {"error": "Pas encore prêt."})
                    if r["ai_verdict"] == "ok" and AUTO_PUBLISH:
                        do_publish(c, r)
                        return self.send(200, {"ok": True, "status": "published"})
                    try:
                        aj = json.loads(r["ai_json"]) if r["ai_json"] else {}
                    except ValueError:
                        aj = {}
                    if aj.get("pertinent") == "non" and not r["appeal"]:   # nothing to do with Témoin: not published, the author can ask for a re-check
                        note = "L'IA pense que cette vidéo n'a pas de rapport avec Témoin" + (" : " + str(aj.get("interet"))[:200] if aj.get("interet") else ".")
                        c.execute("UPDATE reports SET status='rejected', offtopic=1, mod_note=? WHERE id=?", (note, rid))
                        return self.send(200, {"ok": True, "status": "offtopic", "note": note})
                    c.execute("UPDATE reports SET status='moderation' WHERE id=?", (rid,))
                    return self.send(200, {"ok": True, "status": "moderation"})
            self.remove_report(rid)
            return self.send(200, {"ok": True})
        return self.send(404, {"error": "not found"})

    def remove_report(self, rid):
        with db() as c:
            c.execute("DELETE FROM comment_flags WHERE comment_id IN (SELECT id FROM comments WHERE report_id=?)", (rid,))
            c.execute("DELETE FROM comments WHERE report_id=?", (rid,))
            for t in ("flags", "likes", "views", "notifs", "shares"):
                c.execute(f"DELETE FROM {t} WHERE report_id=?", (rid,))
            tids = [x[0] for x in c.execute("SELECT id FROM threads WHERE report_id=?", (rid,)).fetchall()]
            for tid in tids:
                c.execute("DELETE FROM messages WHERE thread_id=?", (tid,))
                c.execute("DELETE FROM notifs WHERE thread_id=?", (tid,))
            c.execute("DELETE FROM threads WHERE report_id=?", (rid,))
            c.execute("DELETE FROM reports WHERE id=?", (rid,))
        for f in list(MEDIA.glob(f"{rid}.*")) + list(ORIG.glob(f"{rid}.*")) + [UP / f"{rid}.orig", UP / f"{rid}.part", PTHUMB / f"{rid}.jpg"]:
            f.unlink(missing_ok=True)
        import shutil
        shutil.rmtree(LIVE / str(rid), ignore_errors=True)

    def upload(self, rid, q):
        """Two modes. Chunked/resumable: POST ?offset=N with X-Total-Size header, appended to <rid>.part.
        Legacy: the whole file in one body."""
        self.close_connection = True  # body is not consumed on early errors
        try:
            self.request.settimeout(120)
        except Exception:
            pass
        me = self.user()
        if not me:
            return self.send(401, {"error": "Connexion requise."})
        with db() as c:
            r = c.execute("SELECT user_id,status,upload_total FROM reports WHERE id=?", (rid,)).fetchone()
        if not r or r["user_id"] != me["id"] or r["status"] != "awaiting_media":
            return self.send(403, {"error": "forbidden"})
        n = int(self.headers.get("Content-Length") or 0)
        if "offset" in q:
            off, total = int(q["offset"][0]), int(self.headers.get("X-Total-Size") or 0)
            if total <= 0 or total > MAX_UPLOAD:
                return self.send(413, {"error": f"Fichier trop volumineux (max {MAX_UPLOAD // 2 ** 20} Mo)."})
            if n <= 0 or n > CHUNK_MAX:
                return self.send(413, {"error": "Morceau trop gros."})
            part = UP / f"{rid}.part"
            cur = part.stat().st_size if part.exists() else 0
            if off == 0 and unpublished_bytes(me["id"]) + total > STORAGE_LIMIT:
                return self.send(413, {"error": "Stockage plein : 2 Go de vidéos non publiées. Publiez ou supprimez des vidéos dans « Mes vidéos »."})
            if r["upload_total"] and r["upload_total"] != total:
                return self.send(409, {"error": "Ce n'est pas le même fichier.", "offset": cur})
            if off != cur:
                return self.send(409, {"error": "Décalage", "offset": cur})
            if off + n > total:
                return self.send(400, {"error": "Morceau hors limites."})
            with db() as c:
                c.execute("UPDATE reports SET upload_total=? WHERE id=?", (total, rid))
            left = n
            with open(part, "ab") as f:  # a cut connection keeps a valid prefix: we resume from the real size
                while left > 0:
                    b = self.rfile.read(min(1 << 20, left))
                    if not b:
                        break
                    f.write(b)
                    left -= len(b)
            size = part.stat().st_size
            if left:
                return self.send(400, {"error": "Envoi interrompu.", "offset": size})
            self.close_connection = False
            if size == total:
                part.rename(UP / f"{rid}.orig")
                if not (settings().get("blur_on_publish") and keep_for_later(rid)):
                    with db() as c:
                        c.execute("UPDATE reports SET status='processing' WHERE id=?", (rid,))
                    enqueue(rid)
                return self.send(200, {"offset": size, "done": True})
            return self.send(200, {"offset": size, "done": False})
        if n <= 0 or n > MAX_UPLOAD:
            return self.send(413, {"error": f"Fichier trop volumineux (max {MAX_UPLOAD // 2 ** 20} Mo)."})
        if unpublished_bytes(me["id"]) + n > STORAGE_LIMIT:
            return self.send(413, {"error": "Stockage plein : 2 Go de vidéos non publiées. Publiez ou supprimez des vidéos dans « Mes vidéos »."})
        dst = UP / f"{rid}.orig"
        left = n
        with open(dst, "wb") as f:
            while left > 0:
                b = self.rfile.read(min(1 << 20, left))
                if not b:
                    break
                f.write(b)
                left -= len(b)
        if left:
            dst.unlink(missing_ok=True)
            return self.send(400, {"error": "Envoi interrompu."})
        if not (settings().get("blur_on_publish") and keep_for_later(rid)):
            with db() as c:
                c.execute("UPDATE reports SET status='processing' WHERE id=?", (rid,))
            enqueue(rid)
        self.close_connection = False
        return self.send(200, {"ok": True})

    def live_chunk(self, rid, q):
        """One MediaRecorder slice. Stored as <seq>.bin (idempotent: a resend after a lost reply is harmless)."""
        self.close_connection = True
        try:
            self.request.settimeout(120)
        except Exception:
            pass
        me = self.user()
        if not me:
            return self.send(401, {"error": "Connexion requise."})
        with db() as c:
            r = c.execute("SELECT user_id,status FROM reports WHERE id=?", (rid,)).fetchone()
        if not r or r["user_id"] != me["id"]:
            return self.send(404, {"error": "not found"})
        if r["status"] != "live":
            return self.send(409, {"error": "Live terminé.", "status": r["status"]})
        seq = int(q["seq"][0])
        n = int(self.headers.get("Content-Length") or 0)
        if not (0 <= seq < 100000) or n <= 0 or n > CHUNK_MAX:
            return self.send(413, {"error": "Morceau invalide."})
        d = LIVE / str(rid)
        d.mkdir(exist_ok=True)
        if sum(f.stat().st_size for f in d.glob("*.bin")) + n > LIVE_MAX:
            return self.send(413, {"error": "Live trop long."})
        if unpublished_bytes(me["id"]) + n > STORAGE_LIMIT:
            return self.send(413, {"error": "Stockage plein : 2 Go de vidéos non publiées. Publiez ou supprimez des vidéos."})
        data = self.rfile.read(n)
        if len(data) != n:
            return self.send(400, {"error": "Envoi interrompu."})
        fp = d / f"{seq:06d}.bin"
        if not fp.exists():
            tmp = d / f"{seq:06d}.tmp"
            tmp.write_bytes(data)
            tmp.rename(fp)
        with db() as c:
            c.execute("UPDATE reports SET live_last=? WHERE id=?", (time.time(), rid))
        self.close_connection = False
        return self.send(200, {"ok": True, "seq": seq})

    # ---------- AI ----------
    def ai(self, p, d):
        import ai
        try:
            self.request.settimeout(120)
        except Exception:
            pass
        me = self.user()
        who = f"u{me['id']}" if me else self.ip()
        if limited(who, "ai", 40 if me else 15, 3600):
            return self.send(429, {"error": "Trop de questions pour l'instant, réessayez dans un moment." + ("" if me else " Avec un compte, la limite est plus haute.")})
        if not ai.key():
            return self.send(503, {"error": "Assistant indisponible pour l'instant."})
        if p.endswith("describe"):
            text = str(d.get("text", "")).strip()
            if len(text) < 10:
                return self.send(400, {"error": "Écrivez d'abord quelques mots."})
            try:
                out = "".join(ai.stream(ai.describe_messages(text, str(d.get("context", ""))), 600, ai.REWRITE_MODELS)).strip()
            except Exception:
                traceback.print_exc()
                return self.send(503, {"error": "L'assistant ne répond pas pour l'instant."})
            return self.send(200, {"text": ai.scrub(out)[:800]})
        # legally sensitive questions go to the big model first (the small one got the phone-code rule wrong);
        # the rest uses the small one (user's choice), with the big one as overflow
        msgs = d.get("messages") or []
        last = str((msgs[-1] or {}).get("content", "")) if msgs and isinstance(msgs[-1], dict) else ""
        hot = re.search(r"garde à vue|\bgav\b|t[ée]l[ée]phone|portable|code|d[ée]verrouill|d[ée]bloqu|saisi|plainte|d[ée]lai|avocat|"
                        r"proc[eè]s|tribunal|juge|convoqu|amende|casier|interpell|arrest|perquisi|refus|\bloi|article|texte|sommation|attroupement|manifest|visage|lbd|force", last, re.I)
        gen = ai.stream(ai.chat_messages(d.get("mode"), msgs), 1000, ai.REWRITE_MODELS if hot else None)
        try:
            first = next(gen)
        except StopIteration:
            first = ""
        except Exception:
            traceback.print_exc()
            return self.send(503, {"error": "L'assistant ne répond pas pour l'instant. En cas d'urgence, appelez le 112."})
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            self.wfile.write(first.encode()); self.wfile.flush()
            for chunk in gen:
                self.wfile.write(chunk.encode()); self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            traceback.print_exc()
            try:
                self.wfile.write("\n\n[Réponse interrompue]".encode())
            except Exception:
                pass

    # ---------- search ----------
    def search(self, q, me):
        if limited(self.ip(), "search", 120, 600):
            return self.send(429, {"error": "Trop de recherches, réessayez dans un moment."})
        g = lambda k: (q.get(k) or [""])[0].strip()
        where, args = ["status='published'", "hidden=0", "published<=?"], [time.time() - DELAY_HOURS * 3600]
        try:
            if g("q"):
                like = f"%{g('q')[:60]}%"
                where.append("(text LIKE ? OR place LIKE ?)")
                args += [like, like]
            if g("involved") in INVOLVED:
                where.append("involved=?")
                args.append(g("involved"))
            for t in [x for x in g("tags").split(",") if x in TAGS]:
                where.append("(','||tags||',') LIKE ?")
                args.append(f"%,{t},%")
            if g("from"):
                fr = float(g("from"))
                if not math.isfinite(fr):
                    raise ValueError("from")
                where.append("event_ts>=?")
                args.append(fr)
            if g("to"):
                to = float(g("to"))
                if not math.isfinite(to):
                    raise ValueError("to")
                where.append("event_ts<=?")
                args.append(to)
            near = None
            if g("near"):
                la, lo, rk = [float(x) for x in g("near").split(",")]
                if not (math.isfinite(la) and math.isfinite(lo) and math.isfinite(rk) and -90 <= la <= 90 and -180 <= lo <= 180):
                    raise ValueError("near")
                rk = min(max(rk, 0.5), 300)
                dl = rk / 111 + 0.002
                dn = (rk / 111) / max(0.2, math.cos(math.radians(la))) + 0.002
                where.append("lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?")
                args += [la - dl, la + dl, lo - dn, lo + dn]
                near = (la, lo, rk)
        except ValueError:
            return self.send(400, {"error": "Recherche invalide."})
        with db() as c:
            rows = c.execute(f"SELECT * FROM reports WHERE {' AND '.join(where)} ORDER BY event_ts DESC LIMIT 500", args).fetchall()
            if near:
                # Filter on rounded coordinates only so ?near= cannot act as a sub-100m GPS triangulation oracle
                rows = [r for r in rows if r["lat"] is not None and r["lon"] is not None
                        and haversine(near[0], near[1], round(r["lat"], 3), round(r["lon"], 3)) <= near[2] * 1000]
            return self.send(200, {"reports": [pub(c, r, me) for r in rows]})

    # ---------- threads ----------
    def thread_summary(self, c, t, me):
        author = me["id"] == t["author_id"]
        last = c.execute("SELECT body,created,sender_id FROM messages WHERE thread_id=? ORDER BY created DESC LIMIT 1", (t["id"],)).fetchone()
        unread = c.execute("SELECT COUNT(*) FROM messages WHERE thread_id=? AND sender_id!=? AND read=0", (t["id"], me["id"])).fetchone()[0]
        r = c.execute("SELECT id,event_ts,place,lat,lon,status FROM reports WHERE id=?", (t["report_id"],)).fetchone()
        return {"id": t["id"], "report_id": t["report_id"], "i_am_author": author,
                "other": f"Témoin n°{t['id']}" if author else "Auteur·rice de la vidéo",
                "filmed": bool(t["filmed"]), "closed": bool(t["closed"]), "unread": unread, "updated": t["updated"],
                "last": {"body": last["body"][:140], "created": last["created"], "mine": last["sender_id"] == me["id"]} if last else None,
                "report": {"event_ts": r["event_ts"], "place": r["place"], "lat": round(r["lat"], 3), "lon": round(r["lon"], 3)} if r else None}

    def add_message(self, c, tid, sender, recipient, body, notif_text):
        now = time.time()
        c.execute("INSERT INTO messages(thread_id,sender_id,body,created) VALUES(?,?,?,?)", (tid, sender, body, now))
        c.execute("UPDATE threads SET updated=? WHERE id=?", (now, tid))
        if notif_text and not c.execute("SELECT 1 FROM notifs WHERE user_id=? AND thread_id=? AND read=0", (recipient, tid)).fetchone():
            rid = c.execute("SELECT report_id FROM threads WHERE id=?", (tid,)).fetchone()[0]
            notify(c, recipient, "witness" if notif_text.startswith("Un témoin") else "message", notif_text, report_id=rid, thread_id=tid)


class BoundedThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, RequestHandlerClass, max_conns=MAX_CONNS):
        self._sem = threading.Semaphore(max_conns)
        super().__init__(server_address, RequestHandlerClass)

    def process_request(self, request, client_address):
        if not self._sem.acquire(timeout=2):
            try:
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._sem.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._sem.release()


if __name__ == "__main__":
    init()
    for e in (ENGINES or [None]):
        threading.Thread(target=worker, args=(e,), daemon=True).start()
    threading.Thread(target=live_sweeper, daemon=True).start()
    print(f"Témoin on http://127.0.0.1:{PORT}  (data: {DATA}, engines: {', '.join(h or 'local' for h, _ in ENGINES) or 'local'}, admin {'on' if ADMIN_TOKEN else 'off'}, auto_publish {'on' if AUTO_PUBLISH else 'off'})", flush=True)
    BoundedThreadingHTTPServer((os.environ.get("WB_BIND", "127.0.0.1"), PORT), H).serve_forever()
