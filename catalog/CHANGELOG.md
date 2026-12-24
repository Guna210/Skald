# Catalog changelog

Human-readable history of changes to `catalog/catalog.json`. Newest last.

- 2026-11-14: Initialized empty `catalog/catalog.json` (`schema_version: 1`).
- 2026-12-14: Added bundled `kokoro` (`Kokoro-82M`, checkpoint `v1.0`, revision `model-files-v1.1` from `thewh1teagle/kokoro-onnx`: `kokoro-v1.0.fp16.onnx` + `voices-v1.0.bin`, Apache-2.0, CPU tier, 7 launch languages).
- 2026-12-16: Updated `kokoro` `license.url` to `https://huggingface.co/hexgrad/Kokoro-82M`.
- 2026-12-24: Added `qwen3` (`Qwen3-TTS`, checkpoints `0.6b-customvoice`, `0.6b-base`, `1.7b-customvoice`, `1.7b-voicedesign`, `1.7b-base`, revision `r1` each, Apache-2.0, CUDA tier, 11 languages). VRAM and speed are null until measured by the GPU self-test.
