#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL_NAME="${QWEN_OMNI_MODEL_NAME:-}"
READY_URL="${QWEN_OMNI_READY_URL:-http://127.0.0.1:8091/v1/models}"
CHECK_INTERVAL_SECONDS="${CHECK_INTERVAL_SECONDS:-300}"
MAX_CHECKS="${MAX_CHECKS:-1}"
MODEL_TOTAL_GB="${MODEL_TOTAL_GB:-}"

if [[ -z "$MODEL_NAME" && -x "$ROOT_DIR/.venv/bin/python" ]]; then
  MODEL_NAME="$("$ROOT_DIR/.venv/bin/python" - <<'PY'
from qwen_omni_stack.config import load_settings

print(load_settings().model_name)
PY
)"
fi

if [[ -z "$MODEL_NAME" ]]; then
  MODEL_NAME="thomasip/Qwen3-Omni-30B-A3B-Instruct-GPTQ-4bit"
fi

MODEL_CACHE_DIR="$("$ROOT_DIR/.venv/bin/python" - "$MODEL_NAME" <<'PY'
import sys
from qwen_omni_stack.config import huggingface_cache_dir

print(huggingface_cache_dir(sys.argv[1]))
PY
)"
MODEL_BLOBS_DIR="$MODEL_CACHE_DIR/blobs"

bytes_to_gib() {
  python3 - "$1" <<'PY'
import sys

value = int(sys.argv[1])
print(f"{value / 1024**3:.2f}")
PY
}

current_bytes() {
  python3 - "$MODEL_BLOBS_DIR" <<'PY'
from pathlib import Path
import sys

root = Path(sys.argv[1])
if not root.exists():
    print(0)
    raise SystemExit(0)

total = 0
for path in root.rglob("*"):
    if path.is_file():
        try:
            total += path.stat().st_size
        except FileNotFoundError:
            pass
print(total)
PY
}

detected_total_gb() {
  python3 - "$MODEL_CACHE_DIR" <<'PY'
from pathlib import Path
import json
import sys

root = Path(sys.argv[1])
refs_main = root / "refs" / "main"
if not refs_main.exists():
    print("")
    raise SystemExit(0)

revision = refs_main.read_text().strip()
if not revision:
    print("")
    raise SystemExit(0)

index_path = root / "snapshots" / revision / "model.safetensors.index.json"
if not index_path.exists():
    print("")
    raise SystemExit(0)

data = json.loads(index_path.read_text())
total_size = data.get("metadata", {}).get("total_size")
if not total_size:
    print("")
    raise SystemExit(0)

print(f"{total_size / 1024**3:.2f}")
PY
}

incomplete_count() {
  find "$MODEL_CACHE_DIR" -type f -name '*.incomplete' 2>/dev/null | wc -l | tr -d ' '
}

check_once() {
  local size_bytes size_gib incomplete ready_status percent remaining_gib effective_total_gb
  size_bytes="$(current_bytes)"
  size_gib="$(bytes_to_gib "$size_bytes")"
  incomplete="$(incomplete_count)"
  ready_status="not_ready"
  effective_total_gb="$MODEL_TOTAL_GB"
  if [[ -z "$effective_total_gb" ]]; then
    effective_total_gb="$(detected_total_gb)"
  fi
  if curl -fsS --max-time 2 "$READY_URL" >/dev/null 2>&1; then
    ready_status="ready"
  fi
  if [[ -n "$effective_total_gb" ]]; then
    percent="$(python3 - "$size_gib" "$effective_total_gb" <<'PY'
import sys

current = float(sys.argv[1])
total = float(sys.argv[2])
percent = 0.0 if total <= 0 else min(100.0, current / total * 100.0)
print(f"{percent:.1f}")
PY
)"
    remaining_gib="$(python3 - "$size_gib" "$effective_total_gb" <<'PY'
import sys

current = float(sys.argv[1])
total = float(sys.argv[2])
print(f"{max(0.0, total - current):.2f}")
PY
)"
  else
    percent="unknown"
    remaining_gib="unknown"
  fi
  printf '[%s] model=%s size_gib=%s progress=%s%% remaining_gib=%s incomplete_files=%s ready=%s\n' \
    "$(date -Iseconds)" "$MODEL_NAME" "$size_gib" "$percent" "$remaining_gib" "$incomplete" "$ready_status"
}

for check_index in $(seq 1 "$MAX_CHECKS"); do
  sleep "$CHECK_INTERVAL_SECONDS"
  check_once
done
