from types import SimpleNamespace

import torch

from vllm_omni.model_executor.stage_input_processors.qwen3_omni import thinker2talker


def test_thinker2talker_keeps_large_intermediate_tensors_on_cpu() -> None:
    thinker_output = SimpleNamespace(
        prompt_token_ids=[151644, 872, 101, 102, 151644, 77091],
        outputs=[
            SimpleNamespace(
                token_ids=[201, 202],
                multimodal_output={
                    "0": torch.randn(4, 8, dtype=torch.bfloat16, device="cpu"),
                    "24": torch.randn(4, 8, dtype=torch.bfloat16, device="cpu"),
                    "tts_bos_embed": torch.randn(1, 8, dtype=torch.bfloat16, device="cpu"),
                    "tts_eos_embed": torch.randn(1, 8, dtype=torch.bfloat16, device="cpu"),
                    "tts_pad_embed": torch.randn(1, 8, dtype=torch.bfloat16, device="cpu"),
                },
            )
        ],
    )
    stage_list = [SimpleNamespace(engine_outputs=[thinker_output])]

    talker_inputs = thinker2talker(stage_list, [0])

    assert len(talker_inputs) == 1
    additional_information = talker_inputs[0]["additional_information"]
    for key in (
        "thinker_embeddings",
        "thinker_hidden_states",
        "tts_bos_embed",
        "tts_eos_embed",
        "tts_pad_embed",
    ):
        value = additional_information[key]
        assert isinstance(value, torch.Tensor)
        assert value.device.type == "cpu"
        assert value.dtype == torch.bfloat16
