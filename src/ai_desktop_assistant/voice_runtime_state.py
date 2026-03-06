from __future__ import annotations

from pathlib import Path
from uuid import uuid4
import json

from ai_desktop_assistant.models import IntentKind, VoiceRuntimeState, WakeState


class VoiceRuntimeStateStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def load(self) -> VoiceRuntimeState:
        if not self._path.exists():
            return VoiceRuntimeState(updated_at=0.0)
        return VoiceRuntimeState.model_validate(json.loads(self._path.read_text(encoding="utf-8")))

    def save(self, state: VoiceRuntimeState) -> VoiceRuntimeState:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.with_name(f"{self._path.name}.{uuid4().hex}.tmp")
        tmp_path.write_text(state.model_dump_json(indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(self._path)
        return state

    def build(
        self,
        *,
        status: str,
        updated_at: float,
        wake_state: WakeState = WakeState.SLEEPING,
        voice_enabled: bool = True,
        wake_word_enabled: bool = True,
        open_chat_enabled: bool = True,
        last_heard_at: float | None = None,
        last_wake_at: float | None = None,
        last_intent: IntentKind | None = None,
        last_transcript: str | None = None,
        last_error: str | None = None,
    ) -> VoiceRuntimeState:
        return VoiceRuntimeState(
            status=status,
            wake_state=wake_state,
            voice_enabled=voice_enabled,
            wake_word_enabled=wake_word_enabled,
            open_chat_enabled=open_chat_enabled,
            last_heard_at=last_heard_at,
            last_wake_at=last_wake_at,
            last_intent=last_intent,
            last_transcript=last_transcript,
            last_error=last_error,
            updated_at=updated_at,
        )
