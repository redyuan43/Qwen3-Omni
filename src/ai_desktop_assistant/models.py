from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class NoteKind(str, Enum):
    TODO = "todo"
    IDEA = "idea"
    BUG = "bug"
    FOLLOW_UP = "follow_up"


class InteractionKind(str, Enum):
    RETURN_SUMMARY = "return_summary"
    CONTEXT_RESUME = "context_resume"
    DESK_QA = "desk_qa"
    DAILY_SUMMARY = "daily_summary"
    REMINDER = "reminder"
    OPEN_CHAT_TURN = "open_chat_turn"
    WAKE_EVENT = "wake_event"
    VOICE_COMMAND = "voice_command"
    CONVERSATION_SUMMARY = "conversation_summary"


class PresenceState(str, Enum):
    ABSENT = "absent"
    PRESENT = "present"
    RETURNED = "returned"


class WakeState(str, Enum):
    SLEEPING = "sleeping"
    LISTENING_FOR_COMMAND = "listening_for_command"
    IN_CONVERSATION = "in_conversation"


class IntentKind(str, Enum):
    NOTE_CAPTURE = "note_capture"
    DESK_QUESTION = "desk_question"
    RESUME_CONTEXT = "resume_context"
    DAILY_SUMMARY = "daily_summary"
    OPEN_CHAT = "open_chat"
    CONTROL_COMMAND = "control_command"
    STATUS_QUERY = "status_query"
    UNKNOWN = "unknown"


class NoteEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_id: str
    kind: NoteKind
    title: str
    body: str = ""
    raw_text: str
    confidence: float
    needs_confirmation: bool = False
    source: str
    artifact_path: str | None = None
    created_at: float


class InteractionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    interaction_id: str
    kind: InteractionKind
    prompt: str
    response_text: str
    response_audio_path: str | None = None
    artifact_path: str | None = None
    created_at: float


class DailySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary_text: str
    completed: list[str] = Field(default_factory=list)
    open_items: list[str] = Field(default_factory=list)
    top_issues: list[str] = Field(default_factory=list)
    next_action: str = ""


class SessionState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str
    last_focus_summary: str = ""
    last_presence_state: PresenceState = PresenceState.ABSENT
    seated_since: float | None = None
    last_return_summary_at: float | None = None
    last_reminder_at: float | None = None
    notes: list[NoteEntry] = Field(default_factory=list)
    interactions: list[InteractionRecord] = Field(default_factory=list)
    daily_summary: DailySummary | None = None


class RuntimeState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = "idle"
    capture_device: str | None = None
    ptz_device: str | None = None
    target_label: str = ""
    presence_state: PresenceState = PresenceState.ABSENT
    last_seen_at: float | None = None
    last_error: str | None = None
    updated_at: float


class PresenceSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: float
    target_detected: bool
    target_label: str | None = None
    confidence: float | None = None
    ratio: float | None = None
    tracking_state: str | None = None
    last_error: str | None = None


class ConversationTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: str
    text: str
    source: str = "audio"
    created_at: float


class VoiceRuntimeState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = "idle"
    wake_state: WakeState = WakeState.SLEEPING
    voice_enabled: bool = True
    wake_word_enabled: bool = True
    open_chat_enabled: bool = True
    last_heard_at: float | None = None
    last_wake_at: float | None = None
    last_intent: IntentKind | None = None
    last_transcript: str | None = None
    last_error: str | None = None
    updated_at: float
