"""Qwen3-TTS adapter: a thin wrapper over the official `qwen-tts` package (SPEC D2)."""

from __future__ import annotations

import gc
import importlib.metadata
import logging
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
    SynthesisItem,
    VoiceInfo,
    WorkerError,
)

logger = logging.getLogger(__name__)

_LANGUAGE_NAMES: dict[str, str] = {
    "en-us": "english",
    "en-gb": "english",
    "es": "spanish",
    "fr": "french",
    "it": "italian",
    "pt-br": "portuguese",
    "de": "german",
    "ja": "japanese",
    "ko": "korean",
    "ru": "russian",
    "zh": "chinese",
}

# Speakers and native languages from the upstream model card.
_PRESET_VOICES: tuple[VoiceInfo, ...] = (
    VoiceInfo(id="aiden", name="Aiden", language="en-us", gender="male"),
    VoiceInfo(id="ryan", name="Ryan", language="en-us", gender="male"),
    VoiceInfo(id="ono_anna", name="Ono Anna", language="ja", gender="female"),
    VoiceInfo(id="sohee", name="Sohee", language="ko", gender="female"),
    VoiceInfo(id="dylan", name="Dylan (Beijing dialect)", language="zh", gender="male"),
    VoiceInfo(id="eric", name="Eric (Sichuan dialect)", language="zh", gender="male"),
    VoiceInfo(id="serena", name="Serena", language="zh", gender="female"),
    VoiceInfo(id="uncle_fu", name="Uncle Fu", language="zh", gender="male"),
    VoiceInfo(id="vivian", name="Vivian", language="zh", gender="female"),
)
_PRESET_IDS: frozenset[str] = frozenset(v.id for v in _PRESET_VOICES)

# Largest batch measured to fit a 15 GB Tesla T4, per model size (docs/models/qwen3.md).
_MAX_BATCH: dict[str, int] = {"0b6": 8, "1b7": 4}
# Peak memory one more chunk adds in float32, at its worst: the speech decoder's 325-frame window,
# which any chunk of 26 s or more fills.
_BATCH_ITEM_MIB = 1100
_BATCH_HEADROOM_MIB = 1024


class Qwen3Params(BaseModel):
    """Parameter schema for Qwen3-TTS."""

    model_config = ConfigDict(extra="forbid")

    instruct: str = Field(
        default="",
        max_length=500,
        description="How to speak, in plain language (1.7B CustomVoice only).",
    )


def _invalid_param(field: str, msg: str) -> WorkerError:
    return WorkerError(
        "unsupported_format",
        "Invalid params",
        details=[{"loc": [field], "msg": msg, "type": "value_error"}],
        code=INVALID_PARAMS,
    )


def _qwen_language(language: str) -> str:
    name = _LANGUAGE_NAMES.get(language.strip().lower())
    if name is None:
        raise _invalid_param(
            "language",
            f"Unsupported language {language!r}; supported: {sorted(_LANGUAGE_NAMES)}",
        )
    return name


def _preset_id(voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec) -> str:
    assert isinstance(voice, PresetVoiceSpec)
    if voice.id not in _PRESET_IDS:
        raise WorkerError(
            "unsupported_format",
            f"Unknown Qwen3-TTS preset voice: {voice.id!r}",
            details={"voice_id": voice.id},
        )
    return voice.id


def _read_reference(
    voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec,
) -> tuple[tuple[np.ndarray[Any, Any], int], str | None]:
    """Return the reference clip as (mono samples, rate), and its transcript if there is one."""
    assert isinstance(voice, CloneVoiceSpec)
    # Decoded here because qwen-tts would also accept a URL or base64 string.
    try:
        samples, sample_rate = sf.read(voice.reference_wav, dtype="float32", always_2d=True)
    except (OSError, sf.LibsndfileError) as exc:
        raise WorkerError(
            "unsupported_format",
            f"Cannot read reference WAV: {voice.reference_wav}",
            details={"reference_wav": voice.reference_wav, "error": str(exc)},
            hint="Provide an existing local WAV file for cloning.",
        ) from exc
    return (samples.mean(axis=1), sample_rate), (voice.reference_text or "").strip() or None


def _checkpoint_capabilities(model_type: str, model_size: str) -> tuple[Capability, ...]:
    if model_type == "custom_voice":
        # qwen-tts silently ignores `instruct` on the 0.6B checkpoint.
        return ("presets",) if model_size == "0b6" else ("presets", "style")
    if model_type == "base":
        return ("clone",)
    if model_type == "voice_design":
        return ("design",)
    raise WorkerError("unsupported_format", f"Unknown Qwen3-TTS model type {model_type!r}.")


def _resolve_dtype(dtype: str, device: str) -> str:
    if dtype != "auto":
        return dtype
    if device.startswith("cuda"):
        import torch

        # Compute capability >= 8.0 has native bfloat16 (SPEC B7); torch's own
        # is_bf16_supported() also counts slow emulation on older GPUs.
        if torch.cuda.get_device_properties(device).major >= 8:
            return "bfloat16"
    # Not float16: it crashes on Turing GPUs (https://github.com/QwenLM/Qwen3-TTS/issues/43).
    return "float32"


def _fitting_batch(model_type: str, model_size: str, device: str, dtype: str) -> int:
    """Return how many maximum-length chunks fit in the GPU memory left after loading."""
    if model_type == "voice_design" or not device.startswith("cuda"):
        return 1
    import torch

    try:
        torch.cuda.empty_cache()
        free_mib = torch.cuda.mem_get_info(device)[0] / (1024 * 1024)
    except RuntimeError as exc:
        logger.warning("Could not read the free memory of %s; not batching: %s", device, exc)
        return 1
    item_mib = _BATCH_ITEM_MIB if dtype == "float32" else _BATCH_ITEM_MIB / 2
    fitting = int((free_mib - _BATCH_HEADROOM_MIB) // item_mib)
    return max(1, min(fitting, _MAX_BATCH[model_size]))


class Qwen3Adapter(Adapter):
    """Adapter for the Qwen3-TTS CustomVoice, Base and VoiceDesign checkpoints."""

    name: ClassVar[str] = "qwen3"
    version: ClassVar[str] = "0.1.0"
    capabilities: ClassVar[tuple[Capability, ...]] = ("presets", "clone", "design", "style")
    max_chars: ClassVar[int] = 400
    languages: ClassVar[tuple[str, ...]] = tuple(_LANGUAGE_NAMES)
    # The pack is CUDA-only, so CPU determinism is not a supported guarantee.
    deterministic_cpu: ClassVar[bool] = False
    params_model: ClassVar[type[BaseModel]] = Qwen3Params
    clone_reference: ClassVar[CloneReferenceSpec | None] = CloneReferenceSpec(sample_rate=24000)
    max_batch: ClassVar[int] = max(_MAX_BATCH.values())

    def __init__(self) -> None:
        self._model: Any = None
        self._capabilities: tuple[Capability, ...] = ()

    def torch_version(self) -> str | None:
        try:
            return importlib.metadata.version("torch")
        except importlib.metadata.PackageNotFoundError:
            return None

    def device_options(self) -> list[str]:
        import torch

        return ["cpu", *(f"cuda:{i}" for i in range(torch.cuda.device_count()))]

    def check_dependencies(self) -> None:
        import qwen_tts  # noqa: F401

    def load(
        self,
        checkpoint_id: str,
        files_dir: Path,
        device: str,
        dtype: str,
        threads: int | None,
    ) -> LoadResult:
        import torch
        from qwen_tts import Qwen3TTSModel

        if not (files_dir / "config.json").is_file():
            raise WorkerError(
                "unsupported_format",
                f"No Qwen3-TTS checkpoint found in {files_dir}.",
                details={"checkpoint_id": checkpoint_id, "files_dir": str(files_dir)},
            )
        if threads is not None:
            torch.set_num_threads(threads)
        if device.startswith("cuda"):
            # A failed measurement must not fail the load.
            try:
                torch.empty(0, device=device)  # memory stats need an initialized device
                torch.cuda.reset_peak_memory_stats(device)
            except RuntimeError as exc:
                logger.warning("Could not reset CUDA peak memory stats for %s: %s", device, exc)

        resolved_dtype = _resolve_dtype(dtype, device)
        model = Qwen3TTSModel.from_pretrained(
            str(files_dir),
            device_map=device,
            dtype=getattr(torch, resolved_dtype),
            attn_implementation="sdpa",
            local_files_only=True,
        )
        model_type, model_size = model.model.tts_model_type, model.model.tts_model_size
        capabilities = _checkpoint_capabilities(model_type, model_size)
        self._model = model
        self._capabilities = capabilities
        return LoadResult(
            device=device,
            dtype=resolved_dtype,
            capabilities=capabilities,
            max_batch=_fitting_batch(model_type, model_size, device, resolved_dtype),
        )

    def voices(self) -> list[VoiceInfo]:
        return list(_PRESET_VOICES) if "presets" in self._capabilities else []

    def synthesize(
        self,
        *,
        text: str,
        language: str,
        voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec,
        params: BaseModel,
        seed: int,
    ) -> AudioResult:
        return self.synthesize_batch([SynthesisItem(text, language, voice, params, seed)])[0]

    def synthesize_batch(self, items: list[SynthesisItem]) -> list[AudioResult]:
        kwargs: dict[str, list[Any]] = {
            "text": [item.text for item in items],
            "language": [_qwen_language(item.language) for item in items],
        }
        # qwen-tts has one random stream per call, so the first chunk's seed covers the batch.
        seed = items[0].seed
        instructs = [self._instruct(item.params) for item in items]
        if "presets" in self._capabilities:
            return self._generate(
                self._model.generate_custom_voice,
                seed,
                speaker=[_preset_id(item.voice) for item in items],
                instruct=instructs,
                **kwargs,
            )
        references = [_read_reference(item.voice) for item in items]
        ref_texts = [text for _, text in references]
        return self._generate(
            self._model.generate_voice_clone,
            seed,
            ref_audio=[audio for audio, _ in references],
            ref_text=ref_texts,
            x_vector_only_mode=[text is None for text in ref_texts],
            **kwargs,
        )

    def _instruct(self, params: BaseModel) -> str | None:
        assert isinstance(params, Qwen3Params)
        instruct = params.instruct.strip() or None
        if instruct is not None and "style" not in self._capabilities:
            raise _invalid_param("instruct", "This checkpoint does not support 'instruct'.")
        return instruct

    def design_sample(
        self,
        *,
        description: str,
        sample_text: str,
        language: str,
        seed: int,
    ) -> AudioResult:
        return self._generate(
            self._model.generate_voice_design,
            seed,
            text=sample_text,
            language=_qwen_language(language),
            instruct=description,
        )[0]

    def _generate(self, method: Any, seed: int, **kwargs: Any) -> list[AudioResult]:
        import torch

        torch.manual_seed(seed % 2**63)
        waves, sample_rate = method(**kwargs)
        return [
            AudioResult(samples=np.asarray(wave, dtype=np.float32), sample_rate=int(sample_rate))
            for wave in waves
        ]

    def unload(self) -> None:
        import torch

        self._model = None
        self._capabilities = ()
        gc.collect()
        torch.cuda.empty_cache()
