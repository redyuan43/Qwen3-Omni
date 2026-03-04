from pathlib import Path

from ai_desktop_assistant.config import AssistantSettings


def test_settings_from_env_resolves_paths(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QWEN_OMNI_ROOT_DIR", str(tmp_path))
    monkeypatch.setenv("AI_DESKTOP_ASSISTANT_TARGET_LABEL", "alice")
    monkeypatch.setenv("AI_DESKTOP_ASSISTANT_GALLERY_PATH", "var/face_gallery.json")
    monkeypatch.setenv("AI_DESKTOP_ASSISTANT_REC_MODEL_PATH", "models/model.onnx")
    monkeypatch.setenv("AI_DESKTOP_ASSISTANT_SPEAK_RESPONSES", "false")

    settings = AssistantSettings.from_env()

    assert settings.root_dir == tmp_path
    assert settings.emeet_bridge_url == "http://127.0.0.1:8010"
    assert settings.target_label == "alice"
    assert settings.gallery_path == tmp_path / "var" / "face_gallery.json"
    assert settings.rec_model_path == tmp_path / "models" / "model.onnx"
    assert settings.speak_responses is False


def test_settings_emeet_root_defaults_to_sibling(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QWEN_OMNI_ROOT_DIR", str(tmp_path / "Qwen3-Omni"))
    settings = AssistantSettings.from_env()
    assert settings.emeet_root == (tmp_path / "emeet-pixy-face-tracker").resolve()
    assert settings.gallery_path == (tmp_path / "emeet-pixy-face-tracker" / "var" / "face_gallery.json").resolve()
    assert settings.rec_model_path == (tmp_path / "emeet-pixy-face-tracker" / "models" / "arcfaceresnet100-8.onnx").resolve()
