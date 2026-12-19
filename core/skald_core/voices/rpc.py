"""JSON-RPC registration for `voices.list`, `voices.create`, `voices.delete`, `voices.preview`."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from skald_core.jobs.manager import JobManager
from skald_core.rpc.server import RpcServer
from skald_core.schemas import (
    JobRef,
    VoiceDeleteResult,
    VoiceListResult,
    VoiceProfile,
    VoiceSpec,
)
from skald_core.voices.library import DEFAULT_PREVIEW_SEED, VoiceLibrary
from skald_core.workers.manager import WorkerManager


class VoiceCreateParams(BaseModel):
    """Request parameters for `voices.create`."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    model_id: str = Field(min_length=1)
    checkpoint_id: str = Field(min_length=1)
    spec: VoiceSpec
    style_params: dict[str, Any] = Field(default_factory=dict)
    consent: bool | None = Field(default=None, strict=True)

    @field_validator("name")
    @classmethod
    def _validate_name_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Voice name must not be empty or whitespace-only.")
        return value


class VoiceDeleteParams(BaseModel):
    """Request parameters for `voices.delete`."""

    model_config = ConfigDict(extra="forbid")

    voice_id: str = Field(min_length=1)


class VoicePreviewParams(BaseModel):
    """Request parameters for `voices.preview`."""

    model_config = ConfigDict(extra="forbid")

    voice_id: str = Field(min_length=1)
    language: str = Field(min_length=1)
    seed: int = Field(default=DEFAULT_PREVIEW_SEED, ge=0, lt=2**31, strict=True)


def register(
    server: RpcServer,
    job_manager: JobManager,
    worker_manager: WorkerManager | None = None,
    *,
    library: VoiceLibrary | None = None,
) -> VoiceLibrary:
    """Register `voices.*` RPC methods on `server`."""
    voice_lib = VoiceLibrary(worker_manager=worker_manager) if library is None else library

    server.register("voices.list", voice_lib.list_voices, None, VoiceListResult)
    server.register(
        "voices.create",
        lambda p: voice_lib.create_voice(
            name=p.name,
            model_id=p.model_id,
            checkpoint_id=p.checkpoint_id,
            spec=p.spec,
            style_params=p.style_params,
            consent=p.consent,
        ),
        VoiceCreateParams,
        VoiceProfile,
    )
    server.register(
        "voices.delete",
        lambda p: voice_lib.delete_voice(p.voice_id),
        VoiceDeleteParams,
        VoiceDeleteResult,
    )
    server.register(
        "voices.preview",
        lambda p: JobRef(
            job_id=voice_lib.submit_preview(
                job_manager,
                voice_id=p.voice_id,
                language=p.language,
                seed=p.seed,
            )
        ),
        VoicePreviewParams,
        JobRef,
    )
    return voice_lib
