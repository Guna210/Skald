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

### E-0269 · 2026-12-28 (Asia/Colombo) · T04.9 · QUESTION + OWNER-ACTION (Stage A bench run)
Context: T04.9 Builder Stage A handoff. Draft PR #37 @4923c03 (4 files: SPEC.md +19, core/tests/test_qwen3_bench.py, selftest/bench_qwen3.py +667, selftest/selftest.ipynb +3); mergeable clean; CI 12/12 success (2 sets) — verified.
 - Upstream: qwen-tts 0.1.1 (our pin) is the newest release and identical to upstream main → nothing to upgrade.
 - CPU numbers (4 cores, fp32, 0.6b-customvoice, 8 en/fr chunks): batch 1 3.20 cps (RTF 4.19); batch 4 3.45 (1.08×); batch 8 3.93 (1.23×). WER all under thresholds (en-us ≤0.025 vs 0.11; fr ≤0.1134 vs 0.17). Same item+seed: identical across batch-1 repeats, NOT identical inside a batch (one RNG stream per call). CPU profile of a 48-char chunk: token loop 92%, code predictor 66% (inside it), decode 8% (T04.5 had decode 44% on a longer chunk). 2 workers on 4 CPU cores: timed out / not meaningful.
 - SPEC edits: T04.9 index line + task body (the E-0268 Stage-B shape), Appendix 3 row, B3 layout line, T05.4 depends on T04.9. Not ticked.
Orchestrator check of the diff before the owner runs an unreviewed branch (the notebook asks for reviewed branches): the notebook change only adds BENCH_QWEN3 (default False) that swaps the command to core/.venv/bin/python selftest/bench_qwen3.py; the bench installs through the existing catalog-verified installer/PackManager, runs nvidia-smi and the pack python with stdin DEVNULL and stdout→stderr, timeouts, no Drive, no tokens, no network beyond the installer, one shutil.copyfile. Safe to run → OK given (Orchestrator authority).
Owner action: Colab T4, notebook from the PR branch (File → Open notebook → GitHub), BRANCH="task/T04.9-qwen3-throughput", BENCH_QWEN3=True, Run all (~1 h estimated); paste the bench section; keep the runtime until confirmed.
Q1/Q2 held until the report (one combined answer to the Builder then). Leaning: Q1 per the E-0268 rule (batching if ≥1.5× with every WER within threshold; else two workers if ≥1.5× and VRAM fits; else neither and document). Q2: accept the Builder's recommendation IF the T4 mixed-language / mixed-voice batches hold their WERs — group by checkpoint + style; language and voice per item.

### E-0270 · 2026-12-29 (Asia/Colombo) · T04.9 · GPU-RUN (Stage A bench) + DECISION + ANSWER
Context: the owner's T4 bench report on 4923c03 (2026-12-29T07:25Z; Tesla T4, driver 580.82.07, 2 logical CPU cores, 12.67 GB RAM; fp32).
 - 0.6b-customvoice: batch 1 343.1 s / RTF 2.16 / 5.51 cps / torch VRAM 4819 MiB (GPU 5857) / GPU use 36%; WER en-us 0.025, es 0.0769, fr 0.0825, it 0.1918 all PASS. Batch 4: 13.56 cps = 2.46×, VRAM 6983 (GPU 9873); WER en-us **0.4000 FAIL** (max 0.11), es/fr/it PASS. Batch 8: 23.57 cps = **4.27×**, VRAM 9930 (GPU 13199), GPU use 51%; en-us **0.4000 FAIL**, others PASS. Batch 16 OOM. 2 workers: 5.96 cps = 1.08×, VRAM 9558 (GPU 11519).
 - 1.7b-base: batch 1 259.3 s / RTF 2.33 / 7.30 cps / VRAM 8924 (GPU 9733); all PASS. Batch 4: 15.90 cps = **2.18×**, VRAM 11440 (GPU 14605 of ~15 GB); all PASS (en-us 0.0125, es 0.1209, fr 0.1031, it 0.1781). Batch 8 OOM. 2 workers OOM.
 - Batch 1 repeated = identical audio (both); in-batch ≠ batch 1 (as expected, one RNG stream per call).
 - Profile (one 48-char chunk): ~21,500 ops and ~6,500 kernel launches per audio frame; GPU idle 61% (0.6B) / 53% (1.7B); token loop 99%/95%, code predictor 71%/68%; decode 1%/4%; cudaLaunchKernel is the top CPU op. Confirms launch/overhead-bound.
 - Item RTF spreads (up to 12.8 / 52.4) are short items waiting for the longest batch-mate: expected.
Decision Q1: **(a) batching.** Two workers rejected: 1.08× for 0.6B (likely starved by the T4 runtime's 2 vCPUs, since launch overhead is CPU work) and OOM for 1.7B; it doubles VRAM and changes B6. Noted as a possible later option for many-core desktops, not scheduled.
Finding: the 0.6b-customvoice en-us failure at batch 4 and 8 (an identical 0.4000 both times; 1.7b-base batches pass en-us; the CPU bench with en+fr batches passed en-us). Likely systematic (a truncated or mis-languaged/mis-speakered item, padding/stop handling in the CustomVoice batch path, or our per-item argument mapping), not noise. → Builder investigates FIRST: reproduce on CPU with the exact T4 batch composition, print the reference vs transcript and the audio duration of the en-us items, read upstream's generate_custom_voice batch path; report the cause and the fix (our call) or the needed grouping restriction (upstream behaviour).
Decision Q2 (provisional until the cause is known): the conservative pre-approved rule (same checkpoint + voice spec + style + language) stays the default. Per-item language/voice mixing is allowed only if the investigation shows the en-us failure is unrelated to mixing (or fixed in our call) AND the next T4 self-test passes with mixed batches. A checkpoint gets max_batch > 1 only if its batched V4 passes every threshold on the T4; otherwise it stays 1.
Also: within a group, fill batches by sorting chunks by text length (output order unchanged), so short items don't wait on long ones → into T05.4's grouping rule. Effective max_batch from per-item VRAM growth (measured ~730 MiB/item 0.6B, ~840 MiB/item 1.7B torch; use the longest-chunk worst case + margin); the T4 1.7B at batch 4 is at the limit (14.6 of ~15 GB) so the formula must leave headroom.
Stage B proceeds now in parallel with the investigation (protocol, base sequential default, WorkerManager, contract suite, SPEC text). Thresholds unchanged. The final T4 self-test of all 5 checkpoints exercises the batched path. Record the choice in Appendix 3.
The owner may delete the Colab runtime (the Builder reproduces on CPU; a short targeted GPU rerun later if CPU can't reproduce).

### E-0271 · 2026-01-02 (Asia/Colombo) · T04.9 · REVIEW-PROMPT + OWNER-ACTION (GPU self-test)
Context: T04.9 Builder (Claude Opus) Stage B handoff. PR #37 @ed03c3c, ready for review (not draft), 6 commits, 16 files (+1655 −135), mergeable clean, CI 12/12 success — verified. Notebook diff checked: CHECK_QWEN3_BATCHING flag (default False) runs `bench_qwen3.py --batching-check` before the normal self-test; nothing else new.
 - Built: worker.synthesize_batch; max_batch in hello/load (absent = 1); base-class sequential default; qwen3 list-input path; WorkerManager.synthesize_batch; the shared contract-suite batch tests; the self-test renders one max-length batch then mixed-language batches when max_batch > 1; failed passages show Whisper's transcript; SPEC B6/B9/C1.3/C3.6/T05.4/T05.5 + 4 Appendix 3 rows; docs/defaults.md; docs/models/qwen3.md per-batch speed/VRAM from Stage A; T04.9 ticked.
 - en-us 0.4000 investigation: NOT reproduced on CPU (exact T4 batches with emulated CUDA RNG → 0.0375 b4 / 0.0250 b8). b4 and b8 share the first 4 rows' random stream, so the two identical scores are one event counted twice. The replay turned the chunk "said he." into 8.32 s of coughing (normal ~1.7 s); alone with other seeds it ran > 4 s in 4/48 tries → a model weakness on very short chunks, not batching. Argument mapping correct; no upstream batch-path bug found; language mixing ruled out (the first 4 rows were all English). The T4 0.40 itself is still unexplained (likely Whisper hallucinating over a long non-speech item) → covered by the batching check (en-us alone / English b4 / mixed b8, 3 seeds, durations + transcripts).
Builder decisions — accepted:
 (1) max_batch = (free VRAM after load − 1,024 MiB) ÷ 1,100 MiB (550 in bf16), capped at 8 (0.6B) / 4 (1.7B); 1,100 is a calculated worst case per max-length chunk (measured 730–840 on shorter chunks); predicted 1.7B b4 worst case ≈ 12.8 of 15.1 GB; the self-test's max-length batch verifies it. bf16 550 unmeasured → verify at T08.2.
 (2) VoiceDesign max_batch 1.
 (3) 0.6b-base at 8 and 1.7b-customvoice at 4 never ran on a T4 → cap to 1 if either fails.
 (4) each item reports the batch RTF; the self-test uses the worker's RTF.
 (5) CHECK_QWEN3_BATCHING replaces BENCH_QWEN3 in the notebook; the full bench is command line only.
Open: Q2 wider rule ("same checkpoint + style, up to max_batch") → decide after the T4 run; SPEC keeps the narrow rule until then.
Carried: T05.4/T05.5 — very short chunks can run away into coughing (4/48 seeds > 4 s for "said he.") and the C1.4 duration check may flag normal short chunks (ratio ~2.7 for "said he.") → a minimum length / join very short chunks with a neighbour, or a short-chunk allowance (adds to E-0206); a runaway chunk stretches its batch and can OOM → SPEC now says re-run a failed batch's chunks singly.
Owner action: Colab T4 self-test from the PR branch, MODELS ["qwen3"], PACKS [], CHECK_QWEN3_BATCHING True.
Review in parallel: a fresh Claude Fable session (Builder was Opus; protocol/concurrency/adapter work). FOCUS: batch failure semantics and temp-file cleanup, call timeout scaling with batch size (the bench hit a 300 s per-call limit), cancel/terminate mid-batch, CUDA init before mem_get_info and the formula, list-input mapping vs upstream, thresholds untouched, bench/check off by default, no stdout pollution, the contract tests meaningful, SPEC text consistent.

### E-0272 · 2027-01-02 (Asia/Colombo) · — · CORRECTION
E-0271's header date "2026-01-02" is wrong; it is 2027-01-02. No other content affected.

### E-0273 · 2027-01-02 (Asia/Colombo) · T04.9 · VERDICT
Context: Reviewer (fresh Fable session) round 1 on PR #37 @ed03c3c: CHANGES REQUESTED (1 Major, 2 Minor, 1 Nit). Checks: core 598, worker 116, contract (fake) 12, ruff/format/mypy clean, catalog valid, notebook outputs cleared, CI 12/12; qwen-tts 0.1.1 list-input code read. GPU report still pending.
Findings and decisions:
 - R1-1 [Major] manager.py:1027 synthesize_batch uses the single-chunk 300 s limit, but a batch of 8 takes ~1.9× one item (4: ~1.8×), so a chunk needing > ~160 s alone times out in a batch → FIX: timeout scales with the batch (single limit × len(items)), fix the comment, a test.
 - R1-2 [Minor] no test pins the worst-case probe (first batch = max_batch items of exactly max_chars) → FIX (small; it is the only proof the memory formula fits).
 - R1-3 [Minor] the Appendix 3 "batching vs two workers" row doesn't say batching was chosen despite the 0.6B en-us 0.40 → FIX: one sentence, pending the batched V4 on the T4.
 - R1-4 [Nit] --batching-check + CHECK_QWEN3_BATCHING are a one-off diagnostic → FIX after the owner's run answers the 0.40: remove the check and the notebook flag (keep the command-line bench).
 - NOTE accepted: don't re-record min_vram_gb from this run (peak includes the max-length batch).
 - NOTE accepted: the code gates max_batch on model type + free memory only → any checkpoint that fails batched V4 on the T4 gets its cap set to 1 in the fix round.
Decision: HOLD the fix round until the owner's T4 self-test report, then ONE combined round (R1-1…R1-4 + any cap changes + the Q2 grouping decision). Reason: the report may change caps and the grouping rule, and a second round trip costs more than waiting. The fixes touch core timing, tests and SPEC only, so a pass on ed03c3c stays valid (no rerun needed) unless the worker/adapter changes. Same Reviewer for round 2.
