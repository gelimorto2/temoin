#!/usr/bin/env bash
# Starts the real Témoin server on leoserv4 (called by the temoin systemd user service).
# Secrets are read from files here, never written in the service definition.
cd "$(dirname "$0")"
export WB_PORT=8081 WB_BIND=127.0.0.1 WB_DATA="$PWD/data-real"
# public address: Telegram Mini App behind a Cloudflare Tunnel (cloudflared on this box, outbound only)
export WB_PUBLIC_URL=https://temoin.eu
# private share links (/s/...) stay readable without Telegram, for a relative or a lawyer; set 0 to require Telegram for them too
export WB_SHARE_OPEN=1
WB_ADMIN_TOKEN="$(cat .admin-token 2>/dev/null)"; export WB_ADMIN_TOKEN
# the venv of the blur engine (OpenCV), so this machine can also blur inside the server ("local" in engines.conf)
exec /home/leo/wb-test/.venv/bin/python server.py
