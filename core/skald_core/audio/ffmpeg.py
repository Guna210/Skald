"""Bundled ffmpeg discovery and subprocess execution helper."""

from __future__ import annotations

import logging
import os
import platform
import subprocess
from collections.abc import Sequence
from pathlib import Path

from skald_core.rpc.server import SkaldError

logger = logging.getLogger(__name__)

FFMPEG_BIN_BY_PLATFORM: dict[str, str] = {
    "win64": "bin/ffmpeg.exe",
    "linux64": "bin/ffmpeg",
}
_CREATE_NO_WINDOW = 0x08000000
_DEFAULT_FFMPEG_TIMEOUT_S = 60.0


def _detect_platform() -> str | None:
    sys_name = platform.system().lower()
    arch = platform.machine().lower()
    if sys_name == "windows" and arch in {"amd64", "x86_64", "x64"}:
        return "win64"
    if sys_name == "linux" and arch in {"x86_64", "amd64"}:
        return "linux64"
    return None


def resolve_ffmpeg_path(*, log: logging.Logger | None = None) -> Path | None:
    """Locate the ffmpeg executable from ``SKALD_FFMPEG`` or ``SKALD_VENDOR``."""
    env_ffmpeg = os.environ.get("SKALD_FFMPEG", "").strip()
    if env_ffmpeg:
        return Path(env_ffmpeg)

    env_vendor = os.environ.get("SKALD_VENDOR", "").strip()
    if not env_vendor:
        return None

    plat = _detect_platform()
    if plat is None:
        (logger if log is None else log).warning(
            "Unsupported platform for vendored ffmpeg lookup: %s/%s",
            platform.system(),
            platform.machine(),
        )
        return None

    return Path(env_vendor) / "ffmpeg" / plat / FFMPEG_BIN_BY_PLATFORM[plat]


def require_ffmpeg_path(*, log: logging.Logger | None = None) -> Path:
    """Return an existing ffmpeg binary path or raise ``SkaldError('ffmpeg_failed', ...)``."""
    ffmpeg_path = resolve_ffmpeg_path(log=log)
    if ffmpeg_path is None:
        raise SkaldError(
            "ffmpeg_failed",
            "Bundled ffmpeg binary was not found.",
            details={"path": None},
            hint="Set SKALD_FFMPEG or SKALD_VENDOR to a directory containing bundled ffmpeg.",
        )
    if not ffmpeg_path.is_file():
        raise SkaldError(
            "ffmpeg_failed",
            f"Bundled ffmpeg binary not found at {ffmpeg_path}",
            details={"path": str(ffmpeg_path)},
            hint="Verify the bundled ffmpeg binary exists or run scripts/fetch_deps.py.",
        )
    return ffmpeg_path


def _is_info_loglevel(args: Sequence[str]) -> bool:
    for idx, arg in enumerate(args):
        if arg == "-loglevel" and idx + 1 < len(args) and args[idx + 1] == "info":
            return True
    return False


def _log_ffmpeg_stderr(stderr_text: str, *, failed: bool, info_mode: bool) -> None:
    lines = [line for line in stderr_text.splitlines() if line.strip()]
    for line in lines:
        lower = line.lower()
        if failed or not info_mode or any(tok in lower for tok in ("warning", "error", "fatal")):
            logger.warning("[ffmpeg] %s", line)
        else:
            logger.debug("[ffmpeg] %s", line)


def run_ffmpeg(
    args: Sequence[str],
    *,
    timeout_s: float = _DEFAULT_FFMPEG_TIMEOUT_S,
    ffmpeg_path: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run bundled ffmpeg without a shell, capturing stdout/stderr and surfacing warnings."""
    exe = require_ffmpeg_path() if ffmpeg_path is None else ffmpeg_path
    if not exe.is_file():
        raise SkaldError(
            "ffmpeg_failed",
            f"Bundled ffmpeg binary not found at {exe}",
            details={"path": str(exe)},
            hint="Verify the bundled ffmpeg binary exists.",
        )

    creationflags = (
        getattr(subprocess, "CREATE_NO_WINDOW", _CREATE_NO_WINDOW)
        if platform.system().lower() == "windows"
        else 0
    )

    try:
        proc = subprocess.run(  # noqa: UP022
            [str(exe), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            check=False,
            creationflags=creationflags,
        )
    except subprocess.TimeoutExpired as exc:
        raise SkaldError(
            "ffmpeg_failed",
            f"ffmpeg timed out after {timeout_s:g}s.",
            details={"timeout_s": timeout_s, "args": list(args)},
            hint="Try a shorter or simpler audio file.",
        ) from exc
    except OSError as exc:
        raise SkaldError(
            "ffmpeg_failed",
            f"Failed to start ffmpeg: {exc}",
            details={"error": str(exc), "path": str(exe)},
            hint="Check the bundled ffmpeg installation.",
        ) from exc

    info_mode = _is_info_loglevel(args)
    if proc.stderr:
        _log_ffmpeg_stderr(proc.stderr, failed=proc.returncode != 0, info_mode=info_mode)

    if proc.returncode != 0:
        raise SkaldError(
            "ffmpeg_failed",
            f"ffmpeg failed with exit code {proc.returncode}.",
            details={
                "returncode": proc.returncode,
                "stderr_tail": proc.stderr.splitlines()[-30:],
            },
            hint="Verify the input audio file is a valid, uncorrupted audio recording.",
        )

    return proc
