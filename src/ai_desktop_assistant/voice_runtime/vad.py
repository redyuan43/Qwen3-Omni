from __future__ import annotations

import audioop


class EnergyVAD:
    def __init__(self, *, rms_threshold: int) -> None:
        self.rms_threshold = rms_threshold

    def is_speech(self, chunk: bytes) -> bool:
        if not chunk:
            return False
        return audioop.rms(chunk, 2) >= self.rms_threshold
