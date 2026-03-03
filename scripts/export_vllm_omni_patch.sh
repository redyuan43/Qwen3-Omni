#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET_DIR="$ROOT_DIR/.vendor/vllm-omni"
PATCH_DIR="$ROOT_DIR/patches/vllm-omni"
PATCH_FILE="$PATCH_DIR/0001-local-qwen3-omni-compat.patch"

mkdir -p "$PATCH_DIR"

if [[ ! -d "$TARGET_DIR/.git" ]]; then
  echo "vLLM-Omni git checkout not found: $TARGET_DIR" >&2
  exit 1
fi

FILES=(
  vllm_omni/engine/arg_utils.py
  vllm_omni/engine/input_processor.py
  vllm_omni/model_executor/models/qwen3_omni/qwen3_moe.py
  vllm_omni/model_executor/models/qwen3_omni/qwen3_omni.py
  vllm_omni/model_executor/models/qwen3_omni/qwen3_omni_code2wav.py
  vllm_omni/model_executor/models/qwen3_omni/qwen3_omni_moe_talker.py
  vllm_omni/model_executor/models/qwen3_omni/qwen3_omni_moe_thinker.py
  vllm_omni/model_executor/stage_input_processors/qwen3_omni.py
)

git -C "$TARGET_DIR" diff -- "${FILES[@]}" >"$PATCH_FILE"

if [[ ! -s "$PATCH_FILE" ]]; then
  echo "Generated patch is empty: $PATCH_FILE" >&2
  exit 1
fi

echo "Exported vLLM-Omni patch to $PATCH_FILE"
