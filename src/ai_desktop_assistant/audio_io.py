from __future__ import annotations

from pathlib import Path
from threading import Event, Lock, Thread
import shutil
import subprocess
import wave


class PlaybackHandle:
    def __init__(self) -> None:
        self._done = Event()
        self._lock = Lock()
        self._error: Exception | None = None
        self._stop_requested = False

    def _mark_done(self, error: Exception | None = None) -> None:
        with self._lock:
            if error is not None and self._error is None:
                self._error = error
            self._done.set()

    def wait(self, timeout: float | None = None) -> bool:
        finished = self._done.wait(timeout)
        if finished and self._error is not None:
            raise self._error
        return finished

    def stop(self) -> None:
        with self._lock:
            self._stop_requested = True

    @property
    def stop_requested(self) -> bool:
        with self._lock:
            return self._stop_requested

    @property
    def active(self) -> bool:
        return not self._done.is_set()


class _SoundDevicePlaybackHandle(PlaybackHandle):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self._path = path
        self._thread = Thread(target=self._run, name="sounddevice-playback", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            import numpy as np
            import sounddevice as sd

            with wave.open(str(self._path), "rb") as handle:
                frames = handle.readframes(handle.getnframes())
                channels = handle.getnchannels()
                sample_rate = handle.getframerate()
            data = np.frombuffer(frames, dtype=np.int16)
            if channels > 1:
                data = data.reshape(-1, channels)
            sd.play(data, sample_rate)
            sd.wait()
            self._mark_done()
        except Exception as exc:
            if self.stop_requested:
                self._mark_done()
            else:
                self._mark_done(exc)

    def stop(self) -> None:
        super().stop()
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass


class _SubprocessPlaybackHandle(PlaybackHandle):
    def __init__(self, command: list[str]) -> None:
        super().__init__()
        self._command = command
        self._proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self._thread = Thread(target=self._wait_proc, name="subprocess-playback", daemon=True)
        self._thread.start()

    def _wait_proc(self) -> None:
        _, stderr = self._proc.communicate()
        if self.stop_requested:
            self._mark_done()
            return
        if self._proc.returncode == 0:
            self._mark_done()
            return
        detail = (stderr or b"").decode("utf-8", errors="replace").strip() or str(self._proc.returncode)
        self._mark_done(RuntimeError(f"Audio playback failed: {self._command[0]}: {detail}"))

    def stop(self) -> None:
        super().stop()
        if self._proc.poll() is not None:
            return
        self._proc.terminate()
        try:
            self._proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            self._proc.kill()


def _system_record_command(path: Path, *, duration_seconds: int, sample_rate_hz: int, channels: int) -> list[str] | None:
    if shutil.which("arecord"):
        return [
            "arecord",
            "-q",
            "-d",
            str(duration_seconds),
            "-t",
            "wav",
            "-f",
            "S16_LE",
            "-r",
            str(sample_rate_hz),
            "-c",
            str(channels),
            str(path),
        ]
    if shutil.which("ffmpeg"):
        return [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "alsa",
            "-i",
            "default",
            "-t",
            str(duration_seconds),
            "-ac",
            str(channels),
            "-ar",
            str(sample_rate_hz),
            str(path),
        ]
    return None


def record_wav(path: Path, duration_seconds: int, sample_rate_hz: int, channels: int) -> Path:
    try:
        import sounddevice as sd
    except ModuleNotFoundError:  # pragma: no cover - depends on local env
        sd = None

    path.parent.mkdir(parents=True, exist_ok=True)
    if sd is not None:
        frames = sd.rec(int(duration_seconds * sample_rate_hz), samplerate=sample_rate_hz, channels=channels, dtype="int16")
        sd.wait()
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(channels)
            handle.setsampwidth(2)
            handle.setframerate(sample_rate_hz)
            handle.writeframes(frames.tobytes())
        return path

    command = _system_record_command(
        path,
        duration_seconds=duration_seconds,
        sample_rate_hz=sample_rate_hz,
        channels=channels,
    )
    if command is None:
        raise RuntimeError(
            "Recording requires sounddevice or a system recorder such as arecord/ffmpeg. "
            "Install the desktop assistant audio extras or use --audio PATH / --text instead."
        )
    proc = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace").strip() or str(proc.returncode)
        raise RuntimeError(f"Audio recording failed: {detail}")
    return path


def _system_playback_commands(path: Path) -> list[list[str]]:
    commands: list[list[str]] = []
    if shutil.which("pw-play"):
        commands.append(["pw-play", str(path)])
    if shutil.which("aplay"):
        commands.append(["aplay", str(path)])
    if shutil.which("ffplay"):
        commands.append(["ffplay", "-nodisp", "-autoexit", "-loglevel", "error", str(path)])
    return commands


def _has_sounddevice_playback_backend() -> bool:
    try:
        import numpy  # noqa: F401
        import sounddevice  # noqa: F401
    except ModuleNotFoundError:
        return False
    return True


def play_wav_async(path: Path) -> PlaybackHandle:
    if _has_sounddevice_playback_backend():
        return _SoundDevicePlaybackHandle(path)

    errors: list[str] = []
    for command in _system_playback_commands(path):
        try:
            return _SubprocessPlaybackHandle(command)
        except Exception as exc:
            errors.append(f"{command[0]}: {exc}")

    if not errors:
        raise RuntimeError("No available audio playback backend found. Tried sounddevice, pw-play, aplay, and ffplay.")
    raise RuntimeError(f"Audio playback failed for {path}: {'; '.join(errors)}")


def play_wav(path: Path) -> bool:
    handle = play_wav_async(path)
    handle.wait()
    return True
