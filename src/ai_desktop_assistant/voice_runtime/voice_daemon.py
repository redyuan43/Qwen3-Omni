from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from threading import Lock, Thread
from uuid import uuid4
import audioop
import time

from ai_desktop_assistant import audio_io
from ai_desktop_assistant.config import AssistantSettings
from ai_desktop_assistant.models import ConversationTurn, InteractionKind, IntentKind, WakeState
from ai_desktop_assistant.orchestrator import AssistantOrchestrator
from ai_desktop_assistant.voice_runtime.audio_stream import MicrophoneStream
from ai_desktop_assistant.voice_runtime.conversation_manager import ConversationManager
from ai_desktop_assistant.voice_runtime.intent_router import IntentRouter
from ai_desktop_assistant.voice_runtime.push_to_talk import PushToTalkKeyListener, restore_caps_lock_state
from ai_desktop_assistant.voice_runtime.utterance_buffer import UtteranceBuffer
from ai_desktop_assistant.voice_runtime.vad import EnergyVAD
from ai_desktop_assistant.voice_runtime.wake import strip_wake_prefix
from ai_desktop_assistant.voice_runtime_state import VoiceRuntimeStateStore


@dataclass(slots=True)
class PreparedVoiceTurn:
    response_text: str | None = None
    open_chat_user_text: str | None = None
    open_chat_context: str | None = None


@dataclass(slots=True)
class PushToTalkBuffer:
    started_at: float
    initial_caps_lock_on: bool | None
    status_before_press: str
    chunks: list[bytes]
    is_recording: bool = False


class VoiceAssistantRuntime:
    def __init__(
        self,
        settings: AssistantSettings,
        *,
        orchestrator: AssistantOrchestrator | None = None,
        require_presence: bool = True,
        always_listen: bool = False,
        audio_first_open_chat: bool = False,
    ) -> None:
        self.settings = settings
        self.orchestrator = orchestrator or AssistantOrchestrator(settings)
        self.router = IntentRouter(qwen_client=self.orchestrator.qwen_client)
        self.conversation = ConversationManager(timeout_seconds=settings.conversation_timeout_seconds)
        self.voice_state_store = VoiceRuntimeStateStore(settings.voice_runtime_path)
        self.require_presence = require_presence
        self.always_listen = always_listen
        self.audio_first_open_chat = audio_first_open_chat
        self.wake_state = WakeState.LISTENING_FOR_COMMAND if always_listen else WakeState.SLEEPING
        self.last_wake_at: float | None = None
        self.last_heard_at: float | None = None
        self.last_intent: IntentKind | None = None
        self.last_transcript: str | None = None
        self._last_presence_check_at: float | None = None
        self._presence_available_cache = False
        self._status = "listening" if always_listen else "sleeping"
        self._turn_lock = Lock()
        self._active_turn_id = 0
        self._playback_handle: audio_io.PlaybackHandle | None = None
        self._barge_in_speech_seconds = 0.0
        self._ptt_lock = Lock()
        self._ptt_buffer: PushToTalkBuffer | None = None
        self._ptt_release_at: float | None = None
        self._seed_conversation_from_session()

    def close(self) -> None:
        self._stop_playback()
        self.orchestrator.close()

    def _write_state(self, *, status: str, last_error: str | None = None) -> None:
        self._status = status
        self.voice_state_store.save(
            self.voice_state_store.build(
                status=status,
                updated_at=time.time(),
                wake_state=self.wake_state,
                last_heard_at=self.last_heard_at,
                last_wake_at=self.last_wake_at,
                last_intent=self.last_intent,
                last_transcript=self.last_transcript,
                last_error=last_error,
            )
        )

    def _set_listening_state(self) -> None:
        if self.always_listen:
            self.wake_state = WakeState.LISTENING_FOR_COMMAND
            self._write_state(status="listening")
            return
        if self.require_presence and not self._presence_available():
            self.wake_state = WakeState.SLEEPING
            self._write_state(status="waiting_for_presence")
            return
        if self.conversation.active:
            self.wake_state = WakeState.IN_CONVERSATION
        else:
            self.wake_state = WakeState.SLEEPING
        self._write_state(status="listening")

    def _seed_conversation_from_session(self) -> None:
        session = self.orchestrator.session_store.load_today()
        turns: list[ConversationTurn] = []
        for record in session.interactions:
            if record.kind != InteractionKind.OPEN_CHAT_TURN:
                continue
            created_at = record.created_at
            turns.append(ConversationTurn(role="user", text=record.prompt, source="audio", created_at=created_at))
            turns.append(
                ConversationTurn(
                    role="assistant",
                    text=record.response_text,
                    source="system",
                    created_at=created_at + 0.001,
                )
            )
        self.conversation.seed_from_turns(turns[-self.settings.voice_chat_history_turns :])

    def _presence_available(self) -> bool:
        if not self.require_presence:
            return True
        now = time.time()
        if self._last_presence_check_at is not None and (now - self._last_presence_check_at) < 1.0:
            return self._presence_available_cache
        try:
            snapshot = self.orchestrator.emeet_client.get_presence()
        except Exception:
            self._presence_available_cache = False
        else:
            self._presence_available_cache = snapshot.target_detected
        self._last_presence_check_at = now
        return self._presence_available_cache

    def _followup_window_open(self, *, now: float) -> bool:
        if self.last_wake_at is None:
            return False
        return (now - self.last_wake_at) <= self.settings.wake_followup_window_seconds

    def _next_turn_id(self) -> int:
        with self._turn_lock:
            self._active_turn_id += 1
            return self._active_turn_id

    def _is_turn_current(self, turn_id: int) -> bool:
        with self._turn_lock:
            return self._active_turn_id == turn_id

    def _save_utterance(self, pcm_bytes: bytes) -> Path:
        target = self.orchestrator.session_store.artifacts_dir("audio") / f"utterance-{uuid4()}.wav"
        buffer = UtteranceBuffer(
            sample_rate_hz=self.settings.voice_sample_rate_hz,
            channels=self.settings.voice_channels,
            min_speech_seconds=self.settings.voice_min_speech_seconds,
            max_speech_seconds=self.settings.voice_max_speech_seconds,
            silence_seconds=self.settings.voice_silence_seconds,
        )
        buffer.dump_wav(target, pcm_bytes)
        return target

    def _response_audio_path(self) -> Path:
        return self.orchestrator.session_store.artifacts_dir("audio") / f"speech-{uuid4()}.wav"

    def _record_voice_event(self, *, kind: InteractionKind, prompt: str, response_text: str) -> None:
        session = self.orchestrator.session_store.load_today()
        self.orchestrator.session_store.add_interaction(
            self.orchestrator._record_interaction(kind=kind, prompt=prompt, response_text=response_text),
            session=session,
        )

    def _append_voice_event(self, event_name: str, payload: dict[str, object]) -> None:
        self.orchestrator.session_store.append_event(event_name, payload)

    def _stop_playback(self) -> None:
        handle = self._playback_handle
        self._playback_handle = None
        if handle is not None:
            handle.stop()

    def _cancel_active_turn(self, *, reason: str) -> None:
        with self._turn_lock:
            cancelled_turn = self._active_turn_id
            self._active_turn_id += 1
        self._stop_playback()
        if cancelled_turn > 0:
            self._append_voice_event("voice_turn_cancelled", {"turn_id": cancelled_turn, "reason": reason})
        self._set_listening_state()

    def _start_playback(self, path: Path, *, turn_id: int) -> None:
        self._stop_playback()
        handle = audio_io.play_wav_async(path)
        self._playback_handle = handle
        self.wake_state = WakeState.IN_CONVERSATION if self.conversation.active else WakeState.LISTENING_FOR_COMMAND
        self._write_state(status="speaking")

        def watch() -> None:
            last_error: str | None = None
            try:
                handle.wait()
            except Exception as exc:
                last_error = str(exc)
            if self._playback_handle is handle:
                self._playback_handle = None
            if not self._is_turn_current(turn_id):
                return
            if last_error is not None:
                self._write_state(status="error", last_error=last_error)
                return
            self._set_listening_state()

        Thread(target=watch, name=f"voice-playback-{turn_id}", daemon=True).start()

    def _shadow_open_chat_reply(self, *, turn_id: int, user_text: str, conversation_context: str) -> None:
        try:
            reply = self.orchestrator.qwen_client.infer_open_chat_reply(
                user_text=user_text,
                conversation_context=conversation_context,
            )
        except Exception as exc:
            self._append_voice_event(
                "voice_shadow_text_failed",
                {"turn_id": turn_id, "user_text": user_text, "detail": str(exc)},
            )
            return
        if not self._is_turn_current(turn_id):
            return
        self.conversation.add_assistant_turn(reply, now=time.time())
        self.orchestrator.record_open_chat_turn(user_text=user_text, reply=reply)

    def _speak_response_text(self, text: str, *, turn_id: int) -> None:
        if not self.settings.speak_responses:
            self._set_listening_state()
            return
        audio_path = self.orchestrator.qwen_client.infer_audio(text, output_path=self._response_audio_path())
        if not self._is_turn_current(turn_id):
            return
        self._start_playback(audio_path, turn_id=turn_id)

    def _process_segment(self, pcm_bytes: bytes, *, turn_id: int, now: float) -> None:
        try:
            audio_path = self._save_utterance(pcm_bytes)
            transcript = self.orchestrator.qwen_client.transcribe_audio(audio_path).strip()
            if not self._is_turn_current(turn_id):
                return
            if not transcript:
                self._set_listening_state()
                return
            prepared = self._prepare_transcript(transcript, audio_path=audio_path, now=now)
            if not self._is_turn_current(turn_id) or prepared is None:
                return
            if prepared.open_chat_user_text and prepared.open_chat_context and self.audio_first_open_chat:
                if not self.settings.speak_responses:
                    self._shadow_open_chat_reply(
                        turn_id=turn_id,
                        user_text=prepared.open_chat_user_text,
                        conversation_context=prepared.open_chat_context,
                    )
                    self._set_listening_state()
                    return
                audio_output = self.orchestrator.qwen_client.infer_open_chat_audio(
                    user_text=prepared.open_chat_user_text,
                    conversation_context=prepared.open_chat_context,
                    output_path=self._response_audio_path(),
                    audio_path=audio_path,
                )
                if not self._is_turn_current(turn_id):
                    return
                self._start_playback(audio_output, turn_id=turn_id)
                Thread(
                    target=self._shadow_open_chat_reply,
                    kwargs={
                        "turn_id": turn_id,
                        "user_text": prepared.open_chat_user_text,
                        "conversation_context": prepared.open_chat_context,
                    },
                    name=f"voice-shadow-open-chat-{turn_id}",
                    daemon=True,
                ).start()
                return
            if prepared.response_text:
                self._speak_response_text(prepared.response_text, turn_id=turn_id)
            else:
                self._set_listening_state()
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            if self._is_turn_current(turn_id):
                self._write_state(status="error", last_error=str(exc))

    def _prepare_transcript(
        self,
        transcript: str,
        *,
        audio_path: Path | None = None,
        now: float | None = None,
    ) -> PreparedVoiceTurn | None:
        now = now or time.time()
        self.last_heard_at = now
        self.last_transcript = transcript.strip()
        self.conversation.reset_if_timed_out(now=now)

        wake_hit, command_text = strip_wake_prefix(transcript)
        if wake_hit:
            self.last_wake_at = now
            self.wake_state = WakeState.LISTENING_FOR_COMMAND
            self._record_voice_event(kind=InteractionKind.WAKE_EVENT, prompt=transcript, response_text="wake")
            if not command_text:
                return PreparedVoiceTurn(response_text="我在。")

        if not self.always_listen and not wake_hit and not self._followup_window_open(now=now) and not self.conversation.active:
            self.wake_state = WakeState.SLEEPING
            self._write_state(status="sleeping")
            return None

        effective_text = command_text if wake_hit and command_text else transcript.strip()
        decision = self.router.classify(effective_text, conversation_active=self.conversation.active)
        self.last_intent = decision.intent
        self._record_voice_event(kind=InteractionKind.VOICE_COMMAND, prompt=effective_text, response_text=decision.intent.value)

        if decision.intent == IntentKind.NOTE_CAPTURE:
            note = (
                self.orchestrator.capture_note_from_audio(audio_path, speak=False)
                if audio_path is not None
                else self.orchestrator.capture_note_from_text(decision.normalized_text, speak=False)
            )
            self.wake_state = WakeState.LISTENING_FOR_COMMAND if self.always_listen else WakeState.SLEEPING
            return PreparedVoiceTurn(response_text=note.title)

        if decision.intent == IntentKind.DESK_QUESTION:
            record = self.orchestrator.answer_desk_question(decision.normalized_text, capture_frame=True, speak=False)
            self.wake_state = WakeState.LISTENING_FOR_COMMAND if self.always_listen else WakeState.SLEEPING
            return PreparedVoiceTurn(response_text=record.response_text)

        if decision.intent == IntentKind.RESUME_CONTEXT:
            record = self.orchestrator.resume_context(speak=False)
            self.wake_state = WakeState.LISTENING_FOR_COMMAND if self.always_listen else WakeState.SLEEPING
            return PreparedVoiceTurn(response_text=record.response_text)

        if decision.intent == IntentKind.DAILY_SUMMARY:
            summary = self.orchestrator.summarize_day(speak=False)
            self.wake_state = WakeState.LISTENING_FOR_COMMAND if self.always_listen else WakeState.SLEEPING
            return PreparedVoiceTurn(response_text=summary.summary_text)

        if decision.intent == IntentKind.STATUS_QUERY:
            self.wake_state = WakeState.LISTENING_FOR_COMMAND if self.always_listen else WakeState.SLEEPING
            return PreparedVoiceTurn(response_text=self.orchestrator.build_status_text())

        if decision.intent == IntentKind.OPEN_CHAT:
            session = self.orchestrator.session_store.load_today()
            self.conversation.add_user_turn(decision.normalized_text, now=now)
            context = self.orchestrator.session_store.build_conversation_context(session, self.conversation.turns)
            self.wake_state = WakeState.IN_CONVERSATION
            if self.audio_first_open_chat:
                return PreparedVoiceTurn(
                    open_chat_user_text=decision.normalized_text,
                    open_chat_context=context,
                )
            reply = self.orchestrator.open_chat_reply(
                user_text=decision.normalized_text,
                conversation_context=context,
                speak=False,
            )
            self.conversation.add_assistant_turn(reply, now=time.time())
            return PreparedVoiceTurn(response_text=reply)

        self.wake_state = WakeState.LISTENING_FOR_COMMAND if self.always_listen else WakeState.SLEEPING
        return PreparedVoiceTurn(response_text="我没完全听明白。你可以直接说，欧米，记一下，或者，欧米，总结今天。")

    def handle_transcript(
        self,
        transcript: str,
        *,
        audio_path: Path | None = None,
        now: float | None = None,
        speak: bool = True,
    ) -> str | None:
        prepared = self._prepare_transcript(transcript, audio_path=audio_path, now=now)
        if prepared is None:
            return None
        if prepared.open_chat_user_text and prepared.open_chat_context:
            reply = self.orchestrator.open_chat_reply(
                user_text=prepared.open_chat_user_text,
                conversation_context=prepared.open_chat_context,
                speak=speak,
            )
            self.conversation.add_assistant_turn(reply, now=time.time())
            return reply
        if prepared.response_text and speak and self.settings.speak_responses:
            self.orchestrator.speak_text(prepared.response_text)
        return prepared.response_text

    def handle_audio_segment(self, pcm_bytes: bytes, *, now: float | None = None) -> str | None:
        audio_path = self._save_utterance(pcm_bytes)
        transcript = self.orchestrator.qwen_client.transcribe_audio(audio_path)
        return self.handle_transcript(transcript, audio_path=audio_path, now=now)

    def _handle_barge_in(self, *, is_speech: bool, chunk_duration_seconds: float) -> None:
        if self._status not in {"thinking", "speaking"}:
            self._barge_in_speech_seconds = 0.0
            return
        if not is_speech:
            self._barge_in_speech_seconds = 0.0
            return
        self._barge_in_speech_seconds += chunk_duration_seconds
        if self._barge_in_speech_seconds >= (self.settings.voice_barge_in_trigger_ms / 1000.0):
            self._barge_in_speech_seconds = 0.0
            self._cancel_active_turn(reason="barge_in")

    def _handle_ptt_press(self, pressed_at: float, initial_caps_lock_on: bool | None) -> None:
        with self._ptt_lock:
            if self._ptt_buffer is not None:
                return
            self._ptt_release_at = None
            self._ptt_buffer = PushToTalkBuffer(
                started_at=pressed_at,
                initial_caps_lock_on=initial_caps_lock_on,
                status_before_press=self._status,
                chunks=[],
            )
        self._write_state(status="pending_hold")

    def _handle_ptt_release(self, released_at: float) -> None:
        with self._ptt_lock:
            if self._ptt_buffer is None:
                return
            self._ptt_release_at = released_at

    def _discard_ptt_buffer(self, *, restore_caps: bool) -> None:
        initial_caps_state: bool | None = None
        with self._ptt_lock:
            if self._ptt_buffer is not None:
                initial_caps_state = self._ptt_buffer.initial_caps_lock_on
            self._ptt_buffer = None
            self._ptt_release_at = None
        if restore_caps and self.settings.voice_ptt_restore_key:
            restore_caps_lock_state(initial_caps_state)
        self._set_listening_state()

    def _consume_ptt_release(self) -> tuple[bytes | None, bool]:
        restore_caps = False
        segment: bytes | None = None
        with self._ptt_lock:
            buffer = self._ptt_buffer
            release_at = self._ptt_release_at
            if buffer is None or release_at is None:
                return None, False
            held_seconds = max(0.0, release_at - buffer.started_at)
            if not buffer.is_recording and held_seconds >= (self.settings.voice_ptt_min_hold_ms / 1000.0):
                buffer.is_recording = True
            restore_caps = buffer.is_recording
            if buffer.is_recording:
                segment = b"".join(buffer.chunks)
            self._ptt_buffer = None
            self._ptt_release_at = None
            initial_caps_state = buffer.initial_caps_lock_on
        if restore_caps and self.settings.voice_ptt_restore_key:
            restore_caps_lock_state(initial_caps_state)
        return segment, restore_caps

    def _maybe_update_ptt_state(self, *, chunk: bytes, now: float) -> tuple[bytes | None, bool, bool]:
        should_interrupt_turn = False
        release_requested = False
        with self._ptt_lock:
            buffer = self._ptt_buffer
            if buffer is None:
                return None, False, False
            buffer.chunks.append(chunk)
            held_seconds = max(0.0, now - buffer.started_at)
            if not buffer.is_recording and held_seconds >= (self.settings.voice_ptt_min_hold_ms / 1000.0):
                buffer.is_recording = True
                should_interrupt_turn = buffer.status_before_press in {"thinking", "speaking"}
            release_requested = self._ptt_release_at is not None
        segment, _ = self._consume_ptt_release()
        return segment, should_interrupt_turn, release_requested

    def _segment_is_effective(self, pcm_bytes: bytes) -> bool:
        if not pcm_bytes:
            return False
        min_seconds = 0.15
        frames = len(pcm_bytes) / max(1, self.settings.voice_channels * 2)
        duration_seconds = frames / max(1, self.settings.voice_sample_rate_hz)
        if duration_seconds < min_seconds:
            return False
        return audioop.rms(pcm_bytes, 2) >= max(120, self.settings.voice_rms_threshold // 2)

    def _ptt_is_recording(self) -> bool:
        with self._ptt_lock:
            return self._ptt_buffer is not None and self._ptt_buffer.is_recording

    def _start_turn(self, *, segment: bytes, now: float) -> None:
        if not self._segment_is_effective(segment):
            self._set_listening_state()
            return
        turn_id = self._next_turn_id()
        self._append_voice_event("voice_turn_started", {"turn_id": turn_id})
        self._write_state(status="thinking")
        Thread(
            target=self._process_segment,
            kwargs={"pcm_bytes": segment, "turn_id": turn_id, "now": now},
            name=f"voice-turn-{turn_id}",
            daemon=True,
        ).start()

    def _run_with_vad(self, stream: MicrophoneStream) -> None:
        vad = EnergyVAD(rms_threshold=self.settings.voice_rms_threshold)
        chunk_duration_seconds = self.settings.voice_block_duration_ms / 1000.0
        buffer = UtteranceBuffer(
            sample_rate_hz=self.settings.voice_sample_rate_hz,
            channels=self.settings.voice_channels,
            min_speech_seconds=self.settings.voice_min_speech_seconds,
            max_speech_seconds=self.settings.voice_max_speech_seconds,
            silence_seconds=self.settings.voice_silence_seconds,
        )
        self._set_listening_state()
        for chunk in stream.iter_chunks():
            now = time.time()
            self.conversation.reset_if_timed_out(now=now)
            if not self._presence_available():
                self.wake_state = WakeState.SLEEPING
                self._write_state(status="waiting_for_presence")
                continue
            is_speech = vad.is_speech(chunk)
            self._handle_barge_in(is_speech=is_speech, chunk_duration_seconds=chunk_duration_seconds)
            segment = buffer.add_chunk(chunk, is_speech=is_speech, chunk_duration_seconds=chunk_duration_seconds)
            if segment is None:
                continue
            self._start_turn(segment=segment, now=now)

    def _run_with_push_to_talk(self, stream: MicrophoneStream) -> None:
        listener = PushToTalkKeyListener(
            key=self.settings.voice_ptt_key,
            backend=self.settings.voice_ptt_backend,
            restore_key=self.settings.voice_ptt_restore_key,
            on_press=self._handle_ptt_press,
            on_release=self._handle_ptt_release,
        )
        listener.start()
        self._set_listening_state()
        try:
            for chunk in stream.iter_chunks():
                now = time.time()
                self.conversation.reset_if_timed_out(now=now)
                if not self._presence_available():
                    self._discard_ptt_buffer(restore_caps=False)
                    self.wake_state = WakeState.SLEEPING
                    self._write_state(status="waiting_for_presence")
                    continue
                segment, should_interrupt_turn, release_consumed = self._maybe_update_ptt_state(chunk=chunk, now=now)
                if should_interrupt_turn:
                    self._cancel_active_turn(reason="ptt_barge_in")
                    self._write_state(status="recording")
                elif self._status == "pending_hold" and self._ptt_is_recording():
                    self._write_state(status="recording")
                elif release_consumed and segment is None:
                    self._set_listening_state()
                if segment is None:
                    continue
                self._start_turn(segment=segment, now=now)
        finally:
            listener.stop()

    def run(self) -> None:
        self.orchestrator.ensure_ready()
        if self.require_presence:
            self.orchestrator.ensure_bridge_ready()
        stream = MicrophoneStream(
            sample_rate_hz=self.settings.voice_sample_rate_hz,
            channels=self.settings.voice_channels,
            block_duration_ms=self.settings.voice_block_duration_ms,
        )
        if self.settings.voice_input_mode == "caps_hold":
            self._run_with_push_to_talk(stream)
            return
        self._run_with_vad(stream)


class VoiceChatRuntime(VoiceAssistantRuntime):
    def __init__(self, settings: AssistantSettings, *, orchestrator: AssistantOrchestrator | None = None) -> None:
        super().__init__(
            settings,
            orchestrator=orchestrator,
            require_presence=False,
            always_listen=True,
            audio_first_open_chat=True,
        )
