"""Smoke tests verifying all runtime dependencies import and CLI basics work."""

import ast
import importlib.metadata
import importlib.util
import json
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


_WHISPER_DEV_MODS: frozenset[str] = frozenset({"faster_whisper", "av", "ctranslate2"})


def _find_whisper_imports(py_path: Path) -> list[tuple[int, str, bool]]:
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    findings: list[tuple[int, str, bool]] = []

    def visit(node: ast.AST, fn_depth: int) -> None:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                roots = [alias.name.split(".", 1)[0] for alias in node.names]
            else:
                roots = [node.module.split(".", 1)[0]] if node.module else []
            for root in roots:
                if root in _WHISPER_DEV_MODS:
                    findings.append((node.lineno, root, fn_depth > 0))
            return
        next_depth = (
            fn_depth + 1 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn_depth
        )
        for child in ast.iter_child_nodes(node):
            visit(child, next_depth)

    visit(tree, 0)
    return findings


def test_only_verify_imports_whisper_and_lazily() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    verify_root = (repo_root / "core" / "skald_core" / "verify").resolve()
    roots = (repo_root / "core" / "skald_core", repo_root / "worker" / "skald_worker")
    for pkg_root in roots:
        for py_path in sorted(pkg_root.rglob("*.py")):
            resolved = py_path.resolve()
            for lineno, mod_name, is_lazy in _find_whisper_imports(py_path):
                assert resolved.is_relative_to(verify_root), (
                    f"{py_path}:{lineno} imports {mod_name!r} outside core/skald_core/verify/"
                )
                assert is_lazy, (
                    f"{py_path}:{lineno} imports {mod_name!r} at module top level instead of lazily"
                )


def _run_whisper_module_probe(
    code: str, out_json: Path, *, env: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    wrapper = (
        f"{code}\n"
        "import json, sys\n"
        "bad = sorted(m for m in sys.modules if m in {'faster_whisper', 'av', 'ctranslate2'} "
        "or m.startswith(('faster_whisper.', 'av.', 'ctranslate2.')))\n"
        f"with open({str(out_json)!r}, 'w', encoding='utf-8') as f:\n"
        "    json.dump(bad, f)\n"
    )
    return subprocess.run(  # noqa: UP022
        [sys.executable, "-c", wrapper],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        check=False,
    )


@pytest.mark.timeout(20)
def test_core_cli_and_kokoro_worker_never_load_whisper_deps(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    env = dict(os.environ)
    env["SKALD_VENDOR"] = str(repo_root / "vendor")

    p1 = tmp_path / "import_core.json"
    proc1 = _run_whisper_module_probe(
        "import skald_core\nimport skald_core.verify.intelligibility\n",
        p1,
        env=env,
    )
    assert proc1.returncode == 0, proc1.stderr
    assert proc1.stdout == ""
    assert json.loads(p1.read_text(encoding="utf-8")) == []

    p2 = tmp_path / "cli_version.json"
    proc2 = _run_whisper_module_probe(
        "import skald_core.__main__\nassert skald_core.__main__.main(['--version']) == 0\n",
        p2,
        env=env,
    )
    assert proc2.returncode == 0, proc2.stderr
    assert proc2.stdout.strip() == "0.1.0"
    assert json.loads(p2.read_text(encoding="utf-8")) == []

    p3 = tmp_path / "worker_kokoro_check.json"
    proc3 = _run_whisper_module_probe(
        "import skald_core.__main__\n"
        "rc = skald_core.__main__.main(['--worker', 'kokoro', '--check'])\n"
        f"with open({str(tmp_path / 'kokoro_rc.txt')!r}, 'w', encoding='utf-8') as rf:\n"
        "    rf.write(str(rc))\n",
        p3,
        env=env,
    )
    assert proc3.stdout == ""
    assert json.loads(p3.read_text(encoding="utf-8")) == []
    rc = int((tmp_path / "kokoro_rc.txt").read_text(encoding="utf-8"))
    if (repo_root / "vendor" / "espeak-ng").is_dir() or os.environ.get("CI") == "true":
        assert rc == 0, proc3.stderr

    p4 = tmp_path / "import_cli.json"
    proc4 = _run_whisper_module_probe(
        "import skald_core.cli\n",
        p4,
        env=env,
    )
    assert proc4.returncode == 0, proc4.stderr
    assert proc4.stdout == ""
    assert json.loads(p4.read_text(encoding="utf-8")) == []
