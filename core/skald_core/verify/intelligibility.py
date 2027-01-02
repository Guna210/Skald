"""Speech -> faster-whisper -> text intelligibility harness and threshold schema (SPEC V4)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
import numpy.typing as npt
import soundfile as sf  # type: ignore[import-untyped]
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from skald_core.audio.qc import (
    MAX_DURATION_RATIO,
    MIN_DURATION_RATIO,
    check_audio_qc,
    check_wav_qc,
)
from skald_core.catalog.schema import _REPO_ROOT, Catalog
from skald_core.models.bundled import default_bundled_dest_dir, ensure_bundled_revision
from skald_core.schemas.models import QcResult
from skald_core.storage import get_storage_dir
from skald_core.text.chunk import chunk_paragraph
from skald_core.text.normalize import normalize as normalize_book_text
from skald_core.workers.manager import WorkerManager, WorkerTarget

CER_LANGUAGES: frozenset[str] = frozenset({"zh", "ja", "ko"})
DEFAULT_THRESHOLDS_PATH = _REPO_ROOT / "selftest" / "thresholds.json"
DEFAULT_PASSAGES_DIR = _REPO_ROOT / "selftest" / "passages"
DEFAULT_BASE_SEED = 1001
# Kokoro-rendered by scripts/make_chatterbox_starters.py; PROVENANCE.json has the transcripts.
REFERENCE_CLIPS_DIR = _REPO_ROOT / "worker" / "skald_worker" / "assets" / "chatterbox"

INTRA_PARAGRAPH_PAUSE_S = 0.25
INTER_PARAGRAPH_PAUSE_S = 0.60

_WS_RE = re.compile(r"\s+")
_HEX_40_RE = re.compile(r"^[0-9a-f]{40}$")
_PARA_SPLIT_RE = re.compile(r"\r?\n\s*\r?\n")

MetricName = Literal["wer", "cer"]
TranscribeFn = Callable[[Path, str, str, str, str], str]


def primary_language_subtag(language: str) -> str:
    """Return the lowercased primary subtag of a BCP-47 tag (e.g. 'en-us' -> 'en')."""
    return re.split(r"[-_]", language.strip(), maxsplit=1)[0].lower()


def metric_for_language(language: str) -> MetricName:
    """Return 'cer' for zh/ja/ko and 'wer' for all other languages."""
    return "cer" if primary_language_subtag(language) in CER_LANGUAGES else "wer"


def normalize_for_eval(text: str) -> str:
    """Normalize text for WER/CER: NFC, lowercase, punctuation stripped, digits kept as written."""
    folded = unicodedata.normalize("NFC", text).lower()
    chars: list[str] = []
    for ch in folded:
        cat = unicodedata.category(ch)
        if cat == "Pd" or ch == "/":
            chars.append(" ")
        elif cat.startswith("P"):
            continue
        else:
            chars.append(ch)
    return _WS_RE.sub(" ", "".join(chars)).strip()


def edit_distance(ref: Sequence[str], hyp: Sequence[str]) -> int:
    """Compute Levenshtein edit distance between two token/character sequences."""
    if len(ref) < len(hyp):
        ref, hyp = hyp, ref
    prev = list(range(len(hyp) + 1))
    for i, r_tok in enumerate(ref, start=1):
        curr = [i]
        for j, h_tok in enumerate(hyp, start=1):
            cost = 0 if r_tok == h_tok else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def compute_wer(reference: str, hypothesis: str) -> float:
    """Compute Word Error Rate after T04.2 text normalization."""
    ref_words = normalize_for_eval(reference).split()
    hyp_words = normalize_for_eval(hypothesis).split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return float(edit_distance(ref_words, hyp_words)) / float(len(ref_words))


def compute_cer(reference: str, hypothesis: str) -> float:
    """Compute Character Error Rate (excluding spaces) after T04.2 text normalization."""
    ref_chars = list(normalize_for_eval(reference).replace(" ", ""))
    hyp_chars = list(normalize_for_eval(hypothesis).replace(" ", ""))
    if not ref_chars:
        return 0.0 if not hyp_chars else 1.0
    return float(edit_distance(ref_chars, hyp_chars)) / float(len(ref_chars))


def compute_error_rate(
    reference: str,
    hypothesis: str,
    *,
    language: str,
    metric: MetricName | None = None,
) -> tuple[MetricName, float]:
    """Compute WER or CER for `language` and return `(metric_name, score)`."""
    resolved = metric_for_language(language) if metric is None else metric
    if resolved == "cer":
        return resolved, compute_cer(reference, hypothesis)
    return resolved, compute_wer(reference, hypothesis)


class WhisperModelSpec(BaseModel):
    """Pinned faster-whisper CTranslate2 model repository and license."""

    model_config = ConfigDict(extra="forbid")

    repo: str = Field(min_length=3)
    revision: str
    license: str = Field(min_length=1)

    @field_validator("revision")
    @classmethod
    def _validate_revision(cls, value: str) -> str:
        if not _HEX_40_RE.match(value):
            raise ValueError("Whisper revision must be a 40-character lowercase hex commit SHA.")
        return value


class CloneVoice(BaseModel):
    """Clone test voice: a clip id from `REFERENCE_CLIPS_DIR/PROVENANCE.json`."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["clone"]
    clip: str = Field(min_length=1)

    def spec(self) -> dict[str, str]:
        """Return the worker's clone voice spec for this clip and its transcript."""
        provenance = json.loads(
            (REFERENCE_CLIPS_DIR / "PROVENANCE.json").read_text(encoding="utf-8")
        )
        entry = next((v for v in provenance["voices"] if v["id"] == self.clip), None)
        if entry is None:
            raise ValueError(f"Unknown reference clip {self.clip!r} in {REFERENCE_CLIPS_DIR}")
        return {
            "kind": "clone",
            "reference_wav": str(REFERENCE_CLIPS_DIR / entry["file"]),
            "reference_text": entry["text"],
        }


class DesignVoice(BaseModel):
    """Design test voice: a fixed description passed to `worker.design_sample`."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["design"]
    description: str = Field(min_length=1)


# A plain string is a preset voice id.
PresetId = Annotated[str, Field(min_length=1)]
ThresholdVoice = PresetId | Annotated[CloneVoice | DesignVoice, Field(discriminator="kind")]


class LanguageThreshold(BaseModel):
    """Expected intelligibility and pacing threshold for one checkpoint/language pair."""

    model_config = ConfigDict(extra="forbid")

    voice: ThresholdVoice
    metric: MetricName
    provisional: bool = False
    duration_uncalibrated: bool = False
    max_error_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    whisper_size: str = Field(min_length=1)
    whisper_repo: str = Field(min_length=3)
    whisper_revision: str
    reference_cps: float | None = Field(default=None, gt=0.0)
    duration_ratio_min: float = Field(default=MIN_DURATION_RATIO, gt=0.0)
    duration_ratio_max: float = Field(default=MAX_DURATION_RATIO, gt=0.0)

    @field_validator("whisper_revision")
    @classmethod
    def _validate_whisper_revision(cls, value: str) -> str:
        if not _HEX_40_RE.match(value):
            raise ValueError("whisper_revision must be a 40-character lowercase hex commit SHA.")
        return value

    @model_validator(mode="after")
    def _validate_band_and_provisional(self) -> LanguageThreshold:
        if self.duration_ratio_min >= self.duration_ratio_max:
            raise ValueError("duration_ratio_min must be < duration_ratio_max.")
        if self.provisional:
            if self.max_error_rate is not None:
                raise ValueError("Provisional threshold row must not set max_error_rate.")
            if self.duration_uncalibrated:
                raise ValueError("Provisional threshold row must not set duration_uncalibrated.")
        else:
            if self.max_error_rate is None:
                raise ValueError("Non-provisional threshold row requires max_error_rate.")
            if self.duration_uncalibrated:
                if self.reference_cps is not None:
                    raise ValueError("Uncalibrated threshold row must not set reference_cps.")
            elif self.reference_cps is None:
                raise ValueError("Non-provisional threshold row requires reference_cps.")
        return self


class ThresholdsFile(BaseModel):
    """Top-level schema for `selftest/thresholds.json`."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    whisper_settings: dict[str, Any]
    whisper_models: dict[str, WhisperModelSpec]
    checkpoints: dict[str, dict[str, LanguageThreshold]]

    @model_validator(mode="after")
    def _validate_cross_refs(self) -> ThresholdsFile:
        for cp_key, langs in self.checkpoints.items():
            for lang, entry in langs.items():
                expected_metric = metric_for_language(lang)
                if entry.metric != expected_metric:
                    raise ValueError(
                        f"{cp_key}/{lang}: expected metric {expected_metric!r}, "
                        f"got {entry.metric!r}."
                    )
                spec = self.whisper_models.get(entry.whisper_size)
                if spec is None:
                    raise ValueError(
                        f"{cp_key}/{lang}: unknown whisper_size {entry.whisper_size!r}."
                    )
                if entry.whisper_repo != spec.repo or entry.whisper_revision != spec.revision:
                    raise ValueError(
                        f"{cp_key}/{lang}: whisper_repo/revision do not match "
                        f"whisper_models[{entry.whisper_size!r}]."
                    )
        return self


def load_thresholds(path: Path = DEFAULT_THRESHOLDS_PATH) -> ThresholdsFile:
    """Load and validate `selftest/thresholds.json`."""
    return ThresholdsFile.model_validate_json(path.read_text(encoding="utf-8"))


def default_whisper_cache_dir() -> Path:
    """Return Whisper model cache folder (`SKALD_WHISPER_CACHE` or `.cache/whisper`)."""
    env_dir = os.environ.get("SKALD_WHISPER_CACHE", "").strip()
    if env_dir:
        return Path(env_dir)
    return _REPO_ROOT / ".cache" / "whisper"


class FasterWhisperTranscriber:
    """Lazy faster-whisper CPU int8 transcriber (never imported at module import time)."""

    def __init__(
        self,
        *,
        cache_dir: Path | None = None,
        local_files_only: bool = False,
        cpu_threads: int = 0,
    ) -> None:
        self._cache_dir = default_whisper_cache_dir() if cache_dir is None else cache_dir
        self._local_files_only = local_files_only
        self._cpu_threads = cpu_threads
        self._models: dict[tuple[str, str], Any] = {}

    def _get_model(self, repo: str, revision: str) -> Any:
        key = (repo, revision)
        cached = self._models.get(key)
        if cached is not None:
            return cached

        self._cache_dir.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("HF_HOME", str(self._cache_dir / "hf"))
        os.environ.setdefault("HF_HUB_CACHE", str(self._cache_dir))
        os.environ.setdefault("HF_XET_CACHE", str(self._cache_dir / "xet"))

        # Lazy import: faster_whisper / av / ctranslate2 must only load when verification runs.
        from faster_whisper import WhisperModel  # type: ignore[import-untyped]

        model = WhisperModel(
            repo,
            device="cpu",
            compute_type="int8",
            cpu_threads=self._cpu_threads,
            download_root=str(self._cache_dir),
            local_files_only=self._local_files_only,
            revision=revision,
        )
        self._models[key] = model
        return model

    def __call__(
        self,
        wav_path: Path,
        whisper_language: str,
        whisper_size: str,
        whisper_repo: str,
        whisper_revision: str,
    ) -> str:
        del whisper_size
        model = self._get_model(whisper_repo, whisper_revision)
        segments, _info = model.transcribe(
            str(wav_path),
            language=whisper_language,
            temperature=0.0,
            vad_filter=False,
        )
        parts = [str(seg.text).strip() for seg in segments if str(seg.text).strip()]
        return " ".join(parts).strip()


@dataclass(frozen=True)
class PassageEvalResult:
    """Result of synthesizing, QC-checking, and transcribing a single passage."""

    checkpoint_key: str
    language: str
    passage_name: str
    voice: str
    seed: int
    whisper_size: str
    whisper_revision: str
    metric: MetricName
    error_rate: float
    max_error_rate: float | None
    char_count: int
    speech_duration_s: float
    total_duration_s: float
    chars_per_s: float
    rtf: float
    synth_wall_s: float
    transcribe_wall_s: float
    qc: QcResult
    reference_text: str
    transcript: str
    normalized_reference: str
    normalized_transcript: str
    passed: bool
    failure_reasons: list[str]
    peak_vram_mb: float | None = None
    provisional: bool = False
    duration_uncalibrated: bool = False


def load_passages(passages_dir: Path, language: str) -> list[Path]:
    """Return sorted `.txt` passage files for `language`."""
    lang_dir = passages_dir / language
    if not lang_dir.is_dir():
        raise FileNotFoundError(f"Passages directory for {language!r} not found: {lang_dir}")
    files = sorted(p for p in lang_dir.iterdir() if p.is_file() and p.suffix == ".txt")
    if not files:
        raise FileNotFoundError(f"No .txt passage files found in {lang_dir}")
    return files


def _derive_chunk_seed(base_seed: int, chunk_id: str) -> int:
    digest = hashlib.sha256(f"{base_seed}\0{chunk_id}".encode()).digest()
    return int.from_bytes(digest[:4], "big") % (2**31)


def _split_paragraphs_and_chunk(
    text: str, *, language: str, max_chars: int
) -> list[list[tuple[str, str]]]:
    raw_paras = [p.strip() for p in _PARA_SPLIT_RE.split(text) if p.strip()]
    out: list[list[tuple[str, str]]] = []
    for p_idx, raw_para in enumerate(raw_paras):
        norm_para = normalize_book_text(raw_para)
        if not norm_para:
            continue
        res = chunk_paragraph(
            chapter_id="selftest",
            paragraph_id=f"p_{p_idx}",
            text=norm_para,
            language=language,
            max_chars=max_chars,
        )
        para_chunks = [(c.id, c.text) for c in res.chunks if c.text.strip()]
        if para_chunks:
            out.append(para_chunks)
    if not out:
        raise ValueError("Passage produced no speakable chunks after normalization.")
    return out


def passage_items(
    lang_map: Mapping[str, LanguageThreshold],
    passages: Mapping[str, Sequence[Path]],
    *,
    max_chars: int,
    seed: int,
) -> list[dict[str, Any]]:
    """Return every chunk `evaluate_passage` asks for, as `WorkerManager.synthesize` arguments."""
    items: list[dict[str, Any]] = []
    for language, paths in passages.items():
        voice = lang_map[language].voice
        assert not isinstance(voice, DesignVoice)
        spec = {"kind": "preset", "id": voice} if isinstance(voice, str) else voice.spec()
        for path in paths:
            text = path.read_text(encoding="utf-8").strip()
            for para in _split_paragraphs_and_chunk(text, language=language, max_chars=max_chars):
                items += [
                    {
                        "text": chunk,
                        "language": language,
                        "voice": spec,
                        "seed": _derive_chunk_seed(seed, chunk_id),
                    }
                    for chunk_id, chunk in para
                ]
    return items


class BatchedChunks:
    """Renders `items` in batches, then hands them to `evaluate_passage` like a `WorkerManager`.

    Batches are filled by text length, longest first, and mix languages and voices.
    """

    def __init__(
        self,
        manager: WorkerManager,
        target: WorkerTarget,
        items: Sequence[dict[str, Any]],
        *,
        max_batch: int,
        max_chars: int,
        out_dir: Path,
    ) -> None:
        queue = sorted(items, key=lambda item: len(item["text"]), reverse=True)
        # First the worst case: `max_batch` chunks must fit even when all have maximum length.
        speech = " ".join(it["text"] for it in items if it["language"] == queue[0]["language"])
        longest = {
            **queue[0],
            "text": (f"{speech} " * max_chars)[:max_chars],
            "out_path": out_dir / "longest.wav",
        }
        manager.synthesize_batch(target, [longest] * max_batch)

        self._done: dict[tuple[str, str], tuple[Path, dict[str, Any]]] = {}
        for start in range(0, len(queue), max_batch):
            batch = [
                {**item, "out_path": out_dir / f"{index:03d}.wav"}
                for index, item in enumerate(queue[start : start + max_batch], start)
            ]
            for item, result in zip(batch, manager.synthesize_batch(target, batch), strict=True):
                self._done[item["language"], item["text"]] = (item["out_path"], result)

    def synthesize(
        self, _target: WorkerTarget, *, text: str, language: str, out_path: Path, **_kwargs: Any
    ) -> dict[str, Any]:
        wav, result = self._done[language, text]
        shutil.copyfile(wav, out_path)
        return result


def evaluate_passage(
    manager: WorkerManager | BatchedChunks,
    target: WorkerTarget,
    *,
    passage_path: Path,
    language: str,
    voice: ThresholdVoice,
    whisper_size: str,
    whisper_repo: str,
    whisper_revision: str,
    transcriber: TranscribeFn,
    max_chars: int = 350,
    seed: int = DEFAULT_BASE_SEED,
    params: Mapping[str, Any] | None = None,
    reference_cps: float | None = None,
    max_error_rate: float | None = None,
    duration_ratio_min: float = MIN_DURATION_RATIO,
    duration_ratio_max: float = MAX_DURATION_RATIO,
    out_wav_path: Path | None = None,
    provisional: bool = False,
    duration_uncalibrated: bool = False,
) -> PassageEvalResult:
    """Synthesize `passage_path` with `target`, run C1.4 QC, transcribe, and compute WER/CER."""
    reference_text = passage_path.read_text(encoding="utf-8").strip()
    paragraphs = _split_paragraphs_and_chunk(reference_text, language=language, max_chars=max_chars)

    voice_spec: dict[str, str] = {}
    if isinstance(voice, str):
        voice_label = voice
        voice_spec = {"kind": "preset", "id": voice}
    elif isinstance(voice, CloneVoice):
        voice_label = f"clone:{voice.clip}"
        voice_spec = voice.spec()
    else:
        voice_label = "design"

    chunk_waves: list[npt.NDArray[np.float32]] = []
    chunk_is_new_para: list[bool] = []
    chunk_failures: list[str] = []
    sample_rate: int | None = None
    speech_duration_s = 0.0
    total_chars = 0
    synth_wall_s = 0.0
    peak_vram_mb: float | None = None

    with tempfile.TemporaryDirectory(prefix="skald-v4-") as tmp_dir:
        tmp_root = Path(tmp_dir)
        chunk_counter = 0
        for p_idx, para_chunks in enumerate(paragraphs):
            for c_idx, (chunk_id, chunk_text) in enumerate(para_chunks):
                chunk_wav = tmp_root / f"chunk_{chunk_counter:03d}.wav"
                chunk_counter += 1
                chunk_seed = _derive_chunk_seed(seed, chunk_id)
                if isinstance(voice, DesignVoice):
                    assert isinstance(manager, WorkerManager)
                    synth_res = manager.design_sample(
                        target,
                        description=voice.description,
                        sample_text=chunk_text,
                        language=language,
                        seed=chunk_seed,
                        out_path=chunk_wav,
                    )
                else:
                    synth_res = manager.synthesize(
                        target,
                        text=chunk_text,
                        language=language,
                        voice=voice_spec,
                        params=params,
                        seed=chunk_seed,
                        out_path=chunk_wav,
                    )
                raw_vram = synth_res.get("peak_vram_mb")
                if isinstance(raw_vram, (int, float)) and not isinstance(raw_vram, bool):
                    vram_val = float(raw_vram)
                    peak_vram_mb = vram_val if peak_vram_mb is None else max(peak_vram_mb, vram_val)

                chunk_qc = check_wav_qc(chunk_wav)
                if not chunk_qc.passed:
                    chunk_failures.append(
                        f"chunk[{chunk_counter - 1}]:{','.join(chunk_qc.reasons)}"
                    )

                samples, sr_raw = sf.read(str(chunk_wav), dtype="float32", always_2d=False)
                sr = int(sr_raw)
                arr = np.asarray(samples, dtype=np.float32)
                if arr.ndim == 2:
                    arr = np.mean(arr, axis=1, dtype=np.float32)
                if sample_rate is None:
                    sample_rate = sr
                elif sr != sample_rate:
                    raise ValueError(
                        f"Inconsistent chunk sample rate: expected {sample_rate}, got {sr}"
                    )

                dur = float(synth_res.get("duration_s", float(arr.size) / float(sr)))
                speech_duration_s += dur
                # The worker's own timing: for a batch, each chunk carries its share of the time.
                synth_wall_s += float(synth_res["rtf"]) * dur
                total_chars += len(chunk_text)
                chunk_waves.append(arr)
                chunk_is_new_para.append(p_idx > 0 and c_idx == 0)

        assert sample_rate is not None and chunk_waves
        intra_pause = np.zeros(int(round(sample_rate * INTRA_PARAGRAPH_PAUSE_S)), dtype=np.float32)
        inter_pause = np.zeros(int(round(sample_rate * INTER_PARAGRAPH_PAUSE_S)), dtype=np.float32)
        stitched: list[npt.NDArray[np.float32]] = []
        for idx, (wave, is_new_para) in enumerate(zip(chunk_waves, chunk_is_new_para, strict=True)):
            if idx > 0:
                stitched.append(inter_pause if is_new_para else intra_pause)
            stitched.append(wave)
        combined = stitched[0] if len(stitched) == 1 else np.concatenate(stitched)

        combined_wav = tmp_root / "combined.wav" if out_wav_path is None else out_wav_path
        combined_wav.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(combined_wav), combined, sample_rate, subtype="PCM_16")

        combined_qc = check_audio_qc(combined, sample_rate)
        # Ratio uses speech-only duration (inserted pauses excluded), not combined audio.
        expected_duration_s: float | None = None
        duration_ratio: float | None = None
        reasons = list(combined_qc.reasons)
        if reference_cps is not None and reference_cps > 0.0 and total_chars > 0:
            expected_duration_s = float(total_chars) / float(reference_cps)
            duration_ratio = speech_duration_s / expected_duration_s
            if duration_ratio < duration_ratio_min or duration_ratio > duration_ratio_max:
                reasons.append("duration_ratio")
        for cf in chunk_failures:
            reasons.append(cf)
        qc_passed = not reasons
        qc = QcResult(
            duration_s=speech_duration_s,
            expected_duration_s=expected_duration_s,
            duration_ratio=duration_ratio,
            max_silence_s=combined_qc.max_silence_s,
            clipped_fraction=combined_qc.clipped_fraction,
            empty_or_nan=combined_qc.empty_or_nan,
            passed=qc_passed,
            reasons=reasons,
        )

        whisper_lang = primary_language_subtag(language)
        t_tr0 = time.monotonic()
        transcript = transcriber(
            combined_wav,
            whisper_lang,
            whisper_size,
            whisper_repo,
            whisper_revision,
        )
        transcribe_wall_s = time.monotonic() - t_tr0

    metric, error_rate = compute_error_rate(reference_text, transcript, language=language)
    chars_per_s = float(total_chars) / speech_duration_s if speech_duration_s > 0 else 0.0
    rtf = synth_wall_s / speech_duration_s if speech_duration_s > 0 else 0.0

    failure_reasons: list[str] = []
    if not qc.passed:
        failure_reasons.extend(f"qc:{r}" for r in qc.reasons)
    if max_error_rate is not None and error_rate > max_error_rate:
        failure_reasons.append(f"{metric}:{error_rate:.4f}>{max_error_rate:.4f}")

    checkpoint_key = f"{target.model_id}/{target.checkpoint_id}"
    return PassageEvalResult(
        checkpoint_key=checkpoint_key,
        language=language,
        passage_name=passage_path.name,
        voice=voice_label,
        seed=seed,
        whisper_size=whisper_size,
        whisper_revision=whisper_revision,
        metric=metric,
        error_rate=error_rate,
        max_error_rate=max_error_rate,
        char_count=total_chars,
        speech_duration_s=speech_duration_s,
        total_duration_s=float(combined.size) / float(sample_rate),
        chars_per_s=chars_per_s,
        rtf=rtf,
        synth_wall_s=synth_wall_s,
        transcribe_wall_s=transcribe_wall_s,
        qc=qc,
        reference_text=reference_text,
        transcript=transcript,
        normalized_reference=normalize_for_eval(reference_text),
        normalized_transcript=normalize_for_eval(transcript),
        passed=not failure_reasons,
        failure_reasons=failure_reasons,
        peak_vram_mb=peak_vram_mb,
        provisional=provisional,
        duration_uncalibrated=duration_uncalibrated,
    )


def _resolve_model_files_dir(
    model_id: str,
    checkpoint_id: str,
    *,
    catalog_path: Path,
    files_dir: Path | None = None,
) -> tuple[WorkerTarget, int]:
    catalog = Catalog.model_validate_json(catalog_path.read_text(encoding="utf-8"))
    model = next((m for m in catalog.models if m.id == model_id), None)
    if model is None:
        raise ValueError(f"Unknown model {model_id!r} in {catalog_path}")
    cp = next((c for c in model.checkpoints if c.id == checkpoint_id), None)
    if cp is None:
        raise ValueError(f"Unknown checkpoint {checkpoint_id!r} for {model_id!r}")
    rev = next((r for r in cp.revisions if r.id == cp.default_revision), None)
    if rev is None:
        raise ValueError(f"Missing default revision {cp.default_revision!r} for {model_id}")

    if files_dir is not None:
        resolved_dir = files_dir
    elif rev.bundled:
        resolved_dir = ensure_bundled_revision(
            model.id,
            cp.id,
            rev.id,
            dest_dir=default_bundled_dest_dir(model_id),
            catalog_path=catalog_path,
            allow_download=os.environ.get("CI") != "true",
        )
    else:
        resolved_dir = get_storage_dir() / "models" / model.id / cp.id / rev.id

    target = WorkerTarget(
        adapter=model.family_adapter,
        model_id=model.id,
        checkpoint_id=cp.id,
        revision_id=rev.id,
        files_dir=resolved_dir,
        device="cpu",
        pack=model.pack,
    )
    return target, cp.max_chars


def evaluate_checkpoint(
    model_id: str,
    checkpoint_id: str,
    *,
    languages: Sequence[str] | None = None,
    thresholds_path: Path = DEFAULT_THRESHOLDS_PATH,
    passages_dir: Path = DEFAULT_PASSAGES_DIR,
    catalog_path: Path | None = None,
    files_dir: Path | None = None,
    seed: int = DEFAULT_BASE_SEED,
    transcriber: TranscribeFn | None = None,
    manager: WorkerManager | None = None,
) -> list[PassageEvalResult]:
    """Run V4 intelligibility checks for all configured passages of a checkpoint."""
    thresholds = load_thresholds(thresholds_path)
    cp_key = f"{model_id}/{checkpoint_id}"
    lang_map = thresholds.checkpoints.get(cp_key)
    if lang_map is None:
        raise ValueError(f"Checkpoint {cp_key!r} not found in {thresholds_path}")

    resolved_catalog = (
        (_REPO_ROOT / "catalog" / "catalog.json") if catalog_path is None else catalog_path
    )
    target, max_chars = _resolve_model_files_dir(
        model_id,
        checkpoint_id,
        catalog_path=resolved_catalog,
        files_dir=files_dir,
    )
    target_langs = list(lang_map.keys()) if languages is None else list(languages)
    for lang in target_langs:
        if lang not in lang_map:
            raise ValueError(f"Language {lang!r} not configured for {cp_key!r}")

    effective_transcriber = FasterWhisperTranscriber() if transcriber is None else transcriber
    owns_manager = manager is None
    wm = WorkerManager() if manager is None else manager
    results: list[PassageEvalResult] = []
    try:
        for lang in target_langs:
            cfg = lang_map[lang]
            for passage_path in load_passages(passages_dir, lang):
                results.append(
                    evaluate_passage(
                        wm,
                        target,
                        passage_path=passage_path,
                        language=lang,
                        voice=cfg.voice,
                        whisper_size=cfg.whisper_size,
                        whisper_repo=cfg.whisper_repo,
                        whisper_revision=cfg.whisper_revision,
                        transcriber=effective_transcriber,
                        max_chars=max_chars,
                        seed=seed,
                        reference_cps=cfg.reference_cps,
                        max_error_rate=cfg.max_error_rate,
                        duration_ratio_min=cfg.duration_ratio_min,
                        duration_ratio_max=cfg.duration_ratio_max,
                        provisional=cfg.provisional,
                        duration_uncalibrated=cfg.duration_uncalibrated,
                    )
                )
    finally:
        if owns_manager:
            wm.shutdown()
    return results


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for running V4 intelligibility checks (output goes to stderr)."""
    parser = argparse.ArgumentParser(
        description="Run V4 intelligibility verification for a catalog checkpoint."
    )
    parser.add_argument("--model", default="kokoro", help="Catalog model id (default: kokoro).")
    parser.add_argument("--checkpoint", default="v1.0", help="Checkpoint id (default: v1.0).")
    parser.add_argument(
        "--language",
        action="append",
        dest="languages",
        default=None,
        help="Language tag to run (repeatable; defaults to all configured languages).",
    )
    parser.add_argument("--thresholds", type=Path, default=DEFAULT_THRESHOLDS_PATH)
    parser.add_argument("--passages-dir", type=Path, default=DEFAULT_PASSAGES_DIR)
    parser.add_argument("--catalog", type=Path, default=_REPO_ROOT / "catalog" / "catalog.json")
    parser.add_argument("--files-dir", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=DEFAULT_BASE_SEED)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)

    results = evaluate_checkpoint(
        args.model,
        args.checkpoint,
        languages=args.languages,
        thresholds_path=args.thresholds,
        passages_dir=args.passages_dir,
        catalog_path=args.catalog,
        files_dir=args.files_dir,
        seed=args.seed,
    )
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        payload = [{**asdict(r), "qc": r.qc.model_dump(mode="json")} for r in results]
        args.json_out.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    all_passed = True
    for r in results:
        status = ("PROVISIONAL" if r.provisional else "PASS") if r.passed else "FAIL"
        if r.provisional and r.qc.duration_ratio is None:
            ratio_str = "n/a (provisional)"
        elif r.duration_uncalibrated and r.qc.duration_ratio is None:
            ratio_str = "n/a (uncalibrated)"
        else:
            ratio_str = str(r.qc.duration_ratio)
        max_str = "provisional" if r.provisional and r.max_error_rate is None else r.max_error_rate
        print(
            f"[{status}] {r.checkpoint_key} {r.language}/{r.passage_name} "
            f"{r.metric}={r.error_rate:.4f} (max={max_str}) "
            f"ratio={ratio_str} cps={r.chars_per_s:.2f} rtf={r.rtf:.2f} "
            f"reasons={r.failure_reasons}",
            file=sys.stderr,
        )
        if not r.passed:
            all_passed = False
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
