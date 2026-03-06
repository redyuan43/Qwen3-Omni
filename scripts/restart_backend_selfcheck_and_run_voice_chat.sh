#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
MODEL_URL="${QWEN_OMNI_UPSTREAM_HEALTH_URL:-http://127.0.0.1:8091/v1/models}"
API_URL="${QWEN_OMNI_WRAPPER_HEALTH_URL:-http://127.0.0.1:8000/readyz}"
BACKEND_TIMEOUT_SECONDS="${BACKEND_TIMEOUT_SECONDS:-1800}"
SELFCHECK_DIR="${ROOT_DIR}/var/voice_selfcheck"
MIC_TEST_SECONDS="${VOICE_SELFCHECK_MIC_TEST_SECONDS:-2}"
PLAYBACK_TEST_SECONDS="${VOICE_SELFCHECK_PLAYBACK_TEST_SECONDS:-1}"
MODEL_LOG_FILE="${ROOT_DIR}/var/logs/model_server.log"
API_LOG_FILE="${ROOT_DIR}/var/logs/api_server.log"

wait_for_url() {
  local name="$1"
  local url="$2"
  local timeout_seconds="$3"
  local started_at
  started_at="$(date +%s)"

  while true; do
    if curl -fsS "$url" >/dev/null 2>&1; then
      echo "$name is ready: $url"
      return 0
    fi

    if (( "$(date +%s)" - started_at >= timeout_seconds )); then
      echo "Timed out waiting for $name: $url" >&2
      return 1
    fi
    sleep 2
  done
}

wait_for_url_verbose() {
  local name="$1"
  local url="$2"
  local timeout_seconds="$3"
  local log_file="$4"
  local started_at
  local next_report_at
  started_at="$(date +%s)"
  next_report_at="$started_at"

  while true; do
    if curl -fsS "$url" >/dev/null 2>&1; then
      echo "$name is ready: $url"
      return 0
    fi

    local now
    now="$(date +%s)"
    if (( now >= next_report_at )); then
      local elapsed
      elapsed=$(( now - started_at ))
      echo "Waiting for $name (${elapsed}s elapsed): $url"
      if [[ -f "$log_file" ]]; then
        tail -n 5 "$log_file" || true
      fi
      next_report_at=$(( now + 5 ))
    fi

    if (( now - started_at >= timeout_seconds )); then
      echo "Timed out waiting for $name: $url" >&2
      if [[ -f "$log_file" ]]; then
        echo "Last 20 lines from $log_file:" >&2
        tail -n 20 "$log_file" >&2 || true
      fi
      return 1
    fi
    sleep 2
  done
}

need_file() {
  local path="$1"
  [[ -e "$path" ]] || {
    echo "Missing required file: $path" >&2
    exit 1
  }
}

cat <<EOF
Restarting Qwen3-Omni voice chat stack with hardware self-check:
  1. Stop old Omni API/model server
  2. Start runtime services
  3. Wait for model/API to become ready
  4. Record ${MIC_TEST_SECONDS}s microphone sample
  5. Play ${PLAYBACK_TEST_SECONDS}s speaker test tone
  6. Launch always-on voice chat

When prompted, please speak a short sentence toward the microphone.
EOF

need_file "$VENV_DIR/bin/python"
need_file "$VENV_DIR/bin/ai-desktop-assistant"

mkdir -p "$SELFCHECK_DIR"

"$ROOT_DIR/scripts/stop_api_server.sh" || true
"$ROOT_DIR/scripts/stop_model_server.sh" || true

"$ROOT_DIR/scripts/preflight.sh"
"$ROOT_DIR/scripts/download_sample_assets.sh"
"$ROOT_DIR/scripts/start_model_server.sh"

wait_for_url_verbose "Omni model server" "$MODEL_URL" "$BACKEND_TIMEOUT_SECONDS" "$MODEL_LOG_FILE"

"$ROOT_DIR/scripts/start_api_server.sh"
wait_for_url_verbose "Omni wrapper API" "$API_URL" "$BACKEND_TIMEOUT_SECONDS" "$API_LOG_FILE"

echo
echo "Checking Python audio backends and local devices..."
"$VENV_DIR/bin/python" - <<'PY'
from __future__ import annotations

import json
import shutil

summary: dict[str, object] = {
    "has_arecord": shutil.which("arecord") is not None,
    "has_pw_play": shutil.which("pw-play") is not None,
    "has_aplay": shutil.which("aplay") is not None,
    "has_ffplay": shutil.which("ffplay") is not None,
    "has_xdotool": shutil.which("xdotool") is not None,
    "has_xset": shutil.which("xset") is not None,
}

try:
    from ai_desktop_assistant.voice_runtime.push_to_talk import detect_available_backends
except Exception as exc:
    summary["ptt_backends"] = {"error": str(exc)}
else:
    summary["ptt_backends"] = detect_available_backends()

try:
    import sounddevice as sd
except ModuleNotFoundError:
    summary["has_sounddevice"] = False
    summary["input_devices"] = None
    summary["output_devices"] = None
else:
    summary["has_sounddevice"] = True
    devices = sd.query_devices()
    summary["input_devices"] = sum(1 for dev in devices if dev["max_input_channels"] > 0)
    summary["output_devices"] = sum(1 for dev in devices if dev["max_output_channels"] > 0)

print(json.dumps(summary, ensure_ascii=True))
PY

MIC_WAV="$SELFCHECK_DIR/mic-test.wav"
PLAYBACK_WAV="$SELFCHECK_DIR/playback-test.wav"
rm -f "$MIC_WAV" "$PLAYBACK_WAV"

echo
echo "Microphone self-check: speak now for ${MIC_TEST_SECONDS} second(s)..."
VOICE_SELFCHECK_WAV="$MIC_WAV" \
VOICE_SELFCHECK_SECONDS="$MIC_TEST_SECONDS" \
"$VENV_DIR/bin/python" - <<'PY'
from __future__ import annotations

import os
from pathlib import Path

from ai_desktop_assistant import audio_io

target = Path(os.environ["VOICE_SELFCHECK_WAV"])
seconds = int(os.environ["VOICE_SELFCHECK_SECONDS"])
audio_io.record_wav(target, seconds, 16000, 1)
size = target.stat().st_size
if size <= 44:
    raise SystemExit(f"Microphone self-check WAV is too small: {size} bytes")
print(f"MIC_TEST_WAV={target}")
print(f"MIC_TEST_BYTES={size}")
PY

echo
echo "Playback self-check: you should hear a short test tone..."
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "sine=frequency=880:duration=${PLAYBACK_TEST_SECONDS}" \
  -ac 1 -ar 24000 "$PLAYBACK_WAV"

VOICE_SELFCHECK_WAV="$PLAYBACK_WAV" \
"$VENV_DIR/bin/python" - <<'PY'
from __future__ import annotations

import os
from pathlib import Path

from ai_desktop_assistant import audio_io

target = Path(os.environ["VOICE_SELFCHECK_WAV"])
audio_io.play_wav(target)
print(f"PLAYBACK_TEST_WAV={target}")
PY

echo
echo "Self-check passed. Launching always-on voice chat."
exec "$ROOT_DIR/scripts/run_voice_chat.sh" "$@"
