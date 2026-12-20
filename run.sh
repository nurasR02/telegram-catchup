#!/usr/bin/env bash
# Loads .env and runs the catch-up. Pass --dry-run to print instead of send.
set -euo pipefail
cd "$(dirname "$0")"
[ -f .env ] || { echo "no .env here — copy .env.example to .env and fill it in"; exit 1; }
set -a; . ./.env; set +a
exec .venv/bin/python -m catchup "$@"
