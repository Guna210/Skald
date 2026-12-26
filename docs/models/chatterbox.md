# Chatterbox (`chatterbox`)

Resemble AI voice-cloning neural text-to-speech family running inside an isolated PyTorch engine pack (`packs/chatterbox/`). Covers three checkpoints: **Multilingual V3** (21 languages, GPU), **Turbo** (English with paralinguistic tags, GPU), and **Nano** (compact English CPU checkpoint).

## Licenses and third-party components

| Component | Version / Ref | License | Commercial use | How Skald uses it | Source / link |
|---|---|---|---|---|---|
| Chatterbox model weights (`ve.safetensors`, `t3_*.safetensors`, `s3gen*.safetensors`, tokenizers) | `5bb1f6ee58` (V3), `749d1c1a46` (Turbo), `71ccd1d008` (Nano) | **MIT** | Yes | Downloaded directly from Hugging Face at pinned commit SHAs; zero pickle files | [ResembleAI/chatterbox](https://huggingface.co/ResembleAI/chatterbox), [chatterbox-turbo](https://huggingface.co/ResembleAI/chatterbox-turbo), [chatterbox-nano](https://huggingface.co/ResembleAI/chatterbox-nano) |
| Vendored `src/chatterbox` inference code | `ab55923c27757c90cfcc407baa57dc25a7d25217` | **MIT, with parts under Apache-2.0** | Yes | Mirrored verbatim into `worker/skald_worker/_vendor/chatterbox/` with 4 minimal patches (`PATCHES.md`) and verification script (`scripts/verify_chatterbox_mirror.py`); ships both `LICENSE` and `LICENSE-APACHE-2.0` (upstream has no `NOTICE` file) | [resemble-ai/chatterbox](https://github.com/resemble-ai/chatterbox) |
| `resemble-perth` | `1.0.1` | **MIT** | Yes | Implicit audio watermarking (`PerthImplicitWatermarker`), never disabled or stripped (SPEC D15) | PyPI `resemble-perth` |
| `setuptools` | `80.10.2` | **MIT** | Yes | Pinned `<82` because `resemble-perth==1.0.1` imports `pkg_resources.resource_filename` | PyPI `setuptools` |
| `omegaconf` | `2.4.0` | **BSD** | Yes | Used instead of `2.3.0` to avoid sdist-only `antlr4-python3-runtime==4.9.*` (`--only-binary :all:`) | PyPI `omegaconf` |
| `soxr` (via `librosa`) | `1.1.0` | **LGPL-2.1-or-later** | Yes (per D10) | Transitive resampling dependency installed into the user's pack venv | PyPI `soxr` |
| `torch` / `torchaudio` | `2.6.0+cpu` / `2.6.0+cu126` | **BSD-3-Clause** / **BSD** | Yes | Installed from the PyTorch index via `PYTORCH_INDEX_ALLOWLIST` | `download.pytorch.org` |
| `nvidia-*-cu12` (CUDA pack only, 13 wheels) | `cu126` | NVIDIA Proprietary | User-downloaded (B5) | Downloaded directly on the user's machine; never bundled or mirrored by Skald | PyPI |
| `pykakasi` | *omitted* | **GPL-3.0** | No (D10) | **Excluded** from `packs/chatterbox/`; Japanese (`ja`) is omitted from supported languages | — |
| `gradio` | *omitted* | Apache-2.0 | — | Unused UI dependency; excluded to keep packs small | — |

The full 101-package lockfile license audit is recorded in the T04.4 PR handoff. Zero GPL or AGPL packages appear in any `packs/chatterbox/locks/*.txt` lockfile (enforced by `scripts/tests/test_make_locks.py`, which also enforces `gradio` absence).

#### Apache-2.0 files in the vendored mirror

The vendored mirror is MIT, with the following 16 files under Apache-2.0 (from WeNet / CosyVoice / Alibaba / Mobvoi / ESPnet / JHU; `LICENSE-APACHE-2.0` ships in `worker/skald_worker/_vendor/chatterbox/` and `skald_worker` wheel `package-data`; upstream has no `NOTICE` file):

- `models/s3gen/decoder.py`, `f0_predictor.py`, `flow.py`, `flow_matching.py`, `hifigan.py`, `s3gen.py`
- `models/s3gen/transformer/activation.py`, `attention.py`, `convolution.py`, `embedding.py`, `encoder_layer.py`, `positionwise_feed_forward.py`, `subsampling.py`, `upsample_encoder.py`
- `models/s3gen/utils/class_utils.py`, `mask.py`

### Mirror patches (`worker/skald_worker/_vendor/chatterbox/PATCHES.md`)

1. **`mtl_tts.py` (D13):** loads `ve.safetensors` and `s3gen.safetensors` (matching upstream's `s3gen` choice, not `s3gen_v3`) instead of `.pt` pickle files. Both `.safetensors` files were verified tensor-for-tensor against their `.pt` counterparts at `5bb1f6ee58` (`max_abs_diff = 0.0`; `s3gen.pt` has one extra buffer `tokenizer.window` listed in `S3Gen.ignore_state_dict_missing` and matching `S3Gen()` construction within `5.96e-08`, 1 float32 ULP). Uses `strict=False` and explicitly fails on any missing key outside `S3Gen.ignore_state_dict_missing` or any unexpected key.
2. **`models/tokenizers/tokenizer.py` (A6):** reads `Cangjie5_TC.json` from the local pinned model directory instead of calling `hf_hub_download(...)`, so `_load_cangjie_mapping` makes no network requests. (Prior to Patch 4, `ChineseCangjieConverter.__init__` still initialized `spacy_pkuseg.pkuseg()`, which downloads `spacy_ontonotes.zip` into `~/.pkuseg` on first use.)
3. **`__init__.py`:** catches `PackageNotFoundError` around `version("chatterbox-tts")` and falls back to `"0.1.7+ab55923c27"` because the vendored mirror is imported without installing the PyPI distribution.
4. **`models/tokenizers/tokenizer.py` (A6):** initializes `spacy_pkuseg.pkuseg()` lazily inside `ChineseCangjieConverter.__call__` (invoked only for `language_id == "zh"`) rather than eagerly in `__init__`, so Multilingual V3 loads completely offline for all 21 advertised languages.

## Checkpoints and hardware tiers

| Checkpoint | Revision | Source repo | Device tier | Languages | Size (weights) | Status |
|---|---|---|---|---|---|---|
| `multilingual-v3` | `5bb1f6ee58` | `ResembleAI/chatterbox` | **CUDA only** (`cpu: null`, `min_vram_gb: 5.0`, `min_ram_gb: 8.0` policy, `rtf_reference: 1.13`) | 21 languages (omits `ja`, `zh`) | ~3.21 GB | **Verified on Tesla T4** (N=1 baseline; `duration_uncalibrated`) |
| `turbo` | `749d1c1a46` | `ResembleAI/chatterbox-turbo` | **CUDA only** (`cpu: null`, `min_vram_gb: 4.0`, `min_ram_gb: 8.0` policy, `rtf_reference: 0.57`) | `en-us`, `en-gb` | ~2.99 GB | **Verified on Tesla T4** (N=1 baseline; `duration_uncalibrated`) |
| `nano` | `71ccd1d008` | `ResembleAI/chatterbox-nano` | **CPU only** (`cuda: null`, `min_ram_gb: 8.0`, `rtf_reference: 1.35`) | `en-us`, `en-gb` | ~1.94 GB | **Verified on CPU** (V3 contract + V4 N=5 calibrated) |

### Measured CPU performance (`nano`)

Measured on cloud Linux (`Intel(R) Xeon(R) CPU @ 2.00GHz`, 4 logical cores, 15.64 GB RAM, `torch==2.6.0+cpu`):

- **Cold load time:** `25.53 s` in selftest (`11.97 s` warm OS page cache).
- **RTF:** `2.14` on first call (computing reference conditionals), **`1.34–1.40`** steady-state with cached conditionals across 200–400 chars (`rtf_reference: 1.35`).
- **Peak RSS:** `4,281.6 MiB` (`~4.18 GiB`); `min_ram_gb` set conservatively to `8.0`.
- **CPU determinism (`deterministic_cpu`):** **`True`** (verified `exact=True`, `max_abs_diff = 0.0`, and byte-identical WAV output in V3 `test_synthesize_wav_and_cpu_determinism`).
- **PerTh watermark:** verified active (`perth.PerthImplicitWatermarker().get_watermark(...) == 1.0`).
- **Colab 2-core reference run (`2026-12-26`, on `5c939bc`):** PASS (`en-us` WER `0.0000`, `en-gb` WER `0.0375`, RTF `3.45` on Colab's 2 CPU cores).

### Measured GPU performance (`multilingual-v3`, `turbo`)

Measured on Google Colab (`2026-12-26`, commit `5c939bc`): **Tesla T4**, driver `580.82.07`, Driver CUDA `13.0`, `torch 2.6.0+cu126 / 12.6`.

| Checkpoint | Device | Install (s) | Load (s) | RTF | Peak VRAM (MiB) | Catalog `min_vram_gb` (`ceil_0.5(peak × 1.25 / 1024)`) | Catalog `min_ram_gb` | Catalog `rtf_reference` | QC |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `multilingual-v3` | `cuda:0` | `144.37` | `25.39` | **`1.13`** | `3,725.7` | **`5.0`** | `8.0` *(policy figure, not measured)* | **`1.13`** | PASS |
| `turbo` | `cuda:0` | `54.98` | `31.30` | **`0.57`** | `3,199.4` | **`4.0`** | `8.0` *(policy figure, not measured)* | **`0.57`** | PASS |

Model-level `chatterbox.hardware.cuda` carries `min_vram_gb: 4.0`, `min_ram_gb: 8.0` *(policy figure, not measured)*, and `rtf_reference: null`.

## Supported languages

- **`turbo` and `nano`:** `en-us`, `en-gb` (mapped to English). Both are English-only; Turbo supports paralinguistic tags such as `[laugh]`.
- **`multilingual-v3` (21 languages, mapped from BCP-47 to Chatterbox `language_id`):**
  - **V4 passage coverage (verified on Tesla T4, N=1 baseline):** `en-us`, `en-gb` (`-> en`), `es`, `fr`, `hi`, `it`, `pt-br` (`-> pt`).
  - **Not yet verified (no selftest passages in repo):** `ar`, `da`, `de`, `el`, `fi`, `he`, `ko`, `ms`, `nl`, `no`, `pl`, `pt`, `ru`, `sv`, `sw`, `tr`.
- **Omitted languages:**
  - `ja` (Japanese) is **not advertised and rejected with `INVALID_PARAMS`** because upstream Japanese G2P requires GPL-3.0 `pykakasi`, which violates SPEC D10.
  - `zh` (Chinese) is **temporarily omitted and rejected with `INVALID_PARAMS`** until the `spacy_pkuseg` segmenter model archive (`spacy_ontonotes.zip`) is pinned in the catalog (R1-1).

## Capabilities, parameters, and starter voices

- **Capabilities:** `presets`, `clone`, `style` (`blend` and `design` not supported).
- **Clone reference spec (`clone_reference`):** `24,000 Hz`, `5.5 s`–`30.0 s`. Enforced uniformly by the adapter for all checkpoints (`multilingual-v3`, `turbo`, `nano`); clips shorter than `5.5 s` or longer than `30.0 s` are rejected cleanly with `unsupported_format`.
- **Parameters (`ChatterboxParams`):**
  - `exaggeration` (`float`, default `0.5`, range `0.0`–`2.0`): passed to `multilingual-v3`.
  - `cfg_weight` (`float`, default `0.5`, range `0.0`–`1.0`): passed to `multilingual-v3`.
  - **Turbo and Nano behavior (Q4):** when left at defaults (`0.5` / `0.5`), the adapter passes `0.0` / `0.0` silently so upstream does not emit spurious warnings. If a caller explicitly sets a non-default value on `turbo` or `nano`, the adapter emits a warning to the worker log (stderr, never stdout) and still passes `0.0`.
- **Chunk limit (`max_chars`):** `300` characters. Tested on Nano CPU across 200, 300, 350, and 400 characters (all finite, `16.80–17.51` cps, RTF `1.34–1.40`); `300` leaves comfortable margin under upstream's 1,000-token `T3` cap on slower voices or dense prose.

### Starter voices (rendered from Kokoro `model-files-v1.1`, seed `1001`)

Generated deterministically by `scripts/make_chatterbox_starters.py` into `worker/skald_worker/assets/chatterbox/` with full hashes and source text in `PROVENANCE.json` (`24 kHz` mono `PCM_16`, total `3,158,752` bytes / `3.01 MiB`):

| Voice ID | Name | Language | Gender | Kokoro source | Duration (s) | Size (bytes) |
|---|---|---|---|---|---:|---:|
| `cb_en_us_female` | Clara (EN-US) | `en-us` | female | `af_heart` | `7.500` | `360,044` |
| `cb_en_us_male` | Arthur (EN-US) | `en-us` | male | `am_michael` | `8.775` | `421,244` |
| `cb_en_gb_female` | Eleanor (EN-GB) | `en-gb` | female | `bf_emma` | `8.225` | `394,844` |
| `cb_es_female` | Lucia (ES) | `es` | female | `ef_dora` | `7.500` | `360,044` |
| `cb_fr_female` | Claire (FR) | `fr` | female | `ff_siwis` | `7.625` | `366,044` |
| `cb_hi_female` | Ananya (HI) | `hi` | female | `hf_alpha` | `9.875` | `474,044` |
| `cb_it_female` | Giulia (IT) | `it` | female | `if_sara` | `8.650` | `415,244` |
| `cb_pt_br_female` | Helena (PT-BR) | `pt-br` | female | `pf_dora` | `7.650` | `367,244` |

`turbo` and `nano` expose only the 3 English starter voices; `multilingual-v3` exposes all 8.

## V4 intelligibility calibration

### `nano` (CPU, N=5)

Calibrated with `faster-whisper` `small` (`536b0662742c02347bc0e980a01041f333bce120`, CPU `int8`, `temperature=0.0`, `language_forced=true`, `vad_filter=false`) across seeds `1001–1005` using `ceil_0.01(max(worst + 0.05, worst * 1.5))` and median `chars_per_s`:

| Language | Voice | `1001` | `1002` | `1003` | `1004` | `1005` | Worst WER | `max_error_rate` | Median `reference_cps` | QC |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `en-us` | `cb_en_us_female` | `0.0000` | `0.0000` | `0.0250` | `0.0000` | `0.0000` | `0.0250` | **`0.08`** | **`16.75`** | 5/5 PASS |
| `en-gb` | `cb_en_gb_female` | `0.0375` | `0.0000` | `0.0375` | `0.0500` | `0.0000` | `0.0500` | **`0.10`** | **`16.41`** | 5/5 PASS |

### `multilingual-v3` and `turbo` (Tesla T4, N=1 baseline)

Measured on `2026-12-26` (commit `5c939bc`) using the single-run (N=1) GPU formula `ceil_0.01(max(worst + 0.08, worst * 1.75))` (one seed because GPU output is non-deterministic; may be tightened from additional runs with Orchestrator approval per C3.5). Because the Colab runtime did not preserve `chars_per_s`, these rows carry `"duration_uncalibrated": true` and `reference_cps: null` (duration ratio reports `n/a (uncalibrated)` while silence, clipping, and NaN QC still run; `validate --release` rejects uncalibrated rows until calibrated from a report containing the new `Chars/s` column).

| Checkpoint | Language | Voice | Whisper | Measured WER | `max_error_rate` | `reference_cps` | QC |
|---|---|---|---|---:|---:|---|---|
| `multilingual-v3` | `en-us` | `cb_en_us_female` | `small` | `0.0000` | **`0.08`** | `null` (`duration_uncalibrated`) | PASS |
| `multilingual-v3` | `en-gb` | `cb_en_gb_female` | `small` | `0.0125` | **`0.10`** | `null` (`duration_uncalibrated`) | PASS |
| `multilingual-v3` | `es` | `cb_es_female` | `small` | `0.1538` | **`0.27`** | `null` (`duration_uncalibrated`) | PASS |
| `multilingual-v3` | `fr` | `cb_fr_female` | `small` | `0.0928` | **`0.18`** | `null` (`duration_uncalibrated`) | PASS |
| `multilingual-v3` | `hi` | `cb_hi_female` | `medium` | `0.3784` | **`0.67`** | `null` (`duration_uncalibrated`) | PASS |
| `multilingual-v3` | `it` | `cb_it_female` | `small` | `0.3425` | **`0.60`** | `null` (`duration_uncalibrated`) | PASS |
| `multilingual-v3` | `pt-br` | `cb_pt_br_female` | `small` | `0.2353` | **`0.42`** | `null` (`duration_uncalibrated`) | PASS |
| `turbo` | `en-us` | `cb_en_us_female` | `small` | `0.0000` | **`0.08`** | `null` (`duration_uncalibrated`) | PASS |
| `turbo` | `en-gb` | `cb_en_gb_female` | `small` | `0.0000` | **`0.08`** | `null` (`duration_uncalibrated`) | PASS |

## Watermarks

Every output from Chatterbox (`multilingual-v3`, `turbo`, and `nano`) carries Resemble AI's imperceptible **PerTh implicit audio watermark** (`resemble-perth==1.0.1`). Verified directly on Nano CPU output (`get_watermark == 1.0`). Per SPEC D15, Skald never disables, patches, or strips this watermark.

## Known issues

1. **`pkg_resources` deprecation warning:** `resemble-perth==1.0.1` imports `pkg_resources.resource_filename` (removed in `setuptools>=82`). `packs/chatterbox/requirements.in` pins `setuptools==80.10.2`; the runtime deprecation warning is preserved unsilenced per AGENTS rule 4.
2. **`diffusers` `LoRACompatibleLinear` FutureWarning:** emitted unsilenced during model import by upstream `diffusers==0.29.0`.
3. **`Reference mel length is not equal to 2 * reference token length`:** warning emitted by upstream Chatterbox when conditioning on some reference clips; synthesis completes normally.
4. **Japanese (`ja`) omitted:** excluded because upstream Japanese G2P requires GPL-3.0 `pykakasi` (D10).
5. **Chinese (`zh`) temporarily omitted:** excluded because `spacy_pkuseg.pkuseg()` downloads `spacy_ontonotes.zip` into `~/.pkuseg` on first use; Patch 4 makes initialization lazy so non-`zh` loads stay offline. Re-enable once the segmenter archive is pinned in the catalog (R1-1).
6. **Style parameters ignored on Turbo/Nano:** `exaggeration` and `cfg_weight` apply only to `multilingual-v3` (see Q4 above).
7. **Optional multilingual normalizers:** upstream tries lazy imports of `dicta_onnx` (`he`) and `russian_text_stresser` (`ru`). Hebrew diacritization and Russian stress labeling log warnings and fall back cleanly if unavailable.
8. **Higher Multilingual V3 WER on some languages:** Multilingual V3's WER is notably higher than Kokoro's on the same passages for it (0.34 vs 0.16), hi (0.38 vs 0.29) and pt-br (0.24 vs 0.09). The cause is unknown (possibly the cross-lingual Kokoro-made reference clips); to be checked in the T08.3 listening review.
9. **Uncalibrated GPU duration ratios:** `multilingual-v3` and `turbo` threshold rows carry `duration_uncalibrated: true` (`reference_cps: null`) until calibrated from a future GPU report containing the `Chars/s` column; `validate --release` rejects them until then.
