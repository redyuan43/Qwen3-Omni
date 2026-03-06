from __future__ import annotations

from pathlib import Path
from uuid import uuid4
import json
import shutil
import time

from ai_desktop_assistant.config import AssistantSettings
from ai_desktop_assistant.models import DailySummary, InteractionRecord, NoteEntry, PresenceState, SessionState


class SessionStore:
    def __init__(self, settings: AssistantSettings) -> None:
        self._settings = settings

    def _day_dir(self, day: str | None = None) -> Path:
        if day is None:
            day = time.strftime("%Y-%m-%d", time.localtime())
        return self._settings.sessions_dir / day

    def _session_path(self, day: str | None = None) -> Path:
        return self._day_dir(day) / "session.json"

    def _events_path(self, day: str | None = None) -> Path:
        return self._day_dir(day) / "events.ndjson"

    def artifacts_dir(self, kind: str, *, day: str | None = None) -> Path:
        path = self._day_dir(day) / "artifacts" / kind
        path.mkdir(parents=True, exist_ok=True)
        return path

    def load_today(self) -> SessionState:
        day = time.strftime("%Y-%m-%d", time.localtime())
        path = self._session_path(day)
        if not path.exists():
            return SessionState(date=day)
        return SessionState.model_validate(json.loads(path.read_text(encoding="utf-8")))

    def save_session(self, session: SessionState) -> SessionState:
        path = self._session_path(session.date)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
        tmp_path.write_text(session.model_dump_json(indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(path)
        return session

    def append_event(self, event_name: str, payload: dict, *, day: str | None = None) -> None:
        events_path = self._events_path(day)
        events_path.parent.mkdir(parents=True, exist_ok=True)
        record = {"event": event_name, "payload": payload, "created_at": time.time()}
        with events_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=True) + "\n")

    def add_note(self, note: NoteEntry, *, session: SessionState | None = None) -> SessionState:
        current = session or self.load_today()
        current.notes.append(note)
        current.last_focus_summary = note.title
        return self.save_session(current)

    def add_interaction(self, record: InteractionRecord, *, session: SessionState | None = None) -> SessionState:
        current = session or self.load_today()
        current.interactions.append(record)
        return self.save_session(current)

    def clear_day(self, *, day: str | None = None) -> Path:
        path = self._day_dir(day)
        if path.exists():
            shutil.rmtree(path)
        return path

    def save_daily_summary(self, summary: DailySummary, *, session: SessionState | None = None) -> SessionState:
        current = session or self.load_today()
        current.daily_summary = summary
        current.last_focus_summary = summary.next_action or summary.summary_text
        return self.save_session(current)

    def build_return_context(self, session: SessionState) -> str:
        open_todos = [note.title for note in session.notes if note.kind.value == "todo"]
        recent_notes = [note.title for note in session.notes[-3:]]
        parts = [
            f"Last focus summary: {session.last_focus_summary or 'none'}",
            f"Recent notes: {', '.join(recent_notes) if recent_notes else 'none'}",
            f"Open todos: {', '.join(open_todos) if open_todos else 'none'}",
        ]
        return "\n".join(parts)

    def has_context(self, session: SessionState) -> bool:
        return bool(session.last_focus_summary or session.notes or session.interactions or session.daily_summary is not None)

    def build_daily_summary_context(self, session: SessionState) -> str:
        lines = [f"Date: {session.date}", f"Last focus summary: {session.last_focus_summary or 'none'}"]
        if session.notes:
            lines.append("Notes:")
            for note in session.notes:
                lines.append(f"- [{note.kind.value}] {note.title}: {note.body or note.raw_text}")
        if session.interactions:
            lines.append("Interactions:")
            for record in session.interactions[-5:]:
                lines.append(f"- [{record.kind.value}] {record.response_text}")
        return "\n".join(lines)

    def build_conversation_context(self, session: SessionState, turns: list) -> str:
        lines = [self.build_return_context(session)]
        if turns:
            lines.append("Recent conversation:")
            for turn in turns[-8:]:
                lines.append(f"- {turn.role}: {turn.text}")
        return "\n".join(lines)

    def make_note(
        self,
        *,
        kind: str,
        title: str,
        body: str,
        raw_text: str,
        confidence: float,
        needs_confirmation: bool,
        source: str,
        artifact_path: str | None = None,
    ) -> NoteEntry:
        return NoteEntry(
            note_id=f"note-{uuid4()}",
            kind=kind,
            title=title,
            body=body,
            raw_text=raw_text,
            confidence=confidence,
            needs_confirmation=needs_confirmation,
            source=source,
            artifact_path=artifact_path,
            created_at=time.time(),
        )

    def set_presence(self, presence_state: PresenceState, *, session: SessionState | None = None) -> SessionState:
        current = session or self.load_today()
        current.last_presence_state = presence_state
        return self.save_session(current)
