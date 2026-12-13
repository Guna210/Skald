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
