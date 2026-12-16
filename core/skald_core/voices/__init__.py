"""Voice library, clone reference import, presets caching, and preview calibration."""

from skald_core.voices.library import (
    CLONE_SILENCE_THRESHOLD_DB,
    CLONE_TARGET_LRA,
    CLONE_TARGET_LUFS,
    CLONE_TARGET_TRUE_PEAK_DB,
    CONSENT_STATEMENT,
    DEFAULT_CLONE_MAX_SECONDS,
    DEFAULT_CLONE_MIN_SECONDS,
    DEFAULT_PREVIEW_SEED,
    FFMPEG_CLONE_TIMEOUT_S,
    VOICE_ID_RE,
    VoiceLibrary,
    prepare_clone_reference,
    presets_cache_dir,
    validate_local_audio_file,
    validate_voice_id,
    voices_root_dir,
)
from skald_core.voices.samples import (
    PREVIEW_SAMPLES,
    compute_chars_per_second,
    count_calibration_chars,
    get_preview_sample,
)

__all__ = [
    "CLONE_SILENCE_THRESHOLD_DB",
    "CLONE_TARGET_LRA",
    "CLONE_TARGET_LUFS",
    "CLONE_TARGET_TRUE_PEAK_DB",
    "CONSENT_STATEMENT",
    "DEFAULT_CLONE_MAX_SECONDS",
    "DEFAULT_CLONE_MIN_SECONDS",
    "DEFAULT_PREVIEW_SEED",
    "FFMPEG_CLONE_TIMEOUT_S",
    "PREVIEW_SAMPLES",
    "VOICE_ID_RE",
    "VoiceLibrary",
    "compute_chars_per_second",
    "count_calibration_chars",
    "get_preview_sample",
    "prepare_clone_reference",
    "presets_cache_dir",
    "validate_local_audio_file",
    "validate_voice_id",
    "voices_root_dir",
]
