#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
LOG_FILE="$ROOT_DIR/var/logs/api_server.log"
PID_FILE="$ROOT_DIR/var/pids/api_server.pid"
RUNTIME_ENV_FILE="$ROOT_DIR/var/runtime.env"
HOST="${QWEN_OMNI_WRAPPER_HOST:-127.0.0.1}"
PORT="${QWEN_OMNI_WRAPPER_PORT:-8000}"

if [[ ! -x "$VENV_DIR/bin/uvicorn" ]]; then
  echo "uvicorn executable not found. Run scripts/bootstrap_env.sh first." >&2
  exit 1
fi

mkdir -p "$(dirname "$LOG_FILE")" "$(dirname "$PID_FILE")"

if [[ -f "$PID_FILE" ]]; then
  if kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "API server already running with PID $(cat "$PID_FILE")"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

source "$VENV_DIR/bin/activate"
if [[ -f "$RUNTIME_ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$RUNTIME_ENV_FILE"
fi
export QWEN_OMNI_ROOT_DIR="$ROOT_DIR"
if [[ -z "${HF_HOME:-}" || -z "${HF_HUB_CACHE:-}" ]]; then
  RESOLVED_CACHE="$("$VENV_DIR/bin/python" - <<'PY'
from qwen_omni_stack.config import load_settings

settings = load_settings()
print(settings.huggingface_home_dir)
print(settings.huggingface_hub_cache_dir)
PY
)"
  mapfile -t RESOLVED_CACHE <<< "$RESOLVED_CACHE"
  export HF_HOME="${HF_HOME:-${RESOLVED_CACHE[0]}}"
  export HF_HUB_CACHE="${HF_HUB_CACHE:-${RESOLVED_CACHE[1]}}"
  export HUGGINGFACE_HUB_CACHE="${HUGGINGFACE_HUB_CACHE:-${RESOLVED_CACHE[1]}}"
fi
nohup "$VENV_DIR/bin/uvicorn" qwen_omni_stack.api:app \
  --host "$HOST" \
  --port "$PORT" \
  >> "$LOG_FILE" 2>&1 &

echo $! > "$PID_FILE"
echo "Started API server with PID $(cat "$PID_FILE")"
