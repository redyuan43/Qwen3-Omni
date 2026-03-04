#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EMEET_ROOT="${AI_DESKTOP_ASSISTANT_EMEET_ROOT:-$ROOT_DIR/../emeet-pixy-face-tracker}"
EMEET_PYTHON="${AI_DESKTOP_ASSISTANT_EMEET_PYTHON:-$EMEET_ROOT/.venv/bin/python}"
HOST="${AI_DESKTOP_ASSISTANT_EMEET_BRIDGE_HOST:-127.0.0.1}"
PORT="${AI_DESKTOP_ASSISTANT_EMEET_BRIDGE_PORT:-8010}"
LOG_FILE="$ROOT_DIR/var/logs/emeet_bridge.log"
PID_FILE="$ROOT_DIR/var/pids/emeet_bridge.pid"
HEALTH_URL="http://$HOST:$PORT/healthz"

if [[ ! -x "$EMEET_PYTHON" ]]; then
  echo "EMEET bridge python not found: $EMEET_PYTHON" >&2
  exit 1
fi

mkdir -p "$(dirname "$LOG_FILE")" "$(dirname "$PID_FILE")"

if [[ -f "$PID_FILE" ]]; then
  if kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "EMEET bridge already running with PID $(cat "$PID_FILE")"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

export QWEN_OMNI_ROOT_DIR="$ROOT_DIR"
export AI_DESKTOP_ASSISTANT_EMEET_ROOT="$EMEET_ROOT"
export AI_DESKTOP_ASSISTANT_GALLERY_PATH="${AI_DESKTOP_ASSISTANT_GALLERY_PATH:-$EMEET_ROOT/var/face_gallery.json}"
export AI_DESKTOP_ASSISTANT_REC_MODEL_PATH="${AI_DESKTOP_ASSISTANT_REC_MODEL_PATH:-$EMEET_ROOT/models/arcfaceresnet100-8.onnx}"
export AI_DESKTOP_ASSISTANT_CAPTURE_DEVICE="${AI_DESKTOP_ASSISTANT_CAPTURE_DEVICE:-/dev/video0}"
export AI_DESKTOP_ASSISTANT_PTZ_DEVICE="${AI_DESKTOP_ASSISTANT_PTZ_DEVICE:-/dev/video0}"
export AI_DESKTOP_ASSISTANT_EMEET_CAMERA="${AI_DESKTOP_ASSISTANT_EMEET_CAMERA:-0}"
export PYTHONPATH="$ROOT_DIR/src${PYTHONPATH+:$PYTHONPATH}"

nohup "$EMEET_PYTHON" -u -m ai_desktop_assistant.emeet_bridge --host "$HOST" --port "$PORT" >> "$LOG_FILE" 2>&1 &
echo $! > "$PID_FILE"

for _ in $(seq 1 20); do
  if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
    echo "Started EMEET bridge with PID $(cat "$PID_FILE") on $HOST:$PORT"
    exit 0
  fi
  if ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    break
  fi
  sleep 1
done

echo "EMEET bridge failed to become ready on $HOST:$PORT" >&2
if [[ -f "$PID_FILE" ]] && ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  rm -f "$PID_FILE"
fi
tail -n 40 "$LOG_FILE" >&2 || true
exit 1
