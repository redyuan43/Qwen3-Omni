from pathlib import Path

from ai_desktop_assistant.integrations.emeet_bridge_client import EmeetBridgeClient


class DummyResponse:
    def __init__(self, *, payload: dict | None = None, content: bytes = b"", headers: dict | None = None, status_code: int = 200) -> None:
        self._payload = payload
        self.content = content
        self.headers = headers or {}
        self.status_code = status_code
        self.text = str(payload)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(self.text)

    def json(self) -> dict:
        assert self._payload is not None
        return self._payload


class DummyClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def request(self, method: str, url: str):
        self.calls.append((method, url))
        if url.endswith("/healthz"):
            return DummyResponse(payload={"status": "ok"})
        return DummyResponse(
            payload={
                "timestamp": 1.0,
                "target_detected": True,
                "target_label": "dgx",
                "confidence": 0.9,
                "ratio": 0.1,
                "tracking_state": "TRACKING",
                "last_error": None,
            }
        )

    def post(self, url: str):
        self.calls.append(("POST", url))
        return DummyResponse(content=b"jpeg", headers={"X-Device": "/dev/video0"})

    def close(self) -> None:
        return None


def test_bridge_client_reads_presence() -> None:
    client = DummyClient()
    bridge = EmeetBridgeClient(base_url="http://127.0.0.1:8010", client=client)
    snapshot = bridge.get_presence()
    assert snapshot.target_detected is True
    assert snapshot.tracking_state == "TRACKING"


def test_bridge_client_captures_frame_to_path(tmp_path: Path) -> None:
    client = DummyClient()
    bridge = EmeetBridgeClient(base_url="http://127.0.0.1:8010", client=client)
    path = bridge.capture_frame_to_path(tmp_path / "frame.jpg")
    assert path.read_bytes() == b"jpeg"
