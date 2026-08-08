#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

docker compose up -d

cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

echo "Starting backend on :8000 ..."
if command -v lsof >/dev/null 2>&1; then
  EXISTING_PID="$(lsof -tiTCP:8000 -sTCP:LISTEN || true)"
  if [ -n "${EXISTING_PID}" ]; then
    EXISTING_CMD="$(ps -ww -p "$EXISTING_PID" -o command= || true)"
    if echo "$EXISTING_CMD" | grep -q "uvicorn app.main:app" && echo "$EXISTING_CMD" | grep -q "$ROOT/backend"; then
      echo "Stopping stale backend process on :8000 (PID $EXISTING_PID)"
      kill "$EXISTING_PID" 2>/dev/null || true
      sleep 1
    else
      echo "Port 8000 is already in use by PID $EXISTING_PID."
      echo "Stop that process or run backend on a different port before starting dev.sh."
      exit 1
    fi
  fi
fi
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

cd "$ROOT/frontend"
npm install
npm run dev &
FRONTEND_PID=$!

trap 'kill $BACKEND_PID $FRONTEND_PID 2>/dev/null || true' EXIT
wait
