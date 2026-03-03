#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT_DIR/var/pids/api_server.pid"
STOP_TIMEOUT_SECONDS="${STOP_TIMEOUT_SECONDS:-10}"

terminate_pid() {
  local pid="$1"
  if ! kill -0 "$pid" 2>/dev/null; then
    return 0
  fi
  kill "$pid" 2>/dev/null || true
  for _ in $(seq 1 "$STOP_TIMEOUT_SECONDS"); do
    if ! kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
    sleep 1
  done
  kill -9 "$pid" 2>/dev/null || true
}

if [[ -f "$PID_FILE" ]]; then
  PID="$(cat "$PID_FILE")"
  echo "Stopping API server PID $PID"
  terminate_pid "$PID"
  rm -f "$PID_FILE"
else
  echo "API server is not running"
fi
