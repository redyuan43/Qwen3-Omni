from qwen_omni_stack.media import (
    InvalidMediaError,
    build_user_content,
    infer_input_modalities,
    media_input_from_bytes,
)


def test_media_input_from_bytes_detects_audio() -> None:
    media_input = media_input_from_bytes(filename="clip.wav", data=b"abc", expected_modality="audio")
    assert media_input.modality == "audio"
    assert media_input.content_type == "audio/wav"


def test_media_input_rejects_wrong_expected_modality() -> None:
    try:
        media_input_from_bytes(filename="frame.png", data=b"abc", expected_modality="video")
    except InvalidMediaError as exc:
        assert "Expected a video file" in str(exc)
    else:
        raise AssertionError("Expected InvalidMediaError")


def test_build_user_content_includes_media_and_text() -> None:
    image = media_input_from_bytes(filename="frame.png", data=b"\x89PNG", expected_modality="image")
    content = build_user_content("Describe this.", [image])
    assert content[0]["type"] == "image_url"
    assert content[1] == {"type": "text", "text": "Describe this."}


def test_infer_input_modalities_preserves_order() -> None:
    audio = media_input_from_bytes(filename="clip.wav", data=b"abc", expected_modality="audio")
    video = media_input_from_bytes(filename="demo.mp4", data=b"abc", expected_modality="video")
    assert infer_input_modalities("Prompt", [audio, video]) == ["text", "audio", "video"]

