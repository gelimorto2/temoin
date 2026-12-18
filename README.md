# Témoin

Appli pour filmer en manifestation et mettre ses vidéos à l'abri : l'envoi se fait pendant le film, les vidéos sont privées par défaut, les visages sont floutés à la publication.

- Serveur : `server.py` (Python, SQLite), bot Telegram : `bot.py`
- Appli web / Mini App Telegram : `static/`
- Aucun email ni nom n'est gardé : un compte = une empreinte (hash) de l'identifiant.

## Lancer en local
```
WB_PORT=8080 WB_DATA=./data WB_DEV=1 python server.py
```
Les clés (bot Telegram, IA, admin) sont lues dans des fichiers cachés à la racine (`.tg-bot-token`, `.groq-key`, ...) qui ne sont pas dans ce dépôt.

Site : https://temoin.eu · Bot : @temoinsbot
