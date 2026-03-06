from ai_desktop_assistant.models import ConversationTurn
from ai_desktop_assistant.voice_runtime.conversation_manager import ConversationManager


def test_conversation_manager_times_out() -> None:
    manager = ConversationManager(timeout_seconds=10.0)
    manager.add_user_turn("第一句", now=100.0)
    assert manager.active is True
    assert manager.reset_if_timed_out(now=105.0) is False
    assert manager.reset_if_timed_out(now=111.0) is True
    assert manager.active is False


def test_conversation_manager_keeps_recent_turns_only() -> None:
    manager = ConversationManager(timeout_seconds=10.0)
    for idx in range(10):
        manager.add_user_turn(f"u{idx}", now=float(idx))
    assert len(manager.turns) == 8
    assert manager.turns[0].text == "u2"


def test_conversation_manager_seeds_recent_turns() -> None:
    manager = ConversationManager(timeout_seconds=10.0)
    manager.seed_from_turns(
        [
            ConversationTurn(role="user", text="u0", created_at=1.0),
            ConversationTurn(role="assistant", text="a0", source="system", created_at=1.1),
        ]
    )
    assert manager.active is True
    assert manager.turns[-1].text == "a0"
