#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$ROOT_DIR/.venv"
CLI="$VENV_DIR/bin/ai-desktop-assistant"

if [[ ! -x "$CLI" ]]; then
  echo "Desktop assistant CLI not found in $VENV_DIR" >&2
  exit 1
fi

if [[ -f "$ROOT_DIR/var/runtime.env" ]]; then
  # shellcheck disable=SC1090
  source "$ROOT_DIR/var/runtime.env"
fi

export QWEN_OMNI_ROOT_DIR="$ROOT_DIR"

usage() {
  cat <<'EOF'
Voice-first frontend wrapper for AI Desktop Assistant.

Usage:
  ./scripts/run_desktop_voice_frontend.sh status
  ./scripts/run_desktop_voice_frontend.sh note [seconds]
  ./scripts/run_desktop_voice_frontend.sh note-text "text to save"
  ./scripts/run_desktop_voice_frontend.sh resume
  ./scripts/run_desktop_voice_frontend.sh summarize
  ./scripts/run_desktop_voice_frontend.sh ask-desk "your question"
  ./scripts/run_desktop_voice_frontend.sh daemon

Defaults:
  note seconds: 5
  all interactive responses use speech output by default
EOF
}

cmd="${1:-}"
case "$cmd" in
  status)
    exec "$CLI" status
    ;;
  note)
    seconds="${2:-5}"
    exec "$CLI" note --record-seconds "$seconds" --speak
    ;;
  note-text)
    if [[ $# -lt 2 ]]; then
      echo "note-text requires a text argument." >&2
      usage
      exit 1
    fi
    shift
    exec "$CLI" note --text "$*" --speak
    ;;
  resume)
    exec "$CLI" resume --speak
    ;;
  summarize)
    exec "$CLI" summarize --speak
    ;;
  ask-desk)
    if [[ $# -lt 2 ]]; then
      echo "ask-desk requires a prompt argument." >&2
      usage
      exit 1
    fi
    shift
    exec "$CLI" ask-desk --prompt "$*" --capture-frame --speak
    ;;
  daemon)
    exec "$ROOT_DIR/scripts/run_desktop_assistant.sh"
    ;;
  ""|-h|--help|help)
    usage
    ;;
  *)
    echo "Unknown command: $cmd" >&2
    usage
    exit 1
    ;;
esac
