from fastapi.testclient import TestClient

from qwen_omni_stack.api import create_app
from qwen_omni_stack.config import load_settings
from qwen_omni_stack.schemas import InferenceResponse


class FakeService:
    def __init__(self) -> None:
        self.calls = []

    def close(self) -> None:
        return None

    def ready(self) -> bool:
        return True

    def infer(self, *, prompt, media_inputs, output_modalities, max_tokens=None):
        self.calls.append((prompt, media_inputs, output_modalities, max_tokens))
        return InferenceResponse(
            request_id="req-1",
            model=load_settings().model_name,
            input_modalities=["text", *[item.modality for item in media_inputs]],
            output_modalities=["text"],
            text="ok",
            warnings=[],
        )


def test_health_and_ready_endpoints() -> None:
    settings = load_settings()
    app = create_app(settings=settings, service=FakeService())
    client = TestClient(app)

    assert client.get("/healthz").json() == {
        "status": "ok",
        "upstream_model": settings.model_name,
        "model_profile": settings.model_profile,
        "stage_config": str(settings.stage_config_path),
    }
    assert client.get("/readyz").json() == {
        "status": "ready",
        "upstream_model": settings.model_name,
        "model_profile": settings.model_profile,
        "stage_config": str(settings.stage_config_path),
    }


def test_infer_accepts_multipart_media() -> None:
    service = FakeService()
    app = create_app(settings=load_settings(), service=service)
    client = TestClient(app)

    response = client.post(
        "/api/v1/infer",
        data={"prompt": "Describe this.", "output_modalities": "text"},
        files={"image": ("frame.jpg", b"abc", "image/jpeg")},
    )

    assert response.status_code == 200
    assert response.json()["text"] == "ok"
    assert service.calls[0][2] == "text"
    assert service.calls[0][1][0].modality == "image"
    assert service.calls[0][3] is None


def test_infer_accepts_max_tokens_override() -> None:
    service = FakeService()
    app = create_app(settings=load_settings(), service=service)
    client = TestClient(app)

    response = client.post(
        "/api/v1/infer",
        data={"prompt": "Summarize this.", "output_modalities": "text", "max_tokens": "512"},
    )

    assert response.status_code == 200
    assert service.calls[0][3] == 512


def test_infer_rejects_wrong_extension() -> None:
    app = create_app(settings=load_settings(), service=FakeService())
    client = TestClient(app)

    response = client.post(
        "/api/v1/infer",
        data={"prompt": "Describe this.", "output_modalities": "text"},
        files={"video": ("notes.txt", b"abc", "text/plain")},
    )

    assert response.status_code == 422
    assert "Unsupported media file extension" in response.json()["detail"]
