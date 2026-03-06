from __future__ import annotations

from collections import deque
import wave


class UtteranceBuffer:
    def __init__(
        self,
        *,
        sample_rate_hz: int,
        channels: int,
        min_speech_seconds: float,
        max_speech_seconds: float,
        silence_seconds: float,
        pre_roll_seconds: float = 0.3,
        post_roll_seconds: float = 0.2,
    ) -> None:
        self.sample_rate_hz = sample_rate_hz
        self.channels = channels
        self.min_speech_seconds = min_speech_seconds
        self.max_speech_seconds = max_speech_seconds
        self.silence_seconds = silence_seconds
        self._pre_roll_seconds = pre_roll_seconds
        self._post_roll_seconds = post_roll_seconds
        self._bytes_per_second = sample_rate_hz * channels * 2
        self._pre_roll = deque()
        self._pre_roll_bytes = 0
        self._speech = bytearray()
        self._speech_seconds = 0.0
        self._silence_seconds = 0.0
        self._triggered = False

    def add_chunk(self, chunk: bytes, *, is_speech: bool, chunk_duration_seconds: float) -> bytes | None:
        self._append_pre_roll(chunk)
        if is_speech:
            if not self._triggered:
                for buffered in self._pre_roll:
                    self._speech.extend(buffered)
                self._triggered = True
            self._speech.extend(chunk)
            self._speech_seconds += chunk_duration_seconds
            self._silence_seconds = 0.0
        elif self._triggered:
            self._speech.extend(chunk)
            self._silence_seconds += chunk_duration_seconds

        if not self._triggered:
            return None

        if self._speech_seconds >= self.max_speech_seconds:
            return self._flush()
        if self._speech_seconds >= self.min_speech_seconds and self._silence_seconds >= self.silence_seconds:
            return self._flush()
        return None

    def _append_pre_roll(self, chunk: bytes) -> None:
        self._pre_roll.append(chunk)
        self._pre_roll_bytes += len(chunk)
        max_pre_roll_bytes = int(self._pre_roll_seconds * self._bytes_per_second)
        while self._pre_roll_bytes > max_pre_roll_bytes and self._pre_roll:
            removed = self._pre_roll.popleft()
            self._pre_roll_bytes -= len(removed)

    def _flush(self) -> bytes | None:
        if not self._speech:
            return None
        payload = bytes(self._speech)
        self._speech.clear()
        self._speech_seconds = 0.0
        self._silence_seconds = 0.0
        self._triggered = False
        return payload

    def dump_wav(self, path, pcm_bytes: bytes) -> None:
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(self.channels)
            handle.setsampwidth(2)
            handle.setframerate(self.sample_rate_hz)
            handle.writeframes(pcm_bytes)
