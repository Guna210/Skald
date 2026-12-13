# Orchestrator log — CONTEXT4.md

File 4. First entry: E-0191. Previous file: `CONTEXT3.md` (E-0118 … E-0190; closed at ~136 KB). Older: `CONTEXT2.md` (E-0058 … E-0117), `CONTEXT.md` (E-0001 … E-0057).
Append-only. Mistakes are corrected by a new `CORRECTION` entry, never by editing.
Times are Asia/Colombo.

---

### E-0191 · 2026-12-13 12:26 (Asia/Colombo) · T03.9 · MERGED + NOTE + CORRECTION
Context: Owner: "Merged #28. Check if context documents are up to date for compaction."
 - master is now 7078e49 = "Merge pull request #28 from Guna210/task/T03.9-kokoro-g2p-spike" (normal merge); no open PRs.
 - T03.9 is done → Phase 3 COMPLETE (T03.1–T03.9).
 - T04.1 (Kokoro adapter) and T06.1 are available.
CORRECTION: CONTEXT3.md passed the ~50 KB rollover threshold long ago (it reached about 136 KB / 1,282 lines / 73 entries); the rollover rule (CLAUDE.md) should have triggered around E-0150. Nothing was lost; it is fixed now.
Decision:
 - Started CONTEXT4.md (this file).
 - Rewrote STATE.md as a clean snapshot:
   - removed the notes for tasks that are done and whose carries have landed (T02.3, T02.6–T02.8, T03.2, T03.3, T03.6–T03.9);
   - merged the four T04.1 note groups into one T04.1 block;
   - kept every forward-looking carry, grouped by the task it feeds;
   - noted that deps-v2 is now reserved for the espeak-ng assets, so a future uv bump uses the next free tag.
 - A new or compacted session reads STATE.md + CONTEXT4.md and greps the older files when it needs history.
Follow-up: none.

### E-0192 · 2026-12-13 12:45 (Asia/Colombo) · — · DECISION
Context: Owner: the "Important task: T03.4, which is done" reminder can be removed since it is done.
Decision: Removed the "★ IMPORTANT" block from STATE.md. The owner's E-0066 instruction (remember T03.4 as the task marked important) is retired. The history stays in CONTEXT2/CONTEXT3 (E-0066, E-0072, E-0073, E-0117) if it is ever asked about.
Follow-up: none.

### E-0193 · 2026-12-13 13:10 (Asia/Colombo) · T04.1 + T06.1 · TASK-ASSIGNED
Context: Owner asked for the T04.1 and T06.1 prompts (run in parallel). Checked master 7078e49: T04.1 and T06.1 unticked, deps met; catalog has 0 models (Kokoro is the first entry); app/ holds only .gitkeep folders; setup.sh/.ps1 step 7 runs `npm ci` in app/ once app/package-lock.json exists.
Builders: Claude Sonnet, cloud, for both. Reviewers will be fresh Opus sessions (T04.1: catalog, licences, subprocess, first model; T06.1: Electron security config).
Decisions in the prompts (the Builders record them in Appendix 3):
 - T04.1, CORRECTION to E-0190: a workflow_dispatch workflow can be dispatched only once it is on the default branch, so the espeak-ng asset workflow ALSO runs on `pull_request` for its own path. Order: the workflow is the Builder's first commit on a draft PR; its run uploads the artifacts and prints each SHA-256; the Builder stops and reports; the owner creates deps-v2 from those artifacts; the Orchestrator verifies; then the Builder fills deps.lock.json and continues. The build logic lives in a script that the Builder can also run locally.
 - T04.1: the Linux espeak-ng build is text-to-phoneme only (no mbrola, sonic, pcaudio or async), with no runtime dependency on a system espeak-ng; build on ubuntu-22.04 for an older glibc baseline. The win64 zip may be built on windows-latest when that is how the CRT DLLs are sourced. Use the CRT DLLs inside the MSI if it ships them; otherwise use Microsoft's redistributable copies from the runner's VS `VC\Redist\MSVC\<ver>\x64\Microsoft.VC143.CRT` folder, recording the version (Orchestrator reading: these are Microsoft's designated redistributable files; T09.4 notices list them). Confirm the import set with objdump -p, and whether mbrola.dll is a hard import.
 - T04.1: core/requirements.lock (B3 open item, E-0020) → owned by T09.1, not T04.1. T04.1 pins exactly in core/pyproject.toml; the en_core_web_sm wheel is a direct URL with a #sha256= fragment.
 - T04.1: misaki/spaCy must never download at runtime (guard + test that spacy.cli.download is never called); voices-v1.0.bin is loaded with np.load(allow_pickle=False) (D13); onnxruntime/misaki imported lazily so skald_worker in packs never needs them; espeak-ng is called per chunk/batch, not per word, with explicit stdout, the bundled data path and CREATE_NO_WINDOW on Windows; list every new transitive dependency's licence in the PR.
 - T04.1 carries included: T03.6 (E-0163), T03.7 (E-0175), the T03.9-review SPEC fixes R3-1/R3-3/R3-4/R3-6; the T03.8 manager carries only if manager.py is touched.
 - T06.1: setup.sh/.ps1 skip the app step when SKALD_SKIP_APP=1, and the core and worker CI jobs set it (so they don't download Electron); setup-node `package-manager-cache: false` (we cache .cache/npm ourselves, E-0044); the app job also caches .cache/electron; productName "Skald" (E-0119); in dev (not packaged, SKALD_DEV_DATA set) userData → SKALD_DEV_DATA so dev runs write nothing to %APPDATA%; window options in one object, no glass work (E-0165); exact npm pins plus a committed lockfile; no Tailwind/Radix/Zustand yet (T06.4+); the owner runs `npm run dev` on Windows before merge.
 - Both PRs append to Appendix 3 and may touch ci.yml: whichever merges second gets a rebase-only prompt.
Follow-up: the owner creates deps-v2 when the T04.1 Builder reports the artifacts.
