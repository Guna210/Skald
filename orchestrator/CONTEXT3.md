# Orchestrator log — CONTEXT3.md

File 3. First entry: E-0118. Previous file: `CONTEXT2.md` (E-0058 … E-0117; closed at ~92 KB, past the ~50 KB threshold in CLAUDE.md). Older: `CONTEXT.md` (E-0001 … E-0057).
Append-only. Mistakes are corrected by a new `CORRECTION` entry, never by editing.
Times are Asia/Colombo.

---

### E-0118 · 2026-11-15 23:00 (Asia/Colombo) · — · NOTE
Context: Owner asked whether the context file is up to date for compaction. Orchestrator branch was fully pushed (0a753e4); CONTEXT2.md had reached ~92 KB / 60 entries.
Decision: Started CONTEXT3.md (this file). Rewrote STATE.md as a clean snapshot: removed finished deferred items (T01.2 R2-1/R2-2 done in T01.4; T02.1 R2-2 done in T02.2) and obsolete "decisions not yet in SPEC" (all now on master); grouped standing notes by the task they feed; fixed the garbled "recommended next step".
State at this point: master 3228b4a (PR #16). Merged PRs #2–#16 (T00.1–T00.4, T01.1–T01.6, T02.1, T02.2, T03.1, T03.4, T03.5). No open PRs. Available: T02.3, T03.2, T03.3, T03.7, T03.9, T06.1.
Follow-up: none.

### E-0119 · 2026-11-22 18:30 (Asia/Colombo) · T02.3, T03.2 · TASK-ASSIGNED
Context: Owner asked for the T02.3 and T03.2 prompts. Both from master 3228b4a, in parallel (separate code areas; both append Appendix 3 rows → the second PR to merge rebases).
Decisions in the prompts (Builders record them in Appendix 3):
T02.3 XHTML → paragraphs:
 - Reuse T02.2's resolve_body_slices/walk_body_slice and _collapse_ws unchanged (E-0099/E-0101/E-0103); expected paragraphs come from `[[expected.chapters]].paragraphs` in the TOML defs (independent of the parser).
 - Entry point `load_epub_book(path) -> Book` (what T02.7 calls). cover_path/source_path left None (T02.7 fills them when it writes the project).
 - Chapter.included = linear and not suggested_skip; title/linear/skip_reasons from T02.2.
 - Deterministic ids: chapter `ch_` + first 8 hex of sha256(f"{index}\0{full_href}"); paragraph `p_` + first 16 hex of sha256(chapter_id \0 paragraph index \0 text) — 64-bit to make collisions negligible (32-bit would be ~1% for a 10k-paragraph book). Amends B9's id rule for chapters too (deterministic output, golden-testable).
 - `<br>` → "\n" (strip each line, drop empty lines); table rows → cells joined by one space (fixture 05); h1–h6 → is_heading=True (provisional, E-0076); noteref elements (epub:type noteref, role doc-noteref) removed with their text, tails kept; note bodies (epub:type footnote/endnote, role doc-footnote/doc-endnote) skipped; img skipped (alt never read); script/style ignored.
 - NEW: page-break markers (epub:type="pagebreak", role="doc-pagebreak") skipped (page numbers must not be read aloud); `<rt>`/`<rp>` skipped (ruby annotations duplicate the base text). Both → docs/defaults.md + Appendix 3.
 - Acceptance sanity check: for chapters without notes, tables, <br> or page breaks, paragraphs joined by single spaces have the D2 length (± boundary spaces).
 - Carry T02.2 R3-1 (pin a dangling entry's position: nav a, gone, c, b) and T00.1 R1-1 (docs/defaults.md C1.1 item 5: alt text / note bodies skipped "by default").
T03.2 Catalog fetch, cache, compatibility:
 - NEW: core resolves <userData> via storage.py get_data_dir(): SKALD_DATA_DIR (T06.2 already passes it) → SKALD_DEV_DATA → Electron's default (Windows %APPDATA%\Skald, Linux $XDG_CONFIG_HOME/Skald, default ~/.config/Skald) — needed by the headless CLI (T05.8) too. catalog.cache.json lives there.
 - URL constant https://raw.githubusercontent.com/Guna210/Skald/master/catalog/catalog.json; override env SKALD_CATALOG_URL (dev/tests) + function parameter.
 - Remote catalog = untrusted input: 5 MiB cap via a new optional `max_bytes` on net.get_json (http_error over the cap); validate with the Pydantic `Catalog` schema only — NOT the CLI validator's repo checks (model cards, adapter registry, network), because the app must ignore unknown-adapter entries, not reject the catalog. Any parse/validation failure (incl. RecursionError) never crashes the core.
 - NEW ErrorKind `catalog_invalid` (B8 + ErrorKind): refresh job fails with it on an invalid remote catalog, job.log warning says why, cache untouched. schema_version newer than the app's → catalog_invalid with details reason "schema_too_new" and a hint to update Skald. Network errors keep net.py's kinds. Policy recorded: a catalog change an older app can't parse must bump schema_version (schema is extra="forbid").
 - Bundled fallback: no committed copy (would drift). One resource-root helper: dev = repo root (reuse validate.py's _REPO_ROOT), frozen = sys._MEIPASS; bundled catalog = <root>/catalog/catalog.json; adapter registry = <root>/worker/skald_worker/adapters/__init__.py via load_adapter_versions. T09.1 must ship both as data files.
 - catalog.get (sync): cache if valid, else bundled (warning logged if the cache is corrupt); result says `source: "cache"|"bundled"`. Annotations: revision compatible/reason with reason ∈ adapter_missing > adapter_too_old > app_too_old (app version skald_core.__version__ vs top-level min_app_version); checkpoint = its default revision's; model compatible = any checkpoint compatible. installed = `<storage>/models/<model>/<ckpt>/<rev>/.complete` exists (T03.6 writes it; T04.1 may refine for bundled revisions — provisional). update_available: checkpoint has an installed revision, its default revision is not installed and is compatible; model = any checkpoint; revision = installed and not the checkpoint's (compatible, uninstalled) default. fit = null stub (T03.3 fills).
 - Response models in skald_core/schemas, added to the schema export. Atomic write via the existing T01.5 helper. Two concurrent refreshes: atomic replace is enough, no lock.
 - Carry T03.1 R2-1: test that catalog.validate --network deletes each downloaded file after verification.
Reviewer plan: fresh Claude Opus for both (untrusted-input parsers), different model from each Builder.
Follow-up: owner opens two Builder sessions.

### E-0120 · 2026-11-22 19:10 (Asia/Colombo) · T02.3 · QUESTION + ANSWER
Context: T02.3 Builder Q1: fixture 02_epub2_ncx_only.toml body_xhtml line 31 has "…whenever the cold evening rain…", but expected.chapters[1].paragraphs[2] (line 71) omits "cold ". All other fixtures match 100%; every fixture without notes/tables/<br>/page breaks matches the D2 count exactly. Orchestrator confirmed both lines on master 3228b4a. Until now no test compared the expected paragraph text (test_epub_fixtures.py only asserts the list is non-empty), so the typo was never caught.
Decision: Option (a): add "cold " to line 71 only. Record it in Appendix 3 as a fixture-expectation correction approved by the Orchestrator.
Why: the expectation contradicts its own input, so this is a transcription typo, not a golden value edited to make a test pass. The input is right and its EPUB is committed. Its D2 counts were verified independently in the T02.1/T02.2 reviews, and changing the input would churn those bytes and counts for no gain. The Reviewer will check that the diff to the defs is exactly this one line.
Follow-up: tell the T02.3 Reviewer to confirm that no other expected value changed.

### E-0121 · 2026-11-22 19:40 (Asia/Colombo) · T02.3 · REVIEW-PROMPT
Context: T02.3 round-1 handoff (Antigravity / Gemini 2.5 Pro), PR #18 `task/T02.3-xhtml-paragraphs` @c44f4ce. Checked by the Orchestrator:
 - three commits on master 3228b4a, which is an ancestor;
 - 7 files, +724/−3: xhtml.py +287, test_xhtml_paragraphs.py +372, test_epub_structure.py +57 (R3-1), book/__init__ +2, SPEC.md (3 Appendix 3 rows + index tick), docs/defaults.md item 5, fixture 02 line 71;
 - epub.py UNCHANGED; the only fixture change is the approved line-71 "cold " fix (E-0120);
 - all 12 CI checks green at c44f4ce;
 - no secrets in the diff.
The Builder reports 243 passed. PR #17 (T03.2) is also open; its handoff has not been pasted yet.
Builder's own decisions:
 - `<br>` normalization also inside table cells; empty and &nbsp;-only cells are omitted before joining;
 - a final buffer flush, in xhtml.py's walker callbacks, so a slice that starts mid-`<p>` (an anchor inside a paragraph) still emits its text.
Builder's follow-ups on the public-domain EPUBs:
 - Gutenberg header, credits and licence chapters; untagged Contents and ILLUSTRATIONS tables;
 - Christmas Carol illustration captions (div.fig span) read mid-stave, duplicating the headings;
 - no class="pagenum" spans in either book.
Decision: Send to a fresh Claude Opus Reviewer (the Builder was Gemini; parser of untrusted input). FOCUS:
 - mid-paragraph anchor start and end: no duplicate or lost text across adjacent chapters;
 - skipped subtrees keep their tails (noteref, aside, img, pagebreak, rt);
 - mixed-content containers;
 - the id hash input is the final text;
 - the tests are meaningful (paragraph equality for every fixture, D2 sanity, noteref beside punctuation, id uniqueness);
 - nesting depth vs recursion;
 - Appendix 3 rows faithful to E-0119/E-0120.
Not findings (planned follow-ups): Gutenberg boilerplate and licence chapters are content for T02.8's text-review skim and T07.4's skip toggles. Figure captions (figcaption, Gutenberg div.fig) are not covered by C1.1 → decide at T02.8 whether to skip captions by default.
Follow-up: owner runs the Reviewer.

### E-0122 · 2026-11-22 20:30 (Asia/Colombo) · T02.3 · VERDICT
Context: Reviewer (fresh Claude Opus) round 1 on PR #18 @c44f4ce: APPROVED.
 - Checks: ruff and format clean; mypy clean (26 files); the targeted tests pass (60). The full suite was not run in the Reviewer's sandbox (psutil and pytest-timeout missing); CI is green (12/12, E-0121).
 - Confirmed: epub.py unchanged; the only fixture change is line 71 of fixture 02; the paragraph-equality test is parametrized over all 12 defs.
 - 10 mutations were all caught (noteref text kept, rt kept, cells without a space, flush removed, <br> joined by a space, index dropped from the id hash, heading_depth never cleared, suggested_skip ignored, both page-break checks).
 - Ad-hoc cases OK: an anchor mid-<p> or mid-inline gives no duplicated or lost text (Builder decision 2 is correct); an anchor on a noteref loses nothing; tails are kept; 200 nesting levels work; 3000 levels hit lxml's 256-level limit, recover to an empty chapter with a warning, and never crash.
Findings:
 - R1-1 [Minor] an anchor inside a heading (<h2><a id/>Title</h2>) → the title gets is_heading=False, because on_enter(h2) never fires; no text is lost; the shipped Gutenberg books are not affected.
 - R1-2 [Nit] <pre> collapses to one line.
 - R1-3 [Nit] a nested table's cells come out of order; stray text in a table.
 - R1-4 [Nit] a document deeper than 256 levels → empty chapter plus a warning.
Decision: Merge PR #18 (normal merge; mergeable, clean, head c44f4ce, CI green).
 - R1-1 → deferred to T02.8 (golden text tests): initialise heading_depth from start_el's h1–h6 ancestors, plus a test.
 - R1-2 → deferred to T02.8: decide whether <pre> keeps its line breaks like <br> (verse), and record it.
 - R1-3 dropped (rare).
 - R1-4 noted (no code change; useful if a user reports an "empty chapter").
Why: no blockers or majors; R1-1 affects only the heading flag (used later for pauses), so T02.8 is early enough.
After merge: T02.4 (TXT/MD import) and T02.5 (normalization + lexicon) become available (both depend only on T02.3). Owner rule E-0057: announce them, no prompts until asked. PR #17 (T03.2) will need a rebase on the new master before its review (both PRs append Appendix 3).
Follow-up: owner merges PR #18.

### E-0123 · 2026-11-23 09:30 (Asia/Colombo) · T02.3 · MERGED
Context: Owner: "Merged #18". master is now `2e178c5` = "Merge pull request #18 from Guna210/task/T02.3-xhtml-paragraphs" (normal merge).
Decision: T02.3 is done. T02.4 (TXT/MD import) and T02.5 (normalization + lexicon) are now available; announced only (E-0057).
Follow-up: none.

### E-0124 · 2026-11-23 09:35 (Asia/Colombo) · T03.2 · FIX-PROMPT (before review)
Context: T03.2 round-1 handoff (Antigravity / Gemini 3.1 Pro), PR #17 `task/T03.2-catalog-client` @9fcf034. It has three commits on 3228b4a. The Builder reports 239 passed locally on Linux.
Problems found by the Orchestrator:
 (1) CI is red: `core (windows-latest)` failed in both the push and the PR run; every other job is green. The failing test is test_catalog_client.py::test_first_offline_launch_serves_bundled_copy_when_refresh_fails: "Timed out waiting for job.finished" after 5 s.
     Cause: the test simulates "offline" with a real closed localhost port (_unused_local_port). On Windows each refused connect takes about 2 s (TCP SYN retries), so 3 attempts (2 retries) exceed the 5 s wait.
     The "1 lockfile(s) out of date" line in the log is the expected output of test_make_locks' drift test, not a failure.
 (2) Since #18 merged, PR #17 conflicts with master in SPEC.md (both PRs append Appendix 3 rows and tick the Part D index).
Decision: send it back to the Builder before review, with one prompt for both problems.
 - Rebase onto master 2e178c5. Keep both sets of Appendix 3 rows (T02.3's rows first, then T03.2's) and both index ticks. Push with --force-with-lease.
 - Fix the test so "offline" is mocked: patch the client's fetch or the net layer to raise SkaldError("offline"), or use a session that raises requests.ConnectionError immediately.
 - Do NOT raise the timeout, skip on Windows or mark the test flaky. Use no closed-port tricks in any test. The local fake HTTP server used by the other tests passed on Windows and may stay.
Why: SPEC C2 says tests mock the network; a real-socket timing test is OS-dependent and flaky. One combined round avoids an extra rebase pass.
Follow-up: once CI is green on both OSes, send the review to a fresh Claude Opus (the Builder was Gemini; untrusted remote input). FOCUS to include:
 - the Builder's three decisions: get_text plus parse in the client; empty RPC params so the fetch URL can't be redirected over RPC; the .complete path guard against unsafe id segments;
 - net.get_json's RecursionError mapping to http_error vs catalog_invalid in the client;
 - B8 and ErrorKind consistency.

### E-0125 · 2026-11-23 10:30 (Asia/Colombo) · T03.2 · REVIEW-PROMPT
Context: T03.2 pre-review fix handoff (Antigravity / Gemini 3.1 Pro), PR #17 @bdc3bea. Verified by the Orchestrator:
 - The PR is rebased on master 2e178c5 (master is an ancestor) and is mergeable and clean.
 - range-diff: commits 1–2 identical (=); commit 3 differs only in SPEC context (the T02.3 rows now sit above the T03.2 rows); the new commit 4 holds the O-1 test fix.
 - 12 files, +1687/−55: client.py +411, net.py ±152, methods.py, schemas (+84 models, +16 exports), storage.py +26, five test files (no lines removed from test_net.py), SPEC.md (+4 Appendix 3 rows, B8 catalog_invalid, index tick).
 - CI: all 12 checks green at bdc3bea (push run 45128982364 and PR run 45128988017; core windows-latest now passes).
 - No secrets in the diff.
 - O-1 fixed (requests.Session.request mocked to raise ConnectionError; closed-port helper removed); O-2 fixed.
Note: net.py was refactored, not just extended. _get_response_with_retries became _request_with_retries(read_body, max_bytes); _decode_text became _decode_bytes; a new _read_bounded_body reads the body inside the retry loop. The T01.6 behaviour must be preserved.
Decision: Send to a fresh Claude Opus Reviewer (Builder Gemini; untrusted remote input; touches defaults/paths). FOCUS:
 1. Behaviour of the net.py refactor vs the T01.6 Appendix 3 rules: retry rules (2 retries, never on 4xx), error kinds, download/resume/Range untouched, and whether a mid-body read error is now retried (acceptable if bounded and tested).
 2. The max_bytes cap is enforced while streaming (Content-Length is not trusted).
 3. catalog_invalid vs http_error: the client parses the JSON itself, so a malformed or deeply nested remote catalog must reach catalog_invalid; no core crash.
 4. The cache is never overwritten on any failure, and the write is atomic.
 5. Bundled fallback and a corrupt cache.
 6. Annotation rules and the update_available matrix exactly as in E-0119 and Appendix 3; ids unique only per parent.
 7. get_data_dir order and its OS defaults.
 8. The Builder's decisions: empty RPC params, so the fetch URL can't be redirected over RPC (agree); the .complete path guard against unsafe id segments.
 9. Schema export includes the new models.
 10. The tests are meaningful (mutation-check a few).
 11. Appendix 3 and B8 match E-0119.
Follow-up: owner runs the Reviewer.

### E-0126 · 2026-11-23 12:00 (Asia/Colombo) · T03.2 · VERDICT + FIX-PROMPT
Context: Reviewer (fresh Claude Opus) round 1 on PR #17 @bdc3bea: CHANGES REQUESTED.
 - Checks: ruff, format and mypy clean; 260 passed; the validator reports the catalog valid.
 - Hostile payloads (100k-deep list and object, NaN, [], null, a bare string, an empty string, schema_version 2 / 99.0 / "9" / a 5000-digit integer, an extra key, a BOM): all give catalog_invalid; nothing escapes.
 - Mutations caught: reason precedence, cache write, max_bytes in refresh, bundled source label, the update_available "default compatible" rule.
 - Mutations survived: the streaming cap disabled; the backslash clause of the safe-segment guard.
 - Confirmed: the cache is untouched on every failure; the write is atomic; both-unusable → a clean catalog_invalid; no RPC path to the URL override; get_data_dir is correct and tested; the schema export is complete; Appendix 3 and B8 match E-0119; the net.py refactor preserves the T01.6 rules.
Findings:
 - R1-1 [Major] the only no-Content-Length cap test sends non-JSON through get_json, so it passes on "Invalid JSON", not on the cap; disabling the streaming check leaves all tests green.
 - R1-2 [Minor] the safe-segment guard is tested only with "../outside" (the \, \x00 and empty clauses are untested).
 - R1-3 [Minor] a mid-body drop is now retried for get_text/get_json (bounded by MAX_RETRIES; accepted), but untested.
 - R1-4 [Nit] _decode_bytes uses UTF-8 errors="replace" when no charset is declared (the old path used chardet); a BOM-prefixed catalog → catalog_invalid.
Decision: Round 2, test-only plus one comment.
 - Fix R1-1: a valid-JSON over-cap body without Content-Length through get_text; a Content-Length under the cap with a real body over it; assert details max_bytes/actual_bytes or the "exceeds max_bytes" message.
 - Fix R1-2: a parametrized test of _is_safe_id_segment ("", ".", "..", "a/b", "a\\b", "a\x00b", a normal id) plus one case through annotate_catalog.
 - Fix R1-3: a mid-body drop through get_text succeeds on retry; exhausted retries → the mapped kind.
 - R1-4: a code comment plus an Appendix 3 row (UTF-8 with replacement when no charset; a BOM-prefixed catalog is rejected as catalog_invalid; raw.githubusercontent sends charset=utf-8). No behaviour change.
Why: the cap is the main defence against a hostile or huge catalog and must be proven by a test that fails without it. The rest is cheap and in the same files.
Follow-up: the same Reviewer session for round 2.

### E-0127 · 2026-11-23 14:10 (Asia/Colombo) · T03.2 · REVIEW-PROMPT (round 2)
Context: T03.2 round-2 handoff (Gemini 3.1 Pro), PR #17 @1aa9275. Verified by the Orchestrator:
 - one new commit on bdc3bea (no force-push); master 2e178c5 unchanged; mergeable and clean;
 - 4 files, +127/−9: test_net.py +107, test_catalog_client.py ±27, SPEC.md +1 Appendix 3 row, net.py +1 comment line only (no production behaviour change);
 - CI green 12/12 at 1aa9275 (push run 45140380840, PR run 45140391224).
The Builder reports 269 passed and says both new cap tests fail with the streaming check disabled.
Builder decision: the "Content-Length under the cap, real body over it" case uses gzip (compressed length < max_bytes < decompressed length). This is the realistic case: a server can't send more than its Content-Length over HTTP/1.1, but a gzip bomb can expand.
Decision: round 2 goes to the same Opus Reviewer session. FOCUS:
 - re-run the two mutations that survived (cap disabled, backslash clause removed), plus the \x00 and empty-segment clauses;
 - with gzip, does the read stop early, keeping memory bounded by the cap rather than by the decompressed size?
 - the R1-3 tests (retry recovers; exhaustion → offline after 3 attempts);
 - the R1-4 comment and Appendix 3 row;
 - nothing else changed.
Follow-up: owner pastes into the round-1 Reviewer session.

### E-0128 · 2026-11-25 12:45 (Asia/Colombo) · T03.2 · VERDICT
Context: Reviewer (same Opus session) round 2 on PR #17 @1aa9275: APPROVED.
 - Checks: ruff, format and mypy clean; 269 passed; the diff is tests plus one comment plus one Appendix 3 row.
 - All mutations are now caught: the cap disabled (survived in round 1), the cap loosened ×100, and the backslash (survived in round 1), \x00, empty-segment and "."/".." clauses.
 - Gzip bomb (300 MB of zeros → 1.37 MB, with Content-Length, max_bytes 5 MiB) → http_error with actual_bytes 5,308,416 (the cap plus one chunk) and about 0 MB RSS growth, so memory is bounded by the cap.
 - The R1-3 tests use a real truncated chunked body; exhaustion → offline, matching T01.6.
 - R1-1…R1-4 fixed.
 - New: R2-1 [Nit] the unbounded resp.content branch is not covered by the mid-body retry tests (no caller in this task).
Decision: Merge PR #17 (normal merge; mergeable and clean, head 1aa9275, CI green 12/12, E-0127). R2-1 is dropped and noted: add a test if a caller of the unbounded branch appears.
After merge: T03.6 (model file installer, revisions, licence acceptance; it needs T03.2 + T01.6 + T01.3) becomes available. Announce only (E-0057).
Follow-up: owner merges PR #17.

### E-0129 · 2026-11-25 12:48 (Asia/Colombo) · T03.2 · MERGED
Context: Owner: "Merged #17". master is now 327927d = "Merge pull request #17 from Guna210/task/T03.2-catalog-client" (normal merge). The owner asked whether the 5 MB cap also stops real EPUBs.
Decision: Answered no. The 5 MiB cap (MAX_CATALOG_BYTES) is used only by catalog/client.py when it fetches catalog.json; net.py's max_bytes is optional and off by default; model downloads use download() with the catalog's pinned size and SHA-256. EPUBs are local files with no download cap; T02.2 refuses only books over 500 MB uncompressed (MAX_UNCOMPRESSED_BYTES), and a typical novel EPUB is 0.3–5 MB.
T03.2 is done. T03.6 is now available (announced only, E-0057). Available: T02.4, T02.5, T03.3, T03.6, T03.7, T03.9, T06.1.
Follow-up: none.

### E-0130 · 2026-11-25 12:51 (Asia/Colombo) · T02.4, T02.5 · TASK-ASSIGNED
Context: Owner asked for the T02.4 and T02.5 prompts. Both build on master 327927d, run in parallel (separate files) and append Appendix 3 rows; the second to merge rebases.
Decisions in the prompts (the Builders record them in Appendix 3 and docs/defaults.md):
T02.4 TXT/MD import (book/text_import.py):
 - Return `TextImport(book, encoding, guessed)` (a dataclass), so T02.7 can job.log the guess. No dispatcher (book.import, T02.7, picks by suffix).
 - Encoding:
   - a BOM (UTF-8, UTF-16 LE/BE) is used and not a guess;
   - else strict UTF-8 success is not a guess;
   - else guessed: NUL bytes mostly at odd/even positions → UTF-16 LE/BE, then cp1252 if it decodes, else latin-1.
   - No new dependency for this (no chardet/charset-normalizer). Line endings → \n.
 - Limits: files over 100 MB → unsupported_format (hint: too large); no non-whitespace text → unsupported_format.
 - TXT paragraphs = blank-line-separated blocks. Single newlines inside a block are hard wraps → one space (Gutenberg). Whitespace collapsed.
 - Chapter rules:
   - (a) a block whose first line matches ^(chapter|part|book)\b (case-insensitive, after stripping) and is ≤ 80 chars;
   - (b) a single-line block ≤ 80 chars preceded by ≥ 2 blank lines.
   - The heading block's lines are joined by a space into the first paragraph (is_heading=True). Title = the heading's first line.
   - Text before the first heading is its own chapter. Untitled chapters → "Chapter N". No heading at all → one chapter.
 - Book.title = the file stem; authors []; language None (set later in T02.7).
 - Chapters: linear True; suggested skip "short" (< 200 chars, D2 counting); included = not suggested_skip.
 - Ids: reuse T02.3's _chapter_id/_paragraph_id with href key f"L{start_line}" (1-based start line).
 - Markdown: NEW dependency markdown-it-py (MIT; mdurl MIT), pinned exactly; tables enabled.
   - h1/h2 (ATX or setext) start chapters; h3–h6 are heading paragraphs.
   - Paragraph, list-item, blockquote and table-row blocks → paragraphs (cells joined by one space).
   - Inline: text and code_inline kept; softbreak → space; hardbreak → "\n".
   - Skipped: images (alt text never read), html_block/html_inline tokens (the text between inline tags is kept), and fenced/indented code blocks (not narration — a default, so it goes in defaults.md).
   - Why the dependency: CommonMark edge cases (emphasis, links, setext, lists) are error-prone by regex.
 - Fixtures: generated in tests via tmp_path (bytes for the encodings), with expected chapters in the test tables.
 - Reviewer: Opus (parser of untrusted input).
T02.5 normalization + lexicon (text/normalize.py, text/lexicon.py; pure functions):
 - normalize:
   - NFC;
   - remove U+00AD soft hyphen and U+200B, U+2060, U+FEFF;
   - KEEP U+200C/U+200D (ZWNJ/ZWJ are meaningful in Indic and Persian scripts and in emoji sequences; Kokoro supports hi);
   - every Unicode whitespace run without "\n" → one ASCII space; a run containing "\n" → one "\n"; strip the ends;
   - quotes and dashes untouched.
 - Synthesis text = apply_lexicon(normalize(display)); the display text (Paragraph.text) is never changed. The cache key and T02.6 chunking use the synthesis text.
 - Lexicon matching:
   - rule words are normalized the same way; one compiled alternation, longest word first, ties broken by rule order (earlier wins);
   - per-alternative case flag ((?i:…) unless case_sensitive); re.escape every word;
   - whole-word boundaries = (?<!\w) and (?!\w), not \b, so "C++" and "Dr." work and the boundaries are Unicode-aware;
   - a single left-to-right pass: leftmost match, longest at that position; replaced text is never rescanned (no cascades);
   - the replacement is inserted as written (no case transfer);
   - whole-word never matches inside CJK runs (\w includes CJK) → CJK rules need whole_word=false; document it and note it for T07.7.
 - apply_lexicon returns (text, per-rule counts) plus a helper to total counts over a Book.
 - LexiconRule.word gets min_length=1 after stripping (whitespace-only rejected).
 - Reviewer: Sonnet (Builder must not be Sonnet).
Follow-up: owner opens two Builder sessions.

### E-0131 · 2026-11-25 13:49 (Asia/Colombo) · T02.4 · REVIEW-PROMPT
Context: T02.4 round-1 handoff (Antigravity / Gemini), PR #19 `task/T02.4-text-import` @69fdf1e. Verified by the Orchestrator:
 - 2 commits on master 327927d (an ancestor); mergeable and clean; CI green 12/12; no secrets;
 - 7 files, +938/−1: text_import.py +360, test_text_import.py +558, book/__init__ +4, test_imports +2, pyproject (+markdown-it-py==4.3.0), docs/defaults.md +8, SPEC.md (4 Appendix 3 rows plus the index tick);
 - epub.py and xhtml.py unchanged (their helpers are imported).
The Builder reports 289 passed; the Windows wheel was checked with pip download. PR #20 (T02.5) is also open; its handoff has not been pasted yet.
Builder decisions, all accepted by the Orchestrator:
 (1) The BOM-less UTF-16 NUL-cadence check runs BEFORE strict UTF-8, because ASCII-range UTF-16 is valid UTF-8 with embedded NULs.
 (2) Markdown h1/h2 also emit a leading heading paragraph (matching TXT and EPUB).
 (3) A pre-heading Markdown chapter is created only once real content appears (no empty "Chapter 1" from a leading image or comment).
Decision: Send to a fresh Claude Opus Reviewer (the Builder was Gemini; parser of untrusted input). FOCUS:
 - decision 1's threshold: a valid UTF-8 file with a few stray NULs must not be misread as UTF-16, and the guessed flag must be correct in every case;
 - both chapter rules and their negatives;
 - the Markdown token handling (nested lists and quotes, tables, html_inline keeping its text, code skipped);
 - pathological inputs: linear time, no RecursionError;
 - D2 "short" counting; ids via the T02.3 helpers with L{start_line}; no empty paragraphs;
 - the dependency pin and licence;
 - Appendix 3 and defaults.md match E-0130;
 - tests are meaningful (mutations).
Follow-up: owner runs the Reviewer.

### E-0132 · 2026-11-25 13:58 (Asia/Colombo) · T02.4 · VERDICT + FIX-PROMPT
Context: Reviewer (fresh Claude Opus) round 1 on PR #19 @69fdf1e: CHANGES REQUESTED.
 - Checks: 289 passed; ruff clean; mypy stub errors local to the venv only; deps MIT and pinned exactly.
 - About 60 crafted inputs; 30 mutations, 25 caught.
 - Pathological inputs are linear with no RecursionError (4 MB single line 0.04 s; 1M blank lines 0.05 s; 400k paragraphs TXT 2.7 s, MD 9.5 s; 5000-deep lists 2 s).
Findings:
 - R1-1 [Major] the BOM-less UTF-16 heuristic misfires both ways, silently:
     (a) ASCII/UTF-8 with a few stray NULs (64 bytes/4 NULs, 160/10, 1600/100) → UTF-16 garbage;
     (b) BOM-less CJK UTF-16 with no NULs and all bytes < 0x80 → UTF-8 with C0 controls and guessed=False.
     The mutants threshold=1 and the dominance change survive.
 - R1-2 [Minor] an image-only, code-only or over-nesting-limit Markdown file → a Book with 0 chapters and no error.
 - R1-3 [Minor] inline <br> is dropped with no separator ("worldnext").
 - R1-4 [Minor, Orchestrator call] rule (a) checks only the first line, which in wrapped prose is always ≤ 80 chars, so "Part of the…" / "Book lovers…" paragraphs become chapters.
 - R1-5 [Minor] missing tests: NUL threshold; a heading inside a blockquote (tok.level == 0); the size boundary.
 - R1-6 [Nits] footnote "^1"; a UTF-32-LE BOM read as UTF-16; odd-length UTF-16; an assert in production code; a second "C1.1 Import" heading in defaults.md.
Decision: round 2.
 - R1-1 → replace the heuristic with an Orchestrator-specified algorithm based on which C0 control bytes appear in the raw bytes:
     1. BOM: UTF-32 BOMs are checked before UTF-16; decode with it; not a guess.
     2. The raw bytes have no C0 controls except \t\n\r\f → 8-bit path: strict UTF-8 → not a guess; else cp1252 → latin-1, guessed.
     3. Only NULs among the C0 controls → NUL cadence (even length; at least 30% of one parity's positions are NUL and at most 5% of the other's) → UTF-16 LE/BE, strict, guessed; else the 8-bit path with NULs stripped, guessed.
     4. Other C0 controls present → the cadence test; else strict utf-16-le, then -be, accepted only if the decoded text has no C0 controls except whitespace (LE first: Notepad's "Unicode"; a BOM-less BE CJK file may be misread as LE — accepted and documented); else the 8-bit path with C0 controls stripped, guessed.
   guessed=False only for a BOM or for clean UTF-8 (no C0 controls). Tests: every case above, the Reviewer's crafted inputs (a)/(b), and Cyrillic and CJK UTF-16 LE.
 - R1-2 → zero chapters → unsupported_format in both loaders, with tests.
 - R1-3 → an html_inline <br>, <br/> or <br /> (case-insensitive) → hardbreak "\n" (consistent with EPUB); every other html_inline stays skipped; with a test.
 - R1-4 → tighten rule (a): additionally the heading block has at most 3 lines and its first line has at most 8 words (wrapped prose lines are about 10–12 words; Gutenberg headings like "CHAPTER I." / "BOOK THE FIRST" or "BOOK ONE\nRECALLED TO LIFE" still match). Record this in Appendix 3 and defaults.md, with tests both ways.
 - R1-5 → tests: a heading inside a blockquote doesn't start a chapter; the size limit at its boundary (patched constant: exactly at the limit OK, limit+1 → error); plus the R1-1 tests.
 - R1-6 → fix the UTF-32 BOM (part of R1-1 step 1) and replace the production assert with explicit handling. Drop the footnote "^1" (out of scope), odd-length UTF-16 and the defaults.md heading.
Why: silent mis-decoding is user-visible garbage; the C0-control signature separates real UTF-16 (CJK: about 12% of chars give a low byte below 0x20) from 8-bit text with stray NULs, which a NUL-count threshold alone cannot. R1-4 is a real Gutenberg risk, cheap to tighten.
Follow-up: the same Reviewer session for round 2.

### E-0133 · 2026-11-25 14:07 (Asia/Colombo) · T02.4 · REVIEW-PROMPT (round 2)
Context: T02.4 round-2 handoff (Gemini), PR #19 @8a54fe2. Verified by the Orchestrator:
 - one new commit on 69fdf1e (no force-push); master 327927d unchanged and an ancestor; mergeable and clean;
 - 4 files, +280/−100: text_import.py ±180, tests ±184, SPEC.md, defaults.md;
 - CI green 12/12 (PR run 45577455442, push run 45577444043).
The Builder reports 299 passed (30 under -O) and that local mutations made the stray-NUL tests (old heuristic) and the R1-4 tests (limits removed) fail.
Builder decision: also reject a book whose chapters all have no paragraphs (e.g. "# ![](pic.png)") → accepted.
One shortcut comment: "LE tried before BE, BOM-less BE CJK may decode as LE" → the documented known limit (E-0132); a decision, not a finding.
Decision: round 2 goes to the same Opus Reviewer session. FOCUS:
 - the algorithm matches E-0132 step by step (C0 definition, the cadence thresholds and which parity maps to LE/BE, strict decoding, the guessed flag on every branch);
 - re-run the round-1 crafted inputs and surviving mutants;
 - the R1-2/R1-3/R1-4/R1-5 tests; no regressions in the round-1 confirmations;
 - the Appendix 3 rows were replaced, not duplicated.
Follow-up: owner pastes into the round-1 Reviewer session. PR #20 (T02.5) is still open; its handoff has not been pasted yet.

### E-0134 · 2026-11-25 14:11 (Asia/Colombo) · T02.4 · VERDICT + FIX-PROMPT (round 3)
Context: Reviewer (same Opus session) round 2 on PR #19 @8a54fe2: CHANGES REQUESTED.
 - Checks: 299 passed (30 under -O); no regressions; timings unchanged (100k chapters 2.5 s; 300k paragraphs 6.9 s).
 - R1-2/R1-3/R1-4 fixed; R1-1 partly fixed: stray NULs, LE CJK/Cyrillic, ASCII LE/BE and UTF-32 BOMs are now right.
 - Appendix 3 rows were replaced in place (4 rows, no duplicates).
Findings:
 - R2-1 [Major] step 4: a single stray C0 byte in an even-length 8-bit file (e.g. a trailing DOS Ctrl-Z \x1a; b"caf\xe9 \x1a end") → strict UTF-16-LE garbage, because arbitrary even-length bytes are almost always valid UTF-16 and pass the no-C0 check by accident.
 - R2-2 [Minor] BOM-less UTF-16 whose NUL cadence is broken by a few code units with a NUL low byte (emoji low surrogate DE00, U+0100, U+3000) → other parity over 5% → cp1252 garbage; correct in round 1.
 - R2-3 [Minor] surviving mutants: the cadence thresholds; the even-length check; guessed=True on three branches; strict vs errors="replace"; skipping the decoded-text C0 check; the C0 set (\f/\t); the <br regex (no <brx> test); the heading limits (8→7, 3→2/4); first-line word counting at the 8-word boundary.
 - R2-4 [Nit] "# ![](p.png)" followed by a real chapter keeps an empty "Chapter 1" (auto-skipped as short); a 2-line heading block with a 40-word line (intended).
Decision: round 3, narrowly scoped. This is the last round before CLAUDE.md's rethink rule (a third CHANGES REQUESTED would trigger it).
 - R2-1 FIX: in step 4, try the strict UTF-16 decodes only when the C0 bytes are at least 5% of the code units (C0 count ≥ 0.05 × len/2). Real BOM-less UTF-16 has about 11% (CJK low bytes) up to about 100% (Cyrillic high byte 0x04). Otherwise go straight to the 8-bit path with the C0 bytes removed, guessed=True. Tests: a trailing \x1a on even and odd lengths, in UTF-8 English, UTF-8 with accents and cp1252 with accents → correct text with \x1a removed, guessed=True.
 - R2-2 FIX (cheap, restores the round-1 behaviour): in steps 3 and 4, if one parity is at least 30% NUL but the other is over 5%, still try strict UTF-16 for the dominant parity's endianness before falling back. Test: "a 😀 "×40 BOM-less utf-16-le → correct text.
 - R2-3 FIX: one assertion per surviving mutant, including a boundary pair for 30%/5% and assertions on the guessed flag for every branch.
 - R2-4: no change. Note for T02.7: chapters with zero paragraphs can exist (dangling EPUB anchors, an image-only Markdown h1); the UI must handle them.
 - Update the Appendix 3 encoding row in place.
Why: R2-1 is a silent-garbage bug for ordinary DOS-era TXT files; the 5% fraction guard separates real UTF-16 from stray bytes. R2-2 and R2-3 are a few lines each and close the remaining gaps.
Follow-up: the same Reviewer for round 3.

### E-0135 · 2026-11-25 14:22 (Asia/Colombo) · T02.4 · FIX-PROMPT (round 3, pre-review)
Context: T02.4 round-3 handoff (Gemini), PR #19 @31955d4. Verified by the Orchestrator:
 - one commit on 8a54fe2; 3 files (text_import.py ±41, tests +194, SPEC row in place); CI green 12/12 (runs 45579521916 and 45579515459); mergeable.
The Builder reports 308 passed and 20 mutants killed.
Orchestrator smoke test of _decode_text_bytes (extracted with stubs, 13 cases): correct for clean UTF-8 (\t/\f kept, not a guess), a trailing \x1a on even and odd lengths in a 1.7 KB English file, cp1252 odd length, stray NULs, BOM-less UTF-16 LE/BE ASCII, LE CJK, Cyrillic, emoji and mixed, and a UTF-8 BOM.
FAILS: the Reviewer's own R2-1 example b"caf\xe9 \x1a end" (12 bytes) → utf-16-le garbage '慣ᨠ攠摮'. One C0 byte passes the 5% gate because the file has only 6 code units (1×20 ≥ 6). The Builder's tests used longer inputs.
Decision: pre-review fix O-1 (an Orchestrator finding, so it is not a Reviewer round):
 - the step-4 gate also needs an absolute minimum of 8 C0 bytes (MIN_UTF16_C0_BYTES = 8);
 - add the exact 12-byte case and its odd-length variant as tests, plus a boundary pair at 7 and 8 C0 bytes;
 - update the Appendix 3 row in place.
Real BOM-less UTF-16 books have hundreds of C0 code units; inputs that small aren't books.
Why: sending it to review as-is would very likely give a third CHANGES REQUESTED (the CLAUDE.md rethink rule) for a one-line fix.
Follow-up: after the fix, the round-3 review goes to the same Opus session.

### E-0136 · 2026-11-25 14:41 (Asia/Colombo) · T02.4 · REVIEW-PROMPT (round 3)
Context: T02.4 O-1 handoff (Gemini), PR #19 @c8230f4. Verified by the Orchestrator:
 - one commit on 31955d4 (no force-push); master 327927d; mergeable and clean;
 - 3 files, +53/−9: MIN_UTF16_C0_BYTES = 8 plus the gate, tests, the SPEC row in place;
 - CI green 12/12 (runs 45581050520 and 45581039834).
The Builder reports 309 passed and the 3 O-1 mutants killed. The Builder also adjusted the existing cjk_high_bytes and c0_at_5 tests so they meet the 8-byte floor → accepted.
Orchestrator re-ran its 13-case smoke test: all correct now, including b"caf\xe9 \x1a end" → cp1252 "café  end" guessed=True.
Known drift: docs/defaults.md "C1.1 Import (TXT and Markdown)" item 1 still describes the round-2 heuristic (no 5%/8-byte gate; old "≤ 5%" cadence). Appendix 3 is correct and is the record of truth.
Decision: defaults.md sync DEFERRED to T02.7 (the next task touching import; it copies the Appendix 3 encoding row's wording). The Reviewer is told this is not a finding.
Round 3 goes to the same Opus session, covering R2-1…R2-3 plus O-1.
Follow-up: owner pastes into the Reviewer session.

### E-0137 · 2026-11-25 15:17 (Asia/Colombo) · T02.4 · VERDICT
Context: Reviewer (same Opus session) round 3 on PR #19 @c8230f4: APPROVED.
 - Checks: 309 passed; the scope is the 3 files; the Appendix 3 row was replaced in place and matches the code.
 - R2-1 and R2-2 fixed (trailing \x1a even/odd; b"caf\xe9 \x1a end"; emoji, U+0100 and U+3000 UTF-16 LE/BE).
 - No stray-NUL regression; book-scale BOM-less CJK, Cyrillic and mixed text decode correctly as LE.
 - 26 of 30 mutants caught.
Findings:
 - R3-1 [Minor] surviving mutants: the BE-side 30% boundary, and \x0b/\x0c in _C0_CHAR_RE (plus 2 equivalent even-length mutants).
 - R3-2 [Nit] a tiny BOM-less no-NUL UTF-16 file (< about 8 C0 code units, e.g. 13 CJK chars) → 8-bit garbage, guessed=True; irrelevant for books.
 - R3-3 [Nit] BOM-less BE CJK/Cyrillic → LE garbage, guessed=True (the accepted known limit).
Decision: Merge PR #19 (normal merge; mergeable and clean, head c8230f4, CI green 12/12, E-0136).
 - R3-1 → deferred to T02.7 (add a BE 29%/30% pair and a decoded-text \x0b/\f case while there).
 - R3-2 and R3-3 → accepted limits; guessed=True lets T02.7 warn in the job log.
After merge: T02.6 is NOT unlocked yet (it needs T02.5). PR #20 (T02.5) will need a rebase on the new master before review (both PRs append Appendix 3 and tick the index).
Lesson for future prompts: when a fix cites a Reviewer's exact failing input, tell the Builder to test with that exact input. This avoided a third round here (O-1, E-0135).
Follow-up: owner merges PR #19.

### E-0138 · 2026-11-26 11:01 (Asia/Colombo) · T02.4 · MERGED
Context: Owner: "Merged #19". master is now 651f8a9 = "Merge pull request #19 from Guna210/task/T02.4-text-import" (normal merge).
Decision: T02.4 is done. Nothing new unlocks (T02.6 needs T02.5; T02.7 needs T02.4 + T02.6 + T01.3 + T01.5).
Follow-up: none.

### E-0139 · 2026-11-26 11:01 (Asia/Colombo) · T02.5 · FIX-PROMPT (rebase before review)
Context: T02.5 round-1 handoff (Gemini / Antigravity), PR #20 `task/T02.5-normalize-lexicon` @31b03db. Verified by the Orchestrator:
 - 2 commits on 327927d; 7 files, +587/−5: text/lexicon.py +172, normalize.py +24, text/__init__ +10, schemas/models.py ±11, tests +367, defaults.md ±4, SPEC.md ±4;
 - CI green 12/12 at 31b03db; no secrets;
 - after #19 merged it CONFLICTS with master 651f8a9 in SPEC.md (Appendix 3 and the index tick); docs/defaults.md auto-merges.
The Builder reports 322 passed.
Builder decisions:
 (1) the special characters are removed before NFC (idempotence) → accepted;
 (2) a single alternation WITHOUT capturing groups; the winning rule is resolved via exact_map/ci_map buckets keyed on (len, casefold) with an re.fullmatch fallback; patterns cached with lru_cache(32). The Builder measured 500 capturing groups as about 26× slower;
 (3) count_lexicon_matches(book, rules).
Orchestrator read lexicon.py. Risks for the Reviewer:
 - the bucket lookup can miss when re's IGNORECASE matches but casefold changes the length (e.g. U+0130 İ → "i̇"): then "return matched  # pragma: no cover" silently gives neither a replacement nor a count;
 - with two rules on the same word but different whole_word or case flags, the resolution order must match the regex alternation's priority;
 - the added complexity vs Ponytail is justified only if the benchmark holds.
Decision:
 - Rebase-only prompt first: onto 651f8a9; keep the T02.4 rows (already on master) then the T02.5 rows; keep both index ticks; check the auto-merged docs/defaults.md keeps both the T02.4 TXT/MD section and the T02.5 C1.2 edits; --force-with-lease; CI green.
 - Then a fresh Claude Opus Reviewer, upgraded from Sonnet (E-0130), because of the custom resolution logic in decision 2.
Follow-up: owner pastes the rebase prompt into the T02.5 Builder session.

### E-0140 · 2026-11-26 11:48 (Asia/Colombo) · T02.5 · REVIEW-PROMPT
Context: T02.5 rebase handoff (Gemini / Antigravity), PR #20 @40b78f7. Verified by the Orchestrator:
 - rebased on 651f8a9 (an ancestor); mergeable and clean;
 - range-diff: the code commit is identical (=); the docs/SPEC commit differs only in merge context;
 - the diff vs master has exactly the 2 T02.5 Appendix 3 rows plus C1.2 items 1–2, and the T02.4 section is untouched;
 - CI green 12/12 (runs 45762799046 and 45762792872).
The Builder reports 362 passed (this now includes T02.4's tests).
Orchestrator smoke test of apply_lexicon on the branch:
 - "İstanbul and istanbul" with rule "istanbul" → only the lowercase one is replaced. re's simple case folding never matches İ, so the regex and the buckets agree and nothing is silently missed.
 - STRASSE vs straße: not matched (simple folding).
 - "New York, York" → NY, Y.
 - A case-sensitive "smith" (rule 0) plus a case-insensitive "Smith" (rule 1) on "Smith smith" → B, A (the tie goes to the earlier rule).
 - "cat category" with a whole-word "cat" (rule 0) and a substring "cat" (rule 1) → C, Degory.
 - Greek final sigma, the ǅ/ǆ titlecase digraph and the long s ſ → matched, with counts correct.
 So the E-0139 silent-miss risk was not reproduced; the Reviewer still probes it.
Decision: send to a fresh Claude Opus Reviewer (E-0139). FOCUS:
 - the bucket resolution of decision 2 vs the alternation's priority (try to hit "return matched  # pragma: no cover");
 - the leftmost-longest rule and no cascades;
 - whether the benchmark claim justifies the complexity (Ponytail), or whether a simpler correct design exists at acceptable speed;
 - the lru_cache key and any mutation hazards;
 - normalize's order and idempotence; the whitespace rules; ZWNJ/ZWJ kept;
 - the LexiconRule constraint and the schema export;
 - tests are meaningful;
 - Appendix 3 and defaults.md match E-0130.
Follow-up: owner runs the Reviewer.

### E-0141 · 2026-11-26 12:45 (Asia/Colombo) · T02.5 · CORRECTION
Context: E-0140 says "re's simple case folding never matches İ, so the regex and the buckets agree and nothing is silently missed".
Decision: that is wrong. re.fullmatch("(?i:i)", "İ") is True (re-checked by the Orchestrator). The İstanbul result in E-0140 came from the reachable "return matched" no-op branch (the bucket lookup misses because casefold("İ") is 2 chars), exactly the risk E-0139 named. See the T02.5 R1-1 finding in E-0142.
Follow-up: none.

### E-0142 · 2026-11-26 12:45 (Asia/Colombo) · T02.5 · VERDICT
Context: Reviewer (fresh Claude Opus) round 1 on PR #20 @40b78f7: APPROVED.
 - Checks: the T02.5 and schema tests pass (59); ruff clean. The full suite and mypy were not reproducible in the Reviewer's sandbox (pytest-timeout and stubs missing); CI is green and is relied on.
 - Differential fuzz, 20k cases vs a capturing-group reference: 319 mismatches, all involving İ; 0 without İ (outputs and original-position counts).
 - Mutations caught: tie order, \b, rescan, removal order, ZWNJ/ZWJ removal. Not caught: dropping the casefold fallback.
 - normalize OK: idempotent; NBSP, U+202F, \t, \v, \f and \r → space; \r\n → \n; U+2028/2029 → space; ZWNJ/ZWJ kept.
 - Benchmark (500 ci whole-word rules × 10k paragraphs): Builder's design about 9 s, one capturing group per alternative 38.6 s (4.3× slower, so the claim holds), a bare dict lookup 3.7 s but correct only for uniform flags → complexity accepted.
 - lru_cache key and immutability OK.
Findings:
 - R1-1 [Minor] İ (U+0130): re's IGNORECASE matches i/İ, but the bucket key casefold("İ") = "i̇" (2 chars) misses → no replacement, no count; it can also pick a different same-length rule (rules "i" and "İ" on "İ" → rule 2 instead of rule 1).
 - R1-2 [Minor] the casefold fullmatch fallback is untested.
 - R1-3 [Nit] defaults.md should mention U+2028/2029 → space and \r\n → \n.
Decision: Merge PR #20 (normal merge; mergeable and clean, head 40b78f7, CI green 12/12). R1-1, R1-2 and R1-3 are CARRIED into T02.6 (same skald_core.text package, unlocked by this merge):
 - R1-1: make _ci_key consistent with re for İ (map casefold "i̇" → "i", alongside the existing ı → i), remove "# pragma: no cover", and add tests: rule "istanbul" on "İstanbul" is replaced and counted; rules "i" and "İ" on "İ" → rule 1 wins.
 - R1-2: a test where lower() differs but casefold is equal (rule "σίσυφος" vs "ΣΊΣΥΦΟΣ"), failing without the fallback.
 - R1-3: the defaults.md line.
Why: no blockers or majors; Turkish İ is a real but narrow case; carrying it saves a round trip, and T02.6 works in the same package.
After merge: T02.6 (sentence splitting, chunking, dialogue) becomes available (announce only, E-0057).
Follow-up: owner merges PR #20.

### E-0143 · 2026-11-26 12:48 (Asia/Colombo) · T02.5 · MERGED
Context: Owner: "Merged #20". master is now 96125f8 = "Merge pull request #20 from Guna210/task/T02.5-normalize-lexicon" (normal merge).
Decision: T02.5 is done. T02.6 is now available.
Follow-up: none.

### E-0144 · 2026-11-26 12:48 (Asia/Colombo) · T02.6, T03.3 · TASK-ASSIGNED
Context: Owner asked for the T02.6 and T03.3 prompts. Both from master 96125f8, in parallel (text/ vs hardware/; both append Appendix 3 rows and tick the index → the second to merge rebases).
Decisions (the Builders record them in Appendix 3 and docs/defaults.md):
T02.6 sentences, chunks, dialogue (text/chunk.py; pure functions):
 - Input = the SYNTHESIS text (E-0130). Main entry chunk_paragraph(chapter_id, paragraph_id, text, language, max_chars) → sentences, chunks, unbalanced_quotes. Storage is decided in T02.7/T05.4 (sentences don't depend on max_chars; chunks do).
 - Order: dialogue spans first, then sentence splitting WITHIN each span, then greedy packing within a span up to max_chars. Chunks never cross a span or a paragraph; Paragraph.sentences = the per-span sentences concatenated.
 - Ids: Sentence "s_" and Chunk "c_" + 16 hex of sha256(paragraph_id\0index\0text); Chunk.index is per paragraph; voice_id and cache_key are None (T05).
 - Language: the primary subtag of Book.language, lowercased; None → "en". pysbd if it supports the language (a cached Segmenter per language, clean=False); otherwise a punctuation fallback: [.!?…。！？؟।] plus trailing closing quotes/brackets, then whitespace or end (CJK terminators need no whitespace). If pysbd's segments don't reproduce the span (whitespace-normalized), use the fallback for that span and log a warning. "\n" is a sentence boundary.
 - Long sentence > max_chars: split at ; then : then , (plus the CJK ；：，、) then spaces, choosing the rightmost split ≤ max_chars and recursing; last resort a hard split at max_chars, never before a combining mark.
 - Reconstruction rule: " ".join(chunk texts) == the span or paragraph text with every whitespace run collapsed to one space.
 - Dialogue:
   - Quote pairs: “…”, "…" (straight quotes alternate), «…», 「…」 in all languages; „…“ for de, cs, sk, pl, bg, ro, hu (where “ closes), otherwise “ opens.
   - The span includes its quote marks.
   - At least 2 words (whitespace tokens), or at least 2 characters when the content has no whitespace (CJK).
 - NEW (approved change to the C1.2 step 6 default): an opener left unclosed at the end of a paragraph, with every earlier quote balanced, is the "continued speech" convention → dialogue to the paragraph end, NOT flagged. Any other imbalance → the whole paragraph is narrator and flagged (Paragraph.unbalanced_quotes).
 - Known limit: British single-quote ‘…’ dialogue is not detected (apostrophe conflict; not in the C1.2 list) → narrator voice.
 - Carry T02.5 R1-1/R1-2/R1-3 (E-0142).
 - Tests: recorded expectations for fixture passages; no chunk over max_chars; a reconstruction property loop (no new dependency); quotes in several languages; unbalanced cases; the pysbd SyntaxWarning scoped ignore (E-0048).
 - Reviewer: Opus (defaults, complex text logic).
T03.3 hardware probe + fit (hardware/probe.py, hardware/fit.py):
 - system.hardware is sync, registered in methods.py, and returns HardwareInfo (T01.4).
 - CPU model: Linux /proc/cpuinfo "model name"; Windows winreg HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor\0 ProcessorNameString; fallback platform.processor().
 - RAM via psutil; disk free on the <storage> drive (the nearest existing ancestor of get_storage_dir()).
 - nvidia-smi:
   - lookup: shutil.which, then %SystemRoot%\System32\nvidia-smi.exe, then %ProgramFiles%\NVIDIA Corporation\NVSMI\nvidia-smi.exe;
   - run: 10 s timeout, stdout=PIPE, stderr captured, CREATE_NO_WINDOW on Windows;
   - parse: `--format=csv,noheader,nounits` (nounits approved as a deviation from B7), read with the csv module;
   - if compute_cap is rejected (old driver), retry without it → compute_cap None (GpuInfo.compute_cap becomes str | None), bfloat16 False;
   - missing, failing, timeout or garbage → [] plus a log warning, never an error;
   - the GPU list is cached for the process lifetime; RAM and disk are fresh on every call.
 - Fit (computed per MODEL hardware block — the schema puts hardware on the model, not the checkpoint; it is copied to each checkpoint; adapter tasks may extend the schema):
   - CUDA tier when the model has cuda, a GPU has memory_total ≥ min_vram_gb×1024 MiB, its driver ≥ the pack floor (packs.manager CUDA_DRIVER_REQUIREMENTS["cu126"][os]) and its compute_cap ≥ 5.0 (otherwise Not supported, reason gpu_too_old), and total RAM ≥ min_ram_gb if set.
   - Pick the eligible GPU with the most VRAM and record gpu_index.
   - Else the CPU tier if the model has cpu and total RAM ≥ min_ram_gb.
   - Else Not supported, with a reason code: needs_nvidia_gpu, not_enough_vram, not_enough_ram, driver_too_old, gpu_too_old, plus details (needed/have).
   - Rating:
     - great = ≥ 1.5× the tier's minimum (VRAM for cuda, RAM for cpu) AND a known rtf ≤ 0.5;
     - slow = a known rtf > 1 (either tier);
     - otherwise good (an unknown rtf caps at good).
   - Warnings (cap at good):
     - driver_below_recommended: floor ≤ driver < the 12.6 toolkit driver (E-0114);
     - gpu_generation_unconfirmed: compute_cap < 7.0 or unknown (do not promise Pascal).
 - Estimate: estimate_seconds = char_count / 15 × rtf (15 chars per second of speech is a defaults.md entry; labelled an estimate; null if the rtf is unknown).
 - catalog.get gains an OPTIONAL param {char_count: int ≥ 0}; it doesn't touch the URL, so T03.2's no-URL-over-RPC decision still holds.
 - FitRating schema: rating, tier, gpu_index, reason, details, warnings, rtf, estimate_seconds. Replaces fit: Any in the annotated schemas, plus the schema export.
 - Tests: captured nvidia-smi outputs (several GPUs, a GPU name containing a comma, an old driver without compute_cap, none, missing, timeout, garbage); a fit table of fake machines × fake models.
 - Reviewer: Opus (fit defaults, subprocess).
Follow-up: owner opens two Builder sessions (neither on Claude Opus).

### E-0145 · 2026-11-26 14:14 (Asia/Colombo) · T02.6 · REVIEW-PROMPT
Context: T02.6 round-1 handoff (Antigravity / Gemini), PR #21 `task/T02.6-chunking` @4e78bfa. Verified by the Orchestrator:
 - 3 commits on 96125f8 (an ancestor); mergeable and clean; CI green 12/12; no secrets;
 - 7 files, +1103/−9: chunk.py +377, test_chunk.py +675, the lexicon.py İ fix (_ci_key maps "i\u0307" → "i"; the pragma removed), lexicon tests +35, defaults.md, SPEC.md (3 T02.6 rows plus the index tick).
The Builder reports 420 passed. PR #22 (T03.3) is also open; its handoff has not been pasted yet.
Points noted:
 (a) The 10k-paragraph benchmark is 27.4 s. That's acceptable for import, but render.plan is a SYNC RPC (B8): if T05.4 re-runs chunk_paragraph (including pysbd) per max_chars, planning a novel would block for many seconds. So where does the time go (pysbd vs dialogue/packing)? Can chunks be packed from stored sentences?
 (b) The Builder weakened the reconstruction acceptance check: exact " ".join for space-delimited prose, but only non-whitespace equality where a split falls between non-whitespace characters (CJK, hard splits, quote punctuation). That is a sensible correction (joining CJK chunks with spaces would insert spaces), but it is not recorded in Appendix 3.
 (c) Builder decisions accepted: the ParagraphChunks NamedTuple; rejecting pysbd splits at non-whitespace boundaries unless after a CJK terminator, and rejecting orphan closing-quote segments (fallback plus warning); keeping closing quotes attached at ;/:/, splits; the Greek final-sigma test variants for R1-2.
Decision: Send to a fresh Claude Opus Reviewer. FOCUS:
 - the pipeline and dialogue rules vs E-0144 (continued speech; the „“ language set; the ≥ 2 words/characters rule; flagged cases);
 - the reconstruction rule (b): the strict rule must hold wherever a boundary falls at whitespace; the refined rule must be recorded;
 - performance (a): profile it, and report whether T05.4 needs a sentence-level packing entry point;
 - no chunk over max_chars, including hard splits and combining marks;
 - the pysbd fallback triggers;
 - the İ fix (no new collisions; length is part of the key);
 - tests are meaningful (mutations);
 - Appendix 3 and defaults.md match E-0144.
Follow-up: owner runs the Reviewer.

### E-0146 · 2026-11-26 14:48 (Asia/Colombo) · T02.6 · VERDICT + FIX-PROMPT
Context: Reviewer (fresh Claude Opus) round 1 on PR #21 @4e78bfa: CHANGES REQUESTED.
 - Checks: 420 passed; ruff and mypy clean.
 - Fuzz, 20k strings, max_chars 1–200: no exceptions, no chunk over max_chars, no characters lost, duplicated or reordered.
 - Profile (10k paragraphs, 2.69M chars, this machine): 10.6 s total; pysbd about 95%; dialogue 0.17 s; packing 0.19 s at 200 and 0.05 s at 400; the punctuation fallback is 75× faster than pysbd.
 - Edge cases match the decisions. Only 1 of 1,245 real paragraphs hit the fallback, with no warning flood. The İ fix creates no collisions.
Findings:
 - R1-1 [Major] _pack_span_chunks joins sentences with " " even where the source had none: zh "你好。我是小明。…" → "你好。 我是小明。 …". This alters the model input and the cache key, and the relaxed non-whitespace check (Builder decision 4) hides it.
 - R1-2 [Minor] the hard-split guard checks unicodedata.combining() (canonical class), which is 0 for Devanagari matras, spacing marks, ZWJ/ZWNJ and variation selectors: "विश्वविद्यालय…" at max_chars 6 starts a chunk with ि; ZWJ emoji at 5 start with U+200D.
 - R1-3 [Minor] surviving mutants: the ;/: order swap; candidate_end ≤ max_chars+1.
 - R1-4 [Minor] the reconstruction refinement is not in Appendix 3.
 - R1-5 [Minor] a stray straight " (an inch mark) flips the roles without a flag → document it as a known limit.
 - R1-6 [Nit] the pysbd warning is logged per failing line.
Decision: round 2.
 - R1-1 FIX, and REPLACE Builder decision 4 with a strict rule. Let N = the span (or paragraph) text with whitespace runs collapsed to one space and stripped. Every chunk text must be an exact contiguous substring of N, in order, and joining the chunks with the SOURCE separator at each boundary (" " if N has a space there, "" otherwise) must equal N exactly. So: keep each sentence's trailing separator (or a has-space flag) and join with it; never insert a space.
   Tests: zh and ja (no inserted spaces), mixed CJK plus English, and a positional-walk property loop asserting the strict rule for every boundary, including hard splits and quote boundaries.
 - R1-2 FIX: a cut may not fall immediately before a char whose unicodedata.category starts with "M", U+200C/U+200D, U+FE00–U+FE0F or U+1F3FB–U+1F3FF (skin tones), nor immediately after U+200D. Move the cut left. If no allowed cut exists in (0, max_chars], cut at max_chars (max_chars always wins). Tests: the Hindi repro and a ZWJ family at max_chars 5.
 - R1-3: a test where a ";" and a ":" are both available and the order changes the chunks; one boundary test for candidate_end.
 - R1-4: an Appendix 3 row with the strict rule above (it supersedes the Builder's relaxed wording).
 - R1-5: document the stray straight-quote limit next to the British ‘…’ limit (Appendix 3 and defaults.md C1.2 item 6). No code change.
 - R1-6: dropped.
 - Performance: DEFERRED to T05.4. Split once and cache; re-pack per checkpoint with two entry points (split → [(role, [sentences])]; pack_spans(spans, max_chars)), chunk_paragraph composing them. Sentence has no role, so T05.4 stores the role per span or re-derives it with the cheap dialogue pass.
 - Noted for later: in a multi-paragraph speech the closing paragraph (a stray closer) is flagged, a legitimate fiction pattern → carry the quote state across paragraphs in a later task (T02.7 has the whole book; or T05.x).
Why: R1-1 changes what the model reads for zh/ja (Kokoro languages) and silently changes cache keys; R1-2 breaks Hindi words. Both are cheap to fix.
Follow-up: the same Reviewer session for round 2.

### E-0147 · 2026-11-26 15:16 (Asia/Colombo) · T02.6 · REVIEW-PROMPT (round 2)
Context: T02.6 round-2 handoff (Gemini), PR #21 @72cf265. Verified by the Orchestrator:
 - one commit on 4e78bfa (no force-push); master 96125f8; mergeable and clean;
 - 4 files, +214/−52: chunk.py ±141, tests ±116, SPEC.md, defaults.md;
 - CI green 12/12 (runs 45794237260 and 45794245555).
The Builder reports 422 passed and that its 4 mutants were caught.
Orchestrator smoke test (the branch code plus pysbd 0.3.4 in the scratchpad):
 - zh "你好。我是小明。今天天气很好！" → one chunk identical to the source (no inserted spaces) ✓;
 - ja with 「」 → narration / dialogue / narration, exact text ✓;
 - mixed "He visited 東京。Then he left. 你好。" exact ✓;
 - English dialogue splits ✓; packing at max_chars 25 ✓.
 - Hindi repro at max_chars 6 → ['विश्व','विद्या','लयविश्','वविद्','यालय']: no chunk starts with a matra ✓, but one ends with a virama (श्), so a conjunct is split. The rule (E-0146) doesn't forbid cuts after a virama.
 - ZWJ family at max_chars 5 → chunks start with U+200D. This is the SPECIFIED fallback: a 7-code-point grapheme has no allowed cut in (0, 5], so max_chars wins (E-0146).
Decision: both are ACCEPTED limits, not findings. They occur only when a single word or grapheme is longer than max_chars, and real catalog max_chars is about 200–400. The Builder records them in Appendix 3 at the next touch (T05.4, which will re-pack). The Reviewer is told this.
Round 2 goes to the same Opus session. FOCUS:
 - the strict reconstruction rule at every boundary;
 - re-run the round-1 fuzz with the positional walk;
 - the R1-2 guard; the R1-3 tests;
 - the Appendix 3 rows (including the "supersedes" wording);
 - no regressions.
Follow-up: owner pastes into the round-1 Reviewer session.

### E-0148 · 2026-11-26 17:23 (Asia/Colombo) · T02.6 · VERDICT
Context: Reviewer (same Opus session) round 2 on PR #21 @72cf265: APPROVED.
 - Checks: 422 passed; ruff and mypy clean.
 - Strict fuzz, 60k strings, max_chars 1–200: 0 mismatches, 0 over-length, 0 empty chunks.
 - Strict walk over the 1,245 public-domain paragraphs × 3 max_chars: 0 mismatches.
 - The round-1 repros are fixed; both accepted limits behave as described; the round-1 survivors are now caught.
 - The pysbd fallback rate is still 1/1,245; the profile proportions are unchanged (pysbd dominant; packing 0.22 s).
Findings: R2-1 [Minor] the guard test doesn't pin the U+200C, skin-tone and VS clauses (the VS clause is redundant with M*); the code is correct by direct probe.
Decision: Merge PR #21 (normal merge; mergeable and clean, head 72cf265, CI green 12/12, E-0147). R2-1 → deferred to T05.4, which touches chunk.py for the split/pack refactor (add the "abcd\u200cefgh" and "abcd\U0001f3fdefgh" tests at max_chars 4 there).
T05.4 now also needs: split_paragraph returning (role, sentences, separators) — the SOURCE separators must be stored to re-pack exactly under the strict rule — plus pack_spans.
After merge: T02.7 (book.* and lexicon.* RPC) becomes available: it needs T02.4, T02.6, T01.3 and T01.5, all merged after this. Announce only (E-0057). PR #22 (T03.3, head 91a501b) is open; its handoff has not been pasted yet, and it will need a rebase after #21 merges.
Follow-up: owner merges PR #21.

### E-0149 · 2026-11-26 17:25 (Asia/Colombo) · T02.6 · MERGED
Context: Owner: "Merged #21". master is now 47e22d7 = "Merge pull request #21 from Guna210/task/T02.6-chunking" (normal merge).
Decision: T02.6 is done. T02.7 (book.* and lexicon.* RPC) is now available (deps T02.4, T02.6, T01.3, T01.5 are all merged); announced only (E-0057).
Follow-up: none.

### E-0150 · 2026-11-26 17:25 (Asia/Colombo) · T03.3 · FIX-PROMPT (rebase before review)
Context: T03.3 round-1 handoff (Antigravity / Gemini), PR #22 `task/T03.3-hardware-fit` @91a501b. Verified by the Orchestrator:
 - 5 commits on 96125f8; 12 files, +1550/−13: fit.py +254, probe.py +270, hardware/__init__, methods.py, schemas, catalog/client.py, tests (test_hardware +858), defaults.md, SPEC.md (3 rows plus the tick);
 - CI green 12/12 at 91a501b, including core windows-latest (the Builder's open follow-up about Windows CI is resolved); no secrets;
 - after #21 merged it CONFLICTS with master 47e22d7 in SPEC.md (Appendix 3 and the index); docs/defaults.md auto-merges.
The Builder reports 381 passed.
Builder decisions, to be judged by the Reviewer:
 - RAM free = psutil available; GB = 1024**3;
 - for a CUDA-only model with several ineligible GPUs, the reported failure comes from the GPU closest to eligibility;
 - compute_cap "N/A" → None (eligible, with the gpu_generation_unconfirmed warning);
 - named literal aliases for the FitRating fields.
The Builder also ran a self-spawned reviewer subagent; its 2 nits are fixed in 91a501b.
Decision: rebase-only prompt first (T02.6 rows first, then T03.3's; both index ticks; check the defaults.md auto-merge; --force-with-lease; CI green). Then a fresh Claude Opus Reviewer.
Follow-up: owner pastes the rebase prompt into the T03.3 Builder session.

### E-0151 · 2026-11-26 18:19 (Asia/Colombo) · T03.3 · REVIEW-PROMPT
Context: T03.3 rebase handoff (Gemini), PR #22 @eda0d97. Verified by the Orchestrator:
 - rebased on 47e22d7 (an ancestor); mergeable and clean;
 - range-diff: 4 of the 5 commits are identical (=); the docs commit differs only in merge context;
 - the diff vs master has just the 3 T03.3 Appendix 3 rows plus a new defaults.md "B4.3 / B7" section, with T02.6 untouched;
 - CI green 12/12 (runs 45821355944 and 45821347226).
The Builder reports 441 passed.
Decision: send to a fresh Claude Opus Reviewer. FOCUS:
 - fit rules vs E-0144 at every boundary (min VRAM, 1.5×, rtf 0.5/1.0, the driver floor and toolkit driver, compute_cap 5.0/7.0, unknown rtf) and the Builder's decisions (psutil available; GiB; the failure from the GPU closest to eligibility; N/A → None);
 - the nvidia-smi subprocess: timeout, stdout=PIPE, CREATE_NO_WINDOW, the lookup order, retry on a rejected compute_cap, csv parsing, never raising, caching;
 - the CPU model on both OSes; disk free on the nearest existing ancestor;
 - catalog.get with no params, {} and {char_count} (the T03.2 no-URL rule still holds; a negative or non-int char_count → -32602);
 - the fit copied per checkpoint; the schema export;
 - tests are meaningful (mutations);
 - Appendix 3 and defaults.md.
Follow-up: owner runs the Reviewer.

### E-0152 · 2026-11-26 18:42 (Asia/Colombo) · T03.3 · VERDICT + FIX-PROMPT
Context: Reviewer (fresh Claude Opus) round 1 on PR #22 @eda0d97: CHANGES REQUESTED.
 - Checks: 441 passed; ruff and mypy clean.
 - About 45 fit probes: every boundary matches E-0144 (VRAM at min and 1.5×; rtf 0.5/0.51/1.0/1.01; the Linux and Windows driver floor and toolkit driver; compute_cap 4.9/5.0/6.9/7.0/None; the cpu fallback; multi-GPU choice).
 - nvidia-smi and RPC probes OK: empty, garbage, timeout and non-UTF-8 → [] with no raise; the comma name and [N/A] parse; disk free walks up; catalog.get works with none, {} and {char_count}, while url and [] → -32602.
 - 16 mutations caught, 3 survived.
Findings:
 - R1-1 [Major] CatalogGetParams.char_count is lax: "5", true and 5.0 are coerced instead of giving -32602.
 - R1-2 [Minor] a FAILED probe (timeout, driver not ready at boot) is cached as [] for the whole process, so a GPU machine shows "needs an NVIDIA GPU" until restart.
 - R1-3 [Minor] unpinned: no retry on a generic failure; the VRAM tiebreak in the failure ranking; the equal-VRAM lowest-index tiebreak.
 - R1-4 [Nit] the retry condition matches any failure mentioning compute_cap.
 Notes: Builder decision 2 is deterministic and sound. A cuda+cpu model with a blocked GPU gets a plain cpu rating with no "a GPU upgrade would help" hint → UI later.
Decision: round 2, all small.
 - R1-1: char_count strict int (StrictInt or Field(strict=True), ge=0); tests: "5", true, 5.0 → -32602.
 - R1-2: FIX NOW (a real boot-timing and GPU-wake case). Cache only a definitive result: a successful parse (including 0 GPUs reported) or nvidia-smi not found. Re-probe on the next call after a timeout, a non-zero exit or unparseable output. Tests for both.
 - R1-3: tests (a), (b) and (c).
 - R1-4: tighten the retry to the "not a valid field" error that mentions compute_cap (case-insensitive); covered by test (a).
 Note for T07.2: when a GPU exists but is blocked and the cpu tier is used, the Models screen may show the GPU blocker as a hint; fit.py could expose it later.
Why: R1-1 is a type-contract bug (E-0086); R1-2 would mislead users with a real GPU; everything else is a few lines.
Follow-up: the same Reviewer session for round 2.

### E-0153 · 2026-11-26 19:26 (Asia/Colombo) · T03.3 · FIX-PROMPT (round 2, pre-review)
Context: T03.3 round-2 handoff (Gemini), PR #22 @64e6dfc. Verified by the Orchestrator:
 - one commit on eda0d97 (no force-push); 6 files, +169/−27; CI green 12/12 (runs 45829385243 and 45829372453); mergeable;
 - R1-1 strict=True; R1-4 matches "compute_cap" + "not a valid field" on the lowercased output; the cache is under _gpu_cache_lock;
 - R1-2: only definitive results are cached ((gpus, should_cache)).
The Builder reports 447 passed and 5 mutants caught.
Problem the Orchestrator found in its own R1-2 decision (E-0152): with failures never cached, a machine whose nvidia-smi always hangs (driver hang) pays the full 10 s timeout on EVERY catalog.get, a sync RPC. That stalls the core each time.
Decision: pre-review fix O-1 (an Orchestrator finding, not a Reviewer round):
 - cache a non-definitive result (timeout, non-zero exit, garbage) for 60 s (time.monotonic, a module constant GPU_RETRY_SECONDS = 60);
 - after 60 s, re-probe; definitive results stay cached for the process;
 - tests with a patched clock: two calls within 60 s after a timeout → nvidia-smi runs once; a call after 60 s → it runs again and picks up the GPUs;
 - update the Appendix 3 row and defaults.md.
Follow-up: then the round-2 review in the same Opus session.

### E-0154 · 2026-11-26 20:25 (Asia/Colombo) · T03.3 · REVIEW-PROMPT (round 2)
Context: T03.3 O-1 handoff (Gemini), PR #22 @7e48d43. Verified by the Orchestrator:
 - one commit on 64e6dfc (no force-push); 4 files, +35/−7: probe.py adds GPU_RETRY_SECONDS = 60 and _transient_retry_at checked with time.monotonic() under the lock; a transient failure → [] until the retry time; a definitive result clears it;
 - tests clock-patched; SPEC and defaults rows updated;
 - CI green 12/12 (runs 45842614065 and 45842601633); mergeable.
The Builder reports 447 passed and both O-1 mutants caught.
Decision: round 2 (R1-1…R1-4 plus O-1, commits 64e6dfc and 7e48d43) goes to the same Opus Reviewer session.
Follow-up: owner pastes into the Reviewer session.

### E-0155 · 2026-11-26 22:37 (Asia/Colombo) · T03.3 · VERDICT
Context: Reviewer (same Opus session) round 2 on PR #22 @7e48d43: APPROVED.
 - Checks: 447 passed; ruff and mypy clean; the scope is the findings plus O-1 only.
 - The round-1 survivors and lax char_count are all now caught.
 - State machine probed with a fake clock: 8 concurrent threads make 1 nvidia-smi call; no call at +59.9 s, a re-probe at +60.1 s; a new window after a second failure; success cached permanently; "not found" cached; the reset clears both states.
Findings: R2-1 [Minor] "not found counts as definitive" is untested (if it regressed, it would only re-run the which lookup every 60 s); R2-2 [Nit] the window starts before the probe (after a 10 s timeout about 50 s remain) → dropped.
Decision: Merge PR #22 (normal merge; mergeable and clean, head 7e48d43, CI green 12/12, E-0154). R2-1 → "when touched next" (hardware/ or test_hardware.py, e.g. T05.4 or T07.2): add a test that _find_nvidia_smi is called once across two probes when it returns None.
After merge: nothing newly unlocked (T05.4 also needs T05.3; T07.2 needs T06.3, T06.4 and T03.6). Available: T02.7, T03.6, T03.7, T03.9, T06.1.
Follow-up: owner merges PR #22.

### E-0156 · 2026-11-26 22:41 (Asia/Colombo) · T03.3 · MERGED
Context: Owner: "Merged #22". master is now bfd16f7 = "Merge pull request #22 from Guna210/task/T03.3-hardware-fit" (normal merge).
Decision: T03.3 is done. Nothing newly unlocked.
Follow-up: none.

### E-0157 · 2026-11-26 22:41 (Asia/Colombo) · T02.7, T03.6 · TASK-ASSIGNED
Context: Owner asked for the T02.7 and T03.6 prompts. Both from master bfd16f7, in parallel; both touch rpc/methods.py, schemas and Appendix 3 → the second to merge rebases.
Decisions (the Builders record them in Appendix 3):
T02.7 book.* and lexicon.* RPC:
 - Operates on the core's single open project (T01.5); no open project → project_invalid.
 - book.import {source_path} job:
   - dispatch by suffix: .epub → load_epub_book; .txt → load_text_book; .md/.markdown → load_markdown_book; otherwise unsupported_format;
   - copy the source to source/original.<ext> (atomic);
   - EPUB cover → source/cover.<jpg|png> (raster only; others skipped);
   - Book.source_path and cover_path are project-relative;
   - TextImport.guessed → job.log warning;
   - progress per chapter via a small optional on_chapter(index, total) callback added to the loaders (ctx.checkpoint inside, so cancel works);
   - refuses if book.json already exists → project_invalid.
 - book.json = the Book (display text, ids, included). Paragraph.sentences stay EMPTY: sentences depend on the lexicon and language, and T05.4 owns split-once caching.
 - "Edits mark affected chunks stale" is met by content-addressing (chunk ids and cache keys derive from the synthesis text); no stale flags are stored.
 - NEW: paragraph ids are assigned at import and NEVER recomputed on edit, so assignment overrides (T05.3) keep their target; only the edited paragraph's chunk ids change.
 - book.get (sync) returns the Book.
 - book.update (sync) is a partial patch: {chapters: [{id, included}], paragraphs: [{id, text}], language}. Unknown ids → -32602; empty or whitespace text → -32602; language must be null or match ^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$. It returns the changed chapter and paragraph ids, not the whole Book.
 - lexicon.json = {schema_version: 1, rules: [LexiconRule]}. lexicon.set replaces the whole list, rejecting exact duplicates (same normalized word plus flags) and enforcing caps (≤ 1000 rules, word ≤ 100 chars, replacement ≤ 500). lexicon.get returns the rules with match_count computed live via count_lexicon_matches (not stored).
 - Carry:
   - T02.4 R3-1 tests (the BE 29/30% cadence pair; a decoded-text \x0b/\f case);
   - sync docs/defaults.md "C1.1 Import (TXT and Markdown)" item 1 to the Appendix 3 encoding row;
   - zero-paragraph chapters are valid in book.get.
 - The cross-paragraph quote state is moved to T05.4 (where chunks are computed).
 - Acceptance test: import → edit → reopen round-trips, and only the edited paragraph's chunk_paragraph ids change.
 - Reviewer: Sonnet (Builder must not be Sonnet).
T03.6 model installer, revisions, licences (models/installer.py):
 - models.install {model_id, checkpoint_id, revision_id?} job. The default revision is the checkpoint's default_revision. Refuse when:
   - the model is retired (no new downloads; B4.1) → model_download_failed with a hint;
   - the revision is incompatible (T03.2 annotation) → adapter_unavailable;
   - the revision is bundled → internal, hint "bundled with the app" (T04.1 revisits);
   - commercial false without a matching acceptance → license_not_accepted, BEFORE any download or pack work;
   - free disk < the remaining bytes → not_enough_disk.
 - Pack: if model.pack is set, use PackManager (T03.5) with family = model.pack and accel from the T03.3 fit tier (cuda → cu12, else cpu); skip if a valid pack already exists; no worker wheel until T03.7.
 - Files:
   - each goes into <storage>/models/<m>/<c>/<rev>.part/<path> via net.download (resumable);
   - id segments are checked with T03.2's _is_safe_id_segment;
   - after every file verifies, write .complete (JSON: files with sha256, installed_at) INSIDE .part, then os.replace(.part → rev), with a short retry on Windows PermissionError. So a revision dir always has its marker;
   - on cancel or failure, keep .part for resume; net.DownloadCancelled → JobCancelled (E-0056).
 - Pickle: SPEC's "pickle_safe_load: true" maps to T03.1's format "pickle" + a non-empty approved_exception. The installer refuses a pickle file without one → unsupported_format (defence in depth; the schema already enforces it).
 - A per-revision lock: a concurrent install or remove of the same revision → SkaldError "already in progress"; surface PackManager's own "already in progress" error (E-0116).
 - license.accept {model_id, license_url} (sync): the model must be in the current catalog and the URL must equal its license.url (else -32602). Stored in <userData>/licenses.json {model_id: {license_url, accepted_at}}, written atomically. An acceptance counts only while the URL still matches (a licence URL change → re-accept).
 - Project pins: NEW coordination formats:
   - <userData>/recent.json is a JSON array of objects with at least "path" (absolute project folder); unknown keys are ignored; missing or corrupt → none (warning). T07.1 must write this shape. The currently open project also counts.
   - <project>/models.lock.json = {schema_version: 1, models: [PinnedModelRecord]}; T05.x writes it; unreadable → a warning and treated as no pins.
 - models.update {model_id, checkpoint_id} installs the default revision and never touches pins.
 - models.remove {model_id, checkpoint_id, revision_id, force?}: refused while a known project pins the revision, unless force → NEW ErrorKind model_in_use (B8 + ErrorKind), with the hint listing the project names. After removal, if no installed revision of any model uses that pack, remove the pack via PackManager.remove.
 - models.list_installed (sync): scans for .complete; per revision: size, used_by projects, still_in_catalog, is_default; plus cleanup_candidates (installed, not default, not pinned) = the "cleanup offer".
 - Tests: a local HTTP server with tiny files; checksum failure; an interrupted download resuming via Range; non-commercial acceptance and a URL change; pinned-remove refusal plus force; concurrent same-revision; disk check; a crash between the marker and the rename (none possible) / .part resume.
 - Reviewer: Opus (licences, downloads, catalog; Builder must not be Opus).
Follow-up: owner opens two Builder sessions.

### E-0158 · 2026-11-26 23:01 (Asia/Colombo) · T02.7 · REVIEW-PROMPT
Context: T02.7 round-1 handoff (Antigravity / Gemini), PR #23 `task/T02.7-book-rpc` @24dc49b. Verified by the Orchestrator:
 - one commit on bfd16f7 (an ancestor); mergeable and clean; CI green 12/12; no secrets;
 - 12 files, +1335/−14: book/rpc.py +469, test_book_rpc.py +753, on_chapter hooks in text_import.py and xhtml.py (+ EpubImport/load_epub_import), schemas (BookUpdateResult, Lexicon), methods.py, test_text_import +26, defaults.md, SPEC.md (4 rows plus the tick).
The Builder reports 457 passed. PR #24 (T03.6) is open; its handoff has not been pasted yet.
Builder decisions accepted:
 - the BookUpdateResult and Lexicon schemas, exported;
 - load_epub_import, so the EPUB is parsed once;
 - _require_open_project → project_invalid;
 - parse first, then write the source, cover and book.json, cleaning up on failure;
 - a lowercased extension and .jpg;
 - language presence via model_fields_set (omitted keeps it, null clears it);
 - only actually-changed ids reported;
 - \x0b instead of \f for the CARRY test (correct: \f is not C0 by definition, so my prompt was wrong to suggest it).
Decision: send to a fresh Claude Sonnet Reviewer (Builder Gemini; RPC plus storage, no new parser). FOCUS:
 - the acceptance tests (round-trip; only the edited paragraph's chunk ids change; paragraph ids are not recomputed);
 - atomicity and cleanup on cancel or failure (no partial book.json; a retry works);
 - path safety (writes only inside the project);
 - book.update all-or-nothing plus validation;
 - lexicon caps and duplicates;
 - book.get/update while an import job runs;
 - the loader callbacks don't change output;
 - the carry items;
 - Appendix 3 matches E-0157.
Follow-up: owner runs the Reviewer.

### E-0159 · 2026-11-26 23:57 (Asia/Colombo) · T02.7 · VERDICT
Context: Reviewer (fresh Claude Sonnet) round 1 on PR #23 @24dc49b: APPROVED.
 - Checks: 457 passed; ruff and mypy clean.
 - The round-trip test computes chunk ids on the synthesis text; paragraph ids are stable after edit and reopen.
 - 10 mutations killed; 3 survived (the cleanup block, the no-book count 0→1, the redundant re-check).
 - Path safety OK.
 - Concurrency safe: writers serialise on write_lock; readers see old or new atomic files; book.json appears only at the final write; concurrent imports are serialised.
Findings:
 - R1-1 [Minor] the cleanup on a failed cover or book.json write is untested.
 - R1-2 [Minor] "no book → counts 0" is untested.
 - R1-3 [Minor] cancel is tested only at chapter 0.
 - R1-4 [Nit] -32602 carries kind "internal" (consistent with the T01.2 rule → dropped).
 - R1-5 [Nit] no maximum text length; duplicate ids in one patch are last-wins (dropped).
 - R1-6 [Nit] Appendix 3 row 1 says load_epub_book, but the code uses load_epub_import.
 - Note: if the project is switched mid-import, the job writes to the root captured at submit (relevant for T06).
Decision: Merge PR #23 (normal merge; mergeable and clean, head 24dc49b, CI green 12/12). R1-1, R1-2, R1-3 and R1-6 → CARRIED into T02.8 (the next text task, unlocked by this merge). R1-4 and R1-5 dropped. The project-switch note → T06.x/T07.1.
After merge: T02.8 (golden text-pipeline tests [REVIEW]) becomes available; announce only (E-0057). PR #24 (T03.6) will need a rebase on the new master.
Follow-up: owner merges PR #23.

### E-0160 · 2026-11-27 00:13 (Asia/Colombo) · T02.7 · MERGED
Context: Owner: "Merged #23". master is now 905c62a = "Merge pull request #23 from Guna210/task/T02.7-book-rpc" (normal merge).
Decision: T02.7 is done. T02.8 (golden text-pipeline tests [REVIEW]) is now available; announced only (E-0057).
Follow-up: none.

### E-0161 · 2026-11-27 00:13 (Asia/Colombo) · T03.6 · FIX-PROMPT (rebase before review)
Context: T03.6 round-1 handoff (Antigravity / Gemini), PR #24 `task/T03.6-model-installer` @6652b55. Verified by the Orchestrator:
 - 3 commits on bfd16f7; 8 files, +2838/−6: installer.py +1028, test_model_installer.py +1492, methods.py ±134, schemas, test_schemas, SPEC.md, models/__init__;
 - CI green 12/12 at 6652b55; no secrets;
 - after #23 merged it CONFLICTS with master 905c62a in SPEC.md AND core/skald_core/rpc/methods.py; schemas/__init__.py, schemas/models.py and test_schemas.py auto-merge (EXPORTED_MODELS must contain both PRs' models).
The Builder reports 461 passed.
Builder decisions:
 - Pydantic result models plus ModelsLockFile, exported;
 - models.update checks .complete before the retired/download checks (an idempotent no-op);
 - empty model and checkpoint folders are pruned after remove.
Note for the Reviewer: installer.py is 1028 lines; check Ponytail (smallest complete change).
Decision: rebase-only prompt first:
 - in methods.py keep BOTH registrations (T02.7's book/lexicon + T03.6's models/license);
 - SPEC.md: T02.7 rows first, then T03.6's; both index ticks;
 - verify the merged EXPORTED_MODELS and the test_schemas expectations include both sets;
 - re-run the full suite; --force-with-lease; CI green.
Then a fresh Claude Opus Reviewer.
Follow-up: owner pastes the rebase prompt into the T03.6 Builder session.

### E-0162 · 2026-11-27 01:07 (Asia/Colombo) · T03.6 · REVIEW-PROMPT
Context: T03.6 rebase handoff (Gemini), PR #24 @9ba98db. Verified by the Orchestrator:
 - rebased on 905c62a (an ancestor); mergeable and clean; CI green 12/12 (runs 45881426869 and 45881420427);
 - range-diff: all 3 commits differ from the pre-rebase head only because of the conflict resolution;
 - methods.py: the "removed" T02.7 lines were renamed (store → project_store); register_book_methods(server, project_store, manager) is still present, and models.* + license.accept are added.
The Builder reports 471 passed.
Decision: send to a fresh Claude Opus Reviewer. FOCUS:
 - licence safety (no auto-accept; URL equality; acceptance checked before ANY download or pack work; licenses.json is the only store);
 - the download, verify and marker-rename layout; resume; cancel → JobCancelled;
 - refusals and their order; the per-revision lock and PackManager "already in progress";
 - the pin sources (recent.json, the open project, models.lock.json; corrupt ones tolerated);
 - model_in_use plus force; pack removal only when unused;
 - the list_installed cleanup_candidates;
 - path safety (id segments, file paths);
 - the Builder's decisions (update no-op ordering; parent pruning);
 - Ponytail: installer.py is 1028 lines (is everything needed?);
 - tests are meaningful (mutations);
 - Appendix 3 matches E-0157.
Follow-up: owner runs the Reviewer.

### E-0163 · 2026-11-27 01:16 (Asia/Colombo) · T03.6 · VERDICT
Context: Reviewer (fresh Claude Opus) round 1 on PR #24 @9ba98db: APPROVED.
 - Checks: 471 passed; ruff clean. mypy stub errors are only local to the venv, in tests (CI is clean).
 - Licence safety: the only writer is accept_license; exact string equality in both places; the check runs before the lock, the disk check, the pack and downloads; update delegates to install; a URL change invalidates; a corrupt licenses.json → not accepted.
 - Crash safety OK; the PermissionError retry is bounded (5 tries, about 1.55 s); pins are tolerant; path safety OK; disk counts the remaining bytes on <storage>.
 - Mutations caught 7; survived 5: case-insensitive and slash-stripped URL comparison; the marker written after the rename; an unbounded retry; a bare raise instead of JobCancelled.
Findings:
 - R1-1 [Minor] URL exactness untested (legally sensitive, but the code is exact).
 - R1-2 [Minor] the marker-before-rename order is untested.
 - R1-3 [Minor] a failed remove can leave <rev>/ without .complete (install recovers).
 - R1-4 [Minor] DownloadCancelled → JobCancelled and retry exhaustion are untested.
 - R1-5 [Minor] removing a pack's last complete revision can delete the pack under another in-flight install on that pack.
 - R1-6 [Minor] the update no-op returns pack_dir=None without ensuring the pack and duplicates the result-building code.
 - R1-7…R1-9 [Nits] the Ponytail pre-check; imports of private helpers; stray .part files; get_catalog after delete.
Decision: Merge PR #24 now (normal merge; mergeable and clean, head 9ba98db, CI green 12/12). The code is correct as written, including exact URL equality verified by reading; the gaps are test coverage plus two narrow races.
 - R1-1, R1-2, R1-4 (tests) and R1-3, R1-5, R1-6 (small code fixes) → CARRIED to the next task that touches models/installer.py (T04.1, which also revisits bundled revisions). R1-1 is FIRST in that carry list (licence exactness: url.upper() and url+"/" rejected in accept_license and in install).
 - R1-7…R1-9 dropped.
Why: approval stands; a test-only follow-up round now would need another review cycle; nothing installs real models until T04.x, and the T04.1 prompt will carry these explicitly.
After merge: nothing new unlocks (T04.1 also needs T03.7 + T03.9; T07.2 needs T06.3 + T06.4). Available: T02.8, T03.7, T03.9, T06.1.
Follow-up: owner merges PR #24.

### E-0164 · 2026-11-27 08:59 (Asia/Colombo) · T06.1 / T06.4 · NOTE
Context: Owner asked whether T06.1 is "the actual app", because they want to decide what the UI looks like.
Decision: Answered no. T06.1 is only the technical shell: electron-vite + React + TS, the security settings, npm scripts and a placeholder window with "Skald" + the version. It contains no visual design.
 - The look (colours, typography, spacing, light/dark tokens, base components, the B10 layout) is set in T06.4.
 - The real screens are T07.1–T07.11.
 - SPEC B10 fixes the STRUCTURE (Home; Book → Voices → Render → Export steps on the left; an inspector; the Jobs drawer; a top-bar Models button; Upscayl-style model cards), not the visual style.
 - The owner's visual decisions are needed before T06.4, not before T06.1, so T06.1 can run now.
Follow-up: before writing the T06.4 prompt, ask for or capture the owner's visual direction (references, colours, fonts, density, any mockups) and record it as a decision.

### E-0165 · 2026-11-27 10:13 (Asia/Colombo) · T06.4 / T07.x · DECISION (owner)
Context: Owner: the UI will follow Apple's "Liquid Glass" design. It is transparent, shows what is behind it, and has light refraction and edge fringing at the corners, like looking through a lens. It is "not just a blur effect". The owner will share phone screenshots of an app when the UI is implemented. "For now just note this down."
Decision (owner): the visual direction is Liquid Glass, with real refraction/lensing, specular edge highlights and chromatic fringing, not frosted blur alone.
Orchestrator's feasibility notes (web research; to be confirmed by a spike):
 - Chromium (and therefore Electron) supports SVG filters inside backdrop-filter: backdrop-filter: url(#filter) with feDisplacementMap for the refraction. Three displacement passes at different scales for R/G/B give chromatic fringing; feSpecularLighting or gradients give the edge highlights. Safari and Firefox lack this, which doesn't matter in Electron.
 - LIMIT: page content cannot sample other apps or the desktop behind the window. backdrop-filter only sees content rendered INSIDE the app. So refraction can bend the app's own background layer (e.g. a wallpaper or a blurred book-cover backdrop) and content scrolling under glass bars and panels — not the user's desktop.
 - The window-level see-through of the desktop is possible only through the OS material (Electron BrowserWindow backgroundMaterial "acrylic"/"mica" on Windows 11, plus transparent). That gives OS blur only, with no refraction control. Community reports note frame, resize and tint quirks.
 - Likely design: an in-app backdrop layer refracted by the glass panels (the full effect), optionally over an OS acrylic window (a desktop hint). Effects are confined to each element's box. Note the Chromium race where the filter is referenced before the SVG exists (flashes transparent).
 - Must keep: A6 accessibility (text contrast; a "reduce transparency/motion" setting with a solid fallback), and performance on low-end Windows laptops without a GPU (D19: Windows primary). Effects must degrade gracefully.
Follow-up:
 - Before T06.4, run a small UI spike (Electron window + 2–3 glass components; measure GPU/CPU on the owner's laptop; test acrylic and frameless on Windows 11) and get the owner's screenshots.
 - Record the result as T06.4's design decision. T06.1 is unaffected, except that the window options (transparent/backgroundMaterial/frame) should stay easy to change.

### E-0166 · 2026-11-27 10:16 (Asia/Colombo) · T03.6 · MERGED (CORRECTION of state)
Context: master is 495210f = "Merge pull request #24 from Guna210/task/T03.6-model-installer". The owner merged it without saying so; GitHub shows #24 merged.
Decision: T03.6 is done. Nothing new unlocks.
Follow-up: none.

### E-0167 · 2026-11-27 10:16 (Asia/Colombo) · T03.7, T02.8 · TASK-ASSIGNED
Context: Owner asked for the T03.7 and T02.8 prompts. Both from master 495210f, in parallel (worker/ vs core/; both append Appendix 3 → the second to merge rebases).
Decisions (the Builders record them in Appendix 3):
T03.7 worker package:
 - worker/pyproject.toml: package skald_worker, requires-python ≥ 3.11; deps pinned to the core's versions (pydantic==2.14.3, numpy==2.5.4, soundfile==0.14.0); setuptools build backend; ruff, mypy and pytest config.
   - CI runs the worker checks with core/.venv's Python from inside worker/, so the package must be importable there (pytest pythonpath = ["."]) and land with ≥ 1 test (E-0041).
   - It must not import skald_core.
 - Registry: worker/skald_worker/adapters/__init__.py holds a module-level dict literal ADAPTER_VERSIONS (E-0097), EMPTY for now ({}).
   - The fake adapter is always runnable as --adapter fake but is NOT listed in ADAPTER_VERSIONS, so the catalog and app never offer it.
   - T04.x adds the real families.
 - Its own stdio JSON-RPC loop with the B8 rules (UTF-8, "\n", one object per line, no batch, by-name params, -32602 with data.kind "internal").
   - Worker errors use the same envelope with a subset of the B8 kinds (internal, out_of_memory, adapter_unavailable, unsupported_format), declared as a Literal duplicated here; T03.8 adds a core-side subset test.
 - stdout protection (the E-0052 fd-level decision, now taken):
   - at startup, os.dup(1) to a private fd for JSON-RPC output;
   - os.dup2(2, 1), so anything else writing to fd 1 (print, os.write(1), C libraries, inherited children) lands on stderr;
   - sys.stdout is redirected to stderr;
   - logs go to stderr.
 - Cancel (a NEW clarification of B6/V3): no worker.cancel method. The core cancels by terminating the worker process (T03.8 restarts it lazily).
   - Synthesize writes to a temp file next to out_path, then os.replace, so a kill never leaves a partial WAV.
   - The contract "cancel" check: kill during a hang mode → no out_path file → a fresh worker works.
 - Adapter base: capabilities (presets, blend, clone, design, speed, style), a params Pydantic model (hello returns its JSON Schema; invalid → -32602), max_chars, languages, deterministic_cpu, voices.
 - Output: mono PCM_16 WAV at the native rate via soundfile.
 - --adapter <name> --check: exit 0 if the adapter imports and its dependencies are present, non-zero otherwise; message on stderr; stdout empty (T03.5 step 4).
 - Fake adapter: 24 kHz deterministic sine; duration scales with len(text); seeded; deterministic_cpu True.
   - A params field fake_mode ∈ ok | fail | hang | silence | clip | stdout_noise | crash. stdout_noise does print(), os.write(1, …) and a child process with inherited stdout; crash = os._exit (for T03.8).
   - All capabilities, including design_sample and clone (a reference_wav that must exist).
 - Contract suite worker/tests/contract/: reusable; drives `python -m skald_worker --adapter <name>` as a SUBPROCESS over stdio.
   - pytest options --adapter (default fake) and --checkpoint-dir.
   - Covers every V3 item (hello, load, voices, synthesize valid WAV/rate/duration > 0, param validation, errors, cancel, unload, shutdown) plus a stdout-purity check in every fake mode.
   - Real adapters will use the torch/gpu markers.
 - Reviewer: Opus (protocol, process safety, reused by every adapter).
T02.8 golden text tests [REVIEW]:
 - (a) test_golden_text.py compares the synthetic fixtures against the TOML.
 - (b) For the two public-domain books it records chapter titles, paragraph counts, display-text char counts and chunk counts (chunk_paragraph on the synthesis text with an empty lexicon, language from the book, max_chars 400) via core/tests/golden/make_golden_text.py into core/tests/golden/text_golden.json, compared automatically. Re-recording needs Orchestrator approval (C3.3).
 - (c) docs/verification/text-review.md: the first and last paragraph of each chapter for the owner's 10-minute skim. It also lists chapters flagged short or skipped, and known Gutenberg boilerplate (header and licence chapters, untagged Contents/ILLUSTRATIONS tables, div.fig captions).
 - Decisions made now, before recording:
   - T02.3 R1-2: <pre> keeps its line breaks like <br> (lines → "\n").
   - Figure captions: <figcaption> is skipped by default (images are skipped; captions interrupt narration). Gutenberg's div.fig span is NOT class-matched → it stays, and is listed in text-review.md. Both go into defaults.md C1.1 item 5.
 - Carry:
   - T02.3 R1-1 (heading_depth from start_el's h1–h6 ancestors + a test);
   - T02.7 R1-1 (cleanup when the cover or book.json write fails), R1-2 (no book → counts 0), R1-3 (cancel at a later chapter and at pre-save), R1-6 (the Appendix 3 row says load_epub_import).
 - [REVIEW] gate: the owner skims text-review.md before merge; the Orchestrator gives the steps.
 - Reviewer: Sonnet (Builder must not be Sonnet).
Follow-up: owner opens two Builder sessions.

### E-0168 · 2026-11-27 11:02 (Asia/Colombo) · T02.8 · FIX-PROMPT (pre-review) + OWNER-ACTION
Context: T02.8 round-1 handoff (Gemini / Antigravity), PR #25 `task/T02.8-golden-text` @f66a039.
 - 4 commits on 495210f; 10 files, +1282/−9: xhtml.py ±45; epub.py 1 line (walk_body_slice's on_exit now also fires for ancestors while state == "inside", for the heading-anchor fix); make_golden_text.py +232; text_golden.json +257; text-review.md 328 lines; tests; defaults.md; SPEC.md.
 - The Builder reports 492 passed. PR #26 (T03.7) is also open; its handoff has not been pasted yet.
CI is RED: core (windows-latest) fails test_make_golden_text_help_refuses_overwrite_and_matches_committed. The script writes LF (newline="\n"), but the committed text_golden.json is checked out with CRLF on the Windows runner (git autocrlf), so the byte comparison fails. Everything else is green.
Decision:
 - Pre-review fix O-1: add .gitattributes lines `core/tests/golden/*.json text eol=lf` and `docs/verification/*.md text eol=lf` (same pattern as the packs locks); nothing else; CI must be green on both OSes.
 - The owner skim ([REVIEW] gate) can start NOW in parallel; O-1 doesn't change the content.
 - Builder decisions noted for the Reviewer: the walk_body_slice on_exit change in the shared T02.2 walker (check that the T02.2 D2 counts and anchor tests are unaffected); pre_depth from the ancestors; <pre> inside table cells; golden metadata without timestamps.
 - The Builder's own observation: Christmas Carol's chapter 2 is titled with Gutenberg's edition-selector blurb (an NCX title) → known Gutenberg content, not a parser bug; tell the owner.
 - Then a fresh Sonnet Reviewer.
Follow-up: owner pastes O-1 into the Builder session and skims text-review.md.

### E-0169 · 2026-11-27 11:07 (Asia/Colombo) · T02.8 · REVIEW-PROMPT
Context: T02.8 O-1 handoff (Gemini), PR #25 @799ae15. Verified by the Orchestrator:
 - one commit on f66a039 (no force-push), touching only .gitattributes (+2 eol=lf lines);
 - CI now green 12/12 (runs 45946546502 and 45946540940); mergeable and clean.
The owner's skim of text-review.md ([REVIEW] gate) is still pending.
Decision: send to a fresh Claude Sonnet Reviewer (Builder Gemini). FOCUS:
 - the shared-walker change in epub.py (on_exit for ancestors while "inside") must not alter T02.2's D2 counts or anchor slicing, nor any T02.3 fixture output;
 - the R1-1 heading fix (no heading flag leaking onto the next paragraphs);
 - <pre> and <figcaption> per E-0167;
 - the golden file: content recorded AFTER the extraction changes; deterministic; the --force guard; no timestamps;
 - text-review.md: readable, with correct known issues;
 - the T02.7 carry tests are meaningful (mutations);
 - Appendix 3, defaults.md and the T02.7 row fix.
Merge needs: APPROVED + the owner's skim.
Follow-up: owner runs the Reviewer and reports the skim.

### E-0170 · 2026-11-27 11:16 (Asia/Colombo) · T02.8 · VERDICT
Context: Reviewer (fresh Claude Sonnet) round 1 on PR #25 @799ae15: APPROVED.
 - Checks: 492 passed; ruff and mypy clean; the T02.2/T02.3 test files are untouched.
 - Ad-hoc cases: an anchor in <p>, inline markup, a table cell or <pre> → identical to master. A nested heading anchor is now correct (master was wrong).
 - <pre> and <figcaption> behave as decided, and a figure's tail is kept.
 - Golden regeneration is byte-identical; the --force guard works.
 - The walker change was judged safe (on_exit for never-entered ancestors, balanced by the depth initialisation).
 - Carry mutations: 3 caught, 2 not (cancel at chapter 0 vs 2; the per-chapter checkpoint removed).
Findings:
 - R1-1 [Minor] the "cancel at a later chapter" test can't distinguish a mid-import cancel from the pre-save checkpoint (the production code is correct).
 - R1-2 [Nit] an unused type: ignore in tests (dropped).
 - R1-3 [Nit] the public-domain books have no <pre>/<figcaption>, so the golden doesn't cover them; the unit tests do (noted).
Decision: PR #25 is approved. Merge is BLOCKED only on the owner's text-review.md skim ([REVIEW] gate). R1-1 → "when touched next" (test_book_rpc.py: record the on_chapter indices and a loader-returned flag; assert the cancel happens before the loader finishes). After the owner's "looks fine", the Orchestrator signs off the gate and records the sign-off in Appendix 3 via the next PR (CLAUDE.md [REVIEW] gates).
Follow-up: owner reports the skim; then merge.

### E-0171 · 2026-12-06 10:29 (Asia/Colombo) · T02.8 · REVIEW-GATE
Context: Owner skimmed docs/verification/text-review.md on the T02.8 branch: "it looks okay to me".
Decision: [REVIEW] gate for T02.8 SIGNED OFF.
 - Reviewer APPROVED (E-0170).
 - CI green 12/12 at 799ae15, re-checked now; the PR is still mergeable and clean.
 - The owner told to merge PR #25 (normal merge).
 - The sign-off row goes into Appendix 3 via the next PR that touches SPEC.md: "2026-12-06 | T02.8 | [REVIEW] sign-off | Golden values for the two public-domain books recorded (core/tests/golden/text_golden.json); the owner skimmed docs/verification/text-review.md on 2026-12-06 and found no problems beyond the listed known issues | Owner".
Follow-up: the next PR (likely T03.7's rebase) adds the sign-off row.

### E-0172 · 2026-12-06 10:30 (Asia/Colombo) · T02.8 · MERGED
Context: Owner: "Merged #25". master is now c00fbfa = "Merge pull request #25 from Guna210/task/T02.8-golden-text" (normal merge).
Decision: T02.8 is done; Phase 2 (T02.1–T02.8) is COMPLETE. Nothing newly unlocked (Phase 5 needs Phase 3/4 work).
Follow-up: the T02.8 sign-off row rides on the T03.7 rebase.

### E-0173 · 2026-12-06 10:30 (Asia/Colombo) · T03.7 · FIX-PROMPT (rebase before review)
Context: T03.7 round-1 handoff (Antigravity / Gemini 3.1 Pro), PR #26 `task/T03.7-worker-protocol` @706a464. Verified by the Orchestrator:
 - 3 commits on 495210f; 11 files, +2509/−3: protocol.py +782, fake.py +264, __main__ +97, adapters/__init__ +24, pyproject +46, contract suite (conftest +223, test_contract +642), test_protocol +418, SPEC.md, and AGENTS.md (filling in the "Run worker contract tests" placeholder row reserved for T03.7 → in scope);
 - CI green 12/12; no secrets;
 - after #25 merged it CONFLICTS with master c00fbfa in SPEC.md (Appendix 3 and the index).
The Builder reports 34 worker tests and the core suite pass.
Builder decisions:
 - hello's params_schema field;
 - --check writes a one-line JSON on stderr (stdout stays empty; PackManager merges stderr);
 - ruff/mypy target py311 with ignore_missing_imports for soundfile;
 - extra contract options --checkpoint-id and --device.
Decision: rebase-only prompt, which also adds the T02.8 [REVIEW] sign-off row (E-0171 wording) to Appendix 3. Keep the T02.8 rows first, then T03.7's, then the sign-off row; both index ticks; --force-with-lease; CI green. Then a fresh Claude Opus Reviewer.
Follow-up: owner pastes the rebase prompt into the T03.7 Builder session.

### E-0174 · 2026-12-06 10:38 (Asia/Colombo) · T03.7 · REVIEW-PROMPT
Context: T03.7 rebase handoff (Gemini 3.1 Pro), PR #26 @609600c. Verified by the Orchestrator:
 - rebased on c00fbfa (an ancestor); mergeable and clean;
 - range-diff: both code commits are identical (=); only the SPEC commit differs;
 - the SPEC diff vs master is the B6 hello row change plus the 3 T03.7 rows plus the T02.8 sign-off row (E-0171 wording, verbatim);
 - CI green 12/12 (runs 47611258231 and 47611254377).
Decision: send to a fresh Claude Opus Reviewer (Builder Gemini; the protocol and process safety that every adapter reuses). FOCUS:
 - stdout protection on both OSes, including the inherited child process and C-level writes, and stdout purity in every fake mode;
 - the JSON-RPC rules vs T01.2;
 - cancel-by-terminate plus the atomic temp→replace WAV (and no temp debris left behind);
 - the B6 methods and hello fields;
 - --check semantics (stdout empty; the JSON on stderr; exit codes; vs PackManager step 4's parsing);
 - ADAPTER_VERSIONS = {} is readable by T03.1's load_adapter_versions, and fake is not listed;
 - no skald_core import;
 - the contract suite is reusable for real adapters (options, markers, timeouts);
 - Ponytail: protocol.py is 782 lines;
 - tests are meaningful (mutations);
 - Appendix 3 and B6 match E-0167.
Follow-up: owner runs the Reviewer.

### E-0175 · 2026-12-06 10:48 (Asia/Colombo) · T03.7 · VERDICT + FIX-PROMPT
Context: Reviewer (fresh Claude Opus) round 1 on PR #26 @609600c: CHANGES REQUESTED.
 - Checks: 34 passed; ruff and mypy strict clean; CI green.
 - Probes OK: stdout_noise; ctypes write(1)/puts; a child echo → stderr only; the private fd isn't inherited; -32700/-32600/-32601/notification/-32602 kind internal; a 20 MB line → a clean error; identical-seed WAVs byte-identical; mono PCM_16 24 kHz; design_sample works.
 - load_adapter_versions → {}.
 - --check is compatible with PackManager step 4 (it scans the merged output for the worker_version JSON line).
 - Mutations: dup2, batch and data.kind caught; a direct write to out_path NOT caught.
Findings:
 - R1-1 [Major] the atomic-write guarantee is untested (the hang test stalls before the write; there is no folder-listing assertion).
 - R1-2 [Minor] pytest-timeout is undeclared in worker/pyproject (it passes only via the core venv); a pack env lacks the test deps.
 - R1-3 [Minor] hard-coded 30 s/20 s timeouts, so real adapters will exceed them; no torch/gpu markers yet.
 - R1-4 [Minor] Ponytail: protocol.py has about 100–150 avoidable lines (_write_lock; register/_MethodEntry generic dispatch; a 3-level serialization fallback; duplicated synth/design tails; _run_check duplicating protect).
 - R1-5 [Minor] stdin is not protected: an adapter child process without stdin=DEVNULL could swallow request lines.
 - R1-6 [Nit] a comment to keep the adapter import after protect_stdout.
 Notes for T03.8: the worker is strictly sequential (one in-flight call); after a terminate, delete any .<stem>.*.tmp.wav next to the out_path; adapters must map OOM to out_of_memory (T04.x).
Decision: round 2.
 - FIX R1-1: a unit test of write_wav_atomic (patch sf.write/os.replace: out_path must not exist during the write, and the temp file is in the same dir under a different name) plus a folder-listing == [out_path.name] assertion after synth.
 - FIX R1-2: [project.optional-dependencies] dev = pytest==9.2.0, pytest-timeout==2.4.0 (the core's pins). PLUS a NEW option --worker-python (default sys.executable): the suite runs in the core venv and only the worker subprocess runs in the pack's interpreter, so packs never need the test deps. Document it in the suite docstring.
 - FIX R1-3: --call-timeout (default 20 s) driving the RPC waits and the per-test timeout; markers deferred to the first real adapter (T04.1).
 - FIX R1-5: protect stdin the same way (dup fd 0 to a private fd for the reader, dup2 os.devnull onto 0), with a test that a child reading stdin gets EOF and the requests keep working.
 - FIX R1-6: the one-line comment.
 - DEFER R1-4 (Ponytail cleanup) to T04.1, which touches protocol.py for the first real adapter; not worth the regression risk now.
Why: R1-1 is the property T03.8's cancel depends on; R1-2/R1-3 make the suite actually reusable by T04.x; R1-5 closes the input-side twin of the stdout risk cheaply.
Follow-up: the same Reviewer session for round 2.

### E-0176 · 2026-12-06 23:49 (Asia/Colombo) · T03.7 · REVIEW-PROMPT (round 2)
Context: T03.7 round-2 handoff (Gemini 3.1 Pro), PR #26 @a0857e9. Verified by the Orchestrator:
 - one commit on 609600c (no force-push); 7 worker files, +299/−27; no SPEC changes;
 - CI green 12/12 (runs 47613001363 and 47612997343); mergeable and clean.
The Builder reports 36 worker tests and 3 mutations caught.
Builder decisions:
 - the per-test timeout = max(1, call_timeout × 4), set in pytest_collection_modifyitems;
 - a new fake_mode stdin_noise, for the pipelined stdin test.
Decision: round 2 goes to the same Opus Reviewer session. FOCUS:
 - R1-1/R1-2/R1-3/R1-5/R1-6 are fixed;
 - re-run the direct-write mutation;
 - protect_stdin on Windows (dup of a pipe fd, a devnull dup2, and a non-inheritable private fd);
 - --worker-python actually launches the given interpreter, for the check too;
 - --call-timeout drives both the waits and the per-test limit;
 - no regressions in the round-1 probes.
Follow-up: owner pastes into the Reviewer session.

### E-0177 · 2026-12-12 11:10 (Asia/Colombo) · T03.7 · VERDICT
Context: Reviewer (same Opus session) round 2 on PR #26 @a0857e9: APPROVED.
 - Clean venv with worker[dev]: 36 passed under --strict-markers.
 - Mutations: a direct write → caught; no dup2 onto fd 0 → caught.
 - One pipelined session of 11 requests, all answered in order with no temp files.
 - fd probe: fd 0 → /dev/null; the private fds are non-inheritable.
 - --worker-python verified through a logging wrapper (9 launches plus both --check runs).
 - --call-timeout 0.01 fails fast; 30 passes.
 - --check is still compatible with PackManager.
Findings: R2-1 [Nit] _run_check doesn't protect stdin (PackManager passes stdin=DEVNULL); R2-2 [Nit] the determinism/noise tests are fake-only (intended). Both dropped.
Decision: Merge PR #26 (normal merge; mergeable and clean, head a0857e9, CI green 12/12, E-0176).
 - T03.8 must add a one-line mention of the R1-5 stdin protection to the Appendix 3 T03.7 row (T03.8 touches SPEC anyway).
 - T04.1 carries R1-4 plus the markers and the OOM mapping (E-0175).
After merge: T03.8 (worker manager in the core; needs T03.7 + T03.5 + T01.3) becomes available. Announce only (E-0057).
Follow-up: owner merges PR #26.

### E-0178 · 2026-12-12 11:26 (Asia/Colombo) · T03.7 · MERGED
Context: Owner: "Merged #26". master is now cdbef8e = "Merge pull request #26 from Guna210/task/T03.7-worker-protocol" (normal merge). The T02.8 sign-off row is now on master.
Decision: T03.7 is done. T03.8 is now available; T03.9 was already available.
Follow-up: none.

### E-0179 · 2026-12-12 11:26 (Asia/Colombo) · T03.8, T03.9 · TASK-ASSIGNED
Context: Owner asked for the T03.8 and T03.9 prompts. Both from master cdbef8e, in parallel (core/workers vs docs/spikes; both append Appendix 3 → the second to merge rebases). Together they unblock T04.1 (Kokoro).
Decisions (the Builders record them in Appendix 3):
T03.8 worker manager (core/skald_core/workers/manager.py; no RPC methods in this task):
 - Command:
   - pack families → <pack venv python> -m skald_worker --adapter <family> (Scripts/python.exe on Windows, bin/python on Linux; env from PackManager's build_python_env);
   - Kokoro → in dev the core interpreter -m skald_worker --adapter kokoro; frozen, the core executable with --worker kokoro. T03.8 adds a minimal --worker <name> flag to skald_core.__main__ that hands off to skald_worker's main (it imports skald_worker ONLY in that mode); T09.1 bundles it.
   - Tests use --adapter fake.
 - Spawn: stdin/stdout/stderr pipes, CREATE_NO_WINDOW on Windows. A stdout reader thread feeds a queue (for read timeouts); a stderr DRAIN thread prevents a pipe deadlock, forwards lines to ctx.log during a call (otherwise to the core log) and keeps the last 200 lines for crash details.
 - Strictly ONE in-flight call per worker (a lock); never send a request mid-call (E-0175).
 - Lifecycle: hello → load {checkpoint_id, files_dir, device} → keep warm → idle unload after 5 min (configurable) → one model worker at a time (configurable max_workers=1); a request for a different model shuts down the current one first. Device = "cuda:<gpu_index>" from the T03.3 fit, otherwise "cpu".
 - Timeouts (configurable): load 900 s, synthesize/design 300 s, others 30 s. On a timeout → kill the process tree → SkaldError kind timeout, with NO automatic retry (a hang repeats); the next call respawns.
 - Crash (the process exits or the pipe closes mid-call) → respawn + hello + load, then retry the SAME call once; a second crash → worker_crashed (details: exit code, the stderr tail).
 - CUDA OOM: a worker error kind out_of_memory passes through; "CUDA out of memory"/"OutOfMemoryError" text in a crash's stderr tail → out_of_memory with the hint "Try a smaller checkpoint or CPU".
 - Cancel: the worker process is registered with the job ctx (T01.3 register_subprocess) for the duration of a call, so job.cancel kills the tree via T01.3; afterwards the manager deletes any .<stem>.*.tmp.wav next to out_path and the job ends cancelled; the next call respawns lazily.
 - Fake adapter: add a small param delay_s (sleep, then succeed), so tests can kill the worker mid-call and check that restart-and-retry SUCCEEDS.
 - A core-side test (ast-parsed, no import) that the worker's error-kind Literal is a subset of ErrorKind.
 - Carry: a one-line mention of the worker's stdin protection in the Appendix 3 T03.7 row (E-0177).
 - Tests (fake): success; kill mid-call → restart once and succeed; crash twice → worker_crashed; hang → timeout kill; cancel kills and leaves no temp WAV; idle unload; model switch; a stderr flood doesn't deadlock.
 - Reviewer: Opus (Builder must not be Opus).
T03.9 Kokoro G2P / espeak-ng GPL spike [SPIKE][REVIEW]:
 - Deliverables:
   - docs/spikes/kokoro-g2p.md;
   - reproducible throwaway scripts in docs/spikes/kokoro-g2p/ with their outputs, in a throwaway venv (.cache/ or a temp dir), never installed globally on the owner's laptop;
   - pinned versions of kokoro-onnx, misaki and extras, plus the model files (kokoro-onnx model-files-v1.1).
 - Questions:
   - per Kokoro language (en-us, en-gb, es, fr, hi, it, ja, pt-br, zh): the G2P path, and whether espeak-ng is used AND HOW. Note: loading libespeak-ng IN-PROCESS (phonemizer / espeakng_loader / ctypes) violates D10;
   - the extras' licences and on-disk sizes (e.g. misaki[ja] pyopenjtalk/fugashi/unidic; misaki[zh] jieba/pypinyin etc.);
   - (a) English without the espeak fallback: count the out-of-dictionary words on the two public-domain books and what misaki outputs for them, with examples;
   - (b) an espeak-ng EXECUTABLE subprocess on Windows and Linux: availability, size, licence, the source-offer obligations, a mirror like deps-v1 (D12);
   - (c) any permissive fallback with clear provenance, including the licences of its weights and data.
 - Recommendation per language: (a), (b), (c) or not offered for Kokoro at launch. Also the bundle-size impact on the core (T09.1).
 - [REVIEW]: the Orchestrator reviews it, plus an Opus Reviewer. Any recommendation to SHIP the espeak-ng binary (GPL) goes to the owner for confirmation (a licensing consequence; CLAUDE.md). The outcome is recorded in Appendix 3 in a fix round after the decision (like T03.4's G-decisions).
Follow-up: owner opens two Builder sessions.

### E-0180 · 2026-12-12 11:54 (Asia/Colombo) · T03.8 · REVIEW-PROMPT
Context: T03.8 round-1 handoff (Antigravity / Gemini), PR #27 `task/T03.8-worker-manager` @3a82a77. Verified by the Orchestrator:
 - 5 commits on cdbef8e (an ancestor); mergeable and clean; CI green 12/12; no secrets;
 - 8 files, +2322/−3: workers/manager.py +1128, test_worker_manager.py +1062, __main__.py ±17 (--worker), jobs/manager.py +8 (unregister_subprocess), fake.py +9 (delay_s), worker test_protocol +63, SPEC.md (the T03.7 stdin sentence, 3 T03.8 rows, the tick).
The Builder reports core 509 passed and worker 37 + contract 10 passed. PR #28 (T03.9) has not appeared yet.
Builder decisions, all accepted:
 - unregister_subprocess, so a finished call detaches the warm worker from the job (otherwise a later cancel of that job would kill a shared worker) → necessary;
 - --worker <name> [--check] via importlib;
 - an optional WorkerTarget.pack_dir;
 - OOM found in the crash stderr → out_of_memory WITHOUT the retry (a retry would OOM again) → a sensible refinement of E-0179.
Decision: send to a fresh Claude Opus Reviewer. FOCUS:
 - concurrency and lifecycle (the lock, idle unload racing a new call, a model switch, shutdown during a call, thread safety);
 - the timeout/crash/OOM/cancel state machine vs E-0179 plus decision 4;
 - the stderr drain (no deadlock; forwarding to the right ctx; the 200-line tail);
 - cancel via T01.3 register/unregister (no kill of a shared warm worker after the call; no leak of registered processes);
 - temp-WAV cleanup;
 - the command resolution, including --worker in frozen mode not changing normal startup;
 - Windows specifics;
 - Ponytail: manager.py is 1128 lines;
 - tests are meaningful and never hang (mutations);
 - Appendix 3.
Follow-up: owner runs the Reviewer.

### E-0181 · 2026-12-12 12:51 (Asia/Colombo) · T03.8 · VERDICT
Context: Reviewer (fresh Claude Opus) round 1 on PR #27 @3a82a77: APPROVED.
 - Checks: 509 passed; mypy strict clean; the T01.3 tests are untouched (+8 lines only).
 - Leak probe (ok → crash → hang → ok → idle unload → synth → shutdown): no leaked threads or children.
 - Mutations caught 5. Not caught: 3 crash attempts; a retry on timeout; a cleanup broadened to any .<stem>.* file.
 - Concurrency judged sound: a single _cond lock; a late idle timer re-checks; a switch waits; retiring slots count toward max_workers; shutdown waits, then kills.
 - The state machine OK (a non-crash JSON error keeps the worker warm; a crash during the retry's load = the second crash; cancel wins).
Findings:
 - R1-1 [Minor] the crash and timeout tests don't count spawns (exactly 2 / 1 / 2).
 - R1-2 [Minor] Appendix 3 lacks Builder decisions 1, 3 and 4 and the --worker --check passthrough.
 - R1-3 [Minor] the cleanup test plants no sibling files.
 - R1-4 [Minor] Ponytail: about 250 avoidable lines (the retire sequence ×6, unload_idle/time_fn, _infer_log_level, unused WorkerLoadInfo fields, two public shutdown paths).
 - R1-5 [Minor] the stderr lines are unbounded in size (cap at about 8 KB); a log line may reach a just-finished ctx (harmless).
 - R1-6 [Nit] shutdown during a call → a bare RuntimeError instead of a SkaldError.
 Noted: Windows is covered only by CI; with pack_dir the caller must pass a validated dir.
Decision: Merge PR #27 (normal merge; mergeable and clean, head 3a82a77, CI green 12/12).
 - R1-2 → recorded in the T03.9 decision-recording round (the T03.9 PR rebases after #27 and will touch Appendix 3 anyway).
 - R1-1, R1-3, R1-5 (line cap), R1-6 and R1-4 (the _retire helper; dropping the unused API) → CARRIED to the first task that touches workers/manager.py (likely T05.5 render executor; or T04.1 if it does).
Why: approved, no blockers or majors; the fixes are test-strength and tidy-ups, cheaper folded into the next owner of the file.
After merge: T04.1 still needs T03.9. Nothing else unlocks (T05.x needs T04.x).
Follow-up: owner merges PR #27.

### E-0182 · 2026-12-12 12:54 (Asia/Colombo) · T03.8 · MERGED
Context: Owner: "Merged #27". master is now 9799cf2 = "Merge pull request #27 from Guna210/task/T03.8-worker-manager" (normal merge).
Decision: T03.8 is done. T04.1 still waits for T03.9.
Follow-up: none.

### E-0183 · 2026-12-12 12:54 (Asia/Colombo) · T03.9 · REVIEW-PROMPT + OWNER-ACTION (licensing question)
Context: T03.9 round-1 handoff (Gemini / Antigravity), PR #28 `task/T03.9-kokoro-g2p-spike` @405fb98.
 - 3 commits on cdbef8e; 12 files, +12066: kokoro-g2p.md 319 lines, 5 scripts, 5 result JSONs; SPEC.md only ticks the box;
 - CI green 12/12; no secrets;
 - after #27 merged it CONFLICTS in SPEC.md (the index tick) → resolve in the decision round.
Key findings (claimed; to be verified by the Reviewer):
 - kokoro-onnx 0.6.1 imports phonemizer (GPL-3.0+) and espeakng_loader unconditionally and ctypes-loads libespeak-ng IN-PROCESS even with is_phonemes=True → it violates D10 and cannot be imported in the core. A direct onnxruntime.InferenceSession runner (about 40–60 lines) runs the same ONNX graph with zero GPL.
 - misaki English WITHOUT a fallback emits "❓" (not in Kokoro's vocabulary) for 1.9% (pg43) and 1.0% (pg46) of tokens, silently dropping names (Utterson, Hyde, Jekyll, Cratchit, Fezziwig) → unacceptable.
 - (b) the espeak-ng 1.52.0 executable as a subprocess: Linux binary 0.5 MB + 18.4 MB data (7.1 MB .tar.xz); about 9 ms/word (1 ms/word batched); en-us 96/98 and en-gb 106/108 parity; 9/10 non-English. The Windows portable build and latency are unverified.
 - (c) a permissive en-us fallback: cmu_misaki_us.json + PeterReid's BART ONNX (3 MiB, about 4.7 ms/word), en-us only.
 - ja/zh: not offered at launch (unidic about 770 MB; zh 86 MiB + 379 MB; sdist-only packages; CC-BY-SA dictionaries).
 - Recommendation: en-us, en-gb, es, fr, hi, it, pt-br via (b), plus kokoro-v1.0.fp16.onnx (156 MiB) for the T09.1 budget.
 - Open legal note: misaki depends on num2words 0.5.14 (LGPL-2.1), bundled in-process.
Orchestrator decisions (proposed; adopted only after the Reviewer confirms the facts):
 - G-K1 (D2 exception): T04.1 runs Kokoro through a minimal onnxruntime runner that mirrors kokoro-onnx 0.6.1's inference code (MIT; attribute it in the file and in the notices), NOT importing kokoro-onnx. Model files are still kokoro-onnx's release assets. Parity check: record once in a throwaway env that ids → audio match kokoro-onnx (is_phonemes) for a few inputs. Amend the D8 wording accordingly. Why: running the upstream ONNX graph unchanged is not a reimplementation of the model; only the thin wrapper is mirrored, and that is the only way to satisfy D10.
 - G-K2: misaki is the G2P (not reimplemented). In-process loading of libespeak-ng is forbidden; misaki's espeak backend must not be used. The fallback for OOV words is decided by the owner (G-K3).
 - G-K3 (OWNER): ship the espeak-ng 1.52.0 EXECUTABLE (GPL-3.0) as a separate program — option (b), the Orchestrator's recommendation. This gives 7 languages on CPU, mirrors misaki's intended fallback (D2) and follows the ffmpeg precedent (D12: separate exe + licence text + the exact source tarball on our deps mirror). The alternative is option (c): en-us only for Kokoro, with the other languages left to GPU/pack models.
 - G-K4: ja and zh are not offered for Kokoro at launch.
 - G-K5: num2words (LGPL-2.1) is allowed in-process (D10 forbids only GPL/AGPL; the soundfile precedent). For T09.1, collect num2words as plain .py files outside the PYZ archive so it can be replaced, and ship the LGPL text + a source link. Suggest the owner gets an outside licensing opinion if unsure.
 - G-K6: the fp16 vs fp32 model choice is left to T04.1 (size plus a listening/WER comparison, per its Do list).
Decision: send to a fresh Claude Opus Reviewer to VERIFY the facts (re-run key scripts). In parallel, put G-K3 to the owner. After both, a decision round on the Builder side: rebase; record G-K1…G-K6 in Appendix 3 and amend D8 (plus D10 wording); add the T03.8 R1-2 rows.
Follow-up: owner answers G-K3 and runs the Reviewer.

### E-0184 · 2026-12-12 14:25 (Asia/Colombo) · T03.9 · VERDICT + DECISION (owner) + FIX-PROMPT
Context: Reviewer (fresh Claude Opus) round 1 on PR #28 @405fb98: CHANGES REQUESTED, doc-only, no blockers.
 VERIFIED:
 - claim 1: kokoro_onnx/__init__.py:20 → tokenizer.py:8-10 imports; Kokoro.__init__ → ctypes LoadLibrary (tokenizer.py:37); libespeak-ng in /proc/self/maps after Kokoro(). Licences: kokoro-onnx MIT, phonemizer GPL-3.0+; the espeakng-loader wheel has no licence and bundles the GPL .so;
 - claim 2: byte-identical re-run; '❓' dropped silently;
 - claim 3: binary and data sizes, parity, edge cases; GPL-3.0+; source tag 1.52.0 commit 4870adfa…;
 - claim 4: inference4j and PeterReid Apache-2.0 (misaki silver provenance unclear);
 - claim 5: sdist-only confirmed;
 - claim 7: num2words is LGPL, imported unconditionally by misaki.en.
 NOT verified: the source tarball hash; anything running on Windows; scripts 01/04/05 not re-run; the CC-BY-SA claims; Hindi CPU coverage by other models; legal readings.
 Findings:
 - R1-1 [Major] the Windows figures are wrong or unmeasured. MSI data = 441 files / 22.9 MiB. espeak-ng.exe needs libespeak-ng.dll + VCRUNTIME140/UCRT; the DLL imports MSVCP140, VCRUNTIME140_1 and mbrola.dll. There is no official portable zip, but msiextract on Linux reproducibly extracts it. The MSI's ProductVersion says 1.51.0 while the binaries say 1.52.0, so pin by SHA.
 - R1-2 [Minor] the data file count is 364, not 303.
 - R1-3 [Minor] the espeakng-loader wheel has no licence metadata/file and bundles GPL without COPYING.
 - R1-4 [Minor] absolute paths and a machine-account name in results/01 (6 lines).
 - R1-5 [Minor] "nodded" is OOD only under en-gb.
 - R1-6 [Minor] the ja sizes are documented, not measured; the sdist count wording.
 - R1-7 [Nit] the source tarball isn't verified → mirror our own copy.
 Reviewer's notes adopted:
 - misaki/espeak.py can't be imported (it imports phonemizer), so the E2M table must be copied (Apache-2.0, with attribution) and the "^" stripped;
 - the ~40-line runner replaces only Kokoro.create's session call; Skald's own chunker replaces kokoro-onnx's chunker/trim;
 - pin plain misaki==0.9.4 (never [en], misaki-fork or main), plus a lock check that fails on phonemizer, phonemizer-fork, espeakng-loader and kokoro-onnx;
 - Kokoro ONNX is not bit-deterministic on CPU.
Owner: "let's go with option A" → G-K3 = ship the espeak-ng 1.52.0 EXECUTABLE (GPL-3.0) as a separate program.
FINAL gate decisions (to be recorded in Appendix 3 by the Builder):
 - G-K1 (amends D2 and D8): Kokoro runs through a minimal onnxruntime runner mirroring kokoro-onnx 0.6.1's inference call (MIT; attribute it). kokoro-onnx is never imported. The model files are the kokoro-onnx release assets.
 - G-K2: G2P = plain misaki==0.9.4 (its English lexicons; misaki's espeak module is never imported). For OOV words and non-English languages, our own small subprocess call to the espeak-ng executable (--ipa=3 --tie=^ --stdin), with misaki's E2M mapping copied (Apache-2.0, attributed) and the ^ stripped. Never load libespeak-ng in-process. A lock/dependency check rejects phonemizer, phonemizer-fork, espeakng-loader and kokoro-onnx.
 - G-K3 (owner): ship espeak-ng 1.52.0 as a separate executable.
   - Linux: built from tag 1.52.0 (commit 4870adfa…).
   - Windows: extracted from the official espeak-ng.msi (pinned by SHA-256 12,765,862 B 7f673c70…, NOT by ProductVersion) via msiextract — espeak-ng.exe + libespeak-ng.dll + espeak-ng-data. The VC++ runtime DLLs come from the frozen core's own runtime, or are shipped app-local (T04.1/T09.1 to confirm; check whether mbrola.dll is a hard import).
   - Ship the GPL-3.0 text and mirror OUR OWN copy of the source tarball in a new deps-v* release (the owner creates the release; D12 pattern).
 - G-K4: Kokoro languages at launch: en-us, en-gb, es, fr, hi, it, pt-br. NOT ja or zh.
 - G-K5: num2words (LGPL-2.1) allowed in-process (D10 forbids only GPL/AGPL). T09.1 collects it as plain .py outside the PYZ so it is replaceable; T09.4 ships the LGPL text + a source link. An outside licensing opinion is optional.
 - G-K6: fp16 vs fp32 is decided in T04.1 by size plus a listening/WER check.
 - Also: amend D10 to note that the spike decided espeak-ng is used as a separate executable.
Decision: decision round (round 2) on the Builder side:
 - rebase onto 9799cf2 (the SPEC tick conflict);
 - fix R1-1…R1-6 in the write-up/JSON (R1-7: note that the mirror uses our own uploaded copy);
 - record G-K1…G-K6 in Appendix 3 plus the D2/D8/D10 amendments;
 - add the T03.8 R1-2 rows (E-0181);
 - add the T03.9 [REVIEW] sign-off row.
Then the same Reviewer for round 2.
Follow-up: owner pastes the fix prompt.

### E-0186 · 2026-12-12 16:51 (Asia/Colombo) · T03.9 · REVIEW-PROMPT (round 2)
Context: T03.9 decision-round handoff (Gemini), PR #28 @b2edfba. Verified by the Orchestrator:
 - rebased on 9799cf2 (an ancestor); mergeable and clean; CI green 12/12 (runs 48967337037 and 48967340862);
 - the diff still holds no product code (SPEC + docs/spikes only);
 - grep of the whole diff: no /home/, /root/, /Users/ or account name;
 - SPEC: the D2, D8 and D10 amendments read correctly (D2 allows mirroring the thin wrapper when an official package violates D10, never the model graph; D8 = the minimal onnxruntime runner mirroring kokoro-onnx 0.6.1; D10 names espeak-ng 1.52.0 as the separate executable);
 - 4 T03.8 rows, G-K1…G-K6 (G-K3 decided by Owner), and the verbatim [REVIEW] sign-off row.
Decision: round 2 goes to the same Opus Reviewer session. FOCUS:
 - R1-1…R1-7 are fixed (the Windows facts are correct, with no Linux numbers in Windows columns; 364; the espeakng-loader wheel note; paths relativised and script 01 fixed; "nodded"; the documented-vs-measured labels; our own tarball copy);
 - the SPEC rows faithfully match E-0184 (G-K1…G-K6, D2/D8/D10);
 - nothing else changed.
After APPROVED: merge #28 → T04.1 (Kokoro) becomes available. The [REVIEW] gate is signed off by the row (Orchestrator), conditional on that approval.
Follow-up: owner pastes into the Reviewer session.

### E-0187 · 2026-12-12 16:51 (Asia/Colombo) · — · CORRECTION
Context: Entry number E-0185 was skipped; the log goes from E-0184 to E-0186.
Decision: No entry E-0185 exists, and nothing is missing. Numbering continues from E-0187.
Follow-up: none.

### E-0188 · 2026-12-12 17:34 (Asia/Colombo) · T03.9 · VERDICT + FIX-PROMPT (round 3)
Context: Reviewer (same Opus session) round 2 on PR #28 @b2edfba: CHANGES REQUESTED. R1-1…R1-7 are all fixed; the 4 T03.8 rows match the code; D8, D10, G-K1/2/4/6 are accurate.
Findings:
 - R2-1 [Major] stale TASK TEXT contradicts G-K1/G-K2/D8:
   - T04.1 Do (adds kokoro-onnx + "misaki with extras"; blending "if kokoro-onnx accepts a style vector");
   - T09.1 Do (bundles kokoro-onnx);
   - the A5 core-deps row (kokoro-onnx);
   - the architecture diagram ("kokoro-onnx + ORT");
   - no Appendix 3 pointer in the T04.1/T09.1/T09.4 Read lists.
   This was the Orchestrator's omission in E-0184 (the decisions were recorded but the affected task text wasn't updated).
 - R2-2 [Minor] G-K3's "VC++ runtime from the frozen core" over-claims: Windows searches the exe's own folder → copy the VC runtime DLLs next to espeak-ng.exe.
 - R2-3 [Minor] G-K5's outside-the-PYZ requirement isn't in T09.1; also label it the Orchestrator's reading, not a legal opinion.
 - R2-4 [Minor] D2's mirroring exception must be restricted to permissive code (never GPL/AGPL).
 - R2-5 [Minor] G-K3: the MSI ↔ tag correspondence rests on the version string; record both SHAs in deps.lock.json; the Windows archive is our own repack.
 - R2-6 [Nit] keep the sign-off row once R2-1 is fixed.
Decision: round 3 — the LAST before CLAUDE.md's rethink rule. The fix prompt gives EXACT replacement text for each spot to minimise the risk. The Orchestrator will check the diff itself before sending it to the Reviewer (pre-review, as in T02.4).
Follow-up: owner pastes the fix prompt.

### E-0189 · 2026-12-13 12:09 (Asia/Colombo) · T03.9 · REVIEW-PROMPT (round 3)
Context: The session moved to a new container; the orchestrator worktree was recreated from origin/orchestrator (50586b4, intact). T03.9 round-3 handoff (Gemini), PR #28 @c6cf218: one commit on b2edfba (no force-push); SPEC.md ±11 lines plus 1 doc line; CI green 12/12 (runs 49075375624 and 49075378682); mergeable and clean.
Orchestrator pre-check of the diff — every replacement matches the E-0188 prompt verbatim:
 - D2 is permissive-only;
 - the diagram line "ORT + misaki/espeak  " keeps the width (the Builder measured 72 columns, borders aligned);
 - the core deps row;
 - T04.1 Read + Do (no kokoro-onnx import; plain misaki; the espeak subprocess; the dependency ban; deps.lock + mirror; fp16/fp32 by listening + WER);
 - T09.1 Read + Do (num2words outside the PYZ with a smoke-test check; espeak-ng + DLLs + VC runtime next to the exe; never kokoro-onnx);
 - T09.4 Read + Do (the GPL/LGPL/MIT/Apache notices);
 - G-K3 (the VC runtime next to the exe; the MSI ↔ tag note; both SHAs; our repack);
 - G-K5 (not a legal opinion);
 - §5.1 (the repack sentence).
 The 12 remaining kokoro-onnx hits are all in allowed places.
Decision: round 3 goes to the same Opus Reviewer session. If APPROVED → merge #28 → T04.1 is available.
Follow-up: owner pastes into the Reviewer session.

### E-0190 · 2026-12-13 12:20 (Asia/Colombo) · T03.9 · VERDICT + REVIEW-GATE
Context: Reviewer (same Opus session) round 3 on PR #28 @c6cf218: APPROVED. R2-1…R2-5 fixed; the diagram is 72 columns throughout; D2/D8/D10, A5, T04.1, T09.1, T09.4 and G-K1…G-K6 read consistently; every remaining kokoro-onnx hit is a ban, an attribution, the model-file source or history.
Findings (none blocking):
 - R3-1 [Minor] spaCy 3.8.21 + en_core_web_sm 3.8.0 (needed by misaki.en, pinned in spike §8.3) aren't named in A5/T04.1.
 - R3-2 [Minor] T04.1 can't upload to the deps-v* mirror itself (an owner step); its CI needs espeak-ng.
 - R3-3 [Minor] the T01.1 history line → append "(superseded by G-K1/G-K2)".
 - R3-4 [Nit] "G2P per the spike" is duplicated in T04.1.
 - R3-5 [Nit] the spike still says "VC++ if app-local" (the spike is findings; G-K3 governs) → dropped.
 - R3-6 [Nit] G-K3's question wording "with GPL-3.0 compliance" → "with the GPL-3.0 text and source mirror".
[REVIEW] GATE: SIGNED OFF by the Orchestrator. The spike's facts were verified by the Reviewer over 3 rounds; decisions G-K1…G-K6 were adopted (G-K3 by the owner, E-0184); the sign-off row is already in the PR's Appendix 3 (dated 2026-12-12). Still unverified and carried to T04.1: Windows runtime/latency, mbrola.dll, the VC runtime set.
Decision: Merge PR #28 (normal merge; mergeable and clean, head c6cf218, CI green 12/12, E-0189). R3-1, R3-3, R3-4 and R3-6 → carried into the T04.1 prompt (T04.1 edits SPEC anyway).
R3-2 plan for the T04.1 prompt:
 - T04.1 adds a workflow_dispatch workflow (contents: read) that builds the espeak-ng assets reproducibly on ubuntu: the linux64 .tar.xz from the 1.52.0 source; the win64 .zip repacked from the SHA-pinned upstream MSI via msiextract; our copy of the source tarball. The workflow uploads them as workflow ARTIFACTS.
 - The owner downloads the artifacts and creates a new Pre-release, deps-v2, attaching them; the Orchestrator verifies every SHA-256 against deps.lock.json (the T00.3 pattern).
 - fetch_deps uses the mirror first; until the release exists the lock entry is marked pending.
 - The T04.1 PR can't merge until deps-v2 exists, because CI's contract suite needs the binary.
After merge: T04.1 (Kokoro adapter) is AVAILABLE (T03.6, T03.7 and T03.9 merged). Announce only (E-0057).
Follow-up: owner merges PR #28.
