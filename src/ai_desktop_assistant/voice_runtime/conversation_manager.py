from __future__ import annotations

from dataclasses import dataclass, field
import time

from ai_desktop_assistant.models import ConversationTurn


@dataclass(slots=True)
class ConversationManager:
    timeout_seconds: float
    turns: list[ConversationTurn] = field(default_factory=list)
    started_at: float | None = None
    last_turn_at: float | None = None

    @property
    def active(self) -> bool:
        return self.started_at is not None

    def reset_if_timed_out(self, *, now: float) -> bool:
        if self.last_turn_at is None:
            return False
        if (now - self.last_turn_at) < self.timeout_seconds:
            return False
        self.clear()
        return True

    def add_user_turn(self, text: str, *, source: str = "audio", now: float | None = None) -> None:
        timestamp = now or time.time()
        if self.started_at is None:
            self.started_at = timestamp
        self.last_turn_at = timestamp
        self.turns.append(ConversationTurn(role="user", text=text, source=source, created_at=timestamp))
        self.turns = self.turns[-8:]

    def add_assistant_turn(self, text: str, *, now: float | None = None) -> None:
        timestamp = now or time.time()
        if self.started_at is None:
            self.started_at = timestamp
        self.last_turn_at = timestamp
        self.turns.append(ConversationTurn(role="assistant", text=text, source="system", created_at=timestamp))
        self.turns = self.turns[-8:]

    def clear(self) -> None:
        self.turns.clear()
        self.started_at = None
        self.last_turn_at = None

    def seed_from_turns(self, turns: list[ConversationTurn]) -> None:
        self.clear()
        if not turns:
            return
        ordered = sorted(turns, key=lambda turn: turn.created_at)[-8:]
        self.turns = list(ordered)
        self.started_at = ordered[0].created_at
        self.last_turn_at = ordered[-1].created_at
