# Orchestrator state — snapshot

Last updated: 2026-12-14 (Asia/Colombo) · last entry: E-0194
Current log file: `CONTEXT4.md` (E-0191 onward). Older: `CONTEXT3.md` (E-0118 … E-0190), `CONTEXT2.md` (E-0058 … E-0117), `CONTEXT.md` (E-0001 … E-0057). Grep the older files for history.

## Where the project is
- **Phases 0–3 complete:** T00.1–T00.4 (E-0046), T01.1–T01.6 (E-0096), T02.1–T02.8 (E-0172), T03.1–T03.9 (E-0191).
- `master` at `7078e49` (PR #28 merge). Default branch `master`. Merge method: **normal merge** (E-0021) — never tell the owner to squash.
- Open PRs: #29 T04.1 (DRAFT, head 6c3ece8, paused at A.5 for deps-v2). **In progress (E-0193): T04.1 and T06.1, round 1; Builders Claude Sonnet (cloud); Reviewers will be Opus.**
- CI: ci.yml (core/worker/app on windows-latest + ubuntu-latest), catalog.yml (PRs on catalog/** + weekly), slow.yml (weekly + workflow_dispatch; real CPU smoke-pack install).
- Releases/tags: `deps-v1` (Pre-release, 8 assets, verified E-0036). **deps-v2 is reserved for the espeak-ng assets (T04.1)**; a future uv bump uses the next free tag. Milestones: none yet (M1 after T05.8).
- Merged PRs: T00.1 #2 · T00.2 #3 · T00.3 #4 · T00.4 #5 · T01.1 #6 · T01.2 #7 · T02.1 #8 · T01.6 #9 · T01.4 #10 · T03.4 #11 · T01.5 #12 · T01.3 #13 · T02.2 #14 · T03.1 #15 · T03.5 #16 · T03.2 #17 · T02.3 #18 · T02.4 #19 · T02.5 #20 · T02.6 #21 · T03.3 #22 · T02.7 #23 · T03.6 #24 · T02.8 #25 · T03.7 #26 · T03.8 #27 · T03.9 #28.

## Available, not started (prompt only when the owner asks; E-0057)
- None besides the two in progress.
- Next unlocks: T04.2 ← T04.1; T06.2 ← T06.1 + T01.3; T05.x needs T04.x.

## Waiting on the owner
1. Pick the next task(s).
2. **UI look DECIDED (owner, E-0165): Apple-style Liquid Glass** — real refraction/lensing, specular edges, chromatic fringing, NOT just blur. Before T06.4: get the owner's phone screenshots and run a small glass spike (SVG feDisplacementMap in backdrop-filter, Chromium-only; it refracts only in-app content; desktop see-through only via Windows acrylic/mica = blur; check perf on the owner's laptop; reduce-transparency fallback, A6).
3. **NOW (E-0194): owner creates deps-v2** from run 49084031597 (3 files: linux64 tar.xz 3b08ae0f…, win64 zip 6cbaf4eb…, source tar.gz 20e5576b…); Orchestrator verifies, then tells the T04.1 Builder to continue A.6–E (every espeak-ng call sets ESPEAK_DATA_PATH; --version crash). Background: the Builder stops after the espeak-ng workflow runs on its draft PR (pull_request trigger, E-0193); the owner creates the **deps-v2** Pre-release from those artifacts; the Orchestrator verifies every SHA-256 against the run log, then tells the Builder to continue (E-0190, E-0193).
4. Before any non-Claude agent builds a pack task: add `download-r2.pytorch.org` to that agent's cloud environment (E-0069).

## Pending GPU runs / open questions
None. `core/requirements.lock` (B3) → owned by T09.1 (E-0193).

## Process (as practised)
- Reviewer: a fresh Claude session per task; Sonnet by default; **Opus** for catalog, packs, licences, defaults, untrusted-input parsers, concurrency/processes; never the Builder's model. Same Reviewer session for later rounds.
- A PR that conflicts with master gets a rebase-only prompt first. CI red or an obvious gap → an Orchestrator pre-review fix (O-n), which isn't a Reviewer round.
- Round 3 CHANGES REQUESTED → rethink (CLAUDE.md). For a third round: give EXACT replacement text, and pre-check the diff and smoke-test the Reviewer's exact failing inputs before re-review (E-0135, E-0188).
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
- **First task touching workers/manager.py (T05.5 or T04.1), carry from T03.8 (E-0181):**
  - count spawns in the crash/timeout tests (exactly 2/1/2);
  - plant sibling files in the temp-cleanup test;
  - cap stderr lines at about 8 KB;
  - shutdown during a call → SkaldError;
  - optional: a _retire helper replacing the 6 copies; drop the unused WorkerLoadInfo fields / unload_idle.
- **Callers of WorkerManager (T05.x, voices.preview):**
  - one in-flight call per worker;
  - cancel = terminate the process, and the manager deletes .<stem>.*.tmp.wav;
  - device = cuda:<gpu_index> from the fit (E-0144, E-0175).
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
- **T06.2:** core.ts passes SKALD_STORAGE_DIR only when the user chose a storage folder (F1, E-0071); it passes SKALD_DATA_DIR (userData) (E-0119).
- **T06.3:** ProjectManifest allows extra keys; the UI ignores unknown keys and never sends them back modified (E-0088).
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
  - the espeak-ng exe + data (+ libespeak-ng.dll + the VC runtime next to the exe on Windows) (G-K3);
  - never package test fixtures (E-0060);
  - exclude vendor/*/.tmp-*, .old-*, vendor/.downloads, ffplay/doc/man (E-0027).
- **T09.2 / T06.1:** the Electron app name must be "Skald", so userData matches the core's fallback (%APPDATA%\Skald, ~/.config/Skald; E-0119). CLEANUP.md must list the userData paths and the default storage folder (E-0009, E-0070).
- **T09.4:**
  - ffmpeg LGPL-3.0+ text + source link (E-0024);
  - soundfile/libsndfile LGPL-2.1 (E-0048);
  - NVIDIA terms for GPU packs (G12);
  - espeak-ng GPL-3.0 text + our source tarball link; num2words LGPL-2.1; the kokoro-onnx MIT notice; the misaki Apache-2.0 notice (G-K3, G-K5).
- **Packs/mirror:** never mirror or redistribute pack wheels (owner, G12); every new mirror tag is a Pre-release with every asset verified (E-0036).
- **When touched next:**
  - T02.8 R1-1 — the later-chapter cancel test must prove the cancel lands before the loader finishes (E-0170);
  - T03.3 R2-1 — a test that _find_nvidia_smi is called once when it isn't found (E-0155);
  - slow.yml's .cache/uv step is ineffective (E-0117);
  - make_epubs.py's unused alias (E-0063);
  - fetch_deps.py's redundant except classes (E-0031).

## Recommended next step
Wait for the Builders. T04.1's first stop is the espeak-ng artifact report → give the owner deps-v2 steps and verify SHAs. Whichever of T04.1/T06.1 merges second gets a rebase-only prompt (Appendix 3, ci.yml).
