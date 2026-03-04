#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT_DIR/var/pids/emeet_bridge.pid"

if [[ ! -f "$PID_FILE" ]]; then
  echo "EMEET bridge is not running"
  exit 0
fi

PID="$(cat "$PID_FILE")"
if kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  echo "Stopped EMEET bridge PID $PID"
else
  echo "EMEET bridge PID $PID was not running"
fi
rm -f "$PID_FILE"
