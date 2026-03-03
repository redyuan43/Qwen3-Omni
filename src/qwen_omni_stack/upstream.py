from __future__ import annotations

from typing import Any, Protocol

import httpx

from qwen_omni_stack.config import Settings


class UpstreamError(RuntimeError):
    pass


class UpstreamClient(Protocol):
    def healthcheck(self) -> bool: ...

    def infer(
        self,
        *,
        messages: list[dict[str, Any]],
        modalities: list[str] | None,
        max_tokens: int | None,
    ) -> dict[str, Any]: ...

    def close(self) -> None: ...


class VllmOmniUpstream:
    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.Client(timeout=settings.request_timeout_seconds)

    def healthcheck(self) -> bool:
        try:
            response = self._client.get(self._settings.upstream_models_url)
            response.raise_for_status()
        except httpx.HTTPError:
            return False
        return True

    def infer(
        self,
        *,
        messages: list[dict[str, Any]],
        modalities: list[str] | None,
        max_tokens: int | None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self._settings.runtime_model_source,
            "messages": messages,
        }
        if modalities is not None:
            payload["modalities"] = modalities
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        try:
            response = self._client.post(self._settings.upstream_chat_url, json=payload)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text.strip()
            raise UpstreamError(f"Upstream request failed with {exc.response.status_code}: {detail}") from exc
        except httpx.HTTPError as exc:
            raise UpstreamError(f"Upstream request failed: {exc}") from exc
        return response.json()

    def close(self) -> None:
        self._client.close()
