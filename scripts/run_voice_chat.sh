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
VOICE_INPUT_MODE="${AI_DESKTOP_ASSISTANT_VOICE_INPUT_MODE:-caps_hold}"

if [[ "$VOICE_INPUT_MODE" == "caps_hold" ]]; then
  if ! "$VENV_DIR/bin/python" - <<'PY'
from ai_desktop_assistant.voice_runtime.push_to_talk import detect_available_backends

backends = detect_available_backends()
if backends["can_use_keyboard"] or backends["pynput"] or backends["keyboard"]:
    raise SystemExit(0)
raise SystemExit(1)
PY
  then
    cat >&2 <<'EOF'
Missing push-to-talk backend for `voice-chat`.
Install desktop assistant dependencies with:
  ./.venv/bin/pip install --no-build-isolation -e '.[desktop_assistant]'

Or temporarily fall back to VAD:
  AI_DESKTOP_ASSISTANT_VOICE_INPUT_MODE=vad ./scripts/run_voice_chat.sh
EOF
    exit 1
  fi
fi

exec "$VENV_DIR/bin/ai-desktop-assistant" voice-chat "$@"
