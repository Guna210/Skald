"""Smoke tests verifying all runtime dependencies import and CLI basics work."""

import ast
import importlib.metadata
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from skald_core.__main__ import (
    FORBIDDEN_MODULES,
    FORBIDDEN_PACKAGES,
    check_forbidden_packages,
    main,
)


def test_runtime_imports() -> None:
    import en_core_web_sm  # type: ignore[import-untyped]
    import lxml.etree
    import markdown_it
    import misaki.en  # type: ignore[import-untyped]
    import num2words  # type: ignore[import-untyped]
    import numpy
    import onnxruntime  # type: ignore[import-untyped]
    import psutil
    import pydantic
    import pysbd
    import requests
    import soundfile
    import spacy  # type: ignore[import-untyped]

    import skald_core

    assert skald_core.__version__ == "0.1.0"
    assert lxml.etree is not None
    assert markdown_it.__version__
    assert numpy.__version__
    assert psutil.__version__
    assert pydantic.__version__
    assert pysbd.__version__
    assert requests.__version__
    assert soundfile.__version__
    assert onnxruntime.__version__ == "1.32.0"
    assert spacy.__version__ == "3.8.21"
    assert en_core_web_sm.__version__ == "3.8.0"
    assert hasattr(num2words, "num2words")
    assert hasattr(misaki.en, "G2P")
    assert "misaki.espeak" not in sys.modules


def test_no_forbidden_gpl_packages_installed(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Real core environment must pass cleanly.
    check_forbidden_packages()

    class _FakeDist:
        def __init__(self, name: str) -> None:
            self.metadata = {"Name": name}

    # Verify both installed-distribution metadata and module find_spec checks trigger refusal.
    for pkg in sorted(FORBIDDEN_PACKAGES):
        monkeypatch.setattr(
            importlib.metadata,
            "distributions",
            lambda _pkg=pkg: [_FakeDist(_pkg)],
        )
        monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
        with pytest.raises(RuntimeError, match=pkg):
            check_forbidden_packages()
        assert main(["--version"]) == 1
        captured = capsys.readouterr()
        assert captured.out == ""
        assert pkg in captured.err

    monkeypatch.setattr(importlib.metadata, "distributions", list)
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name: object() if name == "phonemizer" else None,
    )
    with pytest.raises(RuntimeError, match="phonemizer"):
        check_forbidden_packages()
    assert main([]) == 1
    captured_mod = capsys.readouterr()
    assert captured_mod.out == ""
    assert "phonemizer" in captured_mod.err


def test_corrupt_dist_info_metadata_is_skipped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad_dist_info = tmp_path / "corrupt_pkg-0.1.dist-info"
    bad_dist_info.mkdir()
    (bad_dist_info / "METADATA").write_bytes(b"Name: bad\xff\xfe\x80\x81\n")

    env = dict(os.environ)
    prev_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{tmp_path}{os.pathsep}{prev_pp}" if prev_pp else str(tmp_path)
    proc = subprocess.run(  # noqa: UP022
        [sys.executable, "-m", "skald_core", "--version"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "0.1.0"

    class _BrokenDist:
        @property
        def metadata(self) -> Any:
            raise OSError("unreadable METADATA")

    monkeypatch.setattr(importlib.metadata, "distributions", lambda: [_BrokenDist()])
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
    check_forbidden_packages()


def _extract_kokoro_forbidden_via_ast(kokoro_path: Path) -> tuple[frozenset[str], tuple[str, ...]]:
    tree = ast.parse(kokoro_path.read_text(encoding="utf-8"), filename=str(kokoro_path))
    assignments: dict[str, ast.expr] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assignments[target.id] = node.value
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
        ):
            assignments[node.target.id] = node.value

    pkg_node = assignments.get("_FORBIDDEN_PACKAGES")
    assert isinstance(pkg_node, ast.Call)
    assert isinstance(pkg_node.func, ast.Name) and pkg_node.func.id == "frozenset"
    assert len(pkg_node.args) == 1
    pkgs = frozenset(ast.literal_eval(pkg_node.args[0]))

    mod_node = assignments.get("_FORBIDDEN_MODULES")
    assert mod_node is not None
    mods = tuple(ast.literal_eval(mod_node))
    return pkgs, mods


def test_core_and_worker_forbidden_package_lists_match() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    kokoro_path = repo_root / "worker" / "skald_worker" / "adapters" / "kokoro.py"
    worker_pkgs, worker_mods = _extract_kokoro_forbidden_via_ast(kokoro_path)
    assert worker_pkgs == FORBIDDEN_PACKAGES
    assert worker_mods == FORBIDDEN_MODULES


def test_cli_version() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "skald_core", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stdout.strip() == "0.1.0"
    assert proc.stderr == ""


@pytest.mark.timeout(10)
@pytest.mark.parametrize("arg", ["--versio", "--unknown", "extra"])
def test_cli_unknown_or_abbreviated_arg_exits_2(arg: str) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "skald_core", arg],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert proc.stdout == ""
    lines = proc.stderr.strip().splitlines()
    assert len(lines) == 1
    assert "Usage:" in lines[0]


@pytest.mark.timeout(10)
def test_cli_no_args_starts_server_and_exits_cleanly_on_eof(tmp_path: Path) -> None:
    env: dict[str, Any] = {**os.environ, "SKALD_LOG_DIR": str(tmp_path)}
    proc = subprocess.run(
        [sys.executable, "-m", "skald_core"],
        input="",
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stdout == ""
    assert "Traceback" not in proc.stderr
