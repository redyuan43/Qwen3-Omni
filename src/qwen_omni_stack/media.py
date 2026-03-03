from __future__ import annotations

from base64 import b64encode
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Sequence
import mimetypes


MediaModality = Literal["audio", "image", "video"]

SUPPORTED_EXTENSIONS: dict[MediaModality, set[str]] = {
    "audio": {".wav", ".mp3", ".ogg", ".flac", ".m4a"},
    "image": {".jpg", ".jpeg", ".png", ".gif", ".webp"},
    "video": {".mp4", ".mov", ".avi", ".mkv", ".webm"},
}

MESSAGE_TYPES: dict[MediaModality, str] = {
    "audio": "audio_url",
    "image": "image_url",
    "video": "video_url",
}

DEFAULT_MIME_TYPES: dict[str, str] = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".avi": "video/x-msvideo",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
}


class InvalidMediaError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class MediaInput:
    modality: MediaModality
    filename: str
    content_type: str
    data: bytes


def infer_modality_from_filename(filename: str) -> MediaModality:
    suffix = Path(filename).suffix.lower()
    for modality, extensions in SUPPORTED_EXTENSIONS.items():
        if suffix in extensions:
            return modality
    raise InvalidMediaError(f"Unsupported media file extension for {filename!r}")


def ensure_supported_filename(filename: str, expected_modality: MediaModality | None = None) -> None:
    modality = infer_modality_from_filename(filename)
    if expected_modality is not None and modality != expected_modality:
        raise InvalidMediaError(
            f"Expected a {expected_modality} file, but {filename!r} was detected as {modality}"
        )


def resolve_mime_type(filename: str, content_type: str | None = None) -> str:
    suffix = Path(filename).suffix.lower()
    canonical = DEFAULT_MIME_TYPES.get(suffix)
    if canonical:
        return canonical
    if content_type and content_type != "application/octet-stream":
        return content_type
    guessed = mimetypes.guess_type(filename)[0]
    return guessed or "application/octet-stream"


def media_input_from_bytes(
    *,
    filename: str,
    data: bytes,
    content_type: str | None = None,
    expected_modality: MediaModality | None = None,
) -> MediaInput:
    if not filename:
        raise InvalidMediaError("A filename is required for media uploads")
    if not data:
        raise InvalidMediaError(f"File {filename!r} is empty")
    ensure_supported_filename(filename, expected_modality=expected_modality)
    modality = infer_modality_from_filename(filename)
    return MediaInput(
        modality=modality,
        filename=Path(filename).name,
        content_type=resolve_mime_type(filename, content_type=content_type),
        data=data,
    )


def media_input_from_path(path: str | Path, expected_modality: MediaModality | None = None) -> MediaInput:
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Media file not found: {path}")
    return media_input_from_bytes(
        filename=path.name,
        data=path.read_bytes(),
        content_type=resolve_mime_type(path.name),
        expected_modality=expected_modality,
    )


def encode_data_url(media_input: MediaInput) -> str:
    encoded = b64encode(media_input.data).decode("utf-8")
    return f"data:{media_input.content_type};base64,{encoded}"


def infer_input_modalities(prompt: str, media_inputs: Sequence[MediaInput]) -> list[str]:
    modalities: list[str] = []
    if prompt.strip():
        modalities.append("text")
    for media_input in media_inputs:
        if media_input.modality not in modalities:
            modalities.append(media_input.modality)
    return modalities


def build_user_content(prompt: str, media_inputs: Sequence[MediaInput]) -> list[dict[str, object]]:
    content: list[dict[str, object]] = []
    for media_input in media_inputs:
        message_type = MESSAGE_TYPES[media_input.modality]
        content.append(
            {
                "type": message_type,
                message_type: {"url": encode_data_url(media_input)},
            }
        )
    content.append({"type": "text", "text": prompt})
    return content
