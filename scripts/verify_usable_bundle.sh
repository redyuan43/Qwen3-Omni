#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT_DIR/.venv/bin/activate"
export QWEN_OMNI_ROOT_DIR="$ROOT_DIR"

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 /path/to/Qwen3-Omni-gptq4-usable-*.tar.zst" >&2
  exit 1
fi

python -m qwen_omni_stack.bundle_tools verify "$1"
