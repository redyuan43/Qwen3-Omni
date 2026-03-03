#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SAMPLES_DIR="$ROOT_DIR/var/samples"
mkdir -p "$SAMPLES_DIR"

download_if_missing() {
  local target="$1"
  local url="$2"
  if [[ ! -f "$target" ]]; then
    curl -L "$url" -o "$target"
  fi
}

download_if_missing \
  "$SAMPLES_DIR/mary_had_lamb.ogg" \
  "https://vllm-public-assets.s3.us-west-2.amazonaws.com/multimodal_asset/mary_had_lamb.ogg"

download_if_missing \
  "$SAMPLES_DIR/cherry_blossom.jpg" \
  "https://vllm-public-assets.s3.us-west-2.amazonaws.com/vision_model_images/cherry_blossom.jpg"

download_if_missing \
  "$SAMPLES_DIR/sample_demo_1.mp4" \
  "https://huggingface.co/datasets/raushan-testing-hf/videos-test/resolve/main/sample_demo_1.mp4"

printf '%s\n' \
  "What is shown in this media?" \
  > "$SAMPLES_DIR/sample_prompt.txt"

echo "Sample assets are ready in $SAMPLES_DIR"

