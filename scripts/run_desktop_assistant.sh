#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"

if [[ ! -x "$VENV_DIR/bin/ai-desktop-assistant" ]]; then
  echo "Desktop assistant CLI not found in $VENV_DIR" >&2
  exit 1
fi

if [[ -f "$ROOT_DIR/var/runtime.env" ]]; then
  # shellcheck disable=SC1090
  source "$ROOT_DIR/var/runtime.env"
fi

export QWEN_OMNI_ROOT_DIR="$ROOT_DIR"
exec "$VENV_DIR/bin/ai-desktop-assistant" run "$@"
