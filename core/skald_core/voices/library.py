"""Voice library management: profiles, preset discovery/caching, clone import, and previews."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import shutil
import stat
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import soundfile as sf  # type: ignore[import-untyped]
from pydantic import ValidationError

from skald_core import __version__
from skald_core.audio.ffmpeg import run_ffmpeg
from skald_core.catalog import client as catalog_client
from skald_core.catalog.client import is_safe_id_segment
from skald_core.catalog.validate import load_adapter_versions
from skald_core.jobs.manager import JobContext, JobManager
from skald_core.models.bundled import resolve_bundled_revision_dir
from skald_core.packs.manager import rmtree
from skald_core.project.store import atomic_write_bytes, atomic_write_json, new_id
from skald_core.rpc.server import INVALID_PARAMS, SkaldError
from skald_core.schemas import (
    AnnotatedCatalogCheckpoint,
    AnnotatedCatalogModel,
    AnnotatedCatalogRevision,
    BlendVoiceSpec,
    CatalogView,
    CloneVoiceSpec,
    HardwareInfo,
    PresetVoice,
    PresetVoiceSpec,
    VoiceCalibration,
    VoiceConsent,
    VoiceDeleteResult,
    VoiceListResult,
    VoicePreviewResult,
    VoiceProfile,
    VoiceSpec,
)
from skald_core.storage import get_data_dir, get_storage_dir, models_dir
from skald_core.voices.samples import compute_chars_per_second, get_preview_sample
from skald_core.workers.manager import WorkerManager, WorkerTarget, device_from_fit

logger = logging.getLogger(__name__)

CONSENT_STATEMENT = "I have the right to use this voice"
CLONE_SILENCE_THRESHOLD_DB = -50.0
CLONE_TARGET_LUFS = -18.0
CLONE_TARGET_TRUE_PEAK_DB = -3.0
CLONE_TARGET_LRA = 11.0
DEFAULT_CLONE_MIN_SECONDS = 5.0
DEFAULT_CLONE_MAX_SECONDS = 30.0
DEFAULT_PREVIEW_SEED = 42
FFMPEG_CLONE_TIMEOUT_S = 60.0
MAX_CLONE_FILE_BYTES = 1024 * 1024 * 1024  # 1 GiB
PRESET_FAILURE_RETRY_SECONDS = 60.0

VOICE_ID_RE = re.compile(r"^v_[a-z0-9]{8}$")
# Require 2+ scheme chars so single-letter Windows drive paths (e.g. C:\...) are not matched.
_URL_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]+:")
_SAFE_EXT_RE = re.compile(r"^\.[a-z0-9]{1,8}$")
_LOUDNORM_JSON_RE = re.compile(r'\{[^{}]*"input_i"[^{}]*\}', re.DOTALL)
_PRESET_CACHE_SCHEMA_VERSION = 1


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _invalid_params(field: str, msg: str, *, hint: str | None = None) -> SkaldError:
    return SkaldError(
        "internal",
        msg,
        details=[{"loc": [field], "msg": msg, "type": "value_error"}],
        hint=hint,
        code=INVALID_PARAMS,
    )


def voices_root_dir(data_dir: Path | None = None) -> Path:
    """Return ``<userData>/voices``."""
    return (get_data_dir() if data_dir is None else data_dir) / "voices"


def presets_cache_dir(data_dir: Path | None = None) -> Path:
    """Return ``<userData>/voices/presets``."""
    return voices_root_dir(data_dir) / "presets"


def validate_voice_id(voice_id: str) -> str:
    """Validate that ``voice_id`` has the ``v_<8 alnum>`` format."""
    if not VOICE_ID_RE.fullmatch(voice_id):
        raise _invalid_params(
            "voice_id",
            f"Unknown voice id: {voice_id!r}",
            hint="Select an existing voice profile from voices.list.",
        )
    return voice_id


def validate_local_audio_file(raw_path: str) -> Path:
    """Verify ``raw_path`` is a local existing regular file (<= 1 GiB) and not a URL/UNC path."""
    if not raw_path or not raw_path.strip() or "\x00" in raw_path:
        raise SkaldError(
            "unsupported_format",
            "Reference audio path must not be empty.",
            details={"reference_wav": raw_path},
            hint="Choose a local audio file on this computer.",
        )

    stripped = raw_path.lstrip()
    if stripped.startswith(("\\\\", "//")):
        raise SkaldError(
            "unsupported_format",
            f"Network (UNC) paths are not allowed for voice cloning: {raw_path!r}",
            details={"reference_wav": raw_path},
            hint="Copy the audio file to a local drive before cloning.",
        )

    if _URL_SCHEME_RE.match(stripped):
        raise SkaldError(
            "unsupported_format",
            f"URLs are not allowed for voice cloning: {raw_path!r}",
            details={"reference_wav": raw_path},
            hint="Voice cloning only supports local audio files on this computer.",
        )

    candidate = Path(raw_path)
    try:
        st = candidate.stat()
    except OSError as exc:
        raise SkaldError(
            "unsupported_format",
            f"Reference audio file was not found: {raw_path}",
            details={"reference_wav": raw_path, "error": str(exc)},
            hint="Verify that the local audio file exists and is readable.",
        ) from exc

    if not stat.S_ISREG(st.st_mode):
        raise SkaldError(
            "unsupported_format",
            f"Reference audio path must be a regular file: {raw_path}",
            details={"reference_wav": raw_path},
            hint="Choose a regular audio file rather than a folder or special device.",
        )

    if st.st_size > MAX_CLONE_FILE_BYTES:
        raise SkaldError(
            "unsupported_format",
            (
                f"Reference audio file exceeds the 1 GiB ({MAX_CLONE_FILE_BYTES} bytes) limit "
                f"({st.st_size} bytes): {raw_path}"
            ),
            details={
                "reference_wav": raw_path,
                "size_bytes": st.st_size,
                "max_bytes": MAX_CLONE_FILE_BYTES,
            },
            hint="Use a shorter local audio clip under 1 GiB.",
        )

    return candidate.resolve()


def _parse_loudnorm_stats(stderr_text: str) -> dict[str, float]:
    matches = list(_LOUDNORM_JSON_RE.finditer(stderr_text))
    if not matches:
        raise SkaldError(
            "ffmpeg_failed",
            "ffmpeg loudnorm did not report audio loudness measurements.",
            details={"stderr_tail": stderr_text.splitlines()[-30:]},
            hint="Verify the reference audio file contains valid audio.",
        )

    try:
        raw_stats = json.loads(matches[-1].group(0))
    except json.JSONDecodeError as exc:
        raise SkaldError(
            "ffmpeg_failed",
            f"Failed to parse ffmpeg loudnorm statistics: {exc}",
            details={"error": str(exc)},
        ) from exc

    required = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
    parsed: dict[str, float] = {}
    for key in required:
        val = raw_stats.get(key)
        try:
            num = float(val)
        except (TypeError, ValueError) as exc:
            raise SkaldError(
                "unsupported_format",
                "Reference audio has no measurable speech loudness.",
                details={"loudnorm": raw_stats, "field": key},
                hint="Provide a clearer, non-silent voice recording.",
            ) from exc
        if not math.isfinite(num):
            raise SkaldError(
                "unsupported_format",
                "Reference audio has no measurable speech loudness.",
                details={"loudnorm": raw_stats, "field": key},
                hint="Provide a clearer, non-silent voice recording.",
            )
        parsed[key] = num
    return parsed


def prepare_clone_reference(
    source_path: Path,
    *,
    sample_rate: int,
    min_seconds: float = DEFAULT_CLONE_MIN_SECONDS,
    max_seconds: float = DEFAULT_CLONE_MAX_SECONDS,
    timeout_s: float = FFMPEG_CLONE_TIMEOUT_S,
    ffmpeg_path: Path | None = None,
) -> tuple[bytes, str]:
    """Convert, silence-trim, length-check, and loudness-normalize a local reference audio file.

    Returns ``(wav_bytes, sha256_hex)`` for a mono ``PCM_16`` WAV at ``sample_rate``.
    """
    if sample_rate <= 0:
        raise ValueError(f"sample_rate must be > 0, got {sample_rate}")
    if min_seconds <= 0 or max_seconds < min_seconds:
        raise ValueError(f"Invalid clone duration bounds: [{min_seconds}, {max_seconds}]")

    raw_suffix = source_path.suffix.lower()
    safe_ext = raw_suffix if _SAFE_EXT_RE.fullmatch(raw_suffix) else ".audio"

    with tempfile.TemporaryDirectory(prefix="skald_clone_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        staged_in = tmp_dir / f"input{safe_ext}"
        trimmed_wav = tmp_dir / "trimmed.wav"
        normalized_wav = tmp_dir / "normalized.wav"

        try:
            shutil.copyfile(source_path, staged_in)
        except OSError as exc:
            raise SkaldError(
                "unsupported_format",
                f"Could not read reference audio file: {source_path.name}",
                details={"path": str(source_path), "error": str(exc)},
                hint="Verify the file exists and is readable.",
            ) from exc

        # Cap reverse buffering on untrusted huge inputs while remaining well above max_seconds.
        safety_cap_s = max(300.0, max_seconds * 10.0)
        trim_filter = (
            f"silenceremove=start_periods=1:start_duration=0"
            f":start_threshold={CLONE_SILENCE_THRESHOLD_DB:g}dB:detection=peak,"
            f"atrim=end={safety_cap_s:g},"
            f"areverse,"
            f"silenceremove=start_periods=1:start_duration=0"
            f":start_threshold={CLONE_SILENCE_THRESHOLD_DB:g}dB:detection=peak,"
            f"areverse"
        )

        # Steps (c) + (d): decode, resample to mono at adapter rate, trim leading/trailing silence.
        run_ffmpeg(
            [
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "warning",
                "-y",
                "-protocol_whitelist",
                "file",
                "-i",
                str(staged_in),
                "-map",
                "0:a:0",
                "-vn",
                "-sn",
                "-dn",
                "-ac",
                "1",
                "-ar",
                str(sample_rate),
                "-af",
                trim_filter,
                "-c:a",
                "pcm_f32le",
                str(trimmed_wav),
            ],
            timeout_s=timeout_s,
            ffmpeg_path=ffmpeg_path,
        )

        if not trimmed_wav.is_file():
            raise SkaldError(
                "ffmpeg_failed",
                "ffmpeg produced no trimmed audio output.",
                hint="Verify the input file contains a valid audio track.",
            )

        try:
            trimmed_info = sf.info(str(trimmed_wav))
        except sf.SoundFileError as exc:
            raise SkaldError(
                "ffmpeg_failed",
                f"Failed to inspect trimmed reference audio: {exc}",
                details={"error": str(exc)},
            ) from exc

        # Step (e): check length AFTER trimming leading/trailing silence.
        duration_s = (
            float(trimmed_info.frames) / float(trimmed_info.samplerate)
            if trimmed_info.samplerate > 0
            else 0.0
        )
        if duration_s < min_seconds:
            raise SkaldError(
                "unsupported_format",
                (
                    f"Reference audio is too short after trimming silence "
                    f"({duration_s:.2f}s; minimum {min_seconds:g}s)."
                ),
                details={
                    "duration_s": duration_s,
                    "min_seconds": min_seconds,
                    "max_seconds": max_seconds,
                },
                hint=(
                    f"Provide a clear voice recording between "
                    f"{min_seconds:g} and {max_seconds:g} seconds."
                ),
            )
        if duration_s > max_seconds:
            raise SkaldError(
                "unsupported_format",
                (
                    f"Reference audio is too long after trimming silence "
                    f"({duration_s:.2f}s; maximum {max_seconds:g}s)."
                ),
                details={
                    "duration_s": duration_s,
                    "min_seconds": min_seconds,
                    "max_seconds": max_seconds,
                },
                hint=f"Trim the recording to between {min_seconds:g} and {max_seconds:g} seconds.",
            )

        # Step (f): two-pass EBU R128 loudnorm to -18 LUFS / -3 dBTP.
        measure_proc = run_ffmpeg(
            [
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "info",
                "-protocol_whitelist",
                "file",
                "-i",
                str(trimmed_wav),
                "-af",
                (
                    f"loudnorm=I={CLONE_TARGET_LUFS:g}"
                    f":TP={CLONE_TARGET_TRUE_PEAK_DB:g}"
                    f":LRA={CLONE_TARGET_LRA:g}:print_format=json"
                ),
                "-f",
                "null",
                "-",
            ],
            timeout_s=timeout_s,
            ffmpeg_path=ffmpeg_path,
        )
        stats = _parse_loudnorm_stats(measure_proc.stderr)

        apply_filter = (
            f"loudnorm=I={CLONE_TARGET_LUFS:g}"
            f":TP={CLONE_TARGET_TRUE_PEAK_DB:g}"
            f":LRA={CLONE_TARGET_LRA:g}"
            f":measured_I={stats['input_i']:.6f}"
            f":measured_TP={stats['input_tp']:.6f}"
            f":measured_LRA={stats['input_lra']:.6f}"
            f":measured_thresh={stats['input_thresh']:.6f}"
            f":offset={stats['target_offset']:.6f}"
            f":linear=true"
        )
        run_ffmpeg(
            [
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "warning",
                "-y",
                "-protocol_whitelist",
                "file",
                "-i",
                str(trimmed_wav),
                "-ac",
                "1",
                "-ar",
                str(sample_rate),
                "-af",
                apply_filter,
                "-c:a",
                "pcm_s16le",
                str(normalized_wav),
            ],
            timeout_s=timeout_s,
            ffmpeg_path=ffmpeg_path,
        )

        if not normalized_wav.is_file():
            raise SkaldError(
                "ffmpeg_failed",
                "ffmpeg failed to produce the normalized reference WAV.",
            )
        try:
            out_info = sf.info(str(normalized_wav))
        except sf.SoundFileError as exc:
            raise SkaldError(
                "ffmpeg_failed",
                f"Normalized reference WAV is unreadable: {exc}",
                details={"error": str(exc)},
            ) from exc
        if out_info.channels != 1 or out_info.samplerate != sample_rate or out_info.frames <= 0:
            raise SkaldError(
                "ffmpeg_failed",
                "Normalized reference WAV has unexpected audio format.",
                details={
                    "channels": out_info.channels,
                    "samplerate": out_info.samplerate,
                    "frames": out_info.frames,
                    "expected_samplerate": sample_rate,
                },
            )

        wav_bytes = normalized_wav.read_bytes()
        sha256 = hashlib.sha256(wav_bytes).hexdigest()
        return wav_bytes, sha256


@dataclass(frozen=True)
class _InstalledCheckpoint:
    model: AnnotatedCatalogModel
    checkpoint: AnnotatedCatalogCheckpoint
    revision: AnnotatedCatalogRevision
    adapter_version: str
    files_dir: Path

    @property
    def target(self) -> WorkerTarget:
        return WorkerTarget(
            adapter=self.model.family_adapter,
            model_id=self.model.id,
            checkpoint_id=self.checkpoint.id,
            revision_id=self.revision.id,
            files_dir=self.files_dir,
            device=device_from_fit(self.checkpoint.fit),
            dtype="auto",
            pack=self.model.pack,
        )


def _preset_cache_filename(
    model_id: str,
    checkpoint_id: str,
    revision_id: str,
    adapter_version: str,
) -> str:
    raw_key = f"{model_id}\0{checkpoint_id}\0{revision_id}\0{adapter_version}".encode()
    digest = hashlib.sha256(raw_key).hexdigest()[:16]
    safe_model = re.sub(r"[^A-Za-z0-9_.-]+", "_", model_id)[:24]
    safe_cp = re.sub(r"[^A-Za-z0-9_.-]+", "_", checkpoint_id)[:24]
    return f"{safe_model}_{safe_cp}_{digest}.json"


@dataclass(frozen=True)
class _CheckpointCache:
    presets: list[PresetVoice] | None
    has_clone_reference: bool
    clone_reference: dict[str, Any] | None
    params_schema: dict[str, Any] | None = None


def _check_params_schema(schema: Mapping[str, Any], params: Mapping[str, Any]) -> None:
    """Raise INVALID_PARAMS for the first of `params` that the adapter's schema doesn't allow."""
    # shortcut: flat schemas with type/enum/minimum/maximum/maxLength, which is all adapters use
    # (the worker still validates fully); use jsonschema when an adapter declares more.
    types: dict[str, tuple[type, ...]] = {
        "number": (int, float),
        "integer": (int,),
        "string": (str,),
        "boolean": (bool,),
    }
    properties = schema.get("properties", {})
    for name, value in params.items():
        rule = properties.get(name)
        if rule is None:
            allowed = ", ".join(sorted(properties)) or "none"
            raise _invalid_params(
                "style_params", f"Unknown style parameter {name!r}.", hint=f"Allowed: {allowed}."
            )
        kind = rule.get("type")
        ok = kind not in types or (
            isinstance(value, types[kind]) and isinstance(value, bool) == (kind == "boolean")
        )
        if ok and "enum" in rule:
            ok = value in rule["enum"]
        if ok and "minimum" in rule:
            ok = value >= rule["minimum"]
        if ok and "maximum" in rule:
            ok = value <= rule["maximum"]
        if ok and "maxLength" in rule:
            ok = len(value) <= rule["maxLength"]
        if not ok:
            limits = ", ".join(
                f"{key} {rule[key]}"
                for key in ("type", "enum", "minimum", "maximum", "maxLength")
                if key in rule
            )
            raise _invalid_params(
                "style_params", f"Invalid value for style parameter {name!r} ({limits})."
            )


def _parse_clone_reference_spec(clone_ref: Any, *, adapter: Any = None) -> tuple[int, float, float]:
    if not isinstance(clone_ref, dict):
        raise SkaldError(
            "internal",
            "Clone-capable worker did not declare clone_reference requirements.",
            details={"adapter": adapter},
        )
    sample_rate = clone_ref.get("sample_rate")
    min_s = clone_ref.get("min_seconds", DEFAULT_CLONE_MIN_SECONDS)
    max_s = clone_ref.get("max_seconds", DEFAULT_CLONE_MAX_SECONDS)
    if (
        isinstance(sample_rate, bool)
        or not isinstance(sample_rate, int)
        or sample_rate <= 0
        or isinstance(min_s, bool)
        or not isinstance(min_s, (int, float))
        or not math.isfinite(min_s)
        or min_s <= 0
        or isinstance(max_s, bool)
        or not isinstance(max_s, (int, float))
        or not math.isfinite(max_s)
        or float(min_s) > float(max_s)
    ):
        raise SkaldError(
            "internal",
            "Worker declared invalid clone_reference requirements.",
            details={"clone_reference": clone_ref},
        )
    return sample_rate, float(min_s), float(max_s)


def _clone_reference_bounds(hello: Mapping[str, Any]) -> tuple[int, float, float]:
    caps = hello.get("capabilities")
    if not isinstance(caps, list) or "clone" not in caps:
        raise SkaldError(
            "unsupported_format",
            f"Adapter {hello.get('adapter')!r} does not support voice cloning.",
            details={"capabilities": caps},
        )
    return _parse_clone_reference_spec(hello.get("clone_reference"), adapter=hello.get("adapter"))


class VoiceLibrary:
    """Manages `<userData>/voices/` profiles, installed preset caching, clones, and previews."""

    def __init__(
        self,
        *,
        worker_manager: WorkerManager | None = None,
        data_dir: Path | None = None,
        storage_dir: Path | None = None,
        bundled_path: Path | None = None,
        adapters_path: Path | None = None,
        adapter_versions: Mapping[str, str] | None = None,
        hardware: HardwareInfo | None = None,
        bundled_models_dir: Path | None = None,
        ffmpeg_path: Path | None = None,
        ffmpeg_timeout_s: float = FFMPEG_CLONE_TIMEOUT_S,
        time_fn: Callable[[], float] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._owns_worker_manager = worker_manager is None
        self._worker_manager = worker_manager
        self._data_dir = data_dir
        self._storage_dir = storage_dir
        self._bundled_path = bundled_path
        self._adapters_path = adapters_path
        self._adapter_versions = dict(adapter_versions) if adapter_versions is not None else None
        self._hardware = hardware
        self._bundled_models_dir = bundled_models_dir
        self._ffmpeg_path = ffmpeg_path
        self._ffmpeg_timeout_s = ffmpeg_timeout_s
        self._time_fn: Callable[[], float] = time.monotonic if time_fn is None else time_fn
        self._preset_failures: dict[tuple[str, str, str, str], float] = {}

    @property
    def worker_manager(self) -> WorkerManager:
        with self._lock:
            if self._worker_manager is None:
                self._worker_manager = WorkerManager()
            return self._worker_manager

    def shutdown(self) -> None:
        """Shut down the worker manager if this library created it."""
        with self._lock:
            wm = self._worker_manager if self._owns_worker_manager else None
        if wm is not None:
            wm.shutdown()

    def _voices_dir(self) -> Path:
        return voices_root_dir(self._data_dir)

    def _presets_dir(self) -> Path:
        return presets_cache_dir(self._data_dir)

    def _voice_dir(self, voice_id: str) -> Path:
        validate_voice_id(voice_id)
        return self._voices_dir() / voice_id

    def _next_voice_id(self) -> str:
        base = self._voices_dir()
        for _ in range(32):
            vid = new_id("v_")
            if not (base / vid).exists():
                return vid
        raise SkaldError("internal", "Could not allocate a unique voice id.")

    def _load_catalog_view(self) -> tuple[CatalogView, dict[str, str], Path]:
        storage = get_storage_dir() if self._storage_dir is None else self._storage_dir
        m_root = models_dir(storage)
        target_adapters = (
            catalog_client.get_adapters_path()
            if self._adapters_path is None
            else self._adapters_path
        )
        adapters_map = (
            dict(load_adapter_versions(target_adapters))
            if self._adapter_versions is None
            else dict(self._adapter_versions)
        )
        view = catalog_client.get_catalog(
            data_dir=self._data_dir,
            models_root=m_root,
            bundled_path=self._bundled_path,
            adapters_path=target_adapters,
            adapter_versions=adapters_map,
            app_version=__version__,
            hardware=self._hardware,
            bundled_models_dir=self._bundled_models_dir,
        )
        return view, adapters_map, m_root

    def _resolve_revision_dir(
        self,
        model_id: str,
        checkpoint_id: str,
        rev: AnnotatedCatalogRevision,
        models_root: Path,
    ) -> Path | None:
        # Trust get_catalog's rev.installed (already verified once) and only resolve the path.
        if rev.bundled:
            candidates = (
                resolve_bundled_revision_dir(
                    model_id,
                    checkpoint_id,
                    rev.id,
                    bundled_models_dir=self._bundled_models_dir,
                ),
                models_root / model_id / checkpoint_id / rev.id,
            )
            for candidate in candidates:
                if candidate.is_dir() and all((candidate / f.path).is_file() for f in rev.files):
                    return candidate
            return None

        rev_dir = models_root / model_id / checkpoint_id / rev.id
        return rev_dir if rev_dir.is_dir() else None

    def _resolve_installed_checkpoint(
        self,
        model: AnnotatedCatalogModel,
        cp: AnnotatedCatalogCheckpoint,
        adapters_map: Mapping[str, str],
        models_root: Path,
    ) -> _InstalledCheckpoint | None:
        adapter_ver = adapters_map.get(model.family_adapter)
        if adapter_ver is None:
            return None
        default_revs = [r for r in cp.revisions if r.id == cp.default_revision]
        other_revs = [r for r in reversed(cp.revisions) if r.id != cp.default_revision]
        for rev in (*default_revs, *other_revs):
            if not rev.compatible or not rev.installed:
                continue
            files_dir = self._resolve_revision_dir(model.id, cp.id, rev, models_root)
            if files_dir is not None:
                return _InstalledCheckpoint(
                    model=model,
                    checkpoint=cp,
                    revision=rev,
                    adapter_version=adapter_ver,
                    files_dir=files_dir,
                )
        return None

    def _discover_installed_checkpoints(self) -> list[_InstalledCheckpoint]:
        view, adapters_map, m_root = self._load_catalog_view()
        discovered: list[_InstalledCheckpoint] = []

        for model in sorted(view.models, key=lambda m: m.id):
            if model.family_adapter not in adapters_map:
                continue
            for cp in sorted(model.checkpoints, key=lambda c: c.id):
                installed = self._resolve_installed_checkpoint(model, cp, adapters_map, m_root)
                if installed is not None:
                    discovered.append(installed)
        return discovered

    def _find_checkpoint(
        self, model_id: str, checkpoint_id: str
    ) -> tuple[AnnotatedCatalogModel, AnnotatedCatalogCheckpoint, _InstalledCheckpoint | None]:
        view, adapters_map, m_root = self._load_catalog_view()
        model = next((m for m in view.models if m.id == model_id), None)
        if model is None:
            raise SkaldError(
                "adapter_unavailable",
                f"Model {model_id!r} was not found in the catalog.",
                details={"model_id": model_id},
                hint="Refresh or check the model catalog.",
            )
        cp = next((c for c in model.checkpoints if c.id == checkpoint_id), None)
        if cp is None:
            raise SkaldError(
                "adapter_unavailable",
                f"Checkpoint {checkpoint_id!r} was not found for model {model_id!r}.",
                details={"model_id": model_id, "checkpoint_id": checkpoint_id},
                hint="Select a valid checkpoint for this model.",
            )
        installed = self._resolve_installed_checkpoint(model, cp, adapters_map, m_root)
        return model, cp, installed

    def _load_profile_from_dir(self, voice_dir: Path) -> VoiceProfile | None:
        profile_path = voice_dir / "voice.json"
        if not profile_path.is_file():
            return None
        try:
            raw = profile_path.read_text(encoding="utf-8")
            return VoiceProfile.model_validate_json(raw)
        except (OSError, UnicodeDecodeError, ValidationError, ValueError) as exc:
            logger.warning("Ignoring corrupt voice profile %s (%s)", profile_path, exc)
            return None

    def load_usable_profile(self, voice_id: str) -> VoiceProfile:
        """Load a voice profile and verify it is usable for preview or synthesis.

        Every later synthesis path (T05.2, T05.3, T05.5, and T07) must call this
        helper rather than reading ``voice.json`` directly so hand-edited clone
        profiles without recorded consent (D15) are refused.
        """
        vdir = self._voice_dir(voice_id)
        profile_path = vdir / "voice.json"
        if not vdir.is_dir() or not profile_path.is_file():
            raise _invalid_params(
                "voice_id",
                f"Unknown voice id: {voice_id}",
                hint="Select an existing voice profile from voices.list.",
            )
        try:
            raw_data = json.loads(profile_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SkaldError(
                "internal",
                f"Voice profile {voice_id!r} is corrupt or unreadable.",
                details={"voice_id": voice_id, "error": str(exc)},
                hint="Delete the corrupt voice profile and recreate it.",
            ) from exc
        if not isinstance(raw_data, dict):
            raise SkaldError(
                "internal",
                f"Voice profile {voice_id!r} is corrupt or unreadable.",
                details={"voice_id": voice_id, "error": "expected JSON object"},
                hint="Delete the corrupt voice profile and recreate it.",
            )

        raw_spec = raw_data.get("spec")
        is_raw_clone = isinstance(raw_spec, dict) and raw_spec.get("kind") == "clone"
        # T05.2 saves frozen voice-design outputs as clones with design_source set;
        # those are synthetic model outputs, not recordings of a person's voice.
        if is_raw_clone and raw_data.get("design_source") is None:
            raw_consent = raw_data.get("consent")
            if not isinstance(raw_consent, dict) or raw_consent.get("granted") is not True:
                raise _invalid_params(
                    "voice_id",
                    "This cloned voice has no recorded consent and cannot be used.",
                    hint="Delete this voice and re-import it with explicit consent.",
                )

        try:
            profile = VoiceProfile.model_validate(raw_data)
        except (ValidationError, ValueError) as exc:
            raise SkaldError(
                "internal",
                f"Voice profile {voice_id!r} is corrupt or unreadable.",
                details={"voice_id": voice_id, "error": str(exc)},
                hint="Delete the corrupt voice profile and recreate it.",
            ) from exc

        if (
            isinstance(profile.spec.root, CloneVoiceSpec)
            and profile.design_source is None
            and (profile.consent is None or profile.consent.granted is not True)
        ):
            raise _invalid_params(
                "voice_id",
                "This cloned voice has no recorded consent and cannot be used.",
                hint="Delete this voice and re-import it with explicit consent.",
            )
        return profile

    def _cache_key(self, item: _InstalledCheckpoint) -> tuple[str, str, str, str]:
        return (item.model.id, item.checkpoint.id, item.revision.id, item.adapter_version)

    def _preset_cache_path(self, item: _InstalledCheckpoint) -> Path:
        return self._presets_dir() / _preset_cache_filename(*self._cache_key(item))

    def _read_checkpoint_cache(
        self, cache_path: Path, item: _InstalledCheckpoint
    ) -> _CheckpointCache | None:
        if not cache_path.is_file():
            return None
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("Corrupt preset cache %s (%s); refreshing", cache_path, exc)
            return None
        if not isinstance(data, dict) or data.get("schema_version") != _PRESET_CACHE_SCHEMA_VERSION:
            logger.warning("Invalid preset cache schema in %s; refreshing", cache_path)
            return None
        if (
            data.get("model_id") != item.model.id
            or data.get("checkpoint_id") != item.checkpoint.id
            or data.get("revision_id") != item.revision.id
            or data.get("adapter_version") != item.adapter_version
        ):
            return None

        presets: list[PresetVoice] | None = None
        if "presets" in data and data["presets"] is not None:
            raw_presets = data["presets"]
            if not isinstance(raw_presets, list):
                logger.warning("Invalid presets field in %s; refreshing", cache_path)
                return None
            try:
                presets = [PresetVoice.model_validate(entry) for entry in raw_presets]
            except ValidationError as exc:
                logger.warning("Invalid preset entries in %s (%s); refreshing", cache_path, exc)
                return None

        has_clone_ref = "clone_reference" in data
        clone_ref: dict[str, Any] | None = None
        if has_clone_ref:
            raw_clone_ref = data["clone_reference"]
            if raw_clone_ref is not None and not isinstance(raw_clone_ref, dict):
                logger.warning("Invalid clone_reference field in %s; refreshing", cache_path)
                return None
            clone_ref = raw_clone_ref

        params_schema = data.get("params_schema")
        return _CheckpointCache(
            presets=presets,
            has_clone_reference=has_clone_ref,
            clone_reference=clone_ref,
            params_schema=params_schema if isinstance(params_schema, dict) else None,
        )

    def _write_checkpoint_cache(
        self,
        cache_path: Path,
        item: _InstalledCheckpoint,
        cache: _CheckpointCache,
    ) -> None:
        payload: dict[str, Any] = {
            "schema_version": _PRESET_CACHE_SCHEMA_VERSION,
            "model_id": item.model.id,
            "checkpoint_id": item.checkpoint.id,
            "revision_id": item.revision.id,
            "adapter_version": item.adapter_version,
        }
        if cache.presets is not None:
            payload["presets"] = [p.model_dump(mode="json") for p in cache.presets]
        if cache.has_clone_reference:
            payload["clone_reference"] = cache.clone_reference
        if cache.params_schema is not None:
            payload["params_schema"] = cache.params_schema
        atomic_write_json(cache_path, payload)

    def _get_checkpoint_presets(self, item: _InstalledCheckpoint) -> list[PresetVoice]:
        cache_path = self._preset_cache_path(item)
        cached = self._read_checkpoint_cache(cache_path, item)
        if cached is not None and cached.presets is not None:
            return cached.presets

        load_info = self.worker_manager.load(item.target)
        raw_voices = self.worker_manager.voices(item.target)
        presets: list[PresetVoice] = []
        for entry in raw_voices:
            if not isinstance(entry, Mapping):
                continue
            vid = entry.get("id")
            vname = entry.get("name")
            vlang = entry.get("language")
            vgender = entry.get("gender")
            if not isinstance(vid, str) or not isinstance(vname, str) or not isinstance(vlang, str):
                continue
            presets.append(
                PresetVoice(
                    id=vid,
                    name=vname,
                    language=vlang,
                    gender=vgender if isinstance(vgender, str) else None,
                    model_id=item.model.id,
                    checkpoint_id=item.checkpoint.id,
                    revision_id=item.revision.id,
                )
            )

        hello = load_info.hello if isinstance(getattr(load_info, "hello", None), Mapping) else {}
        caps = hello.get("capabilities")
        raw_clone_ref = hello.get("clone_reference")
        clone_ref: dict[str, Any] | None = (
            dict(raw_clone_ref)
            if isinstance(caps, list) and "clone" in caps and isinstance(raw_clone_ref, dict)
            else None
        )
        has_clone_ref = True
        if clone_ref is None and cached is not None and cached.has_clone_reference:
            clone_ref = cached.clone_reference
        params_schema = hello.get("params_schema")

        self._write_checkpoint_cache(
            cache_path,
            item,
            _CheckpointCache(
                presets=presets,
                has_clone_reference=has_clone_ref,
                clone_reference=clone_ref,
                params_schema=params_schema if isinstance(params_schema, dict) else None,
            ),
        )
        return presets

    def _get_clone_reference(self, item: _InstalledCheckpoint) -> tuple[int, float, float]:
        cache_path = self._preset_cache_path(item)
        cached = self._read_checkpoint_cache(cache_path, item)
        if cached is not None and cached.has_clone_reference and cached.clone_reference is not None:
            return _parse_clone_reference_spec(
                cached.clone_reference, adapter=item.model.family_adapter
            )

        load_info = self.worker_manager.load(item.target)
        sample_rate, min_s, max_s = _clone_reference_bounds(load_info.hello)
        raw_clone_ref = load_info.hello.get("clone_reference")
        cached_ref = dict(raw_clone_ref) if isinstance(raw_clone_ref, dict) else None
        self._write_checkpoint_cache(
            cache_path,
            item,
            replace(
                cached or _CheckpointCache(None, True, None),
                has_clone_reference=True,
                clone_reference=cached_ref,
            ),
        )
        return sample_rate, min_s, max_s

    def _get_params_schema(self, item: _InstalledCheckpoint) -> dict[str, Any]:
        cache_path = self._preset_cache_path(item)
        cached = self._read_checkpoint_cache(cache_path, item)
        if cached is not None and cached.params_schema is not None:
            return cached.params_schema
        schema = dict(self.worker_manager.load(item.target).hello["params_schema"])
        self._write_checkpoint_cache(
            cache_path,
            item,
            replace(cached or _CheckpointCache(None, False, None), params_schema=schema),
        )
        return schema

    def _validate_style_params(
        self,
        checkpoint: AnnotatedCatalogCheckpoint,
        installed: _InstalledCheckpoint | None,
        params: Mapping[str, Any],
    ) -> None:
        """Refuse style params that every preview and render of the voice would fail on."""
        if not params:
            return
        if "style" not in checkpoint.capabilities:
            for name in params:
                if name != "speed" or "speed" not in checkpoint.capabilities:
                    raise _invalid_params(
                        "style_params",
                        f"Checkpoint {checkpoint.id} does not support style parameter {name!r}.",
                        hint="Remove it, or choose a checkpoint that supports it.",
                    )
        # Only the adapter knows its parameters, so an uninstalled checkpoint can't be checked yet.
        if installed is not None:
            _check_params_schema(self._get_params_schema(installed), params)

    def list_voices(self) -> VoiceListResult:
        """Return saved library profiles and preset voices for installed checkpoints."""
        profiles: list[VoiceProfile] = []
        v_root = self._voices_dir()
        if v_root.is_dir():
            for entry in sorted(v_root.iterdir(), key=lambda p: p.name):
                if not entry.is_dir() or not VOICE_ID_RE.fullmatch(entry.name):
                    continue
                profile = self._load_profile_from_dir(entry)
                if profile is not None:
                    profiles.append(profile)
        profiles.sort(key=lambda p: (p.created_at, p.id))

        presets: list[PresetVoice] = []
        now = self._time_fn()
        for item in self._discover_installed_checkpoints():
            if "presets" not in item.checkpoint.capabilities:
                continue
            key = self._cache_key(item)
            with self._lock:
                failed_at = self._preset_failures.get(key)
            if failed_at is not None and (now - failed_at) < PRESET_FAILURE_RETRY_SECONDS:
                continue
            try:
                presets.extend(self._get_checkpoint_presets(item))
            except SkaldError as exc:
                with self._lock:
                    self._preset_failures[key] = self._time_fn()
                logger.warning(
                    "Failed to query presets for %s/%s (%s): %s",
                    item.model.id,
                    item.checkpoint.id,
                    exc.kind,
                    exc.message,
                )
            else:
                with self._lock:
                    self._preset_failures.pop(key, None)
        return VoiceListResult(profiles=profiles, presets=presets)

    def create_voice(
        self,
        *,
        name: str,
        model_id: str,
        checkpoint_id: str,
        spec: VoiceSpec | PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec,
        style_params: Mapping[str, Any] | None = None,
        consent: bool | None = None,
    ) -> VoiceProfile:
        """Create and atomically persist a preset, blend, or cloned voice profile."""
        clean_name = name.strip()
        if not clean_name:
            raise _invalid_params("name", "Voice name must not be empty or whitespace-only.")
        if not is_safe_id_segment(model_id):
            raise _invalid_params("model_id", f"Invalid model_id: {model_id!r}")
        if not is_safe_id_segment(checkpoint_id):
            raise _invalid_params("checkpoint_id", f"Invalid checkpoint_id: {checkpoint_id!r}")

        normalized_spec = spec if isinstance(spec, VoiceSpec) else VoiceSpec.model_validate(spec)
        spec_root = normalized_spec.root
        required_cap = spec_root.kind if spec_root.kind != "preset" else "presets"

        model, checkpoint, installed = self._find_checkpoint(model_id, checkpoint_id)
        if required_cap not in model.capabilities:
            raise SkaldError(
                "unsupported_format",
                f"Model {model.id!r} does not support {spec_root.kind!r} voices.",
                details={"model_id": model.id, "capabilities": model.capabilities},
                hint=f"Choose a model that supports {spec_root.kind}.",
            )
        if required_cap not in checkpoint.capabilities:
            raise _invalid_params(
                "checkpoint_id",
                f"Checkpoint {model.id}/{checkpoint.id} does not support "
                f"{spec_root.kind!r} voices.",
                hint=f"Choose a {model.name} checkpoint that supports {spec_root.kind}.",
            )

        style_dict = dict(style_params) if style_params is not None else {}
        merged_style = {**(spec_root.style or {}), **style_dict}  # as the worker merges them

        if isinstance(spec_root, CloneVoiceSpec):
            # Step (a): local regular file only (reject URLs and UNC paths before touching disk).
            source_file = validate_local_audio_file(spec_root.reference_wav)
            # Step (b): explicit consent is required (D15).
            if consent is not True:
                raise _invalid_params(
                    "consent",
                    "Voice cloning requires explicit consent (consent: true).",
                    hint=f'Confirm "{CONSENT_STATEMENT}" before cloning.',
                )
            if installed is None:
                raise SkaldError(
                    "adapter_unavailable",
                    f"Model {model_id}/{checkpoint_id} is not installed.",
                    details={"model_id": model_id, "checkpoint_id": checkpoint_id},
                    hint="Install the model before cloning a voice with it.",
                )
            self._validate_style_params(checkpoint, installed, merged_style)
            sample_rate, min_s, max_s = self._get_clone_reference(installed)

            # Steps (c)-(f): convert, trim at -50 dBFS, check length,
            # and loudness-normalize to -18 LUFS / -3 dBTP.
            wav_bytes, ref_sha256 = prepare_clone_reference(
                source_file,
                sample_rate=sample_rate,
                min_seconds=min_s,
                max_seconds=max_s,
                timeout_s=self._ffmpeg_timeout_s,
                ffmpeg_path=self._ffmpeg_path,
            )

            with self._lock:
                voice_id = self._next_voice_id()
                vdir = self._voices_dir() / voice_id
                rel_ref = f"voices/{voice_id}/reference.wav"
                stored_spec = VoiceSpec.model_validate(
                    CloneVoiceSpec(
                        reference_wav=rel_ref,
                        reference_text=spec_root.reference_text,
                        style=spec_root.style,
                    )
                )
                profile = VoiceProfile(
                    id=voice_id,
                    name=clean_name,
                    model_id=model_id,
                    checkpoint_id=checkpoint_id,
                    spec=stored_spec,
                    style_params=style_dict,
                    calibration=None,
                    reference_sha256=ref_sha256,
                    created_at=_utc_now_iso(),
                    consent=VoiceConsent(
                        granted=True,
                        at=_utc_now_iso(),
                        statement=CONSENT_STATEMENT,
                    ),
                    design_source=None,
                )
                try:
                    atomic_write_bytes(vdir / "reference.wav", wav_bytes)
                    atomic_write_json(vdir / "voice.json", profile.model_dump(mode="json"))
                except BaseException:
                    rmtree(vdir)
                    raise
                return profile

        self._validate_style_params(checkpoint, installed, merged_style)
        with self._lock:
            voice_id = self._next_voice_id()
            vdir = self._voices_dir() / voice_id
            profile = VoiceProfile(
                id=voice_id,
                name=clean_name,
                model_id=model_id,
                checkpoint_id=checkpoint_id,
                spec=normalized_spec,
                style_params=style_dict,
                calibration=None,
                reference_sha256=None,
                created_at=_utc_now_iso(),
                consent=None,
                design_source=None,
            )
            try:
                atomic_write_json(vdir / "voice.json", profile.model_dump(mode="json"))
            except BaseException:
                rmtree(vdir)
                raise
            return profile

    def delete_voice(self, voice_id: str) -> VoiceDeleteResult:
        """Remove ``<userData>/voices/<voice_id>`` (including orphans) or raise if unknown."""
        validate_voice_id(voice_id)
        with self._lock:
            voices_root = self._voices_dir()
            vdir = self._voice_dir(voice_id)
            if vdir.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(vdir)):
                raise SkaldError(
                    "unsupported_format",
                    f"Refusing to delete symlink or junction voice folder: {voice_id}",
                    details={"voice_id": voice_id, "path": str(vdir)},
                    hint="Remove the link manually if you intend to delete it.",
                )
            if not vdir.is_dir():
                raise _invalid_params(
                    "voice_id",
                    f"Unknown voice id: {voice_id}",
                    hint="Select an existing voice profile from voices.list.",
                )
            try:
                vdir.resolve().relative_to(voices_root.resolve())
            except (OSError, ValueError) as exc:
                raise SkaldError(
                    "unsupported_format",
                    f"Voice folder resolves outside the voices directory: {voice_id}",
                    details={"voice_id": voice_id, "path": str(vdir)},
                ) from exc
            rmtree(vdir)
        return VoiceDeleteResult(id=voice_id, deleted=True)

    def _resolve_clone_reference_path(self, voice_id: str, vdir: Path, stored_ref: str) -> Path:
        expected_rel = f"voices/{voice_id}/reference.wav"
        if stored_ref == expected_rel:
            candidate = vdir / "reference.wav"
        else:
            ref_path = Path(stored_ref)
            if ref_path.is_absolute():
                candidate = ref_path
            else:
                data_root = get_data_dir() if self._data_dir is None else self._data_dir
                candidate = data_root / ref_path
        resolved_dir = vdir.resolve()
        try:
            resolved_ref = candidate.resolve()
            resolved_ref.relative_to(resolved_dir)
        except (OSError, ValueError) as exc:
            raise SkaldError(
                "unsupported_format",
                f"Invalid reference WAV path for voice {voice_id!r}.",
                details={"voice_id": voice_id, "reference_wav": stored_ref},
            ) from exc
        if not resolved_ref.is_file():
            raise SkaldError(
                "unsupported_format",
                f"Clone reference WAV is missing for voice {voice_id!r}.",
                details={"voice_id": voice_id, "path": str(resolved_ref)},
                hint="Re-import the cloned voice from a local audio file.",
            )
        return resolved_ref

    def validate_preview_request(
        self, voice_id: str, language: str
    ) -> tuple[VoiceProfile, Path, str, str, _InstalledCheckpoint]:
        """Validate ``voice_id``, preview ``language``, and installed model availability."""
        canonical_lang, sample_text = get_preview_sample(language)
        profile = self.load_usable_profile(voice_id)
        vdir = self._voice_dir(profile.id)
        model, cp, installed = self._find_checkpoint(profile.model_id, profile.checkpoint_id)
        eff_langs = cp.languages if cp.languages is not None else model.languages
        supported_langs = {lang.strip().lower() for lang in eff_langs}
        if supported_langs and canonical_lang not in supported_langs:
            raise _invalid_params(
                "language",
                f"Model {model.id!r} does not support language {language!r}.",
                hint=f"Supported languages for {model.name}: {', '.join(eff_langs)}.",
            )
        if installed is None:
            raise SkaldError(
                "adapter_unavailable",
                f"Model {profile.model_id}/{profile.checkpoint_id} is not installed.",
                details={
                    "model_id": profile.model_id,
                    "checkpoint_id": profile.checkpoint_id,
                },
                hint="Install the model before previewing voices.",
            )
        return profile, vdir, canonical_lang, sample_text, installed

    def preview_voice(
        self,
        ctx: JobContext,
        *,
        voice_id: str,
        language: str,
        seed: int = DEFAULT_PREVIEW_SEED,
        _installed: _InstalledCheckpoint | None = None,
    ) -> VoicePreviewResult:
        """Render ``preview.wav`` for a voice profile and record calibrated chars/s."""
        ctx.checkpoint()
        if _installed is None:
            profile, vdir, canonical_lang, sample_text, installed = self.validate_preview_request(
                voice_id, language
            )
        else:
            canonical_lang, sample_text = get_preview_sample(language)
            profile = self.load_usable_profile(voice_id)
            vdir = self._voice_dir(profile.id)
            installed = _installed
        ctx.progress(0.1, f"Preparing preview for {profile.name}", "prepare")

        spec_root = profile.spec.root
        if isinstance(spec_root, CloneVoiceSpec):
            ref_abs = self._resolve_clone_reference_path(profile.id, vdir, spec_root.reference_wav)
            worker_voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec = CloneVoiceSpec(
                reference_wav=str(ref_abs),
                reference_text=spec_root.reference_text,
                style=spec_root.style,
            )
        else:
            worker_voice = spec_root

        preview_wav = vdir / "preview.wav"
        ctx.checkpoint()
        ctx.progress(0.3, f"Rendering voice preview ({canonical_lang})", "synthesize")
        synth_res = self.worker_manager.synthesize(
            installed.target,
            text=sample_text,
            language=canonical_lang,
            voice=worker_voice,
            out_path=preview_wav,
            params=profile.style_params,
            seed=seed,
            ctx=ctx,
        )

        ctx.checkpoint()
        if not preview_wav.is_file():
            raise SkaldError(
                "internal",
                "Worker did not write preview audio.",
                details={"preview_path": str(preview_wav)},
            )
        try:
            info = sf.info(str(preview_wav))
        except sf.SoundFileError as exc:
            raise SkaldError(
                "internal",
                f"Rendered preview WAV is unreadable: {exc}",
                details={"preview_path": str(preview_wav), "error": str(exc)},
            ) from exc

        duration_s = (
            float(info.frames) / float(info.samplerate)
            if info.samplerate > 0 and info.frames > 0
            else float(synth_res.get("duration_s", 0.0))
        )
        sample_rate = info.samplerate if info.samplerate > 0 else int(synth_res["sample_rate"])
        if info.channels != 1 or duration_s <= 0.0:
            raise SkaldError(
                "internal",
                "Rendered preview WAV has invalid channels or zero duration.",
                details={"channels": info.channels, "duration_s": duration_s},
            )

        cps = compute_chars_per_second(sample_text, duration_s)
        calibration = VoiceCalibration(
            language=canonical_lang,
            chars_per_second=cps,
            sample_text=sample_text,
        )

        with self._lock:
            profile_path = vdir / "voice.json"
            if not vdir.is_dir() or not profile_path.is_file():
                preview_wav.unlink(missing_ok=True)
                raise _invalid_params(
                    "voice_id",
                    f"Voice {voice_id!r} no longer exists.",
                    hint="The voice profile was deleted while the preview was running.",
                )
            latest_profile = VoiceProfile.model_validate_json(
                profile_path.read_text(encoding="utf-8")
            )
            updated_profile = latest_profile.model_copy(update={"calibration": calibration})
            atomic_write_json(profile_path, updated_profile.model_dump(mode="json"))

        ctx.progress(1.0, "Voice preview complete", "done")
        return VoicePreviewResult(
            voice_id=updated_profile.id,
            language=canonical_lang,
            preview_path=str(preview_wav),
            sample_rate=sample_rate,
            duration_s=duration_s,
            calibration=calibration,
            profile=updated_profile,
        )

    def submit_preview(
        self,
        job_manager: JobManager,
        *,
        voice_id: str,
        language: str,
        seed: int = DEFAULT_PREVIEW_SEED,
    ) -> str:
        """Validate params synchronously (-32602 on invalid input) and submit ``voices.preview``."""
        _profile, _vdir, _lang, _sample, installed = self.validate_preview_request(
            voice_id, language
        )
        return job_manager.submit(
            "voices.preview",
            self.preview_voice,
            voice_id=voice_id,
            language=language,
            seed=seed,
            _installed=installed,
        )
