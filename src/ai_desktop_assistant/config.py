from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os

from qwen_omni_stack.config import repo_root


def _repo_root() -> Path:
    return repo_root()


def _resolve_optional_path(value: str | Path | None, *, root_dir: Path) -> Path | None:
    if value is None:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = (root_dir / path).resolve()
    return path


@dataclass(frozen=True, slots=True)
class AssistantSettings:
    root_dir: Path
    wrapper_base_url: str
    emeet_bridge_url: str
    emeet_python: Path
    emeet_root: Path
    capture_device: str | None
    ptz_device: str | None
    capture_width: int
    capture_height: int
    target_label: str
    gallery_path: Path | None
    rec_model_path: Path | None
    absence_grace_seconds: float
    return_announce_cooldown_seconds: float
    sitting_reminder_minutes: int
    reminder_cooldown_minutes: int
    record_sample_rate_hz: int
    record_channels: int
    voice_sample_rate_hz: int
    voice_channels: int
    voice_block_duration_ms: int
    voice_rms_threshold: int
    voice_barge_in_trigger_ms: int
    voice_input_mode: str
    voice_ptt_key: str
    voice_ptt_min_hold_ms: int
    voice_ptt_backend: str
    voice_ptt_restore_key: bool
    voice_min_speech_seconds: float
    voice_max_speech_seconds: float
    voice_silence_seconds: float
    voice_chat_history_turns: int
    wake_followup_window_seconds: float
    conversation_timeout_seconds: float
    speak_responses: bool
    dry_run_ptz: bool

    @property
    def assistant_dir(self) -> Path:
        return self.root_dir / "var" / "desktop_assistant"

    @property
    def runtime_path(self) -> Path:
        return self.assistant_dir / "runtime.json"

    @property
    def sessions_dir(self) -> Path:
        return self.assistant_dir / "sessions"

    @property
    def voice_runtime_path(self) -> Path:
        return self.assistant_dir / "voice_runtime.json"

    @classmethod
    def from_env(
        cls,
        *,
        root_dir: Path | None = None,
        wrapper_base_url: str | None = None,
        emeet_root: str | Path | None = None,
        capture_device: str | None = None,
        ptz_device: str | None = None,
        target_label: str | None = None,
        gallery_path: str | Path | None = None,
        rec_model_path: str | Path | None = None,
        speak_responses: bool | None = None,
        dry_run_ptz: bool | None = None,
        voice_input_mode: str | None = None,
    ) -> "AssistantSettings":
        resolved_root = Path(root_dir or os.getenv("QWEN_OMNI_ROOT_DIR") or _repo_root()).resolve()
        env_speak = os.getenv("AI_DESKTOP_ASSISTANT_SPEAK_RESPONSES")
        env_dry_run = os.getenv("AI_DESKTOP_ASSISTANT_DRY_RUN_PTZ")
        return cls(
            root_dir=resolved_root,
            wrapper_base_url=(wrapper_base_url or os.getenv("AI_DESKTOP_ASSISTANT_WRAPPER_BASE_URL") or "http://127.0.0.1:8000").rstrip("/"),
            emeet_bridge_url=(os.getenv("AI_DESKTOP_ASSISTANT_EMEET_BRIDGE_URL") or "http://127.0.0.1:8010").rstrip("/"),
            emeet_python=Path(
                os.getenv("AI_DESKTOP_ASSISTANT_EMEET_PYTHON")
                or (Path(
                    emeet_root
                    or os.getenv("AI_DESKTOP_ASSISTANT_EMEET_ROOT")
                    or (resolved_root.parent / "emeet-pixy-face-tracker")
                ).expanduser().resolve() / ".venv" / "bin" / "python")
            ).expanduser().resolve(),
            emeet_root=Path(
                emeet_root
                or os.getenv("AI_DESKTOP_ASSISTANT_EMEET_ROOT")
                or (resolved_root.parent / "emeet-pixy-face-tracker")
            ).expanduser().resolve(),
            capture_device=capture_device or os.getenv("AI_DESKTOP_ASSISTANT_CAPTURE_DEVICE"),
            ptz_device=ptz_device or os.getenv("AI_DESKTOP_ASSISTANT_PTZ_DEVICE"),
            capture_width=int(os.getenv("AI_DESKTOP_ASSISTANT_CAPTURE_WIDTH", "1280")),
            capture_height=int(os.getenv("AI_DESKTOP_ASSISTANT_CAPTURE_HEIGHT", "720")),
            target_label=target_label or os.getenv("AI_DESKTOP_ASSISTANT_TARGET_LABEL", "dgx"),
            gallery_path=_resolve_optional_path(
                gallery_path
                or os.getenv("AI_DESKTOP_ASSISTANT_GALLERY_PATH")
                or str(
                    Path(
                        emeet_root
                        or os.getenv("AI_DESKTOP_ASSISTANT_EMEET_ROOT")
                        or (resolved_root.parent / "emeet-pixy-face-tracker")
                    ).expanduser().resolve()
                    / "var"
                    / "face_gallery.json"
                ),
                root_dir=resolved_root,
            ),
            rec_model_path=_resolve_optional_path(
                rec_model_path
                or os.getenv("AI_DESKTOP_ASSISTANT_REC_MODEL_PATH")
                or str(
                    Path(
                        emeet_root
                        or os.getenv("AI_DESKTOP_ASSISTANT_EMEET_ROOT")
                        or (resolved_root.parent / "emeet-pixy-face-tracker")
                    ).expanduser().resolve()
                    / "models"
                    / "arcfaceresnet100-8.onnx"
                ),
                root_dir=resolved_root,
            ),
            absence_grace_seconds=float(os.getenv("AI_DESKTOP_ASSISTANT_ABSENCE_GRACE_SECONDS", "10")),
            return_announce_cooldown_seconds=float(
                os.getenv("AI_DESKTOP_ASSISTANT_RETURN_ANNOUNCE_COOLDOWN_SECONDS", "60")
            ),
            sitting_reminder_minutes=int(os.getenv("AI_DESKTOP_ASSISTANT_SITTING_REMINDER_MINUTES", "90")),
            reminder_cooldown_minutes=int(os.getenv("AI_DESKTOP_ASSISTANT_REMINDER_COOLDOWN_MINUTES", "30")),
            record_sample_rate_hz=int(os.getenv("AI_DESKTOP_ASSISTANT_RECORD_SAMPLE_RATE_HZ", "16000")),
            record_channels=int(os.getenv("AI_DESKTOP_ASSISTANT_RECORD_CHANNELS", "1")),
            voice_sample_rate_hz=int(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_SAMPLE_RATE_HZ", "16000")),
            voice_channels=int(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_CHANNELS", "1")),
            voice_block_duration_ms=int(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_BLOCK_DURATION_MS", "20")),
            voice_rms_threshold=int(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_RMS_THRESHOLD", "280")),
            voice_barge_in_trigger_ms=int(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_BARGE_IN_TRIGGER_MS", "160")),
            voice_input_mode=(voice_input_mode or os.getenv("AI_DESKTOP_ASSISTANT_VOICE_INPUT_MODE") or "vad").strip().lower(),
            voice_ptt_key=(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_PTT_KEY") or "caps_lock").strip().lower(),
            voice_ptt_min_hold_ms=int(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_PTT_MIN_HOLD_MS", "300")),
            voice_ptt_backend=(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_PTT_BACKEND") or "auto").strip().lower(),
            voice_ptt_restore_key=(
                os.getenv("AI_DESKTOP_ASSISTANT_VOICE_PTT_RESTORE_KEY", "true").strip().lower() not in {"0", "false", "no"}
            ),
            voice_min_speech_seconds=float(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_MIN_SPEECH_SECONDS", "0.6")),
            voice_max_speech_seconds=float(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_MAX_SPEECH_SECONDS", "12.0")),
            voice_silence_seconds=float(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_SILENCE_SECONDS", "0.8")),
            voice_chat_history_turns=int(os.getenv("AI_DESKTOP_ASSISTANT_VOICE_CHAT_HISTORY_TURNS", "8")),
            wake_followup_window_seconds=float(
                os.getenv("AI_DESKTOP_ASSISTANT_WAKE_FOLLOWUP_WINDOW_SECONDS", "15.0")
            ),
            conversation_timeout_seconds=float(
                os.getenv("AI_DESKTOP_ASSISTANT_CONVERSATION_TIMEOUT_SECONDS", "45.0")
            ),
            speak_responses=(
                speak_responses
                if speak_responses is not None
                else (env_speak.lower() not in {"0", "false", "no"} if env_speak else True)
            ),
            dry_run_ptz=(
                dry_run_ptz
                if dry_run_ptz is not None
                else (env_dry_run.lower() in {"1", "true", "yes"} if env_dry_run else False)
            ),
        )

    def ensure_assistant_dirs(self) -> None:
        self.assistant_dir.mkdir(parents=True, exist_ok=True)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
