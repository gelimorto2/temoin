#!/usr/bin/env python3
"""Give the admin account (Telegram, user 1) the email login of an existing email-only account.
Usage: python3 link_admin_email.py <email>
The email account must already exist (made on temoin.eu with that email + a password) and hold nothing but sessions:
its password moves to the admin account (only the email's fingerprint is stored), then the email-only account is removed."""
import hashlib, shutil, sqlite3, sys, time
from pathlib import Path

DB = Path.home() / "witness-board/data-real/app.db"
ADMIN = 1
if len(sys.argv) != 2 or "@" not in sys.argv[1]:
    sys.exit("usage: link_admin_email.py <email>")
import hmac
_pep = bytes.fromhex((Path(__file__).parent / ".key-pepper").read_text().strip())
key = hmac.new(_pep, ("email:" + sys.argv[1].strip().lower()).encode(), hashlib.sha256).hexdigest()   # same keyed hash as server.py
c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
a = c.execute("SELECT * FROM users WHERE id=?", (ADMIN,)).fetchone()
x = c.execute("SELECT * FROM users WHERE (provider='email' AND provider_key=?) OR alt_key=?", (key, key)).fetchone()
if not a or a["provider"] != "telegram":
    sys.exit("admin account not found")
if a["alt_key"]:
    sys.exit("the admin account already has an email login" + (" (this one)" if a["alt_key"] == key else ""))
if not x:
    sys.exit("no account with this email: create it first on https://temoin.eu/login (Connexion par email > Créer un compte), then run this again")
if x["id"] == ADMIN:
    sys.exit("already linked")
busy = []
for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
    cols = [r[1] for r in c.execute(f"PRAGMA table_info({t})")]
    for col in ("user_id", "owner", "a", "b", "witness_id"):
        if col in cols and t not in ("sessions", "devices") and c.execute(f"SELECT COUNT(*) FROM {t} WHERE {col}=?", (x["id"],)).fetchone()[0]:
            busy.append(f"{t}.{col}")
if busy:
    sys.exit(f"the email account #{x['id']} holds data ({', '.join(busy)}): not merged")
bk = DB.with_name(f"app.db.before-admin-email-{time.strftime('%Y%m%d-%H%M%S')}")
shutil.copy2(DB, bk); bk.chmod(0o600)
with c:
    c.execute("DELETE FROM sessions WHERE user_id=?", (x["id"],))
    c.execute("DELETE FROM devices WHERE user_id=?", (x["id"],))
    c.execute("DELETE FROM users WHERE id=?", (x["id"],))
    c.execute("UPDATE users SET alt_key=?, salt=?, pwhash=? WHERE id=?", (key, x["salt"], x["pwhash"], ADMIN))
print(f"done: the admin account now signs in on temoin.eu with this email and the password of account #{x['id']} (removed). Backup: {bk}")
