#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PATCH_DIR="$ROOT_DIR/patches/vllm-omni"
TARGET_DIR="$ROOT_DIR/.vendor/vllm-omni"

if [[ ! -d "$PATCH_DIR" ]]; then
  echo "Patch directory not found: $PATCH_DIR" >&2
  exit 1
fi

if [[ ! -d "$TARGET_DIR/.git" ]]; then
  echo "vLLM-Omni git checkout not found: $TARGET_DIR" >&2
  exit 1
fi

shopt -s nullglob
PATCHES=("$PATCH_DIR"/*.patch)
shopt -u nullglob

if [[ ${#PATCHES[@]} -eq 0 ]]; then
  echo "No vLLM-Omni patches to apply."
  exit 0
fi

for patch_file in "${PATCHES[@]}"; do
  echo "Applying $(basename "$patch_file")"
  if git -C "$TARGET_DIR" apply --check "$patch_file"; then
    git -C "$TARGET_DIR" apply "$patch_file"
    continue
  fi
  if git -C "$TARGET_DIR" apply --reverse --check "$patch_file"; then
    echo "$(basename "$patch_file") already applied"
    continue
  fi
  echo "Failed to apply patch: $patch_file" >&2
  exit 1
done
