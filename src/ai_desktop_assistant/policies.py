from __future__ import annotations

from ai_desktop_assistant.models import SessionState


def should_emit_return_summary(*, now: float, last_return_summary_at: float | None, cooldown_seconds: float) -> bool:
    if last_return_summary_at is None:
        return True
    return (now - last_return_summary_at) >= cooldown_seconds


def should_suppress_reminder(*, muted: bool, interaction_state: str) -> bool:
    if muted:
        return True
    return interaction_state in {"recording_note", "answering_visual_question", "summarizing_return", "muted"}


def should_emit_sitting_reminder(
    *,
    now: float,
    session: SessionState,
    sitting_reminder_minutes: int,
    reminder_cooldown_minutes: int,
    interaction_state: str,
    muted: bool,
) -> bool:
    if should_suppress_reminder(muted=muted, interaction_state=interaction_state):
        return False
    if session.seated_since is None:
        return False
    if (now - session.seated_since) < (sitting_reminder_minutes * 60):
        return False
    if session.last_reminder_at is None:
        return True
    return (now - session.last_reminder_at) >= (reminder_cooldown_minutes * 60)
