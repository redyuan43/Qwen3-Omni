from ai_desktop_assistant.voice_runtime.utterance_buffer import UtteranceBuffer


def test_utterance_buffer_accumulates_and_flushes_after_silence() -> None:
    buffer = UtteranceBuffer(
        sample_rate_hz=16000,
        channels=1,
        min_speech_seconds=0.04,
        max_speech_seconds=2.0,
        silence_seconds=0.04,
    )
    speech_chunk = b"\x01\x00" * 640
    silence_chunk = b"\x00\x00" * 640

    assert buffer.add_chunk(speech_chunk, is_speech=True, chunk_duration_seconds=0.04) is None
    segment = buffer.add_chunk(silence_chunk, is_speech=False, chunk_duration_seconds=0.04)

    assert segment is not None
    assert len(segment) >= len(speech_chunk)
