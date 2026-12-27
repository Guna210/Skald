# Orchestrator state — snapshot

Last updated: 2026-12-23 (Asia/Colombo) · last entry: E-0266
Current log file: `CONTEXT4.md` (E-0191 onward). Older: `CONTEXT3.md` (E-0118 … E-0190), `CONTEXT2.md` (E-0058 … E-0117), `CONTEXT.md` (E-0001 … E-0057). Grep the older files for history.

## Where the project is
- **Phases 0–3 complete:** T00.1–T00.4 (E-0046), T01.1–T01.6 (E-0096), T02.1–T02.8 (E-0172), T03.1–T03.9 (E-0191). Phase 4: T04.1 (#29), T04.2 (#32), T04.4 (#36, E-0258) merged. Phase 5: T05.1 merged (#31, E-0218). T04.3 merged (#34, E-0229). Phase 6: T06.1 (#30), T06.2 (#33, E-0239) merged.
- `master` at `7e26baf` (PR #36 merge). Default branch `master`. Merge method: **normal merge** (E-0021) — never tell the owner to squash.
- Open PRs: #35 T04.5 Qwen3 **APPROVED round 2 (E-0266) → owner merging**.
- CI: ci.yml (core/worker/app on windows-latest + ubuntu-latest; en-us Kokoro intelligibility every commit), cpu-models.yml "CPU Model Intelligibility" (weekly Mon 05:00 UTC + dispatch; 7 Kokoro languages), catalog.yml (PRs on catalog/** + weekly), slow.yml (weekly + workflow_dispatch; real CPU smoke-pack install).
- Releases/tags: `deps-v1` (Pre-release, 8 assets, verified E-0036); `deps-v2` (Pre-release, espeak-ng 1.52.0 ×3, verified E-0195). The next mirror tag is deps-v3. Milestones: none yet (M1 after T05.8).
- Merged PRs: T00.1 #2 · T00.2 #3 · T00.3 #4 · T00.4 #5 · T01.1 #6 · T01.2 #7 · T02.1 #8 · T01.6 #9 · T01.4 #10 · T03.4 #11 · T01.5 #12 · T01.3 #13 · T02.2 #14 · T03.1 #15 · T03.5 #16 · T03.2 #17 · T02.3 #18 · T02.4 #19 · T02.5 #20 · T02.6 #21 · T03.3 #22 · T02.7 #23 · T03.6 #24 · T02.8 #25 · T03.7 #26 · T03.8 #27 · T03.9 #28 · T04.1 #29 · T06.1 #30 · T04.2 #32 · T05.1 #31 · T04.3 #34 · T06.2 #33 · T04.4 #36.

## Available, not started (prompt only when the owner asks; E-0057)
- **T04.4** Chatterbox [GPU] (prerequisites below; owner Colab), **T04.5** Qwen3-TTS [GPU] [STRONG MODEL], **T04.6** VoxCPM2 [GPU], **T04.7** non-commercial spike [SPIKE] [STRONG MODEL] [REVIEW] (owner licence reading), **T05.2** voice design, **T05.3** voice assignments, **T06.3** typed RPC bridge, **T06.4** UI foundation (gated on the owner's Liquid Glass screenshots + glass spike).
- Next unlocks: T04.8 ← T04.7; T05.4 ← T05.3; T06.5 ← T06.4; T06.6 ← T06.3; T07.1 ← T06.3 + T06.4; T07.2 ← T06.3 + T06.4; T07.10 ← T06.3 + T06.4; T08.2 ← T04.4–T04.6 + T04.8.

## Waiting on the owner
1. Pick the next task(s).
2. **UI look DECIDED (owner, E-0165): Apple-style Liquid Glass** — real refraction/lensing, specular edges, chromatic fringing, NOT just blur. Before T06.4: get the owner's phone screenshots and run a small glass spike (SVG feDisplacementMap in backdrop-filter, Chromium-only; it refracts only in-app content; desktop see-through only via Windows acrylic/mica = blur; check perf on the owner's laptop; reduce-transparency fallback, A6).
3. deps-v2 DONE (E-0195): Pre-release, 3 espeak-ng assets verified (linux64 3b08ae0f…, win64 6cbaf4eb…, source 20e5576b…). Next mirror tag for anything else: deps-v3.
4. Before any non-Claude agent builds a pack task: add `download-r2.pytorch.org` to that agent's cloud environment (E-0069).

## Pending GPU runs / open questions
None. `core/requirements.lock` (B3) → owned by T09.1 (E-0193).

## Process (as practised)
- Reviewer: a fresh Claude session per task; Sonnet by default; **Opus** for catalog, packs, licences, defaults, untrusted-input parsers, concurrency/processes; never the Builder's model. Same Reviewer session for later rounds.
- A PR that conflicts with master gets a rebase-only prompt first. CI red or an obvious gap → an Orchestrator pre-review fix (O-n), which isn't a Reviewer round.
- Round 3 CHANGES REQUESTED → rethink (CLAUDE.md). For a third round: give EXACT replacement text, and pre-check the diff and smoke-test the Reviewer's exact failing inputs before re-review (E-0135, E-0188).
- **Owner preference (E-0247): no closing confirmation questions** ("Have you pasted/merged…?"). Ask only when a real decision is needed.
- Colab: the notebook re-clones BRANCH on every run, so code-only pushes need just Runtime → Run all; re-open/refresh only when selftest.ipynb itself changes (E-0247).
- Owner laptop steps: Windows 10, WezTerm opens cmd.exe by default → always say "type `powershell` first" (E-0200). The laptop has Python 3.14.4 (no 3.12): bootstrap core\.venv with `python -I scripts\fetch_deps.py` + `$env:Path = "$PWD\vendor\python\win64;$env:Path"` + setup.ps1 (E-0232).
- Approved minors are usually carried to the next task touching the same file (listed below), not fixed in a new round.

## Standing notes for prompts (by task)
- **All Builder prompts:**
  - the owner authorizes pushing to `task/<ID>-<slug>` and opening the PR even from a `claude/…` session branch (E-0004);
  - source `scripts/dev-env.*` first; use the venv Python (`core/.venv`); no `.npmrc` (E-0016);
  - every subprocess passes stdout explicitly (E-0052);
  - the single -32602 mechanism is `SkaldError(kind, …, code=INVALID_PARAMS)` (E-0086);
  - RPC methods go in `rpc/methods.py:register_all`;
  - fixture defs are TOML (E-0049); pysbd needs a scoped SyntaxWarning ignore (E-0048);
  - when a fix cites a Reviewer's failing input, test with that EXACT input (E-0137).
- **Reviewer prompts:** read-only, no pushes or PR comments; verify handoffs against the PR.
- **T04.1 Kokoro (E-0184, E-0190 + carries):**
  - Design, per SPEC G-K1…G-K6:
    - NO kokoro-onnx import; a minimal onnxruntime runner mirroring kokoro-onnx 0.6.1 (MIT, attributed; model-files-v1.1);
    - plain misaki==0.9.4 (never [en]);
    - out-of-dictionary English and es/fr/hi/it/pt-br via an espeak-ng 1.52.0 SUBPROCESS (--ipa=3 --tie=^ --stdin), with the copied E2M table (Apache-2.0, attributed) and ^ stripped;
    - a dependency check rejecting phonemizer, phonemizer-fork, espeakng-loader and kokoro-onnx;
    - languages en-us, en-gb, es, fr, hi, it, pt-br (no ja/zh);
    - fp16 vs fp32 by listening + WER;
    - Skald's own chunker;
    - deterministic_cpu probably False (measure).
  - espeak-ng assets:
    - a workflow_dispatch workflow (contents: read) builds them on ubuntu as ARTIFACTS: the linux64 tar.xz from tag 1.52.0 (commit 4870adfa…); the win64 zip repacked from the SHA-pinned MSI (12,765,862 B, 7f673c70…) via msiextract, with libespeak-ng.dll and the VC++ runtime DLLs next to the exe (confirm the set and mbrola.dll); our own copy of the source tarball;
    - add them to deps.lock.json (the MSI SHA and our source SHA);
    - the owner creates deps-v2;
    - the PR can't merge before deps-v2 exists (CI needs the binary).
  - SPEC fixes from the T03.9 review:
    - R3-1: name spacy==3.8.21 + en_core_web_sm 3.8.0 in A5/T04.1, with a licence check;
    - R3-3: append "(superseded by G-K1/G-K2)" to the T01.1 line;
    - R3-4: drop the duplicate "G2P per the spike";
    - R3-6: G-K3's question → "with the GPL-3.0 text and source mirror".
  - Carry from T03.6 (models/installer.py, E-0163):
    - FIRST: licence-URL exactness tests (url.upper()/url+"/" rejected; install refused when the catalog URL differs only by case or a trailing /);
    - a test that .complete exists inside .part at rename time;
    - tests for DownloadCancelled → JobCancelled and for PermissionError exhaustion → model_download_failed;
    - remove renames <rev> → <rev>.removing before rmtree, and the scan skips it;
    - a pack is in use while any revision on it is active or has a .part;
    - the update no-op ensures the pack via a shared helper.
  - Carry from T03.7 (worker protocol.py, E-0175):
    - Ponytail cleanup (_write_lock; register → a plain dict; the serialization fallback chain; the duplicated synth/design tails; _run_check reusing protect);
    - torch/gpu markers in the contract suite;
    - torch OOM → out_of_memory.
- **T04.2 (E-0197 carries from T04.1 review):** R1-1 card wording + test that a 350-char number-heavy chunk gives ≤510 tokens per ORT call; R1-2 licence.url → https://huggingface.co/hexgrad/Kokoro-82M (catalog + card + CHANGELOG); R1-3 \x00 → space in the espeak escape + test; R1-4 forbidden-package guard skips undecodable METADATA (core + worker); R1-5 test that the core and worker forbidden lists are equal; R1-6 CI cache key hashFiles(catalog/catalog.json); R1-7 label min_ram_gb 4.0 as policy; add "creates core/requirements.lock" to the T09.1 Do text; docs/defaults.md Kokoro lines (max_chars 350, speed 1.0). hi/it/pt-br WER thresholds are the real gate for our punctuation splitting. Also: faster-whisper 1.2.1 + av 19.1.0 decode_audio fails (metadata_errors TypeError) → pass pre-decoded 16 kHz mono float32 or pin a compatible av (E-0196). G-K6 listening of fp16 is folded into T08.3 (E-0196).
- **Callers of WorkerManager (T05.x, voices.preview):**
  - one in-flight call per worker;
  - cancel = terminate the process, and the manager deletes .<stem>.*.tmp.wav;
  - device = cuda:<gpu_index> from the fit (E-0144, E-0175).
- **(done in T04.4)** PREREQUISITE from T04.3 R1-2 — one function locates the skald_worker wheel (dev: build from ./worker into .cache; prod: the bundled resource, T09.x); models/installer.py passes worker_wheel to PackManager for model packs; the selftest CLI uses it; test with a fake pack without check.py. Also T04.3 R2-1 (a cuda-only model on a host without a GPU must FAIL needs_nvidia_gpu: if (hw.gpus or model.hardware.cpu is None) and device == "cpu"), R2-2 (the dead torch_cuda hello branch), R2-3 ("failed" in the report.md table cell) (E-0228). The first GPU run needs placeholder thresholds.json entries (a missing entry fails before synthesis), then the real ones from the first run + margin (C3.5).
- **Installer follow-up (E-0241, T04.5 Q1b):** models/installer.py hard-links already-installed files with an identical SHA-256 (same volume), so the Qwen speech_tokenizer/ (0.68 GB per checkpoint) isn't stored 5× → the next task touching installer.py after T04.4 (T04.6 or T07.2).
- **Next task touching voices/samples.py (T05.2/T07.5):** add preview sentences for ko and ru (E-0258).
- **T08.1 soak:** watch Qwen3 VRAM growth over many generations (QwenLM/Qwen3-TTS#242) (E-0258).
- **T05.2:** tie the design_source consent exemption to the server-side design job (voices.create sets design_source only from that job, never from client params) and require reference_sha256 to match the stored reference.wav (T05.1 R2-1); comment on preview_voice's private _installed keyword (R2-2) (E-0217).
- **T05.5 (E-0236):** RENDER_JOB_METHODS includes render.resume — track it only if the returned job is running, or drop it (T06.2 R2-2).
- **T05.3/T05.5/T07:** synthesis with a profile must go through T05.1's consent-checked profile helper (E-0215); map the book language to the model's exact code (Kokoro en-us/en-gb, not "en"). T05.5: the duration-ratio QC needs an allowance for very short chunks (≤15 chars; ONNX padding gives a ratio > 2.0); decide a floor or an allowance (E-0206).
- **Next task touching adapters/chatterbox.py (E-0257):** language rejections use kind "unsupported_format" (keep INVALID_PARAMS) (T04.4 R2-1); the model card names GPU runs by commit, not "first/second" (R2-2).
- **Chatterbox zh follow-up (E-0252):** pin the spacy_pkuseg ontonotes segmenter model in the catalog (GitHub zip → host/format check), pass its local dir to pkuseg, then re-add zh to V3's languages.
- **T09.4:** the Chatterbox mirror carries MIT + Apache-2.0 parts (WeNet/CosyVoice-derived) → list both (E-0252).
- **NEW TASK T04.9 (E-0265, to be added to SPEC Part D by the next SPEC-touching PR):** "Qwen3 throughput: GPU profile + batched synthesis" [GPU]; deps T04.5; before T05.5. Colab profile + batch 1/4/8 timings first; then batching (worker.synthesize_batch, render-plan grouping, the B9 cache key vs per-seed output changes) or the fallback of 2 workers per GPU. Qwen RTF ≈ 2.3 is overhead-bound (the nested 15-token generate per frame).
- **T08.3:** also listen for Qwen clone-mode pacing drift (upstream PR #362) (E-0265).
- **T08.2/T09.5 (E-0264):** install the qwen3 cu12 pack on Windows once (a runner or the laptop) + --check; never done yet.
- **T08.2 (E-0250):** fill reference_cps for Chatterbox multilingual-v3 / turbo (duration_uncalibrated rows) from the RC GPU run; the release gate rejects uncalibrated rows. Consider tightening the N=1 GPU thresholds (E-0249) with more runs.
- **T05.4:**
  - split sentences ONCE and cache them; re-pack per checkpoint max_chars (pysbd is about 95% of the cost);
  - add split → [(role, sentences, SOURCE separators)] and pack_spans(spans, max_chars), with chunk_paragraph composing them; Sentence has no role (E-0146, E-0148);
  - T02.6 R2-1 guard tests ("abcd\u200cefgh", "abcd\U0001f3fdefgh" at max_chars 4);
  - record the T02.6 accepted limits (a split after a virama; a grapheme longer than max_chars is cut) (E-0147);
  - carry the quote state across paragraphs so the closing paragraph of a multi-paragraph speech isn't flagged (E-0146).
- **T05.x:**
  - ChunkStatus.status/attempts are provisional (E-0076);
  - a JobContext notify callback that raises fails the job (E-0092);
  - render writes <project>/models.lock.json = {schema_version: 1, models: [PinnedModelRecord]} (E-0157).
- **T06.1:**
  - keep the BrowserWindow options (transparent, backgroundMaterial, frame) easy to change for Liquid Glass (E-0165);
  - setup-node@v7 package-manager-cache vs the .cache/npm step (E-0044);
  - `npm ci` will run inside the core/worker CI jobs once app/package-lock.json exists (E-0041).
- **T06.2:** navigation: only top-level user navigation and window.open may call openExternal; will-redirect and subframe will-frame-navigate are block-only (an openAllowed flag); Electron 45 sends script-driven main-frame navigations through will-frame-navigate (main=true), so decide and test that case (T06.1 R2-1, E-0203). setPermissionRequestHandler deny-by-default + a will-attach-webview block (T06.1 R1-5, E-0201). core.ts passes SKALD_STORAGE_DIR only when the user chose a storage folder (F1, E-0071); it passes SKALD_DATA_DIR (userData) (E-0119).
- **T07.5/T07.6 (E-0266):** the style-controls UI sends only set params (omit unset/empty instruct) (T04.5 R2-1).
- **T06.4+:** external links must use target="_blank" / window.open (a shared ExternalLink component); in-window navigation is always blocked (E-0234). A clipboard "copy" button needs an explicit narrow permission exception (deny-all blocks clipboard.writeText).
- **Next owner Windows app check (T06.3/T06.4):** after closing the app, confirm no skald_core python.exe remains (the real-Windows taskkill /T is unverified; E-0238).
- **T06.3 (E-0236):** core.ts — skip the R1-7 crash-reap on win32 (R2-3); guard the restart with `if (restarting && !this.shuttingDown)` (R2-4).
- **T06.3:** regenerate the schema/TS types for T05.1's VoiceProfile changes (calibration, consent, reference_sha256) and the new Voice*Result models (E-0214). ipcMain handlers check event.senderFrame / origin, with the pattern set once for real RPC (T06.1 R1-4, E-0201). ProjectManifest allows extra keys; the UI ignores unknown keys and never sends them back modified (E-0088).
- **T06.x / T07.1:** a book.import job writes to the project root captured at submit; switching projects mid-import still lands the book in the old project (E-0159).
- **T07.1:** recent.json must be a JSON array of objects with at least "path" (an absolute project folder); the core reads it for model pins (E-0157).
- **T07.2:** when a GPU exists but is blocked and the cpu tier is used, consider showing the GPU blocker as a hint (E-0152).
- **T07.7:** CJK lexicon rules need whole_word off (E-0130).
- **T07.10:**
  - the storage-folder move per G11, including python/ (E-0070, E-0072);
  - the default storage is %LOCALAPPDATA%\Skald / ~/.local/share/Skald;
  - "Free up space" retries the cleans that remove() skipped, plus a test; consider a storage-wide lock while pruning (E-0116).
- **T08.3:** listen for British ‘…’ dialogue (not detected), continued-speech paragraphs, and straight-quote ambiguity (E-0144, E-0146).
- **T09.1:**
  - the frozen core needs catalog/catalog.json and worker/skald_worker/adapters/__init__.py as data files (E-0119);
  - num2words as plain .py outside the PYZ, with a smoke check (G-K5);
  - EXCLUDE the dev-only verify dependencies (faster_whisper, av [bundles GPL x264/x265], ctranslate2, tokenizers, huggingface_hub); the smoke test checks they are absent (E-0205);
  - the espeak-ng exe + data (+ libespeak-ng.dll + the VC runtime next to the exe on Windows) (G-K3);
  - never package test fixtures (E-0060);
  - exclude vendor/*/.tmp-*, .old-*, vendor/.downloads, ffplay/doc/man (E-0027).
- **T09.2 / T06.1:** package only the runtime dependencies (react, react-dom); the MPL-2.0/CC-BY-4.0 packages are dev-only (E-0201). The Electron app name must be "Skald", so userData matches the core's fallback (%APPDATA%\Skald, ~/.config/Skald; E-0119). CLEANUP.md must list the userData paths and the default storage folder (E-0009, E-0070).
- **T09.4:**
  - ffmpeg LGPL-3.0+ text + source link (E-0024);
  - soundfile/libsndfile LGPL-2.1 (E-0048);
  - NVIDIA terms for GPU packs (G12);
  - espeak-ng GPL-3.0 text + our source tarball link; num2words LGPL-2.1; the kokoro-onnx MIT notice; the misaki Apache-2.0 notice (G-K3, G-K5).
- **Packs/mirror:** never mirror or redistribute pack wheels (owner, G12); every new mirror tag is a Pre-release with every asset verified (E-0036).
- **When touched next:**
  - T02.8 R1-1 — the later-chapter cancel test must prove the cancel lands before the loader finishes (E-0170);
  - T03.3 R2-1 — a test that _find_nvidia_smi is called once when it isn't found (E-0155);
  - kokoro.py it abbreviation list: add "M" so "V. M. disse" stays joined, plus a test (T04.2 R2-1, E-0210);
  - kokoro.py Hindi G2P: ड़ yields "r." (the "." is a Kokoro pause token) and मि० (U+0966 as an abbreviation mark) is read as zero (E-0207);
  - slow.yml's .cache/uv step is ineffective (E-0117);
  - make_epubs.py's unused alias (E-0063);
  - fetch_deps.py's redundant except classes (E-0031).

## Ideas for after v0.1 (owner-approved, not scheduled)
- **Expressive delivery (E-0262):** detect delivery cues (whispered/sighed/laughed, italics, exclamations) and map them per model — Chatterbox Turbo inline tags ([sigh], [chuckle]…), a Qwen per-chunk instruct; adapters declare an "expressive" capability; per-chunk style in the render plan + cache key; a user toggle/overrides; Whisper normalizer ignores tags; T08.3 listening.

## Recommended next step
Wait for the T04.4 / T04.5 handoffs (E-0240). Next on request: T05.2, T05.3, T06.3, T04.6, T04.7, T06.4 (glass gated).
