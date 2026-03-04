from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable
from uuid import uuid4

from qwen_omni_stack.config import Settings
from qwen_omni_stack.media import MediaInput, build_user_content, infer_input_modalities
from qwen_omni_stack.schemas import AudioPayload, InferenceResponse
from qwen_omni_stack.upstream import UpstreamClient, UpstreamError


SYSTEM_PROMPT = (
    "You are Qwen, a virtual human developed by the Qwen Team, Alibaba Group, "
    "capable of perceiving auditory and visual inputs, as well as generating text and speech."
)

SUPPORTED_OUTPUT_MODALITIES = {"text", "audio", "text,audio"}


@dataclass(frozen=True, slots=True)
class ParsedUpstreamResponse:
    request_id: str
    text: str | None
    audio: AudioPayload | None
    output_modalities: list[str]
    warnings: list[str]


def parse_output_modalities(value: str | None) -> tuple[str, list[str] | None]:
    normalized = (value or "text").strip().lower()
    if normalized not in SUPPORTED_OUTPUT_MODALITIES:
        raise ValueError(
            f"Unsupported output modalities {normalized!r}; expected one of {sorted(SUPPORTED_OUTPUT_MODALITIES)}"
        )
    if normalized == "text":
        return normalized, ["text"]
    return normalized, ["audio"]


def _extract_text_content(content: Any) -> str | None:
    if isinstance(content, str):
        text = content.strip()
        return text or None
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str) and item.strip():
                parts.append(item.strip())
            elif isinstance(item, dict):
                if isinstance(item.get("text"), str) and item["text"].strip():
                    parts.append(item["text"].strip())
                elif item.get("type") == "text" and isinstance(item.get("value"), str) and item["value"].strip():
                    parts.append(item["value"].strip())
        text = "\n".join(parts).strip()
        return text or None
    return None


def _extract_audio_payload(audio_obj: Any) -> AudioPayload | None:
    if not isinstance(audio_obj, dict):
        return None
    data = audio_obj.get("data") or audio_obj.get("base64")
    if not isinstance(data, str) or not data.strip():
        return None
    format_hint = str(audio_obj.get("mime_type") or audio_obj.get("format") or "audio/wav")
    mime_type = format_hint if "/" in format_hint else f"audio/{format_hint}"
    sample_rate = int(audio_obj.get("sample_rate_hz") or audio_obj.get("sample_rate") or 24000)
    return AudioPayload(mime_type=mime_type, sample_rate_hz=sample_rate, base64=data)


def _iter_choice_messages(raw: dict[str, Any]) -> Iterable[dict[str, Any]]:
    for choice in raw.get("choices", []):
        if not isinstance(choice, dict):
            continue
        message = choice.get("message")
        if isinstance(message, dict):
            yield message


def parse_upstream_response(raw: dict[str, Any], requested_output: str) -> ParsedUpstreamResponse:
    text: str | None = None
    audio: AudioPayload | None = None
    warnings: list[str] = []

    for message in _iter_choice_messages(raw):
        if text is None:
            text = _extract_text_content(message.get("content"))
        if audio is None:
            audio = _extract_audio_payload(message.get("audio"))
        if text is not None and audio is not None:
            break

    output_modalities: list[str] = []
    if text is not None:
        output_modalities.append("text")
    if audio is not None:
        output_modalities.append("audio")

    if requested_output == "text" and text is None:
        warnings.append("Upstream response did not include text content.")
    if requested_output in {"audio", "text,audio"} and audio is None:
        warnings.append("Upstream response did not include audio content.")

    request_id = str(raw.get("id") or uuid4())
    return ParsedUpstreamResponse(
        request_id=request_id,
        text=text,
        audio=audio,
        output_modalities=output_modalities,
        warnings=warnings,
    )


class QwenOmniService:
    def __init__(self, settings: Settings, upstream: UpstreamClient) -> None:
        self._settings = settings
        self._upstream = upstream

    def close(self) -> None:
        self._upstream.close()

    def ready(self) -> bool:
        return self._upstream.healthcheck()

    def infer(
        self,
        *,
        prompt: str,
        media_inputs: list[MediaInput],
        output_modalities: str | None,
        max_tokens: int | None = None,
    ) -> InferenceResponse:
        requested_output, upstream_modalities = parse_output_modalities(output_modalities)
        messages = [
            {
                "role": "system",
                "content": [{"type": "text", "text": SYSTEM_PROMPT}],
            },
            {
                "role": "user",
                "content": build_user_content(prompt, media_inputs),
            },
        ]
        raw = self._upstream.infer(
            messages=messages,
            modalities=upstream_modalities,
            max_tokens=max_tokens if max_tokens is not None else self._settings.default_max_tokens,
        )
        parsed = parse_upstream_response(raw, requested_output=requested_output)
        return InferenceResponse(
            request_id=parsed.request_id,
            model=self._settings.model_name,
            input_modalities=infer_input_modalities(prompt, media_inputs),
            output_modalities=parsed.output_modalities,
            text=parsed.text,
            audio=parsed.audio,
            warnings=parsed.warnings,
        )
