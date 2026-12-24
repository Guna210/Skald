# Patches applied to vendored `chatterbox`

Upstream: `https://github.com/resemble-ai/chatterbox` @ `ab55923c27757c90cfcc407baa57dc25a7d25217` (MIT License).
All other files under `worker/skald_worker/_vendor/chatterbox/` are byte-identical to upstream (verified by `scripts/verify_chatterbox_mirror.py`).

## Patch 1 — `mtl_tts.py` (D13: safetensors instead of pickle checkpoints)

In `ChatterboxMultilingualTTS.from_local()`:
- Replace `torch.load(ckpt_dir / "ve.pt", map_location=map_location, weights_only=True)` with `load_safetensors(ckpt_dir / "ve.safetensors")`.
- Replace `torch.load(ckpt_dir / "s3gen.pt", map_location=map_location, weights_only=True)` with `load_safetensors(ckpt_dir / "s3gen.safetensors")` (matches upstream's `s3gen` choice, not `s3gen_v3`).

Result: `catalog/catalog.json` pins zero pickle files for Chatterbox.

### `.pt` vs `.safetensors` equivalence check (Q2)

Pending pack installation verification (populated during T04.4 CPU pack verification).

## Patch 2 — `models/tokenizers/tokenizer.py` (A6: offline `Cangjie5_TC.json`)

In `ChineseCangjieConverter._load_cangjie_mapping(self, model_dir=None)`:
- Read `Path(model_dir) / "Cangjie5_TC.json"` directly from the local catalog-pinned model directory instead of calling `hf_hub_download(...)`.
- Raises `FileNotFoundError` (caught and logged by upstream's existing `except Exception` handler) if absent, with zero runtime network access.
