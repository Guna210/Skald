"""Unit tests for the Chatterbox adapter (no GPU or torch pack required)."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
import soundfile as sf
from pydantic import ValidationError

from skald_worker.adapters.chatterbox import (
    _ASSETS_DIR,
    _PROVENANCE_FILE,
    ChatterboxAdapter,
    ChatterboxParams,
    _map_language_id,
)
from skald_worker.protocol import (
    INVALID_PARAMS,
    BlendPart,
    BlendVoiceSpec,
    CloneVoiceSpec,
    PresetVoiceSpec,
    WorkerError,
    WorkerRpcServer,
)


def _write_sine_wav(path: Path, *, sample_rate: int = 24000, duration_s: float = 6.0) -> None:
    n = int(round(sample_rate * duration_s))
    t = np.arange(n, dtype=np.float32) / float(sample_rate)
    wave = (0.2 * np.sin(2.0 * np.pi * 220.0 * t)).astype(np.float32)
    sf.write(str(path), wave, sample_rate, subtype="PCM_16")


def test_language_mapping_and_ja_rejection() -> None:
    assert _map_language_id("en-us", "multilingual-v3") == "en"
    assert _map_language_id("en-gb", "multilingual-v3") == "en"
    assert _map_language_id("pt-br", "multilingual-v3") == "pt"
    assert _map_language_id("pt", "multilingual-v3") == "pt"
    assert _map_language_id("EN_US", "turbo") == "en"
    assert _map_language_id("en-gb", "nano") == "en"

    with pytest.raises(WorkerError) as exc_ja:
        _map_language_id("ja", "multilingual-v3")
    assert exc_ja.value.code == INVALID_PARAMS
    assert exc_ja.value.kind == "internal"
    assert "pykakasi" in exc_ja.value.message.lower()

    for zh_tag in ("zh", "zh-cn"):
        with pytest.raises(WorkerError) as exc_zh:
            _map_language_id(zh_tag, "multilingual-v3")
        assert exc_zh.value.code == INVALID_PARAMS
        assert exc_zh.value.kind == "internal"
        assert "spacy_pkuseg" in exc_zh.value.message.lower()

    with pytest.raises(WorkerError) as exc_non_en:
        _map_language_id("fr", "turbo")
    assert exc_non_en.value.code == INVALID_PARAMS
    assert exc_non_en.value.kind == "internal"

    with pytest.raises(WorkerError) as exc_nano:
        _map_language_id("es", "nano")
    assert exc_nano.value.code == INVALID_PARAMS
    assert exc_nano.value.kind == "internal"

    with pytest.raises(WorkerError) as exc_unknown:
        _map_language_id("xx", "multilingual-v3")
    assert exc_unknown.value.code == INVALID_PARAMS
    assert exc_unknown.value.kind == "internal"


def test_params_validation() -> None:
    p = ChatterboxParams()
    assert p.exaggeration == 0.5
    assert p.cfg_weight == 0.5

    p2 = ChatterboxParams(exaggeration=2.0, cfg_weight=0.0)
    assert p2.exaggeration == 2.0
    assert p2.cfg_weight == 0.0

    with pytest.raises(ValidationError):
        ChatterboxParams(exaggeration=-0.1)
    with pytest.raises(ValidationError):
        ChatterboxParams(exaggeration=2.1)
    with pytest.raises(ValidationError):
        ChatterboxParams(cfg_weight=1.1)
    with pytest.raises(ValidationError):
        ChatterboxParams(unknown=1.0)  # type: ignore[call-arg]


def test_starter_voices_provenance_and_audio_integrity() -> None:
    assert _PROVENANCE_FILE.is_file()
    data = json.loads(_PROVENANCE_FILE.read_text(encoding="utf-8"))
    voices = data["voices"]
    assert len(voices) == 8
    total = 0
    for entry in voices:
        wav_path = _ASSETS_DIR / entry["file"]
        assert wav_path.is_file(), wav_path
        raw = wav_path.read_bytes()
        assert len(raw) == entry["size_bytes"]
        assert hashlib.sha256(raw).hexdigest() == entry["sha256"]
        total += len(raw)

        samples, sr = sf.read(str(wav_path), dtype="float32")
        assert sr == 24000
        assert samples.ndim == 1
        duration_s = float(samples.shape[0]) / float(sr)
        assert duration_s > 5.5
        assert np.all(np.isfinite(samples))
        assert float(np.max(np.abs(samples))) > 0.05
    assert total == data["total_bytes"]


def test_lazy_import_isolation() -> None:
    code = (
        "import sys; "
        "import skald_worker.adapters; "
        "import skald_worker.adapters.chatterbox; "
        "assert 'torch' not in sys.modules, 'torch imported eagerly'; "
        "assert not any(m.startswith('skald_worker._vendor.chatterbox') for m in sys.modules), "
        "'vendored chatterbox imported eagerly'"
    )
    proc = subprocess.run(  # noqa: UP022
        [sys.executable, "-c", code],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


def test_check_dependencies_rejects_pykakasi() -> None:
    adapter = ChatterboxAdapter()
    fake_dist = MagicMock()
    fake_dist.metadata = {"Name": "pykakasi"}
    with (
        patch("importlib.metadata.distributions", return_value=[fake_dist]),
        pytest.raises(WorkerError) as exc_info,
    ):
        adapter.check_dependencies()
    assert exc_info.value.kind == "adapter_unavailable"
    assert "pykakasi" in exc_info.value.message.lower()


def test_mocked_lifecycle_q4_warning_and_oom(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    class _FakeCuda:
        @staticmethod
        def is_available() -> bool:
            return False

        @staticmethod
        def manual_seed_all(_seed: int) -> None:
            pass

        @staticmethod
        def reset_peak_memory_stats(_device: str | None = None) -> None:
            pass

        @staticmethod
        def max_memory_allocated(_device: str | None = None) -> int:
            return 0

        @staticmethod
        def empty_cache() -> None:
            pass

    class _FakeTorch:
        __version__ = "2.6.0+cpu"
        cuda = _FakeCuda()

        @staticmethod
        def set_num_threads(_n: int) -> None:
            pass

        @staticmethod
        def manual_seed(_seed: int) -> None:
            pass

    calls: list[dict[str, Any]] = []

    class _FakeModel:
        sr = 24000

        def generate(self, text: str, **kwargs: Any) -> np.ndarray[Any, np.dtype[np.float32]]:
            calls.append({"text": text, **kwargs})
            return np.full(2400, 0.05, dtype=np.float32)

    adapter = ChatterboxAdapter()
    adapter._model = _FakeModel()
    adapter._torch = _FakeTorch()
    adapter._checkpoint_id = "turbo"
    adapter._device = "cpu"
    ref_wav = tmp_path / "starter.wav"
    _write_sine_wav(ref_wav, duration_s=6.0)
    adapter._voice_paths = {"cb_en_us_female": ref_wav}

    # Default params on Turbo -> pass 0.0 silently, no warning logged.
    with caplog.at_level(logging.WARNING, logger="skald_worker.adapters.chatterbox"):
        res1 = adapter.synthesize(
            text="Hello world.",
            language="en-us",
            voice=PresetVoiceSpec(id="cb_en_us_female"),
            params=ChatterboxParams(),
            seed=42,
        )
    assert res1.sample_rate == 24000
    assert calls[-1]["exaggeration"] == 0.0
    assert calls[-1]["cfg_weight"] == 0.0
    assert calls[-1]["audio_prompt_path"] == str(ref_wav)
    assert not caplog.records

    # Non-default params on Turbo -> warning logged, still passes 0.0; cache hit skips prompt path.
    with caplog.at_level(logging.WARNING, logger="skald_worker.adapters.chatterbox"):
        adapter.synthesize(
            text="Second line.",
            language="en-us",
            voice=PresetVoiceSpec(id="cb_en_us_female"),
            params=ChatterboxParams(exaggeration=1.2, cfg_weight=0.5),
            seed=43,
        )
    assert calls[-1]["exaggeration"] == 0.0
    assert calls[-1]["cfg_weight"] == 0.0
    assert calls[-1]["audio_prompt_path"] is None
    assert any("ignores non-default" in rec.message for rec in caplog.records)

    # Short clone ref rejected cleanly before hitting upstream assert.
    short_wav = tmp_path / "short.wav"
    _write_sine_wav(short_wav, duration_s=2.0)
    with pytest.raises(WorkerError) as exc_short:
        adapter.synthesize(
            text="Hi",
            language="en-us",
            voice=CloneVoiceSpec(reference_wav=str(short_wav)),
            params=ChatterboxParams(),
            seed=1,
        )
    assert exc_short.value.kind == "unsupported_format"

    # Blend voice rejected.
    with pytest.raises(WorkerError) as exc_blend:
        adapter.synthesize(
            text="Hi",
            language="en-us",
            voice=BlendVoiceSpec(parts=[BlendPart(id="cb_en_us_female", weight=1.0)]),
            params=ChatterboxParams(),
            seed=1,
        )
    assert exc_blend.value.kind == "unsupported_format"

    # Multilingual V3 forwards exaggeration/cfg_weight and language_id.
    adapter._checkpoint_id = "multilingual-v3"
    adapter._cond_cache_key = None
    adapter.synthesize(
        text="Hola mundo.",
        language="es",
        voice=PresetVoiceSpec(id="cb_en_us_female"),
        params=ChatterboxParams(exaggeration=0.8, cfg_weight=0.3),
        seed=7,
    )
    assert calls[-1]["language_id"] == "es"
    assert calls[-1]["exaggeration"] == 0.8
    assert calls[-1]["cfg_weight"] == 0.3

    adapter.unload()


def test_worker_server_maps_cuda_oom_error(tmp_path: Path) -> None:
    class OutOfMemoryError(RuntimeError):
        pass

    OutOfMemoryError.__module__ = "torch.cuda"

    class _OomModel:
        sr = 24000

        def generate(self, text: str, **kwargs: Any) -> Any:
            del text, kwargs
            raise OutOfMemoryError("CUDA out of memory")

    class _FakeCuda:
        @staticmethod
        def is_available() -> bool:
            return False

        @staticmethod
        def manual_seed_all(_seed: int) -> None:
            pass

        @staticmethod
        def reset_peak_memory_stats(_device: str | None = None) -> None:
            pass

        @staticmethod
        def max_memory_allocated(_device: str | None = None) -> int:
            return 0

        @staticmethod
        def empty_cache() -> None:
            pass

    class _FakeTorch:
        __version__ = "2.6.0+cpu"
        cuda = _FakeCuda()

        @staticmethod
        def manual_seed(_seed: int) -> None:
            pass

    ref_wav = tmp_path / "starter.wav"
    _write_sine_wav(ref_wav, duration_s=6.0)
    adapter = ChatterboxAdapter()
    adapter._model = _OomModel()
    adapter._torch = _FakeTorch()
    adapter._checkpoint_id = "turbo"
    adapter._device = "cpu"
    adapter._voice_paths = {"cb_en_us_female": ref_wav}

    req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "worker.synthesize",
        "params": {
            "text": "Boom",
            "language": "en-us",
            "voice": {"kind": "preset", "id": "cb_en_us_female"},
            "params": {},
            "seed": 1,
            "out_path": str(tmp_path / "oom.wav"),
        },
    }
    in_stream = io.BytesIO((json.dumps(req) + "\n").encode("utf-8"))
    out_stream = io.BytesIO()
    server = WorkerRpcServer(adapter, in_stream, out_stream)
    server._loaded = True
    server.serve()
    payload = json.loads(out_stream.getvalue().decode("utf-8").strip())
    assert payload["error"]["data"]["kind"] == "out_of_memory"


def test_cuda_device_options_and_load_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import types

    events: list[tuple[str, Any]] = []
    initialized_devices: set[str] = set()

    class _FakeCuda:
        @staticmethod
        def is_available() -> bool:
            return True

        @staticmethod
        def device_count() -> int:
            return 1

        @staticmethod
        def set_device(device: str) -> None:
            events.append(("set_device", device))

        @staticmethod
        def init() -> None:
            events.append(("init", None))

        @staticmethod
        def reset_peak_memory_stats(device: str | None = None) -> None:
            if device not in initialized_devices:
                raise RuntimeError("Invalid device argument")
            events.append(("reset_peak_memory_stats", device))

        @staticmethod
        def max_memory_allocated(device: str | None = None) -> int:
            events.append(("max_memory_allocated", device))
            return 512 * 1024 * 1024 if device == "cuda:0" else 0

        @staticmethod
        def manual_seed_all(seed: int) -> None:
            events.append(("manual_seed_all", seed))

        @staticmethod
        def empty_cache() -> None:
            events.append(("empty_cache", None))

    def _fake_empty(size: int, *, device: str | None = None) -> None:
        del size
        if device is not None:
            initialized_devices.add(device)
        events.append(("empty", device))

    fake_torch = types.SimpleNamespace(
        __version__="2.6.0+cu126",
        cuda=_FakeCuda(),
        empty=_fake_empty,
        set_num_threads=lambda _n: None,
        manual_seed=lambda seed: events.append(("manual_seed", seed)),
    )

    class _FakeTurboModel:
        sr = 24000

        def generate(self, text: str, **kwargs: Any) -> np.ndarray[Any, np.dtype[np.float32]]:
            del text, kwargs
            return np.full(2400, 0.05, dtype=np.float32)

    class _FakeChatterboxTurboTTS:
        @classmethod
        def from_local(cls, files_dir: Path, *, device: str, nano: bool) -> _FakeTurboModel:
            events.append(("from_local", (files_dir, device, nano)))
            return _FakeTurboModel()

    fake_turbo_mod = types.SimpleNamespace(ChatterboxTurboTTS=_FakeChatterboxTurboTTS)
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "skald_worker._vendor.chatterbox.tts_turbo", fake_turbo_mod)

    adapter = ChatterboxAdapter()
    monkeypatch.setattr(adapter, "check_dependencies", lambda: None)

    assert adapter.device_options() == ["cpu", "cuda:0"]

    with pytest.raises(WorkerError) as exc_unindexed:
        adapter.load("turbo", tmp_path, "cuda", "auto", None)
    assert exc_unindexed.value.kind == "adapter_unavailable"

    # WorkerRpcServer also rejects un-indexed "cuda".
    req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "worker.load",
        "params": {
            "checkpoint_id": "turbo",
            "files_dir": str(tmp_path),
            "device": "cuda",
        },
    }
    in_stream = io.BytesIO((json.dumps(req) + "\n").encode("utf-8"))
    out_stream = io.BytesIO()
    WorkerRpcServer(adapter, in_stream, out_stream).serve()
    rpc_err = json.loads(out_stream.getvalue().decode("utf-8").strip())
    assert rpc_err["error"]["data"]["kind"] == "adapter_unavailable"
    assert rpc_err["error"]["data"]["details"]["device_options"] == ["cpu", "cuda:0"]

    # Indexed "cuda:0" is initialized before reset_peak_memory_stats and succeeds cleanly.
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger="skald_worker.adapters.chatterbox"):
        load_res = adapter.load("turbo", tmp_path, "cuda:0", "auto", None)
    assert load_res.device == "cuda:0"
    assert load_res.peak_vram_mb == 512.0
    assert not caplog.records
    init_idx = events.index(("empty", "cuda:0"))
    reset_idx = events.index(("reset_peak_memory_stats", "cuda:0"))
    assert init_idx < reset_idx
    assert ("from_local", (tmp_path, "cuda:0", False)) in events
    assert ("max_memory_allocated", "cuda:0") in events

    events.clear()
    initialized_devices.clear()
    with caplog.at_level(logging.WARNING, logger="skald_worker.adapters.chatterbox"):
        synth_res = adapter.synthesize(
            text="Hello CUDA.",
            language="en-us",
            voice=PresetVoiceSpec(id="cb_en_us_female"),
            params=ChatterboxParams(),
            seed=99,
        )
    assert synth_res.peak_vram_mb == 512.0
    assert not caplog.records
    assert events.index(("empty", "cuda:0")) < events.index(("reset_peak_memory_stats", "cuda:0"))
    assert ("manual_seed_all", 99) in events
    assert ("max_memory_allocated", "cuda:0") in events

    adapter.unload()
    assert ("empty_cache", None) in events


def test_cuda_memory_stats_error_does_not_fail_load_or_synthesize(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import types

    class _RaisingCuda:
        @staticmethod
        def is_available() -> bool:
            return True

        @staticmethod
        def device_count() -> int:
            return 1

        @staticmethod
        def set_device(_device: str) -> None:
            pass

        @staticmethod
        def init() -> None:
            pass

        @staticmethod
        def reset_peak_memory_stats(_device: str | None = None) -> None:
            raise RuntimeError("Invalid device argument")

        @staticmethod
        def max_memory_allocated(_device: str | None = None) -> int:
            raise RuntimeError("Invalid device argument")

        @staticmethod
        def manual_seed_all(_seed: int) -> None:
            pass

        @staticmethod
        def empty_cache() -> None:
            pass

    fake_torch = types.SimpleNamespace(
        __version__="2.6.0+cu126",
        cuda=_RaisingCuda(),
        empty=lambda _size, *, device=None: None,
        set_num_threads=lambda _n: None,
        manual_seed=lambda _seed: None,
    )

    class _FakeTurboModel:
        sr = 24000

        def generate(self, text: str, **kwargs: Any) -> np.ndarray[Any, np.dtype[np.float32]]:
            del text, kwargs
            return np.full(2400, 0.05, dtype=np.float32)

    class _FakeChatterboxTurboTTS:
        @classmethod
        def from_local(cls, files_dir: Path, *, device: str, nano: bool) -> _FakeTurboModel:
            del files_dir, device, nano
            return _FakeTurboModel()

    fake_turbo_mod = types.SimpleNamespace(ChatterboxTurboTTS=_FakeChatterboxTurboTTS)
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "skald_worker._vendor.chatterbox.tts_turbo", fake_turbo_mod)

    adapter = ChatterboxAdapter()
    monkeypatch.setattr(adapter, "check_dependencies", lambda: None)

    with caplog.at_level(logging.WARNING, logger="skald_worker.adapters.chatterbox"):
        load_res = adapter.load("turbo", tmp_path, "cuda:0", "auto", None)
        synth_res = adapter.synthesize(
            text="Still works.",
            language="en-us",
            voice=PresetVoiceSpec(id="cb_en_us_female"),
            params=ChatterboxParams(),
            seed=7,
        )
    assert load_res.device == "cuda:0"
    assert load_res.peak_vram_mb is None
    assert synth_res.peak_vram_mb is None
    assert any("Could not reset CUDA peak memory stats" in r.message for r in caplog.records)
    assert any("Could not query CUDA peak VRAM" in r.message for r in caplog.records)

    # Also verify via WorkerRpcServer (protocol._query_peak_vram_mb fallback guarded too).
    adapter.unload()
    reqs = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "worker.load",
            "params": {"checkpoint_id": "turbo", "files_dir": str(tmp_path), "device": "cuda:0"},
        },
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "worker.synthesize",
            "params": {
                "text": "Still works over RPC.",
                "language": "en-us",
                "voice": {"kind": "preset", "id": "cb_en_us_female"},
                "params": {},
                "seed": 7,
                "out_path": str(tmp_path / "out.wav"),
            },
        },
    ]
    in_stream = io.BytesIO("".join(json.dumps(r) + "\n" for r in reqs).encode("utf-8"))
    out_stream = io.BytesIO()
    WorkerRpcServer(adapter, in_stream, out_stream).serve()
    responses = [json.loads(ln) for ln in out_stream.getvalue().decode("utf-8").splitlines()]
    assert responses[0]["result"]["ok"] is True
    assert responses[0]["result"]["peak_vram_mb"] is None
    assert responses[1]["result"]["sample_rate"] == 24000
    assert responses[1]["result"]["peak_vram_mb"] is None


def test_v3_tokenizer_offline_lazy_pkuseg_and_zh_invalid_params(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import importlib.util
    import socket
    import types

    from tokenizers import Tokenizer
    from tokenizers.models import WordLevel
    from tokenizers.pre_tokenizers import Whitespace

    pkuseg_calls: list[str] = []

    def _blocked_network(*_args: Any, **_kwargs: Any) -> Any:
        raise OSError("Network disabled in test")

    def _fake_pkuseg(*_args: Any, **_kwargs: Any) -> Any:
        pkuseg_calls.append("called")
        socket.create_connection(("github.com", 443), timeout=1)
        raise AssertionError("Expected blocked network")

    monkeypatch.setattr(socket, "socket", _blocked_network)
    monkeypatch.setattr(socket, "create_connection", _blocked_network)
    empty_home = tmp_path / "empty_home"
    empty_home.mkdir()
    monkeypatch.setenv("HOME", str(empty_home))
    monkeypatch.setenv("USERPROFILE", str(empty_home))

    fake_torch = types.SimpleNamespace(
        IntTensor=lambda seq: types.SimpleNamespace(unsqueeze=lambda _dim: seq)
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "spacy_pkuseg", types.SimpleNamespace(pkuseg=_fake_pkuseg))
    monkeypatch.setitem(
        sys.modules,
        "huggingface_hub",
        types.SimpleNamespace(hf_hub_download=_blocked_network),
    )

    vocab_path = tmp_path / "grapheme_mtl_merged_expanded_v1.json"
    tok_model = Tokenizer(
        WordLevel(
            vocab={
                "[START]": 0,
                "[STOP]": 1,
                "[UNK]": 2,
                "[SPACE]": 3,
                "[en]": 4,
                "[es]": 5,
                "hello": 6,
                "world": 7,
            },
            unk_token="[UNK]",
        )
    )
    tok_model.pre_tokenizer = Whitespace()
    tok_model.save(str(vocab_path))
    (tmp_path / "Cangjie5_TC.json").write_text(
        '["你\\tonf\\n"]'.replace("\\n", ""), encoding="utf-8"
    )

    vendored_tok = (
        Path(__file__).resolve().parents[1]
        / "skald_worker"
        / "_vendor"
        / "chatterbox"
        / "models"
        / "tokenizers"
        / "tokenizer.py"
    )
    spec = importlib.util.spec_from_file_location("_test_cb_tokenizer", vendored_tok)
    assert spec is not None and spec.loader is not None
    tok_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tok_mod)

    mtl_tok = tok_mod.MTLTokenizer(str(vocab_path))
    assert mtl_tok.cangjie_converter.segmenter is None
    assert pkuseg_calls == []
    assert mtl_tok.encode("Hello world", language_id="en")
    assert mtl_tok.encode("Hello", language_id="es")
    assert mtl_tok.cangjie_converter.segmenter is None
    assert pkuseg_calls == []

    # Requesting zh through the adapter RPC returns INVALID_PARAMS (-32602).
    ref_wav = tmp_path / "starter.wav"
    _write_sine_wav(ref_wav, duration_s=6.0)
    adapter = ChatterboxAdapter()
    adapter._model = MagicMock(sr=24000)
    adapter._torch = MagicMock()
    adapter._checkpoint_id = "multilingual-v3"
    adapter._device = "cpu"
    adapter._voice_paths = {"cb_en_us_female": ref_wav}
    assert "zh" not in adapter.languages

    req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "worker.synthesize",
        "params": {
            "text": "你好",
            "language": "zh",
            "voice": {"kind": "preset", "id": "cb_en_us_female"},
            "params": {},
            "seed": 1,
            "out_path": str(tmp_path / "zh.wav"),
        },
    }
    in_stream = io.BytesIO((json.dumps(req) + "\n").encode("utf-8"))
    out_stream = io.BytesIO()
    server = WorkerRpcServer(adapter, in_stream, out_stream)
    server._loaded = True
    server.serve()
    payload = json.loads(out_stream.getvalue().decode("utf-8").strip())
    assert payload["error"]["code"] == INVALID_PARAMS
    assert payload["error"]["data"]["kind"] == "internal"


def test_cond_cache_invalidated_before_generate_on_failure(tmp_path: Path) -> None:
    class OutOfMemoryError(RuntimeError):
        pass

    OutOfMemoryError.__module__ = "torch.cuda"

    wav_a = tmp_path / "voice_a.wav"
    wav_b = tmp_path / "voice_b.wav"
    _write_sine_wav(wav_a, duration_s=6.0)
    _write_sine_wav(wav_b, duration_s=6.0)

    calls: list[str | None] = []

    class _CachingModel:
        sr = 24000

        def __init__(self) -> None:
            self.active_prompt: str | None = None

        def generate(self, text: str, **kwargs: Any) -> np.ndarray[Any, np.dtype[np.float32]]:
            del text
            prompt = kwargs.get("audio_prompt_path")
            calls.append(prompt)
            if prompt is not None:
                # Mirror upstream: conditionals are overwritten BEFORE inference runs.
                self.active_prompt = prompt
            if prompt == str(wav_b):
                raise OutOfMemoryError("CUDA out of memory")
            return np.full(2400, 0.05, dtype=np.float32)

    class _FakeCuda:
        @staticmethod
        def is_available() -> bool:
            return False

    class _FakeTorch:
        cuda = _FakeCuda()

        @staticmethod
        def manual_seed(_seed: int) -> None:
            pass

    model = _CachingModel()
    adapter = ChatterboxAdapter()
    adapter._model = model
    adapter._torch = _FakeTorch()
    adapter._checkpoint_id = "turbo"
    adapter._device = "cpu"
    adapter._voice_paths = {"voice_a": wav_a, "voice_b": wav_b}

    # 1. Voice A succeeds and caches its prompt.
    adapter.synthesize(
        text="First A.",
        language="en-us",
        voice=PresetVoiceSpec(id="voice_a"),
        params=ChatterboxParams(),
        seed=1,
    )
    assert calls[-1] == str(wav_a)
    assert model.active_prompt == str(wav_a)

    # 2. Voice B overwrites active_prompt, then fails with OOM.
    with pytest.raises(OutOfMemoryError):
        adapter.synthesize(
            text="Fail B.",
            language="en-us",
            voice=PresetVoiceSpec(id="voice_b"),
            params=ChatterboxParams(),
            seed=2,
        )
    assert calls[-1] == str(wav_b)
    assert model.active_prompt == str(wav_b)
    assert adapter._cond_cache_key is None

    # 3. Calling Voice A again MUST resend wav_a so it does not render in Voice B's voice.
    adapter.synthesize(
        text="Second A.",
        language="en-us",
        voice=PresetVoiceSpec(id="voice_a"),
        params=ChatterboxParams(),
        seed=3,
    )
    assert calls[-1] == str(wav_a)
    assert model.active_prompt == str(wav_a)

    # 4. Consecutive Voice A now hits the cache cleanly.
    adapter.synthesize(
        text="Third A.",
        language="en-us",
        voice=PresetVoiceSpec(id="voice_a"),
        params=ChatterboxParams(),
        seed=4,
    )
    assert calls[-1] is None


@pytest.mark.parametrize("checkpoint_id", ["multilingual-v3", "turbo", "nano"])
def test_clone_reference_bounds_enforced_for_all_checkpoints(
    tmp_path: Path, checkpoint_id: str
) -> None:
    short_wav = tmp_path / f"{checkpoint_id}_short.wav"
    long_wav = tmp_path / f"{checkpoint_id}_long.wav"
    ok_wav = tmp_path / f"{checkpoint_id}_ok.wav"
    _write_sine_wav(short_wav, duration_s=5.2)
    _write_sine_wav(long_wav, duration_s=30.5)
    _write_sine_wav(ok_wav, duration_s=5.5)

    class _FakeCuda:
        @staticmethod
        def is_available() -> bool:
            return False

    class _FakeTorch:
        cuda = _FakeCuda()

        @staticmethod
        def manual_seed(_seed: int) -> None:
            pass

    class _FakeModel:
        sr = 24000

        def generate(self, text: str, **kwargs: Any) -> np.ndarray[Any, np.dtype[np.float32]]:
            del text, kwargs
            return np.full(2400, 0.05, dtype=np.float32)

    adapter = ChatterboxAdapter()
    adapter._model = _FakeModel()
    adapter._torch = _FakeTorch()
    adapter._checkpoint_id = checkpoint_id
    adapter._device = "cpu"

    for bad_wav in (short_wav, long_wav):
        with pytest.raises(WorkerError) as exc_info:
            adapter.synthesize(
                text="Clone bounds test.",
                language="en-us",
                voice=CloneVoiceSpec(reference_wav=str(bad_wav)),
                params=ChatterboxParams(),
                seed=1,
            )
        assert exc_info.value.kind == "unsupported_format"

    res = adapter.synthesize(
        text="Clone bounds ok.",
        language="en-us",
        voice=CloneVoiceSpec(reference_wav=str(ok_wav)),
        params=ChatterboxParams(),
        seed=2,
    )
    assert res.sample_rate == 24000
