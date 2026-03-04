from __future__ import annotations

from pathlib import Path
import time

from ai_desktop_assistant.integrations.emeet_bridge_client import EmeetBridgeClient
from ai_desktop_assistant.session_store import SessionStore


def capture_single_frame(bridge_client: EmeetBridgeClient, store: SessionStore) -> Path:
    target = store.artifacts_dir("images") / f"frame-{int(time.time() * 1000)}.jpg"
    return bridge_client.capture_frame_to_path(target)
