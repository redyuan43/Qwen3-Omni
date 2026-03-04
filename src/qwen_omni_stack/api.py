from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from qwen_omni_stack.config import Settings, load_settings
from qwen_omni_stack.media import InvalidMediaError, MediaInput, media_input_from_bytes
from qwen_omni_stack.schemas import InferenceResponse, StatusResponse
from qwen_omni_stack.service import QwenOmniService
from qwen_omni_stack.upstream import UpstreamError, VllmOmniUpstream


def create_app(
    *,
    settings: Settings | None = None,
    service: QwenOmniService | None = None,
) -> FastAPI:
    settings = settings or load_settings()
    resolved_service = service or QwenOmniService(settings=settings, upstream=VllmOmniUpstream(settings))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.service = resolved_service
        app.state.settings = settings
        try:
            yield
        finally:
            app.state.service.close()

    app = FastAPI(title="Qwen3-Omni Local Stack", version="0.1.0", lifespan=lifespan)
    app.state.service = resolved_service
    app.state.settings = settings

    def get_service() -> QwenOmniService:
        return app.state.service

    def status_response(status: str) -> StatusResponse:
        return StatusResponse(
            status=status,
            upstream_model=settings.model_name,
            model_profile=settings.model_profile,
            stage_config=str(settings.stage_config_path),
        )

    @app.get("/healthz", response_model=StatusResponse)
    def healthz() -> StatusResponse:
        return status_response("ok")

    @app.get("/readyz", response_model=StatusResponse)
    def readyz(
        current_service: QwenOmniService = Depends(get_service),
    ) -> JSONResponse | StatusResponse:
        if not current_service.ready():
            return JSONResponse(
                status_code=503,
                content=status_response("not_ready").model_dump(),
            )
        return status_response("ready")

    @app.post("/api/v1/infer", response_model=InferenceResponse)
    async def infer(
        prompt: Annotated[str, Form(...)],
        output_modalities: Annotated[str, Form()] = "text",
        max_tokens: Annotated[int | None, Form()] = None,
        current_service: QwenOmniService = Depends(get_service),
        audio: UploadFile | None = File(default=None),
        image: UploadFile | None = File(default=None),
        video: UploadFile | None = File(default=None),
    ) -> InferenceResponse:
        media_inputs: list[MediaInput] = []
        for expected_modality, upload in (("audio", audio), ("image", image), ("video", video)):
            if upload is None:
                continue
            try:
                data = await upload.read()
                media_inputs.append(
                    media_input_from_bytes(
                        filename=upload.filename or expected_modality,
                        data=data,
                        content_type=upload.content_type,
                        expected_modality=expected_modality,
                    )
                )
            except (InvalidMediaError, ValueError) as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            finally:
                await upload.close()

        try:
            return current_service.infer(
                prompt=prompt,
                media_inputs=media_inputs,
                output_modalities=output_modalities,
                max_tokens=max_tokens,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except UpstreamError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    return app


app = create_app()
