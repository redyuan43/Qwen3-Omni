from pathlib import Path

from ai_desktop_assistant.models import PresenceState
from ai_desktop_assistant.runtime_state import RuntimeStateStore


def test_runtime_state_round_trip(tmp_path: Path) -> None:
    store = RuntimeStateStore(tmp_path / "runtime.json")
    saved = store.save(
        store.build(
            status="tracking",
            capture_device="/dev/video0",
            ptz_device="/dev/video0",
            target_label="dgx",
            presence_state=PresenceState.PRESENT,
            updated_at=1.0,
            last_seen_at=1.0,
        )
    )
    loaded = store.load()
    assert loaded == saved
    assert loaded.presence_state == PresenceState.PRESENT
