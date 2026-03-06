from pathlib import Path
from types import SimpleNamespace

from ai_desktop_assistant import audio_io


def test_system_playback_commands_prefers_available_tools(monkeypatch, tmp_path: Path) -> None:
    path = tmp_path / "speech.wav"
    path.write_bytes(b"RIFF")

    def fake_which(name: str) -> str | None:
        if name in {"pw-play", "ffplay"}:
            return f"/usr/bin/{name}"
        return None

    monkeypatch.setattr(audio_io.shutil, "which", fake_which)
    commands = audio_io._system_playback_commands(path)
    assert commands == [
        ["pw-play", str(path)],
        ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error", str(path)],
    ]


def test_system_record_command_prefers_arecord(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "note.wav"

    def fake_which(name: str) -> str | None:
        if name == "arecord":
            return "/usr/bin/arecord"
        return None

    monkeypatch.setattr(audio_io.shutil, "which", fake_which)
    command = audio_io._system_record_command(path, duration_seconds=5, sample_rate_hz=16000, channels=1)
    assert command == [
        "arecord",
        "-q",
        "-d",
        "5",
        "-t",
        "wav",
        "-f",
        "S16_LE",
        "-r",
        "16000",
        "-c",
        "1",
        str(path),
    ]


def test_record_wav_falls_back_to_system_recorder(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "note.wav"

    real_import = __import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "sounddevice":
            raise ModuleNotFoundError("sounddevice")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr("builtins.__import__", fake_import)
    monkeypatch.setattr(audio_io, "_system_record_command", lambda *args, **kwargs: ["arecord", "dummy"])
    monkeypatch.setattr(
        audio_io.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stderr=b""),
    )
    recorded = audio_io.record_wav(path, 5, 16000, 1)
    assert recorded == path


def test_play_wav_async_falls_back_to_subprocess_backend(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "speech.wav"
    path.write_bytes(b"RIFF")

    real_import = __import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name in {"sounddevice", "numpy"}:
            raise ModuleNotFoundError(name)
        return real_import(name, globals, locals, fromlist, level)

    class FakeProc:
        def __init__(self) -> None:
            self.returncode = 0

        def communicate(self):
            return b"", b""

        def poll(self):
            return self.returncode

        def terminate(self) -> None:
            self.returncode = 0

        def wait(self, timeout: float | None = None) -> int:
            del timeout
            return self.returncode

    monkeypatch.setattr("builtins.__import__", fake_import)
    monkeypatch.setattr(audio_io, "_system_playback_commands", lambda _: [["aplay", str(path)]])
    monkeypatch.setattr(audio_io.subprocess, "Popen", lambda *args, **kwargs: FakeProc())

    handle = audio_io.play_wav_async(path)

    assert handle.wait(timeout=1.0) is True
