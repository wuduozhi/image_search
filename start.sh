#!/usr/bin/env bash
# 同时启动后端（FastAPI）与前端（Vite）。在项目根目录执行: ./start.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

for port in 8000 5173; do
  if lsof -ti ":$port" >/dev/null 2>&1; then
    echo "Stopping existing process on port $port"
    lsof -ti ":$port" | xargs kill -9 2>/dev/null || true
  fi
done

if [[ -f .env ]]; then
  set -a
  # shellcheck source=/dev/null
  source "$ROOT/.env"
  set +a
fi

cleanup() {
  echo ""
  echo "Shutting down..."
  [[ -n "${BACK_PID:-}" ]] && kill "$BACK_PID" 2>/dev/null || true
  [[ -n "${FRONT_PID:-}" ]] && kill "$FRONT_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "Starting API on http://127.0.0.1:8000 (docs: /docs)"
cd "$ROOT/backend"
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 &
BACK_PID=$!

echo "Starting Web on http://127.0.0.1:5173"
cd "$ROOT/web"
npm run dev -- --host 127.0.0.1 --port 5173 &
FRONT_PID=$!

echo "Press Ctrl+C to stop both."
wait
