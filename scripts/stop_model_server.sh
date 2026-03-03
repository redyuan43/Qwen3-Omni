#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="$ROOT_DIR/var/pids/model_server.pid"
PGID_FILE="$ROOT_DIR/var/pids/model_server.pgid"
PORT="${QWEN_OMNI_UPSTREAM_PORT:-8091}"
STOP_TIMEOUT_SECONDS="${STOP_TIMEOUT_SECONDS:-20}"

find_model_pids() {
  ps -eo pid=,cmd= | awk -v root="$ROOT_DIR" -v port="$PORT" '
    index($0, root) && index($0, "vllm serve") && index($0, "--port " port) {
      print $1
    }
  '
}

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

terminate_process_group() {
  local pgid="$1"
  [[ -n "$pgid" ]] || return 0

  kill -- "-$pgid" 2>/dev/null || true
  for _ in $(seq 1 "$STOP_TIMEOUT_SECONDS"); do
    if ! ps -eo pgid= | tr -d ' ' | grep -qx "$pgid"; then
      return 0
    fi
    sleep 1
  done

  kill -9 -- "-$pgid" 2>/dev/null || true
}

find_spawn_parent_pids() {
  ps -eo pid=,args= | awk '
    index($0, "from multiprocessing.spawn import spawn_main") {
      print $1
    }
  '
}

find_stale_vllm_runtime_pids() {
  ps -eo pid=,comm= | awk '
    $2 == "VLLM::EngineCore" || $2 == "VLLM::Worker" {
      print $1
    }
  '
}

PIDS=""
if [[ -f "$PID_FILE" ]]; then
  PIDS="$(cat "$PID_FILE")"
fi

PGIDS=""
if [[ -f "$PGID_FILE" ]]; then
  PGIDS="$(cat "$PGID_FILE")"
fi

EXTRA_PIDS="$(find_model_pids)"
if [[ -n "$EXTRA_PIDS" ]]; then
  if [[ -n "$PIDS" ]]; then
    PIDS+=$'\n'
  fi
  PIDS+="$EXTRA_PIDS"
fi

PIDS="$(printf '%s\n' "$PIDS" | awk 'NF {print $1}' | sort -u)"
PGIDS="$(printf '%s\n' "$PGIDS" | awk 'NF {print $1}' | sort -u)"

if [[ -z "$PIDS" && -z "$PGIDS" ]]; then
  rm -f "$PID_FILE"
  rm -f "$PGID_FILE"
  echo "Model server is not running"
fi

while IFS= read -r pid; do
  [[ -n "$pid" ]] || continue
  echo "Stopping model server PID $pid"
  terminate_pid "$pid"
done <<< "$PIDS"

while IFS= read -r pgid; do
  [[ -n "$pgid" ]] || continue
  echo "Stopping model server process group $pgid"
  terminate_process_group "$pgid"
done <<< "$PGIDS"

SPAWN_PIDS="$(find_spawn_parent_pids)"
if [[ -n "$SPAWN_PIDS" ]]; then
  while IFS= read -r pid; do
    [[ -n "$pid" ]] || continue
    echo "Stopping stale spawn parent PID $pid"
    terminate_pid "$pid"
  done <<< "$SPAWN_PIDS"
fi

STALE_VLLM_PIDS="$(find_stale_vllm_runtime_pids)"
if [[ -n "$STALE_VLLM_PIDS" ]]; then
  while IFS= read -r pid; do
    [[ -n "$pid" ]] || continue
    echo "Stopping stale vLLM runtime PID $pid"
    terminate_pid "$pid"
  done <<< "$STALE_VLLM_PIDS"
fi

rm -f "$PID_FILE"
rm -f "$PGID_FILE"
echo "Model server stopped"
