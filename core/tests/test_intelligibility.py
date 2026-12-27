"""Unit, mocked, broken-run, and live Kokoro tests for the V4 intelligibility harness."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from skald_core.catalog.schema import _REPO_ROOT, Catalog
from skald_core.verify.intelligibility import (
    REFERENCE_CLIPS_DIR,
    CloneVoice,
    DesignVoice,
    FasterWhisperTranscriber,
    ThresholdsFile,
    compute_cer,
    compute_error_rate,
    compute_wer,
    evaluate_checkpoint,
    evaluate_passage,
    load_passages,
    load_thresholds,
    metric_for_language,
    normalize_for_eval,
)
from skald_core.workers.manager import WorkerManager, WorkerTarget

_PASSAGES_DIR = _REPO_ROOT / "selftest" / "passages"
_THRESHOLDS_PATH = _REPO_ROOT / "selftest" / "thresholds.json"
_CATALOG_PATH = _REPO_ROOT / "catalog" / "catalog.json"

_KOKORO_LANGUAGES = ("en-us", "en-gb", "es", "fr", "hi", "it", "pt-br")


def _fake_target() -> WorkerTarget:
    return WorkerTarget(
        adapter="fake",
        model_id="fake",
        checkpoint_id="v1",
        revision_id="r1",
        files_dir=Path("."),
        device="cpu",
    )


def test_normalize_for_eval_and_error_rates() -> None:
    # Lowercase, strip punctuation, normalize NFC, split dashes/slashes, keep numbers verbatim.
    raw = "“It’s April 27, 1890—just 2 months/years ago!” e\u0301"
    assert normalize_for_eval(raw) == "its april 27 1890 just 2 months years ago é"

    # Numerals vs spelled-out words count as errors on purpose.
    assert compute_wer("7", "seven") == 1.0
    assert compute_wer("April 27, 1890", "april twenty seven 1890") > 0.0
    assert compute_cer("123", "124") == pytest.approx(1.0 / 3.0)

    # Indic Devanagari vowel signs / matras are preserved while punctuation/danda are stripped.
    hi_ref = "कल ३ बजे के मेल से ये लोग सिधारेंगे।"
    assert normalize_for_eval(hi_ref) == "कल ३ बजे के मेल से ये लोग सिधारेंगे"

    for cjk in ("zh", "zh-cn", "ja", "ko"):
        assert metric_for_language(cjk) == "cer"
        metric, score = compute_error_rate("東京 123", "東京 124", language=cjk)
        assert metric == "cer"
        assert score == pytest.approx(1.0 / 5.0)

    for lang in _KOKORO_LANGUAGES:
        assert metric_for_language(lang) == "wer"


def test_thresholds_file_and_passages_valid() -> None:
    thresholds = load_thresholds(_THRESHOLDS_PATH)
    kokoro_map = thresholds.checkpoints.get("kokoro/v1.0")
    assert kokoro_map is not None
    assert set(kokoro_map.keys()) == set(_KOKORO_LANGUAGES)

    catalog = Catalog.model_validate_json(_CATALOG_PATH.read_text(encoding="utf-8"))
    kokoro_model = next(m for m in catalog.models if m.id == "kokoro")
    assert set(kokoro_model.languages) == set(_KOKORO_LANGUAGES)

    for lang in _KOKORO_LANGUAGES:
        files = load_passages(_PASSAGES_DIR, lang)
        assert files
        for p in files:
            text = p.read_text(encoding="utf-8").strip()
            assert 400 <= len(text) <= 600, f"{p} length {len(text)} outside 400..600"

    raw = json.loads(_THRESHOLDS_PATH.read_text(encoding="utf-8"))

    bad_sha = json.loads(json.dumps(raw))
    bad_sha["whisper_models"]["small"]["revision"] = "not-a-sha"
    with pytest.raises(ValidationError):
        ThresholdsFile.model_validate(bad_sha)

    bad_metric = json.loads(json.dumps(raw))
    bad_metric["checkpoints"]["kokoro/v1.0"]["en-us"]["metric"] = "cer"
    with pytest.raises(ValidationError):
        ThresholdsFile.model_validate(bad_metric)

    bad_band = json.loads(json.dumps(raw))
    bad_band["checkpoints"]["kokoro/v1.0"]["en-us"]["duration_ratio_min"] = 2.5
    with pytest.raises(ValidationError):
        ThresholdsFile.model_validate(bad_band)

    bad_size = json.loads(json.dumps(raw))
    bad_size["checkpoints"]["kokoro/v1.0"]["en-us"]["whisper_size"] = "large-v3"
    with pytest.raises(ValidationError):
        ThresholdsFile.model_validate(bad_size)


def test_harness_with_fake_adapter_and_mock_transcriber(tmp_path: Path) -> None:
    passage = tmp_path / "passage.txt"
    text = "First sentence has 12 words. Second sentence has Mr. Brown and dialogue."
    passage.write_text(text, encoding="utf-8")

    target = _fake_target()
    with WorkerManager() as wm:
        res_ok = evaluate_passage(
            wm,
            target,
            passage_path=passage,
            language="en-us",
            voice="fake_narrator",
            whisper_size="small",
            whisper_repo="Systran/faster-whisper-small",
            whisper_revision="5" * 40,
            transcriber=lambda *_args: text,
            max_chars=50,
            seed=1001,
            reference_cps=15.0,
            max_error_rate=0.05,
        )
        assert res_ok.passed is True
        assert res_ok.error_rate == 0.0
        assert res_ok.qc.passed is True

        res_bad_wer = evaluate_passage(
            wm,
            target,
            passage_path=passage,
            language="en-us",
            voice="fake_narrator",
            whisper_size="small",
            whisper_repo="Systran/faster-whisper-small",
            whisper_revision="5" * 40,
            transcriber=lambda *_args: "completely unrelated words only",
            max_chars=50,
            seed=1001,
            reference_cps=15.0,
            max_error_rate=0.05,
        )
        assert res_bad_wer.passed is False
        assert any(r.startswith("wer:") for r in res_bad_wer.failure_reasons)

        res_silence = evaluate_passage(
            wm,
            target,
            passage_path=passage,
            language="en-us",
            voice="fake_narrator",
            whisper_size="small",
            whisper_repo="Systran/faster-whisper-small",
            whisper_revision="5" * 40,
            params={"fake_mode": "silence"},
            transcriber=lambda *_args: text,
            max_chars=200,
            seed=1001,
            reference_cps=15.0,
            max_error_rate=0.05,
        )
        assert res_silence.passed is False
        assert res_silence.qc.passed is False

        res_clip = evaluate_passage(
            wm,
            target,
            passage_path=passage,
            language="en-us",
            voice="fake_narrator",
            whisper_size="small",
            whisper_repo="Systran/faster-whisper-small",
            whisper_revision="5" * 40,
            params={"fake_mode": "clip"},
            transcriber=lambda *_args: text,
            max_chars=200,
            seed=1001,
            reference_cps=15.0,
            max_error_rate=0.05,
        )
        assert res_clip.passed is False
        assert any("clipping" in r for r in res_clip.qc.reasons)

        res_ratio = evaluate_passage(
            wm,
            target,
            passage_path=passage,
            language="en-us",
            voice="fake_narrator",
            whisper_size="small",
            whisper_repo="Systran/faster-whisper-small",
            whisper_revision="5" * 40,
            transcriber=lambda *_args: text,
            max_chars=200,
            seed=1001,
            reference_cps=1000.0,
            max_error_rate=0.05,
        )
        assert res_ratio.passed is False
        assert "duration_ratio" in res_ratio.qc.reasons


@pytest.fixture(scope="module")
def whisper_transcriber() -> FasterWhisperTranscriber:
    return FasterWhisperTranscriber()


@pytest.fixture(scope="module")
def warm_en_us_transcriber(
    whisper_transcriber: FasterWhisperTranscriber,
) -> FasterWhisperTranscriber:
    cfg = load_thresholds(_THRESHOLDS_PATH).checkpoints["kokoro/v1.0"]["en-us"]
    whisper_transcriber._get_model(cfg.whisper_repo, cfg.whisper_revision)
    return whisper_transcriber


@pytest.mark.timeout(180)
def test_fake_adapter_noise_fails_real_whisper(
    whisper_transcriber: FasterWhisperTranscriber,
) -> None:
    thresholds = load_thresholds(_THRESHOLDS_PATH)
    cfg = thresholds.checkpoints["kokoro/v1.0"]["en-us"]
    passage = load_passages(_PASSAGES_DIR, "en-us")[0]

    with WorkerManager() as wm:
        res = evaluate_passage(
            wm,
            _fake_target(),
            passage_path=passage,
            language="en-us",
            voice="fake_narrator",
            whisper_size=cfg.whisper_size,
            whisper_repo=cfg.whisper_repo,
            whisper_revision=cfg.whisper_revision,
            transcriber=whisper_transcriber,
            max_chars=350,
            seed=1001,
            reference_cps=cfg.reference_cps,
            max_error_rate=cfg.max_error_rate,
            duration_ratio_min=cfg.duration_ratio_min,
            duration_ratio_max=cfg.duration_ratio_max,
        )
    assert res.qc.passed is True
    assert res.passed is False
    assert res.error_rate > cfg.max_error_rate
    assert any(r.startswith("wer:") for r in res.failure_reasons)


@pytest.mark.timeout(180)
def test_kokoro_en_us_intelligibility_under_60s(
    warm_en_us_transcriber: FasterWhisperTranscriber,
) -> None:
    # Times Kokoro synthesis, C1.4 QC, and Whisper transcription only (model warmed in fixture).
    t0 = time.monotonic()
    results = evaluate_checkpoint(
        "kokoro",
        "v1.0",
        languages=["en-us"],
        thresholds_path=_THRESHOLDS_PATH,
        passages_dir=_PASSAGES_DIR,
        catalog_path=_CATALOG_PATH,
        seed=1001,
        transcriber=warm_en_us_transcriber,
    )
    elapsed_s = time.monotonic() - t0
    assert len(results) == 1
    res = results[0]
    assert res.qc.passed is True, res.qc.reasons
    assert res.passed is True, res.failure_reasons
    assert elapsed_s < 60.0, f"Kokoro en-us intelligibility took {elapsed_s:.2f}s (>= 60s budget)"


@pytest.mark.slow
@pytest.mark.timeout(600)
@pytest.mark.parametrize("language", _KOKORO_LANGUAGES)
def test_kokoro_all_languages_intelligibility(
    language: str,
    whisper_transcriber: FasterWhisperTranscriber,
) -> None:
    results = evaluate_checkpoint(
        "kokoro",
        "v1.0",
        languages=[language],
        thresholds_path=_THRESHOLDS_PATH,
        passages_dir=_PASSAGES_DIR,
        catalog_path=_CATALOG_PATH,
        seed=1001,
        transcriber=whisper_transcriber,
    )
    assert len(results) == 1
    res = results[0]
    assert res.qc.passed is True, res.qc.reasons
    assert res.passed is True, res.failure_reasons


def test_provisional_threshold_validation_and_qc(tmp_path: Path) -> None:
    raw = json.loads(_THRESHOLDS_PATH.read_text(encoding="utf-8"))
    # Valid provisional row: max_error_rate and reference_cps both null.
    prov_ok = json.loads(json.dumps(raw))
    prov_ok["checkpoints"]["chatterbox/turbo"] = {
        "en-us": {
            "voice": "cb_en_us_female",
            "metric": "wer",
            "provisional": True,
            "max_error_rate": None,
            "whisper_size": "small",
            "whisper_repo": "Systran/faster-whisper-small",
            "whisper_revision": "536b0662742c02347bc0e980a01041f333bce120",
            "reference_cps": None,
            "duration_ratio_min": 0.5,
            "duration_ratio_max": 2.0,
        }
    }
    ThresholdsFile.model_validate(prov_ok)

    # Provisional row with max_error_rate set must be rejected.
    prov_bad = json.loads(json.dumps(prov_ok))
    prov_bad["checkpoints"]["chatterbox/turbo"]["en-us"]["max_error_rate"] = 0.1
    with pytest.raises(ValidationError):
        ThresholdsFile.model_validate(prov_bad)

    # Non-provisional row missing reference_cps must be rejected.
    non_prov_bad = json.loads(json.dumps(raw))
    non_prov_bad["checkpoints"]["kokoro/v1.0"]["en-us"]["reference_cps"] = None
    with pytest.raises(ValidationError):
        ThresholdsFile.model_validate(non_prov_bad)

    # Provisional evaluation skips duration_ratio QC while still catching clipping.
    passage = tmp_path / "passage.txt"
    text = "Short provisional evaluation sentence."
    passage.write_text(text, encoding="utf-8")
    with WorkerManager() as wm:
        res_ok = evaluate_passage(
            wm,
            _fake_target(),
            passage_path=passage,
            language="en-us",
            voice="fake_narrator",
            whisper_size="small",
            whisper_repo="Systran/faster-whisper-small",
            whisper_revision="5" * 40,
            transcriber=lambda *_a: "completely wrong words",
            reference_cps=None,
            max_error_rate=None,
            provisional=True,
        )
        assert res_ok.provisional is True
        assert res_ok.passed is True
        assert res_ok.qc.duration_ratio is None
        assert res_ok.qc.passed is True

        res_clip = evaluate_passage(
            wm,
            _fake_target(),
            passage_path=passage,
            language="en-us",
            voice="fake_narrator",
            whisper_size="small",
            whisper_repo="Systran/faster-whisper-small",
            whisper_revision="5" * 40,
            params={"fake_mode": "clip"},
            transcriber=lambda *_a: text,
            reference_cps=None,
            max_error_rate=None,
            provisional=True,
        )
        assert res_clip.passed is False
        assert any("clipping" in r for r in res_clip.qc.reasons)


@pytest.mark.parametrize(
    ("raw_voice", "label", "method", "sent"),
    [
        ("fake_narrator", "fake_narrator", "synthesize", {"kind": "preset", "id": "fake_narrator"}),
        (
            {"kind": "clone", "clip": "cb_fr_female"},
            "clone:cb_fr_female",
            "synthesize",
            {
                "kind": "clone",
                "reference_wav": str(REFERENCE_CLIPS_DIR / "cb_fr_female.wav"),
                "reference_text": (
                    "La lumière du matin glissait doucement sur les toits anciens, "
                    "tandis qu'une brise fraîche traversait les arbres du jardin tranquille."
                ),
            },
        ),
        ({"kind": "design", "description": "Calm."}, "design", "design_sample", "Calm."),
    ],
)
def test_threshold_voice_kinds_reach_the_worker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    raw_voice: Any,
    label: str,
    method: str,
    sent: Any,
) -> None:
    raw = json.loads(_THRESHOLDS_PATH.read_text(encoding="utf-8"))
    raw["checkpoints"]["kokoro/v1.0"]["en-us"]["voice"] = raw_voice
    voice = ThresholdsFile.model_validate(raw).checkpoints["kokoro/v1.0"]["en-us"].voice
    passage = tmp_path / "passage.txt"
    passage.write_text("Hello there, listener.", encoding="utf-8")

    calls: list[tuple[str, Any]] = []
    with WorkerManager() as wm:
        real_call = wm._run_with_worker

        def spy(target: WorkerTarget, rpc: str, params: dict[str, Any], **kwargs: Any) -> Any:
            calls.append((rpc, params["voice" if "voice" in params else "description"]))
            return real_call(target, rpc, params, **kwargs)

        monkeypatch.setattr(wm, "_run_with_worker", spy)
        res = evaluate_passage(
            wm,
            _fake_target(),
            passage_path=passage,
            language="en-us",
            voice=voice,
            whisper_size="small",
            whisper_repo="Systran/faster-whisper-small",
            whisper_revision="5" * 40,
            transcriber=lambda *_a: "Hello there, listener.",
        )
    assert calls == [(f"worker.{method}", sent)]
    assert res.passed is True, res.failure_reasons
    assert res.voice == label


def test_threshold_voice_validation() -> None:
    raw = json.loads(_THRESHOLDS_PATH.read_text(encoding="utf-8"))
    for bad in ("", {"kind": "clone"}, {"kind": "design", "description": ""}, {"kind": "preset"}):
        raw["checkpoints"]["kokoro/v1.0"]["en-us"]["voice"] = bad
        with pytest.raises(ValidationError):
            ThresholdsFile.model_validate(raw)
    with pytest.raises(ValueError, match="no_such_clip"):
        CloneVoice(kind="clone", clip="no_such_clip").spec()


def test_threshold_voices_match_checkpoint_capabilities() -> None:
    """Every row's voice kind is one its checkpoint supports, and its clip exists."""
    catalog = Catalog.model_validate_json(_CATALOG_PATH.read_text(encoding="utf-8"))
    capabilities = {
        f"{m.id}/{cp.id}": cp.capabilities or m.capabilities
        for m in catalog.models
        for cp in m.checkpoints
    }
    checkpoints = load_thresholds(_THRESHOLDS_PATH).checkpoints
    assert set(checkpoints) == set(capabilities)
    for key, rows in checkpoints.items():
        for language, row in rows.items():
            if isinstance(row.voice, CloneVoice):
                assert "clone" in capabilities[key]
                assert Path(row.voice.spec()["reference_wav"]).is_file()
                assert row.voice.clip.startswith(f"cb_{language.replace('-', '_')}_")
            elif isinstance(row.voice, DesignVoice):
                assert "design" in capabilities[key]
            else:
                assert "presets" in capabilities[key]


def test_duration_uncalibrated_validation_and_eval(tmp_path: Path) -> None:
    raw = json.loads(_THRESHOLDS_PATH.read_text(encoding="utf-8"))
    # Current repo thresholds are calibrated for chatterbox GPU rows (O-4).
    loaded = ThresholdsFile.model_validate(raw)
    v3_en = loaded.checkpoints["chatterbox/multilingual-v3"]["en-us"]
    assert v3_en.provisional is False
    assert v3_en.duration_uncalibrated is False
    assert v3_en.reference_cps == 16.65
    assert v3_en.max_error_rate == 0.08

    # Non-provisional with duration_uncalibrated=True and reference_cps=None must validate.
    uncal_ok = json.loads(json.dumps(raw))
    uncal_ok["checkpoints"]["chatterbox/turbo"]["en-us"].update(
        {"duration_uncalibrated": True, "reference_cps": None}
    )
    ThresholdsFile.model_validate(uncal_ok)

    # Non-provisional with duration_uncalibrated=False and reference_cps=None must fail.
    bad_missing = json.loads(json.dumps(raw))
    bad_missing["checkpoints"]["chatterbox/turbo"]["en-us"].update(
        {"duration_uncalibrated": False, "reference_cps": None}
    )
    with pytest.raises(ValidationError):
        ThresholdsFile.model_validate(bad_missing)

    # Non-provisional with duration_uncalibrated=True and non-null reference_cps must fail.
    bad_both = json.loads(json.dumps(raw))
    bad_both["checkpoints"]["chatterbox/turbo"]["en-us"].update(
        {"duration_uncalibrated": True, "reference_cps": 15.0}
    )
    with pytest.raises(ValidationError):
        ThresholdsFile.model_validate(bad_both)

    # Provisional with duration_uncalibrated=True must fail.
    bad_prov = json.loads(json.dumps(raw))
    bad_prov["checkpoints"]["chatterbox/turbo"]["en-us"].update(
        {
            "provisional": True,
            "max_error_rate": None,
            "duration_uncalibrated": True,
            "reference_cps": None,
        }
    )
    with pytest.raises(ValidationError):
        ThresholdsFile.model_validate(bad_prov)

    # Evaluating an uncalibrated row skips duration_ratio QC but still catches clipping.
    passage = tmp_path / "uncal.txt"
    text = "Uncalibrated baseline sentence."
    passage.write_text(text, encoding="utf-8")
    with WorkerManager() as wm:
        res_ok = evaluate_passage(
            wm,
            _fake_target(),
            passage_path=passage,
            language="en-us",
            voice="fake_narrator",
            whisper_size="small",
            whisper_repo="Systran/faster-whisper-small",
            whisper_revision="5" * 40,
            transcriber=lambda *_a: text,
            reference_cps=None,
            max_error_rate=0.08,
            provisional=False,
            duration_uncalibrated=True,
        )
        assert res_ok.provisional is False
        assert res_ok.duration_uncalibrated is True
        assert res_ok.passed is True
        assert res_ok.qc.duration_ratio is None
        assert res_ok.qc.passed is True

        res_clip = evaluate_passage(
            wm,
            _fake_target(),
            passage_path=passage,
            language="en-us",
            voice="fake_narrator",
            whisper_size="small",
            whisper_repo="Systran/faster-whisper-small",
            whisper_revision="5" * 40,
            params={"fake_mode": "clip"},
            transcriber=lambda *_a: text,
            reference_cps=None,
            max_error_rate=0.08,
            provisional=False,
            duration_uncalibrated=True,
        )
        assert res_clip.passed is False
        assert any("clipping" in r for r in res_clip.qc.reasons)
