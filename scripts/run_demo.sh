#!/usr/bin/env bash
# Start the CausalTwin API (port 8000) and the Phase 5 console (port 5173) together.
#
#   scripts/run_demo.sh
#
# Then open http://localhost:5173. Ctrl-C stops both.
# Environment:
#   CAUSALTWIN_PYTHON   python interpreter to use (default: .venv/bin/python, else python3)
#   API_PORT            backend port (default 8000; the console reads VITE_API_BASE_URL)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
API_PORT="${API_PORT:-8000}"

if [[ -n "${CAUSALTWIN_PYTHON:-}" ]]; then
  PY="$CAUSALTWIN_PYTHON"
elif [[ -x "$ROOT/.venv/bin/python" ]]; then
  PY="$ROOT/.venv/bin/python"
else
  PY="python3"
fi

if ! "$PY" -c "import fastapi, uvicorn" >/dev/null 2>&1; then
  echo "error: $PY cannot import fastapi/uvicorn. Install the backend first: pip install -e 'backend[dev]'" >&2
  exit 1
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "error: npm not found. Install Node.js 20+ to run the console." >&2
  exit 1
fi
if [[ ! -d "$ROOT/frontend/node_modules" ]]; then
  echo "Installing frontend dependencies (npm ci)…"
  (cd "$ROOT/frontend" && npm ci)
fi

pids=()
cleanup() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Starting API on http://localhost:${API_PORT} …"
(cd "$ROOT/backend" && exec "$PY" -m uvicorn app.main:app --port "$API_PORT") &
pids+=($!)

for _ in $(seq 1 60); do
  if curl -fsS "http://localhost:${API_PORT}/health" >/dev/null 2>&1; then break; fi
  sleep 0.5
done
if ! curl -fsS "http://localhost:${API_PORT}/health" >/dev/null 2>&1; then
  echo "error: API did not become healthy on port ${API_PORT}" >&2
  exit 1
fi

echo "Starting console on http://localhost:5173 …"
(cd "$ROOT/frontend" && VITE_API_BASE_URL="${VITE_API_BASE_URL:-http://localhost:${API_PORT}}" exec ./node_modules/.bin/vite) &
pids+=($!)

wait
