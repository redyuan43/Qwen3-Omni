#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT_DIR/.venv/bin/activate"
export QWEN_OMNI_ROOT_DIR="$ROOT_DIR"

MODE="dry-run"
ARGS=()
if [[ "${1:-}" == "--apply" ]]; then
  MODE="apply"
  ARGS+=("--apply")
  shift
fi

echo "Quarantine purge mode: $MODE"
python -m qwen_omni_stack.bundle_tools purge --root-dir "$ROOT_DIR" "${ARGS[@]}" "$@"
