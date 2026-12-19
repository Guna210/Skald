"""Kokoro-82M bundled ONNX adapter.

Third-party attributions for mirrored/copied permissive code (per SPEC D2, G-K1, G-K2):

1. Minimal ONNX Runtime inference call (`KokoroAdapter._run_ort_tokens`) mirrored from
   `kokoro-onnx` 0.6.1 (https://github.com/thewh1teagle/kokoro-onnx), Copyright (c) 2024
   thewh1teagle, MIT License. `kokoro-onnx` itself is never imported because it loads GPL
   `libespeak-ng` in-process via `phonemizer` and `espeakng-loader`.

2. `EspeakFallback.E2M` (`_E2M_FALLBACK`) and `EspeakG2P.e2m` (`_E2M_NON_EN`) tables and
   post-processing logic copied from `misaki` 0.9.4 (https://github.com/hexgrad/misaki),
   Apache License 2.0. `misaki.espeak` itself is never imported; `espeak-ng` 1.52.0 runs
   strictly as an isolated child subprocess.
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import logging
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel, ConfigDict, Field

from skald_worker.protocol import (
    INVALID_PARAMS,
    Adapter,
    AudioResult,
    BlendVoiceSpec,
    Capability,
    CloneVoiceSpec,
    LoadResult,
    PresetVoiceSpec,
    VoiceInfo,
    WorkerError,
)

logger = logging.getLogger(__name__)

_SAMPLE_RATE = 24000
_MAX_PHONEME_TOKENS = 510
_OOD_CACHE_CAP = 8192
_ESPEAK_TIMEOUT_S = 30.0

_FORBIDDEN_PACKAGES: frozenset[str] = frozenset(
    {
        "kokoro-onnx",
        "phonemizer",
        "phonemizer-fork",
        "espeakng-loader",
    }
)
_FORBIDDEN_MODULES: tuple[str, ...] = (
    "kokoro_onnx",
    "phonemizer",
    "espeakng_loader",
)
_PEP503_RE = re.compile(r"[-_.]+")

_ESPEAK_BIN_BY_PLATFORM: dict[str, str] = {
    "win64": "espeak-ng.exe",
    "linux64": "espeak-ng",
}

_SENTINEL_IN = "[[p]] [[k]] [[t]] [[m]] [[n]] [[s]]."
_SENTINEL_OUT = "p k t m n s"

# Copied from misaki==0.9.4 misaki/espeak.py (`EspeakFallback.E2M`), Apache-2.0.
_E2M_FALLBACK: tuple[tuple[str, str], ...] = tuple(
    sorted(
        {
            "ʔˌn\u0329": "ʔn",
            "ʔn\u0329": "ʔn",
            "a^ɪ": "I",
            "a^ʊ": "W",
            "d^ʒ": "ʤ",
            "e^ɪ": "A",
            "e": "A",
            "t^ʃ": "ʧ",
            "ɔ^ɪ": "Y",
            "ə^l": "ᵊl",
            "ʲo": "jo",
            "ʲə": "jə",
            "ʲ": "",
            "ɚ": "əɹ",
            "r": "ɹ",
            "x": "k",
            "ç": "k",
            "ɐ": "ə",
            "ɬ": "l",
            "\u0303": "",
        }.items(),
        key=lambda kv: -len(kv[0]),
    )
)

# Copied from misaki==0.9.4 misaki/espeak.py (`EspeakG2P.e2m`), Apache-2.0.
_E2M_NON_EN: tuple[tuple[str, str], ...] = tuple(
    sorted(
        {
            "a^ɪ": "I",
            "a^ʊ": "W",
            "d^z": "ʣ",
            "d^ʒ": "ʤ",
            "e^ɪ": "A",
            "o^ʊ": "O",
            "ə^ʊ": "Q",
            "s^s": "S",
            "t^s": "ʦ",
            "t^ʃ": "ʧ",
            "ɔ^ɪ": "Y",
        }.items()
    )
)

_PUNCT_SPLIT_RE = re.compile(r"([,;:.!?¡¿।…—–\"«»()\[\]{}“”]+)")
_WS_WORD_RE = re.compile(r"\s+[^\W\d_]")
_NON_EN_ABBREVS: dict[str, frozenset[str]] = {
    "fr": frozenset({"M", "MM", "Mme", "Mlle", "Mgr", "Dr", "St", "Ste"}),
    "es": frozenset({"Sr", "Sra", "Srta", "D", "Dª", "Dr", "Dra", "Ud", "Uds", "Sto", "Sta"}),
    "pt-br": frozenset(
        {
            "Sr",
            "Sra",
            "Srta",
            "D",
            "Dr",
            "Dra",
            "V",
            "Ex",
            "Exmo",
            "Exma",
            "Prof",
            "Profa",
            "Sto",
            "Sta",
        }
    ),
    "it": frozenset({"Sig", "Dott", "Prof", "S", "V", "On"}),
    "hi": frozenset(),
}
_LANG_FLAG_RE = re.compile(r"\([a-z]{2,3}(?:-[a-z]{2,4})?\)")

# Excluded at launch per G-K4: jf_*, jm_* (ja), zf_*, zm_* (zh).
_VOICE_PREFIX_META: dict[str, tuple[str, str]] = {
    "af": ("en-us", "female"),
    "am": ("en-us", "male"),
    "bf": ("en-gb", "female"),
    "bm": ("en-gb", "male"),
    "ef": ("es", "female"),
    "em": ("es", "male"),
    "ff": ("fr", "female"),
    "fm": ("fr", "male"),
    "hf": ("hi", "female"),
    "hm": ("hi", "male"),
    "if": ("it", "female"),
    "im": ("it", "male"),
    "pf": ("pt-br", "female"),
    "pm": ("pt-br", "male"),
}

_MODEL_CANDIDATES: tuple[str, ...] = (
    "kokoro-v1.0.fp16.onnx",
    "kokoro-v1.0.onnx",
)


class KokoroParams(BaseModel):
    """Parameter schema declared by the Kokoro adapter."""

    model_config = ConfigDict(extra="forbid")

    speed: float = Field(
        default=1.0,
        ge=0.5,
        le=2.0,
        allow_inf_nan=False,
        description="Speech playback speed multiplier.",
    )


def _detect_platform() -> str | None:
    sys_name = platform.system().lower()
    arch = platform.machine().lower()
    if sys_name == "windows" and arch in {"amd64", "x86_64", "x64"}:
        return "win64"
    if sys_name == "linux" and arch in {"x86_64", "amd64"}:
        return "linux64"
    return None


def _check_forbidden_packages() -> None:
    found: list[str] = []
    for dist in importlib.metadata.distributions():
        try:
            meta = dist.metadata
            raw_name = meta["Name"] if meta is not None and "Name" in meta else None
        except (UnicodeDecodeError, OSError):
            continue
        if raw_name is None:
            continue
        norm = _PEP503_RE.sub("-", raw_name).lower()
        if norm in _FORBIDDEN_PACKAGES:
            found.append(raw_name)

    for mod_name in _FORBIDDEN_MODULES:
        try:
            spec = importlib.util.find_spec(mod_name)
        except ValueError:
            spec = None
        if spec is not None and mod_name not in found:
            found.append(mod_name)

    if found:
        joined = ", ".join(sorted(set(found)))
        raise WorkerError(
            "adapter_unavailable",
            f"Forbidden GPL/in-process-espeak package(s) installed: {joined}.",
            details={"forbidden": sorted(set(found))},
            hint="Uninstall kokoro-onnx, phonemizer, phonemizer-fork, and espeakng-loader.",
        )


def _resolve_espeak_ng() -> tuple[Path, Path]:
    """Return `(espeak_ng_exe, espeak_ng_data_dir)` or raise `WorkerError`."""
    candidates: list[tuple[Path, Path]] = []

    env_bin = os.environ.get("SKALD_ESPEAK_NG", "").strip()
    env_data = os.environ.get("SKALD_ESPEAK_DATA_PATH", "").strip()
    if env_bin:
        exe = Path(env_bin)
        data = Path(env_data) if env_data else exe.parent / "espeak-ng-data"
        candidates.append((exe, data))

    plat = _detect_platform()
    if plat is not None:
        bin_name = _ESPEAK_BIN_BY_PLATFORM[plat]
        env_vendor = os.environ.get("SKALD_VENDOR", "").strip()
        if env_vendor:
            exe = Path(env_vendor) / "espeak-ng" / plat / bin_name
            candidates.append((exe, Path(env_data) if env_data else exe.parent / "espeak-ng-data"))

        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            base = Path(meipass)
            for rel in (
                base / "vendor" / "espeak-ng" / plat / bin_name,
                base / "espeak-ng" / bin_name,
            ):
                candidates.append(
                    (rel, Path(env_data) if env_data else rel.parent / "espeak-ng-data")
                )

        repo_exe = Path(__file__).resolve().parents[3] / "vendor" / "espeak-ng" / plat / bin_name
        candidates.append(
            (repo_exe, Path(env_data) if env_data else repo_exe.parent / "espeak-ng-data")
        )

    for exe, data in candidates:
        if exe.is_file() and (data / "phontab").is_file():
            return exe, data

    searched = [str(exe) for exe, _ in candidates]
    raise WorkerError(
        "adapter_unavailable",
        "Bundled espeak-ng 1.52.0 executable or espeak-ng-data could not be found.",
        details={"searched": searched},
        hint="Run scripts/fetch_deps.py or set SKALD_VENDOR / SKALD_ESPEAK_NG.",
    )


def _apply_e2m_fallback(raw: str, *, british: bool) -> str:
    """Convert raw `espeak-ng --ipa=3 --tie=^` word output to Misaki English IPA."""
    ps = raw.strip()
    if not ps:
        return ""
    for old, new in _E2M_FALLBACK:
        ps = ps.replace(old, new)
    ps = re.sub(r"(\S)\u0329", r"ᵊ\1", ps).replace(chr(809), "")
    if british:
        ps = ps.replace("e^ə", "ɛː").replace("iə", "ɪə").replace("ə^ʊ", "Q")
    else:
        ps = (
            ps.replace("o^ʊ", "O")
            .replace("ɜːɹ", "ɜɹ")
            .replace("ɜː", "ɜɹ")
            .replace("ɪə", "iə")
            .replace("ː", "")
        )
    ps = ps.replace("o", "ɔ").replace("ɾ", "T").replace("ʔ", "t")
    return ps.replace("^", "")


def _apply_e2m_non_en(raw: str) -> str:
    """Convert raw `espeak-ng --ipa=3 --tie=^` non-English output to Kokoro IPA."""
    ps = _LANG_FLAG_RE.sub("", raw.strip())
    if not ps:
        return ""
    for old, new in _E2M_NON_EN:
        ps = ps.replace(old, new)
    return ps.replace("^", "").replace("-", "")


def _split_non_english_punct(text: str, lang: str) -> list[str]:
    """Split text on `_PUNCT_SPLIT_RE`, keeping numeric `.`/`,` and listed abbreviations intact."""
    abbrevs = _NON_EN_ABBREVS.get(lang, frozenset())
    parts: list[str] = []
    last = 0
    for match in _PUNCT_SPLIT_RE.finditer(text):
        start, end = match.start(), match.end()
        tok = match.group(0)
        keep_inside = False
        if tok in (".", ",") and start > 0 and end < len(text):
            if text[start - 1].isdigit() and text[end].isdigit():
                keep_inside = True
        if not keep_inside and tok == "." and abbrevs:
            w_start = start
            while w_start > 0 and text[w_start - 1].isalpha():
                w_start -= 1
            word = text[w_start:start]
            boundary_ok = w_start == 0 or not (
                text[w_start - 1].isalnum() or text[w_start - 1] == "_"
            )
            if boundary_ok and word in abbrevs and _WS_WORD_RE.match(text, end) is not None:
                keep_inside = True
        if keep_inside:
            continue
        parts.append(text[last:start])
        parts.append(tok)
        last = end
    parts.append(text[last:])
    return parts


def _voice_display_name(voice_id: str) -> str:
    _, _, raw_name = voice_id.partition("_")
    label = raw_name or voice_id
    return label.replace("_", " ").strip().title()


class KokoroAdapter(Adapter):
    """Bundled CPU adapter for Kokoro-82M using onnxruntime, misaki, and espeak-ng."""

    name: ClassVar[str] = "kokoro"
    version: ClassVar[str] = "0.1.0"
    capabilities: ClassVar[tuple[Capability, ...]] = ("presets", "blend", "speed")
    max_chars: ClassVar[int] = 350
    languages: ClassVar[tuple[str, ...]] = ("en-us", "en-gb", "es", "fr", "hi", "it", "pt-br")
    deterministic_cpu: ClassVar[bool] = False
    params_model: ClassVar[type[BaseModel]] = KokoroParams

    def __init__(self) -> None:
        self._session: Any = None
        self._vocab: dict[str, int] = {}
        self._voices: dict[str, npt.NDArray[np.float32]] = {}
        self._voice_infos: list[VoiceInfo] = []
        self._en_g2p: dict[str, Any] = {}
        self._ood_cache: dict[tuple[str, str], str] = {}
        self._espeak_exe: Path | None = None
        self._espeak_data_dir: Path | None = None

    def check_dependencies(self) -> None:
        _check_forbidden_packages()
        try:
            import misaki.en
            import num2words  # type: ignore[import-untyped]
            import onnxruntime
            import spacy
        except ImportError as exc:
            raise WorkerError(
                "adapter_unavailable",
                f"Missing Kokoro runtime dependency: {exc}",
                details={"missing": str(exc)},
                hint="Reinstall core dependencies with scripts/setup.",
            ) from exc
        del misaki, num2words, onnxruntime

        if not spacy.util.is_package("en_core_web_sm"):
            raise WorkerError(
                "adapter_unavailable",
                "Missing required spaCy model package 'en_core_web_sm'.",
                details={"package": "en_core_web_sm"},
                hint="Install en_core_web_sm into the core environment.",
            )

        exe, data_dir = _resolve_espeak_ng()
        self._espeak_exe = exe
        self._espeak_data_dir = data_dir

    def _get_espeak_paths(self) -> tuple[Path, Path]:
        if (
            self._espeak_exe is None
            or self._espeak_data_dir is None
            or not self._espeak_exe.is_file()
            or not (self._espeak_data_dir / "phontab").is_file()
        ):
            self._espeak_exe, self._espeak_data_dir = _resolve_espeak_ng()
        return self._espeak_exe, self._espeak_data_dir

    def _run_espeak_batch(self, items: list[str], espeak_lang: str) -> list[str]:
        if not items:
            return []
        exe, data_dir = self._get_espeak_paths()
        escaped = [
            it.replace("\x00", " ")
            .replace("\r", " ")
            .replace("\n", " ")
            .replace("[[", "[")
            .replace("]]", "]")
            .strip()
            for it in items
        ]
        # Blank-line sentinel clauses keep batch alignment exact across internal clause breaks.
        payload = (
            f"{_SENTINEL_IN}\n\n" + "\n\n".join(f"{it}\n\n{_SENTINEL_IN}" for it in escaped) + "\n"
        )
        env = dict(os.environ)
        env["ESPEAK_DATA_PATH"] = str(data_dir)
        run_kwargs: dict[str, Any] = {}
        if sys.platform == "win32":
            run_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

        try:
            proc = subprocess.run(  # noqa: UP022
                [
                    str(exe),
                    f"--path={data_dir.parent}",
                    "-v",
                    espeak_lang,
                    "-q",
                    "--ipa=3",
                    "--tie=^",
                    "--stdin",
                ],
                input=payload,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=_ESPEAK_TIMEOUT_S,
                check=False,
                **run_kwargs,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise WorkerError(
                "internal",
                f"Failed running espeak-ng for {espeak_lang!r}: {exc}",
                details={"language": espeak_lang, "exe": str(exe)},
            ) from exc

        if proc.stderr.strip():
            logger.warning("espeak-ng (%s) stderr: %s", espeak_lang, proc.stderr.strip())
        if proc.returncode != 0:
            raise WorkerError(
                "internal",
                f"espeak-ng exited with code {proc.returncode} for {espeak_lang!r}.",
                details={"returncode": proc.returncode, "stderr": proc.stderr.strip()},
            )

        groups: list[str] = []
        current: list[str] | None = None
        for raw_line in proc.stdout.splitlines():
            ln = raw_line.strip()
            if not ln:
                continue
            if ln == _SENTINEL_OUT:
                if current is not None:
                    groups.append(" ".join(current))
                current = []
            elif current is not None:
                current.append(ln)

        if len(groups) != len(items):
            raise WorkerError(
                "internal",
                f"espeak-ng batch alignment mismatch for {espeak_lang!r}.",
                details={"expected": len(items), "actual": len(groups)},
            )
        return groups

    def _get_english_g2p(self, lang: str) -> Any:
        g2p = self._en_g2p.get(lang)
        if g2p is not None:
            return g2p

        import spacy

        if not spacy.util.is_package("en_core_web_sm"):
            raise WorkerError(
                "adapter_unavailable",
                "Missing required spaCy model package 'en_core_web_sm'.",
                details={"package": "en_core_web_sm"},
            )

        from misaki import en as misaki_en

        g2p = misaki_en.G2P(trf=False, british=(lang == "en-gb"), fallback=None)
        self._en_g2p[lang] = g2p
        return g2p

    def _phonemize_english(self, text: str, lang: str) -> str:
        british = lang == "en-gb"
        g2p = self._get_english_g2p(lang)
        missing: set[str] = set()

        def pass1_fallback(token: Any) -> tuple[str | None, int | None]:
            key = (lang, str(token.text))
            cached = self._ood_cache.get(key)
            if cached is not None:
                return cached, 2
            missing.add(str(token.text))
            return None, None

        g2p.fallback = pass1_fallback
        try:
            phonemes, _ = g2p(text)
            if not missing:
                return str(phonemes)

            words = sorted(missing)
            raw_list = self._run_espeak_batch(words, lang)
            if len(self._ood_cache) + len(words) > _OOD_CACHE_CAP:
                self._ood_cache.clear()
            for word, raw_ipa in zip(words, raw_list, strict=True):
                self._ood_cache[(lang, word)] = _apply_e2m_fallback(raw_ipa, british=british)

            g2p.fallback = lambda tk: (self._ood_cache.get((lang, str(tk.text)), ""), 2)
            phonemes, _ = g2p(text)
            return str(phonemes)
        finally:
            g2p.fallback = None

    def _phonemize_non_english(self, text: str, lang: str) -> str:
        espeak_lang = "fr-fr" if lang == "fr" else lang
        wrapped = (
            text.replace("«", chr(8220)).replace("»", chr(8221)).replace("(", "«").replace(")", "»")
        )
        parts = _split_non_english_punct(wrapped, lang)
        span_indices = [idx for idx, part in enumerate(parts) if idx % 2 == 0 and part.strip()]
        spans = [parts[idx].strip() for idx in span_indices]
        if not spans:
            return text

        raw_lines = self._run_espeak_batch(spans, espeak_lang)
        converted = {
            idx: _apply_e2m_non_en(raw) for idx, raw in zip(span_indices, raw_lines, strict=True)
        }
        out_parts: list[str] = []
        for idx, part in enumerate(parts):
            if idx % 2 == 1:
                out_parts.append(part)
            elif idx in converted:
                lead = " " if part and part[0].isspace() else ""
                trail = " " if part and part[-1].isspace() else ""
                out_parts.append(lead + converted[idx] + trail)
            elif part:
                out_parts.append(" ")
        joined = re.sub(r"\s+", " ", "".join(out_parts)).strip()
        return joined.replace("«", "(").replace("»", ")")

    def _phonemize(self, text: str, lang: str) -> str:
        if lang in ("en-us", "en-gb"):
            return self._phonemize_english(text, lang)
        return self._phonemize_non_english(text, lang)

    def _resolve_model_file(self, files_dir: Path) -> Path:
        for name in _MODEL_CANDIDATES:
            candidate = files_dir / name
            if candidate.is_file():
                return candidate
        onnx_files = sorted(files_dir.glob("*.onnx"))
        if len(onnx_files) == 1:
            return onnx_files[0]
        raise WorkerError(
            "unsupported_format",
            f"No supported Kokoro ONNX model file found in {files_dir}.",
            details={"files_dir": str(files_dir)},
            hint="Verify bundled Kokoro files are intact before loading.",
        )

    def load(
        self,
        checkpoint_id: str,
        files_dir: Path,
        device: str,
        dtype: str,
        threads: int | None,
    ) -> LoadResult:
        del checkpoint_id, dtype
        if device != "cpu":
            raise WorkerError(
                "adapter_unavailable",
                f"Kokoro adapter supports only 'cpu', got {device!r}.",
                details={"device": device, "device_options": self.device_options()},
            )

        self.check_dependencies()
        model_path = self._resolve_model_file(files_dir)
        voices_path = files_dir / "voices-v1.0.bin"
        if not voices_path.is_file():
            raise WorkerError(
                "unsupported_format",
                f"Missing Kokoro voices file at {voices_path}.",
                details={"voices_path": str(voices_path)},
            )

        import onnxruntime as ort

        sess_opts = ort.SessionOptions()
        if threads is not None and threads > 0:
            sess_opts.intra_op_num_threads = threads
            sess_opts.inter_op_num_threads = 1

        session = ort.InferenceSession(
            str(model_path),
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )
        meta = session.get_modelmeta().custom_metadata_map
        raw_cfg = meta.get("kokoro_config") or meta.get("config")
        if not raw_cfg:
            raise WorkerError(
                "unsupported_format",
                f"ONNX model {model_path.name!r} is missing kokoro_config metadata.",
            )
        cfg = json.loads(raw_cfg)
        vocab = cfg.get("vocab")
        if not isinstance(vocab, dict) or not vocab:
            raise WorkerError(
                "unsupported_format",
                f"ONNX model {model_path.name!r} has invalid vocab metadata.",
            )

        voices: dict[str, npt.NDArray[np.float32]] = {}
        voice_infos: list[VoiceInfo] = []
        with np.load(voices_path, allow_pickle=False) as npz:
            for key in sorted(npz.files):
                prefix = key.split("_", 1)[0]
                lang_gender = _VOICE_PREFIX_META.get(prefix)
                if lang_gender is None:
                    continue
                arr = np.asarray(npz[key], dtype=np.float32)
                if arr.ndim == 2:
                    arr = arr[:, np.newaxis, :]
                if arr.ndim != 3 or arr.shape[0] < 1 or arr.shape[2] != 256:
                    raise WorkerError(
                        "unsupported_format",
                        f"Unexpected voice vector shape {arr.shape} for {key!r}.",
                    )
                voices[key] = arr.copy()
                voice_lang, gender = lang_gender
                voice_infos.append(
                    VoiceInfo(
                        id=key,
                        name=_voice_display_name(key),
                        language=voice_lang,
                        gender=gender,
                    )
                )

        if not voices:
            raise WorkerError(
                "unsupported_format",
                f"No supported launch voices loaded from {voices_path}.",
            )

        voice_infos.sort(key=lambda v: (v.language, v.id))
        self._session = session
        self._vocab = {str(k): int(v) for k, v in vocab.items()}
        self._voices = voices
        self._voice_infos = voice_infos
        self._ood_cache.clear()
        resolved_dtype = "float16" if ".fp16." in model_path.name else "float32"
        return LoadResult(device="cpu", dtype=resolved_dtype, peak_vram_mb=None)

    def voices(self) -> list[VoiceInfo]:
        return list(self._voice_infos)

    def _resolve_voice_matrix(
        self, voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec
    ) -> npt.NDArray[np.float32]:
        if isinstance(voice, PresetVoiceSpec):
            mat = self._voices.get(voice.id)
            if mat is None:
                raise WorkerError(
                    "unsupported_format",
                    f"Unknown Kokoro preset voice: {voice.id!r}",
                    details={"voice_id": voice.id},
                )
            return mat

        if isinstance(voice, BlendVoiceSpec):
            total_weight = sum(part.weight for part in voice.parts)
            if total_weight <= 0.0:
                raise WorkerError(
                    "internal",
                    "Invalid params",
                    details=[{"loc": ["voice", "parts"], "msg": "Total blend weight must be > 0."}],
                    code=INVALID_PARAMS,
                )
            first_mat = self._voices.get(voice.parts[0].id)
            if first_mat is None:
                raise WorkerError(
                    "unsupported_format",
                    f"Unknown Kokoro preset voice in blend: {voice.parts[0].id!r}",
                    details={"voice_id": voice.parts[0].id},
                )
            acc = np.zeros_like(first_mat, dtype=np.float64)
            for part in voice.parts:
                mat = self._voices.get(part.id)
                if mat is None:
                    raise WorkerError(
                        "unsupported_format",
                        f"Unknown Kokoro preset voice in blend: {part.id!r}",
                        details={"voice_id": part.id},
                    )
                acc += float(part.weight) * mat.astype(np.float64)
            return (acc / float(total_weight)).astype(np.float32)

        raise WorkerError(
            "unsupported_format",
            f"Kokoro adapter does not support {voice.kind!r} voices.",
            details={"voice_kind": voice.kind},
        )

    def _split_token_batches(self, phonemes: str) -> list[list[int]]:
        """Encode phonemes and split into `<= 510`-token pieces if needed."""
        token_pairs = [(ch, self._vocab[ch]) for ch in phonemes if ch in self._vocab]
        if not token_pairs:
            return []
        if len(token_pairs) <= _MAX_PHONEME_TOKENS:
            return [[tok for _, tok in token_pairs]]

        batches: list[list[int]] = []
        start = 0
        split_chars = frozenset(".!?;:, ")
        n = len(token_pairs)
        while start < n:
            end = min(start + _MAX_PHONEME_TOKENS, n)
            if end < n:
                cut = -1
                for idx in range(end, start, -1):
                    if token_pairs[idx - 1][0] in split_chars:
                        cut = idx
                        break
                if cut > start:
                    end = cut
            batches.append([tok for _, tok in token_pairs[start:end]])
            start = end
        return batches

    def _run_ort_tokens(
        self,
        tokens: list[int],
        voice_mat: npt.NDArray[np.float32],
        speed: float,
    ) -> npt.NDArray[np.float32]:
        # Mirrored from kokoro-onnx 0.6.1 inference call (MIT, no in-process phonemizer/espeak).
        style = voice_mat[min(len(tokens), len(voice_mat)) - 1]
        inputs = {
            "input_ids": np.array([[0, *tokens, 0]], dtype=np.int64),
            "style": np.asarray(style, dtype=np.float32),
            "speed": np.array([speed], dtype=np.float32),
        }
        outputs = self._session.run(None, inputs)
        return np.asarray(outputs[0], dtype=np.float32).ravel()

    def synthesize(
        self,
        *,
        text: str,
        language: str,
        voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec,
        params: BaseModel,
        seed: int,
    ) -> AudioResult:
        del seed
        if self._session is None:
            raise WorkerError("adapter_unavailable", "Kokoro model is not loaded.")
        assert isinstance(params, KokoroParams)

        norm_lang = language.strip().lower()
        if norm_lang not in self.languages:
            raise WorkerError(
                "unsupported_format",
                f"Unsupported language {language!r} for Kokoro.",
                details={"language": language, "supported": list(self.languages)},
            )

        voice_mat = self._resolve_voice_matrix(voice)
        phonemes = self._phonemize(text, norm_lang)
        token_batches = self._split_token_batches(phonemes)
        if not token_batches:
            raise WorkerError(
                "unsupported_format",
                "Text produced no speakable Kokoro phoneme tokens.",
                details={"language": norm_lang},
            )

        waves = [self._run_ort_tokens(batch, voice_mat, params.speed) for batch in token_batches]
        samples = waves[0] if len(waves) == 1 else np.concatenate(waves).astype(np.float32)
        return AudioResult(samples=samples, sample_rate=_SAMPLE_RATE, peak_vram_mb=None)

    def unload(self) -> None:
        self._session = None
        self._vocab = {}
        self._voices = {}
        self._voice_infos = []
        self._en_g2p.clear()
        self._ood_cache.clear()
