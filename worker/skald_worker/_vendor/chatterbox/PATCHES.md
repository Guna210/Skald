# Patches applied to vendored `chatterbox`

Upstream: `https://github.com/resemble-ai/chatterbox` @ `ab55923c27757c90cfcc407baa57dc25a7d25217` (MIT License).
All other files under `worker/skald_worker/_vendor/chatterbox/` are byte-identical to upstream (verified by `scripts/verify_chatterbox_mirror.py`).

## Patch 1 — `mtl_tts.py` (D13: safetensors instead of pickle checkpoints)

In `ChatterboxMultilingualTTS.from_local()`:
- Replace `torch.load(ckpt_dir / "ve.pt", map_location=map_location, weights_only=True)` with `load_safetensors(ckpt_dir / "ve.safetensors")`.
- Replace `torch.load(ckpt_dir / "s3gen.pt", map_location=map_location, weights_only=True)` with `load_safetensors(ckpt_dir / "s3gen.safetensors")` (matches upstream's `s3gen` choice, not `s3gen_v3`). Pass `strict=False` and assert that any missing keys belong to `S3Gen.ignore_state_dict_missing` (`("tokenizer._mel_filters", "tokenizer.window")`) and `unexpected_keys` is empty.

Result: `catalog/catalog.json` pins zero pickle files for Chatterbox.

### `.pt` vs `.safetensors` equivalence check (Q2)

Verified against `ResembleAI/chatterbox` @ `5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18` using `torch==2.6.0+cpu` (`weights_only=True`) and `safetensors==0.5.3`:

| Pair | `.pt` keys | `.safetensors` keys | Key diffs | Shape diffs | Dtype diffs | Max abs diff |
|---|---:|---:|---|---:|---:|---:|
| `ve.pt` vs `ve.safetensors` | 16 | 16 | none | 0 | 0 | `0.0` |
| `s3gen.pt` vs `s3gen.safetensors` | 2,490 | 2,489 | `tokenizer.window` only in `.pt` (in `S3Gen.ignore_state_dict_missing`) | 0 | 0 | `0.0` |

`S3Gen().tokenizer.window` initialized at construction (`torch.Size([400])`, `torch.float32`) matches `s3gen.pt["tokenizer.window"]` within `max_abs_diff = 5.960464477539063e-08` (1 float32 ULP of the deterministic Hann window). Because `S3Token2Wav` inherits `torch.nn.Module.load_state_dict` directly without a custom override, Patch 1 loads `s3gen.safetensors` with `strict=False` and explicitly enforces `missing_keys <= S3Gen.ignore_state_dict_missing` and `unexpected_keys == []`.

## Patch 2 — `models/tokenizers/tokenizer.py` (A6: offline `Cangjie5_TC.json`)

In `ChineseCangjieConverter._load_cangjie_mapping(self, model_dir=None)`:
- Read `Path(model_dir) / "Cangjie5_TC.json"` directly from the local catalog-pinned model directory instead of calling `hf_hub_download(...)`.
- Raises `FileNotFoundError` (caught and logged by upstream's existing `except Exception` handler) if absent, with zero runtime network access.

## Patch 3 — `__init__.py` (vendored package version lookup)

In `__init__.py`:
- Catch `importlib.metadata.PackageNotFoundError` around `version("chatterbox-tts")` and fall back to `"0.1.7+ab55923c27"` because the vendored mirror is imported without installing the PyPI `chatterbox-tts` distribution (Q1).
