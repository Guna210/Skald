"""Render starter clone-reference WAV clips for Chatterbox from bundled Kokoro presets.

Run from the repository root after fetching Kokoro with:
  core/.venv/bin/python -m skald_core.models.bundled --model kokoro --dest .cache/kokoro-models
  core/.venv/bin/python scripts/make_chatterbox_starters.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf  # type: ignore[import-untyped]

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_KOKORO_DIR = REPO_ROOT / ".cache" / "kokoro-models"
DEFAULT_OUT_DIR = REPO_ROOT / "worker" / "skald_worker" / "assets" / "chatterbox"
KOKORO_REVISION = "model-files-v1.1"
SEED = 1001
MIN_DURATION_S = 5.5
MAX_DURATION_S = 10.0

# Each clip targets ~6.0-7.5 s at 24 kHz mono PCM_16 (> 5.0 s required by Chatterbox Turbo/Nano).
STARTERS: tuple[dict[str, str], ...] = (
    {
        "id": "cb_en_us_female",
        "name": "Clara (EN-US)",
        "language": "en-us",
        "gender": "female",
        "kokoro_voice": "af_heart",
        "text": (
            "The morning light settled gently across the quiet harbor, "
            "and a cool breeze moved softly through the tall pines along the ridge."
        ),
    },
    {
        "id": "cb_en_us_male",
        "name": "Arthur (EN-US)",
        "language": "en-us",
        "gender": "male",
        "kokoro_voice": "am_michael",
        "text": (
            "He closed the heavy leather notebook, checked the brass compass beside the lamp, "
            "and listened to the steady rain against the window."
        ),
    },
    {
        "id": "cb_en_gb_female",
        "name": "Eleanor (EN-GB)",
        "language": "en-gb",
        "gender": "female",
        "kokoro_voice": "bf_emma",
        "text": (
            "Beyond the stone bridge lay a narrow footpath winding past quiet meadows, "
            "where afternoon shadows stretched lazily across the grass."
        ),
    },
    {
        "id": "cb_es_female",
        "name": "Lucia (ES)",
        "language": "es",
        "gender": "female",
        "kokoro_voice": "ef_dora",
        "text": (
            "La brisa de la tarde entraba despacio por la ventana abierta, "
            "trayendo el aroma de la lluvia reciente y el sonido lejano del mar."
        ),
    },
    {
        "id": "cb_fr_female",
        "name": "Claire (FR)",
        "language": "fr",
        "gender": "female",
        "kokoro_voice": "ff_siwis",
        "text": (
            "La lumière du matin glissait doucement sur les toits anciens, "
            "tandis qu'une brise fraîche traversait les arbres du jardin tranquille."
        ),
    },
    {
        "id": "cb_hi_female",
        "name": "Ananya (HI)",
        "language": "hi",
        "gender": "female",
        "kokoro_voice": "hf_alpha",
        "text": (
            "सुबह की हल्की धूप शांत पहाड़ियों पर धीरे धीरे फैल रही थी, "
            "और ठंडी हवा हरे भरे पेड़ों के बीच से बहती हुई आ रही थी।"
        ),
    },
    {
        "id": "cb_it_female",
        "name": "Giulia (IT)",
        "language": "it",
        "gender": "female",
        "kokoro_voice": "if_sara",
        "text": (
            "La luce del mattino scendeva lentamente sulla valle silenziosa, "
            "mentre una brezza leggera muoveva le foglie degli alberi lungo il sentiero."
        ),
    },
    {
        "id": "cb_pt_br_female",
        "name": "Helena (PT-BR)",
        "language": "pt-br",
        "gender": "female",
        "kokoro_voice": "pf_dora",
        "text": (
            "A luz da manhã iluminava devagar as colinas verdes, "
            "enquanto uma brisa suave passava pelas árvores perto do rio tranquilo."
        ),
    },
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def render_starters(kokoro_dir: Path, out_dir: Path) -> dict[str, Any]:
    sys.path.insert(0, str(REPO_ROOT / "worker"))
    sys.path.insert(0, str(REPO_ROOT / "core"))

    from skald_core.audio.qc import check_audio_qc
    from skald_worker.adapters.kokoro import KokoroAdapter, KokoroParams
    from skald_worker.protocol import PresetVoiceSpec

    model_file = kokoro_dir / "kokoro-v1.0.fp16.onnx"
    voices_file = kokoro_dir / "voices-v1.0.bin"
    if not model_file.is_file() or not voices_file.is_file():
        raise FileNotFoundError(
            f"Kokoro files missing in {kokoro_dir}; run "
            "'python -m skald_core.models.bundled --model kokoro --dest .cache/kokoro-models'."
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    adapter = KokoroAdapter()
    adapter.load("v1.0", kokoro_dir, device="cpu", dtype="auto", threads=None)
    try:
        entries: list[dict[str, Any]] = []
        total_bytes = 0
        for item in STARTERS:
            result = adapter.synthesize(
                text=item["text"],
                language=item["language"],
                voice=PresetVoiceSpec(id=item["kokoro_voice"]),
                params=KokoroParams(speed=1.0),
                seed=SEED,
            )
            samples = np.asarray(result.samples, dtype=np.float32)
            # Peak-normalize gently only if exceeding 0.95 to keep comfortable headroom.
            peak = float(np.max(np.abs(samples)))
            if peak > 0.95:
                samples = (samples * (0.95 / peak)).astype(np.float32)

            qc = check_audio_qc(samples, result.sample_rate)
            if not qc.passed:
                raise RuntimeError(f"Starter {item['id']} failed QC: {qc.reasons}")
            if qc.duration_s <= MIN_DURATION_S:
                raise RuntimeError(
                    f"Starter {item['id']} too short: {qc.duration_s:.3f}s "
                    f"(need > {MIN_DURATION_S}s)"
                )
            if qc.duration_s > MAX_DURATION_S:
                raise RuntimeError(
                    f"Starter {item['id']} too long: {qc.duration_s:.3f}s (max {MAX_DURATION_S}s)"
                )

            wav_name = f"{item['id']}.wav"
            wav_path = out_dir / wav_name
            sf.write(str(wav_path), samples, result.sample_rate, subtype="PCM_16", format="WAV")

            size_bytes = wav_path.stat().st_size
            total_bytes += size_bytes
            sha256 = _sha256_file(wav_path)
            entry = {
                "id": item["id"],
                "name": item["name"],
                "language": item["language"],
                "gender": item["gender"],
                "file": wav_name,
                "kokoro_voice": item["kokoro_voice"],
                "text": item["text"],
                "seed": SEED,
                "sample_rate": int(result.sample_rate),
                "duration_s": round(qc.duration_s, 3),
                "size_bytes": size_bytes,
                "sha256": sha256,
            }
            entries.append(entry)
            print(
                f"WROTE {wav_name}: {qc.duration_s:.3f}s, {size_bytes} bytes, sha256={sha256[:12]}"
            )
    finally:
        adapter.unload()

    provenance: dict[str, Any] = {
        "schema_version": 1,
        "generator_script": "scripts/make_chatterbox_starters.py",
        "kokoro_revision": KOKORO_REVISION,
        "kokoro_model_file": model_file.name,
        "kokoro_model_sha256": _sha256_file(model_file),
        "voices_bin_sha256": _sha256_file(voices_file),
        "total_bytes": total_bytes,
        "voices": entries,
    }
    prov_path = out_dir / "PROVENANCE.json"
    prov_path.write_text(json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", "utf-8")
    print(f"WROTE {prov_path} (total audio bytes: {total_bytes})")
    return provenance


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kokoro-dir", type=Path, default=DEFAULT_KOKORO_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)
    render_starters(args.kokoro_dir, args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
