# Catalog changelog

Human-readable history of changes to `catalog/catalog.json`. Newest last.

- 2026-11-14: Initialized empty `catalog/catalog.json` (`schema_version: 1`).
- 2026-12-14: Added bundled `kokoro` (`Kokoro-82M`, checkpoint `v1.0`, revision `model-files-v1.1` from `thewh1teagle/kokoro-onnx`: `kokoro-v1.0.fp16.onnx` + `voices-v1.0.bin`, Apache-2.0, CPU tier, 7 launch languages).
- 2026-12-16: Updated `kokoro` `license.url` to `https://huggingface.co/hexgrad/Kokoro-82M`.
- 2026-12-24: Added `chatterbox` (MIT, commercial: true, pack `chatterbox`, checkpoints `multilingual-v3` @ `5bb1f6ee58` CUDA-only 22 langs omitting `ja`, `turbo` @ `749d1c1a46` CUDA-only EN, `nano` @ `71ccd1d008` CPU-only EN; zero pickle files; PerTh watermark noted; CUDA `min_vram_gb` null pending GPU self-test).
