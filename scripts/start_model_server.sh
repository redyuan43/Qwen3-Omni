#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
LOG_FILE="$ROOT_DIR/var/logs/model_server.log"
PID_FILE="$ROOT_DIR/var/pids/model_server.pid"
PGID_FILE="$ROOT_DIR/var/pids/model_server.pgid"
RUNTIME_ENV_FILE="$ROOT_DIR/var/runtime.env"
HOST="${QWEN_OMNI_UPSTREAM_HOST:-127.0.0.1}"
PORT="${QWEN_OMNI_UPSTREAM_PORT:-8091}"

if [[ ! -x "$VENV_DIR/bin/vllm" ]]; then
  echo "vLLM CLI not found in .venv. Run scripts/bootstrap_env.sh first." >&2
  exit 1
fi

mkdir -p "$(dirname "$LOG_FILE")" "$(dirname "$PID_FILE")"

if [[ -f "$PID_FILE" ]]; then
  EXISTING_PID="$(cat "$PID_FILE")"
  if kill -0 "$EXISTING_PID" 2>/dev/null; then
    echo "Model server already running with PID $EXISTING_PID"
    exit 0
  fi
  rm -f "$PID_FILE"
  rm -f "$PGID_FILE"
fi

source "$VENV_DIR/bin/activate"
if [[ -f "$RUNTIME_ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$RUNTIME_ENV_FILE"
fi
export QWEN_OMNI_ROOT_DIR="$ROOT_DIR"
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"
export VLLM_TARGET_DEVICE="${VLLM_TARGET_DEVICE:-cuda}"
export VLLM_LOGGING_LEVEL="${VLLM_LOGGING_LEVEL:-INFO}"
export QWEN_OMNI_DISABLE_LOCAL_SHM_BROADCAST="${QWEN_OMNI_DISABLE_LOCAL_SHM_BROADCAST:-1}"

RESOLVED_SETTINGS="$("$VENV_DIR/bin/python" - <<'PY'
from qwen_omni_stack.config import load_settings

settings = load_settings()
print(settings.model_profile)
print(settings.model_name)
print(settings.runtime_model_source)
print(settings.stage_config_path)
print(settings.huggingface_home_dir)
print(settings.huggingface_hub_cache_dir)
PY
)"
mapfile -t RESOLVED_SETTINGS <<< "$RESOLVED_SETTINGS"

MODEL_PROFILE="${RESOLVED_SETTINGS[0]}"
MODEL_NAME="${RESOLVED_SETTINGS[1]}"
RUNTIME_MODEL_SOURCE="${RESOLVED_SETTINGS[2]}"
STAGE_CONFIG="${RESOLVED_SETTINGS[3]}"
HF_HOME_DIR="${RESOLVED_SETTINGS[4]}"
HF_HUB_CACHE_DIR="${RESOLVED_SETTINGS[5]}"
export HF_HOME="${HF_HOME:-$HF_HOME_DIR}"
export HF_HUB_CACHE="${HF_HUB_CACHE:-$HF_HUB_CACHE_DIR}"
export HUGGINGFACE_HUB_CACHE="${HUGGINGFACE_HUB_CACHE:-$HF_HUB_CACHE_DIR}"

if [[ ! -f "$STAGE_CONFIG" ]]; then
  echo "Stage config file not found: $STAGE_CONFIG" >&2
  exit 1
fi

CUDA_PROBE_OUTPUT="$("$VENV_DIR/bin/python" - <<'PY' 2>&1
import os
import sys

try:
    import torch
except Exception as exc:
    print(f"FATAL: failed to import torch: {exc}")
    sys.exit(1)

if not torch.cuda.is_available():
    print("FATAL: torch.cuda.is_available() is False")
    try:
        print(f"torch.version.cuda={torch.version.cuda}")
    except Exception:
        pass
    sys.exit(2)

try:
    import vllm  # noqa: F401
    import vllm._C  # noqa: F401
except Exception as exc:
    print(f"FATAL: failed to import vllm runtime: {exc}")
    sys.exit(3)

device_name = torch.cuda.get_device_name(0)
capability = torch.cuda.get_device_capability(0)
print(f"CUDA probe OK: {device_name} sm_{capability[0]}{capability[1]}")
PY
)" || {
  {
    printf '[%s] Startup preflight failed\n' "$(date -Iseconds)"
    printf '%s\n' "$CUDA_PROBE_OUTPUT"
  } >> "$LOG_FILE"
  echo "$CUDA_PROBE_OUTPUT" >&2
  exit 1
}

if [[ -n "${TRITON_PTXAS_PATH:-}" ]]; then
  CLEAN_PATH=""
  IFS=':' read -r -a PATH_PARTS <<< "${PATH:-}"
  for path_part in "${PATH_PARTS[@]}"; do
    if [[ "$path_part" == "/usr/local/cuda/bin" ]]; then
      continue
    fi
    if [[ -n "$CLEAN_PATH" ]]; then
      CLEAN_PATH+=":"
    fi
    CLEAN_PATH+="$path_part"
  done
  export PATH="$CLEAN_PATH"
fi

{
  printf '[%s] Starting model server\n' "$(date -Iseconds)"
  printf 'profile=%s\n' "$MODEL_PROFILE"
  printf 'model=%s\n' "$MODEL_NAME"
  printf 'runtime_model_source=%s\n' "$RUNTIME_MODEL_SOURCE"
  printf 'stage_config=%s\n' "$STAGE_CONFIG"
  printf 'hf_home=%s\n' "$HF_HOME"
  printf 'hf_hub_cache=%s\n' "$HF_HUB_CACHE"
  printf 'host=%s port=%s\n' "$HOST" "$PORT"
  printf 'triton_ptxas=%s\n' "${TRITON_PTXAS_PATH:-}"
  printf '%s\n' "$CUDA_PROBE_OUTPUT"
} >> "$LOG_FILE"

nohup "$VENV_DIR/bin/vllm" serve "$RUNTIME_MODEL_SOURCE" \
  --omni \
  --host "$HOST" \
  --port "$PORT" \
  --stage-configs-path "$STAGE_CONFIG" \
  >> "$LOG_FILE" 2>&1 &

echo $! > "$PID_FILE"
ps -o pgid= "$!" | tr -d ' ' > "$PGID_FILE"
echo "Started model server with PID $(cat "$PID_FILE") for profile $MODEL_PROFILE"
