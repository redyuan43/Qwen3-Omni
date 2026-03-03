#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MIN_DISK_KB=$((120 * 1024 * 1024))

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

for cmd in python3 nvidia-smi ffmpeg curl git; do
  need_cmd "$cmd"
done

ARCH="$(uname -m)"
if [[ "$ARCH" != "aarch64" ]]; then
  echo "Expected aarch64 host, got: $ARCH" >&2
  exit 1
fi

AVAILABLE_KB="$(df -Pk "$ROOT_DIR" | awk 'NR==2 {print $4}')"
if [[ "${AVAILABLE_KB:-0}" -lt "$MIN_DISK_KB" ]]; then
  echo "At least 120 GB of free disk is required. Available: ${AVAILABLE_KB} KB" >&2
  exit 1
fi

python3 - <<'PY'
import sys

try:
    import torch
except Exception as exc:
    raise SystemExit(f"PyTorch is required for GPU preflight on this host: {exc}")

if not torch.cuda.is_available():
    raise SystemExit("CUDA is not available.")

props = torch.cuda.get_device_properties(0)
print(f"GPU={props.name}")
print(f"TOTAL_MEMORY_GIB={props.total_memory / 1024**3:.2f}")
PY

BUSY="$(nvidia-smi --query-compute-apps=pid,process_name,used_gpu_memory --format=csv,noheader,nounits 2>/dev/null | awk -F',' '$3+0 > 10240 {print $1","$2","$3" MiB"}')"
if [[ -n "$BUSY" ]]; then
  echo "GPU has existing compute processes over 10 GiB. Stop them before loading Qwen3-Omni:" >&2
  echo "$BUSY" >&2
  exit 1
fi

echo "Preflight checks passed."

