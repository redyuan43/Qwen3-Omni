from __future__ import annotations

from collections.abc import Iterator
from queue import Queue
from typing import Any
import shutil
import subprocess


class MicrophoneStream:
    def __init__(self, *, sample_rate_hz: int, channels: int, block_duration_ms: int) -> None:
        self.sample_rate_hz = sample_rate_hz
        self.channels = channels
        self.block_duration_ms = block_duration_ms
        self.block_frames = max(1, int(sample_rate_hz * block_duration_ms / 1000))

    def iter_chunks(self) -> Iterator[bytes]:
        try:
            import sounddevice as sd
        except ModuleNotFoundError:  # pragma: no cover - env-specific
            yield from self._iter_chunks_from_arecord()
            return

        queue: Queue[bytes | None] = Queue()

        def callback(indata: Any, frames: int, time_info: Any, status: Any) -> None:
            del frames, time_info
            if status:
                queue.put(None)
                return
            queue.put(indata.tobytes())

        with sd.InputStream(
            samplerate=self.sample_rate_hz,
            channels=self.channels,
            dtype="int16",
            blocksize=self.block_frames,
            callback=callback,
        ):
            while True:
                chunk = queue.get()
                if chunk is None:
                    continue
                yield chunk

    def _iter_chunks_from_arecord(self) -> Iterator[bytes]:
        if not shutil.which("arecord"):
            raise RuntimeError(
                "Always-on voice runtime requires sounddevice or a system recorder such as arecord."
            )
        command = [
            "arecord",
            "-q",
            "-t",
            "raw",
            "-f",
            "S16_LE",
            "-r",
            str(self.sample_rate_hz),
            "-c",
            str(self.channels),
        ]
        block_bytes = self.block_frames * self.channels * 2
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            assert proc.stdout is not None
            while True:
                chunk = proc.stdout.read(block_bytes)
                if not chunk:
                    break
                yield chunk
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
