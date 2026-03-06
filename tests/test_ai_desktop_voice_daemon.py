from pathlib import Path

from ai_desktop_assistant.config import AssistantSettings
from ai_desktop_assistant.models import DailySummary, PresenceSnapshot, PresenceState
from ai_desktop_assistant.voice_runtime.voice_daemon import VoiceAssistantRuntime, VoiceChatRuntime


class FakeQwenClient:
    def check_ready(self) -> bool:
        return True

    def close(self) -> None:
        return None

    def infer_return_summary(self, context_text: str) -> str:
        return "继续处理串口时序问题。"

    def infer_note_from_text(self, text: str) -> dict:
        return {
            "raw_text": text,
            "kind": "todo",
            "title": "测试电源路径",
            "body": "",
            "confidence": 0.9,
            "needs_confirmation": False,
        }

    def infer_note_from_audio(self, audio_path: Path) -> dict:
        return {
            "raw_text": "帮我记一下下午测试电源路径",
            "kind": "todo",
            "title": "测试电源路径",
            "body": "",
            "confidence": 0.9,
            "needs_confirmation": False,
        }

    def infer_desk_answer(self, prompt: str, image_path: Path) -> str:
        return "左边的板子看起来已经上电。"

    def infer_daily_summary(self, context_text: str) -> dict:
        return {
            "summary_text": "今天主要在测串口和供电。",
            "completed": [],
            "open_items": ["补测供电"],
            "top_issues": ["串口时序"],
            "next_action": "继续测供电",
        }

    def infer_audio(self, text: str, *, output_path: Path) -> Path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"RIFF")
        return output_path

    def infer_open_chat_audio(
        self,
        *,
        user_text: str,
        conversation_context: str,
        output_path: Path,
        audio_path: Path | None = None,
    ) -> Path:
        del user_text, conversation_context, audio_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"RIFF")
        return output_path

    def transcribe_audio(self, audio_path: Path) -> str:
        return "omni 帮我记一下下午测试电源路径"

    def classify_intent(self, transcript: str, *, conversation_active: bool) -> dict:
        return {
            "intent": "note_capture",
            "confidence": 0.9,
            "reply_mode": "direct",
            "normalized_text": "帮我记一下下午测试电源路径",
            "reason": "explicit note request",
        }

    def infer_open_chat_reply(self, *, user_text: str, conversation_context: str) -> str:
        return "建议先重新测左边板子的供电。"


class FakeBridgeClient:
    def close(self) -> None:
        return None

    def check_health(self) -> dict:
        return {"status": "ok", "capture_device": "/dev/video0", "ptz_device": "/dev/video0"}

    def get_presence(self) -> PresenceSnapshot:
        return PresenceSnapshot(timestamp=1.0, target_detected=True, target_label="dgx")

    def capture_frame_to_path(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"jpeg")
        return path


def build_settings(tmp_path: Path) -> AssistantSettings:
    return AssistantSettings.from_env(root_dir=tmp_path, speak_responses=False)


def build_caps_settings(tmp_path: Path) -> AssistantSettings:
    return AssistantSettings.from_env(root_dir=tmp_path, speak_responses=False, voice_input_mode="caps_hold")


def test_voice_runtime_routes_note_capture(tmp_path: Path) -> None:
    from ai_desktop_assistant.orchestrator import AssistantOrchestrator

    runtime = VoiceAssistantRuntime(
        build_settings(tmp_path),
        orchestrator=AssistantOrchestrator(build_settings(tmp_path), qwen_client=FakeQwenClient(), emeet_client=FakeBridgeClient()),
    )
    try:
        reply = runtime.handle_transcript("omni 帮我记一下下午测试电源路径", now=100.0)
        session = runtime.orchestrator.session_store.load_today()
        assert "测试电源路径" in reply
        assert session.notes[0].title == "测试电源路径"
        assert runtime.last_intent is not None
    finally:
        runtime.close()


def test_voice_chat_runtime_reloads_recent_open_chat_context(tmp_path: Path) -> None:
    from ai_desktop_assistant.orchestrator import AssistantOrchestrator

    class ChatQwenClient(FakeQwenClient):
        def classify_intent(self, transcript: str, *, conversation_active: bool) -> dict:
            del conversation_active
            return {
                "intent": "open_chat",
                "confidence": 0.8,
                "reply_mode": "direct",
                "normalized_text": transcript,
                "reason": "general work discussion",
            }

    settings = build_settings(tmp_path)
    orchestrator = AssistantOrchestrator(settings, qwen_client=ChatQwenClient(), emeet_client=FakeBridgeClient())
    runtime = VoiceChatRuntime(settings, orchestrator=orchestrator)
    try:
        runtime.handle_transcript("我下一步先测什么", now=100.0, speak=False)
    finally:
        runtime.close()

    reloaded = VoiceChatRuntime(
        settings,
        orchestrator=AssistantOrchestrator(settings, qwen_client=ChatQwenClient(), emeet_client=FakeBridgeClient()),
    )
    try:
        assert reloaded.conversation.active is True
        assert len(reloaded.conversation.turns) == 2
        assert reloaded.conversation.turns[0].text == "我下一步先测什么"
    finally:
        reloaded.close()


def test_voice_chat_runtime_barge_in_stops_playback(tmp_path: Path) -> None:
    from ai_desktop_assistant.orchestrator import AssistantOrchestrator

    class FakeHandle:
        def __init__(self) -> None:
            self.stop_called = False

        def stop(self) -> None:
            self.stop_called = True

    runtime = VoiceChatRuntime(
        build_settings(tmp_path),
        orchestrator=AssistantOrchestrator(build_settings(tmp_path), qwen_client=FakeQwenClient(), emeet_client=FakeBridgeClient()),
    )
    try:
        handle = FakeHandle()
        runtime._playback_handle = handle
        runtime._status = "speaking"
        runtime._active_turn_id = 7
        runtime._handle_barge_in(is_speech=True, chunk_duration_seconds=0.2)
        assert handle.stop_called is True
        assert runtime._status == "listening"
        assert runtime._active_turn_id == 8
    finally:
        runtime.close()


def test_voice_chat_runtime_short_caps_tap_does_not_interrupt(tmp_path: Path, monkeypatch) -> None:
    from ai_desktop_assistant.orchestrator import AssistantOrchestrator

    monkeypatch.setattr("ai_desktop_assistant.voice_runtime.voice_daemon.restore_caps_lock_state", lambda initial_state: None)
    runtime = VoiceChatRuntime(
        build_caps_settings(tmp_path),
        orchestrator=AssistantOrchestrator(build_caps_settings(tmp_path), qwen_client=FakeQwenClient(), emeet_client=FakeBridgeClient()),
    )
    try:
        runtime._status = "speaking"
        runtime._active_turn_id = 11
        runtime._handle_ptt_press(pressed_at=10.0, initial_caps_lock_on=False)
        runtime._handle_ptt_release(released_at=10.1)
        segment, should_barge_in, release_consumed = runtime._maybe_update_ptt_state(chunk=b"\x00\x01" * 320, now=10.1)
        assert should_barge_in is False
        assert release_consumed is True
        assert segment is None
        assert runtime._active_turn_id == 11
    finally:
        runtime.close()


def test_voice_chat_runtime_long_caps_hold_interrupts_and_submits(tmp_path: Path, monkeypatch) -> None:
    from ai_desktop_assistant.orchestrator import AssistantOrchestrator

    restored_states: list[bool | None] = []

    monkeypatch.setattr(
        "ai_desktop_assistant.voice_runtime.voice_daemon.restore_caps_lock_state",
        lambda initial_state: restored_states.append(initial_state),
    )
    runtime = VoiceChatRuntime(
        build_caps_settings(tmp_path),
        orchestrator=AssistantOrchestrator(build_caps_settings(tmp_path), qwen_client=FakeQwenClient(), emeet_client=FakeBridgeClient()),
    )
    try:
        runtime._status = "speaking"
        runtime._active_turn_id = 7
        runtime._handle_ptt_press(pressed_at=10.0, initial_caps_lock_on=True)
        first_chunk = b"\x40\x00" * 3200
        second_chunk = b"\x40\x00" * 3200
        segment, should_barge_in, release_consumed = runtime._maybe_update_ptt_state(chunk=first_chunk, now=10.35)
        assert should_barge_in is True
        assert release_consumed is False
        assert segment is None
        runtime._cancel_active_turn(reason="ptt_barge_in")
        runtime._write_state(status="recording")
        runtime._handle_ptt_release(released_at=10.4)
        segment, should_barge_in, release_consumed = runtime._maybe_update_ptt_state(chunk=second_chunk, now=10.4)
        assert should_barge_in is False
        assert release_consumed is True
        assert segment == first_chunk + second_chunk
        assert runtime._active_turn_id == 8
        assert restored_states == [True]
    finally:
        runtime.close()


def test_voice_runtime_enters_open_chat(tmp_path: Path) -> None:
    from ai_desktop_assistant.orchestrator import AssistantOrchestrator

    class ChatQwenClient(FakeQwenClient):
        def classify_intent(self, transcript: str, *, conversation_active: bool) -> dict:
            return {
                "intent": "open_chat",
                "confidence": 0.8,
                "reply_mode": "direct",
                "normalized_text": "我下一步先测什么",
                "reason": "general work discussion",
            }

    runtime = VoiceAssistantRuntime(
        build_settings(tmp_path),
        orchestrator=AssistantOrchestrator(build_settings(tmp_path), qwen_client=ChatQwenClient(), emeet_client=FakeBridgeClient()),
    )
    try:
        reply = runtime.handle_transcript("欧米 我下一步先测什么", now=100.0)
        assert "供电" in reply
        assert runtime.wake_state.value == "in_conversation"
        assert runtime.conversation.active is True
    finally:
        runtime.close()
