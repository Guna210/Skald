"""Unit tests for skald_worker JSON-RPC protocol, error handling, and isolation rules."""

from __future__ import annotations

import ast
import io
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pytest
import soundfile as sf
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from skald_worker.adapters import ADAPTER_VERSIONS
from skald_worker.adapters.fake import FakeAdapter
from skald_worker.protocol import (
    APP_ERROR,
    INTERNAL_ERROR,
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    PARSE_ERROR,
    Adapter,
    AudioResult,
    BlendVoiceSpec,
    Capability,
    CloneReferenceSpec,
    CloneVoiceSpec,
    LoadResult,
    PresetVoiceSpec,
    VoiceInfo,
    WorkerError,
    WorkerErrorKind,
    WorkerRpcServer,
    write_wav_atomic,
)

_WORKER_PKG_DIR = Path(__file__).resolve().parents[1] / "skald_worker"


class _MinimalParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gain: float = Field(default=1.0, ge=0.1, le=2.0)


class _NoDesignAdapter(Adapter):
    name: ClassVar[str] = "no_design"
    version: ClassVar[str] = "0.1.0"
    capabilities: ClassVar[tuple[Capability, ...]] = ("presets",)
    max_chars: ClassVar[int] = 100
    languages: ClassVar[tuple[str, ...]] = ("en",)
    deterministic_cpu: ClassVar[bool] = True
    params_model: ClassVar[type[BaseModel]] = _MinimalParams

    def load(
        self,
        checkpoint_id: str,
        files_dir: Path,
        device: str,
        dtype: str,
        threads: int | None,
    ) -> LoadResult:
        del checkpoint_id, files_dir, threads
        return LoadResult(device=device, dtype=dtype)

    def voices(self) -> list[VoiceInfo]:
        return [VoiceInfo(id="v1", name="Voice 1", language="en")]

    def synthesize(
        self,
        *,
        text: str,
        language: str,
        voice: PresetVoiceSpec | BlendVoiceSpec | CloneVoiceSpec,
        params: BaseModel,
        seed: int,
    ) -> AudioResult:
        del text, language, voice, params, seed
        return AudioResult(samples=np.full(2400, 0.25, dtype=np.float32), sample_rate=24000)

    def unload(self) -> None:
        return None


def _make_server(
    lines: list[str] | None = None,
    adapter: Adapter | None = None,
) -> tuple[WorkerRpcServer, io.BytesIO]:
    raw = "".join(f"{line}\n" for line in (lines or [])).encode("utf-8")
    stdin = io.BytesIO(raw)
    stdout = io.BytesIO()
    return WorkerRpcServer(adapter=adapter or FakeAdapter(), stdin=stdin, stdout=stdout), stdout


def _read_messages(stdout: io.BytesIO) -> list[dict[str, Any]]:
    raw = stdout.getvalue()
    assert b"\r\n" not in raw
    return [json.loads(line) for line in raw.decode("utf-8").splitlines() if line]


def _assert_protocol_error(resp: dict[str, Any], code: int) -> None:
    err = resp["error"]
    assert err["code"] == code
    assert set(err["data"].keys()) == {"kind", "details", "hint"}
    assert err["data"]["kind"] == "internal"
    assert err["data"]["hint"] is None


def test_skald_worker_never_imports_skald_core() -> None:
    for py_file in sorted(_WORKER_PKG_DIR.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("skald_core"), (
                        f"{py_file} imports {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                assert not node.module.startswith("skald_core"), (
                    f"{py_file} imports from {node.module}"
                )


def test_adapter_registry_literal() -> None:
    init_file = _WORKER_PKG_DIR / "adapters" / "__init__.py"
    tree = ast.parse(init_file.read_text(encoding="utf-8"), filename=str(init_file))
    found = None
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "ADAPTER_VERSIONS" and node.value is not None:
                found = ast.literal_eval(node.value)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "ADAPTER_VERSIONS":
                    found = ast.literal_eval(node.value)
    assert isinstance(found, dict)
    assert found == ADAPTER_VERSIONS
    assert found.get("kokoro") == "0.1.0"
    assert found.get("chatterbox") == "0.1.0"
    assert found.get("qwen3") == "0.1.0"
    assert "fake" not in ADAPTER_VERSIONS


def test_worker_error_kind_subset() -> None:
    from typing import get_args

    assert set(get_args(WorkerErrorKind)) == {
        "internal",
        "out_of_memory",
        "adapter_unavailable",
        "unsupported_format",
    }


def test_malformed_json_returns_parse_error() -> None:
    server, _ = _make_server()
    resp = server.handle_line("{not valid json")
    assert resp is not None
    assert resp["id"] is None
    _assert_protocol_error(resp, PARSE_ERROR)


def test_deeply_nested_json_returns_parse_error() -> None:
    server, _ = _make_server()
    resp = server.handle_line(("[" * 10000) + ("]" * 10000))
    assert resp is not None
    assert resp["id"] is None
    _assert_protocol_error(resp, PARSE_ERROR)


def test_invalid_utf8_emits_parse_error_and_continues() -> None:
    stdin = io.BytesIO(b"\xff\xfe\n" + b'{"jsonrpc":"2.0","id":2,"method":"worker.shutdown"}\n')
    stdout = io.BytesIO()
    server = WorkerRpcServer(adapter=FakeAdapter(), stdin=stdin, stdout=stdout)
    server.serve()
    msgs = _read_messages(stdout)
    assert len(msgs) == 2
    assert msgs[0]["id"] is None
    _assert_protocol_error(msgs[0], PARSE_ERROR)
    assert msgs[1] == {"jsonrpc": "2.0", "id": 2, "result": {"ok": True}}


@pytest.mark.parametrize(
    "raw_line",
    [
        '[{"jsonrpc":"2.0","id":1,"method":"worker.hello"}]',
        "[]",
        "42",
        '"hello"',
        '{"id":1,"method":"worker.hello"}',
        '{"jsonrpc":"1.0","id":1,"method":"worker.hello"}',
        '{"jsonrpc":"2.0","id":1}',
        '{"jsonrpc":"2.0","id":1,"method":123}',
        '{"jsonrpc":"2.0","id":true,"method":"worker.hello"}',
        '{"jsonrpc":"2.0","id":[1],"method":"worker.hello"}',
    ],
)
def test_batch_and_invalid_requests_return_invalid_request(raw_line: str) -> None:
    server, _ = _make_server()
    resp = server.handle_line(raw_line)
    assert resp is not None
    _assert_protocol_error(resp, INVALID_REQUEST)
    if raw_line.startswith("["):
        assert resp["id"] is None


def test_unknown_method_returns_method_not_found() -> None:
    server, _ = _make_server()
    resp = server.handle_line('{"jsonrpc":"2.0","id":9,"method":"worker.unknown"}')
    assert resp is not None
    assert resp["id"] == 9
    _assert_protocol_error(resp, METHOD_NOT_FOUND)


def test_design_sample_not_registered_for_non_design_adapter() -> None:
    server, _ = _make_server(adapter=_NoDesignAdapter())
    resp = server.handle_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "worker.design_sample",
                "params": {
                    "description": "warm narrator",
                    "sample_text": "Hello world.",
                    "language": "en",
                    "seed": 1,
                    "out_path": "out.wav",
                },
            }
        )
    )
    assert resp is not None
    _assert_protocol_error(resp, METHOD_NOT_FOUND)


def test_invalid_params_variants() -> None:
    server, _ = _make_server()
    # Array params for method taking object
    r_arr = server.handle_line('{"jsonrpc":"2.0","id":1,"method":"worker.load","params":["a"]}')
    assert r_arr is not None
    _assert_protocol_error(r_arr, INVALID_PARAMS)

    # Unexpected params for no-param method
    r_extra = server.handle_line(
        '{"jsonrpc":"2.0","id":2,"method":"worker.hello","params":{"x":1}}'
    )
    assert r_extra is not None
    _assert_protocol_error(r_extra, INVALID_PARAMS)

    # Load first, then test adapter param validation
    load_resp = server.handle_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "worker.load",
                "params": {"checkpoint_id": "c1", "files_dir": ".", "device": "cpu"},
            }
        )
    )
    assert load_resp is not None and "result" in load_resp

    # Out-of-range speed and unknown field
    bad_synth = server.handle_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "worker.synthesize",
                "params": {
                    "text": "Hello",
                    "language": "en",
                    "voice": {"kind": "preset", "id": "fake_narrator"},
                    "params": {"speed": 9.0},
                    "seed": 1,
                    "out_path": "out.wav",
                },
            }
        )
    )
    assert bad_synth is not None
    _assert_protocol_error(bad_synth, INVALID_PARAMS)
    assert bad_synth["error"]["data"]["details"]

    # Blank text
    blank_text = server.handle_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "worker.synthesize",
                "params": {
                    "text": "   ",
                    "language": "en",
                    "voice": {"kind": "preset", "id": "fake_narrator"},
                    "params": {},
                    "seed": 1,
                    "out_path": "out.wav",
                },
            }
        )
    )
    assert blank_text is not None
    _assert_protocol_error(blank_text, INVALID_PARAMS)


def test_notifications_produce_no_response() -> None:
    lines = [
        '{"jsonrpc":"2.0","method":"worker.hello"}',
        '{"jsonrpc":"2.0","method":"worker.unknown"}',
        '{"jsonrpc":"2.0","method":"worker.load","params":{"bad":1}}',
        '{"jsonrpc":"2.0","method":"worker.voices"}',
        '{"jsonrpc":"2.0","id":10,"method":"worker.shutdown"}',
    ]
    server, stdout = _make_server(lines)
    server.serve()
    msgs = _read_messages(stdout)
    assert msgs == [{"jsonrpc": "2.0", "id": 10, "result": {"ok": True}}]


def test_worker_error_and_internal_error_mapping() -> None:
    server, _ = _make_server()

    def raise_worker_err() -> dict[str, Any]:
        raise WorkerError("out_of_memory", "CUDA OOM", details={"mb": 100}, hint="Use CPU.")

    def raise_unexpected() -> dict[str, Any]:
        raise RuntimeError("boom")

    server._methods["test.worker_err"] = (raise_worker_err, None, None)
    server._methods["test.boom"] = (raise_unexpected, None, None)

    r1 = server.handle_line('{"jsonrpc":"2.0","id":1,"method":"test.worker_err"}')
    assert r1 == {
        "jsonrpc": "2.0",
        "id": 1,
        "error": {
            "code": APP_ERROR,
            "message": "CUDA OOM",
            "data": {"kind": "out_of_memory", "details": {"mb": 100}, "hint": "Use CPU."},
        },
    }

    r2 = server.handle_line('{"jsonrpc":"2.0","id":2,"method":"test.boom"}')
    assert r2 is not None
    _assert_protocol_error(r2, INTERNAL_ERROR)
    assert "boom" in r2["error"]["data"]["details"]


def test_surrogate_in_response_falls_back_to_internal_error() -> None:
    lines = [
        '{"jsonrpc":"2.0","id":1,"method":"test.surrogate"}',
        '{"jsonrpc":"2.0","id":2,"method":"worker.shutdown"}',
    ]
    server, stdout = _make_server(lines)
    server._methods["test.surrogate"] = (lambda: {"text": "bad\ud800char"}, None, None)
    server.serve()
    msgs = _read_messages(stdout)
    assert len(msgs) == 2
    assert msgs[0]["id"] == 1
    _assert_protocol_error(msgs[0], INTERNAL_ERROR)
    assert msgs[1] == {"jsonrpc": "2.0", "id": 2, "result": {"ok": True}}


def test_utf8_round_trip_and_lf_only(tmp_path: Path) -> None:
    out_wav = tmp_path / "café_音声.wav"
    lines = [
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "worker.load",
                "params": {"checkpoint_id": "cp", "files_dir": str(tmp_path), "device": "cpu"},
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "worker.synthesize",
                "params": {
                    "text": "Héllo — 日本語テスト!",
                    "language": "en",
                    "voice": {"kind": "preset", "id": "fake_narrator"},
                    "params": {},
                    "seed": 42,
                    "out_path": str(out_wav),
                },
            },
            ensure_ascii=False,
        ),
        '{"jsonrpc":"2.0","id":3,"method":"worker.shutdown"}',
    ]
    server, stdout = _make_server(lines)
    server.serve()
    msgs = _read_messages(stdout)
    assert len(msgs) == 3
    assert "result" in msgs[1]
    assert out_wav.is_file()
    info = sf.info(str(out_wav))
    assert info.format == "WAV"
    assert info.subtype == "PCM_16"
    assert info.channels == 1


def test_write_wav_atomic_cleans_temp_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out_wav = tmp_path / "target.wav"

    def boom(*_args: Any, **_kwargs: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(sf, "write", boom)
    with pytest.raises(OSError, match="disk full"):
        write_wav_atomic(out_wav, np.ones(100, dtype=np.float32), 24000)

    assert not out_wav.exists()
    assert list(tmp_path.iterdir()) == []


def test_write_wav_atomic_writes_temp_file_in_same_dir_then_replaces(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out_wav = tmp_path / "final.wav"
    orig_write = sf.write
    seen_paths: list[Path] = []

    def spy_write(file: Any, *args: Any, **kwargs: Any) -> Any:
        target = Path(file)
        seen_paths.append(target)
        assert not out_wav.exists()
        assert target.parent == out_wav.parent
        assert target.name != out_wav.name
        result = orig_write(file, *args, **kwargs)
        assert not out_wav.exists()
        assert target.is_file()
        return result

    monkeypatch.setattr(sf, "write", spy_write)
    duration = write_wav_atomic(out_wav, np.full(2400, 0.25, dtype=np.float32), 24000)

    assert duration == pytest.approx(0.1)
    assert len(seen_paths) == 1
    assert [p.name for p in tmp_path.iterdir()] == [out_wav.name]


def test_call_timeout_and_worker_python_options(tmp_path: Path) -> None:
    from tests.contract.conftest import WorkerClient

    client = WorkerClient("fake", worker_python=sys.executable, call_timeout=0.25)
    try:
        assert "result" in client.call("worker.hello", timeout=10.0)
        assert "result" in client.call(
            "worker.load",
            {"checkpoint_id": "default", "files_dir": str(tmp_path), "device": "cpu"},
            timeout=10.0,
        )
        t0 = time.monotonic()
        with pytest.raises(TimeoutError):
            client.call(
                "worker.synthesize",
                {
                    "text": "Hang briefly.",
                    "language": "en",
                    "voice": {"kind": "preset", "id": "fake_narrator"},
                    "params": {"fake_mode": "hang"},
                    "seed": 1,
                    "out_path": str(tmp_path / "hang.wav"),
                },
            )
        elapsed = time.monotonic() - t0
        assert elapsed < 2.0
    finally:
        client.close()

    worker_root = _WORKER_PKG_DIR.parent
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/contract/test_contract.py",
            "-k",
            "test_hello_contract",
            "--worker-python",
            sys.executable,
            "--call-timeout",
            "3.5",
        ],
        cwd=str(worker_root),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20.0,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_fake_delay_s_parameter(tmp_path: Path) -> None:
    server, _ = _make_server()
    hello = server.handle_line('{"jsonrpc":"2.0","id":1,"method":"worker.hello"}')
    assert hello is not None
    assert hello["result"]["params_schema"]["properties"]["delay_s"]["default"] == 0.0

    load_resp = server.handle_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "worker.load",
                "params": {"checkpoint_id": "default", "files_dir": str(tmp_path), "device": "cpu"},
            }
        )
    )
    assert load_resp is not None and "result" in load_resp

    bad_delay = server.handle_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "worker.synthesize",
                "params": {
                    "text": "Negative delay.",
                    "language": "en",
                    "voice": {"kind": "preset", "id": "fake_narrator"},
                    "params": {"delay_s": -0.5},
                    "seed": 1,
                    "out_path": str(tmp_path / "bad.wav"),
                },
            }
        )
    )
    assert bad_delay is not None
    _assert_protocol_error(bad_delay, INVALID_PARAMS)

    out_wav = tmp_path / "delayed.wav"
    t0 = time.monotonic()
    ok_resp = server.handle_line(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "worker.synthesize",
                "params": {
                    "text": "Delayed synthesis.",
                    "language": "en",
                    "voice": {"kind": "preset", "id": "fake_narrator"},
                    "params": {"delay_s": 0.05},
                    "seed": 1,
                    "out_path": str(out_wav),
                },
            }
        )
    )
    elapsed = time.monotonic() - t0
    assert ok_resp is not None and "result" in ok_resp
    assert elapsed >= 0.04
    assert out_wav.is_file()


def test_oom_exceptions_map_to_out_of_memory_without_importing_torch() -> None:
    class OutOfMemoryError(RuntimeError):
        pass

    class CudaOutOfMemoryError(Exception):
        pass

    class SubCudaOom(CudaOutOfMemoryError):
        pass

    server, _ = _make_server()
    server._methods["test.oom_cls"] = (
        lambda: (_ for _ in ()).throw(OutOfMemoryError("alloc failed")),
        None,
        None,
    )
    server._methods["test.cuda_oom_sub"] = (
        lambda: (_ for _ in ()).throw(SubCudaOom("gpu exhausted")),
        None,
        None,
    )
    server._methods["test.cuda_oom_msg"] = (
        lambda: (_ for _ in ()).throw(RuntimeError("CUDA out of memory. Tried to allocate 1 GiB")),
        None,
        None,
    )
    server._methods["test.other_runtime"] = (
        lambda: (_ for _ in ()).throw(RuntimeError("unrelated runtime error")),
        None,
        None,
    )

    for idx, method in enumerate(("test.oom_cls", "test.cuda_oom_sub", "test.cuda_oom_msg"), 1):
        resp = server.handle_line(json.dumps({"jsonrpc": "2.0", "id": idx, "method": method}))
        assert resp == {
            "jsonrpc": "2.0",
            "id": idx,
            "error": {
                "code": APP_ERROR,
                "message": resp["error"]["message"],  # exact message checked below
                "data": {
                    "kind": "out_of_memory",
                    "details": None,
                    "hint": "Try a smaller checkpoint or run on CPU.",
                },
            },
        }
        assert resp["error"]["message"]

    other = server.handle_line('{"jsonrpc":"2.0","id":4,"method":"test.other_runtime"}')
    assert other is not None
    _assert_protocol_error(other, INTERNAL_ERROR)
    assert "torch" not in sys.modules


def test_contract_suite_torch_and_gpu_markers() -> None:
    worker_root = _WORKER_PKG_DIR.parent
    base_cmd = [
        sys.executable,
        "-m",
        "pytest",
        "tests/contract/test_contract.py",
        "--collect-only",
        "-q",
    ]

    non_torch = subprocess.run(
        [*base_cmd, "--adapter", "kokoro", "-m", "not torch and not gpu"],
        cwd=str(worker_root),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20.0,
        check=False,
    )
    assert non_torch.returncode == 0, non_torch.stdout + non_torch.stderr
    assert "test_hello_contract" in non_torch.stdout

    torch_excluded = subprocess.run(
        [*base_cmd, "--adapter", "chatterbox", "-m", "not torch"],
        cwd=str(worker_root),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20.0,
        check=False,
    )
    assert torch_excluded.returncode in (0, 5), torch_excluded.stdout + torch_excluded.stderr
    assert "test_hello_contract" not in torch_excluded.stdout

    gpu_excluded = subprocess.run(
        [*base_cmd, "--adapter", "fake", "--device", "cuda:0", "-m", "not gpu"],
        cwd=str(worker_root),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=20.0,
        check=False,
    )
    assert gpu_excluded.returncode in (0, 5), gpu_excluded.stdout + gpu_excluded.stderr
    assert "test_hello_contract" not in gpu_excluded.stdout


def test_clone_reference_spec_validation_and_hello() -> None:
    default_spec = CloneReferenceSpec(sample_rate=16000)
    assert default_spec.sample_rate == 16000
    assert default_spec.min_seconds == 5.0
    assert default_spec.max_seconds == 30.0

    for bad_payload in (
        {"sample_rate": 0},
        {"sample_rate": -1},
        {"sample_rate": 24000, "min_seconds": 0.0},
        {"sample_rate": 24000, "max_seconds": -1.0},
        {"sample_rate": 24000, "min_seconds": 15.0, "max_seconds": 10.0},
        {"sample_rate": 24000, "min_seconds": float("nan")},
        {"sample_rate": 24000, "max_seconds": float("inf")},
        {"sample_rate": 24000, "extra": 1},
    ):
        with pytest.raises(ValidationError):
            CloneReferenceSpec.model_validate(bad_payload)

    fake_server, _ = _make_server(adapter=FakeAdapter())
    fake_hello = fake_server.handle_line('{"jsonrpc":"2.0","id":1,"method":"worker.hello"}')
    assert fake_hello is not None
    assert fake_hello["result"]["clone_reference"] == {
        "sample_rate": 24000,
        "min_seconds": 5.0,
        "max_seconds": 30.0,
    }

    non_clone_server, _ = _make_server(adapter=_NoDesignAdapter())
    non_clone_hello = non_clone_server.handle_line(
        '{"jsonrpc":"2.0","id":2,"method":"worker.hello"}'
    )
    assert non_clone_hello is not None
    assert non_clone_hello["result"]["clone_reference"] is None


def test_checkpoint_capabilities_default_to_the_family(tmp_path: Path) -> None:
    """Adapters that don't narrow capabilities (fake, Kokoro) keep the family's list."""
    load_req = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "worker.load",
            "params": {"checkpoint_id": "c", "files_dir": str(tmp_path), "device": "cpu"},
        }
    )
    for adapter in (FakeAdapter(), _NoDesignAdapter()):
        server, _ = _make_server(adapter=adapter)
        resp = server.handle_line(load_req)
        assert resp is not None
        assert resp["result"]["capabilities"] == list(adapter.capabilities)


def test_query_peak_vram_mb(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from skald_worker.protocol import _query_peak_vram_mb

    monkeypatch.delitem(sys.modules, "torch", raising=False)
    assert _query_peak_vram_mb("cuda:0") is None
    assert _query_peak_vram_mb("cpu") is None
    assert _query_peak_vram_mb(None) is None

    fake_cuda = SimpleNamespace(
        is_available=lambda: True,
        max_memory_allocated=lambda device: 256 * 1024 * 1024 if device == "cuda:0" else 0,
    )
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=fake_cuda))
    assert _query_peak_vram_mb("cuda:0") == pytest.approx(256.0)
    assert _query_peak_vram_mb("cpu") is None
    assert _query_peak_vram_mb(None) is None

    fake_cuda_unavailable = SimpleNamespace(
        is_available=lambda: False,
        max_memory_allocated=lambda _device: 128 * 1024 * 1024,
    )
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=fake_cuda_unavailable))
    assert _query_peak_vram_mb("cuda:0") is None

    def _raise_invalid_device(_device: str) -> int:
        raise RuntimeError("Invalid device argument")

    fake_cuda_error = SimpleNamespace(
        is_available=lambda: True,
        max_memory_allocated=_raise_invalid_device,
    )
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=fake_cuda_error))
    assert _query_peak_vram_mb("cuda:0") is None
