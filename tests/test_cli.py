from pathlib import Path

from typer.testing import CliRunner

from qwen_omni_stack.cli import app


runner = CliRunner()


class DummyResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(self.text)

    def json(self) -> dict:
        return self._payload


def test_ping_command(monkeypatch) -> None:
    def fake_get(*args, **kwargs):
        return DummyResponse(
            {
                "status": "ready",
                "upstream_model": "cybermotaz/Qwen3-Omni-30B-A3B-Instruct-NVFP4",
                "model_profile": "nvfp4",
                "stage_config": "/tmp/qwen3_omni_single_gpu_gb10_nvfp4.yaml",
            }
        )

    monkeypatch.setattr("qwen_omni_stack.cli.httpx.get", fake_get)
    result = runner.invoke(app, ["ping"])
    assert result.exit_code == 0
    assert "ready" in result.stdout
    assert "profile=nvfp4" in result.stdout


def test_infer_command_writes_audio(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QWEN_OMNI_ROOT_DIR", str(tmp_path))
    audio_file = tmp_path / "clip.wav"
    audio_file.write_bytes(b"RIFF")
    save_path = tmp_path / "out.wav"

    def fake_post(*args, **kwargs):
        return DummyResponse(
            {
                "request_id": "req-42",
                "model": "Qwen/Qwen3-Omni-30B-A3B-Instruct",
                "input_modalities": ["text", "audio"],
                "output_modalities": ["text", "audio"],
                "text": "done",
                "audio": {
                    "mime_type": "audio/wav",
                    "sample_rate_hz": 24000,
                    "base64": "UklGRg==",
                },
                "warnings": [],
            }
        )

    monkeypatch.setattr("qwen_omni_stack.cli.httpx.post", fake_post)
    result = runner.invoke(
        app,
        [
            "infer",
            "--prompt",
            "Speak.",
            "--audio",
            str(audio_file),
            "--output-modalities",
            "text,audio",
            "--save-audio",
            str(save_path),
        ],
    )

    assert result.exit_code == 0
    assert "done" in result.stdout
    assert save_path.exists()
    assert save_path.read_bytes() == b"RIFF"
