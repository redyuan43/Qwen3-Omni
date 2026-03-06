#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL_URL="${QWEN_OMNI_UPSTREAM_HEALTH_URL:-http://127.0.0.1:8091/v1/models}"
API_URL="${QWEN_OMNI_WRAPPER_HEALTH_URL:-http://127.0.0.1:8000/readyz}"
BACKEND_TIMEOUT_SECONDS="${BACKEND_TIMEOUT_SECONDS:-1800}"

wait_for_url() {
  local name="$1"
  local url="$2"
  local timeout_seconds="$3"
  local started_at
  started_at="$(date +%s)"

  while true; do
    if curl -fsS "$url" >/dev/null 2>&1; then
      echo "$name is ready: $url"
      return 0
    fi

    if (( "$(date +%s)" - started_at >= timeout_seconds )); then
      echo "Timed out waiting for $name: $url" >&2
      return 1
    fi
    sleep 2
  done
}

cat <<'EOF'
Restarting Qwen3-Omni voice chat stack:
  1. Stop old Omni API/model server
  2. Start runtime services
  3. Wait for model/API to become ready
  4. Launch always-on voice chat
EOF

"$ROOT_DIR/scripts/stop_api_server.sh" || true
"$ROOT_DIR/scripts/stop_model_server.sh" || true

"$ROOT_DIR/scripts/start_runtime_services.sh"

wait_for_url "Omni model server" "$MODEL_URL" "$BACKEND_TIMEOUT_SECONDS"
wait_for_url "Omni wrapper API" "$API_URL" "$BACKEND_TIMEOUT_SECONDS"

exec "$ROOT_DIR/scripts/run_voice_chat.sh" "$@"
