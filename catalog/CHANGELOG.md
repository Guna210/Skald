# Catalog changelog

Human-readable history of changes to `catalog/catalog.json`. Newest last.

- 2026-11-14: Initialized empty `catalog/catalog.json` (`schema_version: 1`).
- 2026-12-14: Added bundled `kokoro` (`Kokoro-82M`, checkpoint `v1.0`, revision `model-files-v1.1` from `thewh1teagle/kokoro-onnx`: `kokoro-v1.0.fp16.onnx` + `voices-v1.0.bin`, Apache-2.0, CPU tier, 7 launch languages).
- 2026-12-16: Updated `kokoro` `license.url` to `https://huggingface.co/hexgrad/Kokoro-82M`.
- 2026-12-24: Added `chatterbox` (MIT, commercial: true, pack `chatterbox`, checkpoints `multilingual-v3` @ `5bb1f6ee58` CUDA-only 22 langs omitting `ja`, `turbo` @ `749d1c1a46` CUDA-only EN, `nano` @ `71ccd1d008` CPU-only EN; zero pickle files; PerTh watermark noted; CUDA `min_vram_gb` null pending GPU self-test).
- 2026-12-26: Recorded Tesla T4 GPU measurements for `chatterbox` (`multilingual-v3`: `min_vram_gb` 5.0, `rtf_reference` 1.13; `turbo`: `min_vram_gb` 4.0, `rtf_reference` 0.57; model-level `cuda.min_vram_gb` 4.0; `cuda.min_ram_gb` 8.0 policy figure) and finalized N=1 GPU thresholds (`provisional: false`, `duration_uncalibrated: true`).
- 2026-12-26: Removed `zh` from `chatterbox` (now 21 languages for `multilingual-v3`) until the `spacy_pkuseg` segmenter model is pinned in the catalog (R1-1).
- 2026-12-26: Added `qwen3` (`Qwen3-TTS`, checkpoints `0.6b-customvoice`, `0.6b-base`, `1.7b-customvoice`, `1.7b-voicedesign`, `1.7b-base`, revision `r1` each, Apache-2.0, CUDA tier, 11 languages). VRAM and speed are null until measured by the GPU self-test.
- 2026-12-27: Recorded GPU measurements for `qwen3` from three self-test runs on `f61e9d8` (Tesla T4 float32, worst case; NVIDIA L4 bfloat16, informational): `min_vram_gb` 6.5 (both 0.6B), 11.0 (`1.7b-customvoice`, `1.7b-voicedesign`), 11.5 (`1.7b-base`); `rtf_reference` 2.27, 2.42, 2.28, 2.28, 2.35; model-level `cuda.min_vram_gb` 6.5; `cuda.min_ram_gb` 8.0 (0.6B) and 12.0 (1.7B) are policy figures. Finalized the 30 thresholds (`provisional: false`).
