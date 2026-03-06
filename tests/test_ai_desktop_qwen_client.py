from pathlib import Path

from ai_desktop_assistant.integrations.qwen_client import QwenOmniClient


class DummyResponse:
    def __init__(self, payload: dict, *, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(self.text)

    def json(self) -> dict:
        return self._payload


class DummyClient:
    def __init__(self, responses: list[dict]) -> None:
        self._responses = responses
        self.calls: list[tuple[str, str, object]] = []

    def get(self, url: str, timeout: float = 10.0):
        self.calls.append(("GET", url, None))
        return DummyResponse({"status": "ready"})

    def post(self, url: str, data=None, files=None):
        self.calls.append(("POST", url, data))
        return DummyResponse(self._responses.pop(0))

    def close(self) -> None:
        return None


def test_qwen_client_parses_structured_note() -> None:
    client = DummyClient(
        [
            {
                "request_id": "r1",
                "model": "m",
                "input_modalities": ["text"],
                "output_modalities": ["text"],
                "text": '```json\n{"raw_text":"hello","kind":"todo","title":"t","body":"","confidence":0.9,"needs_confirmation":false}\n```',
                "warnings": [],
            }
        ]
    )
    qwen = QwenOmniClient(base_url="http://127.0.0.1:8000", client=client)
    payload = qwen.infer_note_from_text("hello")
    assert payload["kind"] == "todo"
    assert payload["title"] == "t"
    assert client.calls[-1][2]["max_tokens"] == "256"


def test_qwen_client_writes_audio(tmp_path: Path) -> None:
    client = DummyClient(
        [
            {
                "request_id": "r2",
                "model": "m",
                "input_modalities": ["text"],
                "output_modalities": ["audio"],
                "audio": {"mime_type": "audio/wav", "sample_rate_hz": 24000, "base64": "UklGRg=="},
                "warnings": [],
            }
        ]
    )
    qwen = QwenOmniClient(base_url="http://127.0.0.1:8000", client=client)
    output = qwen.infer_audio("hello", output_path=tmp_path / "speech.wav")
    assert output.exists()
    assert output.read_bytes() == b"RIFF"
    assert "请直接朗读下面这段文字" in client.calls[-1][2]["prompt"]
    assert "朗读文本：hello" in client.calls[-1][2]["prompt"]


def test_qwen_client_uses_larger_budget_for_daily_summary() -> None:
    client = DummyClient(
        [
            {
                "request_id": "r3",
                "model": "m",
                "input_modalities": ["text"],
                "output_modalities": ["text"],
                "text": '{"summary_text":"ok","completed":[],"open_items":[],"top_issues":[],"next_action":"next"}',
                "warnings": [],
            }
        ]
    )
    qwen = QwenOmniClient(base_url="http://127.0.0.1:8000", client=client)
    payload = qwen.infer_daily_summary("context")
    assert payload["summary_text"] == "ok"
    assert client.calls[-1][2]["max_tokens"] == "512"


def test_qwen_client_writes_open_chat_audio(tmp_path: Path) -> None:
    client = DummyClient(
        [
            {
                "request_id": "r4",
                "model": "m",
                "input_modalities": ["text", "audio"],
                "output_modalities": ["audio"],
                "audio": {"mime_type": "audio/wav", "sample_rate_hz": 24000, "base64": "UklGRg=="},
                "warnings": [],
            }
        ]
    )
    user_audio = tmp_path / "utterance.wav"
    user_audio.write_bytes(b"RIFF")
    qwen = QwenOmniClient(base_url="http://127.0.0.1:8000", client=client)
    output = qwen.infer_open_chat_audio(
        user_text="下一步做什么",
        conversation_context="Recent conversation:\n- user: 先看电源",
        output_path=tmp_path / "reply.wav",
        audio_path=user_audio,
    )
    assert output.exists()
    assert output.read_bytes() == b"RIFF"
    assert "User message" in client.calls[-1][2]["prompt"]
