# Orchestrator state — snapshot

Last updated: 2027-01-02 (Asia/Colombo) · last entry: E-0273
Current log file: `CONTEXT5.md` (E-0267 onward). Older: `CONTEXT4.md` (E-0191 … E-0266), `CONTEXT3.md` (E-0118 … E-0190), `CONTEXT2.md` (E-0058 … E-0117), `CONTEXT.md` (E-0001 … E-0057). Grep the older files for history.

## Where the project is
- **Done:** Phases 0–3 (T00.1–T03.9). Phase 4: T04.1 Kokoro, T04.2 intelligibility, T04.3 selftest + notebook, T04.4 Chatterbox, T04.5 Qwen3. Phase 5: T05.1 voice library. Phase 6: T06.1 scaffold, T06.2 core process manager.
- `master` at `7879e68` (PR #35 merge). Default branch `master`. Merge method: **normal merge** (E-0021) — never tell the owner to squash.
- Open PRs: #37 (T04.9, ready @ed03c3c, CI green; Reviewer R1 (Fable) = CHANGES REQUESTED (R1-1 Major batch timeout; R1-2/R1-3 Minor; R1-4 Nit) — fix round HELD until the owner's T4 report, then one combined round (E-0273). **In progress (E-0268): T04.9** Qwen3 throughput (task/T04.9-qwen3-throughput; Stage A bench done (E-0270): BATCHING chosen (0.6B b8 4.27×, 1.7B b4 2.18×; 2 workers 1.08×/OOM); Builder now on Stage B + investigating the 0.6b-customvoice en-us WER 0.40 at batch 4/8; grouping rule provisional = checkpoint+voice+style+language until the cause is known) and **T04.6** VoxCPM2 (task/T04.6-voxcpm2-adapter). The second to merge gets a rebase-only prompt.
- **Catalog: 3 active models** — kokoro (bundled, CPU), chatterbox (multilingual-v3 + turbo on GPU, nano on CPU), qwen3 (5 checkpoints, CUDA only). `validate --release` passes.
- CI: ci.yml (core/worker/app on windows-latest + ubuntu-latest; en-us Kokoro intelligibility every commit), cpu-models.yml "CPU Model Intelligibility" (weekly Mon 05:00 UTC + dispatch; Kokoro 7 languages + Chatterbox Nano contract/selftest), catalog.yml, slow.yml, espeak-ng-assets.yml (dispatch + PR on its own paths).
- Releases/tags: `deps-v1` (8 assets, E-0036); `deps-v2` (espeak-ng 1.52.0 ×3, E-0195). The next mirror tag is deps-v3. Milestones: none yet (M1 after T05.8).
- Merged PRs: T00.1 #2 · T00.2 #3 · T00.3 #4 · T00.4 #5 · T01.1 #6 · T01.2 #7 · T02.1 #8 · T01.6 #9 · T01.4 #10 · T03.4 #11 · T01.5 #12 · T01.3 #13 · T02.2 #14 · T03.1 #15 · T03.5 #16 · T03.2 #17 · T02.3 #18 · T02.4 #19 · T02.5 #20 · T02.6 #21 · T03.3 #22 · T02.7 #23 · T03.6 #24 · T02.8 #25 · T03.7 #26 · T03.8 #27 · T03.9 #28 · T04.1 #29 · T06.1 #30 · T05.1 #31 · T04.2 #32 · T06.2 #33 · T04.3 #34 · T04.5 #35 · T04.4 #36.

## Available, not started (prompt only when the owner asks; E-0057)
- **T04.7** non-commercial spike [SPIKE][STRONG MODEL][REVIEW] (the owner reads the licence) · **T05.2** voice design · **T05.3** voice assignments · **T06.3** typed RPC bridge · **T06.4** UI foundation (gated on Liquid Glass, see below).
- Next unlocks: T04.8 ← T04.7; T05.4 ← T05.3; T06.5 ← T06.4; T06.6 ← T06.3; T07.1/T07.2/T07.10 ← T06.3 + T06.4; T08.2 ← T04.4–T04.6 + T04.8.

## Waiting on the owner
1. Pick the next task(s).
2. **UI look DECIDED (owner, E-0165): Apple-style Liquid Glass** — real refraction/lensing, specular edges, chromatic fringing, NOT just blur. Before T06.4: get the owner's phone screenshots and run a small glass spike (SVG feDisplacementMap in backdrop-filter, Chromium-only; it refracts only in-app content; desktop see-through only via Windows acrylic/mica = blur; check perf on the owner's laptop; reduce-transparency fallback, A6).
3. A non-Claude Builder doing a pack task needs download.pytorch.org, download-r2.pytorch.org and huggingface.co reachable in its environment (E-0069, E-0240).

## Pending GPU runs / open questions
- T04.9: the owner's T4 self-test (MODELS ["qwen3"], PACKS [], CHECK_QWEN3_BATCHING True, notebook from the PR branch) → check every checkpoint batched + the batching check; cap a checkpoint's max_batch to 1 if it fails; then decide Q2 (wider grouping rule) (E-0271). `core/requirements.lock` (B3) → owned by T09.1 (E-0193).

## Process (as practised)
- Reviewer: a fresh Claude session per task; Sonnet by default; **Opus** for catalog, packs, licences, defaults, untrusted-input parsers, concurrency/processes; NEVER the Builder's model (Builder Opus → Reviewer Fable/Sonnet). Same Reviewer session for later rounds.
- A PR that conflicts with master gets a rebase-only prompt first. CI red or an obvious gap → an Orchestrator pre-review fix (O-n), which isn't a Reviewer round. Diagnose CI from the job logs (gh api …/actions/jobs/<id>/logs).
- Round 3 CHANGES REQUESTED → rethink. For a third round: give EXACT replacement text, pre-check the diff and smoke-test the Reviewer's exact failing inputs (E-0135, E-0188, E-0209).
- **GPU tasks:** provisional thresholds first; after the owner's Colab run, the Orchestrator approves the values (single-run GPU formula ceil_0.01(max(worst+0.08, worst×1.75)), E-0249; N=5 formula ceil_0.01(max(worst+0.05, worst×1.5)) for CPU); min_vram_gb = ceil_0.5(peak MiB × 1.25 / 1024) from the worst-case GPU (T4 fp32); reference_cps from the report's Chars/s; the review may run in parallel with Colab.
- **Owner preference (E-0247): no closing confirmation questions** ("Have you pasted/merged…?"). Ask only when a real decision is needed.
- Colab: the notebook re-clones BRANCH on every run, so code-only pushes need just Runtime → Run all; re-open only when selftest.ipynb changes. Ask the owner to keep the runtime until the report is confirmed; multi-line cells need `%%bash` (E-0247, E-0250).
- Owner laptop: Windows 10; WezTerm opens cmd.exe, so always say "type `powershell` first" (E-0200). Python 3.14.4 only; core\.venv was bootstrapped with the vendored 3.12.16 (E-0232).
- **Memory upkeep:** check the current CONTEXT file's size at every MERGED entry; roll over at ~50 KB (missed twice: E-0191, E-0267).
- Approved minors are carried to the next task touching the same file (below), not fixed in a new round.

## Standing notes for prompts (by task)
- **All Builder prompts:** push to `task/<ID>-<slug>` even from a `claude/…` branch (E-0004); source scripts/dev-env.* and use core/.venv; no .npmrc (E-0016); every subprocess passes stdout explicitly (E-0052); the single −32602 mechanism is `SkaldError(kind, …, code=INVALID_PARAMS)` with a meaningful kind (E-0086); RPC in rpc/methods.py:register_all; fixture defs TOML (E-0049); test with the Reviewer's EXACT failing inputs (E-0137).
- **Adapter tasks (lessons, E-0244/46/52/57):** indexed device_options cpu/cuda:N (the contract suite checks); initialise CUDA before memory stats and never fail on a measurement; NO runtime downloads (workers get HF_HUB_OFFLINE / TRANSFORMERS_OFFLINE; a sockets-blocked test); invalidate per-voice caches before calling upstream; language rejections use kind unsupported_format; vendored code ships ALL its licence texts; .gitattributes `-text` for byte-verified mirrors; no pickle (D13); upstream reality check first; V4 only where passages exist (en-us, en-gb, es, fr, hi, it, pt-br).
- **Reviewer prompts:** read-only, no pushes or PR comments; verify handoffs against the PR.
- **T04.9:** a Colab profile + batch 1/4/8 timings first; then batching (worker.synthesize_batch, render-plan grouping, the B9 cache key vs batch-dependent per-seed output) or the fallback of 2 workers per GPU (changes B6). Qwen RTF ≈ 2.3 is overhead-bound (the nested 15-token generate per 12.5 Hz frame) (E-0265).
- **T04.6 / the next task touching models/installer.py:** hard-link already-installed files with an identical SHA-256 (same volume) — the Qwen speech_tokenizer/ is duplicated 5× (2.73 GB) (E-0241).
- **Next task touching adapters/chatterbox.py:** language rejections use kind "unsupported_format" (T04.4 R2-1); the model card names GPU runs by commit (R2-2) (E-0257).
- **Chatterbox zh:** pin the spacy_pkuseg ontonotes model in the catalog, pass its local dir, then re-add zh to V3 (E-0252).
- **kokoro.py (when touched next):** the it abbreviation list gains "M" ("V. M. disse") (E-0210); Hindi ड़ → "r." pause token and मि० read as zero (E-0207).
- **T05.2:** tie the design_source consent exemption to the server-side design job (never client params) and require reference_sha256 to match the stored reference.wav; comment on preview_voice's private _installed (E-0217). Add ko/ru preview sentences in voices/samples.py (E-0258).
- **T05.3/T05.5/T07:** synthesis goes through T05.1's consent-checked profile helper (E-0215); map the book language to the model's exact codes (Kokoro en-us/en-gb).
- **T05.4:** split sentences ONCE and cache them, re-pack per checkpoint max_chars (E-0146/48); the T02.6 R2-1 guard tests; record the T02.6 accepted limits (E-0147); carry the quote state across paragraphs (E-0146).
- **T05.5:** the duration-ratio QC needs an allowance for very short chunks (≤15 chars) (E-0206); Qwen very short chunks can run away into coughing ("said he." >4 s in 4/48 seeds) → consider joining very short chunks with a neighbour at T05.4 or a minimum length; a failed batch re-runs its chunks singly (E-0271); RENDER_JOB_METHODS render.resume tracked only if the returned job is running (E-0236); must follow T04.9's call pattern.
- **T05.x:** ChunkStatus.status/attempts provisional (E-0076); a raising notify fails the job (E-0092); render writes <project>/models.lock.json (E-0157); WorkerManager callers: one in-flight call, cancel = terminate, device cuda:<gpu_index> from the fit (E-0144, E-0175).
- **T06.3:** core.ts — skip the crash-reap on win32 and guard the restart with `if (restarting && !this.shuttingDown)` (E-0236); regenerate the schema/TS types (VoiceProfile, Voice*Result, checkpoint-level hardware/languages/capabilities) (E-0214); ipcMain handlers check senderFrame/origin (E-0201); ProjectManifest extra keys round-trip untouched (E-0088). Owner Windows check: after closing the app, no skald_core python.exe remains (E-0238).
- **T06.4+:** BrowserWindow options in one object for Liquid Glass (E-0165); external links only via target="_blank"/window.open through a shared ExternalLink; in-window navigation always blocked (E-0234); a clipboard copy button needs a narrow permission exception.
- **T06.x / T07.1:** book.import writes to the project root captured at submit (E-0159); recent.json = an array of objects with "path" (E-0157).
- **T07.2:** show the GPU blocker as a hint when the cpu tier is used (E-0152). **T07.5/T07.6:** the style UI sends only set params (E-0266). **T07.7:** CJK lexicon rules need whole_word off (E-0130). **T07.10:** the storage move per G11 incl. python/ (E-0070/72); "Free up space" retries skipped cleans (E-0116).
- **T08.1:** watch Qwen3 VRAM growth over many generations (#242) (E-0258).
- **T08.2:** install the qwen3 cu12 pack on Windows once (E-0264); consider tightening the N=1 GPU thresholds with more runs (E-0249).
- **T08.3 listening:** British ‘…’ dialogue, continued-speech paragraphs, straight quotes (E-0144/46); Kokoro fp16 (E-0196); Chatterbox V3 it/hi/pt-br WER vs Kokoro, possibly the Kokoro-made reference clips (E-0249); Qwen clone-mode pacing drift (#362) (E-0265).
- **T09.1:** data files catalog.json + adapters/__init__.py (E-0119); num2words outside the PYZ (G-K5); EXCLUDE the verify dev dependencies (E-0205); espeak-ng exe + data + DLLs (G-K3); no fixtures (E-0060); exclude vendor temp dirs (E-0027); creates core/requirements.lock.
- **T09.2:** package only the runtime npm deps (E-0201); app name "Skald"; CLEANUP.md paths (E-0009, E-0070, E-0119).
- **T09.4:** ffmpeg LGPL (E-0024); libsndfile LGPL (E-0048); NVIDIA terms (G12); espeak-ng GPL + source link, num2words LGPL, the kokoro-onnx MIT and misaki Apache notices (G-K3/5); the Chatterbox mirror MIT + Apache-2.0 parts (E-0252); the VC143 CRT DLLs (E-0194).
- **Packs/mirror:** never mirror pack wheels (G12); every new mirror tag is a Pre-release with every asset verified (E-0036).
- **When touched next:** T02.8 R1-1 cancel test (E-0170); T03.3 R2-1 nvidia-smi once (E-0155); slow.yml .cache/uv (E-0117); make_epubs.py alias (E-0063); fetch_deps.py except classes (E-0031).

## Ideas for after v0.1 (owner-approved, not scheduled)
- **Expressive delivery (E-0262):** detect delivery cues (whispered/sighed/laughed, italics, exclamations) and map them per model (Chatterbox Turbo inline tags, a Qwen per-chunk instruct); an adapter "expressive" capability; per-chunk style in the render plan + cache key; a user toggle/overrides; the Whisper normalizer ignores tags; T08.3 listening.

## Recommended next step
Wait for the T04.9 Stage-A question (bench numbers; the owner runs the bench on a Colab T4) and the T04.6 handoff (then the GPU self-test). The pre-approved Stage-B design is in E-0268. More parallel work available: T05.3, T06.3 (prompts only on request, E-0057).
