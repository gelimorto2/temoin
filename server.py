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
ADMIN_TOKEN = os.environ.get("WB_ADMIN_TOKEN", "")
DELAY_HOURS = float(os.environ.get("WB_DELAY_HOURS", "0"))  # test app: 0. Prod idea: 24
MAX_UPLOAD = 150 * 1024 * 1024
FLAG_HIDE_AT = 3
SIM_METERS, SIM_SECONDS = 300, 90 * 60
SESSION_DAYS = 30
LOGIN_LIMIT = int(os.environ.get("WB_LOGIN_LIMIT", "10")) if os.environ.get("WB_DEV") == "1" else 10   # tests raise it
# not only police: violence at demonstrations / in public space too (2026-11-12)
INVOLVED = {"police_nationale", "gendarmerie", "police_municipale", "crs_bac", "manifestants", "contre_manif", "securite_privee",
            "individus", "autre", "inconnu"}
TAGS = {"interpellation", "coups", "gaz", "lbd", "plaquage", "etranglement", "manifestation", "controle", "insultes",
        "agression", "projectiles", "menaces", "autre"}
INJ = {"non", "oui", "inconnu"}
ROLES = {"temoin", "victime", "trouve"}
FLAG_REASONS = {"visage", "faux", "choquant", "doxx", "autre"}
DEV = os.environ.get("WB_DEV") == "1"  # enables /dev/login (local screenshots only)
PII = re.compile(r"(\+?\d[\d .-]{7,}\d)|([\w.+-]+@[\w-]+\.[\w.-]+)|(https?://\S+)", re.I)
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
_rate = {}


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
    return c


def init():
    with db() as c:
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
                    "ALTER TABLE reports ADD COLUMN src_dur REAL", "ALTER TABLE reports ADD COLUMN orig_warned INTEGER DEFAULT 0", "ALTER TABLE reports ADD COLUMN orig_purge INTEGER DEFAULT 0", "ALTER TABLE reports ADD COLUMN prio REAL", "ALTER TABLE users ADD COLUMN invited_by INTEGER",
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
                    "ALTER TABLE announcements ADD COLUMN place TEXT"):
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


def hash_pw(pw, salt):
    return hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def totp(secret_b32, step):
    key = base64.b32decode(secret_b32)
    d = hmac.new(key, struct.pack(">Q", step), "sha1").digest()
    o = d[-1] & 15
    return "%06d" % ((struct.unpack(">I", d[o:o + 4])[0] & 0x7FFFFFFF) % 1000000)


def totp_verify(secret, code, last_step):
    """Returns the matched step (> last_step) or None. Window +-1 step, replay-protected."""
    code = re.sub(r"\D", "", code or "")
    now = int(time.time() // 30)
    for s in (-1, 0, 1):
        st = now + s
        if st > last_step and hmac.compare_digest(totp(secret, st), code):
            return st
    return None


# ---------- Telegram-only access ----------
# Without a Telegram-made session every request is refused with 401. The only thing a visitor without a session gets is the
# stub page at "/" (itself a 401): inside Telegram its script sends the signed launch data to /auth/telegram, then reloads.
# Still open without a session: /robots.txt, the private share links /s/<token> (for a relative or a lawyer; turn off with
# WB_SHARE_OPEN=0), and moderators using the admin token.
SHARE_OPEN = os.environ.get("WB_SHARE_OPEN", "1") == "1"
SHARE_TTL = 7 * 86400   # a private share link works 7 days, then the author makes a new one
SHARE_PATH = re.compile(r"/s/[\w-]{20,60}(/info|/video)?")
GATE_STUB = ("""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><meta name="color-scheme" content="dark light"><title>401</title>
<style>html,body{margin:0;height:100%;background:#0b0c0e;color:#5c616b;font:15px system-ui,sans-serif}body{display:grid;place-items:center}#m{visibility:hidden}</style>
<script>try{if(localStorage.getItem("wb_theme")==="light"){document.documentElement.style.background="#f7f7f8";}}catch(e){}</script></head>
<body><p id="m">401</p>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<script>(function(){
var m=document.getElementById("m"),W=window.Telegram&&Telegram.WebApp;
function deny(){m.style.visibility="visible"}
if(!W||!W.initData){location.replace("/login");return}
try{if(sessionStorage.getItem("tgTry")==="1")return deny();sessionStorage.setItem("tgTry","1")}catch(e){}
try{W.ready();W.expand()}catch(e){}
fetch("auth/telegram",{method:"POST",headers:{"Content-Type":"application/json"},credentials:"same-origin",body:JSON.stringify({initData:W.initData})})
.then(function(r){if(!r.ok)throw 0;return fetch("./?s=1",{credentials:"same-origin"})})
.then(function(r){if(!r.ok)throw 0;return r.text()})
.then(function(h){document.open();document.write(h);document.close()})
.catch(deny);
})()</script></body></html>""").encode()


# ---------- sign-in: Telegram only ----------
# Accounts are keyed on HMAC(secret, "telegram:<id>") only (older accounts: sha, moved at next sign-in): no email, no name, nothing else is kept.
FINISH = {}   # one-time post-sign-in links: key -> (Set-Cookie headers, expiry)
PUBLIC = os.environ.get("WB_PUBLIC_URL", "https://temoin.eu").rstrip("/")
FAKE_MAIL = os.environ.get("WB_MAIL_FAKE") == "1" and DEV        # tests: mails go to DATA/outbox.jsonl
UA = "Temoin/1.0"


def secret_lines(name):
    f = ROOT / name
    try:
        return [l.strip() for l in f.read_text().splitlines() if l.strip()]
    except OSError:
        return []


# ---------- Telegram Mini App login ----------
# The bot token lives in .tg-bot-token (one line). The Mini App hands us Telegram's signed initData; we check the signature,
# then the account is keyed on sha("telegram:<id>") only: no name, no @username, no phone number is read or kept.
# Optional .tg-allow: one Telegram id per line; when it exists and is not empty, only those ids may sign in.
TG_MAX_AGE = 86400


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
        if time.time() - int(d.get("auth_date", "0")) > TG_MAX_AGE:
            return None
        uid = int(json.loads(d.get("user", "{}")).get("id"))
    except (ValueError, TypeError, json.JSONDecodeError):
        return None
    allow = {l for l in secret_lines(".tg-allow") if l.isdigit()}
    if allow and str(uid) not in allow:
        return None
    return uid

def _pepper():
    """Secret mixed into every account key, kept next to the code (not in the database, not in the NAS backup):
    a copy of the database alone no longer gives the Telegram ids, emails or pseudos back by trying them all."""
    f = ROOT / ".key-pepper"
    try:
        v = f.read_text().strip()
    except OSError:
        v = ""
    if not v:
        v = secrets.token_hex(32)
        f.write_text(v)
        os.chmod(f, 0o600)
    return bytes.fromhex(v)


PEPPER = _pepper()


def akey(t):
    return hmac.new(PEPPER, t.encode(), hashlib.sha256).hexdigest()


def find_acct(c, new, old, email_only=False):
    """Account by key. Accounts made before the keyed hash have sha(...): found by it once, then moved to the new key."""
    cond = "(provider='email' AND provider_key=?) OR alt_key=?" if email_only else "provider_key=? OR alt_key=?"
    u = c.execute(f"SELECT * FROM users WHERE {cond}", (new, new)).fetchone()
    if u or not old:
        return u
    u = c.execute(f"SELECT * FROM users WHERE {cond}", (old, old)).fetchone()
    if not u:
        return None
    if u["provider_key"] == old:
        c.execute("UPDATE users SET provider_key=? WHERE id=?", (new, u["id"]))
    if u["alt_key"] == old:
        c.execute("UPDATE users SET alt_key=? WHERE id=?", (new, u["id"]))
    try:   # a moderator listed by the old key keeps the role
        f = ROOT / ".admins-tg"
        lines = f.read_text().splitlines()
        if old in [l.strip().lower() for l in lines]:
            f.write_text("\n".join(new if l.strip().lower() == old else l for l in lines) + "\n")
    except OSError:
        pass
    return c.execute("SELECT * FROM users WHERE id=?", (u["id"],)).fetchone()


def admin_emails():
    """Moderators: email+password accounts listed in ~/witness-board/.admins (one per line). Their 2FA protects the role."""
    return {l.lower() for l in secret_lines(".admins")} | {e.strip().lower() for e in os.environ.get("WB_ADMIN_EMAILS", "").split(",") if e.strip()}


# ---------- web sign-in (phones in a normal browser): Telegram login button (same account as the bot) or email + password ----------
# An email account is keyed on sha("email:<address>") only: the address itself is never stored, nothing is sent to it, nothing is verified.
EMAIL_RE = re.compile(r"[^@\s]{1,64}@[^@\s]{1,190}")


PSEUDO_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{2,23}")


def legacy_login_key(raw):
    v = str(raw or "").strip().lower()
    if "@" in v:
        return sha("email:" + v) if EMAIL_RE.fullmatch(v) and len(v) <= 254 else None
    return sha("pseudo:" + v) if PSEUDO_RE.fullmatch(v) else None


def login_key(raw):
    """Login identifier -> account key, or None. An email gives sha("email:<address>"), a pseudo gives sha("pseudo:<name>"):
    in both cases only the hash is kept, never the address or the pseudo."""
    v = str(raw or "").strip().lower()
    if "@" in v:
        return akey("email:" + v) if EMAIL_RE.fullmatch(v) and len(v) <= 254 else None
    return akey("pseudo:" + v) if PSEUDO_RE.fullmatch(v) else None


def pw_hash(pw, salt):
    return hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


_DUMMY_SALT = os.urandom(16)


def tg_widget_id(q):
    """Telegram Login Widget redirect (query string) -> Telegram user id, or None (bad signature / older than a day)."""
    token = tg_token()
    d = {k: v[0] for k, v in q.items() if v}
    got = d.pop("hash", "")
    if not token or not got or len(d) > 12 or not d.get("id", "").isdigit():
        return None
    check = "\n".join(f"{k}={v}" for k, v in sorted(d.items()))
    key = hashlib.sha256(token.encode()).digest()
    if not hmac.compare_digest(hmac.new(key, check.encode(), hashlib.sha256).hexdigest(), got):
        return None
    try:
        if time.time() - int(d.get("auth_date", "0")) > 86400:
            return None
    except ValueError:
        return None
    return int(d["id"])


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
.or{display:flex;align-items:center;gap:12px;color:var(--mut);font-size:13px;margin:26px 0 16px}.or:before,.or:after{content:"";flex:1;height:1px;background:var(--line)}
.note{font-size:13px;color:var(--mut);margin-top:14px}
#tg{display:flex;justify-content:center;min-height:40px}
</style></head><body><main>
<h1>Témoin<i>.</i></h1><p>Filmez, c'est à l'abri. Connectez-vous pour continuer.</p>
<div class="tabs" role="group"><button id="t1" aria-pressed="true" type="button">Connexion</button><button id="t2" aria-pressed="false" type="button">Créer un compte</button></div>
<form id="f" autocomplete="on">
<label for="em">Email ou pseudo</label><input id="em" type="text" inputmode="email" autocapitalize="none" autocorrect="off" spellcheck="false" autocomplete="username" required maxlength="254">
<label for="pw">Mot de passe</label><input id="pw" type="password" autocomplete="current-password" required minlength="8" maxlength="200">
<button class="btn" id="go" type="submit">Se connecter</button><div id="e" role="alert"></div>
<p class="note" id="n2" hidden>Email ou pseudo, au choix. Avec un pseudo, rien de personnel n'est demandé. Rien n'est envoyé ni vérifié, et l'identifiant n'est pas conservé (seulement une empreinte). Pas de récupération possible : si vous perdez le mot de passe, le compte est perdu.</p>
</form>
__TG__
<script>
var reg=false,f=document.getElementById("f"),e=document.getElementById("e");
function mode(r){reg=r;document.getElementById("t1").setAttribute("aria-pressed",!r);document.getElementById("t2").setAttribute("aria-pressed",r);
document.getElementById("go").textContent=r?"Créer mon compte":"Se connecter";document.getElementById("n2").hidden=!r;
document.getElementById("pw").autocomplete=r?"new-password":"current-password";e.textContent=""}
document.getElementById("t1").onclick=function(){mode(false)};document.getElementById("t2").onclick=function(){mode(true)};
if(/[?&]e=1/.test(location.search))e.textContent="Connexion Telegram refusée. Réessayez.";
f.onsubmit=function(ev){ev.preventDefault();var b=document.getElementById("go");b.disabled=true;e.textContent="";
fetch(reg?"auth/web-register":"auth/web-login",{method:"POST",headers:{"Content-Type":"application/json"},credentials:"same-origin",
body:JSON.stringify({email:document.getElementById("em").value.trim(),password:document.getElementById("pw").value})})
.then(function(r){return r.json().then(function(j){return[r.ok,j]})})
.then(function(x){if(x[0])location.replace("/");else{e.textContent=x[1].error||"Impossible de se connecter.";b.disabled=false}})
.catch(function(){e.textContent="Réseau indisponible. Réessayez.";b.disabled=false})};
</script><a href="https://github.com/gelimorto2/temoin" target="_blank" rel="noopener" style="display:block;margin-top:22px;text-align:center;font-size:13px;color:inherit">Code ouvert : vérifie-le sur GitHub</a>
</main></body></html>"""


def login_page():
    bot = (secret_lines(".tg-bot-name") or [""])[0].lstrip("@")
    tg = ('<div class="or">ou</div><div id="tg"><script async src="https://telegram.org/js/telegram-widget.js?22" data-telegram-login="%s" '
          'data-size="large" data-radius="0" data-auth-url="/auth/telegram-web" data-userpic="false"></script></div>'
          '<p class="note" style="text-align:center">Même compte que dans le bot Telegram.</p>') % html_esc(bot) if bot and tg_token() else ""
    if bot:
        tg += '<p class="note" style="text-align:center"><b>Bot Telegram disponible</b> : <a href="https://t.me/%s" style="color:inherit">@%s</a></p>' % (html_esc(bot), html_esc(bot))
    try:
        page = (ROOT / "login.html").read_text()   # the Témoin landing look; LOGIN_HTML is the plain fallback
    except OSError:
        page = LOGIN_HTML
    return page.replace("__TG__", tg).replace("__BOT__", html_esc(bot or "temoinsbot")).encode()


DL_TTL = 600   # a download link lives 10 minutes: Telegram fetches it itself, without the session cookie


def dl_sig(rid, v, exp):
    key = hashlib.sha256(b"dl-v1:" + (tg_token() or ADMIN_TOKEN or "dev").encode()).digest()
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
        r = c.execute("SELECT status,keep_original,media_kind FROM reports WHERE id=?", (rid,)).fetchone()
    if not r:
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
    """Telegram moderators: ~/witness-board/.admins-tg, one per line = the account key (sha256 of "telegram:<id>"), or the numeric Telegram id."""
    out = set()
    for l in secret_lines(".admins-tg"):
        if l.isdigit():
            out.add(akey(f"telegram:{l}"))
            out.add(hashlib.sha256(f"telegram:{l}".encode()).hexdigest())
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


_dev_seen = {}


def device_hash(headers):
    """X-Device: a random id made by the app (APK: Android's per-app device id). Best effort: clearing the app makes a new one."""
    d = headers.get("X-Device", "")
    return sha("dev:" + d) if re.fullmatch(r"[A-Za-z0-9_-]{16,64}", d) else None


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


def b64url_sha(v):
    return base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()


def smtp_conf():
    s = secret_lines(".smtp")   # host, port, user, app password, from
    return s if len(s) >= 5 else None


def send_mail(to, subject, text):
    if FAKE_MAIL:
        with open(DATA / "outbox.jsonl", "a") as f:
            f.write(json.dumps({"to": to, "subject": subject, "text": text, "ts": time.time()}) + "\n")
        return True
    conf = smtp_conf()
    if not conf:
        return False
    import smtplib, ssl
    from email.message import EmailMessage
    from email.utils import formataddr, make_msgid
    host, port, user, pw, frm = conf[0], int(conf[1]), conf[2], conf[3], conf[4]
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = formataddr(("Témoin", frm)), to, subject
    m["Message-ID"] = make_msgid(domain=frm.split("@")[-1])
    m.set_content(text)
    try:
        ctx = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as s:
                s.login(user, pw); s.send_message(m)
        else:
            with smtplib.SMTP(host, port, timeout=20) as s:
                s.starttls(context=ctx); s.login(user, pw); s.send_message(m)
        return True
    except Exception as e:   # never log the server's answer: it can echo credentials
        print(f"[mail] send failed: {type(e).__name__}", flush=True)
        return False


MAIL_TEXT = {"confirm": ("Votre code Témoin : {code}", "Votre code pour créer votre compte Témoin : {code}\n\n"),
             "login": ("Votre code Témoin : {code}", "Votre code de connexion à Témoin : {code}\n\n"),
             "reset": ("Réinitialiser votre mot de passe Témoin : {code}", "Votre code pour choisir un nouveau mot de passe Témoin : {code}\n\n")}


def mail_code(c, user, purpose, resend=False):
    """Sends a fresh 6-digit code. Limits per address (1/min, 6/h) so nobody can use the app to flood a mailbox.
    Returns None when a code is on its way (or one sent < 1 min ago is still valid), else an error message."""
    addr, now = user["email"], time.time()
    r = c.execute("SELECT expires, tries FROM email_codes WHERE user_id=? AND purpose=?", (user["id"], purpose)).fetchone()
    if r and r["tries"] < 5 and now - (r["expires"] - 600) < 60:
        return "Un code vient d'être envoyé. Attendez une minute avant d'en redemander un." if resend else None
    sent = c.execute("SELECT COUNT(*) FROM mail_log WHERE addr=? AND ts>?", (sha(addr), now - 3600)).fetchone()[0]
    if sent >= 6:
        return "Trop de codes envoyés à cette adresse. Réessayez dans une heure."
    code = "%06d" % secrets.randbelow(10 ** 6)
    subj, body = MAIL_TEXT[purpose]
    if not send_mail(addr, subj.format(code=code), body.format(code=code) +
                     "Il est valable 10 minutes. Ne le donnez à personne : l'équipe Témoin ne vous le demandera jamais.\n"
                     "Si vous n'avez rien demandé, ignorez ce message.\n"):
        return "L'envoi de l'email a échoué. Réessayez plus tard."
    c.execute("DELETE FROM mail_log WHERE ts<?", (now - 86400,))   # writes only after the (slow) SMTP call
    c.execute("INSERT INTO mail_log VALUES(?,?)", (sha(addr), now))
    c.execute("INSERT OR REPLACE INTO email_codes VALUES(?,?,?,?,0)", (user["id"], purpose, sha(f"{user['id']}:{purpose}:{code}"), now + 600))
    return None


def mail_code_ok(c, user, purpose, code):
    code = re.sub(r"\D", "", code or "")
    r = c.execute("SELECT * FROM email_codes WHERE user_id=? AND purpose=?", (user["id"], purpose)).fetchone()
    if not r or r["expires"] < time.time() or r["tries"] >= 5:
        return False
    if hmac.compare_digest(r["code_hash"], sha(f"{user['id']}:{purpose}:{code}")):
        c.execute("DELETE FROM email_codes WHERE user_id=? AND purpose=?", (user["id"], purpose))
        return True
    c.execute("UPDATE email_codes SET tries=tries+1 WHERE user_id=? AND purpose=?", (user["id"], purpose))
    return False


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


WB_DEV_NOBOT = os.environ.get("WB_DEV") == "1" and os.environ.get("WB_NOBOT_TEST") != "1"   # dev/test servers skip the bot check unless asked
SIGNAL_TTL = 60 * 60
SIGNAL_KINDS = ("police", "violence", "arrest", "fire", "accident", "other", "medical", "medic", "gas", "help")


BOT_UA = re.compile(r"curl|wget|python|requests|httpx|aiohttp|scrapy|bot\b|spider|crawl|headless|phantom|selenium|java/|go-http|libwww|okhttp/[0-3]\.|axios|node-fetch", re.I)


def limited(ip, key, n, per):
    now = time.time()
    k = (ip, key)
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
    return 2 * R * math.asin(math.sqrt(a))


def assign_group(c, rid, lat, lon, ts):
    dl = SIM_METERS / 111000
    dn = dl / max(0.2, math.cos(math.radians(lat)))
    rows = c.execute(
        "SELECT id,group_id,lat,lon,event_ts FROM reports WHERE id!=? AND status!='failed' AND hidden=0 "
        "AND ABS(event_ts-?)<=? AND lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?",
        (rid, ts, SIM_SECONDS, lat - dl, lat + dl, lon - dn, lon + dn)).fetchall()
    gids = {r["group_id"] or r["id"] for r in rows if haversine(lat, lon, r["lat"], r["lon"]) <= SIM_METERS}
    gid = min(gids | {rid})
    if gids:
        c.execute(f"UPDATE reports SET group_id=? WHERE group_id IN ({','.join('?' * len(gids))}) OR id=?", (gid, *gids, rid))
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
    import subprocess
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(fp)],
                             capture_output=True, text=True, timeout=30).stdout.strip()
        d = float(out)
        return d if d > 0.5 else None   # still images report ~0.04 s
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
# engines.conf in the DATA folder (data-real/ for the real server, so the test server never uses them): one engine per line, "user@host [ssh jump host]". Read at start, so it survives
# restart-real.sh (which only copies WB_* variables). Without the file: WB_ENGINE_HOST / WB_ENGINE_JUMP as before.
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
        ok = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", *jumps, host,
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
    import subprocess
    jump = ["-J", jump_host] if jump_host else []
    ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", *jump, host]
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
        run(["scp", "-q", "-o", "ConnectTimeout=10", *jump, str(src), f"{host}:{jd}/in"])
        r = run(ssh + [f"cd ~/wb-test && nice -n 10 .venv/bin/python -I engine_cli.py jobs/{rid}/in jobs/{rid}/{rid}"])
        info = json.loads(r.stdout.strip().splitlines()[-1])
        run(["scp", "-q", "-o", "ConnectTimeout=10", *jump, f"{host}:{jd}/{rid}.*", str(MEDIA) + "/"])
        return info["kind"], info["n"]
    finally:
        try:
            run(ssh + [f"rm -rf {jd}"])
        except Exception:
            pass


def worker(engine=None):
    """One thread per engine machine (or one local thread), all taking jobs from the same queue."""
    host, jump = engine or (None, None)
    if not host:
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
            c.execute("UPDATE reports SET proc_started=? WHERE id=?", (t0, rid))
            row = c.execute("SELECT src_dur FROM reports WHERE id=?", (rid,)).fetchone()
        src_dur = row["src_dur"] if row else None
        try:
            if host:
                kind, n = remote_process(rid, src, host, jump)
            else:
                kind, _, _, n = blur.process(str(src), str(MEDIA / str(rid)))
            dur = None
            if kind == "video":
                try:
                    import subprocess
                    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                                str(MEDIA / f"{rid}.mp4")], capture_output=True, text=True, check=True).stdout.strip())
                except Exception:
                    dur = None
            with db() as c:
                c.execute("UPDATE reports SET media_kind=?, duration=? WHERE id=?", (kind, dur, rid))
            print(f"[processed] report {rid}: {kind}, {n} face boxes censored{' on ' + host if host else ''}", flush=True)
            with db() as c:
                purge = c.execute("SELECT orig_purge FROM reports WHERE id=?", (rid,)).fetchone()
            if not (purge and purge[0]):   # blurred only because the original is being deleted: no AI call (limited quota)
                print(f"[ai review] report {rid}: {review_report(rid)}", flush=True)   # before 'review' so the author sees the verdict at once
            with db() as c:
                c.execute("UPDATE reports SET status='review' WHERE id=? AND status='processing'", (rid,))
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
                if "ffprobe" in str(e) or "Invalid data" in str(e) or "moov atom" in str(e):
                    e = RuntimeError("Vidéo illisible (fichier vide ou abîmé)")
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
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                                       capture_output=True, text=True, check=True).stdout.strip())
        except Exception:
            dur = 3.0
        ts = [dur * f for f in (0.15, 0.5, 0.85)]
    else:
        src, ts = MEDIA / f"{rid}.jpg", [None]
    out = []
    for t in ts:
        cmd = ["ffmpeg", "-v", "error", *(["-ss", f"{t:.2f}"] if t is not None else []), "-i", str(src),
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
        c.execute("UPDATE reports SET ai_json=?, ai_verdict=?, ai_text=? WHERE id=?", (json.dumps(a) if a else None, v, sha(text), rid))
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
    return {"id": x["id"], "body": x["body"], "created": x["created"], "name": (x["pseudo"] or "Témoin") if x["avatar_public"] else "Anonyme",
            "author": x["user_id"] == owner, "mine": x["user_id"] == me["id"], "hidden": bool(x["hidden"]),
            "can_delete": mod or me["id"] in (x["user_id"], owner)}


def do_publish(c, r):
    c.execute("UPDATE reports SET status='published', published=? WHERE id=?", (time.time(), r["id"]))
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
# The engine is the bottleneck and most dossiers are never published: when this is on, a new video is NOT blurred at
# upload. Its original is kept private (owner only, like lives) and blurred only when the owner asks to publish.
# Imported originals are deleted once the video is published (lives keep theirs, as before).
def settings():
    try:
        return json.loads((DATA / "settings.json").read_text())
    except (OSError, ValueError):
        return {}


PLAY_V = {"h264", "vp8", "vp9", "av1"}
PLAY_I = {"mjpeg": "jpg", "png": "png", "webp": "webp"}


def browser_copy_ext(fp):
    """Extension to keep the original under, if a phone browser can play it as is; None otherwise (HEVC, HEIC...)."""
    import subprocess
    try:
        info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(fp)],
                                         capture_output=True, text=True, timeout=60, check=True).stdout)
    except Exception:
        return None
    vs = [x for x in info.get("streams", []) if x.get("codec_type") == "video"]
    if not vs:
        return None
    codec, fmt = vs[0].get("codec_name", ""), info.get("format", {}).get("format_name", "")
    if codec in PLAY_I and float(info.get("format", {}).get("duration") or 0) < 0.5:
        return PLAY_I[codec]
    if codec in PLAY_V:
        return "webm" if "webm" in fmt or "matroska" in fmt else "mp4" if "mp4" in fmt or "mov" in fmt else None
    return None


def private_thumb(rid, src):
    """Small preview of the UNBLURRED original, for the owner's list only. Photos and very short clips have no frame
    at 0.5 s (ffmpeg then writes nothing without failing): fall back to the first frame."""
    import subprocess
    out = PTHUMB / f"{rid}.jpg"
    for seek in (["-ss", "0.5"], []):
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", *seek, "-i", str(src), "-frames:v", "1", "-vf", "scale=480:-2", str(out)],
                           capture_output=True, timeout=60)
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
    shutil.move(str(src), str(dst))   # originals/ lives on the NAS: a plain rename fails across disks ("Invalid cross-device link")
    private_thumb(rid, dst)
    kind = "image" if ext in ("jpg", "png", "webp") else "video"
    with db() as c:
        c.execute("UPDATE reports SET status='review', keep_original=1, orig_until_publish=1, media_kind=?, src_dur=? WHERE id=?",
                  (kind, probe_duration(dst) if kind == "video" else None, rid))
    return True


def live_finish(rid, auto=False):
    """Assembles the received chunks (contiguous from 0), keeps a private original, queues censoring."""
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


def prepare_from_original(rid, orig):
    """MediaRecorder files have no duration/index: remux (no re-encode) so the censoring engine can read them.
    The kept original stays byte-for-byte what the phone sent."""
    import shutil, subprocess
    tmp = UP / f"{rid}.fix{orig.suffix}"
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-fflags", "+genpts", "-i", str(orig), "-c", "copy", str(tmp)],
                       check=True, capture_output=True, timeout=600)
        tmp.rename(UP / f"{rid}.orig")
    except Exception:
        tmp.unlink(missing_ok=True)
        shutil.copyfile(orig, UP / f"{rid}.orig")


ORIG_DAYS = 7   # an unblurred original stays on the server 7 days (the author is warned the day before), then only the blurred copy remains


def orig_sweeper():
    """Every 15 min: warn on day 6, then on day 7 blur what was never blurred and delete the unblurred original."""
    while True:
        time.sleep(900)
        try:
            now, started = time.time(), 0
            with db() as c:
                rows = c.execute("SELECT * FROM reports WHERE created<? AND status NOT IN ('live','awaiting_media','processing')",
                                 (now - (ORIG_DAYS - 1) * 86400,)).fetchall()
            for r in rows:
                rid = r["id"]
                kept = [f for f in ORIG.glob(f"{rid}.*") if f.is_file()]
                if not kept:
                    continue
                if now - r["created"] < ORIG_DAYS * 86400:
                    if not r["orig_warned"]:
                        with db() as c:
                            notify(c, r["user_id"], "orig", "L'original non flouté de votre vidéo sera supprimé du serveur demain. "
                                   "Téléchargez-le maintenant si vous en avez besoin (plainte, avocat·e).", report_id=rid)
                            c.execute("UPDATE reports SET orig_warned=1 WHERE id=?", (rid,))
                    continue
                if r["status"] == "review" and not blurred_ready(rid) and not r["orig_purge"]:
                    if started < 3:   # make the blurred copy first (a few at a time); deleted on a later pass
                        prepare_from_original(rid, kept[0])
                        with db() as c:
                            c.execute("UPDATE reports SET status='processing', orig_purge=1 WHERE id=?", (rid,))
                        enqueue(rid)
                        started += 1
                    continue
                for f in kept + [PTHUMB / f"{rid}.jpg"]:
                    f.unlink(missing_ok=True)
                with db() as c:
                    c.execute("UPDATE reports SET keep_original=0, orig_until_publish=0 WHERE id=?", (rid,))
                print(f"[orig] report {rid}: unblurred original deleted after {ORIG_DAYS} days", flush=True)
        except Exception:
            traceback.print_exc()


def live_sweeper():
    while True:
        time.sleep(30)
        try:
            with db() as c:
                rows = c.execute("SELECT id FROM reports WHERE status='live' AND live_last < ?", (time.time() - LIVE_IDLE,)).fetchall()
            for r in rows:
                print(f"[live] auto-finish {r['id']}: {live_finish(r['id'], auto=True)} chunks", flush=True)
        except Exception:
            traceback.print_exc()


def check_fields(d, partial=False):
    """Validates report fields. Returns a dict of columns to set (only the given ones when partial)."""
    out = {}
    if not partial or "lat" in d or "lon" in d:
        lat, lon = float(d["lat"]), float(d["lon"])
        if not (-22 <= lat <= 52) or not (-180 <= lon <= 180):  # France + DOM-TOM
            raise ValueError("coords")
        out.update(lat=lat, lon=lon)
    if not partial or "event_ts" in d:
        ts = float(d["event_ts"])
        if ts > time.time() + 300 or ts < time.time() - 2 * 365 * 86400:
            raise PermissionError("Date invalide.")
        out["event_ts"] = ts
    if not partial or "text" in d:
        text = str(d.get("text", "")).strip()[:800]
        if 0 < len(text) < 10:
            raise PermissionError("Décrivez ce que vous avez vu (10 caractères minimum), ou laissez vide pour l'instant.")
        if PII.search(text):
            raise PermissionError("Retirez numéros de téléphone, emails et liens.")
        out["text"] = text
    if not partial or "place" in d:
        place = str(d.get("place", "")).strip()[:80]
        if PII.search(place):
            raise PermissionError("Retirez numéros de téléphone, emails et liens.")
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
    if r["group_id"]:
        sim = c.execute("SELECT COUNT(*) FROM reports WHERE group_id=? AND id!=? AND status='published' AND hidden=0",
                        (r["group_id"], r["id"])).fetchone()[0]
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
        d["ai_verdict"], d["ai_stale"] = r["ai_verdict"], bool(r["ai_verdict"]) and r["ai_text"] != sha(r["text"] or "")
        d["original"] = bool(r["keep_original"]) and any(f.is_file() for f in ORIG.glob(f"{r['id']}.*"))
        d["blurred"] = blurred_ready(r["id"]) if r["status"] in ("review", "moderation", "published", "rejected") else False
        d["pthumb"] = (PTHUMB / f"{r['id']}.jpg").exists()
        d["live"] = bool(r["live_cid"])
        d["mod_note"] = r["mod_note"]
        d["offtopic"], d["appeal"] = bool(r["offtopic"]), bool(r["appeal"])
        d["shares"] = c.execute("SELECT COUNT(*) FROM shares WHERE report_id=? AND revoked=0 AND created>?", (r["id"], time.time() - SHARE_TTL)).fetchone()[0]
        d["exact"] = [r["lat"], r["lon"]]
        if r["status"] == "processing":
            left, ahead = eta(c, r)
            d["eta"], d["queue_ahead"], d["src_dur"] = round(left), ahead, r["src_dur"]
            d["eta_total"] = round(time.time() - (r["queued_at"] or time.time()) + left)
    return d


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    # --- plumbing
    def send(self, code, obj, ctype="application/json", extra=None):
        body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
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
        if n > (200_000 if urlparse(self.path).path in ("/api/account/profile", "/api/account/avatar") else 20000):
            raise ValueError("too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def origin_ok(self):
        o = self.headers.get("Origin")
        return not o or urlparse(o).netloc == self.headers.get("Host")

    def ip(self):
        peer = self.client_address[0]
        if peer == "192.168.0.246":   # reverse proxy on the LAN: every remote visitor would otherwise share one rate-limit bucket
            return self.headers.get("X-Real-IP") or peer
        if peer == "127.0.0.1":   # cloudflared (Cloudflare Tunnel) runs on this box and sets the visitor address itself
            return self.headers.get("CF-Connecting-IP") or peer
        return peer

    def user(self):
        ck = self.headers.get("Cookie", "")
        m = re.search(r"wb_session=([\w-]+)", ck)
        if not m:
            return None
        with db() as c:
            return c.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>?",
                             (sha(m.group(1)), time.time())).fetchone()

    def start_session(self, uid):
        tok = secrets.token_urlsafe(32)
        with db() as c:
            c.execute("INSERT INTO sessions VALUES(?,?,?)", (sha(tok), uid, time.time() + SESSION_DAYS * 86400))
        return [("Set-Cookie", f"wb_session={tok}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SESSION_DAYS * 86400}" + ("; Secure" if PUBLIC.startswith("https") else ""))]

    def finish_link(self, cookies):
        """Sign-in by fetch() can lose its cookie on iPhone (Safari / in-app browsers): hand the same cookie again on a real page navigation."""
        now = time.time()
        for k in [k for k, v in FINISH.items() if v[1] < now]:
            FINISH.pop(k, None)
        k = secrets.token_urlsafe(18)
        FINISH[k] = (cookies, now + 120)
        return "/auth/finish?k=" + k

    def redirect(self, loc, extra=()):
        self.send_response(302)
        self.send_header("Location", loc)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()

    def ban_gate(self, me):
        """Returns a ban dict if this account or device is banned. Also remembers which devices an account uses."""
        dev = device_hash(self.headers)
        with db() as c:
            if me and dev and _dev_seen.get((me["id"], dev), 0) < time.time() - 600:
                _dev_seen[(me["id"], dev)] = time.time()
                c.execute("INSERT OR REPLACE INTO devices VALUES(?,?,?)", (me["id"], dev, time.time()))
            return active_ban(c, me, dev)

    def admin_ok(self, q):
        if ADMIN_TOKEN and secrets.compare_digest(self.headers.get("X-Admin-Token", ""), ADMIN_TOKEN):   # never ?t= (it ends up in logs and history)
            return True
        return is_admin(self.user())

    # --- GET
    def gate_open(self, p, q):
        """True when a visitor with no session may still have this path."""
        if p == "/robots.txt" or (SHARE_OPEN and SHARE_PATH.fullmatch(p)) or (DEV and p.startswith("/dev/")) or dl_valid(p, q) or p in ("/login", "/auth/telegram-web", "/auth/finish", "/fonts/barlow-condensed-600.woff2", "/fonts/barlow-condensed-700.woff2", "/icons/favicon.svg", "/style.css"):
            return True
        return self.admin_ok(q)

    def gate_refuse(self, p):
        hdr = [("WWW-Authenticate", 'Telegram realm="Temoin"'), ("X-Robots-Tag", "noindex, nofollow")]
        if p in ("/", "/index.html"):
            return self.send(401, GATE_STUB, "text/html; charset=utf-8", extra=hdr)
        return self.send(401, {"error": "Telegram requis."}, extra=hdr)

    def via_http(self):
        """Request came through Cloudflare over plain http: the Secure session cookie would be dropped, so sign-in loops."""
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            return False
        v = (self.headers.get("CF-Visitor", "") + " " + self.headers.get("X-Forwarded-Proto", "")).lower()
        return '"http"' in v or v.strip() == "http"

    def to_https(self):
        self.send_response(308)
        self.send_header("Location", "https://" + (self.headers.get("Host") or "temoin.eu").split(":")[0] + self.path)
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
            r = c.execute("SELECT id FROM users WHERE friend_code=?", (m.group(1),)).fetchone()   # same connection as the INSERT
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
            return self.redirect("/", extra=[("Set-Cookie", f"wb_ref={p[3:].upper()}; SameSite=Lax; Path=/; Max-Age=2592000" + ("; Secure" if PUBLIC.startswith("https") else ""))])
        if not self.user() and not self.gate_open(p, q):
            return self.gate_refuse(p)
        if p == "/login":
            if self.user():
                return self.redirect("/")
            return self.send(200, login_page(), "text/html; charset=utf-8", extra=[("Cache-Control", "no-store"), ("X-Robots-Tag", "noindex, nofollow")])
        if p == "/auth/finish":   # one-time link right after an email sign-in: sets the session cookie on a normal navigation
            ent = FINISH.pop((q.get("k") or [""])[0], None)
            if not ent or ent[1] < time.time():
                return self.redirect("/login" if not self.user() else "/")
            return self.redirect("/", extra=ent[0])
        if p == "/auth/telegram-web":   # Telegram Login Widget landing: same account as the bot (key sha("telegram:<id>"))
            if limited(self.ip(), "tg-login", 20, 600):
                return self.send(429, {"error": "Trop d'essais."})
            tid = tg_widget_id(q)
            if tid is None:
                return self.redirect("/login?e=1")
            with db() as c:
                u = find_acct(c, akey(f"telegram:{tid}"), sha(f"telegram:{tid}"))
                if u and active_ban(c, u, None):
                    return self.redirect("/login?e=1")
                uid = u["id"] if u else c.execute("INSERT INTO users(provider,provider_key,totp_ok,created) VALUES('telegram',?,1,?)",
                                                  (akey(f"telegram:{tid}"), time.time())).lastrowid
                if not u:
                    self.ref_new(uid, c)
            return self.redirect("/", extra=self.start_session(uid))
        me = self.user() if p.startswith(("/api", "/media", "/thumb", "/original", "/pthumb", "/favatar", "/ravatar")) else None
        if p == "/api/status":   # announcements + scheduled maintenance: the app keeps a copy for offline use
            with db() as c:
                return self.send(200, status_payload(c))
        if p.startswith(("/api", "/media", "/thumb", "/original", "/pthumb", "/ravatar")):
            b = self.ban_gate(me)
            if b:
                return self.send(403, {"error": "Accès suspendu.", "ban": b})
        # An account is required. Still open: status/me, sign-in routes, private share links (/s/, for a relative or a lawyer),
        # and moderators using the admin token.
        if not me and (p.startswith(("/api/", "/media/", "/thumb/", "/ravatar/")) and p not in ("/api/status", "/api/me")) and not self.admin_ok(q):
            return self.send(401, {"error": "Connexion requise."})
        if p == "/api/me":
            auth = {"telegram": bool(tg_token()), "bot": (secret_lines(".tg-bot-name") or [""])[0].lstrip("@")}
            if not me:
                return self.send(200, {"user": None, "auth": auth})
            with db() as c:
                un = c.execute("SELECT COUNT(*) FROM notifs WHERE user_id=? AND read=0", (me["id"],)).fetchone()[0]
            who = {"email": me["email"], "provider": me["provider"], "mfa": None if me["provider"] else (me["mfa"] or "totp"),
                   "avatar_public": bool(me["avatar_public"]), "has_avatar": bool(me["avatar_public"]) and (AVATARS / f"{me['id']}.jpg").exists(), "has_login": me["provider"] == "email" or bool(me["alt_key"] and me["pwhash"]), "pseudo": me["pseudo"], "onboarded": bool(me["onboarded"] or me["pseudo"])}
            with db() as c:   # personal invite link /r/<code> and how many people joined with it
                code = me["friend_code"]
                if not code:
                    code = secrets.token_hex(4).upper()
                    c.execute("UPDATE users SET friend_code=? WHERE id=?", (code, me["id"]))
                who["ref"], who["invites"] = code, invites(c, me["id"])
                who["ref_step"], who["ref_max"] = REF_STEP, REF_MAX
            with db() as c:   # the first 200 accounts: "Témoin fondateur" on their profile (a small thank-you, nothing else)
                rank = c.execute("SELECT COUNT(*) FROM users WHERE id<=?", (me["id"],)).fetchone()[0]
            if rank <= 200:
                who["founder"] = rank
            if is_admin(me):
                with db() as c:
                    who["admin"] = c.execute("SELECT COUNT(*) FROM reports WHERE status='moderation' OR (flags>0 AND status='published')").fetchone()[0]
            return self.send(200, {"user": who, "unread": un, "auth": auth, "storage": {"used": unpublished_bytes(me["id"]), "limit": STORAGE_LIMIT}})
        if p == "/api/reports":
            return self.search(q, me)
        if p == "/api/signals":   # quick pins reported from the camera screen: shown on the map for SIGNAL_TTL seconds, nobody's name attached
            with db() as c:
                c.execute("DELETE FROM signals WHERE created<?", (time.time() - 7200,))
                rows = c.execute("SELECT id,user_id,kind,lat,lon,created FROM signals WHERE created>? ORDER BY id DESC LIMIT 300", (time.time() - SIGNAL_TTL,)).fetchall()
            out = []
            for r in rows:   # "confirmé" = how many different people reported the same thing within 300 m (names never sent)
                who = {x["user_id"] for x in rows if x["kind"] == r["kind"] and haversine(r["lat"], r["lon"], x["lat"], x["lon"]) <= 300}
                out.append({"id": r["id"], "kind": r["kind"], "lat": r["lat"], "lon": r["lon"], "created": r["created"], "n": len(who)})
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
                    code = secrets.token_hex(4).upper()
                    c.execute("UPDATE users SET friend_code=? WHERE id=?", (code, me["id"]))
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
            with db() as c:
                rows = c.execute("SELECT r.* FROM likes l JOIN reports r ON r.id=l.report_id WHERE l.user_id=? AND r.status='published' "
                                 "AND r.hidden=0 ORDER BY l.created DESC", (me["id"],)).fetchall()
                return self.send(200, {"reports": [pub(c, r, me) for r in rows]})
        if p == "/api/stats":
            with db() as c:
                w = time.time() - 7 * 86400
                n7 = c.execute("SELECT COUNT(*) FROM reports WHERE status='published' AND hidden=0 AND event_ts>?", (w,)).fetchone()[0]
                tot = c.execute("SELECT COUNT(*) FROM reports WHERE status='published' AND hidden=0").fetchone()[0]
                grp = c.execute("SELECT COUNT(*) FROM (SELECT group_id FROM reports WHERE status='published' AND hidden=0 "
                                "GROUP BY group_id HAVING COUNT(*)>1)").fetchone()[0]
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
                r = c.execute("SELECT user_id,status,hidden FROM reports WHERE id=?", (rid,)).fetchone()
                if not r or r["status"] != "published" or (r["hidden"] and r["user_id"] != me["id"]):
                    return self.send(404, {"error": "not found"})
                rows = c.execute("SELECT m.*, u.pseudo, u.avatar_public FROM comments m JOIN users u ON u.id=m.user_id WHERE m.report_id=? "
                                 "ORDER BY m.created DESC LIMIT 200", (rid,)).fetchall()
                mod = is_admin(me)
                out = [comment_out(x, me, r["user_id"], mod) for x in reversed(rows) if mod or not x["hidden"] or x["user_id"] == me["id"]]
            return self.send(200, {"comments": out})
        if p == "/api/admin/comments":
            if not is_admin(me):
                return self.send(403, {"error": "forbidden"})
            with db() as c:
                rows = c.execute("SELECT m.*, u.pseudo, u.avatar_public, r.user_id AS owner, (SELECT COUNT(*) FROM comment_flags f WHERE f.comment_id=m.id) AS nflags "
                                 "FROM comments m JOIN users u ON u.id=m.user_id JOIN reports r ON r.id=m.report_id "
                                 "WHERE m.id IN (SELECT comment_id FROM comment_flags) ORDER BY m.created DESC LIMIT 100").fetchall()
                out = [dict(comment_out(x, me, x["owner"], True), report_id=x["report_id"], flags=x["nflags"]) for x in rows]
            return self.send(200, {"comments": out})
        m = re.fullmatch(r"/api/reports/(\d+)", p)
        if m:
            with db() as c:
                r = c.execute("SELECT * FROM reports WHERE id=?", (int(m.group(1)),)).fetchone()
                mine = r and me and me["id"] == r["user_id"]
                if not r or (not mine and (r["status"] != "published" or r["hidden"])):
                    return self.send(404, {"error": "not found"})
                if not mine and r["status"] == "published":
                    viewer = f"u{me['id']}" if me else "a" + sha(self.ip() + self.headers.get("User-Agent", ""))[:16]
                    cur = c.execute("INSERT OR IGNORE INTO views VALUES(?,?,?)", (r["id"], viewer, int(time.time() // 86400)))
                    if cur.rowcount:
                        c.execute("UPDATE reports SET views=views+1 WHERE id=?", (r["id"],))
                        r = c.execute("SELECT * FROM reports WHERE id=?", (r["id"],)).fetchone()
                d = pub(c, r, me)
                sims = c.execute("SELECT * FROM reports WHERE group_id=? AND id!=? AND status='published' AND hidden=0 "
                                 "ORDER BY event_ts", (r["group_id"], r["id"])).fetchall()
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
                r = c.execute("SELECT r.user_id, r.status, r.hidden, u.avatar_public FROM reports r JOIN users u ON u.id=r.user_id WHERE r.id=?", (rid,)).fetchone()
            fp = AVATARS / f"{r['user_id']}.jpg" if r else None
            if not r or r["status"] != "published" or r["hidden"] or not r["avatar_public"] or not fp.is_file():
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
            to = to if to.startswith("/") else "/"
            self.send_response(302)
            for k, v in self.start_session(u["id"]):
                self.send_header(k, v)
            self.send_header("Location", "/#" + to)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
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
        ct = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
              ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".webp": "image/webp",
              ".woff2": "font/woff2"}.get(fp.suffix, "application/octet-stream")
        return self.send(200, fp.read_bytes(), ct)

    def redirect(self, to, extra=None):
        self.send_response(302)
        for k, v in (extra or []):
            self.send_header(k, v)
        self.send_header("Location", to)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Content-Length", "0")
        self.end_headers()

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
                    if not (-22 <= lat <= 52 and -180 <= lon <= 180):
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
                if not (now - 3600 < end and start < end and end - start <= 7 * 86400):
                    return self.send(400, {"error": "Dates invalides (7 jours maximum)."})
                msg = str(d.get("message", "")).strip()[:300] or "Témoin est en maintenance."
                c.execute("INSERT INTO maintenance(start,end,message,created) VALUES(?,?,?,?)", (start, end, msg, now))
                return self.send(200, {"ok": True})
        return self.send(404, {"error": "not found"})

    # --- "Prévenir un proche": a secret, revocable read-only link to one dossier (live or finished)
    def share_get(self, token, what):
        with db() as c:
            s = c.execute("SELECT * FROM shares WHERE token_hash=? AND revoked=0 AND created>?", (sha(token), time.time() - SHARE_TTL)).fetchone()
            r = c.execute("SELECT * FROM reports WHERE id=?", (s["report_id"],)).fetchone() if s else None
        if not r:
            return self.send(404, b"<!doctype html><meta charset=utf-8><title>Lien expir\xc3\xa9</title><body style='font:16px system-ui;background:#0b0c0e;color:#eee;padding:40px'>Ce lien n'existe pas ou a \xc3\xa9t\xc3\xa9 r\xc3\xa9voqu\xc3\xa9.", "text/html; charset=utf-8")
        rid = r["id"]
        if what == "":
            fp = STATIC / "share.html"
            return self.send(200, fp.read_bytes(), "text/html; charset=utf-8", extra=[("X-Robots-Tag", "noindex")])
        orig = sorted(ORIG.glob(f"{rid}.*"))
        parts = self.live_prefix(rid)
        if what == "/info":
            received = len(parts) * 3 if r["status"] == "live" else (r["src_dur"] or r["duration"])
            has_video = bool(parts or orig or (MEDIA / f"{rid}.mp4").exists() or (MEDIA / f"{rid}.jpg").exists())
            return self.send(200, {"status": r["status"], "live": r["status"] == "live", "started": r["event_ts"],
                                   "last": r["live_last"], "received": received, "lat": r["lat"], "lon": r["lon"],
                                   "place": r["place"], "text": r["text"], "has_video": has_video, "now": time.time(),
                                   "image": not (parts or orig) and r["media_kind"] == "image"})
        # video: what reached the server, unblurred (the author chose to send it to this person)
        if orig:
            return self.serve_file(orig[0], "video/mp4" if orig[0].suffix == ".mp4" else "video/webm", private=True)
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
        if not mine and (r["status"] != "published" or r["hidden"]) and not (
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
        m = re.fullmatch(r"/api/reports/(\d+)/(publish|prepare|retry|describe)", urlparse(self.path).path)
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
        if p not in ("/auth/telegram", "/auth/web-register", "/auth/web-login") and not (DEV and p.startswith("/dev/")) and not self.user() and not self.admin_ok(q):   # admin panel actions carry ?t=
            return self.gate_refuse(p)
        if p != "/api/logout" and not p.startswith("/dev/"):
            b = self.ban_gate(self.user())
            if b:
                return self.send(403, {"error": "Accès suspendu.", "ban": b})
        if p == "/auth/telegram":
            if limited(ip, "tg-login", 20, 600):
                return self.send(429, {"error": "Trop d'essais."})
            tid = tg_check(self.json().get("initData", ""))
            if tid is None:
                return self.send(401, {"error": "Connexion Telegram refusée."})
            key = akey(f"telegram:{tid}")
            with db() as c:
                u = find_acct(c, key, sha(f"telegram:{tid}"))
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
            key = login_key(d.get("email"))
            if not key or not 8 <= len(pw) <= 200:
                return self.send(400, {"error": "Email ou pseudo invalide (pseudo : 3 à 24 lettres, chiffres, . _ -), ou mot de passe trop court (8 caractères minimum)."})
            if limited(ip, "web-auth", 15, 900) or limited(key[:24], "web-auth-acct", 8, 900):
                return self.send(429, {"error": "Trop d'essais, réessayez dans quelques minutes."})
            with db() as c:
                if me["provider"] == "email" or me["alt_key"]:
                    return self.send(409, {"error": "Ce compte a déjà une connexion email ou pseudo."})
                x = find_acct(c, key, legacy_login_key(d.get("email")), email_only=True)
                if d.get("mode") != "connect":
                    if x:
                        return self.send(409, {"error": "Un compte existe déjà avec cet identifiant."})
                    salt = os.urandom(16)
                    c.execute("UPDATE users SET alt_key=?, salt=?, pwhash=? WHERE id=?", (key, salt, pw_hash(pw, salt), me["id"]))
                    return self.send(200, {"ok": True})
                good = pw_hash(pw, x["salt"] if x and x["salt"] else _DUMMY_SALT)
                if not x or not x["pwhash"] or not hmac.compare_digest(good, bytes(x["pwhash"])):
                    return self.send(401, {"error": "Identifiant ou mot de passe incorrect."})
                if x["provider"] != "email" or x["alt_key"]:
                    return self.send(409, {"error": "Cet identifiant est déjà lié à un compte Telegram."})
                if c.execute("SELECT COUNT(*) FROM reports WHERE user_id=?", (me["id"],)).fetchone()[0]:
                    return self.send(409, {"error": "Ce compte Telegram contient déjà des vidéos : utilisez un autre identifiant."})
                c.execute("DELETE FROM sessions WHERE user_id=?", (me["id"],))   # the new, empty Telegram account is absorbed by the email account
                c.execute("DELETE FROM users WHERE id=?", (me["id"],))
                c.execute("UPDATE users SET alt_key=? WHERE id=?", (me["provider_key"], x["id"]))
                uid = x["id"]
            return self.send(200, {"ok": True, "connected": True}, extra=self.start_session(uid))
        if p in ("/auth/web-register", "/auth/web-login"):
            d = self.json()
            pw = str(d.get("password", ""))
            key = login_key(d.get("email"))
            if not key or not 8 <= len(pw) <= 200:
                return self.send(400, {"error": "Email ou pseudo invalide (pseudo : 3 à 24 lettres, chiffres, . _ -), ou mot de passe trop court (8 caractères minimum)."})
            if limited(ip, "web-auth", 15, 900) or limited(key[:24], "web-auth-acct", 8, 900):
                return self.send(429, {"error": "Trop d'essais, réessayez dans quelques minutes."})
            with db() as c:
                u = find_acct(c, key, legacy_login_key(d.get("email")), email_only=True)
                if p == "/auth/web-register":
                    if u:
                        return self.send(409, {"error": "Ce compte existe déjà : connectez-vous."})
                    salt = os.urandom(16)
                    uid = c.execute("INSERT INTO users(provider,provider_key,salt,pwhash,totp_ok,created) VALUES('email',?,?,?,1,?)",
                                    (key, salt, pw_hash(pw, salt), time.time())).lastrowid
                    self.ref_new(uid, c)
                else:
                    good = pw_hash(pw, u["salt"] if u and u["salt"] else _DUMMY_SALT)   # same work whether or not the account exists
                    if not u or not u["pwhash"] or not hmac.compare_digest(good, bytes(u["pwhash"])):
                        return self.send(401, {"error": "Identifiant ou mot de passe incorrect."})
                    b = active_ban(c, u, None)
                    if b:
                        return self.send(403, {"error": "Accès suspendu.", "ban": b})
                    uid = u["id"]
            ck = self.start_session(uid)
            return self.send(200, {"ok": True, "next": self.finish_link(ck)}, extra=ck)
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
            ck = re.search(r"wb_session=([\w-]+)", self.headers.get("Cookie", ""))
            if ck:
                with db() as c:
                    c.execute("DELETE FROM sessions WHERE token_hash=?", (sha(ck.group(1)),))
            return self.send(200, {"ok": True}, extra=[("Set-Cookie", "wb_session=; Max-Age=0; Path=/")])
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
                    fp.write_bytes(raw)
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
                if not hmac.compare_digest(hash_pw(str(d.get("password", "")), me["salt"]), me["pwhash"]):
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
                c.execute("DELETE FROM friends WHERE a=? OR b=?", (uid, uid))
                c.execute("DELETE FROM comment_flags WHERE comment_id IN (SELECT id FROM comments WHERE user_id=?) OR user_id=?", (uid, uid))
                for t in ("comments", "likes", "follows", "tg_alerts", "tg_links", "notifs", "sessions", "devices", "email_codes"):
                    c.execute(f"DELETE FROM {t} WHERE user_id=?", (uid,))
                c.execute("DELETE FROM users WHERE id=?", (uid,))
            (AVATARS / f"{uid}.jpg").unlink(missing_ok=True)
            print(f"[account] user {uid} deleted ({len(rids)} dossiers)", flush=True)
            return self.send(200, {"ok": True}, extra=[("Set-Cookie", "wb_session=; Max-Age=0; Path=/")])
        if p == "/api/alerts/link":
            if limited(ip, "alink", 10, 3600):
                return self.send(429, {"error": "Trop de tentatives, réessayez plus tard."})
            code = secrets.token_urlsafe(9)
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
            if not (-90 <= lat <= 90 and -180 <= lon <= 180) or rk not in FOLLOW_RADII:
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
                r = c.execute("SELECT id,user_id,status,hidden FROM reports WHERE id=?", (rid,)).fetchone()
                if not r or r["status"] != "published" or r["hidden"]:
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
            if lat is not None and not (-22 <= lat <= 52 and -180 <= lon <= 180):
                lat = lon = None
            try:
                ts = float(d.get("event_ts") or time.time())
            except (TypeError, ValueError):
                ts = time.time()
            ts = ts if time.time() - 2 * 365 * 86400 < ts <= time.time() + 300 else time.time()
            key = f"post:{me['id']}"
            if not claim(key):
                return self.send(429, {"error": "Envoi déjà en cours."})
            try:
                with db() as c:
                    if c.execute("SELECT COUNT(*) FROM reports WHERE user_id=? AND status='awaiting_media' AND created>?", (me["id"], time.time() - 86400)).fetchone()[0] >= MAX_UNSENT:
                        return self.send(429, {"error": "Plusieurs envois sont déjà en attente : terminez-les ou supprimez-les dans « Mes vidéos »."})
                    rid = c.execute("INSERT INTO reports(user_id,created,event_ts,approx,lat,lon,place,involved,tags,injured,role,text,status,violence) "
                                    "VALUES(?,?,?,0,?,?,'','inconnu','','inconnu','temoin','','awaiting_media',NULL)", (me["id"], time.time(), ts, lat, lon)).lastrowid
                    if lat is not None:
                        assign_group(c, rid, lat, lon, ts)
                return self.send(200, {"id": rid})
            finally:
                release(key)
        if p == "/api/reports":
            try:
                f = check_fields(d)
            except PermissionError as e:
                return self.send(400, {"error": str(e)})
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
                assign_group(c, rid, f["lat"], f["lon"], f["event_ts"])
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
                r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
                if ("lat" in f or "event_ts" in f) and r["lat"] is not None:
                    assign_group(c, rid, r["lat"], r["lon"], r["event_ts"])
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
            if kind not in SIGNAL_KINDS or not (-22 <= lat <= 52 and -180 <= lon <= 180):
                return self.send(400, {"error": "Signalement invalide."})
            with db() as c:
                if c.execute("SELECT COUNT(*) FROM signals WHERE user_id=? AND created>?", (me["id"], time.time() - 120)).fetchone()[0] >= 3:
                    return self.send(429, {"error": "Déjà signalé, patientez un instant."})
                sid = c.execute("INSERT INTO signals(user_id,kind,lat,lon,created) VALUES(?,?,?,?,?)", (me["id"], kind, lat, lon, time.time())).lastrowid
            threading.Thread(target=alert_signal, args=(me["id"], kind, lat, lon), daemon=True).start()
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
            if lat is not None and not (-22 <= lat <= 52 and -180 <= lon <= 180):
                lat = lon = None
            ts = float(d.get("started") or time.time())
            ts = ts if time.time() - 86400 < ts <= time.time() + 300 else time.time()
            with db() as c:
                r = c.execute("SELECT id FROM reports WHERE user_id=? AND live_cid=?", (me["id"], cid)).fetchone()
                if r:
                    return self.send(200, {"id": r["id"]})
                rid = c.execute("INSERT INTO reports(user_id,created,event_ts,approx,lat,lon,place,involved,tags,injured,role,text,status,"
                                "keep_original,live_cid,live_last,live_mime,media_kind,violence) VALUES(?,?,?,0,?,?,'','inconnu','','inconnu','temoin','',"
                                "'live',1,?,?,?,'video',NULL)", (me["id"], time.time(), ts, lat, lon, cid, time.time(), mime)).lastrowid
                if lat is not None:
                    assign_group(c, rid, lat, lon, ts)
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
            with db() as c:
                r = c.execute("SELECT user_id,status FROM reports WHERE id=?", (rid,)).fetchone()
                if not r or r["user_id"] != me["id"]:
                    return self.send(404, {"error": "not found"})
                if m.group(2):
                    c.execute("UPDATE shares SET revoked=1 WHERE report_id=?", (rid,))
                    return self.send(200, {"ok": True})
                if c.execute("SELECT COUNT(*) FROM shares WHERE report_id=? AND revoked=0 AND created>?", (rid, time.time() - SHARE_TTL)).fetchone()[0] >= 5:
                    return self.send(400, {"error": "5 liens actifs maximum : révoquez-les d'abord."})
                tok = secrets.token_urlsafe(24)
                c.execute("INSERT INTO shares(report_id,token_hash,created) VALUES(?,?,?)", (rid, sha(tok), time.time()))
            return self.send(200, {"token": tok, "path": "s/" + tok, "expires": time.time() + SHARE_TTL})
        m = re.fullmatch(r"/api/reports/(\d+)/like", p)
        if m:
            rid = int(m.group(1))
            with db() as c:
                r = c.execute("SELECT status,hidden FROM reports WHERE id=?", (rid,)).fetchone()
                if not r or r["status"] != "published" or r["hidden"]:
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
            ctx = f"Impliqués : {d.get('involved') or r['involved']} ; tags : {d.get('tags') or r['tags']} ; rôle : {r['role']} ; " + ai_when_where(r)
            try:
                desc, a = ai.describe_and_verify(frames(rid, r["media_kind"]), str(d.get("text") or r["text"] or ""), ctx)
                a["normal"] = r["violence"] == 0
                # the check is done in the same call, silently: stored for the publication step (valid for this exact description)
                if r["status"] in ("processing", "review", "moderation"):
                    with db() as c:
                        c.execute("UPDATE reports SET ai_json=?, ai_verdict=?, ai_text=? WHERE id=?", (json.dumps(a), ai.verdict(a), sha(desc), rid))
            except Exception as e:
                print(f"[ai describe] {rid}: {type(e).__name__} {str(e)[:80]}", flush=True)
                # the image AI is down (provider side): rewrite what the person wrote, with the date and place they declared;
                # without any text, give the start of a sentence they can finish. The client says the AI did not see the video.
                txt = str(d.get("text") or r["text"] or "").strip()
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
                r = c.execute("SELECT status,hidden FROM reports WHERE id=?", (rid,)).fetchone()
                if not r or r["status"] != "published" or r["hidden"]:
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
                x = c.execute("SELECT m.user_id, r.user_id AS owner FROM comments m JOIN reports r ON r.id=m.report_id WHERE m.id=?", (cid,)).fetchone()
                if not x:
                    return self.send(404, {"error": "not found"})
                if act == "flag":
                    if limited(f"u{me['id']}", "cflag", 30, 3600):
                        return self.send(429, {"error": "Trop de signalements."})
                    c.execute("INSERT OR IGNORE INTO comment_flags VALUES(?,?)", (cid, me["id"]))
                    if c.execute("SELECT COUNT(*) FROM comment_flags WHERE comment_id=?", (cid,)).fetchone()[0] >= FLAG_HIDE_AT:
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
                    if r["status"] != "published" or r["hidden"]:
                        return self.send(404, {"error": "not found"})
                    try:
                        reason = d.get("reason") if d.get("reason") in FLAG_REASONS else "autre"
                        c.execute("INSERT INTO flags(report_id,user_id,reason) VALUES(?,?,?)", (rid, me["id"], reason))
                    except sqlite3.IntegrityError:
                        return self.send(200, {"ok": True})
                    c.execute("UPDATE reports SET flags=flags+1 WHERE id=?", (rid,))
                    c.execute("UPDATE reports SET hidden=1 WHERE id=? AND flags>=?", (rid, FLAG_HIDE_AT))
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
                if r["ai_verdict"] in (None, "indisponible") or r["ai_text"] != sha(r["text"] or ""):
                    review_report(rid)   # text changed since the last check (or the AI was down): check again
                with db() as c:
                    r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
                    if r["status"] != "review":
                        return self.send(400, {"error": "Pas encore prêt."})
                    if r["ai_verdict"] == "ok":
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
                where.append("event_ts>=?")
                args.append(float(g("from")))
            if g("to"):
                where.append("event_ts<=?")
                args.append(float(g("to")))
            near = None
            if g("near"):
                la, lo, rk = [float(x) for x in g("near").split(",")]
                rk = min(max(rk, 0.1), 300)
                dl = rk / 111
                dn = dl / max(0.2, math.cos(math.radians(la)))
                where.append("lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?")
                args += [la - dl, la + dl, lo - dn, lo + dn]
                near = (la, lo, rk)
        except ValueError:
            return self.send(400, {"error": "Recherche invalide."})
        with db() as c:
            rows = c.execute(f"SELECT * FROM reports WHERE {' AND '.join(where)} ORDER BY event_ts DESC LIMIT 500", args).fetchall()
            if near:
                rows = [r for r in rows if haversine(near[0], near[1], r["lat"], r["lon"]) <= near[2] * 1000]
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


if __name__ == "__main__":
    init()
    for e in (ENGINES or [None]):
        threading.Thread(target=worker, args=(e,), daemon=True).start()
    threading.Thread(target=live_sweeper, daemon=True).start()
    threading.Thread(target=orig_sweeper, daemon=True).start()
    print(f"Témoin on http://127.0.0.1:{PORT}  (data: {DATA}, engines: {', '.join(h or 'local' for h, _ in ENGINES) or 'local'}, admin {'on' if ADMIN_TOKEN else 'off'})", flush=True)
    ThreadingHTTPServer((os.environ.get("WB_BIND", "127.0.0.1"), PORT), H).serve_forever()
