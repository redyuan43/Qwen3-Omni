#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLIENT="$ROOT_DIR/.venv/bin/qwen-omni-client"
PYTHON_BIN="$ROOT_DIR/.venv/bin/python"
SAMPLES_DIR="$ROOT_DIR/var/samples"
OUTPUT_DIR="$ROOT_DIR/var/outputs"
EXPECTED_PROFILE="${QWEN_OMNI_MODEL_PROFILE:-gptq4}"

if [[ ! -x "$CLIENT" ]]; then
  echo "CLI executable not found. Run scripts/bootstrap_env.sh first." >&2
  exit 1
fi

"$ROOT_DIR/scripts/download_sample_assets.sh"
mkdir -p "$OUTPUT_DIR"

READYZ_PAYLOAD="$(curl -fsS "http://127.0.0.1:8000/readyz")"
EXPECTED_PROFILE="$EXPECTED_PROFILE" READYZ_PAYLOAD="$READYZ_PAYLOAD" "$PYTHON_BIN" - <<'PY'
import json
import os

payload = json.loads(os.environ["READYZ_PAYLOAD"])
expected_profile = os.environ["EXPECTED_PROFILE"]
actual_profile = payload.get("model_profile")
if actual_profile != expected_profile:
    raise SystemExit(
        f"readyz returned model_profile={actual_profile!r}, expected {expected_profile!r}. "
        f"stage_config={payload.get('stage_config')}"
    )
print(
    f"Smoke test target profile={actual_profile} "
    f"model={payload.get('upstream_model')} "
    f"stage_config={payload.get('stage_config')}"
)
PY

"$CLIENT" ping
"$CLIENT" infer --prompt "Give a short summary." --output-modalities text
"$CLIENT" infer --prompt "Answer briefly and speak the answer." --output-modalities audio --save-audio "$OUTPUT_DIR/text_to_audio.wav"
"$CLIENT" infer --prompt "Describe the image." --image "$SAMPLES_DIR/cherry_blossom.jpg" --output-modalities text
"$CLIENT" infer --prompt "Transcribe or summarize this audio." --audio "$SAMPLES_DIR/mary_had_lamb.ogg" --output-modalities text
"$CLIENT" infer --prompt "Describe the video." --video "$SAMPLES_DIR/sample_demo_1.mp4" --output-modalities text
"$CLIENT" infer \
  --prompt "Use all inputs and answer briefly, then generate speech." \
  --audio "$SAMPLES_DIR/mary_had_lamb.ogg" \
  --image "$SAMPLES_DIR/cherry_blossom.jpg" \
  --video "$SAMPLES_DIR/sample_demo_1.mp4" \
  --output-modalities text,audio \
  --save-audio "$OUTPUT_DIR/mixed_modalities.wav"

for artifact in "$OUTPUT_DIR/text_to_audio.wav" "$OUTPUT_DIR/mixed_modalities.wav"; do
  if [[ ! -f "$artifact" ]]; then
    echo "Missing expected audio artifact: $artifact" >&2
    exit 1
  fi
  SIZE="$(stat -c '%s' "$artifact")"
  if [[ "$SIZE" -le 1024 ]]; then
    echo "Audio artifact is too small: $artifact ($SIZE bytes)" >&2
    exit 1
  fi
done

echo "Smoke tests completed successfully."
