#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LEGACY_HUB_ROOT="${LEGACY_HUB_ROOT:-$HOME/.cache/huggingface/hub}"

RESOLVED_CACHE="$("$ROOT_DIR/.venv/bin/python" - <<'PY'
from qwen_omni_stack.config import load_settings

settings = load_settings()
print(settings.huggingface_home_dir)
print(settings.huggingface_hub_cache_dir)
PY
)"
mapfile -t RESOLVED_CACHE <<< "$RESOLVED_CACHE"
PROJECT_HF_HOME="${RESOLVED_CACHE[0]}"
PROJECT_HUB_ROOT="${RESOLVED_CACHE[1]}"

mkdir -p "$PROJECT_HUB_ROOT"

shopt -s nullglob
MOVED_COUNT=0
for source in "$LEGACY_HUB_ROOT"/models--*Qwen3-Omni*; do
  [[ -e "$source" ]] || continue
  base_name="$(basename "$source")"
  dest="$PROJECT_HUB_ROOT/$base_name"

  if [[ -L "$source" ]]; then
    resolved_source="$(readlink -f "$source")"
    if [[ "$resolved_source" == "$dest" ]]; then
      echo "Already consolidated: $base_name"
      continue
    fi
  fi

  if [[ -e "$dest" || -L "$dest" ]]; then
    echo "Destination already exists, skipping: $dest" >&2
    continue
  fi

  echo "Moving $source -> $dest"
  mv "$source" "$dest"
  ln -s "$dest" "$source"
  MOVED_COUNT=$((MOVED_COUNT + 1))
done

echo "Project HF_HOME: $PROJECT_HF_HOME"
echo "Project HF_HUB_CACHE: $PROJECT_HUB_ROOT"
echo "Consolidated model directories: $MOVED_COUNT"
