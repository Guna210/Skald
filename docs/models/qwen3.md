# Qwen3-TTS (`qwen3`)

Expressive multilingual text-to-speech from the Qwen team, in five checkpoints: preset speakers, voice cloning and voice design. Runs in its own engine pack (`packs/qwen3`) through the official [`qwen-tts`](https://github.com/QwenLM/Qwen3-TTS) package. **NVIDIA GPU only.**

> **Not yet verified on a GPU.** VRAM, GPU speed and intelligibility are pending the owner's self-test (SPEC C3.6). Nothing below estimates them unless it says "calculated".

## Licenses and third-party components

| Component | Version / revision | License | Commercial use | Source |
|---|---|---|---|---|
| Model weights and bundled speech tokenizer (all 5 checkpoints) | commit SHAs in the table below | **Apache-2.0** | Yes | [Qwen3-TTS collection](https://huggingface.co/collections/Qwen/qwen3-tts), license on each model page |
| `qwen-tts` | `0.1.1` | **Apache-2.0** | Yes | [QwenLM/Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) |
| PyTorch / torchaudio | `2.14.1+cu126` / `2.11.0+cu126` | BSD-style | Yes | [pytorch.org](https://pytorch.org) |
| NVIDIA CUDA libraries | per lockfile | NVIDIA proprietary (NCCL: BSD-style) | Yes, under NVIDIA's terms | Downloaded by the user's machine, never shipped by Skald (SPEC B5) |
| `soxr` (via `librosa`) | `1.1.0` | **LGPL-2.1-or-later** | Yes | Installed by the user's machine from PyPI, never shipped by Skald |

No package in the pack declares a GPL or AGPL license. All weights are `safetensors`; no pickle files are downloaded or loaded.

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
| `en-us`, `en-gb` | English (Qwen has no accent switch) | GPU self-test pending |
| `es`, `fr`, `it`, `pt-br` | Spanish, French, Italian, Portuguese | GPU self-test pending |
| `de`, `ja`, `ko`, `ru`, `zh` | German, Japanese, Korean, Russian, Chinese | **Not yet verified:** no self-test passages exist |

Any other language (Hindi, for example) is refused with "Invalid params".

## Capabilities and parameters

- **Presets (CustomVoice):** `aiden`, `ryan` (native English), `ono_anna` (Japanese), `sohee` (Korean), `serena`, `uncle_fu`, `vivian` (Chinese), `dylan` (Beijing dialect), `eric` (Sichuan dialect). Upstream recommends each speaker's native language for best quality; every speaker can speak every supported language.
- **Style (1.7B CustomVoice only):** `instruct`, free text such as "Speak slowly and warmly"; default empty, at most 500 characters. `qwen-tts` silently ignores it on 0.6B, so the adapter refuses it there.
- **Cloning (Base):** with a transcript, the reference audio and its text are both used; without one, only the speaker embedding (`x_vector_only_mode=True`), which upstream says may reduce cloning quality. References are 24 kHz mono, 5–30 s (Skald's default bounds; upstream advertises 3 s cloning).
- **Design (VoiceDesign):** a plain-language description produces a sample. Freezing it into a reusable voice is T05.2.
- **Sampling:** upstream's `generation_config.json` is used unchanged: `do_sample=true`, `temperature=0.9`, `top_k=50`, `top_p=1.0`, `repetition_penalty=1.05`, the same values for the sub-talker, `max_new_tokens=8192`.
- **Chunk limit (`max_chars`):** 400 for every checkpoint. Upstream publishes no limit. 0.6B CustomVoice spoke 397 characters of an English passage completely (30.7 s of audio, word error rate 0.0 with Whisper `small`; one text, one seed). Longer texts, the other checkpoints and other languages have not been measured at this length; 400 Chinese, Japanese or Korean characters are much longer speech than 400 English ones.
- **Determinism:** a fixed seed gave identical samples twice on CPU (0.6B CustomVoice), but the pack is CUDA-only, so the adapter declares `deterministic_cpu = False`.

## Precision

Upstream's examples and evaluation use **bfloat16**. Skald's `auto` uses bfloat16 where the GPU supports it natively (compute capability 8.0 or newer) and **float32** elsewhere, for example on a T4. It does not use float16, because upstream users report a CUDA crash during sampling with float16 on a Turing GPU, where float32 works ([issue #43](https://github.com/QwenLM/Qwen3-TTS/issues/43)). float32 roughly doubles the memory for the weights: 1.7B is about 8.4 GB (calculated from file sizes, not measured).

Attention is always `sdpa`. Upstream recommends FlashAttention 2 to save memory; Skald doesn't install it (SPEC D8).

## Measured speed and hardware requirements

- **CUDA:** VRAM and speed **pending** the owner's GPU self-test.
- **CPU:** not offered. 0.6B CustomVoice, float32, 4 threads on a cloud Xeon @ 2.60 GHz: real-time factor 6.2–7.0 (more than six times slower than real time), 5.8 GB peak RAM.

## Known issues

1. **Startup messages:** importing `qwen-tts` prints a flash-attn warning, and its `sox` dependency reports "SoX could not be found!". Neither is needed. Both go to the worker log and are not silenced.
2. **Memory growth:** an upstream report of VRAM growing over many generations, including on a T4 ([issue #242](https://github.com/QwenLM/Qwen3-TTS/issues/242)), was closed as "not planned". Not checked in Skald yet; the self-test records peak VRAM.
3. **Runaway generation:** nothing in the adapter shortens upstream's 8,192-token limit (about 11 minutes of audio). Skald's duration check (SPEC C1.4) catches such chunks after they finish.

## Watermarks

Upstream documents **no audio watermark** (`watermark: null`). Skald still records model attribution in project render metadata and exports (SPEC D15).
