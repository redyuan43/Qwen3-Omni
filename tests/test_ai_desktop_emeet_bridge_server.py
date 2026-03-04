from pathlib import Path

from ai_desktop_assistant.emeet_bridge import BridgeSettings, EmeetBridgeRuntime, parse_camera_source


def test_parse_camera_source() -> None:
    assert parse_camera_source("0") == 0
    assert parse_camera_source(" 1 ") == 1
    assert parse_camera_source("/dev/video0") == "/dev/video0"


def test_bridge_settings_default_paths(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QWEN_OMNI_ROOT_DIR", str(tmp_path / "Qwen3-Omni"))
    monkeypatch.setenv("AI_DESKTOP_ASSISTANT_EMEET_ROOT", str(tmp_path / "emeet-pixy-face-tracker"))
    settings = BridgeSettings.from_env()
    assert settings.emeet_root == (tmp_path / "emeet-pixy-face-tracker").resolve()
    assert settings.gallery_path == (tmp_path / "emeet-pixy-face-tracker" / "var" / "face_gallery.json").resolve()
    assert settings.rec_model_path == (tmp_path / "emeet-pixy-face-tracker" / "models" / "arcfaceresnet100-8.onnx").resolve()


def test_bridge_runtime_health_before_start(tmp_path: Path) -> None:
    settings = BridgeSettings(
        root_dir=tmp_path,
        emeet_root=tmp_path / "emeet",
        host="127.0.0.1",
        port=8010,
        camera_source="0",
        capture_device="/dev/video0",
        ptz_device="/dev/video0",
        capture_width=1280,
        capture_height=720,
        target_label="dgx",
        gallery_path=tmp_path / "gallery.json",
        rec_model_path=tmp_path / "model.onnx",
        dry_run_ptz=True,
        poll_interval_seconds=0.1,
    )
    runtime = EmeetBridgeRuntime(settings)
    health = runtime.health_payload()
    assert health["status"] == "not_ready"
    assert health["capture_device"] == "/dev/video0"
