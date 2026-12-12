"""Entry point for `python -m skald_core`."""

import sys

from skald_core import __version__
from skald_core.rpc.server import run_stdio_server


def main(argv: list[str] | None = None) -> int:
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
