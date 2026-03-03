from __future__ import annotations

from base64 import b64decode
from pathlib import Path

import httpx
import typer

from qwen_omni_stack.config import load_settings
from qwen_omni_stack.media import InvalidMediaError, media_input_from_path
from qwen_omni_stack.schemas import InferenceResponse


app = typer.Typer(help="CLI client for the local Qwen3-Omni wrapper server.", no_args_is_help=True)


def _normalize_server(server: str) -> str:
    return server.rstrip("/")


def _default_audio_path(request_id: str) -> Path:
    settings = load_settings()
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)
    return settings.outputs_dir / f"{request_id}.wav"


@app.command()
def ping(
    server: str = typer.Option("http://127.0.0.1:8000", "--server", help="Wrapper server base URL."),
) -> None:
    response = httpx.get(f"{_normalize_server(server)}/readyz", timeout=10.0)
    response.raise_for_status()
    payload = response.json()
    parts = [payload["status"]]
    if payload.get("upstream_model"):
        parts.append(payload["upstream_model"])
    if payload.get("model_profile"):
        parts.append(f"profile={payload['model_profile']}")
    typer.echo(" ".join(parts))
    if payload.get("stage_config"):
        typer.echo(f"stage_config={payload['stage_config']}")


@app.command()
def infer(
    prompt: str = typer.Option(..., "--prompt", help="User prompt to send to the wrapper API."),
    audio: Path | None = typer.Option(None, "--audio", help="Path to a local audio file."),
    image: Path | None = typer.Option(None, "--image", help="Path to a local image file."),
    video: Path | None = typer.Option(None, "--video", help="Path to a local video file."),
    output_modalities: str = typer.Option(
        "text",
        "--output-modalities",
        help="One of: text, audio, text,audio",
    ),
    save_audio: Path | None = typer.Option(None, "--save-audio", help="Where to save WAV output."),
    server: str = typer.Option("http://127.0.0.1:8000", "--server", help="Wrapper server base URL."),
) -> None:
    files: list[tuple[str, tuple[str, bytes, str]]] = []
    try:
        for field_name, path, expected_modality in (
            ("audio", audio, "audio"),
            ("image", image, "image"),
            ("video", video, "video"),
        ):
            if path is None:
                continue
            media_input = media_input_from_path(path, expected_modality=expected_modality)
            files.append((field_name, (media_input.filename, media_input.data, media_input.content_type)))
    except (FileNotFoundError, InvalidMediaError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc

    response = httpx.post(
        f"{_normalize_server(server)}/api/v1/infer",
        data={"prompt": prompt, "output_modalities": output_modalities},
        files=files,
        timeout=600.0,
    )
    response.raise_for_status()
    payload = InferenceResponse.model_validate(response.json())

    if payload.text:
        typer.echo(payload.text)
    if payload.audio:
        target = save_audio or _default_audio_path(payload.request_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b64decode(payload.audio.base64))
        typer.echo(f"Audio saved to {target}")
    if payload.warnings:
        for warning in payload.warnings:
            typer.echo(f"warning: {warning}", err=True)


def main() -> None:
    app()


if __name__ == "__main__":
    main()
