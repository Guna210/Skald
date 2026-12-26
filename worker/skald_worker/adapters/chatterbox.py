"""Chatterbox adapter wrapping the vendored resemble-ai/chatterbox source.

License: MIT, with parts under Apache-2.0 (see ``_vendor/chatterbox/SOURCE.md``).

Supports three checkpoints:
- ``multilingual-v3``: 21 languages (``ja`` omitted per D10; ``zh`` omitted until
  ``spacy_pkuseg`` segmenter weights are pinned in the catalog).
- ``turbo``: English-only GPU checkpoint with paralinguistic tags such as ``[laugh]``.
- ``nano``: English-only compact CPU checkpoint.

Per SPEC D15, Resemble AI's PerTh implicit audio watermark is never disabled or stripped.
"""

from __future__ import annotations

import gc
import importlib.metadata
import importlib.util
import json
import logging
import os
import random
import re
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import soundfile as sf
from pydantic import BaseModel, ConfigDict, Field

from skald_worker.protocol import (
    INVALID_PARAMS,
    Adapter,
    AudioResult,
    BlendVoiceSpec,
    Capability,
    CloneReferenceSpec,
    CloneVoiceSpec,
    LoadResult,
    PresetVoiceSpec,
    VoiceInfo,
    WorkerError,
)

logger = logging.getLogger(__name__)

_ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets" / "chatterbox"
_PROVENANCE_FILE = _ASSETS_DIR / "PROVENANCE.json"

_SUPPORTED_CHECKPOINTS: frozenset[str] = frozenset({"multilingual-v3", "turbo", "nano"})
_ENGLISH_ONLY_CHECKPOINTS: frozenset[str] = frozenset({"turbo", "nano"})

_DEFAULT_EXAGGERATION = 0.5
_DEFAULT_CFG_WEIGHT = 0.5

_CLONE_SAMPLE_RATE = 24000
_CLONE_MIN_SECONDS = 5.5
_CLONE_MAX_SECONDS = 30.0

_FORBIDDEN_PACKAGES: frozenset[str] = frozenset({"pykakasi"})
_FORBIDDEN_MODULES: tuple[str, ...] = ("pykakasi",)
_REQUIRED_MODULES: tuple[str, ...] = (
    "torch",
    "torchaudio",
    "safetensors",
    "transformers",
    "diffusers",
    "librosa",
    "s3tokenizer",
    "perth",
    "conformer",
    "omegaconf",
    "pyloudnorm",
)
_PEP503_RE = re.compile(r"[-_.]+")

# 21 Chatterbox multilingual languages (upstream 23 minus `ja` per Q5a/D10 and `zh` per R1-1).
_LANGUAGE_MAP: dict[str, str] = {
    "ar": "ar",
    "da": "da",
    "de": "de",
    "el": "el",
    "en": "en",
    "en-us": "en",
    "en-gb": "en",
    "es": "es",
    "fi": "fi",
    "fr": "fr",
    "he": "he",
    "hi": "hi",
    "it": "it",
    "ko": "ko",
    "ms": "ms",
    "nl": "nl",
    "no": "no",
    "pl": "pl",
    "pt": "pt",
    "pt-br": "pt",
    "ru": "ru",
    "sv": "sv",
    "sw": "sw",
    "tr": "tr",
}


class ChatterboxParams(BaseModel):
    """Parameter schema declared by the Chatterbox adapter."""

    model_config = ConfigDict(extra="forbid")

    exaggeration: float = Field(
        default=_DEFAULT_EXAGGERATION,
        ge=0.0,
        le=2.0,
        allow_inf_nan=False,
        description=(
            "Emotion exaggeration strength (Multilingual V3). "
            "Ignored with a warning on Turbo and Nano when non-default."
        ),
    )
    cfg_weight: float = Field(
        default=_DEFAULT_CFG_WEIGHT,
        ge=0.0,
        le=1.0,
        allow_inf_nan=False,
        description=(
            "Classifier-free guidance weight (Multilingual V3). "
            "Ignored with a warning on Turbo and Nano when non-default."
        ),
    )


def _check_forbidden_packages() -> None:
    found: list[str] = []
    for dist in importlib.metadata.distributions():
        try:
            meta = dist.metadata
            raw_name = meta["Name"] if meta is not None and "Name" in meta else None
        except (UnicodeDecodeError, OSError):
            continue
        if raw_name is None:
            continue
        if _PEP503_RE.sub("-", raw_name).lower() in _FORBIDDEN_PACKAGES:
            found.append(raw_name)

    for mod_name in _FORBIDDEN_MODULES:
        try:
            spec = importlib.util.find_spec(mod_name)
        except ValueError:
            spec = None
        if spec is not None and mod_name not in found:
            found.append(mod_name)

    if found:
        joined = ", ".join(sorted(set(found)))
        raise WorkerError(
            "adapter_unavailable",
            f"Forbidden GPL package(s) installed in Chatterbox pack: {joined}.",
            details={"forbidden": sorted(set(found))},
            hint="Chatterbox omits Japanese (pykakasi, GPL-3.0) per SPEC D10.",
        )


def _map_language_id(language: str, checkpoint_id: str) -> str:
    norm = language.strip().lower().replace("_", "-")
    if norm == "ja" or norm.startswith("ja-"):
        raise WorkerError(
            "internal",
            "Japanese ('ja') is not supported by Skald's Chatterbox adapter because "
            "upstream requires GPL-3.0 pykakasi (SPEC D10).",
            details={"language": language, "checkpoint_id": checkpoint_id},
            code=INVALID_PARAMS,
        )
    if norm == "zh" or norm.startswith("zh-"):
        raise WorkerError(
            "internal",
            "Chinese ('zh') is temporarily disabled in Skald's Chatterbox adapter until "
            "the spacy_pkuseg segmenter model is pinned in the catalog.",
            details={"language": language, "checkpoint_id": checkpoint_id},
            code=INVALID_PARAMS,
        )
    mapped = _LANGUAGE_MAP.get(norm)
    if mapped is None:
        raise WorkerError(
            "internal",
            f"Unsupported language {language!r} for Chatterbox checkpoint {checkpoint_id!r}.",
            details={"language": language, "checkpoint_id": checkpoint_id},
            code=INVALID_PARAMS,
        )
    if checkpoint_id in _ENGLISH_ONLY_CHECKPOINTS and mapped != "en":
        raise WorkerError(
            "internal",
            f"Chatterbox checkpoint {checkpoint_id!r} supports English only, got {language!r}.",
            details={"language": language, "checkpoint_id": checkpoint_id},
            code=INVALID_PARAMS,
        )
    return mapped


def _load_starter_voices(checkpoint_id: str) -> tuple[list[VoiceInfo], dict[str, Path]]:
    if not _PROVENANCE_FILE.is_file():
        raise WorkerError(
            "adapter_unavailable",
            f"Chatterbox starter voice provenance file missing: {_PROVENANCE_FILE}",
        )
    raw = json.loads(_PROVENANCE_FILE.read_text(encoding="utf-8"))
    english_only = checkpoint_id in _ENGLISH_ONLY_CHECKPOINTS
    infos: list[VoiceInfo] = []
    paths: dict[str, Path] = {}
    for entry in raw.get("voices", []):
        lang = str(entry["language"]).strip().lower()
        if english_only and not lang.startswith("en"):
            continue
        vid = str(entry["id"])
        wav_path = _ASSETS_DIR / str(entry["file"])
        if not wav_path.is_file():
            raise WorkerError(
                "adapter_unavailable",
                f"Chatterbox starter voice clip missing: {wav_path}",
            )
        infos.append(
            VoiceInfo(
                id=vid,
                name=str(entry["name"]),
                language=lang,
                gender=str(entry["gender"]) if entry.get("gender") is not None else None,
            )
        )
        paths[vid] = wav_path
    return infos, paths


def _ensure_cuda_device_initialized(torch_mod: Any, device: str) -> None:
    torch_mod.empty(0, device=device)


def _reset_cuda_peak_memory(torch_mod: Any, device: str) -> None:
    if not device.startswith("cuda") or not torch_mod.cuda.is_available():
        return
    try:
        _ensure_cuda_device_initialized(torch_mod, device)
        torch_mod.cuda.reset_peak_memory_stats(device)
    except RuntimeError as exc:
        logger.warning("Could not reset CUDA peak memory stats for %s: %s", device, exc)


def _cuda_peak_vram_mb(torch_mod: Any, device: str) -> float | None:
    if not device.startswith("cuda") or not torch_mod.cuda.is_available():
        return None
    try:
        return float(torch_mod.cuda.max_memory_allocated(device)) / (1024.0 * 1024.0)
    except RuntimeError as exc:
        logger.warning("Could not query CUDA peak VRAM for %s: %s", device, exc)
        return None


def _validate_ref_audio(wav_path: Path) -> None:
    if not wav_path.is_file():
        raise WorkerError(
            "unsupported_format",
            f"Reference WAV file not found: {wav_path}",
            details={"reference_wav": str(wav_path)},
        )
    try:
        info = sf.info(str(wav_path))
    except Exception as exc:
        raise WorkerError(
            "unsupported_format",
            f"Could not read reference WAV file {wav_path}: {exc}",
            details={"reference_wav": str(wav_path)},
        ) from exc
    if info.samplerate <= 0 or info.frames <= 0:
        raise WorkerError(
            "unsupported_format",
            f"Reference WAV file is empty or invalid: {wav_path}",
            details={"reference_wav": str(wav_path)},
        )
    duration_s = float(info.frames) / float(info.samplerate)
    if duration_s < _CLONE_MIN_SECONDS:
        raise WorkerError(
            "unsupported_format",
            f"Reference clip must be at least {_CLONE_MIN_SECONDS:.1f} s (got {duration_s:.2f} s).",
            details={"reference_wav": str(wav_path), "duration_s": round(duration_s, 3)},
        )
    if duration_s > _CLONE_MAX_SECONDS:
        raise WorkerError(
            "unsupported_format",
            f"Reference clip exceeds {_CLONE_MAX_SECONDS:.0f} s limit (got {duration_s:.2f} s).",
            details={"reference_wav": str(wav_path), "duration_s": round(duration_s, 3)},
        )


def _set_seed(torch_mod: Any, device: str, seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed % (2**32))
    torch_mod.manual_seed(seed)
    if device.startswith("cuda") and torch_mod.cuda.is_available():
        torch_mod.cuda.manual_seed_all(seed)


class ChatterboxAdapter(Adapter):
    """Worker adapter for Chatterbox Multilingual V3, Turbo, and Nano."""

    name: ClassVar[str] = "chatterbox"
    version: ClassVar[str] = "0.1.0"
    capabilities: ClassVar[tuple[Capability, ...]] = ("presets", "clone", "style")
    max_chars: ClassVar[int] = 300
    languages: ClassVar[tuple[str, ...]] = (
        "en-us",
        "en-gb",
        "ar",
        "da",
        "de",
        "el",
        "es",
        "fi",
        "fr",
        "he",
        "hi",
        "it",
        "ko",
        "ms",
        "nl",
        "no",
        "pl",
        "pt-br",
        "pt",
        "ru",
        "sv",
        "sw",
        "tr",
    )
    deterministic_cpu: ClassVar[bool] = True
    params_model: ClassVar[type[BaseModel]] = ChatterboxParams
    clone_reference: ClassVar[CloneReferenceSpec | None] = CloneReferenceSpec(
        sample_rate=_CLONE_SAMPLE_RATE,
        min_seconds=_CLONE_MIN_SECONDS,
        max_seconds=_CLONE_MAX_SECONDS,
    )

    def __init__(self) -> None:
        self._model: Any = None
        self._torch: Any = None
        self._checkpoint_id: str | None = None
        self._device: str | None = None
        self._voice_infos: list[VoiceInfo] = []
        self._voice_paths: dict[str, Path] = {}
        self._cond_cache_key: tuple[str, int, int, float] | None = None

    def torch_version(self) -> str | None:
        try:
            import torch
        except ImportError:
            return None
        return str(torch.__version__)

    def device_options(self) -> list[str]:
        try:
            import torch
        except ImportError:
            return ["cpu"]
        if torch.cuda.is_available():
            return ["cpu"] + [f"cuda:{i}" for i in range(int(torch.cuda.device_count()))]
        return ["cpu"]

    def check_dependencies(self) -> None:
        _check_forbidden_packages()
        missing: list[str] = []
        for mod_name in _REQUIRED_MODULES:
            if importlib.util.find_spec(mod_name) is None:
                missing.append(mod_name)
        if missing:
            raise WorkerError(
                "adapter_unavailable",
                f"Missing Chatterbox runtime dependencies: {', '.join(missing)}.",
                details={"missing": missing},
                hint="Install or repair the chatterbox engine pack.",
            )
        try:
            import skald_worker._vendor.chatterbox.mtl_tts  # noqa: F401
            import skald_worker._vendor.chatterbox.tts_turbo  # noqa: F401
        except ImportError as exc:
            raise WorkerError(
                "adapter_unavailable",
                f"Failed to import vendored Chatterbox source: {exc}",
                details={"error": str(exc)},
            ) from exc
        if not _PROVENANCE_FILE.is_file():
            raise WorkerError(
                "adapter_unavailable",
                f"Chatterbox starter voice assets missing: {_PROVENANCE_FILE}",
            )

    def load(
        self,
        checkpoint_id: str,
        files_dir: Path,
        device: str,
        dtype: str,
        threads: int | None,
    ) -> LoadResult:
        del dtype
        if checkpoint_id not in _SUPPORTED_CHECKPOINTS:
            raise WorkerError(
                "unsupported_format",
                f"Unknown Chatterbox checkpoint: {checkpoint_id!r}.",
                details={
                    "checkpoint_id": checkpoint_id,
                    "supported": sorted(_SUPPORTED_CHECKPOINTS),
                },
            )
        allowed_devices = self.device_options()
        if device not in allowed_devices:
            raise WorkerError(
                "adapter_unavailable",
                f"Device {device!r} is not available for Chatterbox.",
                details={"device": device, "device_options": allowed_devices},
            )

        self.check_dependencies()

        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

        import torch

        if device == "cpu" and threads is not None and threads > 0:
            torch.set_num_threads(threads)
        _reset_cuda_peak_memory(torch, device)

        voice_infos, voice_paths = _load_starter_voices(checkpoint_id)

        if checkpoint_id == "multilingual-v3":
            from skald_worker._vendor.chatterbox.mtl_tts import ChatterboxMultilingualTTS

            model: Any = ChatterboxMultilingualTTS.from_local(
                files_dir, device=device, t3_model="v3"
            )
        else:
            from skald_worker._vendor.chatterbox.tts_turbo import ChatterboxTurboTTS

            model = ChatterboxTurboTTS.from_local(
                files_dir, device=device, nano=(checkpoint_id == "nano")
            )

        self._model = model
        self._torch = torch
        self._checkpoint_id = checkpoint_id
        self._device = device
        self._voice_infos = voice_infos
        self._voice_paths = voice_paths
        self._cond_cache_key = None

        return LoadResult(
            device=device,
            dtype="float32",
            peak_vram_mb=_cuda_peak_vram_mb(torch, device),
        )

    def voices(self) -> list[VoiceInfo]:
        return list(self._voice_infos)

    def _resolve_ref_wav(
        self, voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec, checkpoint_id: str
    ) -> Path:
        if isinstance(voice, PresetVoiceSpec):
            path = self._voice_paths.get(voice.id)
            if path is None:
                raise WorkerError(
                    "unsupported_format",
                    f"Unknown Chatterbox preset voice {voice.id!r} for {checkpoint_id!r}.",
                    details={"voice_id": voice.id, "checkpoint_id": checkpoint_id},
                )
            return path
        if isinstance(voice, CloneVoiceSpec):
            path = Path(voice.reference_wav)
            _validate_ref_audio(path)
            return path
        raise WorkerError(
            "unsupported_format",
            f"Chatterbox adapter does not support {voice.kind!r} voices.",
            details={"voice_kind": voice.kind},
        )

    def synthesize(
        self,
        *,
        text: str,
        language: str,
        voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec,
        params: BaseModel,
        seed: int,
    ) -> AudioResult:
        if self._model is None or self._torch is None or self._checkpoint_id is None:
            raise WorkerError("adapter_unavailable", "Chatterbox model is not loaded.")
        assert isinstance(params, ChatterboxParams)

        checkpoint_id = self._checkpoint_id
        device = self._device or "cpu"
        torch_mod = self._torch

        language_id = _map_language_id(language, checkpoint_id)
        ref_path = self._resolve_ref_wav(voice, checkpoint_id)

        if checkpoint_id in _ENGLISH_ONLY_CHECKPOINTS:
            if (
                params.exaggeration != _DEFAULT_EXAGGERATION
                or params.cfg_weight != _DEFAULT_CFG_WEIGHT
            ):
                logger.warning(
                    "Chatterbox %s ignores non-default style params "
                    "(exaggeration=%s, cfg_weight=%s); passing 0.0.",
                    checkpoint_id,
                    params.exaggeration,
                    params.cfg_weight,
                )
            eff_exaggeration = 0.0
            eff_cfg_weight = 0.0
        else:
            eff_exaggeration = float(params.exaggeration)
            eff_cfg_weight = float(params.cfg_weight)

        st = ref_path.stat()
        cache_key = (str(ref_path.resolve()), st.st_mtime_ns, st.st_size, eff_exaggeration)
        audio_prompt_arg: str | None = None
        if self._cond_cache_key != cache_key:
            audio_prompt_arg = str(ref_path)
            # Upstream generate() overwrites cached conditionals before inference runs.
            self._cond_cache_key = None

        _reset_cuda_peak_memory(torch_mod, device)

        _set_seed(torch_mod, device, seed)

        if checkpoint_id == "multilingual-v3":
            wav = self._model.generate(
                text,
                language_id=language_id,
                audio_prompt_path=audio_prompt_arg,
                exaggeration=eff_exaggeration,
                cfg_weight=eff_cfg_weight,
            )
        else:
            wav = self._model.generate(
                text,
                audio_prompt_path=audio_prompt_arg,
                exaggeration=eff_exaggeration,
                cfg_weight=eff_cfg_weight,
            )

        self._cond_cache_key = cache_key

        if hasattr(wav, "detach"):
            arr = wav.detach().cpu().numpy()
        else:
            arr = np.asarray(wav)
        arr = np.asarray(arr, dtype=np.float32).squeeze()
        if arr.ndim != 1:
            arr = arr.reshape(-1)
        arr = np.ascontiguousarray(arr, dtype=np.float32)

        return AudioResult(
            samples=arr,
            sample_rate=int(self._model.sr),
            peak_vram_mb=_cuda_peak_vram_mb(torch_mod, device),
        )

    def unload(self) -> None:
        torch_mod = self._torch
        device = self._device or ""
        self._model = None
        self._torch = None
        self._checkpoint_id = None
        self._device = None
        self._voice_infos = []
        self._voice_paths = {}
        self._cond_cache_key = None
        gc.collect()
        if torch_mod is not None and device.startswith("cuda") and torch_mod.cuda.is_available():
            torch_mod.cuda.empty_cache()
