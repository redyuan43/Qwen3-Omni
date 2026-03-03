import numpy as np
import torch

from vllm_omni.engine.input_processor import OmniInputProcessor


def test_bfloat16_tensor_serializes_via_float32_cpu_buffer() -> None:
    value = torch.randn(2, 3, dtype=torch.bfloat16)

    entry = OmniInputProcessor._tensor_to_additional_information_entry(value)

    assert entry.tensor_dtype == "float32"
    assert entry.tensor_shape == [2, 3]

    restored = np.frombuffer(entry.tensor_data, dtype=np.float32).reshape(entry.tensor_shape)
    assert restored.shape == (2, 3)
