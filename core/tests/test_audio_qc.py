"""Unit tests for shared C1.4 audio quality checks."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf  # type: ignore[import-untyped]

from skald_core.audio.qc import check_audio_qc, check_wav_qc

_SR = 24000


def _sine(duration_s: float, *, amp: float = 0.25, freq: float = 220.0) -> np.ndarray:
    t = np.arange(int(round(duration_s * _SR)), dtype=np.float32) / float(_SR)
    return (amp * np.sin(2.0 * np.pi * freq * t)).astype(np.float32)


def test_clean_audio_passes_with_duration_ratio() -> None:
    audio = _sine(2.0)
    res = check_audio_qc(audio, _SR, char_count=30, reference_cps=15.0)
    assert res.passed is True
    assert res.reasons == []
    assert res.empty_or_nan is False
    assert res.duration_s == pytest.approx(2.0, abs=1e-4)
    assert res.expected_duration_s == pytest.approx(2.0, abs=1e-4)
    assert res.duration_ratio == pytest.approx(1.0, abs=1e-4)
    assert res.max_silence_s == 0.0
    assert res.clipped_fraction == 0.0


def test_empty_nan_inf_and_invalid_rate_fail() -> None:
    for bad in (
        np.array([], dtype=np.float32),
        np.array([0.1, np.nan, 0.2], dtype=np.float32),
        np.array([0.1, np.inf, 0.2], dtype=np.float32),
        np.array([0.1, -np.inf, 0.2], dtype=np.float32),
    ):
        res = check_audio_qc(bad, _SR)
        assert res.passed is False
        assert res.empty_or_nan is True
        assert res.reasons == ["empty_or_nan"]

    res_sr = check_audio_qc(_sine(0.5), 0)
    assert res_sr.passed is False
    assert res_sr.empty_or_nan is True
    assert res_sr.reasons == ["empty_or_nan"]


def test_duration_ratio_band() -> None:
    # Expected = 30 / 15 = 2.0 s. Band is [0.5, 2.0] -> [1.0 s, 4.0 s].
    ok_low = check_audio_qc(_sine(1.0), _SR, char_count=30, reference_cps=15.0)
    assert ok_low.passed is True
    ok_high = check_audio_qc(_sine(4.0), _SR, char_count=30, reference_cps=15.0)
    assert ok_high.passed is True

    too_short = check_audio_qc(_sine(0.95), _SR, char_count=30, reference_cps=15.0)
    assert too_short.passed is False
    assert "duration_ratio" in too_short.reasons
    assert too_short.duration_ratio == pytest.approx(0.475, abs=1e-3)

    too_long = check_audio_qc(_sine(4.10), _SR, char_count=30, reference_cps=15.0)
    assert too_long.passed is False
    assert "duration_ratio" in too_long.reasons
    assert too_long.duration_ratio == pytest.approx(2.05, abs=1e-3)


def test_internal_silence_vs_leading_trailing_and_all_silent() -> None:
    lead_sil = np.zeros(int(2.5 * _SR), dtype=np.float32)
    trail_sil = np.zeros(int(2.5 * _SR), dtype=np.float32)
    speech = _sine(0.5)

    # Leading/trailing silence alone does not trigger internal_silence.
    edges_only = np.concatenate([lead_sil, speech, trail_sil])
    res_edges = check_audio_qc(edges_only, _SR)
    assert res_edges.passed is True
    assert res_edges.max_silence_s == 0.0

    # Short internal silence (<= 2.0 s) passes; very quiet noise below -50 dBFS (> 2.0 s) fails.
    ok_gap = np.concatenate([speech, np.zeros(int(1.8 * _SR), dtype=np.float32), speech])
    res_ok_gap = check_audio_qc(ok_gap, _SR)
    assert res_ok_gap.passed is True
    assert res_ok_gap.max_silence_s == pytest.approx(1.8, abs=0.05)

    quiet_hum = _sine(2.2, amp=0.001)  # ~ -63 dBFS RMS, below -50 dBFS
    bad_gap = np.concatenate([speech, quiet_hum, speech])
    res_bad_gap = check_audio_qc(bad_gap, _SR)
    assert res_bad_gap.passed is False
    assert "internal_silence" in res_bad_gap.reasons
    assert res_bad_gap.max_silence_s > 2.0

    # All-silent audio fails whether short or long.
    all_sil_short = check_audio_qc(np.zeros(int(1.0 * _SR), dtype=np.float32), _SR)
    assert all_sil_short.passed is False
    assert "all_silent" in all_sil_short.reasons

    all_sil_long = check_audio_qc(np.zeros(int(2.5 * _SR), dtype=np.float32), _SR)
    assert all_sil_long.passed is False
    assert "internal_silence" in all_sil_long.reasons


def test_clipping_threshold_and_pcm16_wav_roundtrip(tmp_path: Path) -> None:
    # 10,000 samples: 9 samples clipped (0.09% < 0.1%) passes; 10 samples (0.10% >= 0.1%) fails.
    base = _sine(10000 / _SR, amp=0.25)
    below = base.copy()
    below[:9] = 1.0
    assert check_audio_qc(below, _SR).passed is True

    at_limit = base.copy()
    at_limit[:10] = 1.0
    res_clip = check_audio_qc(at_limit, _SR)
    assert res_clip.passed is False
    assert "clipping" in res_clip.reasons
    assert res_clip.clipped_fraction == pytest.approx(0.001, abs=1e-6)

    # PCM_16 positive +32767 reads back as 32767/32768 < 1.0; QC must still catch it.
    wav_path = tmp_path / "clipped_pcm16.wav"
    sf.write(wav_path, at_limit, _SR, subtype="PCM_16")
    res_wav = check_wav_qc(wav_path)
    assert res_wav.passed is False
    assert "clipping" in res_wav.reasons
    assert res_wav.clipped_fraction >= 0.001

    empty_wav = tmp_path / "empty.wav"
    empty_wav.write_bytes(b"")
    res_empty = check_wav_qc(empty_wav)
    assert res_empty.passed is False
    assert res_empty.empty_or_nan is True
