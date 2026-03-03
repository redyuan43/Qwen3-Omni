import json
from pathlib import Path

from vllm_omni.model_executor.models.qwen3_omni.qwen3_omni_moe_talker import (
    _talker_checkpoint_uses_dense_expert_weights,
)


def _write_index(snapshot_dir: Path, keys: list[str]) -> None:
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "metadata": {"total_size": 1},
        "weight_map": {key: "model-00001-of-00001.safetensors" for key in keys},
    }
    (snapshot_dir / "model.safetensors.index.json").write_text(
        json.dumps(payload),
        encoding="utf-8",
    )


def test_detects_dense_talker_expert_weights(tmp_path: Path) -> None:
    _write_index(
        tmp_path,
        [
            "talker.model.layers.0.mlp.experts.0.down_proj.weight",
            "talker.model.layers.0.mlp.experts.0.gate_proj.weight",
            "talker.model.layers.0.mlp.experts.0.up_proj.weight",
        ],
    )

    assert _talker_checkpoint_uses_dense_expert_weights(str(tmp_path)) is True


def test_dense_detection_ignores_quantized_talker_weights(tmp_path: Path) -> None:
    _write_index(
        tmp_path,
        [
            "talker.model.layers.0.mlp.experts.w13_qweight",
            "talker.model.layers.0.mlp.experts.w2_qweight",
            "talker.model.layers.0.mlp.experts.w2_weight_scale",
        ],
    )

    assert _talker_checkpoint_uses_dense_expert_weights(str(tmp_path)) is False


def test_dense_detection_requires_talker_expert_keys(tmp_path: Path) -> None:
    _write_index(
        tmp_path,
        [
            "thinker.model.layers.0.mlp.experts.0.down_proj.weight",
            "codec_head.weight",
        ],
    )

    assert _talker_checkpoint_uses_dense_expert_weights(str(tmp_path)) is False
