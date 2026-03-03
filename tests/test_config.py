import json
from pathlib import Path

import pytest

from qwen_omni_stack.config import (
    DEFAULT_AWQ4_MODEL_NAME,
    DEFAULT_BF16_MODEL_NAME,
    DEFAULT_GPTQ4_MODEL_NAME,
    DEFAULT_NVFP4_MODEL_NAME,
    huggingface_cache_dir,
    huggingface_hub_cache_root,
    huggingface_home_dir,
    load_settings,
    resolve_huggingface_snapshot_path,
)


def test_default_profile_is_gptq4(monkeypatch) -> None:
    monkeypatch.delenv("QWEN_OMNI_MODEL_PROFILE", raising=False)
    monkeypatch.delenv("QWEN_OMNI_MODEL_NAME", raising=False)
    monkeypatch.delenv("QWEN_OMNI_STAGE_CONFIG", raising=False)

    settings = load_settings()

    assert settings.model_profile == "gptq4"
    assert settings.model_name == DEFAULT_GPTQ4_MODEL_NAME
    assert settings.stage_config_path.name == "qwen3_omni_single_gpu_gb10_gptq4.yaml"


def test_bf16_profile_selects_bf16_defaults(monkeypatch) -> None:
    monkeypatch.setenv("QWEN_OMNI_MODEL_PROFILE", "bf16")
    monkeypatch.delenv("QWEN_OMNI_MODEL_NAME", raising=False)
    monkeypatch.delenv("QWEN_OMNI_STAGE_CONFIG", raising=False)

    settings = load_settings()

    assert settings.model_profile == "bf16"
    assert settings.model_name == DEFAULT_BF16_MODEL_NAME
    assert settings.stage_config_path.name == "qwen3_omni_single_gpu_gb10_bf16.yaml"


def test_awq4_profile_selects_awq4_defaults(monkeypatch) -> None:
    monkeypatch.setenv("QWEN_OMNI_MODEL_PROFILE", "awq4")
    monkeypatch.delenv("QWEN_OMNI_MODEL_NAME", raising=False)
    monkeypatch.delenv("QWEN_OMNI_STAGE_CONFIG", raising=False)

    settings = load_settings()

    assert settings.model_profile == "awq4"
    assert settings.model_name == DEFAULT_AWQ4_MODEL_NAME
    assert settings.stage_config_path.name == "qwen3_omni_single_gpu_gb10_awq4.yaml"


def test_gptq4_profile_selects_gptq4_defaults(monkeypatch) -> None:
    monkeypatch.setenv("QWEN_OMNI_MODEL_PROFILE", "gptq4")
    monkeypatch.delenv("QWEN_OMNI_MODEL_NAME", raising=False)
    monkeypatch.delenv("QWEN_OMNI_STAGE_CONFIG", raising=False)

    settings = load_settings()

    assert settings.model_profile == "gptq4"
    assert settings.model_name == DEFAULT_GPTQ4_MODEL_NAME
    assert settings.stage_config_path.name == "qwen3_omni_single_gpu_gb10_gptq4.yaml"


def test_explicit_model_and_stage_config_override_profile(monkeypatch, tmp_path: Path) -> None:
    stage_config = tmp_path / "custom.yaml"
    stage_config.write_text("async_chunk: false\n")
    monkeypatch.setenv("QWEN_OMNI_MODEL_PROFILE", "nvfp4")
    monkeypatch.setenv("QWEN_OMNI_MODEL_NAME", "example/custom-model")
    monkeypatch.setenv("QWEN_OMNI_STAGE_CONFIG", str(stage_config))

    settings = load_settings()

    assert settings.model_profile == "nvfp4"
    assert settings.model_name == "example/custom-model"
    assert settings.stage_config_path == stage_config.resolve()


def test_invalid_profile_raises_value_error(monkeypatch) -> None:
    monkeypatch.setenv("QWEN_OMNI_MODEL_PROFILE", "int4")

    with pytest.raises(ValueError, match="Unsupported QWEN_OMNI_MODEL_PROFILE"):
        load_settings()


def test_nvfp4_runtime_source_uses_cached_snapshot(monkeypatch, tmp_path: Path) -> None:
    model_name = "org/example-model"
    root_dir = tmp_path / "repo"
    cache_root = root_dir / "var" / "models" / "huggingface" / "hub"
    cache_dir = cache_root / "models--org--example-model"
    snapshot_dir = cache_dir / "snapshots" / "abc123"
    snapshot_dir.mkdir(parents=True)
    for filename in ("tokenizer.json", "tokenizer_config.json", "preprocessor_config.json"):
        (snapshot_dir / filename).write_text("{}", encoding="utf-8")
    thinker_dir = snapshot_dir / "thinker"
    thinker_dir.mkdir()
    (thinker_dir / "config.json").write_text('{"model_type":"qwen3_omni_moe_thinker"}', encoding="utf-8")
    (thinker_dir / "model.safetensors.index.json").write_text("{}", encoding="utf-8")
    talker_dir = snapshot_dir / "talker"
    talker_dir.mkdir()
    (talker_dir / "config.json").write_text('{"architectures":["Qwen3OmniMoeTalkerForConditionalGeneration"]}', encoding="utf-8")
    (talker_dir / "model.safetensors.index.json").write_text("{}", encoding="utf-8")
    code2wav_dir = snapshot_dir / "code2wav"
    code2wav_dir.mkdir()
    (code2wav_dir / "config.json").write_text('{"architectures":["Qwen3OmniMoeCode2Wav"]}', encoding="utf-8")
    (code2wav_dir / "model.safetensors").write_text("", encoding="utf-8")
    (cache_dir / "refs").mkdir(parents=True)
    (cache_dir / "refs" / "main").write_text("abc123\n", encoding="utf-8")
    monkeypatch.setenv("QWEN_OMNI_ROOT_DIR", str(root_dir))
    monkeypatch.setenv("QWEN_OMNI_MODEL_PROFILE", "nvfp4")
    monkeypatch.setenv("QWEN_OMNI_MODEL_NAME", model_name)

    settings = load_settings()
    compat_root = root_dir / "var" / "models" / "nvfp4_compat" / "abc123"

    assert huggingface_home_dir(root_dir) == root_dir / "var" / "models" / "huggingface"
    assert huggingface_hub_cache_root(root_dir) == cache_root
    assert huggingface_cache_dir(model_name) == cache_dir
    assert resolve_huggingface_snapshot_path(model_name) == snapshot_dir
    assert settings.runtime_model_source == str(compat_root)
    talker_config = json.loads((compat_root / "talker" / "config.json").read_text(encoding="utf-8"))
    code2wav_config = json.loads((compat_root / "code2wav" / "config.json").read_text(encoding="utf-8"))
    assert talker_config["model_type"] == "qwen3_omni_moe"
    assert code2wav_config["model_type"] == "qwen3_omni_moe"
    assert talker_config["architectures"] == ["Qwen3OmniMoeForConditionalGeneration"]
    assert code2wav_config["architectures"] == ["Qwen3OmniMoeForConditionalGeneration"]
    assert talker_config["talker_config"]["architectures"] == ["Qwen3OmniMoeTalkerForConditionalGeneration"]
    assert code2wav_config["code2wav_config"]["architectures"] == ["Qwen3OmniMoeCode2Wav"]
    assert (compat_root / "tokenizer.json").is_symlink()


def test_nvfp4_runtime_source_raises_when_snapshot_missing(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("QWEN_OMNI_ROOT_DIR", str(tmp_path / "repo"))
    monkeypatch.setenv("QWEN_OMNI_MODEL_PROFILE", "nvfp4")
    monkeypatch.setenv("QWEN_OMNI_MODEL_NAME", "org/missing-model")

    settings = load_settings()

    with pytest.raises(FileNotFoundError, match="requires a local Hugging Face snapshot"):
        _ = settings.runtime_model_source
