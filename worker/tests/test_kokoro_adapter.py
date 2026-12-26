"""Unit tests for the bundled Kokoro ONNX adapter and subprocess espeak-ng G2P."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from skald_worker.adapters import ADAPTER_VERSIONS, load_adapter
from skald_worker.adapters.kokoro import (
    _NON_EN_ABBREVS,
    KokoroAdapter,
    KokoroParams,
    _apply_e2m_fallback,
    _apply_e2m_non_en,
    _detect_platform,
    _resolve_espeak_ng,
    _split_non_english_punct,
)
from skald_worker.protocol import (
    BlendPart,
    BlendVoiceSpec,
    CloneVoiceSpec,
    PresetVoiceSpec,
    WorkerError,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ALL_LAUNCH_VOICE_IDS = (
    "af_heart",
    "am_michael",
    "bf_emma",
    "bm_george",
    "ef_dora",
    "em_alex",
    "ff_siwis",
    "hf_alpha",
    "hm_omega",
    "if_sara",
    "im_nicola",
    "pf_dora",
    "pm_alex",
    "jf_alpha",
    "jm_kumo",
    "zf_xiaobei",
    "zm_yunjian",
)


def _write_fake_voices(
    path: Path,
    voice_ids: tuple[str, ...] = _ALL_LAUNCH_VOICE_IDS,
    *,
    scale_by_index: bool = False,
) -> Path:
    arrays: dict[str, np.ndarray[Any, np.dtype[np.float32]]] = {}
    for idx, vid in enumerate(voice_ids, start=1):
        val = float(idx) if scale_by_index else 0.1 * float(idx)
        arrays[vid] = np.full((510, 1, 256), val, dtype=np.float32)
    with path.open("wb") as f:
        np.savez(f, **arrays)
    return path


def _make_fake_onnx_files(files_dir: Path, *, include_fp16: bool = True) -> Path:
    files_dir.mkdir(parents=True, exist_ok=True)
    name = "kokoro-v1.0.fp16.onnx" if include_fp16 else "kokoro-v1.0.onnx"
    (files_dir / name).write_bytes(b"fake-onnx")
    _write_fake_voices(files_dir / "voices-v1.0.bin", scale_by_index=True)
    return files_dir


def _install_fake_ort(
    monkeypatch: pytest.MonkeyPatch,
    *,
    recorded_calls: list[dict[str, Any]] | None = None,
    vocab_chars: str = "abcdefghijklmnopqrstuvwxyz ˈˌː.,!?əɪɛæɑɔʌʊɹɾʃʒʤʧθðŋɡAIOWYQ()",
) -> None:
    vocab = {ch: idx + 1 for idx, ch in enumerate(vocab_chars)}

    class _FakeOpts:
        def __init__(self) -> None:
            self.intra_op_num_threads = 0
            self.inter_op_num_threads = 0

    class _FakeMeta:
        custom_metadata_map = {"kokoro_config": json.dumps({"vocab": vocab})}

    class _FakeSession:
        def __init__(self, model_path: str, **_kw: Any) -> None:
            self.model_path = model_path

        def get_modelmeta(self) -> _FakeMeta:
            return _FakeMeta()

        def run(self, _outputs: Any, inputs: dict[str, Any]) -> list[np.ndarray[Any, Any]]:
            if recorded_calls is not None:
                recorded_calls.append(
                    {
                        "input_ids": np.array(inputs["input_ids"], copy=True),
                        "style": np.array(inputs["style"], copy=True),
                        "speed": np.array(inputs["speed"], copy=True),
                    }
                )
            n_tokens = int(inputs["input_ids"].shape[1]) - 2
            wave = np.full(max(240, n_tokens * 60), 0.15, dtype=np.float32)
            return [wave]

    fake_ort = SimpleNamespace(SessionOptions=_FakeOpts, InferenceSession=_FakeSession)
    monkeypatch.setitem(sys.modules, "onnxruntime", fake_ort)


def _setup_fake_espeak(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    plat = _detect_platform() or "linux64"
    bin_name = "espeak-ng.exe" if plat == "win64" else "espeak-ng"
    base = tmp_path / "espeak-root"
    exe = base / bin_name
    data = base / "espeak-ng-data"
    data.mkdir(parents=True)
    exe.write_bytes(b"stub")
    (data / "phontab").write_bytes(b"stub")
    monkeypatch.setenv("SKALD_ESPEAK_NG", str(exe))
    monkeypatch.setenv("SKALD_ESPEAK_DATA_PATH", str(data))
    return exe, data


def test_lazy_imports_and_adapter_registry() -> None:
    assert ADAPTER_VERSIONS.get("kokoro") == "0.1.0"
    assert "fake" not in ADAPTER_VERSIONS

    code = (
        "import sys; "
        "import skald_worker.adapters; "
        "import skald_worker.adapters.kokoro; "
        "skald_worker.adapters.load_adapter('fake'); "
        "assert 'onnxruntime' not in sys.modules; "
        "assert 'misaki' not in sys.modules; "
        "assert 'spacy' not in sys.modules; "
        "assert 'num2words' not in sys.modules; "
        "assert 'misaki.espeak' not in sys.modules; "
        "print('ok')"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "ok"


def test_missing_spacy_model_never_calls_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import spacy  # type: ignore[import-untyped]
    import spacy.cli  # type: ignore[import-untyped]

    _setup_fake_espeak(tmp_path, monkeypatch)
    monkeypatch.setattr(spacy.util, "is_package", lambda name: False)

    def fail_download(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("spacy.cli.download must never be called at runtime!")

    monkeypatch.setattr(spacy.cli, "download", fail_download)

    adapter = KokoroAdapter()
    with pytest.raises(WorkerError) as exc_info:
        adapter.check_dependencies()
    assert exc_info.value.kind == "adapter_unavailable"
    assert "en_core_web_sm" in exc_info.value.message


def test_forbidden_packages_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup_fake_espeak(tmp_path, monkeypatch)
    adapter = KokoroAdapter()

    class _FakeDist:
        def __init__(self, name: str) -> None:
            self.metadata = {"Name": name}

    for pkg in ("kokoro-onnx", "phonemizer", "phonemizer-fork", "espeakng-loader"):
        monkeypatch.setattr(
            importlib.metadata,
            "distributions",
            lambda _pkg=pkg: [_FakeDist(_pkg)],
        )
        monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
        with pytest.raises(WorkerError) as exc_info:
            adapter.check_dependencies()
        assert exc_info.value.kind == "adapter_unavailable"
        assert pkg in exc_info.value.message

    # R1-4: corrupt non-UTF-8 or unreadable dist-info METADATA is skipped cleanly.
    site_dir = tmp_path / "site_pkgs"
    bad_dist_info = site_dir / "corrupt_pkg-0.1.dist-info"
    bad_dist_info.mkdir(parents=True)
    (bad_dist_info / "METADATA").write_bytes(b"Name: bad\xff\xfe\x80\x81\n")
    monkeypatch.undo()
    _setup_fake_espeak(tmp_path / "r14", monkeypatch)
    monkeypatch.syspath_prepend(str(site_dir))
    adapter.check_dependencies()

    class _BrokenDist:
        @property
        def metadata(self) -> Any:
            raise OSError("unreadable METADATA")

    monkeypatch.setattr(importlib.metadata, "distributions", lambda: [_BrokenDist()])
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
    adapter.check_dependencies()


def test_load_enforces_allow_pickle_false_and_filters_cjk_voices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_fake_espeak(tmp_path, monkeypatch)
    _install_fake_ort(monkeypatch)
    files_dir = _make_fake_onnx_files(tmp_path / "model_files")

    seen_allow_pickle: list[Any] = []
    real_np_load = np.load

    def spy_load(file: Any, *args: Any, **kwargs: Any) -> Any:
        seen_allow_pickle.append(kwargs.get("allow_pickle"))
        return real_np_load(file, *args, **kwargs)

    monkeypatch.setattr(np, "load", spy_load)

    adapter = load_adapter("kokoro")
    assert isinstance(adapter, KokoroAdapter)
    load_res = adapter.load("v1.0", files_dir, "cpu", "auto", threads=2)
    assert load_res.device == "cpu"
    assert load_res.dtype == "float16"
    assert seen_allow_pickle == [False]

    voices = adapter.voices()
    voice_ids = {v.id for v in voices}
    assert "af_heart" in voice_ids
    assert "hf_alpha" in voice_ids
    assert not any(vid.startswith(("jf_", "jm_", "zf_", "zm_")) for vid in voice_ids)
    assert len(voices) == 13
    by_id = {v.id: v for v in voices}
    assert by_id["af_heart"].language == "en-us"
    assert by_id["af_heart"].gender == "female"
    assert by_id["af_heart"].name == "Heart"
    assert by_id["ff_siwis"].language == "fr"
    assert "misaki.espeak" not in sys.modules

    # An un-picklable object archive cannot sneak past allow_pickle=False.
    evil_npz = tmp_path / "evil" / "voices-v1.0.bin"
    evil_npz.parent.mkdir(parents=True)
    (evil_npz.parent / "kokoro-v1.0.fp16.onnx").write_bytes(b"fake")
    with evil_npz.open("wb") as f:
        np.savez(f, af_heart=np.array([{"bad": 1}], dtype=object))
    with pytest.raises(ValueError, match="Object arrays cannot be loaded"):
        adapter.load("v1.0", evil_npz.parent, "cpu", "auto", threads=None)


def test_batched_espeak_invocation_cache_windows_flags_and_spaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    space_dir = tmp_path / "Program Files" / "Skald Data"
    exe = space_dir / "espeak-ng"
    data = space_dir / "espeak-ng-data"
    data.mkdir(parents=True)
    exe.write_bytes(b"stub")
    (data / "phontab").write_bytes(b"stub")
    monkeypatch.setenv("SKALD_ESPEAK_NG", str(exe))
    monkeypatch.setenv("SKALD_ESPEAK_DATA_PATH", str(data))

    resolved_exe, resolved_data = _resolve_espeak_ng()
    assert resolved_exe == exe
    assert resolved_data == data

    _install_fake_ort(monkeypatch)
    files_dir = _make_fake_onnx_files(tmp_path / "model_files")
    adapter = KokoroAdapter()
    adapter.load("v1.0", files_dir, "cpu", "auto", threads=None)

    spawns: list[dict[str, Any]] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        spawns.append({"cmd": cmd, "kwargs": kwargs})
        payload = str(kwargs["input"])
        # Return one simple phoneme line for every item between sentinel clauses.
        count = payload.count("[[p]] [[k]] [[t]] [[m]] [[n]] [[s]].") - 1
        lines = ["p k t m n s"]
        for _ in range(count):
            lines.append("tˈɛst")
            lines.append("p k t m n s")
        return subprocess.CompletedProcess(cmd, 0, stdout="\n".join(lines) + "\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    # First chunk with multiple OOD names -> at most ONE espeak-ng spawn.
    adapter.synthesize(
        text="Mr. Utterson met Fezziwig and Cratchit at Lanyon's house.",
        language="en-us",
        voice=PresetVoiceSpec(id="af_heart"),
        params=KokoroParams(),
        seed=1,
    )
    assert len(spawns) == 1
    call = spawns[0]
    assert f"--path={space_dir}" in call["cmd"]
    assert call["kwargs"]["stdout"] == subprocess.PIPE
    assert call["kwargs"]["stderr"] == subprocess.PIPE
    assert call["kwargs"]["env"]["ESPEAK_DATA_PATH"] == str(data)

    # Second chunk reusing the exact same OOD names -> ZERO spawns (cache hit).
    adapter.synthesize(
        text="Fezziwig met Utterson and Cratchit.",
        language="en-us",
        voice=PresetVoiceSpec(id="af_heart"),
        params=KokoroParams(),
        seed=2,
    )
    assert len(spawns) == 1

    # Multi-clause French text -> ONE spawn with `-v fr-fr` and Windows CREATE_NO_WINDOW check.
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    adapter.synthesize(
        text="Bonjour ! Comment allez-vous, monsieur ?",
        language="fr",
        voice=PresetVoiceSpec(id="ff_siwis"),
        params=KokoroParams(),
        seed=3,
    )
    assert len(spawns) == 2
    fr_cmd = spawns[1]["cmd"]
    assert fr_cmd[fr_cmd.index("-v") + 1] == "fr-fr"
    assert spawns[1]["kwargs"]["creationflags"] == 0x08000000
    assert "misaki.espeak" not in sys.modules


def test_blend_speed_token_splitting_and_rejections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_fake_espeak(tmp_path, monkeypatch)
    calls: list[dict[str, Any]] = []
    _install_fake_ort(monkeypatch, recorded_calls=calls)
    files_dir = _make_fake_onnx_files(tmp_path / "model_files")

    adapter = KokoroAdapter()
    adapter.load("v1.0", files_dir, "cpu", "auto", threads=None)

    # af_heart is index 1 (value 1.0), am_michael is index 2 (value 2.0) -> 0.75*1 + 0.25*2 = 1.25.
    res = adapter.synthesize(
        text="Hello world.",
        language="en-us",
        voice=BlendVoiceSpec(
            parts=[BlendPart(id="af_heart", weight=3.0), BlendPart(id="am_michael", weight=1.0)]
        ),
        params=KokoroParams(speed=1.35),
        seed=1,
    )
    assert res.sample_rate == 24000
    assert res.samples.dtype == np.float32
    assert len(calls) == 1
    assert np.allclose(calls[0]["style"], 1.25)
    assert np.allclose(calls[0]["speed"], 1.35)
    assert calls[0]["input_ids"][0, 0] == 0
    assert calls[0]["input_ids"][0, -1] == 0

    # Long phoneme output (> 510 tokens) splits safely and concatenates waveform pieces.
    monkeypatch.setattr(adapter, "_phonemize", lambda _t, _l: " ".join(["hello"] * 120))
    calls.clear()
    long_res = adapter.synthesize(
        text="long split test",
        language="en-us",
        voice=PresetVoiceSpec(id="af_heart"),
        params=KokoroParams(),
        seed=1,
    )
    assert len(calls) >= 2
    assert all(c["input_ids"].shape[1] <= 512 for c in calls)
    assert long_res.samples.size >= 240 * len(calls)

    # Rejections: ja/zh, unknown voice, clone voice.
    for bad_lang in ("ja", "zh", "de"):
        with pytest.raises(WorkerError) as exc_lang:
            adapter.synthesize(
                text="Hi.",
                language=bad_lang,
                voice=PresetVoiceSpec(id="af_heart"),
                params=KokoroParams(),
                seed=1,
            )
        assert exc_lang.value.kind == "unsupported_format"

    with pytest.raises(WorkerError) as exc_voice:
        adapter.synthesize(
            text="Hi.",
            language="en-us",
            voice=PresetVoiceSpec(id="jf_alpha"),
            params=KokoroParams(),
            seed=1,
        )
    assert exc_voice.value.kind == "unsupported_format"

    with pytest.raises(WorkerError) as exc_clone:
        adapter.synthesize(
            text="Hi.",
            language="en-us",
            voice=CloneVoiceSpec(reference_wav="ref.wav"),
            params=KokoroParams(),
            seed=1,
        )
    assert exc_clone.value.kind == "unsupported_format"


def test_real_vendored_espeak_g2p_seven_languages_and_spaces_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plat = _detect_platform()
    if plat is None:
        pytest.skip("Unsupported platform")
    bin_name = "espeak-ng.exe" if plat == "win64" else "espeak-ng"
    vendored_dir = _REPO_ROOT / "vendor" / "espeak-ng" / plat
    if not (vendored_dir / bin_name).is_file():
        pytest.skip(f"Vendored espeak-ng not present at {vendored_dir}")

    # Copy vendored espeak-ng into a path containing spaces to exercise quoted/argv path handling.
    spaced_dir = tmp_path / "espeak dir with spaces"
    shutil.copytree(vendored_dir, spaced_dir)
    monkeypatch.setenv("SKALD_ESPEAK_NG", str(spaced_dir / bin_name))
    monkeypatch.setenv("SKALD_ESPEAK_DATA_PATH", str(spaced_dir / "espeak-ng-data"))

    adapter = KokoroAdapter()
    adapter.check_dependencies()

    samples = {
        "en-us": "Mr. Utterson met Fezziwig with [[p]] [[k]] [[t]] [[m]] [[n]] [[s]].",
        "en-gb": "Inspector Lanyon walked past Hyde.",
        "es": "No cuentes los días, haz que los días cuenten.",
        "fr": "On ne voit bien qu’avec le cœur.",
        "hi": "सपने वो नहीं जो हम सोते समय देखते हैं, नमस्ते!",
        "it": "Non sognare la tua vita, vivi il tuo sogno.",
        "pt-br": "Não sonhe sua vida, viva seu sonho.",
    }
    for lang, text in samples.items():
        phonemes = adapter._phonemize(text, lang)
        assert phonemes.strip(), f"Empty phonemes for {lang}"
        assert "❓" not in phonemes
        assert "^" not in phonemes

    assert "libespeak-ng" not in os.environ.get("LD_PRELOAD", "")
    assert "misaki.espeak" not in sys.modules
    if Path("/proc/self/maps").is_file():
        maps_text = Path("/proc/self/maps").read_text(encoding="utf-8", errors="ignore")
        assert "libespeak-ng" not in maps_text.lower()

    # Sanity-check pure E2M conversions do not leave tie bars.
    assert "^" not in _apply_e2m_fallback("hˈa^ɪd", british=False)
    assert "^" not in _apply_e2m_non_en("(es)a^ɪ-b")


def test_espeak_batch_replaces_nul_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _setup_fake_espeak(tmp_path, monkeypatch)
    adapter = KokoroAdapter()
    adapter.check_dependencies()

    captured_inputs: list[str] = []

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        payload = str(kwargs["input"])
        captured_inputs.append(payload)
        assert "\x00" not in payload
        lines = ["p k t m n s", "həloʊ wɜːld", "p k t m n s", "sɛkənd", "p k t m n s"]
        return subprocess.CompletedProcess(cmd, 0, stdout="\n".join(lines) + "\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    groups = adapter._run_espeak_batch(["hello\x00world", "second"], "en-us")
    assert len(groups) == 2
    assert len(captured_inputs) == 1
    assert "hello world" in captured_inputs[0]

    # Exercise real vendored espeak-ng binary when available (used to fail alignment on NUL).
    monkeypatch.undo()
    plat = _detect_platform()
    if plat is None:
        return
    bin_name = "espeak-ng.exe" if plat == "win64" else "espeak-ng"
    vendored_dir = _REPO_ROOT / "vendor" / "espeak-ng" / plat
    if not (vendored_dir / bin_name).is_file():
        return
    monkeypatch.setenv("SKALD_ESPEAK_NG", str(vendored_dir / bin_name))
    monkeypatch.setenv("SKALD_ESPEAK_DATA_PATH", str(vendored_dir / "espeak-ng-data"))
    real_adapter = KokoroAdapter()
    real_adapter.check_dependencies()
    real_groups = real_adapter._run_espeak_batch(["hello\x00world", "second"], "en-us")
    assert len(real_groups) == 2
    assert all(g.strip() for g in real_groups)
    fr_phonemes = real_adapter._phonemize("bonjour\x00monde, salut !", "fr")
    assert fr_phonemes.strip()


def test_number_heavy_350_char_chunk_splits_every_ort_call_under_510_tokens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_fake_espeak(tmp_path, monkeypatch)
    real_vocab_chars = (
        ' !"(),.:;?AIOQSTWYabcdefhijklmnopqrstuvwxyz'
        "æçðøŋœɐɑɒɔɕɖəɚɛɜɟɡɣɤɥɨɪɯɰɲɳɴɸɹɻɽɾʁʂʃʈʊʋʌʎʒʔʝʣʤʥʦʧʨ"
        "ʰʲˈˌː̃βθχᵊᵝᵻ—“”…→↓↗↘ꭧ"
    )
    calls: list[dict[str, Any]] = []
    _install_fake_ort(monkeypatch, recorded_calls=calls, vocab_chars=real_vocab_chars)
    files_dir = _make_fake_onnx_files(tmp_path / "model_files")

    adapter = KokoroAdapter()
    adapter.load("v1.0", files_dir, "cpu", "auto", threads=None)

    text = (
        "At 8 o'clock on April 17, 1924, the 1,478-ton vessel cleared pier 39 carrying "
        "2,369 crates valued at 84,752 dollars, 1,935 barrels of oil, and 46,829 pounds "
        "of copper wire for 185,432 miles of line across 37 districts between 1924 and "
        "1929, leaving 14,682 pounds in reserve at warehouse 28 on 54th Street near North "
        "Dock, Berth 12."
    )
    assert 330 <= len(text) <= 350

    res = adapter.synthesize(
        text=text,
        language="en-us",
        voice=PresetVoiceSpec(id="af_heart"),
        params=KokoroParams(),
        seed=1,
    )
    assert res.sample_rate == 24000
    assert len(calls) >= 2
    token_counts = [int(c["input_ids"].shape[1]) - 2 for c in calls]
    assert sum(token_counts) > 510
    assert all(1 <= count <= 510 for count in token_counts)
    assert all(int(c["input_ids"].shape[1]) <= 512 for c in calls)


def test_non_english_punct_splitting_numbers_and_abbreviations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup_fake_espeak(tmp_path, monkeypatch)
    adapter = KokoroAdapter()
    adapter.check_dependencies()

    cases: list[tuple[str, str, list[str], str]] = [
        # Positive passage/example cases and numeric separators.
        (
            "pt-br",
            "pela lei no 1.425, de 30 de Setembro",
            ["pela lei no 1.425", "de 30 de Setembro"],
            "",
        ),
        ("fr", "dit M. de Salvieux", ["dit M. de Salvieux"], ""),
        ("fr", "3,5 et 1.000.000 et 12,345", ["3,5 et 1.000.000 et 12,345"], ""),
        ("pt-br", "Sr. Silva chegou ao fim.", ["Sr. Silva chegou ao fim"], "."),
        ("es", "Sra. Gómez y Sto. Tomás.", ["Sra. Gómez y Sto. Tomás"], "."),
        (
            "es",
            "—¡El Banco a 175...! —exclamó D. Baldomero",
            ["El Banco a 175", "exclamó D. Baldomero"],
            "",
        ),
        (
            "it",
            "— Dio conservi a lungo V. M. — sclamò",
            ["Dio conservi a lungo V. M", "sclamò"],
            "",
        ),
        ("it", "Prof. Rossi arrivò.", ["Prof. Rossi arrivò"], "."),
        ("es", "Dª. María llegó.", ["Dª. María llegó"], "."),
        # Exact R1-1 negative sentence-final word cases that must split at every ".".
        ("pt-br", "o plano B. Depois partimos", ["o plano B", "Depois partimos"], ""),
        ("pt-br", "Luís XIV. O rei", ["Luís XIV", "O rei"], ""),
        ("pt-br", "Dom Pedro I. Depois", ["Dom Pedro I", "Depois"], ""),
        ("pt-br", "Vi Ana. Eles", ["Vi Ana", "Eles"], ""),
        ("pt-br", "Ele e Ana. Ela", ["Ele e Ana", "Ela"], ""),
        ("pt-br", "Eu vi o Sol. Ele", ["Eu vi o Sol", "Ele"], ""),
        ("pt-br", "Vá. Sim. Ok", ["Vá", "Sim", "Ok"], ""),
        ("pt-br", "Ele disse a Ed. Sim", ["Ele disse a Ed", "Sim"], ""),
        ("fr", "Oui. Non. Bon", ["Oui", "Non", "Bon"], ""),
        ("es", "Sí. Vamos", ["Sí", "Vamos"], ""),
        ("it", "Sì. Andiamo", ["Sì", "Andiamo"], ""),
        # Case sensitivity, language scoping, boundary, sentence-final, and ellipsis checks.
        ("fr", "m. de Salvieux", ["m", "de Salvieux"], ""),
        ("pt-br", "M. de Salvieux", ["M", "de Salvieux"], ""),
        ("fr", "2Dr. next", ["2Dr", "next"], ""),
        ("pt-br", "fim.", ["fim"], "."),
        ("fr", "M... B", ["M", "B"], ""),
    ]
    # Every closed-list entry joins in its own language when followed by whitespace and a word.
    for lang, abbrevs in _NON_EN_ABBREVS.items():
        for abbr in sorted(abbrevs):
            cases.append((lang, f"{abbr}. Word", [f"{abbr}. Word"], ""))

    for lang, text, expected_spans, expected_suffix in cases:
        captured: list[tuple[list[str], str]] = []

        def fake_batch(
            items: list[str],
            espeak_lang: str,
            _cap: list[tuple[list[str], str]] = captured,
        ) -> list[str]:
            _cap.append((list(items), espeak_lang))
            return [f"ph{idx}" for idx in range(len(items))]

        monkeypatch.setattr(adapter, "_run_espeak_batch", fake_batch)
        out = adapter._phonemize_non_english(text, lang)
        assert len(captured) == 1
        assert captured[0][0] == expected_spans, f"{lang}: {text!r} -> {captured[0][0]!r}"
        assert captured[0][1] == ("fr-fr" if lang == "fr" else lang)
        if expected_suffix:
            assert out.endswith(expected_suffix), f"{text!r} -> {out!r}"

    # Ensure raw splitter preserves alternating span/punct structure.
    parts = _split_non_english_punct("pela lei no 1.425, de 30 de Setembro", "pt-br")
    assert parts == ["pela lei no 1.425", ",", " de 30 de Setembro"]

    # Exercise real vendored espeak-ng binary when present (verify 1:1 alignment & pt-br number).
    monkeypatch.undo()
    plat = _detect_platform()
    if plat is None:
        return
    bin_name = "espeak-ng.exe" if plat == "win64" else "espeak-ng"
    vendored_dir = _REPO_ROOT / "vendor" / "espeak-ng" / plat
    if not (vendored_dir / bin_name).is_file():
        return
    monkeypatch.setenv("SKALD_ESPEAK_NG", str(vendored_dir / bin_name))
    monkeypatch.setenv("SKALD_ESPEAK_DATA_PATH", str(vendored_dir / "espeak-ng-data"))
    real_adapter = KokoroAdapter()
    real_adapter.check_dependencies()

    real_cases = [
        ("pt-br", "pela lei no 1.425, de 30 de Setembro"),
        ("fr", "dit M. de Salvieux"),
        ("fr", "3,5"),
        ("pt-br", "Sr. Silva chegou ao fim."),
        ("it", "Prof. Rossi arrivò."),
        ("it", "— Dio conservi a lungo V. M. — sclamò"),
        ("pt-br", "o plano B. Depois partimos"),
    ]
    for lang, text in real_cases:
        phonemes = real_adapter._phonemize(text, lang)
        assert phonemes.strip(), f"Empty phonemes for {lang}: {text!r}"
        assert "^" not in phonemes
        if text == "pela lei no 1.425, de 30 de Setembro":
            assert "mˈi" in phonemes, f"Expected 'mil' in pt-br 1.425 phonemes, got {phonemes!r}"
            assert "ˈũŋ." not in phonemes
