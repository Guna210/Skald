"""Unit, ffmpeg-conversion, caching, and RPC integration tests for `skald_core.voices`."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import soundfile as sf  # type: ignore[import-untyped]
from pydantic import BaseModel
from skald_worker.adapters.fake import FakeAdapter
from skald_worker.adapters.kokoro import KokoroAdapter

from skald_core.audio.ffmpeg import resolve_ffmpeg_path, run_ffmpeg
from skald_core.jobs import JobManager
from skald_core.models.installer import COMPLETE_MARKER_FILENAME
from skald_core.rpc import INVALID_PARAMS, RpcServer, SkaldError
from skald_core.rpc.methods import register_all
from skald_core.voices import (
    CONSENT_STATEMENT,
    MAX_CLONE_FILE_BYTES,
    PRESET_FAILURE_RETRY_SECONDS,
    PREVIEW_SAMPLES,
    VOICE_ID_RE,
    VoiceLibrary,
    compute_chars_per_second,
    count_calibration_chars,
    get_preview_sample,
    presets_cache_dir,
    validate_local_audio_file,
    voices_root_dir,
)
from skald_core.voices.library import _check_params_schema, _parse_loudnorm_stats
from skald_core.workers import WorkerManager

_REPO_ROOT = Path(__file__).resolve().parents[2]
_VALID_HF_REF = "0123456789abcdef0123456789abcdef01234567"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class _RecordingNotifier:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.finished: dict[str, threading.Event] = {}

    def __call__(self, method: str, params: BaseModel | dict[str, Any]) -> None:
        payload = params.model_dump(mode="json") if isinstance(params, BaseModel) else dict(params)
        with self._lock:
            self.events.append((method, payload))
            if method == "job.finished":
                self.finished.setdefault(payload["job_id"], threading.Event()).set()

    def wait_finished(self, job_id: str, timeout: float = 15.0) -> dict[str, Any]:
        with self._lock:
            ev = self.finished.setdefault(job_id, threading.Event())
        assert ev.wait(timeout=timeout), f"Timed out waiting for job {job_id}"
        with self._lock:
            matches = [p for m, p in self.events if m == "job.finished" and p["job_id"] == job_id]
        assert len(matches) == 1
        return matches[0]


@pytest.fixture(autouse=True)
def _isolated_voice_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    data_dir = tmp_path / "userdata"
    storage_dir = tmp_path / "storage"
    data_dir.mkdir(parents=True, exist_ok=True)
    storage_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SKALD_DATA_DIR", str(data_dir))
    monkeypatch.setenv("SKALD_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("SKALD_VENDOR", str(_REPO_ROOT / "vendor"))
    monkeypatch.delenv("SKALD_FFMPEG", raising=False)
    return {"data_dir": data_dir, "storage_dir": storage_dir}


def _require_vendored_ffmpeg() -> Path:
    ffmpeg_path = resolve_ffmpeg_path()
    if ffmpeg_path is None or not ffmpeg_path.is_file():
        if os.environ.get("CI") == "true":
            pytest.fail(f"Expected vendored ffmpeg in CI, got {ffmpeg_path}")
        pytest.skip("Vendored ffmpeg not installed locally; run scripts/setup.sh")
    return ffmpeg_path


def _write_fake_catalog(
    data_dir: Path,
    *,
    models: list[dict[str, Any]] | None = None,
) -> Path:
    default_models = [
        {
            "id": "fake-tts",
            "name": "Fake TTS",
            "status": "active",
            "family_adapter": "fake",
            "pack": None,
            "summary": "Deterministic fake adapter for tests.",
            "license": {
                "name": "Apache-2.0",
                "url": "https://example.com/license",
                "commercial": True,
                "acknowledgement": None,
            },
            "languages": list(FakeAdapter.languages),
            "capabilities": ["presets", "blend", "clone", "design", "speed", "style"],
            "hardware": {"cpu": {"min_ram_gb": 1.0, "rtf_reference": 0.1}, "cuda": None},
            "notes": {"watermark": None},
            "checkpoints": [
                {
                    "id": "default",
                    "max_chars": 500,
                    "default_revision": "r1",
                    "revisions": [
                        {
                            "id": "r1",
                            "bundled": False,
                            "min_adapter_version": "0.1.0",
                            "source": {
                                "host": "huggingface",
                                "repo": "example/fake-tts",
                                "ref": _VALID_HF_REF,
                            },
                            "files": [
                                {
                                    "path": "model.onnx",
                                    "format": "onnx",
                                    "size": 4,
                                    "sha256": _sha256_bytes(b"fake"),
                                    "approved_exception": None,
                                }
                            ],
                            "changelog": "Initial test revision.",
                        }
                    ],
                }
            ],
        }
    ]
    payload = {
        "schema_version": 1,
        "min_app_version": "0.1.0",
        "updated_at": "2026-12-15",
        "models": default_models if models is None else models,
    }
    data_dir.mkdir(parents=True, exist_ok=True)
    cache_path = data_dir / "catalog.cache.json"
    cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return cache_path


def _mark_installed(
    storage_dir: Path,
    model_id: str = "fake-tts",
    checkpoint_id: str = "default",
    revision_id: str = "r1",
) -> Path:
    rev_dir = storage_dir / "models" / model_id / checkpoint_id / revision_id
    rev_dir.mkdir(parents=True, exist_ok=True)
    (rev_dir / "model.onnx").write_bytes(b"fake")
    (rev_dir / COMPLETE_MARKER_FILENAME).write_text(
        json.dumps(
            {"files": {"model.onnx": _sha256_bytes(b"fake")}, "installed_at": "2026-12-15Z"}
        ),
        encoding="utf-8",
    )
    return rev_dir


def _write_adapters_file(path: Path, versions: dict[str, str]) -> Path:
    path.write_text(f"ADAPTER_VERSIONS = {versions!r}\n", encoding="utf-8")
    return path


def _make_sine_wav(
    path: Path,
    *,
    sample_rate: int = 48000,
    channels: int = 1,
    leading_silence_s: float = 0.0,
    trailing_silence_s: float = 0.0,
    segments: list[tuple[float, float, float]] | None = None,
) -> Path:
    """Write a synthetic PCM_16 WAV from (duration_s, freq_hz, amplitude) segments."""
    parts: list[np.ndarray[Any, np.dtype[np.float32]]] = []
    if leading_silence_s > 0.0:
        parts.append(np.zeros(int(round(leading_silence_s * sample_rate)), dtype=np.float32))
    for dur_s, freq_hz, amp in segments or [(6.0, 440.0, 0.05)]:
        n = int(round(dur_s * sample_rate))
        if amp <= 0.0 or freq_hz <= 0.0:
            parts.append(np.zeros(n, dtype=np.float32))
        else:
            t = np.arange(n, dtype=np.float64) / float(sample_rate)
            wave = amp * np.sin(2.0 * np.pi * freq_hz * t)
            parts.append(np.asarray(wave, dtype=np.float32))
    if trailing_silence_s > 0.0:
        parts.append(np.zeros(int(round(trailing_silence_s * sample_rate)), dtype=np.float32))

    mono = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
    audio = mono if channels == 1 else np.column_stack([mono] * channels)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), audio, sample_rate, subtype="PCM_16", format="WAV")
    return path


def _make_rpc_stack(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    adapter_versions: dict[str, str] | None = None,
    models: list[dict[str, Any]] | None = None,
    install_fake: bool = True,
) -> tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path]:
    data_dir = tmp_path / "userdata"
    storage_dir = tmp_path / "storage"
    _write_fake_catalog(data_dir, models=models)
    if install_fake:
        _mark_installed(storage_dir)

    adapters_file = _write_adapters_file(
        tmp_path / "fake_adapters.py",
        {"fake": "0.1.0", "kokoro": "0.1.0"} if adapter_versions is None else adapter_versions,
    )
    monkeypatch.setattr("skald_core.catalog.client.get_adapters_path", lambda: adapters_file)

    notifier = _RecordingNotifier()
    jm = JobManager(max_workers=2, notify_fn=notifier)
    wm = WorkerManager()
    server = RpcServer(stdin=sys.stdin.buffer, stdout=sys.stdout.buffer)
    register_all(server, job_manager=jm, worker_manager=wm)
    return server, jm, wm, notifier, data_dir, storage_dir


@pytest.fixture
def rpc_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path]]:
    server, jm, wm, notifier, data_dir, storage_dir = _make_rpc_stack(tmp_path, monkeypatch)
    try:
        yield server, jm, wm, notifier, data_dir, storage_dir
    finally:
        jm.shutdown(timeout=3.0)
        wm.shutdown(timeout_s=3.0)


def _rpc_call(server: RpcServer, req_id: int, method: str, params: Any = None) -> dict[str, Any]:
    req: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        req["params"] = params
    resp = server.handle_line(json.dumps(req))
    assert resp is not None
    return resp


def test_end_to_end_fake_adapter_preset_blend_clone_preview_delete(
    rpc_env: tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path],
    tmp_path: Path,
) -> None:
    _require_vendored_ffmpeg()
    server, _jm, _wm, notifier, data_dir, _storage_dir = rpc_env

    # 1. Create a preset voice profile.
    preset_resp = _rpc_call(
        server,
        1,
        "voices.create",
        {
            "name": "Fake Narrator Profile",
            "model_id": "fake-tts",
            "checkpoint_id": "default",
            "spec": {"kind": "preset", "id": "fake_narrator"},
            "style_params": {"speed": 1.0, "pitch_shift": 0.0},
        },
    )
    assert "result" in preset_resp, preset_resp
    preset_prof = preset_resp["result"]
    assert VOICE_ID_RE.fullmatch(preset_prof["id"])
    assert preset_prof["consent"] is None
    assert preset_prof["reference_sha256"] is None
    assert (data_dir / "voices" / preset_prof["id"] / "voice.json").is_file()

    # 2. Create a blend voice profile.
    blend_resp = _rpc_call(
        server,
        2,
        "voices.create",
        {
            "name": "Alice Bob Blend",
            "model_id": "fake-tts",
            "checkpoint_id": "default",
            "spec": {
                "kind": "blend",
                "parts": [
                    {"id": "fake_alice", "weight": 0.7},
                    {"id": "fake_bob", "weight": 0.3},
                ],
            },
            "style_params": {"speed": 2.0},
        },
    )
    assert "result" in blend_resp, blend_resp
    blend_prof = blend_resp["result"]
    assert VOICE_ID_RE.fullmatch(blend_prof["id"])

    # 3. Create a clone voice profile from a local fixture WAV with consent=True.
    raw_clip = _make_sine_wav(
        tmp_path / "source_clip.wav",
        sample_rate=44100,
        channels=1,
        leading_silence_s=0.5,
        segments=[(7.0, 330.0, 0.08)],
        trailing_silence_s=0.5,
    )
    clone_resp = _rpc_call(
        server,
        3,
        "voices.create",
        {
            "name": "Cloned Voice",
            "model_id": "fake-tts",
            "checkpoint_id": "default",
            "spec": {
                "kind": "clone",
                "reference_wav": str(raw_clip),
                "reference_text": "Sample reference line.",
            },
            "consent": True,
        },
    )
    assert "result" in clone_resp, clone_resp
    clone_prof = clone_resp["result"]
    clone_id = clone_prof["id"]
    assert VOICE_ID_RE.fullmatch(clone_id)
    assert clone_prof["spec"]["reference_wav"] == f"voices/{clone_id}/reference.wav"
    ref_wav_path = data_dir / "voices" / clone_id / "reference.wav"
    assert ref_wav_path.is_file()
    assert clone_prof["reference_sha256"] == _sha256_bytes(ref_wav_path.read_bytes())
    assert clone_prof["consent"]["granted"] is True
    assert clone_prof["consent"]["statement"] == CONSENT_STATEMENT
    datetime.fromisoformat(clone_prof["consent"]["at"].replace("Z", "+00:00"))

    # 4. Preview all three voices with fixed seed and verify calibration + preview.wav.
    expected_languages = {
        preset_prof["id"]: "en",
        blend_prof["id"]: "en-gb",
        clone_prof["id"]: "fr",
    }
    for req_id, prof in enumerate((preset_prof, blend_prof, clone_prof), start=10):
        vid = prof["id"]
        lang = expected_languages[vid]
        prev_resp = _rpc_call(
            server,
            req_id,
            "voices.preview",
            {"voice_id": vid, "language": lang, "seed": 42},
        )
        assert "result" in prev_resp, prev_resp
        job_id = prev_resp["result"]["job_id"]
        finished = notifier.wait_finished(job_id)
        assert finished["status"] == "succeeded", finished
        result = finished["result"]
        preview_wav = data_dir / "voices" / vid / "preview.wav"
        assert Path(result["preview_path"]) == preview_wav
        assert preview_wav.is_file()
        info = sf.info(str(preview_wav))
        assert info.channels == 1
        assert info.samplerate == 24000
        assert info.frames > 0
        assert result["calibration"]["language"] == lang
        assert result["calibration"]["sample_text"] == PREVIEW_SAMPLES[lang]
        expected_cps = count_calibration_chars(PREVIEW_SAMPLES[lang]) / (
            info.frames / info.samplerate
        )
        assert result["calibration"]["chars_per_second"] == pytest.approx(expected_cps)
        saved = json.loads((data_dir / "voices" / vid / "voice.json").read_text(encoding="utf-8"))
        assert saved["calibration"] == result["calibration"]

    # 5. voices.list returns all three profiles plus FakeAdapter's preset voices.
    list_resp = _rpc_call(server, 20, "voices.list")
    assert "result" in list_resp, list_resp
    listed = list_resp["result"]
    listed_ids = {p["id"] for p in listed["profiles"]}
    assert listed_ids == {preset_prof["id"], blend_prof["id"], clone_prof["id"]}
    preset_ids = {p["id"] for p in listed["presets"]}
    assert preset_ids == {"fake_narrator", "fake_alice", "fake_bob"}

    # 6. voices.delete removes the folder; unknown ids return -32602.
    del_resp = _rpc_call(server, 21, "voices.delete", {"voice_id": blend_prof["id"]})
    assert del_resp["result"] == {"id": blend_prof["id"], "deleted": True}
    assert not (data_dir / "voices" / blend_prof["id"]).exists()

    for req_id, bad_id in enumerate(
        (blend_prof["id"], "v_00000000", "presets", "../escape"), start=30
    ):
        err_resp = _rpc_call(server, req_id, "voices.delete", {"voice_id": bad_id})
        assert err_resp["error"]["code"] == INVALID_PARAMS


def test_ffmpeg_clone_conversion_trimming_loudnorm_and_limits(
    rpc_env: tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path],
    tmp_path: Path,
) -> None:
    ffmpeg_path = _require_vendored_ffmpeg()
    server, _jm, _wm, _notifier, data_dir, _storage_dir = rpc_env

    # Stereo 48 kHz fixture with 2s leading silence, 4s tone + 0.5s internal pause + 3.5s tone,
    # and 2s trailing silence -> 12s raw, 8.0s after trimming leading/trailing silence.
    # Also test spaces & non-ASCII in the source path.
    clip_path = _make_sine_wav(
        tmp_path / "spaced dir" / "voix café.wav",
        sample_rate=48000,
        channels=2,
        leading_silence_s=2.0,
        segments=[
            (4.0, 320.0, 0.04),
            (0.5, 0.0, 0.0),
            (3.5, 480.0, 0.04),
        ],
        trailing_silence_s=2.0,
    )
    ok_resp = _rpc_call(
        server,
        1,
        "voices.create",
        {
            "name": "Trimmed Normalized Clone",
            "model_id": "fake-tts",
            "checkpoint_id": "default",
            "spec": {"kind": "clone", "reference_wav": str(clip_path)},
            "consent": True,
        },
    )
    assert "result" in ok_resp, ok_resp
    prof = ok_resp["result"]
    ref_wav = data_dir / "voices" / prof["id"] / "reference.wav"
    assert ref_wav.is_file()
    assert prof["reference_sha256"] == _sha256_bytes(ref_wav.read_bytes())

    info = sf.info(str(ref_wav))
    assert info.format == "WAV"
    assert info.subtype == "PCM_16"
    assert info.channels == 1
    assert info.samplerate == 24000
    duration_s = info.frames / info.samplerate
    # Internal 0.5s pause preserved, leading/trailing 2s silences trimmed -> ~8.0s.
    assert 7.7 <= duration_s <= 8.3

    # Verify loudness with ffmpeg loudnorm measurement: -18 LUFS +/- 1.0 LU, <= -2.8 dBTP.
    measure = run_ffmpeg(
        [
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "info",
            "-i",
            str(ref_wav),
            "-af",
            "loudnorm=I=-18:TP=-3:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ],
        ffmpeg_path=ffmpeg_path,
    )
    stats = _parse_loudnorm_stats(measure.stderr)
    assert abs(stats["input_i"] - (-18.0)) <= 1.0, stats
    assert stats["input_tp"] <= -2.8, stats

    # Too-short raw clip (3s < 5s) -> rejected, nothing written.
    short_raw = _make_sine_wav(
        tmp_path / "too_short_raw.wav",
        sample_rate=24000,
        segments=[(3.0, 440.0, 0.08)],
    )
    # Too-short AFTER trimming (2s silence + 3s tone + 2s silence = 7s raw -> 3s trimmed).
    short_trimmed = _make_sine_wav(
        tmp_path / "too_short_after_trim.wav",
        sample_rate=24000,
        leading_silence_s=2.0,
        segments=[(3.0, 440.0, 0.08)],
        trailing_silence_s=2.0,
    )
    # Too-long clip (32s > 30s).
    too_long = _make_sine_wav(
        tmp_path / "too_long.wav",
        sample_rate=24000,
        segments=[(32.0, 440.0, 0.08)],
    )
    # All-silence clip (10s zeros).
    all_silence = _make_sine_wav(
        tmp_path / "all_silence.wav",
        sample_rate=24000,
        segments=[(10.0, 0.0, 0.0)],
    )
    # Corrupt file.
    corrupt_wav = tmp_path / "corrupt.wav"
    corrupt_wav.write_bytes(b"not a valid audio file at all")

    voices_before = set(p.name for p in (data_dir / "voices").iterdir())
    for idx, (bad_path, expected_kind) in enumerate(
        [
            (short_raw, "unsupported_format"),
            (short_trimmed, "unsupported_format"),
            (too_long, "unsupported_format"),
            (all_silence, "unsupported_format"),
            (corrupt_wav, "ffmpeg_failed"),
        ],
        start=10,
    ):
        bad_resp = _rpc_call(
            server,
            idx,
            "voices.create",
            {
                "name": f"Bad Clip {idx}",
                "model_id": "fake-tts",
                "checkpoint_id": "default",
                "spec": {"kind": "clone", "reference_wav": str(bad_path)},
                "consent": True,
            },
        )
        assert bad_resp["error"]["data"]["kind"] == expected_kind
        assert set(p.name for p in (data_dir / "voices").iterdir()) == voices_before


def test_clone_respects_custom_adapter_clone_reference_and_rejects_non_clone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _require_vendored_ffmpeg()
    data_dir = tmp_path / "userdata"
    storage_dir = tmp_path / "storage"
    _write_fake_catalog(
        data_dir,
        models=[
            {
                "id": "custom-clone",
                "name": "Custom Clone",
                "status": "active",
                "family_adapter": "fake",
                "pack": None,
                "summary": "Custom clone_reference bounds test.",
                "license": {
                    "name": "Apache-2.0",
                    "url": "https://example.com/license",
                    "commercial": True,
                    "acknowledgement": None,
                },
                "languages": ["en"],
                "capabilities": ["presets", "clone"],
                "hardware": {"cpu": {"min_ram_gb": 1.0, "rtf_reference": 0.1}, "cuda": None},
                "notes": {"watermark": None},
                "checkpoints": [
                    {
                        "id": "cp1",
                        "max_chars": 500,
                        "default_revision": "r1",
                        "revisions": [
                            {
                                "id": "r1",
                                "bundled": False,
                                "min_adapter_version": "0.1.0",
                                "source": {
                                    "host": "huggingface",
                                    "repo": "example/custom",
                                    "ref": _VALID_HF_REF,
                                },
                                "files": [
                                    {
                                        "path": "model.onnx",
                                        "format": "onnx",
                                        "size": 4,
                                        "sha256": _sha256_bytes(b"fake"),
                                        "approved_exception": None,
                                    }
                                ],
                                "changelog": "r1",
                            }
                        ],
                    }
                ],
            },
            {
                "id": "preset-only",
                "name": "Preset Only",
                "status": "active",
                "family_adapter": "fake",
                "pack": None,
                "summary": "No clone capability.",
                "license": {
                    "name": "Apache-2.0",
                    "url": "https://example.com/license",
                    "commercial": True,
                    "acknowledgement": None,
                },
                "languages": ["en"],
                "capabilities": ["presets"],
                "hardware": {"cpu": {"min_ram_gb": 1.0, "rtf_reference": 0.1}, "cuda": None},
                "notes": {"watermark": None},
                "checkpoints": [
                    {
                        "id": "cp1",
                        "max_chars": 500,
                        "default_revision": "r1",
                        "revisions": [
                            {
                                "id": "r1",
                                "bundled": False,
                                "min_adapter_version": "0.1.0",
                                "source": {
                                    "host": "huggingface",
                                    "repo": "example/preset",
                                    "ref": _VALID_HF_REF,
                                },
                                "files": [
                                    {
                                        "path": "model.onnx",
                                        "format": "onnx",
                                        "size": 4,
                                        "sha256": _sha256_bytes(b"fake"),
                                        "approved_exception": None,
                                    }
                                ],
                                "changelog": "r1",
                            }
                        ],
                    }
                ],
            },
        ],
    )
    _mark_installed(storage_dir, "custom-clone", "cp1", "r1")
    _mark_installed(storage_dir, "preset-only", "cp1", "r1")

    clip_3_5s = _make_sine_wav(
        tmp_path / "clip3_5.wav", sample_rate=44100, segments=[(3.5, 440, 0.08)]
    )

    wm = WorkerManager()
    monkeypatch.setattr(
        wm,
        "load",
        lambda _target, **_kw: SimpleNamespace(
            hello={
                "adapter": "fake",
                "capabilities": ["presets", "clone"],
                "clone_reference": {"sample_rate": 16000, "min_seconds": 2.0, "max_seconds": 6.0},
            },
            load={},
            pid=1,
        ),
    )
    lib = VoiceLibrary(
        worker_manager=wm,
        data_dir=data_dir,
        storage_dir=storage_dir,
        adapter_versions={"fake": "0.1.0"},
    )
    try:
        profile = lib.create_voice(
            name="Custom Rate Clone",
            model_id="custom-clone",
            checkpoint_id="cp1",
            spec={"kind": "clone", "reference_wav": str(clip_3_5s)},  # type: ignore[arg-type]
            consent=True,
        )
        ref_info = sf.info(str(data_dir / "voices" / profile.id / "reference.wav"))
        assert ref_info.samplerate == 16000
        assert ref_info.channels == 1

        # Non-clone model refuses clone creation and writes nothing.
        with pytest.raises(SkaldError) as exc_info:
            lib.create_voice(
                name="Disallowed Clone",
                model_id="preset-only",
                checkpoint_id="cp1",
                spec={"kind": "clone", "reference_wav": str(clip_3_5s)},  # type: ignore[arg-type]
                consent=True,
            )
        assert exc_info.value.kind == "unsupported_format"
        assert [
            p.name
            for p in voices_root_dir(data_dir).iterdir()
            if p.is_dir() and VOICE_ID_RE.fullmatch(p.name)
        ] == [profile.id]
    finally:
        wm.shutdown()


def test_checkpoint_capabilities_limit_voices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A family whose checkpoints differ: `voices` has presets only, `base` clones only."""
    data_dir = tmp_path / "userdata"
    storage_dir = tmp_path / "storage"
    cache_path = _write_fake_catalog(data_dir)
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    template = payload["models"][0]["checkpoints"][0]
    payload["models"][0]["checkpoints"] = [
        {**template, "id": "voices", "capabilities": ["presets"]},
        {**template, "id": "base", "capabilities": ["clone"]},
    ]
    cache_path.write_text(json.dumps(payload), encoding="utf-8")
    for checkpoint_id in ("voices", "base"):
        _mark_installed(storage_dir, "fake-tts", checkpoint_id)
    clip = _make_sine_wav(tmp_path / "clip.wav", sample_rate=24000)

    wm = WorkerManager()
    lib = VoiceLibrary(
        worker_manager=wm,
        data_dir=data_dir,
        storage_dir=storage_dir,
        adapter_versions={"fake": "0.1.0"},
    )
    specs: dict[str, tuple[dict[str, Any], bool | None]] = {
        "voices": ({"kind": "clone", "reference_wav": str(clip)}, True),
        "base": ({"kind": "preset", "id": "narrator"}, None),
    }
    try:
        for checkpoint_id, (spec, consent) in specs.items():
            with pytest.raises(SkaldError) as exc_info:
                lib.create_voice(
                    name="Refused",
                    model_id="fake-tts",
                    checkpoint_id=checkpoint_id,
                    spec=spec,  # type: ignore[arg-type]
                    consent=consent,
                )
            assert exc_info.value.code == INVALID_PARAMS
            assert exc_info.value.details[0]["loc"] == ["checkpoint_id"]

        loaded: list[str] = []
        real_load = wm.load

        def _recording_load(target: Any, **kwargs: Any) -> Any:
            loaded.append(target.checkpoint_id)
            return real_load(target, **kwargs)

        monkeypatch.setattr(wm, "load", _recording_load)
        presets = lib.list_voices().presets
        assert presets
        assert {p.checkpoint_id for p in presets} == {"voices"}
        assert loaded == ["voices"]
    finally:
        wm.shutdown()


@pytest.mark.parametrize("checkpoint_id", ["0.6b-customvoice", "0.6b-base", "1.7b-base"])
def test_instruct_refused_on_checkpoints_without_style(tmp_path: Path, checkpoint_id: str) -> None:
    """Qwen3-TTS: `instruct` would save a voice whose every preview and render fails."""
    data_dir, storage_dir = tmp_path / "userdata", tmp_path / "storage"
    catalog = (_REPO_ROOT / "catalog" / "catalog.json").read_text(encoding="utf-8")
    _write_fake_catalog(data_dir).write_text(catalog, encoding="utf-8")
    _mark_installed(storage_dir, "qwen3", checkpoint_id)
    spec: dict[str, Any] = {"kind": "preset", "id": "ryan"}
    if checkpoint_id.endswith("base"):
        clip = _make_sine_wav(tmp_path / "clip.wav", sample_rate=24000)
        spec = {"kind": "clone", "reference_wav": str(clip)}

    wm = WorkerManager()
    lib = VoiceLibrary(
        worker_manager=wm,
        data_dir=data_dir,
        storage_dir=storage_dir,
        adapter_versions={"qwen3": "0.1.0"},
    )
    instruct = {"instruct": "Speak slowly and warmly"}
    try:
        for spec_style, style_params in ((None, instruct), (instruct, None)):
            with pytest.raises(SkaldError) as exc_info:
                lib.create_voice(
                    name="Refused",
                    model_id="qwen3",
                    checkpoint_id=checkpoint_id,
                    spec={**spec, "style": spec_style},  # type: ignore[arg-type]
                    style_params=style_params,
                    consent=True,
                )
            assert exc_info.value.code == INVALID_PARAMS
            assert exc_info.value.details[0]["loc"] == ["style_params"]
            assert "'instruct'" in exc_info.value.message
        assert lib.list_voices().profiles == []

        # 1.7B CustomVoice has "style" (not installed here, so its schema isn't checked).
        profile = lib.create_voice(
            name="Styled",
            model_id="qwen3",
            checkpoint_id="1.7b-customvoice",
            spec={"kind": "preset", "id": "ryan"},  # type: ignore[arg-type]
            style_params=instruct,
        )
        assert profile.style_params == instruct
    finally:
        wm.shutdown()


def test_style_params_checked_against_adapter_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir, storage_dir = tmp_path / "userdata", tmp_path / "storage"
    cache_path = _write_fake_catalog(data_dir)
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    template = payload["models"][0]["checkpoints"][0]
    payload["models"][0]["checkpoints"] = [
        {**template, "id": "styled", "capabilities": ["presets", "style"]},
        {**template, "id": "speed", "capabilities": ["presets", "speed"]},
    ]
    cache_path.write_text(json.dumps(payload), encoding="utf-8")
    for checkpoint_id in ("styled", "speed"):
        _mark_installed(storage_dir, "fake-tts", checkpoint_id)

    wm = WorkerManager()
    loaded: list[str] = []
    real_load = wm.load

    def _recording_load(target: Any, **kwargs: Any) -> Any:
        loaded.append(target.checkpoint_id)
        return real_load(target, **kwargs)

    monkeypatch.setattr(wm, "load", _recording_load)
    lib = VoiceLibrary(
        worker_manager=wm,
        data_dir=data_dir,
        storage_dir=storage_dir,
        adapter_versions={"fake": "0.1.0"},
    )

    def create(checkpoint_id: str, style_params: dict[str, Any]) -> None:
        lib.create_voice(
            name="Voice",
            model_id="fake-tts",
            checkpoint_id=checkpoint_id,
            spec={"kind": "preset", "id": "fake_narrator"},  # type: ignore[arg-type]
            style_params=style_params,
        )

    bad: list[tuple[str, dict[str, Any]]] = [
        ("styled", {"instruct": "Whisper"}),
        ("styled", {"pitch_shift": 12.5}),
        ("styled", {"pitch_shift": -13}),
        ("styled", {"pitch_shift": float("nan")}),
        ("styled", {"pitch_shift": "high"}),
        ("styled", {"pitch_shift": True}),
        ("styled", {"fake_mode": "nope"}),
        ("speed", {"speed": 9}),
        ("speed", {"pitch_shift": 1.0}),
    ]
    try:
        create("styled", {})
        assert loaded == []  # Nothing to check, so no model is loaded.
        for checkpoint_id, style_params in bad:
            with pytest.raises(SkaldError) as exc_info:
                create(checkpoint_id, style_params)
            assert exc_info.value.code == INVALID_PARAMS, style_params
            assert exc_info.value.details[0]["loc"] == ["style_params"]
        create("styled", {"pitch_shift": 12, "fake_mode": "ok"})
        create("speed", {"speed": 2.0})
        assert sorted(loaded) == ["speed", "styled"]  # The schema is cached.
        assert len(lib.list_voices().profiles) == 3
    finally:
        wm.shutdown()


def test_params_schema_limits_text_length() -> None:
    schema = {"properties": {"instruct": {"type": "string", "maxLength": 500}}}
    _check_params_schema(schema, {"instruct": "x" * 500})
    with pytest.raises(SkaldError) as exc_info:
        _check_params_schema(schema, {"instruct": "x" * 501})
    assert exc_info.value.code == INVALID_PARAMS


def test_consent_required_for_clone(
    rpc_env: tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path],
    tmp_path: Path,
) -> None:
    server, _jm, _wm, _notifier, data_dir, _storage_dir = rpc_env
    valid_clip = _make_sine_wav(
        tmp_path / "valid.wav", sample_rate=24000, segments=[(6.0, 300, 0.08)]
    )

    for req_id, extra in enumerate(
        [
            {},
            {"consent": None},
            {"consent": False},
            {"consent": "true"},
            {"consent": 1},
        ],
        start=1,
    ):
        params: dict[str, Any] = {
            "name": "No Consent Voice",
            "model_id": "fake-tts",
            "checkpoint_id": "default",
            "spec": {"kind": "clone", "reference_wav": str(valid_clip)},
            **extra,
        }
        resp = _rpc_call(server, req_id, "voices.create", params)
        assert resp["error"]["code"] == INVALID_PARAMS
        assert not (data_dir / "voices").exists() or list((data_dir / "voices").iterdir()) == []


def test_url_and_non_regular_file_rejection(
    rpc_env: tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path],
    tmp_path: Path,
) -> None:
    server, _jm, _wm, _notifier, data_dir, _storage_dir = rpc_env
    subdir = tmp_path / "folder_not_file"
    subdir.mkdir()

    bad_inputs: list[str] = [
        "http://example.com/voice.wav",
        "https://example.com/voice.wav",
        "file:///tmp/voice.wav",
        "file:/tmp/voice.wav",
        "ftp://example.com/voice.wav",
        "data:audio/wav;base64,UklGRg==",
        "pipe:0",
        "concat:a.wav|b.wav",
        str(tmp_path / "missing.wav"),
        str(subdir),
    ]
    if hasattr(os, "mkfifo"):
        fifo_path = tmp_path / "pipe.wav"
        os.mkfifo(fifo_path)
        bad_inputs.append(str(fifo_path))

    for req_id, bad_path in enumerate(bad_inputs, start=1):
        resp = _rpc_call(
            server,
            req_id,
            "voices.create",
            {
                "name": "Rejected Source",
                "model_id": "fake-tts",
                "checkpoint_id": "default",
                "spec": {"kind": "clone", "reference_wav": bad_path},
                "consent": True,
            },
        )
        assert resp["error"]["data"]["kind"] == "unsupported_format"
        assert not (data_dir / "voices").exists() or list((data_dir / "voices").iterdir()) == []

    # Windows drive paths must NOT be misclassified as URL schemes.
    for win_path in (r"C:\Users\Alice\clip.wav", "D:/audio/clip.wav"):
        with pytest.raises(SkaldError) as exc_info:
            validate_local_audio_file(win_path)
        assert exc_info.value.kind == "unsupported_format"
        assert "URLs are not allowed" not in exc_info.value.message


def test_ffmpeg_subprocess_safety_and_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_ffmpeg = tmp_path / ("ffmpeg.exe" if platform.system().lower() == "windows" else "ffmpeg")
    fake_ffmpeg.write_text("stub", encoding="utf-8")

    # Test with an evil filename containing ffmpeg filter syntax characters.
    evil_wav = tmp_path / "evil[0],loudnorm=I=-5.wav"
    evil_wav.write_bytes(b"RIFF")

    seen_calls: list[dict[str, Any]] = []

    def spy_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen_calls.append({"cmd": cmd, "kwargs": kwargs})
        # Create expected output file based on ffmpeg invocation.
        if "-f" in cmd and "null" in cmd:
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="",
                stderr=json.dumps(
                    {
                        "input_i": "-24.0",
                        "input_tp": "-6.0",
                        "input_lra": "5.0",
                        "input_thresh": "-34.0",
                        "target_offset": "0.0",
                    }
                ),
            )
        out_path = Path(cmd[-1])
        sf.write(str(out_path), np.full(144000, 0.1, dtype=np.float32), 24000, subtype="PCM_16")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", spy_run)

    from skald_core.voices.library import prepare_clone_reference

    wav_bytes, sha = prepare_clone_reference(
        evil_wav,
        sample_rate=24000,
        min_seconds=5.0,
        max_seconds=30.0,
        timeout_s=12.5,
        ffmpeg_path=fake_ffmpeg,
    )
    assert len(wav_bytes) > 0
    assert sha == _sha256_bytes(wav_bytes)
    assert len(seen_calls) == 3
    for call in seen_calls:
        cmd = call["cmd"]
        kw = call["kwargs"]
        assert kw.get("shell", False) is False
        assert kw["stdout"] is subprocess.PIPE
        assert kw["stderr"] is subprocess.PIPE
        assert kw["stdin"] is subprocess.DEVNULL
        assert kw["timeout"] == 12.5
        assert "-protocol_whitelist" in cmd
        assert cmd[cmd.index("-protocol_whitelist") + 1] == "file"
        assert "-af" in cmd
        af_arg = cmd[cmd.index("-af") + 1]
        assert "evil" not in af_arg
        assert "-5.wav" not in af_arg

    # Timeout maps to SkaldError("ffmpeg_failed").
    def timeout_run(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd, timeout=1.0)

    monkeypatch.setattr(subprocess, "run", timeout_run)
    with pytest.raises(SkaldError) as exc_info:
        run_ffmpeg(["-version"], timeout_s=1.0, ffmpeg_path=fake_ffmpeg)
    assert exc_info.value.kind == "ffmpeg_failed"
    assert "timed out" in exc_info.value.message.lower()


def test_calibration_math_and_preview_languages(
    rpc_env: tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path],
) -> None:
    server, _jm, _wm, notifier, _data_dir, _storage_dir = rpc_env

    # Explicitly verify which characters count in calibration:
    # C1.2-normalized code points (letters, digits, punctuation, collapsed single spaces),
    # excluding edge whitespace, extra spaces, and stripped invisibles (soft hyphen, ZWSP, WJ, BOM).
    sample = "\ufeff  Hello,\u00ad\u200b   world!\u2060  \nNext line  "
    assert count_calibration_chars(sample) == len("Hello, world!\nNext line")
    assert count_calibration_chars("e\u0301") == 1  # NFC composed
    assert count_calibration_chars("a\u200db") == 3  # ZWJ kept per C1.2
    assert count_calibration_chars("静かな朝の光") == 6
    assert compute_chars_per_second("  ab  cd! ", 2.0) == pytest.approx(6 / 2.0)

    for bad_dur in (0.0, -1.0, float("nan"), float("inf"), True):
        with pytest.raises(ValueError):
            compute_chars_per_second("abc", bad_dur)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        compute_chars_per_second(" \u200b ", 1.0)

    # Every FakeAdapter and KokoroAdapter language has a preview sample sentence.
    for lang in (*FakeAdapter.languages, *KokoroAdapter.languages):
        canonical, sentence = get_preview_sample(lang)
        assert canonical == lang
        assert len(sentence) <= 350
        assert count_calibration_chars(sentence) > 0

    # Create a voice at speed=2.0 -> FakeAdapter emits half duration -> ~30 chars/s.
    create_resp = _rpc_call(
        server,
        1,
        "voices.create",
        {
            "name": "Fast Speaker",
            "model_id": "fake-tts",
            "checkpoint_id": "default",
            "spec": {"kind": "preset", "id": "fake_alice"},
            "style_params": {"speed": 2.0},
        },
    )
    vid = create_resp["result"]["id"]
    prev_resp = _rpc_call(
        server,
        2,
        "voices.preview",
        {"voice_id": vid, "language": "en", "seed": 42},
    )
    finished = notifier.wait_finished(prev_resp["result"]["job_id"])
    assert finished["status"] == "succeeded"
    assert finished["result"]["calibration"]["chars_per_second"] == pytest.approx(30.0, abs=0.2)

    # Unknown preview language -> -32602 synchronously.
    bad_lang_resp = _rpc_call(
        server,
        3,
        "voices.preview",
        {"voice_id": vid, "language": "klingon"},
    )
    assert bad_lang_resp["error"]["code"] == INVALID_PARAMS
    assert bad_lang_resp["error"]["data"]["details"][0]["loc"] == ["language"]

    # Unknown voice_id -> -32602 synchronously.
    bad_voice_resp = _rpc_call(
        server,
        4,
        "voices.preview",
        {"voice_id": "v_deadbeef", "language": "en"},
    )
    assert bad_voice_resp["error"]["code"] == INVALID_PARAMS


def test_atomic_profile_writes_and_crash_safety(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _require_vendored_ffmpeg()
    data_dir = tmp_path / "userdata"
    storage_dir = tmp_path / "storage"
    _write_fake_catalog(data_dir)
    _mark_installed(storage_dir)

    replace_calls: list[tuple[Path, Path]] = []
    real_replace = os.replace

    def spy_replace(src: Any, dst: Any) -> None:
        src_p, dst_p = Path(src), Path(dst)
        replace_calls.append((src_p, dst_p))
        assert src_p.parent == dst_p.parent
        assert src_p.name != dst_p.name
        assert src_p.is_file()
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy_replace)

    wm = WorkerManager()
    lib = VoiceLibrary(
        worker_manager=wm,
        data_dir=data_dir,
        storage_dir=storage_dir,
        adapter_versions={"fake": "0.1.0"},
    )
    try:
        clip = _make_sine_wav(tmp_path / "clip.wav", sample_rate=24000, segments=[(6.0, 440, 0.08)])
        prof = lib.create_voice(
            name="Atomic Clone",
            model_id="fake-tts",
            checkpoint_id="default",
            spec={"kind": "clone", "reference_wav": str(clip)},  # type: ignore[arg-type]
            consent=True,
        )
        vdir = data_dir / "voices" / prof.id
        assert any(
            src.parent == vdir and dst == vdir / "reference.wav" for src, dst in replace_calls
        )
        assert any(src.parent == vdir and dst == vdir / "voice.json" for src, dst in replace_calls)

        # Leftover temp files in voice dir or voices/ root are ignored by voices.list.
        (vdir / ".voice.json.leftover.tmp").write_text("{corrupt", encoding="utf-8")
        (data_dir / "voices" / ".stray.tmp").write_text("junk", encoding="utf-8")
        listed = lib.list_voices()
        assert [p.id for p in listed.profiles] == [prof.id]

        # Simulated crash during voice.json atomic write leaves no broken folder.
        def fail_write_json(*_args: Any, **_kwargs: Any) -> None:
            raise OSError("simulated crash")

        monkeypatch.setattr("skald_core.voices.library.atomic_write_json", fail_write_json)
        with pytest.raises(OSError, match="simulated crash"):
            lib.create_voice(
                name="Should Clean Up",
                model_id="fake-tts",
                checkpoint_id="default",
                spec={"kind": "preset", "id": "fake_narrator"},  # type: ignore[arg-type]
            )
        assert [
            p.name
            for p in (data_dir / "voices").iterdir()
            if p.is_dir() and VOICE_ID_RE.fullmatch(p.name)
        ] == [prof.id]
    finally:
        wm.shutdown()


def test_presets_cache_hit_miss_invalidation_and_bundled_discovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    data_dir = tmp_path / "userdata"
    storage_dir = tmp_path / "storage"
    bundled_models_dir = tmp_path / "bundled_models"

    bundled_weights = b"bundled-onnx-bytes"
    bundled_dir = bundled_models_dir / "bundled-fake" / "cp1" / "r1"
    bundled_dir.mkdir(parents=True, exist_ok=True)
    (bundled_dir / "model.onnx").write_bytes(bundled_weights)

    _write_fake_catalog(
        data_dir,
        models=[
            {
                "id": "bundled-fake",
                "name": "Bundled Fake",
                "status": "active",
                "family_adapter": "fake",
                "pack": None,
                "summary": "Bundled test model.",
                "license": {
                    "name": "Apache-2.0",
                    "url": "https://example.com/license",
                    "commercial": True,
                    "acknowledgement": None,
                },
                "languages": ["en"],
                "capabilities": ["presets", "blend"],
                "hardware": {"cpu": {"min_ram_gb": 1.0, "rtf_reference": 0.1}, "cuda": None},
                "notes": {"watermark": None},
                "checkpoints": [
                    {
                        "id": "cp1",
                        "max_chars": 500,
                        "default_revision": "r1",
                        "revisions": [
                            {
                                "id": "r1",
                                "bundled": True,
                                "min_adapter_version": "0.1.0",
                                "source": {
                                    "host": "huggingface",
                                    "repo": "example/bundled",
                                    "ref": _VALID_HF_REF,
                                },
                                "files": [
                                    {
                                        "path": "model.onnx",
                                        "format": "onnx",
                                        "size": len(bundled_weights),
                                        "sha256": _sha256_bytes(bundled_weights),
                                        "approved_exception": None,
                                    }
                                ],
                                "changelog": "r1",
                            },
                            {
                                "id": "r2",
                                "bundled": True,
                                "min_adapter_version": "0.1.0",
                                "source": {
                                    "host": "huggingface",
                                    "repo": "example/bundled",
                                    "ref": _VALID_HF_REF,
                                },
                                "files": [
                                    {
                                        "path": "model.onnx",
                                        "format": "onnx",
                                        "size": len(bundled_weights),
                                        "sha256": _sha256_bytes(bundled_weights),
                                        "approved_exception": None,
                                    }
                                ],
                                "changelog": "r2",
                            },
                        ],
                    }
                ],
            }
        ],
    )

    wm = WorkerManager()
    voice_calls: list[tuple[str, str]] = []
    real_voices = wm.voices

    def spy_voices(target: Any, **kwargs: Any) -> list[dict[str, Any]]:
        voice_calls.append((target.revision_id, str(target.files_dir)))
        return real_voices(target, **kwargs)

    monkeypatch.setattr(wm, "voices", spy_voices)

    lib = VoiceLibrary(
        worker_manager=wm,
        data_dir=data_dir,
        storage_dir=storage_dir,
        adapter_versions={"fake": "0.1.0"},
        bundled_models_dir=bundled_models_dir,
    )
    try:
        # 1. Cache miss on first call: discovers bundled model, calls worker.voices once, caches it.
        res1 = lib.list_voices()
        assert len(voice_calls) == 1
        assert voice_calls[0][0] == "r1"
        assert {p.id for p in res1.presets} == {"fake_narrator", "fake_alice", "fake_bob"}
        assert all(p.model_id == "bundled-fake" and p.revision_id == "r1" for p in res1.presets)
        cache_files = list(presets_cache_dir(data_dir).glob("*.json"))
        assert len(cache_files) == 1
        assert res1.profiles == []  # voices/presets/ is ignored as a profile directory

        # 2. Second call is a cache hit -> zero worker.voices calls.
        res2 = lib.list_voices()
        assert len(voice_calls) == 1
        assert res2.presets == res1.presets

        # 3. Adapter version bump -> cache miss.
        lib_v2 = VoiceLibrary(
            worker_manager=wm,
            data_dir=data_dir,
            storage_dir=storage_dir,
            adapter_versions={"fake": "0.2.0"},
            bundled_models_dir=bundled_models_dir,
        )
        lib_v2.list_voices()
        assert len(voice_calls) == 2

        # 4. Corrupt cache file logs warning and refreshes.
        for cf in presets_cache_dir(data_dir).glob("*.json"):
            cf.write_text("{broken json", encoding="utf-8")
        with caplog.at_level(logging.WARNING, logger="skald_core.voices.library"):
            res3 = lib.list_voices()
        assert len(voice_calls) == 3
        assert len(res3.presets) == 3
        assert any("Corrupt preset cache" in rec.message for rec in caplog.records)

        # 5. Revision change (default_revision r1 -> r2) -> cache miss.
        cat = json.loads((data_dir / "catalog.cache.json").read_text(encoding="utf-8"))
        cat["models"][0]["checkpoints"][0]["default_revision"] = "r2"
        (data_dir / "catalog.cache.json").write_text(json.dumps(cat), encoding="utf-8")
        r2_dir = bundled_models_dir / "bundled-fake" / "cp1" / "r2"
        r2_dir.mkdir(parents=True, exist_ok=True)
        (r2_dir / "model.onnx").write_bytes(bundled_weights)
        res4 = lib.list_voices()
        assert len(voice_calls) == 4
        assert voice_calls[-1][0] == "r2"
        assert all(p.revision_id == "r2" for p in res4.presets)
    finally:
        wm.shutdown()


def test_preview_cancellation_kills_worker_and_cleans_temp_files(
    rpc_env: tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path],
) -> None:
    server, jm, wm, notifier, data_dir, _storage_dir = rpc_env
    create_resp = _rpc_call(
        server,
        1,
        "voices.create",
        {
            "name": "Hanging Voice",
            "model_id": "fake-tts",
            "checkpoint_id": "default",
            "spec": {"kind": "preset", "id": "fake_narrator"},
            "style_params": {"fake_mode": "hang"},
        },
    )
    vid = create_resp["result"]["id"]
    wm.unload()  # Checking style_params started a worker; the preview must start its own.
    assert not wm.active_pids()

    prev_resp = _rpc_call(server, 2, "voices.preview", {"voice_id": vid, "language": "en"})
    job_id = prev_resp["result"]["job_id"]

    deadline = time.monotonic() + 5.0
    while not wm.active_pids() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert wm.active_pids(), "Expected worker process to spawn for preview"

    jm.cancel(job_id)
    finished = notifier.wait_finished(job_id)
    assert finished["status"] == "cancelled"
    assert not wm.active_pids()
    vdir = data_dir / "voices" / vid
    assert not (vdir / "preview.wav").exists()
    assert not list(vdir.glob("*.tmp*"))


def test_voice_rpc_subprocess_stdout_purity(tmp_path: Path) -> None:
    # 1. Real `python -m skald_core` subprocess handles voices.* with pure JSON-RPC on stdout.
    env = {
        **os.environ,
        "SKALD_DATA_DIR": str(tmp_path / "userdata_plain"),
        "SKALD_STORAGE_DIR": str(tmp_path / "storage_plain"),
        "SKALD_LOG_DIR": str(tmp_path / "logs_plain"),
    }
    plain_reqs = "\n".join(
        [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "voices.list"}),
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "voices.delete",
                    "params": {"voice_id": "v_12345678"},
                }
            ),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "system.shutdown"}),
        ]
    )
    proc = subprocess.run(
        [sys.executable, "-m", "skald_core"],
        input=f"{plain_reqs}\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=15.0,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [json.loads(line) for line in proc.stdout.splitlines() if line]
    assert [m["id"] for m in lines] == [1, 2, 3]
    assert lines[0]["result"] == {"profiles": [], "presets": []}
    assert lines[1]["error"]["code"] == INVALID_PARAMS
    assert lines[2]["result"] == {"ok": True}

    # 2. Full run_stdio_server subprocess executing voices.create + voices.preview + voices.list.
    data_dir = tmp_path / "userdata_full"
    storage_dir = tmp_path / "storage_full"
    _write_fake_catalog(data_dir)
    _mark_installed(storage_dir)
    adapters_file = _write_adapters_file(tmp_path / "adapters.py", {"fake": "0.1.0"})

    bootstrap = (
        "import pathlib, skald_core.catalog.client as cc; "
        "from skald_core.rpc.server import run_stdio_server; "
        f"cc.get_adapters_path = lambda: pathlib.Path({str(adapters_file)!r}); "
        "raise SystemExit(run_stdio_server())"
    )
    full_env = {
        **os.environ,
        "SKALD_DATA_DIR": str(data_dir),
        "SKALD_STORAGE_DIR": str(storage_dir),
        "SKALD_LOG_DIR": str(tmp_path / "logs_full"),
    }
    child = subprocess.Popen(
        [sys.executable, "-c", bootstrap],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=full_env,
    )
    try:
        assert child.stdin is not None and child.stdout is not None
        child.stdin.write(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "voices.create",
                    "params": {
                        "name": "Stdio Narrator",
                        "model_id": "fake-tts",
                        "checkpoint_id": "default",
                        "spec": {"kind": "preset", "id": "fake_narrator"},
                    },
                }
            )
            + "\n"
        )
        child.stdin.flush()
        create_msg = json.loads(child.stdout.readline())
        vid = create_msg["result"]["id"]

        child.stdin.write(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "voices.preview",
                    "params": {"voice_id": vid, "language": "en"},
                }
            )
            + "\n"
        )
        child.stdin.flush()

        job_id: str | None = None
        finished_msg: dict[str, Any] | None = None
        while True:
            raw_line = child.stdout.readline()
            assert raw_line, "Unexpected EOF from core stdio server"
            msg = json.loads(raw_line)
            if msg.get("id") == 2:
                job_id = msg["result"]["job_id"]
            elif msg.get("method") == "job.finished" and msg["params"]["job_id"] == job_id:
                finished_msg = msg
                break

        assert finished_msg is not None
        assert finished_msg["params"]["status"] == "succeeded"

        child.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 3, "method": "voices.list"}) + "\n")
        child.stdin.flush()
        list_msg = json.loads(child.stdout.readline())
        assert list_msg["id"] == 3
        listed = list_msg["result"]
        assert [p["id"] for p in listed["profiles"]] == [vid]
        assert listed["profiles"][0]["calibration"]["language"] == "en"
        assert listed["profiles"][0]["calibration"]["chars_per_second"] > 0
        assert {p["id"] for p in listed["presets"]} == {"fake_narrator", "fake_alice", "fake_bob"}

        child.stdin.write(
            json.dumps({"jsonrpc": "2.0", "id": 4, "method": "system.shutdown"}) + "\n"
        )
        child.stdin.flush()
        shutdown_msg = json.loads(child.stdout.readline())
        assert shutdown_msg == {"jsonrpc": "2.0", "id": 4, "result": {"ok": True}}
        assert child.wait(timeout=10.0) == 0
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5.0)


def test_clone_consent_rechecked_on_preview_and_design_source_exempt(
    rpc_env: tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _require_vendored_ffmpeg()
    server, _jm, wm, _notifier, data_dir, storage_dir = rpc_env
    clip = _make_sine_wav(
        tmp_path / "consent.wav", sample_rate=24000, segments=[(6.0, 330.0, 0.08)]
    )
    create_resp = _rpc_call(
        server,
        1,
        "voices.create",
        {
            "name": "Consented Clone",
            "model_id": "fake-tts",
            "checkpoint_id": "default",
            "spec": {"kind": "clone", "reference_wav": str(clip)},
            "consent": True,
        },
    )
    assert "result" in create_resp, create_resp
    vid = create_resp["result"]["id"]
    profile_path = data_dir / "voices" / vid / "voice.json"

    worker_calls: list[str] = []

    def fail_load(*_args: Any, **_kwargs: Any) -> Any:
        worker_calls.append("load")
        raise AssertionError("worker.load must not be called without consent")

    def fail_synth(*_args: Any, **_kwargs: Any) -> Any:
        worker_calls.append("synthesize")
        raise AssertionError("worker.synthesize must not be called without consent")

    monkeypatch.setattr(wm, "load", fail_load)
    monkeypatch.setattr(wm, "synthesize", fail_synth)

    lib = VoiceLibrary(
        worker_manager=wm,
        data_dir=data_dir,
        storage_dir=storage_dir,
        adapter_versions={"fake": "0.1.0"},
    )
    for req_id, bad_consent in enumerate(
        [
            None,
            {"granted": False, "at": "2026-12-19T00:00:00Z", "statement": CONSENT_STATEMENT},
        ],
        start=2,
    ):
        raw = json.loads(profile_path.read_text(encoding="utf-8"))
        raw["consent"] = bad_consent
        profile_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")

        resp = _rpc_call(server, req_id, "voices.preview", {"voice_id": vid, "language": "en"})
        assert resp["error"]["code"] == INVALID_PARAMS
        assert "consent" in resp["error"]["message"].lower()
        assert worker_calls == []

        with pytest.raises(SkaldError) as exc_info:
            lib.load_usable_profile(vid)
        assert exc_info.value.code == INVALID_PARAMS
        assert "consent" in exc_info.value.message.lower()

        dummy_ctx = SimpleNamespace(checkpoint=lambda: None, progress=lambda *_a, **_kw: None)
        with pytest.raises(SkaldError) as exc_info:
            lib.preview_voice(dummy_ctx, voice_id=vid, language="en")  # type: ignore[arg-type]
        assert exc_info.value.code == INVALID_PARAMS
        assert worker_calls == []

    # Design-derived frozen clones (T05.2) are exempt when design_source is set.
    raw = json.loads(profile_path.read_text(encoding="utf-8"))
    raw["consent"] = None
    raw["design_source"] = {
        "description": "Warm narrator",
        "seed": 42,
        "checkpoint_id": "default",
    }
    profile_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    loaded = lib.load_usable_profile(vid)
    assert loaded.id == vid
    assert loaded.consent is None
    assert loaded.design_source is not None


def test_bundled_preview_verifies_files_at_most_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import skald_core.models.bundled as bundled_mod

    data_dir = tmp_path / "userdata"
    bundled_models_dir = tmp_path / "bundled_models"
    bundled_weights = b"bundled-preview-weights"
    bundled_dir = bundled_models_dir / "bundled-fake" / "cp1" / "r1"
    bundled_dir.mkdir(parents=True, exist_ok=True)
    (bundled_dir / "model.onnx").write_bytes(bundled_weights)

    _write_fake_catalog(
        data_dir,
        models=[
            {
                "id": "bundled-fake",
                "name": "Bundled Fake",
                "status": "active",
                "family_adapter": "fake",
                "pack": None,
                "summary": "Bundled preview hash-count test.",
                "license": {
                    "name": "Apache-2.0",
                    "url": "https://example.com/license",
                    "commercial": True,
                    "acknowledgement": None,
                },
                "languages": ["en"],
                "capabilities": ["presets"],
                "hardware": {"cpu": {"min_ram_gb": 1.0, "rtf_reference": 0.1}, "cuda": None},
                "notes": {"watermark": None},
                "checkpoints": [
                    {
                        "id": "cp1",
                        "max_chars": 500,
                        "default_revision": "r1",
                        "revisions": [
                            {
                                "id": "r1",
                                "bundled": True,
                                "min_adapter_version": "0.1.0",
                                "source": {
                                    "host": "huggingface",
                                    "repo": "example/bundled",
                                    "ref": _VALID_HF_REF,
                                },
                                "files": [
                                    {
                                        "path": "model.onnx",
                                        "format": "onnx",
                                        "size": len(bundled_weights),
                                        "sha256": _sha256_bytes(bundled_weights),
                                        "approved_exception": None,
                                    }
                                ],
                                "changelog": "r1",
                            }
                        ],
                    }
                ],
            }
        ],
    )
    adapters_file = _write_adapters_file(tmp_path / "adapters.py", {"fake": "0.1.0"})
    monkeypatch.setattr("skald_core.catalog.client.get_adapters_path", lambda: adapters_file)

    real_resolve = bundled_mod.resolve_bundled_revision_dir

    def fake_resolve(
        model_id: str,
        checkpoint_id: str,
        revision_id: str,
        *,
        bundled_models_dir: Path | None = None,
    ) -> Path:
        return real_resolve(
            model_id,
            checkpoint_id,
            revision_id,
            bundled_models_dir=tmp_path / "bundled_models"
            if bundled_models_dir is None
            else bundled_models_dir,
        )

    monkeypatch.setattr(bundled_mod, "resolve_bundled_revision_dir", fake_resolve)
    monkeypatch.setattr("skald_core.voices.library.resolve_bundled_revision_dir", fake_resolve)

    notifier = _RecordingNotifier()
    jm = JobManager(max_workers=2, notify_fn=notifier)
    wm = WorkerManager()
    server = RpcServer(stdin=sys.stdin.buffer, stdout=sys.stdout.buffer)
    register_all(server, job_manager=jm, worker_manager=wm)
    try:
        create_resp = _rpc_call(
            server,
            1,
            "voices.create",
            {
                "name": "Bundled Voice",
                "model_id": "bundled-fake",
                "checkpoint_id": "cp1",
                "spec": {"kind": "preset", "id": "fake_narrator"},
            },
        )
        assert "result" in create_resp, create_resp
        vid = create_resp["result"]["id"]

        verify_calls = 0
        real_verify = bundled_mod.verify_revision_files

        def spy_verify(*args: Any, **kwargs: Any) -> Any:
            nonlocal verify_calls
            verify_calls += 1
            return real_verify(*args, **kwargs)

        monkeypatch.setattr(bundled_mod, "verify_revision_files", spy_verify)

        prev_resp = _rpc_call(
            server, 2, "voices.preview", {"voice_id": vid, "language": "en", "seed": 42}
        )
        assert "result" in prev_resp, prev_resp
        finished = notifier.wait_finished(prev_resp["result"]["job_id"])
        assert finished["status"] == "succeeded", finished
        assert verify_calls == 1
    finally:
        jm.shutdown(timeout=3.0)
        wm.shutdown(timeout_s=3.0)


def test_clone_reference_cached_with_presets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _require_vendored_ffmpeg()
    clip = _make_sine_wav(
        tmp_path / "cache_ref.wav", sample_rate=24000, segments=[(6.0, 440, 0.08)]
    )

    # Part 1: voices.list populates clone_reference so create_voice makes 0 worker.load calls.
    data1 = tmp_path / "data1"
    storage1 = tmp_path / "storage1"
    _write_fake_catalog(data1)
    _mark_installed(storage1)

    wm1 = WorkerManager()
    load_calls_1 = 0
    real_load_1 = wm1.load

    def spy_load_1(*args: Any, **kwargs: Any) -> Any:
        nonlocal load_calls_1
        load_calls_1 += 1
        return real_load_1(*args, **kwargs)

    monkeypatch.setattr(wm1, "load", spy_load_1)
    lib1 = VoiceLibrary(
        worker_manager=wm1,
        data_dir=data1,
        storage_dir=storage1,
        adapter_versions={"fake": "0.1.0"},
    )
    try:
        listed = lib1.list_voices()
        assert len(listed.presets) == 3
        assert load_calls_1 == 1

        cache_files = list(presets_cache_dir(data1).glob("*.json"))
        assert len(cache_files) == 1
        cache_json = json.loads(cache_files[0].read_text(encoding="utf-8"))
        assert cache_json["clone_reference"] == {
            "sample_rate": 24000,
            "min_seconds": 5.0,
            "max_seconds": 30.0,
        }

        prof = lib1.create_voice(
            name="Cached Ref Clone",
            model_id="fake-tts",
            checkpoint_id="default",
            spec={"kind": "clone", "reference_wav": str(clip)},  # type: ignore[arg-type]
            consent=True,
        )
        assert prof.reference_sha256 is not None
        assert load_calls_1 == 1
    finally:
        wm1.shutdown()

    # Part 2: create_voice first caches clone_reference; subsequent voices.list preserves it.
    data2 = tmp_path / "data2"
    storage2 = tmp_path / "storage2"
    _write_fake_catalog(data2)
    _mark_installed(storage2)

    wm2 = WorkerManager()
    load_calls_2 = 0
    voices_calls_2 = 0
    real_load_2 = wm2.load
    real_voices_2 = wm2.voices

    def spy_load_2(*args: Any, **kwargs: Any) -> Any:
        nonlocal load_calls_2
        load_calls_2 += 1
        return real_load_2(*args, **kwargs)

    def spy_voices_2(*args: Any, **kwargs: Any) -> Any:
        nonlocal voices_calls_2
        voices_calls_2 += 1
        return real_voices_2(*args, **kwargs)

    monkeypatch.setattr(wm2, "load", spy_load_2)
    monkeypatch.setattr(wm2, "voices", spy_voices_2)
    lib2 = VoiceLibrary(
        worker_manager=wm2,
        data_dir=data2,
        storage_dir=storage2,
        adapter_versions={"fake": "0.1.0"},
    )
    try:
        lib2.create_voice(
            name="Clone First",
            model_id="fake-tts",
            checkpoint_id="default",
            spec={"kind": "clone", "reference_wav": str(clip)},  # type: ignore[arg-type]
            consent=True,
        )
        assert load_calls_2 == 1
        assert voices_calls_2 == 0

        listed2 = lib2.list_voices()
        assert len(listed2.presets) == 3
        assert voices_calls_2 == 1

        cache_files2 = list(presets_cache_dir(data2).glob("*.json"))
        cache_json2 = json.loads(cache_files2[0].read_text(encoding="utf-8"))
        assert cache_json2["clone_reference"]["sample_rate"] == 24000
        assert len(cache_json2["presets"]) == 3

        loads_before = load_calls_2
        lib2.create_voice(
            name="Clone Second",
            model_id="fake-tts",
            checkpoint_id="default",
            spec={"kind": "clone", "reference_wav": str(clip)},  # type: ignore[arg-type]
            consent=True,
        )
        assert load_calls_2 == loads_before
    finally:
        wm2.shutdown()


def test_voices_list_negative_caches_worker_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "userdata"
    storage_dir = tmp_path / "storage"
    _write_fake_catalog(data_dir)
    _mark_installed(storage_dir)

    clock = [100.0]
    should_fail = [True]
    load_attempts = 0
    wm = WorkerManager()
    real_load = wm.load

    def flaky_load(*args: Any, **kwargs: Any) -> Any:
        nonlocal load_attempts
        load_attempts += 1
        if should_fail[0]:
            raise SkaldError("worker_crashed", "boom")
        return real_load(*args, **kwargs)

    monkeypatch.setattr(wm, "load", flaky_load)
    lib = VoiceLibrary(
        worker_manager=wm,
        data_dir=data_dir,
        storage_dir=storage_dir,
        adapter_versions={"fake": "0.1.0"},
        time_fn=lambda: clock[0],
    )
    try:
        res1 = lib.list_voices()
        assert res1.presets == []
        assert load_attempts == 1

        clock[0] = 100.0 + PRESET_FAILURE_RETRY_SECONDS - 0.1
        res2 = lib.list_voices()
        assert res2.presets == []
        assert load_attempts == 1

        should_fail[0] = False
        clock[0] = 100.0 + PRESET_FAILURE_RETRY_SECONDS
        res3 = lib.list_voices()
        assert len(res3.presets) == 3
        assert load_attempts == 2
        assert not lib._preset_failures
    finally:
        wm.shutdown()


def test_clone_rejects_file_over_1gib_before_copy(
    rpc_env: tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server, _jm, _wm, _notifier, data_dir, _storage_dir = rpc_env
    huge_file = tmp_path / "huge.wav"
    with huge_file.open("wb") as fh:
        fh.seek(MAX_CLONE_FILE_BYTES)
        fh.write(b"\0")

    copy_calls: list[tuple[Any, Any]] = []

    def spy_copyfile(src: Any, dst: Any) -> Any:
        copy_calls.append((src, dst))
        raise AssertionError("shutil.copyfile must not be called for files > 1 GiB")

    monkeypatch.setattr(shutil, "copyfile", spy_copyfile)

    resp = _rpc_call(
        server,
        1,
        "voices.create",
        {
            "name": "Too Large",
            "model_id": "fake-tts",
            "checkpoint_id": "default",
            "spec": {"kind": "clone", "reference_wav": str(huge_file)},
            "consent": True,
        },
    )
    assert resp["error"]["data"]["kind"] == "unsupported_format"
    assert "1 GiB" in resp["error"]["message"]
    assert copy_calls == []
    assert not (data_dir / "voices").exists() or list((data_dir / "voices").iterdir()) == []


def test_unc_paths_rejected_before_stat(monkeypatch: pytest.MonkeyPatch) -> None:
    stat_calls: list[str] = []
    real_stat = Path.stat

    def spy_stat(self: Path, *args: Any, **kwargs: Any) -> os.stat_result:
        stat_calls.append(str(self))
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", spy_stat)

    for unc in (
        r"\\server\share\voice.wav",
        "//server/share/voice.wav",
        "  //server/share/voice.wav",
        r"\\?\UNC\server\share\voice.wav",
    ):
        with pytest.raises(SkaldError) as exc_info:
            validate_local_audio_file(unc)
        assert exc_info.value.kind == "unsupported_format"
        assert "UNC" in exc_info.value.message
    assert stat_calls == []

    for win_path in (r"C:\x.wav", "D:/x.wav"):
        with pytest.raises(SkaldError) as exc_info:
            validate_local_audio_file(win_path)
        assert exc_info.value.kind == "unsupported_format"
        assert "UNC" not in exc_info.value.message
        assert "URLs are not allowed" not in exc_info.value.message
    assert len(stat_calls) == 2


def test_delete_voice_removes_orphan_folder_and_refuses_symlink(
    rpc_env: tuple[RpcServer, JobManager, WorkerManager, _RecordingNotifier, Path, Path],
    tmp_path: Path,
) -> None:
    server, _jm, _wm, _notifier, data_dir, _storage_dir = rpc_env
    orphan_dir = data_dir / "voices" / "v_orphan01"
    orphan_dir.mkdir(parents=True, exist_ok=True)
    (orphan_dir / "reference.wav").write_bytes(b"orphan")

    del_resp = _rpc_call(server, 1, "voices.delete", {"voice_id": "v_orphan01"})
    assert del_resp["result"] == {"id": "v_orphan01", "deleted": True}
    assert not orphan_dir.exists()

    outside = tmp_path / "outside_dir"
    outside.mkdir()
    keep_file = outside / "keep.txt"
    keep_file.write_text("do not delete", encoding="utf-8")
    link_path = data_dir / "voices" / "v_symlink1"
    try:
        link_path.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("OS does not permit creating directory symlinks in this environment")

    err_resp = _rpc_call(server, 2, "voices.delete", {"voice_id": "v_symlink1"})
    assert err_resp["error"]["data"]["kind"] == "unsupported_format"
    assert keep_file.read_text(encoding="utf-8") == "do not delete"
