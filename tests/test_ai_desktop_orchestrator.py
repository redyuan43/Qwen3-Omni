from pathlib import Path

from ai_desktop_assistant.config import AssistantSettings
from ai_desktop_assistant.models import PresenceSnapshot, PresenceState
from ai_desktop_assistant.orchestrator import AssistantOrchestrator


class FakeQwenClient:
    def check_ready(self) -> bool:
        return True

    def close(self) -> None:
        return None

    def infer_return_summary(self, context_text: str) -> str:
        return "You were debugging the serial timing issue."

    def infer_note_from_text(self, text: str) -> dict:
        return {
            "raw_text": text,
            "kind": "todo",
            "title": "serial timing",
            "body": "check reconnect path",
            "confidence": 0.9,
            "needs_confirmation": False,
        }

    def infer_note_from_audio(self, audio_path: Path) -> dict:
        return {
            "raw_text": "audio note",
            "kind": "idea",
            "title": "voice note",
            "body": "",
            "confidence": 0.8,
            "needs_confirmation": False,
        }

    def infer_desk_answer(self, prompt: str, image_path: Path) -> str:
        return "The left board appears powered on."

    def infer_daily_summary(self, context_text: str) -> dict:
        return {
            "summary_text": "You worked on serial timing.",
            "completed": ["captured a note"],
            "open_items": ["fix reconnect"],
            "top_issues": ["first frame audio loss"],
            "next_action": "retest reconnect flow",
        }

    def infer_audio(self, text: str, *, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"RIFF")
        return output_path


class FakeBridgeClient:
    def __init__(self) -> None:
        self.health = {
            "status": "ok",
            "capture_device": "/dev/video0",
            "ptz_device": "/dev/video0",
            "target_label": "dgx",
            "dry_run_ptz": True,
            "tracking_active": True,
            "last_error": None,
        }

    def close(self) -> None:
        return None

    def check_health(self) -> dict:
        return self.health

    def get_presence(self) -> PresenceSnapshot:
        return PresenceSnapshot(timestamp=1.0, target_detected=False)

    def capture_frame_to_path(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"jpeg")
        return path


def build_settings(tmp_path: Path) -> AssistantSettings:
    return AssistantSettings.from_env(root_dir=tmp_path, speak_responses=False)


def test_process_presence_triggers_return_summary(tmp_path: Path) -> None:
    orchestrator = AssistantOrchestrator(build_settings(tmp_path), qwen_client=FakeQwenClient(), emeet_client=FakeBridgeClient())
    try:
        for idx in range(3):
            orchestrator.process_presence_snapshot(
                PresenceSnapshot(timestamp=100.0 + idx, target_detected=True, target_label="dgx", confidence=0.9, ratio=0.1)
            )
        session = orchestrator.session_store.load_today()
        assert session.last_presence_state == PresenceState.PRESENT
        assert any(item.kind.value == "return_summary" for item in session.interactions)
    finally:
        orchestrator.close()


def test_capture_note_from_text_persists_note(tmp_path: Path) -> None:
    orchestrator = AssistantOrchestrator(build_settings(tmp_path), qwen_client=FakeQwenClient(), emeet_client=FakeBridgeClient())
    try:
        note = orchestrator.capture_note_from_text("remember serial timing")
        session = orchestrator.session_store.load_today()
        assert note.title == "serial timing"
        assert session.notes[0].title == "serial timing"
    finally:
        orchestrator.close()


def test_summarize_day_persists_summary(tmp_path: Path) -> None:
    orchestrator = AssistantOrchestrator(build_settings(tmp_path), qwen_client=FakeQwenClient(), emeet_client=FakeBridgeClient())
    try:
        summary = orchestrator.summarize_day()
        session = orchestrator.session_store.load_today()
        assert summary.next_action == "retest reconnect flow"
        assert session.daily_summary is not None
        assert session.daily_summary.next_action == "retest reconnect flow"
    finally:
        orchestrator.close()


def test_answer_desk_question_uses_bridge_capture(tmp_path: Path) -> None:
    orchestrator = AssistantOrchestrator(build_settings(tmp_path), qwen_client=FakeQwenClient(), emeet_client=FakeBridgeClient())
    try:
        result = orchestrator.answer_desk_question("what is on desk", capture_frame=True)
        assert result.response_text == "The left board appears powered on."
        assert result.artifact_path is not None
        assert (tmp_path / result.artifact_path).exists()
    finally:
        orchestrator.close()


def test_resume_context_persists_manual_resume_interaction(tmp_path: Path) -> None:
    orchestrator = AssistantOrchestrator(build_settings(tmp_path), qwen_client=FakeQwenClient(), emeet_client=FakeBridgeClient())
    try:
        orchestrator.capture_note_from_text("remember serial timing")
        record = orchestrator.resume_context(speak=False)
        session = orchestrator.session_store.load_today()
        assert record.kind.value == "context_resume"
        assert any(item.kind.value == "context_resume" for item in session.interactions)
    finally:
        orchestrator.close()


def test_clear_today_removes_session_and_resets_runtime(tmp_path: Path) -> None:
    orchestrator = AssistantOrchestrator(build_settings(tmp_path), qwen_client=FakeQwenClient(), emeet_client=FakeBridgeClient())
    try:
        orchestrator.capture_note_from_text("remember serial timing")
        result = orchestrator.clear_today()
        assert result["cleared_day"]
        assert not orchestrator.session_store.load_today().notes
        runtime = orchestrator.runtime_store.load()
        assert runtime.status == "idle"
        assert runtime.presence_state == PresenceState.ABSENT
    finally:
        orchestrator.close()
