# Orchestrator log — CONTEXT5.md

File 5. First entry: E-0267. Previous file: `CONTEXT4.md` (E-0191 … E-0266; closed at ~129 KB). Older: `CONTEXT3.md` (E-0118 … E-0190), `CONTEXT2.md` (E-0058 … E-0117), `CONTEXT.md` (E-0001 … E-0057).
Append-only. Mistakes are corrected by a new `CORRECTION` entry, never by editing.
Times are Asia/Colombo.

---

### E-0267 · 2026-12-27 (Asia/Colombo) · T04.5 · MERGED + NOTE + CORRECTION
Context: Owner: "Merged #35. check if context is up to date for compaction."
 - master is now 7879e68 = "Merge pull request #35 from Guna210/task/T04.5-qwen3-adapter" (normal merge); no open PRs.
 - T04.5 DONE. The catalog has 3 active models (kokoro, chatterbox, qwen3); validate --release passes.
CORRECTION: CONTEXT4.md again passed the ~50 KB rollover threshold long ago (it reached about 129 KB / 1,065 lines / 76 entries); rollover should have happened around E-0215. This is the same miss as E-0191. Nothing was lost.
Decision:
 - Started CONTEXT5.md (this file).
 - Rewrote STATE.md as a clean snapshot (dropped the notes whose carries have landed: the T04.1/T04.2/T04.4 prerequisite blocks and the T06.1/T06.2 notes; kept every forward-looking carry, grouped by task).
 - Added a process rule: check the current CONTEXT file's size at every MERGED entry, and roll over at ~50 KB.
Available: T04.6, T04.7, T04.9 (new, E-0265; to be added to SPEC Part D by the next SPEC-touching PR), T05.2, T05.3, T06.3, T06.4 (gated on the owner's Liquid Glass screenshots).

### E-0268 · 2026-12-27 (Asia/Colombo) · T04.9 + T04.6 · TASK-ASSIGNED
Context: Owner: "gimme the prompts for T04.9 and T04.6". master 7879e68; no open PRs (verified). Both run in parallel; Builders = Claude in the cloud (T04.9 strong model recommended: Opus; T04.6 any strong model). Reviewer later must not be the Builder's model.
T04.9 "Qwen3 throughput: GPU profile + batched synthesis" [GPU] (branch task/T04.9-qwen3-throughput). The PR adds T04.9 to SPEC Part D (list + task body; depends T04.5; before T05.4/T05.5). Two stages with a STOP in between:
 - Stage A (measure; no protocol change yet): an opt-in bench (default off) runnable from the self-test notebook on a T4: torch.profiler GPU summary for one chunk; batch 1/4/8 (16 if it fits) wall time, RTF, aggregate chars/s, peak VRAM for 0.6b-customvoice and 1.7b-base; mixed-length batches; V4 WER on batched outputs vs batch-1 (quality must not drop); batch-1 vs in-batch output equality for the same seed; two concurrent worker processes on one GPU (option 2) aggregate throughput + VRAM. Also an upstream reality check: any qwen-tts release after the pin with speed changes (a bump needs a new GPU run). Then STOP with a QUESTION handoff carrying the numbers; the Orchestrator picks batching vs two workers.
 - Stage B, pre-approved shape if batching wins (≥1.5× aggregate throughput at some batch size on the T4 with no WER regression beyond the thresholds): optional B6 method worker.synthesize_batch {items:[{text, language, voice, params, seed, out_path}]} → {results:[…]} in input order; hello declares max_batch (absent = 1); the worker base class supplies a sequential default, so every adapter supports it; each item atomic (temp + os.replace); a batch error fails the whole call (the caller re-runs items singly); worker.load returns the effective max_batch for the device. B9 cache key unchanged (per-chunk seed); batched audio depends on the batch make-up, so it is "one valid rendering", not bit-reproducible from the key; render.rerender and QC retries run alone (batch 1). WorkerManager gains synthesize_batch; the contract suite tests batch-of-1 == synthesize (fake), order, atomicity, max_batch respected. Grouping chunks into batches is T05.4/T05.5 (write the rule into their task text: same checkpoint + voice spec + style + language, up to max_batch). The thresholds are NOT changed; the self-test exercises the batched path for qwen3. No torch.compile / CUDA graphs / vLLM / flash-attn (D2, unreleased upstream).
T04.6 VoxCPM2 adapter [GPU] (branch task/T04.6-voxcpm2-adapter), per SPEC T04.6 plus:
 - the adapter lessons (E-0244/46/52/57); an upstream reality check first (the pinned voxcpm version, its full dependency tree's licences per D10, any download-at-runtime parts such as the denoiser or a text normaliser; all must run offline from catalog files; the denoiser stays off);
 - dtype: bf16 where supported; fp16 vs fp32 on Turing decided from upstream evidence + the T4 run (record it in B6 like Qwen);
 - voices: design/clone only; starter voices reuse the existing Kokoro-derived starter clips (shared, not duplicated) unless upstream makes that awkward (then ask);
 - seed via torch/numpy/random seeding if generate() takes none; max_batch stays 1 (no batching; note upstream batch support for later);
 - CPU RTF measured once in the cloud; a CPU lock only if RTF < 3;
 - the installer hard-link dedupe for identical SHA-256 files on the same volume (E-0241);
 - provisional thresholds first; the GPU numbers come from the owner's Colab run.
Merge-order note: both touch SPEC Appendix 3, catalog/CHANGELOG.md and possibly the contract suite; the second to merge gets a rebase-only prompt. If T04.9 merges first, VoxCPM2 inherits the sequential synthesize_batch default.
