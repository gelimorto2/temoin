"""Nightly copy of Témoin's data to the NAS (leoserv3), straight over ssh to its disk (/mnt/nas/temoin, leo only).

Everything is encrypted before it leaves this PC (AES-256, key in ~/witness-board/.nas-key, made on first run):
the NAS share may be readable by others, and it receives unblurred originals, the database (emails, password
hashes, 2FA secrets, exact locations) and the blurred copies of private dossiers.
- Each file is encrypted once and streamed over ssh; a manifest remembers what was sent (no full resend every night).
- What is deleted in the app is deleted on the NAS too ("Supprimer définitivement" stays true).
- Database: one encrypted snapshot per day, 14 kept.
- Guards: the NAS must be mounted with its sentinel file; an empty or vanished source never wipes the NAS.

Restore a file:  openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass file:$HOME/witness-board/.nas-key -in X.enc -out X
KEEP A COPY OF .nas-key SOMEWHERE ELSE (USB key, password manager): without it the NAS copy cannot be read.
Usage: python3 tools/nas_backup.py [--dry-run]
"""
import json, os, secrets, shlex, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data-real"
KEY = ROOT / ".nas-key"
MANIFEST = ROOT / "tools" / "nas_manifest.json"
HOST, REMOTE = "leo@192.168.0.58", "/mnt/nas/temoin"   # leoserv3 = the NAS itself: no SMB, no password
DIRS = ["media", "originals"]          # uploads/ and live/ are transient and end up in these two
DRY = "--dry-run" in sys.argv
ENC = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-salt", "-pass", f"file:{KEY}"]


def ssh(cmd, **kw):
    return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", HOST, cmd], **kw)


def push(src, remote_rel):
    """Encrypt src and stream it to the NAS (written to a temp name, then renamed: no half files)."""
    dst = f"{REMOTE}/{remote_rel}"
    if DRY:
        print("  envoi", remote_rel); return
    with subprocess.Popen(ENC + ["-in", str(src)], stdout=subprocess.PIPE) as enc:
        r = ssh(f"mkdir -p {shlex.quote(os.path.dirname(dst))} && cat > {shlex.quote(dst)}.part && mv {shlex.quote(dst)}.part {shlex.quote(dst)}",
                stdin=enc.stdout, capture_output=True)
        enc.stdout.close()
    if enc.returncode or r.returncode:
        raise RuntimeError(f"envoi échoué : {remote_rel}")


def main():
    os.nice(15)
    if not KEY.exists():
        KEY.write_text(secrets.token_urlsafe(48)); KEY.chmod(0o600)
        print("Nouvelle clé créée : ~/witness-board/.nas-key (garde-en une copie ailleurs !)")
    if ssh(f"mountpoint -q /mnt/nas && test -f {REMOTE}/.sentinel", capture_output=True).returncode:
        sys.exit("Disque du NAS absent sur leoserv3 (ou dossier temoin sans sentinelle) : rien n'est envoyé.")
    old = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    cur = {}
    for d in DIRS:
        for f in sorted((DATA / d).glob("*")):
            if f.is_file() and not f.name.endswith(".part"):
                st = f.stat(); cur[f"{d}/{f.name}"] = [st.st_size, int(st.st_mtime)]
    if not cur and len(old) > 3:
        sys.exit("Les dossiers de données sont vides alors que le NAS contient des fichiers : rien n'est effacé (sécurité).")
    sent = gone = 0
    for rel, sig in cur.items():
        if old.get(rel) != sig:
            push(DATA / rel, rel + ".enc"); sent += 1
            if not DRY: old[rel] = sig; MANIFEST.write_text(json.dumps(old))   # progress kept even if the night run stops
    stale = [rel for rel in old if rel not in cur]
    if stale and not DRY:
        for i in range(0, len(stale), 200):
            ssh("rm -f " + " ".join(shlex.quote(f"{REMOTE}/{r}.enc") for r in stale[i:i + 200]), check=True, capture_output=True)
        for r in stale:
            old.pop(r, None)
        gone = len(stale)
    # database: consistent snapshot, encrypted, one per day, 14 kept
    with tempfile.TemporaryDirectory() as td:
        snap = Path(td) / "app.db"
        src = sqlite3.connect(DATA / "app.db"); dst = sqlite3.connect(snap); src.backup(dst); dst.close(); src.close()
        push(snap, f"db/app-{time.strftime('%Y-%m-%d')}.db.enc")
    if not DRY:
        ssh(f"cd {REMOTE}/db && ls -1 app-*.db.enc | sort | head -n -14 | xargs -r rm -f", capture_output=True)
        MANIFEST.write_text(json.dumps(old))
    print(f"OK {time.strftime('%Y-%m-%d %H:%M')} : {sent} fichier(s) envoyé(s), {gone} effacé(s), base sauvegardée.")


if __name__ == "__main__":
    main()
