# Kokoro-82M (`kokoro`)

Bundled CPU-first neural text-to-speech model (`Kokoro-82M` v1.0) running inside the Skald core worker via `onnxruntime` (no PyTorch engine pack required).

## Licenses and third-party components

| Component | Version / Tag | License | Commercial use | How Skald uses it | Source / link |
|---|---|---|---|---|---|
| Kokoro-82M weights (`kokoro-v1.0.fp16.onnx`, `voices-v1.0.bin`) | `model-files-v1.1` | **Apache-2.0** | Yes | Bundled ONNX graph & `.npz` voice embeddings loaded with `allow_pickle=False` | Weights: [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) · Assets: [thewh1teagle/kokoro-onnx `model-files-v1.1`](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1) |
| Mirrored inference call (`KokoroAdapter._run_ort_tokens`) | `0.6.1` | **MIT** | Yes | Thin `onnxruntime.InferenceSession` call mirrored with attribution; `kokoro-onnx` itself is never imported (G-K1) | [thewh1teagle/kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) |
| `misaki` + copied `E2M`/`e2m` mappings | `0.9.4` | **Apache-2.0** | Yes | Plain `misaki.en.G2P` for English; `EspeakFallback.E2M` & `EspeakG2P.e2m` copied into `kokoro.py` with attribution (`misaki.espeak` never imported, G-K2) | [hexgrad/misaki](https://github.com/hexgrad/misaki) |
| `spacy` & `en_core_web_sm` | `3.8.21` / `3.8.0` | **MIT** | Yes | English POS tagging for `misaki.en`; runtime download disabled | [explosion/spaCy](https://github.com/explosion/spaCy) |
| `num2words` | `0.5.14` | **LGPL-2.1** | Yes (in-process per G-K5) | Imported by `misaki.en` for number expansion; collected outside PYZ in T09.1 | [savoirfairelinux/num2words](https://github.com/savoirfairelinux/num2words) |
| `espeak-ng` executable & `espeak-ng-data` | `1.52.0` (`4870adfa25b1a32b4361592f1be8a40337c58d6c`) | **GPL-3.0-or-later** | Yes (separate executable per D10 / G-K3) | Child subprocess (`--ipa=3 --tie=^ --stdin` with `--path` + `ESPEAK_DATA_PATH`) for English OOD words & `es`/`fr`/`hi`/`it`/`pt-br`; `libespeak-ng` never loaded in-process | Upstream: [espeak-ng 1.52.0](https://github.com/espeak-ng/espeak-ng/tree/1.52.0) · Mirrored source (GPL Corresponding Source): [deps-v2 `espeak-ng-1.52.0.tar.gz`](https://github.com/Guna210/Skald/releases/download/deps-v2/espeak-ng-1.52.0.tar.gz) |
| Windows VC++ 2015–2022 CRT DLLs (`msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`) | `14.44.35112` | Microsoft Visual C++ Redistributable terms | Yes | Bundled alongside `espeak-ng.exe` in `espeak-ng-1.52.0-win64.zip` (`mbrola.dll` confirmed not imported) | Bundled from `Microsoft.VC143.CRT` on `windows-latest`; [deps.lock.json](../../scripts/deps.lock.json) |

Forbidden packages rejected by startup check and adapter dependency check: `kokoro-onnx`, `phonemizer`, `phonemizer-fork`, `espeakng-loader`.

## Supported languages and voices

- **Supported launch languages (7):** `en-us` (20 voices), `en-gb` (8 voices), `es` (3 voices), `fr` (1 voice), `hi` (4 voices), `it` (2 voices), `pt-br` (3 voices) — **41 preset voices total**, 24 kHz mono PCM_16 output.
- **Excluded at launch (G-K4):** `ja` (`jf_*`, `jm_*`) and `zh` (`zf_*`, `zm_*`) are not offered at launch because `misaki[ja]`/`misaki[zh]` require sdist-only packages and large dictionaries (~770 MB UniDic / ~86.5 MiB Chinese dicts) and exceed the 600 MB installer budget.

## Capabilities and parameters

- **Capabilities:** `presets`, `blend`, `speed` (`clone` and `design` not supported).
- **Blending:** Normalized weighted linear average of `(510, 1, 256)` float32 style vectors across preset voices; verified clear synthesis with 0.0 Whisper WER on `0.6 * af_heart + 0.4 * am_michael`.
- **Parameters (`KokoroParams`):**
  - `speed` (`float`, default `1.0`, range `0.5`–`2.0`): Speech playback speed multiplier (SPEC C1.3).
- **Chunk limit (`max_chars`):** `350` characters. Empirically, 400 characters reached 518 phoneme tokens on digit-heavy English (`en-us`) and 471 on dense Hindi (`hi`), near or over Kokoro's 510-token ONNX limit (`voices` shape `(510, 1, 256)`). `max_chars = 350` keeps most prose under 510 tokens, and digit-heavy or high-expansion chunks are split internally (`_split_token_batches`) so every ONNX Runtime call stays at or below 510 phoneme tokens.
- **CPU determinism (`deterministic_cpu`):** `False` (measured `max_abs_diff = 0.063–0.108` across repeated CPU runs on both `fp16` and `fp32`, including with `onnxruntime.set_seed`, due to internal stochastic noise nodes in the ISTFTNet decoder).

## Precision selection (G-K6: `fp16` vs `fp32`)

Measured on cloud Linux (`Intel(R) Xeon(R) CPU @ 2.30GHz`, 2 cores, ONNX Runtime `1.32.0` `CPUExecutionProvider`) with `faster-whisper==1.2.1` (`base`, `temperature=0.0`, CPU `int8`):

| Metric | `kokoro-v1.0.onnx` (`fp32`) | `kokoro-v1.0.fp16.onnx` (`fp16`) | Notes |
|---|---:|---:|---|
| Model size | `325,505,369` B (`310.43 MiB`) | `163,527,961` B (`155.95 MiB`) | `fp16` saves **154.48 MiB**, keeping total installer under SPEC A6's **600 MB** ceiling |
| `voices-v1.0.bin` | `28,214,398` B (`26.91 MiB`) | `28,214,398` B (`26.91 MiB`) | Shared across precisions |
| Cold load time (isolated) | `2.16 s` | `2.14 s` | `fp16` loads comparably |
| Peak RSS (isolated) | `448.8 MiB` | `533.8 MiB` | Both stay well below the `min_ram_gb: 4.0` conservative policy figure |
| Mean CPU RTF (4 samples) | `0.730` (`0.669`–`0.846`) | `0.703` (`0.665`–`0.785`) | Faster than real time even on 2 vCPUs |
| Whisper WER (`en_us`, OOD names) | `0.1176` | `0.1176` | Identical transcripts (`Utterson`, `Scrooge`) |
| Whisper WER (`en_gb`, OOD names) | `0.2308` | `0.3077` | Identical spoken words; Whisper formatted `"seven"` vs `"7"` |
| Whisper WER (`es`) | `0.0000` | `0.0000` | Identical transcripts |
| Whisper WER (`fr`) | `0.0000` | `0.0000` | Identical transcripts |
| Whisper WER (`en_us` blend) | `0.0000` | `0.0000` | `af_heart` 60% + `am_michael` 40% |
| ORT stderr warnings | None | 48 `Reciprocal` `constant_folding` warnings at load | Emitted unsilenced per AGENTS rule 4 |

**Decision:** Bundle **`kokoro-v1.0.fp16.onnx`** (`sha256: f3a290d384fbb27966d462905c71a46cef9e5fd00516b40df32a0b4afe77ac96`) + `voices-v1.0.bin` (`sha256: bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d`). It saves 154.48 MiB against the 600 MB installer budget with parity in CPU RTF and Whisper intelligibility.

## Upstream recommended settings

- Sample rate: **24,000 Hz** mono `PCM_16`.
- Default speed: `1.0` (safe range `0.5`–`2.0`).
- Style indexing: `voice_embeddings[min(len(phoneme_tokens), len(voice_embeddings)) - 1]` wrapped with `input_ids = [0, *phoneme_tokens, 0]` (`max_phoneme_tokens = 510`).

## Measured speed and hardware requirements

- **CPU:** `min_ram_gb: 4.0` (conservative policy figure; measured isolated peak RSS is `534 MiB` / `533.8 MiB`, `rtf_reference: 0.70`, measured `0.67–0.78` on 2-core Intel Xeon @ 2.30 GHz).
- **CUDA:** Not configured (`cuda: null`); runs on CPU only.

## Known issues

1. **ORT `constant_folding` warnings on `kokoro-v1.0.fp16.onnx`:** ONNX Runtime logs `Could not find a CPU kernel and hence can't constant fold Reciprocal node ...` to stderr during session creation; inference completes normally and warnings are preserved in worker logs.
2. **Non-deterministic CPU output:** Consecutive syntheses with the same seed differ at sample level (`deterministic_cpu = False`).
3. **English fallback & non-English coverage:** English out-of-dictionary names and `es`/`fr`/`hi`/`it`/`pt-br` depend on the `espeak-ng 1.52.0` subprocess (all 7 launch languages are gated by V4 intelligibility thresholds in `selftest/thresholds.json`).
4. **Windows `espeak-ng --version` without registry key:** Every `espeak-ng` child invocation sets `ESPEAK_DATA_PATH` explicitly in the child environment alongside `--path` to avoid `espeak_ng_InitializePath`'s uninitialized-registry crash in 1.52.0.

## Watermarks

Kokoro-82M produces **no built-in audio watermark** (`watermark: null`). Skald still records model attribution in project render metadata and exports per D15.
