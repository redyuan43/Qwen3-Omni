#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

cat <<'EOF'
Starting AI Desktop Assistant backend services:
  1. Omni model server
  2. Omni wrapper API
  3. EMEET frontend bridge
EOF

"$ROOT_DIR/scripts/start_runtime_services.sh"
"$ROOT_DIR/scripts/start_emeet_bridge.sh"

cat <<'EOF'
Backend services are ready.

Useful follow-ups:
  ./.venv/bin/ai-desktop-assistant status
  ./scripts/run_desktop_voice_frontend.sh resume
  ./scripts/run_desktop_voice_frontend.sh note 5
EOF
