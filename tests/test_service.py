from qwen_omni_stack.config import load_settings
from qwen_omni_stack.media import media_input_from_bytes
from qwen_omni_stack.service import QwenOmniService


class FakeUpstream:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.last_messages = None
        self.last_modalities = None
        self.last_max_tokens = None

    def healthcheck(self) -> bool:
        return True

    def infer(self, *, messages, modalities, max_tokens):
        self.last_messages = messages
        self.last_modalities = modalities
        self.last_max_tokens = max_tokens
        return self.payload

    def close(self) -> None:
        return None


def test_service_builds_request_and_parses_text_audio_response() -> None:
    upstream = FakeUpstream(
        {
            "id": "req-123",
            "choices": [
                {"message": {"content": "hello from text stage"}},
                {
                    "message": {
                        "audio": {
                            "data": "UklGRg==",
                            "format": "wav",
                            "sample_rate": 24000,
                        }
                    }
                },
            ],
        }
    )
    service = QwenOmniService(settings=load_settings(), upstream=upstream)
    image = media_input_from_bytes(filename="frame.jpg", data=b"abc", expected_modality="image")

    response = service.infer(prompt="Describe it.", media_inputs=[image], output_modalities="text,audio")

    assert response.request_id == "req-123"
    assert response.text == "hello from text stage"
    assert response.audio is not None
    assert response.audio.mime_type == "audio/wav"
    assert response.output_modalities == ["text", "audio"]
    assert upstream.last_modalities == ["audio"]
    assert upstream.last_max_tokens == load_settings().default_max_tokens
    assert upstream.last_messages[1]["content"][0]["type"] == "image_url"


def test_service_overrides_max_tokens_when_requested() -> None:
    upstream = FakeUpstream({"id": "req-789", "choices": [{"message": {"content": "ok"}}]})
    service = QwenOmniService(settings=load_settings(), upstream=upstream)

    response = service.infer(prompt="Summarize.", media_inputs=[], output_modalities="text", max_tokens=512)

    assert response.text == "ok"
    assert upstream.last_max_tokens == 512


def test_service_warns_when_requested_audio_is_missing() -> None:
    upstream = FakeUpstream({"id": "req-456", "choices": [{"message": {"content": "text only"}}]})
    service = QwenOmniService(settings=load_settings(), upstream=upstream)

    response = service.infer(prompt="Speak.", media_inputs=[], output_modalities="audio")

    assert response.text == "text only"
    assert response.audio is None
    assert response.warnings == ["Upstream response did not include audio content."]
