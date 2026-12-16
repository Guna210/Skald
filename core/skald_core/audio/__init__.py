"""Shared audio quality checks and ffmpeg helpers."""

from skald_core.audio.ffmpeg import (
    FFMPEG_BIN_BY_PLATFORM,
    require_ffmpeg_path,
    resolve_ffmpeg_path,
    run_ffmpeg,
)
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
    "FFMPEG_BIN_BY_PLATFORM",
    "MAX_CLIPPED_FRACTION",
    "MAX_DURATION_RATIO",
    "MAX_INTERNAL_SILENCE_S",
    "MIN_DURATION_RATIO",
    "SILENCE_FRAME_S",
    "SILENCE_THRESHOLD_DBFS",
    "check_audio_qc",
    "check_wav_qc",
    "require_ffmpeg_path",
    "resolve_ffmpeg_path",
    "run_ffmpeg",
]
