from pathlib import Path

from ai_desktop_assistant.config import AssistantSettings
from ai_desktop_assistant.models import DailySummary, InteractionKind, InteractionRecord
from ai_desktop_assistant.session_store import SessionStore


def build_settings(tmp_path: Path) -> AssistantSettings:
    return AssistantSettings.from_env(root_dir=tmp_path)


def test_session_store_round_trip(tmp_path: Path) -> None:
    store = SessionStore(build_settings(tmp_path))
    session = store.load_today()
    session.last_focus_summary = "serial debug"
    store.save_session(session)

    loaded = store.load_today()
    assert loaded.last_focus_summary == "serial debug"


def test_session_store_adds_note_and_summary(tmp_path: Path) -> None:
    store = SessionStore(build_settings(tmp_path))
    note = store.make_note(
        kind="todo",
        title="check power rail",
        body="after lunch",
        raw_text="check power rail after lunch",
        confidence=0.9,
        needs_confirmation=False,
        source="text",
    )
    session = store.add_note(note)
    session = store.add_interaction(
        InteractionRecord(
            interaction_id="int-1",
            kind=InteractionKind.DESK_QA,
            prompt="what is on desk",
            response_text="a board",
            created_at=1.0,
        ),
        session=session,
    )
    session = store.save_daily_summary(
        DailySummary(summary_text="worked on power rail", completed=["note"], open_items=[], top_issues=[], next_action="measure voltage"),
        session=session,
    )

    loaded = store.load_today()
    assert loaded.notes[0].title == "check power rail"
    assert loaded.interactions[0].response_text == "a board"
    assert loaded.daily_summary is not None
    assert loaded.daily_summary.next_action == "measure voltage"


def test_session_store_clear_day(tmp_path: Path) -> None:
    store = SessionStore(build_settings(tmp_path))
    session = store.load_today()
    store.save_session(session)

    day_dir = store.clear_day(day=session.date)

    assert day_dir == tmp_path / "var" / "desktop_assistant" / "sessions" / session.date
    assert not day_dir.exists()
