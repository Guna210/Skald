"""Command-line entry point for Skald verification (`python -m skald_core.cli`).

Self-test `report.json` schema (``schema_version: 1``):
- ``schema_version``: int (``1``)
- ``timestamp_utc``: ISO-8601 UTC timestamp string
- ``overall_passed``: bool (true when all requested packs and checkpoints pass)
- ``catalog_path``: path string of the catalog used
- ``thresholds_path``: path string of the thresholds file used
- ``environment``: dict with ``skald_version``, ``python``, ``os``, ``cpu_model``,
  ``logical_cores``, ``ram_total_gb``, ``gpus``, ``gpu_name``, ``driver_version``,
  ``driver_cuda`` (from ``nvidia-smi``), ``onnxruntime``, ``adapter_versions``, ``git_commit``
- ``packs``: list of dicts with ``name``, ``accel``, ``pack_dir``, ``install_time_s``,
  ``torch``, ``torch_cuda``, ``device``, ``passed``, ``failure_reasons``
- ``checkpoints``: list of dicts with ``model_id``, ``checkpoint_id``, ``revision_id``,
  ``adapter``, ``adapter_version``, ``device``, ``torch``, ``torch_cuda``, ``fit_reason``,
  ``install_time_s``, ``load_time_s``, ``rtf``, ``peak_vram_mb``, ``max_batch``, ``qc_passed``,
  ``passed``, ``failure_reasons``, ``passages``
- each entry in ``passages``: dict with ``language``, ``passage_name``, ``voice``, ``seed``,
  ``whisper_size``, ``whisper_revision``, ``metric``, ``error_rate``, ``max_error_rate``,
  ``char_count``, ``speech_duration_s``, ``total_duration_s``, ``chars_per_s``, ``rtf``,
  ``synth_wall_s``, ``transcribe_wall_s``, ``qc``, ``reference_text``, ``transcript``,
  ``sample_path``, ``passed``, ``failure_reasons``, ``peak_vram_mb``
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import platform
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from skald_core import __version__
from skald_core.__main__ import check_forbidden_packages
from skald_core.catalog.client import get_adapters_path
from skald_core.catalog.schema import (
    _REPO_ROOT,
    Catalog,
    CatalogCheckpoint,
    CatalogHardware,
    CatalogModel,
    effective_checkpoint_hardware,
)
from skald_core.catalog.validate import load_adapter_versions
from skald_core.hardware.fit import rate_model_fit
from skald_core.hardware.probe import _find_nvidia_smi, probe_hardware
from skald_core.jobs.manager import JobManager
from skald_core.models.bundled import default_bundled_dest_dir, ensure_bundled_revision
from skald_core.models.installer import submit_model_install
from skald_core.packs.manager import (
    PackManager,
    _pack_python_path,
    build_python_env,
    resolve_worker_wheel,
)
from skald_core.project.store import atomic_write_json
from skald_core.rpc.server import SkaldError
from skald_core.schemas import HardwareInfo
from skald_core.storage import get_data_dir, get_storage_dir
from skald_core.verify.intelligibility import (
    DEFAULT_BASE_SEED,
    DEFAULT_PASSAGES_DIR,
    DEFAULT_THRESHOLDS_PATH,
    BatchedChunks,
    FasterWhisperTranscriber,
    PassageEvalResult,
    TranscribeFn,
    evaluate_passage,
    load_passages,
    load_thresholds,
    passage_items,
)
from skald_core.workers.manager import WorkerManager, WorkerTarget, device_from_fit

REPORT_SCHEMA_VERSION = 1
_CUDA_VERSION_RE = re.compile(r"CUDA Version:\s*([0-9]+(?:\.[0-9]+)*)")
_TORCH_CUDA_TAG_RE = re.compile(r"\+cu(\d+)(\d)$")
_CHECK_TIMEOUT_S = 120.0
_PROBE_TIMEOUT_S = 5.0


def _cuda_from_torch_version(torch_ver: str | None) -> str | None:
    if not torch_ver:
        return None
    match = _TORCH_CUDA_TAG_RE.search(torch_ver)
    return f"{match.group(1)}.{match.group(2)}" if match else None


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _split_list_args(raw: Sequence[str] | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    for item in raw:
        for part in item.split(","):
            cleaned = part.strip()
            if cleaned:
                out.append(cleaned)
    return out


def _max_optional_float(current: float | None, candidate: Any) -> float | None:
    if isinstance(candidate, (int, float)) and not isinstance(candidate, bool):
        val = float(candidate)
        return val if current is None else max(current, val)
    return current


def _probe_driver_cuda_version() -> str | None:
    binary = _find_nvidia_smi()
    if binary is None:
        return None
    try:
        proc = subprocess.run(  # noqa: UP022
            [binary],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_PROBE_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    match = _CUDA_VERSION_RE.search(proc.stdout)
    return match.group(1) if match else None


def _probe_git_commit() -> str | None:
    try:
        proc = subprocess.run(  # noqa: UP022
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(_REPO_ROOT),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_PROBE_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    commit = proc.stdout.strip()
    return commit or None


def _probe_onnxruntime_version() -> str | None:
    try:
        return importlib.metadata.version("onnxruntime")
    except importlib.metadata.PackageNotFoundError:
        return None


def _collect_environment(hw: HardwareInfo) -> dict[str, Any]:
    primary_gpu = hw.gpus[0] if hw.gpus else None
    adapter_versions = dict(load_adapter_versions(get_adapters_path()))
    return {
        "skald_version": __version__,
        "python": platform.python_version(),
        "os": f"{hw.os} ({platform.platform()})",
        "cpu_model": hw.cpu_model,
        "logical_cores": hw.logical_cores,
        "ram_total_gb": round(hw.ram_total_bytes / (1024**3), 2),
        "gpus": [gpu.model_dump(mode="json") for gpu in hw.gpus],
        "gpu_name": primary_gpu.name if primary_gpu is not None else None,
        "driver_version": primary_gpu.driver_version if primary_gpu is not None else None,
        "driver_cuda": _probe_driver_cuda_version(),
        "onnxruntime": _probe_onnxruntime_version(),
        "adapter_versions": adapter_versions,
        "git_commit": _probe_git_commit(),
    }


class _SyncJobRunner:
    """Runs `JobManager` jobs synchronously while logging progress to stdout."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[str, threading.Event] = {}
        self._finished: dict[str, dict[str, Any]] = {}
        self.manager = JobManager(max_workers=1, notify_fn=self._on_notify, progress_interval_s=0.5)

    def _on_notify(self, method: str, params: BaseModel | dict[str, Any]) -> None:
        payload = params.model_dump(mode="json") if isinstance(params, BaseModel) else dict(params)
        if method == "job.log":
            level = str(payload.get("level", "info")).upper()
            msg = str(payload.get("message", ""))
            print(f"  [{level}] {msg}", file=sys.stderr, flush=True)
            return
        if method == "job.finished":
            job_id = str(payload["job_id"])
            with self._lock:
                self._finished[job_id] = payload
                ev = self._events.setdefault(job_id, threading.Event())
                ev.set()

    def run(self, submit_fn: Callable[[JobManager], str]) -> dict[str, Any]:
        job_id = submit_fn(self.manager)
        with self._lock:
            ev = self._events.setdefault(job_id, threading.Event())
        ev.wait()
        with self._lock:
            finished = self._finished.pop(job_id)
            self._events.pop(job_id, None)
        status = finished.get("status")
        if status == "succeeded":
            result = finished.get("result")
            return dict(result) if isinstance(result, dict) else {}
        err = finished.get("error") or {}
        if isinstance(err, dict):
            data = err.get("data") or {}
            kind = data.get("kind", "internal") if isinstance(data, dict) else "internal"
            msg = err.get("message", f"Job {job_id} ended with status {status}")
            details = data.get("details") if isinstance(data, dict) else None
            raise RuntimeError(f"{kind}: {msg}" + (f" ({details})" if details else ""))
        raise RuntimeError(f"Job {job_id} ended with status {status}")

    def shutdown(self) -> None:
        self.manager.shutdown(timeout=5.0)


def _extract_last_json_dict(*streams: str) -> dict[str, Any] | None:
    for text in streams:
        for line in reversed(text.splitlines()):
            stripped = line.strip()
            if not stripped.startswith("{"):
                continue
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed
    return None


def _resolve_pack_accel(pack_manager: PackManager, pack_name: str, hw: HardwareInfo) -> str:
    try:
        lockfile = pack_manager.resolve_lockfile(pack_name, accel=None)
    except ValueError:
        return "cu12" if hw.gpus else "cpu"
    stem = lockfile.stem
    return stem.split("-", 1)[1] if "-" in stem else ("cu12" if hw.gpus else "cpu")


def _run_pack_check(
    pack_name: str,
    *,
    job_runner: _SyncJobRunner,
    pack_manager: PackManager,
    packs_source_dir: Path,
    hw: HardwareInfo,
) -> dict[str, Any]:
    print(f"[selftest] Pack: {pack_name}", flush=True)
    accel = "unknown"
    t0 = time.monotonic()
    custom_check = packs_source_dir / pack_name / "check.py"
    worker_wheel: Path | None = None
    try:
        accel = _resolve_pack_accel(pack_manager, pack_name, hw)
        if not custom_check.is_file():
            worker_wheel = resolve_worker_wheel()
        res = job_runner.run(
            lambda jm: pack_manager.submit_install(
                jm, pack_name, accel=accel, worker_wheel=worker_wheel
            )
        )
    except Exception as exc:
        install_time_s = round(time.monotonic() - t0, 3)
        return {
            "name": pack_name,
            "accel": accel,
            "pack_dir": None,
            "install_time_s": install_time_s,
            "torch": None,
            "torch_cuda": None,
            "device": None,
            "passed": False,
            "failure_reasons": [_format_exception_reason(exc)],
        }

    install_time_s = round(time.monotonic() - t0, 3)
    pack_dir = Path(str(res["pack_dir"]))
    pack_python = _pack_python_path(pack_dir)
    custom_check = packs_source_dir / pack_name / "check.py"
    if custom_check.is_file():
        cmd = [str(pack_python), str(custom_check)]
    else:
        cmd = [str(pack_python), "-m", "skald_worker", "--adapter", pack_name, "--check"]

    failure_reasons: list[str] = []
    torch_ver: str | None = None
    torch_cuda: str | None = None
    device: str | None = None

    try:
        proc = subprocess.run(  # noqa: UP022
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=build_python_env(),
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_CHECK_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        failure_reasons.append(f"Pack check failed to execute: {exc}")
    else:
        parsed = _extract_last_json_dict(proc.stdout, proc.stderr)
        if proc.returncode != 0:
            detail = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
            failure_reasons.append(f"Pack check exited with code {proc.returncode}: {detail}")
        if parsed is None:
            failure_reasons.append("Pack check did not emit valid JSON output.")
        else:
            raw_torch = parsed.get("torch")
            raw_cuda = parsed.get("cuda")
            raw_device = parsed.get("device")
            torch_ver = raw_torch if isinstance(raw_torch, str) and raw_torch else None
            torch_cuda = raw_cuda if isinstance(raw_cuda, str) and raw_cuda else None
            device = raw_device if isinstance(raw_device, str) and raw_device else None
            if accel != "cpu":
                if device is None or not device.startswith("cuda"):
                    failure_reasons.append(f"CUDA is not visible to PyTorch (device={device!r})")
            else:
                if device != "cpu":
                    failure_reasons.append(f"Expected CPU smoke pack device='cpu', got {device!r}")
                if not torch_ver:
                    failure_reasons.append("CPU smoke pack did not report a torch version.")

    passed = not failure_reasons
    status = "PASS" if passed else "FAIL"
    print(
        f"  [{status}] {pack_name} ({accel}) install={install_time_s:.2f}s "
        f"torch={torch_ver} torch_cuda={torch_cuda} device={device}",
        flush=True,
    )
    return {
        "name": pack_name,
        "accel": accel,
        "pack_dir": str(pack_dir),
        "install_time_s": install_time_s,
        "torch": torch_ver,
        "torch_cuda": torch_cuda,
        "device": device,
        "passed": passed,
        "failure_reasons": failure_reasons,
    }


def _resolve_selected_checkpoints(
    catalog: Catalog,
    model_tokens: Sequence[str],
) -> list[tuple[CatalogModel, CatalogCheckpoint]]:
    selected: list[tuple[CatalogModel, CatalogCheckpoint]] = []
    seen: set[tuple[str, str]] = set()

    def _add(model: CatalogModel, cp: CatalogCheckpoint) -> None:
        key = (model.id, cp.id)
        if key not in seen:
            seen.add(key)
            selected.append((model, cp))

    for token in model_tokens:
        if token == "all-gpu":
            gpu_models = [
                (m, cp)
                for m in catalog.models
                if m.status == "active"
                for cp in m.checkpoints
                if effective_checkpoint_hardware(m, cp).cuda is not None
            ]
            if not gpu_models:
                print("No GPU models in the catalog yet.", flush=True)
                continue
            for m, cp in gpu_models:
                _add(m, cp)
        elif "/" in token:
            model_id, cp_id = token.split("/", 1)
            model = next((m for m in catalog.models if m.id == model_id), None)
            if model is None:
                raise ValueError(f"Unknown model id {model_id!r} in catalog.")
            found_cp = next((c for c in model.checkpoints if c.id == cp_id), None)
            if found_cp is None:
                raise ValueError(f"Unknown checkpoint id {cp_id!r} for model {model_id!r}.")
            _add(model, found_cp)
        else:
            model = next((m for m in catalog.models if m.id == token), None)
            if model is None:
                raise ValueError(f"Unknown model id {token!r} in catalog.")
            for cp in model.checkpoints:
                _add(model, cp)

    return selected


def _passage_to_dict(
    res: PassageEvalResult,
    *,
    sample_path: str | None,
) -> dict[str, Any]:
    return {
        "language": res.language,
        "passage_name": res.passage_name,
        "voice": res.voice,
        "seed": res.seed,
        "whisper_size": res.whisper_size,
        "whisper_revision": res.whisper_revision,
        "metric": res.metric,
        "error_rate": res.error_rate,
        "max_error_rate": res.max_error_rate,
        "char_count": res.char_count,
        "speech_duration_s": res.speech_duration_s,
        "total_duration_s": res.total_duration_s,
        "chars_per_s": res.chars_per_s,
        "rtf": res.rtf,
        "synth_wall_s": res.synth_wall_s,
        "transcribe_wall_s": res.transcribe_wall_s,
        "qc": res.qc.model_dump(mode="json"),
        "reference_text": res.reference_text,
        "transcript": res.transcript,
        "sample_path": sample_path,
        "passed": res.passed,
        "provisional": res.provisional,
        "duration_uncalibrated": res.duration_uncalibrated,
        "failure_reasons": list(res.failure_reasons),
        "peak_vram_mb": res.peak_vram_mb,
    }


def _run_checkpoint(
    model: CatalogModel,
    cp: CatalogCheckpoint,
    *,
    catalog_path: Path,
    thresholds_checkpoints: dict[str, Any],
    passages_dir: Path,
    report_dir: Path,
    samples_dir: Path,
    data_dir: Path,
    storage_dir: Path,
    hw: HardwareInfo,
    job_runner: _SyncJobRunner,
    pack_manager: PackManager,
    worker_manager: WorkerManager,
    transcriber: TranscribeFn,
    seed: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cp_key = f"{model.id}/{cp.id}"
    rev = next(r for r in cp.revisions if r.id == cp.default_revision)
    eff_hw = effective_checkpoint_hardware(model, cp)
    fit_reason: str | None = None
    fit_details: Any = None
    if model.id == "kokoro" or eff_hw.cuda is None:
        device = "cpu"
    else:
        fit = rate_model_fit(eff_hw, hw)
        device = device_from_fit(fit)
        if (hw.gpus or eff_hw.cpu is None) and device == "cpu":
            cuda_fit = (
                rate_model_fit(CatalogHardware(cpu=None, cuda=eff_hw.cuda), hw)
                if fit.reason is None
                else fit
            )
            fit_reason = cuda_fit.reason or "cuda_fit_failed"
            fit_details = cuda_fit.details

    print(f"[selftest] Checkpoint: {cp_key} (rev={rev.id}, device={device})", flush=True)
    record: dict[str, Any] = {
        "model_id": model.id,
        "checkpoint_id": cp.id,
        "revision_id": rev.id,
        "adapter": model.family_adapter,
        "adapter_version": None,
        "device": device,
        "torch": None,
        "torch_cuda": None,
        "fit_reason": fit_reason,
        "install_time_s": None,
        "load_time_s": None,
        "rtf": None,
        "peak_vram_mb": None,
        "max_batch": 1,
        "qc_passed": False,
        "passed": False,
        "provisional": False,
        "failure_reasons": [],
        "passages": [],
    }
    meta: dict[str, Any] = {"adapter": None, "adapter_version": None}

    if fit_reason is not None:
        detail_suffix = f" ({fit_details})" if fit_details else ""
        msg = f"GPU checkpoint does not fit detected GPU: {fit_reason}{detail_suffix}"
        record["failure_reasons"].append(msg)
        print(f"  [FAIL] {cp_key} {msg}", flush=True)
        return record, meta

    lang_map = thresholds_checkpoints.get(cp_key)
    if lang_map is None:
        record["failure_reasons"].append(
            f"No thresholds configured in thresholds.json for {cp_key}"
        )
        return record, meta

    t_inst = time.monotonic()
    pack_dir: Path | None = None
    try:
        if rev.bundled:
            files_dir = ensure_bundled_revision(
                model.id,
                cp.id,
                rev.id,
                dest_dir=default_bundled_dest_dir(model.id),
                catalog_path=catalog_path,
                allow_download=True,
            )
        else:
            install_res = job_runner.run(
                lambda jm: submit_model_install(
                    jm,
                    model.id,
                    cp.id,
                    rev.id,
                    data_dir=data_dir,
                    storage_dir=storage_dir,
                    bundled_path=catalog_path,
                    hardware=hw,
                    pack_manager=pack_manager,
                    use_cache=False,
                )
            )
            files_dir = Path(str(install_res["path"]))
            raw_pack_dir = install_res.get("pack_dir")
            if isinstance(raw_pack_dir, str) and raw_pack_dir:
                pack_dir = Path(raw_pack_dir)
    except Exception as exc:
        record["install_time_s"] = round(time.monotonic() - t_inst, 3)
        record["failure_reasons"].append(f"Install failed: {_format_exception_reason(exc)}")
        return record, meta
    record["install_time_s"] = round(time.monotonic() - t_inst, 3)

    target = WorkerTarget(
        adapter=model.family_adapter,
        model_id=model.id,
        checkpoint_id=cp.id,
        revision_id=rev.id,
        files_dir=files_dir,
        device=device,
        pack=model.pack,
        pack_dir=pack_dir,
    )

    total_synth_s = 0.0
    total_speech_s = 0.0
    peak_vram_mb: float | None = None
    passage_results: list[PassageEvalResult] = []
    passage_dicts: list[dict[str, Any]] = []

    try:
        load_info = worker_manager.load(target)
        raw_torch = load_info.hello.get("torch")
        torch_ver = raw_torch if isinstance(raw_torch, str) and raw_torch else None
        torch_cuda = _cuda_from_torch_version(torch_ver)
        record["torch"] = torch_ver
        record["torch_cuda"] = torch_cuda
        meta["adapter"] = load_info.hello.get("adapter")
        meta["adapter_version"] = load_info.hello.get("adapter_version")
        record["adapter_version"] = meta["adapter_version"]
        raw_load_s = load_info.load.get("load_time_s")
        if isinstance(raw_load_s, (int, float)) and not isinstance(raw_load_s, bool):
            record["load_time_s"] = round(float(raw_load_s), 3)
        peak_vram_mb = _max_optional_float(peak_vram_mb, load_info.load.get("peak_vram_mb"))

        max_batch = int(load_info.load.get("max_batch", 1))
        record["max_batch"] = max_batch
        passages = {lang: load_passages(passages_dir, lang) for lang in lang_map}
        synthesizer: WorkerManager | BatchedChunks = worker_manager
        if max_batch > 1:
            synthesizer = BatchedChunks(
                worker_manager,
                target,
                passage_items(lang_map, passages, max_chars=cp.max_chars, seed=seed),
                max_batch=max_batch,
                max_chars=cp.max_chars,
                out_dir=samples_dir / model.id / cp.id / "chunks",
            )

        for lang, cfg in lang_map.items():
            for passage_path in passages[lang]:
                out_wav = samples_dir / model.id / cp.id / lang / f"{passage_path.stem}.wav"
                res = evaluate_passage(
                    synthesizer,
                    target,
                    passage_path=passage_path,
                    language=lang,
                    voice=cfg.voice,
                    whisper_size=cfg.whisper_size,
                    whisper_repo=cfg.whisper_repo,
                    whisper_revision=cfg.whisper_revision,
                    transcriber=transcriber,
                    max_chars=cp.max_chars,
                    seed=seed,
                    reference_cps=cfg.reference_cps,
                    max_error_rate=cfg.max_error_rate,
                    duration_ratio_min=cfg.duration_ratio_min,
                    duration_ratio_max=cfg.duration_ratio_max,
                    out_wav_path=out_wav,
                    provisional=cfg.provisional,
                    duration_uncalibrated=cfg.duration_uncalibrated,
                )
                passage_results.append(res)
                total_synth_s += res.synth_wall_s
                total_speech_s += res.speech_duration_s
                peak_vram_mb = _max_optional_float(peak_vram_mb, res.peak_vram_mb)
                try:
                    rel_sample = out_wav.relative_to(report_dir).as_posix()
                except ValueError:
                    rel_sample = out_wav.as_posix()
                passage_dicts.append(_passage_to_dict(res, sample_path=rel_sample))
                status = ("PROVISIONAL" if res.provisional else "PASS") if res.passed else "FAIL"
                max_label = (
                    "provisional"
                    if res.provisional and res.max_error_rate is None
                    else res.max_error_rate
                )
                print(
                    f"  [{status}] {cp_key} {lang}/{res.passage_name} "
                    f"{res.metric}={res.error_rate:.4f} (max={max_label}) "
                    f"rtf={res.rtf:.2f} cps={res.chars_per_s:.2f} "
                    f"qc={'ok' if res.qc.passed else res.qc.reasons}",
                    flush=True,
                )
    except Exception as exc:
        record["failure_reasons"].append(_format_exception_reason(exc))
    finally:
        worker_manager.unload(target)

    record["passages"] = passage_dicts
    record["peak_vram_mb"] = round(peak_vram_mb, 2) if peak_vram_mb is not None else None
    if total_speech_s > 0.0:
        record["rtf"] = round(total_synth_s / total_speech_s, 3)
    record["qc_passed"] = bool(passage_results) and all(p.qc.passed for p in passage_results)
    for p in passage_results:
        if not p.passed:
            record["failure_reasons"].append(
                f"{p.language}/{p.passage_name}: {', '.join(p.failure_reasons)}"
            )
    record["passed"] = (
        bool(passage_results)
        and all(p.passed for p in passage_results)
        and not record["failure_reasons"]
    )
    record["provisional"] = (
        bool(passage_results) and any(p.provisional for p in passage_results) and record["passed"]
    )
    return record, meta


def _format_exception_reason(exc: BaseException) -> str:
    """Format an exception for selftest failure_reasons and markdown table cells."""
    if isinstance(exc, SkaldError):
        detail = ""
        if isinstance(exc.details, str):
            detail = exc.details
        elif isinstance(exc.details, dict):
            compact = {k: v for k, v in exc.details.items() if k != "stderr_tail"}
            if compact:
                detail = json.dumps(compact, ensure_ascii=False, sort_keys=True)
        elif exc.details is not None:
            detail = str(exc.details)
        detail = " ".join(detail.split())
        msg = " ".join(exc.message.split())
        if detail and detail != msg:
            if msg.lower() in {"internal error", "worker error"}:
                text = f"{exc.kind}: {detail}"
            else:
                text = f"{exc.kind}: {msg} ({detail})"
        else:
            text = f"{exc.kind}: {msg}"
    else:
        text = " ".join(str(exc).split())
    return text.replace("|", "/")


def _fmt_num(val: float | None, digits: int = 2) -> str:
    return "-" if val is None else f"{val:.{digits}f}"


def _fmt_torch_cuda(torch_ver: str | None, torch_cuda: str | None) -> str:
    if not torch_ver:
        return "-"
    return f"{torch_ver} / {torch_cuda}" if torch_cuda else torch_ver


def _render_report_md(report: dict[str, Any]) -> str:
    env = report["environment"]
    lines: list[str] = [
        "# Skald Self-Test Report",
        "",
        f"Generated: {report['timestamp_utc']}",
        "",
        "## Environment",
        "",
        f"- **Skald:** {env['skald_version']}",
        f"- **Python:** {env['python']}",
        f"- **OS:** {env['os']}",
        f"- **CPU:** {env['cpu_model']} ({env['logical_cores']} logical cores)",
        f"- **RAM:** {env['ram_total_gb']} GB",
        f"- **GPU:** {env['gpu_name'] or 'none'}",
        f"- **NVIDIA Driver:** {env['driver_version'] or '-'}",
        f"- **Driver CUDA:** {env['driver_cuda'] or '-'}",
        f"- **ONNX Runtime:** {env['onnxruntime'] or '-'}",
        f"- **Adapters:** {json.dumps(env['adapter_versions'], sort_keys=True)}",
        f"- **Git commit:** {env['git_commit'] or '-'}",
        "",
        "## Summary",
        "",
        "| Target | Type | Device | Torch / CUDA | Install (s) | Load (s) | RTF | Peak VRAM (MB) "
        "| Key Metric | QC | Status |",
        "|---|---|---|---|---:|---:|---:|---:|---|---|---|",
    ]

    packs = report["packs"]
    checkpoints = report["checkpoints"]

    for pk in packs:
        torch_col = _fmt_torch_cuda(pk["torch"], pk["torch_cuda"])
        metric = "ok" if pk["passed"] else "failed"
        status = "PASS" if pk["passed"] else "FAIL"
        lines.append(
            f"| {pk['name']} | pack ({pk['accel']}) | {pk['device'] or '-'} | {torch_col} "
            f"| {_fmt_num(pk['install_time_s'])} | - | - | - | {metric} | - | {status} |"
        )

    for cp in checkpoints:
        target_name = f"{cp['model_id']}/{cp['checkpoint_id']}"
        torch_col = _fmt_torch_cuda(cp["torch"], cp["torch_cuda"])
        passages = cp["passages"]
        if passages:
            worst = max(passages, key=lambda p: float(p["error_rate"]))
            if worst.get("provisional") and worst["max_error_rate"] is None:
                bound = "provisional"
            else:
                bound = f"max={worst['max_error_rate']}"
            metric = (
                f"worst {worst['metric']}={worst['error_rate']:.4f} ({worst['language']}, {bound})"
            )
            qc_str = "PASS" if cp["qc_passed"] else "FAIL"
        else:
            metric = "; ".join(cp["failure_reasons"]) if cp["failure_reasons"] else "-"
            qc_str = "-"
        if not cp["passed"]:
            status = "FAIL"
        elif cp.get("provisional"):
            status = "PROVISIONAL"
        else:
            status = "PASS"
        batch_note = f" (batch {cp['max_batch']})" if cp["max_batch"] > 1 else ""
        lines.append(
            f"| {target_name} | model | {cp['device']} | {torch_col} "
            f"| {_fmt_num(cp['install_time_s'])} | {_fmt_num(cp['load_time_s'])} "
            f"| {_fmt_num(cp['rtf'])}{batch_note} | {_fmt_num(cp['peak_vram_mb'], 1)} "
            f"| {metric} | {qc_str} | {status} |"
        )

    if not packs and not checkpoints:
        lines.append(
            "| (none) | - | - | - | - | - | - | - | No GPU models in the catalog yet. | - | - |"
        )

    if any(cp["passages"] for cp in checkpoints):
        lines.extend(
            [
                "",
                "## Checkpoint Details",
                "",
                "| Checkpoint | Language | Passage | Voice | Metric | Score | Max "
                "| RTF | Chars/s | Duration Ratio | QC | Sample | Status |",
                "|---|---|---|---|---|---:|---:|---:|---:|---:|---|---|---|",
            ]
        )
        for cp in checkpoints:
            cp_key = f"{cp['model_id']}/{cp['checkpoint_id']}"
            for p in cp["passages"]:
                ratio = p["qc"].get("duration_ratio")
                if ratio is None and p.get("provisional"):
                    ratio_str = "n/a (provisional)"
                elif ratio is None and p.get("duration_uncalibrated"):
                    ratio_str = "n/a (uncalibrated)"
                else:
                    ratio_str = _fmt_num(ratio)
                max_str = (
                    "provisional"
                    if p.get("provisional") and p["max_error_rate"] is None
                    else str(p["max_error_rate"])
                )
                qc_str = "PASS" if p["qc"].get("passed") else "FAIL"
                if not p["passed"]:
                    status = "FAIL"
                elif p.get("provisional"):
                    status = "PROVISIONAL"
                else:
                    status = "PASS"
                lines.append(
                    f"| {cp_key} | {p['language']} | {p['passage_name']} | {p['voice']} "
                    f"| {p['metric']} | {p['error_rate']:.4f} | {max_str} "
                    f"| {p['rtf']:.2f} | {_fmt_num(p.get('chars_per_s'))} | {ratio_str} | {qc_str} "
                    f"| {p['sample_path'] or '-'} | {status} |"
                )

    failed_packs = [pk for pk in packs if not pk["passed"]]
    failed_cps = [cp for cp in checkpoints if not cp["passed"]]
    if failed_packs or failed_cps:
        lines.extend(["", "## Failures", ""])
        for pk in failed_packs:
            lines.append(f"- **pack `{pk['name']}`:** {'; '.join(pk['failure_reasons'])}")
        for cp in failed_cps:
            lines.append(
                f"- **model `{cp['model_id']}/{cp['checkpoint_id']}`:** "
                f"{'; '.join(cp['failure_reasons'])}"
            )
            lines.extend(
                f"  - {p['language']}/{p['passage_name']} was heard as: {p['transcript']}"
                for p in cp["passages"]
                if not p["passed"]
            )

    total = len(packs) + len(checkpoints)
    passed_count = sum(1 for pk in packs if pk["passed"]) + sum(
        1 for cp in checkpoints if cp["passed"] and not cp.get("provisional")
    )
    provisional_count = sum(1 for cp in checkpoints if cp["passed"] and cp.get("provisional"))
    if not report["overall_passed"]:
        lines.extend(["", f"**Overall: FAIL** ({passed_count}/{total} passed)", ""])
    elif report.get("overall_provisional"):
        lines.extend(
            [
                "",
                f"**Overall: PROVISIONAL — thresholds pending** "
                f"({passed_count} passed, {provisional_count} provisional / {total} total)",
                "",
            ]
        )
    else:
        lines.extend(["", f"**Overall: PASS** ({passed_count}/{total} passed)", ""])
    return "\n".join(lines)


def run_selftest(
    *,
    models: Sequence[str] = (),
    packs: Sequence[str] = (),
    catalog_path: Path | None = None,
    report_path: Path = Path("report.json"),
    thresholds_path: Path = DEFAULT_THRESHOLDS_PATH,
    passages_dir: Path = DEFAULT_PASSAGES_DIR,
    storage_dir: Path | None = None,
    data_dir: Path | None = None,
    packs_source_dir: Path | None = None,
    pack_manager: PackManager | None = None,
    worker_manager: WorkerManager | None = None,
    transcriber: TranscribeFn | None = None,
    hardware: HardwareInfo | None = None,
    seed: int = DEFAULT_BASE_SEED,
) -> dict[str, Any]:
    """Run selftest packs/checkpoints, write `report.json`, `report.md`, and WAV samples."""
    resolved_catalog = (
        (_REPO_ROOT / "catalog" / "catalog.json") if catalog_path is None else catalog_path
    )
    catalog = Catalog.model_validate_json(resolved_catalog.read_text(encoding="utf-8"))
    selected_checkpoints = _resolve_selected_checkpoints(catalog, models)
    thresholds = load_thresholds(thresholds_path) if selected_checkpoints else None

    hw = probe_hardware() if hardware is None else hardware
    environment = _collect_environment(hw)

    resolved_storage = get_storage_dir() if storage_dir is None else storage_dir
    resolved_data = get_data_dir() if data_dir is None else data_dir
    resolved_packs_src = (_REPO_ROOT / "packs") if packs_source_dir is None else packs_source_dir
    pm = (
        PackManager(storage_dir=resolved_storage, packs_source_dir=resolved_packs_src)
        if pack_manager is None
        else pack_manager
    )
    owns_wm = worker_manager is None
    wm = WorkerManager(pack_manager=pm) if worker_manager is None else worker_manager
    effective_transcriber = (
        FasterWhisperTranscriber()
        if (transcriber is None and selected_checkpoints)
        else transcriber
    )

    report_path = report_path.resolve()
    report_dir = report_path.parent
    samples_dir = report_dir / "samples"
    report_dir.mkdir(parents=True, exist_ok=True)

    pack_results: list[dict[str, Any]] = []
    checkpoint_results: list[dict[str, Any]] = []
    job_runner = _SyncJobRunner()
    try:
        for pack_name in packs:
            pk_res = _run_pack_check(
                pack_name,
                job_runner=job_runner,
                pack_manager=pm,
                packs_source_dir=resolved_packs_src,
                hw=hw,
            )
            pack_results.append(pk_res)

        if selected_checkpoints:
            assert thresholds is not None and effective_transcriber is not None
            for model, cp in selected_checkpoints:
                cp_res, meta = _run_checkpoint(
                    model,
                    cp,
                    catalog_path=resolved_catalog,
                    thresholds_checkpoints=thresholds.checkpoints,
                    passages_dir=passages_dir,
                    report_dir=report_dir,
                    samples_dir=samples_dir,
                    data_dir=resolved_data,
                    storage_dir=resolved_storage,
                    hw=hw,
                    job_runner=job_runner,
                    pack_manager=pm,
                    worker_manager=wm,
                    transcriber=effective_transcriber,
                    seed=seed,
                )
                checkpoint_results.append(cp_res)
                adapter_name = meta.get("adapter")
                adapter_ver = meta.get("adapter_version")
                if isinstance(adapter_name, str) and isinstance(adapter_ver, str):
                    environment["adapter_versions"][adapter_name] = adapter_ver
    finally:
        job_runner.shutdown()
        if owns_wm:
            wm.shutdown()

    overall_passed = all(pk["passed"] for pk in pack_results) and all(
        cp["passed"] for cp in checkpoint_results
    )
    overall_provisional = overall_passed and any(cp.get("provisional") for cp in checkpoint_results)
    report: dict[str, Any] = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "timestamp_utc": _utc_now_iso(),
        "overall_passed": overall_passed,
        "overall_provisional": overall_provisional,
        "catalog_path": str(resolved_catalog),
        "thresholds_path": str(thresholds_path),
        "environment": environment,
        "packs": pack_results,
        "checkpoints": checkpoint_results,
    }

    atomic_write_json(report_path, report)
    report_md_path = report_path.with_suffix(".md")
    report_md_path.write_text(_render_report_md(report), encoding="utf-8", newline="\n")
    print(f"[selftest] Wrote {report_path} and {report_md_path}", flush=True)
    return report


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m skald_core.cli",
        description="Skald command-line utilities.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    selftest_parser = sub.add_parser(
        "selftest",
        help="Install and verify catalog models and/or engine packs.",
    )
    selftest_parser.add_argument(
        "--models",
        nargs="+",
        default=None,
        help="Model ids (e.g. kokoro, model/checkpoint) or 'all-gpu'.",
    )
    selftest_parser.add_argument(
        "--packs",
        nargs="+",
        default=None,
        help="Engine pack names to install and check (e.g. torch-cu12-smoke).",
    )
    selftest_parser.add_argument(
        "--catalog",
        type=Path,
        default=_REPO_ROOT / "catalog" / "catalog.json",
        help="Path to catalog.json (default: repository catalog/catalog.json).",
    )
    selftest_parser.add_argument(
        "--report",
        type=Path,
        default=Path("report.json"),
        help="Path for report.json (report.md and samples/ are written next to it).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        check_forbidden_packages()
    except RuntimeError as exc:
        print(f"Startup check failed: {exc}", file=sys.stderr)
        return 1

    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "selftest":
        model_tokens = _split_list_args(args.models)
        pack_tokens = _split_list_args(args.packs)
        if not model_tokens and not pack_tokens:
            parser.error("Provide at least one of --models or --packs.")
        try:
            report = run_selftest(
                models=model_tokens,
                packs=pack_tokens,
                catalog_path=args.catalog,
                report_path=args.report,
            )
        except (SkaldError, OSError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        return 0 if report["overall_passed"] else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
