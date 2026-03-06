from __future__ import annotations

import json
from pathlib import Path
import time

import typer

from ai_desktop_assistant import audio_io
from ai_desktop_assistant.config import AssistantSettings
from ai_desktop_assistant.integrations.emeet_bridge_client import EmeetBridgeClient, EmeetBridgeError
from ai_desktop_assistant.orchestrator import AssistantOrchestrator
from ai_desktop_assistant.runtime_state import RuntimeStateStore
from ai_desktop_assistant.voice_runtime import VoiceAssistantRuntime, VoiceChatRuntime
from ai_desktop_assistant.voice_runtime_state import VoiceRuntimeStateStore


app = typer.Typer(help="AI Desktop Assistant CLI.", no_args_is_help=True)


def _build_settings(
    *,
    capture_device: str | None = None,
    ptz_device: str | None = None,
    target_label: str | None = None,
    gallery_path: Path | None = None,
    rec_model_path: Path | None = None,
    speak_responses: bool | None = None,
    dry_run_ptz: bool | None = None,
    voice_input_mode: str | None = None,
) -> AssistantSettings:
    settings = AssistantSettings.from_env(
        capture_device=capture_device,
        ptz_device=ptz_device,
        target_label=target_label,
        gallery_path=gallery_path,
        rec_model_path=rec_model_path,
        speak_responses=speak_responses,
        dry_run_ptz=dry_run_ptz,
        voice_input_mode=voice_input_mode,
    )
    return settings


@app.command()
def run(
    capture_device: str | None = typer.Option(None, "--capture-device"),
    ptz_device: str | None = typer.Option(None, "--ptz-device"),
    target_label: str | None = typer.Option(None, "--target-label"),
    gallery_path: Path | None = typer.Option(None, "--gallery-path"),
    rec_model_path: Path | None = typer.Option(None, "--rec-model-path"),
    dry_run_ptz: bool = typer.Option(False, "--dry-run-ptz"),
    mute: bool = typer.Option(False, "--mute"),
) -> None:
    settings = _build_settings(
        capture_device=capture_device,
        ptz_device=ptz_device,
        target_label=target_label,
        gallery_path=gallery_path,
        rec_model_path=rec_model_path,
        speak_responses=not mute,
        dry_run_ptz=dry_run_ptz,
    )
    orchestrator = AssistantOrchestrator(settings)
    try:
        orchestrator.run_daemon()
    except KeyboardInterrupt:
        typer.echo("Stopping assistant.")
    finally:
        orchestrator.close()


@app.command()
def status() -> None:
    settings = AssistantSettings.from_env()
    runtime = RuntimeStateStore(settings.runtime_path).load()
    voice_runtime = VoiceRuntimeStateStore(settings.voice_runtime_path).load()
    bridge = EmeetBridgeClient(base_url=settings.emeet_bridge_url)
    try:
        try:
            bridge_payload = bridge.check_health()
        except EmeetBridgeError as exc:
            bridge_payload = {"status": "error", "detail": str(exc), "url": settings.emeet_bridge_url}
    finally:
        bridge.close()
    typer.echo(
        json.dumps(
            {"runtime": runtime.model_dump(mode="json"), "voice_runtime": voice_runtime.model_dump(mode="json"), "bridge": bridge_payload},
            indent=2,
        )
    )


@app.command()
def note(
    text: str | None = typer.Option(None, "--text"),
    audio: Path | None = typer.Option(None, "--audio"),
    record_seconds: int | None = typer.Option(None, "--record-seconds"),
    speak: bool = typer.Option(True, "--speak/--no-speak"),
) -> None:
    settings = _build_settings()
    orchestrator = AssistantOrchestrator(settings)
    try:
        if text:
            result = orchestrator.capture_note_from_text(text, speak=speak)
        else:
            audio_path = audio
            if audio_path is None and record_seconds is not None:
                audio_path = orchestrator.session_store.artifacts_dir("audio") / f"note-{int(time.time() * 1000)}.wav"
                audio_io.record_wav(audio_path, record_seconds, settings.record_sample_rate_hz, settings.record_channels)
            if audio_path is None:
                raise typer.BadParameter("Provide --text, --audio, or --record-seconds")
            result = orchestrator.capture_note_from_audio(audio_path, speak=speak)
        typer.echo(result.model_dump_json(indent=2))
    finally:
        orchestrator.close()


@app.command("ask-desk")
def ask_desk(
    prompt: str = typer.Option(..., "--prompt"),
    image: Path | None = typer.Option(None, "--image"),
    capture_frame: bool = typer.Option(False, "--capture-frame"),
    speak: bool = typer.Option(True, "--speak/--no-speak"),
) -> None:
    settings = _build_settings()
    orchestrator = AssistantOrchestrator(settings)
    try:
        result = orchestrator.answer_desk_question(
            prompt,
            image_path=image,
            capture_frame=capture_frame,
            speak=speak,
        )
        typer.echo(result.model_dump_json(indent=2))
    finally:
        orchestrator.close()


@app.command()
def summarize(speak: bool = typer.Option(True, "--speak/--no-speak")) -> None:
    settings = _build_settings()
    orchestrator = AssistantOrchestrator(settings)
    try:
        result = orchestrator.summarize_day(speak=speak)
        typer.echo(result.model_dump_json(indent=2))
    finally:
        orchestrator.close()


@app.command()
def resume(speak: bool = typer.Option(True, "--speak/--no-speak")) -> None:
    settings = _build_settings()
    orchestrator = AssistantOrchestrator(settings)
    try:
        result = orchestrator.resume_context(speak=speak)
        typer.echo(result.model_dump_json(indent=2))
    finally:
        orchestrator.close()


@app.command("clear-day")
def clear_day(yes: bool = typer.Option(False, "--yes", help="Confirm clearing today's local session data.")) -> None:
    if not yes:
        raise typer.BadParameter("Pass --yes to confirm clearing today's session data.")
    settings = _build_settings()
    orchestrator = AssistantOrchestrator(settings)
    try:
        result = orchestrator.clear_today()
        typer.echo(json.dumps(result, indent=2))
    finally:
        orchestrator.close()


@app.command("voice-run")
def voice_run(
    mute: bool = typer.Option(False, "--mute"),
    input_mode: str = typer.Option("vad", "--input-mode"),
) -> None:
    settings = _build_settings(speak_responses=not mute, voice_input_mode=input_mode)
    runtime = VoiceAssistantRuntime(settings)
    try:
        runtime.run()
    except KeyboardInterrupt:
        typer.echo("Stopping voice assistant.")
    finally:
        runtime.close()


@app.command("voice-chat")
def voice_chat(
    mute: bool = typer.Option(False, "--mute"),
    input_mode: str = typer.Option("caps_hold", "--input-mode"),
) -> None:
    settings = _build_settings(speak_responses=not mute, voice_input_mode=input_mode)
    runtime = VoiceChatRuntime(settings)
    try:
        runtime.run()
    except KeyboardInterrupt:
        typer.echo("Stopping voice chat.")
    finally:
        runtime.close()


@app.command("voice-status")
def voice_status() -> None:
    settings = AssistantSettings.from_env()
    state = VoiceRuntimeStateStore(settings.voice_runtime_path).load()
    typer.echo(state.model_dump_json(indent=2))


def main() -> None:
    app()


if __name__ == "__main__":
    main()
