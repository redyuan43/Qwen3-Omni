#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
RUNTIME_ENV_FILE="$ROOT_DIR/var/runtime.env"

"$ROOT_DIR/scripts/preflight.sh"
"$ROOT_DIR/scripts/bootstrap_env.sh"
"$ROOT_DIR/scripts/download_sample_assets.sh"

if [[ -f "$RUNTIME_ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$RUNTIME_ENV_FILE"
fi
export QWEN_OMNI_ROOT_DIR="$ROOT_DIR"
RESOLVED_SETTINGS="$("$VENV_DIR/bin/python" - <<'PY'
from qwen_omni_stack.config import load_settings

settings = load_settings()
print(settings.model_profile)
print(settings.model_name)
print(settings.stage_config_path)
PY
)"
mapfile -t RESOLVED_SETTINGS <<< "$RESOLVED_SETTINGS"

MODEL_PROFILE="${RESOLVED_SETTINGS[0]}"
MODEL_NAME="${RESOLVED_SETTINGS[1]}"
STAGE_CONFIG="${RESOLVED_SETTINGS[2]}"
MODEL_READY_TIMEOUT_SECONDS=1800
if [[ "$MODEL_PROFILE" == "bf16" ]]; then
  MODEL_READY_TIMEOUT_SECONDS=2700
fi
MODEL_READY_POLLS=$((MODEL_READY_TIMEOUT_SECONDS / 10))

echo "Starting stack for profile=$MODEL_PROFILE"
echo "Resolved model=$MODEL_NAME"
echo "Resolved stage config=$STAGE_CONFIG"
"$ROOT_DIR/scripts/start_model_server.sh"

for _ in $(seq 1 "$MODEL_READY_POLLS"); do
  if curl -fsS "http://127.0.0.1:8091/v1/models" >/dev/null 2>&1; then
    break
  fi
  sleep 10
done

if ! curl -fsS "http://127.0.0.1:8091/v1/models" >/dev/null 2>&1; then
  echo "Timed out waiting for the model server to become ready for profile=$MODEL_PROFILE." >&2
  exit 1
fi

"$ROOT_DIR/scripts/start_api_server.sh"

for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:8000/readyz" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

if ! curl -fsS "http://127.0.0.1:8000/readyz" >/dev/null 2>&1; then
  echo "Timed out waiting for the wrapper API to become ready." >&2
  exit 1
fi

cat <<'EOF'
Stack is ready.

Example commands:
  .venv/bin/qwen-omni-client ping
  .venv/bin/qwen-omni-client infer --prompt "Describe the image." --image var/samples/cherry_blossom.jpg
  .venv/bin/qwen-omni-client infer --prompt "Summarize the audio." --audio var/samples/mary_had_lamb.ogg
EOF
