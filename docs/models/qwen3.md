# Qwen3-TTS (`qwen3`)

Expressive multilingual text-to-speech from the Qwen team, in five checkpoints: preset speakers, voice cloning and voice design. Runs in its own engine pack (`packs/qwen3`) through the official [`qwen-tts`](https://github.com/QwenLM/Qwen3-TTS) package. **NVIDIA GPU only.**

> **Verified on a Tesla T4 and an NVIDIA L4** (all five checkpoints, six languages; see [Measured speed](#measured-speed-and-hardware-requirements)). **Every checkpoint is slower than real time:** about 2.3 seconds of work per second of audio when chunks are rendered one at a time, so a 10-hour book takes about 23 hours. Rendering several chunks together is 2 to 4 times as fast (see [Batches](#batches)).

## Licenses and third-party components

| Component | Version / revision | License | Commercial use | Source |
|---|---|---|---|---|
| Model weights and bundled speech tokenizer (all 5 checkpoints) | commit SHAs in the table below | **Apache-2.0** | Yes | [Qwen3-TTS collection](https://huggingface.co/collections/Qwen/qwen3-tts), license on each model page |
| `qwen-tts` | `0.1.1` | **Apache-2.0** | Yes | [QwenLM/Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) |
| PyTorch / torchaudio | `2.14.1+cu126` / `2.11.0+cu126` | BSD-style | Yes | [pytorch.org](https://pytorch.org) |
| NVIDIA CUDA libraries | per lockfile | NVIDIA proprietary (NCCL: BSD-style) | Yes, under NVIDIA's terms | Downloaded by the user's machine, never shipped by Skald (SPEC B5) |
| `soxr` (via `librosa`) | `1.1.0` | **LGPL-2.1-or-later** | Yes | Installed by the user's machine from PyPI, never shipped by Skald |

<details>
<summary>All 108 packages in the lockfiles, by declared license (versions are in <code>packs/qwen3/locks/</code>)</summary>

| License | Packages |
|---|---|
| MIT | `annotated-doc`, `annotated-types`, `anyio`, `brotli`, `charset-normalizer`, `einops`, `fastapi`, `filelock`, `groovy`, `h11`, `hf-gradio`, `markdown-it-py`, `mdurl`, `narwhals`, `onnxruntime`, `platformdirs`, `pydantic`, `pydantic-core`, `pydub`, `pytz`, `pyyaml`, `rich`, `safehttpx`, `setuptools`, `tomlkit`, `triton` (Linux only), `typer`, `typing-inspection`, `urllib3` |
| BSD-3-Clause | `click`, `fsspec`, `httpcore`, `idna`, `joblib`, `lazy-loader`, `markupsafe`, `networkx`, `pandas`, `pooch`, `protobuf`, `psutil`, `pycparser`, `python-dateutil`, `scikit-learn`, `sox`, `starlette`, `threadpoolctl`, `uvicorn` |
| Apache-2.0 | `accelerate`, `cuda-bindings` (Linux only), `cuda-pathfinder` (Linux only), `flatbuffers`, `gradio`, `gradio-client`, `hf-xet` (Linux only), `huggingface-hub`, `msgpack`, `opentelemetry-api`, `python-multipart`, `qwen-tts`, `requests`, `safetensors`, `tokenizers`, `transformers`, `tzdata` |
| NVIDIA proprietary | `nvidia-cublas-cu12` (Linux only), `nvidia-cuda-cupti-cu12` (Linux only), `nvidia-cuda-nvrtc-cu12` (Linux only), `nvidia-cuda-runtime-cu12` (Linux only), `nvidia-cudnn-cu12` (Linux only), `nvidia-cufft-cu12` (Linux only), `nvidia-cufile-cu12` (Linux only), `nvidia-curand-cu12` (Linux only), `nvidia-cusolver-cu12` (Linux only), `nvidia-cusparse-cu12` (Linux only), `nvidia-cusparselt-cu12` (Linux only), `nvidia-nvjitlink-cu12` (Linux only), `nvidia-nvtx-cu12` (Linux only) |
| BSD (as declared) | `cloudpickle`, `colorama` (Windows only), `httpx`, `jinja2`, `mpmath`, `numba`, `scipy`, `semantic-version`, `soundfile`, `sympy`, `torchaudio` |
| BSD-2-Clause | `decorator`, `pygments` |
| ISC | `librosa`, `shellingham` |
| MPL-2.0 | `certifi` |
| MIT-0 | `cffi` |
| none declared (metadata-only package) | `cuda-toolkit` (Linux only) |
| BSD-2-Clause AND Apache-2.0 WITH LLVM-exception | `llvmlite` |
| BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | `numpy` |
| BSD-style (license file in the wheel) | `nvidia-nccl-cu12` (Linux only) |
| NVIDIA EULA (license file in the wheel) | `nvidia-nvshmem-cu12` (Linux only) |
| MPL-2.0 AND (Apache-2.0 OR MIT) | `orjson` |
| Apache-2.0 OR BSD-2-Clause | `packaging` |
| MIT-CMU | `pillow` |
| Apache-2.0 AND CNRI-Python | `regex` |
| LGPL-2.1-or-later | `soxr` |
| Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND MIT | `torch` |
| MPL-2.0 AND MIT | `tqdm` |
| PSF-2.0 | `typing-extensions` |

The Windows `torch` wheel contains NVIDIA's CUDA libraries instead of depending on the `nvidia-*` packages.

</details>

No package in the pack declares a GPL or AGPL license, and Skald vendors no Qwen3-TTS code. All weights are `safetensors`; no pickle files are downloaded or loaded.

## Checkpoints

| Checkpoint | Upstream repo | Commit | Capabilities | Download |
|---|---|---|---|---:|
| `0.6b-customvoice` | [Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice) | `85e237c12c02` | `presets` | 2.50 GB |
| `0.6b-base` | [Qwen/Qwen3-TTS-12Hz-0.6B-Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base) | `5d83992436ea` | `clone` | 2.52 GB |
| `1.7b-customvoice` | [Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) | `0c0e3051f131` | `presets`, `style` | 4.52 GB |
| `1.7b-voicedesign` | [Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign) | `5ecdb67327fd` | `design` | 4.52 GB |
| `1.7b-base` | [Qwen/Qwen3-TTS-12Hz-1.7B-Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base) | `fd4b25438912` | `clone` | 4.54 GB |

Every upstream repo carries its own byte-identical copy of the 0.68 GB speech tokenizer, and each checkpoint is pinned exactly as upstream ships it. All five together download 18.6 GB, of which 2.73 GB is repeated tokenizer files.

## Languages

| Skald code | Qwen language | Verification |
|---|---|---|
| `en-us`, `en-gb` | English (Qwen has no accent switch) | GPU self-test |
| `es`, `fr`, `it`, `pt-br` | Spanish, French, Italian, Portuguese | GPU self-test |
| `de`, `ja`, `ko`, `ru`, `zh` | German, Japanese, Korean, Russian, Chinese | **Not yet verified:** no self-test passages exist |

Any other language (Hindi, for example) is refused with "Invalid params".

**Self-test voices:** CustomVoice uses `ryan`; Base clones a Kokoro-rendered clip in the passage's language, with its transcript (`worker/skald_worker/assets/chatterbox/`, listed in its `PROVENANCE.json`); VoiceDesign speaks the passage from one fixed description.

## Capabilities and parameters

- **Presets (CustomVoice):** `aiden`, `ryan` (native English), `ono_anna` (Japanese), `sohee` (Korean), `serena`, `uncle_fu`, `vivian` (Chinese), `dylan` (Beijing dialect), `eric` (Sichuan dialect). Upstream recommends each speaker's native language for best quality; every speaker can speak every supported language.
- **Style (1.7B CustomVoice only):** `instruct`, free text such as "Speak slowly and warmly"; default empty, at most 500 characters. `qwen-tts` silently ignores it on 0.6B, so the adapter refuses it there and `voices.create` refuses to save it.
- **Cloning (Base):** with a transcript, the reference audio and its text are both used; without one, only the speaker embedding (`x_vector_only_mode=True`), which upstream says may reduce cloning quality. References are 24 kHz mono, 5–30 s (Skald's default bounds; upstream advertises 3 s cloning).
- **Design (VoiceDesign):** a plain-language description produces a sample. Freezing it into a reusable voice is T05.2.
- **Sampling:** upstream's `generation_config.json` is used unchanged: `do_sample=true`, `temperature=0.9`, `top_k=50`, `top_p=1.0`, `repetition_penalty=1.05`, the same values for the sub-talker, `max_new_tokens=8192`.
- **Chunk limit (`max_chars`):** 400 for every checkpoint. Upstream publishes no limit. 0.6B CustomVoice spoke 397 characters of an English passage completely (30.7 s of audio, word error rate 0.0 with Whisper `small`; one text, one seed). Longer texts, the other checkpoints and other languages have not been measured at this length; 400 Chinese, Japanese or Korean characters are much longer speech than 400 English ones.
- **Determinism:** a fixed seed gave identical samples twice on CPU (0.6B CustomVoice), but the pack is CUDA-only, so the adapter declares `deterministic_cpu = False`.

## Precision

Upstream's examples and evaluation use **bfloat16**. Skald's `auto` uses bfloat16 where the GPU supports it natively (compute capability 8.0 or newer) and **float32** elsewhere, for example on a T4. It does not use float16, because upstream users report a CUDA crash during sampling with float16 on a Turing GPU, where float32 works ([issue #43](https://github.com/QwenLM/Qwen3-TTS/issues/43)). float32 roughly doubles the memory: 1.7B peaked at 8.9 GiB on the T4 (float32) and 4.4 GiB on the L4 (bfloat16).

Attention is always `sdpa`. Upstream recommends FlashAttention 2 to save memory; Skald doesn't install it (SPEC D8).

## Measured speed and hardware requirements

Owner's Google Colab self-test runs on commit `f61e9d8`, `torch 2.14.1+cu126`. Every quality check (QC) passed. Dates are UTC. RTF is seconds of work per second of audio; VRAM is the peak PyTorch reports.

| Run | GPU, dtype | Checkpoint | RTF | Peak VRAM (MiB) |
|---|---|---|---:|---:|
| A, 2026-12-26 | Tesla T4, float32 | `0.6b-customvoice` | 2.27 | 5,109.3 |
| A, 2026-12-26 | Tesla T4, float32 | `0.6b-base` | 2.42 | 5,206.6 |
| B, 2026-12-27 | NVIDIA L4, bfloat16 | `1.7b-customvoice` | 2.27 | 4,491.2 |
| B, 2026-12-27 | NVIDIA L4, bfloat16 | `1.7b-voicedesign` | 2.30 | 4,490.0 |
| B, 2026-12-27 | NVIDIA L4, bfloat16 | `1.7b-base` | 2.27 | 4,543.5 |
| C, 2026-12-27 | Tesla T4, float32 | `1.7b-customvoice` | 2.28 | 8,968.6 |
| C, 2026-12-27 | Tesla T4, float32 | `1.7b-voicedesign` | 2.28 | 8,967.2 |
| C, 2026-12-27 | Tesla T4, float32 | `1.7b-base` | 2.35 | 9,077.4 |

Word error rate (WER) in the same runs:

| Run | Checkpoint | en-us | en-gb | es | fr | it | pt-br |
|---|---|---:|---:|---:|---:|---:|---:|
| A | `0.6b-customvoice` | 0.0250 | 0.0250 | 0.0769 | 0.0825 | 0.1918 | 0.1647 |
| A | `0.6b-base` | 0.0125 | 0.0250 | 0.1648 | 0.0825 | 0.2055 | 0.1529 |
| B | `1.7b-customvoice` | 0.0500 | 0.0500 | 0.2198 | 0.0619 | 0.1918 | 0.1294 |
| B | `1.7b-voicedesign` | 0.0125 | 0.0125 | 0.2418 | 0.0825 | 0.1918 | 0.0941 |
| B | `1.7b-base` | 0.0125 | 0.0000 | 0.0879 | 0.1340 | 0.2466 | 0.1059 |
| C | `1.7b-customvoice` | 0.0375 | 0.0375 | 0.1319 | 0.1031 | 0.1644 | 0.1059 |
| C | `1.7b-voicedesign` | 0.0125 | 0.0125 | 0.0769 | 0.0619 | 0.2192 | 0.1059 |
| C | `1.7b-base` | 0.0125 | 0.0000 | 0.0989 | 0.1237 | 0.2192 | 0.1176 |

The limits in `selftest/thresholds.json` come from the worst run of each checkpoint and language: `max(WER + 0.08, WER × 1.75)`, rounded up to 0.01.

Catalog requirements use the T4's float32 figures, the worst case. The L4's bfloat16 VRAM (about 4.5 GB for 1.7B) is informational only.

| Checkpoint | `min_vram_gb` (peak × 1.25, rounded up to 0.5) | `min_ram_gb` (policy figure, not measured) | `rtf_reference` (T4) |
|---|---:|---:|---:|
| `0.6b-customvoice` | 6.5 | 8.0 | 2.27 |
| `0.6b-base` | 6.5 | 8.0 | 2.42 |
| `1.7b-customvoice` | 11.0 | 12.0 | 2.28 |
| `1.7b-voicedesign` | 11.0 | 12.0 | 2.28 |
| `1.7b-base` | 11.5 | 12.0 | 2.35 |

System RAM use was not measured on a GPU. The 1.7B figure is 12.0 because the T4 machine that ran it had 12.67 GB; the 0.6B figure is the one Skald uses for Chatterbox. The model-level entry carries the smallest checkpoint's 6.5 and 8.0.

- **CPU:** not offered. 0.6B CustomVoice, float32, 4 threads on a cloud Xeon @ 2.60 GHz: real-time factor 6.2–7.0 (more than six times slower than real time), 5.8 GB peak RAM.

## Batches

`qwen-tts` can generate several chunks in one call. One at a time, the GPU is idle 53–61 % of the time: each audio frame needs about 6,500 small GPU operations, and starting them takes longer than running them. A batch does more work per operation.

Owner's T4 bench (`selftest/bench_qwen3.py`, commit `4923c03`, float32): 16 chunks of 8 to 245 characters in en-us, es, fr and it.

| Checkpoint | Batch | Characters/s | Speed-up | Peak VRAM, PyTorch (MiB) | Peak VRAM, whole GPU (MiB) |
|---|---:|---:|---:|---:|---:|
| `0.6b-customvoice` | 1 | 5.51 | 1.00× | 4,819 | 5,857 |
| `0.6b-customvoice` | 4 | 13.56 | 2.46× | 6,983 | 9,873 |
| `0.6b-customvoice` | 8 | 23.57 | 4.27× | 9,930 | 13,199 |
| `0.6b-customvoice` | 16 | out of memory | | | |
| `1.7b-base` | 1 | 7.30 | 1.00× | 8,924 | 9,733 |
| `1.7b-base` | 4 | 15.90 | 2.18× | 11,440 | 14,605 |
| `1.7b-base` | 8 | out of memory | | | |

Two worker processes on one T4 gave 1.08× on 0.6B with twice the memory, and ran out of memory on 1.7B.

- **Batch size:** the worker takes what fits in the GPU memory left after loading, up to 8 for 0.6B and 4 for 1.7B. It allows 1,100 MiB per chunk in float32 (550 in bfloat16) and keeps 1,024 MiB free. VoiceDesign always runs one at a time, because it only makes samples.
- **Seeds:** `qwen-tts` has one random stream per call, started from the first chunk's seed. The same chunk can therefore sound different in another batch.
- **Waiting:** a batch runs until its longest chunk is done, so chunks of similar length belong together.
- **If a batch fails:** one runaway chunk (known issue 4) makes every chunk in its batch as long as itself and can run out of memory. The chunks must then be rendered one at a time.

## Known issues

1. **Startup messages:** importing `qwen-tts` prints a flash-attn warning, and its `sox` dependency reports "SoX could not be found!". Neither is needed. Both go to the worker log and are not silenced.
2. **Memory growth:** an upstream report of VRAM growing over many generations, including on a T4 ([issue #242](https://github.com/QwenLM/Qwen3-TTS/issues/242)), was closed as "not planned". Not checked in Skald yet; the self-test records peak VRAM.
3. **Slower than real time:** RTF ≈ 2.3 on both T4 and L4 for every checkpoint — slower than real time (a 10 h book ≈ 23 h). The time goes to starting many small GPU operations, not to the operations themselves; [batches](#batches) spread that cost over several chunks.
4. **Runaway generation:** nothing in the adapter shortens upstream's 8,192-token limit (about 11 minutes of audio). Skald's duration check (SPEC C1.4) catches such chunks after they finish.
5. **Very short chunks:** a chunk of two words can come out as several seconds of coughing. 0.6B CustomVoice did this on a CPU in about 1 of 12 tries of `said he.` (4 of 48 ran over 4 s instead of about 1.7 s), one chunk at a time. Batches don't cause it.

## Offline use

Everything the model reads at run time, including both tokenizers, is pinned in the catalog. The contract suite passes on the real checkpoints with network access blocked and an empty home directory.

## Watermarks

Upstream documents **no audio watermark** (`watermark: null`). Skald still records model attribution in project render metadata and exports (SPEC D15).
