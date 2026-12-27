#!/usr/bin/env bash
# One command: create a venv if needed, install, and serve on :8000.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
  ./.venv/bin/pip install -q --upgrade pip
  ./.venv/bin/pip install -q -r requirements.txt
fi

if [ -f .env ]; then
  set -a; . ./.env; set +a
fi

if [ -z "${SARVAM_API_KEY:-}" ]; then
  echo "No SARVAM_API_KEY found. Copy .env.example to .env and paste your Indus key."
  echo "Starting anyway so you can see the page; the record button will report the missing key."
fi

exec ./.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
