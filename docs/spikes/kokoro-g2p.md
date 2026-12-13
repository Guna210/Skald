# Spike T03.9 — Kokoro G2P and GPL compliance (`espeak-ng`)

Status: findings for Orchestrator/owner review. Input for T04.1 (Kokoro adapter), T04.2 (intelligibility thresholds), and T09.1/T09.4 (frozen core & notices).
Date of measurements: 2026-12-12 (UTC). Ran on cloud Linux (Ubuntu 24.04 x86_64, Python 3.12.16). No Windows machine or GPU was used here.

**Pinned packages tested:** `kokoro-onnx==0.6.1`, `misaki==0.9.4`, `onnxruntime==1.32.0`, `spacy==3.8.21`, `en-core-web-sm==3.8.0`, `num2words==0.5.14`, `phonemizer==3.6.0`, `espeakng-loader==0.2.4`, `numpy==2.5.4`, `soundfile==0.14.0`; `misaki[zh]` (`jieba==0.42.1`, `pypinyin==0.55.0`, `pypinyin-dict==0.9.0`, `cn2an==0.5.24`, `ordered-set==4.1.0`, `proces==0.1.7`); `misaki[ja]` partial (`fugashi==1.5.2`, `jaconv==0.5.0`, `mojimoji==0.0.13`, `unidic==1.1.0`, `unidic-lite==1.0.8`; `pyopenjtalk==0.4.1` sdist inspected without building); permissive fallback (`ttstokenizer==1.1.0`, `nltk==3.10.4`; `inference4j/g2p-en-us` ONNX at commit `d37c4eab8017666e63bb417350544fa6b4193af4`); `espeak-ng==1.52.0`.

**Every measurement below** comes from the scripts in `docs/spikes/kokoro-g2p/` and captured JSON outputs under `docs/spikes/kokoro-g2p/results/` unless explicitly marked *estimate* or *not measured*.

## Reproduce

Run from the repository root (after sourcing `scripts/dev-env.sh` and setting up throwaway venvs under `.cache/spike-kokoro-g2p/` as shown below; requires network access to PyPI, GitHub, and Hugging Face, plus `cmake`/`gcc`/`g++` for the `espeak-ng` Linux build):

```bash
source scripts/dev-env.sh
export UV_SYSTEM_CERTS=1
BASE=.cache/spike-kokoro-g2p
PY=$(command -v python3.12)

for name in venv-full venv-clean venv-kokoro-nodeps venv-zh venv-ja venv-permissive; do
  uv venv --python "$PY" --no-project "$BASE/$name"
done

uv pip install --python "$BASE/venv-full/bin/python" -e core kokoro-onnx==0.6.1 onnxruntime==1.32.0 misaki==0.9.4 spacy==3.8.21 "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl" num2words==0.5.14 phonemizer==3.6.0 espeakng-loader==0.2.4
uv pip install --python "$BASE/venv-clean/bin/python" -e core onnxruntime==1.32.0 misaki==0.9.4 spacy==3.8.21 "https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl" num2words==0.5.14
uv pip install --python "$BASE/venv-kokoro-nodeps/bin/python" --no-deps kokoro-onnx==0.6.1 onnxruntime==1.32.0 numpy==2.5.4
uv pip install --python "$BASE/venv-zh/bin/python" misaki==0.9.4 cn2an==0.5.24 jieba==0.42.1 ordered-set==4.1.0 pypinyin==0.55.0 pypinyin-dict==0.9.0
uv pip install --python "$BASE/venv-ja/bin/python" misaki==0.9.4 fugashi==1.5.2 jaconv==0.5.0 mojimoji==0.0.13 unidic==1.1.0 unidic-lite==1.0.8
uv pip install --python "$BASE/venv-permissive/bin/python" ttstokenizer==1.1.0 onnxruntime==1.32.0 numpy==2.5.4

"$BASE/venv-full/bin/python" docs/spikes/kokoro-g2p/01_inspect_packages_and_models.py
"$BASE/venv-clean/bin/python" docs/spikes/kokoro-g2p/02_measure_english_no_fallback.py
"$BASE/venv-full/bin/python" docs/spikes/kokoro-g2p/03_espeak_subprocess.py
"$BASE/venv-clean/bin/python" docs/spikes/kokoro-g2p/04_eval_permissive_fallbacks.py
"$BASE/venv-clean/bin/python" docs/spikes/kokoro-g2p/05_measure_cjk_and_bundle_sizes.py
```

---

## 1. Summary

1. **`kokoro-onnx==0.6.1` cannot be imported in our core under D10.** Even when called with `is_phonemes=True`, `kokoro_onnx/__init__.py` unconditionally imports `.tokenizer.Tokenizer`, which imports `phonemizer` (**GPL-3.0-or-later**) and `espeakng_loader` (MIT upstream repo `LICENSE`, **but the published wheel has no license file or metadata and bundles GPL-3.0 `libespeak-ng.so`/`.dll` + `espeak-ng-data` without `COPYING`**) at module top level and calls `ctypes.cdll.LoadLibrary` **in-process** in `Tokenizer.__init__()` (verified in `/proc/self/maps`). Installing `kokoro-onnx --no-deps` immediately fails on `import kokoro_onnx` (`ModuleNotFoundError: No module named 'espeakng_loader'`). Meanwhile, calling `onnxruntime.InferenceSession` directly on `kokoro-v1.0.onnx` takes ~40 lines of Python, requires zero GPL dependencies, and executes the exact same ONNX graph.
2. **English without a fallback (`fallback=None`) is unacceptable for audiobooks.** Across the two public-domain EPUBs, Misaki's built-in lexicons miss **1.891%** of word tokens in *Dr. Jekyll and Mr. Hyde* (543/28,717; 70 unique; **61.61%** of paragraphs affected) and **0.982%** in *A Christmas Carol* (312/31,768; 86 unique; **21.21%** of paragraphs affected) for `en-us` (similar for `en-gb`: 1.919% / 0.900%). Misaki emits `'❓'` for OOD words; `'❓'` is absent from Kokoro's 114-token vocabulary, so **Kokoro silently drops main character names (`Utterson`, `Hyde`, `Jekyll`, `Cratchit`, `Fezziwig`, `Lanyon`, `Enfield`) and even ordinary past verbs (`copied` in `en-us`/`en-gb`, `denied` in `en-us`, `nodded` in `en-gb`) from speech**.
3. **Evaluation (b) — `espeak-ng 1.52.0` as a separate executable works cleanly and cheaply.** Official `espeak-ng 1.52.0` ships an x64-only per-machine Windows installer (`espeak-ng.msi`, **12,765,862 B**, SHA-256 `7f673c709ea5dd579d3b5ebb98688cc575328a6ab7438d2bc405b88cedaeafb9`; no official portable zip — `msiextract` extracts `espeak-ng.exe` ~27 KB, `libespeak-ng.dll` ~477 KB reporting `1.52.0`, and `espeak-ng-data` 441 files / `23,990,951 B`, totaling `24,495,271 B`, plus VC++ runtime DLLs) and a source tarball (no official Linux binary). Built statically on Linux with CMake (`BUILD_SHARED_LIBS=OFF`), the stripped Linux binary is **522,728 B** (depends only on `libc`/`libm`) plus **18,373,365 B** (17.52 MiB, 364 files) for `espeak-ng-data` (**6.76 MiB** as `.tar.xz`), relocatable via `--path=<parent>` or `ESPEAK_DATA_PATH`. Subprocess latency **measured on Linux** is **9.25 ms** mean per word (or **1.06 ms/word** batched via `--stdin`) and **15.25 ms** mean per sentence — ~0.65 s–5.02 s per entire novel for English OOD words (**Windows spawn latency was not measured**). **Critical CLI pitfall found:** `espeak-ng --stdin` drops the last byte unless input ends with `\n`, and interprets `[[...]]` as literal phoneme overrides unless escaped.
4. **Evaluation (c) — Permissive ONNX BART fallback is real and fast, with quality/accent trade-offs.** `PeterReid/graphemes_to_phonemes_en_us` (Apache-2.0 weights; pre-exported ONNX in `inference4j/g2p-en-us`, **3.00 MiB** encoder+decoder) runs on `onnxruntime` in **4.72 ms** median/word, outputs 100% valid Kokoro vocab tokens, and handles unseen names (`Utterson`, `Cratchit`, `Fezziwig`, `Dilber`) well — but mangles `Gutenberg`, `copied`, and curly apostrophes (`Marley’s`), and **`en-gb` has no pre-exported ONNX**. Adding `cmu_misaki_us.json` (3.26 MiB, BSD-2-Clause derived) covers 53.8% of `en-us` OOD occurrences before BART runs. `ttstokenizer==1.1.0` fails offline-first checks (`nltk.download()` on import), costs 182 MB + 55 ms/word, and uses non-Misaki IPA conventions.
5. **Japanese (`ja`) and Mandarin Chinese (`zh`) should not be offered for Kokoro at launch.** `misaki[ja]` breaks at import without sdist-only `pyopenjtalk` (needs CMake + C++ toolchain; downloads 22.6 MiB OpenJTalk dict at runtime) and requires `unidic` (**525.9 MB** zip / **~770 MB unpacked, documented upstream, not measured**, blowing past the 600 MB installer cap alone), while Kokoro's 5 `ja` voices are graded `C-` to `C+`. `misaki[zh]` adds **86.48 MiB** (`jieba` is sdist-only; `pypinyin-dict` bundles `CC-BY-SA` CC-CEDICT and `zdic` data; `ZHG2P` prints warnings to `stdout`), `v1.0`'s 8 Chinese voices are graded **D**, and `v1.1-zh` requires a second **379.3 MB** ONNX + voices bundle.
6. **Model precision impacts T09.1's 600 MB installer ceiling (SPEC A6).** `kokoro-v1.0.onnx` (`fp32`, 310.4 MiB) + `voices-v1.0.bin` (26.9 MiB) + `deps-v1` (~179–197 MiB) + Electron + Python deps exceeds 600 MB; `kokoro-v1.0.fp16.onnx` (**156.0 MiB**, upstream spectral correlation 0.999 vs `fp32`) keeps the installer under 600 MB. Also note **Kokoro ONNX is not CPU bit-deterministic** across repeated `InferenceSession.run()` calls (`max_abs_diff ≈ 0.05–0.08`).
7. **Primary recommendation:** Support `en-us`, `en-gb`, `es`, `fr`, `hi`, `it`, `pt-br` via **(b) `espeak-ng 1.52.0` separate executable** (subject to owner confirmation to ship GPL-3.0 binary + our own uploaded source tarball copy in `deps-v*`; `es`/`fr`/`hi`/`it`/`pt-br` share the exact same `espeak-ng` binary at zero extra bundle bytes and get gated by T04.2 Whisper WER checks), and mark **`ja` and `zh` as not offered for Kokoro at launch**. If the owner prefers **zero GPL binaries** in the installer, support `en-us` via **(c) `cmu_misaki_us.json` + `PeterReid` ONNX BART** (plus `en-gb` if we export `PeterReid/graphemes_to_phonemes_en_gb` to ONNX) and mark `es`, `fr`, `hi`, `it`, `pt-br`, `ja`, `zh` as **not offered for Kokoro at launch**.

---

## 2. Model files (`model-files-v1.1`) and `kokoro-onnx` GPL blocker

### 2.1 `model-files-v1.1` inventory (`thewh1teagle/kokoro-onnx`)

All 8 files downloaded from `https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/<file>` and verified locally (`01_packages_and_models.json`):

| File | Size (bytes) | Size (MiB) | SHA-256 | Role / Notes |
|---|---:|---:|---|---|
| `kokoro-v1.0.onnx` | 325,505,369 | 310.43 | `beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a` | v1.0 fp32; `vocab_size=114` (`kokoro_config` metadata) |
| `kokoro-v1.0.fp16.onnx` | 163,527,961 | 155.95 | `f3a290d384fbb27966d462905c71a46cef9e5fd00516b40df32a0b4afe77ac96` | v1.0 fp16 (emits ORT `Reciprocal` constant-folding warnings on stderr); `vocab_size=114` |
| `kokoro-v1.0.int8.onnx` | 114,119,327 | 108.83 | `ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c` | v1.0 int8; `vocab_size=114` |
| `voices-v1.0.bin` | 28,214,398 | 26.91 | `bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d` | `.npz` archive (`allow_pickle=False` OK); **54** voices (`[510, 1, 256]` `float32`) |
| `kokoro-v1.1-zh.onnx` | 325,506,167 | 310.43 | `859f9ded9f53be16c24857cdab3254a45da53c3afd5ba6ef134c7de3f822e326` | v1.1-zh fp32; `vocab_size=171` (adds 66 Zhuyin/tone tokens, drops 9 v1.0 tokens) |
| `kokoro-v1.1-zh.fp16.onnx` | 163,528,759 | 155.95 | `a628ea5d6fbde96d1a85f691a6a00847829937f9e488021ba2c5359bc6ea08b5` | v1.1-zh fp16 |
| `kokoro-v1.1-zh.int8.onnx` | 114,120,125 | 108.83 | `11751c087b4bbeed031e2b687b11dda698bd27ba0509472f960b57f835a999f7` | v1.1-zh int8 |
| `voices-v1.1-zh.bin` | 53,815,880 | 51.32 | `14cb6186c99e4f6016871405f62046c5df863ae27465cbdc4ee08be7dd703acd` | `.npz` archive (`allow_pickle=False` OK); **103** voices (`2 af`, `1 bf`, `100 zf/zm`) |

All ONNX models take inputs `input_ids` (`int64 [1, N]`, wrapped with `[0, *tokens, 0]`), `style` (`float32 [1, 256]`, indexed by `voice[min(len(tokens), len(voice)) - 1]`), and `speed` (`float32 [1]`), and output `waveform` (`float32`, 24 kHz) and `duration` (`int64`). Note that `voices-v1.0.bin` and `voices-v1.1-zh.bin` are both NumPy `.npz` archives loadable with `np.load(..., allow_pickle=False)`, satisfying D13.

### 2.2 Why `kokoro-onnx` cannot be imported in our core (D10)

`kokoro-onnx==0.6.1` (MIT) declares mandatory runtime dependencies `phonemizer>=3.4.0` (**GPL-3.0-or-later**) and `espeakng-loader>=0.2.4` (MIT upstream repo `LICENSE`, **but the published PyPI wheel `0.2.4` has no license file or license metadata and bundles the GPL-3.0 `libespeak-ng.so`/`.dll` plus `espeak-ng-data` without `COPYING`**). Empirically (`01_packages_and_models.json`):

- Installing `kokoro-onnx==0.6.1` with `--no-deps` fails on `import kokoro_onnx` (`ModuleNotFoundError: No module named 'espeakng_loader'`), because `kokoro_onnx/__init__.py:20` imports `.tokenizer.Tokenizer` unconditionally and `kokoro_onnx/tokenizer.py:8-10` runs top-level `import espeakng_loader; import phonemizer`.
- Instantiating `Kokoro(model_path, voices_path)` executes `Tokenizer.__init__()`, which calls `ctypes.cdll.LoadLibrary(espeak_config.lib_path)` **in-process** even if the caller only passes `is_phonemes=True`. In `venv-full`, `sys.modules` held 21 `phonemizer`/`espeakng_loader` modules and `/proc/self/maps` mapped `espeakng_loader/libespeak-ng.so` (661,568 B, `espeak-ng 1.52.0`) directly into the Python process.
- Running `onnxruntime.InferenceSession` directly in `venv-clean` (with zero `phonemizer` or `espeakng_loader` installed) produced `[]` for `loaded_gpl_modules` and `[]` for `/proc/self/maps`, producing the exact same `37,800` audio samples for `"Hello world."`.
- **Important T04.1 note on CPU determinism:** Running the exact same inputs twice on the same `onnxruntime.InferenceSession` (`kokoro-v1.0.onnx`) yielded `exact_equal=False` (`max_abs_diff = 0.0834`), because Kokoro's ISTFTNet ONNX graph contains internal stochastic noise generation. T04.1 should check whether `onnxruntime.set_seed(...)` makes it deterministic or set `deterministic_cpu=False`.

---

## 3. How `kokoro-onnx` + `misaki` handle all 9 Kokoro languages

Note on `misaki` packaging: **PyPI `misaki==0.9.4`** (`Apache-2.0`) depends only on `addict` and `regex`. Beware of `misaki-fork==0.9.6` or `hexgrad/misaki` `main` after PR #74 (commit `232a5e32`): those added `torch` and `transformers` imports at the top of `misaki/en.py`, which would pull PyTorch into the core. `misaki==0.9.4` on PyPI does **not** import `torch` or `transformers`.

`kokoro-onnx`'s built-in `Kokoro.create(..., is_phonemes=False)` only calls `phonemizer.phonemize(text, lang)` (pure espeak-ng, skipping Misaki) via `phonemizer` + `espeakng_loader` (wheel has no license file/metadata and bundles GPL `libespeak-ng` + data without `COPYING`). In upstream `kokoro-onnx/examples/*.py`, callers invoke **`misaki`** first and pass `is_phonemes=True` to `Kokoro` (which still loads `libespeak-ng` in-process via `espeakng-loader` when `Kokoro` constructs `Tokenizer`). Below is how `misaki==0.9.4` + `kokoro-onnx` handle each of the 9 languages in `voices-v1.0.bin`:

| Lang | Voices (`v1.0`) & `VOICES.md` top grade | `misaki` / `kokoro-onnx` code path & dictionaries | `espeak-ng` involved? How? |
|---|---|---|---|
| `en-us` | 20 (`11F 9M`: `af_heart` **A**, `af_bella` **A-**) | `misaki.en.G2P(trf=False, british=False, fallback=...)`. Uses `spacy` (`en_core_web_sm`) POS tagger + `num2words` (LGPL-2.1) + Misaki's `us_gold.json` (90,201 entries, 3.00 MB) and `us_silver.json` (93,361 entries, 3.10 MB), plus rule-based inflection/stress merging. | **Yes, OOD fallback only.** `EspeakFallback(british=False)` calls `phonemizer.backend.EspeakBackend('en-us', tie='^')` → **in-process `libespeak-ng`** via `ctypes` (through `espeakng-loader`, whose wheel has no license file/metadata and omits `COPYING`). |
| `en-gb` | 8 (`4F 4M`: `bf_emma` **B-**) | `misaki.en.G2P(trf=False, british=True, fallback=...)`. Same `spacy` + `num2words` pipeline, using `gb_gold.json` (87,352 entries, 2.84 MB) and `gb_silver.json` (109,766 entries, 3.66 MB). | **Yes, OOD fallback only.** `EspeakFallback(british=True)` calls `EspeakBackend('en-gb', tie='^')` → **in-process `libespeak-ng`** (same `espeakng-loader` wheel caveat). |
| `es` | 3 (`1F 2M`: `ef_dora`, `em_alex`, `em_santa`; ungraded) | `misaki.espeak.EspeakG2P(language='es')`. No Misaki dictionary; calls `phonemizer.backend.EspeakBackend('es', preserve_punctuation=True, with_stress=True, tie='^', language_switch='remove-flags')` + 11-entry `e2m` replacement + strips `^` and `-`. | **Yes, 100% of text** → **in-process `libespeak-ng`**. |
| `fr` | 1 (`ff_siwis`, **B-**, <11h SIWIS CC BY) | `misaki.espeak.EspeakG2P(language='fr-fr')`. Same `EspeakBackend('fr-fr', ...)` + `e2m` path. | **Yes, 100% of text** → **in-process `libespeak-ng`**. |
| `hi` | 4 (`2F 2M`, **C**, MM minutes) | `misaki.espeak.EspeakG2P(language='hi')`. Same `EspeakBackend('hi', ...)` + `e2m` path. | **Yes, 100% of text** → **in-process `libespeak-ng`**. |
| `it` | 2 (`1F 1M`, **C**, MM minutes) | `misaki.espeak.EspeakG2P(language='it')`. Same `EspeakBackend('it', ...)` + `e2m` path. | **Yes, 100% of text** → **in-process `libespeak-ng`**. |
| `pt-br` | 3 (`1F 2M`: `pf_dora`, `pm_alex`, `pm_santa`; ungraded) | `misaki.espeak.EspeakG2P(language='pt-br')`. Same `EspeakBackend('pt-br', ...)` + `e2m` path. | **Yes, 100% of text** → **in-process `libespeak-ng`**. |
| `ja` | 5 (`4F 1M`, **C-** to **C+**) | `misaki.ja.JAG2P(version='cutlet'|'pyopenjtalk')`. Default `version='cutlet'` uses `Cutlet` (`fugashi` + `unidic` + `jaconv` + `mojimoji` + `num2kana` + `misaki/data/ja_words.txt` 1.92 MB). `version='pyopenjtalk'` uses `pyopenjtalk.run_frontend` + `M2P` + pitch marks. **Note:** `misaki/ja.py` imports `pyopenjtalk` unconditionally at module top level (confirmed: `from misaki import ja` fails with `ModuleNotFoundError` when `pyopenjtalk` is absent, even for `cutlet`). | **No** (unless user handles interleaved English manually; `JAG2P` itself does not call espeak-ng, though `kokoro-onnx` still loads it on import). |
| `zh` | 8 in `v1.0` (**D**, MM min); 100 in `v1.1-zh` | Two incompatible modes (`05_cjk_and_sizes.json`): `ZHG2P(version=None)` (`v1.0`, IPA vocab 114) uses `cn2an` + `jieba.lcut` + `pypinyin` + `misaki/transcription.py` (`pinyin_to_ipa`); `ZHG2P(version='1.1')` (`v1.1-zh`, Zhuyin vocab 171) uses `cn2an` + `ZHFrontend` (`jieba.posseg` + `pypinyin` + `pypinyin_dict.large_pinyin` + `ToneSandhi`). Note `ZHG2P(version='1.1')` prints `'Warning: en_callable is None, so English may be removed'` directly to **stdout**! | **No** (interleaved English requires passing `en_callable`, else emits `'❓'`; `kokoro-onnx` still loads espeak-ng on import). |

### 3.1 `misaki[ja]` and `misaki[zh]` extras: licenses, sizes, and Python 3.12 wheels

Measured in `venv-ja`, `venv-zh`, and PyPI JSON API (`01_packages_and_models.json`, `05_cjk_and_sizes.json`):

| Extra | Package | Pinned ver | Declared license & data notes | Installed / dict size | Py 3.12 `win_amd64` wheel? | Py 3.12 `manylinux x86_64` wheel? |
|---|---|---|---|---|---|---|
| `ja` | `fugashi` | `1.5.2` | `MIT AND BSD-3-Clause` (MeCab code) | 2.10 MiB | Yes (`cp312`) | Yes (`cp312`) |
| `ja` | `jaconv` | `0.5.0` | `MIT` | 0.06 MiB | Yes (`py3-none-any`) | Yes (`py3-none-any`) |
| `ja` | `mojimoji` | `0.0.13` | `Apache-2.0` | 0.67 MiB | Yes (`cp312`) | Yes (`cp312`) |
| `ja` | `unidic` | `1.1.0` | `MIT` wrapper + `LICENSE.unidic` (`BSD-3-Clause`; upstream NINJAL UniDic 3.1.0 is tri-licensed `GPL-2.0 / LGPL-2.1 / BSD-3-Clause`) | 0.01 MiB pkg + **525,943,040 B (501.6 MiB)** zip / **~770 MB unpacked (documented, not measured)** | **No (sdist-only)** | **No (sdist-only)** |
| `ja` | *(alt)* `unidic-lite` | `1.0.8` | `MIT` wrapper + `BSD-3-Clause` UniDic 2.1.2 | **248.41 MiB** unpacked | **No (sdist-only)** | **No (sdist-only)** |
| `ja` | `pyopenjtalk` | `0.4.1` | `MIT` wrapper + bundled `hts_engine`/`open_jtalk`/`mecab`/`naist-jdic` (`BSD-3-Clause`) | 1.33 MiB sdist + **23,646,843 B (22.55 MiB)** runtime dict tar.gz (**~100 MB unpacked, documented, not measured**) | **No (sdist-only; needs CMake+MSVC)** | **No (sdist-only; needs CMake+C++)** |
| `zh` | `jieba` | `0.42.1` | `MIT` | **36.50 MiB** (incl. dicts & HMM/CRF models) | **No (sdist-only)** | **No (sdist-only)** |
| `zh` | `pypinyin` | `0.55.0` | `MIT` | 3.34 MiB | Yes (`py2.py3-none-any`) | Yes (`py2.py3-none-any`) |
| `zh` | `pypinyin-dict` | `0.9.0` | `MIT` wrapper, **but** bundles data from `mozillazg/phrase-pinyin-data` (`cc_cedict` **CC-BY-SA**, `zdic`) and `pinyin-data` (Unihan + `zdic` + `cc_cedict`) | **42.85 MiB** | Yes (`py2.py3-none-any`) | Yes (`py2.py3-none-any`) |
| `zh` | `cn2an` (+ `proces`) | `0.5.24` (`0.1.7`) | `MIT` (`proces`: `MIT`) | 0.38 MiB + 0.42 MiB | Yes (`py3-none-any`) | Yes (`py3-none-any`) |
| `zh` | `ordered-set` | `4.1.0` | `MIT` | 0.02 MiB | Yes (`py3-none-any`) | Yes (`py3-none-any`) |

Total `misaki[zh]` dependencies installed: **86.48 MiB** (`90,685,398 B`), plus `misaki` itself (**14.35 MiB**) = **100.84 MiB**. Documented total `misaki[ja]` on disk with full `unidic` + `pyopenjtalk` dict: **~900 MB (documented, not measured)** — or **~350 MB** with `unidic-lite` — still blocking `--only-binary :all:` locks due to **2 required sdist-only packages** (`unidic` or `unidic-lite`, plus `pyopenjtalk`).

---

## 4. Evaluation (a): English without `espeak-ng` fallback

Measured in `venv-clean` (`misaki==0.9.4`, `en.G2P(trf=False, british=..., fallback=None)`, `spacy` `en_core_web_sm==3.8.0`) over all included chapters after `skald_core.book.load_epub_book` and `skald_core.text.normalize` (`02_english_no_fallback.json`):

| Book | Included chapters / paras | Accent | Alphabetic word tokens | OOD occurrences | Unique surface / lower | OOD rate | Paragraphs with ≥1 OOD |
|---|---|---|---|---:|---:|---:|---:|
| *Dr. Jekyll and Mr. Hyde* (`pg43`) | 13 / 14 ch, 422 paras | `en-us` | 28,717 | **543** | 70 / 69 | **1.891%** | **260 / 422 (61.61%)** |
| *Dr. Jekyll and Mr. Hyde* (`pg43`) | 13 / 14 ch, 422 paras | `en-gb` | 28,717 | **551** | 78 / 77 | **1.919%** | **264 / 422 (62.56%)** |
| *A Christmas Carol* (`pg46`) | 15 / 25 ch, 811 paras | `en-us` | 31,768 | **312** | 86 / 86 | **0.982%** | **172 / 811 (21.21%)** |
| *A Christmas Carol* (`pg46`) | 15 / 25 ch, 811 paras | `en-gb` | 31,768 | **286** | 90 / 90 | **0.900%** | **154 / 811 (18.99%)** |

**What Misaki and Kokoro actually do on OOD words:**
- Misaki does **not** spell OOD words out and does **not** guess them; it emits its `unk` marker **`'❓'`** (`tk.phonemes = None` for standalone tokens, or `'❓s'` for subtokenized possessives like `Jekyll’s`, or `'❓ɡlˈæs'` for `cheval-glass`).
- Kokoro's 114-token vocabulary (`kokoro-v1.0.onnx`) does **not** contain `'❓'` (`'❓' in vocab == False`), so tokenization silently drops `'❓'`.
- **End-to-end drop proof** on `"Mr. Utterson met Mr. Scrooge and Fezziwig at Lanyon's house."` (voice `af_heart`):
  - `fallback=None` → `"mˈɪstəɹ ❓ mˈɛt mˈɪstəɹ skɹˈuʤ ænd ❓ æt ❓s hˈWs."` → **44 tokens** → **2.875 s** audio (`Utterson` and `Fezziwig` disappear; `Lanyon's` becomes bare `s`).
  - `EspeakFallback` → `"mˈɪstəɹ ˈʌTəɹsən mˈɛt mˈɪstəɹ skɹˈuʤ ænd fˈɛzɪwˌɪɡ æt lˈæniənz hˈWs."` → **68 tokens** → **4.450 s** audio.

### 4.1 25 OOD examples from `pg43` and `pg46` (with fallback comparisons)

Captured from `02_english_no_fallback.json` and `04_permissive_fallbacks.json` (`en-us` combined counts across both books):

| # | Word (count) | Misaki `fallback=None` | `espeak-ng 1.52.0` (`E2M`) | `cmu_misaki_us` | `PeterReid` BART ONNX | `ttstokenizer` IPA |
|---|---|---|---|---|---|---|
| 1 | `Gutenberg` (137) | `❓` | `ɡjˈutənbˌɜɹɡ` | `ɡˈutənbəɹɡ` | `ɡˈɛtnbˌɜɹɡ` | `ɡˈuːtənbɚɡ` |
| 2 | `Utterson` (127) | `❓` | `ˈʌTəɹsən` | *(miss)* | `ˈʌTəɹsᵊn` | `ˈʌtɚsən` |
| 3 | `Hyde` (99) | `❓` | `hˈId` | `hˈId` | `hˈId` | `hˈaɪd` |
| 4 | `Jekyll` (84) | `❓` | `ʤˈɛkɪl` | `ʤˈɛkᵊl` | `ʤˈɛkɪl` | `dʒˈɛkəl` |
| 5 | `Cratchit` (34) | `❓` | `kɹˈæʧɪt` | *(miss)* | `kɹˈæʧɪt` | `kɹˈætʃət` |
| 6 | `Gutenberg™` (30) | `❓ tˌiˈɛm` | `ɡjˈutənbˌɜɹɡ tɹˈAd mˈɑɹk` | *(miss)* | `ɡˈɛtnbˌɜɹɡ` | `ɡjˈuːtnˌɑɹtɚ` |
| 7 | `Lanyon` (25) | `❓` | `lˈæniən` | `lˈænjən` | `lˈænjən` | `lˈænjən` |
| 8 | `Marley` (20) | `❓` | `mˈɑɹli` | `mˈɑɹli` | `mˈɑɹli` | `mˈɑːɹli` |
| 9 | `Enfield` (18) | `❓` | `ˈɛnfild` | `ˈɛnfild` | `ˈɛnfild` | `ˈɛnfild` |
| 10 | `Fezziwig` (18) | `❓` | `fˈɛzɪwˌɪɡ` | *(miss)* | `fˈɛziwˌɪɡ` | `fˈɛzɪbwiz` |
| 11 | `Marley’s` (17) | `❓s` | `mˈɑɹliz` | *(miss)* | `mˈɑɹlAz` | `mˈɑːɹliz` |
| 12 | `Cratchits` (14) | `❓` | `kɹˈæʧɪts` | *(miss)* | `kɹˈæʧɪts` | `kɹˈætʃɪzt` |
| 13 | `Jekyll’s` (14) | `❓s` | `ʤˈɛkɪlz` | *(miss)* | `ʤˈɛkɪlz` | `dʒˈɛkəlz` |
| 14 | `Martha` (10) | `❓` | `mˈɑɹθə` | `mˈɑɹθə` | `mˈɑɹθə` | `mˈɑːɹθə` |
| 15 | `www.gutenberg.org` (10) | `❓❓ˈɔɹɡ` | `dˌʌbᵊljˌu...ɡjˈutənbˌɜɹɡ.ˈɔɹɡ` | *(miss)* | `wˈWɡɪtnbˌɜɹɡəɹɡˌɑɹɡ` | `wˈuːɡtˌaʊntɚɡɚ` |
| 16 | `ay` (7) | `❓` | `ˈI` | `ˈA` | `ˈA` | `ˈeɪ` |
| 17 | `Ebenezer` (7) | `❓` | `ˈɛbənˌɛzəɹ` | `ˌɛbənˈizəɹ` | `əbənˈizəɹ` | `ˌɛbɪnˈiːzɚ` |
| 18 | `Cratchit’s` (5) | `❓s` | `kɹˈæʧɪts` | *(miss)* | `kɹˈæʧɪts` | `kɹˈætʃɪts` |
| 19 | `Dilber` (5) | `❓` | `dˈɪlbəɹ` | *(miss)* | `dˈɪlbəɹ` | `dˈɪlbɚ` |
| 20 | `an’t` (4) | `❓` | `ˈænt` | *(miss)* | `ˈænt` | `ˈænt` |
| 21 | `Bradshaw` (4) | `❓` | `bɹˈædʃɔ` | `bɹˈædʃˌɔ` | `bɹˈædʃˌɔ` | `bɹˈædʃˌɔ` |
| 22 | `copied` (4) | `❓` | `kˈɑpɪd` | `kˈɑpid` | `kˈOpid` | `kˈɑːpid` |
| 23 | `Fezziwig’s` (4) | `❓s` | `fˈɛzɪwˌɪɡz` | *(miss)* | `fˈɛziwˌɪɡz` | `fˈɛzɪbwiz` |
| 24 | `Lanyon’s` (4) | `❓s` | `lˈæniənz` | *(miss)* | `lˈænjənz` | `lˈeɪnjənz` |
| 25 | `specified` (4) | `❓` | `spˈɛsᵻfˌId` | `spˈɛsəfˌId` | `spˈɛsəfˌId` | `spˈɛsəfˌaɪd` |

*(Additional OOD examples captured in `02_english_no_fallback.json`: `denied` (`en-us`), `nodded` and `begged` (`en-gb`), plus `Carew`, `Stevenson`, `disinterred`, `cheval-glass`, `Thank’ee`, `Crusoe`, `Belinda`, `undergone`, `Hilli-ho`, `Camden`, `Messrs.`)*

**Verdict for (a):** **Not acceptable for an audiobook.** Dropping protagonists' names (`Utterson`, `Hyde`, `Jekyll`, `Cratchit`, `Fezziwig`) and occasional ordinary words across 21–62% of paragraphs makes sentences unintelligible.

---

## 5. Evaluation (b): `espeak-ng` as a separate executable via subprocess

### 5.1 Official sources, sizes, and mirroring (`deps-v*`)

- **Windows:**
  - Official `https://github.com/espeak-ng/espeak-ng/releases/download/1.52.0/espeak-ng.msi` is **12,765,862 B (12.17 MiB)**, SHA-256 `7f673c709ea5dd579d3b5ebb98688cc575328a6ab7438d2bc405b88cedaeafb9`. It is **x64-only** and a **per-machine installer**; there is **no official portable zip**.
  - `msiextract` on Linux reproducibly extracts `espeak-ng.exe` (~27 KB), `libespeak-ng.dll` (~477 KB, reports `1.52.0`), and `espeak-ng-data/` (**441 files, 23,990,951 B / 22.9 MiB**), totaling **24,495,271 B (23.36 MiB)** extracted.
  - Note: the MSI's `ProductVersion` property says `"1.51.0"` while the extracted binaries report `1.52.0` — pin strictly by **SHA-256**, not by `ProductVersion`.
  - DLL dependencies: `espeak-ng.exe` imports `libespeak-ng.dll`, `VCRUNTIME140.dll`, and the UCRT `api-ms-win-crt-*`; `libespeak-ng.dll` also imports `MSVCP140`, `VCRUNTIME140_1`, and `mbrola.dll`. A portable bundle therefore needs the VC++ runtime DLLs (app-local or provided by the frozen core). Whether `mbrola.dll` is a hard import is to be confirmed in T04.1.
  - **Windows spawn latency: not measured.** Never carry Linux numbers into Windows estimates.
- **Linux:** `espeak-ng` publishes **no official Linux binary** on GitHub Releases (only `.msi`, `.apk`, and source tarballs). Building `1.52.0` from `https://github.com/espeak-ng/espeak-ng/archive/refs/tags/1.52.0.tar.gz` (**17,739,803 B / 16.92 MiB**, SHA-256 `bb4338102ff3b49a81423da8a1a158b420124b055b60fa76cfb4b18677130a23`) with CMake (`-DBUILD_SHARED_LIBS=OFF -DUSE_ASYNC=OFF -DUSE_MBROLA=OFF -DUSE_LIBSONIC=OFF -DUSE_LIBPCAUDIO=OFF -DUSE_KLATT=OFF -DUSE_SPEECHPLAYER=OFF -DENABLE_TESTS=OFF`) produced (`03_espeak_subprocess.json`):
  - Stripped executable `espeak-ng`: **522,728 B (510.5 KiB)**
  - `ldd` dynamic dependencies: `linux-vdso.so.1`, `libm.so.6`, `libc.so.6`, `/lib64/ld-linux-x86-64.so.2` (no `libespeak-ng.so`, no audio libraries)
  - `espeak-ng-data/`: **18,373,365 B (17.52 MiB)** across **364 files** (matching `03_espeak_subprocess.json` `data_file_count`)
  - Total unpacked: **18,896,093 B (18.02 MiB)**; packed as `espeak-ng-1.52.0-linux64.tar.xz`: **7,088,980 B (6.76 MiB)** (SHA-256 `8a7c6d90fa81d7a12c199995c15d967819071606ff4894b9e49bcbf53f525885`; deterministic rebuilds may differ at tar mtime unless fixed).
  - **Relocatability verified:** copying `espeak-ng` + `espeak-ng-data/` to an arbitrary folder works via `--path=<parent_dir>` or `ESPEAK_DATA_PATH=<parent_dir>`.
- **Mirroring to `deps-v*` (D12):** Yes — identical pattern to `ffmpeg` in `deps-v1` (`docs/spikes/deps-mirror.md`). We mirror the SHA-256-pinned `win64` `.zip` (extracted from `espeak-ng.msi` via `msiextract` + VC++ runtime if app-local) and `linux64` `.tar.xz` **plus our own uploaded copy of the `espeak-ng-1.52.0.tar.gz` source tarball** (because GitHub-generated tag tarballs are not byte-stable) on `deps-v*`, add `espeak-ng` to `scripts/deps.lock.json`, and bundle it under `vendor/espeak-ng/` into the installer (`extraResources`). The Windows `.zip` is our own repack of the extracted MSI, not an upstream asset.

### 5.2 License and GPL-3.0 shipping obligations

- **License:** `GPL-3.0-or-later` (`COPYING`), with component files under `COPYING.APACHE` (`Apache-2.0` for `ucd-tools`), `COPYING.BSD2` (`BSD-2-Clause`), and `COPYING.UCD` (Unicode Data Files license). Key line in `COPYING`: *"GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007"* (`https://github.com/espeak-ng/espeak-ng/blob/1.52.0/COPYING`).
- **What Skald must ship if distributing the binary (GPL-3.0 §6):**
  1. Keep `espeak-ng` strictly as a **separate executable** invoked over `subprocess` (never link `libespeak-ng.so`/`.dll` or load it in-process, D10).
  2. Ship `COPYING` (GPL-3.0 text), `COPYING.APACHE`, `COPYING.BSD2`, and `COPYING.UCD` in `THIRD_PARTY_NOTICES.md` and the installer's notices directory (T09.4).
  3. Satisfy GPL-3.0 **Corresponding Source** (§6(d) is vastly simpler than §6(b) 3-year written offers for GitHub Releases): host our own uploaded copy of `espeak-ng-1.52.0.tar.gz` (plus any build script used) at the **same GitHub Release / `deps-v*` download place** and state its URL clearly in `THIRD_PARTY_NOTICES.md` and the release notes (same approach already used for LGPL-3.0 `ffmpeg` in `deps-v1`).

### 5.3 Subprocess invocation, edge cases, parity, and latency

- **Exact invocation (no GPL Python libs needed):**
  ```text
  espeak-ng --path=<parent_of_espeak-ng-data> -v <lang> -q --ipa=3 --tie=^ --stdin
  ```
  followed by ~20 lines of pure-Python post-processing (`E2M` / `e2m` replacements from `misaki/espeak.py`).
- **Four CLI pitfalls discovered empirically (`03_espeak_subprocess.json`):**
  1. **Trailing `\n` truncation bug on `--stdin`:** `espeak-ng 1.52.0 --stdin` truncates the final character if stdin lacks a trailing `\n` (`"Hyde"` without `\n` → `'hˈɪd'`; `"Hyde\n"` → `'hˈa^ɪd'`; Hindi `"नमस्ते"` without `\n` → `'nəmˈʌsteˌaː'`; `"नमस्ते\n"` → `'nəmˈʌsteː'`). Always terminate stdin with `\n`.
  2. **`--stdin` buffers to EOF:** Confirmed via `select` (no output after 0.3 s until EOF), so `espeak-ng` cannot act as a persistent interactive stdio daemon; call per-batch / per-chunk / per-OOD-word via `subprocess.run`.
  3. **Bracket injection:** Raw `espeak-ng` interprets `[[h@lO]]` as phoneme overrides (`'həlˈɔ'`) unless escaped (`[[` → `[`, `]]` → `]`).
  4. **Punctuation handling:** Raw `espeak-ng` strips commas/periods and speaks symbols (`!` → `"exclamation"`). Splitting text with a punctuation regex (keeping apostrophes `'`/`’` attached inside words), calling `espeak-ng` on word/clause spans, stripping `(lang)` switch flags, and rejoining punctuation restores `phonemizer`'s `preserve_punctuation=True` behavior.
- **Parity vs `misaki.espeak` (in-process `libespeak-ng`):**
  - **English OOD words (`03_espeak_subprocess.json`):** Without punctuation pre-splitting on glued tokens like `bad?”—to` or `www.gutenberg.org`, overall unique OOD parity was **108/140 (77.14%)** for `en-us` and **118/149 (79.19%)** for `en-gb`. Across pure alphabetic OOD words (stripping apostrophes), parity was **96/98 (97.96%)** for `en-us` and **106/108 (98.15%)** for `en-gb` — the only two diffs were unstressed single-letter/foreign function words (`'de'` and `'à'`), where standalone CLI emits primary stress `'ˈ'` while `phonemizer` strips it (`'də'` vs `'dˈə'`). Pre-splitting punctuation removes the remaining token-glue diffs.
  - **Non-English sentences (`es`, `fr-fr`, `hi`, `it`, `pt-br`):** Using punctuation split-and-rejoin, **9 of 10** test sentences matched `misaki.espeak.EspeakG2P` **character-for-character** (the single diff was our regex preserving Hindi danda `'।'` while `phonemizer` stripped it).
- **Measured Linux latency (`03_espeak_subprocess.json`, after warmup — Linux only):**
  - Per-word subprocess spawn (`N=100`): **9.25 ms mean**, **9.01 ms median**, **10.54 ms p95**.
  - Per-sentence subprocess spawn (`N=50`, 40–220 chars): **15.25 ms mean**, **14.36 ms median**, **20.69 ms p95**.
  - Batched `--stdin` (100 words in 1 spawn): **105.59 ms total = 1.06 ms/word amortized**.
  - **Linux book projections:** Caching unique OOD words per book costs **0.65 s** (`pg43`, 70 unique) and **0.80 s** (`pg46`, 86 unique) — or **5.02 s / 2.89 s** uncached; 500 non-English sentences cost **~7.62 s** total on Linux (negligible vs Kokoro synthesis). **Windows `CreateProcess` spawn latency was not measured** (and is typically slower than Linux `fork+exec`, making per-chunk batching or unique-OOD caching even more valuable on Windows).

---

## 6. Evaluation (c): Permissive fallbacks with clear provenance

Tested in `venv-clean` and `venv-permissive` on all 140 unique `en-us` OOD words from `pg43` + `pg46` (`04_permissive_fallbacks.json`):

1. **CMUdict in Misaki alphabet (`cmu_misaki_us.json` from `inference4j/g2p-en-us`, originally `KittenML/kitten-tts-2-nano`)**
   - **License & provenance:** Upstream CMUdict (`cmusphinx/cmudict`) is **BSD-2-Clause**; KittenML/inference4j repos are **Apache-2.0**.
   - **Size & hash:** `3,418,388 B` (**3.26 MiB**), SHA-256 `ae564e1a76df3501058a5ec99d135d016759c9475042fb6c3811374daee1ef04` (`https://huggingface.co/inference4j/g2p-en-us/resolve/d37c4eab8017666e63bb417350544fa6b4193af4/cmu_misaki_us.json`).
   - **Coverage:** Rescues **39 / 140** unique OOD words (**27.86%** unique, **53.80%** of total OOD occurrences — rescues *Gutenberg*, *Hyde*, *Jekyll*, *Lanyon*, *Marley*, *Enfield*, *Martha*, *Bradshaw*, *copied*, *specified*). Still misses **72.14%** of unique OOD words (*Utterson*, *Cratchit*, *Fezziwig*, *Ebenezer*, *Dilber*, possessives), and covers **`en-us` only** (no `en-gb`).
2. **`PeterReid/graphemes_to_phonemes_en_us` via `inference4j/g2p-en-us` ONNX (1-layer BART)**
   - **License & provenance:** Code & weights on both Hugging Face repos carry **`Apache-2.0`**. Upstream safetensors: `en_us` (`a5631b285d18d59483c32c0c3379cb9fac924f4b`, **3,011,692 B**, SHA-256 `dc4a02e62d4fcb4bb4097ecf00db89b8e1a12a549a52ab6adfbba220b80a55c5`) and `en_gb` (`d8357d5067fa26a5c34134d6bbcf4bbf000c0ac8`, **3,011,692 B**, SHA-256 `4994f474bb6f4584076a4e98189caaec11aa3f773a0d82d5bc263a03dd07e703`). **Provenance caveat (needs human check):** `english_to_phonemes.py` shows the model was trained on `misaki`'s `us_gold.json` + 90% of `us_silver.json` (which `hexgrad/misaki` publishes under `Apache-2.0` without documenting the upstream origin of the silver dictionaries) plus plural word forms extracted from `../wiki.train.raw` (WikiText, CC-BY-SA word list).
   - **Size & hashes:** `encoder_model.onnx` (1,406,255 B, SHA-256 `b3d5dda90c8120ef30f21301e6a4d1bddbdb4a4e91258e0e1e4bc3958f570b6b`) + `decoder_model.onnx` (1,742,794 B, SHA-256 `8f96b0e643b8151546870add013a71872890a60ff42ca485986e8ed7505feef8`) + `config.json` (1,184 B, SHA-256 `0d45e48586e9956ab3358f2b0b65a6216c6bb12e8a903d5c45d16f7d2744c93c`) = **3,150,233 B (3.00 MiB)** (adding `decoder_with_past_model.onnx`, 1,606,698 B, SHA-256 `fd294be9743b3bd25d438e78a623c03fd87d3555bc07964e5b10650f813d105c`, brings total to **4.54 MiB**). Runs in pure `onnxruntime` + `numpy` (zero PyTorch).
   - **Quality & latency on the 140 OOD words:** **100% (140/140)** valid Kokoro vocab characters; **4.72 ms median / 6.25 ms mean / 12.44 ms p95** per word; sequence similarity **0.772** vs `espeak-ng` (32/140 exact string matches, though many non-exact matches like `Utterson` `'ˈʌTəɹsᵊn'` vs `'ˈʌTəɹsən'` or `Lanyon` `'lˈænjən'` vs `'lˈæniən'` are equally good or better). **Quality gaps observed:** mispronounces *Gutenberg* (`ɡˈɛtnbˌɜɹɡ`, missing `u`) and *copied* (`kˈOpid`), and maps curly apostrophes `’` to `<unk>` (`Marley’s` → `'mˈɑɹlAz'`, fixable by normalizing `’` → `'` before lookup). **Major gap:** **`en-gb` has no pre-exported ONNX** (only PyTorch `safetensors`).
3. **`neuml/ttstokenizer==1.1.0`**
   - **License:** `Apache-2.0` (bundles BSD-2-Clause `cmudict.dict` + Apache-2.0 `checkpoint20.npz` pure-numpy seq2seq, removing `g2p_en`'s GPL `distance` dep).
   - **Disqualifiers measured:** (a) **Breaks offline-first (A6)**: `import ttstokenizer` calls `nltk.download()` at module import time when `averaged_perceptron_tagger` / `cmudict` are absent (`nltk.data.find` exited 1 in empty cache); (b) **Size:** **161.34 MB** (`153.86 MiB`) site-packages + **20.63 MB** NLTK data; (c) **Speed:** **54.97 ms mean/word** (~11× slower than BART ONNX); (d) **Phoneme mismatch & quality:** uses standard ARPAbet-to-IPA (`dʒ`, `tʃ`, `aɪ`, `eɪ`, `ː`) instead of Misaki's `ʤ/ʧ/I/A` alphabet, and mangles OOD names (`Fezziwig` → `'fˈɛzɪbwiz'`, `Cratchits` → `'kɹˈætʃɪzt'`).
4. **Other candidates audited (`01_packages_and_models.json` & `04_permissive_fallbacks.json`):**
   - `g2p-en==2.1.0`: **Disqualified (GPL)** — runtime dependency `distance==0.1.3` is GPL.
   - `cmudict==1.1.3` (PyPI): **Disqualified (GPL-3.0-or-later)** — PyPI wrapper package is GPLv3+.
   - `gruut==2.4.0`: **Unsuitable** — sdist-only (`gruut` & `gruut-lang-en`), pulls LGPL `num2words` + heavy deps (`Babel`, `dateparser`, `networkx`), Wiktionary CC-BY-SA data, and non-Misaki IPA.
   - `openphonemizer==0.1.2` / `deep-phonemizer==0.0.19`: **Unsuitable** — require PyTorch (D6 forbids PyTorch in the frozen core); `deep-phonemizer` is sdist-only.
   - `epitran==1.36.0`: **Unsuitable** — lacks English lexical stress marks and diverges from Kokoro/Misaki conventions.

---

## 7. Licensing facts & items needing human reading

| Item | Facts observed | Needs human / owner confirmation |
|---|---|---|
| **`kokoro-onnx` GPL deps** | `kokoro-onnx==0.6.1` hard-depends on GPL `phonemizer` + `espeakng-loader` (published wheel has no license file/metadata and omits `COPYING`) and loads `libespeak-ng` via `ctypes`. | **Orchestrator (D2 vs D10):** approve bypassing `kokoro-onnx` and calling `onnxruntime.InferenceSession` directly (~40 lines) in T04.1. |
| **`espeak-ng 1.52.0` binary** | `GPL-3.0-or-later`. Only allowed under D10 as a **separate executable** with license text + Corresponding Source hosted/offered (§6(d) in `deps-v*` + notices). | **Owner confirmation required** before adopting `(b)` (shipping `espeak-ng` subprocess binary). |
| **`num2words==0.5.14`** | Declared **`LGPL-2.1`** (`COPYING`), a dependency of `misaki[en]` for English number expansion (`num2words`). Not GPL/AGPL; allowed dynamically/bundled in Python if notices + LGPL terms are included, OR verify PyInstaller static/archive bundling implications for LGPL-2.1 (e.g. shipping `.py` inside PYZ vs unbundled or documenting relinking / source link). | **Human check** on LGPL-2.1 compliance inside PyInstaller one-folder freeze (T09.1 / T09.4), or whether a tiny Apache-2.0 number expander should be considered if LGPL-2.1 in PyInstaller is unwanted. |
| **`misaki` silver dicts & `PeterReid` BART** | `hexgrad/misaki` and `PeterReid/graphemes_to_phonemes_en_*` are published under **Apache-2.0**. However, `hexgrad/misaki` does not document the upstream provenance of `us_silver.json`/`gb_silver.json`, and `PeterReid` used `wiki.train.raw` (WikiText, CC-BY-SA) when generating plural augmentations. | **Human reading** if `(c)` is chosen instead of `(b)`. |
| **`pypinyin-dict` (`misaki[zh]`)** | Package metadata says **MIT**, but README explicitly lists `cc_cedict` (**CC-BY-SA**) and `zdic` scraped dictionaries inside `large_pinyin.py`. | **Human reading** if `zh` is ever added later (moot at launch if `zh` is deferred). |
| **`unidic` (`misaki[ja]`)** | `unidic-py` ships **BSD-3-Clause** `LICENSE.unidic` (upstream NINJAL UniDic is GPL-2.0/LGPL-2.1/BSD-3-Clause tri-licensed). | Moot at launch if `ja` is deferred. |

---

## 8. Recommendations

### 8.1 Per-language launch recommendation

Catalog coverage for deferred languages (verified from upstream `Chatterbox` Multilingual V3, `Qwen3-TTS`, and `VoxCPM2` docs):
- **Chatterbox Multilingual V3 (MIT):** `en`, `es`, `fr`, `hi`, `it`, `ja`, `pt`, `zh` (+15 others).
- **Qwen3-TTS (Apache-2.0):** `en`, `es`, `fr`, `it`, `ja`, `pt`, `zh` (+`de`, `ko`, `ru`; **does not cover `hi`**).
- **VoxCPM2 (Apache-2.0):** `en`, `es`, `fr`, `hi`, `it`, `ja`, `pt`, `zh` (+22 others).

**Primary Recommendation (Option B — `espeak-ng 1.52.0` subprocess, pending owner GPL binary confirmation):**
Note on mirroring: the `deps-v*` release must carry **our own uploaded copy of the `espeak-ng-1.52.0.tar.gz` source tarball** alongside the SHA-256-pinned platform archives, because GitHub-generated source tarballs are not byte-stable.

| Language | Recommendation | Reason | T09.1 bundle impact (beyond English base) | What T04.1 must implement |
|---|---|---|---|---|
| `en-us` | **Supported via (b)** *(fallback to (c) if owner rejects GPL binary)* | `(a)` drops 1.0–1.9% of words (`Utterson`, `Hyde`, `Jekyll`, `Cratchit`, `Fezziwig`). `(b)` achieves 96/98 (97.96%) pure-alpha parity with Misaki+espeak-ng in ~0.7 s/book on Linux (**Windows spawn latency not measured**). | Win: **+24,495,271 B (23.36 MiB)** unpacked from `12.17 MiB` x64 `espeak-ng.msi` via `msiextract` (+ VC++ runtime DLLs if not shared with frozen core; `mbrola.dll` import to confirm in T04.1). Linux: **+18.02 MiB** unpacked (`6.76 MiB` `.tar.xz`). Shared across all 7 langs. *(If (c): +3.00 MiB BART ONNX + optional 3.26 MiB CMUdict).* | Direct ORT Kokoro runner + `misaki.en.G2P(trf=False, british=False, fallback=subprocess_fn)` + punctuation-preserving `espeak-ng` subprocess helper (with `\n` termination & `[[` escaping) + unique-word cache. |
| `en-gb` | **Supported via (b)** *(if no GPL: export `PeterReid` `en_gb` to ONNX for (c), else defer)* | Same OOD failure rate as `en-us` (1.92% / 0.90%); `bf_emma` (**B-**) is strong for audiobooks. `(b)` achieves 106/108 (98.15%) pure-alpha parity with the same binary. | **0 B extra** (shared `espeak-ng`). *(If (c): +~3.0 MiB exported `en_gb` ONNX).* | `misaki.en.G2P(trf=False, british=True, fallback=subprocess_fn)`. |
| `es` | **Supported via (b)** *(if no GPL: **not offered for Kokoro at launch** — Chatterbox, Qwen3-TTS, VoxCPM2 cover it)* | Costs 0 extra bytes if `espeak-ng` binary is shipped; 9/10 exact match vs `misaki.espeak.EspeakG2P` with punctuation splitter. T04.2 Whisper WER gate verifies quality. | **0 B extra** (shared `espeak-ng`). | Subprocess `EspeakG2P` equivalent (`-v es` + regex punctuation split/rejoin + `(lang)` strip + `e2m`). |
| `fr` | **Supported via (b)** *(if no GPL: **not offered** — Chatterbox, Qwen3-TTS, VoxCPM2)* | `ff_siwis` is graded **B-** (<11h); 0 extra bytes if `espeak-ng` binary is shipped. T04.2 verifies Whisper WER. | **0 B extra**. | Same subprocess `EspeakG2P` (`-v fr-fr`). |
| `hi` | **Supported via (b)** *(if no GPL: **not offered** — Chatterbox & VoxCPM2 cover it)* | 4 voices (graded **C**); Kokoro is the only CPU model covering Hindi if `espeak-ng` is shipped. T04.2 verifies Whisper WER (drop in catalog if WER fails). | **0 B extra**. | Same subprocess `EspeakG2P` (`-v hi`). |
| `it` | **Supported via (b)** *(if no GPL: **not offered** — Chatterbox, Qwen3-TTS, VoxCPM2)* | 2 voices (graded **C**); 0 extra bytes with `espeak-ng`. T04.2 verifies Whisper WER. | **0 B extra**. | Same subprocess `EspeakG2P` (`-v it`). |
| `pt-br` | **Supported via (b)** *(if no GPL: **not offered** — Chatterbox, Qwen3-TTS, VoxCPM2)* | 3 voices; 0 extra bytes with `espeak-ng`. T04.2 verifies Whisper WER. | **0 B extra**. | Same subprocess `EspeakG2P` (`-v pt-br`). |
| `ja` | **Not offered for Kokoro at launch** (covered by Chatterbox V3, Qwen3-TTS, VoxCPM2) | `misaki[ja]` fails import without sdist-only `pyopenjtalk` (CMake+C++), needs 525.9 MB zip / **~770 MB** `unidic` (**documented, not measured**), and Kokoro voices are only **C-** to **C+**. | Avoids **~770–900 MB unpacked (documented, not measured)** (would blow past 600 MB installer). | Do not install `misaki[ja]`; exclude `jf_*`/`jm_*` voices from catalog/adapter language list. |
| `zh` | **Not offered for Kokoro at launch** (covered by Chatterbox V3, Qwen3-TTS, VoxCPM2) | `v1.0` voices are graded **D**; `v1.1-zh` requires a second **379.3 MB** ONNX+voices bundle; `misaki[zh]` adds **86.5 MiB** (`jieba` sdist-only, stdout prints, CC-BY-SA dict provenance). | Saves **~465 MB** (379.3 MB model/voices + 86.5 MiB deps). | Do not install `misaki[zh]`; exclude `zf_*`/`zm_*` voices (or keep only `v1.0` English/Latin voices). |

*(Note: If the owner confirms **no GPL binaries at all**, Option C cleanly supports **`en-us`** via `cmu_misaki_us.json` + `PeterReid` ONNX BART — zero GPL, 3.0–6.3 MiB — and optionally **`en-gb`** if we export `PeterReid`'s Apache-2.0 `en_gb` weights to ONNX once in dev; all 7 non-English languages become **"not offered for Kokoro at launch"** and remain covered by Chatterbox Multilingual V3, Qwen3-TTS, and VoxCPM2.)*

### 8.2 Bundle-size budget for T09.1 (vs 600 MB installer ceiling, SPEC A6)

| Component | Unpacked / Raw size | Installer compressed est. (Win / Linux) | Notes |
|---|---:|---:|---|
| Existing bundled tools (`deps-v1`: `ffmpeg`, `uv`, `python`) | ~330 MB *est.* | **~197 MiB / ~179 MiB** | Exact `deps-v1` archive bytes: `ffmpeg` 160.8/129.4 MiB, `uv` 14.8/16.1 MiB, `python` 21.3/33.1 MiB. |
| Electron shell + UI + core Python deps (`lxml`, `pydantic`, `numpy`, `soundfile`, `pysbd`, …) | ~180 MB *est.* | **~90–120 MiB** *est.* | `numpy` (53.8 MiB) + `lxml` (11.2 MiB) + `soundfile` + Electron runtime. |
| Kokoro runtime Python (`onnxruntime` 72.2 MiB + `misaki` 14.4 MiB + `spacy` stack & `en_core_web_sm` 105.8 MiB + `num2words` 0.5 MiB) | **192.9 MiB** (excl. `numpy`/core) | **~55–75 MiB** *est.* | Measured exact `venv-clean` breakdown (`05_cjk_and_sizes.json`). |
| Fallback G2P: **(b) `espeak-ng 1.52.0`** *(or (c) BART ONNX)* | Win: **23.36 MiB** (`24,495,271 B`, + VC++ DLLs if not shared) / Linux: **18.02 MiB** (`18,896,093 B`) *(or 3.0–6.3 MiB for (c))* | **~12 MiB *est.* / 6.76 MiB** *(or ~2–4 MiB)* | Win from `12.17 MiB` x64 MSI via `msiextract` (441 data files); Linux static build `.tar.xz` = `6.76 MiB` (364 data files). |
| Kokoro `voices-v1.0.bin` | **26.91 MiB** (28.2 MB) | **~24 MiB** *est.* | 54 voices (already `.npz` zip-compressed). |
| **Kokoro ONNX model choice:** | | | |
| — `kokoro-v1.0.fp16.onnx` *(recommended candidate for T04.1)* | **155.95 MiB** (163.5 MB) | **~145 MiB** *est.* | **Total installer ≈ 500–573 MiB** — fits under **600 MB** ceiling; upstream spectral corr 0.999 vs fp32. |
| — `kokoro-v1.0.int8.onnx` | **108.83 MiB** (114.1 MB) | **~100 MiB** *est.* | Total installer ≈ 455–528 MiB; spectral corr 0.916 vs fp32 (test WER in T04.1/T04.2). |
| — `kokoro-v1.0.onnx` (`fp32`) | **310.43 MiB** (325.5 MB) | **~290 MiB** *est.* | **Total installer ≈ 645–718 MiB — likely exceeds 600 MB ceiling.** |

### 8.3 What T04.1 must implement (concrete checklist)

1. **Obtain Orchestrator/owner sign-off on D2/D10 & `espeak-ng` before coding:**
   - Approve replacing `kokoro-onnx` with a small (~40–60 line) direct `onnxruntime` + `numpy` Kokoro runner (`skald_worker/adapters/kokoro.py`), avoiding `kokoro-onnx`'s hard GPL imports (`espeakng-loader`, `phonemizer`).
   - Confirm owner choice between **(b) shipping `espeak-ng 1.52.0` binary** (supports `en-us`, `en-gb`, `es`, `fr`, `hi`, `it`, `pt-br`; requires mirroring `espeak-ng` archives — extracted Windows MSI + VC++ runtime if not shared, Linux `.tar.xz` — plus **our own uploaded copy of `espeak-ng-1.52.0.tar.gz`** in `deps-v*`, because GitHub-generated source tarballs aren't byte-stable) vs **(c) permissive ONNX BART** (`en-us`, optionally `en-gb`; zero GPL).
2. **Core dependencies (`core/pyproject.toml`):** Add `onnxruntime==1.32.0`, `misaki==0.9.4`, `spacy==3.8.21`, `en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl`, `num2words==0.5.14` (and `espeak-ng` in `scripts/deps.lock.json` + `fetch_deps.py` if `(b)` is approved — **never** add `kokoro-onnx`, `phonemizer`, `phonemizer-fork`, `espeakng-loader`, or `misaki[ja]`/`misaki[zh]`).
3. **G2P integration:**
   - Instantiate `misaki.en.G2P(trf=False, british=..., fallback=...)` for `en-us`/`en-gb` with a thread-safe unique-word LRU cache on the fallback.
   - If `(b)`: locate `espeak-ng` via `SKALD_ESPEAK_NG` / `$SKALD_VENDOR/espeak-ng/<platform>/` (matching `ffmpeg`), verify whether `mbrola.dll` is a hard import on Windows (`msiextract` bundle + VC++ runtime DLLs if not shared with frozen core), invoke with `--path=<parent> -v <lang> -q --ipa=3 --tie=^ --stdin`, `stdout=PIPE` (never inherited), `stdin=PIPE` passing UTF-8 input terminated with `"\n"`, sanitize `[[`/`]]`, split & rejoin punctuation, strip `(lang)` tags, and apply `E2M`/`e2m`.
   - If `(c)`: bundle `cmu_misaki_us.json` + `encoder_model.onnx` + `decoder_model.onnx`, normalize curly apostrophes `’` → `'`, and fall back to ONNX BART.
4. **Inference & adapter metadata:**
   - Load `kokoro_config` JSON from ONNX `custom_metadata_map` and load `voices-v1.0.bin` with `np.load(..., allow_pickle=False)` (filtering out unsupported `ja`/`zh` voices).
   - Compare `kokoro-v1.0.fp16.onnx` vs `int8` vs `fp32` (quality, ORT warnings, and installer size) and test CPU determinism (`set_seed` vs `deterministic_cpu=False`).
   - Surface ORT warnings in worker logs (rule 4) and implement `blend` (`style` vector weighted average) and `speed`.

---

## 9. Not covered

- Windows runtime measurements (`espeak-ng.exe` `CreateProcess` spawn latency, confirming whether `mbrola.dll` is a hard import on Windows, and Windows PyInstaller frozen size).
- Listening / Whisper WER intelligibility evaluation comparing `espeak-ng` vs `PeterReid` BART ONNX on OOD words, and `kokoro-v1.0.fp16.onnx` vs `int8` vs `fp32` (covered by T04.1 / T04.2).
- `pyopenjtalk` C++ sdist compilation or runtime download of the documented `unidic` dictionary (intentionally avoided per size/wheel findings).
