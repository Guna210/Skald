"""Shared audio quality checks and helpers."""

from skald_core.audio.qc import (
    CLIP_FULL_SCALE,
    MAX_CLIPPED_FRACTION,
    MAX_DURATION_RATIO,
    MAX_INTERNAL_SILENCE_S,
    MIN_DURATION_RATIO,
    SILENCE_FRAME_S,
    SILENCE_THRESHOLD_DBFS,
    check_audio_qc,
    check_wav_qc,
)

__all__ = [
    "CLIP_FULL_SCALE",
    "MAX_CLIPPED_FRACTION",
    "MAX_DURATION_RATIO",
    "MAX_INTERNAL_SILENCE_S",
    "MIN_DURATION_RATIO",
    "SILENCE_FRAME_S",
    "SILENCE_THRESHOLD_DBFS",
    "check_audio_qc",
    "check_wav_qc",
]
