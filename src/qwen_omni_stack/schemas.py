from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class StatusResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    upstream_model: str | None = None
    model_profile: str
    stage_config: str


class AudioPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mime_type: str
    sample_rate_hz: int = 24000
    base64: str


class InferenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    model: str
    input_modalities: list[str] = Field(default_factory=list)
    output_modalities: list[str] = Field(default_factory=list)
    text: str | None = None
    audio: AudioPayload | None = None
    warnings: list[str] = Field(default_factory=list)
