#!/usr/bin/env bash
# Start Almirah for development: Django API (port 8000) + React app (port 5173).
#   ./dev.sh          set up if needed, migrate, run both
#   Ctrl+C            stop both
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"

say() { printf '\033[1;35m[almirah]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[almirah]\033[0m %s\n' "$*" >&2; exit 1; }

# ---------- checks ----------
command -v python3 >/dev/null || fail "python3 not found. Install Python 3.11+ first."
command -v npm >/dev/null || fail "npm not found. Install Node.js (https://nodejs.org) first."

port_busy() { command -v lsof >/dev/null && lsof -ti "tcp:$1" -sTCP:LISTEN >/dev/null 2>&1; }
for port in 8000 5173; do
  if port_busy "$port"; then
    fail "Port $port is already in use, probably by a server in another terminal. Stop it there (Ctrl+C) and run ./dev.sh again."
  fi
done

# ---------- first-time setup ----------
if [ ! -x "$BACKEND/.venv/bin/python" ]; then
  say "Creating the Python environment (first run only)…"
  python3 -m venv "$BACKEND/.venv"
  "$BACKEND/.venv/bin/pip" install --upgrade pip >/dev/null
  "$BACKEND/.venv/bin/pip" install -r "$BACKEND/requirements.txt"
fi

if [ ! -f "$BACKEND/.env" ]; then
  cp "$BACKEND/.env.example" "$BACKEND/.env"
  say "Created backend/.env from .env.example. Add your GEMINI_API_KEY there for AI tagging."
fi

if [ ! -d "$FRONTEND/node_modules" ]; then
  say "Installing frontend packages (first run only)…"
  (cd "$FRONTEND" && npm install)
fi

# Pick up new Python packages after a git pull.
if [ "$BACKEND/requirements.txt" -nt "$BACKEND/.venv/.installed" ]; then
  say "Updating Python packages…"
  "$BACKEND/.venv/bin/pip" install -q -r "$BACKEND/requirements.txt"
  touch "$BACKEND/.venv/.installed"
fi

# If PostgreSQL is chosen in .env, make sure it's actually running.
PG_DB="$(grep -E '^POSTGRES_DB=' "$BACKEND/.env" | tail -1 | cut -d= -f2- | tr -d '"' | tr -d "'" || true)"
if [ -n "$PG_DB" ] && command -v lsof >/dev/null && ! port_busy 5432; then
  fail "backend/.env uses PostgreSQL (POSTGRES_DB=$PG_DB), but nothing is running on port 5432. Start it with 'docker compose up -d', or set POSTGRES_DB= (empty) to use SQLite."
fi

say "Applying database migrations…"
(cd "$BACKEND" && .venv/bin/python manage.py migrate --no-input -v 0)

# ---------- run ----------
# Ctrl+C (or either server stopping) shuts everything down.
cleanup() {
  trap - INT TERM EXIT
  say "Stopping…"
  kill 0 2>/dev/null || true
}
trap cleanup INT TERM EXIT

# Prefix each line of a server's output, as soon as it arrives.
label() { while IFS= read -r line; do printf '%s %s\n' "$1" "$line"; done; }

(cd "$BACKEND" && PYTHONUNBUFFERED=1 exec .venv/bin/python manage.py runserver 8000) > >(label $'\033[36m[api]\033[0m') 2>&1 &
API=$!
(cd "$FRONTEND" && exec npm run dev -- --port 5173 --strictPort) > >(label $'\033[33m[web]\033[0m') 2>&1 &
WEB=$!

sleep 2
say "Almirah is running: open http://localhost:5173  (Ctrl+C to stop)"

while kill -0 "$API" 2>/dev/null && kill -0 "$WEB" 2>/dev/null; do
  sleep 1
done

if ! kill -0 "$API" 2>/dev/null; then
  say "The Django server stopped. Scroll up for the [api] error."
else
  say "The React server stopped. Scroll up for the [web] error."
fi
exit 1
