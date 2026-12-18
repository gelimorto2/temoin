#!/usr/bin/env python3
"""Témoin bot identity pack: name, short description, description, commands, menu button and profile photo.
Run once after creating the bot in BotFather:   python3 bot_identity.py          (applies)
                                                 python3 bot_identity.py --dry   (checks the texts and the photo, calls nothing)
Token: .tg-bot-token. App address: WB_PUBLIC_URL (default https://temoin.eu).
"""
import json, os, sys, uuid, urllib.request
from pathlib import Path

ROOT = Path(__file__).parent
APP_URL = os.environ.get("WB_PUBLIC_URL", "https://temoin.eu").rstrip("/") + "/"
NAME = "Témoin"                                                   # max 64
SHORT = "Filmez : la vidéo part en lieu sûr, les visages sont floutés. Ni nom ni numéro conservés."   # max 120
DESCRIPTION = ("Témoin envoie votre vidéo sur un serveur sécurisé pendant que vous filmez, floute les visages et la place sur une carte. "
               "Si on vous prend le téléphone, la preuve est déjà à l'abri.\n\n"
               "Votre compte est lié à votre identifiant Telegram, rien d'autre : ni nom, ni numéro, ni email ne sont conservés.\n\n"
               "Touchez « Ouvrir » pour commencer.")             # max 512
COMMANDS = [{"command": "start", "description": "Ouvrir Témoin"},
            {"command": "confidentialite", "description": "Ce que Témoin garde de vous"},
            {"command": "partager", "description": "Aidez-nous à grandir : partager Témoin"}]
ICON = ROOT / "static" / "icons" / "icon-512.png"
BG = (14, 14, 15)   # the app's dark background, behind the transparent corners of the icon

assert len(NAME) <= 64 and len(SHORT) <= 120 and len(DESCRIPTION) <= 512, (len(NAME), len(SHORT), len(DESCRIPTION))


def photo_jpeg():
    """Telegram profile photos must be JPEG: flatten the PNG icon on the app's background."""
    import cv2, numpy as np
    im = cv2.imread(str(ICON), cv2.IMREAD_UNCHANGED)
    if im is None:
        raise SystemExit(f"cannot read {ICON}")
    if im.dtype == np.uint16:
        im = (im / 257).astype(np.uint8)
    if im.shape[2] == 4:
        a = im[:, :, 3:4].astype(np.float32) / 255
        bg = np.array(BG[::-1], np.float32)
        im = (im[:, :, :3] * a + bg * (1 - a)).astype(np.uint8)
    ok, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return buf.tobytes()


def call(token, method, **params):
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}", data=json.dumps(params).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "Temoin-bot/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["result"]


def set_photo(token, jpg):
    b = uuid.uuid4().hex
    body = (f'--{b}\r\nContent-Disposition: form-data; name="photo"\r\n\r\n{json.dumps({"type": "static", "photo": "attach://pic"})}\r\n'
            f'--{b}\r\nContent-Disposition: form-data; name="pic"; filename="icon.jpg"\r\nContent-Type: image/jpeg\r\n\r\n').encode() + jpg + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/setMyProfilePhoto", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}", "User-Agent": "Temoin-bot/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["result"]


def main():
    jpg = photo_jpeg()
    if "--dry" in sys.argv:
        print(f"name {len(NAME)}/64, short {len(SHORT)}/120, description {len(DESCRIPTION)}/512, photo {len(jpg)} bytes JPEG, app {APP_URL}")
        return
    token = (ROOT / ".tg-bot-token").read_text().split()[0]
    call(token, "setMyName", name=NAME)
    call(token, "setMyShortDescription", short_description=SHORT)
    call(token, "setMyDescription", description=DESCRIPTION)
    call(token, "setMyCommands", commands=COMMANDS)
    call(token, "setChatMenuButton", menu_button={"type": "web_app", "text": "Ouvrir Témoin", "web_app": {"url": APP_URL}})
    try:
        set_photo(token, jpg)
        print("photo set")
    except Exception as e:   # older Bot API servers: set it by hand in BotFather (/setuserpic)
        print("photo not set:", type(e).__name__, "- use BotFather /setuserpic with", ICON)
    print("identity applied")


if __name__ == "__main__":
    main()
