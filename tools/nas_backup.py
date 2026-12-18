"""Nightly encrypted copy of Témoin's data to a remote NAS over SSH.

Security & privacy design:
- Everything is encrypted with authenticated encryption (AEAD) before leaving the server:
  * Preferred: `age` (ChaCha20-Poly1305) using a recipient key file (.nas-age-key, mode 0600).
  * Fallback (when `age` is unavailable): OpenSSL AES-256-CBC + Encrypt-then-MAC (HMAC-SHA256)
    written alongside each archive as `.mac` using a derived MAC key.
- Configuration via environment variables (no LAN IPs or usernames hardcoded in Git):
    WB_NAS_HOST=user@nas-host
    WB_NAS_REMOTE=/mnt/nas/temoin
    WB_NAS_MOUNT=/mnt/nas
    WB_NAS_DB_DAYS=7   (database snapshot retention; shorter = stronger deletion privacy)
- What is deleted in the app is deleted on the NAS on the next run.
  Note: database snapshots retain metadata for up to WB_NAS_DB_DAYS days.

Usage: WB_NAS_HOST=user@host WB_NAS_REMOTE=/path python3 tools/nas_backup.py [--dry-run]
"""
import hashlib, hmac, json, os, secrets, shlex, shutil, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("WB_DATA", str(ROOT / "data-real")))
KEY = Path(os.environ.get("WB_NAS_KEY_FILE", str(ROOT / ".nas-key")))
AGE_KEY = Path(os.environ.get("WB_NAS_AGE_KEY", str(ROOT / ".nas-age-key")))
MANIFEST = DATA / ".nas_manifest.json"   # stored inside DATA (ignored by Git), never in tools/
HOST = os.environ.get("WB_NAS_HOST", "")
REMOTE = os.environ.get("WB_NAS_REMOTE", "")
MOUNT = os.environ.get("WB_NAS_MOUNT", "/mnt/nas")
DB_KEEP_DAYS = max(1, int(os.environ.get("WB_NAS_DB_DAYS", "7")))
DIRS = ["media", "originals"]          # uploads/ and live/ are transient and end up in these two
DRY = "--dry-run" in sys.argv
USE_AGE = bool(shutil.which("age") and shutil.which("age-keygen")) and os.environ.get("WB_NAS_CIPHER") != "openssl"


def _write_secret_0600(path: Path, text: str):
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, text.encode())
    finally:
        os.close(fd)


def _mac_key() -> bytes:
    return hashlib.sha256(b"temoin-nas-mac-v1:" + KEY.read_bytes().strip()).digest()


def _age_recipient() -> str:
    for line in AGE_KEY.read_text().splitlines():
        if line.startswith("# public key: "):
            return line.split(": ", 1)[1].strip()
    raise RuntimeError(f"no public key header in {AGE_KEY}")


def ssh(cmd, **kw):
    return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "--", HOST, cmd], **kw)


def push(src: Path, remote_rel: str):
    """Encrypt src with AEAD (age, or AES-256-CBC + HMAC-SHA256) and stream atomically to the NAS."""
    ext = ".age" if USE_AGE else ".enc"
    dst = f"{REMOTE}/{remote_rel}{ext}"
    if DRY:
        print("  envoi", remote_rel + ext)
        return
    if USE_AGE:
        rec = _age_recipient()
        with subprocess.Popen(["age", "-r", rec, str(src)], stdout=subprocess.PIPE) as enc:
            r = ssh(
                f"mkdir -p {shlex.quote(os.path.dirname(dst))} && cat > {shlex.quote(dst)}.part && mv {shlex.quote(dst)}.part {shlex.quote(dst)}",
                stdin=enc.stdout,
                capture_output=True,
            )
            enc.stdout.close()
        if enc.returncode or r.returncode:
            raise RuntimeError(f"envoi échoué : {remote_rel}{ext}")
        return

    # Authenticated fallback: Encrypt-then-MAC (AES-256-CBC + HMAC-SHA256 tag over the ciphertext)
    enc_cmd = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-salt", "-pass", f"file:{KEY}", "-in", str(src)]
    mac = hmac.new(_mac_key(), digestmod=hashlib.sha256)
    with subprocess.Popen(enc_cmd, stdout=subprocess.PIPE) as enc:
        p_ssh = subprocess.Popen(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "--", HOST,
             f"mkdir -p {shlex.quote(os.path.dirname(dst))} && cat > {shlex.quote(dst)}.part && mv {shlex.quote(dst)}.part {shlex.quote(dst)}"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            while True:
                chunk = enc.stdout.read(65536)
                if not chunk:
                    break
                mac.update(chunk)
                p_ssh.stdin.write(chunk)
        finally:
            enc.stdout.close()
            p_ssh.stdin.close()
            p_ssh.wait()
            enc.wait()
    if enc.returncode or p_ssh.returncode:
        raise RuntimeError(f"envoi échoué : {remote_rel}{ext}")
    tag = mac.hexdigest() + "\n"
    r_mac = ssh(f"cat > {shlex.quote(dst)}.mac", input=tag.encode(), capture_output=True)
    if r_mac.returncode:
        raise RuntimeError(f"envoi MAC échoué : {remote_rel}{ext}.mac")


def main():
    if not HOST or not REMOTE:
        sys.exit("Définissez WB_NAS_HOST (ex. user@nas) et WB_NAS_REMOTE (ex. /mnt/nas/temoin).")
    os.nice(15)
    if USE_AGE:
        if not AGE_KEY.exists():
            out = subprocess.run(["age-keygen"], check=True, capture_output=True, text=True).stdout
            _write_secret_0600(AGE_KEY, out)
            print(f"Nouvelle clé age créée : {AGE_KEY} (garde-en une copie hors ligne !)")
    else:
        if not KEY.exists():
            _write_secret_0600(KEY, secrets.token_urlsafe(48))
            print(f"Nouvelle clé créée : {KEY} (garde-en une copie hors ligne !)")
    if ssh(f"mountpoint -q {shlex.quote(MOUNT)} && test -f {shlex.quote(REMOTE)}/.sentinel", capture_output=True).returncode:
        sys.exit("Disque du NAS absent (ou dossier sans sentinelle) : rien n'est envoyé.")
    old = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    cur = {}
    for d in DIRS:
        if not (DATA / d).is_dir():
            continue
        for f in sorted((DATA / d).glob("*")):
            if f.is_file() and not f.name.endswith(".part"):
                st = f.stat()
                cur[f"{d}/{f.name}"] = [st.st_size, int(st.st_mtime)]
    if not cur and len(old) > 3:
        sys.exit("Les dossiers de données sont vides alors que le NAS contient des fichiers : rien n'est effacé (sécurité).")
    sent = gone = 0
    for rel, sig in cur.items():
        if old.get(rel) != sig:
            push(DATA / rel, rel)
            sent += 1
            if not DRY:
                old[rel] = sig
                MANIFEST.write_text(json.dumps(old))
    stale = [rel for rel in old if rel not in cur]
    if stale and not DRY:
        for i in range(0, len(stale), 100):
            targets = []
            for r in stale[i:i + 100]:
                targets += [shlex.quote(f"{REMOTE}/{r}.age"), shlex.quote(f"{REMOTE}/{r}.enc"), shlex.quote(f"{REMOTE}/{r}.enc.mac")]
            ssh("rm -f " + " ".join(targets), check=True, capture_output=True)
        for r in stale:
            old.pop(r, None)
        gone = len(stale)
    # Database: consistent snapshot, encrypted, one per day, WB_NAS_DB_DAYS kept
    with tempfile.TemporaryDirectory() as td:
        snap = Path(td) / "app.db"
        src = sqlite3.connect(DATA / "app.db", timeout=30)
        dst = sqlite3.connect(snap)
        src.backup(dst)
        dst.close()
        src.close()
        push(snap, f"db/app-{time.strftime('%Y-%m-%d')}.db")
    if not DRY:
        ext = "age" if USE_AGE else "enc"
        ssh(
            f"cd {shlex.quote(REMOTE)}/db && ls -1 app-*.db.{ext} 2>/dev/null | sort | head -n -{DB_KEEP_DAYS} | while read f; do rm -f \"$f\" \"$f.mac\"; done",
            capture_output=True,
        )
        MANIFEST.write_text(json.dumps(old))
    print(f"OK {time.strftime('%Y-%m-%d %H:%M')} : {sent} fichier(s) envoyé(s), {gone} effacé(s), base sauvegardée.")


if __name__ == "__main__":
    main()
