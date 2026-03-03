from vllm_omni.model_executor.models.qwen3_omni.qwen3_moe import (
    remap_dense_qwen3_moe_weight_name,
)


def test_remap_qkv_weight_name() -> None:
    mapped_name, shard_id = remap_dense_qwen3_moe_weight_name("layers.0.self_attn.q_proj.weight")

    assert mapped_name == "layers.0.self_attn.qkv_proj.weight"
    assert shard_id == "q"


def test_remap_expert_gate_weight_name() -> None:
    mapped_name, shard_id = remap_dense_qwen3_moe_weight_name("layers.0.mlp.experts.7.gate_proj.weight")

    assert mapped_name == "layers.0.mlp.experts.7.gate_up_proj.weight"
    assert shard_id == 0


def test_remap_shared_expert_up_weight_name() -> None:
    mapped_name, shard_id = remap_dense_qwen3_moe_weight_name("layers.0.mlp.shared_expert.up_proj.weight")

    assert mapped_name == "layers.0.mlp.shared_expert.gate_up_proj.weight"
    assert shard_id == 1


def test_leave_down_proj_weight_name_unchanged() -> None:
    mapped_name, shard_id = remap_dense_qwen3_moe_weight_name("layers.0.mlp.experts.7.down_proj.weight")

    assert mapped_name == "layers.0.mlp.experts.7.down_proj.weight"
    assert shard_id is None
