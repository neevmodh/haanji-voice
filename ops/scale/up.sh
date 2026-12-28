#!/bin/bash
# Starts the bank-scale proof on this computer at http://127.0.0.1:8480 (PORT=… for another). Passwords are made here, once.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f .env ]; then
  (umask 077; for k in RECORDS_OWNER RECORDS_APP BANK_OWNER BANK_READER VALKEY_APP STATE_KEY; do echo "$k=$(openssl rand -hex 24)"; done > .env)
fi
docker compose build -q app1
docker compose up -d --wait --quiet-pull
echo "ready: http://127.0.0.1:${PORT:-8480}   stop: docker compose down   delete its data too: docker compose down -v"
