"""Shared C1.4 per-chunk audio quality checks (reused by T04.2 verification and T05.5 render)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import numpy.typing as npt
import soundfile as sf  # type: ignore[import-untyped]

from skald_core.schemas.models import QcResult

MIN_DURATION_RATIO = 0.5
MAX_DURATION_RATIO = 2.0
MAX_INTERNAL_SILENCE_S = 2.0
SILENCE_THRESHOLD_DBFS = -50.0
SILENCE_FRAME_S = 0.02
MAX_CLIPPED_FRACTION = 0.001
# Detects both PCM_16 full scale (+32767 -> 0.9999695, -32768 -> -1.0) and float32 +/-1.0.
CLIP_FULL_SCALE = 32766.5 / 32768.0


def _frame_rms(arr: npt.NDArray[np.float32], frame_samples: int) -> npt.NDArray[np.float64]:
    n_full = arr.size // frame_samples
    parts: list[npt.NDArray[np.float64]] = []
    if n_full > 0:
        blocks = np.square(arr[: n_full * frame_samples], dtype=np.float64).reshape(
            n_full, frame_samples
        )
        parts.append(np.sqrt(np.mean(blocks, axis=1)))
    rem = arr.size % frame_samples
    if rem > 0:
        tail = np.square(arr[n_full * frame_samples :], dtype=np.float64)
        parts.append(np.array([float(np.sqrt(np.mean(tail)))], dtype=np.float64))
    return np.concatenate(parts) if len(parts) > 1 else parts[0]


def check_audio_qc(
    samples: npt.ArrayLike,
    sample_rate: int,
    *,
    char_count: int | None = None,
    reference_cps: float | None = None,
    min_duration_ratio: float = MIN_DURATION_RATIO,
    max_duration_ratio: float = MAX_DURATION_RATIO,
    max_internal_silence_s: float = MAX_INTERNAL_SILENCE_S,
    silence_threshold_dbfs: float = SILENCE_THRESHOLD_DBFS,
    max_clipped_fraction: float = MAX_CLIPPED_FRACTION,
) -> QcResult:
    """Run C1.4 quality checks on decoded audio samples."""
    arr = np.asarray(samples, dtype=np.float32)
    if arr.ndim == 2:
        if arr.shape[1] == 0:
            arr = np.empty(0, dtype=np.float32)
        else:
            arr = np.mean(arr, axis=1, dtype=np.float32)
    elif arr.ndim > 2:
        raise ValueError(f"Expected 1-D or 2-D audio array, got shape {arr.shape}")

    if sample_rate <= 0 or arr.size == 0 or not bool(np.all(np.isfinite(arr))):
        duration_s = float(arr.size / sample_rate) if (sample_rate > 0 and arr.size > 0) else 0.0
        return QcResult(
            duration_s=duration_s,
            empty_or_nan=True,
            passed=False,
            reasons=["empty_or_nan"],
        )

    duration_s = float(arr.size) / float(sample_rate)
    reasons: list[str] = []

    expected_duration_s: float | None = None
    duration_ratio: float | None = None
    if (
        char_count is not None
        and reference_cps is not None
        and char_count > 0
        and reference_cps > 0.0
    ):
        expected_duration_s = float(char_count) / float(reference_cps)
        duration_ratio = duration_s / expected_duration_s
        if duration_ratio < min_duration_ratio or duration_ratio > max_duration_ratio:
            reasons.append("duration_ratio")

    frame_samples = max(1, int(round(float(sample_rate) * SILENCE_FRAME_S)))
    frame_duration_s = float(frame_samples) / float(sample_rate)
    rms = _frame_rms(arr, frame_samples)
    threshold_amp = 10.0 ** (silence_threshold_dbfs / 20.0)
    active = np.flatnonzero(rms >= threshold_amp)

    if active.size == 0:
        max_silence_s = duration_s
        reasons.append("internal_silence" if duration_s > max_internal_silence_s else "all_silent")
    else:
        first_active = int(active[0])
        last_active = int(active[-1])
        longest_run = 0
        current_run = 0
        for idx in range(first_active + 1, last_active):
            if rms[idx] < threshold_amp:
                current_run += 1
                if current_run > longest_run:
                    longest_run = current_run
            else:
                current_run = 0
        max_silence_s = float(longest_run) * frame_duration_s
        if max_silence_s > max_internal_silence_s:
            reasons.append("internal_silence")

    clipped_fraction = float(np.mean(np.abs(arr) >= CLIP_FULL_SCALE))
    if clipped_fraction >= max_clipped_fraction:
        reasons.append("clipping")

    return QcResult(
        duration_s=duration_s,
        expected_duration_s=expected_duration_s,
        duration_ratio=duration_ratio,
        max_silence_s=max_silence_s,
        clipped_fraction=clipped_fraction,
        empty_or_nan=False,
        passed=not reasons,
        reasons=reasons,
    )


def check_wav_qc(
    wav_path: Path,
    *,
    char_count: int | None = None,
    reference_cps: float | None = None,
    min_duration_ratio: float = MIN_DURATION_RATIO,
    max_duration_ratio: float = MAX_DURATION_RATIO,
    max_internal_silence_s: float = MAX_INTERNAL_SILENCE_S,
    silence_threshold_dbfs: float = SILENCE_THRESHOLD_DBFS,
    max_clipped_fraction: float = MAX_CLIPPED_FRACTION,
) -> QcResult:
    """Read a WAV file and run C1.4 quality checks."""
    if not wav_path.is_file():
        raise FileNotFoundError(f"WAV file not found: {wav_path}")
    if wav_path.stat().st_size == 0:
        return QcResult(
            duration_s=0.0,
            empty_or_nan=True,
            passed=False,
            reasons=["empty_or_nan"],
        )
    samples, sample_rate = sf.read(str(wav_path), dtype="float32", always_2d=False)
    return check_audio_qc(
        samples,
        int(sample_rate),
        char_count=char_count,
        reference_cps=reference_cps,
        min_duration_ratio=min_duration_ratio,
        max_duration_ratio=max_duration_ratio,
        max_internal_silence_s=max_internal_silence_s,
        silence_threshold_dbfs=silence_threshold_dbfs,
        max_clipped_fraction=max_clipped_fraction,
    )
