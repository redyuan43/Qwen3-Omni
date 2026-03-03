#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT_DIR/.venv/bin/activate"
export QWEN_OMNI_ROOT_DIR="$ROOT_DIR"

python -m qwen_omni_stack.bundle_tools bundle --root-dir "$ROOT_DIR" "$@"
