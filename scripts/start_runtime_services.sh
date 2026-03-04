#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
RUNTIME_ENV_FILE="$ROOT_DIR/var/runtime.env"

if [[ ! -x "$VENV_DIR/bin/vllm" || ! -x "$VENV_DIR/bin/uvicorn" || ! -f "$RUNTIME_ENV_FILE" ]]; then
  echo "Existing Omni runtime environment is incomplete." >&2
  echo "Run ./scripts/bootstrap_env.sh once, then retry ./scripts/start_runtime_services.sh" >&2
  exit 1
fi

"$ROOT_DIR/scripts/preflight.sh"
"$ROOT_DIR/scripts/download_sample_assets.sh"
"$ROOT_DIR/scripts/start_model_server.sh"

for _ in $(seq 1 180); do
  if curl -fsS "http://127.0.0.1:8091/v1/models" >/dev/null 2>&1; then
    break
  fi
  sleep 10
done

if ! curl -fsS "http://127.0.0.1:8091/v1/models" >/dev/null 2>&1; then
  echo "Timed out waiting for the model server to become ready." >&2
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
Omni runtime services are ready.

Recommended follow-up:
  ./scripts/start_emeet_bridge.sh
  ./.venv/bin/ai-desktop-assistant status
EOF
