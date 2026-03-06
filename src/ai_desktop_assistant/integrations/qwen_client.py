from __future__ import annotations

from base64 import b64decode
from pathlib import Path
import json

import httpx

from ai_desktop_assistant.prompts import (
    build_daily_summary_prompt,
    build_desk_qa_prompt,
    build_intent_router_prompt,
    build_note_prompt,
    build_open_chat_prompt,
    build_return_summary_prompt,
    build_speak_text_prompt,
    build_transcribe_prompt,
)
from qwen_omni_stack.media import resolve_mime_type
from qwen_omni_stack.schemas import InferenceResponse


class QwenClientError(RuntimeError):
    pass


def _strip_code_fence(text: str) -> str:
    candidate = text.strip()
    if candidate.startswith("```"):
        lines = candidate.splitlines()
        if len(lines) >= 3 and lines[-1].strip() == "```":
            candidate = "\n".join(lines[1:-1]).strip()
            if candidate.lower().startswith("json"):
                candidate = candidate[4:].strip()
    return candidate


class QwenOmniClient:
    def __init__(self, *, base_url: str, client: httpx.Client | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=600.0)

    def close(self) -> None:
        self._client.close()

    def check_ready(self) -> bool:
        try:
            response = self._client.get(f"{self._base_url}/readyz", timeout=10.0)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise QwenClientError(f"Wrapper readiness check failed: {exc}") from exc
        return True

    def _infer(
        self,
        *,
        prompt: str,
        audio_path: Path | None = None,
        image_path: Path | None = None,
        output_modalities: str = "text",
        max_tokens: int | None = None,
    ) -> InferenceResponse:
        files: list[tuple[str, tuple[str, bytes, str]]] = []
        for field_name, path in (("audio", audio_path), ("image", image_path)):
            if path is None:
                continue
            files.append((field_name, (path.name, path.read_bytes(), resolve_mime_type(path.name))))
        data = {"prompt": prompt, "output_modalities": output_modalities}
        if max_tokens is not None:
            data["max_tokens"] = str(max_tokens)
        try:
            response = self._client.post(
                f"{self._base_url}/api/v1/infer",
                data=data,
                files=files,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise QwenClientError(f"Wrapper inference failed: {exc}") from exc
        return InferenceResponse.model_validate(response.json())

    def infer_text(
        self,
        prompt: str,
        *,
        audio_path: Path | None = None,
        image_path: Path | None = None,
        max_tokens: int | None = None,
    ) -> str:
        payload = self._infer(
            prompt=prompt,
            audio_path=audio_path,
            image_path=image_path,
            output_modalities="text",
            max_tokens=max_tokens,
        )
        if not payload.text:
            raise QwenClientError("Wrapper response did not include text content")
        return payload.text.strip()

    def infer_audio(self, text: str, *, output_path: Path) -> Path:
        payload = self._infer(prompt=build_speak_text_prompt(text), output_modalities="audio")
        if payload.audio is None:
            raise QwenClientError("Wrapper response did not include audio content")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b64decode(payload.audio.base64))
        return output_path

    def infer_audio_from_prompt(
        self,
        prompt: str,
        *,
        output_path: Path,
        audio_path: Path | None = None,
        image_path: Path | None = None,
        max_tokens: int | None = None,
    ) -> Path:
        payload = self._infer(
            prompt=prompt,
            audio_path=audio_path,
            image_path=image_path,
            output_modalities="audio",
            max_tokens=max_tokens,
        )
        if payload.audio is None:
            raise QwenClientError("Wrapper response did not include audio content")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b64decode(payload.audio.base64))
        return output_path

    def _parse_json_response(self, text: str) -> dict:
        try:
            return json.loads(_strip_code_fence(text))
        except json.JSONDecodeError as exc:
            raise QwenClientError(f"Structured response was not valid JSON: {text!r}") from exc

    def infer_note_from_audio(self, audio_path: Path) -> dict:
        text = self.infer_text(
            build_note_prompt("Transcribe the attached audio and extract a structured note."),
            audio_path=audio_path,
            max_tokens=256,
        )
        return self._parse_json_response(text)

    def infer_note_from_text(self, text: str) -> dict:
        return self._parse_json_response(self.infer_text(build_note_prompt(text), max_tokens=256))

    def infer_desk_answer(self, prompt: str, image_path: Path) -> str:
        return self.infer_text(build_desk_qa_prompt(prompt), image_path=image_path, max_tokens=160)

    def infer_return_summary(self, context_text: str) -> str:
        return self.infer_text(build_return_summary_prompt(context_text), max_tokens=128)

    def infer_daily_summary(self, context_text: str) -> dict:
        return self._parse_json_response(self.infer_text(build_daily_summary_prompt(context_text), max_tokens=512))

    def transcribe_audio(self, audio_path: Path) -> str:
        return self.infer_text(build_transcribe_prompt(), audio_path=audio_path, max_tokens=160)

    def classify_intent(self, transcript: str, *, conversation_active: bool) -> dict:
        text = self.infer_text(
            build_intent_router_prompt(transcript, conversation_active=conversation_active),
            max_tokens=192,
        )
        return self._parse_json_response(text)

    def infer_open_chat_reply(self, *, user_text: str, conversation_context: str) -> str:
        return self.infer_text(
            build_open_chat_prompt(conversation_context=conversation_context, user_text=user_text),
            max_tokens=192,
        )

    def infer_open_chat_audio(
        self,
        *,
        user_text: str,
        conversation_context: str,
        output_path: Path,
        audio_path: Path | None = None,
    ) -> Path:
        return self.infer_audio_from_prompt(
            build_open_chat_prompt(conversation_context=conversation_context, user_text=user_text),
            output_path=output_path,
            audio_path=audio_path,
            max_tokens=192,
        )
