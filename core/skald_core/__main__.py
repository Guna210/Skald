"""Entry point for `python -m skald_core`."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import re
import sys

from skald_core import __version__
from skald_core.rpc.server import run_stdio_server

FORBIDDEN_PACKAGES: frozenset[str] = frozenset(
    {
        "kokoro-onnx",
        "phonemizer",
        "phonemizer-fork",
        "espeakng-loader",
    }
)
FORBIDDEN_MODULES: tuple[str, ...] = (
    "kokoro_onnx",
    "phonemizer",
    "espeakng_loader",
)
_PEP503_RE = re.compile(r"[-_.]+")


def _normalize_dist_name(name: str) -> str:
    return _PEP503_RE.sub("-", name).lower()


def check_forbidden_packages() -> None:
    """Fail if any forbidden GPL/in-process-espeak package or module is installed."""
    found: list[str] = []
    for dist in importlib.metadata.distributions():
        try:
            meta = dist.metadata
            raw_name = meta.get("Name") if meta is not None else None
        except (UnicodeDecodeError, OSError):
            continue
        if raw_name is None:
            continue
        norm = _normalize_dist_name(raw_name)
        if norm in FORBIDDEN_PACKAGES:
            found.append(raw_name)

    for mod_name in FORBIDDEN_MODULES:
        try:
            spec = importlib.util.find_spec(mod_name)
        except ValueError:
            spec = None
        if spec is not None and mod_name not in found:
            found.append(mod_name)

    if found:
        joined = ", ".join(sorted(set(found)))
        raise RuntimeError(
            f"Forbidden package(s) installed in core environment: {joined}. "
            "Remove kokoro-onnx, phonemizer, phonemizer-fork, and espeakng-loader."
        )


def main(argv: list[str] | None = None) -> int:
    try:
        check_forbidden_packages()
    except RuntimeError as exc:
        sys.stderr.write(f"Startup check failed: {exc}\n")
        return 1

    args = sys.argv[1:] if argv is None else argv
    if not args:
        return run_stdio_server()
    if args == ["--version"]:
        sys.stdout.write(f"{__version__}\n")
        return 0
    if (
        len(args) in (2, 3)
        and args[0] == "--worker"
        and args[1]
        and not args[1].startswith("-")
        and (len(args) == 2 or args[2] == "--check")
    ):
        import importlib

        try:
            worker_mod = importlib.import_module("skald_worker.__main__")
        except ModuleNotFoundError as exc:
            sys.stderr.write(f"skald_worker package is not available: {exc}\n")
            return 1
        return int(worker_mod.main(["--adapter", args[1], *args[2:]]))
    sys.stderr.write("Usage: python -m skald_core [--version | --worker <name>]\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
