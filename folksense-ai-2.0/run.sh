#!/usr/bin/env bash
# FolkSense AI 2.0 - one command local stack (API + Vite dev server).
#
#   ./run.sh
#
# API      -> http://localhost:8000  (interactive docs at /docs)
# Web UI   -> http://localhost:3000  (proxies /api to the backend)
#
# Set DATABASE_URL to use Supabase PostgreSQL instead of the local SQLite file.

set -euo pipefail
cd "$(dirname "$0")"

PY=backend/.venv/bin/python
PIP=backend/.venv/bin/pip

if [ ! -x "$PY" ]; then
  echo "==> creating Python virtual environment"
  python3 -m venv backend/.venv
fi
if ! "$PY" -c "import fastapi, sqlalchemy, apscheduler, httpx" >/dev/null 2>&1; then
  echo "==> installing backend dependencies"
  "$PIP" install -q --upgrade pip
  "$PIP" install -q -r backend/requirements.txt
fi
if [ ! -d frontend/node_modules ]; then
  echo "==> installing frontend dependencies"
  (cd frontend && npm install --no-fund --no-audit)
fi

API_HOST="${API_HOST:-0.0.0.0}"
API_PORT="${API_PORT:-8000}"
WEB_PORT="${WEB_PORT:-3000}"

echo "==> starting API on ${API_HOST}:${API_PORT}"
( cd backend && .venv/bin/uvicorn app.main:app --host "$API_HOST" --port "$API_PORT" ) &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM

for _ in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:${API_PORT}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

echo "==> starting web UI on ${WEB_PORT}"
cd frontend
npm run dev -- --host 0.0.0.0 --port "$WEB_PORT"
