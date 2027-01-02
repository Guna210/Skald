"""Opt-in Qwen3-TTS throughput bench (T04.9): GPU profile, batch sizes, two workers.

Never part of `cli selftest`. Run it with:
`core/.venv/bin/python selftest/bench_qwen3.py --report <folder>/report.json`
`--batching-check` (or `CHECK_QWEN3_BATCHING = True` in selftest.ipynb) runs only a short comparison
of batched and single chunks through the worker, with transcripts.

The file runs in two places: under `core/.venv` as the driver, and with `--in-pack` under the
qwen3 pack's Python, where it calls qwen-tts's own list inputs without Skald's worker protocol.
Only packages that both environments have are imported at the top.
"""

from __future__ import annotations

import argparse
import json
import queue
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

MODEL_ID = "qwen3"
CHECKPOINTS = ("0.6b-customvoice", "1.7b-base")
# The app's chunker cuts these four passages into 16 chunks of 8 to 245 characters.
LANGUAGES = ("en-us", "es", "fr", "it")
BATCH_SIZES = (1, 4, 8, 16)
CHECK_SEEDS = 3
DEVICE = "cuda:0"
PROFILE_ITEM = 1  # a 48-character sentence, because the profiler keeps every event in RAM
FRAMES_PER_S = 12.5  # audio frames per second of the 12 Hz tokenizer
TOP_OPS = 12
SAMPLE_INTERVAL_S = 2.0
IN_PACK_TIMEOUT_S = 5400.0

Row = dict[str, Any]


def log(msg: str) -> None:
    print(f"[bench] {msg}", file=sys.stderr, flush=True)


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


@contextmanager
def gpu_samples() -> Iterator[Row]:
    """Poll nvidia-smi while the block runs; fills mean GPU use and peak memory of the whole GPU."""
    out: Row = {"gpu_util_pct": None, "gpu_used_mb": None}
    samples: list[tuple[float, float]] = []
    stop = threading.Event()

    def poll() -> None:
        while not stop.is_set():
            try:
                proc = subprocess.run(
                    [
                        "nvidia-smi",
                        "--id=0",
                        "--query-gpu=utilization.gpu,memory.used",
                        "--format=csv,noheader,nounits",
                    ],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=True,
                )
                util, used = proc.stdout.split(",")
                samples.append((float(util), float(used)))
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                log(f"nvidia-smi sampling stopped: {exc}")
                return
            stop.wait(SAMPLE_INTERVAL_S)

    thread = threading.Thread(target=poll, daemon=True)
    thread.start()
    try:
        yield out
    finally:
        stop.set()
        thread.join()
        if samples:
            out["gpu_util_pct"] = sum(s[0] for s in samples) / len(samples)
            out["gpu_used_mb"] = max(s[1] for s in samples)


def busy_seconds(intervals_us: Sequence[tuple[float, float]]) -> float:
    """Length of the union of (start, end) intervals: overlapping GPU work counts once."""
    total = 0.0
    last_end = float("-inf")
    for start, end in sorted(intervals_us):
        total += max(0.0, end - max(start, last_end))
        last_end = max(last_end, end)
    return total / 1e6


# --- In the pack's Python ---------------------------------------------------------------------


def generate(model: Any, items: Sequence[Row]) -> tuple[list[np.ndarray], int]:
    """One upstream call for all `items`. Upstream has one random stream, so one seed per call."""
    import torch
    from skald_worker.adapters.qwen3 import _qwen_language

    torch.manual_seed(items[0]["seed"])
    kwargs: Row = {
        "text": [it["text"] for it in items],
        "language": [_qwen_language(it["language"]) for it in items],
    }
    voices = [it["voice"] for it in items]
    if voices[0]["kind"] == "preset":
        waves, rate = model.generate_custom_voice(speaker=[v["id"] for v in voices], **kwargs)
    else:
        waves, rate = model.generate_voice_clone(
            ref_audio=[sf.read(v["reference_wav"], dtype="float32") for v in voices],
            ref_text=[v["reference_text"] for v in voices],
            **kwargs,
        )
    return [np.asarray(w, dtype=np.float32) for w in waves], int(rate)


def run_batches(model: Any, items: Sequence[Row], size: int, device: str, out_dir: Path) -> Row:
    """Synthesize every item in batches of `size`, in order."""
    from skald_worker.protocol import _is_oom_exception, _query_peak_vram_mb

    row: Row = {"batch_size": size, "error": None, "item_wall_s": [], "item_audio_s": []}
    out_dir.mkdir(parents=True, exist_ok=True)
    wall_s = 0.0
    if device.startswith("cuda"):
        import torch

        torch.cuda.empty_cache()  # the loaded model has already initialized CUDA
        try:
            torch.cuda.reset_peak_memory_stats(device)
        except RuntimeError as exc:  # a failed measurement must not fail the run
            log(f"Could not reset the CUDA peak memory: {exc}")
    with gpu_samples() as gpu:
        for start in range(0, len(items), size):
            batch = items[start : start + size]
            t0 = time.perf_counter()
            try:
                waves, rate = generate(model, batch)
            except RuntimeError as exc:
                if not _is_oom_exception(exc):
                    raise
                row["error"] = "out of memory"
                break
            batch_s = time.perf_counter() - t0
            wall_s += batch_s
            for offset, wave in enumerate(waves):
                sf.write(str(out_dir / f"{start + offset:02d}.wav"), wave, rate, subtype="FLOAT")
                row["item_wall_s"].append(batch_s)
                row["item_audio_s"].append(len(wave) / rate)
    row.update(gpu, wall_s=wall_s, peak_vram_mb=_query_peak_vram_mb(device))
    log(f"batch {size}: {row['error'] or f'{wall_s:.1f} s for {sum(row["item_audio_s"]):.1f} s'}")
    return row


def profile_chunk(model: Any, item: Row, device: str) -> Row:
    """torch.profiler summary of one chunk at batch 1."""
    import torch
    from torch.profiler import ProfilerActivity, profile, record_function

    generate(model, [item])  # warm-up
    t0 = time.perf_counter()
    waves, rate = generate(model, [item])
    plain_wall_s = time.perf_counter() - t0

    # Label the three stages of the T04.5 CPU profile; only this process's objects are wrapped.
    tts = model.model
    stages = {
        "token loop": (tts, "generate"),
        "code predictor (inside the token loop)": (tts.talker.code_predictor, "generate"),
        "tokenizer decode": (tts.speech_tokenizer, "decode"),
    }

    def labelled(label: str, original: Any) -> Any:
        def call(*args: Any, **kwargs: Any) -> Any:
            with record_function(label):
                return original(*args, **kwargs)

        return call

    for label, (owner, name) in stages.items():
        setattr(owner, name, labelled(label, getattr(owner, name)))
    activities = [ProfilerActivity.CPU]
    if device.startswith("cuda"):
        activities.append(ProfilerActivity.CUDA)
    try:
        with profile(activities=activities) as prof:
            t0 = time.perf_counter()
            generate(model, [item])
            wall_s = time.perf_counter() - t0
    finally:
        for owner, name in stages.values():
            delattr(owner, name)

    events = prof.events()
    cpu_type = torch.autograd.DeviceType.CPU
    gpu_work = [e for e in events if e.device_type != cpu_type and not e.is_user_annotation]
    ops = [a for a in prof.key_averages() if a.device_type == cpu_type and not a.is_user_annotation]

    def top(attr: str) -> list[Row]:
        ranked = sorted(ops, key=lambda a: getattr(a, attr), reverse=True)[:TOP_OPS]
        return [
            {"name": a.key, "calls": a.count, "ms": getattr(a, attr) / 1e3}
            for a in ranked
            if getattr(a, attr) > 0
        ]

    return {
        "chars": len(item["text"]),
        "audio_s": len(waves[0]) / rate,
        "wall_s": plain_wall_s,
        "profiled_wall_s": wall_s,
        "stages_s": {
            label: sum(
                e.time_range.elapsed_us()
                for e in events
                if e.name == label and e.device_type == cpu_type
            )
            / 1e6
            for label in stages
        },
        "gpu_busy_s": (
            busy_seconds([(e.time_range.start, e.time_range.end) for e in gpu_work])
            if gpu_work
            else None
        ),
        "gpu_calls": len(gpu_work),
        "op_calls": sum(a.count for a in ops if a.key.startswith("aten::")),
        "scalar_reads": sum(a.count for a in ops if a.key == "aten::_local_scalar_dense"),
        "cuda_syncs": sum(a.count for a in ops if a.key.endswith("Synchronize")),
        "top_cpu": top("self_cpu_time_total"),
        "top_cuda": top("self_device_time_total"),
    }


def run_in_pack(job_path: Path) -> None:
    from skald_worker.adapters.qwen3 import Qwen3Adapter

    job = json.loads(job_path.read_text(encoding="utf-8"))
    items, device, out_dir = job["items"], job["device"], Path(job["out_dir"])
    result: Row = {"rows": [], "profile": None, "repeat_identical": None}

    def save() -> None:  # after every step, so a crash keeps the finished measurements
        write_json(Path(job["result_path"]), result)

    adapter = Qwen3Adapter()  # same dtype and attention as in the app
    result["dtype"] = adapter.load("bench", Path(job["files_dir"]), device, "auto", None).dtype
    model = adapter._model
    generate(model, items[:1])  # warm-up

    for size in job["batch_sizes"]:
        row = run_batches(model, items, size, device, out_dir / f"batch{size}")
        result["rows"].append(row)
        save()
        if row["error"]:
            break  # a bigger batch needs more memory

    first = sf.read(str(out_dir / f"batch{job['batch_sizes'][0]}" / "00.wav"), dtype="float32")[0]
    result["repeat_identical"] = bool(np.array_equal(generate(model, items[:1])[0][0], first))
    for row in result["rows"]:
        wav = out_dir / f"batch{row['batch_size']}" / "00.wav"
        if wav.is_file():
            samples = sf.read(str(wav), dtype="float32")[0]
            row["first_item_identical"] = bool(np.array_equal(samples, first))
    save()
    result["profile"] = profile_chunk(model, items[PROFILE_ITEM], device)
    save()


# --- In core/.venv ----------------------------------------------------------------------------


def build_items(lang_map: Any, max_chars: int) -> list[Row]:
    """Chunk the passages as V4 does, with V4's voices and seeds."""
    from skald_core.verify.intelligibility import (
        DEFAULT_BASE_SEED,
        DEFAULT_PASSAGES_DIR,
        load_passages,
        passage_items,
    )

    return passage_items(
        lang_map,
        {lang: load_passages(DEFAULT_PASSAGES_DIR, lang) for lang in LANGUAGES},
        max_chars=max_chars,
        seed=DEFAULT_BASE_SEED,
    )


class Prerendered:
    """Hands finished WAVs to `evaluate_passage`, so WER and QC come from the V4 code."""

    def __init__(self, items: Sequence[Row], wav_dir: Path) -> None:
        self._wavs = {
            (it["language"], it["text"]): wav_dir / f"{i:02d}.wav" for i, it in enumerate(items)
        }

    def synthesize(
        self, _target: Any, *, text: str, language: str, out_path: Path, **_kwargs: Any
    ) -> Row:
        shutil.copyfile(self._wavs[(language, text)], out_path)
        return {"duration_s": sf.info(str(out_path)).duration, "rtf": 0.0}


def score(
    items: Sequence[Row],
    wav_dir: Path,
    target: Any,
    lang_map: Any,
    max_chars: int,
    transcriber: Any,
    languages: Sequence[str] = LANGUAGES,
) -> dict[str, Row]:
    """V4 result per language for the WAVs in `wav_dir`, against the existing thresholds."""
    from skald_core.verify.intelligibility import (
        DEFAULT_PASSAGES_DIR,
        evaluate_passage,
        load_passages,
    )

    scores: dict[str, Row] = {}
    for lang in languages:
        cfg = lang_map[lang]
        res = evaluate_passage(
            Prerendered(items, wav_dir),  # type: ignore[arg-type]
            target,
            passage_path=load_passages(DEFAULT_PASSAGES_DIR, lang)[0],
            language=lang,
            voice=cfg.voice,
            whisper_size=cfg.whisper_size,
            whisper_repo=cfg.whisper_repo,
            whisper_revision=cfg.whisper_revision,
            transcriber=transcriber,
            max_chars=max_chars,
            reference_cps=cfg.reference_cps,
            max_error_rate=cfg.max_error_rate,
            duration_ratio_min=cfg.duration_ratio_min,
            duration_ratio_max=cfg.duration_ratio_max,
        )
        scores[lang] = {
            "error_rate": res.error_rate,
            "max_error_rate": res.max_error_rate,
            "failure_reasons": res.failure_reasons,
            "transcript": res.transcript,
        }
    return scores


def run_two_workers(
    target: Any, pack_manager: Any, items: Sequence[Row], out_dir: Path, workers: int = 2
) -> Row:
    """Share the items between real worker processes on one GPU, one chunk at a time each."""
    from skald_core.rpc.server import SkaldError
    from skald_core.workers.manager import WorkerManager

    row: Row = {"error": None, "item_wall_s": [], "item_audio_s": []}
    out_dir.mkdir(parents=True, exist_ok=True)
    managers = [WorkerManager(pack_manager=pack_manager) for _ in range(workers)]

    def synthesize(manager: Any, index: int, item: Row) -> Row:
        return manager.synthesize(target, out_path=out_dir / f"{index:02d}.wav", **item)

    pending: queue.SimpleQueue[tuple[int, Row]] = queue.SimpleQueue()
    for entry in enumerate(items):
        pending.put(entry)

    def drain(manager: Any) -> float | None:
        peak = None
        while True:
            try:
                index, item = pending.get_nowait()
            except queue.Empty:
                return peak
            t0 = time.perf_counter()
            res = synthesize(manager, index, item)
            row["item_wall_s"].append(time.perf_counter() - t0)
            row["item_audio_s"].append(res["duration_s"])
            peak = res.get("peak_vram_mb")  # a running maximum since the worker loaded

    try:
        with gpu_samples() as gpu:
            for manager in managers:
                manager.load(target)
                synthesize(manager, 0, items[0])  # warm-up
            t0 = time.perf_counter()
            with ThreadPoolExecutor(workers) as pool:
                peaks = list(pool.map(drain, managers))
            row["wall_s"] = time.perf_counter() - t0
        row.update(gpu, peak_vram_mb=None if None in peaks else sum(peaks))
    except SkaldError as exc:
        row["error"] = f"{exc.kind}: {exc.message}"
    finally:
        for manager in managers:
            manager.shutdown()
    log(f"{workers} workers: {row['error'] or f'{row["wall_s"]:.1f} s'}")
    return row


def bench_checkpoint(
    checkpoint_id: str,
    items: Sequence[Row],
    target: Any,
    pack_manager: Any,
    lang_map: Any,
    max_chars: int,
    transcriber: Any,
    out_dir: Path,
    batch_sizes: Sequence[int] = BATCH_SIZES,
) -> Row:
    """Measure one installed checkpoint. Problems are reported in `error`, never raised."""
    from skald_core.packs.manager import _pack_python_path, build_python_env

    out_dir.mkdir(parents=True, exist_ok=True)
    job_path, result_path = out_dir / "job.json", out_dir / "in_pack.json"
    result_path.unlink(missing_ok=True)
    job = {
        "files_dir": str(target.files_dir),
        "device": target.device,
        "batch_sizes": list(batch_sizes),
        "items": list(items),
        "out_dir": str(out_dir),
        "result_path": str(result_path),
    }
    write_json(job_path, job)
    error: str | None = None
    try:
        subprocess.run(
            [str(_pack_python_path(target.pack_dir)), __file__, "--in-pack", str(job_path)],
            env=build_python_env(),
            stdin=subprocess.DEVNULL,
            stdout=2,  # model packages print to stdout; keep it in the log
            timeout=IN_PACK_TIMEOUT_S,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        error = f"batch and profile run failed: {exc}"
    result: Row = {"rows": [], "profile": None}
    if result_path.is_file():
        result = json.loads(result_path.read_text(encoding="utf-8"))
    rows = [{"run": f"batch {r['batch_size']}", **r} for r in result["rows"]]
    rows.append(
        {"run": "2 workers", **run_two_workers(target, pack_manager, items, out_dir / "workers")}
    )
    for row in rows:
        row["chars"] = sum(len(it["text"]) for it in items)
        if row["error"] is None and "batch_size" in row:
            log(f"{checkpoint_id} {row['run']}: transcribing")
            wav_dir = out_dir / f"batch{row['batch_size']}"
            row["scores"] = score(items, wav_dir, target, lang_map, max_chars, transcriber)
    return {**result, "checkpoint_id": checkpoint_id, "error": error, "rows": rows}


def check_batching(
    target: Any,
    pack_manager: Any,
    items: Sequence[Row],
    lang_map: Any,
    max_chars: int,
    transcriber: Any,
    out_dir: Path,
) -> list[Row]:
    """The en-us passage one chunk at a time and in the two batches that failed on the T4."""
    from skald_core.workers.manager import WorkerManager

    english = [it for it in items if it["language"] == "en-us"]
    runs = {
        "one at a time": [[i] for i in range(len(english))],
        "English only, batches of 4": [range(4), range(4, len(english))],
        "English and Spanish, batch of 8": [range(8)],
    }
    rows: list[Row] = []
    with WorkerManager(pack_manager=pack_manager) as manager:
        for shift in range(CHECK_SEEDS):  # 0 repeats the failing seeds
            for number, (run, batches) in enumerate(runs.items()):
                wav_dir = out_dir / f"seed{shift}-run{number}"
                durations: list[float] = []
                for batch in batches:
                    results = manager.synthesize_batch(
                        target,
                        [
                            {
                                **items[i],
                                "seed": items[i]["seed"] + shift,
                                "out_path": wav_dir / f"{i:02d}.wav",
                            }
                            for i in batch
                        ],
                    )
                    durations += [res["duration_s"] for res in results]
                scores = score(items, wav_dir, target, lang_map, max_chars, transcriber, ["en-us"])
                log(f"seed +{shift}, {run}: WER {scores['en-us']['error_rate']:.4f}")
                rows.append(
                    {
                        "run": run,
                        "seed_shift": shift,
                        "chunk_s": durations[: len(english)],
                        **scores["en-us"],
                    }
                )
    return rows


def render_check(rows: Sequence[Row], items: Sequence[Row]) -> str:
    chunks = [it["text"] for it in items if it["language"] == "en-us"]
    lines = [
        "# Qwen3-TTS batching check (T04.9): 0.6b-customvoice, en-us",
        "",
        *(f"{i + 1}. {text}" for i, text in enumerate(chunks)),
        "",
        "| Seed | Run | WER | Seconds of audio per chunk | Heard |",
        "|---|---|---|---|---|",
    ]
    for row in rows:
        verdict = "; ".join(row["failure_reasons"]) or "PASS"
        lines.append(
            f"| +{row['seed_shift']} | {row['run']} | {row['error_rate']:.4f} {verdict} "
            f"| {' · '.join(f'{s:.1f}' for s in row['chunk_s'])} | {row['transcript']} |"
        )
    return "\n".join(lines) + "\n"


def _num(value: float | None, digits: int = 0) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _row_cells(row: Row, base_rate: float | None) -> list[str]:
    if row["error"]:
        return [row["run"], row["error"].replace("|", "/"), *["-"] * (9 + len(LANGUAGES))]
    audio_s = sum(row["item_audio_s"])
    rate = row["chars"] / row["wall_s"]
    rtfs = [w / a for w, a in zip(row["item_wall_s"], row["item_audio_s"], strict=True)]
    scores = row.get("scores", {})
    cells = [
        row["run"],
        f"{row['wall_s']:.1f}",
        f"{audio_s:.1f}",
        f"{row['wall_s'] / audio_s:.2f}",
        f"{min(rtfs):.2f}–{max(rtfs):.2f}",
        f"{rate:.2f}",
        "-" if base_rate is None else f"{rate / base_rate:.2f}×",
        _num(row["peak_vram_mb"]),
        _num(row["gpu_used_mb"]),
        _num(row["gpu_util_pct"]),
    ]
    for lang in LANGUAGES:
        s = scores.get(lang)
        if s is None:
            cells.append("-")
        else:
            verdict = "; ".join(s["failure_reasons"]) or "PASS"
            cells.append(f"{s['error_rate']:.4f} (max {s['max_error_rate']}) {verdict}")
    same = row.get("first_item_identical")
    cells.append("-" if same is None else ("yes" if same else "no"))
    return cells


def _ops_table(title: str, ops: Sequence[Row]) -> list[str]:
    lines = ["", f"| {title} | Calls | ms |", "|---|---:|---:|"]
    lines += [f"| `{op['name']}` | {op['calls']} | {op['ms']:.1f} |" for op in ops]
    return lines if ops else ["", f"{title}: none recorded"]


def render_report(report: Row) -> str:
    env = report["environment"]
    gpu = f"{env['gpu_name']}, driver {env['driver_version']}"
    lines = [
        "# Qwen3-TTS throughput bench (T04.9)",
        "",
        f"Commit {env['git_commit']} · {gpu} · {env['cpu_model']}, {env['logical_cores']} logical "
        f"cores, {env['ram_total_gb']} GB RAM · {report['timestamp_utc']}",
        "",
        "Every run speaks the same chunks. RTF = work time ÷ audio time for the whole run; "
        "item RTF = how long one chunk waited ÷ its own audio. Torch VRAM = peak allocated "
        "(2 workers: the sum); GPU memory = peak of the whole GPU from nvidia-smi.",
        "",
        "| Checkpoint | Run | Wall (s) | Audio (s) | RTF | Item RTF | Chars/s | vs batch 1 "
        "| Torch VRAM (MiB) | GPU memory (MiB) | GPU use (%) | "
        + " | ".join(f"WER {lang}" for lang in LANGUAGES)
        + " | First chunk same as batch 1 |",
        "|---|---|" + "---:|" * 9 + "---|" * (len(LANGUAGES) + 1),
    ]
    for cp in report["bench"]:
        base = next((r for r in cp["rows"] if r["run"] == "batch 1" and not r["error"]), None)
        base_rate = base["chars"] / base["wall_s"] if base else None
        for row in cp["rows"]:
            cells = [f"{cp['checkpoint_id']}", *_row_cells(row, base_rate)]
            lines.append(f"| {' | '.join(cells)} |")
    for cp in report["bench"]:
        lines += ["", f"## {cp['checkpoint_id']}", ""]
        if cp["error"]:
            lines += [f"**ERROR:** {cp['error']}", ""]
        repeat = {True: "yes", False: "no"}.get(cp.get("repeat_identical"), "-")
        lines.append(
            f"- dtype {cp.get('dtype', '-')}; batch 1 repeated gives equal audio: {repeat}"
        )
        prof = cp["profile"]
        if prof is None:
            lines.append("- No profile.")
            continue
        frames = prof["audio_s"] * FRAMES_PER_S
        lines += [
            f"- Profiled one chunk: {prof['chars']} characters, {prof['audio_s']:.1f} s of audio, "
            f"{prof['wall_s']:.1f} s of work ({prof['profiled_wall_s']:.1f} s when profiled)",
            f"- Per audio frame: {prof['op_calls'] / frames:.0f} PyTorch ops (nested ones too), "
            f"{prof['gpu_calls'] / frames:.0f} GPU calls, {prof['cuda_syncs'] / frames:.1f} CUDA "
            f"syncs, {prof['scalar_reads'] / frames:.1f} scalar reads",
        ]
        if prof["gpu_busy_s"] is not None:
            idle = 1 - prof["gpu_busy_s"] / prof["wall_s"]
            lines.append(
                f"- GPU busy {prof['gpu_busy_s']:.2f} s, so **idle {idle:.0%}** of the work time"
            )
        lines += [
            f"- {label}: {secs:.1f} s ({secs / prof['profiled_wall_s']:.0%} of the profiled time)"
            for label, secs in prof["stages_s"].items()
        ]
        lines += _ops_table("Top ops by own CPU time", prof["top_cpu"])
        lines += _ops_table("Top ops by own CUDA time", prof["top_cuda"])
    return "\n".join(lines) + "\n"


def main(report_path: Path, batching_check: bool) -> int:
    from skald_core.catalog.schema import _REPO_ROOT, Catalog
    from skald_core.cli import (
        _collect_environment,
        _format_exception_reason,
        _SyncJobRunner,
        _utc_now_iso,
    )
    from skald_core.hardware.probe import probe_hardware
    from skald_core.models.installer import submit_model_install
    from skald_core.packs.manager import PackManager
    from skald_core.storage import get_data_dir, get_storage_dir
    from skald_core.verify.intelligibility import FasterWhisperTranscriber, load_thresholds
    from skald_core.workers.manager import WorkerTarget

    hw = probe_hardware()
    if not hw.gpus:
        log("This bench needs an NVIDIA GPU.")
        return 1
    catalog_path = _REPO_ROOT / "catalog" / "catalog.json"
    catalog = Catalog.model_validate_json(catalog_path.read_text(encoding="utf-8"))
    model = next(m for m in catalog.models if m.id == MODEL_ID)
    thresholds = load_thresholds().checkpoints
    pack_manager = PackManager(storage_dir=get_storage_dir(), packs_source_dir=_REPO_ROOT / "packs")
    transcriber = FasterWhisperTranscriber()
    report_path = report_path.resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report: Row = {
        "timestamp_utc": _utc_now_iso(),
        "environment": _collect_environment(hw),
        "bench": [],
    }
    runner = _SyncJobRunner()
    try:
        for checkpoint_id in CHECKPOINTS[:1] if batching_check else CHECKPOINTS:
            cp = next(c for c in model.checkpoints if c.id == checkpoint_id)
            lang_map = thresholds[f"{MODEL_ID}/{checkpoint_id}"]
            log(f"{checkpoint_id}: installing")
            try:
                installed = runner.run(
                    lambda jm, cp=cp: submit_model_install(
                        jm,
                        MODEL_ID,
                        cp.id,
                        cp.default_revision,
                        data_dir=get_data_dir(),
                        storage_dir=get_storage_dir(),
                        bundled_path=catalog_path,
                        hardware=hw,
                        pack_manager=pack_manager,
                        use_cache=False,
                    )
                )
                target = WorkerTarget(
                    adapter=model.family_adapter,
                    model_id=MODEL_ID,
                    checkpoint_id=cp.id,
                    revision_id=cp.default_revision,
                    files_dir=Path(installed["path"]),
                    device=DEVICE,
                    pack=model.pack,
                    pack_dir=Path(installed["pack_dir"]),
                )
                if batching_check:
                    items = build_items(lang_map, cp.max_chars)
                    rows = check_batching(
                        target,
                        pack_manager,
                        items,
                        lang_map,
                        cp.max_chars,
                        transcriber,
                        report_path.parent / "batching-check",
                    )
                    write_json(report_path, {**report, "check": rows})
                    text = render_check(rows, items)
                    report_path.with_suffix(".md").write_text(text, encoding="utf-8", newline="\n")
                    print(text, flush=True)
                    return 0
                result = bench_checkpoint(
                    checkpoint_id,
                    build_items(lang_map, cp.max_chars),
                    target,
                    pack_manager,
                    lang_map,
                    cp.max_chars,
                    transcriber,
                    report_path.parent / checkpoint_id,
                )
            except Exception as exc:  # the other checkpoint must still run and be reported
                result = {
                    "checkpoint_id": checkpoint_id,
                    "rows": [],
                    "profile": None,
                    "error": _format_exception_reason(exc),
                }
            report["bench"].append(result)
            write_json(report_path, report)
            text = render_report(report)
            report_path.with_suffix(".md").write_text(text, encoding="utf-8", newline="\n")
    finally:
        runner.shutdown()
    print(text, flush=True)
    return 1 if any(cp["error"] for cp in report["bench"]) else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--report", type=Path, help="Path for report.json and report.md.")
    group.add_argument("--in-pack", type=Path, metavar="JOB_JSON", help=argparse.SUPPRESS)
    parser.add_argument(
        "--batching-check",
        action="store_true",
        help="Only compare en-us spoken one chunk at a time, in English and in mixed batches.",
    )
    args = parser.parse_args()
    if args.in_pack is not None:
        run_in_pack(args.in_pack)
    else:
        raise SystemExit(main(args.report, args.batching_check))
