"""Unit and subprocess integration tests for the core worker manager."""

from __future__ import annotations

import ast
import json
import logging
import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, get_args

import psutil  # type: ignore[import-untyped]
import pytest
import soundfile as sf
from pydantic import BaseModel

from skald_core.jobs import JobCancelled, JobContext, JobManager
from skald_core.packs.manager import PACK_META_FILENAME, PackManager, PackMetadata
from skald_core.rpc import SkaldError
from skald_core.schemas import ErrorKind, FitRating, VoiceSpec
from skald_core.workers import (
    OOM_HINT,
    STDERR_TAIL_LINES,
    STDERR_TAIL_MAX_BYTES,
    WorkerManager,
    WorkerTarget,
    device_from_fit,
    resolve_worker_command,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
_WORKER_PROTOCOL_PATH = _REPO_ROOT / "worker" / "skald_worker" / "protocol.py"


def _fake_target(
    tmp_path: Path,
    *,
    model_id: str = "fake-model",
    checkpoint_id: str = "default",
    revision_id: str = "r1",
    device: str = "cpu",
) -> WorkerTarget:
    files_dir = tmp_path / "models" / model_id / checkpoint_id / revision_id
    files_dir.mkdir(parents=True, exist_ok=True)
    return WorkerTarget(
        adapter="fake",
        model_id=model_id,
        checkpoint_id=checkpoint_id,
        revision_id=revision_id,
        files_dir=files_dir,
        device=device,
        pack=None,
    )


def _is_pid_gone(pid: int) -> bool:
    try:
        proc = psutil.Process(pid)
        return bool(proc.status() == psutil.STATUS_ZOMBIE)
    except psutil.NoSuchProcess:
        return True


def _wait_pid_gone(pid: int, timeout: float = 3.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _is_pid_gone(pid):
            return
        time.sleep(0.02)
    assert _is_pid_gone(pid), f"Process {pid} still alive after {timeout}s"


def _assert_valid_wav(wav_path: Path, expected_rate: int = 24000) -> None:
    assert wav_path.is_file(), f"Missing WAV: {wav_path}"
    info = sf.info(str(wav_path))
    assert info.format == "WAV"
    assert info.subtype == "PCM_16"
    assert info.channels == 1
    assert info.samplerate == expected_rate
    assert info.frames > 0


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
                ev = self.finished.setdefault(payload["job_id"], threading.Event())
                ev.set()

    def wait_finished(self, job_id: str, timeout: float = 10.0) -> dict[str, Any]:
        with self._lock:
            ev = self.finished.setdefault(job_id, threading.Event())
        assert ev.wait(timeout=timeout), f"Timed out waiting for {job_id}"
        matches = [p for m, p in self.events if m == "job.finished" and p["job_id"] == job_id]
        assert len(matches) == 1
        return matches[0]

    def logs_for(self, job_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return [p for m, p in self.events if m == "job.log" and p["job_id"] == job_id]


@pytest.fixture
def notifier() -> _RecordingNotifier:
    return _RecordingNotifier()


@pytest.fixture
def job_manager(notifier: _RecordingNotifier) -> Iterator[JobManager]:
    jm = JobManager(max_workers=2, notify_fn=notifier)
    try:
        yield jm
    finally:
        jm.shutdown(timeout=3.0)


def _extract_worker_error_kinds_from_ast(protocol_path: Path) -> set[str]:
    source = protocol_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(protocol_path))
    value_node: ast.expr | None = None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "WorkerErrorKind":
                    value_node = node.value
                    break
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "WorkerErrorKind"
            and node.value is not None
        ):
            value_node = node.value
    assert value_node is not None, "WorkerErrorKind assignment not found in worker/protocol.py"
    assert isinstance(value_node, ast.Subscript)
    assert isinstance(value_node.value, ast.Name) and value_node.value.id == "Literal"
    slice_node = value_node.slice
    elts = slice_node.elts if isinstance(slice_node, ast.Tuple) else [slice_node]
    kinds: set[str] = set()
    for elt in elts:
        assert isinstance(elt, ast.Constant) and isinstance(elt.value, str)
        kinds.add(elt.value)
    return kinds


def test_worker_error_kinds_are_subset_of_core_error_kind_via_ast() -> None:
    worker_kinds = _extract_worker_error_kinds_from_ast(_WORKER_PROTOCOL_PATH)
    core_kinds = set(get_args(ErrorKind))
    assert worker_kinds
    assert worker_kinds.issubset(core_kinds), f"Extra worker kinds: {worker_kinds - core_kinds}"


def test_device_from_fit() -> None:
    cuda_fit_0 = FitRating(rating="great", tier="cuda", gpu_index=0)
    cuda_fit_1 = FitRating(rating="good", tier="cuda", gpu_index=1)
    cuda_fit_none = FitRating(rating="good", tier="cuda", gpu_index=None)
    cpu_fit = FitRating(rating="good", tier="cpu")
    unsupported = FitRating(rating="not_supported", tier=None, reason="needs_nvidia_gpu")

    assert device_from_fit(cuda_fit_0) == "cuda:0"
    assert device_from_fit(cuda_fit_1) == "cuda:1"
    assert device_from_fit(cuda_fit_none) == "cuda:0"
    assert device_from_fit(cuda_fit_0, force_cpu=True) == "cpu"
    assert device_from_fit(cpu_fit) == "cpu"
    assert device_from_fit(unsupported) == "cpu"
    assert device_from_fit(None) == "cpu"


def test_resolve_worker_command_dev_frozen_and_packs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kokoro_target = WorkerTarget(
        adapter="kokoro",
        model_id="kokoro",
        checkpoint_id="kokoro-v1.0",
        revision_id="r1",
        files_dir=tmp_path / "kokoro",
        pack=None,
    )
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")  # a user setting must not enable downloads
    dev_cmd, dev_env = resolve_worker_command(
        kokoro_target, frozen=False, executable="/usr/bin/python3.12"
    )
    assert dev_cmd == ["/usr/bin/python3.12", "-m", "skald_worker", "--adapter", "kokoro"]

    frozen_cmd, frozen_env = resolve_worker_command(
        kokoro_target, frozen=True, executable="/opt/Skald/skald-core"
    )
    assert frozen_cmd == ["/opt/Skald/skald-core", "--worker", "kokoro"]

    # Pack family on Linux and Windows with PYTHON* and UV_* stripped
    monkeypatch.setenv("PYTHONPATH", "/bad/path")
    monkeypatch.setenv("PYTHONHOME", "/bad/home")
    monkeypatch.setenv("UV_CACHE_DIR", "/bad/uv")
    monkeypatch.setenv("SKALD_TEST_KEEP", "kept")

    linux_pack_dir = tmp_path / "pack-linux"
    linux_py = linux_pack_dir / "bin" / "python"
    linux_py.parent.mkdir(parents=True)
    linux_py.write_text("", encoding="utf-8")
    linux_target = WorkerTarget(
        adapter="chatterbox",
        model_id="chatterbox",
        checkpoint_id="v3",
        revision_id="r1",
        files_dir=tmp_path / "files",
        device="cuda:0",
        pack="chatterbox",
        pack_dir=linux_pack_dir,
    )
    l_cmd, l_env = resolve_worker_command(linux_target, os_name="linux")
    assert l_cmd == [str(linux_py), "-m", "skald_worker", "--adapter", "chatterbox"]
    assert "PYTHONPATH" not in l_env
    assert "PYTHONHOME" not in l_env
    assert "UV_CACHE_DIR" not in l_env
    assert l_env["SKALD_TEST_KEEP"] == "kept"

    win_pack_dir = tmp_path / "pack-win"
    win_py = win_pack_dir / "Scripts" / "python.exe"
    win_py.parent.mkdir(parents=True)
    win_py.write_text("", encoding="utf-8")
    win_target = WorkerTarget(
        adapter="qwen3",
        model_id="qwen3",
        checkpoint_id="1.7b",
        revision_id="r1",
        files_dir=tmp_path / "files",
        device="cuda:0",
        pack="qwen3",
        pack_dir=win_pack_dir,
    )
    w_cmd, w_env = resolve_worker_command(win_target, os_name="windows")
    assert w_cmd == [str(win_py), "-m", "skald_worker", "--adapter", "qwen3"]
    assert "PYTHONPATH" not in w_env
    assert "UV_CACHE_DIR" not in w_env
    for env in (dev_env, frozen_env, l_env, w_env):
        assert env["HF_HUB_OFFLINE"] == env["TRANSFORMERS_OFFLINE"] == "1"

    # Resolving via PackManager lockfile and pack.json metadata
    packs_src = tmp_path / "packs_src"
    locks_dir = packs_src / "mypack" / "locks"
    locks_dir.mkdir(parents=True)
    lock_file = locks_dir / "linux-cpu.txt"
    lock_file.write_text(
        "# skald-backend: cpu\n# skald-required-bytes: 1000\nnumpy==2.5.4\n",
        encoding="utf-8",
    )
    pm = PackManager(storage_dir=tmp_path / "storage", packs_source_dir=packs_src)
    from skald_core.packs.manager import parse_lockfile

    lock_info = parse_lockfile(lock_file)
    resolved_dir = pm.pack_dir_for("mypack", lock_info, os_name="linux")
    pack_py = resolved_dir / "bin" / "python"
    pack_py.parent.mkdir(parents=True)
    pack_py.write_text("", encoding="utf-8")
    meta = PackMetadata(
        family="mypack",
        os="linux",
        accel="cpu",
        backend="cpu",
        lock_sha256=lock_info.sha256,
        lock_hash8=lock_info.hash8,
        packages=["numpy"],
        base_python_dir=str(tmp_path / "py"),
        python_version="3.12.16",
        uv_version="0.13.8",
        created_at="2026-12-12T00:00:00Z",
    )
    (resolved_dir / PACK_META_FILENAME).write_text(meta.model_dump_json(), encoding="utf-8")

    pm_target = WorkerTarget(
        adapter="mypack",
        model_id="mypack",
        checkpoint_id="cp1",
        revision_id="r1",
        files_dir=tmp_path / "files",
        device="cpu",
        pack="mypack",
    )
    pm_cmd, _ = resolve_worker_command(pm_target, pack_manager=pm, os_name="linux")
    assert pm_cmd == [str(pack_py), "-m", "skald_worker", "--adapter", "mypack"]

    # Missing pack fails cleanly with adapter_unavailable
    missing_target = WorkerTarget(
        adapter="missing",
        model_id="missing",
        checkpoint_id="cp1",
        revision_id="r1",
        files_dir=tmp_path / "files",
        device="cpu",
        pack="missing",
    )
    with pytest.raises(SkaldError) as exc_info:
        resolve_worker_command(missing_target, pack_manager=pm, os_name="linux")
    assert exc_info.value.kind == "adapter_unavailable"


@pytest.mark.timeout(30)
def test_core_main_worker_flag_and_lazy_import() -> None:
    # --version must never import skald_worker
    probe_script = (
        "import io, contextlib, sys; "
        "from skald_core.__main__ import main; "
        "buf = io.StringIO(); "
        "\nwith contextlib.redirect_stdout(buf):\n"
        "    rc = main(['--version'])\n"
        "assert rc == 0; "
        "assert 'skald_worker' not in sys.modules, list(sys.modules)"
    )
    probe = subprocess.run(
        [sys.executable, "-c", probe_script],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    assert probe.returncode == 0, probe.stderr

    # Missing worker name exits 2
    bad = subprocess.run(
        [sys.executable, "-m", "skald_core", "--worker"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode == 2

    # --worker fake --check writes JSON to stderr and nothing to stdout
    chk = subprocess.run(
        [sys.executable, "-m", "skald_core", "--worker", "fake", "--check"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk.returncode == 0, chk.stderr
    assert chk.stdout == ""
    assert json.loads(chk.stderr.strip().splitlines()[-1])["adapter"] == "fake"

    # --worker fake speaks JSON-RPC over stdio
    reqs = (
        '{"jsonrpc":"2.0","id":1,"method":"worker.hello"}\n'
        '{"jsonrpc":"2.0","id":2,"method":"worker.shutdown"}\n'
    )
    rpc = subprocess.run(
        [sys.executable, "-m", "skald_core", "--worker", "fake"],
        input=reqs,
        capture_output=True,
        text=True,
        check=False,
    )
    assert rpc.returncode == 0, rpc.stderr
    lines = [json.loads(line) for line in rpc.stdout.splitlines() if line]
    assert lines[0]["id"] == 1
    assert lines[0]["result"]["adapter"] == "fake"
    assert lines[1] == {"jsonrpc": "2.0", "id": 2, "result": {"ok": True}}


@pytest.mark.timeout(30)
def test_warm_reuse_voices_design_and_log_forwarding(
    tmp_path: Path,
    job_manager: JobManager,
    notifier: _RecordingNotifier,
    caplog: pytest.LogCaptureFixture,
) -> None:
    target = _fake_target(tmp_path)
    out1 = tmp_path / "one.wav"
    out2 = tmp_path / "two.wav"
    design_wav = tmp_path / "design.wav"
    voice = VoiceSpec.model_validate({"kind": "preset", "id": "fake_narrator"})

    with WorkerManager() as wm:
        with caplog.at_level(logging.INFO, logger="skald_core.workers.manager"):
            info = wm.load(target)
        assert info.hello["adapter"] == "fake"
        assert info.load["ok"] is True
        pid1 = info.pid
        assert any("[worker:fake]" in rec.getMessage() for rec in caplog.records)

        voices = wm.voices(target)
        assert any(v["id"] == "fake_narrator" for v in voices)
        assert wm.active_pids() == {target: pid1}

        res1 = wm.synthesize(
            target,
            text="First warm synthesis sentence.",
            language="en",
            voice=voice,
            out_path=out1,
            seed=1,
        )
        assert res1["sample_rate"] == 24000
        _assert_valid_wav(out1)
        assert wm.active_pids() == {target: pid1}

        def run_second_and_design(ctx: JobContext) -> dict[str, Any]:
            r2 = wm.synthesize(
                target,
                text="Second warm synthesis sentence.",
                language="en",
                voice={"kind": "preset", "id": "fake_alice"},
                params={"fake_mode": "stdout_noise"},
                out_path=out2,
                seed=2,
                ctx=ctx,
            )
            d = wm.design_sample(
                target,
                description="Warm calm storyteller",
                sample_text="Designing a voice sample.",
                language="en",
                out_path=design_wav,
                seed=3,
                ctx=ctx,
            )
            return {"r2": r2, "design": d}

        jid = job_manager.submit("test.warm", run_second_and_design)
        fin = notifier.wait_finished(jid)
        assert fin["status"] == "succeeded", fin
        assert wm.active_pids() == {target: pid1}
        _assert_valid_wav(out2)
        _assert_valid_wav(design_wav)

        logs = notifier.logs_for(jid)
        assert any("fake stdout noise via print" in entry["message"] for entry in logs)

    _wait_pid_gone(pid1)


@pytest.mark.timeout(30)
def test_kill_mid_call_restarts_once_and_succeeds(tmp_path: Path) -> None:
    target = _fake_target(tmp_path)
    out_wav = tmp_path / "recovered.wav"
    spawns = 0

    def counting_resolver(t: WorkerTarget) -> tuple[list[str], dict[str, str]]:
        nonlocal spawns
        spawns += 1
        return resolve_worker_command(t)

    with WorkerManager(command_resolver=counting_resolver) as wm:
        pid1 = wm.load(target).pid
        result_box: dict[str, Any] = {}
        error_box: list[BaseException] = []

        def run_synth() -> None:
            try:
                result_box["res"] = wm.synthesize(
                    target,
                    text="Keep going after crash.",
                    language="en",
                    voice={"kind": "preset", "id": "fake_narrator"},
                    params={"delay_s": 0.6},
                    out_path=out_wav,
                    seed=7,
                )
            except BaseException as exc:
                error_box.append(exc)

        thread = threading.Thread(target=run_synth)
        thread.start()
        time.sleep(0.2)
        psutil.Process(pid1).kill()
        thread.join(timeout=15.0)
        assert not thread.is_alive()
        assert not error_box, error_box
        assert result_box["res"]["sample_rate"] == 24000
        _assert_valid_wav(out_wav)
        assert spawns == 2

        pids = wm.active_pids()
        assert target in pids
        assert pids[target] != pid1
        pid2 = pids[target]

    _wait_pid_gone(pid1)
    _wait_pid_gone(pid2)


@pytest.mark.timeout(30)
def test_crash_twice_raises_worker_crashed_with_stderr_tail(tmp_path: Path) -> None:
    target = _fake_target(tmp_path)
    crash_wav = tmp_path / "crash.wav"
    ok_wav = tmp_path / "after_crash.wav"
    spawns = 0

    def counting_resolver(t: WorkerTarget) -> tuple[list[str], dict[str, str]]:
        nonlocal spawns
        spawns += 1
        return resolve_worker_command(t)

    with WorkerManager(command_resolver=counting_resolver) as wm:
        with pytest.raises(SkaldError) as exc_info:
            wm.synthesize(
                target,
                text="Crash twice.",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                params={"fake_mode": "crash"},
                out_path=crash_wav,
                seed=1,
            )
        err = exc_info.value
        assert err.kind == "worker_crashed"
        assert err.details["exit_code"] == 3
        assert isinstance(err.details["stderr_tail"], list)
        assert len(err.details["stderr_tail"]) > 0
        assert not crash_wav.exists()
        assert wm.active_pids() == {}
        assert spawns == 2

        # Next call lazily respawns and succeeds
        res = wm.synthesize(
            target,
            text="Recovered cleanly.",
            language="en",
            voice={"kind": "preset", "id": "fake_narrator"},
            out_path=ok_wav,
            seed=2,
        )
        assert res["sample_rate"] == 24000
        assert spawns == 3
        _assert_valid_wav(ok_wav)


@pytest.mark.timeout(30)
def test_hang_triggers_timeout_without_retry_and_cleans_temp_wav(tmp_path: Path) -> None:
    target = _fake_target(tmp_path)
    hang_wav = tmp_path / "hang [1].wav"
    stale_tmp = tmp_path / f".{hang_wav.stem}.deadbeef.tmp.wav"
    stale_tmp.write_bytes(b"partial")
    siblings = [
        tmp_path / "other.wav",
        tmp_path / ".other.deadbeef.tmp.wav",
        tmp_path / f".{hang_wav.stem}.keep.wav",
        tmp_path / f".{hang_wav.stem}..tmp.wav",
    ]
    for sib in siblings:
        sib.write_bytes(b"keep")
    ok_wav = tmp_path / "after_timeout.wav"
    spawns = 0

    def counting_resolver(t: WorkerTarget) -> tuple[list[str], dict[str, str]]:
        nonlocal spawns
        spawns += 1
        return resolve_worker_command(t)

    with WorkerManager(synthesize_timeout_s=0.45, command_resolver=counting_resolver) as wm:
        pid1 = wm.load(target).pid
        assert spawns == 1
        t0 = time.monotonic()
        with pytest.raises(SkaldError) as exc_info:
            wm.synthesize(
                target,
                text="Hang forever.",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                params={"fake_mode": "hang"},
                out_path=hang_wav,
                seed=1,
            )
        elapsed = time.monotonic() - t0
        assert exc_info.value.kind == "timeout"
        assert elapsed < 1.8, f"Elapsed {elapsed:.2f}s suggests unexpected retry"
        assert spawns == 1
        _wait_pid_gone(pid1)
        assert not stale_tmp.exists()
        assert not hang_wav.exists()
        for sib in siblings:
            assert sib.exists(), f"Sibling file was deleted: {sib.name}"
        assert wm.active_pids() == {}

        res = wm.synthesize(
            target,
            text="Fresh worker after timeout.",
            language="en",
            voice={"kind": "preset", "id": "fake_narrator"},
            out_path=ok_wav,
            seed=2,
        )
        assert res["sample_rate"] == 24000
        assert spawns == 2
        _assert_valid_wav(ok_wav)


@pytest.mark.timeout(30)
def test_synthesize_batch_order_errors_and_timeout_cleanup(tmp_path: Path) -> None:
    target = _fake_target(tmp_path)
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    def item(name: str, text: str, **extra: Any) -> dict[str, Any]:
        voice = {"kind": "preset", "id": "fake_narrator"}
        return {
            "text": text,
            "language": "en",
            "voice": voice,
            "out_path": out_dir / name,
            **extra,
        }

    with WorkerManager(synthesize_timeout_s=1.5) as wm:
        assert wm.load(target).load["max_batch"] == 4
        results = wm.synthesize_batch(
            target,
            [
                item("a.wav", "A much longer first sentence, with many words in it."),
                item("b.wav", "B."),
            ],
        )
        assert results[0]["duration_s"] > results[1]["duration_s"]
        assert {p.name for p in out_dir.iterdir()} == {"a.wav", "b.wav"}

        with pytest.raises(SkaldError) as exc_info:
            wm.synthesize_batch(
                target,
                [item("c.wav", "Fine."), item("d.wav", "Fails.", params={"fake_mode": "fail"})],
            )
        assert exc_info.value.kind == "internal"

        # A killed batch leaves no temp file of any item.
        for name in ("c", "d"):
            (out_dir / f".{name}.deadbeef.tmp.wav").write_bytes(b"partial")
        with pytest.raises(SkaldError) as exc_info:
            wm.synthesize_batch(
                target,
                [item("c.wav", "Fine."), item("d.wav", "Hangs.", params={"fake_mode": "hang"})],
            )
        assert exc_info.value.kind == "timeout"
        assert wm.active_pids() == {}
    assert {p.name for p in out_dir.iterdir()} == {"a.wav", "b.wav"}


@pytest.mark.timeout(30)
def test_cancel_mid_call_kills_worker_cleans_tmp_wav_and_unregister_keeps_warm(
    tmp_path: Path,
    job_manager: JobManager,
    notifier: _RecordingNotifier,
) -> None:
    target = _fake_target(tmp_path)
    cancel_wav = tmp_path / "cancelled.wav"
    matching_tmp = tmp_path / f".{cancel_wav.stem}.1234abcd.tmp.wav"
    unrelated_tmp = tmp_path / ".other.1234abcd.tmp.wav"
    matching_tmp.write_bytes(b"partial")
    unrelated_tmp.write_bytes(b"keep")
    ok_wav = tmp_path / "next_ok.wav"

    with WorkerManager() as wm:
        pid1 = wm.load(target).pid
        in_synth = threading.Event()

        def long_job(ctx: JobContext) -> dict[str, Any]:
            in_synth.set()
            return wm.synthesize(
                target,
                text="Long synthesis to cancel.",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                params={"delay_s": 10.0},
                out_path=cancel_wav,
                seed=1,
                ctx=ctx,
            )

        jid = job_manager.submit("test.cancel", long_job)
        assert in_synth.wait(timeout=3.0)
        time.sleep(0.2)
        job_manager.cancel(jid)

        fin = notifier.wait_finished(jid)
        assert fin["status"] == "cancelled", fin
        _wait_pid_gone(pid1)
        assert not matching_tmp.exists()
        assert not cancel_wav.exists()
        assert unrelated_tmp.is_file()
        assert wm.active_pids() == {}

        # Next call lazily respawns
        jid2 = job_manager.submit(
            "test.after_cancel",
            lambda ctx: wm.synthesize(
                target,
                text="After cancel.",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                out_path=ok_wav,
                seed=2,
                ctx=ctx,
            ),
        )
        fin2 = notifier.wait_finished(jid2)
        assert fin2["status"] == "succeeded", fin2
        _assert_valid_wav(ok_wav)
        warm_pid = wm.active_pids()[target]

        # Cancelling a follow-up pause/checkpoint in a job after its worker call returned
        # must NOT kill the warm worker because unregister_subprocess detached it.
        after_call = threading.Event()

        def job_with_late_cancel(ctx: JobContext) -> dict[str, Any]:
            res = wm.synthesize(
                target,
                text="Quick call.",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                out_path=tmp_path / "quick.wav",
                seed=3,
                ctx=ctx,
            )
            after_call.set()
            time.sleep(0.3)
            ctx.checkpoint()
            return res

        jid3 = job_manager.submit("test.late_cancel", job_with_late_cancel)
        assert after_call.wait(timeout=5.0)
        job_manager.cancel(jid3)
        fin3 = notifier.wait_finished(jid3)
        assert fin3["status"] == "cancelled"
        assert wm.active_pids() == {target: warm_pid}


@pytest.mark.timeout(30)
def test_idle_unload_timer_and_patched_clock_and_busy_call_safety(tmp_path: Path) -> None:
    target = _fake_target(tmp_path)

    # Short real idle timer unloads warm worker cleanly
    with WorkerManager(idle_timeout_s=0.25) as wm_short:
        pid1 = wm_short.load(target).pid
        assert wm_short.active_pids() == {target: pid1}
        _wait_pid_gone(pid1, timeout=3.0)
        assert wm_short.active_pids() == {}
        pid2 = wm_short.load(target).pid
        assert pid2 != pid1

    # Patched clock test with default-length 300s idle timeout
    now = [1000.0]
    with WorkerManager(idle_timeout_s=300.0, time_fn=lambda: now[0]) as wm_clock:
        pid_c = wm_clock.load(target).pid
        now[0] += 299.0
        assert wm_clock.unload_idle() == 0
        assert wm_clock.active_pids() == {target: pid_c}

        now[0] += 2.0
        assert wm_clock.unload_idle() == 1
        _wait_pid_gone(pid_c)
        assert wm_clock.active_pids() == {}

    # A busy call longer than idle_timeout_s is not killed mid-call
    with WorkerManager(idle_timeout_s=0.2) as wm_busy:
        pid_b = wm_busy.load(target).pid
        out_busy = tmp_path / "busy.wav"
        wm_busy.synthesize(
            target,
            text="Busy longer than idle timeout.",
            language="en",
            voice={"kind": "preset", "id": "fake_narrator"},
            params={"delay_s": 0.45},
            out_path=out_busy,
            seed=1,
        )
        _assert_valid_wav(out_busy)
        assert wm_busy.active_pids() == {target: pid_b}
        _wait_pid_gone(pid_b, timeout=3.0)


@pytest.mark.timeout(30)
def test_switching_revision_checkpoint_or_model_shuts_down_previous_worker(tmp_path: Path) -> None:
    t1 = _fake_target(tmp_path, model_id="m1", checkpoint_id="c1", revision_id="r1")
    t2 = _fake_target(tmp_path, model_id="m1", checkpoint_id="c1", revision_id="r2")
    t3 = _fake_target(tmp_path, model_id="m1", checkpoint_id="c2", revision_id="r2")
    t4 = _fake_target(tmp_path, model_id="m2", checkpoint_id="c2", revision_id="r2")

    with WorkerManager(max_workers=1) as wm:
        p1 = wm.load(t1).pid
        assert wm.active_pids() == {t1: p1}

        p2 = wm.load(t2).pid
        assert p2 != p1
        _wait_pid_gone(p1)
        assert wm.active_pids() == {t2: p2}

        p3 = wm.load(t3).pid
        assert p3 != p2
        _wait_pid_gone(p2)
        assert wm.active_pids() == {t3: p3}

        p4 = wm.load(t4).pid
        assert p4 != p3
        _wait_pid_gone(p3)
        assert wm.active_pids() == {t4: p4}


def _custom_worker_script(body: str) -> str:
    return (
        "import os, sys\n"
        "from skald_worker.adapters.fake import FakeAdapter\n"
        "from skald_worker.protocol import (\n"
        "    WorkerError,\n"
        "    WorkerRpcServer,\n"
        "    protect_stdin,\n"
        "    protect_stdout,\n"
        ")\n" + body + "\n"
        "rpc_in = os.fdopen(protect_stdin(), 'rb')\n"
        "rpc_out = os.fdopen(protect_stdout(), 'wb', buffering=0)\n"
        "try:\n"
        "    WorkerRpcServer(adapter=_CustomAdapter(), stdin=rpc_in, stdout=rpc_out).serve()\n"
        "finally:\n"
        "    rpc_in.close()\n"
        "    rpc_out.close()\n"
    )


@pytest.mark.timeout(30)
def test_stderr_flood_does_not_deadlock_and_keeps_200_line_tail(tmp_path: Path) -> None:
    script = _custom_worker_script(
        "class _CustomAdapter(FakeAdapter):\n"
        "    def synthesize(self, *, text, language, voice, params, seed):\n"
        "        if text == 'FLOOD':\n"
        "            for i in range(2500):\n"
        "                sys.stderr.write(f'flood line {i:04d} ' + ('x' * 90) + '\\n')\n"
        "            sys.stderr.flush()\n"
        "            return super().synthesize(\n"
        "                text='Flood done.',\n"
        "                language=language,\n"
        "                voice=voice,\n"
        "                params=params,\n"
        "                seed=seed,\n"
        "            )\n"
        "        if text == 'CRASH_AFTER_FLOOD':\n"
        "            for i in range(250):\n"
        "                sys.stderr.write(f'tail-line-{i:04d}\\n')\n"
        "            sys.stderr.flush()\n"
        "            os._exit(7)\n"
        "        return super().synthesize(\n"
        "            text=text, language=language, voice=voice, params=params, seed=seed\n"
        "        )\n"
    )
    target = _fake_target(tmp_path)
    out_flood = tmp_path / "flood.wav"

    def resolve_custom(_t: WorkerTarget) -> tuple[list[str], dict[str, str]]:
        return ([sys.executable, "-c", script], dict(os.environ))

    with WorkerManager(command_resolver=resolve_custom) as wm:
        res = wm.synthesize(
            target,
            text="FLOOD",
            language="en",
            voice={"kind": "preset", "id": "fake_narrator"},
            out_path=out_flood,
            seed=1,
        )
        assert res["sample_rate"] == 24000
        _assert_valid_wav(out_flood)

        with pytest.raises(SkaldError) as exc_info:
            wm.synthesize(
                target,
                text="CRASH_AFTER_FLOOD",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                out_path=tmp_path / "crash.wav",
                seed=2,
            )
        err = exc_info.value
        assert err.kind == "worker_crashed"
        tail = err.details["stderr_tail"]
        assert len(tail) == STDERR_TAIL_LINES
        assert tail[-1] == "tail-line-0249"
        assert tail[0] == "tail-line-0050"


@pytest.mark.timeout(30)
def test_oom_error_passthrough_and_stderr_crash_mapping(tmp_path: Path) -> None:
    script = _custom_worker_script(
        "class _CustomAdapter(FakeAdapter):\n"
        "    def synthesize(self, *, text, language, voice, params, seed):\n"
        "        if text == 'RPC_OOM':\n"
        "            raise WorkerError(\n"
        "                'out_of_memory',\n"
        "                'CUDA OOM from adapter',\n"
        "                details={'mb': 4096},\n"
        "                hint='Custom adapter hint',\n"
        "            )\n"
        "        if text == 'CRASH_CUDA_OOM':\n"
        "            sys.stderr.write(\n"
        "                'RuntimeError: CUDA out of memory. Tried to allocate 2.00 GiB\\n'\n"
        "            )\n"
        "            sys.stderr.flush()\n"
        "            os._exit(9)\n"
        "        if text == 'CRASH_OOM_CLASS':\n"
        "            sys.stderr.write('torch.OutOfMemoryError: out of memory\\n')\n"
        "            sys.stderr.flush()\n"
        "            os._exit(11)\n"
        "        return super().synthesize(\n"
        "            text=text, language=language, voice=voice, params=params, seed=seed\n"
        "        )\n"
    )
    target = _fake_target(tmp_path)

    def resolve_custom(_t: WorkerTarget) -> tuple[list[str], dict[str, str]]:
        return ([sys.executable, "-c", script], dict(os.environ))

    with WorkerManager(command_resolver=resolve_custom) as wm:
        pid1 = wm.load(target).pid
        with pytest.raises(SkaldError) as rpc_oom:
            wm.synthesize(
                target,
                text="RPC_OOM",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                out_path=tmp_path / "rpc_oom.wav",
                seed=1,
            )
        assert rpc_oom.value.kind == "out_of_memory"
        assert rpc_oom.value.message == "CUDA OOM from adapter"
        assert rpc_oom.value.details == {"mb": 4096}
        assert rpc_oom.value.hint == "Custom adapter hint"
        assert wm.active_pids() == {target: pid1}

        with pytest.raises(SkaldError) as crash_oom_1:
            wm.synthesize(
                target,
                text="CRASH_CUDA_OOM",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                out_path=tmp_path / "crash_oom1.wav",
                seed=2,
            )
        assert crash_oom_1.value.kind == "out_of_memory"
        assert crash_oom_1.value.hint == OOM_HINT
        assert crash_oom_1.value.details["exit_code"] == 9
        _wait_pid_gone(pid1)

        with pytest.raises(SkaldError) as crash_oom_2:
            wm.synthesize(
                target,
                text="CRASH_OOM_CLASS",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                out_path=tmp_path / "crash_oom2.wav",
                seed=3,
            )
        assert crash_oom_2.value.kind == "out_of_memory"
        assert crash_oom_2.value.hint == OOM_HINT
        assert crash_oom_2.value.details["exit_code"] == 11


def test_windows_create_no_window_and_pre_cancelled_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io
    import platform

    from skald_core.workers import manager as wm_mod

    seen_flags: list[int] = []

    class _FakePopen:
        pid = 999999
        returncode = 0

        def __init__(self, _cmd: Any, **kwargs: Any) -> None:
            seen_flags.append(int(kwargs["creationflags"]))
            self.stdin = io.BytesIO()
            self.stdout = io.BytesIO(b"")
            self.stderr = io.BytesIO(b"")

        def poll(self) -> int:
            return 0

        def wait(self, timeout: float | None = None) -> int:
            del timeout
            return 0

    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setattr(wm_mod.subprocess, "Popen", _FakePopen)
    monkeypatch.setattr(wm_mod, "_capture_process", lambda _p: None)
    monkeypatch.setattr(wm_mod, "_kill_process_tree", lambda _p, _c: None)

    proc = wm_mod._WorkerProcess("fake", ["python"], {})
    proc.kill_and_close()
    assert seen_flags == [wm_mod._CREATE_NO_WINDOW]

    class _CancelledCtx:
        job_id = "j_cancelled"
        cancelled = True

        def checkpoint(self) -> None:
            raise JobCancelled(self.job_id)

    target = _fake_target(tmp_path)
    with WorkerManager() as wm:
        with pytest.raises(JobCancelled):
            wm.synthesize(
                target,
                text="Never spawned.",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                out_path=tmp_path / "never.wav",
                ctx=_CancelledCtx(),  # type: ignore[arg-type]
            )
        assert wm.active_pids() == {}


@pytest.mark.timeout(30)
def test_thread_safety_same_worker_and_multi_worker(tmp_path: Path) -> None:
    t_a = _fake_target(tmp_path, model_id="m_a")
    t_b = _fake_target(tmp_path, model_id="m_b")

    # Concurrent calls to same target serialize onto one warm PID
    with WorkerManager(max_workers=1) as wm1:
        pid_a = wm1.load(t_a).pid
        errs: list[BaseException] = []
        outs = [tmp_path / "c1.wav", tmp_path / "c2.wav"]

        def run_call(idx: int, tgt: WorkerTarget) -> None:
            try:
                wm1.synthesize(
                    tgt,
                    text=f"Concurrent call {idx}.",
                    language="en",
                    voice={"kind": "preset", "id": "fake_narrator"},
                    params={"delay_s": 0.15},
                    out_path=outs[idx],
                    seed=idx,
                )
            except BaseException as exc:
                errs.append(exc)

        th1 = threading.Thread(target=run_call, args=(0, t_a))
        th2 = threading.Thread(target=run_call, args=(1, t_a))
        th1.start()
        th2.start()
        th1.join(timeout=15.0)
        th2.join(timeout=15.0)
        assert not errs, errs
        _assert_valid_wav(outs[0])
        _assert_valid_wav(outs[1])
        assert wm1.active_pids() == {t_a: pid_a}

        # Concurrent calls to different targets with max_workers=1 both succeed cleanly
        outs_diff = [tmp_path / "d1.wav", tmp_path / "d2.wav"]
        errs2: list[BaseException] = []

        def run_diff(idx: int, tgt: WorkerTarget) -> None:
            try:
                wm1.synthesize(
                    tgt,
                    text=f"Different target {idx}.",
                    language="en",
                    voice={"kind": "preset", "id": "fake_narrator"},
                    params={"delay_s": 0.1},
                    out_path=outs_diff[idx],
                    seed=idx,
                )
            except BaseException as exc:
                errs2.append(exc)

        td1 = threading.Thread(target=run_diff, args=(0, t_a))
        td2 = threading.Thread(target=run_diff, args=(1, t_b))
        td1.start()
        td2.start()
        td1.join(timeout=15.0)
        td2.join(timeout=15.0)
        assert not errs2, errs2
        _assert_valid_wav(outs_diff[0])
        _assert_valid_wav(outs_diff[1])
        assert len(wm1.active_pids()) == 1

    # max_workers=2 keeps both workers warm simultaneously
    with WorkerManager(max_workers=2) as wm2:
        pa = wm2.load(t_a).pid
        pb = wm2.load(t_b).pid
        assert pa != pb
        assert wm2.active_pids() == {t_a: pa, t_b: pb}
    _wait_pid_gone(pa)
    _wait_pid_gone(pb)


@pytest.mark.timeout(30)
def test_failed_load_cleans_up_unloaded_worker(tmp_path: Path) -> None:
    bad_target = _fake_target(tmp_path, device="cuda:99")
    before_children = {p.pid for p in psutil.Process().children(recursive=True)}

    with WorkerManager() as wm:
        with pytest.raises(SkaldError) as exc_info:
            wm.load(bad_target)
        assert exc_info.value.kind == "adapter_unavailable"
        assert wm.active_pids() == {}

    after_children = {p.pid for p in psutil.Process().children(recursive=True)}
    new_children = after_children - before_children
    for pid in new_children:
        _wait_pid_gone(pid)


@pytest.mark.timeout(30)
def test_shutdown_during_active_call_waits_and_cleans_up_worker(tmp_path: Path) -> None:
    target = _fake_target(tmp_path)
    out_wav = tmp_path / "during_shutdown.wav"
    wm = WorkerManager()
    pid1 = wm.load(target).pid

    errs: list[BaseException] = []
    res_box: dict[str, Any] = {}

    def run_slow() -> None:
        try:
            res_box["res"] = wm.synthesize(
                target,
                text="Finish before shutdown completes.",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                params={"delay_s": 0.4},
                out_path=out_wav,
                seed=5,
            )
        except BaseException as exc:
            errs.append(exc)

    th = threading.Thread(target=run_slow)
    th.start()
    time.sleep(0.1)
    wm.shutdown(timeout_s=5.0)
    th.join(timeout=5.0)

    assert not th.is_alive()
    assert not errs, errs
    assert res_box["res"]["sample_rate"] == 24000
    _assert_valid_wav(out_wav)
    assert wm.active_pids() == {}
    _wait_pid_gone(pid1)


@pytest.mark.timeout(30)
def test_stderr_tail_capped_at_8kb(tmp_path: Path) -> None:
    script = _custom_worker_script(
        "class _CustomAdapter(FakeAdapter):\n"
        "    def synthesize(self, *, text, language, voice, params, seed):\n"
        "        if text == 'MANY_LONG_LINES':\n"
        "            for i in range(60):\n"
        "                sys.stderr.write(f'long-{i:03d}-' + ('a' * 400) + '\\n')\n"
        "            sys.stderr.flush()\n"
        "            os._exit(9)\n"
        "        if text == 'SINGLE_HUGE_LINE':\n"
        "            sys.stderr.write('H' * 16000 + 'ENDMARK\\n')\n"
        "            sys.stderr.flush()\n"
        "            os._exit(10)\n"
        "        return super().synthesize(\n"
        "            text=text, language=language, voice=voice, params=params, seed=seed\n"
        "        )\n"
    )
    target = _fake_target(tmp_path)

    def resolve_custom(_t: WorkerTarget) -> tuple[list[str], dict[str, str]]:
        return ([sys.executable, "-c", script], dict(os.environ))

    with WorkerManager(command_resolver=resolve_custom) as wm:
        with pytest.raises(SkaldError) as exc_many:
            wm.synthesize(
                target,
                text="MANY_LONG_LINES",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                out_path=tmp_path / "many.wav",
                seed=1,
            )
        tail_many = exc_many.value.details["stderr_tail"]
        bytes_many = sum(len(line.encode("utf-8")) for line in tail_many)
        assert bytes_many <= STDERR_TAIL_MAX_BYTES
        assert tail_many[-1].startswith("long-059-")
        assert not any(line.startswith("long-000-") for line in tail_many)

        with pytest.raises(SkaldError) as exc_huge:
            wm.synthesize(
                target,
                text="SINGLE_HUGE_LINE",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                out_path=tmp_path / "huge.wav",
                seed=2,
            )
        tail_huge = exc_huge.value.details["stderr_tail"]
        bytes_huge = sum(len(line.encode("utf-8")) for line in tail_huge)
        assert bytes_huge <= STDERR_TAIL_MAX_BYTES
        assert tail_huge[-1].endswith("ENDMARK")


@pytest.mark.timeout(30)
def test_shutdown_during_in_flight_call_raises_skald_error(tmp_path: Path) -> None:
    target = _fake_target(tmp_path)
    out_wav = tmp_path / "shutdown_abort.wav"
    wm = WorkerManager()
    pid1 = wm.load(target).pid

    errors: list[BaseException] = []

    def run_very_slow() -> None:
        try:
            wm.synthesize(
                target,
                text="Block until shutdown kills worker.",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                params={"delay_s": 10.0},
                out_path=out_wav,
                seed=1,
            )
        except BaseException as exc:
            errors.append(exc)

    th = threading.Thread(target=run_very_slow)
    th.start()
    time.sleep(0.15)
    wm.shutdown(timeout_s=0.1)
    th.join(timeout=5.0)

    assert not th.is_alive()
    assert len(errors) == 1
    assert isinstance(errors[0], SkaldError)
    assert errors[0].kind == "adapter_unavailable"
    assert "shut down" in errors[0].message.lower()
    assert wm.active_pids() == {}
    _wait_pid_gone(pid1)

    # Calls after shutdown also raise SkaldError (not RuntimeError).
    with pytest.raises(SkaldError) as post_exc:
        wm.load(target)
    assert post_exc.value.kind == "adapter_unavailable"


@pytest.mark.timeout(30)
def test_job_cancelled_during_shutdown_reports_cancelled(
    tmp_path: Path,
    job_manager: JobManager,
    notifier: _RecordingNotifier,
) -> None:
    target = _fake_target(tmp_path)
    out_wav = tmp_path / "cancel_during_shutdown.wav"
    wm = WorkerManager()
    pid1 = wm.load(target).pid
    in_synth = threading.Event()
    caught: list[BaseException] = []

    def run_job(ctx: JobContext) -> dict[str, Any]:
        in_synth.set()
        try:
            return wm.synthesize(
                target,
                text="Cancelled while shutting down.",
                language="en",
                voice={"kind": "preset", "id": "fake_narrator"},
                params={"delay_s": 10.0},
                out_path=out_wav,
                seed=1,
                ctx=ctx,
            )
        except BaseException as exc:
            caught.append(exc)
            raise

    jid = job_manager.submit("test.cancel_shutdown", run_job)
    assert in_synth.wait(timeout=5.0)
    time.sleep(0.15)

    shutdown_thread = threading.Thread(target=lambda: wm.shutdown(timeout_s=0.3))
    shutdown_thread.start()
    time.sleep(0.05)
    job_manager.cancel(jid)

    shutdown_thread.join(timeout=5.0)
    fin = notifier.wait_finished(jid, timeout=5.0)
    assert not shutdown_thread.is_alive()
    assert len(caught) == 1
    assert isinstance(caught[0], JobCancelled)
    assert fin["status"] == "cancelled"
    assert wm.active_pids() == {}
    _wait_pid_gone(pid1)
