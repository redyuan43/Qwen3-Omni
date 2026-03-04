from __future__ import annotations

from pathlib import Path
import json

import httpx

from ai_desktop_assistant.models import PresenceSnapshot


class EmeetBridgeError(RuntimeError):
    pass


class EmeetBridgeClient:
    def __init__(self, *, base_url: str, client: httpx.Client | None = None) -> None:
        self._base_url = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=10.0)

    def close(self) -> None:
        self._client.close()

    def _json(self, method: str, path: str) -> dict:
        try:
            response = self._client.request(method, f"{self._base_url}{path}")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise EmeetBridgeError(f"EMEET bridge request failed for {path}: {exc}") from exc
        try:
            return response.json()
        except json.JSONDecodeError as exc:
            raise EmeetBridgeError(f"EMEET bridge returned invalid JSON for {path}: {response.text!r}") from exc

    def check_health(self) -> dict:
        return self._json("GET", "/healthz")

    def get_presence(self) -> PresenceSnapshot:
        payload = self._json("GET", "/presence")
        return PresenceSnapshot.model_validate(payload)

    def capture_frame_bytes(self) -> tuple[bytes, dict[str, str]]:
        try:
            response = self._client.post(f"{self._base_url}/capture/frame")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise EmeetBridgeError(f"EMEET bridge frame capture failed: {exc}") from exc
        return response.content, dict(response.headers)

    def capture_frame_to_path(self, path: Path) -> Path:
        image_bytes, _headers = self.capture_frame_bytes()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(image_bytes)
        return path

    def reset_ptz(self) -> dict:
        return self._json("POST", "/ptz/reset")
