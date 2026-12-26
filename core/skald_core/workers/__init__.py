"""Worker process lifecycle management for Skald core."""

from skald_core.workers.manager import (
    DEFAULT_CALL_TIMEOUT_S,
    DEFAULT_IDLE_TIMEOUT_S,
    DEFAULT_LOAD_TIMEOUT_S,
    DEFAULT_SYNTHESIZE_TIMEOUT_S,
    OOM_HINT,
    STDERR_TAIL_LINES,
    STDERR_TAIL_MAX_BYTES,
    CommandResolver,
    WorkerLoadInfo,
    WorkerManager,
    WorkerTarget,
    device_from_fit,
    resolve_worker_command,
)

__all__ = [
    "CommandResolver",
    "DEFAULT_CALL_TIMEOUT_S",
    "DEFAULT_IDLE_TIMEOUT_S",
    "DEFAULT_LOAD_TIMEOUT_S",
    "DEFAULT_SYNTHESIZE_TIMEOUT_S",
    "OOM_HINT",
    "STDERR_TAIL_LINES",
    "STDERR_TAIL_MAX_BYTES",
    "WorkerLoadInfo",
    "WorkerManager",
    "WorkerTarget",
    "device_from_fit",
    "resolve_worker_command",
]
