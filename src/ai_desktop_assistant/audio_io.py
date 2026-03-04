from __future__ import annotations

from pathlib import Path
import wave


def record_wav(path: Path, duration_seconds: int, sample_rate_hz: int, channels: int) -> Path:
    import sounddevice as sd

    path.parent.mkdir(parents=True, exist_ok=True)
    frames = sd.rec(int(duration_seconds * sample_rate_hz), samplerate=sample_rate_hz, channels=channels, dtype="int16")
    sd.wait()
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate_hz)
        handle.writeframes(frames.tobytes())
    return path


def play_wav(path: Path) -> bool:
    import numpy as np
    import sounddevice as sd

    with wave.open(str(path), "rb") as handle:
        frames = handle.readframes(handle.getnframes())
        channels = handle.getnchannels()
        sample_rate = handle.getframerate()
    data = np.frombuffer(frames, dtype=np.int16)
    if channels > 1:
        data = data.reshape(-1, channels)
    sd.play(data, sample_rate)
    sd.wait()
    return True
