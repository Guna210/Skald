"""Worker JSON-RPC 2.0 stdio server, stdout protection, and adapter base contract."""

from __future__ import annotations

import json
import logging
import os
import platform
import secrets
import sys
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Annotated, Any, ClassVar, Literal

import numpy as np
import numpy.typing as npt
import soundfile as sf
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from skald_worker import __version__

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
APP_ERROR = -32000

DEFAULT_CLONE_MIN_SECONDS = 5.0
DEFAULT_CLONE_MAX_SECONDS = 30.0

logger = logging.getLogger(__name__)

# Subset of core ErrorKind values (SPEC B8) valid for worker application errors.
WorkerErrorKind = Literal[
    "internal",
    "out_of_memory",
    "adapter_unavailable",
    "unsupported_format",
]

Capability = Literal["presets", "blend", "clone", "design", "speed", "style"]
DTypeOption = Literal["auto", "float32", "float16", "bfloat16"]

JsonId = str | int | float | None
HandlerFn = Callable[..., Any]


class WorkerError(Exception):
    """Application-level error mapped to JSON-RPC error code -32000 (or specified RPC code)."""

    def __init__(
        self,
        kind: WorkerErrorKind,
        message: str,
        details: Any = None,
        hint: str | None = None,
        *,
        code: int = APP_ERROR,
    ) -> None:
        super().__init__(message)
        self.kind: WorkerErrorKind = kind
        self.message = message
        self.details = details
        self.hint = hint
        self.code = code

    def to_error_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "data": {
                "kind": self.kind,
                "details": self.details,
                "hint": self.hint,
            },
        }


class PresetVoiceSpec(BaseModel):
    """Preset voice specification."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["preset"] = "preset"
    id: str = Field(min_length=1)
    style: dict[str, Any] | None = None


class BlendPart(BaseModel):
    """Single preset component and weight in a blended voice."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    weight: float = Field(ge=0.0)


class BlendVoiceSpec(BaseModel):
    """Blended preset voice specification."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["blend"] = "blend"
    parts: list[BlendPart] = Field(min_length=1)
    style: dict[str, Any] | None = None

    @field_validator("parts")
    @classmethod
    def _validate_positive_total_weight(cls, parts: list[BlendPart]) -> list[BlendPart]:
        if sum(part.weight for part in parts) <= 0.0:
            raise ValueError("Blend parts must have positive total weight.")
        return parts


class CloneVoiceSpec(BaseModel):
    """Cloned voice specification referencing a local WAV clip."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["clone"] = "clone"
    reference_wav: str = Field(min_length=1)
    reference_text: str | None = None
    style: dict[str, Any] | None = None


VoiceSpec = Annotated[
    PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec,
    Field(discriminator="kind"),
]


class VoiceInfo(BaseModel):
    """Preset voice entry returned by `worker.voices`."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    language: str
    gender: str | None = None


class CloneReferenceSpec(BaseModel):
    """Clone reference audio requirements declared by clone-capable adapters."""

    model_config = ConfigDict(extra="forbid")

    sample_rate: int = Field(gt=0)
    min_seconds: float = Field(default=DEFAULT_CLONE_MIN_SECONDS, gt=0.0, allow_inf_nan=False)
    max_seconds: float = Field(default=DEFAULT_CLONE_MAX_SECONDS, gt=0.0, allow_inf_nan=False)

    @model_validator(mode="after")
    def _validate_bounds(self) -> CloneReferenceSpec:
        if self.min_seconds > self.max_seconds:
            raise ValueError("min_seconds must be <= max_seconds.")
        return self


class HelloResult(BaseModel):
    """Response payload for `worker.hello`."""

    model_config = ConfigDict(extra="forbid")

    adapter: str
    adapter_version: str
    worker_version: str
    python: str
    torch: str | None = None
    device_options: list[str]
    capabilities: list[Capability]
    max_chars: int
    max_batch: int = Field(default=1, ge=1)
    languages: list[str]
    deterministic_cpu: bool
    params_schema: dict[str, Any]
    clone_reference: CloneReferenceSpec | None = None


class LoadParams(BaseModel):
    """Request parameters for `worker.load`."""

    model_config = ConfigDict(extra="forbid")

    checkpoint_id: str = Field(min_length=1)
    files_dir: str = Field(min_length=1)
    device: str = Field(min_length=1)
    dtype: DTypeOption = "auto"
    threads: int | None = Field(default=None, ge=1)


class LoadResponse(BaseModel):
    """Response payload for `worker.load`."""

    model_config = ConfigDict(extra="forbid")

    ok: bool = True
    checkpoint_id: str
    device: str
    dtype: str
    load_time_s: float
    peak_vram_mb: float | None = None
    capabilities: list[Capability]
    max_batch: int = Field(default=1, ge=1)


class VoicesResponse(BaseModel):
    """Response payload for `worker.voices`."""

    model_config = ConfigDict(extra="forbid")

    voices: list[VoiceInfo]


class SynthesizeParams(BaseModel):
    """Request parameters for `worker.synthesize`."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    language: str = Field(min_length=1)
    voice: VoiceSpec
    params: dict[str, Any] = Field(default_factory=dict)
    seed: int = Field(ge=0)
    out_path: str = Field(min_length=1)

    @field_validator("text")
    @classmethod
    def _validate_text_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("text must not be empty or whitespace-only.")
        return value


class SynthesizeBatchParams(BaseModel):
    """Request parameters for `worker.synthesize_batch`."""

    model_config = ConfigDict(extra="forbid")

    items: list[SynthesizeParams] = Field(min_length=1)


class DesignSampleParams(BaseModel):
    """Request parameters for `worker.design_sample`."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1)
    sample_text: str = Field(min_length=1)
    language: str = Field(min_length=1)
    seed: int = Field(ge=0)
    out_path: str = Field(min_length=1)

    @field_validator("description", "sample_text")
    @classmethod
    def _validate_non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field must not be empty or whitespace-only.")
        return value


class AudioMetricsResponse(BaseModel):
    """Response payload for `worker.synthesize` and `worker.design_sample`."""

    model_config = ConfigDict(extra="forbid")

    sample_rate: int
    duration_s: float
    rtf: float
    peak_vram_mb: float | None = None


class SynthesizeBatchResponse(BaseModel):
    """Response payload for `worker.synthesize_batch`, in the order of the request's items."""

    model_config = ConfigDict(extra="forbid")

    results: list[AudioMetricsResponse]


class EmptyParamsModel(BaseModel):
    """Default empty parameter schema for adapters without custom parameters."""

    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class LoadResult:
    """In-memory result returned by `Adapter.load`."""

    device: str
    dtype: str
    peak_vram_mb: float | None = None
    # Capabilities of this checkpoint; None = every capability the adapter declares.
    capabilities: tuple[Capability, ...] | None = None
    # Largest `synthesize_batch` this checkpoint may run on this device.
    max_batch: int = 1


@dataclass(frozen=True)
class SynthesisItem:
    """One validated chunk passed to the adapter synthesis methods."""

    text: str
    language: str
    voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec
    params: BaseModel
    seed: int


@dataclass(frozen=True)
class AudioResult:
    """In-memory mono audio samples returned by adapter synthesis methods."""

    samples: npt.NDArray[np.float32]
    sample_rate: int
    peak_vram_mb: float | None = None


class Adapter(ABC):
    """Base class implemented by every Skald TTS worker adapter."""

    name: ClassVar[str]
    version: ClassVar[str]
    capabilities: ClassVar[tuple[Capability, ...]]
    max_chars: ClassVar[int]
    languages: ClassVar[tuple[str, ...]]
    deterministic_cpu: ClassVar[bool]
    params_model: ClassVar[type[BaseModel]] = EmptyParamsModel
    clone_reference: ClassVar[CloneReferenceSpec | None] = None
    # Largest batch any checkpoint reaches; `LoadResult.max_batch` is the one to use.
    max_batch: ClassVar[int] = 1

    def torch_version(self) -> str | None:
        return None

    def device_options(self) -> list[str]:
        return ["cpu"]

    def check_dependencies(self) -> None:
        """Raise an exception if runtime dependencies for this adapter are missing."""

    @abstractmethod
    def load(
        self,
        checkpoint_id: str,
        files_dir: Path,
        device: str,
        dtype: str,
        threads: int | None,
    ) -> LoadResult:
        """Load the requested checkpoint into memory."""

    @abstractmethod
    def voices(self) -> list[VoiceInfo]:
        """Return preset voices for the loaded checkpoint."""

    @abstractmethod
    def synthesize(
        self,
        *,
        text: str,
        language: str,
        voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec,
        params: BaseModel,
        seed: int,
    ) -> AudioResult:
        """Synthesize a single chunk into mono float32 samples at native rate."""

    def synthesize_batch(self, items: list[SynthesisItem]) -> list[AudioResult]:
        """Synthesize `items` in order; adapters that can run them together override this."""
        return [
            self.synthesize(
                text=item.text,
                language=item.language,
                voice=item.voice,
                params=item.params,
                seed=item.seed,
            )
            for item in items
        ]

    def design_sample(
        self,
        *,
        description: str,
        sample_text: str,
        language: str,
        seed: int,
    ) -> AudioResult:
        """Design a voice sample from a text description (design-capable adapters only)."""
        raise NotImplementedError(f"Adapter {self.name!r} does not support design_sample.")

    @abstractmethod
    def unload(self) -> None:
        """Release model resources from memory."""


def write_wav_atomic(out_path: Path, samples: npt.NDArray[np.float32], sample_rate: int) -> float:
    """Write mono PCM_16 WAV to a temp file in `out_path.parent` and atomically os.replace."""
    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim != 1 or arr.size == 0:
        raise WorkerError("internal", "Adapter produced invalid or empty mono audio array.")
    if not bool(np.all(np.isfinite(arr))):
        raise WorkerError("internal", "Adapter produced non-finite audio samples.")
    if sample_rate <= 0:
        raise WorkerError("internal", f"Invalid sample rate: {sample_rate}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.parent / f".{out_path.stem}.{secrets.token_hex(4)}.tmp.wav"
    try:
        sf.write(str(tmp_path), arr, sample_rate, subtype="PCM_16", format="WAV")
        os.replace(tmp_path, out_path)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return float(arr.shape[0]) / float(sample_rate)


def _error_response(
    req_id: JsonId,
    code: int,
    message: str,
    *,
    details: Any = None,
) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {
            "code": code,
            "message": message,
            "data": {
                "kind": "internal",
                "details": details,
                "hint": None,
            },
        },
    }


def _invalid_params(field: str, msg: str) -> WorkerError:
    return WorkerError(
        "internal",
        "Invalid params",
        details=[{"loc": [field], "msg": msg, "type": "value_error"}],
        code=INVALID_PARAMS,
    )


def _is_valid_id(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (str, int, float, type(None)))


def _serialize_json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _is_oom_exception(exc: BaseException) -> bool:
    """Return True if exc matches a torch/CUDA OOM exception without importing torch."""
    if any(
        cls.__name__ in {"OutOfMemoryError", "CudaOutOfMemoryError"} for cls in type(exc).__mro__
    ):
        return True
    return isinstance(exc, RuntimeError) and "cuda out of memory" in str(exc).lower()


def _query_peak_vram_mb(device: str | None) -> float | None:
    """Return torch.cuda.max_memory_allocated in MiB when torch is already loaded for CUDA."""
    if device is None or not device.startswith("cuda"):
        return None
    torch_mod = sys.modules.get("torch")
    if torch_mod is None:
        return None
    cuda = getattr(torch_mod, "cuda", None)
    if cuda is None or not cuda.is_available():
        return None
    try:
        return float(cuda.max_memory_allocated(device)) / (1024.0 * 1024.0)
    except RuntimeError as exc:
        logger.warning("Could not query CUDA peak VRAM for %s: %s", device, exc)
        return None


class WorkerRpcServer:
    """Newline-delimited JSON-RPC 2.0 stdio server for worker processes."""

    def __init__(
        self,
        adapter: Adapter,
        stdin: IO[bytes],
        stdout: IO[bytes],
    ) -> None:
        self._adapter = adapter
        self._stdin = stdin
        self._stdout = stdout
        self._shutdown = False
        self._loaded = False
        self._loaded_device: str | None = None
        self._checkpoint_capabilities: tuple[Capability, ...] = adapter.capabilities
        self._max_batch = 1
        self._methods: dict[
            str,
            tuple[HandlerFn, type[BaseModel] | None, type[BaseModel] | None],
        ] = {
            "worker.hello": (self._handle_hello, None, HelloResult),
            "worker.load": (self._handle_load, LoadParams, LoadResponse),
            "worker.voices": (self._handle_voices, None, VoicesResponse),
            "worker.synthesize": (self._handle_synthesize, SynthesizeParams, AudioMetricsResponse),
            "worker.synthesize_batch": (
                self._handle_synthesize_batch,
                SynthesizeBatchParams,
                SynthesizeBatchResponse,
            ),
            "worker.unload": (self._handle_unload, None, None),
            "worker.shutdown": (self._handle_shutdown, None, None),
        }
        if "design" in adapter.capabilities:
            self._methods["worker.design_sample"] = (
                self._handle_design_sample,
                DesignSampleParams,
                AudioMetricsResponse,
            )

    def _require_loaded(self) -> None:
        if not self._loaded:
            raise WorkerError(
                "adapter_unavailable",
                "No checkpoint is loaded; call worker.load first.",
                hint="Load a checkpoint before calling this method.",
            )

    def _require_capability(self, capability: Capability, action: str) -> None:
        if capability not in self._checkpoint_capabilities:
            raise WorkerError(
                "unsupported_format",
                f"The loaded {self._adapter.name!r} checkpoint does not support {action}.",
                details={
                    "capability": capability,
                    "checkpoint_capabilities": list(self._checkpoint_capabilities),
                },
            )

    def _check_max_chars(self, text: str, field: str) -> None:
        if len(text) > self._adapter.max_chars:
            raise _invalid_params(
                field,
                f"{field} length ({len(text)}) exceeds max_chars ({self._adapter.max_chars}).",
            )

    def _finish_audio(
        self, out_paths: list[str], audios: list[AudioResult], t0: float
    ) -> list[AudioMetricsResponse]:
        durations = [
            write_wav_atomic(Path(out_path), audio.samples, audio.sample_rate)
            for out_path, audio in zip(out_paths, audios, strict=True)
        ]
        # A batch shares one wall time, so every item reports the batch's real-time factor.
        rtf = (time.perf_counter() - t0) / sum(durations)
        device_peak_mb = _query_peak_vram_mb(self._loaded_device)
        return [
            AudioMetricsResponse(
                sample_rate=audio.sample_rate,
                duration_s=duration_s,
                rtf=rtf,
                peak_vram_mb=device_peak_mb if audio.peak_vram_mb is None else audio.peak_vram_mb,
            )
            for audio, duration_s in zip(audios, durations, strict=True)
        ]

    def _handle_hello(self) -> HelloResult:
        return HelloResult(
            adapter=self._adapter.name,
            adapter_version=self._adapter.version,
            worker_version=__version__,
            python=platform.python_version(),
            torch=self._adapter.torch_version(),
            device_options=list(self._adapter.device_options()),
            capabilities=list(self._adapter.capabilities),
            max_chars=self._adapter.max_chars,
            max_batch=self._adapter.max_batch,
            languages=list(self._adapter.languages),
            deterministic_cpu=self._adapter.deterministic_cpu,
            params_schema=self._adapter.params_model.model_json_schema(),
            clone_reference=self._adapter.clone_reference,
        )

    def _handle_load(self, params: LoadParams) -> LoadResponse:
        available_devices = self._adapter.device_options()
        if params.device not in available_devices:
            raise WorkerError(
                "adapter_unavailable",
                f"Device {params.device!r} is not available; options: {available_devices}",
                details={"device": params.device, "device_options": available_devices},
                hint="Choose one of the devices reported by worker.hello.",
            )

        if self._loaded:
            self._adapter.unload()
            self._loaded = False
            self._loaded_device = None

        t0 = time.perf_counter()
        result = self._adapter.load(
            checkpoint_id=params.checkpoint_id,
            files_dir=Path(params.files_dir),
            device=params.device,
            dtype=params.dtype,
            threads=params.threads,
        )
        load_time_s = time.perf_counter() - t0
        self._loaded = True
        self._loaded_device = result.device
        self._checkpoint_capabilities = (
            self._adapter.capabilities if result.capabilities is None else result.capabilities
        )
        self._max_batch = result.max_batch
        peak_vram_mb = (
            result.peak_vram_mb
            if result.peak_vram_mb is not None
            else _query_peak_vram_mb(result.device)
        )
        return LoadResponse(
            ok=True,
            checkpoint_id=params.checkpoint_id,
            device=result.device,
            dtype=result.dtype,
            load_time_s=load_time_s,
            peak_vram_mb=peak_vram_mb,
            capabilities=list(self._checkpoint_capabilities),
            max_batch=self._max_batch,
        )

    def _handle_voices(self) -> VoicesResponse:
        self._require_loaded()
        return VoicesResponse(voices=self._adapter.voices())

    def _validate_item(self, params: SynthesizeParams) -> SynthesisItem:
        self._check_max_chars(params.text, "text")

        merged_params: dict[str, Any] = {}
        if params.voice.style is not None:
            merged_params.update(params.voice.style)
        merged_params.update(params.params)

        try:
            validated_adapter_params = self._adapter.params_model.model_validate(merged_params)
        except ValidationError as exc:
            raise WorkerError(
                "internal",
                "Invalid params",
                details=json.loads(exc.json(include_url=False)),
                code=INVALID_PARAMS,
            ) from exc

        required_cap_by_kind: dict[str, Capability] = {
            "preset": "presets",
            "blend": "blend",
            "clone": "clone",
        }
        self._require_capability(
            required_cap_by_kind[params.voice.kind], f"{params.voice.kind!r} voices"
        )

        return SynthesisItem(
            text=params.text,
            language=params.language,
            voice=params.voice,
            params=validated_adapter_params,
            seed=params.seed,
        )

    def _handle_synthesize(self, params: SynthesizeParams) -> AudioMetricsResponse:
        return self._handle_synthesize_batch(SynthesizeBatchParams(items=[params])).results[0]

    def _handle_synthesize_batch(self, params: SynthesizeBatchParams) -> SynthesizeBatchResponse:
        self._require_loaded()
        if len(params.items) > self._max_batch:
            raise _invalid_params(
                "items", f"{len(params.items)} items exceed max_batch ({self._max_batch})."
            )
        items = [self._validate_item(item) for item in params.items]
        t0 = time.perf_counter()
        audios = self._adapter.synthesize_batch(items)
        return SynthesizeBatchResponse(
            results=self._finish_audio([item.out_path for item in params.items], audios, t0)
        )

    def _handle_design_sample(self, params: DesignSampleParams) -> AudioMetricsResponse:
        self._require_loaded()
        self._check_max_chars(params.sample_text, "sample_text")
        self._require_capability("design", "voice design")

        t0 = time.perf_counter()
        audio = self._adapter.design_sample(
            description=params.description,
            sample_text=params.sample_text,
            language=params.language,
            seed=params.seed,
        )
        return self._finish_audio([params.out_path], [audio], t0)[0]

    def _handle_unload(self) -> dict[str, bool]:
        if self._loaded:
            self._adapter.unload()
            self._loaded = False
            self._loaded_device = None
        return {"ok": True}

    def _handle_shutdown(self) -> dict[str, bool]:
        self._handle_unload()
        self._shutdown = True
        return {"ok": True}

    def _write_bytes(self, data: bytes) -> None:
        self._stdout.write(data + b"\n")
        self._stdout.flush()

    def _write_message(self, payload: dict[str, Any]) -> None:
        try:
            encoded = _serialize_json_bytes(payload)
        except (TypeError, ValueError) as exc:
            logger.exception("Failed to serialize JSON-RPC payload")
            if "id" not in payload:
                raise
            safe_id = payload["id"] if _is_valid_id(payload["id"]) else None
            safe_details = str(exc).encode("utf-8", "replace").decode("utf-8")
            encoded = _serialize_json_bytes(
                _error_response(safe_id, INTERNAL_ERROR, "Internal error", details=safe_details)
            )
        self._write_bytes(encoded)

    def handle_line(self, raw_line: str) -> dict[str, Any] | None:
        """Parse and dispatch a single JSON-RPC 2.0 line, returning a response or None."""
        if not raw_line.strip():
            return None

        try:
            msg = json.loads(raw_line)
        except (json.JSONDecodeError, RecursionError):
            return _error_response(None, PARSE_ERROR, "Parse error")

        if not isinstance(msg, dict):
            return _error_response(None, INVALID_REQUEST, "Invalid Request")

        has_id = "id" in msg
        raw_id = msg.get("id")
        if has_id and not _is_valid_id(raw_id):
            return _error_response(None, INVALID_REQUEST, "Invalid Request")

        req_id: JsonId = raw_id if has_id else None

        if msg.get("jsonrpc") != "2.0":
            return _error_response(req_id, INVALID_REQUEST, "Invalid Request")

        method = msg.get("method")
        if not isinstance(method, str) or not method:
            return _error_response(req_id, INVALID_REQUEST, "Invalid Request")

        entry = self._methods.get(method)
        if entry is None:
            if not has_id:
                logger.warning("Ignoring notification for unknown method %r", method)
                return None
            return _error_response(req_id, METHOD_NOT_FOUND, f"Method not found: {method}")

        handler, params_model, result_model = entry
        raw_params = msg.get("params")
        validated_params: BaseModel | None = None

        if params_model is not None:
            candidate = {} if raw_params is None else raw_params
            try:
                validated_params = params_model.model_validate(candidate)
            except ValidationError as exc:
                if not has_id:
                    logger.warning("Ignoring notification %r with invalid params", method)
                    return None
                details = json.loads(exc.json(include_url=False))
                return _error_response(req_id, INVALID_PARAMS, "Invalid params", details=details)
        elif raw_params not in (None, {}):
            if not has_id:
                logger.warning("Ignoring notification %r with unexpected params", method)
                return None
            return _error_response(
                req_id,
                INVALID_PARAMS,
                "Invalid params",
                details=[{"msg": "Method takes no parameters"}],
            )

        try:
            result = handler(validated_params) if params_model is not None else handler()
        except WorkerError as exc:
            logger.warning("Worker error in %s (%s): %s", method, exc.kind, exc.message)
            if not has_id:
                return None
            return {"jsonrpc": "2.0", "id": req_id, "error": exc.to_error_dict()}
        except Exception as exc:
            if _is_oom_exception(exc):
                logger.warning("Out-of-memory error in worker method %s: %s", method, exc)
                if not has_id:
                    return None
                oom_err = WorkerError(
                    "out_of_memory",
                    str(exc) or "Out of memory.",
                    hint="Try a smaller checkpoint or run on CPU.",
                )
                return {"jsonrpc": "2.0", "id": req_id, "error": oom_err.to_error_dict()}
            logger.exception("Unhandled error in worker method %s", method)
            if not has_id:
                return None
            return _error_response(req_id, INTERNAL_ERROR, "Internal error", details=str(exc))

        if not has_id:
            return None

        try:
            if result_model is not None:
                if isinstance(result, result_model):
                    serialized: Any = result.model_dump(mode="json")
                else:
                    serialized = result_model.model_validate(result).model_dump(mode="json")
            elif isinstance(result, BaseModel):
                serialized = result.model_dump(mode="json")
            else:
                serialized = result
        except ValidationError as exc:
            logger.exception("Result validation failed for %s", method)
            return _error_response(req_id, INTERNAL_ERROR, "Internal error", details=str(exc))

        return {"jsonrpc": "2.0", "id": req_id, "result": serialized}

    def _read_line(self) -> str | None:
        raw = self._stdin.readline()
        if raw == b"":
            return None
        return raw.decode("utf-8")

    def serve(self) -> None:
        """Read JSON-RPC requests from stdin until EOF or `worker.shutdown`."""
        try:
            while not self._shutdown:
                try:
                    line = self._read_line()
                except UnicodeDecodeError:
                    self._write_message(_error_response(None, PARSE_ERROR, "Parse error"))
                    continue
                if line is None:
                    break
                response = self.handle_line(line)
                if response is not None:
                    self._write_message(response)
        finally:
            if self._loaded:
                try:
                    self._adapter.unload()
                except Exception:
                    logger.exception("Error unloading adapter during worker exit")
                self._loaded = False


def protect_stdin() -> int:
    """Duplicate fd 0 to a private non-inheritable fd and redirect fd 0 to devnull."""
    rpc_in_fd = os.dup(0)
    os.set_inheritable(rpc_in_fd, False)
    devnull_fd = os.open(os.devnull, os.O_RDONLY)
    try:
        os.dup2(devnull_fd, 0)
    finally:
        os.close(devnull_fd)
    return rpc_in_fd


def protect_stdout() -> int:
    """Duplicate fd 1 to a private non-inheritable fd and redirect fd 1 and sys.stdout to stderr."""
    rpc_fd = os.dup(1)
    os.set_inheritable(rpc_fd, False)
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    return rpc_fd
