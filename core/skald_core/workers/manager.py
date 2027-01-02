"""Worker process manager: command resolution, warm pooling, timeouts, crash retry, OOM, cancel."""

from __future__ import annotations

import json
import logging
import os
import platform
import queue
import re
import subprocess
import sys
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast, get_args

import psutil  # type: ignore[import-untyped]
from pydantic import BaseModel

from skald_core.jobs.manager import (
    JobCancelled,
    JobContext,
    _capture_process,
    _kill_process_tree,
)
from skald_core.packs.manager import (
    OFFLINE_ENV,
    PackManager,
    _current_pack_os,
    _pack_python_path,
    build_python_env,
    parse_lockfile,
)
from skald_core.rpc.server import APP_ERROR, SkaldError
from skald_core.schemas import ErrorKind, FitRating

logger = logging.getLogger(__name__)

DEFAULT_LOAD_TIMEOUT_S = 900.0
DEFAULT_SYNTHESIZE_TIMEOUT_S = 300.0
DEFAULT_CALL_TIMEOUT_S = 30.0
DEFAULT_IDLE_TIMEOUT_S = 300.0
STDERR_TAIL_LINES = 200
STDERR_TAIL_MAX_BYTES = 8192
MAX_EXCEPTION_CONTINUATION_LINES = 40
OOM_HINT = "Try a smaller checkpoint or run on CPU"

_CREATE_NO_WINDOW = 0x08000000
_VALID_ERROR_KINDS: frozenset[str] = frozenset(get_args(ErrorKind))
_LOG_RECORD_START_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}|(?:DEBUG|INFO|WARNING|ERROR|CRITICAL):)"
)
_LOG_LEVEL_MAP: dict[str, int] = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
}

WorkerKey = tuple[str, str, str, str, str, str, str, int | None, str | None, str | None]


@dataclass(frozen=True)
class WorkerTarget:
    """Identifies the exact adapter, model revision, checkpoint, device, and pack for a worker."""

    adapter: str
    model_id: str
    checkpoint_id: str
    revision_id: str
    files_dir: Path
    device: str = "cpu"
    dtype: str = "auto"
    threads: int | None = None
    pack: str | None = None
    pack_dir: Path | None = None

    @property
    def key(self) -> WorkerKey:
        norm_files = os.path.normcase(os.path.abspath(self.files_dir))
        norm_pack = (
            os.path.normcase(os.path.abspath(self.pack_dir)) if self.pack_dir is not None else None
        )
        return (
            self.adapter,
            self.model_id,
            self.checkpoint_id,
            self.revision_id,
            norm_files,
            self.device,
            self.dtype,
            self.threads,
            self.pack,
            norm_pack,
        )


@dataclass(frozen=True)
class WorkerLoadInfo:
    """Metadata returned by `WorkerManager.load` from `worker.hello` and `worker.load`."""

    hello: dict[str, Any]
    load: dict[str, Any]
    pid: int


CommandResolver = Callable[[WorkerTarget], tuple[list[str], dict[str, str]]]


class _WorkerTimeoutError(Exception):
    def __init__(self, method: str, timeout_s: float) -> None:
        super().__init__(f"{method} timed out after {timeout_s}s")
        self.method = method
        self.timeout_s = timeout_s


class _WorkerCrashError(Exception):
    def __init__(self, method: str, exit_code: int | None, stderr_tail: list[str]) -> None:
        super().__init__(f"{method} crashed (exit_code={exit_code})")
        self.method = method
        self.exit_code = exit_code
        self.stderr_tail = stderr_tail


def device_from_fit(fit: FitRating | None, *, force_cpu: bool = False) -> str:
    """Resolve the worker `device` argument from a T03.3 `FitRating`."""
    if not force_cpu and fit is not None and fit.tier == "cuda":
        gpu_index = 0 if fit.gpu_index is None else fit.gpu_index
        return f"cuda:{gpu_index}"
    return "cpu"


def resolve_worker_command(
    target: WorkerTarget,
    *,
    pack_manager: PackManager | None = None,
    frozen: bool | None = None,
    executable: str | None = None,
    os_name: str | None = None,
) -> tuple[list[str], dict[str, str]]:
    """Resolve the argv and environment for launching `target`'s worker process."""
    if target.pack is not None:
        target_os = _current_pack_os() if os_name is None else os_name
        accel = "cu12" if target.device.startswith("cuda") else "cpu"
        pm = PackManager() if pack_manager is None else pack_manager
        if target.pack_dir is not None:
            pack_dir = target.pack_dir
        else:
            try:
                lockfile = pm.resolve_lockfile(target.pack, accel=accel, os_name=target_os)
                lock_info = parse_lockfile(lockfile)
                pack_dir = pm.pack_dir_for(target.pack, lock_info, os_name=target_os)
            except SkaldError as exc:
                raise SkaldError(
                    "adapter_unavailable",
                    f"Engine pack for {target.pack!r} ({accel}) is unavailable.",
                    details={"pack": target.pack, "accel": accel, "cause": exc.message},
                    hint="Install or repair the model's engine pack.",
                ) from exc
            meta = pm.read_pack_metadata(pack_dir)
            if meta is None or meta.lock_sha256 != lock_info.sha256:
                raise SkaldError(
                    "adapter_unavailable",
                    f"Engine pack for {target.pack!r} ({accel}) is not installed or is invalid.",
                    details={"pack": target.pack, "accel": accel, "pack_dir": str(pack_dir)},
                    hint="Install or repair the model's engine pack.",
                )

        pack_python = _pack_python_path(pack_dir, target_os)
        if not pack_python.is_file():
            raise SkaldError(
                "adapter_unavailable",
                f"Pack Python executable not found at {pack_python}",
                details={"pack": target.pack, "pack_python": str(pack_python)},
                hint="Repair the model's engine pack.",
            )
        return (
            [str(pack_python), "-m", "skald_worker", "--adapter", target.adapter],
            build_python_env(),
        )

    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    exe = sys.executable if executable is None else executable
    env = {**os.environ, **OFFLINE_ENV}
    if is_frozen:
        return ([exe, "--worker", target.adapter], env)
    return ([exe, "-m", "skald_worker", "--adapter", target.adapter], env)


def _voice_payload(voice: BaseModel | Mapping[str, Any]) -> dict[str, Any]:
    return voice.model_dump(mode="json") if isinstance(voice, BaseModel) else dict(voice)


def _cleanup_tmp_wavs(out_path: Path) -> None:
    parent = out_path.parent
    if not parent.is_dir():
        return
    prefix = f".{out_path.stem}."
    suffix = ".tmp.wav"
    try:
        entries = list(parent.iterdir())
    except OSError:
        return
    for entry in entries:
        name = entry.name
        if (
            name.startswith(prefix)
            and name.endswith(suffix)
            and len(name) > len(prefix) + len(suffix)
            and entry.is_file()
        ):
            for attempt in range(4):
                try:
                    entry.unlink()
                    break
                except FileNotFoundError:
                    break
                except PermissionError:
                    if attempt < 3:
                        time.sleep(0.05)
                except OSError:
                    break


def _is_oom_stderr(stderr_tail: Sequence[str]) -> bool:
    for line in stderr_tail:
        lowered = line.lower()
        if "cuda out of memory" in lowered or "outofmemoryerror" in lowered:
            return True
    return False


def _infer_log_level(line: str) -> str:
    if " ERROR " in line or " CRITICAL " in line or line.startswith(("ERROR:", "CRITICAL:")):
        return "error"
    if " WARNING " in line or line.startswith("WARNING:"):
        return "warning"
    if " DEBUG " in line or line.startswith("DEBUG:"):
        return "debug"
    return "info"


class _WorkerProcess:
    """Manages a single worker subprocess, its stdio threads, and sequential JSON-RPC calls."""

    def __init__(self, adapter: str, cmd: Sequence[str], env: Mapping[str, str]) -> None:
        self.adapter = adapter
        creationflags = (
            getattr(subprocess, "CREATE_NO_WINDOW", _CREATE_NO_WINDOW)
            if platform.system().lower() == "windows"
            else 0
        )
        self.proc: subprocess.Popen[bytes] = subprocess.Popen(
            list(cmd),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=dict(env),
            creationflags=creationflags,
        )
        self._captured: psutil.Process | None = _capture_process(self.proc)
        self._next_id = 1
        self._stdout_queue: queue.Queue[bytes | None] = queue.Queue()
        self._stderr_lock = threading.Lock()
        self._stderr_tail: deque[str] = deque()
        self._stderr_tail_bytes = 0
        self._active_ctx: JobContext | None = None

        self.loaded = False
        self.hello_result: dict[str, Any] = {}
        self.load_result: dict[str, Any] = {}

        self._stdout_thread = threading.Thread(
            target=self._stdout_loop,
            name=f"skald-worker-out-{self.proc.pid}",
            daemon=True,
        )
        self._stderr_thread = threading.Thread(
            target=self._stderr_loop,
            name=f"skald-worker-err-{self.proc.pid}",
            daemon=True,
        )
        self._stdout_thread.start()
        self._stderr_thread.start()

    @property
    def pid(self) -> int:
        return self.proc.pid

    def is_alive(self) -> bool:
        return self.proc.poll() is None

    def set_active_ctx(self, ctx: JobContext | None) -> None:
        with self._stderr_lock:
            self._active_ctx = ctx

    def stderr_tail(self) -> list[str]:
        with self._stderr_lock:
            return list(self._stderr_tail)

    def _stdout_loop(self) -> None:
        pipe = self.proc.stdout
        try:
            if pipe is None:
                return
            while True:
                try:
                    raw = pipe.readline()
                except (OSError, ValueError):
                    break
                if raw == b"":
                    break
                self._stdout_queue.put(raw)
        finally:
            self._stdout_queue.put(None)

    def _stderr_loop(self) -> None:
        pipe = self.proc.stderr
        if pipe is None:
            return
        in_exception = False
        continuation_lines = 0
        while True:
            try:
                raw = pipe.readline()
            except (OSError, ValueError):
                break
            if raw == b"":
                break
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            tail_bytes = line.encode("utf-8")
            if len(tail_bytes) > STDERR_TAIL_MAX_BYTES:
                tail_line = tail_bytes[-STDERR_TAIL_MAX_BYTES:].decode("utf-8", errors="ignore")
                tail_len = len(tail_line.encode("utf-8"))
            else:
                tail_line = line
                tail_len = len(tail_bytes)
            with self._stderr_lock:
                while self._stderr_tail and (
                    len(self._stderr_tail) >= STDERR_TAIL_LINES
                    or self._stderr_tail_bytes + tail_len > STDERR_TAIL_MAX_BYTES
                ):
                    evicted = self._stderr_tail.popleft()
                    self._stderr_tail_bytes -= len(evicted.encode("utf-8"))
                self._stderr_tail.append(tail_line)
                self._stderr_tail_bytes += tail_len
                ctx = self._active_ctx
            if not line:
                continue
            inferred = _infer_log_level(line)
            if inferred == "error" or line.startswith("Traceback (most recent call last):"):
                level = "error"
                in_exception = True
                continuation_lines = 0
            elif _LOG_RECORD_START_RE.match(line) or inferred in {"warning", "debug"}:
                in_exception = False
                continuation_lines = 0
                level = inferred
            elif in_exception:
                if continuation_lines < MAX_EXCEPTION_CONTINUATION_LINES:
                    level = "error"
                    continuation_lines += 1
                else:
                    in_exception = False
                    level = inferred
            else:
                level = inferred
            try:
                if ctx is not None:
                    ctx.log(level, f"[worker:{self.adapter}] {line}")
                else:
                    logger.log(
                        _LOG_LEVEL_MAP.get(level, logging.INFO),
                        "[worker:%s] %s",
                        self.adapter,
                        line,
                    )
            except Exception:
                pass

    def _close_pipes_after_threads(self) -> None:
        for pipe in (self.proc.stdout, self.proc.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except OSError:
                    pass

    def _join_io_threads(self, timeout_s: float = 2.0) -> None:
        if self._stdout_thread is not threading.current_thread():
            self._stdout_thread.join(timeout=timeout_s)
        if self._stderr_thread is not threading.current_thread():
            self._stderr_thread.join(timeout=timeout_s)

    def _collect_crash_info(self) -> tuple[int | None, list[str]]:
        if self.proc.stdin is not None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        if self.proc.poll() is None:
            try:
                self.proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                _kill_process_tree(self.proc, self._captured)
        self._join_io_threads(timeout_s=2.0)
        self._close_pipes_after_threads()
        return self.proc.returncode, self.stderr_tail()

    def terminate_tree(self) -> None:
        _kill_process_tree(self.proc, self._captured)

    def kill_and_close(self) -> list[str]:
        _kill_process_tree(self.proc, self._captured)
        if self.proc.stdin is not None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        self._join_io_threads(timeout_s=2.0)
        self._close_pipes_after_threads()
        self.loaded = False
        return self.stderr_tail()

    def graceful_shutdown(self, call_timeout_s: float) -> None:
        try:
            if self.is_alive():
                if self.loaded:
                    try:
                        self.call("worker.unload", None, timeout_s=min(call_timeout_s, 10.0))
                    except Exception:
                        _kill_process_tree(self.proc, self._captured)
                        return
                if self.is_alive():
                    try:
                        self.call("worker.shutdown", None, timeout_s=min(call_timeout_s, 5.0))
                    except Exception:
                        _kill_process_tree(self.proc, self._captured)
                        return
                if self.proc.stdin is not None:
                    try:
                        self.proc.stdin.close()
                    except OSError:
                        pass
                try:
                    self.proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    _kill_process_tree(self.proc, self._captured)
        finally:
            if self.proc.stdin is not None:
                try:
                    self.proc.stdin.close()
                except OSError:
                    pass
            self._join_io_threads(timeout_s=2.0)
            self._close_pipes_after_threads()
            self.loaded = False

    def call(
        self,
        method: str,
        params: dict[str, Any] | None,
        *,
        timeout_s: float,
        ctx: JobContext | None = None,
    ) -> Any:
        if ctx is not None and ctx.cancelled:
            raise JobCancelled(ctx.job_id)

        req_id = self._next_id
        self._next_id += 1
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            payload["params"] = params

        raw_req = (
            json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
        ).encode("utf-8")

        stdin = self.proc.stdin
        if stdin is None:
            exit_code, tail = self._collect_crash_info()
            raise _WorkerCrashError(method, exit_code, tail)
        try:
            stdin.write(raw_req)
            stdin.flush()
        except (BrokenPipeError, OSError, ValueError) as exc:
            exit_code, tail = self._collect_crash_info()
            raise _WorkerCrashError(method, exit_code, tail) from exc

        deadline = time.monotonic() + timeout_s
        while True:
            if ctx is not None and ctx.cancelled:
                raise JobCancelled(ctx.job_id)
            remaining = deadline - time.monotonic()
            if remaining <= 0.0:
                raise _WorkerTimeoutError(method, timeout_s)
            wait_step = min(remaining, 0.1) if ctx is not None else remaining
            try:
                raw_line = self._stdout_queue.get(timeout=wait_step)
            except queue.Empty:
                continue

            if ctx is not None and ctx.cancelled:
                raise JobCancelled(ctx.job_id)

            if raw_line is None:
                exit_code, tail = self._collect_crash_info()
                raise _WorkerCrashError(method, exit_code, tail)

            try:
                msg = json.loads(raw_line.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                _kill_process_tree(self.proc, self._captured)
                exit_code, tail = self._collect_crash_info()
                raise _WorkerCrashError(method, exit_code, tail) from exc

            if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
                _kill_process_tree(self.proc, self._captured)
                exit_code, tail = self._collect_crash_info()
                raise _WorkerCrashError(method, exit_code, tail)

            if "id" not in msg:
                # Ignore stray JSON-RPC notifications while continuing against the same deadline.
                continue

            if msg.get("id") != req_id:
                _kill_process_tree(self.proc, self._captured)
                exit_code, tail = self._collect_crash_info()
                raise _WorkerCrashError(method, exit_code, tail)

            if "error" in msg:
                raise _map_worker_error(msg["error"])

            return msg.get("result")


def _map_worker_error(err: Any) -> SkaldError:
    if not isinstance(err, dict):
        return SkaldError("internal", "Worker returned malformed error object")
    raw_code = err.get("code", APP_ERROR)
    code = raw_code if isinstance(raw_code, int) and not isinstance(raw_code, bool) else APP_ERROR
    message = err.get("message")
    msg_text = message if isinstance(message, str) and message else "Worker error"
    data = err.get("data")
    raw_kind = data.get("kind") if isinstance(data, dict) else None
    kind: ErrorKind = (
        cast(ErrorKind, raw_kind)
        if isinstance(raw_kind, str) and raw_kind in _VALID_ERROR_KINDS
        else "internal"
    )
    details = data.get("details") if isinstance(data, dict) else None
    hint = data.get("hint") if isinstance(data, dict) else None
    if hint is not None and not isinstance(hint, str):
        hint = str(hint)
    return SkaldError(kind, msg_text, details=details, hint=hint, code=code)


@dataclass
class _WorkerSlot:
    key: WorkerKey
    target: WorkerTarget
    proc_handle: _WorkerProcess | None = None
    busy: bool = False
    retiring: bool = False
    last_used: float = 0.0
    idle_timer: threading.Timer | None = None


class WorkerManager:
    """Thread-safe pool managing warm model worker processes, timeouts, retries, and idle unload."""

    def __init__(
        self,
        *,
        pack_manager: PackManager | None = None,
        max_workers: int = 1,
        idle_timeout_s: float | None = DEFAULT_IDLE_TIMEOUT_S,
        load_timeout_s: float = DEFAULT_LOAD_TIMEOUT_S,
        synthesize_timeout_s: float = DEFAULT_SYNTHESIZE_TIMEOUT_S,
        call_timeout_s: float = DEFAULT_CALL_TIMEOUT_S,
        time_fn: Callable[[], float] | None = None,
        command_resolver: CommandResolver | None = None,
    ) -> None:
        if max_workers < 1:
            raise ValueError("max_workers must be >= 1")
        if load_timeout_s <= 0:
            raise ValueError("load_timeout_s must be > 0")
        if synthesize_timeout_s <= 0:
            raise ValueError("synthesize_timeout_s must be > 0")
        if call_timeout_s <= 0:
            raise ValueError("call_timeout_s must be > 0")
        if idle_timeout_s is not None and idle_timeout_s <= 0:
            raise ValueError("idle_timeout_s must be > 0 or None")

        self._pack_manager = pack_manager
        self._max_workers = max_workers
        self._idle_timeout_s = idle_timeout_s
        self._load_timeout_s = load_timeout_s
        self._synthesize_timeout_s = synthesize_timeout_s
        self._call_timeout_s = call_timeout_s
        self._time_fn: Callable[[], float] = time.monotonic if time_fn is None else time_fn
        self._command_resolver = command_resolver

        self._cond = threading.Condition(threading.Lock())
        self._slots: OrderedDict[WorkerKey, _WorkerSlot] = OrderedDict()
        self._closed = False

    def __enter__(self) -> WorkerManager:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.shutdown()

    def _resolve_command(self, target: WorkerTarget) -> tuple[list[str], dict[str, str]]:
        if self._command_resolver is not None:
            return self._command_resolver(target)
        return resolve_worker_command(target, pack_manager=self._pack_manager)

    def _cancel_timer_locked(self, slot: _WorkerSlot) -> threading.Timer | None:
        timer = slot.idle_timer
        slot.idle_timer = None
        if timer is not None:
            timer.cancel()
        return timer

    def _schedule_idle_timer_locked(self, slot: _WorkerSlot, delay_s: float) -> None:
        if self._idle_timeout_s is None or self._closed:
            return
        timer = threading.Timer(max(0.01, delay_s), self._on_idle_timer, args=(slot,))
        timer.daemon = True
        slot.idle_timer = timer
        timer.start()

    def _on_idle_timer(self, slot: _WorkerSlot) -> None:
        with self._cond:
            current = self._slots.get(slot.key)
            if current is not slot or self._closed or slot.busy or slot.retiring:
                return
            slot.idle_timer = None
            if self._idle_timeout_s is None:
                return
            elapsed = self._time_fn() - slot.last_used
            if elapsed < self._idle_timeout_s:
                self._schedule_idle_timer_locked(slot, self._idle_timeout_s - elapsed)
                return
            slot.busy = True
            slot.retiring = True
            handle = slot.proc_handle
            slot.proc_handle = None

        if handle is not None:
            handle.graceful_shutdown(self._call_timeout_s)

        with self._cond:
            if self._slots.get(slot.key) is slot:
                del self._slots[slot.key]
            slot.busy = False
            self._cond.notify_all()

    def _acquire_slot(self, target: WorkerTarget, ctx: JobContext | None) -> _WorkerSlot:
        key = target.key
        while True:
            evict_slot: _WorkerSlot | None = None
            evict_handle: _WorkerProcess | None = None
            stale_timer: threading.Timer | None = None

            with self._cond:
                while True:
                    if self._closed:
                        raise SkaldError("adapter_unavailable", "WorkerManager is shut down")
                    if ctx is not None and ctx.cancelled:
                        raise JobCancelled(ctx.job_id)

                    existing = self._slots.get(key)
                    if existing is not None:
                        if not existing.busy and not existing.retiring:
                            stale_timer = self._cancel_timer_locked(existing)
                            existing.busy = True
                            self._slots.move_to_end(key)
                            selected = existing
                            break
                    elif len(self._slots) < self._max_workers:
                        selected = _WorkerSlot(key=key, target=target, busy=True)
                        self._slots[key] = selected
                        break
                    else:
                        idle_victim = next(
                            (s for s in self._slots.values() if not s.busy and not s.retiring),
                            None,
                        )
                        if idle_victim is not None:
                            stale_timer = self._cancel_timer_locked(idle_victim)
                            idle_victim.busy = True
                            idle_victim.retiring = True
                            evict_slot = idle_victim
                            evict_handle = idle_victim.proc_handle
                            idle_victim.proc_handle = None
                            selected = None
                            break

                    self._cond.wait(timeout=0.05 if ctx is not None else None)

            if stale_timer is not None and stale_timer is not threading.current_thread():
                stale_timer.join(timeout=1.0)

            if evict_slot is not None:
                if evict_handle is not None:
                    evict_handle.graceful_shutdown(self._call_timeout_s)
                with self._cond:
                    if self._slots.get(evict_slot.key) is evict_slot:
                        del self._slots[evict_slot.key]
                    evict_slot.busy = False
                    self._cond.notify_all()
                continue

            assert selected is not None
            return selected

    def _release_slot(self, slot: _WorkerSlot, *, keep_warm: bool) -> None:
        orphan_handle: _WorkerProcess | None = None
        with self._cond:
            if (
                not keep_warm
                or self._closed
                or slot.proc_handle is None
                or not slot.proc_handle.is_alive()
            ):
                self._cancel_timer_locked(slot)
                orphan_handle = slot.proc_handle
                slot.proc_handle = None
                slot.retiring = True
                if orphan_handle is None:
                    if self._slots.get(slot.key) is slot:
                        del self._slots[slot.key]
                    slot.busy = False
                    self._cond.notify_all()
                    return
            else:
                slot.last_used = self._time_fn()
                slot.busy = False
                self._slots.move_to_end(slot.key)
                if self._idle_timeout_s is not None:
                    self._schedule_idle_timer_locked(slot, self._idle_timeout_s)
                self._cond.notify_all()
                return

        if orphan_handle.is_alive():
            orphan_handle.graceful_shutdown(self._call_timeout_s)
        else:
            orphan_handle.kill_and_close()

        with self._cond:
            if self._slots.get(slot.key) is slot:
                del self._slots[slot.key]
            slot.busy = False
            self._cond.notify_all()

    def _run_with_worker(
        self,
        target: WorkerTarget,
        method: str | None,
        params: dict[str, Any] | None,
        *,
        timeout_s: float,
        ctx: JobContext | None = None,
        out_paths: Sequence[Path] = (),
    ) -> Any:
        if ctx is not None:
            ctx.checkpoint()

        slot = self._acquire_slot(target, ctx)
        keep_warm = False
        try:
            for attempt in range(2):
                if ctx is not None and ctx.cancelled:
                    raise JobCancelled(ctx.job_id)

                if slot.proc_handle is not None and not slot.proc_handle.is_alive():
                    slot.proc_handle.kill_and_close()
                    slot.proc_handle = None

                handle = slot.proc_handle
                if handle is None:
                    with self._cond:
                        if self._closed:
                            raise SkaldError("adapter_unavailable", "WorkerManager is shut down")
                    cmd, env = self._resolve_command(target)
                    try:
                        handle = _WorkerProcess(target.adapter, cmd, env)
                    except OSError as exc:
                        raise SkaldError(
                            "adapter_unavailable",
                            f"Failed to start worker process for {target.adapter!r}: {exc}",
                            details={"adapter": target.adapter, "cmd": cmd, "error": str(exc)},
                            hint="Verify the model pack or worker installation.",
                        ) from exc
                    slot.proc_handle = handle

                registered_proc = False
                try:
                    handle.set_active_ctx(ctx)
                    if ctx is not None:
                        ctx.register_subprocess(handle.proc)
                        registered_proc = True

                    if not handle.loaded:
                        hello_res = handle.call(
                            "worker.hello",
                            None,
                            timeout_s=self._call_timeout_s,
                            ctx=ctx,
                        )
                        load_params: dict[str, Any] = {
                            "checkpoint_id": target.checkpoint_id,
                            "files_dir": str(target.files_dir),
                            "device": target.device,
                            "dtype": target.dtype,
                        }
                        if target.threads is not None:
                            load_params["threads"] = target.threads
                        load_res = handle.call(
                            "worker.load",
                            load_params,
                            timeout_s=self._load_timeout_s,
                            ctx=ctx,
                        )
                        handle.hello_result = dict(hello_res)
                        handle.load_result = dict(load_res)
                        handle.loaded = True

                    if method is None:
                        keep_warm = handle.is_alive()
                        return WorkerLoadInfo(
                            hello=dict(handle.hello_result),
                            load=dict(handle.load_result),
                            pid=handle.pid,
                        )

                    result = handle.call(method, params, timeout_s=timeout_s, ctx=ctx)
                    if ctx is not None and ctx.cancelled:
                        raise JobCancelled(ctx.job_id)
                    keep_warm = handle.is_alive()
                    return result
                except JobCancelled:
                    if slot.proc_handle is not None:
                        slot.proc_handle.kill_and_close()
                        slot.proc_handle = None
                    for out_path in out_paths:
                        _cleanup_tmp_wavs(out_path)
                    keep_warm = False
                    raise
                except _WorkerTimeoutError as exc:
                    stderr_tail = (
                        slot.proc_handle.kill_and_close() if slot.proc_handle is not None else []
                    )
                    slot.proc_handle = None
                    for out_path in out_paths:
                        _cleanup_tmp_wavs(out_path)
                    keep_warm = False
                    raise SkaldError(
                        "timeout",
                        f"Worker call {exc.method!r} timed out after {exc.timeout_s:g}s.",
                        details={
                            "adapter": target.adapter,
                            "method": exc.method,
                            "timeout_s": exc.timeout_s,
                            "stderr_tail": stderr_tail,
                        },
                        hint="The model took too long to respond and was stopped.",
                    ) from exc
                except _WorkerCrashError as exc:
                    if slot.proc_handle is not None:
                        slot.proc_handle.kill_and_close()
                        slot.proc_handle = None
                    for out_path in out_paths:
                        _cleanup_tmp_wavs(out_path)
                    if ctx is not None and ctx.cancelled:
                        keep_warm = False
                        raise JobCancelled(ctx.job_id) from exc
                    with self._cond:
                        closed = self._closed
                    if closed:
                        keep_warm = False
                        raise SkaldError(
                            "adapter_unavailable",
                            "WorkerManager shut down during active call.",
                        ) from exc
                    if _is_oom_stderr(exc.stderr_tail):
                        keep_warm = False
                        raise SkaldError(
                            "out_of_memory",
                            f"Worker ran out of memory during {exc.method!r}.",
                            details={
                                "adapter": target.adapter,
                                "method": exc.method,
                                "exit_code": exc.exit_code,
                                "stderr_tail": list(exc.stderr_tail),
                            },
                            hint=OOM_HINT,
                        ) from exc
                    if attempt == 0:
                        msg = (
                            f"Worker for {target.adapter!r} crashed during {exc.method!r} "
                            f"(exit code {exc.exit_code}); restarting once."
                        )
                        if ctx is not None:
                            ctx.log("warning", msg)
                        else:
                            logger.warning("%s", msg)
                        continue
                    keep_warm = False
                    raise SkaldError(
                        "worker_crashed",
                        (
                            f"Worker for {target.adapter!r} crashed during {exc.method!r} "
                            f"(exit code {exc.exit_code})."
                        ),
                        details={
                            "adapter": target.adapter,
                            "method": exc.method,
                            "exit_code": exc.exit_code,
                            "stderr_tail": list(exc.stderr_tail),
                        },
                        hint="Check the logs for worker error details.",
                    ) from exc
                except SkaldError:
                    keep_warm = (
                        slot.proc_handle is not None
                        and slot.proc_handle.loaded
                        and slot.proc_handle.is_alive()
                    )
                    raise
                finally:
                    handle.set_active_ctx(None)
                    if registered_proc and ctx is not None:
                        ctx.unregister_subprocess(handle.proc)
        finally:
            self._release_slot(slot, keep_warm=keep_warm)

    def load(self, target: WorkerTarget, *, ctx: JobContext | None = None) -> WorkerLoadInfo:
        """Ensure a worker for `target` is spawned, initialized, and loaded."""
        return cast(
            WorkerLoadInfo,
            self._run_with_worker(target, None, None, timeout_s=self._load_timeout_s, ctx=ctx),
        )

    def voices(
        self,
        target: WorkerTarget,
        *,
        ctx: JobContext | None = None,
    ) -> list[dict[str, Any]]:
        """Query preset voices from a worker for `target`."""
        res = self._run_with_worker(
            target,
            "worker.voices",
            None,
            timeout_s=self._call_timeout_s,
            ctx=ctx,
        )
        assert isinstance(res, dict)
        return list(res.get("voices", []))

    def synthesize(
        self,
        target: WorkerTarget,
        *,
        text: str,
        language: str,
        voice: BaseModel | Mapping[str, Any],
        out_path: Path | str,
        params: Mapping[str, Any] | None = None,
        seed: int = 0,
        ctx: JobContext | None = None,
    ) -> dict[str, Any]:
        """Synthesize a chunk to `out_path` via `worker.synthesize`."""
        dest_path = Path(out_path)
        req_params: dict[str, Any] = {
            "text": text,
            "language": language,
            "voice": _voice_payload(voice),
            "params": {} if params is None else dict(params),
            "seed": seed,
            "out_path": str(dest_path),
        }
        res = self._run_with_worker(
            target,
            "worker.synthesize",
            req_params,
            timeout_s=self._synthesize_timeout_s,
            ctx=ctx,
            out_paths=[dest_path],
        )
        assert isinstance(res, dict)
        return dict(res)

    def synthesize_batch(
        self,
        target: WorkerTarget,
        items: Sequence[Mapping[str, Any]],
        *,
        ctx: JobContext | None = None,
    ) -> list[dict[str, Any]]:
        """Synthesize up to the loaded checkpoint's `max_batch` chunks in one worker call.

        Each item takes `synthesize`'s text, language, voice, out_path, params and seed.
        """
        payload = [
            {
                **item,
                "voice": _voice_payload(item["voice"]),
                "params": dict(item.get("params") or {}),
                "seed": item.get("seed", 0),
                "out_path": str(item["out_path"]),
            }
            for item in items
        ]
        res = self._run_with_worker(
            target,
            "worker.synthesize_batch",
            {"items": payload},
            # Same limit as one chunk: a batch takes about as long as its longest item alone.
            timeout_s=self._synthesize_timeout_s,
            ctx=ctx,
            out_paths=[Path(item["out_path"]) for item in items],
        )
        assert isinstance(res, dict)
        return list(res["results"])

    def design_sample(
        self,
        target: WorkerTarget,
        *,
        description: str,
        sample_text: str,
        language: str,
        out_path: Path | str,
        seed: int = 0,
        ctx: JobContext | None = None,
    ) -> dict[str, Any]:
        """Generate a voice design candidate WAV at `out_path` via `worker.design_sample`."""
        dest_path = Path(out_path)
        req_params: dict[str, Any] = {
            "description": description,
            "sample_text": sample_text,
            "language": language,
            "seed": seed,
            "out_path": str(dest_path),
        }
        res = self._run_with_worker(
            target,
            "worker.design_sample",
            req_params,
            timeout_s=self._synthesize_timeout_s,
            ctx=ctx,
            out_paths=[dest_path],
        )
        assert isinstance(res, dict)
        return dict(res)

    def active_pids(self) -> dict[WorkerTarget, int]:
        """Return `{target: pid}` for all live managed workers."""
        with self._cond:
            result: dict[WorkerTarget, int] = {}
            for slot in self._slots.values():
                if slot.proc_handle is not None and slot.proc_handle.is_alive():
                    result[slot.target] = slot.proc_handle.pid
            return result

    def unload(self, target: WorkerTarget | None = None) -> None:
        """Gracefully unload and shut down the worker for `target` (or all active workers)."""
        target_key = target.key if target is not None else None
        while True:
            selected_slot: _WorkerSlot | None = None
            handle: _WorkerProcess | None = None
            stale_timer: threading.Timer | None = None

            with self._cond:
                while True:
                    if self._closed:
                        return
                    if target_key is not None:
                        cand = self._slots.get(target_key)
                        if cand is None or cand.retiring:
                            return
                        if not cand.busy:
                            stale_timer = self._cancel_timer_locked(cand)
                            cand.busy = True
                            cand.retiring = True
                            selected_slot = cand
                            handle = cand.proc_handle
                            cand.proc_handle = None
                            break
                    else:
                        idle_cand = next(
                            (s for s in self._slots.values() if not s.busy and not s.retiring),
                            None,
                        )
                        if idle_cand is not None:
                            stale_timer = self._cancel_timer_locked(idle_cand)
                            idle_cand.busy = True
                            idle_cand.retiring = True
                            selected_slot = idle_cand
                            handle = idle_cand.proc_handle
                            idle_cand.proc_handle = None
                            break
                        if not any(not s.retiring for s in self._slots.values()):
                            return
                    self._cond.wait(timeout=0.05)

            if stale_timer is not None and stale_timer is not threading.current_thread():
                stale_timer.join(timeout=1.0)

            assert selected_slot is not None
            if handle is not None:
                handle.graceful_shutdown(self._call_timeout_s)

            with self._cond:
                if self._slots.get(selected_slot.key) is selected_slot:
                    del self._slots[selected_slot.key]
                selected_slot.busy = False
                self._cond.notify_all()

            if target_key is not None:
                return

    def unload_idle(self) -> int:
        """Unload any idle workers whose idle timeout has elapsed (useful with patched clocks)."""
        if self._idle_timeout_s is None:
            return 0
        now = self._time_fn()
        to_unload: list[tuple[_WorkerSlot, _WorkerProcess | None, threading.Timer | None]] = []

        with self._cond:
            for slot in list(self._slots.values()):
                if (
                    not slot.busy
                    and not slot.retiring
                    and (now - slot.last_used) >= self._idle_timeout_s
                ):
                    timer = self._cancel_timer_locked(slot)
                    slot.busy = True
                    slot.retiring = True
                    handle = slot.proc_handle
                    slot.proc_handle = None
                    to_unload.append((slot, handle, timer))

        for slot, handle, timer in to_unload:
            if timer is not None and timer is not threading.current_thread():
                timer.join(timeout=1.0)
            if handle is not None:
                handle.graceful_shutdown(self._call_timeout_s)
            with self._cond:
                if self._slots.get(slot.key) is slot:
                    del self._slots[slot.key]
                slot.busy = False
                self._cond.notify_all()

        return len(to_unload)

    def shutdown(self, timeout_s: float = 5.0) -> None:
        """Stop all warm workers, waiting up to `timeout_s` for busy calls before killing."""
        idle_items: list[tuple[_WorkerSlot, _WorkerProcess | None, threading.Timer | None]] = []
        busy_timers: list[threading.Timer] = []

        with self._cond:
            self._closed = True
            for slot in list(self._slots.values()):
                timer = self._cancel_timer_locked(slot)
                if not slot.busy and not slot.retiring:
                    slot.busy = True
                    slot.retiring = True
                    handle = slot.proc_handle
                    slot.proc_handle = None
                    idle_items.append((slot, handle, timer))
                elif timer is not None:
                    busy_timers.append(timer)
            self._cond.notify_all()

        for timer in busy_timers:
            if timer is not threading.current_thread():
                timer.join(timeout=1.0)

        for slot, handle, timer in idle_items:
            if timer is not None and timer is not threading.current_thread():
                timer.join(timeout=1.0)
            if handle is not None:
                handle.graceful_shutdown(self._call_timeout_s)
            with self._cond:
                if self._slots.get(slot.key) is slot:
                    del self._slots[slot.key]
                slot.busy = False
                self._cond.notify_all()

        deadline = time.monotonic() + max(0.0, timeout_s)
        stragglers: list[_WorkerProcess] = []
        with self._cond:
            while self._slots:
                remaining = deadline - time.monotonic()
                if remaining <= 0.0:
                    for slot in list(self._slots.values()):
                        if slot.proc_handle is not None:
                            stragglers.append(slot.proc_handle)
                    break
                self._cond.wait(timeout=remaining)

        for handle in stragglers:
            handle.terminate_tree()
