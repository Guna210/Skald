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

### E-0194 · 2026-12-14 (Asia/Colombo) · T04.1 · OWNER-ACTION + DECISION
Context: T04.1 Builder stop A.5 (OWNER ACTION NEEDED deps-v2). Draft PR #29 (Guna210/Skald), head 6c3ece8, 3 files only (espeak-ng-assets.yml, scripts/build_espeak_ng.sh, scripts/build_espeak_ng_win.py). Run 49084031597 (event pull_request, head 6c3ece8): success.
Verified (GitHub artifacts API; archive:false, so the digest is the file's own SHA-256) — all match the Builder's report:
 - espeak-ng-1.52.0-linux64.tar.xz · 7,059,488 B · 3b08ae0f916c3f92256701560a93c0c444f3c03670596a51e38461fd605985dd
 - espeak-ng-1.52.0-win64.zip · 12,747,341 B · 6cbaf4eb2e5b37af3a253c7c3575c8b60a92d98f0a899ff7705d1718a00f8c38
 - espeak-ng-1.52.0.tar.gz (source, git archive of 4870adfa…) · 17,551,727 B · 20e5576be2eb5872bec0d42053b5bed89c61b4d81d64b0dc00f3eb6bcd912b46
 - Workflow: permissions contents: read; triggers workflow_dispatch + pull_request on its own paths; MSI URL/size/SHA and the source commit are pinned in the scripts.
Builder findings: Linux binary static (libm/libc/ld only; max GLIBC_2.34). The MSI ships no CRT DLLs, so msvcp140, vcruntime140 and vcruntime140_1 come from the runner's VS Microsoft.VC143.CRT 14.44.35112. mbrola.dll is not a hard or delay import. Upstream bug: espeak-ng.exe --version crashes (0xC0000005) when neither ESPEAK_DATA_PATH nor the registry key is set (PrintVersion ignores --path).
Decision:
 - Accept the asset set. The owner creates Pre-release deps-v2 ("Pinned build dependencies (v2)", target master) with exactly these 3 files and a GPL/source note (text given to the owner).
 - For the --version crash: every espeak-ng invocation (fetch_deps verify_binary AND the adapter's subprocess) sets ESPEAK_DATA_PATH to the bundled data dir in the child env, in addition to --path. deps.lock.json gets a per-tool env/args field for verify_binary rather than a special case in code.
 - T09.4 notices list the three VC143 CRT DLLs (Microsoft redistributable terms).
Follow-up: after the owner publishes, the Orchestrator verifies the release assets' sizes and SHAs, then sends the Builder "continue with A.6–E".

### E-0195 · 2026-12-14 (Asia/Colombo) · T04.1 · OWNER-ACTION (done) + ANSWER
Context: Owner: "deps-v2 published".
Verified via the releases API: tag deps-v2 → commit 7078e49 (master); Pre-release, not draft, not latest; name "Pinned build dependencies (v2)"; published 2026-12-14T18:31:07Z; notes = the GPL/source text from E-0194. Exactly 3 assets, all state "uploaded", sizes and SHA-256 digests identical to run 49084031597's artifacts (E-0194): linux64 tar.xz 7,059,488 B 3b08ae0f…; win64 zip 12,747,341 B 6cbaf4eb…; source tar.gz 17,551,727 B 20e5576b….
Decision: Sent the T04.1 Builder "continue with A.6–E", including the E-0194 ESPEAK_DATA_PATH rule (set on every espeak-ng child env, plus --path; verify_binary via a per-tool env/args field in deps.lock.json).
Follow-up: wait for the T04.1 handoff (PR #29 ready for review).

### E-0196 · 2026-12-14 (Asia/Colombo) · T04.1 · REVIEW-PROMPT
Context: T04.1 Builder handoff, round 1. AGENT: Antigravity (not Claude, so the Opus Reviewer is fine). PR #29 (Guna210/Skald), ready for review, head 3ae59f3, 9 commits, 28 files (+3716/−211); contains master 7078e49; mergeable clean. CI on 3ae59f3 is all green: core and worker on ubuntu and windows (the worker jobs include the real Kokoro CPU contract run, 7 passed / 3 skipped), app ×2, validate catalog, espeak-ng linux64/win64.
Builder results: fp16 chosen (155.95 MiB vs 310.43; WER parity on Whisper base; RTF 0.703 vs 0.730; peak RSS 533.8 MiB); max_chars 350 (400 chars reached 518 tokens > 510); deterministic_cpu False (max_abs_diff 0.063–0.108); blend and speed (0.5–2.0) kept; espeak batches use sentinel framing; bundled files are always SHA-verified (models/bundled.py); deps.lock version_env; SPEC R3-1/3/4/6 applied; T04.1 ticked; manager.py untouched (T03.8 carries stay pending).
Orchestrator pre-check notes for the Reviewer's FOCUS:
 - The catalog licence URL is https://github.com/hexgrad/kokoro/blob/main/LICENSE: an unpinned branch, and the code repo rather than the weights' model card (hexgrad/Kokoro-82M, Apache-2.0). The Reviewer judges which is right and whether it must be pinned.
 - The voices file is format "npz": confirm D13 / the schema allow it and that it is loaded with allow_pickle=False everywhere.
 - Unusual transitive packages httpx2/httpcore2 (and docopt as an sdist): find which dependency pulls them and confirm they are legitimate.
 - Sentinel framing of espeak batches: 1:1 alignment, injection-safe for book text, no deadlock on large input.
 - The forbidden-package startup check must be cheap and must not break the frozen build.
Decision on the listening part of G-K6: the WAV pairs are in the Builder's private agent folder, so the owner can't reach them. fp16 is accepted on size + WER parity; listening is covered by T08.3, and switching to fp32 later is a catalog-only change. Not a blocker.
Carry to T04.2: faster-whisper 1.2.1 + av 19.1.0 decode_audio TypeError (metadata_errors) → pass a pre-decoded 16 kHz mono float32 array or pin a compatible av.
Reviewer: fresh Claude Opus.

### E-0197 · 2026-12-14 (Asia/Colombo) · T04.1 · VERDICT + CORRECTION
Context: Reviewer (fresh Claude Opus) round 1 on PR #29 @3ae59f3: APPROVED, with 4 Minor + 4 Nit, no blockers or majors.
Checks the Reviewer ran: core 517 passed; worker 45 passed, 1 skipped; scripts 18 passed; Kokoro contract 7 passed, 3 skipped (the skips are fake-adapter-only tests); validator valid; --worker kokoro --check gives 0 bytes of stdout; model files re-hashed against the catalog; deps-v2 assets re-verified; no espeak in /proc/self/maps; no forbidden modules loaded; the E2M tables are dict-identical to misaki 0.9.4; all 73 distributions are non-GPL (httpx2/httpcore2 come from weasel ← spaCy, BSD-3; docopt from num2words, MIT); communicate() with a 30 s timeout, so no deadlock; a mutation check on the installer carries makes 2 tests fail.
Findings and decisions (all DEFERRED to T04.2, the next Kokoro/catalog task; none blocks the merge):
 - R1-1 [Minor] the max_chars=350 headroom claim fails on number-heavy text (908 and 1383 tokens measured; it is split internally at punctuation or spaces, so nothing fails). Fix the card wording, and add a test that a 350-character number-heavy chunk gives ≤510 tokens per ORT call. T08.3 listens for seams.
 - R1-2 [Minor] licence.url points at hexgrad/kokoro blob/main (unpinned, and the code repo) → use https://huggingface.co/hexgrad/Kokoro-82M (the B4.2 example) in the catalog and the card, plus a CHANGELOG line.
 - R1-3 [Minor] a NUL in an item stops espeak-ng reading stdin, so the batch alignment errors → replace \x00 with a space in the escape step, plus a test.
 - R1-4 [Minor] the forbidden-package guard crashes the core (even --version) on a dist-info with non-UTF-8 METADATA → wrap the per-distribution read in try/except (UnicodeDecodeError, OSError) and skip it; the same in the worker copy.
 - R1-5 [Nit] the forbidden list is duplicated in core and worker → add a test asserting both lists are equal.
 - R1-6 [Nit] the CI cache key hardcodes SHA prefixes → key on hashFiles('catalog/catalog.json').
 - R1-7 [Nit] min_ram_gb 4.0 is a policy figure, not a measurement → label it so in the card.
 - R1-8 [Nit] an absurd blend weight overflows → DROPPED (not reachable; the core validates).
 - NOTE: add "creates core/requirements.lock" to the T09.1 Do list (the Appendix 3 row points there) → T04.2 PR, SPEC text.
 - NOTE: docs/defaults.md has no Kokoro lines (max_chars 350, speed 1.0) → T04.2 adds them with the rationale.
 - NOTE: the non-English G2P punctuation splitting is our own re-implementation of phonemizer's preserve_punctuation; T04.2's hi/it/pt-br WER thresholds are the real gate.
Decision: told the owner to merge PR #29 (normal merge; CI green on 3ae59f3).
CORRECTION to E-0191 / STATE "Available": T05.1 (Depends on T03.8, T01.5, T00.3) was already available by its Depends-on field; STATE's "T05.x needs T04.x" was my gloss, not the spec. After this merge the available tasks are T04.2 and T05.1 (T06.2 after T06.1).
Also seen: PR #30 (T06.1) is open at 7f69b33; its handoff has not been pasted yet. After #29 merges, #30 will likely need a rebase-only prompt (Appendix 3, ci.yml).

### E-0198 · 2026-12-14 (Asia/Colombo) · T04.1 + T06.1 · MERGED + FIX-PROMPT (rebase)
Context: Owner: "Merged #29." master is now b96dcac = "Merge pull request #29 from Guna210/task/T04.1-kokoro-adapter" (normal merge). T04.1 DONE. Available: T04.2 and T05.1 (E-0197).
T06.1 Builder handoff, round 1. AGENT: Antigravity/Gemini (not Claude, so an Opus Reviewer is fine).
 - PR #30 (Guna210/Skald) at head 7f69b33: 3 commits, 40 files (+5470/−24), CI green on both OSes.
 - Stack: Electron 45.7.0, React 19.3.1, TS 6.0.3 strict, electron-vite 6.0.0, Vite 8.4.2, Vitest 5.1.2; 26 tests; 297 lockfile entries, none GPL/AGPL.
 - Decisions:
   - "postinstall": "install-electron" plus electron_config_cache in dev-env, because Electron 45 dropped its built-in postinstall and reads electron_config_cache, not ELECTRON_CACHE;
   - the production meta CSP is injected only at build;
   - the xvfb launch wrote only to SKALD_DEV_DATA.
 - The Windows `npm run dev` check needs the owner.
Check: PR #30 is now behind master and CONFLICTS in SPEC.md only: the Part D ticks (master ticked T04.1; T06.1 ticks T06.1) and the Appendix 3 rows appended by both. ci.yml auto-merges.
Decision: rebase-only prompt to the T06.1 Builder:
 - rebase onto b96dcac and keep both sides (both ticks; master's T04.1 rows, then T06.1's rows);
 - force-with-lease push, with no other changes;
 - report the new head and the CI result, confirming the Kokoro contract step still runs in the worker jobs and that the core and worker jobs set SKALD_SKIP_APP (after the ci.yml auto-merge).
After that comes the Reviewer prompt (fresh Opus) and the owner's Windows check, in parallel.

### E-0199 · 2026-12-15 (Asia/Colombo) · T06.1 · REVIEW-PROMPT + OWNER-ACTION
Context: T06.1 Builder rebase report. PR #30 (Guna210/Skald) new head a92fcde, which contains master b96dcac; mergeable clean.
Verified:
 - range-diff: commits 1–2 identical (=); commit 3 differs only in SPEC.md context (master's T04.1 rows now precede the T06.1 rows);
 - SPEC: both T04.1 and T06.1 ticked; the diff vs master adds exactly 5 Appendix 3 rows;
 - ci.yml: SKALD_SKIP_APP "1" is job-level env on core and worker only (not workflow-level); the Kokoro contract steps are intact in both worker jobs; the app job has package-manager-cache: false and caches .cache/electron;
 - dev-env.ps1 sets SKALD_DEV_DATA, ELECTRON_CACHE and electron_config_cache;
 - check-runs on a92fcde: app, core and worker on ubuntu and windows all success.
Decision:
 - Reviewer prompt (fresh Claude Opus; the Builder was Antigravity/Gemini). FOCUS: Electron security (webPreferences, CSP prod vs dev, navigation and new-window guards, the openExternal allowlist including look-alike hosts), the preload surface, the userData redirect timing, the install-electron postinstall and electron_config_cache claim, exact pins and the licence audit, the scope (nothing from T06.2–T06.4), and the SKALD_SKIP_APP placement.
 - Owner Windows check, in parallel, on the PR branch:
   - dev-env.ps1, then `npm --prefix app ci`, then `npm --prefix app run dev`;
   - success = a window showing "Skald" + "Version 0.1.0", and `Test-Path $env:APPDATA\Skald` is False;
   - then switch back to master.
 - Merge needs: Reviewer APPROVED + CI green + the owner's Windows check passing.

### E-0200 · 2026-12-16 (Asia/Colombo) · T06.1 · OWNER-ACTION (Windows check PASSED)
Context: the owner ran the Windows check on the laptop (Windows 10 22H2, build 19045.5011) in WezTerm.
 - The first attempt was in cmd.exe ('.' not recognized). My E-0199 steps said PowerShell but didn't say how to start it.
 - Re-run in Windows PowerShell on branch task/T06.1-electron-scaffold (a92fcde): dev-env.ps1 → `npm --prefix app ci` → `npm --prefix app run dev`.
Result (screenshot):
 - the electron-vite dev server started on localhost:5173, then "starting electron app...";
 - a framed window titled "Skald" opened, showing "Skald" and "Version 0.1.0" centred on a plain white background;
 - `Test-Path $env:APPDATA\Skald` → False, so the dev run wrote nothing to %APPDATA%.
Decision: the T06.1 acceptance criterion "npm run dev opens the window on Windows" is MET. Merge now waits only on the Reviewer verdict.
Note for future owner steps: say explicitly "type `powershell` first" (WezTerm defaults to cmd.exe on this laptop).

### E-0201 · 2026-12-16 (Asia/Colombo) · T06.1 · VERDICT + FIX-PROMPT
Context: Reviewer (fresh Claude Opus) round 1 on PR #30 @a92fcde: CHANGES REQUESTED, with 1 Major, 2 Minor and 2 Nit. Everything else was verified met:
 - webPreferences, the preload (one getAppVersion over a fixed channel), deny-all window.open, will-navigate (dev = exact origin; prod = file: with an empty host and an index.html path);
 - the openExternal allowlist, including the Reviewer's extra look-alike probes;
 - productName and the userData redirect (seen in a real xvfb run);
 - scope, pins, licences, SKALD_SKIP_APP;
 - the install-electron / electron_config_cache claim, confirmed from electron's own package.json and install.js.
Orchestrator check: the source index.html has the module script in <body>, but Vite hoists the entry script and CSS link into <head>, and the plugin inserts the CSP meta at </head>. So R1-1 is confirmed by the code.
Findings and decisions:
 - R1-1 [Major] the production CSP meta comes AFTER the bundled script/link, and a meta CSP only governs what is parsed after it; under file:// in prod there is no header. → FIX: inject with transformIndexHtml tags + injectTo 'head-prepend', so it is the first element in <head> (keep <meta charset> within the first 1024 bytes). Add a test running the real build transform (or `electron-vite build` output) that asserts the CSP meta precedes every <script and <link.
 - R1-2 [Minor] only will-navigate is guarded. → FIX NOW: it is cheap, it is in the T06.1 navigation scope, and this is a fix round anyway. Apply the same predicate to will-frame-navigate and will-redirect (block plus openExternal only via the allowlist, as for will-navigate), with tests.
 - R1-3 [Minor] add https://github.com./x and HTTP://github.com to the rejection it.each. → FIX NOW (2 lines).
 - R1-4 [Nit] ipcMain.handle doesn't check senderFrame / origin → DEFER to T06.3 (set the pattern once with real RPC).
 - R1-5 [Nit] setPermissionRequestHandler deny-by-default + a will-attach-webview block → DEFER to T06.2.
 - NOTE → T09.2: package only the runtime dependencies (react, react-dom); the MPL-2.0 and CC-BY-4.0 packages are dev/build-only.
The owner's Windows check already passed (E-0200), on app code that R1-1/R1-3 don't change. R1-2 touches navigation, so the Windows re-check is NOT required (CI covers both OSes); the round-2 Reviewer re-runs the xvfb launch.

### E-0202 · 2026-12-16 (Asia/Colombo) · T06.1 · REVIEW-PROMPT (round 2)
Context: T06.1 Builder round-2 handoff. PR #30 head 00203a6: one new commit on top of a92fcde (normal push), 5 files (+185/−52); contains master b96dcac; mergeable clean; check-runs app, core and worker on ubuntu and windows all success. 29 tests.
 - R1-1: the plugin uses transformIndexHtml {order:'post'} returning a tag with injectTo 'head-prepend'. The built <head> pasted by the Builder has the CSP meta first, then charset, viewport, title, the module script and the CSS link; 732 bytes, so charset is within 1024. Vite escapes ' as &#39; in the attribute (decoded by the HTML parser before CSP applies). A real-build test was added.
 - R1-2: one guardNavigation is registered on will-navigate, will-frame-navigate and will-redirect.
 - R1-3: 2 rejection cases added.
 - SPEC: +1 Appendix 3 row.
Orchestrator note for the Reviewer: because the same handler runs on will-frame-navigate and will-redirect, an allowlisted-external redirect or a subframe navigation would also call shell.openExternal, without a user gesture. Judge whether those two events should only block (no openExternal), versus copying will-navigate exactly as the fix prompt literally said.
Decision: round-2 prompt to the SAME Opus Reviewer session. The owner's Windows re-check is not needed (E-0201); the Builder's repeated "needs owner check" line is already satisfied by E-0200.

### E-0203 · 2026-12-16 (Asia/Colombo) · T06.1 · VERDICT
Context: Reviewer (same Opus session) round 2 on PR #30 @00203a6: APPROVED, with 1 Minor.
Verified by the Reviewer:
 - no dependency or lockfile change; 29/29 tests; build OK;
 - the CSP meta is the first element in <head>; &#39; is decoded by the parser;
 - REAL Chromium enforcement on the built file: eval → EvalError, inline script blocked, external script refused, cross-host fetch blocked; the control with the meta stripped shows no enforcement;
 - the dev build gets no meta (apply: 'build');
 - the test fails when injectTo is reverted to 'head';
 - R1-3 cases present.
 - Electron 45.7.0 behaviour: a script-driven main-frame location.href fires only will-frame-navigate (main=true), not will-navigate, so there are no double opens; an injected iframe is blocked by CSP before any event fires.
Findings and decisions:
 - R2-1 [Minor] the shared guardNavigation also calls openExternal on will-frame-navigate/will-redirect, which are not gesture-bound; a script-driven location.href to github.com opens the browser. Not reachable in practice (local content only, strict CSP, a single allowlisted host, no network redirects under file://). → DEFER to T06.2. Only top-level user navigation and window.open may open the browser: an openAllowed flag, block-only for will-redirect, and block-only for will-frame-navigate when !details.isMainFrame. Because Electron 45 routes script-driven main-frame navigations through will-frame-navigate (main=true), T06.2 must decide deliberately whether main-frame will-frame-navigate may open the browser, and test it.
Decision: told the owner to merge PR #30 (normal merge; CI green on 00203a6; owner Windows check passed E-0200). After the merge: available T04.2, T05.1, T06.2 (T06.1 + T01.3).

### E-0204 · 2026-12-16 (Asia/Colombo) · T06.1 + T04.2 + T05.1 · MERGED + TASK-ASSIGNED
Context: Owner: "Merged #30. give me the prompts for T04.2 and T05.1."
 - master is now 9e34144 = "Merge pull request #30 from Guna210/task/T06.1-electron-scaffold" (normal merge). T06.1 DONE. No open PRs.
 - Available: T04.2, T05.1, T06.2.
 - Checked on master: selftest/passages/ holds only .gitkeep; there is no cpu-models.yml yet; rpc/system.py has _resolve_ffmpeg_path (SKALD_FFMPEG / SKALD_VENDOR); WorkerManager has load/voices/synthesize; the fake adapter declares presets, blend and clone; B6 worker.hello has no clone-reference requirements.
Builders: any strong non-Opus agent (the owner has been using Antigravity); Reviewers will be fresh Opus for both (thresholds/licences; consent and untrusted audio input).
Decisions in the prompts (the Builders record them in Appendix 3 / docs/defaults.md):
 - T04.2:
   - Kokoro is non-deterministic (E-0197), so the first measurement is N=5 runs per passage. Proposed max WER = max(worst + 0.05, worst × 1.5), rounded up to 0.01. The Builder may argue for another margin; the Orchestrator approves ([REVIEW]).
   - The duration-ratio band stays C1.4's 0.5–2.0, with a reference chars/s per checkpoint/voice/language recorded from the first run.
   - The Whisper size is fixed per language (the Builder proposes; the CI English check must fit 60 s). Pin the faster-whisper model repos by HF revision, and cache them in CI.
   - av decode bug (E-0196): prefer a compatible av pin; otherwise decode with our bundled ffmpeg to 16 kHz mono f32. No new resampler dependency.
   - The C1.4 QC goes in a shared module (skald_core/audio/qc.py or similar) so that T05.5 reuses it.
   - Passages are ORIGINAL-language public-domain works (no modern translations), with sources listed.
   - The normalizer keeps numbers as written (spec), so mismatches such as "7" vs "seven" count; never normalise them away to improve the score.
   - If the Builder's network blocks huggingface.co, stop and ask.
   - Carries: E-0197 R1-1…R1-7, the T09.1 requirements.lock text and the defaults.md Kokoro lines.
 - T05.1:
   - Protocol: clone-capable adapters declare `clone_reference: {sample_rate, min_seconds, max_seconds}` in worker.hello (default 5–30 s). The fake adapter declares it, and the contract suite checks it. Record in B6.
   - Clone import:
     - local file only: reject any URL scheme; the path must be an existing regular file;
     - ffmpeg (via the existing resolver) → mono at the declared rate;
     - trim leading/trailing silence at −50 dBFS (C1.4's silence level);
     - check the length after trimming;
     - loudnorm to −18 LUFS / −3 dBTP (C1.5's target);
     - consent: true is required, and the profile records {granted, at (UTC), statement "I have the right to use this voice"};
     - the reference is stored at <userData>/voices/<id>/reference.wav.
   - Every voice (preset, blend or clone) is a profile, so voices.preview takes a voice_id plus a language. The preview goes to <userData>/voices/<id>/preview.wav, and calibration = {language, chars_per_second, sample_text} is stored on the profile. Sample sentences per language live in one module; an unknown language → INVALID_PARAMS.
   - voices.list = library + presets of installed checkpoints, cached per (model, checkpoint, revision, adapter_version) under <userData>/voices/presets/. On a miss, worker.voices is called through WorkerManager.
   - WorkerManager caller rules (E-0144, E-0175): one in-flight call; cancel = terminate; device from the fit. The T03.8 carries apply if manager.py is touched.
   - Atomic writes; v_ + 8 alphanumerics for ids (B9).
 - Both PRs append to Appendix 3 (and maybe defaults.md), so whichever merges second gets a rebase-only prompt.

### E-0205 · 2026-12-16 (Asia/Colombo) · T04.2 · QUESTION + ANSWER
Context: T04.2 Builder Q1 (blocked).
 - faster-whisper 1.2.1 (MIT) requires av>=11 and imports av at top level. Every av PyPI wheel (12, 14.2, 16.1, 18.1.1; Linux + Windows) bundles pyav-ffmpeg shared libraries linked to libx264/libx265 (GPL-2.0+), so decoding with our ffmpeg can't stop av from loading.
 - av 18.1.1 is the last version accepting metadata_errors (cp311-abi3 wheels for 3.12 on both OSes).
 - The other transitive dependencies are non-GPL. ctranslate2 bundles libgomp (GPL-3.0 with the GCC Runtime Library Exception) on Linux and libiomp5md.dll + cudnn64_9.dll on Windows.
 - Options: (a) dev-extra only + a record + an import-isolation test; (b) (a) plus our own ffmpeg decode; (c) drop faster-whisper for a whisper.cpp binary. The Builder recommends (a).
Decision: (a).
 - Allow faster-whisper==1.2.1 + av==18.1.1 (exact pins) ONLY in core's [dev] extra. Use faster-whisper's own decode_audio (no extra plumbing).
 - Reading (Orchestrator, not a legal opinion): D10 governs what Skald ships and links into its processes. B2 already says faster-whisper is dev-only and "Whisper is never shipped". GPL obligations attach to distribution, and we distribute none of these: dev/CI/Colab installs fetch them from PyPI.
 - The same applies to ctranslate2's bundled libgomp (GCC RLE) and cudnn (NVIDIA terms, dev-only).
 - Guards in the T04.2 PR:
   1. skald_core/verify is the only importer, and it imports faster_whisper lazily inside functions;
   2. a test asserting that importing skald_core, and running `python -m skald_core --version` / `--worker kokoro --check`, loads neither faster_whisper, av nor ctranslate2;
   3. an Appendix 3 row recording the bundled GPL libraries and this dev-only scope;
   4. the T09.1 note: the frozen core must exclude skald_core.verify's dev dependencies (faster_whisper, av, ctranslate2, tokenizers, huggingface_hub), and its smoke test must check they are absent.
 - (c) rejected: it deviates from B2/T04.2 and adds a mirrored binary, with no benefit to the shipped product.
 - This is not a licence question with real consequences for the owner (nothing is distributed), so the Orchestrator decided it without asking; the owner was informed.

### E-0206 · 2026-12-19 (Asia/Colombo) · T04.2 · REVIEW-GATE (thresholds NOT yet approved) + FIX-PROMPT (O-1)
Context: T04.2 Builder handoff, round 1 (AGENT: Antigravity). PR #32 (Guna210/Skald) head 69258d5: 12 commits, 29 files (+1960/−22); base 9e34144 (= master); mergeable clean. CI is all green, including Windows (core, worker, app ×2; validate catalog).
 - Thresholds (N=5, seeds 1001–1005; formula max(worst+0.05, worst×1.5) rounded up to 0.01; arithmetic re-checked, all correct):
   - en-us 0/0.05 and en-gb 0/0.05 (Whisper small);
   - es 0.1319/0.20, fr 0.1340/0.21, it 0.1507/0.23, pt-br 0.1647/0.25 (small);
   - hi 0.3333/0.50 (medium).
   - Duration ratios ≈1.0 by construction; QC passed in every run.
 - Builder decisions:
   - small instead of base for English (base looped at the 30 s seek boundary);
   - the duration ratio is checked per passage (per-chunk QC for the rest);
   - HF caches isolated under .cache/whisper; OS-scoped cache keys;
   - slow.yml ignores the intelligibility tests.
 - Carries R1-1…R1-7 landed. Passages: Doyle, Galdós, Dumas, Premchand (Rangabhumi 1925), Pullè, Lima Barreto, all with PD reasons.
Builder follow-up confirmed by the Orchestrator in the branch's code and passages: kokoro.py _PUNCT_SPLIT_RE = `([,;:.!?¡¿।…—–"«»()\[\]{}“”]+)` splits INSIDE numbers and after abbreviations. The pt-br passage has "lei no 1.425" (→ "um" + "." + "425"); the fr passage has "dit M. de Salvieux". So part of the non-English WER (es/fr/it/pt-br 10–16 %) is OUR G2P bug, not Whisper. It also affects real audiobooks.
Decision (Orchestrator, [REVIEW] gate):
 - English thresholds are approved as proposed.
 - The non-English thresholds are NOT approved yet: setting them now would bake a known bug into the baseline.
 - Pre-review fix O-1 to the T04.2 Builder:
   - in _PUNCT_SPLIT_RE handling, "." or "," between two digits is not a split point, and "." right after a short capitalised abbreviation token (1–3 letters, e.g. M., D., V., Sr., Dr., Sra.) followed by whitespace + a word is not a split point; tests with the exact passage inputs;
   - re-measure es/fr/hi/it/pt-br with N=5 and the same seeds, before vs after;
   - re-propose those thresholds from the AFTER numbers;
   - confirm English is unchanged (the misaki path);
   - report the main Hindi error types (G2P vs Whisper spelling/nukta etc.).
 - T05.1 is not touching kokoro.py, so there is no collision.
Approved as-is:
 - Whisper small for en and es/fr/it/pt-br, medium for hi (revisions pinned, MIT);
 - per-passage duration ratio;
 - slow.yml --ignore;
 - OS-scoped caches.
Carry to T05.5: the duration-ratio check must allow for very short chunks (≤15 chars: fixed ONNX onset/offset padding pushes the ratio above 2.0); decide a floor on the expected duration or an allowance.
After merge: the owner dispatches cpu-models.yml once (it can't be dispatched before it is on master).
Also open: PR #31 (T05.1) at fb846ee; its handoff has not been pasted yet.

### E-0207 · 2026-12-19 (Asia/Colombo) · T04.2 · REVIEW-GATE (thresholds APPROVED) + REVIEW-PROMPT
Context: T04.2 O-1 handoff. PR #32 head d5fab4f: 3 new commits (ce3ca0c kokoro split fix, 0eda6c1 thresholds, d5fab4f the Appendix 3 row); contains master 9e34144; mergeable clean. CI is all green on both OSes (core, worker, app, validate catalog).
O-1 results (N=5, seeds 1001–1005; worst → threshold; arithmetic re-checked):
 - es: 0.1319 → 0.1209 worst, threshold 0.19.
 - fr: 0.1340 → 0.1237, threshold 0.19.
 - hi: 0.3333 → 0.3063, threshold 0.46.
 - pt-br: 0.1647 → 0.1412, threshold 0.22.
 - it: 0.1507 → 0.1644, threshold 0.25. The rise is explained: with V. M. no longer split, Whisper merges "v m" → "wm" on 5/5 seeds, +1 token.
 - en-us and en-gb are unchanged (0).
 - Transcripts confirm the fixes: pt "lei no 1425"; fr "de salvieux"; es "baldomero".
Hindi analysis: about 80 % of errors come from Whisper or the source (Latin transliteration of Mr/Ms names, matra/chandrabindu/numeral variants, word merges, OCR punctuation in the Wikisource text). About 15 % are espeak-ng/our G2P:
 - मि० (U+0966 as an abbreviation mark) is read as "shunya";
 - ड़ comes out as "r." — the ASCII "." is a Kokoro vocab token, so a pause may be inserted mid-word;
 - फ → pʰ;
 - an explicit n after nasal ũ.
Decision: [REVIEW] gate — the Orchestrator APPROVES every selftest/thresholds.json value:
 - en-us 0.05, en-gb 0.05, es 0.19, fr 0.19, hi 0.46, it 0.25, pt-br 0.25 → CORRECTION: pt-br is 0.22;
 - with the Whisper sizes/revisions and reference_cps as committed.
 The sign-off row goes into Appendix 3 via the next PR that touches SPEC (or this PR's next round, if there is one).
Carries:
 - Next task touching kokoro.py (or a Kokoro G2P follow-up before T08.3): the Hindi "r." from ड़ (strip or map "." inside espeak phoneme words); मि० / U+0966 used as an abbreviation mark. T08.3 listens for both.
 - T05.5: the short-chunk duration-ratio allowance (E-0206).
 - After merge: the owner dispatches cpu-models.yml once.
Reviewer: fresh Claude Opus, prompt issued.

### E-0208 · 2026-12-19 (Asia/Colombo) · T04.2 · VERDICT + FIX-PROMPT + CORRECTION
Context: Reviewer (fresh Claude Opus) round 1 on PR #32 @d5fab4f: CHANGES REQUESTED, with 1 Major, 1 Minor and 1 Nit. Everything else was verified met:
 - thresholds.json matches the approved table; max_error_rate and the duration band are enforced; the noise test fails on WER;
 - the normalizer (NFC → lower → strip P*, dashes → spaces, matras kept) is neutral; the isolation guards hold; the pins are exact;
 - the QC maths is correct and reusable; CI and cpu-models.yml are valid; R1-1…R1-7 landed with tests.
 - The Reviewer ran es with the slow marker (pass). Premchand/Pullè provenance was checked from SOURCES.md only (Wikisource not reachable).
CORRECTION to E-0206: the O-1 abbreviation rule I specified ("1–3 letters, capitalised, + whitespace + word") is wrong. It cannot tell an abbreviation from a short sentence-final word, so it falsely joins sentences, and the "." is lost as a prosody token. The Reviewer's exact inputs: "o plano B. Depois partimos", "Luís XIV. O rei", "Dom Pedro I. Depois", "Vi Ana. Eles", "Ele e Ana. Ela", "Eu vi o Sol. Ele", "Vá. Sim. Ok", "Ele disse a Ed. Sim"; also Sim./Non./Oui./Sí./Sì./Não. and names like Ana/Eva/Rui. The Builder implemented my rule faithfully; the defect is mine.
Decisions:
 - R1-1 [Major] FIX NOW:
   - replace the length rule with a CLOSED per-language abbreviation list, matched case-sensitively as a whole token immediately before ".", followed by whitespace + a word (lists in the fix prompt);
   - the numeric rule is unchanged;
   - negative tests with ALL the Reviewer's strings (they must split) and positive tests for the list;
   - update the Appendix 3 O-1 row to name the lists;
   - compare the espeak span lists for each of the 5 non-English passages under the old and new rules. If identical, the thresholds stand with no re-measure; if any differ, run N=5 for that language, report it and do NOT change thresholds.json without Orchestrator approval.
 - R1-2 [Minor] FIX NOW: load/warm the Whisper model outside the timed block (a fixture), so a cache-miss download can't fail the < 60 s budget.
 - R1-3 [Nit] FIX NOW (one-line comment): why evaluate_passage computes the speech-only duration ratio inline.
 - Nit "U.S.A. foi" split → DROPPED (rare outside English; English uses misaki).
Round 2 → the same Opus Reviewer.

### E-0209 · 2026-12-19 (Asia/Colombo) · T04.2 · REVIEW-PROMPT (round 2)
Context: the T04.2 Builder's round-2 handoff (the Builder labelled it "round 3", counting O-1; for review purposes it is round 2). PR #32 head 842ac20, one commit:
 - kokoro.py _NON_EN_ABBREVS: closed case-sensitive per-language frozensets (fr/es/pt-br/it; hi none); the numeric rule is unchanged; tests for the 11 negative strings and every list entry; the real espeak alignment test is kept;
 - the R1-2 fixture warms Whisper outside the timer, and the pytest timeout went from 90 to 180 s (assert < 60 s on the timed part);
 - the R1-3 comment;
 - the Appendix 3 O-1 row is updated.
 - Span comparison d5fab4f vs 842ac20: IDENTICAL for all 5 non-English passages (es 18, fr 17, hi 19, it 13, pt-br 15 spans), so thresholds.json is unchanged and needs no re-measure.
Orchestrator smoke test (my own pre-check, on the extracted branch code with minimal deps in the scratchpad):
 - all 14 negative inputs split at every "." ("o plano B. Depois…", "Luís XIV. O rei", "Dom Pedro I. Depois", "Vi Ana. Eles", "Ele e Ana. Ela", "Eu vi o Sol. Ele", "Vá. Sim. Ok", "Ele disse a Ed. Sim", "Oui. Non. Bon", "Sí. Vamos", "Sì. Andiamo", plus my own "Não. Ele", "Eva. Ella", "Rui. Lui");
 - positives join ("dit M. de Salvieux", "Sr. Silva", "Sra. Gómez", "Prof. Rossi", "1.425", "3,5"); it "V. M. sclamò" keeps "V. M" and splits after "M." (M is not in the it list; acceptable).
 - The caller passes Skald language codes (fr, pt-br), which match the dict keys.
CI on 842ac20 was still running at prompt time (app ubuntu success; the rest in progress); the Reviewer checks it.
Decision: round-2 prompt to the SAME Opus Reviewer.

### E-0210 · 2026-12-19 (Asia/Colombo) · T04.2 · VERDICT
Context: Reviewer (same Opus session) round 2 on PR #32 @842ac20: APPROVED, with 2 Nits.
 - The Reviewer's 32-case probe: all negatives split, including wrong-language entries, an unknown language code and the case variants ("sr.", "SR."); positives join ("Dª. Ana", "Sr.\nSilva", numbers); an abbreviation as the last token splits; alignment lists are odd-length; the real espeak test is kept.
 - "falou com o Sr. Ele" joins (inherent ambiguity, accepted).
 - R1-2 and R1-3 met. CI on 842ac20 is all success.
Findings and decisions:
 - R2-1 [Nit] the it list lacks "M", so "V. M. disse" splits after the second "." → CARRY to the next task touching kokoro.py (add "M" to it, plus a test); the passage is unaffected.
 - R2-2 [Nit] etc./p. ex. are not covered; they fail safe → DROPPED.
Decision:
 - Told the owner to merge PR #32 (normal merge), then dispatch cpu-models.yml once on master (Actions → "…" workflow → Run workflow) and paste the result.
 - The [REVIEW] gate for T04.2 is signed off (thresholds approved, E-0207). The sign-off row goes into Appendix 3 via the next SPEC-touching PR (T05.1's rebase is the natural place).
 - PR #31 (T05.1) will likely need a rebase after #32 (Appendix 3; possibly protocol/contract files).

### E-0211 · 2026-12-19 (Asia/Colombo) · T04.2 · MERGED + OWNER-ACTION
Context: Owner: "merged #32" (plus a screenshot of the Actions sidebar asking whether "CPU Model Intelligibility" is the new workflow).
 - master is now 138aa1e = "Merge pull request #32 from Guna210/task/T04.2-intelligibility-harness" (normal merge). T04.2 DONE.
 - cpu-models.yml on master is named "CPU Model Intelligibility", triggered by schedule (Mon 05:00 UTC) + workflow_dispatch → confirmed to the owner that this is the one to run.
Next unlocks: T04.3 (needs T04.2, T03.8, T03.6, T03.5, all merged) is now available, alongside T06.2 and T05.1 (in progress, PR #31).
Follow-up: the owner runs it once and pastes the run link; the Orchestrator checks all 7 languages on both OSes.

### E-0212 · 2026-12-19 (Asia/Colombo) · T04.2 · OWNER-ACTION (done)
Context: the owner dispatched "CPU Model Intelligibility": run https://github.com/Guna210/Skald/actions/runs/50516337426 (workflow_dispatch on master 138aa1e).
Result: conclusion success. Job logs read by the Orchestrator:
 - ubuntu-latest: test_kokoro_all_languages_intelligibility en-us, en-gb, es, fr, hi, it and pt-br all PASSED; 7 passed, 5 deselected, 202 s.
 - windows-latest: the same 7 PASSED, 153 s. This is the first real Windows run of all 7 languages against the approved thresholds.
No skips. The weekly schedule (Mon 05:00 UTC) now takes over.

### E-0213 · 2026-12-19 (Asia/Colombo) · T05.1 · FIX-PROMPT (rebase)
Context: T05.1 Builder handoff, round 1 (AGENT: Antigravity/Gemini). PR #31 (Guna210/Skald) head fb846ee: 4 commits, 18 files (+3150/−46); CI green on both OSes (on the old base 9e34144).
 - Contents:
   - worker.hello clone_reference (fake adapter + contract + B6);
   - core/skald_core/audio/ffmpeg.py (a shared resolver, reused by rpc/system.py);
   - schemas: VoiceProfile amended (calibration, consent, reference_sha256), plus new result models;
   - voices/ library, rpc and samples; voices.list/create/delete/preview;
   - two-pass loudnorm −18 LUFS / −3 dBTP / LRA 11; the silenceremove/areverse input cap max(300, max_seconds×10) s;
   - the URL-scheme regex keeps drive letters; preview params validated synchronously (−32602); default preview seed 42;
   - calibration chars = len(normalize(text)).
 - manager.py is untouched, so the T03.8 carries stay pending.
Check: PR #31 is now behind master 138aa1e (#32 merged) and CONFLICTS in:
 - SPEC.md (Part D ticks and Appendix 3 rows from both PRs);
 - core/skald_core/audio/__init__.py (add/add: T04.2 created it with the qc exports, T05.1 with the ffmpeg exports).
 - docs/defaults.md auto-merges.
Decision: rebase-only prompt.
 - Keep both sides: both ticks; master's T04.2 rows, then the T05.1 rows; audio/__init__.py re-exports both qc and ffmpeg (sorted, one __all__).
 - Also append ONE Appendix 3 row recording the T04.2 [REVIEW] sign-off (the thresholds approved by the Orchestrator, E-0207, with the values). This is the "next SPEC-touching PR" from E-0210.
 - force-with-lease; report the head, the range-diff and CI.
Then a fresh Opus Reviewer (consent, untrusted audio, ffmpeg).

### E-0214 · 2026-12-19 (Asia/Colombo) · T05.1 · REVIEW-PROMPT
Context: T05.1 rebase report. PR #31 head a0637bc, which contains master 138aa1e; mergeable clean; check-runs app, core and worker on ubuntu and windows all success.
Verified:
 - range-diff: commits 1 and 3 identical (=); commit 2 changed (the audio/__init__.py merge of the qc + ffmpeg exports); commit 4 changed (SPEC/defaults context);
 - the SPEC diff vs master: B6 clone_reference, the T05.1 tick and 6 added Appendix 3 rows (5 for T05.1 + the T04.2 [REVIEW] sign-off row, with the E-0207 values).
 - The Builder's local results: core 542 passed; worker 50 passed.
Decision: Reviewer prompt to a fresh Claude Opus (the Builder was Antigravity/Gemini). FOCUS:
 - consent (D15) and local-file-only;
 - ffmpeg as an untrusted-input boundary (argv only, timeouts, exit codes, parsing loudnorm's first-pass JSON, the input cap);
 - the stored reference path resolved inside voice_dir (traversal via an edited voice.json);
 - atomic writes and ids;
 - the presets cache key and invalidation;
 - the preview job's use of WorkerManager (cancel/terminate, device);
 - calibration maths; the sample-sentence provenance;
 - the clone_reference contract;
 - schema changes (VoiceProfile fields, TS types regenerated later at T06.3);
 - the defaults in docs/defaults.md (preview seed 42, loudnorm LRA 11);
 - Ponytail on library.py (1162 lines).

### E-0215 · 2026-12-19 (Asia/Colombo) · T05.1 · VERDICT + FIX-PROMPT
Context: Reviewer (fresh Claude Opus) round 1 on PR #31 @a0637bc: CHANGES REQUESTED, with 1 Major, 5 Minor and 3 Nit.
Verified by the Reviewer's probes (with the system ffmpeg symlinked, so all 11 voice tests ran):
 - consent missing/false/"yes"/1 → −32602 with no dir created; URL schemes rejected; dir, /dev/zero, /dev/stdin and FIFO rejected;
 - odd file names are safe (the input is staged under a fixed name); non-audio/corrupt → ffmpeg_failed; 2-hour inputs rejected quickly; no temp leftovers;
 - edited reference paths are refused; bad ids → −32602; delete through a symlink removes only the link;
 - argv-only ffmpeg with -protocol_whitelist file; robust loudnorm JSON parsing; atomic writes; ids retried under a lock;
 - calibration = normalized chars ÷ full duration (consistent with C1.4); the sample sentences are original text.
Findings and decisions:
 - R1-1 [Major] consent is checked only at creation; a hand-edited clone with consent: null still previews → FIX NOW: one helper that returns a usable profile only if a clone spec has consent.granted True (exempt when design_source is set, for T05.2's design-derived clones, with a comment). Used by preview_voice and validate_preview_request, and reused by later synthesis (T05.2/T05.3/T05.5/T07). Test with a hand-edited consent: null clone.
 - R1-2 [Minor] bundled files are re-hashed (about 4 times per preview) → FIX NOW: trust get_catalog's rev.installed and resolve only the directory; remove the duplicate discovery.
 - R1-3 [Minor] heavy work on the serial RPC loop → FIX PART:
   - cache clone_reference with the presets cache entry (same key), so create_voice doesn't load the model just to read hello;
   - cache a voices.list worker failure for 60 s (like T03.3's GPU probe);
   - record "sync voices.create may block the RPC loop for pathological inputs (bounded by the caps)" as a known limit in Appendix 3. Revisit if the UI (T06.x/T07.x) shows it.
 - R1-4 [Minor] no size cap before the copy → FIX NOW: reject st_size > 1 GiB in validate_local_audio_file (the error names the limit), plus defaults.md.
 - R1-5 [Minor] UNC paths reach stat() (SMB) → FIX NOW: reject paths starting with "\\\\" or "//" (D15 "local"), plus a test.
 - R1-6 [Minor] an orphan folder (reference.wav without voice.json) can't be deleted → FIX NOW: delete removes any well-formed v_xxxxxxxx folder under voices/.
 - R1-7 [Nit] defaults.md is missing the input-duration cap, the 60 s ffmpeg timeout and the preview language keys → FIX NOW.
 - R1-8 [Nit] about −18.8 LUFS from loudnorm's dynamic mode on high-LRA input → FIX NOW (doc only): document the tolerance the tests use.
 - R1-9 [Nit] private cross-module imports (_rmtree, _is_safe_id_segment) → FIX NOW: make them public (no underscore) where they live; no new module.
 - NOTE → T05.3/T05.5: the book-language → model-language mapping must pass Kokoro's exact codes (en-us/en-gb), not "en".
Round 2 → the same Opus Reviewer.

### E-0216 · 2026-12-19 (Asia/Colombo) · T05.1 · REVIEW-PROMPT (round 2)
Context: T05.1 Builder round-2 handoff. PR #31 head c133373: one new commit on a0637bc, 11 files (+821/−159); contains master 138aa1e; mergeable clean; CI is all success on both OSes (the Builder reports 549 core tests passed with 0 skipped on both OSes; 18/18 voice tests).
 - The Orchestrator read load_usable_profile (library.py:720): it reads the raw JSON first. When spec.kind == "clone" and design_source is None, consent must be a dict with granted is True, else INVALID_PARAMS. Then it validates the model. Matches E-0215.
 - Scope note for the Reviewer: R1-2 added optional parameters bundled_models_dir / adapter_versions to catalog.client.get_catalog / annotate_catalog / _is_revision_installed (shared code, outside voices/). submit_preview passes a private `_installed` keyword into preview_voice. Both need checking.
Decision: round-2 prompt to the SAME Opus Reviewer.

### E-0217 · 2026-12-19 (Asia/Colombo) · T05.1 · VERDICT
Context: Reviewer (same Opus session) round 2 on PR #31 @c133373: APPROVED, with 1 Minor + 1 Nit.
 - The Reviewer's 2 local failures (test_golden_text, test_imports) came from its venv (no editable install, no spaCy); CI is green.
 - Probes: every consent hand-edit is refused (null, missing, false, "true", "yes"); a junk design_source → corrupt (no bypass); the 2 GiB sparse file rejected without a copy; UNC variants incl. \\?\ and \\.\pipe rejected (\\?\C: is a safe false positive); orphan delete works and a symlink is refused (the junction check could not be tested on Linux); no old private names remain; the get_catalog additions are keyword-only with defaults.
 - R1-1…R1-9 all fixed. load_usable_profile is the only profile read on the synthesis path.
Findings and decisions:
 - R2-1 [Minor] the design_source exemption is self-attested: a well-formed design_source + consent: null on a real recording passes. That is acceptable for T05.1, since consent is a user attestation and VoiceCreateParams has no design_source field, so only hand-editing can set it → CARRY to T05.2: tie the exemption to the server-side design job (voices.create sets design_source only from that job, never from client params), and require reference_sha256 to match the stored reference.wav.
 - R2-2 [Nit] add a comment on preview_voice's private _installed keyword → CARRY to the next task touching voices/library.py (T05.2).
Decision: told the owner to merge PR #31 (normal merge; CI green on c133373, 13/13 success). The T03.8 manager carries are still pending (manager.py untouched). After the merge, T05.2 and T05.3 are available (T05.3 also needs T02.7, already merged).

### E-0218 · 2026-12-19 (Asia/Colombo) · T05.1 + T04.3 + T06.2 · MERGED + TASK-ASSIGNED + CORRECTION
Context: Owner: "Merged 31. gimme prompts for T04.3 and T06.2."
 - master is now 4ef48da = "Merge pull request #31 from Guna210/task/T05.1-voice-library" (normal merge). T05.1 DONE. No open PRs.
 - Available: T04.3, T06.2, T05.2, T05.3.
CORRECTION to E-0217: CI on c133373 had 12/12 check-runs success, not "13/13".
Checked on master: there is no core/skald_core/cli.py and no CONTRIBUTING.md; selftest/ has passages/ and thresholds.json; packs/torch-cu12-smoke has check.py and locks; the core emits job.progress / job.log / job.finished.
Builders: any strong non-Opus agent; Reviewers will be fresh Opus for both (T04.3: packs/GPU/notebook safety; T06.2: process management and security).
Decisions in the prompts:
 - T04.3:
   - `python -m skald_core.cli selftest` reuses verify/intelligibility (with the lazy whisper import kept; the guard tests still pass).
   - The CUDA smoke pack has no model, so the selftest takes `--packs <name…>`: install exactly as the app does, run the pack's check, record install time, torch/CUDA versions and the device. PASS = CUDA visible on GPU runs.
   - `all-gpu` with no GPU models in the catalog gives an empty set plus a clear message, not an error.
   - Kokoro runs on CPU even in Colab.
   - Peak VRAM is reported by the worker (torch.cuda.max_memory_allocated) where torch exists; null for Kokoro.
   - The notebook bootstraps with scripts/setup.sh (core venv incl. [dev]) + fetch_deps.py, never Colab's preinstalled torch. No Drive, no tokens, outputs cleared; CI validates the JSON and the cleared outputs.
   - CONTRIBUTING.md with an Open in Colab badge for Guna210/Skald master and the Kaggle alternative.
   - The T03.8 carries apply if manager.py is touched.
   - After the PR, the owner runs the notebook on a Colab T4 (Kokoro + torch-cu12-smoke) and pastes the report.
 - T06.2:
   - core.ts per the spec;
   - the dev command is core/.venv python -m skald_core (no args = the stdio server);
   - env per F1/E-0119;
   - stderr → <logs>/core.log with a simple size cap;
   - spawn with windowsHide; on quit, system.shutdown then kill the whole process tree after 3 s (Windows taskkill /T /F; POSIX process group), so workers are not orphaned; no new npm dependency;
   - powerSaveBlocker tracks job ids returned by `render.*` method calls, released on job.finished or a core crash.
   - Carries:
     - T06.1 R1-5: setPermissionRequestHandler deny-by-default + a will-attach-webview block;
     - T06.1 R2-1: only top-level user navigation and window.open may call openExternal; will-redirect and subframe will-frame-navigate are block-only; decide and test main-frame will-frame-navigate.
   - Nothing is exposed to the renderer yet (T06.3).
   - The owner's Windows check after the PR: the app starts, the core log shows system.info, and killing python.exe gives exactly one restart.
 - Both PRs append to Appendix 3, so whichever merges second gets a rebase-only prompt.

### E-0220 · 2026-12-23 (Asia/Colombo) · T04.3 · FIX-PROMPT (O-1) + OWNER-ACTION (GPU self-test)
Context: T04.3 Builder handoff, round 1 (AGENT: Antigravity). PR #34 (Guna210/Skald) head 22743ec: 4 commits, 17 files.
 - Contents: skald_core/cli.py selftest; selftest/selftest.ipynb; CONTRIBUTING.md; a notebook check test; the worker protocol reads peak VRAM via sys.modules torch (no import); the smoke check.py reports cuda; use_cache=False in get_catalog/install_model; setup.sh/.ps1 skip the Node check when SKALD_SKIP_APP=1 (so Colab can bootstrap without Node).
 - The local CPU Kokoro selftest PASSED for all 7 languages (worst hi 0.2793/0.46); the cpu smoke pack PASSED. manager.py untouched (T03.8 carries still pending).
 - The owner reported "CI failed".
Diagnosis (Windows core job log, job 157959043403): 1 failed, 556 passed. FAILED tests/test_cli_selftest.py::test_selftest_packs_cpu_and_cuda_smoke: the pack install was refused, "Pack path exceeds 150 characters on Windows (162 characters)", because the test builds storage under pytest's deep tmp_path. This is the B5 150-character guard working as designed; the TEST is wrong, not the product. The "lockfile(s) out of date" line in the log is the expected output of test_check_mode_lf_normalises_and_detects_drift (ok). Linux core, worker and app are green on both OSes.
Decision: pre-review fix O-1 (not a Reviewer round):
 - use test_packs.py's existing short_tmp fixture (core/tests/test_packs.py:183), moved to conftest.py so both test files share it, for every pack-installing CLI test;
 - no product change and no relaxing of the 150-character guard;
 - report green CI on both OSes.
In parallel: the owner's Colab T4 run on branch task/T04.3-selftest-notebook (notebook cell 1 has REPO_URL, BRANCH="master", MODELS=["kokoro"], PACKS=["torch-cu12-smoke"]; set BRANCH to the task branch). O-1 is test-only, so the run stays valid.
Also open: PR #33 (T06.2) at 6721d07; its handoff has not been pasted yet.

### E-0221 · 2026-12-23 (Asia/Colombo) · — · CORRECTION
E-0219 was skipped by mistake: the entry after E-0218 was numbered E-0220. No entry E-0219 exists; nothing is missing. Numbering continues from E-0221 (same pattern as E-0185/E-0187).

### E-0222 · 2026-12-23 (Asia/Colombo) · T04.3 · GPU-RUN (failed at setup) + FIX-PROMPT (O-2)
Context: the owner ran selftest.ipynb on Colab (branch task/T04.3-selftest-notebook @ 22743ec). Cell 2 failed: CalledProcessError, `bash scripts/setup.sh` exit status 1. The traceback shows the Colab kernel is /usr/lib/python3.13.
Diagnosis (from the branch code):
 - setup.sh requires a Python 3.12.x on PATH (python3.12/python3/python) and exits 1 otherwise. Colab ships only 3.13, so the notebook can't bootstrap.
 - The notebook runs setup.sh BEFORE fetch_deps.py, although fetch_deps provides our pinned python-build-standalone 3.12.16 (deps.lock "python"), and C3.6 says the notebook fetches the pinned binaries first.
 - setup.sh's stderr isn't shown in the Colab cell (the subprocess inherits the kernel's fds), so the owner saw only the traceback, not the "Python 3.12.x was not found" message.
Decision: pre-review fix O-2, combined with O-1:
 - cell 2 runs `python3 -I scripts/fetch_deps.py` first with the runtime's own Python (fetch_deps is stdlib-only; it must work on 3.13);
 - then prepend the vendored python's bin dir to PATH in clean_env, so setup.sh finds python3.12, and run setup.sh;
 - every subprocess in the notebook streams its combined stdout/stderr into the cell (the helper pattern from cell 3);
 - no Colab-preinstalled torch, no apt/uv python installs, no change to setup.sh's 3.12 requirement;
 - add a test/check that the notebook calls fetch_deps before setup.sh.
The owner re-runs Colab after the Builder pushes (O-2 touches the notebook, so the earlier run is void).

### E-0223 · 2026-12-23 (Asia/Colombo) · T04.3 · NOTE
Context: the T04.3 Builder's O-1 report (sent before the Colab failure reached it). PR #34 head 27868cc:
 - e9fddf4 moves short_tmp unchanged into conftest.py and uses it;
 - 27868cc fixes a second Windows-only test issue exposed after the path guard passed: the fake vendor python.exe was b"fake", so the venv launcher exited 101; the test now copies/symlinks the real interpreter, like test_packs.py.
 - Test-only. CI run 51263618021 is all success on both OSes (verified: check-runs on 27868cc all success).
Owner asked whether to send the O-2 Colab fix now → yes; O-2 (E-0222) is still needed and builds on 27868cc.

### E-0224 · 2026-12-23 (Asia/Colombo) · T04.3 · OWNER-ACTION (Colab re-run)
Context: T04.3 O-1 + O-2 report. PR #34 head f66e49c; mergeable clean; check-runs 12/12 success (verified).
 - O-2 (notebook + test only; setup.sh unchanged):
   - one streaming run_step helper (stdout+stderr into the cell; the error names the step and exit code); no subprocess.run left;
   - cell 2 order: clone → `python3 -I scripts/fetch_deps.py` → assert vendor/python/linux64/bin/python3.12 and prepend it to PATH → setup.sh → assert the venv is Python 3.12.16;
   - notebook test assertions on the order, with negative tests.
 - The Builder simulated a 3.13-only PATH locally: fetch_deps ran, setup.sh created the venv on the vendored 3.12.16.
 - The Orchestrator read cell 2 from the branch: it matches, and outputs are cleared.
Decision: the owner re-runs Colab on branch task/T04.3-selftest-notebook, re-opening the notebook from GitHub so the new version loads. Then the Reviewer (fresh Opus) with the report.

### E-0225 · 2026-12-23 (Asia/Colombo) · T04.3 · GPU-RUN (PASSED) + REVIEW-PROMPT
Context: the owner's Colab T4 run of selftest.ipynb on task/T04.3-selftest-notebook @ f66e49c (report generated 2026-12-23T08:05:45Z).
Environment: Tesla T4, driver 580.82.07, CUDA 12.6, Python 3.12.16 (vendored), PyTorch 2.14.1+cu126 (from our hash-locked pack, not Colab's), ONNX Runtime 1.32.0; 2 logical cores, 12.67 GB RAM.
Results — Overall PASS (2/2):
 - torch-cu12-smoke (pack cu12): device cuda:0, install 88.05 s, torch=2.14.1+cu126 cuda=12.6 → PASS. This is the first real GPU-pack install, and it proves the B5 GPU path on a T4.
 - kokoro/v1.0 (cpu): install 2.46 s, load 2.68 s, RTF 0.93 (Colab's 2-core CPU; 0.36 locally on 4 cores) → PASS. WER: en-us 0, en-gb 0, es 0.1099, fr 0.1237, hi 0.2883 (worst), it 0.1644, pt-br 0.0706, all under the E-0207 thresholds; duration ratio 1.00; QC PASS.
 - Audio players were shown in the notebook.
Decision: the T04.3 acceptance criterion "the notebook runs end to end on a Colab T4 with Kokoro and the CUDA smoke pack" is MET. Reviewer prompt to a fresh Claude Opus with the GPU report.

### E-0226 · 2026-12-23 (Asia/Colombo) · T04.3 · VERDICT + FIX-PROMPT
Context: Reviewer (fresh Claude Opus) round 1 on PR #34 @f66e49c: CHANGES REQUESTED, with 2 Major, 4 Minor and 2 Nit.
 - The Reviewer ran setup, core 557 / worker 51 / scripts 18 / make_locks --check, and a local `selftest --models kokoro --packs torch-cpu-smoke`: PASS 2/2 (worst hi 0.3153).
 - Notebook safety, lazy imports, the unchanged default use_cache, protocol.py not importing torch, lockfiles and the setup.sh/.ps1 skip: no findings.
Findings and decisions:
 - R1-1 [Major] a GPU checkpoint that doesn't fit silently runs on CPU and can PASS (probe: T4 15360 MiB with a model needing 16 GB → device cpu, overall PASS) → FIX NOW: if model.hardware.cuda is set, hw.gpus is non-empty and the chosen device is cpu, record a failure with the fit reason; Kokoro (cuda: null) is unaffected; plus a test.
 - R1-2 [Major] nothing installs the skald_worker wheel into a pack (B5 step 3), so every real adapter pack (no check.py) fails at stage check with "No module named skald_worker". The installer.py side predates this PR (the T03.6/T03.7 seam) → DEFER, as the Reviewer offered, as an explicit T04.4 PREREQUISITE:
   - a single function locates the skald_worker wheel (dev: build it from ./worker into .cache with the venv's pip/uv; production: the bundled resource, finalised at T09.x);
   - models/installer.py passes worker_wheel to PackManager for model packs;
   - the selftest CLI uses the same path;
   - a test with a fake pack without check.py.
   The Builder records the deferral in Appendix 3. T04.3 keeps its smoke-pack + Kokoro scope, so the Colab run stays valid.
 - R1-3 [Minor] no test that main() returns non-zero on a failing report → FIX NOW.
 - R1-4 [Minor] the use_cache threading is untested (submit_model_install is mocked) → FIX NOW: a test where a cached catalog exists and --catalog <path> wins.
 - R1-5 [Minor] environment.cuda mixes the driver CUDA and the torch build CUDA → FIX NOW: environment.driver_cuda (nvidia-smi) and per-target torch / torch_cuda (from the pack check); update report.md.
 - R1-6 [Minor] _bundled_dest_dir duplicates verify/intelligibility.py → FIX NOW: one shared helper.
 - R1-7 [Nit] the unescaped "|" in Appendix 3 "<ids|all-gpu>" breaks the table row; the Appendix 3 notebook row and CONTRIBUTING.md:21 still say setup.sh before fetch_deps → FIX NOW (docs only).
 - R1-8 [Nit] document the per-passage report keys; "except (SkaldError, Exception)" → "except Exception" → FIX NOW.
 - NOTE for T04.4: a checkpoint with no thresholds.json entry fails before synthesis, so the first GPU run needs placeholder thresholds committed (then replaced from the first run + margin, C3.5). Put it in the T04.4 prompt.
The notebook must NOT change in round 2, so no Colab re-run (R1-1/R1-5 are CLI-only; the smoke + Kokoro results are unaffected). Round 2 → the same Opus Reviewer.

### E-0227 · 2026-12-23 (Asia/Colombo) · T04.3 · REVIEW-PROMPT (round 2)
Context: T04.3 Builder round-2 handoff. PR #34 head 63298c7: one commit on f66e49c, 6 files (+307/−119); contains master 4ef48da; mergeable clean; check-runs 12/12 success.
 - selftest.ipynb is byte-identical to f66e49c (git diff --quiet, verified), so the owner's Colab run (E-0225) stays valid. The Builder's handoff still lists "GPU SELF-TEST NEEDED": that is already satisfied by E-0225, so no re-run.
 - Fixes:
   - R1-1: a cuda-capable model on a GPU host whose chosen device is cpu → FAILED with fit_reason, plus the exact probe test;
   - R1-3: main() exit-code test;
   - R1-4: an unmocked cached-catalog-vs---catalog test;
   - R1-5: environment.driver_cuda, per-target torch/torch_cuda, the report.md columns;
   - R1-6: default_bundled_dest_dir in models/bundled.py, shared;
   - R1-7: Appendix 3 pipe escaped, the order fixed in Appendix 3 and CONTRIBUTING.md;
   - R1-8: docstring keys, except Exception.
   - R1-2: deferral row added.
Decision: round-2 prompt to the SAME Opus Reviewer.

### E-0228 · 2026-12-23 (Asia/Colombo) · T04.3 · VERDICT
Context: Reviewer (same Opus session) round 2 on PR #34 @63298c7: APPROVED, with 1 Minor + 2 Nits.
 - core 559 passed, worker 51; selftest kokoro + cpu smoke PASS; the R1-1 probe now fails correctly with not_enough_vram;
 - mutations: removing use_cache in installer.py or cli.py, or making main() return 0, are each caught;
 - the notebook is unchanged and reads only unchanged keys; CI 12/12.
Findings and decisions (all → T04.4, together with the R1-2 prerequisite):
 - R2-1 [Minor] a cuda-only model (no cpu tier) on a host with NO detected GPU runs on CPU and passes, with no reason. Fix: if (hw.gpus or model.hardware.cpu is None) and device == "cpu" → FAILED, needs_nvidia_gpu; plus a test.
 - R2-2 [Nit] a dead "torch_cuda" branch (HelloResult has no such field) → call _cuda_from_torch_version directly.
 - R2-3 [Nit] a failed pack's multi-line reasons go into a report.md table cell → put "failed" in the cell (the reasons are already under Failures).
Decision: told the owner to merge PR #34 (normal merge; CI green; the GPU self-test passed, E-0225). After the merge: T04.4–T04.7 unlocked; T04.4 has the prerequisites listed in STATE. PR #33 (T06.2) will probably need a rebase (Appendix 3).

### E-0229 · 2026-12-23 (Asia/Colombo) · T04.3 + T06.2 · MERGED + FIX-PROMPT (rebase)
Context: Owner: "Merged #34". master is now 41e0130 = "Merge pull request #34 from Guna210/task/T04.3-selftest-notebook" (normal merge). T04.3 DONE → T04.4–T04.7 unlocked (T04.4 carries the E-0226/E-0228 prerequisites).
T06.2 Builder handoff, round 1 (AGENT: Gemini/Antigravity). PR #33 head 6721d07: 3 commits, 9 files (+1681/−20), app/ + SPEC only; CI green on the old base 9e34144…4ef48da.
 - core.ts (810 lines): CoreProcessManager, resolveCoreCommand, buildCoreEnv, RotatingLogWriter (appendFileSync, 5 MiB → core.log.1), killProcessTree (taskkill /T /F with windowsHide; POSIX detached + kill(-pid)), RenderPowerSaveGuard (with a bounded early-finished set of 256).
 - permissions.ts: deny-by-default handlers; will-attach-webview blocked; will-redirect and will-frame-navigate (incl. isMainFrame true) block-only.
 - app.log in <userData>/logs, plus stderr, never stdout. 46 tests, including a real dev-core system.info test that skips when core/.venv is absent (as in CI's app job).
 - No new npm dependencies.
Check: PR #33 is behind master 41e0130 and CONFLICTS in SPEC.md only (the Part D ticks and the Appendix 3 rows from T04.3).
Decision: rebase-only prompt: keep both sides (master's T04.3 rows, then the T06.2 rows; both ticks); force-with-lease; report. Then a fresh Opus Reviewer, plus the owner's Windows check. The laptop needs core/.venv for the dev core, so the owner steps include scripts/setup.ps1 (Python 3.12 required; if it's missing, the owner tells the Orchestrator before installing anything, C4.1/CLEANUP.md).

### E-0230 · 2026-12-23 (Asia/Colombo) · T06.2 · REVIEW-PROMPT + OWNER-ACTION
Context: T06.2 rebase report. PR #33 head 1f68d52, which contains master 41e0130; mergeable clean; check-runs 12/12 success.
Verified:
 - range-diff: commits 1–2 identical; commit 3 changed only in SPEC.md;
 - app/ is byte-identical between 6721d07 and 1f68d52;
 - SPEC: T04.3 and T06.2 both ticked (the T06.2 tick was missing in 6721d07 and was added in the rebase; noted, harmless); +4 Appendix 3 rows.
Decision:
 - Reviewer prompt to a fresh Claude Opus (the Builder was Gemini/Antigravity). FOCUS: process lifecycle (crash/restart/60 s rule, shutdown tree-kill on both OSes, no orphan workers), stdout framing, timeouts, env (F1), log rotation, the powerSaveBlocker, the security carries (permissions deny-by-default, webview, block-only redirect/frame navigation), and nothing exposed to the renderer.
 - The owner's Windows check, in parallel:
   - in PowerShell: switch to the branch, then scripts/setup.ps1 (needs Python 3.12 as `python` or `py -3.12`; if it's missing, STOP and ask — a global install goes in CLEANUP.md), then dev-env.ps1, then npm --prefix app run dev;
   - check .cache\devdata\logs\app.log ("core system.info") and core.log;
   - kill the core python.exe from a second PowerShell (a CIM filter on a CommandLine matching skald_core) → exactly one restart.

### E-0231 · 2026-12-24 (Asia/Colombo) · T06.2 · OWNER-ACTION (global install request)
Context: the owner's Windows check stopped at scripts/setup.ps1: "Python 3.12.x was not found on PATH or via the py launcher." The laptop has no Python 3.12 (not as python, not as py -3.12).
Decision: ask the owner to install Python 3.12 — the global prerequisite already listed in SPEC C4.1 and CLEANUP.md ("Python 3.12.x, python.org installer on Windows, ~0.15 GB, remove via Apps & features"), so no new CLEANUP.md entry is needed.
 - Recommended: python.org's last 3.12 Windows installer, 3.12.10 64-bit (later 3.12.x are security source-only releases). Tick "Add python.exe to PATH".
 - Then a NEW PowerShell window (so PATH updates), `python --version` = 3.12.10, and re-run setup.ps1 and the rest of the E-0230 steps.
 - The core venv gets 3.12.10 on the laptop; the frozen/packaged app later uses the bundled 3.12.16 (no impact).
Waiting on the owner's go-ahead and result.

### E-0232 · 2026-12-24 (Asia/Colombo) · T06.2 · DECISION (supersedes E-0231)
Context: before installing anything, the owner reported `python --version` = Python 3.14.4 already on the laptop and asked whether that works.
Answer: no for the core venv. core/pyproject requires >=3.12,<3.13, and the pinned wheels (onnxruntime, spaCy stack, etc.) and the packs target 3.12.
Decision: NO global Python 3.12 install. Use the project's own pinned python-build-standalone 3.12.16 instead, exactly as the Colab fix did (E-0222):
 - `python -I scripts\fetch_deps.py` (runs on 3.14; stdlib only) puts it in vendor\python\win64\python.exe;
 - prepend that folder to PATH for that PowerShell window only;
 - run setup.ps1, which then finds python 3.12 and builds core\.venv;
 - later sessions don't need it on PATH (dev-env and the app use core\.venv).
Python 3.14 stays untouched, and nothing new is installed outside the project, so CLEANUP.md is unchanged. E-0231's install request is withdrawn.
Follow-up idea (not now): setup.ps1/setup.sh could fall back to vendor\python automatically → candidate small chore; record it if it comes up again.

### E-0233 · 2026-12-24 (Asia/Colombo) · T06.2 · OWNER-ACTION (Windows check, mostly passed)
Context: the owner ran the T06.2 Windows check on the laptop (after bootstrapping core\.venv with the vendored 3.12.16, E-0232):
 - app.log line 1, 05:29:04Z: `core system.info: {"core":"0.1.0","python":"3.12.16","lxml":"6.1.3","pydantic":"2.14.3","numpy":"2.5.4","ffmpeg":"ffmpeg version n9.0.2-57-gd838f9f9ae-20261112 …"}`, so the acceptance "system.info from main returns versions" is MET on Windows.
 - After the owner force-killed the core python.exe (CIM filter on skald_core): app.log line 3, 05:30:26Z: `[ERROR] core.crashed: core exited with code 4294967295 (restarting once)`. (4294967295 = Stop-Process -Force exit code -1 as unsigned; expected.)
Pending: confirm the restarted core is actually running (a skald_core python.exe present again / a second "server started" in core.log). One command was asked of the owner. Then the owner closes the app and switches back to master.

### E-0234 · 2026-12-24 (Asia/Colombo) · T06.2 · OWNER-ACTION (passed) + VERDICT + FIX-PROMPT
Context:
 - Owner: after the forced kill, the skald_core python.exe process ids "were there" (not copied). With app.log "restarting once" (E-0233), the T06.2 Windows acceptance "killing the core by hand triggers one restart" is MET on round-1 code.
 - Reviewer (fresh Claude Opus) round 1 on PR #33 @1f68d52: CHANGES REQUESTED, with 1 Blocker, 4 Minor and 2 Nit.
   - Verified: 46/46 tests including the real dev core and the live POSIX tree kill; a real Electron xvfb run (system.info; kill -9 → exactly one restart; SIGTERM quit leaves no core);
   - restart logic, 60 s window, process group reach, env/F1, logs, permissions deny, webview blocked;
   - nothing from T06.3; no new dependencies; no stdout writes.
Findings and decisions:
 - R1-1 [Blocker] navigation.ts:93-99: preventDefault in will-frame-navigate cancels before will-navigate fires, so clicking an external link opens NOTHING (proved in real Electron; master works). Neither event can tell a user click from a script navigation. My R2-1 instruction ("decide main-frame will-frame-navigate; recommend block-only") caused it → FIX NOW with option (a):
   - ALL in-window navigation (will-navigate, will-frame-navigate, will-redirect) is block-only and never calls openExternal;
   - the ONLY way to open the system browser is window.open / target="_blank" → setWindowOpenHandler: deny + openExternal for allowlisted https URLs;
   - record the renderer link convention in SPEC (Appendix 3, plus a note for T06.4: external links must use target="_blank" through a shared ExternalLink component);
   - fix the R2-1 Appendix 3 row;
   - replace the fake-webContents test with one modelling that a prevented will-frame-navigate suppresses will-navigate; keep tests that window.open of an allowlisted URL calls openExternal and that others don't.
 - R1-2 [Minor] a second quit during shutdown exits before the 3 s tree kill → FIX: keep preventDefault until shutdown completes (idempotent; one shutdown promise).
 - R1-3 [Minor] every render.* result with a job_id starts the sleep blocker → FIX: track only render.start, render.resume and render.rerender (the job methods in B8); update the Appendix 3 rule.
 - R1-4 [Minor] framing is quadratic in line size (50 MB → 12 s) → FIX: search only the new chunk for "\n" and join the pieces once per line.
 - R1-5 [Minor] a non-zero taskkill exit is ignored and taskkill is unbounded → FIX: on a non-zero exit, fall back to killFn(pid); bound the wait (for example 5 s); state reflects reality.
 - R1-6 [Nit] a synchronous spawn() throw escapes → FIX: try/catch, treated as a failed start/crash.
 - R1-7 [Nit] the old process group isn't reaped after a crash → FIX: on an unexpected exit, kill the old tree (POSIX kill(-oldPid); Windows taskkill /T on the old pid, best effort).
 - NOTE → T06.4+: deny-all permission checks block navigator.clipboard.writeText; a copy button needs an explicit, narrow exception.
After the fix: a short owner Windows re-check (dev run → system.info; end the core → one restart; again within 60 s → "staying down"; close the app → no skald_core python.exe left). Round 2 → the same Opus Reviewer.

### E-0235 · 2026-12-24 (Asia/Colombo) · T06.2 · REVIEW-PROMPT (round 2) + OWNER-ACTION (Windows re-check)
Context: T06.2 Builder round-2 handoff. PR #33 head 0b0627a: one commit on 1f68d52, 7 files (+680/−201); contains master 41e0130; mergeable clean; check-runs 12/12 success (verified). 54 tests.
 - The Orchestrator read navigation.ts on the branch: setWindowOpenHandler is the only openExternal caller (via openAllowedExternalUrl); will-navigate, will-frame-navigate and will-redirect go to blockExternalNavigation.
 - Builder additions:
   - exported attachBeforeQuitShutdown, LineFramer and DEFAULT_TASKKILL_TIMEOUT_MS;
   - core.crashed is emitted before the restart spawn;
   - taskkill exit 128 / ESRCH count as success; termination that can't be confirmed → state "failed" with lastError.
Decision:
 - round-2 prompt to the SAME Opus Reviewer;
 - owner Windows re-check in parallel: git pull the branch (normal push); dev run; app.log system.info; end the core → "restarting once"; again within 60 s → "staying down"; restart the app, close the window → no skald_core python.exe.

### E-0236 · 2026-12-24 (Asia/Colombo) · T06.2 · VERDICT + NOTE
Context:
 - The owner's Windows re-check, step (b): the two kills were at 07:20:49 and 07:22:02 (73 s apart > 60 s), so both logged "restarting once". That is correct per the rule; the owner was asked to repeat (b) with kills 5 s apart (a loop command).
 - Reviewer (same Opus session) round 2 on PR #33 @0b0627a: APPROVED, with 4 Nits.
   - 54/54 ×6 runs; CI 12/12.
   - The real Electron 45 probe: a plain link click and a.click do nothing; target=_blank / window.open of an allowlisted URL open exactly once; non-allowlisted and location.href do nothing; reload works.
   - Hung-core (SIGSTOP) quits exit after about 3 s with the core gone; "failed" state still quits; the spawn-throw budget isn't double-counted.
Findings and decisions:
 - R2-1 [Nit] Linux: a second SIGTERM within 3 s kills main at once and a hung core survives (Electron's own signal handling; the Reviewer's attempted fix didn't help) → ACCEPTED as a known limit.
 - R2-2 [Nit] render.resume on an already finished job could start the blocker with no release → CARRY to T05.5 (the task that adds render.resume): track it only when the returned status is running, or drop resume from RENDER_JOB_METHODS.
 - R2-3 [Nit] the R1-7 reap on win32 can't find the orphans of an exited PID, with a tiny PID-reuse risk → CARRY to the next task touching core.ts (T06.3): skip the reap on win32.
 - R2-4 [Nit] core.crashed is emitted before spawnChild(); a listener calling shutdown() would still be followed by a spawn → CARRY to T06.3: guard with `if (restarting && !this.shuttingDown)`.
Merge waits on the owner's Windows re-check (b) "staying down" and (c) no core left after quit.

### E-0237 · 2026-12-24 (Asia/Colombo) · T06.2 · DECISION
Context: Owner asked whether the rest of the Windows re-check is needed.
Decision:
 - Step (b) ("staying down" after 2 kills within 60 s) is WAIVED. It is OS-independent timer logic, covered by tests that run on windows-latest CI; the Windows-specific part (detecting a killed core and restarting) was already proven on the laptop twice (05:30, 07:20 and 07:22 restarts).
 - Step (c) (no skald_core python.exe left after a normal quit) is RECOMMENDED, about 1 minute: the Windows taskkill /T tree kill is mocked in CI and has never run on a real Windows machine. If the owner skips it, merge is still acceptable, and any leftover-process problem would surface in later manual app checks (T06.3/T06.4); the Orchestrator accepts that risk.

### E-0238 · 2026-12-24 (Asia/Colombo) · T06.2 · DECISION
Context: the owner chose to merge without step (c) ("if the app ever leaves the engine running, it would show up in later checks right?").
Decision: confirmed. Merge PR #33 now (normal merge; CI 12/12 on 0b0627a; Reviewer APPROVED E-0236). Carry to the next owner Windows app check (T06.3/T06.4): after closing the app, confirm no skald_core python.exe is left running (the real-Windows taskkill /T path is still unverified).

### E-0239 · 2026-12-24 (Asia/Colombo) · T06.2 · MERGED + NOTE
Context: Owner: "Merged #33. Can you list me the available tasks". master is now b8d8a36 = "Merge pull request #33 from Guna210/task/T06.2-core-process-manager" (normal merge). T06.2 DONE. No open PRs.
Available by the Depends-on fields (checked against Part D on master): T04.4, T04.5, T04.6, T04.7, T05.2, T05.3, T06.3, T06.4.
 - T06.4 has been available since T06.1, but it is gated on the owner's Liquid Glass input (E-0165: phone screenshots + a small glass spike first).
 - T04.4–T04.6 each need an owner Colab run; T04.7 needs the owner's licence reading (non-commercial).
Recommendation given: T05.3 + T06.3 in parallel (no owner steps; T05.3 → T05.4 → render path to M1; T06.3 → T06.6 and the T07 screens), then T04.4 (first GPU model) when the owner has time for Colab.

### E-0240 · 2026-12-24 (Asia/Colombo) · T04.4 + T04.5 · TASK-ASSIGNED
Context: Owner: "gimme T04.4 and T04.5 I'll give T04.5 to Opus." master b8d8a36; no open PRs; catalog has only kokoro; make_locks PYTORCH_INDEX_ALLOWLIST = {torch, triton}; the catalog schema has no shared-file concept.
Builders and Reviewers:
 - T04.4: Builder non-Opus (Antigravity) → Reviewer a fresh Opus.
 - T04.5: Builder Opus (the owner's choice; [STRONG MODEL]) → Reviewer must NOT be Opus → a fresh Claude on a different model (Fable if the owner has it, else Sonnet).
 - Owner reminder (E-0069): a non-Claude Builder's cloud environment needs download.pytorch.org, download-r2.pytorch.org and huggingface.co reachable; Claude cloud sessions already reached PyTorch during T03.4.
Decisions in the prompts (the Builders record them in Appendix 3):
 - COORDINATION:
   - T04.4 owns the T04.3 R1-2 prerequisite (worker wheel → model packs; the selftest uses the same path) plus T04.3 R2-1/R2-2/R2-3, as its FIRST commits;
   - T04.5 must NOT implement them. T04.5's Colab run waits until T04.4's PR has merged and T04.5 has rebased onto it;
   - T04.4 owns any make_locks allowlist change (e.g. torchaudio, with a justification). If T04.5 also needs one, it makes the identical change and expects a rebase;
   - both add catalog entries, CHANGELOG lines, thresholds and Appendix 3 rows, so the second to merge gets a rebase prompt.
 - THRESHOLDS for GPU checkpoints:
   - commit entries flagged `"provisional": true` with no max_error_rate;
   - the selftest shows such rows as PROVISIONAL (measured, not passed), and the overall result says "PROVISIONAL — thresholds pending";
   - after the owner's first Colab run, the Orchestrator approves real values (first run + margin, C3.5, the E-0207 formula; N=5 seeds on Colab if time allows, otherwise N=3) and the Builder records them in a fix round;
   - CPU checkpoints (Chatterbox Nano) are measured by the Builder itself, N=5.
 - LANGUAGES: V4 runs only where selftest/passages exist (en-us, en-gb, es, fr, hi, it, pt-br ∩ the model's languages); the other supported languages are listed as "not yet verified" in the model card; no new passages in these tasks.
 - D13: prefer safetensors; any .pt/.pth/.bin pickle needs weights_only=True and an approved exception (ask first).
 - Upstream reality check: if a checkpoint, parameter or package named in SPEC doesn't exist upstream as described (e.g. Chatterbox Multilingual V3 / t3_model="v3", Nano; the Qwen3-TTS checkpoint names), STOP and ask with what exists.
 - T04.5: if the catalog can't express the shared Qwen3-TTS-Tokenizer-12Hz without duplicating its files per checkpoint, STOP and ask with options (a schema change is a catalog decision). Use the CPU lock only if 0.6B on CPU is measured usable (RTF ≤ about 3); otherwise CUDA-only, recorded. T4 has no bf16, so dtype auto → float16 on T4; verify Qwen is stable in fp16, else record the fallback.

### E-0241 · 2026-12-24 (Asia/Colombo) · T04.5 + T04.4 · QUESTION + ANSWER
Context: T04.5 Builder (Opus) Q1–Q4 (blocked).
 - Upstream check: all 5 Qwen/Qwen3-TTS-12Hz-* checkpoints + the Tokenizer-12Hz exist; Apache-2.0, not gated, safetensors only. qwen-tts 0.1.1. Commits: 0.6B-CustomVoice 85e237c1, 0.6B-Base 5d83992, 1.7B-CustomVoice 0c0e305, 1.7B-VoiceDesign 5ecdb67, 1.7B-Base fd4b254, Tokenizer 7dd38ad.
 - Measured: 0.6B CV on CPU RTF 6.2–7.0 (4 vCPU, fp32, 5.8 GB RAM).
Decisions:
 - Q1 (shared tokenizer): (a) — pin each checkpoint repo as shipped (speech_tokenizer/ inside each; byte-identical); no schema change; the separate Tokenizer-12Hz repo is not pinned. Cost: up to 2.73 GB of duplicates if all 5 are installed (18.6 GB total). FOLLOW-UP (b): the installer hard-links already-installed files with the same SHA-256 (same volume) → carry to the next task touching models/installer.py after T04.4 (candidate: T04.6 or T07.2); recorded in STATE.
 - Q2 (per-checkpoint hardware + "pending"): (a) — an optional checkpoint-level `hardware` overriding the model's; cuda.min_vram_gb may be null = "not measured" (fit skips only the VRAM test; `validate --release` rejects null). OWNER: T04.4 (it merges first and needs "pending" for its own GPU checkpoints, and Nano vs the GPU checkpoints). T04.5 uses it after rebasing. Also in T04.4: reference_cps is optional when "provisional": true. Addendum sent to the T04.4 Builder.
 - Q3 (per-checkpoint capabilities): (a), owned by T04.5 — optional `capabilities` in the worker.load response and on catalog checkpoints, defaulting to the family's; the contract suite and voices.create use the checkpoint's list; B4/B6 updated. Kokoro and Chatterbox are unaffected.
 - Q4 (V4 for Base/VoiceDesign): (a), owned by T04.5, after the rebase onto T04.4 — a threshold entry's `voice` may be a preset id, a clone (a committed reference clip + transcript rendered from a Kokoro preset, with provenance) or a design (a fixed description); the harness calls synthesize or design_sample accordingly.
 - Planned decisions approved:
   - CUDA-only pack (CPU RTF 6.2–7.0 > 3);
   - the qwen adapter's dtype auto = bfloat16 where supported, else FLOAT32 (not fp16), citing QwenLM/Qwen3-TTS issue #43 (an fp16 crash on Turing/RTX 2060). An approved adapter-specific default: record it in docs/defaults.md + Appendix 3 + the model card; measure real VRAM on the T4;
   - torchaudio added to the make_locks allowlist (identical to T04.4's change if it makes one);
   - deterministic_cpu False for a CUDA-only adapter (the CPU equality on 0.6B was noted only).
 - Licences: soxr (LGPL-2.1+) in the pack is acceptable (the pack is installed by the user's machine from PyPI; never shipped by us). The `sox` wrapper looks for a SoX binary: it must not be required, and any import warning must go to stderr/log, never stdout. List the CUDA/Windows-only packages before handoff.

### E-0242 · 2026-12-24 (Asia/Colombo) · T04.4 · QUESTION + ANSWER + DECISION (D2 amendment)
Context: T04.4 Builder Q1–Q5 (blocked), which arrived before the E-0241 addendum could be pasted. Hosts reachable (PyTorch ×2, HF, PyPI).
 - Upstream facts:
   - PyPI chatterbox-tts 0.1.7 (MIT; = commit 59bc590b3c) has NO t3_model="v3" and NO nano;
   - GitHub master ab55923c27 has both (PR #516 v3, PR #542 nano), is unreleased and pins resemble-perth by git URL;
   - BOTH list pykakasi==2.3.0 (GPL-3.0-or-later; lazily imported only for ja) and gradio as hard dependencies;
   - HF repos are MIT and ungated: ResembleAI/chatterbox @5bb1f6ee, -turbo @749d1c1a, -nano @71ccd1d0;
   - MTL from_local loads ve.pt / s3gen.pt with weights_only=True (safetensors copies exist), and Cangjie5_TC.json is fetched with hf_hub_download even offline;
   - Turbo/Nano ignore exaggeration/cfg_weight (with a warning).
Decisions:
 - Q1 → (a) MIRROR. Vendor resemble-ai/chatterbox src/chatterbox at the pinned commit ab55923c27 under worker/skald_worker/_vendor/chatterbox/ (MIT LICENSE + attribution; imported lazily only by adapters/chatterbox.py), byte-identical except the listed patches, with a PATCHES.md and a small re-sync/verify script that diffs it against the upstream commit. Pin its permissive binary-wheel deps in packs/chatterbox/requirements.in; omit pykakasi (GPL) and gradio (unused). A dependency check rejects pykakasi in the pack.
   - D2 AMENDMENT (Orchestrator authority): "Where an official package violates D10 or lacks the needed released version, its permissive (MIT/BSD/Apache) upstream source may be mirrored verbatim at a pinned commit, with attribution, minimal listed patches and a verify script. Mirroring is not reimplementing; the model graph is never rewritten." Recorded in D2 + Appendix 3 by T04.4.
   - Rejected: (b), because it loses V3 + Nano (D8) and still pulls GPL; (c), because it is indefinite.
 - Q2 → (a). Minimal patches:
   (1) MTL loads ve.safetensors + s3gen.safetensors (matching upstream's s3gen choice, not s3gen_v3). The Builder must first VERIFY once that each .safetensors holds the same tensors as its .pt (load both, compare the state dicts) and record that → zero pickle files in the catalog;
   (2) Cangjie5_TC.json is read from the local model dir when present (it is pinned in the catalog), with no network at runtime.
 - Q3 → (a) and MERGED with the E-0241 addendum. T04.4 owns:
   - optional checkpoint-level `hardware` AND `languages` (defaulting to the model's);
   - cuda.min_vram_gb null = not measured (fit skips only the VRAM test; --release rejects);
   - fit/installer/cli (including R2-1) resolve effective checkpoint hardware;
   - re-export catalog.schema.json; schema_version stays 1 (pre-release).
   - Nano: cpu tier only (cuda null); V3/Turbo: cuda only (cpu null).
 - Q4 → (a). The params schema keeps exaggeration (0.5, 0–2) and cfg_weight (0.5, 0–1). Pass them to MTL V3; for Turbo/Nano pass 0.0 when left at defaults, and surface a warning only if the caller set non-default values. Documented in the card. (The T04.5 per-checkpoint capabilities may refine this later.)
 - Q5a → (a): omit ja from V3's advertised languages (no GPL pykakasi); 22 languages, with the reason in the card (as G-K4).
 - Q5b → (b), per E-0241: reference_cps null on provisional rows; the duration-ratio check reports "n/a (provisional)"; silence/clipping/NaN QC still run. Not 15.0 (a guess could false-fail and isn't a measurement).
Owner informed in plain terms.

### E-0243 · 2026-12-25 (Asia/Colombo) · T04.4 · FIX-PROMPT (O-1) + OWNER-ACTION (GPU self-test)
Context: T04.4 Builder handoff, round 1 (AGENT: Antigravity/Gemini). PR #36 (Guna210/Skald) head 403d1be: 6 commits, 104 files (+19716/−72).
 - Contents:
   - the T04.3 prerequisites (resolve_worker_wheel → installer + selftest; R2-1/2/3);
   - ★ per-checkpoint hardware/languages, min_vram_gb null, provisional thresholds (reference_cps null; PROVISIONAL reporting);
   - the vendored MIT chatterbox @ab55923c27 (54 files incl. LICENSE, SOURCE.md, PATCHES.md) + scripts/verify_chatterbox_mirror.py;
   - packs/chatterbox: 8 locks, torch 2.6.0, torchaudio allowlisted, 101 packages, no GPL / pykakasi / gradio; soxr LGPL; NVIDIA wheels user-downloaded;
   - 8 Kokoro starter clips (3.01 MiB, provenance);
   - catalog chatterbox (V3 @5bb1f6ee, turbo @749d1c1a, nano @71ccd1d0; zero pickle; 22 languages without ja);
   - Nano thresholds en-us 0.08 / en-gb 0.10 (N=5: worst 0.025 / 0.05; arithmetic checked: max(0.075, 0.0375) → 0.08; max(0.10, 0.075) → 0.10);
   - Nano deterministic_cpu True (max_abs_diff 0); max_chars 300;
   - the .pt vs .safetensors tensors verified identical (ve 16/16; s3gen 2490 vs 2489, only tokenizer.window).
 - Builder decisions:
   - Patch 3 (the version() fallback);
   - Patch 1 strict=False plus an explicit allowlist check;
   - setuptools==80.10.2 pin (perth needs pkg_resources);
   - omegaconf 2.4.0 (avoids an sdist-only antlr4);
   - test updates for the adapter registry.
 - The T04.5 Builder (Opus) said its CI can only be fixed after T04.4 merges; that is expected (E-0240 coordination).
CI on 403d1be: core (windows-latest) FAILED; everything else success. Diagnosis (job log): scripts/tests test_verify_chatterbox_mirror_offline gives 49 "SHA-256 mismatch" entries (LICENSE first). The Windows git checkout converts the vendored files to CRLF (core.autocrlf), so the byte hashes against upstream fail. Same class as T02.8's golden files (E-0168/.gitattributes).
Decision: pre-review fix O-1:
 - .gitattributes: `worker/skald_worker/_vendor/** -text`, so the mirror is checked out byte-identical on every OS; verify the existing files are stored LF in the index (renormalise if needed);
 - add worker/build/ to .gitignore (the Builder's own follow-up);
 - no product change; report Windows CI green.
In parallel: the owner's Colab GPU self-test on task/T04.4-chatterbox-adapter with MODELS = ["chatterbox/multilingual-v3", "chatterbox/turbo", "chatterbox/nano"], PACKS = [] (O-1 doesn't affect Linux/Colab). The expected overall result is PROVISIONAL (V3/Turbo) + PASS (nano). Then: the Orchestrator approves the GPU thresholds → a fix round records them with VRAM/RTF → a fresh Opus Reviewer (the Reviewer may start once O-1 is green).

### E-0244 · 2026-12-25 (Asia/Colombo) · T04.4 · GPU-RUN (failed: device) + FIX-PROMPT (O-2)
Context: the owner's Colab run (cell 3 output pasted, still running):
 - the cu12 pack installed (100 packages, torch 2.6.0+cu126; the worker wheel installed; --check ok, with devices ["cuda","cpu"]);
 - then worker.load for multilingual-v3 AND turbo failed: "adapter_unavailable: Device 'cuda:0' is not available; options: ['cuda', 'cpu']";
 - Nano (cpu) proceeded. The GPU was never used. The owner asked whether to stop.
Diagnosis (branch code): adapters/chatterbox.py device_options() returns ["cuda","cpu"], but B6 requires device_options ["cpu","cuda:0",…] (indexed). The core/selftest requests "cuda:<gpu_index>" (E-0144/E-0175), and load() checks `device not in allowed_devices`. The contract suite doesn't check the device-option format, so CI couldn't catch it (CI has no GPU).
Decision:
 - the owner stops the run (Runtime → Interrupt execution); the result is void and Nano is already measured;
 - pre-review fix O-2: device_options returns ["cpu"] + [f"cuda:{i}" for i in range(torch.cuda.device_count())]; load() accepts exactly those;
 - contract suite: every device option is "cpu" or matches ^cuda:\d+$, and "cpu" is present;
 - a unit test with a mocked torch reporting 1 GPU;
 - grep the other adapters/protocol for the same pattern.
 - Then the owner re-runs Colab (re-open the notebook from GitHub).
 - The O-1 push (cf4269f) has landed; its CI status is checked with O-2.

### E-0245 · 2026-12-25 (Asia/Colombo) · T04.4 · GPU-RUN (2nd attempt, GPU loads fail)
Context: T04.4 O-2 landed: 7c0d822 "use indexed cuda:N device_options…"; CI on 7c0d822 is all success (verified). The owner re-ran Colab: --check now reports devices ["cpu","cuda:0"] (O-2 works). But worker.load raised "ERROR [skald_worker.protocol] Unhandled error in worker method worker.load" for BOTH multilingual-v3 and turbo (03:24:20 and 03:25:08); Nano (cpu) started. The cell shows no exception text: the selftest relays only the first stderr line of logger.exception.
Decision: the cause is unknown, so no fix prompt yet. Asked the owner for:
 (1) the report's Failures section (cli.py puts the worker error's details = str(exc) there);
 (2) a diagnostic cell loading ChatterboxTurboTTS.from_local(<turbo dir>, device="cuda:0") directly in the cu12 pack, plus a torch.cuda check, for the full traceback.
Also noted for the fix round: the selftest must show the worker's full traceback (all stderr lines of the exception, capped) in the cell/report, so GPU failures are diagnosable without extra cells.

### E-0246 · 2026-12-25 (Asia/Colombo) · T04.4 · GPU-RUN (2nd attempt result) + FIX-PROMPT (O-3)
Context:
 - The owner's 2nd Colab report (7c0d822): Driver CUDA 13.0, Tesla T4.
   - multilingual-v3 FAIL and turbo FAIL ("Internal error", with no details in Failures);
   - nano (cpu) PASS: install 60.66 s, load 13.73 s, RTF 3.56 on the 2-core Colab CPU, en-us WER 0.0000 (max 0.08), en-gb 0.0375 (max 0.10), duration ratios 0.99/1.03, QC PASS.
   - Overall FAIL (1/3).
 - Diagnostics (owner cells):
   (1) loading ChatterboxTurboTTS.from_local(<turbo>, device="cuda:0") directly in the cu12 pack WORKS ("TURBO LOADED OK on cuda:0"; torch.cuda.is_available True, Tesla T4);
   (2) driving the worker over stdio with hello + load(turbo, cuda:0) gives a traceback: adapters/chatterbox.py:400 `torch.cuda.reset_peak_memory_stats(device)` → torch/cuda/memory.py → RuntimeError: "Invalid device argument". torch raises this when the CUDA caching allocator isn't initialised yet (called before any CUDA use).
 - The error response carried details "Invalid device argument", but the selftest Failures section showed only "Internal error".
Decision: pre-review fix O-3:
 a) initialise CUDA before any memory-stats call (for example torch.cuda.set_device(device) / torch.cuda.init(), or a tiny allocation) at chatterbox.py:400 and :501;
 b) a measurement helper must NEVER fail a load or synthesis: wrap reset/max_memory calls in try/except RuntimeError → log a warning (to stderr), peak = None; the same in protocol.py:438 _query_peak_vram_mb;
 c) the unit test's fake torch must model "reset before init raises", so the test fails on the old code;
 d) the selftest report's Failures and summary show the worker error's kind + details (e.g. "internal: Invalid device argument") and the selftest cell shows all the stderr lines of a worker exception (capped about 40 lines), not just the first.
Then the owner's 3rd Colab run.

### E-0247 · 2026-12-25 (Asia/Colombo) · — · DECISION (owner preference)
Context: Owner: "going forward stop wasting tokens on asking questions like 'Have you pasted the fix…' at the end."
Decision (standing): no closing confirmation questions ("Have you pasted…?", "Have you merged…?", etc.). End replies with the content only; ask only when a real decision is needed.
Also answered: the notebook re-clones the branch on every run (cell 2 deletes /content/Skald and clones BRANCH), so O-3 (cli.py and adapter code only, not the notebook) is picked up by Runtime → Run all, with no re-open needed. Re-opening or refreshing is needed only when the notebook file itself changes; refreshing a tab opened from GitHub does re-fetch it.

### E-0248 · 2026-12-26 (Asia/Colombo) · T04.4 · OWNER-ACTION (3rd Colab run)
Context: T04.4 O-3 report. PR #36 head 5c939bc (5ba472e + 5c939bc); mergeable clean; check-runs 13/13 success (verified); 7 files (+356/−22); selftest.ipynb unchanged.
 - CUDA is initialised before the stats calls; the guards return None with a warning; the fake torch models the pre-init failure.
 - The selftest shows "<kind>: <details>", and the manager relays ERROR/Traceback continuation lines (cap 40).
 - NOTE: O-3(d) touched core/skald_core/workers/manager.py, so the T03.8 carries are now DUE in this task:
   - spawn counts 2/1/2;
   - sibling temp files in the cleanup test;
   - a stderr cap of about 8 KB;
   - shutdown during a call → SkaldError.
   They go in the threshold fix round.
Decision: the owner runs Colab a 3rd time (Run all in the open notebook; the notebook re-clones the branch).

### E-0249 · 2026-12-26 (Asia/Colombo) · T04.4 · GPU-RUN (3rd, PASSED/PROVISIONAL) + REVIEW-GATE (thresholds)
Context: the owner's 3rd Colab T4 run on 5c939bc (report 2026-12-26T07:45:30Z; Tesla T4, driver 580.82.07, Driver CUDA 13.0, torch 2.6.0+cu126/12.6). Overall: PROVISIONAL (1 passed, 2 provisional / 3).
 - multilingual-v3 (cuda:0): install 144.37 s, load 25.39 s, RTF 1.13, peak VRAM 3725.7 MiB, QC PASS. WER: en-us 0.0000, en-gb 0.0125, es 0.1538, fr 0.0928, hi 0.3784, it 0.3425, pt-br 0.2353.
 - turbo (cuda:0): install 54.98 s, load 31.30 s, RTF 0.57, peak VRAM 3199.4 MiB, QC PASS. WER: en-us 0.0000, en-gb 0.0000.
 - nano (cpu): RTF 3.45 (2-core), en-us 0.0000 / 0.08, en-gb 0.0375 / 0.10 → PASS.
Decision (Orchestrator, [REVIEW] gate for the GPU thresholds):
 - This is a SINGLE run (N=1, one seed), not N=5, and GPU output isn't deterministic. So a wider margin is used for these GPU first-run thresholds: ceil_0.01(max(worst + 0.08, worst × 1.75)). It is recorded as such and may be tightened later from more runs (C3.5: change only with an explanation and approval). Values:
   - multilingual-v3: en-us 0.08, en-gb 0.10, es 0.27, fr 0.18, hi 0.67, it 0.60, pt-br 0.42;
   - turbo: en-us 0.08, en-gb 0.08.
 - Hardware (cuda tiers): min_vram_gb = ceil_0.5(peak MiB × 1.25 / 1024) → V3 5.0, Turbo 4.0; rtf_reference V3 1.13, Turbo 0.57 (T4); cuda-tier min_ram_gb 8.0, labelled as a policy figure (not measured; the Colab VM had 12.67 GB).
 - reference_cps: needed on non-provisional rows. Asked the owner for a cell printing chars_per_s per passage from the run's report.json (the Colab session is still alive) → reference_cps = those values (rounded to 0.01).
 - Quality note → model card known issues + T08.3: V3 WER is high for it (0.34), hi (0.38) and pt-br (0.24), versus Kokoro's 0.16/0.29/0.09 on the same passages. Possible causes: the cross-lingual Kokoro-made reference clips or the model itself; to be listened to in T08.3. Not a blocker (the thresholds guard regressions, not quality).
Next: once the cps values arrive → the threshold fix round (also the T03.8 manager carries, due since manager.py was touched) → then a fresh Opus Reviewer.

### E-0250 · 2026-12-26 (Asia/Colombo) · T04.4 · DECISION + FIX-PROMPT (threshold round)
Context: the owner had already disconnected and deleted the Colab runtime (to save compute units), so report.json's chars_per_s values are gone.
Decision: no extra Colab run just for reference_cps.
 - For the GPU rows, thresholds become real (provisional: false) with the E-0249 max_error_rate values, but reference_cps stays null = "uncalibrated". The duration-ratio check reports "n/a (uncalibrated)", and silence/clipping/NaN QC still run. This is allowed on non-provisional rows ONLY when the row is explicitly flagged `"duration_uncalibrated": true` (no silent skipping elsewhere).
 - The next GPU run that includes Chatterbox (for example T08.2 or a later re-run) fills them in, and `validate --release` / the T08.2 gate rejects uncalibrated rows.
 - report.md gains a chars/s column per passage, so future runs show it in the pasted report.
Fix prompt to the T04.4 Builder (one round, before the Reviewer):
 - record the E-0249 thresholds/hardware;
 - the uncalibrated rule above;
 - model card: measured VRAM/RTF, plus a known-issues line on V3 it/hi/pt-br WER versus Kokoro (T08.3 to listen);
 - the T03.8 manager carries (due since O-3 touched manager.py);
 - Appendix 3 rows.

### E-0251 · 2026-12-26 (Asia/Colombo) · T04.4 · REVIEW-PROMPT
Context: T04.4 threshold-round handoff. PR #36 head 4e110f5: 11 commits, 110 files (+20709/−90); contains master b8d8a36; mergeable clean; check-runs 13/13 success (verified).
 - Recorded:
   - the E-0249 thresholds (provisional false, duration_uncalibrated true, reference_cps null); validate --release rejects provisional/uncalibrated rows; report.md has a Chars/s column;
   - cuda tiers V3 5.0 GB/1.13, Turbo 4.0/0.57, min_ram_gb 8.0 (policy), model-level cuda min_vram 4.0;
   - the known-issues line; 4 Appendix 3 rows; a CHANGELOG line;
   - the T03.8 carries (spawn counts, sibling files, an 8 KiB stderr cap, shutdown during a call → SkaldError("adapter_unavailable")).
 - The Orchestrator noticed: the model card dates the run 2026-12-25, but the report says it was generated 2026-12-26T07:45:30Z → a nit for the Reviewer.
Decision: Reviewer prompt to a fresh Claude Opus (the Builder was Antigravity/Gemini), with the 3rd-run GPU report as the GPU REPORT.

### E-0252 · 2026-12-26 (Asia/Colombo) · T04.4 · VERDICT + FIX-PROMPT
Context: Reviewer (fresh Claude Opus) round 1 on PR #36 @4e110f5: CHANGES REQUESTED, with 1 Blocker, 5 Major, 2 Minor and 4 Nit.
 - Verified: all tests/lint; the mirror identical except the 3 patches (online); locks OK; 101 package licences clean; V3 HF SHAs match (Turbo/Nano not re-checked, HTTP 429); GPU numbers match the report; zero pickle; device/CUDA ordering correct; PerTh untouched; per-checkpoint overrides used everywhere.
Decisions:
 - R1-1 [Blocker] every V3 load calls spacy_pkuseg.pkuseg(), which downloads spacy_ontonotes.zip from GitHub into ~/.pkuseg (URLError offline; outside storage; not in the catalog) → FIX via option (b): a Patch 4 to the mirror makes the segmenter LAZY, created only when language_id == "zh"; drop zh from V3's advertised languages (21) until the segmenter model is pinned in the catalog (a follow-up; record it). Correct PATCHES.md Patch 2 / the Appendix 3 Q2 row, which wrongly claimed zero network. Test: load the tokenizer and synthesize the non-zh path with sockets blocked.
 - R1-2 [Major] a failed synthesis leaves upstream conds updated while _cond_cache_key is stale → wrong voice on the next request → FIX: set _cond_cache_key = None before any generate() that passes audio_prompt_path; test A ok → B fails → A gets A's voice.
 - R1-3 [Major] the mirror includes Apache-2.0 files (WeNet/CosyVoice-derived: s3gen/transformer/*, flow*, decoder, hifigan, f0_predictor…) but only the MIT LICENSE is shipped → FIX: add the Apache-2.0 text (LICENSE-APACHE or as upstream names it) + NOTICE if upstream has one, to the mirror and the package data; SOURCE.md and the model card say "MIT, with parts under Apache-2.0"; the verify script accepts the extra file. Also note it for T09.4 notices.
 - R1-4 [Major] cpu-models.yml (Nano steps, incl. Windows PowerShell) has never run → after the fixes the OWNER dispatches "CPU Model Intelligibility" on the branch task/T04.4-chatterbox-adapter (the Run workflow branch dropdown); both OSes must be green.
 - R1-5 [Major] the worker wheel is built in-tree, so stale worker/build leaks deleted modules → FIX: build from a temporary copy (or wipe build/ first); a real delete-then-rebuild test.
 - R1-6 [Major] docs/defaults.md is missing the Chatterbox defaults → FIX: exaggeration 0.5, cfg_weight 0.5, max_chars 300, Turbo/Nano pass 0.0, with reasons.
 - R1-7 [Minor] validate --release skips active checkpoints with no thresholds rows → FIX: error.
 - R1-8 [Minor] a job cancelled during shutdown is reported failed → FIX: check ctx.cancelled before "closed".
 - R1-9 [Nit] the run date is 2026-12-26, not 12-25 (card lines 45/49/106 + the Appendix 3 row) → FIX.
 - R1-10 [Nit] the lock check enforces only pykakasi → FIX: gradio too.
 - R1-11 [Nit] the V3 adapter doesn't enforce the declared 5.5 s clone minimum → FIX: enforce clone_reference bounds uniformly.
 - R1-12 [Nit] _ensure_cuda_device_initialized does the same thing three ways → FIX: one call.
 - NOTE: pre-commit/virtualenv/nodeenv come in via s3tokenizer → accepted (size only).
Sequence (so the round-2 review sees everything):
 1. the Builder fixes R1-1…R1-12 and pushes;
 2. the owner runs Colab a 4th time with MODELS = V3 + Turbo (R1-1 changed the V3 load path; this also yields chars/s) and dispatches cpu-models.yml on the branch (R1-4);
 3. the Builder records reference_cps from the new Chars/s column and clears duration_uncalibrated (an Orchestrator pre-review step);
 4. round 2 with the same Opus Reviewer.

### E-0253 · 2026-12-26 (Asia/Colombo) · T04.4 · OWNER-ACTION (4th Colab + cpu-models dispatch)
Context: T04.4 Builder round-2 handoff. PR #36 head 84ea225 (one commit on 4e110f5); mergeable clean; check-runs 13/13 success (verified); notebook unchanged.
 - R1-1…R1-12 addressed per E-0252:
   - Patch 4 (lazy pkuseg), with zh dropped (21 languages) and an offline socket-blocked test;
   - LICENSE-APACHE-2.0 (16 files listed; upstream has no NOTICE);
   - the cond-cache invalidation; the clean temp-copy wheel build;
   - --release requires threshold rows; cancellation before closed; the defaults documented; the date fixed; gradio enforced; uniform clone bounds; simplified CUDA init.
 - Builder extra: fixed a real Windows PowerShell path bug in cpu-models.yml (nano\* → nano) while checking R1-4.
Decision: the owner now
 (1) runs Colab with MODELS = ["chatterbox/multilingual-v3", "chatterbox/turbo"], PACKS = [] (Run all; the notebook re-clones), and pastes the report incl. the Chars/s column;
 (2) dispatches "CPU Model Intelligibility" on branch task/T04.4-chatterbox-adapter and pastes the run link.
Then: the Orchestrator sends the Builder the reference_cps values (clear duration_uncalibrated) → round 2 with the same Opus Reviewer.

### E-0254 · 2026-12-26 (Asia/Colombo) · T04.4 · GPU-RUN (4th, PASS) + FIX-PROMPT (O-4: reference_cps)
Context: the owner's 4th Colab T4 run on 84ea225 (2026-12-26T13:01:07Z): Overall PASS (2/2).
 - multilingual-v3: install 156.32 s, load 22.83 s, RTF 1.14, peak VRAM 3725.7 MiB, QC PASS. WER (max): en-us 0.0000 (0.08), en-gb 0.0125 (0.10), es 0.1538 (0.27), fr 0.1134 (0.18), hi 0.3784 (0.67), it 0.3425 (0.60), pt-br 0.2353 (0.42).
 - turbo: install 72.95 s, load 27.66 s, RTF 0.57, peak VRAM 3199.4 MiB; en-us 0.0000, en-gb 0.0000.
 - Chars/s: V3 en-us 16.65, en-gb 16.84, es 16.77, fr 19.32, hi 13.66, it 17.87, pt-br 16.29; Turbo en-us 15.00, en-gb 16.64.
 - The R1-1 (lazy pkuseg) V3 load path is verified on GPU.
 - Run-to-run: the WERs are identical to run 3 except fr (0.0928 → 0.1134); the VRAM is identical. GPU variance looks small; thresholds unchanged (E-0249).
 - Log notes explained to the owner: "pysbd … punctuation fallback" is the T02.6 chunker safety net (expected); "unauthenticated requests to the HF Hub" is the Whisper download without a token (by design, D22).
Decision: Orchestrator pre-review step O-4 — the Builder records these Chars/s as reference_cps on the 9 V3/Turbo rows and removes duration_uncalibrated; --release then reports only "<3 active models"; the model card notes the 2nd T4 run (84ea225). The owner may delete the Colab runtime. Still pending: the owner's cpu-models.yml dispatch on the branch (R1-4).

### E-0255 · 2026-12-26 (Asia/Colombo) · T04.4 · OWNER-ACTION (cpu-models on the branch, PASSED)
Context: the owner dispatched "CPU Model Intelligibility" on task/T04.4-chatterbox-adapter: run https://github.com/Guna210/Skald/actions/runs/51951742209 (workflow_dispatch, head 84ea225): conclusion success.
Job logs read by the Orchestrator:
 - windows-latest: Kokoro 7 languages, 7 passed (233 s); the Chatterbox Nano contract 7 passed, 3 skipped (the fake-only tests); the Nano selftest en-us WER 0.0000 (max 0.08) RTF 2.00 cps 16.99, en-gb 0.0375 (max 0.10) RTF 1.53 cps 15.89 → PASS. This is the first real Windows CPU-pack install plus Chatterbox run; the PowerShell nano path fix works.
 - ubuntu-latest: Kokoro 7/7 (206 s); Nano contract 7 passed / 3 skipped; Nano selftest en-us 0.0000, en-gb 0.0375 (RTF 1.85/1.50) → PASS.
Decision: R1-4 satisfied. With O-4 (reference_cps), T04.4 is ready for round-2 review once the Builder reports O-4.

### E-0256 · 2026-12-26 (Asia/Colombo) · T04.4 · REVIEW-PROMPT (round 2)
Context: T04.4 O-4 report. PR #36 head 33e2605; mergeable clean; check-runs 13/13 success (verified).
 - reference_cps recorded on the 9 rows (the E-0254 values); duration_uncalibrated removed; max_error_rate unchanged.
 - The model card adds the 84ea225 run; Known-issues item 9 (uncalibrated) removed. Checked: item 8 (the V3 it/hi/pt-br WER note) is kept.
 - validate --release now fails only on "<3 active models (found 2)" (expected pre-release).
Decision: round-2 prompt to the SAME Opus Reviewer, with GPU REPORT = the 4th run (84ea225) plus the cpu-models branch run (E-0255).

### E-0257 · 2026-12-26 (Asia/Colombo) · T04.4 · VERDICT + T04.5 FIX-PROMPT (rebase + adopt)
Context: Reviewer (same Opus session) round 2 on PR #36 @33e2605: APPROVED, with 1 Minor + 1 Nit.
 - Verified: R1-1 (21 languages encode with sockets blocked and an empty HOME; the segmenter never starts), R1-2 and R1-5 repros fixed; the Apache-2.0 text matches; exactly the 16 Apache-headed files; included in the wheel.
 - O-4 cps match; thresholds unchanged; the duration check active; cpu-models run 51951742209 confirmed.
 - Note: reference_cps calibrated from 84ea225 gives ratio 1.0 for that run by construction.
Findings and decisions:
 - R2-1 [Minor] chatterbox _map_language_id rejections now carry kind "internal" (+INVALID_PARAMS), where before it was "unsupported_format" (Kokoro still uses it), so the UI would show a generic internal error → CARRY to the next task touching adapters/chatterbox.py: restore kind "unsupported_format", keep INVALID_PARAMS. Not a merge blocker (no UI yet).
 - R2-2 [Nit] the model card's "First run"/"Second run" are the 3rd/4th Colab runs → CARRY with R2-1 (name them by commit).
Decision: told the owner to merge PR #36 (normal merge; CI 13/13; GPU self-test passed, E-0254; cpu-models on the branch passed, E-0255). The T03.8 carries are DONE (in T04.4).
T04.5 (PR #35) fix prompt given now, to run once #36 is on master:
 - rebase onto master; adopt T04.4's shared pieces (worker wheel, provisional thresholds, checkpoint-level hardware/languages, min_vram null);
 - implement the Q3 per-checkpoint capabilities and the Q4 V4 voice kinds (E-0241);
 - apply the T04.4 lessons: indexed cuda:N device options (the contract checks it), CUDA init before memory stats (the protocol guards exist), no runtime downloads (a sockets-blocked load test, plus HF_HUB_OFFLINE=1 / TRANSFORMERS_OFFLINE=1 in the worker env for every pack — a shared change, recorded), cond/cache invalidation before generate if relevant, Apache/MIT licence files for anything vendored (expected none);
 - the GPU self-test values in the handoff (and whether to split the 5 checkpoints across runs).

### E-0258 · 2026-12-26 (Asia/Colombo) · T04.4 + T04.5 · MERGED + ANSWER + OWNER-ACTION + REVIEW-PROMPT
Context: Owner: "Merged #36". master is now 7e26baf = "Merge pull request #36 from Guna210/task/T04.4-chatterbox-adapter" (normal merge). T04.4 DONE.
T04.5 Builder handoff, round 1 (AGENT: Claude Opus). PR #35 head f61e9d8: 7 commits, 34 files (+6742/−61); contains master 7e26baf; mergeable clean; 15/15 checks success; plus the Builder's own cpu-models dispatch on the branch (run 51974035899, success, f61e9d8).
 - Contents:
   - Qwen3 CUDA pack (torch 2.14.1, torchaudio 2.11.0, 108 packages; soxr LGPL);
   - the adapter (per-checkpoint capabilities, float32 auto on non-bf16, sdpa);
   - 5 checkpoints r1 (18.6 GB, no pickle), CUDA only, VRAM null;
   - 30 provisional threshold rows (5 × 6 languages), with voice kinds preset ("ryan" for all languages) / clone (the T04.4 Kokoro clips + transcripts) / design (one English description);
   - shared changes: HF_HUB_OFFLINE=1 / TRANSFORMERS_OFFLINE=1 for every worker and pack check; the contract suite runs its worker with sockets blocked and an empty HOME;
   - the real-weight CPU contract passed on all 5 checkpoints (offline);
   - V4 spot checks: 0.6b-base fr clone 0.103; 1.7b-voicedesign en-us design 0.013.
 - The Linux cu126 pack installed via Skald (69 s, 7.0 GB); Windows not installed.
Answers to the Builder's open values: max_chars = 400 APPROVED, to be confirmed on the GPU run (no truncation or quality cliffs seen in the report; if the GPU run shows problems, it is revised in the threshold round). instruct text limit 500 characters APPROVED. Both go in docs/defaults.md (an approved adapter default, with the reason).
Noted follow-ups: installer hard-link dedupe (already in STATE); preview sentences for ko/ru missing → carry to the next task touching voices/samples.py (T05.2/T07.5); QwenLM/Qwen3-TTS#242 VRAM growth over many generations → T08.1 soak test watch item.
Decisions:
 - The owner runs Colab in TWO runs, as the Builder recommended: Run A = ["qwen3/0.6b-customvoice", "qwen3/0.6b-base"], Run B = ["qwen3/1.7b-customvoice", "qwen3/1.7b-voicedesign", "qwen3/1.7b-base"], BRANCH task/T04.5-qwen3-adapter, PACKS [].
 - In PARALLEL, a Reviewer prompt to a fresh Claude on a NON-Opus model (Fable if available, else Sonnet), with GPU REPORT pending. Then one threshold+findings round, then re-review.

### E-0259 · 2026-12-27 (Asia/Colombo) · T04.5 · GPU-RUN (Run A, PROVISIONAL)
Context: the owner's Colab T4 Run A on f61e9d8 (2026-12-26T20:01:49Z; Tesla T4, driver 580.82.07, Driver CUDA 13.0, torch 2.14.1+cu126/12.6). Overall: PROVISIONAL (0 passed, 2 provisional / 2); QC PASS everywhere.
 - qwen3/0.6b-customvoice (preset ryan): install 209.71 s, load 8.88 s, RTF 2.27, peak VRAM 5109.3 MiB. WER / chars/s: en-us 0.0250/11.07, en-gb 0.0250/11.07, es 0.0769/11.16, fr 0.0825/14.36, it 0.1918/11.34, pt-br 0.1647/11.22.
 - qwen3/0.6b-base (clone of the Kokoro clips): install 39.01 s, load 18.70 s, RTF 2.42, peak VRAM 5206.6 MiB. WER / cps: en-us 0.0125/18.71, en-gb 0.0250/17.95, es 0.1648/15.50, fr 0.0825/17.90, it 0.2055/15.42, pt-br 0.1529/13.88.
Observation (performance): RTF of about 2.3–2.4 on a T4, i.e. slower than real time — a 10 h book is about 23 h for the 0.6B on a T4. Likely cause: the approved float32 fallback (the T4 has no bf16; fp32 throughput on a T4 is far below fp16). GPUs with bf16 (Ampere+) should be much faster. To the threshold round + the model card: state that the T4/Turing numbers are the fp32 path and pessimistic for bf16 GPUs. Candidate follow-up: a one-off fp16 trial on a T4 to see whether issue #43 reproduces (not now).
Waiting for Run B (the 1.7B ×3) before setting thresholds for all 5 checkpoints.

### E-0260 · 2026-12-27 (Asia/Colombo) · T04.5 · GPU-RUN (Run B on an L4) + REVIEW-GATE (thresholds) + CORRECTION
Context: the owner's Run B on f61e9d8 (2026-12-27T05:37:41Z), on a Colab **NVIDIA L4** (the owner's choice; 12 cores, 52.96 GB RAM), not a T4. Overall PROVISIONAL (3/3); QC PASS everywhere.
 - 1.7b-customvoice (ryan): load 7.63 s, RTF 2.27, peak VRAM 4491.2 MiB. WER / cps: en-us 0.05/13.69, en-gb 0.05/13.69, es 0.2198/9.35, fr 0.0619/15.24, it 0.1918/12.39, pt-br 0.1294/9.51.
 - 1.7b-voicedesign (design): RTF 2.30, VRAM 4490.0. WER / cps: en-us 0.0125/13.59, en-gb 0.0125/13.59, es 0.2418/11.49, fr 0.0825/15.42, it 0.1918/12.76, pt-br 0.0941/10.23.
 - 1.7b-base (clone): RTF 2.27, VRAM 4543.5. WER / cps: en-us 0.0125/17.71, en-gb 0.0000/17.36, es 0.0879/15.46, fr 0.1340/18.10, it 0.2466/16.41, pt-br 0.1059/14.89.
CORRECTION to E-0259: I attributed the RTF of about 2.3 to the fp32 fallback on the T4. The L4 supports bf16 (so it ran bf16) yet the RTF is the same 2.27–2.30, and it is equal for 0.6B on T4/fp32 and 1.7B on L4/bf16. So the bottleneck is NOT precision or compute. It is probably per-step overhead in qwen-tts generation (CPU/Python-bound autoregressive decoding, synchronisation, or the 12 Hz tokenizer decode). This needs investigating: it is a real render-time problem (a 10 h book ≈ 23 h).
Decisions:
 - Thresholds ([REVIEW] gate), the N=1 formula ceil_0.01(max(worst+0.08, worst×1.75)), approved; reference_cps = these runs' chars/s:
   - 0.6b-customvoice: en-us 0.11, en-gb 0.11, es 0.16, fr 0.17, it 0.34, pt-br 0.29;
   - 0.6b-base: en-us 0.10, en-gb 0.11, es 0.29, fr 0.17, it 0.36, pt-br 0.27;
   - 1.7b-customvoice: en-us 0.13, en-gb 0.13, es 0.39, fr 0.15, it 0.34, pt-br 0.23;
   - 1.7b-voicedesign: en-us 0.10, en-gb 0.10, es 0.43, fr 0.17, it 0.34, pt-br 0.18;
   - 1.7b-base: en-us 0.10, en-gb 0.08, es 0.17, fr 0.24, it 0.44, pt-br 0.19.
 - VRAM:
   - 0.6B (T4, fp32): min_vram_gb 6.5 for both;
   - 1.7B: measured only on the L4 in bf16 (4.5 GB). The catalog's single min_vram_gb must cover the WORST case, which is fp32 on non-bf16 GPUs (T4/RTX 20xx/GTX 16xx), and that is unmeasured; an L4/bf16 number would under-rate a T4. → The owner chooses between (a) one short T4 run with only "qwen3/1.7b-base" (one checkpoint suffices: the same architecture) to measure fp32 VRAM + RTF, or (b) no run, with 1.7B min_vram_gb a conservative calculated estimate (weights ~8.4 GB fp32 + headroom → 12.0, labelled "estimate, not measured") verified at T08.2.
 - rtf_reference: 0.6B 2.27/2.42 (T4); 1.7B 2.27/2.30/2.27 (L4). The card records the GPU per number.
 - Performance investigation (RTF ≈ 2.3 regardless of GPU/size) → into the T04.5 fix round: profile one synthesis on CPU (or with the GPU report's timings) to locate the per-step overhead; check upstream's recommended generate() settings (e.g. batch/streaming, use_cache, torch.compile / cuda graphs where the upstream API offers them, without reimplementing — D2). Report findings; change only upstream-sanctioned settings, and re-measure on the next GPU run.

### E-0261 · 2026-12-27 (Asia/Colombo) · T04.5 · OWNER-ACTION (short T4 run)
Context: the owner chose (a): one short Colab run on a **T4** with MODELS = ["qwen3/1.7b-base"] (BRANCH task/T04.5-qwen3-adapter, PACKS []) to measure fp32 VRAM + RTF for the 1.7B on a non-bf16 GPU. The same value applies to all three 1.7B checkpoints (same architecture).
Next: that report sets the 1.7B min_vram_gb (ceil_0.5(peak × 1.25 / 1024)) and the T4 rtf_reference. Then one combined Builder round (thresholds + VRAM/RTF + the performance investigation + the Reviewer's findings once the T04.5 verdict arrives).

### E-0262 · 2026-12-27 (Asia/Colombo) · — · NOTE (post-v0.1 idea, owner request)
Context: the owner asked whether Skald uses expressive tags ([sigh], [chuckle], [whisper]) for immersion. Answer given: not yet.
 - Chatterbox Turbo understands inline paralinguistic tags (text passes through unchanged, but nothing inserts them);
 - Qwen3 1.7B CustomVoice has a natural-language `instruct`, which Skald exposes only per VOICE, not per sentence; whether Qwen supports inline tags is unverified;
 - Chatterbox MTL `exaggeration` is per voice;
 - Skald detects dialogue vs narration only, not delivery.
Owner: "add it to your notes as a later idea."
IDEA (post-v0.1, not scheduled; no SPEC change now) — "Expressive delivery":
 - detect delivery cues in the text (speech verbs such as whispered/sighed/laughed/shouted, italics, exclamations);
 - map them per model: Chatterbox Turbo inline tags; a Qwen per-chunk instruct (and inline tags if upstream supports them); none for Kokoro; adapters declare an "expressive" capability with their supported cues;
 - per-chunk style in the render plan + the cache key (B9);
 - a user toggle, plus per-paragraph overrides in Assignments;
 - verification: the Whisper normalizer must ignore tag tokens, V4 passages with tags, and listening at T08.3.
 - Risks: wrong guesses make lines sound odd; cross-model inconsistency.

### E-0263 · 2026-12-27 (Asia/Colombo) · T04.5 · GPU-RUN (T4, 1.7B fp32) + REVIEW-GATE (final 1.7B values)
Context: the owner's T4 run on f61e9d8 (2026-12-27T07:21:19Z; Tesla T4, 2 cores, 12.67 GB RAM). The owner ran ALL three 1.7B checkpoints (more than asked; more data). Overall PROVISIONAL (3/3); QC PASS.
 - 1.7b-customvoice: load 27.79 s, RTF 2.28, peak VRAM 8968.6 MiB. WER: en-us 0.0375, en-gb 0.0375, es 0.1319, fr 0.1031, it 0.1644, pt-br 0.1059.
 - 1.7b-voicedesign: RTF 2.28, VRAM 8967.2. WER: en-us 0.0125, en-gb 0.0125, es 0.0769, fr 0.0619, it 0.2192, pt-br 0.1059.
 - 1.7b-base: RTF 2.35, VRAM 9077.4. WER: en-us 0.0125, en-gb 0.0000, es 0.0989, fr 0.1237, it 0.2192, pt-br 0.1176.
 - fp32 on the T4 ≈ 2× the bf16 VRAM on the L4 (about 4.5 GB), as expected; the RTF is the same as on the L4 (it confirms the E-0260 correction: not precision-bound).
Decision (supersedes E-0260 for the 1.7B rows): the two runs are combined (worst-of-2 → N=1 formula; reference_cps = mean of the 2):
 - 1.7b-customvoice: en-us 0.13, en-gb 0.13, es 0.39, fr 0.19, it 0.34, pt-br 0.23 (cps 13.62, 13.62, 9.77, 14.00, 12.89, 9.65);
 - 1.7b-voicedesign: en-us 0.10, en-gb 0.10, es 0.43, fr 0.17, it 0.39, pt-br 0.19 (cps 14.18, 14.18, 11.75, 15.73, 12.98, 10.73);
 - 1.7b-base: en-us 0.10, en-gb 0.08, es 0.18, fr 0.24, it 0.44, pt-br 0.21 (cps 17.86, 17.36, 15.68, 18.26, 16.13, 14.85).
 - VRAM (the T4 fp32 worst case): min_vram_gb 1.7b-customvoice 11.0, 1.7b-voicedesign 11.0, 1.7b-base 11.5.
 - rtf_reference (T4): 2.28 / 2.28 / 2.35.
 - The 0.6B values stay as in E-0260 (T4 run A; reference_cps = Run A's cps; VRAM 6.5).
 - The card records both GPUs (the L4 bf16 VRAM ~4.5 GB as an informational figure).
The owner may delete the runtime. Next: wait for the T04.5 Reviewer verdict (round 1, started in parallel at E-0258), then ONE combined Builder round: thresholds/VRAM/RTF/cps + the RTF investigation (E-0260) + the findings.

### E-0264 · 2026-12-27 (Asia/Colombo) · T04.5 · VERDICT + FIX-PROMPT (combined round)
Context: Reviewer (fresh, non-Opus) round 1 on PR #35 @f61e9d8: APPROVED (code only; GPU pending at review time), with 1 Minor + 2 Nits.
 - Verified:
   - core 584 / worker 106; the real-weight 0.6B CPU contract offline; the harness block works (a mutation test);
   - all 55 catalog files match HF (size + SHA/LFS); 108 package licences; checkpoint configs vs capabilities;
   - the offline env on every launch path; instruct refused on 0.6B; the V4 kinds correct.
 - The GPU self-test has since COMPLETED (E-0259 Run A, E-0260 Run B on an L4, E-0263 the T4 1.7B run), all QC PASS.
Findings and decisions:
 - R1-1 [Minor] voices.create accepts style_params {"instruct": …} on checkpoints without "style" → a saved profile that fails on every preview/render → FIX NOW (small, in shared code): voices.create validates style_params against the checkpoint's capabilities/params (instruct only where "style"), INVALID_PARAMS; plus a test.
 - R1-2 [Nit] SPEC D9 still says non-bf16 GPUs use float16 → FIX: add "(Qwen3-TTS uses float32; see B6)".
 - R1-3 [Nit] the cancel test's fresh worker starts without offline_env → FIX: pass env=offline_env; leave UDP/native gaps (documented).
 - NOTES: max_chars 400 — no truncation or runaway seen (QC pass; plausible cps) → keep; Windows qwen3 pack never installed → carry to T08.2/T09.5 (install the cu12 pack on a Windows runner or the laptop + --check).
Combined round to the T04.5 Builder:
 (1) record the thresholds/cps/VRAM/RTF from E-0260 (0.6B) and E-0263 (1.7B);
 (2) R1-1…R1-3;
 (3) the RTF investigation (report-only this round): profile to find why RTF ≈ 2.3 regardless of GPU/size/precision; list upstream-sanctioned options with expected effect; NO behaviour change unless trivially safe; the Orchestrator decides follow-up vs this PR;
 (4) the model card: both GPUs' figures; the "T4 = fp32 worst case" note; RTF > 1 as a known issue (render time).
Then round 2 → the same Reviewer.

### E-0265 · 2026-12-27 (Asia/Colombo) · T04.5 · ANSWER + DECISION + REVIEW-PROMPT (round 2)
Context: T04.5 round-2 handoff. PR #35 head 2cb705e (2 commits on f61e9d8); mergeable clean; 13/13 success; worker/ and packs/ byte-unchanged since f61e9d8 (verified), so the GPU runs apply. validate --release passes (exit 0). 30 rows provisional:false; VRAM/RTF recorded; R1-1 (style_params validated at create, incl. spec.style), R1-2 and R1-3 fixed.
Builder decisions — confirmed:
 (1) min_ram_gb 8.0 (0.6B) / 12.0 (1.7B), both labelled policy;
 (2) model-level hardware = the smallest checkpoint (6.5 GB/8.0 GB, RTF null);
 (3) a not-installed checkpoint gets a capability-only check;
 (4) a schema-cache miss loads the model once in sync voices.create → the same known limit as clone import (E-0215);
 (5) the two test adjustments.
 The SHORTCUT (a flat-schema validator; the worker validates fully) is accepted.
Speed investigation (RTF ≈ 2.3):
 - CPU profile: token loop 56% (the nested 15-token predictor generate() 41%), 12 Hz decode 44%; our adapter negligible (1.4 ms + 3.8 ms WAV write).
 - A tiny-width model shows about 8,500 small ops and 65 scalar syncs per frame, so overhead-bound (~20 µs/op inferred).
 - Upstream reports agree (#89, #132).
 - Options: (1) batching via the official list inputs (est. 2.3–5.7×; changes per-seed output, so it touches the cache key/protocol/render plan); (2) two workers per GPU (~2×?; VRAM ×2; changes B6); (3) torch.compile of the decoder (PR #191, not released); (4) CUDA graphs (PR #380 / a third-party package that conflicts with D2); (5) FA2 excluded; (6) no streaming in 0.1.1; (7) max_new_tokens only caps runaways; (8) vLLM-Omni a separate stack.
 - Nothing was changed.
Decision: merge T04.5 as is (after round 2). NEW TASK (Orchestrator authority, to be added to SPEC Part D via the next SPEC-touching PR): **T04.9 "Qwen3 throughput: GPU profile + batched synthesis"**:
 - depends on T04.5; it must land before T05.5 (the render executor) settles its call pattern;
 - step 1 is one Colab run that takes a GPU profile and times batches of 1/4/8;
 - then decide batching (protocol worker.synthesize_batch, the render-plan grouping, and the cache-key implications of batch make-up on per-seed output, B9) vs the option-2 fallback;
 - [GPU].
 Also carried: possible pacing drift in clone mode (upstream PR #362; Base cps 17.9 vs CustomVoice 13.6) → listen at T08.3; changing non_streaming_mode needs a GPU run.
Round 2 → the same non-Opus Reviewer.

### E-0266 · 2026-12-27 (Asia/Colombo) · T04.5 · VERDICT
Context: Reviewer (same non-Opus session) round 2 on PR #35 @2cb705e: APPROVED, with 1 Nit.
 - core 589 / worker 106 / fake contract 11; validate --release valid; worker/ and packs/ unchanged.
 - The style_params probe passes on all routes (refusals, 500 vs 501 characters, cache, the Chatterbox ranges, Kokoro).
 - All 30 limits recomputed with 0 mismatches; VRAM/RTF match.
 - The Reviewer couldn't see the raw reports (WER rows, cps, 12.67 GB); the Orchestrator logged them verbatim in E-0259/E-0260/E-0263 (owner pastes).
Findings and decisions:
 - R2-1 [Nit] {"instruct": ""} is refused on non-style checkpoints, while the adapter would accept empty → CARRY to the UI task exposing style controls (T07.5/T07.6): send only set params (omit unset/empty).
 - NOTE: the flat-schema validator `shortcut:` is listed in the handoff (it was, under SHORTCUTS) ✓.
 - NOTE: an uninstalled style checkpoint accepts unchecked values until installed (decided).
Decision: told the owner to merge PR #35 (normal merge; CI 13/13; GPU self-test passed, E-0259/60/63). After the merge: 3 active models (kokoro, chatterbox, qwen3). Available: T04.6, T04.7, T04.9 (new, to be added to SPEC), T05.2, T05.3, T06.3, T06.4 (glass gated).
