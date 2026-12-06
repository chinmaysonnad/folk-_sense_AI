#!/usr/bin/env bash
# Start FolkSense AI 2.0 for local development:
#   API      http://localhost:8000   (docs at /docs)
#   Web app  http://localhost:3000   (Vite dev server, proxies /api to the API)
# First run creates backend/.venv and installs Python and npm dependencies.
# Ctrl+C stops both servers.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"

PYTHON="${PYTHON:-python3}"
command -v "$PYTHON" >/dev/null 2>&1 || PYTHON=python
command -v "$PYTHON" >/dev/null 2>&1 || { echo "Python 3 is required." >&2; exit 1; }
command -v npm >/dev/null 2>&1 || { echo "Node.js and npm are required." >&2; exit 1; }

# --- Backend -----------------------------------------------------------------
if [ ! -d "$BACKEND/.venv" ]; then
  echo "Creating backend virtual environment..."
  "$PYTHON" -m venv "$BACKEND/.venv"
fi
if [ -x "$BACKEND/.venv/bin/python" ]; then
  VENV_PY="$BACKEND/.venv/bin/python"
else
  VENV_PY="$BACKEND/.venv/Scripts/python.exe"   # Windows (Git Bash)
fi
"$VENV_PY" -m pip install -q -r "$BACKEND/requirements.txt"

if [ ! -f "$BACKEND/.env" ]; then
  cp "$BACKEND/.env.example" "$BACKEND/.env"
  echo "Created backend/.env from .env.example (all values optional)."
fi

# --- Frontend ----------------------------------------------------------------
if [ ! -d "$FRONTEND/node_modules" ]; then
  echo "Installing frontend dependencies..."
  (cd "$FRONTEND" && npm install)
fi

# --- Run both ----------------------------------------------------------------
cleanup() {
  trap - INT TERM EXIT
  kill "${API_PID:-}" "${WEB_PID:-}" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

(cd "$BACKEND" && "$VENV_PY" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload) &
API_PID=$!
(cd "$FRONTEND" && npm run dev) &
WEB_PID=$!

echo
echo "FolkSense AI 2.0"
echo "  Web app:  http://localhost:3000"
echo "  API docs: http://localhost:8000/docs"
echo "Press Ctrl+C to stop."
wait -n "$API_PID" "$WEB_PID"
