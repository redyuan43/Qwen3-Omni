from pathlib import Path

from typer.testing import CliRunner

from ai_desktop_assistant.cli import app
from ai_desktop_assistant.models import DailySummary, VoiceRuntimeState


runner = CliRunner()


class FakeOrchestrator:
    def __init__(self, settings) -> None:
        self.settings = settings

    def close(self) -> None:
        return None

    def run_daemon(self) -> None:
        return None

    def capture_note_from_text(self, text: str, *, speak: bool | None = None):
        class Note:
            def model_dump_json(self, indent: int = 2) -> str:
                return '{"title":"serial timing"}'

        return Note()

    def capture_note_from_audio(self, audio_path: Path, *, speak: bool | None = None):
        class Note:
            def model_dump_json(self, indent: int = 2) -> str:
                return '{"title":"audio note"}'

        return Note()

    def answer_desk_question(self, prompt: str, *, image_path: Path | None = None, capture_frame: bool = False, speak: bool | None = None):
        class Record:
            def model_dump_json(self, indent: int = 2) -> str:
                return '{"response_text":"left board is on"}'

        return Record()

    def summarize_day(self, *, speak: bool | None = None):
        return DailySummary(
            summary_text="summary",
            completed=["one"],
            open_items=[],
            top_issues=[],
            next_action="next",
        )

    def resume_context(self, *, speak: bool | None = None):
        class Record:
            def model_dump_json(self, indent: int = 2) -> str:
                return '{"response_text":"resume now"}'

        return Record()

    def clear_today(self) -> dict:
        return {"cleared_day": "2026-03-04", "cleared_path": "var/desktop_assistant/sessions/2026-03-04"}


class FakeBridgeClient:
    def __init__(self, *, base_url: str) -> None:
        self.base_url = base_url

    def check_health(self) -> dict:
        return {"status": "ok", "capture_device": "/dev/video0", "ptz_device": "/dev/video0"}

    def close(self) -> None:
        return None


class FakeVoiceRuntime:
    last_settings = None

    def __init__(self, settings) -> None:
        self.settings = settings
        type(self).last_settings = settings

    def run(self) -> None:
        return None

    def close(self) -> None:
        return None


class FakeVoiceChatRuntime(FakeVoiceRuntime):
    pass


class FakeVoiceRuntimeStore:
    def __init__(self, path) -> None:
        self.path = path

    def load(self) -> VoiceRuntimeState:
        return VoiceRuntimeState(updated_at=1.0)


def test_note_command_with_text(monkeypatch) -> None:
    monkeypatch.setattr("ai_desktop_assistant.cli.AssistantOrchestrator", FakeOrchestrator)
    result = runner.invoke(app, ["note", "--text", "remember this", "--no-speak"])
    assert result.exit_code == 0
    assert "serial timing" in result.stdout


def test_ask_desk_command(monkeypatch, tmp_path: Path) -> None:
    image = tmp_path / "frame.jpg"
    image.write_bytes(b"jpg")
    monkeypatch.setattr("ai_desktop_assistant.cli.AssistantOrchestrator", FakeOrchestrator)
    result = runner.invoke(app, ["ask-desk", "--prompt", "what is on desk", "--image", str(image), "--no-speak"])
    assert result.exit_code == 0
    assert "left board is on" in result.stdout


def test_summarize_command(monkeypatch) -> None:
    monkeypatch.setattr("ai_desktop_assistant.cli.AssistantOrchestrator", FakeOrchestrator)
    result = runner.invoke(app, ["summarize", "--no-speak"])
    assert result.exit_code == 0
    assert "summary" in result.stdout


def test_status_command(monkeypatch) -> None:
    monkeypatch.setattr("ai_desktop_assistant.cli.EmeetBridgeClient", FakeBridgeClient)
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0
    assert '"bridge"' in result.stdout
    assert '/dev/video0' in result.stdout


def test_resume_command(monkeypatch) -> None:
    monkeypatch.setattr("ai_desktop_assistant.cli.AssistantOrchestrator", FakeOrchestrator)
    result = runner.invoke(app, ["resume", "--no-speak"])
    assert result.exit_code == 0
    assert "resume now" in result.stdout


def test_clear_day_command(monkeypatch) -> None:
    monkeypatch.setattr("ai_desktop_assistant.cli.AssistantOrchestrator", FakeOrchestrator)
    result = runner.invoke(app, ["clear-day", "--yes"])
    assert result.exit_code == 0
    assert "2026-03-04" in result.stdout


def test_voice_status_command(monkeypatch) -> None:
    monkeypatch.setattr("ai_desktop_assistant.cli.VoiceRuntimeStateStore", FakeVoiceRuntimeStore)
    result = runner.invoke(app, ["voice-status"])
    assert result.exit_code == 0
    assert '"status"' in result.stdout


def test_voice_run_command(monkeypatch) -> None:
    monkeypatch.setattr("ai_desktop_assistant.cli.VoiceAssistantRuntime", FakeVoiceRuntime)
    result = runner.invoke(app, ["voice-run", "--mute"])
    assert result.exit_code == 0
    assert FakeVoiceRuntime.last_settings.voice_input_mode == "vad"


def test_voice_chat_command(monkeypatch) -> None:
    monkeypatch.setattr("ai_desktop_assistant.cli.VoiceChatRuntime", FakeVoiceChatRuntime)
    result = runner.invoke(app, ["voice-chat", "--mute"])
    assert result.exit_code == 0
    assert FakeVoiceChatRuntime.last_settings.voice_input_mode == "caps_hold"


def test_voice_chat_command_can_fallback_to_vad(monkeypatch) -> None:
    monkeypatch.setattr("ai_desktop_assistant.cli.VoiceChatRuntime", FakeVoiceChatRuntime)
    result = runner.invoke(app, ["voice-chat", "--mute", "--input-mode", "vad"])
    assert result.exit_code == 0
    assert FakeVoiceChatRuntime.last_settings.voice_input_mode == "vad"
