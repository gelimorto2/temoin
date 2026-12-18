#!/usr/bin/env python3
"""Give the admin account (Telegram, user 1) the email login of an existing email-only account.
Usage: python3 link_admin_email.py <email>
The email account must already exist (made on temoin.eu with that email + a password) and hold nothing but sessions:
its password moves to the admin account (only the email's peppered HMAC fingerprint is stored), then the email-only account is removed."""
import os, shutil, sqlite3, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import server

DATA = Path(os.environ.get("WB_DATA", str(ROOT / "data-real")))
DB = DATA / "app.db"
ADMIN = int(os.environ.get("WB_ADMIN_USER_ID", "1"))
if len(sys.argv) != 2 or "@" not in sys.argv[1]:
    sys.exit("usage: link_admin_email.py <email>")
raw_id = "email:" + sys.argv[1].strip().lower()
key = server.hmac_id(raw_id)
legacy_key = server.sha(raw_id)
c = sqlite3.connect(DB, timeout=30)
c.row_factory = sqlite3.Row
c.execute("PRAGMA busy_timeout=30000")
a = c.execute("SELECT * FROM users WHERE id=?", (ADMIN,)).fetchone()
x = c.execute(
    "SELECT * FROM users WHERE (provider='email' AND provider_key IN (?,?)) OR alt_key IN (?,?)",
    (key, legacy_key, key, legacy_key),
).fetchone()
if not a or a["provider"] != "telegram":
    sys.exit("admin account not found")
if a["alt_key"]:
    sys.exit("the admin account already has an email login" + (" (this one)" if a["alt_key"] in (key, legacy_key) else ""))
if not x:
    sys.exit("no account with this email: create it first on /login (Créer un compte), then run this again")
if x["id"] == ADMIN:
    sys.exit("already linked")
busy = []
for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
    cols = [r[1] for r in c.execute(f'PRAGMA table_info("{t}")')]
    for col in ("user_id", "owner", "a", "b", "witness_id"):
        if col in cols and t not in ("sessions", "devices") and c.execute(f'SELECT COUNT(*) FROM "{t}" WHERE "{col}"=?', (x["id"],)).fetchone()[0]:
            busy.append(f"{t}.{col}")
if busy:
    sys.exit(f"the email account #{x['id']} holds data ({', '.join(busy)}): not merged")
bk = DB.with_name(f"app.db.before-admin-email-{time.strftime('%Y%m%d-%H%M%S')}")
old_umask = os.umask(0o077)
try:
    shutil.copy2(DB, bk)
    bk.chmod(0o600)
finally:
    os.umask(old_umask)
with c:
    c.execute("DELETE FROM sessions WHERE user_id=?", (x["id"],))
    c.execute("DELETE FROM devices WHERE user_id=?", (x["id"],))
    c.execute("DELETE FROM users WHERE id=?", (x["id"],))
    c.execute("UPDATE users SET alt_key=?, salt=?, pwhash=? WHERE id=?", (key, x["salt"], x["pwhash"], ADMIN))
print(f"done: the admin account now signs in with this email and the password of account #{x['id']} (removed). Backup: {bk}")
print("IMPORTANT: enable TOTP 2FA on this admin account before relying on web login.")
