from ai_desktop_assistant.models import SessionState
from ai_desktop_assistant.policies import should_emit_return_summary, should_emit_sitting_reminder, should_suppress_reminder


def test_should_emit_return_summary() -> None:
    assert should_emit_return_summary(now=100.0, last_return_summary_at=None, cooldown_seconds=60.0) is True
    assert should_emit_return_summary(now=100.0, last_return_summary_at=50.0, cooldown_seconds=60.0) is False
    assert should_emit_return_summary(now=121.0, last_return_summary_at=50.0, cooldown_seconds=60.0) is True


def test_should_suppress_reminder() -> None:
    assert should_suppress_reminder(muted=True, interaction_state="idle") is True
    assert should_suppress_reminder(muted=False, interaction_state="recording_note") is True
    assert should_suppress_reminder(muted=False, interaction_state="idle") is False


def test_should_emit_sitting_reminder() -> None:
    session = SessionState(date="2026-03-04", seated_since=0.0)
    assert should_emit_sitting_reminder(
        now=5401.0,
        session=session,
        sitting_reminder_minutes=90,
        reminder_cooldown_minutes=30,
        interaction_state="idle",
        muted=False,
    ) is True
