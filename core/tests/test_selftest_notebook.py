"""CI validation checks for `selftest/selftest.ipynb` (SPEC C3.6, D22)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from skald_core.catalog.schema import _REPO_ROOT

NOTEBOOK_PATH = _REPO_ROOT / "selftest" / "selftest.ipynb"

_TOKEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("huggingface token", re.compile(r"\bhf_[A-Za-z0-9]{10,}")),
    ("github token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{10,}")),
    ("github pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{10,}")),
    ("api key", re.compile(r"\bsk-[A-Za-z0-9]{16,}")),
    ("google api key", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}")),
    ("aws access key", re.compile(r"\bAKIA[0-9A-Z]{16}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)
_COLAB_GPU_MSG = "Runtime → Change runtime type → T4 GPU, then Run all again."


def _cell_text(cell: dict[str, Any]) -> str:
    src = cell.get("source", "")
    if isinstance(src, list):
        return "".join(str(part) for part in src)
    return str(src)


def validate_selftest_notebook(path: Path) -> list[str]:
    """Return a list of validation errors for `path` (empty list means valid)."""
    errors: list[str] = []
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"Could not read notebook: {exc}"]

    if "drive.mount" in raw_text.lower():
        errors.append("Notebook must never contain 'drive.mount'.")

    for label, pattern in _TOKEN_PATTERNS:
        if pattern.search(raw_text):
            errors.append(f"Notebook contains a token-looking string ({label}).")

    try:
        nb = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return [*errors, f"Notebook is not valid JSON: {exc}"]

    if not isinstance(nb, dict):
        return [*errors, "Notebook root must be a JSON object."]

    if nb.get("nbformat") != 4:
        errors.append(f"Expected nbformat == 4, got {nb.get('nbformat')!r}.")

    metadata = nb.get("metadata")
    if not isinstance(metadata, dict) or metadata.get("accelerator") != "GPU":
        errors.append("Notebook metadata must request accelerator == 'GPU'.")

    cells = nb.get("cells")
    if not isinstance(cells, list) or not cells:
        return [*errors, "Notebook must contain a non-empty 'cells' list."]

    first = cells[0]
    if not isinstance(first, dict) or first.get("cell_type") != "markdown":
        errors.append("First cell must be a markdown cell with safety rules.")
    else:
        first_text = _cell_text(first).lower()
        for phrase in ("google drive", "token", "reviewed", "clear"):
            if phrase not in first_text:
                errors.append(f"First markdown cell must mention {phrase!r} safety rule.")

    code_cells: list[dict[str, Any]] = []
    for idx, cell in enumerate(cells):
        if not isinstance(cell, dict):
            errors.append(f"Cell {idx} is not a JSON object.")
            continue
        if cell.get("cell_type") == "code":
            code_cells.append(cell)
            if cell.get("outputs") != []:
                errors.append(f"Code cell {idx} must have outputs == [].")
            if cell.get("execution_count") is not None:
                errors.append(f"Code cell {idx} must have execution_count == null.")
            src = _cell_text(cell)
            if re.search(r"\bpip\s+install\b", src):
                errors.append(f"Code cell {idx} must not run 'pip install' outside scripts.")
            if "subprocess.run(" in src:
                errors.append(
                    f"Code cell {idx} must use the streaming Popen helper "
                    "instead of subprocess.run."
                )

    if not code_cells:
        errors.append("Notebook must contain at least one code cell.")
    else:
        cell1 = _cell_text(code_cells[0])
        for expected in (
            'BRANCH = "master"',
            'MODELS = ["kokoro"]',
            'PACKS = ["torch-cu12-smoke"]',
            _COLAB_GPU_MSG,
            "kaggle",
        ):
            if expected.lower() not in cell1.lower():
                errors.append(f"First code cell must contain {expected!r}.")

        all_code = "\n".join(_cell_text(c) for c in code_cells)
        fetch_idx = all_code.find("scripts/fetch_deps.py")
        setup_idx = all_code.find("scripts/setup.sh")
        if fetch_idx == -1:
            errors.append("Notebook must call scripts/fetch_deps.py.")
        if setup_idx == -1:
            errors.append("Notebook must call scripts/setup.sh.")
        if fetch_idx != -1 and setup_idx != -1 and fetch_idx >= setup_idx:
            errors.append("Notebook must call scripts/fetch_deps.py before scripts/setup.sh.")

        path_prepend_re = re.compile(
            r'vendored_py_bin\s*=.*?"vendor"\s*/\s*"python"\s*/\s*"linux64"\s*/\s*"bin".*?'
            r'clean_env\["PATH"\]\s*=\s*f"\{vendored_py_bin\}',
            re.DOTALL,
        )
        prepend_match = path_prepend_re.search(all_code)
        if prepend_match is None:
            errors.append("Notebook must prepend vendored Python bin dir to clean_env['PATH'].")
        elif setup_idx != -1 and prepend_match.start() >= setup_idx:
            errors.append(
                "Notebook must prepend vendored Python bin dir to PATH before scripts/setup.sh."
            )

    return errors


def test_committed_selftest_notebook_is_valid() -> None:
    assert validate_selftest_notebook(NOTEBOOK_PATH) == []


def test_validate_selftest_notebook_catches_violations(tmp_path: Path) -> None:
    base = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))

    bad_json = tmp_path / "bad.ipynb"
    bad_json.write_text("{not json", encoding="utf-8")
    assert any("not valid JSON" in e for e in validate_selftest_notebook(bad_json))

    bad_fmt = json.loads(json.dumps(base))
    bad_fmt["nbformat"] = 3
    p = tmp_path / "bad_fmt.ipynb"
    p.write_text(json.dumps(bad_fmt), encoding="utf-8")
    assert any("nbformat == 4" in e for e in validate_selftest_notebook(p))

    bad_out = json.loads(json.dumps(base))
    bad_out["cells"][1]["outputs"] = [{"output_type": "stream", "text": ["hi"]}]
    p = tmp_path / "bad_out.ipynb"
    p.write_text(json.dumps(bad_out), encoding="utf-8")
    assert any("outputs == []" in e for e in validate_selftest_notebook(p))

    bad_ec = json.loads(json.dumps(base))
    bad_ec["cells"][1]["execution_count"] = 1
    p = tmp_path / "bad_ec.ipynb"
    p.write_text(json.dumps(bad_ec), encoding="utf-8")
    assert any("execution_count == null" in e for e in validate_selftest_notebook(p))

    bad_drive = json.loads(json.dumps(base))
    bad_drive["cells"][1]["source"].append("drive.mount('/content/drive')\n")
    p = tmp_path / "bad_drive.ipynb"
    p.write_text(json.dumps(bad_drive), encoding="utf-8")
    assert any("drive.mount" in e for e in validate_selftest_notebook(p))

    bad_tok = json.loads(json.dumps(base))
    bad_tok["cells"][1]["source"].append("# hf_" + "A" * 16 + "\n")
    p = tmp_path / "bad_tok.ipynb"
    p.write_text(json.dumps(bad_tok), encoding="utf-8")
    assert any("token-looking string" in e for e in validate_selftest_notebook(p))

    bad_gpu = json.loads(json.dumps(base))
    bad_gpu["metadata"].pop("accelerator", None)
    p = tmp_path / "bad_gpu.ipynb"
    p.write_text(json.dumps(bad_gpu), encoding="utf-8")
    assert any("accelerator == 'GPU'" in e for e in validate_selftest_notebook(p))

    bad_order = json.loads(json.dumps(base))
    cell2_text = "".join(bad_order["cells"][2]["source"])
    cell2_text = (
        cell2_text.replace("scripts/fetch_deps.py", "TMP_FETCH")
        .replace("scripts/setup.sh", "scripts/fetch_deps.py")
        .replace("TMP_FETCH", "scripts/setup.sh")
    )
    bad_order["cells"][2]["source"] = [line + "\n" for line in cell2_text.splitlines()]
    p = tmp_path / "bad_order.ipynb"
    p.write_text(json.dumps(bad_order), encoding="utf-8")
    assert any("before scripts/setup.sh" in e for e in validate_selftest_notebook(p))

    bad_path = json.loads(json.dumps(base))
    bad_path["cells"][2]["source"] = [
        line for line in bad_path["cells"][2]["source"] if 'clean_env["PATH"]' not in line
    ]
    p = tmp_path / "bad_path.ipynb"
    p.write_text(json.dumps(bad_path), encoding="utf-8")
    assert any("prepend vendored Python bin dir" in e for e in validate_selftest_notebook(p))

    bad_subproc = json.loads(json.dumps(base))
    bad_subproc["cells"][1]["source"].append("subprocess.run(['true'])\n")
    p = tmp_path / "bad_subproc.ipynb"
    p.write_text(json.dumps(bad_subproc), encoding="utf-8")
    assert any("streaming Popen helper" in e for e in validate_selftest_notebook(p))
