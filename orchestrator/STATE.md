# Orchestrator state — snapshot

Last updated: 2026-12-12 12:51 (Asia/Colombo) · last entry: E-0181
Current log file: `CONTEXT3.md` (E-0118 onward). Older: `CONTEXT2.md` (E-0058 … E-0117), `CONTEXT.md` (E-0001 … E-0057).

## ★ IMPORTANT (owner, E-0066)
**T03.4 was the task marked IMPORTANT** (engine-pack spike). If the owner asks "what was the task marked important?" → answer **T03.4**, and say it is done: merged as PR #11 on 2026-11-14 (E-0073), [REVIEW] gate signed off (E-0072); its findings became T03.5, merged as PR #16, and the first real Windows pack install passed (E-0117).

## Where the project is
- **Phase 0 complete** (T00.1–T00.4; E-0046). **Phase 1 complete** (T01.1–T01.6; E-0096).
- **Phase 2 complete** (T02.1–T02.8; E-0172). Also merged: T03.1–T03.7 (Phase 3).
- `master` at `cdbef8e` (PR #26 merge). Default branch `master`. Merge method: **normal merge** (E-0021) — never tell the owner to squash.
- Open PRs: **#27 T03.8** — APPROVED in round 1 (E-0181), head 3a82a77; waiting for the owner to merge (normal merge). T03.9: handoff not pasted yet → Opus Reviewer plus the Orchestrator's [REVIEW] gate (the owner confirms if espeak-ng is shipped). Both from cdbef8e; the second to merge rebases.
- CI: ci.yml (core/worker/app on windows-latest + ubuntu-latest), catalog.yml (PRs on catalog/** + weekly), slow.yml (weekly + workflow_dispatch; real CPU smoke-pack install — first run 43719877209 passed on both OSes, E-0117).
- Releases/tags: `deps-v1` (Pre-release, 8 assets, verified E-0036). Milestones: none yet (M1 after T05.8).

## Tasks
- Merged (PR): T00.1 #2, T00.2 #3, T00.3 #4, T00.4 #5, T01.1 #6, T01.2 #7, T02.1 #8, T01.6 #9, T01.4 #10, T03.4 #11, T01.5 #12, T01.3 #13, T02.2 #14, T03.1 #15, T03.5 #16, T02.3 #18, T03.2 #17, T02.4 #19, T02.5 #20, T02.6 #21, T03.3 #22, T02.7 #23, T03.6 #24, T02.8 #25, T03.7 #26.
- **Available, not started** (prompt only when the owner asks; E-0057): T06.1 Electron + React + TS scaffold.
- Unlock map: T03.6 ← T03.2 + T01.6 + T01.3; T03.8 ← T03.7 + T03.5 + T01.3; T02.4/T02.5 ← T02.3; T06.2 ← T06.1 + T01.3; T04.1 ← T03.7 + T03.9 + T03.6.

## Waiting on the owner
1. Merge PR #27 (T03.8); paste the T03.9 handoff (rebase needed after #27).
2. UI look DECIDED by the owner: Apple-style **Liquid Glass**, with real refraction/lensing, specular edges and chromatic fringing, NOT just blur (E-0165). Before T06.4: get the owner's phone screenshots and run a small glass spike (SVG feDisplacementMap in backdrop-filter, Chromium-only; it refracts only in-app content; desktop see-through only via Windows acrylic/mica, which is blur only; check perf on the owner's laptop; reduce-transparency fallback, A6).
3. Before any non-Claude agent builds a pack task: add `download-r2.pytorch.org` to that agent's cloud environment (already in the owner's Claude env) (E-0069).

## Pending GPU runs / open questions
None.

## Reviewer model policy (as practised)
Fresh Claude session per review; Sonnet by default; **Opus** for catalog, packs, licences, defaults, parsers of untrusted input, concurrency; always a different model from the Builder's. Rebase-only prompt first when a PR conflicts with master; review once on the rebased branch. Same Reviewer session for later rounds. Round 3 CHANGES REQUESTED → rethink (CLAUDE.md).

## Standing notes for prompts (by task)
- **All Builder prompts:** owner authorizes pushing to `task/<ID>-<slug>` and opening the PR even from a `claude/…` session branch (E-0004); source `scripts/dev-env.*` first, venv Python (`core/.venv`), no `.npmrc` (E-0016); fetch_deps.py via the venv Python (E-0027); every subprocess passes stdout explicitly, never inherits it (E-0052); one -32602 mechanism = `SkaldError(kind, …, code=INVALID_PARAMS)` (E-0086); RPC methods are registered in `rpc/methods.py:register_all` (E-0090); spec "YAML" fixture defs = TOML via tomllib (E-0049); pysbd SyntaxWarning needs a scoped ignore under `filterwarnings = error` (E-0048).
- **Reviewer prompts:** read-only, no pushes or PR comments; verify handoffs against the PR (E-0009, E-0030).
- **T02.4 (done, PR #19; E-0130–E-0137) / T02.5 (in progress; decisions E-0130):** build on load_epub_book's Book; paragraph ids are p_ + 16 hex of sha256(chapter_id\0index\0text) (E-0119).
- **T02.3 (done, PR #18; history E-0119–E-0122):** reuse T02.2's `resolve_body_slices`/`walk_body_slice` unchanged (slices in document order, paired `anchor`, dangling slices empty; pre-anchor text in the first chapter; comments/PIs skipped) (E-0099, E-0101, E-0103); acceptance check "paragraph text count = D2 count (± boundary spaces)"; carry T02.2 R3-1 (pin a dangling entry's position: nav a, gone, c, b) and T00.1 R1-1 (docs/defaults.md C1.1 item 5: alt text / note bodies skipped "by default") (E-0011); Paragraph.is_heading is provisional (E-0076); D1–D4 in Appendix 3 apply.
- **T02.7:** EPUB 2 `<guide>` and `role="doc-*"` are not used for suggested skips (E-0099); remote spine item → epub_invalid and pre-anchor sections don't flag the first chapter (ruled, Appendix 3).
- **T03.2 (done, PR #17; E-0119, E-0124–E-0128 — userData via SKALD_DATA_DIR, new kind catalog_invalid, 5 MiB cap, schema-only validation):** checkpoint/revision ids are unique per parent, not globally (E-0107); add a test that catalog.validate deletes each downloaded file after verification (T03.1 R2-1, E-0109).
- **T03.3 (done, PR #22; E-0144, E-0150–E-0155):** a driver ≥ the CUDA 12.x minor-version floor (525.60.13 / 528.33) but < the 12.6 toolkit driver (560.28.03 / 560.76) → "may not work" (PTX-JIT caveat), not a clean fit (E-0114); don't promise Pascal (sm_61) until confirmed on a real card; a future cu13 accelerator drops Maxwell/Pascal/Volta (D9) (E-0069).
- **T04.1 (carry from T03.7, E-0175):** R1-4 Ponytail cleanup of worker protocol.py (_write_lock; generic register dispatch → a plain dict; the 3-level serialization fallback; the duplicated synth/design tails; _run_check reusing protect); add the torch/gpu markers to the contract suite; map torch OOM → out_of_memory.
- **T04.1 (carry from T03.6, E-0163):** FIRST R1-1 licence-URL exactness tests (url.upper() and url+"/" rejected in accept_license; install refuses when the catalog URL differs only by case or a trailing /); R1-2 a test that .complete exists inside .part at the moment of the rename; R1-4 tests for DownloadCancelled → JobCancelled and for PermissionError retry exhaustion → model_download_failed; R1-3 a remove renames <rev> → <rev>.removing (or deletes .complete) before rmtree, and the scan skips it; R1-5 a pack counts as in use if any revision on it is in _ACTIVE_REVISION_OPS or has a .part; R1-6 the update no-op ensures the pack (or documents why not) via a shared already-installed helper.
- **T03.6 (done, PR #24):** models.remove surfaces PackManager's "already in progress" SkaldError (T03.5 R2-3, E-0116); map net.DownloadCancelled → JobCancelled (E-0056).
- **T03.7 (done, PR #26):** adapter registry = module-level dict literal `ADAPTER_VERSIONS = {"<family>": "<semver>"}` in worker/skald_worker/adapters/__init__.py, read by T03.1 via ast.literal_eval (E-0097); worker/pyproject.toml must land with ≥1 test or CI pytest exits 5 (E-0041); evaluate an fd-level stdout redirect (os.dup/os.dup2) — model libraries may print from C (E-0052).
- **T05.x:** ChunkStatus.status/attempts are provisional (E-0076); a JobContext notify callback that raises fails the job (accepted, E-0092).
- **T06.1:** keep the BrowserWindow options (transparent, backgroundMaterial, frame) easy to change for the Liquid Glass UI (E-0165); setup-node@v7 `package-manager-cache: true` vs the .cache/npm step (E-0044); `npm ci` will run inside the core/worker CI jobs once app/package-lock.json exists (E-0041).
- **T06.x / T07.1:** a book.import job writes to the project root captured at submit; if the user switches projects mid-import, the old project still receives the book (E-0159).
- **T06.2:** core.ts passes SKALD_STORAGE_DIR only when the user chose a storage folder (F1, E-0071).
- **T06.3:** ProjectManifest allows extra keys (TS index signature); the UI ignores unknown keys and never sends them back modified (E-0088).
- **T07.2:** when a GPU exists but is blocked (old driver, too little VRAM) and the cpu tier is used, consider showing the GPU blocker as a hint; fit.py may need to expose it (E-0152).
- **T07.1:** recent.json must be a JSON array of objects with at least "path" (absolute project folder); the core reads it for model pins (E-0157).
- **T05.x (render):** write <project>/models.lock.json = {schema_version: 1, models: [PinnedModelRecord]} (E-0157).
- **T07.10:** storage-folder move per G11 incl. python/ (E-0070, E-0072); default storage %LOCALAPPDATA%\Skald / ~/.local/share/Skald (G3); "Free up space" retries cleans remove() skipped while other ops ran + a test for that branch; consider a storage-wide lock while pruning (T03.5 R2-1/R2-2, E-0116).
- **T02.6 (done, PR #21; E-0144–E-0148):** carry T02.5 R1-1 (make _ci_key consistent with re for İ: casefold "i̇" → "i"; drop the pragma; tests for İstanbul and for rules i/İ on İ → rule 1), R1-2 (a casefold-fallback test: σίσυφος vs ΣΊΣΥΦΟΣ) and R1-3 (defaults.md: U+2028/2029 → space, \r\n → \n) (E-0142); chunk the SYNTHESIS text (lexicon(normalize(display))); a paragraph may contain "\n" (from <br> or a markdown hardbreak) (E-0130).
- **T02.7:** add T02.4 R3-1 tests (BE-side 29%/30% cadence pair; a decoded-text \x0b/\f case) (E-0137); job.log a warning when TextImport.guessed is true; sync docs/defaults.md "C1.1 Import (TXT and Markdown)" item 1 to the final Appendix 3 encoding row (5% + ≥ 8 C0-byte gate; dominant-parity cadence) (E-0136); chapters with zero paragraphs can exist (dangling EPUB anchors, an image-only Markdown h1); book.get and the UI must handle them (E-0134).
- **T07.7:** lexicon rules for CJK need whole_word off (whole-word never matches inside CJK runs) (E-0130).
- **T02.8 [REVIEW] sign-off:** the row is in PR #26 (T03.7), so it lands on master when #26 merges (E-0174).
- **T02.8 (done once #25 merges):** carry T02.7 R1-1 (a test for cleanup when the cover or book.json write fails), R1-2 (no book → lexicon counts 0), R1-3 (cancel at a later chapter and at the pre-save checkpoint) and R1-6 (Appendix 3 row: load_epub_import, not load_epub_book) (E-0159); fix T02.3 R1-1 (heading_depth from start_el's h1–h6 ancestors when an anchor sits inside a heading, plus a test) and decide R1-2 (<pre> keeps its line breaks like <br>?) (E-0122); decide whether figure captions (figcaption, Gutenberg div.fig) are skipped by default; Gutenberg header/licence chapters and untagged Contents/ILLUSTRATIONS tables go into the text-review skim (E-0121).
- **T05.4:** add T02.6 R2-1 guard tests ("abcd\u200cefgh" and "abcd\U0001f3fdefgh" at max_chars 4); split_paragraph must return (role, sentences, SOURCE separators) so re-packing stays exact (E-0148); record the T02.6 accepted limits in Appendix 3 — a hard split may fall after a virama (splitting an Indic conjunct), and a grapheme longer than max_chars is cut (only for single words/graphemes over max_chars) (E-0147); split sentences ONCE and cache them; re-pack per checkpoint max_chars (packing is under 2% of the cost, pysbd about 95%). Add split → [(role, [sentences])] and pack_spans(spans, max_chars) entry points, with chunk_paragraph composing them. Sentence has no role → store the role per span or re-derive it with the dialogue pass (0.17 s/10k) (E-0146).
- **T05.4:** carry the quote state across paragraphs so the closing paragraph of a multi-paragraph speech (a stray closer) isn't flagged (E-0146).
- **First task touching workers/manager.py (T05.5 or T04.1), carry from T03.8 (E-0181):** R1-1 count spawns in the crash/timeout tests (exactly 2/1/2); R1-3 plant sibling files in the temp-cleanup test; R1-5 cap stderr lines at about 8 KB; R1-6 shutdown during a call → SkaldError; R1-4 optional Ponytail (a _retire helper replacing the 6 copies; drop the unused WorkerLoadInfo fields / unload_idle API).
- **T03.9 decision round:** also record the T03.8 Builder decisions 1 (unregister after a call), 3 (pack_dir), 4 (OOM in stderr → no retry) and the --worker --check passthrough in Appendix 3 (T03.8 R1-2, E-0181).
- **T03.8 (done once #27 merges):** add a one-line mention of the worker's stdin protection (dup fd 0 private + devnull onto 0) to the Appendix 3 T03.7 row (E-0177); the worker is strictly sequential, so treat each worker as a single in-flight call and never wait for a reply to anything sent mid-synthesize; after a terminate, delete any .<stem>.*.tmp.wav next to the awaited out_path (E-0175); cancel = terminate the worker process (no worker.cancel; E-0167); add a core-side test that the worker's error kinds are a subset of ErrorKind; fake_mode crash exists for the restart-once test.
- **T05.4 / T03.8:** the fit result carries gpu_index → use it to choose the CUDA device (e.g. CUDA_VISIBLE_DEVICES) for the worker (E-0144).
- **T08.3:** listen for British ‘…’ dialogue (not detected) and for continued-speech paragraphs (E-0144).
- **T09.1:** the frozen core needs `catalog/catalog.json` and `worker/skald_worker/adapters/__init__.py` as data files under sys._MEIPASS (T03.2 resource-root helper, E-0119); test fixtures (incl. Gutenberg EPUBs) are never packaged (E-0060); exclude vendor/*/.tmp-*, .old-*, vendor/.downloads, ffplay/doc/man (E-0027).
- **T09.2 / T06.1:** Electron app name must be "Skald" so userData matches the core's fallback (%APPDATA%\Skald, ~/.config/Skald; E-0119). CLEANUP.md must list userData paths and the default storage folder (E-0009, E-0070).
- **T09.4:** ffmpeg LGPL-3.0-or-later text + source link (E-0024); soundfile/libsndfile LGPL-2.1 (E-0048); NVIDIA terms for GPU packs (G12, E-0070).
- **Packs/mirror:** never mirror or redistribute pack wheels anywhere (owner, G12); a uv bump needs a new mirror tag deps-v2, Pre-release, verify every asset (E-0027, E-0031, E-0034, E-0036).
- **When touched next:** T02.8 R1-1 — the test_book_rpc later-chapter cancel test must prove the cancel happens before the loader finishes (record the on_chapter indices plus a loader-returned flag) (E-0170); T03.3 R2-1 — test that _find_nvidia_smi is called once across two probes when nvidia-smi is not found (hardware/, E-0155); slow.yml's `.cache/uv` step is ineffective (E-0117); make_epubs.py unused "font_obfuscation" alias + include_font/font_href fallback (E-0063); fetch_deps.py redundant except classes (E-0031).
- **Open item:** who creates `core/requirements.lock` (B3)? Decide by T04.1/T09.1 (E-0020).

## Recommended next step
Wait for the T03.8 / T03.9 handoffs (then T04.1 Kokoro unlocks). Available on request: T06.1. Prompts only on request (E-0057).
