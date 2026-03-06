from __future__ import annotations

from pathlib import Path
from uuid import uuid4
import json

from ai_desktop_assistant.models import PresenceState, RuntimeState


class RuntimeStateStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> RuntimeState:
        if not self._path.exists():
            return RuntimeState(updated_at=0.0)
        return RuntimeState.model_validate(json.loads(self._path.read_text(encoding="utf-8")))

    def save(self, state: RuntimeState) -> RuntimeState:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.with_name(f"{self._path.name}.{uuid4().hex}.tmp")
        tmp_path.write_text(state.model_dump_json(indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(self._path)
        return state

    def build(
        self,
        *,
        status: str,
        capture_device: str | None,
        ptz_device: str | None,
        target_label: str,
        presence_state: PresenceState,
        updated_at: float,
        last_seen_at: float | None = None,
        last_error: str | None = None,
    ) -> RuntimeState:
        return RuntimeState(
            status=status,
            capture_device=capture_device,
            ptz_device=ptz_device,
            target_label=target_label,
            presence_state=presence_state,
            last_seen_at=last_seen_at,
            last_error=last_error,
            updated_at=updated_at,
        )
