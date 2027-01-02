"""Unit tests for `skald_core.cli selftest` using the fake adapter and fake uv."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from skald_core import cli
from skald_core.catalog.schema import _REPO_ROOT
from skald_core.packs.manager import PackManager
from skald_core.rpc.server import SkaldError
from skald_core.schemas import GpuInfo, HardwareInfo
from skald_core.workers.manager import WorkerLoadInfo, WorkerManager


def _cpu_hw() -> HardwareInfo:
    return HardwareInfo(
        os="Linux",
        cpu_model="Test CPU",
        physical_cores=4,
        logical_cores=8,
        ram_total_bytes=16 * 1024**3,
        ram_free_bytes=8 * 1024**3,
        disk_free_bytes=100 * 1024**3,
        gpus=[],
    )


def _gpu_hw() -> HardwareInfo:
    return HardwareInfo(
        os="Linux",
        cpu_model="Test CPU",
        physical_cores=4,
        logical_cores=8,
        ram_total_bytes=16 * 1024**3,
        ram_free_bytes=8 * 1024**3,
        disk_free_bytes=100 * 1024**3,
        gpus=[
            GpuInfo(
                name="Tesla T4",
                memory_total_mb=15360,
                driver_version="550.54.15",
                compute_cap="7.5",
                bfloat16_capable=False,
            )
        ],
    )


def _write_synthetic_catalog(
    path: Path,
    *,
    model_id: str = "fake",
    family_adapter: str = "fake",
    checkpoint_id: str = "v1",
    bundled: bool = True,
    has_cuda: bool = False,
    status: str = "active",
) -> Path:
    payload = {
        "schema_version": 1,
        "min_app_version": "0.1.0",
        "updated_at": "2026-12-22",
        "models": [
            {
                "id": model_id,
                "name": "Fake TTS",
                "status": status,
                "family_adapter": family_adapter,
                "pack": None,
                "summary": "Synthetic test model.",
                "license": {
                    "name": "MIT",
                    "url": "https://example.com/license",
                    "commercial": True,
                    "acknowledgement": None,
                },
                "languages": ["en-us"],
                "capabilities": ["presets"],
                "hardware": {
                    "cpu": {"min_ram_gb": 1.0, "rtf_reference": 0.1},
                    "cuda": (
                        {"min_vram_gb": 4.0, "min_ram_gb": 4.0, "rtf_reference": 0.1}
                        if has_cuda
                        else None
                    ),
                },
                "notes": {"watermark": None},
                "checkpoints": [
                    {
                        "id": checkpoint_id,
                        "max_chars": 350,
                        "default_revision": "r1",
                        "revisions": [
                            {
                                "id": "r1",
                                "bundled": bundled,
                                "min_adapter_version": "0.1.0",
                                "source": {
                                    "host": "github-release",
                                    "repo": "example/fake-tts",
                                    "ref": "r1",
                                },
                                "files": [
                                    {
                                        "path": "model.onnx",
                                        "format": "onnx",
                                        "size": 4,
                                        "sha256": "0" * 64,
                                        "approved_exception": None,
                                    }
                                ],
                                "changelog": "Test revision.",
                            }
                        ],
                    }
                ],
            }
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _write_synthetic_thresholds_and_passages(
    root: Path,
    *,
    checkpoint_key: str = "fake/v1",
    voice: str = "fake_narrator",
    max_error_rate: float = 0.05,
    reference_cps: float = 15.0,
) -> tuple[Path, Path, str]:
    passages_dir = root / "passages"
    en_dir = passages_dir / "en-us"
    en_dir.mkdir(parents=True)
    text = "Hello world from Skald self test passage number one."
    (en_dir / "01_passage.txt").write_text(text, encoding="utf-8")

    thresholds = {
        "schema_version": 1,
        "whisper_settings": {"device": "cpu", "compute_type": "int8", "temperature": 0.0},
        "whisper_models": {
            "small": {
                "repo": "Systran/faster-whisper-small",
                "revision": "5" * 40,
                "license": "MIT",
            }
        },
        "checkpoints": {
            checkpoint_key: {
                "en-us": {
                    "voice": voice,
                    "metric": "wer",
                    "max_error_rate": max_error_rate,
                    "whisper_size": "small",
                    "whisper_repo": "Systran/faster-whisper-small",
                    "whisper_revision": "5" * 40,
                    "reference_cps": reference_cps,
                    "duration_ratio_min": 0.5,
                    "duration_ratio_max": 2.0,
                }
            }
        },
    }
    thresholds_path = root / "thresholds.json"
    thresholds_path.write_text(json.dumps(thresholds), encoding="utf-8")
    return thresholds_path, passages_dir, text


def _make_fake_pack_env(
    root: Path,
    *,
    family: str,
    backend: str,
    check_code: str,
    vendor_dir: Path | None = None,
) -> tuple[Path, Path, Path, PackManager]:
    storage = root / "storage"
    vendor = (root / "vendor") if vendor_dir is None else vendor_dir
    packs_src = root / "packs"
    lock_dir = packs_src / family / "locks"
    lock_dir.mkdir(parents=True)
    accel = "cu12" if backend.startswith("cu12") else "cpu"
    os_name = "windows" if sys.platform == "win32" else "linux"
    (lock_dir / f"{os_name}-{accel}.txt").write_text(
        f"# skald-backend: {backend}\n# skald-required-bytes: 1024\ntorch==2.14.1\n",
        encoding="utf-8",
    )
    (packs_src / family / "check.py").write_text(check_code, encoding="utf-8")

    # Populate vendor python once matching test_packs.py so Windows venv launcher executes cleanly.
    plat = "win64" if sys.platform == "win32" else "linux64"
    py_rel = Path("python.exe") if sys.platform == "win32" else Path("bin/python")
    vendor_py_dir = vendor / "python" / plat
    vendor_py = vendor_py_dir / py_rel
    if not vendor_py.exists():
        vendor_py.parent.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            ignore = shutil.ignore_patterns(
                "site-packages",
                "test",
                "idlelib",
                "tkinter",
                "ensurepip",
                "__pycache__",
                "Tools",
                "include",
                "libs",
                "Scripts",
                "Doc",
                "tcl",
                "pydoc_data",
            )
            shutil.copytree(Path(sys.base_prefix), vendor_py_dir, dirs_exist_ok=True, ignore=ignore)
        else:
            vendor_py.symlink_to(sys.executable)
        (vendor_py_dir / ".installed.json").write_text(
            json.dumps({"version": "3.12.0-fake"}), encoding="utf-8"
        )

    fake_uv = root / "fake_uv.py"
    fake_uv.write_text(
        "import os, sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "if args == ['--version']:\n"
        "    print('uv 0.0.0-fake'); sys.exit(0)\n"
        "if args and args[0] == 'venv':\n"
        "    pdir = Path(args[-1])\n"
        "    base_py = Path(args[args.index('--python') + 1])\n"
        "    pdir.mkdir(parents=True, exist_ok=True)\n"
        "    cfg = f'home = {base_py.parent}\\nrelocatable = true\\n'\n"
        "    (pdir / 'pyvenv.cfg').write_text(cfg, encoding='utf-8')\n"
        "    if os.name == 'nt':\n"
        "        py_bin = pdir / 'Scripts' / 'python.exe'\n"
        "        py_bin.parent.mkdir(parents=True, exist_ok=True)\n"
        "        if not py_bin.exists():\n"
        "            launcher = base_py.parent / 'Lib' / 'venv' / 'scripts' / 'nt' / 'python.exe'\n"
        "            src = launcher if launcher.is_file() else Path(sys.executable)\n"
        "            py_bin.write_bytes(src.read_bytes())\n"
        "    else:\n"
        "        py_bin = pdir / 'bin' / 'python'\n"
        "        py_bin.parent.mkdir(parents=True, exist_ok=True)\n"
        "        if not py_bin.exists(): py_bin.symlink_to(sys.executable)\n"
        "    sys.exit(0)\n"
        "if args[:2] == ['pip', 'sync']:\n"
        "    sys.exit(0)\n"
        "sys.exit(0)\n",
        encoding="utf-8",
    )

    pm = PackManager(
        storage_dir=storage,
        packs_source_dir=packs_src,
        vendor_dir=vendor,
        uv_cmd=[sys.executable, str(fake_uv)],
    )
    return storage, packs_src, root / "data", pm


def test_selftest_fake_adapter_pass_and_fail(tmp_path: Path) -> None:
    catalog_path = _write_synthetic_catalog(tmp_path / "catalog.json")
    thresholds_path, passages_dir, text = _write_synthetic_thresholds_and_passages(tmp_path)
    report_path = tmp_path / "out" / "report.json"

    with (
        WorkerManager() as wm,
        patch.object(cli, "ensure_bundled_revision", return_value=tmp_path),
    ):
        report = cli.run_selftest(
            models=["fake"],
            catalog_path=catalog_path,
            report_path=report_path,
            thresholds_path=thresholds_path,
            passages_dir=passages_dir,
            storage_dir=tmp_path / "storage",
            data_dir=tmp_path / "data",
            worker_manager=wm,
            transcriber=lambda *_args: text,
            hardware=_cpu_hw(),
        )

    assert report["schema_version"] == 1
    assert report["overall_passed"] is True
    assert len(report["checkpoints"]) == 1
    cp = report["checkpoints"][0]
    assert cp["passed"] is True
    assert cp["qc_passed"] is True
    assert cp["device"] == "cpu"
    assert cp["peak_vram_mb"] is None
    assert cp["install_time_s"] is not None
    assert cp["load_time_s"] is not None
    assert cp["rtf"] is not None
    assert cp["max_batch"] == 4
    assert report_path.is_file()
    md_text = report_path.with_suffix(".md").read_text(encoding="utf-8")
    assert "(batch 4)" in md_text
    assert "| fake/v1 | model | cpu |" in md_text
    assert "| PASS |" in md_text
    assert "**Overall: PASS**" in md_text
    sample_wav = report_path.parent / cp["passages"][0]["sample_path"]
    assert sample_wav.is_file()

    # Failing WER run returns overall_passed=False and writes FAIL report.
    fail_report_path = tmp_path / "out_fail" / "report.json"
    with (
        WorkerManager() as wm,
        patch.object(cli, "ensure_bundled_revision", return_value=tmp_path),
    ):
        fail_report = cli.run_selftest(
            models=["fake"],
            catalog_path=catalog_path,
            report_path=fail_report_path,
            thresholds_path=thresholds_path,
            passages_dir=passages_dir,
            storage_dir=tmp_path / "storage",
            data_dir=tmp_path / "data",
            worker_manager=wm,
            transcriber=lambda *_args: "wrong unrelated output words",
            hardware=_cpu_hw(),
        )

    assert fail_report["overall_passed"] is False
    assert fail_report["checkpoints"][0]["passed"] is False
    fail_md = fail_report_path.with_suffix(".md").read_text(encoding="utf-8")
    assert "| FAIL |" in fail_md
    assert "was heard as: wrong unrelated output words" in fail_md
    assert "**Overall: FAIL**" in fail_md


def test_selftest_peak_vram_aggregation(tmp_path: Path) -> None:
    catalog_path = _write_synthetic_catalog(tmp_path / "catalog.json", has_cuda=True)
    thresholds_path, passages_dir, text = _write_synthetic_thresholds_and_passages(tmp_path)
    report_path = tmp_path / "vram" / "report.json"

    def _fake_load(_target: Any) -> WorkerLoadInfo:
        return WorkerLoadInfo(
            hello={"adapter": "fake", "adapter_version": "0.1.0", "torch": "2.14.1+cu126"},
            load={"ok": True, "load_time_s": 1.25, "peak_vram_mb": 1024.0},
            pid=1234,
        )

    def _fake_synth(
        _target: Any,
        *,
        out_path: Path,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        import numpy as np
        import soundfile as sf  # type: ignore[import-untyped]

        sr = 24000
        dur = len(text) / 15.0
        t = np.arange(int(sr * dur), dtype=np.float32) / float(sr)
        wave = 0.5 * np.sin(2.0 * np.pi * 440.0 * t)
        sf.write(str(out_path), wave, sr, subtype="PCM_16")
        return {"sample_rate": sr, "duration_s": dur, "rtf": 0.1, "peak_vram_mb": 2048.5}

    with (
        WorkerManager() as wm,
        patch.object(cli, "ensure_bundled_revision", return_value=tmp_path),
        patch.object(wm, "load", side_effect=_fake_load),
        patch.object(wm, "synthesize", side_effect=_fake_synth),
        patch.object(wm, "unload"),
    ):
        report = cli.run_selftest(
            models=["fake"],
            catalog_path=catalog_path,
            report_path=report_path,
            thresholds_path=thresholds_path,
            passages_dir=passages_dir,
            storage_dir=tmp_path / "storage",
            data_dir=tmp_path / "data",
            worker_manager=wm,
            transcriber=lambda *_args: text,
            hardware=_gpu_hw(),
        )

    assert report["overall_passed"] is True
    assert "torch" not in report["environment"]
    assert "cuda" not in report["environment"]
    assert "driver_cuda" in report["environment"]
    assert report["checkpoints"][0]["torch"] == "2.14.1+cu126"
    assert report["checkpoints"][0]["torch_cuda"] == "12.6"
    assert report["checkpoints"][0]["device"] == "cuda:0"
    assert report["checkpoints"][0]["peak_vram_mb"] == pytest.approx(2048.5)


def test_selftest_all_gpu_empty_catalog_and_filter(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    empty_cat_path = tmp_path / "cpu_only.json"
    _write_synthetic_catalog(empty_cat_path, model_id="cpu-only", has_cuda=False, status="active")
    report_path = tmp_path / "empty_gpu" / "report.json"
    rc = cli.main(
        [
            "selftest",
            "--catalog",
            str(empty_cat_path),
            "--models",
            "all-gpu",
            "--report",
            str(report_path),
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "No GPU models in the catalog yet." in out
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["overall_passed"] is True
    assert data["checkpoints"] == []

    # Mixed catalog: active CUDA + retired CUDA + CPU-only -> only active CUDA selected.
    cat_path = tmp_path / "mixed.json"
    _write_synthetic_catalog(cat_path, model_id="gpu-active", has_cuda=True, status="active")
    mixed = json.loads(cat_path.read_text(encoding="utf-8"))
    retired = json.loads(json.dumps(mixed["models"][0]))
    retired["id"] = "gpu-retired"
    retired["status"] = "retired"
    cpu_only = json.loads(json.dumps(mixed["models"][0]))
    cpu_only["id"] = "cpu-only"
    cpu_only["hardware"]["cuda"] = None
    mixed["models"].extend([retired, cpu_only])
    cat_path.write_text(json.dumps(mixed), encoding="utf-8")

    from skald_core.catalog.schema import Catalog

    selected = cli._resolve_selected_checkpoints(
        Catalog.model_validate(mixed),
        ["all-gpu"],
    )
    assert [(m.id, cp.id) for m, cp in selected] == [("gpu-active", "v1")]


def test_selftest_non_bundled_catalog_beats_cache(tmp_path: Path) -> None:
    import hashlib

    from skald_core import net
    from skald_core.catalog.client import get_catalog

    payload_bytes = b"data"
    payload_sha = hashlib.sha256(payload_bytes).hexdigest()

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    storage_dir = tmp_path / "storage"
    thresholds_path, passages_dir, text = _write_synthetic_thresholds_and_passages(
        tmp_path, checkpoint_key="cache-test/v1"
    )

    def _make_catalog(path: Path, revision_id: str) -> Path:
        _write_synthetic_catalog(
            path,
            model_id="cache-test",
            family_adapter="kokoro",
            checkpoint_id="v1",
            bundled=False,
        )
        raw = json.loads(path.read_text(encoding="utf-8"))
        cp = raw["models"][0]["checkpoints"][0]
        cp["default_revision"] = revision_id
        rev = cp["revisions"][0]
        rev["id"] = revision_id
        rev["source"]["ref"] = revision_id
        rev["files"][0]["size"] = len(payload_bytes)
        rev["files"][0]["sha256"] = payload_sha
        path.write_text(json.dumps(raw), encoding="utf-8")
        return path

    _make_catalog(data_dir / "catalog.cache.json", "r_cached")
    cli_catalog_path = _make_catalog(tmp_path / "cli_catalog.json", "r_cli")

    # Confirm cache would normally win when use_cache=True.
    assert get_catalog(data_dir=data_dir, bundled_path=cli_catalog_path).source == "cache"

    requested_urls: list[str] = []

    def _fake_download(url: str, dest: Path, **_kwargs: Any) -> Path:
        requested_urls.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload_bytes)
        return dest

    wm = WorkerManager(
        command_resolver=lambda _t: (
            [sys.executable, "-m", "skald_worker", "--adapter", "fake"],
            dict(os.environ),
        )
    )
    try:
        with patch.object(net, "download", side_effect=_fake_download):
            report = cli.run_selftest(
                models=["cache-test"],
                catalog_path=cli_catalog_path,
                report_path=tmp_path / "cache_test" / "report.json",
                thresholds_path=thresholds_path,
                passages_dir=passages_dir,
                storage_dir=storage_dir,
                data_dir=data_dir,
                worker_manager=wm,
                transcriber=lambda *_args: text,
                hardware=_cpu_hw(),
            )
    finally:
        wm.shutdown()

    assert report["overall_passed"] is True
    assert report["checkpoints"][0]["revision_id"] == "r_cli"
    assert (storage_dir / "models" / "cache-test" / "v1" / "r_cli" / ".complete").is_file()
    assert requested_urls
    assert all("r_cli" in u and "r_cached" not in u for u in requested_urls)


def test_selftest_packs_cpu_and_cuda_smoke(short_tmp: Path) -> None:
    shared_vendor = short_tmp / "v"
    # CPU smoke pack passes on CPU.
    cpu_storage, cpu_src, cpu_data, cpu_pm = _make_fake_pack_env(
        short_tmp / "cpu_pack",
        family="torch-cpu-smoke",
        backend="cpu",
        check_code=(
            'import json\nprint(json.dumps({"adapter": "torch-cpu-smoke", '
            '"torch": "2.14.1+cpu", "cuda": None, "device": "cpu"}))\n'
        ),
        vendor_dir=shared_vendor,
    )
    with patch.object(cli, "_probe_driver_cuda_version", return_value=None):
        cpu_report = cli.run_selftest(
            packs=["torch-cpu-smoke"],
            report_path=short_tmp / "cpu_report" / "report.json",
            storage_dir=cpu_storage,
            data_dir=cpu_data,
            packs_source_dir=cpu_src,
            pack_manager=cpu_pm,
            hardware=_cpu_hw(),
        )
    assert cpu_report["overall_passed"] is True
    assert cpu_report["packs"][0]["torch"] == "2.14.1+cpu"
    assert cpu_report["packs"][0]["torch_cuda"] is None
    assert cpu_report["packs"][0]["device"] == "cpu"
    assert "torch" not in cpu_report["environment"]
    assert "cuda" not in cpu_report["environment"]
    assert cpu_report["environment"]["driver_cuda"] is None

    # CUDA smoke pack passes when device is cuda:0; driver_cuda stays separate from torch_cuda.
    cu_ok_storage, cu_ok_src, cu_ok_data, cu_ok_pm = _make_fake_pack_env(
        short_tmp / "cu_ok",
        family="torch-cu12-smoke",
        backend="cu126",
        check_code=(
            'import json\nprint(json.dumps({"adapter": "torch-cu12-smoke", '
            '"torch": "2.14.1+cu126", "cuda": "12.6", "device": "cuda:0"}))\n'
        ),
        vendor_dir=shared_vendor,
    )
    with patch.object(cli, "_probe_driver_cuda_version", return_value="12.8"):
        cu_ok_report = cli.run_selftest(
            packs=["torch-cu12-smoke"],
            report_path=short_tmp / "cu_ok_report" / "report.json",
            storage_dir=cu_ok_storage,
            data_dir=cu_ok_data,
            packs_source_dir=cu_ok_src,
            pack_manager=cu_ok_pm,
            hardware=_gpu_hw(),
        )
    assert cu_ok_report["overall_passed"] is True
    assert cu_ok_report["packs"][0]["device"] == "cuda:0"
    assert cu_ok_report["packs"][0]["torch"] == "2.14.1+cu126"
    assert cu_ok_report["packs"][0]["torch_cuda"] == "12.6"
    assert cu_ok_report["environment"]["driver_cuda"] == "12.8"
    assert "cuda" not in cu_ok_report["environment"]
    assert "torch" not in cu_ok_report["environment"]
    cu_md = (short_tmp / "cu_ok_report" / "report.md").read_text(encoding="utf-8")
    assert "**Driver CUDA:** 12.8" in cu_md
    assert "2.14.1+cu126 / 12.6" in cu_md

    # CUDA smoke pack FAILS when CUDA is not visible (reports device="cpu").
    cu_fail_storage, cu_fail_src, cu_fail_data, cu_fail_pm = _make_fake_pack_env(
        short_tmp / "cu_fail",
        family="torch-cu12-smoke",
        backend="cu126",
        check_code=(
            'import json\nprint(json.dumps({"adapter": "torch-cu12-smoke", '
            '"torch": "2.14.1+cu126", "cuda": "12.6", "device": "cpu"}))\n'
        ),
        vendor_dir=shared_vendor,
    )
    cu_fail_report = cli.run_selftest(
        packs=["torch-cu12-smoke"],
        report_path=short_tmp / "cu_fail_report" / "report.json",
        storage_dir=cu_fail_storage,
        data_dir=cu_fail_data,
        packs_source_dir=cu_fail_src,
        pack_manager=cu_fail_pm,
        hardware=_gpu_hw(),
    )
    assert cu_fail_report["overall_passed"] is False
    assert cu_fail_report["packs"][0]["passed"] is False
    assert any("CUDA is not visible" in r for r in cu_fail_report["packs"][0]["failure_reasons"])

    # Missing pack records install failure cleanly.
    miss_report = cli.run_selftest(
        packs=["does-not-exist"],
        report_path=short_tmp / "miss_report" / "report.json",
        storage_dir=cpu_storage,
        data_dir=cpu_data,
        packs_source_dir=cpu_src,
        pack_manager=cpu_pm,
        hardware=_cpu_hw(),
    )
    assert miss_report["overall_passed"] is False
    assert miss_report["packs"][0]["passed"] is False


def test_selftest_gpu_model_does_not_fit_fails_on_gpu_host(tmp_path: Path) -> None:
    # Reviewer R1-1 probe: T4 with 15360 MiB and a model needing 16 GB VRAM (plus CPU tier).
    catalog_path = _write_synthetic_catalog(tmp_path / "gpu_too_big.json", has_cuda=True)
    raw = json.loads(catalog_path.read_text(encoding="utf-8"))
    raw["models"][0]["hardware"]["cuda"]["min_vram_gb"] = 16.0
    catalog_path.write_text(json.dumps(raw), encoding="utf-8")

    thresholds_path, passages_dir, text = _write_synthetic_thresholds_and_passages(tmp_path)
    report_path = tmp_path / "r1_1" / "report.json"

    with WorkerManager() as wm:
        report = cli.run_selftest(
            models=["all-gpu"],
            catalog_path=catalog_path,
            report_path=report_path,
            thresholds_path=thresholds_path,
            passages_dir=passages_dir,
            storage_dir=tmp_path / "storage",
            data_dir=tmp_path / "data",
            worker_manager=wm,
            transcriber=lambda *_args: text,
            hardware=_gpu_hw(),
        )

    assert report["overall_passed"] is False
    cp = report["checkpoints"][0]
    assert cp["passed"] is False
    assert cp["device"] == "cpu"
    assert cp["fit_reason"] == "not_enough_vram"
    assert cp["peak_vram_mb"] is None
    assert any("not_enough_vram" in r for r in cp["failure_reasons"])
    md_text = report_path.with_suffix(".md").read_text(encoding="utf-8")
    assert "not_enough_vram" in md_text
    assert "**Overall: FAIL**" in md_text

    # CPU-only model (cuda: null, like Kokoro) still passes on a GPU host.
    cpu_cat = _write_synthetic_catalog(tmp_path / "cpu_only.json", has_cuda=False)
    cpu_report_path = tmp_path / "r1_1_cpu" / "report.json"
    with (
        WorkerManager() as wm,
        patch.object(cli, "ensure_bundled_revision", return_value=tmp_path),
    ):
        cpu_report = cli.run_selftest(
            models=["fake"],
            catalog_path=cpu_cat,
            report_path=cpu_report_path,
            thresholds_path=thresholds_path,
            passages_dir=passages_dir,
            storage_dir=tmp_path / "storage",
            data_dir=tmp_path / "data",
            worker_manager=wm,
            transcriber=lambda *_args: text,
            hardware=_gpu_hw(),
        )
    assert cpu_report["overall_passed"] is True
    assert cpu_report["checkpoints"][0]["device"] == "cpu"
    assert cpu_report["checkpoints"][0]["fit_reason"] is None


def test_selftest_main_exit_codes(tmp_path: Path) -> None:
    from skald_core.verify.intelligibility import load_thresholds

    catalog_path = _write_synthetic_catalog(tmp_path / "catalog.json")
    thresholds_path, passages_dir, text = _write_synthetic_thresholds_and_passages(tmp_path)
    loaded_thresholds = load_thresholds(thresholds_path)
    passages = sorted((passages_dir / "en-us").glob("*.txt"))

    def _run_main(report_name: str, transcript: str) -> int:
        report_path = tmp_path / report_name / "report.json"
        with (
            patch.object(cli, "load_thresholds", return_value=loaded_thresholds),
            patch.object(cli, "load_passages", return_value=passages),
            patch.object(cli, "ensure_bundled_revision", return_value=tmp_path),
            patch.object(cli, "probe_hardware", return_value=_cpu_hw()),
            patch.object(cli, "FasterWhisperTranscriber", return_value=lambda *_a: transcript),
        ):
            return cli.main(
                [
                    "selftest",
                    "--models",
                    "fake",
                    "--catalog",
                    str(catalog_path),
                    "--report",
                    str(report_path),
                ]
            )

    assert _run_main("main_pass", text) == 0
    assert _run_main("main_fail", "wrong unrelated output words") == 1


def test_selftest_cli_arg_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["selftest"])
    assert exc_info.value.code == 2

    rc = cli.main(
        [
            "selftest",
            "--models",
            "no-such-model",
            "--catalog",
            str(_REPO_ROOT / "catalog" / "catalog.json"),
            "--report",
            str(tmp_path / "report.json"),
        ]
    )
    assert rc == 1
    assert "Unknown model id" in capsys.readouterr().err


def test_selftest_r2_prerequisites(short_tmp: Path) -> None:
    # R2-1: cuda-only model (cpu: null) on a host with NO detected GPU fails with needs_nvidia_gpu.
    cat_path = _write_synthetic_catalog(short_tmp / "cuda_only.json", has_cuda=True)
    raw = json.loads(cat_path.read_text(encoding="utf-8"))
    raw["models"][0]["hardware"]["cpu"] = None
    cat_path.write_text(json.dumps(raw), encoding="utf-8")

    thresholds_path, passages_dir, text = _write_synthetic_thresholds_and_passages(short_tmp)
    report_path = short_tmp / "r2_1" / "report.json"

    with WorkerManager() as wm:
        report = cli.run_selftest(
            models=["all-gpu"],
            catalog_path=cat_path,
            report_path=report_path,
            thresholds_path=thresholds_path,
            passages_dir=passages_dir,
            storage_dir=short_tmp / "storage",
            data_dir=short_tmp / "data",
            worker_manager=wm,
            transcriber=lambda *_args: text,
            hardware=_cpu_hw(),
        )
    assert report["overall_passed"] is False
    cp = report["checkpoints"][0]
    assert cp["passed"] is False
    assert cp["device"] == "cpu"
    assert cp["fit_reason"] == "needs_nvidia_gpu"
    assert any("needs_nvidia_gpu" in r for r in cp["failure_reasons"])

    # R2-2: torch_cuda is derived from torch version directly (hello.torch_cuda ignored).
    cat2 = _write_synthetic_catalog(short_tmp / "r2_2.json", has_cuda=True)

    def _fake_load(_target: Any) -> WorkerLoadInfo:
        return WorkerLoadInfo(
            hello={
                "adapter": "fake",
                "adapter_version": "0.1.0",
                "torch": "2.6.0+cu126",
                "torch_cuda": "99.9",
            },
            load={"ok": True, "load_time_s": 0.1, "peak_vram_mb": 100.0},
            pid=1,
        )

    def _fake_synth(_target: Any, *, out_path: Path, **_kwargs: Any) -> dict[str, Any]:
        import numpy as np
        import soundfile as sf  # type: ignore[import-untyped]

        sr = 24000
        dur = len(text) / 15.0
        t = np.arange(int(sr * dur), dtype=np.float32) / float(sr)
        sf.write(str(out_path), 0.5 * np.sin(2.0 * np.pi * 440.0 * t), sr, subtype="PCM_16")
        return {"sample_rate": sr, "duration_s": dur, "rtf": 0.1}

    with (
        WorkerManager() as wm,
        patch.object(cli, "ensure_bundled_revision", return_value=short_tmp),
        patch.object(wm, "load", side_effect=_fake_load),
        patch.object(wm, "synthesize", side_effect=_fake_synth),
        patch.object(wm, "unload"),
    ):
        r2_2_report = cli.run_selftest(
            models=["fake"],
            catalog_path=cat2,
            report_path=short_tmp / "r2_2" / "report.json",
            thresholds_path=thresholds_path,
            passages_dir=passages_dir,
            storage_dir=short_tmp / "storage",
            data_dir=short_tmp / "data",
            worker_manager=wm,
            transcriber=lambda *_args: text,
            hardware=_gpu_hw(),
        )
    assert r2_2_report["checkpoints"][0]["torch_cuda"] == "12.6"

    # R2-3: failed pack summary-table cell shows 'failed', while details stay under ## Failures.
    cu_fail_storage, cu_fail_src, cu_fail_data, cu_fail_pm = _make_fake_pack_env(
        short_tmp / "r2_3",
        family="torch-cu12-smoke",
        backend="cu126",
        check_code=(
            'import json\nprint(json.dumps({"adapter": "torch-cu12-smoke", '
            '"torch": "2.14.1+cu126", "cuda": "12.6", "device": "cpu"}))\n'
        ),
    )
    r2_3_path = short_tmp / "r2_3_report" / "report.json"
    cli.run_selftest(
        packs=["torch-cu12-smoke"],
        report_path=r2_3_path,
        storage_dir=cu_fail_storage,
        data_dir=cu_fail_data,
        packs_source_dir=cu_fail_src,
        pack_manager=cu_fail_pm,
        hardware=_gpu_hw(),
    )
    md = r2_3_path.with_suffix(".md").read_text(encoding="utf-8")
    summary_line = next(line for line in md.splitlines() if line.startswith("| torch-cu12-smoke |"))
    assert "| failed | - | FAIL |" in summary_line
    assert "CUDA is not visible" not in summary_line
    failures_section = md.split("## Failures", 1)[1]
    assert "CUDA is not visible" in failures_section


def test_selftest_provisional_reporting_and_exit_codes(short_tmp: Path) -> None:
    from skald_core.verify.intelligibility import load_thresholds

    cat_path = _write_synthetic_catalog(short_tmp / "prov_cat.json")
    passages_dir = short_tmp / "prov_passages"
    (passages_dir / "en-us").mkdir(parents=True)
    text = "Hello provisional self test passage."
    (passages_dir / "en-us" / "01.txt").write_text(text, encoding="utf-8")

    thresholds = {
        "schema_version": 1,
        "whisper_settings": {"device": "cpu", "compute_type": "int8", "temperature": 0.0},
        "whisper_models": {
            "small": {
                "repo": "Systran/faster-whisper-small",
                "revision": "5" * 40,
                "license": "MIT",
            }
        },
        "checkpoints": {
            "fake/v1": {
                "en-us": {
                    "voice": "fake_narrator",
                    "metric": "wer",
                    "provisional": True,
                    "max_error_rate": None,
                    "whisper_size": "small",
                    "whisper_repo": "Systran/faster-whisper-small",
                    "whisper_revision": "5" * 40,
                    "reference_cps": None,
                    "duration_ratio_min": 0.5,
                    "duration_ratio_max": 2.0,
                }
            }
        },
    }
    thresholds_path = short_tmp / "prov_thresholds.json"
    thresholds_path.write_text(json.dumps(thresholds), encoding="utf-8")
    loaded = load_thresholds(thresholds_path)
    passages = sorted((passages_dir / "en-us").glob("*.txt"))

    report_path = short_tmp / "prov_out" / "report.json"
    with (
        patch.object(cli, "load_thresholds", return_value=loaded),
        patch.object(cli, "load_passages", return_value=passages),
        patch.object(cli, "ensure_bundled_revision", return_value=short_tmp),
        patch.object(cli, "probe_hardware", return_value=_cpu_hw()),
        patch.object(cli, "FasterWhisperTranscriber", return_value=lambda *_a: "different words"),
    ):
        rc = cli.main(
            [
                "selftest",
                "--models",
                "fake",
                "--catalog",
                str(cat_path),
                "--report",
                str(report_path),
            ]
        )
    assert rc == 0
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["overall_passed"] is True
    assert data["overall_provisional"] is True
    assert data["checkpoints"][0]["provisional"] is True
    md = report_path.with_suffix(".md").read_text(encoding="utf-8")
    assert "| PROVISIONAL |" in md
    assert "n/a (provisional)" in md
    assert "**Overall: PROVISIONAL — thresholds pending**" in md

    # QC failure (clipping) on a provisional row still fails with exit code 1.
    def _clip_synth(_target: Any, *, out_path: Path, **_kwargs: Any) -> dict[str, Any]:
        import numpy as np
        import soundfile as sf  # type: ignore[import-untyped]

        sr = 24000
        sf.write(str(out_path), np.full(sr, 1.0, dtype=np.float32), sr, subtype="PCM_16")
        return {"sample_rate": sr, "duration_s": 1.0, "rtf": 0.1}

    fail_path = short_tmp / "prov_fail" / "report.json"
    with (
        WorkerManager() as wm,
        patch.object(cli, "ensure_bundled_revision", return_value=short_tmp),
        patch.object(
            wm,
            "synthesize_batch",
            side_effect=lambda target, items: [_clip_synth(target, **item) for item in items],
        ),
    ):
        fail_report = cli.run_selftest(
            models=["fake"],
            catalog_path=cat_path,
            report_path=fail_path,
            thresholds_path=thresholds_path,
            passages_dir=passages_dir,
            storage_dir=short_tmp / "storage",
            data_dir=short_tmp / "data",
            worker_manager=wm,
            transcriber=lambda *_a: text,
            hardware=_cpu_hw(),
        )
    assert fail_report["overall_passed"] is False
    assert fail_report["overall_provisional"] is False
    fail_md = fail_path.with_suffix(".md").read_text(encoding="utf-8")
    assert "**Overall: FAIL**" in fail_md


def test_selftest_report_includes_worker_error_kind_and_details(tmp_path: Path) -> None:
    cat_path = tmp_path / "catalog.json"
    _write_synthetic_catalog(cat_path, model_id="tb-model", has_cuda=False, status="active")
    thresholds_path, passages_dir, text = _write_synthetic_thresholds_and_passages(
        tmp_path, checkpoint_key="tb-model/v1"
    )
    report_path = tmp_path / "err_report" / "report.json"

    with (
        WorkerManager() as wm,
        patch.object(cli, "ensure_bundled_revision", return_value=tmp_path),
        patch.object(
            wm,
            "load",
            side_effect=SkaldError(
                "internal",
                "Internal error",
                details="Invalid device argument ",
            ),
        ),
    ):
        report = cli.run_selftest(
            models=["tb-model"],
            catalog_path=cat_path,
            report_path=report_path,
            thresholds_path=thresholds_path,
            passages_dir=passages_dir,
            storage_dir=tmp_path / "storage",
            data_dir=tmp_path / "data",
            worker_manager=wm,
            transcriber=lambda *_a: text,
            hardware=_cpu_hw(),
        )

    assert report["overall_passed"] is False
    reasons = report["checkpoints"][0]["failure_reasons"]
    assert reasons == ["internal: Invalid device argument"]
    md = report_path.with_suffix(".md").read_text(encoding="utf-8")
    summary_line = next(line for line in md.splitlines() if line.startswith("| tb-model/v1 |"))
    assert "internal: Invalid device argument" in summary_line
    assert "## Failures" in md
    failures_section = md.split("## Failures", 1)[1]
    assert "internal: Invalid device argument" in failures_section


def test_selftest_relays_worker_traceback_stderr_capped_at_40_lines(
    caplog: pytest.LogCaptureFixture,
) -> None:
    import logging
    import sys

    from skald_core.workers.manager import MAX_EXCEPTION_CONTINUATION_LINES, _WorkerProcess

    assert MAX_EXCEPTION_CONTINUATION_LINES == 40
    script = (
        "import sys\n"
        "sys.stderr.write('2026-12-25 00:00:00,000 ERROR [skald_worker.protocol] "
        "Unhandled error in worker method worker.load\\n')\n"
        "sys.stderr.write('Traceback (most recent call last):\\n')\n"
        "for i in range(46):\n"
        "    sys.stderr.write(f'  File \"frame_{i}.py\", line {i}, in fn\\n')\n"
        "sys.stderr.write('RuntimeError: Invalid device argument\\n')\n"
        "sys.stderr.flush()\n"
    )
    with caplog.at_level(logging.WARNING, logger="skald_core.workers.manager"):
        proc = _WorkerProcess("chatterbox", [sys.executable, "-c", script], {})
        proc.proc.wait(timeout=5)
        proc.kill_and_close()

    error_msgs = [r.message for r in caplog.records if r.levelno == logging.ERROR]
    # ERROR header + Traceback header + 40 continuations (frame_0..frame_39); frame_40+ dropped.
    assert any("Unhandled error in worker method worker.load" in m for m in error_msgs)
    assert any("Traceback (most recent call last):" in m for m in error_msgs)
    assert any('File "frame_0.py"' in m for m in error_msgs)
    assert any('File "frame_39.py"' in m for m in error_msgs)
    assert not any('File "frame_40.py"' in m for m in error_msgs)
    assert not any("RuntimeError: Invalid device argument" in m for m in error_msgs)
    assert len(error_msgs) == 2 + MAX_EXCEPTION_CONTINUATION_LINES

    # A typical short traceback relays every line including the exception message.
    caplog.clear()
    short_script = (
        "import sys\n"
        "sys.stderr.write('2026-12-25 00:00:00,000 ERROR [skald_worker.protocol] "
        "Unhandled error in worker method worker.load\\n')\n"
        "sys.stderr.write('Traceback (most recent call last):\\n')\n"
        "sys.stderr.write('  File \"chatterbox.py\", line 400, in load\\n')\n"
        "sys.stderr.write('    torch.cuda.reset_peak_memory_stats(device)\\n')\n"
        "sys.stderr.write('RuntimeError: Invalid device argument\\n')\n"
        "sys.stderr.flush()\n"
    )
    with caplog.at_level(logging.WARNING, logger="skald_core.workers.manager"):
        proc2 = _WorkerProcess("chatterbox", [sys.executable, "-c", short_script], {})
        proc2.proc.wait(timeout=5)
        proc2.kill_and_close()

    short_errors = [r.message for r in caplog.records if r.levelno == logging.ERROR]
    assert any("Traceback (most recent call last):" in m for m in short_errors)
    assert any('File "chatterbox.py", line 400, in load' in m for m in short_errors)
    assert any("RuntimeError: Invalid device argument" in m for m in short_errors)


def test_selftest_duration_uncalibrated_report_and_chars_per_s(
    short_tmp: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from skald_core.verify.intelligibility import load_thresholds

    cat_path = _write_synthetic_catalog(short_tmp / "uncal_cat.json")
    passages_dir = short_tmp / "uncal_passages"
    (passages_dir / "en-us").mkdir(parents=True)
    text = "Hello uncalibrated self test passage."
    (passages_dir / "en-us" / "01.txt").write_text(text, encoding="utf-8")

    thresholds = {
        "schema_version": 1,
        "whisper_settings": {"device": "cpu", "compute_type": "int8", "temperature": 0.0},
        "whisper_models": {
            "small": {
                "repo": "Systran/faster-whisper-small",
                "revision": "5" * 40,
                "license": "MIT",
            }
        },
        "checkpoints": {
            "fake/v1": {
                "en-us": {
                    "voice": "fake_narrator",
                    "metric": "wer",
                    "provisional": False,
                    "duration_uncalibrated": True,
                    "max_error_rate": 0.08,
                    "whisper_size": "small",
                    "whisper_repo": "Systran/faster-whisper-small",
                    "whisper_revision": "5" * 40,
                    "reference_cps": None,
                    "duration_ratio_min": 0.5,
                    "duration_ratio_max": 2.0,
                }
            }
        },
    }
    thresholds_path = short_tmp / "uncal_thresholds.json"
    thresholds_path.write_text(json.dumps(thresholds), encoding="utf-8")
    loaded = load_thresholds(thresholds_path)
    passages = sorted((passages_dir / "en-us").glob("*.txt"))

    report_path = short_tmp / "uncal_out" / "report.json"
    with (
        patch.object(cli, "load_thresholds", return_value=loaded),
        patch.object(cli, "load_passages", return_value=passages),
        patch.object(cli, "ensure_bundled_revision", return_value=short_tmp),
        patch.object(cli, "probe_hardware", return_value=_cpu_hw()),
        patch.object(cli, "FasterWhisperTranscriber", return_value=lambda *_a: text),
    ):
        rc = cli.main(
            [
                "selftest",
                "--models",
                "fake",
                "--catalog",
                str(cat_path),
                "--report",
                str(report_path),
            ]
        )
    assert rc == 0
    stdout = capsys.readouterr().out
    assert "cps=" in stdout

    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert data["overall_passed"] is True
    assert data["overall_provisional"] is False
    passage_rec = data["checkpoints"][0]["passages"][0]
    assert passage_rec["duration_uncalibrated"] is True
    assert passage_rec["chars_per_s"] > 0.0
    assert passage_rec["qc"]["duration_ratio"] is None

    md = report_path.with_suffix(".md").read_text(encoding="utf-8")
    assert "| RTF | Chars/s | Duration Ratio |" in md
    assert "n/a (uncalibrated)" in md
    assert f"{passage_rec['chars_per_s']:.2f}" in md
    assert "**Overall: PASS" in md
