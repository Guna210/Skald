"""Unit tests for the Qwen3-TTS adapter's parameter mapping, against stub torch/qwen_tts modules."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from skald_worker.adapters import load_adapter
from skald_worker.adapters.qwen3 import Qwen3Adapter
from skald_worker.protocol import INVALID_PARAMS, WorkerRpcServer

_WORKER_ROOT = Path(__file__).resolve().parents[1]


class OutOfMemoryError(RuntimeError):
    """Same class name as torch.cuda.OutOfMemoryError."""


class _StubTorch:
    def __init__(self) -> None:
        self.compute_major = 7  # T4 (Turing)
        self.gpus = 1
        self.seeds: list[int] = []
        self.cuda_calls: list[str] = []
        self.threads: int | None = None
        self.stats_error: Exception | None = None
        self.free_mib = 100_000
        self.module = SimpleNamespace(
            bfloat16="bf16",
            float16="fp16",
            float32="fp32",
            manual_seed=self.seeds.append,
            set_num_threads=lambda n: setattr(self, "threads", n),
            empty=lambda size, device: self.cuda_calls.append(f"empty {device}"),
            cuda=SimpleNamespace(
                device_count=lambda: self.gpus,
                is_available=lambda: self.gpus > 0,
                reset_peak_memory_stats=self._reset,
                max_memory_allocated=self._max_allocated,
                mem_get_info=self._mem_get_info,
                empty_cache=lambda: self.cuda_calls.append("empty_cache"),
                get_device_properties=lambda dev: SimpleNamespace(major=self.compute_major),
            ),
        )

    def _reset(self, device: str) -> None:
        if self.stats_error is not None:
            raise self.stats_error
        self.cuda_calls.append(f"reset {device}")

    def _max_allocated(self, device: str) -> int:
        if self.stats_error is not None:
            raise self.stats_error
        return 3 * 1024 * 1024

    def _mem_get_info(self, device: str) -> tuple[int, int]:
        if self.stats_error is not None:
            raise self.stats_error
        return self.free_mib * 1024 * 1024, 0


class _StubQwen:
    """Records `from_pretrained` and `generate_*` calls."""

    def __init__(self) -> None:
        self.model_type = "custom_voice"
        self.model_size = "1b7"
        self.load_args: tuple[str, dict[str, Any]] | None = None
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.error: Exception | None = None
        self.module = SimpleNamespace(
            Qwen3TTSModel=SimpleNamespace(from_pretrained=self._from_pretrained)
        )

    def _from_pretrained(self, path: str, **kwargs: Any) -> Any:
        self.load_args = (path, kwargs)

        def record(name: str) -> Any:
            def call(**call_kwargs: Any) -> tuple[list[Any], int]:
                if self.error is not None:
                    raise self.error
                self.calls.append((name, call_kwargs))
                texts = call_kwargs["text"]
                count = len(texts) if isinstance(texts, list) else 1
                return [np.full(2400 * (i + 1), 0.1, dtype=np.float32) for i in range(count)], 24000

            return call

        return SimpleNamespace(
            model=SimpleNamespace(tts_model_type=self.model_type, tts_model_size=self.model_size),
            generate_custom_voice=record("custom_voice"),
            generate_voice_clone=record("voice_clone"),
            generate_voice_design=record("voice_design"),
        )


class _Env:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp_path = tmp_path
        self.torch = _StubTorch()
        self.qwen = _StubQwen()
        monkeypatch.setitem(sys.modules, "torch", self.torch.module)
        monkeypatch.setitem(sys.modules, "qwen_tts", self.qwen.module)
        self.server = WorkerRpcServer(
            adapter=load_adapter("qwen3"), stdin=sys.stdin.buffer, stdout=sys.stdout.buffer
        )
        self.files_dir = tmp_path / "ckpt"
        self.files_dir.mkdir()
        (self.files_dir / "config.json").write_text("{}", encoding="utf-8")
        self.ref_wav = tmp_path / "ref.wav"
        stereo = np.column_stack([np.full(24000, 0.2), np.full(24000, 0.4)])
        sf.write(str(self.ref_wav), stereo, 24000, subtype="FLOAT")

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        msg = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
        resp = self.server.handle_line(json.dumps(msg))
        assert resp is not None
        return resp

    def load(self, model_type: str, size: str = "1b7", **extra: Any) -> dict[str, Any]:
        self.qwen.model_type, self.qwen.model_size = model_type, size
        return self.call(
            "worker.load",
            {
                "checkpoint_id": "any",
                "files_dir": str(self.files_dir),
                "device": "cuda:0",
                **extra,
            },
        )

    def synth(self, voice: dict[str, Any], language: str = "en-us", **extra: Any) -> dict[str, Any]:
        return self.call(
            "worker.synthesize",
            {
                "text": "Hello there.",
                "language": language,
                "voice": voice,
                "seed": 7,
                "out_path": str(self.tmp_path / "out.wav"),
                **extra,
            },
        )


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Env:
    return _Env(tmp_path, monkeypatch)


def _assert_invalid_params(resp: dict[str, Any], field: str) -> None:
    assert resp["error"]["code"] == INVALID_PARAMS
    assert resp["error"]["data"]["details"][0]["loc"] == [field]


_RYAN = {"kind": "preset", "id": "ryan"}


@pytest.mark.parametrize(
    ("code", "name"),
    [
        ("en-us", "english"),
        ("en-gb", "english"),
        ("es", "spanish"),
        ("fr", "french"),
        ("it", "italian"),
        ("pt-br", "portuguese"),
        ("de", "german"),
        ("ja", "japanese"),
        ("ko", "korean"),
        ("ru", "russian"),
        ("zh", "chinese"),
        ("PT-BR", "portuguese"),
    ],
)
def test_language_codes_map_to_qwen_names(env: _Env, code: str, name: str) -> None:
    env.load("custom_voice")
    assert "result" in env.synth(_RYAN, language=code)
    assert env.qwen.calls[-1][1]["language"] == [name]


def test_every_declared_language_is_mapped() -> None:
    assert len(Qwen3Adapter.languages) == 11
    assert "hi" not in Qwen3Adapter.languages


@pytest.mark.parametrize("language", ["hi", "en", "auto", "xx"])
def test_unsupported_language_is_invalid_params(env: _Env, language: str) -> None:
    env.load("custom_voice")
    preset = env.synth(_RYAN, language=language)
    env.load("voice_design")
    design = env.call(
        "worker.design_sample",
        {
            "description": "Warm.",
            "sample_text": "Hello.",
            "language": language,
            "seed": 1,
            "out_path": str(env.tmp_path / "d.wav"),
        },
    )
    for resp in (preset, design):
        _assert_invalid_params(resp, "language")
        assert resp["error"]["data"]["kind"] == "unsupported_format"
    assert env.qwen.calls == []


def test_preset_and_instruct_mapping(env: _Env) -> None:
    env.load("custom_voice")
    voices = env.call("worker.voices")["result"]["voices"]
    assert {v["id"] for v in voices} == {
        "aiden",
        "dylan",
        "eric",
        "ono_anna",
        "ryan",
        "serena",
        "sohee",
        "uncle_fu",
        "vivian",
    }

    styled = {**_RYAN, "style": {"instruct": " Speak slowly. "}}
    result = env.synth(styled)["result"]
    assert result["sample_rate"] == 24000
    assert result["peak_vram_mb"] == 3.0
    assert env.qwen.calls == [
        (
            "custom_voice",
            {
                "text": ["Hello there."],
                "language": ["english"],
                "speaker": ["ryan"],
                "instruct": ["Speak slowly."],
            },
        )
    ]
    assert env.torch.seeds == [7]

    env.synth(_RYAN)
    assert env.qwen.calls[-1][1]["instruct"] == [None]
    _assert_invalid_params(env.synth(_RYAN, params={"instruct": "x" * 501}), "instruct")

    unknown = env.synth({"kind": "preset", "id": "nobody"})
    assert unknown["error"]["data"]["kind"] == "unsupported_format"


def test_instruct_refused_on_0_6b(env: _Env) -> None:
    assert env.load("custom_voice", "0b6")["result"]["capabilities"] == ["presets"]
    _assert_invalid_params(env.synth(_RYAN, params={"instruct": "Whisper."}), "instruct")
    assert env.qwen.calls == []
    assert "result" in env.synth(_RYAN)


@pytest.mark.parametrize(
    ("reference_text", "expected_text"),
    [("The reference words.", "The reference words."), (None, None), ("  ", None)],
)
def test_clone_modes(env: _Env, reference_text: str | None, expected_text: str | None) -> None:
    env.load("base")
    voice = {
        "kind": "clone",
        "reference_wav": str(env.ref_wav),
        "reference_text": reference_text,
    }
    assert "result" in env.synth(voice)
    name, kwargs = env.qwen.calls[-1]
    assert name == "voice_clone"
    assert kwargs["ref_text"] == [expected_text]
    assert kwargs["x_vector_only_mode"] == [expected_text is None]
    [(samples, rate)] = kwargs["ref_audio"]
    assert rate == 24000
    assert samples.shape == (24000,)
    assert samples == pytest.approx(0.3)


def _batch(env: _Env, *items: dict[str, Any]) -> dict[str, Any]:
    return env.call(
        "worker.synthesize_batch",
        {
            "items": [
                {
                    "language": "en-us",
                    "seed": 7 + i,
                    "out_path": str(env.tmp_path / f"b{i}.wav"),
                    **item,
                }
                for i, item in enumerate(items)
            ]
        },
    )


def test_batch_is_one_upstream_call_mapped_per_item(env: _Env) -> None:
    env.load("custom_voice")
    resp = _batch(
        env,
        {"text": "One.", "voice": {**_RYAN, "style": {"instruct": "Slowly."}}},
        {"text": "Deux.", "voice": {"kind": "preset", "id": "aiden"}, "language": "fr"},
    )
    assert env.qwen.calls == [
        (
            "custom_voice",
            {
                "text": ["One.", "Deux."],
                "language": ["english", "french"],
                "speaker": ["ryan", "aiden"],
                "instruct": ["Slowly.", None],
            },
        )
    ]
    assert env.torch.seeds == [7]
    assert [r["duration_s"] for r in resp["result"]["results"]] == [0.1, 0.2]
    assert sf.info(str(env.tmp_path / "b1.wav")).frames == 4800

    env.load("base")
    clone = {"kind": "clone", "reference_wav": str(env.ref_wav)}
    with_text = {**clone, "reference_text": "Words."}
    resp = _batch(env, {"text": "A.", "voice": with_text}, {"text": "B.", "voice": clone})
    assert "result" in resp, resp
    kwargs = env.qwen.calls[-1][1]
    assert kwargs["ref_text"] == ["Words.", None]
    assert kwargs["x_vector_only_mode"] == [False, True]
    assert len(kwargs["ref_audio"]) == 2


@pytest.mark.parametrize(
    ("model_type", "size", "compute_major", "device", "free_mib", "expected"),
    [
        ("custom_voice", "0b6", 7, "cuda:0", 10_600, 8),  # T4 after loading 0.6B in float32
        ("base", "1b7", 7, "cuda:0", 6_500, 4),  # T4 after loading 1.7B in float32
        ("base", "1b7", 7, "cuda:0", 5_400, 3),
        ("base", "1b7", 7, "cuda:0", 900, 1),
        ("base", "1b7", 8, "cuda:0", 3_300, 4),  # bfloat16 chunks need half the memory
        ("base", "0b6", 8, "cuda:0", 22_000, 8),  # never above the largest measured batch
        ("voice_design", "1b7", 8, "cuda:0", 22_000, 1),
        ("custom_voice", "0b6", 8, "cpu", 22_000, 1),
    ],
)
def test_max_batch_follows_free_memory(
    env: _Env,
    model_type: str,
    size: str,
    compute_major: int,
    device: str,
    free_mib: int,
    expected: int,
) -> None:
    env.torch.compute_major, env.torch.free_mib = compute_major, free_mib
    loaded = env.load(model_type, size, device=device)["result"]
    assert loaded["max_batch"] == expected
    assert env.call("worker.hello")["result"]["max_batch"] == 8


@pytest.mark.parametrize("reference", ["missing.wav", "https://example.com/voice.wav"])
def test_clone_unreadable_or_remote_reference_refused(env: _Env, reference: str) -> None:
    env.load("base")
    resp = env.synth({"kind": "clone", "reference_wav": reference})
    assert resp["error"]["data"]["kind"] == "unsupported_format"
    assert env.qwen.calls == []


def test_design_mapping(env: _Env) -> None:
    env.load("voice_design")
    resp = env.call(
        "worker.design_sample",
        {
            "description": "A warm, low narrator.",
            "sample_text": "Il était une fois.",
            "language": "fr",
            "seed": 11,
            "out_path": str(env.tmp_path / "design.wav"),
        },
    )
    assert resp["result"]["sample_rate"] == 24000
    assert env.qwen.calls == [
        (
            "voice_design",
            {
                "text": "Il était une fois.",
                "language": "french",
                "instruct": "A warm, low narrator.",
            },
        )
    ]
    assert env.torch.seeds == [11]


@pytest.mark.parametrize(
    ("model_type", "size", "capabilities"),
    [
        ("custom_voice", "0b6", ["presets"]),
        ("custom_voice", "1b7", ["presets", "style"]),
        ("base", "0b6", ["clone"]),
        ("base", "1b7", ["clone"]),
        ("voice_design", "1b7", ["design"]),
    ],
)
def test_capabilities_per_checkpoint(
    env: _Env, model_type: str, size: str, capabilities: list[str]
) -> None:
    assert env.load(model_type, size)["result"]["capabilities"] == capabilities
    assert bool(env.call("worker.voices")["result"]["voices"]) is ("presets" in capabilities)

    responses = {
        "presets": env.synth(_RYAN),
        "clone": env.synth({"kind": "clone", "reference_wav": str(env.ref_wav)}),
        "design": env.call(
            "worker.design_sample",
            {
                "description": "Warm.",
                "sample_text": "Hello.",
                "language": "en-us",
                "seed": 1,
                "out_path": str(env.tmp_path / "d.wav"),
            },
        ),
    }
    for capability, resp in responses.items():
        if capability in capabilities:
            assert "result" in resp, resp
        else:
            assert resp["error"]["data"]["kind"] == "unsupported_format"


@pytest.mark.parametrize(
    ("compute_major", "device", "dtype", "resolved", "torch_dtype"),
    [
        (7, "cuda:0", "auto", "float32", "fp32"),  # T4: never float16
        (8, "cuda:0", "auto", "bfloat16", "bf16"),
        (8, "cpu", "auto", "float32", "fp32"),
        (7, "cuda:0", "float16", "float16", "fp16"),  # explicit request is honoured
    ],
)
def test_dtype_and_load_arguments(
    env: _Env, compute_major: int, device: str, dtype: str, resolved: str, torch_dtype: str
) -> None:
    env.torch.compute_major = compute_major
    resp = env.load("custom_voice", device=device, dtype=dtype, threads=3)
    assert resp["result"]["dtype"] == resolved
    assert env.qwen.load_args == (
        str(env.files_dir),
        {
            "device_map": device,
            "dtype": torch_dtype,
            "attn_implementation": "sdpa",
            "local_files_only": True,
        },
    )
    assert env.torch.threads == 3
    expected_calls = ["empty cuda:0", "reset cuda:0", "empty_cache"] if device == "cuda:0" else []
    assert env.torch.cuda_calls == expected_calls


def test_memory_stats_error_does_not_fail_load_or_synthesize(env: _Env) -> None:
    env.torch.stats_error = RuntimeError("Invalid device argument : did you call init?")
    loaded = env.load("custom_voice")["result"]
    assert loaded["peak_vram_mb"] is None
    assert loaded["max_batch"] == 1  # free memory unknown
    assert env.synth(_RYAN)["result"]["peak_vram_mb"] is None


def test_hello_devices_and_clone_reference(env: _Env) -> None:
    env.torch.gpus = 2
    hello = env.call("worker.hello")["result"]
    assert hello["device_options"] == ["cpu", "cuda:0", "cuda:1"]
    assert hello["deterministic_cpu"] is False
    assert hello["clone_reference"] == {
        "sample_rate": 24000,
        "min_seconds": 5.0,
        "max_seconds": 30.0,
    }


def test_load_errors(env: _Env) -> None:
    (env.files_dir / "config.json").unlink()
    assert env.load("base")["error"]["data"]["kind"] == "unsupported_format"
    (env.files_dir / "config.json").write_text("{}", encoding="utf-8")
    assert env.load("something_new")["error"]["data"]["kind"] == "unsupported_format"


def test_out_of_memory_and_unload(env: _Env) -> None:
    env.load("custom_voice")
    env.qwen.error = OutOfMemoryError("CUDA out of memory. Tried to allocate 2 GiB")
    assert env.synth(_RYAN)["error"]["data"]["kind"] == "out_of_memory"
    assert env.call("worker.unload")["result"] == {"ok": True}
    assert env.torch.cuda_calls[-1] == "empty_cache"


def test_import_time_prints_never_reach_stdout(tmp_path: Path) -> None:
    """qwen-tts prints a flash-attn warning, and `sox` runs a shell command, when imported."""
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    (stubs / "torch.py").write_text(
        textwrap.dedent(
            """
            class cuda:
                device_count = staticmethod(lambda: 0)
                empty_cache = staticmethod(lambda: None)
            float32 = "fp32"
            """
        ),
        encoding="utf-8",
    )
    (stubs / "qwen_tts.py").write_text(
        textwrap.dedent(
            """
            import os
            from types import SimpleNamespace
            print("Warning: flash-attn is not installed.", flush=True)
            os.system("echo SoX could not be found!")
            class Qwen3TTSModel:
                @staticmethod
                def from_pretrained(path, **kwargs):
                    print("loading", flush=True)
                    return SimpleNamespace(
                        model=SimpleNamespace(tts_model_type="base", tts_model_size="0b6")
                    )
            """
        ),
        encoding="utf-8",
    )
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(stubs), str(_WORKER_ROOT)])}
    cmd = [sys.executable, "-m", "skald_worker", "--adapter", "qwen3"]

    check = subprocess.run(
        [*cmd, "--check"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        env=env,
        timeout=20.0,
        check=False,
    )
    assert check.returncode == 0, check.stderr.decode("utf-8", "replace")
    assert check.stdout == b""
    assert b"flash-attn" in check.stderr
    assert b"SoX could not be found!" in check.stderr

    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "worker.hello"},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "worker.load",
            "params": {"checkpoint_id": "b", "files_dir": str(tmp_path), "device": "cpu"},
        },
        {"jsonrpc": "2.0", "id": 3, "method": "worker.shutdown"},
    ]
    serve = subprocess.run(
        cmd,
        input="".join(json.dumps(r) + "\n" for r in requests).encode("utf-8"),
        capture_output=True,
        env=env,
        timeout=20.0,
        check=False,
    )
    assert serve.returncode == 0, serve.stderr.decode("utf-8", "replace")
    replies = [json.loads(line) for line in serve.stdout.splitlines()]
    assert [r["id"] for r in replies] == [1, 2, 3]
    assert replies[1]["result"]["capabilities"] == ["clone"]
    assert b"SoX could not be found!" in serve.stderr
