"""CPU checks for the opt-in Qwen3 throughput bench (T04.9), without torch or model files."""

from __future__ import annotations

import importlib.util
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf  # type: ignore[import-untyped]

from skald_core.catalog.schema import _REPO_ROOT
from skald_core.verify.intelligibility import load_thresholds
from skald_core.workers import WorkerTarget

_spec = importlib.util.spec_from_file_location(
    "bench_qwen3", _REPO_ROOT / "selftest" / "bench_qwen3.py"
)
assert _spec is not None and _spec.loader is not None
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)


def _items(checkpoint_id: str = "0.6b-customvoice") -> list[dict[str, Any]]:
    lang_map = load_thresholds().checkpoints[f"qwen3/{checkpoint_id}"]
    items: list[dict[str, Any]] = bench.build_items(lang_map, 400)
    return items


def _fake_target(tmp_path: Path) -> WorkerTarget:
    return WorkerTarget(
        adapter="fake",
        model_id="fake-model",
        checkpoint_id="default",
        revision_id="r1",
        files_dir=tmp_path,
        device="cpu",
        pack=None,
    )


def test_busy_seconds_counts_overlapping_work_once() -> None:
    # 0-100 and 50-150 overlap, 60-70 lies inside them, 300-400 stands alone.
    assert bench.busy_seconds([(300, 400), (0, 100), (50, 150), (60, 70)]) == pytest.approx(250e-6)
    assert bench.busy_seconds([]) == 0.0


@pytest.mark.parametrize("checkpoint_id", bench.CHECKPOINTS)
def test_workload_fills_the_largest_batch_with_mixed_lengths(checkpoint_id: str) -> None:
    items = _items(checkpoint_id)
    assert len(items) == max(bench.BATCH_SIZES)
    assert {it["language"] for it in items} == set(bench.LANGUAGES)
    lengths = [len(it["text"]) for it in items]
    assert min(lengths) < 50 and max(lengths) > 200
    kind = "clone" if checkpoint_id.endswith("base") else "preset"
    assert {it["voice"]["kind"] for it in items} == {kind}


def test_run_batches_keeps_item_order_and_stops_when_out_of_memory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    items = _items()

    def generate(_model: Any, batch: Sequence[dict[str, Any]]) -> tuple[list[Any], int]:
        if len(batch) > 8:
            raise RuntimeError("CUDA out of memory. Tried to allocate 2.00 GiB")
        return [np.zeros(len(it["text"]) * 10, dtype=np.float32) for it in batch], 1000

    monkeypatch.setattr(bench, "generate", generate)
    row = bench.run_batches(None, items, 4, "cpu", tmp_path / "batch4")
    assert row["error"] is None
    assert row["item_audio_s"] == [len(it["text"]) / 100 for it in items]
    assert len({*row["item_wall_s"]}) == 4  # every item of a batch waits for the whole batch
    assert len(list((tmp_path / "batch4").glob("*.wav"))) == len(items)

    assert bench.run_batches(None, items, 16, "cpu", tmp_path / "b16")["error"] == "out of memory"


def test_two_fake_workers_and_v4_scoring_cover_every_item(tmp_path: Path) -> None:
    fake_voice = {"kind": "preset", "id": "fake_narrator"}
    items = [{**it, "voice": fake_voice} for it in _items()]
    out_dir = tmp_path / "workers"
    row = bench.run_two_workers(_fake_target(tmp_path), None, items, out_dir)
    assert row["error"] is None
    assert len(row["item_wall_s"]) == len(row["item_audio_s"]) == len(items)

    lang_map = load_thresholds().checkpoints["qwen3/0.6b-customvoice"]
    scores = bench.score(items, out_dir, _fake_target(tmp_path), lang_map, 400, lambda *_: "")
    assert set(scores) == set(bench.LANGUAGES)
    # The committed threshold is applied: an empty transcript is an error rate of 1.
    assert all(s["error_rate"] == 1.0 and s["failure_reasons"] for s in scores.values())


def test_report_shows_speedup_wer_failures_and_errors() -> None:
    ok = {
        "error": None,
        "item_wall_s": [10.0, 10.0],
        "item_audio_s": [4.0, 5.0],
        "chars": 100,
        "peak_vram_mb": 5000.4,
        "gpu_used_mb": 6000.0,
        "gpu_util_pct": None,
    }
    passed = {"error_rate": 0.05, "max_error_rate": 0.11, "failure_reasons": []}
    failed = {"error_rate": 0.2, "max_error_rate": 0.16, "failure_reasons": ["WER too high"]}
    report = {
        "timestamp_utc": "2026-01-01T00:00:00Z",
        "environment": dict.fromkeys(
            ("git_commit", "gpu_name", "driver_version", "cpu_model", "logical_cores")
            + ("ram_total_gb",),
            "x",
        ),
        "bench": [
            {
                "checkpoint_id": "0.6b-customvoice",
                "error": None,
                "repeat_identical": True,
                "dtype": "float32",
                "rows": [
                    {"run": "batch 1", **ok, "wall_s": 20.0, "first_item_identical": True},
                    {
                        "run": "batch 4",
                        **ok,
                        "wall_s": 10.0,
                        "first_item_identical": False,
                        "scores": {"en-us": passed, "es": failed},
                    },
                    {"run": "2 workers", "error": "out_of_memory: too big", "chars": 100},
                ],
                "profile": {
                    "chars": 48,
                    "audio_s": 4.0,
                    "wall_s": 8.0,
                    "profiled_wall_s": 16.0,
                    "stages_s": {"token loop": 12.0},
                    "gpu_busy_s": 2.0,
                    "gpu_calls": 5000,
                    "op_calls": 10000,
                    "scalar_reads": 100,
                    "cuda_syncs": 150,
                    "top_cpu": [{"name": "aten::mul", "calls": 7, "ms": 1.5}],
                    "top_cuda": [],
                },
            },
            {"checkpoint_id": "1.7b-base", "error": "boom", "rows": [], "profile": None},
        ],
    }
    text = bench.render_report(json.loads(json.dumps(report)))
    table = [line for line in text.splitlines() if line.startswith("| ")]
    assert len({line.count("|") for line in table[:4]}) == 1  # every row fills every column
    assert "| 10.0 | 9.0 | 1.11 | 2.00–2.50 | 10.00 | 2.00× | 5000 | 6000 | - |" in text
    assert "0.0500 (max 0.11) PASS | 0.2000 (max 0.16) WER too high | - | - | no |" in text
    assert "out_of_memory: too big" in text
    assert "**idle 75%**" in text
    assert "**ERROR:** boom" in text


def test_batching_check_repeats_the_failing_batches_and_shows_transcripts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[dict[str, Any]]] = []

    class StubManager:
        def __init__(self, **_kwargs: Any) -> None: ...

        def __enter__(self) -> StubManager:
            return self

        def __exit__(self, *_exc: object) -> None: ...

        def synthesize_batch(
            self, _target: Any, batch: list[dict[str, Any]]
        ) -> list[dict[str, Any]]:
            calls.append(batch)
            for item in batch:
                item["out_path"].parent.mkdir(parents=True, exist_ok=True)
                sf.write(item["out_path"], np.full(24000, 0.1, dtype=np.float32), 24000)
            return [{"duration_s": 1.0} for _ in batch]

    monkeypatch.setattr("skald_core.workers.manager.WorkerManager", StubManager)
    items = _items()
    lang_map = load_thresholds().checkpoints["qwen3/0.6b-customvoice"]
    rows = bench.check_batching(
        _fake_target(tmp_path), None, items, lang_map, 400, lambda *_: "heard words", tmp_path
    )

    # Per seed: each English chunk alone, then the T4's batches of 4 and its mixed batch of 8.
    assert [len(batch) for batch in calls] == [1, 1, 1, 1, 1, 4, 1, 8] * bench.CHECK_SEEDS
    assert [(it["text"], it["seed"]) for it in calls[7]] == [
        (it["text"], it["seed"]) for it in items[:8]
    ]
    assert calls[8][0]["seed"] == items[0]["seed"] + 1
    assert {it["language"] for batch in calls[5:7] for it in batch} == {"en-us"}
    assert all(row["chunk_s"] == [1.0] * 5 for row in rows)

    text = bench.render_check(rows, items)
    assert text.count("| heard words |") == 3 * bench.CHECK_SEEDS
    assert "3. said he." in text


def test_notebook_batching_check_is_off_by_default() -> None:
    notebook = json.loads((_REPO_ROOT / "selftest" / "selftest.ipynb").read_text(encoding="utf-8"))
    code = ["".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"]
    assert "\nCHECK_QWEN3_BATCHING = False" in code[0]
    assert "if CHECK_QWEN3_BATCHING:\n" in "\n".join(code[1:])
