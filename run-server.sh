#!/usr/bin/env bash
# Starts the Témoin server (e.g. from a systemd user service).
# Secrets (.admin-token, .tg-bot-token, .nvidia-key, .groq-key, .id-pepper, .dl-key)
# are read directly from files by server.py and never exported into the process environment.
set -euo pipefail
cd "$(dirname "$0")"
export WB_PORT="${WB_PORT:-8081}"
export WB_BIND="${WB_BIND:-127.0.0.1}"
export WB_DATA="${WB_DATA:-$PWD/data-real}"
# Public address (e.g. behind a reverse proxy or tunnel)
export WB_PUBLIC_URL="${WB_PUBLIC_URL:-https://temoin.eu}"
# Private share links (/s/...) stay readable without login for a relative or a lawyer; set 0 to require login
export WB_SHARE_OPEN="${WB_SHARE_OPEN:-1}"
# Python interpreter (override WB_PYTHON to point to the blur-engine venv with OpenCV)
WB_PYTHON="${WB_PYTHON:-python3}"
exec "$WB_PYTHON" server.py
