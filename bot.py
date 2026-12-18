#!/usr/bin/env python3
"""Témoin Telegram bot: opens the Mini App, nothing else. Long polling (outbound only, so it works behind a Cloudflare Tunnel).
Privacy: nothing a person writes is stored or logged; the bot only answers with a button that opens the app.
Token: .tg-bot-token (one line). App address: WB_PUBLIC_URL (default https://temoin.eu).
"""
import json, os, sqlite3, sys, time, urllib.request, urllib.error, urllib.parse
from pathlib import Path

ROOT = Path(__file__).parent
APP_URL = os.environ.get("WB_PUBLIC_URL", "https://temoin.eu").rstrip("/") + "/"
API = "https://api.telegram.org/bot{}/{}"
TEXT = "Témoin : filmez, la vidéo part sur un serveur sécurisé et les visages sont floutés."
BUTTON = "Ouvrir Témoin"


def wa(go):
    return {"web_app": {"url": APP_URL + "?go=" + go}}


def keyboard():
    """The same buttons as the app's home screen, most important first."""
    share = "https://t.me/share/url?" + urllib.parse.urlencode({"url": APP_URL.rstrip("/"), "text": SHARE}, quote_via=urllib.parse.quote)
    return {"inline_keyboard": [
        [dict(text="📹 Filmer", **wa("filmer"))],
        [dict(text="🆘 SOS", **wa("sos")), dict(text="📍 Signaler", **wa("signaler"))],
        [dict(text="⬆️ Ajouter", **wa("ajouter")), {"text": "📣 Prévenir mes amis", "url": share}],
        [dict(text="🔔 Alertes", **wa("alertes")), dict(text="⚖️ Police ?", **wa("droits"))],
    ]}

SHARE = "Tu vas en manif ? Filme, et garde tes vidéos en sécurité. Prends connaissance de tes droits.\n\nTémoin, c'est simple :\n📹 Tu filmes depuis l'appli. La vidéo part au fur et à mesure, donc elle n'est pas perdue si ton téléphone est cassé ou confisqué.\n🔒 Tes vidéos restent privées. C'est toi qui décides si tu les publies.\n🙈 Si tu publies, les visages sont floutés.\n⚖️ Une checklist des bons réflexes et de tes droits, à lire en 5 minutes.\n\nCe qu'on ne fait pas : on ne garde pas ton adresse email, on ne vend rien, on ne publie rien sans toi.\n\n💻 Code ouvert, vérifie-le : github.com/gelimorto2/temoin\n\n👉 https://temoin.eu, ou sur Telegram : @temoinsbot\n📅 Rejoins-nous le 19 décembre.\n\nFaites tourner a 🥎"


def token():
    try:
        return (ROOT / ".tg-bot-token").read_text().split()[0]
    except (OSError, IndexError):
        sys.exit("missing .tg-bot-token")


TOKEN = token()
_data = Path(os.environ["WB_DATA"]) if os.environ.get("WB_DATA") else (ROOT / "data-real" if (ROOT / "data-real").is_dir() else ROOT / "data")
DB_FILE = str(_data / "app.db")


def _db():
    c = sqlite3.connect(DB_FILE, timeout=30)
    c.execute("PRAGMA busy_timeout=30000")
    return c


def alerts_link(code, chat_id):
    """/start al_<code>: the app made this one-time code for a signed-in person; store the chat id for their alerts."""
    if not code or len(code) > 64:
        return False
    with _db() as c:
        r = c.execute("SELECT user_id FROM tg_links WHERE code=? AND created>?", (code, time.time() - 900)).fetchone()
        if not r:
            return False
        c.execute("INSERT INTO tg_alerts(user_id,chat_id,kinds,last,created) VALUES(?,?,'all',0,?) "
                  "ON CONFLICT(user_id) DO UPDATE SET chat_id=excluded.chat_id", (r[0], chat_id, time.time()))
        c.execute("DELETE FROM tg_links WHERE code=?", (code,))
    return True


def alerts_off(chat_id):
    with _db() as c:
        return c.execute("DELETE FROM tg_alerts WHERE chat_id=?", (chat_id,)).rowcount


def call(method, **params):
    req = urllib.request.Request(API.format(TOKEN, method), data=json.dumps(params).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "Temoin-bot/1.0"})
    with urllib.request.urlopen(req, timeout=params.get("timeout", 0) + 15) as r:
        return json.load(r)["result"]


def setup():
    # the server reads the bot's username from this file (invite links); refresh it from Telegram so a rename in BotFather is followed
    try:
        (ROOT / ".tg-bot-name").write_text(call("getMe")["username"] + "\n")
    except Exception as e:
        print("getMe failed:", type(e).__name__, flush=True)
    # the menu button next to the message box opens the app straight away, in every chat
    call("setChatMenuButton", menu_button={"type": "web_app", "text": BUTTON, "web_app": {"url": APP_URL}})
    call("setMyCommands", commands=[{"command": "start", "description": "Ouvrir Témoin"},
                                    {"command": "confidentialite", "description": "Ce que Témoin garde de vous"},
                                    {"command": "partager", "description": "Aidez-nous à grandir : partager Témoin"},
                                    {"command": "alertes_off", "description": "Arrêter les alertes de signalements"}])


PRIVACY = ("Ce que Témoin garde de vous : une empreinte de votre identifiant Telegram, pour retrouver votre compte. "
           "Si vous activez les alertes, le numéro de cette conversation est aussi gardé, seulement pour vous écrire ; /alertes_off le supprime. "
           "Ni votre nom, ni votre @pseudo, ni votre numéro, ni votre email ne sont conservés. "
           "Ce bot ne garde aucun message : il sert seulement à ouvrir l'appli.")


def handle(update):
    msg = update.get("message")
    if not msg or msg.get("chat", {}).get("type") != "private":
        return
    chat = msg["chat"]["id"]; txt = (msg.get("text") or "").strip()
    if txt.startswith("/start al_"):
        ok = alerts_link(txt.split(None, 1)[1][3:], chat)
        return call("sendMessage", chat_id=chat, text=("Alertes activées. Vous serez prévenu·e ici quand un signalement apparaît près d'une de vos zones. "
                    "Pour arrêter : /alertes_off") if ok else "Ce lien a expiré. Retournez dans Témoin > Mes zones et réessayez.",
                    reply_markup={"inline_keyboard": [[{"text": BUTTON, "web_app": {"url": APP_URL}}]]})
    if txt.split("@")[0] == "/alertes_off":
        n = alerts_off(chat)
        return call("sendMessage", chat_id=chat, text="Alertes arrêtées, et votre numéro de conversation est supprimé." if n else "Aucune alerte n'était active.")
    if (msg.get("text") or "").split("@")[0].strip() == "/confidentialite":
        return call("sendMessage", chat_id=msg["chat"]["id"], text=PRIVACY)
    if (msg.get("text") or "").split("@")[0].strip() == "/partager":
        return call("sendMessage", chat_id=msg["chat"]["id"], text=SHARE,
                    reply_markup={"inline_keyboard": [[{"text": BUTTON, "web_app": {"url": APP_URL}}]]})
    call("sendMessage", chat_id=msg["chat"]["id"], text=TEXT, reply_markup=keyboard())


def main():
    setup()
    print("bot ready", flush=True)
    offset, wait = None, 1
    while True:
        try:
            for u in call("getUpdates", offset=offset, timeout=50, allowed_updates=["message"]):
                offset = u["update_id"] + 1
                try:
                    handle(u)
                except Exception as e:   # one bad message must not stop the bot; the content is never printed
                    print("handle failed:", type(e).__name__, flush=True)
            wait = 1
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            print("poll failed:", type(e).__name__, flush=True)
            time.sleep(wait); wait = min(wait * 2, 60)


if __name__ == "__main__":
    main()
