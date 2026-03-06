from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4
import time

from ai_desktop_assistant import audio_io
from ai_desktop_assistant.capture import capture_single_frame
from ai_desktop_assistant.config import AssistantSettings
from ai_desktop_assistant.integrations.emeet_bridge_client import EmeetBridgeClient, EmeetBridgeError
from ai_desktop_assistant.integrations.qwen_client import QwenOmniClient
from ai_desktop_assistant.models import DailySummary, InteractionKind, InteractionRecord, NoteEntry, PresenceSnapshot, PresenceState
from ai_desktop_assistant.policies import should_emit_return_summary, should_emit_sitting_reminder
from ai_desktop_assistant.runtime_state import RuntimeStateStore
from ai_desktop_assistant.session_store import SessionStore


class AssistantOrchestrator:
    def __init__(
        self,
        settings: AssistantSettings,
        *,
        qwen_client: QwenOmniClient | None = None,
        emeet_client: EmeetBridgeClient | None = None,
        session_store: SessionStore | None = None,
        runtime_store: RuntimeStateStore | None = None,
    ) -> None:
        self.settings = settings
        self.settings.ensure_assistant_dirs()
        self.session_store = session_store or SessionStore(settings)
        self.runtime_store = runtime_store or RuntimeStateStore(settings.runtime_path)
        self.qwen_client = qwen_client or QwenOmniClient(base_url=settings.wrapper_base_url)
        self.emeet_client = emeet_client or EmeetBridgeClient(base_url=settings.emeet_bridge_url)
        self._consecutive_present = 0
        self._last_seen_at: float | None = None
        self._interaction_state = "idle"
        self._muted = not settings.speak_responses
        self._bridge_health: dict[str, Any] = {}

    def close(self) -> None:
        self.qwen_client.close()
        self.emeet_client.close()

    def _write_runtime(self, *, status: str, presence_state: PresenceState, now: float, last_error: str | None = None) -> None:
        capture_device = self._bridge_health.get("capture_device")
        ptz_device = self._bridge_health.get("ptz_device")
        runtime = self.runtime_store.build(
            status=status,
            capture_device=str(capture_device) if capture_device is not None else self.settings.capture_device,
            ptz_device=str(ptz_device) if ptz_device is not None else self.settings.ptz_device,
            target_label=self.settings.target_label,
            presence_state=presence_state,
            updated_at=now,
            last_seen_at=self._last_seen_at,
            last_error=last_error,
        )
        self.runtime_store.save(runtime)

    def _maybe_speak(self, text: str, *, day: str | None = None) -> str | None:
        if not self.settings.speak_responses or not text.strip():
            return None
        target = self.session_store.artifacts_dir("audio", day=day) / f"speech-{uuid4()}.wav"
        audio_path = self.qwen_client.infer_audio(text, output_path=target)
        try:
            audio_io.play_wav(audio_path)
        except Exception:
            pass
        return str(audio_path.relative_to(self.settings.root_dir))

    def speak_text(self, text: str, *, day: str | None = None) -> str | None:
        return self._maybe_speak(text, day=day)

    def _record_interaction(
        self,
        *,
        kind: InteractionKind,
        prompt: str,
        response_text: str,
        artifact_path: str | None = None,
        response_audio_path: str | None = None,
    ) -> InteractionRecord:
        return InteractionRecord(
            interaction_id=f"interaction-{uuid4()}",
            kind=kind,
            prompt=prompt,
            response_text=response_text,
            response_audio_path=response_audio_path,
            artifact_path=artifact_path,
            created_at=time.time(),
        )

    def ensure_ready(self) -> None:
        self.qwen_client.check_ready()

    def ensure_bridge_ready(self) -> dict[str, Any]:
        self._bridge_health = self.emeet_client.check_health()
        return self._bridge_health

    def run_daemon(self, *, poll_interval_seconds: float = 0.5, max_iterations: int | None = None) -> None:
        self.ensure_ready()
        self.ensure_bridge_ready()
        iterations = 0
        while True:
            now = time.time()
            try:
                snapshot = self.emeet_client.get_presence()
                self.process_presence_snapshot(snapshot)
            except EmeetBridgeError as exc:
                session = self.session_store.load_today()
                self._write_runtime(
                    status="bridge_error",
                    presence_state=session.last_presence_state,
                    now=now,
                    last_error=str(exc),
                )
                self.session_store.append_event("bridge_error", {"detail": str(exc)}, day=session.date)
            iterations += 1
            if max_iterations is not None and iterations >= max_iterations:
                break
            time.sleep(poll_interval_seconds)

    def process_presence_snapshot(self, snapshot: PresenceSnapshot) -> None:
        now = snapshot.timestamp
        session = self.session_store.load_today()
        if snapshot.target_detected:
            self._consecutive_present += 1
            self._last_seen_at = now
            if session.seated_since is None:
                session.seated_since = now
            if self._consecutive_present >= 3:
                if session.last_presence_state == PresenceState.ABSENT and should_emit_return_summary(
                    now=now,
                    last_return_summary_at=session.last_return_summary_at,
                    cooldown_seconds=self.settings.return_announce_cooldown_seconds,
                ):
                    session.last_presence_state = PresenceState.RETURNED
                    self.session_store.save_session(session)
                    self._write_runtime(status="tracking", presence_state=PresenceState.RETURNED, now=now)
                    self.handle_return_event(session=session, now=now)
                    session = self.session_store.load_today()
                session.last_presence_state = PresenceState.PRESENT
                self.session_store.save_session(session)
                self._write_runtime(status="tracking", presence_state=PresenceState.PRESENT, now=now)
        else:
            self._consecutive_present = 0
            if self._last_seen_at is not None and (now - self._last_seen_at) >= self.settings.absence_grace_seconds:
                session.last_presence_state = PresenceState.ABSENT
                session.seated_since = None
                self.session_store.save_session(session)
                self._write_runtime(status="idle", presence_state=PresenceState.ABSENT, now=now)

        session = self.session_store.load_today()
        if should_emit_sitting_reminder(
            now=now,
            session=session,
            sitting_reminder_minutes=self.settings.sitting_reminder_minutes,
            reminder_cooldown_minutes=self.settings.reminder_cooldown_minutes,
            interaction_state=self._interaction_state,
            muted=self._muted,
        ):
            self.handle_sitting_reminder(session=session, now=now)

    def handle_return_event(self, *, session, now: float) -> None:
        self._interaction_state = "summarizing_return"
        context = self.session_store.build_return_context(session)
        response_text = self.qwen_client.infer_return_summary(context)
        response_audio = self._maybe_speak(response_text, day=session.date)
        session.last_return_summary_at = now
        session.last_presence_state = PresenceState.PRESENT
        session.last_focus_summary = response_text
        self.session_store.save_session(session)
        self.session_store.add_interaction(
            self._record_interaction(
                kind=InteractionKind.RETURN_SUMMARY,
                prompt=context,
                response_text=response_text,
                response_audio_path=response_audio,
            ),
            session=session,
        )
        self.session_store.append_event("return_summary", {"text": response_text}, day=session.date)
        self._interaction_state = "tracking"

    def handle_sitting_reminder(self, *, session, now: float) -> None:
        response_text = "You have been sitting for a while. Take a short break if this is a good stopping point."
        response_audio = self._maybe_speak(response_text, day=session.date)
        session.last_reminder_at = now
        self.session_store.save_session(session)
        self.session_store.add_interaction(
            self._record_interaction(
                kind=InteractionKind.REMINDER,
                prompt="sedentary reminder",
                response_text=response_text,
                response_audio_path=response_audio,
            ),
            session=session,
        )
        self.session_store.append_event("reminder", {"text": response_text}, day=session.date)

    def resume_context(self, *, speak: bool | None = None) -> InteractionRecord:
        self.ensure_ready()
        session = self.session_store.load_today()
        if self.session_store.has_context(session):
            prompt = self.session_store.build_return_context(session)
            response_text = self.qwen_client.infer_return_summary(prompt)
        else:
            prompt = "manual resume"
            response_text = "No saved context for today yet."
        response_audio = None
        should_speak = self.settings.speak_responses if speak is None else speak
        if should_speak:
            response_audio = self._maybe_speak(response_text, day=session.date)
        session.last_focus_summary = response_text
        self.session_store.save_session(session)
        record = self._record_interaction(
            kind=InteractionKind.CONTEXT_RESUME,
            prompt=prompt,
            response_text=response_text,
            response_audio_path=response_audio,
        )
        self.session_store.add_interaction(record, session=session)
        self.session_store.append_event("manual_resume", {"text": response_text}, day=session.date)
        return record

    def build_status_text(self) -> str:
        runtime = self.runtime_store.load()
        session = self.session_store.load_today()
        pending_notes = sum(1 for note in session.notes if note.needs_confirmation)
        return (
            f"当前状态是 {runtime.status}。"
            f"在位状态是 {runtime.presence_state.value}。"
            f"今天记录了 {len(session.notes)} 条笔记。"
            f"待确认笔记 {pending_notes} 条。"
        )

    def record_open_chat_turn(self, *, user_text: str, reply: str) -> InteractionRecord:
        session = self.session_store.load_today()
        record = self._record_interaction(
            kind=InteractionKind.OPEN_CHAT_TURN,
            prompt=user_text,
            response_text=reply,
        )
        self.session_store.add_interaction(record, session=session)
        self.session_store.append_event("open_chat_turn", {"user_text": user_text, "reply": reply}, day=session.date)
        return record

    def open_chat_reply(
        self,
        *,
        user_text: str,
        conversation_context: str,
        speak: bool | None = None,
    ) -> str:
        self.ensure_ready()
        reply = self.qwen_client.infer_open_chat_reply(user_text=user_text, conversation_context=conversation_context)
        self.record_open_chat_turn(user_text=user_text, reply=reply)
        should_speak = self.settings.speak_responses if speak is None else speak
        if should_speak:
            self._maybe_speak(reply, day=self.session_store.load_today().date)
        return reply

    def capture_note_from_text(self, text: str, *, speak: bool | None = None) -> NoteEntry:
        self.ensure_ready()
        self._interaction_state = "recording_note"
        payload = self.qwen_client.infer_note_from_text(text)
        note = self.session_store.make_note(
            kind=payload["kind"],
            title=payload["title"],
            body=payload.get("body", ""),
            raw_text=payload.get("raw_text", text),
            confidence=float(payload.get("confidence", 0.0)),
            needs_confirmation=bool(payload.get("needs_confirmation", False)),
            source="text",
        )
        session = self.session_store.add_note(note)
        should_speak = self.settings.speak_responses if speak is None else speak
        if should_speak:
            self._maybe_speak(f"Saved as {note.kind.value}: {note.title}", day=session.date)
        self.session_store.append_event("note_created", {"note_id": note.note_id, "kind": note.kind.value}, day=session.date)
        self._interaction_state = "idle"
        return note

    def capture_note_from_audio(self, audio_path: Path, *, speak: bool | None = None) -> NoteEntry:
        self.ensure_ready()
        self._interaction_state = "recording_note"
        payload = self.qwen_client.infer_note_from_audio(audio_path)
        note = self.session_store.make_note(
            kind=payload["kind"],
            title=payload["title"],
            body=payload.get("body", ""),
            raw_text=payload.get("raw_text", ""),
            confidence=float(payload.get("confidence", 0.0)),
            needs_confirmation=bool(payload.get("needs_confirmation", False)),
            source="audio",
            artifact_path=str(audio_path.relative_to(self.settings.root_dir)) if audio_path.is_absolute() and audio_path.is_relative_to(self.settings.root_dir) else str(audio_path),
        )
        session = self.session_store.add_note(note)
        should_speak = self.settings.speak_responses if speak is None else speak
        if should_speak:
            self._maybe_speak(f"Saved as {note.kind.value}: {note.title}", day=session.date)
        self.session_store.append_event("note_created", {"note_id": note.note_id, "kind": note.kind.value}, day=session.date)
        self._interaction_state = "idle"
        return note

    def answer_desk_question(
        self,
        prompt: str,
        *,
        image_path: Path | None = None,
        capture_frame: bool = False,
        speak: bool | None = None,
    ) -> InteractionRecord:
        self.ensure_ready()
        self._interaction_state = "answering_visual_question"
        if image_path is None:
            if not capture_frame:
                raise ValueError("Either image_path must be provided or capture_frame must be true")
            self.ensure_bridge_ready()
            image_path = capture_single_frame(self.emeet_client, self.session_store)
        response_text = self.qwen_client.infer_desk_answer(prompt, image_path=image_path)
        session = self.session_store.load_today()
        response_audio = None
        should_speak = self.settings.speak_responses if speak is None else speak
        if should_speak:
            response_audio = self._maybe_speak(response_text, day=session.date)
        artifact_path = (
            str(image_path.relative_to(self.settings.root_dir))
            if image_path.is_absolute() and image_path.is_relative_to(self.settings.root_dir)
            else str(image_path)
        )
        record = self._record_interaction(
            kind=InteractionKind.DESK_QA,
            prompt=prompt,
            response_text=response_text,
            response_audio_path=response_audio,
            artifact_path=artifact_path,
        )
        self.session_store.add_interaction(record, session=session)
        self.session_store.append_event("desk_qa", {"prompt": prompt}, day=session.date)
        self._interaction_state = "idle"
        return record

    def summarize_day(self, *, speak: bool | None = None) -> DailySummary:
        self.ensure_ready()
        self._interaction_state = "summarizing_day"
        session = self.session_store.load_today()
        context = self.session_store.build_daily_summary_context(session)
        payload = self.qwen_client.infer_daily_summary(context)
        summary = DailySummary.model_validate(payload)
        session = self.session_store.save_daily_summary(summary, session=session)
        response_audio = None
        should_speak = self.settings.speak_responses if speak is None else speak
        if should_speak:
            response_audio = self._maybe_speak(summary.summary_text, day=session.date)
        self.session_store.add_interaction(
            self._record_interaction(
                kind=InteractionKind.DAILY_SUMMARY,
                prompt=context,
                response_text=summary.summary_text,
                response_audio_path=response_audio,
            ),
            session=session,
        )
        self.session_store.append_event("daily_summary", {"summary_text": summary.summary_text}, day=session.date)
        self._interaction_state = "idle"
        return summary

    def clear_today(self) -> dict[str, str]:
        session = self.session_store.load_today()
        day = session.date
        cleared_path = self.session_store.clear_day(day=day)
        self._last_seen_at = None
        self._consecutive_present = 0
        self._write_runtime(
            status="idle",
            presence_state=PresenceState.ABSENT,
            now=time.time(),
            last_error=None,
        )
        return {"cleared_day": day, "cleared_path": str(cleared_path.relative_to(self.settings.root_dir))}
