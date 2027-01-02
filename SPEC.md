# Skald — Product & Engineering Specification

**Product:** Skald — a modern, free, open-source desktop app that turns e-books into audiobooks with local text-to-speech (TTS) models. Named after the Norse poets who recited sagas aloud.
**Repository:** `Skald` (on the owner's personal GitHub account).
**Spec version:** 1.0 — 16 October 2026
**Status:** Approved by the owner on 12 November 2026. Decisions in Part A are final unless the owner changes them.

---

## How to use this document

- **Part A** — what we are building and every decision made so far.
- **Part B** — architecture, the model catalog, engine packs, the worker protocol and the data model.
- **Part C** — text and audio defaults, the verification plan (including GPU testing on Colab/Kaggle), the development environment, and the rules every agent must follow.
- **Part D** — the task breakdown. Each task is sized for one agent session with a standard (non-flagship) model and lists its dependencies, what to read, what to produce and how "done" is checked. Tasks are self-contained: an agent needs only this spec, `AGENTS.md` and the repository.

**How work flows:** there are three roles.
- The **Orchestrator** (a Claude session; see `CLAUDE.md`) plans, answers questions and writes the prompts for the other sessions.
- **Builders** can be any agent (Codex, Gemini, Claude and so on). Each implements one task on its own branch and opens a pull request (PR), following `AGENTS.md`.
- **Reviewers** (Claude sessions; see `CLAUDE.md`) check each PR and give a verdict.

The owner carries messages between sessions by copy-paste. The Orchestrator keeps its running log and current state on a separate orphan branch, `orchestrator`, that is never merged. The prompt templates in Appendix 2 also work without an Orchestrator.

`AGENTS.md` (project rules and the Builder workflow) and `CLAUDE.md` (Orchestrator and Reviewer roles) are written by the owner before T00.1. C5 summarizes the rules they must contain.

**Markers:** **[SPIKE]** — an investigation that produces a short findings document rather than product code. **[REVIEW]** — needs a sign-off by the Orchestrator or the owner before dependent tasks start. **[STRONG MODEL]** — run with the strongest model available, because it needs judgment across many files or careful reading of licenses and upstream code. **[GPU]** — acceptance needs a run of the GPU self-test notebook (C3.6) by the owner on the PR branch.

---

# Part A — Product and decisions

## A1. Problem

audiblez (MIT, ~8.7k GitHub stars) showed that people want "e-book in, audiobook out" with a modern local model. But it uses one model (Kokoro), needs Python, pip, espeak-ng and ffmpeg installed by hand, and on Windows its README walks users through creating a virtual environment. Other tools (ebook2audiobook, abogen, pdftts, epub2tts) add more engines, but none offers what Upscayl offers for image upscaling: a one-click installer, no Python, a polished desktop app and a simple model picker.

At the same time, open TTS models improved quickly in 2025–2026 and keep getting point releases. Users need help choosing a model their hardware can run, understanding its license, and installing its updates safely.

## A2. Goal

A desktop app where a reader can go from "I have an EPUB" to "I have a chaptered `.m4b` audiobook narrated in a voice I chose", with:

1. **One-click install** from GitHub Releases: no Python, conda, pip or command line.
2. **Works out of the box, offline.** Kokoro ships inside the installer, so a CPU-only laptop can render a book with no downloads.
3. **An Upscayl-style model picker.** A short, curated list of 3–5 models, each showing languages, voice features, license, download size and how well it will run on *this* computer.
4. **Safe model updates.** Point updates to installed models appear in the app and install with one click, pinned and checksummed. New model families arrive with app updates.
5. **Voice styles.** Preset voices, voices designed from a text description, cloned voices (with consent), per-voice style controls, and separate voices for narration and dialogue.
6. **Editable and resumable.** Fix text, add pronunciations, preview any paragraph, re-render only what changed, and resume a 10-hour render after a crash or reboot.
7. **Verified output.** Every model is checked automatically for intelligibility (speech → Whisper → text round trip) before it reaches users.

## A3. Users

- **Primary:** readers who want audiobooks of their DRM-free e-books (public-domain classics, self-published work, their own writing), students, and people who need audio for accessibility (dyslexia, low vision).
- **Secondary:** indie authors producing audio drafts; language learners.
- Most target users are on **Windows**, many with laptops that have no NVIDIA GPU.

## A4. MVP scope

**In scope**
- Projects stored as ordinary folders.
- Import: EPUB 2/3 (DRM-free), plain text, Markdown. Chapter detection, front/back-matter suggestions, include/skip per chapter, inline text editing.
- Model catalog of 3–5 models with hardware fit, license badges, install/remove and point updates.
- Voice library: presets, preset blending (where supported), voice design from a description, voice cloning from a local audio file, per-voice style controls, previews.
- Voice assignment: narrator voice, optional dialogue voice (quoted speech), per-chapter and per-paragraph overrides.
- Pronunciation lexicon (per project).
- Render queue with progress, ETA, pause/resume, crash-safe resume, per-chunk quality checks with automatic retry, a "needs review" list and single-chunk re-render.
- Export: `.m4b` with chapters, cover and metadata; MP3 per chapter.
- Settings, About (versions and licenses), clear error messages.
- Headless command-line interface (used for testing and for running on Colab).
- Windows installer and Linux AppImage/.deb on GitHub Releases.

**Out of scope for MVP (backlog, Part D Phase 10)**
- macOS builds.
- GPU acceleration on AMD and Intel GPUs (they use the CPU tier).
- PDF, DOCX, MOBI/AZW3 import.
- Automatic character attribution ("which character says this line").
- Word-level timestamps / read-along subtitles.
- In-app Whisper quality checking.
- Models that need vLLM, SGLang or Docker to run.
- Cloud rendering, accounts, telemetry.

## A5. Decision log

Every decision made in planning, with the reason. Agents must not reverse these without the owner's approval.

| # | Decision | Reason |
|---|---|---|
| D1 | Build a **desktop e-book-to-audiobook app** with an Upscayl-style model picker. Do not build a general TTS studio, voice-agent server or audio editor. | Clear audience and scope; audiblez proved demand; the gap is installation and model management, not synthesis. |
| D2 | **Wrap official inference packages; never reimplement models or G2P.** Adapters only call each model's own package (e.g. `chatterbox-tts`, `qwen-tts`, `voxcpm`, `misaki`). Where an official package violates D10 (as `kokoro-onnx` does; see G-K1), the thin wrapper may be mirrored with attribution (permissively licensed code only — MIT, BSD or Apache-2.0; GPL/AGPL code is never mirrored or imported); the model graph itself is never reimplemented. Where an official package violates D10 or lacks the needed released version, its permissive (MIT/BSD/Apache-2.0) upstream source may be mirrored verbatim at a pinned commit, with attribution, minimal listed patches and a verify script. Mirroring is not reimplementing; the model graph is never rewritten. | Reimplementations drift silently from upstream quality. Wrapping keeps updates cheap. |
| D3 | The catalog lists **at most 5 models, and at least 3 in any release**, including **non-commercial models with a clear "Personal use only" label** and a one-time license acknowledgement before download. | A curated choice beats an overwhelming list (Upscayl's lesson). The best-sounding open models are often non-commercial, and users should be able to choose them knowingly. |
| D4 | **Point updates ship through the catalog; new model families ship with app updates.** A catalog entry pins an exact upstream revision and file checksums, and names the minimum adapter version it needs. The app offers only revisions the catalog lists. | A point update can change file formats; every revision we offer has been tested. Catalog edits need no app release. |
| D5 | **Projects pin model revisions.** Updating a model never changes an in-progress book. Old revisions stay on disk until no project uses them (users can remove them). | A book rendered with two revisions can sound different between chapters. Keeping old revisions also gives free rollback. |
| D6 | Architecture: **Electron app + frozen Python core + per-family "engine packs."** The core (frozen with PyInstaller) handles books, text, rendering, ffmpeg and Kokoro. Every other model family runs in its own worker process inside its own Python environment, created on the user's machine by a **bundled `uv` + bundled python-build-standalone** from a **hash-locked lockfile**. | Model families pin conflicting PyTorch/transformers versions. Separate environments avoid conflicts; uv makes installs fast and reproducible; nothing is installed globally. Kokoro in the core gives an offline, CPU-friendly default. |
| D7 | **Every catalog model must run natively on Windows and Linux in a single Python process (PyTorch or ONNX), with no vLLM, SGLang, Docker or WSL.** Voxtral TTS (vLLM-Omni only) and Higgs Audio V3 (SGLang-Omni only) are excluded until that changes. | Windows is the primary platform; server stacks don't run there natively and are hard for non-developers to install. |
| D8 | **Launch lineup:** (1) **Kokoro-82M** via a minimal `onnxruntime` runner mirroring `kokoro-onnx` 0.6.1's inference call (MIT, attributed; using `kokoro-onnx` `model-files-v1.1` assets, without importing `kokoro-onnx`; plain `misaki==0.9.4` Apache-2.0 + `spacy==3.8.21` MIT + `en_core_web_sm 3.8.0` MIT + `num2words==0.5.14` LGPL-2.1; see G-K1, G-K2, G-K5), bundled, CPU; (2) **Chatterbox** (Multilingual V3 and Turbo on GPU, Nano on CPU); (3) **Qwen3-TTS** (0.6B/1.7B; CustomVoice, VoiceDesign, Base); (4) **VoxCPM2**; (5) **one non-commercial model**, chosen by spike T04.7 between **Fish Audio S2 Pro** and **Breeze TTS 2**. All but (5) are Apache-2.0 or MIT. | Covers every hardware tier, every voice-style level (presets, design, cloning, style control) and 23–30 languages, with commercially usable options first. |
| D9 | **Hardware tiers in MVP: CPU, and NVIDIA CUDA.** AMD/Intel GPUs fall back to CPU. GPUs without bfloat16 (e.g. T4, Pascal, Turing) are supported via float16 (Qwen3-TTS uses float32 on GPUs without bfloat16; see B6). Each catalog entry states minimum VRAM/RAM; figures not published upstream are **measured** by the GPU self-test before release. | CUDA is the only GPU path all chosen models support; many users have older cards. |
| D10 | **License: Apache-2.0.** No GPL/AGPL code is imported or linked into our processes. A GPL tool may be used only as a **separate executable** (subprocess), with its notice and source offer shipped; spike T03.9 decided `espeak-ng` 1.52.0 is used this way (see G-K3). **Non-commercial models and their inference code are never bundled or redistributed by us:** the user's machine downloads them from upstream after the user accepts the license. | Apache-2.0 is permissive and includes a patent grant. espeak-ng is GPL-3.0; Fish Audio's code and weights are both under a research license. |
| D11 | **EPUB parsing uses the standard library (`zipfile`) plus `lxml`**, not EbookLib. | EbookLib is AGPL (D10). EPUB is a zip of XML/XHTML files with a documented structure, so reading it is a small, well-defined job. |
| D12 | **ffmpeg: LGPL static builds** (BtbN FFmpeg-Builds), run as a subprocess, pinned by SHA-256 and **mirrored to a `deps-v1` release in our own repo**, because upstream keeps only the most recent daily builds. Same mirroring for any other pinned binary whose source URL may disappear. | LGPL is compatible when used as a separate executable; AAC encoding is built in; mirroring keeps old builds reproducible. |
| D13 | **Model-file safety:** every file is pinned by revision and SHA-256. Preferred formats: safetensors, ONNX, GGUF. Pickle checkpoints (`.pt`, `.pth`, `.bin`) are loaded only with `torch.load(..., weights_only=True)`; any exception needs Orchestrator approval and a note in the model card. **No `trust_remote_code`**: all inference code comes from the packages pinned in our lockfiles. | Pickle files can run code when loaded; the catalog is a supply-chain surface. |
| D14 | **The catalog lives in the repo** (`catalog/catalog.json`) and is fetched over HTTPS from the `master` branch. Every change goes through a PR, a Reviewer, catalog CI (V5) and, for GPU models, the GPU self-test (V6). The app caches the last valid catalog and works offline with it. | One reviewed source of truth; point updates without app releases. |
| D15 | **Voice ethics:** cloning only from a **local** audio file, after the user ticks "I have the right to use this voice", which is recorded in the voice profile. Model watermarks (e.g. Chatterbox's PerTh) are **never removed**. Exported files carry an "AI-narrated" note and the model credits in their metadata. | Consent and provenance; matches upstream model terms. |
| D16 | **Designed voices are frozen into a reference clip before a book is rendered.** The user designs a voice from a description, approves a sample, and the book is then rendered by cloning from that sample. | Voice design varies between runs (VoxCPM2's README says so; Qwen recommends design-then-clone for consistent characters). An audiobook needs the same voice for hours. |
| D17 | **Verification from day one** (C3): unit tests, golden text-pipeline tests, adapter contract tests, a speech → Whisper → text intelligibility check, catalog checks, the GPU self-test and a human listening review. | Bad audio (skipped sentences, babble, wrong language) can sound fine in a 5-second demo. Tests must catch it, not listeners at hour six. |
| D18 | **GPU testing happens on Google Colab or Kaggle** with a notebook in the repo opened by an **"Open in Colab" button**. The owner runs it manually before merging GPU adapter or catalog changes and before releases. A rented GPU is used only for models that don't fit a 16 GB T4. | The owner's laptop has no NVIDIA GPU, and GitHub's free runners have none. |
| D19 | Platforms: **Windows is primary** (designed and hand-tested there). **Linux is secondary** (builds and passes automated tests). **macOS is dropped from the MVP.** Code stays OS-neutral so macOS can be added later. | Most target users are on Windows; Linux is nearly free (CI and cloud agents run Linux); the owner has no Mac or Apple developer account. |
| D20 | Distribution via **GitHub Releases**: Windows `.exe` installer (NSIS, per-user, no admin), Linux `.AppImage` and `.deb`, built only by **GitHub Actions**. Windows builds ship **unsigned** at first (the README explains SmartScreen's "More info → Run anyway"); apply to **SignPath Foundation** for free code signing once builds are automated. | One-click install for users; the laptop only runs dev mode. SignPath is free for open-source projects built from a public repo by an automated pipeline. |
| D21 | Dev environment: **project-local** Python venv + pip for the core, local `node_modules` for the app; package caches redirected into the project's `.cache/`. Only Git, Python, Node.js and an editor are installed globally, all listed in **`CLEANUP.md`** with removal commands. Agents never install anything outside the project without approval. | The development laptop has limited storage; abandoning the project should take two minutes. Agents don't remember earlier sessions, so the record must be kept as we go. |
| D22 | Repo is **public from the start**; **no secrets** (API keys, tokens, passwords) are ever committed, including on the `orchestrator` branch. MVP uses no gated models, so no Hugging Face token is needed. If one is ever needed, the user's token is stored only on their machine with Electron `safeStorage`. | Unlimited free GitHub Actions on standard runners for public repos; required for SignPath. |
| D23 | **App stack:** electron-vite + React + TypeScript, Tailwind CSS + Radix UI components, Zustand for state, TanStack Table + Virtual for large tables, electron-builder for installers, PyInstaller for the core. | Mainstream, well-documented, MIT-licensed tools that AI agents know well; nothing needs a global install or a large toolchain. Electron avoids the Rust toolchain and MSVC Build Tools that Tauri needs on Windows. |
| D24 | **Ponytail skills** from DietrichGebert/ponytail (MIT), pinned to commit `84740e3d344b69b4a133201fa519eb37a62a2b2a`: `ponytail` copied to `.agents/skills/ponytail/` (**required for Builders**), `ponytail-review` copied to `.claude/skills/ponytail-review/` (**optional for Claude Reviewers**). Skill files only; no plugin, hooks or global files. This spec always takes precedence over the skill. | Keeps agent-written code small and free of speculative abstractions. Codex discovers repository skills in `.agents/skills/`; other agents are told by `AGENTS.md` to read the file directly. |
| D25 | **Any agent can be a Builder**, Claude included; agents other than Claude are always Builders. Every Builder follows `AGENTS.md`. **The Orchestrator and Reviewers are Claude sessions**, following `CLAUDE.md`. | Uses all of the owner's agents for the bulk of the coding with one rulebook; reviews by a different model family catch mistakes the Builder's model tends to miss. |
| D26 | **Name: Skald.** A standalone project, not part of any suite. Repository `Skald`; app ID `io.github.<owner>.skald` until the project has its own domain. A quick web search (16 Oct 2026) found no TTS or audiobook app with this name; an unrelated AI-infrastructure project `skaldlabs/skald` exists on GitHub. Domain availability not yet checked. | Short, distinctive, about reading stories aloud. |

## A6. Non-functional requirements

- **Offline-first.** Everything works offline except installing models and packs, checking for updates and fetching the catalog. No telemetry, no accounts.
- **Responsiveness.** The UI never freezes; all engine work runs as background jobs with progress.
- **Resumable.** A render survives app restarts, crashes and reboots; finished chunks are never redone unless their inputs change.
- **Reproducibility.** Every render records text hashes, voice profiles, model revisions, adapter and pack versions, parameters and seeds.
- **Robust paths.** Must work with Windows paths containing spaces, non-ASCII characters and long names. External tools (ffmpeg, workers) are given files in a fresh temporary directory with short ASCII-only names where possible, and results are copied back.
- **Sleep.** While rendering, the app asks the OS not to sleep (Electron `powerSaveBlocker`) and tells the user.
- **Disk space.** Install and render steps check free space first and say what they need.
- **Install size.** Installer download under **600 MB** (includes Kokoro and ffmpeg). Engine packs and models download separately and show their sizes first.
- **Hardware floor.** Kokoro renders on a 4-core laptop with 8 GB RAM.
- **Accessibility.** Keyboard navigable, visible focus, sufficient contrast in both themes, no information conveyed by colour alone; audio controls usable without a mouse.

---

# Part B — Architecture

## B1. Overview

```
┌──────────────────────────── Electron app ────────────────────────────┐
│  Renderer (React + TS): Home, Book, Voices, Models, Render, Export,  │
│  Settings · audio player · typed RPC client (generated types)        │
│            ▲ window.skald.* (preload bridge, contextIsolation)       │
│  Main process: windows, dialogs, recent projects, powerSaveBlocker,  │
│  core process manager (JSON-RPC over stdio)                          │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ JSON-RPC 2.0, newline-delimited, stdio
┌───────────────────────────────▼──────────────────────────────────────┐
│  Core (skald_core; frozen with PyInstaller)                          │
│   rpc/ jobs/ project/ book/ text/ catalog/ hardware/ packs/ models/  │
│   workers/ voices/ render/ audio/ export/ verify/ schemas/ cli.py    │
│        │ subprocess (ffmpeg LGPL)    │ subprocess (uv)               │
│        ▼                             ▼                               │
│   ffmpeg, ffprobe            creates engine packs in user data       │
│        │                                                             │
│        │ spawns one worker per model family (JSON-RPC over stdio)    │
│        ▼                                                             │
│  ┌──────────────────────┐ ┌───────────────────────────────────────┐  │
│  │ Kokoro worker        │ │ Pack workers (one venv per family)    │  │
│  │ = core exe in        │ │ <pack>/python -m skald_worker         │  │
│  │   --worker mode      │ │   --adapter chatterbox|qwen3|voxcpm2… │  │
│  │ ORT + misaki/espeak  │ │ PyTorch CPU or CUDA + model package   │  │
│  └──────────────────────┘ └───────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────┘
        ▲ HTTPS (only when installing or updating)
        │ catalog.json (GitHub raw) · model files (Hugging Face, pinned
        │ revisions) · wheels, hash-locked (PyPI: pypi.org +
        │ files.pythonhosted.org; PyTorch: download.pytorch.org +
        │ download-r2.pytorch.org)
```

## B2. Technology stack

| Layer | Choice | Notes |
|---|---|---|
| Desktop shell | Electron (latest stable at start) | `contextIsolation: true`, `sandbox: true`, `nodeIntegration: false`, strict Content-Security-Policy. |
| Build | electron-vite + Vite | |
| UI | React 18+, TypeScript strict, Tailwind + Radix (shadcn-style components copied into the repo), Zustand, TanStack Table/Virtual | |
| Core language | Python 3.12 | |
| Core deps | lxml, pydantic v2, numpy, soundfile, psutil, requests, pysbd (sentence splitting), onnxruntime==1.32.0 (MIT), plain misaki==0.9.4 (never misaki[en]; Apache-2.0), spacy==3.8.21 (MIT), en_core_web_sm 3.8.0 (MIT); never kokoro-onnx, phonemizer, phonemizer-fork or espeakng-loader (G-K1, G-K2); num2words==0.5.14 (LGPL-2.1, via misaki) allowed (G-K5) | Exact pins at T01.1 and T04.1; licenses checked there (no GPL/AGPL). |
| Worker deps | per pack: the model's own package, its pinned PyTorch, pydantic, numpy, soundfile | Lockfiles in `packs/` (B5). |
| Environment tooling (shipped) | `uv` binary + python-build-standalone CPython 3.12 | Bundled in the installer; used only to build packs. |
| Audio tool (shipped) | ffmpeg + ffprobe, LGPL static build, pinned and mirrored (D12) | Concatenation, resampling, loudness, AAC/MP3 encoding, M4B muxing. |
| Packaging | PyInstaller one-folder (core); electron-builder (app) | |
| App ↔ core, core ↔ worker | JSON-RPC 2.0 over stdio, one JSON object per line | No network ports, no firewall prompts. |
| Tests | pytest, Vitest, Playwright for Electron; faster-whisper (dev only) for intelligibility tests | Whisper is never shipped. |
| Lint/format | ruff + mypy (Python); ESLint + Prettier + `tsc --noEmit` (app) | |
| CI/CD | GitHub Actions on `windows-latest` and `ubuntu-latest` | |

## B3. Repository layout

```
Skald/
├─ AGENTS.md                       # project rules + Builder workflow (every Builder)
├─ CLAUDE.md                       # Orchestrator and Reviewer roles
├─ SPEC.md                         # this document
├─ CLEANUP.md                      # every global install + removal command
├─ README.md  CONTRIBUTING.md  LICENSE  CITATION.cff
├─ THIRD_PARTY_NOTICES.md  MODEL_LICENSES.md   # generated (T09.4)
├─ .gitignore  .editorconfig
├─ .agents/skills/ponytail/        # D24
├─ .claude/skills/ponytail-review/ # D24
├─ catalog/
│  ├─ catalog.json                 # the live model catalog (B4)
│  ├─ catalog.schema.json          # exported from Pydantic (do not hand-edit)
│  └─ CHANGELOG.md                 # human-readable history of catalog changes
├─ packs/<family>/
│  ├─ requirements.in              # direct dependencies of the pack
│  └─ locks/<os>-<accel>.txt       # uv-compiled with hashes (do not hand-edit)
├─ docs/
│  ├─ defaults.md                  # every text/audio default + rationale (C1)
│  ├─ models/<model_id>.md         # our model cards: license, features, measured speed/VRAM
│  ├─ spikes/                      # findings from [SPIKE] tasks
│  └─ verification/                # test reports, review checklists
├─ scripts/
│  ├─ setup.ps1 setup.sh           # create venv, install deps, set cache dirs
│  ├─ dev-env.ps1 dev-env.sh       # export cache env vars for a shell session
│  ├─ deps.lock.json               # pinned binaries: ffmpeg, uv, python-build-standalone
│  ├─ fetch_deps.py                # download + verify pinned binaries into vendor/
│  └─ make_locks.py                # regenerate pack lockfiles with uv
├─ core/
│  ├─ pyproject.toml  requirements.lock
│  ├─ skald_core/  (rpc jobs project book text catalog hardware packs models
│  │                workers voices render audio export verify schemas storage.py cli.py)
│  └─ tests/ (data/ golden/)
├─ worker/
│  ├─ pyproject.toml               # builds the skald_worker wheel installed into every pack
│  ├─ skald_worker/ (protocol.py, adapters/{fake,kokoro,chatterbox,qwen3,voxcpm2,<nc>}.py, assets/)
│  └─ tests/contract/              # the adapter contract suite (V3)
├─ selftest/
│  ├─ selftest.ipynb               # GPU self-test notebook (C3.6)
│  ├─ bench_qwen3.py               # opt-in Qwen3 throughput bench (T04.9), off by default
│  ├─ passages/<lang>/             # public-domain test passages
│  └─ thresholds.json              # intelligibility thresholds (C3.5)
├─ app/
│  ├─ package.json  electron.vite.config.ts  electron-builder.yml
│  └─ src/ main/ preload/ renderer/ shared/   # shared/ holds generated RPC types (do not hand-edit)
├─ vendor/                         # gitignored: ffmpeg, uv, python for dev
├─ .cache/                         # gitignored: pip/uv/npm/electron caches, dev packs and models
└─ .github/workflows/  ci.yml  slow.yml  catalog.yml  cpu-models.yml  release.yml
```

## B4. The model catalog

### B4.1 Rules

- **At most 5 models** with `status: "active"` at any time, and **at least 3** in any released catalog. The validator enforces both (the minimum only with `--release`, so the catalog can grow during development). Retired models may remain with `status: "retired"`: not offered for new downloads, still usable where installed.
- One catalog entry = one **model family** as users see it (e.g. "Qwen3-TTS"), containing one or more **checkpoints** (e.g. 0.6B CustomVoice, 1.7B VoiceDesign) and a list of **revisions** for each.
- Each revision pins: upstream repo, commit SHA (or release tag for GitHub release assets), every file with size and SHA-256, file format, and the **minimum adapter version** that supports it.
- A checkpoint may list its own `capabilities` when it supports only some of the family's (e.g. Qwen3-TTS Base only clones); without the list it has all of them. Voices are listed and created against the checkpoint's list.
- The app ignores entries whose adapter it doesn't have, or whose minimum adapter or app version is newer than its own, and shows "Requires an app update" for them.
- `license.commercial` is `true` only for licenses on an allowlist (Apache-2.0, MIT, BSD, NVIDIA Open Model License). Everything else is `false` and shows **Personal use only**.
- A point update = a new revision added to an existing checkpoint, plus a `catalog/CHANGELOG.md` line. It becomes the default for **new** projects only (D5).

### B4.2 Example (abbreviated; real values are filled in by the adapter tasks)

```json
{
  "schema_version": 1,
  "min_app_version": "0.1.0",
  "updated_at": "2026-10-16",
  "models": [
    {
      "id": "kokoro",
      "name": "Kokoro",
      "status": "active",
      "family_adapter": "kokoro",
      "pack": null,
      "summary": "Small, fast and natural. Runs on any computer.",
      "license": { "name": "Apache-2.0", "url": "https://huggingface.co/hexgrad/Kokoro-82M", "commercial": true },
      "languages": ["en-us", "en-gb", "es", "fr", "hi", "it", "ja", "pt-br", "zh"],
      "capabilities": ["presets", "blend", "speed"],
      "hardware": { "cpu": { "min_ram_gb": 4, "rtf_reference": null }, "cuda": null },
      "notes": { "watermark": null },
      "checkpoints": [
        {
          "id": "kokoro-v1.0",
          "max_chars": 400,
          "default_revision": "r1",
          "revisions": [
            {
              "id": "r1",
              "bundled": true,
              "min_adapter_version": "1.0.0",
              "source": { "host": "github-release", "repo": "thewh1teagle/kokoro-onnx", "ref": "model-files-v1.1" },
              "files": [
                { "path": "kokoro-v1.0.onnx", "format": "onnx", "size": 0, "sha256": "…" },
                { "path": "voices-v1.0.bin", "format": "npz", "size": 0, "sha256": "…" }
              ],
              "changelog": "Initial release."
            }
          ]
        }
      ]
    }
  ]
}
```

Pydantic models in `skald_core/catalog/schema.py` are the source of truth; `catalog.schema.json` is exported from them.

### B4.3 Fit rating

The core combines the probed hardware (B7) with each checkpoint's `hardware` block and shows one of: **Great** (comfortably above minimums, measured RTF ≤ 0.5), **Good** (meets minimums), **Slow** (runs on CPU but RTF > 1, i.e. slower than real time), **Not supported** (with the reason, e.g. "needs an NVIDIA GPU with 8 GB"). The estimate "about N hours for this book" uses the measured RTF for the user's tier and the book's character count, labelled as an estimate.

## B5. Engine packs

- A **pack** is a Python environment for one model family and one accelerator: `<family>-<os>-<accel>`, where `accel` is `cpu` or `cu12` (the exact CUDA minor version is chosen per lockfile).
- **Inputs (in the repo):** `packs/<family>/requirements.in` and lockfiles generated by `scripts/make_locks.py`, one per OS and accelerator: `uv pip compile --generate-hashes --only-binary :all: --python-version 3.12 --python-platform <platform> --torch-backend <cpu|cu126> --exclude-newer <timestamp> --emit-index-annotation`. Packages that come from the PyTorch index are pinned exactly in `requirements.in`, and each lock's header records its backend. `make_locks.py` fails if a package outside an allowlist (`torch`, `torchaudio`, `triton`; later `torchvision` if a pack needs it) is annotated as coming from a PyTorch index, or if `torch` comes from PyPI. `make_locks.py --check` fails CI on any drift. Lockfiles are never hand-edited.
- **`<storage>`** is the model storage folder (B9). **`<lockhash8>`** is the first 8 hex characters of the SHA-256 of the lock file's bytes with CRLF converted to LF (the same in `make_locks.py` and in the core).
- **Environment of every `uv` call:** `UV_NO_CONFIG=1`, `UV_CACHE_DIR=<storage>/uv-cache`, `UV_LINK_MODE=hardlink`, `UV_PYTHON_DOWNLOADS=never`, `UV_SYSTEM_CERTS=1`, `UV_NO_PROGRESS=1`. Every other `UV_*` variable is removed; `HTTPS_PROXY`, `HTTP_PROXY`, `NO_PROXY` and `SSL_CERT_FILE` are kept. TLS verification is never disabled.
- **Base Python:** the bundled CPython 3.12 is copied once to `<storage>/python/<pbs-version>/`, and packs are created from that copy. A pack whose base Python is missing is repaired with `uv venv --allow-existing --relocatable --python <copy> <pack>`. A pack declaring another Python version is not implemented until a pack needs one (`docs/spikes/engine-packs.md` section 4.4).
- **Installation on the user's machine, done by the core:**
  1. Create `<storage>/packs/<family>-<os>-<accel>-<lockhash8>/` with the bundled `uv`: `uv venv --python <base Python copy> --no-project --relocatable`.
  2. `uv pip sync --require-hashes --no-build --torch-backend <backend> <lockfile>`. Hard links into the cache store identical wheels (e.g. the same PyTorch) once across packs, which is why the cache and the packs share `<storage>`.
  3. Install the bundled `skald_worker` wheel with `--offline --no-index --no-deps`, after **every** sync (sync removes it). The worker's own dependencies belong in each pack's lock.
  4. Run `python -m skald_worker --adapter <family> --check`; it must report the adapter version and detected device. This is the real gate: `uv` also installs without error into paths that are too long to run from.
  5. Write `pack.json` (lockfile hash, worker version, uv version, Python version, created time). A pack is valid only if `pack.json` exists; half-built packs are deleted and rebuilt.
- **Windows paths:** pack folder names are at most 40 characters. Installing refuses a pack folder path longer than 150 characters, with a message to choose a shorter storage folder; Settings warns about such a folder.
- **Repair** rebuilds a pack from its lockfile. **Remove** deletes the pack folder and any `python/<version>` copy that no pack uses, and runs `uv cache clean` only when no pack remains. While packs remain, Settings offers "Free up space", which warns that reinstalls will use full disk space again. (T03.5 tries `uv cache clean <package…>` for packages that no remaining lock references, and uses it if it works.)
- Network hosts used: PyPI (`pypi.org`, `files.pythonhosted.org`) and PyTorch (`download.pytorch.org`, `download-r2.pytorch.org`). Errors map to clear kinds (`offline`, `pack_install_failed` with the last 30 log lines).
- **Pack wheels are never mirrored or redistributed by us:** not in `deps-v*` releases, installers, test fixtures or notebook artefacts. The user's machine downloads them. GPU packs include NVIDIA's CUDA libraries, downloaded under NVIDIA's licence; the install screen says so (T07.2).
- Kokoro has no pack: it runs inside the frozen core (`--worker kokoro`).

## B6. Worker protocol

Workers speak JSON-RPC 2.0 over stdio with the same rules as the core (B8: nothing but JSON on stdout). By default the core runs **one model worker at a time** (VRAM), keeps it loaded between chunks, and restarts it once after a crash.

| Method | Purpose |
|---|---|
| `worker.hello` | → `{ adapter, adapter_version, worker_version, python, torch?, device_options: ["cpu","cuda:0",…], capabilities, max_chars, max_batch, languages, deterministic_cpu, params_schema, clone_reference?: { sample_rate, min_seconds, max_seconds } }` |
| `worker.load` | `{ checkpoint_id, files_dir, device, dtype?, threads? }` → loads the model; reports peak memory after load, the checkpoint's own `capabilities` (the family's unless the checkpoint supports fewer) and the `max_batch` to use. dtype `auto` = bfloat16 where supported, else float16 on CUDA, float32 on CPU; an adapter whose model is unsafe in float16 uses float32 instead (Qwen3-TTS). |
| `worker.voices` | → preset voices for the loaded checkpoint (id, display name, language, gender if given upstream) |
| `worker.synthesize` | `{ text, language, voice: VoiceSpec, params, seed, out_path }` → writes a mono WAV at the model's native rate; returns `{ sample_rate, duration_s, rtf, peak_vram_mb? }` |
| `worker.synthesize_batch` | `{ items: [<worker.synthesize params>, …] }`, 1 to `max_batch` items → `{ results: [<worker.synthesize result>, …] }` in the order of the items. Every item reports the `rtf` of the whole batch. |
| `worker.design_sample` | `{ description, sample_text, language, seed, out_path }` (design-capable adapters only) |
| `worker.unload` / `worker.shutdown` | Free memory / exit. |

`VoiceSpec` is one of `{ kind: "preset", id }`, `{ kind: "blend", parts: [{id, weight}] }`, `{ kind: "clone", reference_wav, reference_text? }`, plus an optional `style` object validated against the adapter's declared parameter schema (e.g. Chatterbox `exaggeration`, `cfg_weight`; Qwen `instruct`).

Every adapter declares: capabilities (for the whole family; `worker.load` returns the loaded checkpoint's), parameter schema with defaults and ranges, `max_chars`, supported languages, and whether output is deterministic for a fixed seed on CPU. Clone-capable adapters also declare `clone_reference: { sample_rate, min_seconds, max_seconds }` (optional for adapters without `"clone"`; default bounds are 5 and 30 s).

**Batches.** `max_batch` is the largest number of items `worker.synthesize_batch` accepts; absent means 1. `worker.hello` gives the adapter's maximum. `worker.load` gives the value to use: 1 unless the checkpoint has passed V4 with batches, and otherwise what fits in the memory that is free on the device after loading, assuming every item has `max_chars` characters. Every adapter supports the method, because the base class renders the items one after another. One failing item fails the whole call; the caller then renders the items one at a time. WAVs are written one by one, each atomically, so a failed call can leave some finished files behind.

Workers never download anything: the core starts them with `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`, so every file a model reads must be in the catalog.

There is no `worker.cancel` method: the core cancels an active synthesis by terminating the worker process and restarting it lazily (T03.8). `worker.synthesize`, `worker.synthesize_batch` and `worker.design_sample` write to a temporary file in `out_path`'s directory and `os.replace` it into place so a kill never leaves a partial WAV at `out_path`.

## B7. Hardware probe

`system.hardware` returns: OS, CPU model, physical/logical cores, total and free RAM, free disk on the data drive, and NVIDIA GPUs from `nvidia-smi --query-gpu=name,memory.total,driver_version,compute_cap --format=csv,noheader` (absent → empty list). `compute_cap ≥ 8.0` → bfloat16 capable. Packs declare a minimum driver version for their CUDA build; the fit rating uses it. Non-NVIDIA GPUs are not probed in MVP; the app says "GPU acceleration currently needs an NVIDIA graphics card."

## B8. Core RPC protocol and methods

- **Transport:** the core reads requests from **stdin** and writes responses and notifications to **stdout**, one UTF-8 JSON object per line. **Nothing else may be printed to stdout**; logs go to a file and to stderr.
- **Messages** follow JSON-RPC 2.0: requests have `id`, `method`, `params`; responses have `id` and `result` or `error`; notifications have `method` and `params` and no `id`.
- **Long operations** return immediately with `{ "job_id": "..." }` and report through notifications:
  - `job.progress` → `{ job_id, fraction (0–1 or null), message, stage }`
  - `job.log` → `{ job_id, level, message }`
  - `job.finished` → `{ job_id, status: "succeeded"|"failed"|"cancelled", result?, error? }`
- **Error object:** `{ code, message, data: { kind, details, hint } }`. `kind` is a stable machine-readable string the UI maps to friendly messages: `offline`, `epub_drm`, `epub_invalid`, `unsupported_format`, `pack_install_failed`, `model_download_failed`, `checksum_mismatch`, `worker_crashed`, `out_of_memory`, `not_enough_disk`, `license_not_accepted`, `model_in_use`, `adapter_unavailable`, `ffmpeg_failed`, `folder_not_empty`, `project_invalid`, `catalog_invalid`, `internal`, `http_not_found`, `http_error`, `timeout`.
- **Schemas:** all request/response shapes are Pydantic models in `skald_core/schemas/`. A script exports them as JSON Schema; the app generates TypeScript types from that (T06.3). The schemas are the single source of truth.

| Method | Kind | Purpose |
|---|---|---|
| `system.info` / `system.hardware` / `system.shutdown` | sync | Versions; B7; graceful exit. |
| `catalog.get` / `catalog.refresh` | sync / job | Current catalog with compatibility and fit annotations; fetch the latest. |
| `models.list_installed` | sync | Installed checkpoints/revisions, sizes, which projects use them. |
| `models.install` / `models.update` / `models.remove` | job | Pack (if needed) + files; a new revision; delete (refused while a project pins it unless forced). |
| `license.accept` | sync | Record acceptance for a non-commercial model (stored in user settings with date and license URL). |
| `project.create` / `project.open` / `project.save` | sync | Project folder I/O. |
| `book.import` | job | EPUB/TXT/MD → book model. |
| `book.get` / `book.update` | sync | Chapters, paragraphs, include/skip, text edits, language. |
| `lexicon.get` / `lexicon.set` | sync | Pronunciation rules. |
| `voices.list` / `voices.create` / `voices.delete` | sync | Voice library. |
| `voices.preview` | job | Render a sample sentence with a voice. |
| `voices.design` | job | Design candidates from a description (D16). |
| `assign.get` / `assign.set` | sync | Narrator/dialogue/override assignments. |
| `render.plan` | sync | Chunk counts, cached vs to do, time estimate. |
| `render.start` / `render.pause` / `render.resume` / `render.status` | job / sync | Render queue. |
| `render.chunks` / `render.rerender` | sync / job | Chunk list with status; re-render one chunk (optionally with a new seed). |
| `export.m4b` / `export.mp3` | job | Final files. |
| `job.cancel` / `job.pause` / `job.resume` / `job.status` | sync | Job control and polling. |

## B9. Project folder and user data

```
MyBook/                                  # project folder chosen by the user
├─ skald-project.json                    # manifest: schema_version, name, ids, base seed, timestamps
├─ source/original.epub                  # copied input
├─ book.json                             # chapters → paragraphs → sentences, with stable ids
├─ lexicon.json                          # pronunciation rules
├─ assignments.json                      # narrator, dialogue, overrides
├─ voices.lock.json                      # voice profiles used, frozen copies (D5, D16)
├─ models.lock.json                      # model/checkpoint/revision/adapter pinned by this project
├─ cache/chunks/<sha256>.flac            # content-addressed rendered chunks
└─ renders/<render_id>/
   ├─ render.json                        # reproducibility record (C1.5)
   ├─ chapters/<nn>.flac   qc.json
   └─ exports/…
```

```
<userData>/                              # Electron userData folder (per user, no admin)
├─ settings.json  recent.json  licenses.json
├─ catalog.cache.json
├─ voices/<voice_id>/voice.json  reference.wav
└─ logs/

<storage>/                               # model storage folder (per user, no admin, local data — not roaming)
├─ models/<model_id>/<checkpoint_id>/<revision_id>/…   # verified files + .complete marker
├─ packs/<pack_dir>/   uv-cache/
└─ python/<pbs-version>/                 # copy of the bundled CPython that packs are created from (B5)
```

`<storage>` defaults to the platform's local data folder, not `userData`: Windows `%LOCALAPPDATA%\Skald` (`userData` is under Roaming, and multi-GB data must not roam), Linux `$XDG_DATA_HOME/Skald` (default `~/.local/share/Skald`). Settings may move it to another drive (one setting: "Model storage folder"); `models/`, `packs/`, `uv-cache/` and `python/` always move together.

**Chunk cache key** = SHA-256 of: normalized text after the lexicon (C1.2), language, model id, checkpoint id, revision id, adapter version, voice spec (including the reference clip's hash), style params, seed. Changing any input re-renders only the affected chunks. The key does not include the batch a chunk was rendered in (B6): for an adapter that batches, the cached audio is one valid rendering for the key, and rendering the chunk alone with the same seed can give a different one.

**Rules:** all writes are atomic (write to a temp file in the same folder, then `os.replace`); IDs are short random strings with prefixes (`v_` voice, `rn_` render, `ch_` chapter, `p_` paragraph) plus 8 lowercase alphanumerics, except paragraph/chunk ids that must be stable (B9 cache key, T02.3); all stored paths are relative to the project root; the manifest has a `schema_version` integer and a migration hook.

## B10. UI structure

- **Home:** New audiobook (pick an EPUB/TXT/MD file and a project folder), Open, Recent, "Try a sample" (a bundled short public-domain story).
- **Workspace steps (left):** Book → Voices → Render → Export, plus **Models**, always reachable from the top bar (like Upscayl's model selector). Steps are a guide, not a cage; each shows its status (not started / ready / needs attention / done).
- **Book:** chapter list with include/skip toggles and suggested skips (cover, copyright, index), paragraph view with inline edit, language selector, play-from-here preview.
- **Voices:** library of voice cards with play buttons; tabs "Presets", "Design", "Clone"; style sliders; assignment panel (narrator, dialogue, overrides).
- **Models:** cards in a grid: name, one-line summary, **license badge** (Commercial OK / Personal use only), languages, capability chips (Presets · Design · Clone · Style), download size, **fit rating for this PC**, Install / Update / Remove, and an update badge with the changelog line.
- **Render:** overall progress, ETA, current chapter/paragraph, pause/resume, chunk table (virtualized) with status and a "needs review" filter, play and re-render per chunk.
- **Export:** M4B (cover, title, author, narrator credit), MP3 per chapter, destination.
- **Jobs drawer** (bottom, collapsible) for installs, imports and renders. Light and dark themes, following the OS by default.

---

# Part C — Defaults, verification, environment, agent rules

## C1. Text and audio defaults

Every default here is also written into `docs/defaults.md` with its rationale (T00.1 creates the file; tasks that implement a default update it). Changing a default needs Orchestrator approval.

### C1.1 Import (EPUB)

1. Refuse DRM-protected books: `META-INF/encryption.xml` listing anything other than font obfuscation → `epub_drm` with a plain explanation. Never attempt to remove DRM.
2. Reading order = OPF spine (`linear="no"` items excluded by default; the user can include them). Chapter titles from the EPUB 3 navigation document, else the NCX, else the first heading, else "Chapter N".
3. Each spine item is a chapter by default; a navigation entry pointing inside a file splits it at that anchor.
4. **Suggested skips** (unticked by default, the user can re-tick): items marked by `epub:type` or landmarks as cover, toc, copyright-page or index, and items with fewer than 200 characters of text.
5. Text extraction from XHTML: block elements → paragraphs; headings kept as their own paragraph; `<br>` → line break inside a paragraph; images skipped (alt text not read by default); tables read row by row; **footnotes/endnotes** (`epub:type="noteref"`/`"footnote"`/`"endnote"`, `role="doc-noteref"`) → note references removed, note bodies skipped by default.
6. Metadata: title, author(s), language (`dc:language`), cover image (EPUB 3 `cover-image` property or EPUB 2 `meta name="cover"`).
7. XML parsing with lxml **without** network access, DTD loading or entity resolution (`resolve_entities=False`, `no_network=True`, `load_dtd=False`).

### C1.2 Text preparation

1. Unicode **NFC**; remove soft hyphens and zero-width characters; collapse whitespace; keep quotation marks and dashes as written.
2. **Lexicon** (per project): whole-word, case-insensitive by default, replacement text (a respelling). Applied before chunking, longest match first. Each rule shows how many times it matched. The display text is never changed.
3. **Number and abbreviation normalization** is left to each model (most handle it). An adapter may declare that its model needs pre-normalization; then the adapter (not the core) does it with the model's own recommended tool.
4. **Sentence splitting:** pysbd for the book's language; for languages pysbd doesn't support, split at sentence-ending punctuation.
5. **Chunking:** whole sentences packed up to the checkpoint's `max_chars`; a sentence longer than `max_chars` is split at `;`, `:`, `,` or spaces, in that order. Chunks never cross paragraph boundaries.
6. **Dialogue detection** (for the dialogue voice): text inside the book language's quotation marks (`“…”`, `"…"`, `«…»`, `„…“`, `「…」`) when the quote spans at least 2 words. If quotes are unbalanced in a paragraph, the whole paragraph uses the narrator voice and is flagged.

### C1.3 Synthesis

- **Seed:** each project gets a random base seed at creation (recorded); chunk seed = hash(base seed, chunk id). Tests always fix the base seed. A batch of Qwen3-TTS chunks has one random stream, started from its first chunk's seed, so a chunk's audio also depends on its batch (B9).
- **Batches:** chunks with the same checkpoint, voice spec, style and language are rendered together, up to the `max_batch` that `worker.load` returns (B6, T05.4). `render.rerender` and quality-check retries always run alone.
- **Device:** the best available tier for the checkpoint (CUDA if supported and it fits, else CPU). The user can force CPU.
- **dtype:** `auto` (B6).
- **CPU threads:** all physical cores (Settings can lower it).
- **Speed:** 1.0 (range 0.5–2.0, only for adapters that support it).

### C1.4 Per-chunk quality checks (in the app)

| Check | Default | On failure |
|---|---|---|
| Duration vs expected (expected = characters ÷ the voice's measured characters per second, calibrated from its preview) | ratio within **0.5–2.0** | Retry once with a new seed; still failing → "needs review". |
| Internal silence | no silence **longer than 2.0 s** (below −50 dBFS) | Same. |
| Clipping | **under 0.1 %** of samples at full scale | Same. |
| Empty or NaN audio | none | Same. |

### C1.5 Assembly and export

- **Pauses:** 250 ms between chunks within a paragraph, 600 ms between paragraphs, 1,500 ms after a chapter title, 2,000 ms at the end of a chapter.
- **Resampling:** all chunks to **44.1 kHz mono** (ffmpeg's `soxr` resampler if the LGPL build includes it, else ffmpeg's default; T05.6 checks).
- **Loudness:** two-pass EBU R128 `loudnorm` per chapter to **−18 LUFS integrated, −3 dBTP true peak** (inside the common audiobook guideline of −23 to −18 dB RMS with peaks at −3 dB).
- **M4B:** AAC-LC **64 kbit/s mono**, chapter markers from included chapters, cover art, title/author/album tags, narrator tag = voice name(s), comment = "AI-narrated with <model> (<license>)", plus "Personal use only" when any non-commercial model was used.
- **MP3 per chapter:** 96 kbit/s mono, ID3 tags as above.
- **`render.json`** records: render id, timestamps, app/core/adapter/worker/pack versions, uv and Python versions, OS, hardware summary, book hash and per-chapter text hashes, lexicon hash, voices (frozen), model ids/checkpoints/revisions with file hashes, all parameters, base seed, QC summary, ffmpeg version and exact command lines.

## C2. External services

| Service | Use | Notes |
|---|---|---|
| GitHub raw (`raw.githubusercontent.com`) | `catalog/catalog.json` from `master` | Validated against the schema before use; on failure keep the cached catalog. |
| Hugging Face (`huggingface.co` and its CDN hosts) | Model files at a pinned commit: `/{repo}/resolve/{sha}/{path}` | Resumable downloads; SHA-256 verified; no token in MVP. |
| GitHub Releases | Kokoro ONNX files (kokoro-onnx releases), our `deps-v1` mirror | |
| PyPI (`pypi.org`, `files.pythonhosted.org`), PyTorch (`download.pytorch.org`, `download-r2.pytorch.org`) | Pack installs (hash-locked) | Never mirrored by us (B5). |

All network calls go through one small HTTP helper with timeouts, retries (max 2, with backoff), resume (HTTP Range) and the User-Agent `Skald/<version>`. Tests mock the network; a pytest marker `network` runs live checks.

## C3. Verification plan

### C3.1 Layers

| Layer | What it proves | When it runs |
|---|---|---|
| **V1 Unit tests** | Functions do what they say (parsers, chunker, lexicon, cache keys, catalog logic, fit rating). | Every commit (CI). |
| **V2 Golden text pipeline** | EPUB/TXT/MD import produces exactly the expected chapters, titles, paragraphs, skips and chunks. Expected values come from the **fixture definitions** that generated the test EPUBs (independent of the parser), plus recorded values for 2 public-domain books. | Every commit. |
| **V3 Adapter contract** | Every adapter obeys the worker protocol: hello, load, voices, synthesize (valid WAV, right rate, duration > 0), parameter validation, errors, cancel, unload. | Fake adapter and Kokoro: every commit. CPU PyTorch adapters (e.g. Chatterbox Nano): weekly and on demand (`cpu-models.yml`). GPU adapters: V6. |
| **V4 Intelligibility** | Synthesized fixed passages, transcribed back with faster-whisper, stay under word-error-rate thresholds per checkpoint and language; duration and QC checks pass. | Kokoro short passage every commit; all CPU checkpoints weekly; GPU checkpoints in V6. |
| **V5 Catalog integrity** | Schema valid; at most 5 active models (at least 3 for a release); every referenced adapter exists with a high enough version; licenses present and `commercial` matches the allowlist; every file URL reachable (network); sizes and SHA-256 match for changed entries (network); every active model has a model card in `docs/models/`. | Every PR touching `catalog/` (`catalog.yml`), and weekly. |
| **V6 GPU self-test** | GPU models install from the real catalog, load, synthesize, pass V4 thresholds, and report RTF and peak VRAM on a T4 (or a rented GPU). | Manually (owner) before merging any GPU adapter or GPU-model catalog change, and before every release. |
| **V7 Human listening review** | A person listens to the review set per model: pronunciation, pacing, artifacts, voice consistency across chapters, dialogue voice switching. | Before every release. |

**Release gate:** V1–V5 green; a V6 report for every active GPU checkpoint with all thresholds met; V7 checklist signed off.

### C3.2 Fixtures

- `core/tests/data/epub/` — **synthetic EPUBs generated by `core/tests/data/make_epubs.py`** from YAML definitions (chapters, EPUB 3 nav vs NCX-only, nested sections, footnotes, cover, copyright page, `linear="no"`, DRM-marked, malformed XML, non-ASCII file names). The YAML is the expected result; the generator writes EPUBs with the standard library only, independent of our parser.
- Two short **public-domain** EPUBs (e.g. from Project Gutenberg, license header intact), confirmed public domain and redistributable by the task that adds them.
- `selftest/passages/<lang>/` — short public-domain passages per supported language (about 400–600 characters each), including numbers, abbreviations, dialogue and a long sentence.

### C3.3 Golden files

`core/tests/golden/` stores recorded values only where no independent source defines the right answer. **Agents must never edit golden values, thresholds or expected outputs to make a test pass.** If one seems wrong, stop and report.

### C3.4 Determinism

Exact audio equality is **not** a test criterion, except where an adapter declares CPU determinism and its tests confirm it (Kokoro on CPU is expected to qualify; T04.1 checks). GPU outputs are compared by thresholds only.

### C3.5 Intelligibility thresholds

`selftest/thresholds.json` holds, per checkpoint and language: maximum WER (or CER for Chinese, Japanese and Korean), the duration-ratio band, and the Whisper model size used. Its `voice` is a preset id, a clone (`{"kind": "clone", "clip": <id>}`, a committed Kokoro-rendered clip with its transcript) or a design (`{"kind": "design", "description": <text>}`), to match what the checkpoint supports. Values are set **once** from the first measured run plus a margin (T04.2 for Kokoro, each adapter task for its model), reviewed by the Orchestrator, and afterwards changed only with an explanation in the PR and Orchestrator approval. Whisper runs with a fixed model size and `temperature=0`.

### C3.6 GPU self-test (Colab / Kaggle)

- `selftest/selftest.ipynb`, opened with an **Open in Colab** badge in `CONTRIBUTING.md`, linking to `https://colab.research.google.com/github/<owner>/Skald/blob/master/selftest/selftest.ipynb`. To test a PR, open the notebook from `master` and set `BRANCH` in the first cell to the PR branch (task branch names contain `/`, which doesn't fit Colab's link format reliably). If the PR changes the notebook itself, open it via Colab's **File → Open notebook → GitHub** and pick the PR branch.
- The notebook's metadata requests a GPU runtime. Cell 1 sets `BRANCH = "master"` and `MODELS = [...]`, checks for a GPU, and if there is none stops with "Runtime → Change runtime type → T4 GPU, then Run all again."
- It clones the repo at `BRANCH`, fetches the pinned binaries, builds packs **exactly as the app does** (uv + python-build-standalone + lockfiles; it never uses Colab's preinstalled PyTorch), installs models from that branch's catalog, then runs `python -m skald_core.cli selftest --models … --report report.json`.
- **The report, per checkpoint:** install time, load time, peak VRAM, RTF, WER/CER per passage, QC results, pass/fail against thresholds, and environment (GPU, driver, CUDA, versions). Audio samples are saved and shown with players. Where `worker.load` returns a `max_batch` above 1 (B6), the chunks are rendered in batches of that size, longest first and with languages and voices mixed, after one batch of maximum-length chunks that proves the size fits; the RTF column then names the batch size.
- **Safety rules** (stated in the notebook's first markdown cell): never mount Google Drive; no tokens or secrets in cells; clear outputs before committing the notebook; only run branches that have been reviewed.
- The same notebook works on Kaggle (only the GPU-check message differs). Measured RTF and VRAM feed `docs/models/<id>.md` and the catalog's `hardware` blocks.

## C4. Development environment

### C4.1 Global prerequisites (the only things installed outside the project)

| Tool | Version | Approx. size | Remove with |
|---|---|---|---|
| Git | latest | ~0.4 GB | Windows "Apps & features" / `apt remove git` |
| Python | **3.12.x** (python.org installer on Windows) | ~0.15 GB | Windows "Apps & features" |
| Node.js | **24.x LTS** (22.x also accepted; cloud sessions may ship 22) | ~0.1 GB | Windows "Apps & features" |
| Editor (e.g. VS Code) | any | ~0.5 GB | its uninstaller |

Agent command-line tools (Claude Code, Codex), if installed locally, are also global and must be listed in `CLEANUP.md`.

### C4.2 Project-local

- `core/.venv/` — the core's development environment (~1 GB; no PyTorch).
- `.cache/devdata/` — stands in for Electron `userData` in dev (`SKALD_DEV_DATA`, e.g. settings, logs, voices); `.cache/devdata/storage/` (`<SKALD_DEV_DATA>/storage/`) holds development `models/`, `packs/`, `uv-cache/`, and `python/` (1–5 GB per PyTorch pack; install only what you work on; CPU packs only on the laptop).
- `.cache/uv`, `.cache/pip`, `.cache/npm`, `.cache/electron`, `.cache/electron-builder` — set by `scripts/dev-env.*` for tool installs (`make_locks.py` uses `.cache/uv` for resolution).
- `vendor/` — ffmpeg, uv and python-build-standalone for the current OS (from `scripts/fetch_deps.py`).
- `app/node_modules/`.

The owner's laptop (Windows, AMD Ryzen 7 5700U, no NVIDIA GPU, limited storage) runs the core, Kokoro and CPU packs only. GPU work is verified via C3.6.

### C4.3 Cloud agents

Claude Code cloud and Codex cloud run Linux containers without GPUs. They can run everything except GPU packs. Their network allowlists must permit the hosts in Appendix 4. Windows-specific behaviour is covered by Windows CI.

## C5. Rules for every agent

`AGENTS.md` Part 1 is the authoritative copy of these rules; it must contain at least:

1. **Scope.** Implement only the task given. No unrelated refactors. Note necessary outside work in the handoff.
2. **No global installs** without the owner's approval; approved ones go into `CLEANUP.md` with their removal command.
3. **Caches in the project.** Source `scripts/dev-env.*` before installing anything (once T00.2 exists).
4. **Model and text integrity.**
   - Never reimplement a model, vocoder, tokenizer or G2P; call the model's own package.
   - Never silence warnings from model packages or ffmpeg; surface them in logs and in the render QC.
   - Never edit golden values, intelligibility thresholds or expected outputs to make tests pass. Stop and report.
   - Never add a model file to the catalog without its revision and file SHA-256; never load pickle files without `weights_only=True` (D13).
   - Never strip model watermarks (D15).
   - Any new text/audio default goes into `docs/defaults.md` with a rationale and needs Orchestrator approval.
   - Tests that involve randomness fix the seed.
5. **Tests are part of the task.** Done means acceptance criteria met and tests, lint and type checks green for the parts touched.
6. **Schemas are the contract.** Regenerate TypeScript types after changing them; never hand-edit generated files (types, catalog schema, lockfiles).
7. **stdout is sacred** in the core and in workers: only JSON-RPC messages.
8. **OS-neutral code.** No hard-coded path separators or shell-specific commands outside isolated helpers; `pathlib` in Python, `path` in Node.
9. **Dependencies** only when the task says so or with a reason in the handoff. Check licenses: no GPL or AGPL in-process (D10); model-package licenses are checked per pack.
10. **Ponytail.** Builders follow the Ponytail skill; this spec takes precedence over it.
11. **Ask when unsure** rather than guess.
12. **Finish cleanly.** Tick the task in the Part D index; report what changed, how it was tested, and open questions.
13. **No secrets in the repo** — code, config, fixtures, logs, notebooks or commit messages.

The Builder workflow (branches, question and handoff formats, fix rounds) is in `AGENTS.md` Parts 2–4; the Orchestrator and Reviewer workflows are in `CLAUDE.md`.

## C6. Definition of Done (applies to every task)

- Acceptance criteria are met and demonstrated (test output, or a screenshot for UI tasks).
- New code has tests at the level the task asks for.
- Lint, format and type checks pass.
- No new files outside the documented layout (or the layout section is updated).
- New defaults documented in `docs/defaults.md`.
- Catalog changes come with a `catalog/CHANGELOG.md` line; adapter tasks update `docs/models/<id>.md`.
- **[GPU]** tasks have the owner's self-test report attached to the PR.
- The task is ticked in the index.

---

# Part D — Task breakdown

## D1. How tasks are organized

- Tasks are grouped into phases. Within a phase, follow the **Depends on** field; tasks with no dependency between them can run in parallel (e.g. the Phase 6 app shell can start after T00.4 while Phases 2–5 continue).
- **Size:** S ≈ under 300 lines changed; M ≈ 300–700. There are no L tasks; anything bigger was split.
- **Read** lists the spec sections the agent needs. **Tests** lists the minimum tests; agents may add more.
- Markers: **[SPIKE]**, **[REVIEW]**, **[STRONG MODEL]**, **[GPU]** (see "How to use this document").

### Milestones

| Milestone | Reached after | What you can do |
|---|---|---|
| **M1 — Engine renders a book** | T05.8 | Import an EPUB and render an `.m4b` with Kokoro from the command line. |
| **M2 — App renders a book** | T07.12 | Do the whole flow in the desktop app (dev mode) with any installed model. |
| **M3 — Verified** | T08.3 | Soak test, GPU self-test reports and listening review done. |
| **M4 — Released** | T09.8 | v0.1.0 installers on GitHub Releases. |

## D2. Task index

Agents tick `[x]` when a task is done.

**Phase 0 — Foundation**
- [x] T00.1 Repository scaffolding
- [x] T00.2 Development setup scripts with project-local caches
- [x] T00.3 Pinned binaries (ffmpeg, uv, Python) with checksums and mirror [REVIEW]
- [x] T00.4 CI skeleton (Windows + Linux)

**Phase 1 — Core engine**
- [x] T01.1 Core package skeleton and dependency pins
- [x] T01.2 JSON-RPC stdio server
- [x] T01.3 Background job manager with pause
- [x] T01.4 Schema models, schema export, `system.info`
- [x] T01.5 Project folder storage
- [x] T01.6 HTTP helper and verified downloader

**Phase 2 — Book import and text**
- [x] T02.1 EPUB fixture generator and public-domain fixtures
- [x] T02.2 EPUB container, spine, navigation and metadata
- [x] T02.3 XHTML to paragraphs
- [x] T02.4 TXT and Markdown import
- [x] T02.5 Text normalization and pronunciation lexicon
- [x] T02.6 Sentence splitting, chunking and dialogue detection
- [x] T02.7 `book.*` and `lexicon.*` RPC
- [x] T02.8 Golden text-pipeline tests [REVIEW]

**Phase 3 — Model runtime**
- [x] T03.1 Catalog schema, validator and catalog CI
- [x] T03.2 Catalog fetch, cache and compatibility
- [x] T03.3 Hardware probe and fit rating
- [x] T03.4 Engine-pack spike: uv + python-build-standalone + hash-locked PyTorch [SPIKE] [STRONG MODEL] [REVIEW]
- [x] T03.5 Pack builder: lockfiles, install, repair, remove
- [x] T03.6 Model file installer, revisions and license acceptance
- [x] T03.7 Worker protocol, `skald_worker` package, fake adapter, contract suite
- [x] T03.8 Worker manager in the core
- [x] T03.9 Kokoro G2P and GPL spike (espeak-ng) [SPIKE] [REVIEW]

**Phase 4 — Adapters and model verification**
- [x] T04.1 Kokoro adapter (bundled)
- [x] T04.2 Intelligibility harness and thresholds [REVIEW]
- [x] T04.3 Self-test command and GPU notebook
- [x] T04.4 Chatterbox adapter [GPU]
- [x] T04.5 Qwen3-TTS adapter [GPU] [STRONG MODEL]
- [ ] T04.6 VoxCPM2 adapter [GPU]
- [ ] T04.7 Non-commercial model spike: Fish Audio S2 Pro vs Breeze TTS 2 [SPIKE] [STRONG MODEL] [REVIEW]
- [ ] T04.8 Non-commercial model adapter [GPU]
- [x] T04.9 Qwen3 throughput: GPU profile + batched synthesis [GPU]

**Phase 5 — Render pipeline (engine)**
- [x] T05.1 Voice library: profiles, presets, cloning, previews
- [ ] T05.2 Voice design and freezing
- [ ] T05.3 Voice assignments
- [ ] T05.4 Render planner and chunk cache
- [ ] T05.5 Render executor: queue, resume, pause, quality checks
- [ ] T05.6 Chapter assembly: pauses, resampling, loudness
- [ ] T05.7 Export M4B and MP3, render record
- [ ] T05.8 Headless CLI — **Milestone M1**

**Phase 6 — App shell**
- [x] T06.1 Electron + React + TypeScript scaffold
- [x] T06.2 Core process manager (main process)
- [ ] T06.3 Typed RPC bridge and type generation
- [ ] T06.4 UI foundation: theme, base components, layout
- [ ] T06.5 Audio player and safe media protocol
- [ ] T06.6 End-to-end test harness

**Phase 7 — Workflow UI**
- [ ] T07.1 Home screen and projects
- [ ] T07.2 Models screen (Upscayl-style picker)
- [ ] T07.3 Model updates and retired models
- [ ] T07.4 Book view
- [ ] T07.5 Voices: library, presets, cloning
- [ ] T07.6 Voice design UI
- [ ] T07.7 Assignments and pronunciation lexicon UI
- [ ] T07.8 Render screen
- [ ] T07.9 Export dialog
- [ ] T07.10 Settings and About
- [ ] T07.11 Error handling UX
- [ ] T07.12 Full-flow end-to-end test — **Milestone M2**

**Phase 8 — Verification**
- [ ] T08.1 Long-book soak test
- [ ] T08.2 Release-candidate GPU self-test [GPU] [REVIEW]
- [ ] T08.3 Listening review checklist and first review [REVIEW] — **Milestone M3**

**Phase 9 — Packaging and release**
- [ ] T09.1 Freeze the core with PyInstaller [SPIKE] [STRONG MODEL]
- [ ] T09.2 electron-builder configuration and production paths
- [ ] T09.3 Release workflow
- [ ] T09.4 Third-party and model notices
- [ ] T09.5 Packaged-app smoke test on CI
- [ ] T09.6 README, CONTRIBUTING (with Colab button), CITATION.cff
- [ ] T09.7 SignPath code signing [REVIEW]
- [ ] T09.8 Release checklist and v0.1.0 — **Milestone M4**

---

## D3. Phase 0 — Foundation

### T00.1 Repository scaffolding
- **Depends on:** — (`AGENTS.md` and `CLAUDE.md` have been added by the owner)
- **Size:** S
- **Read:** A5, B3, C1, C4, C5, C6
- **Do:**
  1. Create the directory tree from B3 (empty folders get a `.gitkeep`).
  2. `AGENTS.md` and `CLAUDE.md` already exist. **Do not overwrite them.** Check that the paths they mention match the tree.
  3. `CLEANUP.md`: the global prerequisites table from C4.1; a section listing project-local items (`core/.venv`, `app/node_modules`, `.cache/`, `vendor/`); a note that **the installed app** keeps models, packs and voices in its user-data folder (path per OS) and how to delete them; and a "Full removal" checklist (delete the repo folder, uninstall the app and its data, then the global tools if no longer needed).
  4. `docs/defaults.md`: transcribe C1 as a list of defaults, each with a one-line rationale.
  5. `.gitignore` covering: `.venv/`, `node_modules/`, `.cache/`, `vendor/`, `dist/`, `out/`, `release/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `logs/`, `*.log`, `selftest/out/`, OS junk files, and `*.wav`, `*.flac`, `*.m4b`, `*.mp3` everywhere except `core/tests/data/` and `worker/skald_worker/assets/`.
  6. `.editorconfig` (UTF-8, LF, 2 spaces for TS/JSON/YAML, 4 for Python, final newline).
  7. `LICENSE` with the official Apache-2.0 text (from https://www.apache.org/licenses/LICENSE-2.0.txt), copyright line `Copyright 2026 Skald contributors`; `README.md` stub (one paragraph and "Under development").
  8. Vendor the Ponytail skills (D24): from https://github.com/DietrichGebert/ponytail at commit `84740e3d344b69b4a133201fa519eb37a62a2b2a`, copy `skills/ponytail/SKILL.md` to `.agents/skills/ponytail/SKILL.md` and `skills/ponytail-review/SKILL.md` to `.claude/skills/ponytail-review/SKILL.md`, unchanged. Put a copy of Ponytail's `LICENSE` in each folder and a `SOURCE.md` naming the repository, commit and date. Copy nothing else (no hooks, commands or plugin files). Once copied, load the Ponytail skill yourself for the rest of this task.
  9. `catalog/CHANGELOG.md` with a header only.
- **Acceptance:** tree matches B3; `git status` after creating `core/.venv/x`, `.cache/x` and `vendor/x` shows nothing; `AGENTS.md` and `CLAUDE.md` unchanged apart from path fixes; each Ponytail folder contains `SKILL.md` (identical to upstream), `LICENSE` and `SOURCE.md`.
- **Tests:** none (documentation task).

### T00.2 Development setup scripts with project-local caches
- **Depends on:** T00.1
- **Size:** S
- **Read:** C4, C5
- **Do:**
  1. `scripts/dev-env.ps1` and `scripts/dev-env.sh`: compute the repo root from the script's location and set `PIP_CACHE_DIR`, `UV_CACHE_DIR`, `npm_config_cache`, `ELECTRON_CACHE`, `ELECTRON_BUILDER_CACHE` to absolute paths under `<repo>/.cache/`; also `SKALD_DEV_DATA=<repo>/.cache/devdata` (the core uses it instead of the user-data folder in dev) and `SKALD_VENDOR=<repo>/vendor`.
  2. `scripts/setup.ps1` and `scripts/setup.sh`: source dev-env; check that Python 3.12.x and Node 22.x or 24.x are on PATH (print a clear message with download links and exit non-zero if not); create `core/.venv` if missing; upgrade pip inside it; if `core/pyproject.toml` exists, `pip install -e "core[dev]"`; if `worker/pyproject.toml` exists, `pip install -e worker`; if `app/package-lock.json` exists, `npm ci` in `app/`; if `scripts/deps.lock.json` exists, run `scripts/fetch_deps.py`.
  3. Scripts are idempotent and never write outside the repo.
  4. Fill in the "Set up" and "Activate caches" rows of the Quick commands table in `AGENTS.md`.
- **Acceptance:** running setup twice succeeds both times; after setup, `pip cache dir` (inside the venv, with dev-env sourced) and `npm config get cache` print paths inside `.cache/`.
- **Tests:** manual run output pasted in the handoff (bash; PowerShell too if on Windows).

### T00.3 Pinned binaries (ffmpeg, uv, Python) with checksums and mirror [REVIEW]
- **Depends on:** T00.1
- **Size:** S
- **Read:** D10, D12 in A5; B5
- **Do:**
  1. Choose one **BtbN FFmpeg-Builds LGPL static** release-branch build (latest stable `n<major>.<minor>`) for `win64` and `linux64`; the latest stable **uv** release for Windows x86-64 and Linux x86-64; the latest **python-build-standalone** CPython **3.12** `install_only_stripped` build for both platforms.
  2. Download each, compute SHA-256, and write `scripts/deps.lock.json`: `{ "<name>": { "version", "source_url", "license", "assets": { "<platform>": { "file", "url", "mirror_url", "sha256" } } } }`.
  3. Write `docs/spikes/deps-mirror.md` with step-by-step instructions for the owner to create a GitHub Release `deps-v1` in this repo and upload exactly these files. `mirror_url` points there; `fetch_deps.py` tries the mirror first, then the source.
  4. `scripts/fetch_deps.py` (standard library only): detect platform → assets; skip if already present with the right hash; otherwise download, verify SHA-256 (delete and exit 1 on mismatch), extract into `vendor/<name>/<platform>/`, mark executables on Linux; then run `ffmpeg -version`, `uv --version` and `python --version`.
- **Acceptance:** a fresh run downloads and verifies; a second run is a no-op; tampering with one byte makes the script re-download; the printed ffmpeg configuration contains neither `--enable-gpl` nor `--enable-nonfree`; the owner reviews the lock file and creates the mirror release.
- **Tests:** `scripts/tests/test_fetch_deps.py` — hash mismatch, platform selection, mirror fallback (with patched downloads and small fake files).

### T00.4 CI skeleton (Windows + Linux)
- **Depends on:** T00.2, T00.3
- **Size:** S
- **Read:** B2, C3.1, C4
- **Do:** `.github/workflows/ci.yml` triggered on every push (all branches) and on pull requests, with `concurrency` cancelling superseded runs for the same branch.
  - Job `core` (matrix `windows-latest`, `ubuntu-latest`): set up Python 3.12 with pip caching; run the setup script; `ruff check`, `ruff format --check`, `mypy`, `pytest -m "not network and not slow and not torch and not gpu"`. Skips gracefully while `core/pyproject.toml` is missing.
  - Job `worker` (same matrix): the same checks for `worker/`. Skips while `worker/pyproject.toml` is missing.
  - Job `app` (same matrix): Node 24; `npm ci`; `npm run lint`; `npm run typecheck`; `npm test`. Skips while `app/package.json` is missing.
  - Cache `.cache/uv` and `vendor/` keyed on the lockfiles.
- **Acceptance:** the workflow is green on a PR in the near-empty repo; logs show the skip messages.
- **Tests:** the workflow itself.

---

## D4. Phase 1 — Core engine

### T01.1 Core package skeleton and dependency pins
- **Depends on:** T00.2
- **Size:** S
- **Read:** B2, B3, D10–D11
- **Do:**
  1. `core/pyproject.toml`: project `skald-core`, version `0.1.0`, `requires-python = ">=3.12,<3.13"`, package `skald_core`. Runtime deps pinned with `==` to the latest versions: lxml, pydantic (v2), numpy, soundfile, psutil, requests, pysbd. (kokoro-onnx, onnxruntime and misaki are added by T04.1 after spike T03.9; superseded by G-K1/G-K2.) Dev extras: pytest, pytest-timeout, ruff, mypy, types-requests. **Check each license** (no GPL/AGPL) and list them in the handoff.
  2. ruff (line length 100); mypy strict for `skald_core`; pytest markers `network`, `slow`, `torch`, `gpu`.
  3. `skald_core/__init__.py` with `__version__`; `__main__.py` supporting `--version`.
  4. `tests/test_imports.py` importing every dependency.
  5. Confirm everything installs from wheels on Windows and Linux (CI). Fill in the "Run core tests" row of the Quick commands table in `AGENTS.md`.
- **Acceptance:** `python -m skald_core --version` prints `0.1.0`; CI core job green on both OSes.
- **Tests:** `test_imports.py`.

### T01.2 JSON-RPC stdio server
- **Depends on:** T01.1
- **Size:** M
- **Read:** B8, C5 rule 7
- **Do:**
  1. `rpc/server.py`: read stdin line by line; parse JSON-RPC 2.0; dispatch through a registry `register(method_name, handler, params_model, result_model)`; validate params with Pydantic; serialize results; write one JSON object per line to stdout under a lock (thread-safe), flushing after each write.
  2. Standard errors: parse error (−32700), invalid request (−32600), method not found (−32601), invalid params (−32602, with Pydantic error details), internal error (−32603). Application errors use code −32000 with `data.kind`.
  3. `SkaldError(kind, message, details=None, hint=None)` mapped to the error object.
  4. `notify(method, params)` helper for notifications.
  5. Logging to a rotating file (directory from env `SKALD_LOG_DIR`, default a temp dir) and stderr. Replace `sys.stdout` so stray `print` calls go to stderr; keep a private handle to the real stdout for the writer.
  6. `__main__.py`: with no arguments, start the server; exit cleanly on EOF or `system.shutdown`.
- **Acceptance:** a test spawns `python -m skald_core`, sends requests and gets correct responses; a handler that prints to stdout does not corrupt the stream.
- **Tests:** unit tests for dispatch and every standard error; a subprocess integration test.

### T01.3 Background job manager with pause
- **Depends on:** T01.2
- **Size:** M
- **Read:** B8 (job notifications)
- **Do:**
  1. `jobs/manager.py`: `JobManager.submit(kind, fn, **kwargs) -> job_id`, running `fn(ctx, **kwargs)` in a thread pool (max workers configurable, default 2).
  2. `JobContext`: `progress(fraction, message, stage)`, `log(level, message)`, `cancelled` property, `checkpoint()` (blocks while paused, raises `JobCancelled` when cancelled), and `register_subprocess(popen)` so cancel kills child process trees (psutil: children first, then parent).
  3. Notifications `job.progress`, `job.log`, `job.finished`; status tracking (`queued`, `running`, `paused`, `succeeded`, `failed`, `cancelled`); RPC `job.cancel`, `job.pause`, `job.resume`, `job.status`.
  4. Exceptions in jobs → `job.finished` with `failed` and a serialized error (`SkaldError` fields kept; unexpected exceptions logged with traceback and sent as kind `internal`).
  5. Progress notifications throttled to at most 10 per second per job.
- **Acceptance:** cancel stops a job running a `python -c "import time; time.sleep(60)"` subprocess within 2 s on both OSes; a paused job stops at its next checkpoint and resumes.
- **Tests:** success, failure, cancel with subprocess, pause/resume, throttling.

### T01.4 Schema models, schema export, `system.info`
- **Depends on:** T01.2
- **Size:** S
- **Read:** B6, B8, B9
- **Do:** `schemas/` Pydantic models: `Book`, `Chapter`, `Paragraph`, `Sentence`, `Chunk`, `LexiconRule`, `VoiceSpec`, `VoiceProfile`, `Assignment`, `RenderPlan`, `RenderRecord`, `ChunkStatus`, `QcResult`, `SystemInfo`, `HardwareInfo`, `JobRef`, `SkaldErrorData` (catalog models come in T03.1). snake_case fields; every model has a docstring. `python -m skald_core.schemas.export <dir>` writes one JSON Schema per model plus `index.json` (default directory `app/src/shared/schemas/`). `system.info` returns versions of the core, Python, lxml, pydantic, numpy and ffmpeg (first line of `ffmpeg -version`, from `SKALD_VENDOR` or env `SKALD_FFMPEG`).
- **Acceptance:** export writes valid JSON Schema files; `system.info` works in CI.
- **Tests:** export round trip; `system.info`.

### T01.5 Project folder storage
- **Depends on:** T01.4
- **Size:** M
- **Read:** B9
- **Do:**
  1. `project/store.py`: `create(path, name)`, `open(path)`, `save()`; manifest `skald-project.json` with `schema_version: 1`, `name`, `created_at`, `updated_at`, `base_seed` (random at creation, C1.3), and the ids of renders and voices used.
  2. ID generator per B9; atomic write helper (temp file in the same folder + `os.replace`); path helpers for every B9 file (created on demand); all stored paths relative to the project root.
  3. Migration hook `migrate(manifest) -> manifest` (no-op for v1, tested with a fake v0).
  4. RPC `project.create`, `project.open`, `project.save`.
  5. Refuse to create a project inside a non-empty folder that isn't a Skald project (`folder_not_empty`).
- **Acceptance:** create → open round-trips; paths with spaces and non-ASCII characters work.
- **Tests:** round trip; atomic write survives a simulated crash (leftover temp file ignored); non-ASCII path; migration hook.

### T01.6 HTTP helper and verified downloader
- **Depends on:** T01.1
- **Size:** S
- **Read:** C2
- **Do:** `net.py`: `get_json`, `get_text`, `download(url, dest, sha256, size, progress_cb, cancel)`. Downloads write `dest.part`, resume with HTTP Range when the server supports it, verify size and SHA-256, then rename; on mismatch delete and raise `checksum_mismatch`. Timeouts (connect 10 s, read 60 s), 2 retries with backoff on connection errors and 5xx, User-Agent `Skald/<version>`, honour `HTTPS_PROXY`. Error kinds: `offline`, `http_not_found`, `http_error`, `timeout`, `checksum_mismatch`.
- **Acceptance:** every error kind is produced in tests with a mocked transport; an interrupted download resumes.
- **Tests:** mocked responses including Range resume and checksum mismatch (no new dependencies for mocking).

---

## D5. Phase 2 — Book import and text

### T02.1 EPUB fixture generator and public-domain fixtures
- **Depends on:** T01.1
- **Size:** M
- **Read:** C1.1, C3.2
- **Do:**
  1. `core/tests/data/epub_defs/*.yaml`: each defines a book (metadata, chapters with titles and paragraphs, footnotes, cover, front matter, `linear="no"`, EPUB 2 NCX-only vs EPUB 3 nav, a chapter split by an anchor, non-ASCII file names, a DRM-marked variant, a malformed-XHTML variant).
  2. `make_epubs.py` (standard library only, **no shared code with the parser**) writes valid EPUBs (`mimetype` first, uncompressed) into `core/tests/data/epub/`. Commit the generated EPUBs, with a test that regenerating produces identical bytes.
  3. Add two short public-domain EPUBs; confirm public-domain status and redistribution terms; record sources in `core/tests/data/SOURCES.md`.
- **Acceptance:** at least 10 synthetic definitions covering every C1.1 rule; the generated files open in at least one independent EPUB reader (name it in the handoff).
- **Tests:** regeneration determinism; each EPUB is a valid zip with `mimetype` first.

### T02.2 EPUB container, spine, navigation and metadata
- **Depends on:** T02.1
- **Size:** M
- **Read:** C1.1 steps 1–4, 6–7; D11
- **Do:** `book/epub.py`: open the zip; read `META-INF/container.xml` → OPF; parse metadata, manifest, spine (with `linear`), EPUB 3 nav or NCX; resolve chapter titles and anchors; detect DRM (`epub_drm`); cover image; suggested skips. Safe XML parsing (C1.1 step 7). Zip-slip-safe path handling; refuse books over 500 MB uncompressed (`epub_invalid`).
- **Acceptance:** every synthetic fixture yields the chapter list, titles, order and skip suggestions its YAML defines.
- **Tests:** per fixture; DRM; a malicious zip path; an XML entity-expansion file is rejected safely.

### T02.3 XHTML to paragraphs
- **Depends on:** T02.2
- **Size:** M
- **Read:** C1.1 step 5
- **Do:** `book/xhtml.py`: block elements → paragraphs (headings, lists, blockquotes, tables row by row); inline elements flattened; `<br>` handling; footnote references removed and note bodies skipped; images skipped; `script`/`style` ignored. Produces `Book` (T01.4) with **stable** paragraph ids (hash of chapter id + index + text).
- **Acceptance:** paragraph text and order equal the YAML for every fixture; the public-domain books produce no empty paragraphs.
- **Tests:** per fixture; footnote cases; nested inline markup.

### T02.4 TXT and Markdown import
- **Depends on:** T02.3
- **Size:** S
- **Read:** C1.1
- **Do:** `book/text_import.py`: TXT in UTF-8, UTF-8 with BOM or UTF-16 with BOM (otherwise guess with a simple heuristic and report the guess); chapters split on lines matching `^(chapter|part|book)\b.*` (case-insensitive) or a short line preceded by 2+ blank lines; Markdown with `#`/`##` headings as chapters. Same `Book` model.
- **Acceptance:** fixtures for each case produce the expected chapters.
- **Tests:** encodings, chapter rules, Markdown headings.

### T02.5 Text normalization and pronunciation lexicon
- **Depends on:** T02.3
- **Size:** S
- **Read:** C1.2 steps 1–3
- **Do:** `text/normalize.py` (NFC, soft hyphens, zero-width characters, whitespace) and `text/lexicon.py` (C1.2 step 2 rules, match counts; produces the synthesis text and leaves the display text unchanged).
- **Acceptance:** the documented lexicon behaviour holds for overlaps, case, adjacent punctuation and non-ASCII words.
- **Tests:** table-driven.

### T02.6 Sentence splitting, chunking and dialogue detection
- **Depends on:** T02.5
- **Size:** M
- **Read:** C1.2 steps 4–6
- **Do:** `text/chunk.py`: pysbd per language with the punctuation fallback; pack sentences into chunks up to `max_chars`; split long sentences per C1.2 step 5; never cross paragraphs; mark dialogue spans (C1.2 step 6) as `narration` or `dialogue`, splitting chunks where the voice changes; flag unbalanced quotes.
- **Acceptance:** chunk boundaries for fixture passages match recorded expectations; no chunk exceeds `max_chars`; joining chunk texts reproduces the paragraph text (whitespace-normalized).
- **Tests:** long sentences, quotes in several languages, unbalanced quotes, a property test for the reconstruction rule.

### T02.7 `book.*` and `lexicon.*` RPC
- **Depends on:** T02.4, T02.6, T01.3, T01.5
- **Size:** M
- **Read:** B8, B9
- **Do:** `book.import` job (copies the source into `source/`, writes `book.json`, progress per chapter); `book.get`; `book.update` (include/skip chapters, edit paragraph text, set language), where edits mark the affected chunks stale; `lexicon.get` / `lexicon.set`.
- **Acceptance:** import → edit → reopen round-trips; an edit changes only that paragraph's chunk ids.
- **Tests:** RPC-level tests through the job manager.

### T02.8 Golden text-pipeline tests [REVIEW]
- **Depends on:** T02.7
- **Size:** S
- **Read:** C3.2, C3.3
- **Do:** `test_golden_text.py`: (a) synthetic fixtures compared against their YAML (no stored values needed); (b) for the two public-domain books, chapter titles, paragraph counts, character counts and chunk counts recorded once with `golden/make_golden_text.py`, compared automatically afterwards; (c) `docs/verification/text-review.md` listing, for those books, the first and last paragraph of every chapter, so the owner can check extraction in about 10 minutes.
- **Acceptance:** tests pass; the owner has skimmed `text-review.md`.
- **Tests:** the golden tests.

---

## D6. Phase 3 — Model runtime

### T03.1 Catalog schema, validator and catalog CI
- **Depends on:** T01.4
- **Size:** M
- **Read:** B4, C3.1 (V5), D3, D13, D14
- **Do:** `catalog/schema.py` (Pydantic, following B4.2); export `catalog/catalog.schema.json`; `python -m skald_core.catalog.validate catalog/catalog.json [--network] [--release]` checking: schema; at most 5 active models, and at least 3 with `--release`; unique ids; every `family_adapter` is in the worker's adapter registry (read from `worker/skald_worker/adapters/__init__.py`) with a version satisfying `min_adapter_version`; the license allowlist rule for `commercial`; every active model has `docs/models/<id>.md`; with `--network`, every URL is reachable and entries changed in the PR (diff against `origin/master`) are downloaded and SHA-256-checked. `.github/workflows/catalog.yml` runs it on PRs touching `catalog/` and weekly. Start `catalog/catalog.json` with `"models": []`.
- **Acceptance:** valid and invalid example catalogs behave as expected; the workflow is green.
- **Tests:** a table of invalid catalogs (6 active models, wrong `commercial` flag, missing model card, unknown adapter, bad hash with mocked network).

### T03.2 Catalog fetch, cache and compatibility
- **Depends on:** T03.1, T01.6
- **Size:** S
- **Read:** B4.1, C2
- **Do:** `catalog/client.py`: `catalog.refresh` job (fetch `https://raw.githubusercontent.com/<owner>/Skald/master/catalog/catalog.json`, URL configurable for tests and dev; validate; atomically replace `catalog.cache.json`); `catalog.get` annotates each model/checkpoint/revision with `compatible` + `reason` (adapter missing, adapter too old, app too old), `installed`, `update_available`, and fit (T03.3; a stub until then). A copy of the catalog is bundled with the app as a fallback for the first offline launch.
- **Acceptance:** the first offline launch uses the bundled copy; an invalid remote catalog keeps the cache and logs why.
- **Tests:** mocked fetch; compatibility matrix.

### T03.3 Hardware probe and fit rating
- **Depends on:** T03.1
- **Size:** S
- **Read:** B4.3, B7, D9
- **Do:** `hardware/probe.py` (`system.hardware`) and `hardware/fit.py` (B4.3 rules, time estimate from RTF and character count). A missing or failing `nvidia-smi` means no GPUs, not an error.
- **Acceptance:** fit ratings for a table of fake machines × fake checkpoints match expectations.
- **Tests:** parsing captured `nvidia-smi` outputs (several GPUs, old driver, none); the fit table.

### T03.4 Engine-pack spike [SPIKE] [STRONG MODEL] [REVIEW]
- **Depends on:** T01.1, T00.3
- **Size:** M
- **Read:** B5, D6, D9
- **Do:** Prototype B5 on Linux (cloud) and Windows (CI runner) with two sample packs: `torch-cpu` (PyTorch CPU + numpy) and `torch-cu12` (PyTorch CUDA build). Record: the lock generation command (`uv pip compile --generate-hashes` with the PyTorch index; whether Windows and Linux locks can be generated on one machine with `--python-platform`); `uv venv` with the vendored python-build-standalone; `uv pip sync --require-hashes`; hard-link deduplication across two packs on NTFS and ext4 (measure disk use); pack sizes; install time; behaviour behind `HTTPS_PROXY`; Windows long-path problems (keep pack folder names short); antivirus impact if observable; what to do when the user changes the storage folder (rebuild vs move); whether a pack needing Python 3.11 works via uv's Python downloads and where they come from; license and redistribution notes for uv and python-build-standalone. Write `docs/spikes/engine-packs.md` with the recommended commands for T03.5.
- **Acceptance:** findings document with measured numbers; Orchestrator/owner review; T03.5 adjusted if needed.
- **Tests:** throwaway scripts under `docs/spikes/scripts/`.

### T03.5 Pack builder: lockfiles, install, repair, remove
- **Depends on:** T03.4, T01.3
- **Size:** M
- **Read:** B5, `docs/spikes/engine-packs.md`
- **Do:** `scripts/make_locks.py` (regenerates `packs/*/locks/*.txt` from `requirements.in` per B5, with the index allowlist check and a `--check` mode that CI runs); `packs/**/locks/*.txt text eol=lf` in `.gitattributes`; `packs/manager.py` implementing B5 as a job with stage progress: the `uv` environment, the copied base Python, steps 1–5, the Windows path limit; repair; remove (`uv cache clean` only when no pack remains); `pack.json`, which also records the minimum NVIDIA driver for the pack's CUDA build (B7; for cu126, from NVIDIA's CUDA 12.6 release notes, with the source link); a free-disk check before install (required space = the free-space drop of a measured install × 1.2, stored as a comment header in each lockfile). Create `packs/torch-cpu-smoke/` and `packs/torch-cu12-smoke/` (`torch==2.14.1`, backends `cpu` and `cu126`, plus a one-line tensor check), used only by tests and the GPU notebook.
- **Acceptance:** installing the CPU smoke pack twice is idempotent; killing an install midway leaves no valid-looking pack; repair rebuilds it.
- **Tests:** a real install of the CPU smoke pack (marker `slow`, CI weekly and on demand; in that job, remember that PowerShell 5.1 treats redirected stderr of native tools as an error); unit tests with a fake `uv` executable that assert the B5 environment, the allowlist failure, a lock-hash mismatch, an install whose sync succeeds but whose step 4 fails (e.g. a path that is too long) leaving no valid pack, the copied base Python, and cache cleaning only when no pack remains.

### T03.6 Model file installer, revisions and license acceptance
- **Depends on:** T03.2, T01.6, T01.3
- **Size:** M
- **Read:** B4, B9, D3–D5, D13
- **Do:** `models/installer.py`: `models.install(model_id, checkpoint_id, revision_id?)` job → ensure the pack (T03.5) → download each file (T01.6) into `models/<…>/<revision>.part/` → verify → rename → write `.complete`; `models.update` installs a new revision and never touches project pins; `models.remove` refuses while a known project pins the revision unless `force`; `models.list_installed` with project usage (from recent projects); a cleanup offer for unpinned old revisions. `license.accept(model_id, license_url)`; installing a model with `commercial: false` without acceptance fails with `license_not_accepted`. Refuse pickle formats unless the file entry has `pickle_safe_load: true` (D13).
- **Acceptance:** install → update → remove flows work against a fake catalog with tiny files served by a local test server.
- **Tests:** checksum failure; interrupted download resume; non-commercial acceptance; refusal to remove a pinned revision.

### T03.7 Worker protocol, `skald_worker` package, fake adapter, contract suite
- **Depends on:** T01.2
- **Size:** M
- **Read:** B6, C3.1 (V3)
- **Do:** `worker/` package `skald_worker` (Python ≥ 3.11; dependencies: pydantic, numpy, soundfile only): a minimal stdio JSON-RPC loop of its own (must not import `skald_core`); an `Adapter` base class with declared capabilities, parameter schema, `max_chars`, languages and determinism flag; an adapter registry with versions; `--adapter <name> --check`. A **fake adapter** supporting every capability (writes sine-wave "speech" whose length scales with the text; can be told to fail, hang or emit silence or clipping). `worker/tests/contract/` — the reusable contract suite, parametrized by adapter name and a test-checkpoint fixture, run against the fake adapter in CI.
- **Acceptance:** the contract suite passes for the fake adapter; stdout contains only JSON-RPC in every fake failure mode.
- **Tests:** the contract suite + unit tests.

### T03.8 Worker manager in the core
- **Depends on:** T03.7, T03.5, T01.3
- **Size:** M
- **Read:** B6, D6
- **Do:** `workers/manager.py`: resolve the worker command (Kokoro → the core executable in `--worker kokoro` mode, in dev `python -m skald_worker --adapter kokoro`; pack families → `<pack>/python -m skald_worker --adapter <family>`); spawn, `hello`, `load`, keep warm, unload after idle (default 5 min), one model worker at a time (configurable), restart once after a crash and then fail with `worker_crashed`; map CUDA out-of-memory messages to `out_of_memory` with a hint (smaller checkpoint or CPU); forward worker logs into job logs.
- **Acceptance:** with the fake adapter: synthesis calls succeed, a crash mid-call restarts once, a hang is killed by timeout, cancel kills the worker.
- **Tests:** those scenarios.

### T03.9 Kokoro G2P and GPL spike [SPIKE] [REVIEW]
- **Depends on:** T01.1
- **Size:** S
- **Read:** D2, D10
- **Do:** Find out exactly how `kokoro-onnx` + `misaki` produce phonemes for each Kokoro language and where espeak-ng (GPL-3.0) is involved (English out-of-dictionary fallback; Spanish, French, Hindi, Italian and Portuguese fully; check the Japanese and Chinese extras and their licenses). Evaluate: (a) English without the espeak fallback (measure how many words fall through on the two public-domain books and what misaki does with them); (b) a fallback that calls the **espeak-ng executable** as a subprocess (no in-process loading), shipped with its license and a source offer; (c) any permissive fallback with clear provenance. Recommend per language: supported via (a), (b) or (c), or **not offered for Kokoro at launch** (other models cover it). Write `docs/spikes/kokoro-g2p.md`.
- **Acceptance:** recommendation reviewed; the outcome recorded in the clarifications log (Appendix 3).
- **Tests:** throwaway scripts.

---

## D7. Phase 4 — Adapters and model verification

Every adapter task: implements `worker/skald_worker/adapters/<name>.py`; creates `packs/<family>/requirements.in` and its lockfiles (T03.5); adds the catalog entry with every file pinned; writes `docs/models/<id>.md` (license with link, languages, capabilities, parameters and defaults, upstream recommended settings, measured speed and VRAM, known issues, watermarks); passes the contract suite (V3) and the intelligibility tests (V4) for its tier, recording its thresholds per C3.5.

### T04.1 Kokoro adapter (bundled)
- **Depends on:** T03.7, T03.9, T03.6
- **Size:** M
- **Read:** D8, B6, `docs/spikes/kokoro-g2p.md`, Appendix 3 G-K1…G-K6
- **Do:** Add `onnxruntime==1.32.0` (MIT), plain `misaki==0.9.4` (Apache-2.0, never `misaki[en]`), `spacy==3.8.21` (MIT), `en_core_web_sm 3.8.0` (MIT), and `num2words==0.5.14` (LGPL-2.1, via `misaki`; G-K5) to the core, plus a dependency check that fails if `kokoro-onnx`, `phonemizer`, `phonemizer-fork` or `espeakng-loader` is installed (G-K2). Run Kokoro through a minimal `onnxruntime` runner mirroring `kokoro-onnx` 0.6.1's inference call (MIT, attributed; model and voice files from `kokoro-onnx` `model-files-v1.1`; G-K1). G2P: misaki for English, and the `espeak-ng` 1.52.0 executable as a subprocess (`--ipa=3 --tie=^ --stdin`; misaki's E2M mapping copied with attribution; `^` stripped) for out-of-dictionary English words and for es, fr, hi, it and pt-br (G-K2, G-K4). Add espeak-ng to `scripts/deps.lock.json` and the deps mirror per G-K3. Adapter with presets (from the voices file, with languages and display names), blending (if the voices file's style vectors can be mixed; otherwise drop the capability and say so), speed; measure a safe `max_chars`. Choose the bundled model file (fp16 or fp32) by size and a short listening and WER comparison (G-K6); record the choice and reason. Check CPU determinism (same input twice → identical samples) and set the flag.
- **Acceptance:** contract suite passes on CPU in CI; catalog entry valid with `bundled: true`; model card written.
- **Tests:** contract suite (Kokoro); determinism test if the flag is set.

### T04.2 Intelligibility harness and thresholds [REVIEW]
- **Depends on:** T04.1
- **Size:** M
- **Read:** C3.1 (V4), C3.2, C3.5
- **Do:** Add `faster-whisper` to the core's dev extras (check its license). `skald_core/verify/intelligibility.py`: synthesize each passage in `selftest/passages/<lang>/` with a given checkpoint and voices, transcribe (fixed Whisper size per language, `temperature=0`, language forced), compute WER/CER after a small normalizer (lowercase, punctuation stripped, numbers kept as written on both sides), plus the duration ratio and QC (C1.4). Write passages for Kokoro's launch languages (public domain; sources listed). Record initial Kokoro thresholds in `selftest/thresholds.json` (first run + margin, explained in the PR). CI: the Kokoro English short passage runs on every commit (kept under 60 s, not marked `slow`); all Kokoro languages weekly in `cpu-models.yml`.
- **Acceptance:** Kokoro passes; a deliberately broken run (fake adapter emitting noise) fails; the Orchestrator approves the thresholds.
- **Tests:** harness unit tests; the Kokoro checks.

### T04.3 Self-test command and GPU notebook
- **Depends on:** T04.2, T03.8, T03.6, T03.5
- **Size:** M
- **Read:** C3.6, D18
- **Do:** `skald_core/cli.py` with a `selftest` subcommand: `--models` (ids or `all-gpu`), `--catalog <path>` (default: the repo's), `--report <path>`. It installs packs and models exactly as the app does, runs V4 per checkpoint, measures load time, RTF and peak VRAM (reported by the worker from `torch.cuda.max_memory_allocated`), and writes `report.json`, `report.md` and audio samples. `selftest/selftest.ipynb` per C3.6 (GPU runtime metadata, first-cell checks, safety rules, branch parameter; runs `fetch_deps.py` then the self-test; shows the report and audio players). Create `CONTRIBUTING.md` with a "Testing on a GPU" section containing the Open in Colab badge and the Kaggle alternative (T09.6 completes the file). Add a CI check that the committed notebook is valid JSON with all outputs cleared.
- **Acceptance:** the notebook runs end to end on a Colab T4 with Kokoro and the CUDA smoke pack from T03.5 (owner run, report attached); the same command runs locally on CPU with `--models kokoro`.
- **Tests:** CLI unit tests with the fake adapter; the notebook check.

### T04.4 Chatterbox adapter [GPU]
- **Depends on:** T04.3
- **Size:** M
- **Read:** D8, D15, B6
- **Do:** Pack `chatterbox` (`chatterbox-tts` pinned; CPU and CUDA locks). Checkpoints: **Multilingual V3** (`t3_model="v3"`, `language_id`, 23 languages; GPU), **Turbo** (English, paralinguistic tags like `[laugh]`; GPU), **Nano** (English; CPU). Capabilities: cloning from a reference clip; style parameters `exaggeration` (default 0.5) and `cfg_weight` (default 0.5) per upstream guidance. Starter voices for the clone-only checkpoints: short reference clips rendered from Kokoro presets at build time, committed with provenance in `worker/skald_worker/assets/chatterbox/`. The model card states that every output carries Resemble AI's PerTh watermark (D15).
- **Acceptance:** contract suite and V4 for Nano on CPU (`cpu-models.yml`); the owner's GPU self-test report for Multilingual V3 and Turbo, with VRAM, RTF and thresholds recorded.
- **Tests:** contract + V4.

### T04.5 Qwen3-TTS adapter [GPU] [STRONG MODEL]
- **Depends on:** T04.3
- **Size:** M
- **Read:** D8, D16, B6
- **Do:** Pack `qwen3` (`qwen-tts` pinned; CUDA lock; a CPU lock only if measured speed is usable). Checkpoints: 0.6B CustomVoice, 0.6B Base, 1.7B CustomVoice, 1.7B VoiceDesign, 1.7B Base, plus the shared `Qwen3-TTS-Tokenizer-12Hz`. Presets = the 9 CustomVoice speakers; style = `instruct` text (CustomVoice 1.7B); cloning via Base (`ref_text` when a transcript is given, otherwise `x_vector_only_mode=True`); design via VoiceDesign → `design_sample` (freezing per D16 happens in T05.2). Attention implementation `sdpa` (no flash-attn); dtype per B6; map the book language to the model's language names.
- **Acceptance:** contract + V4 in the owner's GPU self-test for every checkpoint; VRAM per checkpoint recorded in the catalog.
- **Tests:** contract + V4 (GPU); unit tests for parameter mapping.

### T04.6 VoxCPM2 adapter [GPU]
- **Depends on:** T04.3
- **Size:** M
- **Read:** D8, D16, B6
- **Do:** Pack `voxcpm2` (`voxcpm` pinned; Python 3.12; CUDA lock). Load with `load_denoiser=False`. Design = a description in parentheses at the start of the text; controllable cloning = `reference_wav_path` plus an optional parenthesized style; "ultimate" cloning when a transcript is provided (`prompt_wav_path` + `prompt_text`). Defaults `cfg_value=2.0`, `inference_timesteps=10` (upstream examples); seed passed through. Output is 48 kHz. Measure CPU speed once and record it; offer a CPU lock only if RTF < 3.
- **Acceptance:** contract + V4 in the owner's GPU self-test; upstream's ~8 GB VRAM figure confirmed or corrected in the catalog.
- **Tests:** contract + V4 (GPU).

### T04.7 Non-commercial model spike [SPIKE] [STRONG MODEL] [REVIEW]
- **Depends on:** T04.3
- **Size:** M
- **Read:** D3, D7, D10, D13
- **Do:** Compare **Fish Audio S2 Pro** and **Breeze TTS 2** (fallback candidate if both fail: XTTS v2 via the Idiap `coqui-tts` fork) on: plain-PyTorch inference in one process on Windows and Linux (no SGLang or vLLM); VRAM in float16 on a 16 GB T4 (if it doesn't fit, test on a rented 24 GB GPU and say so); Hugging Face gating; the exact license terms for weights **and** code (personal local use by end users; whether our app may download it on the user's behalf; attribution); file formats (D13); which languages actually work; stability on long passages; V4 results on the English passages; install size. Recommend one, with the catalog wording for its license badge and acknowledgement dialog. Write `docs/spikes/nc-model.md`.
- **Acceptance:** recommendation reviewed by the Orchestrator, and by the owner for the license reading.
- **Tests:** throwaway notebook or scripts.

### T04.8 Non-commercial model adapter [GPU]
- **Depends on:** T04.7, T03.6
- **Size:** M
- **Read:** `docs/spikes/nc-model.md`, D3, D10
- **Do:** Adapter; pack whose inference code is installed from upstream at a pinned version or commit on the user's machine (never vendored in our repo or installer); catalog entry with `commercial: false`, license URL and acknowledgement text; model card. Expose the model's style features (e.g. Fish's inline `[tags]`) through the parameter schema.
- **Acceptance:** contract + V4 in the owner's GPU self-test; `models.install` refuses without `license.accept`.
- **Tests:** contract + V4 (GPU).

### T04.9 Qwen3 throughput: GPU profile + batched synthesis [GPU]
- **Depends on:** T04.5. Must land before T05.4 and T05.5, which use its grouping rule.
- **Size:** M
- **Read:** D2, B6, B9, C1.3, C3.5
- **Do:** Qwen3-TTS renders at RTF ≈ 2.3 on both a T4 and an L4, so its time goes to per-step overhead rather than GPU work. Two stages, with an Orchestrator decision between them.
  - **Stage A, measure:** check upstream for a newer `qwen-tts`. Add `selftest/bench_qwen3.py`, opt-in and never part of `cli selftest`. For `0.6b-customvoice` and `1.7b-base` it reports: a `torch.profiler` summary of one chunk; wall time, RTF, characters per second and peak VRAM at batch sizes 1, 4, 8 and 16 through qwen-tts's own list inputs; V4 error rates of the batched audio against the existing thresholds; whether the same item and seed give identical audio alone and in a batch; and two worker processes sharing one GPU.
  - **Stage B, if batching wins** (some batch size reaches ≥ 1.5× the batch-1 throughput on the T4 with no error rate over its threshold; otherwise the Orchestrator defines Stage B from the report):
    - B6: optional `worker.synthesize_batch { items: [{ text, language, voice, params, seed, out_path }] }` → `{ results }` in input order. `worker.hello` declares `max_batch` (absent = 1); `worker.load` returns the effective value for the device, from the measured VRAM growth per item and the free VRAM, capped at the best measured size. The base class has a sequential default, so every adapter supports the method. Each file is written atomically; one failing item fails the call and the caller re-runs the items singly.
    - `qwen3`: the real batched path through qwen-tts's list inputs. `WorkerManager.synthesize_batch` keeps the one-in-flight and cancel rules.
    - B9 and C1.3: the cache key is unchanged. For a batching adapter the cached audio is one valid rendering that depends on the batch, not one that can be reproduced from the key. `render.rerender` and QC retries always run alone.
    - Write the grouping rule into T05.4 and T05.5 (same checkpoint, voice spec, style and language, up to `max_batch`, output order unchanged). The planner and executor stay in those tasks.
  - **Not in this task:** `torch.compile` and CUDA graphs, flash-attn, vLLM, streaming, and any reimplementation of generation (D2).
- **Acceptance:** Stage A: the owner's bench report from a T4, and the Orchestrator's choice in Appendix 3. Stage B: contract + V4 in the owner's GPU self-test for all five `qwen3` checkpoints with thresholds unchanged; speed and VRAM per batch size recorded in `docs/models/qwen3.md` (`rtf_reference` in the catalog stays the batch-1 figure).
- **Tests:** unit tests of the bench on CPU. Stage B, in the shared contract suite: a batch of one equals `synthesize` (fake adapter), result order, atomic writes, `max_batch` respected, a raising item fails the call.

---

## D8. Phase 5 — Render pipeline (engine)

### T05.1 Voice library: profiles, presets, cloning, previews
- **Depends on:** T03.8, T01.5, T00.3
- **Size:** M
- **Read:** B6, B9, D15
- **Do:** `voices/library.py`: `VoiceProfile` (id, name, model id, checkpoint id, `VoiceSpec`, style params, calibrated characters per second, created time, consent record for clones). `voices.list` (library + presets of installed checkpoints via `worker.voices`), `voices.create`, `voices.delete`. Clone import: local file only; ffmpeg converts to mono at the adapter's requested rate, trims leading/trailing silence, checks the length is 5–30 s (configurable per adapter) and normalizes loudness; requires `consent: true`. `voices.preview` job renders a sample sentence in the book's language, stores it, and calibrates characters per second (C1.4).
- **Acceptance:** with the fake adapter: preset, blend and clone voices can be created and previewed; a clone without consent is refused.
- **Tests:** ffmpeg conversion on fixture audio; the consent rule; calibration math.

### T05.2 Voice design and freezing
- **Depends on:** T05.1
- **Size:** S
- **Read:** D16
- **Do:** `voices.design` job: description + optional sample text → N candidates (default 3, different seeds) via `worker.design_sample`; the user picks one; `voices.create` stores `{ design_source: { description, seed, checkpoint_id }, spec: clone(reference = chosen sample) }`. The clone runs on the family's cloning checkpoint (Qwen Base; VoxCPM2 itself). If a family can't clone from its own design output, the adapter declares it and the UI warns that the voice may vary.
- **Acceptance:** with the fake adapter: design → pick → frozen profile; rendering the frozen profile twice with the same seed gives the same chunk cache key.
- **Tests:** flow tests.

### T05.3 Voice assignments
- **Depends on:** T05.1, T02.7
- **Size:** S
- **Read:** C1.2 step 6, B9
- **Do:** `assign.get` / `assign.set`: narrator voice (required), optional dialogue voice, per-chapter overrides, per-paragraph overrides; a resolution function giving each chunk its voice. Assignments are frozen into `voices.lock.json` when a render starts.
- **Acceptance:** precedence holds: paragraph override, then chapter override, then dialogue voice, then narrator.
- **Tests:** table-driven.

### T05.4 Render planner and chunk cache
- **Depends on:** T05.3, T03.3, T04.9
- **Size:** S
- **Read:** B9 (cache key), B4.3, D5
- **Do:** `render/plan.py`: build the ordered chunk list for included chapters; compute cache keys; mark cached vs to-do; group work by model family to minimize worker swaps (output order unchanged); within a family, form batches of up to `max_batch` chunks (B6) with the same checkpoint, voice spec, style and language; within a group, fill batches by sorting chunks by text length (output order unchanged), because a short chunk waits for the longest one in its batch; estimate time per tier; pin models in `models.lock.json` (D5). RPC `render.plan`.
- **Acceptance:** changing one lexicon rule marks only chunks containing that word as stale; changing one chapter's voice marks only that chapter as stale.
- **Tests:** invalidation tests; cache keys stable across runs and OSes.

### T05.5 Render executor: queue, resume, pause, quality checks
- **Depends on:** T05.4, T03.8, T01.3
- **Size:** M
- **Read:** C1.3, C1.4, A6
- **Do:** `render/execute.py`: the `render.start` job processes to-do chunks, one planned batch at a time (`worker.synthesize_batch`; if the call fails, its chunks run one at a time): worker synthesis → WAV → QC (C1.4) → on failure retry once, alone, with a new seed → store `cache/chunks/<key>.flac` atomically → update the chunk's status in `renders/<id>/qc.json` (atomically, after every chunk). Pause at chunk boundaries; resume from the stored status after a restart or crash; `render.chunks`; `render.rerender` (always alone, optionally with a new seed). Progress with an ETA from a moving average. Out-of-memory stops the render with a clear message instead of retrying in a loop.
- **Acceptance:** with the fake adapter: killing the core mid-render and restarting resumes without redoing finished chunks; injected silence or clipping triggers a retry, then "needs review".
- **Tests:** resume, pause, QC paths, OOM path.

### T05.6 Chapter assembly: pauses, resampling, loudness
- **Depends on:** T05.5, T00.3
- **Size:** M
- **Read:** C1.5, A6 (robust paths)
- **Do:** `audio/assemble.py`: per chapter, concatenate chunks with the C1.5 pauses (generated silence), resample to 44.1 kHz mono (check whether the LGPL build has `soxr`), run two-pass `loudnorm` to −18 LUFS / −3 dBTP, write `chapters/<nn>.flac`. All ffmpeg calls go through one wrapper that logs the exact command line, captures stderr, maps failures to `ffmpeg_failed`, and works in a fresh temporary folder with short ASCII file names.
- **Acceptance:** measured output loudness (ffmpeg `ebur128` analysis in the test) is within ±1 LU of the target; pauses are within ±20 ms of the defaults.
- **Tests:** synthetic tone chunks; loudness and timing checks.

### T05.7 Export M4B and MP3, render record
- **Depends on:** T05.6
- **Size:** M
- **Read:** C1.5, D15, B9
- **Do:** `export.m4b`: AAC 64 kbit/s mono, chapters (ffmetadata), cover, tags, AI-narration/credit/non-commercial comment; `export.mp3`: one file per chapter with ID3 tags; destination chosen by the app; `render.json` with every C1.5 field; a plain-text credits block (models, licenses, voices) for the Export and About screens.
- **Acceptance:** `ffprobe` reads back the exported M4B with the correct chapter count, titles and durations; tags present; `render.json` validates against its schema.
- **Tests:** ffprobe read-back; schema validation.

### T05.8 Headless CLI — Milestone M1
- **Depends on:** T05.7, T04.1
- **Size:** S
- **Read:** B8
- **Do:** Extend `cli.py` with `import`, `voices`, `render` and `export` subcommands working on a project folder, with `--json` output. Example: `python -m skald_core.cli render --book book.epub --project ./tmp/demo --voice kokoro:af_heart --export out.m4b`. Uses the same functions as the RPC methods (no duplicated logic).
- **Acceptance:** the example renders a public-domain fixture book end to end on CPU on both OSes; resuming after Ctrl+C works.
- **Tests:** CLI smoke test on a short fixture (`slow`).

---

## D9. Phase 6 — App shell

### T06.1 Electron + React + TypeScript scaffold
- **Depends on:** T00.4
- **Size:** M
- **Read:** B1, B2, B3, C5
- **Do:**
  1. Create `app/` with electron-vite (React + TypeScript template), TypeScript `strict`, path aliases (`@renderer`, `@shared`).
  2. Security: `contextIsolation: true`, `sandbox: true`, `nodeIntegration: false`, `webSecurity: true`; a Content-Security-Policy that allows only `self` (plus `data:`/`blob:` where needed for images and audio — document every exception); block new windows and navigation to external URLs (open external links in the OS browser via `shell.openExternal` after an allowlist check).
  3. npm scripts: `dev`, `build`, `lint` (ESLint), `format` (Prettier), `typecheck` (`tsc --noEmit` for main, preload and renderer), `test` (Vitest).
  4. A placeholder window showing "Skald" and the app version.
  5. Fill in the "Run app tests" row of the Quick commands table in `AGENTS.md`.
- **Acceptance:** `npm run dev` opens the window on Windows and Linux; lint, typecheck and test pass; CI app job green.
- **Tests:** one Vitest render test of the placeholder component.

### T06.2 Core process manager (main process)
- **Depends on:** T06.1, T01.3
- **Size:** M
- **Read:** B1, B8
- **Do:** `src/main/core.ts`:
  1. Resolve the core command: dev → `<repo>/core/.venv/(Scripts|bin)/python -m skald_core`; production → the bundled executable under `process.resourcesPath/core/` (finalized in T09.2; keep it in one function).
  2. Pass env: `SKALD_LOG_DIR` (Electron `userData/logs`), `SKALD_DATA_DIR` (userData; dev: `SKALD_DEV_DATA`), `SKALD_STORAGE_DIR` (only when the user chose a custom model storage folder; otherwise core resolves `<storage>` per Decision F1), `SKALD_VENDOR` (dev: repo `vendor/`; production: resources).
  3. Line-buffered stdout reader → JSON parse → route responses by `id` and notifications to subscribers; stderr → log file.
  4. Request API with per-request timeouts (default 30 s for sync methods; jobs return quickly and then use notifications).
  5. Crash handling: on unexpected exit, reject pending requests, emit `core.crashed`, restart once; after a second crash within 60 s, stay down and show the error.
  6. Graceful shutdown on app quit: `system.shutdown`, then kill after 3 s.
  7. `powerSaveBlocker` active while any render job runs, released when none do.
- **Acceptance:** calling `system.info` from main returns versions; killing the core process by hand triggers one restart.
- **Tests:** Vitest with a fake core script (a small Node script that answers JSON-RPC) for routing, timeout and crash/restart; a unit test for the power-save toggling.

### T06.3 Typed RPC bridge and type generation
- **Depends on:** T06.2, T01.4
- **Size:** S
- **Read:** B8, C5 rule 6
- **Do:**
  1. `npm run gen:types`: runs the core schema export (T01.4), then `json-schema-to-typescript` into `src/shared/rpc-types.ts` (header comment: generated, do not edit). Add a CI check that regenerating produces no diff.
  2. A typed method map in `src/shared/rpc-methods.ts` (method name → params type → result type) using the generated types.
  3. Preload exposes `window.skald = { rpc(method, params), onNotification(method, handler) → unsubscribe, openFileDialog(...), saveFileDialog(...), openFolderDialog(...), openExternal(url) }`, with input validation in main and allowlisted IPC channels.
  4. Renderer hooks: `useRpc`, `useJob(jobId)` (tracks progress and status from notifications).
  5. Fill in the "Regenerate TypeScript types" row of the Quick commands table in `AGENTS.md`.
- **Acceptance:** the renderer calls `system.info` with full type checking; a misspelled method name fails `typecheck`.
- **Tests:** unit tests for `useJob` state transitions with mocked notifications.

### T06.4 UI foundation: theme, base components, layout
- **Depends on:** T06.1
- **Size:** M
- **Read:** B10, A6 (accessibility)
- **Do:**
  1. Tailwind with design tokens (colours, spacing, radius, typography) as CSS variables; light and dark themes; follow the OS with a manual override stored in settings.
  2. Base components (Radix-based, in `src/renderer/components/ui/`): Button, IconButton, Input, Textarea, NumberInput (unit suffix, min/max/step), Select, Checkbox, Switch, Slider, Tabs, Dialog, Tooltip, Toast, Badge, Table primitives, EmptyState, Spinner, ProgressBar.
  3. Workspace layout per B10: step navigation on the left with status badges, main area, resizable inspector on the right, collapsible Jobs drawer at the bottom, and a **Models** button in the top bar. Routing between Home and Workspace.
  4. Visible keyboard focus; every interactive component reachable by keyboard.
- **Acceptance:** a dev-only "kitchen sink" route shows every component in both themes; the layout has no overflow at 1280×720.
- **Tests:** render tests for components with interactive behaviour (Dialog, NumberInput clamping, Slider keyboard control).

### T06.5 Audio player and safe media protocol
- **Depends on:** T06.4
- **Size:** S
- **Read:** A6 (accessibility), B9
- **Do:** Register a custom protocol `skald-media://` in main that serves only files under the open project folder, `<userData>/voices/` and the preview cache (path allowlist, no `..`, read-only). `AudioPlayer` component (play/pause, seek, speed, keyboard shortcuts, accessible labels) and a compact `PlayButton`.
- **Acceptance:** plays chunk and preview files; requests outside the allowlist are refused.
- **Tests:** protocol path tests; player render tests.

### T06.6 End-to-end test harness
- **Depends on:** T06.3
- **Size:** S
- **Read:** C3.1
- **Do:** Playwright configured to launch the dev build of Electron with the real core; a smoke test: the app opens and a temporary debug panel (or About) shows `system.info` versions. `npm run test:e2e`. CI job on `windows-latest` and on Linux with `xvfb-run`.
- **Acceptance:** the smoke test passes in CI on Windows and Linux.
- **Tests:** the smoke test.

---

## D10. Phase 7 — Workflow UI

Every UI task includes loading, empty and error states; keyboard access; both themes; a screenshot in the handoff; and a short manual check by the owner on Windows (the Orchestrator writes the steps).

### T07.1 Home screen and projects
- **Depends on:** T06.3, T06.4, T02.7
- **Size:** M
- **Read:** B9, B10
- **Do:** Home with New audiobook (file picker for EPUB/TXT/MD + project folder → `project.create` + `book.import` with progress), Open, Recent (stored in `userData/recent.json`, max 10, missing ones removed), Try a sample (a bundled short public-domain story). Opening a project moves to the Workspace with a Zustand project store.
- **Acceptance:** create, close and reopen from Recent works; the sample opens at the Book step.
- **Tests:** store tests; e2e: create a project.

### T07.2 Models screen (Upscayl-style picker)
- **Depends on:** T06.3, T06.4, T03.2, T03.3, T03.6
- **Size:** M
- **Read:** B4, B10, D3
- **Do:** Grid of model cards per B10; filter by the book's language; a details drawer (checkpoints, languages, parameters, watermark note, model card text, license link); Install with pack and file progress in the Jobs drawer; a **non-commercial acknowledgement dialog** (license name and link, plain-language "You may use audio from this model for personal, non-commercial purposes only", checkbox, Accept → `license.accept`); for GPU packs, a line before install saying that NVIDIA's CUDA libraries are downloaded under NVIDIA's licence (B5); Remove with confirmation; incompatible entries greyed out with the reason; fit rating with an explanation tooltip.
- **Acceptance:** Kokoro shows as installed; installing a fake non-commercial model in dev requires acceptance; a "Not supported" model explains why.
- **Tests:** component tests with mocked RPC.

### T07.3 Model updates and retired models
- **Depends on:** T07.2
- **Size:** S
- **Read:** B4.1, D4, D5
- **Do:** A top-bar badge when `update_available`; an update card with size and changelog line; Update installs the new revision and explains that existing projects keep their version ("Projects using the old version: …" with a "Switch this project" action that warns the voice may change); retired models labelled; "Free up space" lists unpinned old revisions.
- **Acceptance:** with a fake catalog revision bump: the badge appears, the update installs, and the open project still renders with its pinned revision.
- **Tests:** component tests.

### T07.4 Book view
- **Depends on:** T07.1, T06.5
- **Size:** M
- **Read:** C1.1, C1.2, B10
- **Do:** Chapter list with include/skip toggles and suggested-skip badges; paragraph view (virtualized) with inline editing, "play from here" preview with the narrator voice, language selector, word and character counts, unbalanced-quote flags.
- **Acceptance:** skips and edits persist and update the `render.plan` counts.
- **Tests:** component tests.

### T07.5 Voices: library, presets, cloning
- **Depends on:** T06.5, T05.1
- **Size:** M
- **Read:** D15, B10
- **Do:** Voice library grid with play buttons; Presets tab (by installed model, filterable by language and gender where provided); blend editor where supported; style sliders generated from the adapter's parameter schema (ranges and defaults); Clone tab: choose a local file, trim preview, optional transcript, **consent checkbox** (required), create. Rename and delete voices.
- **Acceptance:** create a preset voice and a cloned voice (fake adapter in dev) and preview both.
- **Tests:** component tests; consent required.

### T07.6 Voice design UI
- **Depends on:** T07.5, T05.2
- **Size:** S
- **Read:** D16
- **Do:** Design tab: description field with examples, model picker (installed design-capable models), Generate (3 candidates with players), pick one → name it → saved as a frozen voice; a short explanation of why designs are frozen.
- **Acceptance:** the fake-adapter flow works; the tab is disabled with an explanation when no design-capable model is installed.
- **Tests:** component tests.

### T07.7 Assignments and pronunciation lexicon UI
- **Depends on:** T07.4, T05.3, T02.7
- **Size:** M
- **Read:** C1.2, B10
- **Do:** Assignment panel (narrator, dialogue-voice toggle, per-chapter overrides in the chapter list, per-paragraph overrides from the paragraph context menu); lexicon editor (word, replacement, case-sensitive, whole-word; match counts; "preview this rule" plays a sentence containing the word).
- **Acceptance:** overrides show in the Book view; a rule's preview plays the respelled word.
- **Tests:** component tests.

### T07.8 Render screen
- **Depends on:** T07.7, T05.5
- **Size:** M
- **Read:** C1.4, B10
- **Do:** Plan summary (chunks cached / to do, estimated time per installed tier), Start / Pause / Resume, progress and ETA, current position, virtualized chunk table (status, QC result, play, re-render, re-render with a new seed), "Needs review" filter, sleep-prevention notice.
- **Acceptance:** render a short book with Kokoro; pause and resume; close and reopen the app mid-render and resume.
- **Tests:** component tests with mocked notifications.

### T07.9 Export dialog
- **Depends on:** T07.8, T05.7
- **Size:** S
- **Read:** C1.5
- **Do:** M4B (title, author, narrator credit, cover from the book or a chosen image) and/or MP3 per chapter; destination folder; credits preview; non-commercial notice when relevant; "Show in folder" on success.
- **Acceptance:** exports to a folder with spaces and non-ASCII characters in its path.
- **Tests:** component tests.

### T07.10 Settings and About
- **Depends on:** T06.4, T06.3
- **Size:** S
- **Read:** A6, B9
- **Do:** Settings (persisted in `userData/settings.json`): theme, model storage folder (moving it, with a size warning: move `models/`; move `uv-cache/` — rename on the same volume, otherwise copy then delete; move (or re-copy) `python/`; delete the packs and rebuild them offline from their locks; run B5 step 4 on each; never move pack folders across volumes — see `docs/spikes/engine-packs.md` section 3.9; warn when the folder's path is too long for packs on Windows, B5), CPU threads, preferred GPU, idle unload time, default pauses (advanced), open logs folder. About: versions (`system.info`), app license, third-party notices, model licenses, repository link, how to cite.
- **Acceptance:** settings persist across restarts and take effect.
- **Tests:** settings store tests.

### T07.11 Error handling UX
- **Depends on:** T07.8
- **Size:** S
- **Read:** B8 (error kinds)
- **Do:** Map every `SkaldError.kind` to a friendly title, explanation and suggested action (`src/renderer/errors/messages.ts`), with specific help for `epub_drm`, `out_of_memory`, `not_enough_disk`, `pack_install_failed` (Retry and Open logs) and `license_not_accepted`. A global React error boundary with "Copy details" and "Open logs"; a core-crash banner with Restart; network errors explain the offline state. A test that every error kind declared in the core (exported from the schemas) has a message.
- **Acceptance:** forcing each of the listed errors shows a helpful message.
- **Tests:** error-kind coverage test; error boundary render test.

### T07.12 Full-flow end-to-end test — Milestone M2
- **Depends on:** T07.1–T07.11, T06.6
- **Size:** S
- **Read:** —
- **Do:** Playwright: sample project → skip one chapter → add a lexicon rule → pick a Kokoro voice → render → export M4B and MP3 to a temporary folder with a space and a non-ASCII character in its name → files exist and `ffprobe` shows the expected chapter count.
- **Acceptance:** passes on Windows CI.
- **Tests:** the e2e test.

---

## D11. Phase 8 — Verification

### T08.1 Long-book soak test
- **Depends on:** T05.8
- **Size:** S
- **Read:** A6
- **Do:** `scripts/soak.py`: render a full-length public-domain novel with Kokoro on CPU through the CLI; sample memory every 30 s; kill the process at a random point twice and resume; record total time, characters per second, peak memory, disk used and QC failure count. Run on the owner's laptop (Windows) and in a cloud session (Linux); write `docs/verification/soak-<date>.md`.
- **Acceptance:** memory shows no growth trend beyond 10 %; resumes complete without redoing chunks; report written.
- **Tests:** —

### T08.2 Release-candidate GPU self-test [GPU] [REVIEW]
- **Depends on:** T04.4, T04.5, T04.6, T04.8
- **Size:** S
- **Read:** C3.6
- **Do:** The owner runs the notebook on `master` with `MODELS = "all-gpu"` (T4; a rented GPU for any model that doesn't fit). A Builder turns the reports into `docs/verification/gpu-selftest-<date>.md` and updates the catalog's `hardware` blocks and the model cards with the measured VRAM and RTF, via a normal PR.
- **Acceptance:** every active GPU checkpoint passes its thresholds; the catalog numbers match the report.
- **Tests:** —

### T08.3 Listening review checklist and first review [REVIEW] — Milestone M3
- **Depends on:** T08.1, T08.2, T07.12
- **Size:** S
- **Read:** C1, C3
- **Do:** `docs/verification/listening-checklist.md`, per active model: numbers and abbreviations, names, dialogue switching, long sentences, chapter transitions, consistency of a frozen designed voice across 3 chapters, clone similarity (the owner's own voice, with consent), loudness consistency between chapters; plus links to the soak and GPU reports. Generate the review set with the CLI; leave sign-off lines.
- **Acceptance:** checklist completed and signed off by the owner.
- **Tests:** —

---

## D12. Phase 9 — Packaging and release

### T09.1 Freeze the core with PyInstaller [SPIKE] [STRONG MODEL]
- **Depends on:** T05.8
- **Size:** M
- **Read:** B2, D6, Appendix 3 G-K1…G-K6
- **Do:** `core/skald-core.spec` (one-folder mode) and creates `core/requirements.lock`, bundling lxml, onnxruntime, misaki and its data (plus `spacy==3.8.21` and `en_core_web_sm 3.8.0`), num2words collected as plain .py files outside the PYZ archive so it stays replaceable (G-K5; the smoke test checks those files are present), pysbd, soundfile/libsndfile, and the espeak-ng executable with its data (on Windows also libespeak-ng.dll and the three Microsoft VC143 CRT DLLs `msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll` version `14.44.35112` placed next to espeak-ng.exe; G-K3). Never kokoro-onnx (G-K1); the `--worker kokoro` mode works from the frozen executable; exclude skald_core.verify's dev-only dependencies (faster_whisper, av, ctranslate2, tokenizers, huggingface_hub) from the frozen core; the smoke test checks they are absent. Build on Windows and Linux in CI; smoke test: `--version`, `system.info`, render the bundled sample story with Kokoro, export M4B. Measure size. If freezing fails or is fragile, evaluate shipping the core as python-build-standalone + a venv (both are already bundled) and record the decision in `docs/spikes/core-packaging.md`.
- **Acceptance:** the frozen core passes the smoke test on both OSes; size recorded.
- **Tests:** CI smoke step.

### T09.2 electron-builder configuration and production paths
- **Depends on:** T09.1, T06.2
- **Size:** S
- **Read:** D20, D26
- **Do:** `electron-builder.yml`: appId `io.github.<owner>.skald`, productName `Skald`; `extraResources`: frozen core → `core/`, `vendor/ffmpeg`, `vendor/uv`, `vendor/python` (python-build-standalone), the `skald_worker` wheel, Kokoro model files, the fallback catalog and the sample story; Windows target NSIS (per-user install, no admin, desktop and Start menu shortcuts, uninstaller); Linux targets AppImage and deb; placeholder icon in `app/build/`. Update production path resolution in `core.ts`. Exclude dev files. Check the installer is under 600 MB.
- **Acceptance:** installers build; the installed app renders the sample offline.
- **Tests:** covered by T09.5.

### T09.3 Release workflow
- **Depends on:** T09.2
- **Size:** M
- **Read:** D20
- **Do:** `.github/workflows/release.yml` triggered by tags `v*`: matrix `windows-latest` + `ubuntu-latest`; set up Python and Node; run setup and `fetch_deps.py`; build the worker wheel and the frozen core; build the Electron app; run the packaged-app smoke test (T09.5); run `catalog.validate --release --network` and fail if fewer than 3 compatible active models; compute `SHA256SUMS.txt`; create a **draft** GitHub Release with the installer, AppImage, deb and checksums. The version comes from the tag and must match `app/package.json`, the core and the worker (fail otherwise).
- **Acceptance:** pushing a test tag (e.g. `v0.0.1-test`) creates a draft release with all artifacts.
- **Tests:** the workflow run.

### T09.4 Third-party and model notices
- **Depends on:** T09.1
- **Size:** S
- **Read:** D10, D12, Appendix 3 G-K3, G-K5
- **Do:** `scripts/gen_notices.py`: collect licenses of bundled Python packages (from the core build venv's package metadata), npm production dependencies (`package.json` license fields and license files), ffmpeg (LGPL text, build configuration and source link), uv, python-build-standalone and the Kokoro weights, a note that GPU packs download NVIDIA's CUDA libraries under NVIDIA's own terms (with the link; not redistributed by us), plus any GPL executable shipped per T03.9 (with its source offer): espeak-ng 1.52.0 (GPL-3.0-or-later text plus a link to our mirrored source tarball; plus the three bundled Windows VC143 CRT DLLs `msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`, `14.44.35112`, Microsoft Visual C++ Redistributable terms), num2words (LGPL-2.1 text plus a source link), the MIT notice for kokoro-onnx (the mirrored runner) and the Apache-2.0 notice for misaki (the copied E2M table); write `THIRD_PARTY_NOTICES.md`; fail on GPL, AGPL or unknown licenses for **in-process** components (print the package). Generate `MODEL_LICENSES.md` from the catalog (each model, license, commercial flag, link). Ship both inside the app (About) and with releases.
- **Acceptance:** notices generated; no forbidden licenses.
- **Tests:** CI step runs the script.

### T09.5 Packaged-app smoke test on CI
- **Depends on:** T09.2, T06.6
- **Size:** S
- **Read:** —
- **Do:** Playwright test that launches the **packaged** app (unpacked directory output) on Windows and Linux: About shows versions; open the sample; render with Kokoro; export M4B — with the HTTP helper set to refuse all requests (an env flag), to prove offline operation.
- **Acceptance:** passes in the release workflow.
- **Tests:** the smoke test.

### T09.6 README, CONTRIBUTING (with Colab button), CITATION.cff
- **Depends on:** T07.12
- **Size:** S
- **Read:** A2, D15, D18–D20
- **Do:** User-facing `README.md`: what Skald is, screenshots (from the T07 handoffs), download links, install steps for Windows (including the SmartScreen "More info → Run anyway" note while unsigned) and Linux (AppImage: make executable and run; deb: `sudo apt install ./file.deb`), a 5-minute quickstart with the sample, how to choose a model, licenses in plain words, voice-cloning consent, supported platforms (Windows primary, Linux, macOS not yet), how to report issues. Complete `CONTRIBUTING.md` (prerequisites from C4, setup script, `AGENTS.md` pointer, the "Testing on a GPU" section from T04.3). `CITATION.cff` for the software.
- **Acceptance:** the owner can follow the README on a clean Windows machine.
- **Tests:** —

### T09.7 SignPath code signing [REVIEW]
- **Depends on:** T09.3, repository public
- **Size:** S
- **Read:** D20
- **Do:** Prepare the SignPath Foundation application (project description, repository link, build process description) for the owner to submit. After approval, add SignPath's GitHub Action to the release workflow to sign the Windows installer and executables; add `docs/code-signing.md` (the code signing policy page SignPath requires, including the "Free code signing provided by SignPath.io, certificate by SignPath Foundation" credit and the project roles) and link it from the README.
- **Acceptance:** a draft release's Windows installer shows "SignPath Foundation" as the signer.
- **Tests:** verify the signature on the CI runner (`Get-AuthenticodeSignature`).

### T09.8 Release checklist and v0.1.0 — Milestone M4
- **Depends on:** T08.3, T09.3–T09.6
- **Size:** S
- **Read:** C3.1 (release gate)
- **Do:** `docs/release-checklist.md`: versions bumped, CI green, catalog `--release` check passed, GPU self-test reports current, listening review signed, notices regenerated, README screenshots current, draft release tested on a clean Windows PC and a Linux machine, release notes written. Walk through it for v0.1.0 and publish.
- **Acceptance:** v0.1.0 is public on GitHub Releases.
- **Tests:** —

---

## D13. Phase 10 — Backlog (not yet broken into tasks)

Ordered roughly by expected value. Each needs a short design note before tasks are written.

1. **macOS build** (Apple Silicon; most packs need an MPS or CPU lock; Kokoro works via ONNX).
2. **AMD/Intel GPU acceleration** — ONNX Runtime DirectML/WebGPU for Kokoro; VoxCPM2 GGUF via llama.cpp-omni or VoxCPM.cpp (CPU/CUDA/Vulkan), which would also give VoxCPM2 a usable CPU tier.
3. **More import formats** — PDF (text layer), DOCX, MOBI/AZW3 (license-checked libraries only).
4. **Character voices** — automatic speaker attribution for dialogue (probably a small local LLM), one voice per character.
5. **Read-along** — word timestamps and EPUB 3 Media Overlays or subtitles.
6. **In-app quality check** with a small Whisper model (optional download).
7. **Batch conversion** of a folder of books.
8. **"Render on Colab" notebook for users** without a GPU, using the headless CLI.
9. **Voxtral TTS / Higgs Audio** if Windows-native single-process inference appears (D7).
10. **Phoneme-level lexicon** for Kokoro.
11. **Signed catalog** (e.g. a minisign signature checked by the app, key held by the owner).
12. **ModelScope mirror** for users who can't reach Hugging Face.
13. **Parallel rendering** across GPU and CPU workers.
14. **Project website and own domain** (then change the app ID, D26).

---

## Appendix 1 — Glossary

- **TTS:** text-to-speech.
- **Model family / checkpoint / revision:** "Qwen3-TTS" (family) → "1.7B VoiceDesign" (checkpoint) → one pinned upstream commit (revision).
- **Adapter:** our small module that drives one model family through its official package.
- **Engine pack:** the Python environment a family's worker runs in (B5).
- **Worker:** the process that loads a model and synthesizes chunks (B6).
- **Chunk:** the unit of text sent to a model in one call (a few sentences).
- **RTF (real-time factor):** generation time ÷ audio duration. RTF 0.5 = twice as fast as real time.
- **G2P:** grapheme-to-phoneme — turning spelling into pronunciation symbols.
- **Voice design / cloning:** creating a voice from a text description / from a reference recording.
- **M4B:** an MP4 audio file with chapters, the usual audiobook format.
- **LUFS:** loudness units relative to full scale; how loud audio sounds on average.
- **WER / CER:** word / character error rate of a transcript against the original text.
- **Non-commercial (NC) license:** the model and its output may be used only for personal, non-commercial purposes.
- **Spike:** a short investigation whose output is a findings document, not product code.

## Appendix 2 — Prompt templates

**Build a task**
> Read `AGENTS.md`, then read `SPEC.md` Parts A–C and task **TXX.Y** in Part D. Implement only that task. Follow its acceptance criteria and run its tests. If anything in the spec is ambiguous or seems wrong, stop and ask instead of guessing. When finished, tick the task in the Part D task index and give me a short summary of what changed, what you tested, and anything you were unsure about.

**Review a finished task** (use a fresh session, ideally a different model)
> Read `AGENTS.md`, `SPEC.md` Parts A–C and task **TXX.Y**. Review the changes in the latest commit(s) for this task against its acceptance criteria, the defaults in C1, the decisions in A5 and the agent rules in C5. Run the task's tests. List concrete problems with file and line references, ordered by severity. Do not fix anything.

**Fix a failing test without cheating**
> Test `<name>` fails. Find the root cause. You may not change golden files, intelligibility thresholds, catalog checksums or test expectations unless you can show the expectation itself is wrong — in that case stop and explain instead of changing it.

**Clean up before abandoning the project**
> Read `CLEANUP.md`. Walk me through removing everything it lists, one step at a time, starting with the project folder and the app's data folder.

## Appendix 3 — Clarifications log

Answers from the Orchestrator (or owner) that clarify or change this spec are recorded here by the Builder in the same PR, newest last. Decisions that change Part A are also added to the decision log.

| Date | Task | Question | Answer | Decided by |
|---|---|---|---|---|
| 2026-11-12 | — | Is the spec approved, and which branch is the default? | Spec v1.0 is approved as written. The default branch is `master` (not renamed to `main`); `SPEC.md`, `AGENTS.md` and `CLAUDE.md` were updated to say `master`. | Owner |
| 2026-11-12 | T00.1 | What does "tree matches B3" mean for T00.1? | Create every B3 directory (with `.gitkeep` where empty), but only the files T00.1's Do list names. Files owned by later tasks are not created now: `catalog/catalog.json`, `catalog/catalog.schema.json`, `scripts/*` (setup, dev-env, deps.lock.json, fetch_deps.py, make_locks.py), `core/` and `worker/` `pyproject.toml`, `selftest/selftest.ipynb`, `selftest/thresholds.json`, `.github/workflows/*.yml`, `CONTRIBUTING.md`, `CITATION.cff`, `THIRD_PARTY_NOTICES.md`, `MODEL_LICENSES.md`, `.npmrc`. `vendor/` and `.cache/` are gitignored, so they are not committed. | Orchestrator |
| 2026-11-12 | T00.1 | Which LICENSE text exactly? | The official text from https://www.apache.org/licenses/LICENSE-2.0.txt, byte-for-byte, except that the appendix placeholder line `Copyright [yyyy] [name of copyright owner]` is replaced by `Copyright 2026 Skald contributors`. | Orchestrator |
| 2026-11-12 | T00.2 | Should the repo ship an `.npmrc` to keep npm's cache in `.cache/npm`? | No. npm reads a project `.npmrc` only from the nearest folder with `package.json`, and a relative `cache=` path resolves against the current directory (from the repo root with `--prefix app` it lands outside the repo); no `.npmrc`-only form avoids that. The `npm_config_cache` variable exported by `scripts/dev-env.*` is the only mechanism: source dev-env before any npm command (the setup scripts do). `.npmrc` was removed from B3 and C4.2. | Orchestrator |
| 2026-11-12 | T00.2 | Which Python executable should `scripts/setup.ps1` use on Windows? | On Windows, `setup.ps1` accepts Python 3.12 found as `python` or through the `py -3.12` launcher, and uses whichever it found to create `core/.venv`. | Orchestrator |
| 2026-11-12 | T00.3 | Which test framework should `scripts/tests/test_fetch_deps.py` use before T01.1 adds pytest? | Use the standard library's `unittest` (`TestCase` classes and `unittest.mock` for patched downloads), so it runs with `python -m unittest discover -s scripts/tests` today and under `pytest` later (and in T00.4 CI). | Orchestrator |
| 2026-11-12 | T00.3 | Which license applies to the pinned BtbN/FFmpeg-Builds `lgpl` build (`--enable-version3`)? | The pinned BtbN/FFmpeg-Builds lgpl build is configured with `--enable-version3`, so its license is `LGPL-3.0-or-later`. Allowed: ffmpeg runs only as a separate executable (D10, D12); the notices (T09.4) must ship the LGPL-3.0 text and the source link. The BtbN project now lives at `github.com/FFmpeg-Builds/FFmpeg-Builds` (same project, moved to an organisation). | Orchestrator |
| 2026-11-12 | T00.3 | What must the `deps-v1` mirror release include for license compliance and reproducibility? | The `deps-v1` mirror release carries a description with each tool's licence and source location (by commit SHA), `uv`'s MIT notice, and attaches the FFmpeg source and FFmpeg-Builds build-script snapshots for the mirrored commit, so the LGPL-3.0 source stays available after upstream deletes its builds. | Orchestrator |
| 2026-11-12 | T00.3 | What extra fields does `scripts/deps.lock.json` carry beyond the basic archive metadata? | `scripts/deps.lock.json` includes `"bin"` (path of the tool's executable inside the extracted archive) and `"version_args"` (arguments that print its version). | Orchestrator |
| 2026-11-13 | T00.3 | [REVIEW] sign-off | `scripts/deps.lock.json` approved on 2026-11-13. All 6 SHA-256 values verified from the source URLs by the Orchestrator and against upstream checksum files by the Reviewer. The owner created the `deps-v1` mirror release on 2026-11-13 (Pre-release, 8 assets per `docs/spikes/deps-mirror.md`); the Orchestrator verified every asset's name and SHA-256 from the mirror. | Orchestrator |
| 2026-11-13 | — | How should PRs be merged into `master`? | PRs are merged with a normal merge ("Create a merge commit"), not squash. Updated `CLAUDE.md`. | Owner |
| 2026-11-13 | T00.4 | Should CI run `scripts/tests` and lint `scripts/`? | Every CI run also runs `python -m unittest discover -s scripts/tests -v` with the venv Python on both OSes, even while `core/` is missing. CI does not lint `scripts/`. | Orchestrator |
| 2026-11-13 | T00.4 | Which shell and how many setup runs should CI use on Windows vs Linux? | On `windows-latest`, run `scripts/setup.ps1` twice under Windows PowerShell 5.1 (`shell: powershell`, not `pwsh`) to prove idempotence and that `fetch_deps.py` is a no-op on the second run. On `ubuntu-latest`, run `scripts/setup.sh` once. | Orchestrator |
| 2026-11-13 | T00.4 | How should CI cache pip, uv, and `vendor/`? | Cache `.cache/pip`, `.cache/uv`, and `vendor/` with `actions/cache`, keyed on the lockfiles/manifests that exist (`scripts/deps.lock.json` now; `core/pyproject.toml`, `worker/pyproject.toml`, `app/package-lock.json` when present via `hashFiles`). Do not use `setup-python`'s built-in `cache: pip`. | Orchestrator |
| 2026-11-13 | T00.4 | How should `concurrency.group` be keyed? | Include `github.event_name` as well as the branch so `push` and `pull_request` runs for the same branch do not cancel each other; only superseded runs of the same kind are cancelled. | Orchestrator |
| 2026-11-13 | T00.4 | What workflow permissions and actions are allowed? | `permissions: contents: read` at workflow level; only official `actions/*` actions. | Orchestrator |
| 2026-11-12 | T01.1 | How is the "CI core job green on both OSes" criterion handled while T00.4 is built in parallel? | CI doesn't exist yet in T01.1. Instead: (1) run `ruff`, `ruff format --check`, `mypy`, and `pytest` locally on Linux; (2) prove every runtime and dev pin installs from wheels on Windows with `pip download --only-binary=:all: --platform win_amd64 --python-version 3.12 --no-deps`. The CI criterion is then met by whichever of T01.1 and T00.4 merges second: its CI run must show the `core` job green (not skipped) on `windows-latest` and `ubuntu-latest`. | Orchestrator |
| 2026-11-12 | T01.1 | Should T01.1 create `core/requirements.lock` (listed in B3)? | No. B3 lists `core/requirements.lock`, but no task's Do list creates it. Do not create it in T01.1; its owner task is decided later. | Orchestrator |
| 2026-11-13 | T01.1 | What is the license of `soundfile`'s bundled native library? | soundfile's wheels bundle libsndfile, which is LGPL-2.1 (with LGPL components such as libmp3lame). Allowed under D10: it is loaded dynamically, not GPL/AGPL. T09.1/T09.4 must ship libsndfile's licence text and a source link; package metadata alone reports only BSD-3. | Orchestrator |
| 2026-11-13 | T01.2 | Does the JSON-RPC server support batch requests or notifications? | No JSON-RPC batch support (the app never sends batches): a JSON array gets one -32600 Invalid Request response with id null. Requests without an `id` are notifications and get no response, per JSON-RPC 2.0. Params are by-name objects only; an array gets -32602. | Orchestrator |
| 2026-11-13 | T01.2 | What encoding and line endings does the JSON-RPC stdio server use on all OSes? | The server reads stdin and writes stdout as UTF-8 with "\n" line endings on every OS, regardless of locale (Windows text mode would otherwise write "\r\n" and use the system code page). Tested with a non-ASCII string round-trip in the subprocess test. | Orchestrator |
| 2026-11-13 | T01.2 | What `data` shape do protocol errors carry? | Every error object carries `data: { "kind", "details", "hint" }` (`details` and `hint` may be `null`). Protocol errors `-32700`, `-32600`, `-32601`, `-32602` and `-32603` use `kind: "internal"` (they mean a bug in the caller or the core, not a user situation); `-32602` puts the Pydantic error details in `details`. Application errors (`-32000`) keep their `SkaldError` kind. T01.4's `SkaldErrorData` will follow this. | Orchestrator |
| 2026-11-13 | T01.2 | How should child processes handle stdout? | Subprocesses launched by the core or by workers never inherit stdout: always pass `stdout=` explicitly (a pipe, `DEVNULL`, or `stderr`). Replacing `sys.stdout` only catches Python `print()`; `os.write(1, …)`, `sys.__stdout__` and inheriting child processes still reach the real stream. Whether workers also need an fd-level redirect is evaluated in T03.7. | Orchestrator |
| 2026-11-13 | T02.1 | Which format do the synthetic EPUB fixture definitions use? | Fixture definitions are TOML files (`core/tests/data/epub_defs/*.toml`), read with the standard library's `tomllib`, not YAML, because `make_epubs.py` must be standard-library only and Python has no stdlib YAML parser. Wherever `SPEC.md` says the fixtures' "YAML" (C3.2, T02.1, T02.2, T02.3, T02.8), it means these TOML files. | Orchestrator |
| 2026-11-13 | T02.1 | How do generated EPUBs guarantee byte-identical regeneration across OSes and zlib builds? | Generated EPUBs store every entry uncompressed (`ZIP_STORED`, which EPUB allows), with fixed timestamps (`2026-01-01 00:00:00`), fixed `ZipInfo` metadata, and a fixed entry order (`mimetype` first with no extra field), so regeneration is byte-identical on Windows and Linux. | Orchestrator |
| 2026-11-13 | T02.1 | D1: How should malformed content XHTML vs malformed structural files be handled on import? | A content XHTML file that is not well-formed is re-parsed with lxml `XMLParser(recover=True)` keeping the C1.1 step 7 flags (`resolve_entities=False`, `no_network=True`, `load_dtd=False`); the book still imports and logs a warning naming the file. Malformed structural files (`container.xml`, OPF, nav, NCX) fail with `epub_invalid`. | Orchestrator |
| 2026-11-13 | T02.1 | D2: How is the C1.1 rule-4 "characters of text" count defined? | Unicode code-point length (`len`) of the item's `<body>` text content, with `<script>`/`<style>` excluded, headings included, whitespace runs collapsed to one space, then stripped (`>= 200` is not skipped; `<= 199` triggers `"short"`). For a file split at an anchor, count per resulting chapter. Independent of paragraph extraction. | Orchestrator |
| 2026-11-13 | T02.1 | D3: How are `skip_reasons` structured when multiple rule-4 reasons apply? | `skip_reasons` is cumulative: list every applicable reason in the fixed order `cover`, `toc`, `copyright-page`, `index`, `short`. | Orchestrator |
| 2026-11-13 | T02.1 | D4: Is `linear="no"` a rule-4 suggested skip? | No. `linear="no"` belongs to rule 2 (excluded from the reading order by default), not a rule-4 suggested skip; `skip_reasons` does not include `"non-linear"`. | Orchestrator |
| 2026-11-14 | T03.4 | [REVIEW] gate: how are pack locks generated and checked? (G1, G5) | With `uv pip compile … --torch-backend <cpu\|cu126> --exclude-newer … --emit-index-annotation` (full command in B5), not a hand-pinned index URL. PyTorch-index packages are pinned exactly in `requirements.in`; the backend is recorded in each lock's header; `make_locks.py` fails on a package outside the allowlist (`torch`, `triton`) coming from a PyTorch index or on `torch` from PyPI; `--check` fails CI on drift. `<lockhash8>` is taken over the lock's bytes with CRLF converted to LF, and T03.5 adds the `eol=lf` rule to `.gitattributes`. B5 and T03.5 updated. | Orchestrator |
| 2026-11-14 | T03.4 | [REVIEW] gate: how does the core install a pack? (G2, G3, G4, G9) | `uv venv --relocatable --no-project`; `uv pip sync --require-hashes --no-build --torch-backend <backend>`; the worker wheel installed with `--offline --no-index --no-deps` after every sync, with the worker's dependencies in each pack's lock. Every `uv` call gets the fixed environment now listed in B5 (other `UV_*` variables removed, proxy and `SSL_CERT_FILE` variables kept). Other Python versions per pack are not implemented until a pack needs one. | Orchestrator |
| 2026-11-14 | T03.4 | [REVIEW] gate: where do models, packs and the uv cache live? (G3, G8) | In the model storage folder `<storage>`, which defaults to the platform's local data folder (Windows `%LOCALAPPDATA%\Skald`, Linux `$XDG_DATA_HOME/Skald`), not Electron `userData`. The bundled Python is copied once to `<storage>/python/<pbs-version>/` and packs are created from the copy. On Windows a pack folder path over 150 characters is refused and pack folder names are at most 40 characters; step 4 stays the real gate. B5 and B9 updated. | Orchestrator |
| 2026-11-14 | T03.4 | [REVIEW] gate: what do Remove and a storage-folder move do? (G6, G11) | Remove deletes the pack folder and runs `uv cache clean` only when no pack remains (`uv cache prune` frees nothing); with packs remaining, Settings "Free up space" warns first; T03.5 tries per-package `uv cache clean`. Moving the storage folder moves models and the cache, then rebuilds the packs offline; pack folders are never moved across volumes. B5 and T07.10 updated. | Orchestrator |
| 2026-11-14 | T03.4 | [REVIEW] gate: which hosts do pack installs use? (G7) | `pypi.org`, `files.pythonhosted.org`, `download.pytorch.org` and `download-r2.pytorch.org` (PyTorch's wheel files). B5, C2 and Appendix 4 updated. | Orchestrator |
| 2026-11-14 | T03.4 | [REVIEW] gate: what else must T03.5 cover? (G10, G13, G14) | `make_locks.py --check`; fake-`uv` tests for the B5 environment, the allowlist failure, a lock-hash mismatch and a failing step 4 after a successful sync; the free-disk figure from a measured install × 1.2; smoke packs on `torch==2.14.1` with `cpu`/`cu126`; the copied base Python; clean-only-when-empty; a note that PowerShell 5.1 treats redirected native stderr as an error; the cu126 minimum NVIDIA driver recorded in pack metadata from NVIDIA's CUDA 12.6 release notes. T03.5 updated. | Orchestrator |
| 2026-11-14 | T03.4 | How are NVIDIA's proprietary CUDA libraries in GPU packs handled? (G12) | The GPU-pack install screen says NVIDIA's CUDA libraries are downloaded under NVIDIA's licence. Pack wheels are never mirrored or redistributed by us: not in `deps-v*`, installers, test fixtures or notebook artefacts. The third-party notices mention NVIDIA's terms for GPU packs. B5, T07.2 and T09.4 updated. | Owner |
| 2026-11-14 | T03.4 | Which GPU generations may the catalog promise? | The catalog must not promise Pascal (`sm_61`) support until it has been confirmed on a real card (the Linux cu126 build lists `sm_60` but not `sm_61`). A future `cu13` accelerator drops Maxwell, Pascal and Volta, which affects D9 (per NVIDIA's CUDA 13 release notes, section 2.6.2: https://docs.nvidia.com/cuda/archive/13.1.2/cuda-toolkit-release-notes/index.html). | Orchestrator |
| 2026-11-13 | T01.4 | What error kinds are valid, and how are `SkaldError.kind` and `SkaldErrorData` typed? | `ErrorKind` in `skald_core/schemas/` is a closed `Literal` of the 15 B8 kinds plus T01.6's `http_not_found`, `http_error` and `timeout`. `SkaldError.kind` is typed with `ErrorKind` so mypy catches unknown kinds and T07.11 can verify UI message coverage. `SkaldErrorData` is `{ kind: ErrorKind, details, hint }`. | Orchestrator |
| 2026-11-13 | T01.4 | Should exported JSON Schema files be committed in T01.4, and what does the export round trip check? | Do not commit the exported JSON Schema files in T01.4 (tests export into a temp dir; T06.3 decides later what gets committed). The export CLI still defaults to `app/src/shared/schemas/` and creates the directory. Round trip uses no new dependencies: each written file parses as JSON and equals `Model.model_json_schema()`, and `index.json` lists every model. | Orchestrator |
| 2026-11-13 | T01.4 | How does `system.info` locate and invoke ffmpeg, and what does CI assert? | Lookup order: (1) env `SKALD_FFMPEG` (full path to the binary), else (2) `$SKALD_VENDOR/ffmpeg/<platform>/<bin>` (`win64`: `bin/ffmpeg.exe`, `linux64`: `bin/ffmpeg`), stored as a small constant in the core and tested against `scripts/deps.lock.json` without reading `deps.lock.json` at runtime. Missing or failing ffmpeg logs a warning and returns `null`. Run ffmpeg with `stdout` captured (never inherited), `stdin=subprocess.DEVNULL` and a timeout. The `system.info` test sets `SKALD_VENDOR` to `<repo>/vendor` and requires `ffmpeg` to be non-null starting with `"ffmpeg version"` when `CI == "true"` (locally `null` is allowed if `vendor/` is empty). | Orchestrator |
| 2026-11-13 | T01.6 | Which HTTP library, User-Agent, timeouts, and proxy behavior should `net.py` use? | Use `requests` (already pinned in core) without disabling `trust_env`, so `HTTPS_PROXY` is honoured. `User-Agent` is `Skald/<skald_core.__version__>`. Timeouts are connect 10 s, read 60 s. Make timeouts and backoff delay injectable (parameters or module constants) so tests run fast without real sleeps. | Orchestrator |
| 2026-11-13 | T01.6 | What are the retry rules and `SkaldError` kind mappings for `net.py`? | 2 retries with backoff on connection errors (including connect and read timeouts) and on 5xx; never retry a 4xx. Final error kinds: timeout → `timeout`; connection refused / DNS / proxy failure → `offline`; 404 → `http_not_found`; any other 4xx or 5xx → `http_error`; size or SHA-256 mismatch → `checksum_mismatch`. | Orchestrator |
| 2026-11-13 | T01.6 | How do `download` resume, verification, and cancellation behave? | `download(url, dest, sha256, size, progress_cb, cancel)` writes `dest.part`, verifies size and SHA-256, and calls `os.replace` to `dest` (creating parent dirs). Resume with HTTP `Range` when `.part` exists; if the server answers 200 instead of 206, restart from zero; if `.part` > `size`, delete it and restart; if `.part` == `size`, verify without downloading. On mismatch, delete `.part`, don't create `dest`, and raise `checksum_mismatch`. Retries during download resume from `.part`. `cancel` is a callable returning `bool` checked between chunks; on cancel, keep `.part` and raise `DownloadCancelled` (a plain exception in `net.py`, not a `SkaldError`). | Orchestrator |
| 2026-11-14 | T01.6 | How does `download` cap the number of bytes written (R1-1)? | Refuse early before writing when a 200 response's `Content-Length` > `size` or a 206 response's `Content-Range` total != `size`, and stop streaming as soon as `bytes_written` would exceed `size` (close the file, delete `.part`, and raise `checksum_mismatch` with expected and actual sizes in `details`). | Orchestrator |
| 2026-11-14 | T01.6 | How does `download` handle an untrusted `Range` resume (R1-2, R1-3)? | When a `Range` resume receives HTTP 416 or a 206 whose `Content-Range` start differs from the existing `.part` size, delete `.part` and restart once from zero without a `Range` header; this restart does not count against the 2 connection/5xx retries. A 416 on a request without `Range` raises `http_error`. | Orchestrator |
| 2026-11-14 | T01.5 | What schema model, seed range, and ID generator does project storage use? | Add `ProjectManifest` to `skald_core.schemas` (`schema_version: 1`, `name`, `created_at`, `updated_at` as ISO-8601 UTC strings, `base_seed`, `render_ids`, `voice_ids`, with docstrings). `base_seed` defaults to `secrets.randbelow(2**31)` (0 to 2^31−1), with an optional `base_seed` parameter on `create(path, name, base_seed=None)` for deterministic tests. `new_id(prefix)` generates `<prefix><8 lowercase alphanumerics>` via `secrets` for `v_`, `rn_`, `ch_`, and `p_` (stable paragraph ids belong to T02.3). | Orchestrator |
| 2026-11-14 | T01.5 | How do atomic writes, stored paths, and empty-folder checks behave? | Atomic writes use a temp file in the same folder followed by `os.replace` (with handles closed before replacing); leftover temp files are ignored on open. JSON is written UTF-8 with `ensure_ascii=False`, `indent=2`, and `"\n"` newlines on every OS. Stored paths are relative to the project root and use `"/"` separators. `create()` requires a missing or empty folder, ignoring `desktop.ini`, `Thumbs.db`, and `.DS_Store`; non-empty folders raise `folder_not_empty`, and an existing Skald project raises `folder_not_empty` with hint `"This folder already contains a Skald project; open it instead."`. | Orchestrator |
| 2026-11-14 | T01.5 | How are invalid manifests, open project state, `project.*` RPCs, and migrations handled? | Add `project_invalid` to B8 and `ErrorKind` for missing/malformed manifests and newer `schema_version` values (hint: made by a newer Skald). Core keeps one open project (the last created or opened). `project.create` and `project.open` return the manifest; `project.save` saves it, or returns `-32602` with `kind: "internal"` if none is open. `migrate(manifest)` uses a `{from_version: fn}` map and is a no-op for v1. | Orchestrator |
| 2026-11-14 | T01.5 | Should `ProjectManifest` preserve unknown fields across `open` → `save`? | Yes. `ProjectManifest` uses `extra="allow"` so unknown keys (for example, fields written by a slightly newer Skald) survive `open` → `save` unchanged instead of being stripped on save. | Orchestrator |
| 2026-11-14 | T01.4 | Where are core RPC methods registered, and what is the `DesignSource` checkpoint field named (R1-1, R1-2)? | `core/skald_core/rpc/methods.py` defines `register_all(server)` (called from `run_stdio_server`) for `system.info`, `project.*`, and `job.*`; generic `RpcServer` keeps only `system.shutdown`. Keep `DesignSource.checkpoint_id` (updated T05.2 text from `checkpoint` to `checkpoint_id`). | Orchestrator |
| 2026-11-14 | T01.3 | What schemas and `job_id` format do background jobs use? | Use `JobRef` for "job started" results; add `JobProgress`, `JobLog`, `JobFinished`, and `JobStatus` (shaped per B8) to `skald_core.schemas`. `job_id` is `"j_"` + 8 lowercase alphanumerics generated with `secrets`. | Orchestrator |
| 2026-11-14 | T01.3 | How do `job.cancel`, `job.pause`, `job.resume`, `job.status`, and job outcomes behave? | Unknown `job_id` → `-32602` with `kind: "internal"` via `SkaldError(..., code=INVALID_PARAMS)`. Control calls on an already-finished job return its status unchanged (idempotent). `job.pause` on queued/running sets `"paused"` immediately (running stops at next `checkpoint()`; queued does not start until resumed); `job.resume` returns to `"running"` or `"queued"`. `job.cancel` on queued never runs and emits `job.finished` (`cancelled`); cancel while paused unblocks `checkpoint()` which raises `JobCancelled`. Outcomes: `JobCancelled` or exception after cancel requested → `cancelled`; normal return → `succeeded` with JSON-serialisable or Pydantic `result`; other exceptions → `failed` keeping `SkaldError` fields (unexpected exceptions logged with traceback as `kind: "internal"`). | Orchestrator |
| 2026-11-14 | T01.3 | How do process-tree killing, throttling, and `system.shutdown` behave for jobs? | Kill process trees via `psutil` `children(recursive=True)` first then parent: `terminate`, wait up to 1 s, then `kill`; every subprocess passes `stdout=` explicitly (never inherited). Coalesce `job.progress` to at most 10/s per job keeping the latest value and flush any pending latest value before `job.finished`; `job.finished` and `job.log` are never throttled. `system.shutdown` cancels every running or queued job (killing process trees) and waits briefly before exiting. | Orchestrator |
| 2026-11-14 | T02.2 | What output shape, path/size/XML safety rules, and fixture assertions apply to `book/epub.py`? | `parse_epub` returns internal dataclasses (`EpubStructure` with `EpubMetadata`, `EpubChapterEntry` list, and optional `EpubCover`) for T02.3 and T02.7; no RPC methods in T02.2. OPF/nav/NCX `href`s are split on `#`, URL-unquoted, resolved relative to the referring file, and rejected (`epub_invalid`) on absolute paths, `..` escaping root, or backslashes. Sum of `ZipInfo.file_size` > 500,000,000 bytes is rejected (`epub_invalid`). Duplicate zip entry names are rejected (`epub_invalid`). `lxml` uses `resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False`. For `10_drm_encrypted` and `12_malformed_opf`, tests assert only the error kind (`epub_drm` / `epub_invalid`). | Orchestrator |
| 2026-11-14 | T02.2 | How are pre-anchor text, dangling anchors, lazy manifest resolution, NCX fallback, and Rule-4 `epub:type`/landmark scopes handled? | Text before a file's first anchor belongs to the first chapter starting in that file (from `<body>` start); a dangling anchor logs a warning naming `file#fragment` and starts where the previous chapter from that file ended (or top of file if first), never overlapping. Within a spine file, chapters are ordered by document position (not nav order); nav supplies titles. Manifest `href`s are resolved lazily (only spine, nav, NCX, cover, encryption) and `http`/`https` remote resources are ignored (except a remote spine item, which fails with `epub_invalid`). NCX is parsed only when `nav` is missing or gives no entries (a broken NCX is ignored when `nav` is good). Rule-4 `epub:type` applies only to `<html>`, `<body>`, the chapter's anchor target and any ancestor element up to `<body>`, and top-level `<section>`s directly under `<body>` (an `epub:type="cover"`/`"copyright-page"` section before the first anchor does not flag the first chapter); landmarks with no anchor apply only to the chapter starting at the top of that file. | Orchestrator |
| 2026-11-14 | T03.1 | Where do the catalog schema, exported JSON Schema, validator CLI, and initial catalog live? | Pydantic models live in `core/skald_core/catalog/schema.py`; `catalog/catalog.schema.json` is exported from them (never hand-edited) and tested for zero diff on regeneration; the validator runs as `python -m skald_core.catalog.validate`; `catalog/catalog.json` starts with `"models": []`. | Orchestrator |
| 2026-11-14 | T03.1 | How does the validator read the worker's adapter registry without importing the worker? | `worker/skald_worker/adapters/__init__.py` defines a module-level dict literal `ADAPTER_VERSIONS = {"<family>": "<semver>", ...}`, read via `ast.literal_eval` of that assignment. If the file doesn't exist yet, treat the registry as empty. Semver comparison uses a small `X.Y.Z` parser (no new dependency). | Orchestrator |
| 2026-11-14 | T03.1 | What are the exact commercial license allowlist, file format, source URL, and `--network` rules? | Commercial allowlist is exact names: `Apache-2.0`, `MIT`, `BSD-2-Clause`, `BSD-3-Clause`, `NVIDIA Open Model License`; `commercial` must match that allowlist, and non-commercial entries require a license URL and `acknowledgement` text. File `format` is `safetensors`, `onnx`, `gguf`, `npz`, `json`, `text`, or `pickle` (only with a file-level `approved_exception` string); `size > 0`; `sha256` is 64 lowercase hex chars. `source.host` is `huggingface` (40-hex commit SHA) or `github-release` (tag), building C2 URLs. Ids are unique at every level; `default_revision` must exist; only `status: "active"` counts toward `<= 5` (`>= 3` with `--release`) and requires `docs/models/<id>.md`. `--network` uses `net.head()` for reachability and `net.download()` into a temp dir for entries changed vs `origin/master`; `.github/workflows/catalog.yml` checks out with `fetch-depth: 0` and follows T00.4 rules. | Orchestrator |
| 2026-11-14 | T03.1 | How do `--network` base-catalog fallback, strict extra fields, whitespace/date checks, and duplicate file paths behave (R1-2, R1-6, R1-7)? | If `origin/master`'s `catalog/catalog.json` cannot be loaded during `--network`, print one warning line to stderr and treat all entries as changed (documented in `--help`). Every catalog Pydantic model uses `ConfigDict(extra="forbid")` (`additionalProperties: false` in `catalog/catalog.schema.json`). License `url` and file `path` must be non-empty after stripping whitespace; `updated_at` must match `YYYY-MM-DD` strictly; duplicate file paths within one revision are rejected. | Orchestrator |
| 2026-11-15 | T03.5 | How is `<storage>` resolved across production, dev, and custom user choice (F1)? | `core/skald_core/storage.py` resolves `<storage>` as: env `SKALD_STORAGE_DIR` if set; else `<SKALD_DEV_DATA>/storage` if `SKALD_DEV_DATA` is set (dev); else the platform default (`%LOCALAPPDATA%\Skald` on Windows; `$XDG_DATA_HOME/Skald`, default `~/.local/share/Skald`, on Linux). T06.2 passes `SKALD_STORAGE_DIR` only when the user chose a custom folder. | Orchestrator |
| 2026-11-15 | T03.5 | How are bundled `uv` and CPython located and tested without hardcoding host paths? | Located under `$SKALD_VENDOR/uv/<platform>/…` and `$SKALD_VENDOR/python/<platform>/…` using per-platform relative-path constants verified by test against `scripts/deps.lock.json`'s `"bin"` (matching T01.4's `ffmpeg` pattern). The `uv` invocation takes an injectable argv prefix so unit tests run a fake `uv` via `[sys.executable, fake_uv.py]` on both OSes. | Orchestrator |
| 2026-11-15 | T03.5 | How do steps 3 and 4 run before T03.7 creates `skald_worker` and for smoke packs? | Step 3 is skipped when no worker wheel is provided. Step 4 runs `python -m skald_worker --adapter <family> --check`, unless the pack directory in the repo has `check.py`, which is run instead (used by the smoke packs for their tensor check). | Orchestrator |
| 2026-11-15 | T03.5 | How does `PackManager` report job stages, capture subprocesses, and treat half-built packs? | Install runs via `JobManager` with stages `venv → sync → worker → check → finalize`. Every `uv`/Python subprocess registers with `ctx.register_subprocess`, sets `stdout=subprocess.PIPE` (never inherited), and streams logs through `ctx.log`. `pack_install_failed` carries the last 30 log lines; a folder without a valid `pack.json` is never treated as valid. | Orchestrator |
| 2026-11-15 | T03.5 | What headers do `make_locks.py` lockfiles carry for backend and disk checks? | Each lockfile starts with `# skald-backend: <cpu\|cu126>` and `# skald-required-bytes: <n>`, where `<n>` is the per-OS measured free-space drop × 1.2 from `docs/spikes/engine-packs.md` section 3.4 (CPU: 868 MB Linux / 623 MB Windows; cu126: 6,669 MB Linux / 4,326 MB Windows). | Orchestrator |
| 2026-11-15 | T03.5 | What NVIDIA driver versions does `cu126` `pack.json` record and why? | From NVIDIA's CUDA 12.6 Release Notes & CUDA Compatibility Guide (`https://docs.nvidia.com/cuda/cuda-toolkit-release-notes/index.html`, Tables 3 & 4): native 12.6 toolkit driver (`560.28.03` Linux / `560.76` Windows) and CUDA 12.x minor-version compatibility minimum (`525.60.13` Linux / `528.33` Windows). `pack.json` sets `min_nvidia_driver` to the minor-version compatibility floor because PyTorch wheels bundle the CUDA runtime, alongside `cuda_toolkit_driver` and `nvidia_driver_source`. | Orchestrator |
| 2026-11-15 | T03.5 | How is the `slow` pack install test scheduled and cached in CI? | Added `.github/workflows/slow.yml` (`schedule` weekly + `workflow_dispatch`, both OSes, `permissions: contents: read`, official `actions/*` actions only, PowerShell 5.1 safe stderr handling) and updated `.cache/uv` keys in `ci.yml` and `slow.yml` to include `packs/**/locks/*.txt`. | Orchestrator |
| 2026-11-15 | T03.5 | What environment do step 4 (`check` / `check.py`) and the Python version probe run with (R1-3)? | Build their env from `os.environ` with every `PYTHON*` variable (`PYTHONPATH`, `PYTHONHOME`, `PYTHONSTARTUP`, …) and every `UV_*` variable removed (`build_python_env`). | Orchestrator |
| 2026-11-15 | T03.5 | How are concurrent operations on the same pack handled in `PackManager` (R1-4)? | `PackManager` holds a per-pack in-process lock across `install_job`, `repair_job` (before deleting any folder), and `remove`. A second install, repair, or remove of the same pack fails immediately with `SkaldError` kind `pack_install_failed` and hint containing `"already in progress"`, without deleting the active job's folder; different packs may run in parallel. | Orchestrator |
| 2026-11-22 | T02.3 | What is the entry point, `Book`/`Chapter` mapping, and deterministic ID rule (amending B9) for EPUB paragraph extraction? | `load_epub_book(path) -> Book` calls `parse_epub` and reuses `resolve_body_slices`, `walk_body_slice`, and `_collapse_ws` unchanged; `Book.cover_path` and `Book.source_path` stay `None` (filled by T02.7); `Chapter.included = linear and not suggested_skip`. Amending B9's 8-char ID rule to avoid collisions in large books: `chapter_id = "ch_" + sha256(f"{index}\0{full_href}")[:8]` and `paragraph_id = "p_" + sha256(f"{chapter_id}\0{paragraph_index}\0{text}")[:16]` (16 hex chars, not 8). | Orchestrator |
| 2026-11-22 | T02.3 | Which XHTML extraction, note, page-break, and ruby rules apply in `book/xhtml.py`? | Block elements become paragraphs; `h1`–`h6` become their own paragraph with `is_heading=True`; inline elements flatten with `_collapse_ws`; `<br>` becomes `"\n"` with per-line stripping and empty-line dropping; tables are read row by row (cells joined by one space); lists/blockquotes emit one paragraph per item or inner block; direct container text next to child blocks becomes its own paragraph. Remove `noteref` (`epub:type="noteref"`, `role="doc-noteref"`) with its text while keeping tails; skip note bodies (`epub:type` `footnote`/`endnote`, `role` `doc-footnote`/`doc-endnote`), `img` (alt text never read), `script`, `style`, page-break markers (`epub:type="pagebreak"`, `role="doc-pagebreak"`), and ruby `<rt>`/`<rp>`. | Orchestrator |
| 2026-11-22 | T02.3 | Fixture 02's expected paragraph omits 'cold' present in its body_xhtml — which is right? | The body_xhtml is right; the expectation (02_epub2_ncx_only.toml line 71) was a transcription typo and is corrected. No other expected value or fixture input changes. | Orchestrator |
| 2026-11-22 | T03.2 | How is `<userData>` resolved in core, CLI, and Electron (`get_data_dir`)? | `core/skald_core/storage.py` defines `get_data_dir()`, resolved in order: (1) `SKALD_DATA_DIR` (passed by T06.2); (2) `SKALD_DEV_DATA`; (3) Electron's default `userData` (`%APPDATA%\Skald` on Windows; `$XDG_CONFIG_HOME/Skald`, default `~/.config/Skald`, on Linux). `catalog.cache.json` lives there (B9), and the headless CLI (T05.8) uses it too. | Orchestrator |
| 2026-11-22 | T03.2 | How are remote catalog fetch, size caps, untrusted JSON/schema errors, and `catalog_invalid` handled? | Default URL is `https://raw.githubusercontent.com/Guna210/Skald/master/catalog/catalog.json` (overridable via `SKALD_CATALOG_URL` or function argument). `net.get_json` and `net.get_text` accept optional `max_bytes`, capping the catalog at 5 MiB (`http_error` if exceeded). Remote catalogs are validated only with Pydantic `Catalog` (no CLI repo checks; missing adapters/cards are ignored, not rejected), catching parse/validation errors including `RecursionError`. Added `catalog_invalid` to B8 and `ErrorKind`: invalid remote catalogs emit a `job.log` warning, fail `catalog.refresh` with `catalog_invalid`, and leave `catalog.cache.json` untouched; newer `schema_version` values return `catalog_invalid` with `details.reason = "schema_too_new"` and a hint to update Skald; network failures keep `net.py` kinds (`offline`, `timeout`, `http_*`). Policy: catalog schemas use `extra="forbid"`, so any catalog change an older app cannot parse must bump `schema_version`. Concurrent refreshes rely on atomic `os.replace` (no lock). | Orchestrator |
| 2026-11-22 | T03.2 | Where do the bundled fallback catalog and adapter registry live in dev vs frozen builds? | A single copy of `catalog/catalog.json` lives in the repo (no duplicate copy); a resource-root helper resolves to the repo root in dev and `sys._MEIPASS` in frozen builds. The bundled catalog is `<root>/catalog/catalog.json` and the adapter registry is `<root>/worker/skald_worker/adapters/__init__.py` (empty until T03.7); T09.1 will ship both as data files. | Orchestrator |
| 2026-11-22 | T03.2 | How do `catalog.get` fallback and compatibility/install/update annotations work? | `catalog.get` serves a valid cache (`source: "cache"`) or falls back to the bundled copy (`source: "bundled"`), logging a warning if the cache is corrupt. Revision `compatible`/`reason` checks `adapter_missing`, `adapter_too_old`, `app_too_old` in that order via `parse_semver` (`skald_core.__version__` vs `min_app_version`). Checkpoints inherit their default revision's `compatible`/`reason`; models are compatible if any checkpoint is. `installed` provisionally checks `<storage>/models/<model>/<checkpoint>/<revision>/.complete` (written by T03.6; T04.1 may refine bundled revisions). `update_available` is computed at revision (installed, non-default, default compatible and not installed), checkpoint (has installed revision and compatible non-installed default), and model (any checkpoint) levels. `fit` is `null` until T03.3. | Orchestrator |
| 2026-11-23 | T03.2 | How does `net.py` decode text when the server omits `charset`, and how are BOM-prefixed catalogs handled (R1-4)? | When the server declares no charset, `net.py` decodes text as UTF-8 with replacement (no chardet). A BOM-prefixed catalog is rejected as `catalog_invalid`. `raw.githubusercontent.com` sends `charset=utf-8`. | Orchestrator |
| 2026-11-24 | T02.4 | What entry points, return shape, metadata, limits, and ID rules apply to `book/text_import.py`? | `load_text_book(path)` (`.txt`) and `load_markdown_book(path)` (`.md`/`.markdown`) return `TextImport(book, encoding, guessed)` (no RPC and no dispatcher; `book.import` dispatches by suffix in T02.7). Files over 100 MB (`100_000_000` bytes), files with no non-whitespace text, and imports yielding zero chapters/paragraphs raise `SkaldError("unsupported_format", ...)` (the size error carries a hint that the file is too large; zero-text errors say `"contains no text"`). `Book.title` is the file name stem, `authors = []`, `language = None`, `cover_path = None`, `source_path = None`. Chapters have `linear = True`, `skip_reasons = ["short"]` under the D2 `< 200` chars rule, and `included = not suggested_skip`. IDs reuse `_chapter_id` and `_paragraph_id` from `book/xhtml.py`, passing `f"L{start_line}"` (1-based chapter start line) in place of `full_href`. | Orchestrator |
| 2026-11-25 | T02.4 | How are encodings and line endings detected for TXT and Markdown without external detection dependencies? | "C0" = bytes/chars `0x00`–`0x1F` other than `\t \n \r \f`. (1) Check BOMs in order UTF-32 LE/BE (`FF FE 00 00` / `00 00 FE FF`), UTF-16 LE/BE, UTF-8 → decode with it, `guessed=False`. (2) No C0 bytes → 8-bit path (strict UTF-8 `guessed=False`; else `cp1252`, then `latin-1`, `guessed=True`). (3) Only C0 bytes are NULs → NUL-cadence test (even length, `>= 30%` NULs on the dominant parity: even NULs → strict `utf-16-be`, odd NULs → strict `utf-16-le` when decoded text has no C0 chars, `guessed=True`, covering broken cadences >5% on the other parity; if it fails, 8-bit path with NULs removed, `guessed=True`). (4) Other C0 bytes → NUL-cadence first; else if even length, `C0 byte count >= 0.05 × len(raw)/2`, and at least 8 C0 bytes, try strict `utf-16-le` then `utf-16-be` accepting the first decode with no C0 chars (`guessed=True`; known limit: LE is tried before BE so BOM-less BE CJK without NULs may decode as LE); else 8-bit path with C0 bytes removed (`guessed=True`). Normalize `\r\n` and `\r` to `\n`. | Orchestrator |
| 2026-11-25 | T02.4 | What paragraph and chapter-splitting rules apply to TXT import? | Blocks separated by blank lines become paragraphs (single internal newlines joined by `" "` and whitespace collapsed like T02.3). Chapters split on: (a) a block of at most 3 lines whose stripped first line matches `^(chapter|part|book)\b` (case-insensitive), is `<= 80` chars, and has at most 8 words; or (b) a single-line block `<= 80` chars preceded by 2 or more blank lines. The heading block's lines joined by `" "` become the chapter's first paragraph (`is_heading=True`), and its first line is the chapter title. Pre-heading text becomes its own chapter; unheaded chapters are titled `"Chapter N"` (1-based); no headings gives one chapter. | Orchestrator |
| 2026-11-25 | T02.4 | Which Markdown parser and extraction/skip rules apply to `load_markdown_book`? | Use `markdown-it-py` (MIT, pinned in `core/pyproject.toml`, with `mdurl` MIT) with CommonMark + `table` enabled. `h1` and `h2` (ATX or setext) start chapters titled by their plain text and emit a leading `is_heading=True` paragraph; `h3`–`h6` emit `is_heading=True` paragraphs; each paragraph, list item, blockquote paragraph, and table row (cells joined by `" "`) becomes one paragraph. Inline `text` and `code_inline` are kept, `softbreak` becomes `" "`, `hardbreak` and inline `<br>`/`<br/>`/`<br />` (case-insensitive) become `"\n"`, and emphasis/link markup are dropped keeping their text. Images (alt text never read), `html_block`, non-`<br>` `html_inline` tokens (keeping text between inline tags), and fenced/indented code blocks are skipped. | Orchestrator |
| 2026-11-24 | T02.5 | What is the text-preparation pipeline and which characters does `normalize()` remove, keep, or collapse? | `synthesis text = apply_lexicon(normalize(display_text), rules)`; `Paragraph.text` is never changed, and B9's cache key and T02.6's chunking use the synthesis text. `normalize()` converts to Unicode NFC, removes U+00AD, U+200B, U+2060, and U+FEFF, **keeps U+200C (ZWNJ) and U+200D (ZWJ)** (needed for Indic/Persian spelling and pronunciation—Kokoro supports Hindi—and emoji sequences), collapses runs of Unicode whitespace without `"\n"` to one ASCII space and runs containing `"\n"` to one `"\n"`, strips ends, and leaves quotation marks and dashes as written. | Orchestrator |
| 2026-11-24 | T02.5 | What are the exact matching, boundary, ordering, schema, and CJK rules for `apply_lexicon()`? | `apply_lexicon(text, rules) -> (synthesis_text, counts)` normalizes rule words with `normalize()`, compiles one alternation ordered longest-first with ties broken by rule order (earlier rule wins), uses `re.escape` and per-alternative `(?i:...)` unless `case_sensitive`, and uses `(?<!\w)`/`(?!\w)` instead of `\b` (so `"C++"` and `"Dr."` work and boundaries are Unicode-aware). One left-to-right pass takes the leftmost, longest matching rule with no rescanning (no cascades) and inserts `replacement` verbatim; empty `rules` returns `(text, [])`. `LexiconRule.word` rejects empty or whitespace-only words. Known limit: `\w` includes CJK characters, so `whole_word=true` never matches inside a CJK run; CJK rules need `whole_word=false`. | Orchestrator |
| 2026-11-25 | T02.6 | What is the entry point, pipeline order, ID scheme, and `max_chars` behavior for `text/chunk.py`? | `chunk_paragraph(chapter_id, paragraph_id, text, language, max_chars)` takes synthesis text (`apply_lexicon(normalize(display))`) and returns `(sentences, chunks, unbalanced_quotes)`. Pipeline order: (1) dialogue spans for the whole paragraph, (2) sentence splitting within each span (`Paragraph.sentences` = per-span sentences in order, independent of `max_chars`), (3) greedy packing of whole sentences up to `max_chars` within each span (chunks never cross a role span or paragraph; a voice change starts a new chunk; chunk texts are stripped). Ids: `Sentence.id = "s_" + sha256(f"{paragraph_id}\0{index}\0{text}")[:16]`; `Chunk.id = "c_" + sha256(f"{paragraph_id}\0{index}\0{text}")[:16]`, with `Chunk.index` counting within the paragraph and `voice_id`/`cache_key` left `None`. | Orchestrator |
| 2026-11-25 | T02.6 | How are language tags, `pysbd`, fallback splitting, newlines, and long-sentence splitting handled? | Language = lowercased primary subtag of `Book.language` (`"en-US"` → `"en"`; `None` → `"en"`). Supported languages use `pysbd` (`clean=False`, one cached `Segmenter` per language, scoped `SyntaxWarning` ignore on import); unsupported languages and spans where `pysbd` fails to reproduce the span (logging a warning) use the punctuation fallback: split after `[.!?…。！？؟।]+` plus trailing closing quotes/brackets followed by whitespace or end of text (`。！？` need no trailing whitespace). `"\n"` is always a sentence boundary. Sentences `> max_chars` split at `;`/`；`, then `:`/`：`, then `,`/`，`/`、` (keeping trailing closing quotes/brackets attached), then spaces, picking the rightmost delimiter keeping left `<= max_chars` and recursing on the rest; last resort is a hard split at `max_chars` never placed immediately before a `unicodedata.category` `"M*"` mark, U+200C, U+200D, U+FE00–U+FE0F, or U+1F3FB–U+1F3FF, nor immediately after U+200D (moving left, or cutting at `max_chars` if no allowed cut exists in `(0, max_chars]`). | Orchestrator |
| 2026-11-25 | T02.6 | What are the exact dialogue quote pairs, minimum length, continued-speech rule, and known limits? | Pairs: `“…”`, `"…"` (alternating open/close), `«…»`, `「…」` everywhere; `„…“` for `de`, `cs`, `sk`, `pl`, `bg`, `ro`, `hu` (where `“` is a closing mark; everywhere else `“` opens). Spans include their quote marks and need `>= 2` whitespace-delimited words, or `>= 2` non-punctuation characters when the content has no whitespace (CJK). Approved change to C1.2 step 6: an opening quote left unclosed at paragraph end, with every earlier quote balanced, is treated as continued speech (dialogue up to paragraph end, not flagged). Any other imbalance (stray closer, unclosed opener in the middle, mismatched pairs) makes the whole paragraph narration with `unbalanced_quotes=True`. Known limits: British single-quote `‘…’` dialogue is not detected because it conflicts with apostrophes and is read by the narrator voice; a stray straight double quote (such as an inch mark in `He was 6" tall`) can flip narration/dialogue roles without setting the flag because straight quotes are inherently ambiguous. | Orchestrator |
| 2026-11-26 | T02.6 | What is the exact reconstruction and separator rule when packing sentences and splitting chunks? (Supersedes any relaxed `" ".join` / non-whitespace wording.) | Let `N` be the span (or paragraph) text with every whitespace run collapsed to one space and the ends stripped. Every chunk text is an exact, contiguous substring of `N`, in order. Joining the chunks with the source separator at each boundary (`" "` where `N` has a space there, `""` where it doesn't) equals `N` exactly. Packing preserves each sentence's trailing source separator and never inserts a space where the source had none (essential for CJK text and cache keys). This strict rule supersedes the earlier relaxed `" ".join` / non-whitespace reconstruction wording. | Orchestrator |
| 2026-11-26 | T03.3 | How do `nvidia-smi` probing and host hardware probing work in `hardware/probe.py`? | `system.hardware` runs `nvidia-smi` with `--query-gpu=name,memory.total,driver_version,compute_cap --format=csv,noheader,nounits` (approved deviation from B7 adding `nounits` for robust parsing), parsed with `csv` (GPU names may contain commas), 10 s timeout, captured stdout/stderr, and `CREATE_NO_WINDOW` on Windows. If the driver rejects `compute_cap` (error mentions both `compute_cap` and `"not a valid field"`), retry without it (`compute_cap=None`, `bfloat16_capable=False`; `GpuInfo.compute_cap` is `str \| None`). Missing/failing/timeout/garbage `nvidia-smi` logs a warning and returns `gpus=[]`. Definitive GPU results (successful parse including 0 GPUs, or `nvidia-smi` not found) are cached per process, while transient failures (timeout, non-zero exit, unparseable output) are cached for 60 s (`GPU_RETRY_SECONDS = 60` via `time.monotonic()`) and retried after; RAM and free disk (nearest existing ancestor of `storage.get_storage_dir()`) are re-read on every call. CPU model reads `/proc/cpuinfo` `"model name"` on Linux, `winreg` `ProcessorNameString` on Windows, else `platform.processor()`. | Orchestrator |
| 2026-11-26 | T03.3 | What are the exact tier, rating, warning, reason, and time-estimate rules for `hardware/fit.py`? | Fit is computed per model from `model.hardware` and copied to each checkpoint's annotation. CUDA tier requires a GPU with `memory_total_mb >= min_vram_gb * 1024`, numeric `driver >= CUDA_DRIVER_REQUIREMENTS["cu126"][os]["min_driver"]`, `compute_cap >= 5.0` (if known), and `ram_total_bytes >= cuda.min_ram_gb * 1024^3` (if set), picking the eligible GPU with the most VRAM. Else CPU tier if `ram_total_bytes >= cpu.min_ram_gb * 1024^3`. Else `not_supported` with `reason` in `{needs_nvidia_gpu, not_enough_vram, not_enough_ram, driver_too_old, gpu_too_old}` and `details` comparing needed vs actual numbers. Ratings: `great` if `>= 1.5x` tier minimum (VRAM for CUDA, RAM for CPU) and known `rtf_reference <= 0.5`; `slow` if known `rtf_reference > 1.0`; else `good` (unknown RTF can never be `great`). Warnings (`driver_below_recommended` for driver `< toolkit_driver`; `gpu_generation_unconfirmed` for `compute_cap < 7.0` or unknown) cap rating at `good`. `estimate_seconds = (char_count / 15) * rtf_reference` (15 chars/s labelled estimate assumption in `docs/defaults.md`; null when `rtf_reference` or `char_count` is missing). | Orchestrator |
| 2026-11-26 | T03.3 | How are `FitRating` and `catalog.get` params shaped in schemas and RPC? | Added `FitRating` to `skald_core.schemas` and `EXPORTED_MODELS`, replaced `fit: Any` on `AnnotatedCatalogModel` and `AnnotatedCatalogCheckpoint` with `FitRating \| None`, wired `fit` into `catalog/client.py:annotate_catalog`, and added optional `{char_count: int >= 0}` params to `catalog.get` (preserving T03.2's no-URL-override rule). | Orchestrator |
| 2026-11-26 | T02.7 | How does `book.import` dispatch formats, store source/cover files, handle progress/cancel, and behave without an open project or with an existing book? | All `book.*` and `lexicon.*` methods operate on the core's single open project (T01.5) and raise `SkaldError("project_invalid")` when none is open. `book.import` (job) dispatches by case-insensitive suffix (`.epub` → `load_epub_import`, `.txt` → `load_text_book`, `.md`/`.markdown` → `load_markdown_book`, else `unsupported_format`), refuses when `book.json` already exists with `project_invalid` (`"This project already has a book"`), copies the source atomically to `source/original.<ext>` and any JPEG/PNG EPUB cover to `source/cover.<jpg\|png>` (skipping other cover types), sets `Book.source_path` and `Book.cover_path` to project-relative POSIX paths, emits a `job.log` warning naming the guessed encoding when `TextImport.guessed` is true, and uses an optional `on_chapter(index, total)` loader callback calling `ctx.checkpoint()` so pause and cancel work mid-import without leaving partial `book.json` or stray source copies. | Orchestrator |
| 2026-11-26 | T02.7 | What does `book.json` hold, and how do paragraph IDs behave on edit (amending T02.3)? | `book.json` holds `Book` (display text, ids, `included`, `is_heading`) with `Paragraph.sentences` left empty (`[]`; T05.4 owns split-once caching) and no stale flags (content-addressed chunk IDs and cache keys derive from synthesis text). **Amendment to T02.3 ID rule:** paragraph IDs are assigned at import and **never** recomputed when text is edited so assignment overrides (T05.3) keep their target; only the edited paragraph's chunk IDs change. | Orchestrator |
| 2026-11-26 | T02.7 | How do `book.get` and `book.update` validate patches and format responses? | `book.get` (sync) returns `Book` (0-paragraph chapters are valid, e.g. dangling EPUB anchors or image-only Markdown headings). `book.update` (sync) accepts a partial patch `{chapters?: [{id, included}], paragraphs?: [{id, text}], language?}`, applies the whole patch atomically or none of it, returns `BookUpdateResult` (`chapter_ids`, `paragraph_ids`) instead of the whole `Book`, and rejects unknown chapter/paragraph IDs, empty/whitespace-only paragraph text, or `language` neither `null` nor matching `^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$` with `-32602` (`SkaldError(..., code=INVALID_PARAMS)`). | Orchestrator |
| 2026-11-26 | T02.7 | How are `lexicon.json`, `lexicon.get`, and `lexicon.set` shaped and validated? | `lexicon.json` stores `{"schema_version": 1, "rules": [LexiconRule…]}` without stored `match_count` values. `lexicon.set` (sync) replaces the whole rule list, enforces caps (at most 1000 rules, `word` ≤ 100 chars, `replacement` ≤ 500 chars), and rejects exact duplicates (same `normalize()`d `word`, `case_sensitive`, and `whole_word`) with `-32602`. `lexicon.get` (and `lexicon.set`) returns `Lexicon` (`{"rules": [...]}`) with `match_count` computed live over the open book via `count_lexicon_matches` (T02.5). | Orchestrator |
| 2026-11-26 | T03.6 | How are installed model revisions laid out, verified, cancelled, and locked against concurrent operations? | Files download via `net.download` into `<storage>/models/<model>/<checkpoint>/<revision>.part/<file path>` using `catalog.schema.build_file_url` and `_is_safe_id_segment`; once all files verify, `.complete` (`{"files": {path: sha256}, "installed_at": ISO-8601 UTC}`) is written atomically inside `.part`, which is then `os.replace`d to `<revision>` (retrying briefly on `PermissionError`). Cancels or failures keep `.part` for resume, and `net.DownloadCancelled` maps to `JobCancelled`. A per-revision lock rejects a second concurrent install/remove of the same revision immediately with a `SkaldError` hinting `"already in progress"`, and `PackManager`'s `"already in progress"` error surfaces unchanged. | Orchestrator |
| 2026-11-26 | T03.6 | How do D13's `pickle_safe_load`, pre-download refusals, and pack management work in `models.install`? | SPEC's `pickle_safe_load: true` maps to T03.1's `format == "pickle"` with a non-empty `approved_exception`; as defense in depth, `models.install` refuses unapproved pickle files with `unsupported_format`. Before any download or pack work, `models.install` refuses retired models (`model_download_failed` with hint), incompatible revisions (`adapter_unavailable`), `bundled: true` revisions (`internal`, hint `"bundled with the app"`), unaccepted non-commercial models (`license_not_accepted`), and insufficient free disk on `<storage>` (`not_enough_disk`). If `model.pack` is set, `PackManager` ensures `family = model.pack` with `accel = "cu12"` when fit tier is `"cuda"` else `"cpu"`, skipping if a valid pack for the current lock already exists and passing no worker wheel (`T03.7` adds the worker). | Orchestrator |
| 2026-11-26 | T03.6 | How are `license.accept`, `<userData>/recent.json`, `<project>/models.lock.json`, `models.update`, `models.remove`, and `models.list_installed` shaped? | `license.accept {model_id, license_url}` validates `model_id` and exact `license.url` against the current catalog (`-32602` via `SkaldError(..., code=INVALID_PARAMS)` otherwise) and writes `<userData>/licenses.json` atomically as `{model_id: {"license_url": …, "accepted_at": ISO-8601 UTC}}`; if the catalog `license.url` changes, acceptance must be re-granted. Coordination formats: `<userData>/recent.json` is a JSON array of objects with at least an absolute `"path"` (unknown keys ignored; missing/corrupt logs a warning and yields no projects), and the core's open project also counts as known; `<project>/models.lock.json` is `{"schema_version": 1, "models": [PinnedModelRecord…]}` (missing → no pins; unreadable → warning, no pins). `models.update` installs `default_revision` if not installed and never edits project pins. `models.remove {model_id, checkpoint_id, revision_id, force?: false}` refuses pinned revisions with new `ErrorKind` `model_in_use` (hint naming pinning projects) unless `force=true`, and calls `PackManager.remove` when no installed revision of any model still uses that pack. `models.list_installed` scans `.complete` folders returning `InstalledModelsResult` (`revisions` and `cleanup_candidates`, i.e., non-default unpinned revisions). | Orchestrator |
| 2026-11-26 | T02.8 | How are `<pre>` line breaks and `<figcaption>` handled in `book/xhtml.py`, and how is an anchor inside a heading handled (T02.3 R1-1 / R1-2)? | Text inside `<pre>` keeps its line breaks, with each line becoming a line of the paragraph separated by `"\n"`, trimmed, and empty lines dropped, exactly like `<br>`. `<figcaption>` elements are skipped by default (same as images); class-based rules are not added, so Gutenberg's non-standard `div.fig`/span captions stay in and are noted in `docs/verification/text-review.md`. In `book/xhtml.py`, `heading_depth` (and `pre_depth`) is initialized from `start_el`'s ancestors up to `body_slice.root`, and `walk_body_slice` invokes `on_exit` on `start_el` ancestors when exiting still `inside` so `<h2><a id="c2"/>Title</h2>` keeps `is_heading=True` and resets `heading_depth` after `</h2>`. Recorded in `docs/defaults.md` C1.1 item 5. | Orchestrator |
| 2026-11-26 | T02.8 | What do `core/tests/golden/text_golden.json`, `make_golden_text.py`, and `docs/verification/text-review.md` record? | Synthetic EPUB fixtures in `test_golden_text.py` compare against their TOML definitions directly (no stored values). For the two public-domain EPUBs, `core/tests/golden/make_golden_text.py` writes `core/tests/golden/text_golden.json` (sorted keys, UTF-8, `"\n"` endings; refuses overwrite without `--force`) recording per chapter: `title`, `paragraph_count`, `display_char_count` (`sum(len(p.text))`), and `chunk_count` (`chunk_paragraph` on synthesis text with empty lexicon, book language, `max_chars=400`); and generates `docs/verification/text-review.md` with a plain-language "What to look for" guide, known issues, and each chapter's status, paragraph count, and first/last paragraph text. | Orchestrator |
| 2026-11-26 | T03.7 | How are `skald_worker` packaging, `ADAPTER_VERSIONS`, and the fake adapter separated from `skald_core`? | `worker/pyproject.toml` builds `skald_worker` (`requires-python >= 3.11`, setuptools) with only `pydantic==2.14.3`, `numpy==2.5.4`, and `soundfile==0.14.0`, and must never import `skald_core`; `pytest.ini_options` sets `pythonpath = ["."]` so CI runs without installing it. `worker/skald_worker/adapters/__init__.py` defines the empty dict literal `ADAPTER_VERSIONS = {}` (read by `skald_core` via `ast.literal_eval`; T04.x adds real families). `--adapter fake` is always runnable for tests without being listed in `ADAPTER_VERSIONS`, so the catalog and app never offer it. | Orchestrator |
| 2026-11-26 | T03.7 | How do the worker JSON-RPC loop, error subset, `hello`, `design_sample`, and `--check` work? | Worker runs its own small JSON-RPC 2.0 stdio loop with core rules (UTF-8, `"\n"` line endings on every OS, no batch `-32600` with `id: null`, params by name, `-32602` with `data: {kind: "internal", details, hint}`). Application errors carry `data.kind` from the B8 subset `Literal["internal", "out_of_memory", "adapter_unavailable", "unsupported_format"]`. `worker.hello` returns B6 fields plus `max_chars`, `languages`, `deterministic_cpu`, and `params_schema` (JSON Schema of the adapter's Pydantic parameter model). `worker.design_sample` is registered only for design-capable adapters; adapters emit mono `PCM_16` WAVs via `soundfile`. `python -m skald_worker --adapter <name> --check` prints a JSON status line to stderr with empty stdout, exiting `0` if the adapter imports and dependencies are present and non-zero otherwise (including unknown adapter names). | Orchestrator |
| 2026-11-26 | T03.7 | How are stdout protection (E-0052) and synthesis cancellation handled in workers? | Settled E-0052: at worker startup, `os.dup(1)` duplicates fd 1 to a private non-inheritable fd used exclusively for JSON-RPC output, then `os.dup2(2, 1)` and `sys.stdout = sys.stderr` route all stray writes (`print`, `os.write(1, …)`, C libraries, and stdout-inheriting child processes) and logging to stderr. Stdin is protected the same way: fd 0 is duplicated to a private non-inheritable fd for the JSON-RPC reader, then `os.devnull` is `dup2`'d onto fd 0. There is no `worker.cancel` method: the core cancels by terminating the worker process and T03.8 restarts it lazily; `worker.synthesize` and `worker.design_sample` write to a temporary file in `out_path`'s folder and call `os.replace` so a kill never leaves a partial WAV at `out_path`. | Orchestrator |
| 2026-12-06 | T02.8 | [REVIEW] sign-off | Golden values for the two public-domain books recorded in `core/tests/golden/text_golden.json`; the owner skimmed `docs/verification/text-review.md` on 2026-12-06 and found no problems beyond the listed known issues. | Owner |
| 2026-12-12 | T03.8 | What API scope and worker launch commands does `workers/manager.py` use? | `core/skald_core/workers/manager.py` is an internal Python API only (no RPC methods). Pack families spawn `<pack venv python> -m skald_worker --adapter <family>` (`Scripts\python.exe` on Windows, `bin/python` on Linux) with `PackManager.build_python_env` (`PYTHON*` and `UV_*` stripped). Kokoro uses the core interpreter `-m skald_worker --adapter kokoro` in dev and `--worker kokoro` when frozen (`skald_core/__main__.py` imports `skald_worker` only in `--worker` mode, leaving normal startup unchanged); tests use `--adapter fake`. | Orchestrator |
| 2026-12-12 | T03.8 | How do worker stdio pipes, process locking, lifecycle, and `device` selection work? | Workers spawn with `stdin`, `stdout`, and `stderr` all pipes (E-0052) and `CREATE_NO_WINDOW` on Windows. A stdout reader thread feeds a queue for timed reads; a mandatory stderr drain thread prevents pipe deadlocks, forwards lines to the active `ctx.log` (or core log when idle), and retains the last 200 lines. Strictly one in-flight call per worker (sequential lock). Lifecycle: spawn → `worker.hello` → `worker.load {checkpoint_id, files_dir, device}` → kept warm → `worker.unload` + `worker.shutdown` after 5 min idle (configurable). Max live workers defaults to 1 (configurable); switching model, checkpoint, or revision shuts down the current worker first. `device` is `"cuda:<gpu_index>"` from T03.3's `FitRating` when tier is `"cuda"`, else `"cpu"`. | Orchestrator |
| 2026-12-12 | T03.8 | How are worker timeouts, crashes, OOM errors, cancellation, and test hooks handled? | Default timeouts (configurable): load 900 s, synthesize/design_sample 300 s, other calls 30 s; timeout kills the process tree and raises `SkaldError` kind `timeout` with no automatic retry (next call respawns). A mid-call crash (exit or closed pipe) respawns, hellos, loads, and retries the same call once; a second crash raises `worker_crashed` with exit code and stderr tail. Worker `out_of_memory` errors pass through unchanged; crash stderr tails containing `"CUDA out of memory"` or `"OutOfMemoryError"` raise `out_of_memory` with hint `"Try a smaller checkpoint or run on CPU"` instead of `worker_crashed`. Active calls register/unregister the worker with `ctx` so `job.cancel` kills its tree via T01.3 and ends the job `cancelled`; after cancel or kill, any `.<stem>.*.tmp.wav` next to `out_path` is deleted, and the next call respawns lazily. Added `delay_s` (default `0.0`) to `FakeParams` and a core AST test asserting `WorkerErrorKind` is a subset of core `ErrorKind`. | Orchestrator |
| 2026-12-12 | T03.8 | How does job cancellation avoid killing a shared warm worker after a call finishes? | A worker call registers the worker with the job only for the duration of the call; `JobContext.unregister_subprocess` detaches it afterwards, so cancelling that job later can't kill a shared warm worker. | Orchestrator |
| 2026-12-12 | T03.8 | Can `WorkerTarget` override pack resolution? | `WorkerTarget.pack_dir` may override pack resolution; callers must pass a validated pack dir. | Orchestrator |
| 2026-12-12 | T03.8 | Does an OOM in a crashed worker's stderr trigger the automatic retry? | An OOM found in a crashed worker's stderr raises `out_of_memory` immediately, without the one retry, because a retry would OOM again. | Orchestrator |
| 2026-12-12 | T03.8 | How does `skald_core` hand off to `skald_worker` in frozen mode? | `skald_core --worker <name> [--check]` hands off to `skald_worker` and imports it only in that mode. | Orchestrator |
| 2026-12-12 | T03.9 | G-K1: How is Kokoro inference run without importing `kokoro-onnx`? | `kokoro-onnx` is NOT imported: it loads GPL `libespeak-ng` in-process even with `is_phonemes=True`, which violates D10. Kokoro runs through a minimal `onnxruntime` runner that mirrors `kokoro-onnx` 0.6.1's inference call (MIT, attributed in the file and in the notices). The model and voice files are the `kokoro-onnx` release assets (`model-files-v1.1`). Skald's own chunker replaces `kokoro-onnx`'s chunker and trim. (D2 and D8 amended.) | Orchestrator |
| 2026-12-12 | T03.9 | G-K2: Which G2P packages and `espeak-ng` invocation path does Kokoro use? | G2P is plain `misaki==0.9.4` (never `misaki[en]`, `misaki-fork` or hexgrad `main`). `misaki`'s `espeak` module is never imported. For out-of-dictionary English words and for the non-English languages, Skald calls the `espeak-ng` EXECUTABLE as a subprocess (`--ipa=3 --tie=^ --stdin`), applies `misaki`'s `E2M` mapping (copied, Apache-2.0, attributed) and strips `^`. `libespeak-ng` is never loaded in-process. A dependency check rejects `phonemizer`, `phonemizer-fork`, `espeakng-loader` and `kokoro-onnx`. | Orchestrator |
| 2026-12-12 | T03.9 | G-K3: Can espeak-ng 1.52.0 be shipped as a separate executable with the GPL-3.0 text and source mirror? | `espeak-ng` 1.52.0 (GPL-3.0-or-later) ships as a SEPARATE EXECUTABLE. Linux: built from tag `1.52.0` (commit `4870adfa25b1a32b4361592f1be8a40337c58d6c`). Windows: extracted from the official `espeak-ng.msi` (pinned by SHA-256) with `msiextract`, giving `espeak-ng.exe`, `libespeak-ng.dll` and `espeak-ng-data`. The VC++ runtime DLLs (VCRUNTIME140, VCRUNTIME140_1, MSVCP140, and the UCRT if needed) are copied next to espeak-ng.exe, because Windows searches the exe's own folder first; T04.1/T09.1 confirm the exact set, and whether mbrola.dll is a hard import. The GPL-3.0 text ships with it, and our own copy of the source tarball is mirrored in a new `deps-v*` release (the D12 pattern; the owner creates the release). (D10 amended.) The Windows binaries are the upstream MSI's (they report 1.52.0; the MSI ProductVersion says 1.51.0), so their correspondence to tag 1.52.0 rests on the version string. Both the MSI SHA-256 and our source-tarball SHA-256 are recorded in scripts/deps.lock.json (T04.1). The Windows archive we mirror is our own repack of the extracted MSI, with its own SHA-256. | Owner |
| 2026-12-12 | T03.9 | G-K4: Which Kokoro languages are offered at launch? | Kokoro languages at launch: `en-us`, `en-gb`, `es`, `fr`, `hi`, `it`, `pt-br`. `ja` and `zh` are not offered for Kokoro at launch, because of size and sdist-only dependencies; other models cover them. | Orchestrator |
| 2026-12-12 | T03.9 | G-K5: Is `num2words` (LGPL-2.1) allowed in-process and how is it bundled? | `num2words` (LGPL-2.1, imported unconditionally by `misaki.en`) is allowed in-process; D10 forbids only GPL and AGPL. T09.1 collects it as plain `.py` files outside the PYZ archive so it stays replaceable, and T09.4 ships the LGPL text plus a source link. This is the Orchestrator's reading (precedent: libsndfile, Appendix 3 T01.1), not a legal opinion. | Orchestrator |
| 2026-12-12 | T03.9 | G-K6: When is `kokoro-v1.0.fp16.onnx` vs `fp32` chosen? | The choice between `kokoro-v1.0.fp16.onnx` (155.95 MiB) and `fp32` is made in T04.1, by size plus a listening/WER comparison. | Orchestrator |
| 2026-12-12 | T03.9 | [REVIEW] sign-off | Spike recommendation reviewed (Reviewer verified the key facts; corrections applied in round 2) and adopted as G-K1…G-K6; espeak-ng executable confirmed by the owner. | Orchestrator |
| 2026-12-14 | T04.1 | Does T04.1 create `core/requirements.lock` after adding core dependencies? | No: `core/requirements.lock` is not created in T04.1; T09.1 owns it. | Orchestrator |
| 2026-12-14 | T04.1 | How do `fetch_deps.py` and the Kokoro adapter prevent Windows `espeak-ng --version` uninitialized-registry crashes, and which CRT DLLs ship? | Every `espeak-ng` invocation sets `ESPEAK_DATA_PATH=<bundled espeak-ng-data dir>` in the child environment alongside `--path`; `deps.lock.json` adds a generic `version_env` field resolved against the extract dir. `objdump -p` confirmed `mbrola.dll` is not imported; Windows bundles Visual Studio VC143 CRT `14.44.35112` (`msvcp140.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`). | Orchestrator / Builder |
| 2026-12-14 | T04.1 | G-K6 (`fp16` vs `fp32`), `max_chars`, CPU determinism, `blend`, G2P batching, and `bundled: true` SHA policy | Use `kokoro-v1.0.fp16.onnx` (155.95 MiB vs 310.43 MiB `fp32`, saves 154.48 MiB for A6, mean CPU RTF `0.703` vs `0.730`, equal Whisper WER on `en-us`/`es`/`fr`/`blend`). Set `max_chars = 350`, `deterministic_cpu = False` (observed `max_abs_diff` `0.063`–`0.108`), keep `blend`, frame `--stdin` `espeak-ng` batches with 6-phoneme sentinels so long/punctuated inputs stay 1:1 aligned, and strictly verify SHA-256 checksums for `bundled: true` revisions instead of trusting `.complete`. | Builder (T04.1) |
| 2026-12-13 | T06.1 | What dependency versions, cache config, and Electron binary install rules apply to `app/`? | Use latest stable Electron (`45.7.0`), pin every npm dependency to an exact version (no `^` or `~`), commit `app/package-lock.json`, check zero GPL/AGPL dependencies, do not create `.npmrc` (rely on `scripts/dev-env.*`), and accept Node 22 locally in cloud sessions while CI runs Node 24. Because `electron@45.7.0` has no built-in `postinstall` script and reads `electron_config_cache` instead of `ELECTRON_CACHE`, `app/package.json` runs `"postinstall": "install-electron"` and `scripts/dev-env.*` exports `electron_config_cache` alongside `ELECTRON_CACHE` so Electron downloads stay under `.cache/electron/`. | Orchestrator |
| 2026-12-13 | T06.1 | How are the app name, `userData` paths, and `SKALD_DEV_DATA` configured? | Set `"name": "skald"` and `"productName": "Skald"` in `app/package.json` so production `userData` resolves to `%APPDATA%\Skald` (Windows) and `~/.config/Skald` (Linux), matching `skald_core.storage.get_data_dir()`. When unpackaged (`!app.isPackaged`) and `SKALD_DEV_DATA` is set, call `app.setPath('userData', ...)` synchronously before `app.whenReady()`. Document production `userData` paths and dev redirection in `CLEANUP.md`. | Orchestrator |
| 2026-12-13 | T06.1 | What window options, security settings, and preload API does the T06.1 scaffold use? | Keep all `BrowserWindow` options in one named object in `app/src/main/window-options.ts` (`MAIN_WINDOW_BASE_OPTIONS` / `createMainWindowOptions`) so future Liquid Glass properties (`transparent`, `backgroundMaterial`, `frame`, `vibrancy`) can be added in one place (no glass/transparency work in T06.1). Set `contextIsolation: true`, `sandbox: true`, `nodeIntegration: false`, `webSecurity: true`, keep main logging off stdout, and expose only `window.skald.getAppVersion()` through `contextBridge`. Keep scope strictly to the scaffold (no Tailwind, Radix, Zustand, `electron-builder`, core manager, or RPC yet). | Orchestrator |
| 2026-12-13 | T06.1 | What CSP, navigation guards, and external URL rules apply in T06.1? | Production enforces strict `'self'` with documented `img-src 'self' data: blob:` and `media-src 'self' blob:` exceptions (no `'unsafe-inline'`, no `'unsafe-eval'`, no `ws:`); dev-only Vite HMR / React Fast Refresh relaxations (`'unsafe-inline'` and the active dev server `http:`/`ws:` origin) apply only when unpackaged with `ELECTRON_RENDERER_URL`. `setWindowOpenHandler` denies all new windows; `will-navigate` blocks everything outside the app's own dev origin or production `renderer/index.html`; `shell.openExternal` runs only via `src/main/external-urls.ts` for `https:` URLs with no credentials, default port, and an exact host match in the allowlist (starting with `github.com`). | Orchestrator |
| 2026-12-13 | T06.1 | How do setup scripts and GitHub Actions CI handle `app/`? | `scripts/setup.sh` and `scripts/setup.ps1` skip step 7 (`npm ci` in `app/`) when `SKALD_SKIP_APP=1`, which CI sets on the `core` and `worker` jobs only (local setup unchanged). In the `app` CI job, `actions/setup-node` uses `package-manager-cache: false` (since `.cache/npm` is managed explicitly), `.cache/electron` is cached alongside `.cache/npm`, and lint, typecheck, and Vitest tests run on `windows-latest` and `ubuntu-latest`. | Orchestrator |
| 2026-12-16 | T06.1 | Where must the production CSP `<meta>` sit in `index.html` (R1-1)? | T06.1 R1-1: the production CSP meta is the first element in `<head>` (`head-prepend`), because a meta CSP only applies to content after it. | Orchestrator |
| 2026-12-16 | T04.2 | Are `faster-whisper==1.2.1` + `av==18.1.1` allowed in `core[dev]` despite bundled GPL libraries in their PyPI wheels (Q1)? | T04.2: faster-whisper 1.2.1 + av 18.1.1 are dev/CI-only (core [dev] extra). av's PyPI wheels bundle GPL libx264/libx265, and ctranslate2 bundles libgomp (GCC RLE) and cudnn on Windows. They are never shipped, frozen or redistributed; D10 covers the shipped product. Orchestrator reading, not a legal opinion. | Orchestrator |
| 2026-12-17 | T04.2 | How are shared QC (`audio/qc.py`), text normalization, Whisper model pins, threshold calibration, and CI split structured for V4? | Shared C1.4 checks live in `core/skald_core/audio/qc.py` (`check_audio_qc` / `check_wav_qc`, checking empty/NaN/Inf, >2.0 s internal silence below -50 dBFS, >=0.1% full-scale clipping via `32766.5/32768.0`, and duration ratio 0.5–2.0); `evaluate_passage` checks silence/clipping/empty-or-NaN per chunk and `duration_ratio` over the passage so short dialogue tags (`"said he."`, 8 chars) are not misflagged by fixed ONNX onset/offset padding. `normalize_for_eval` normalizes NFC, lowercases, replaces dashes/slashes with spaces, strips Unicode punctuation, and keeps digits/numerals untouched on both sides (`"7"` vs `"seven"` counts as an error). Pinned MIT Whisper CTranslate2 models (`temperature=0.0`, CPU `int8`, forced language, `vad_filter=False`, lazy-imported only inside `skald_core/verify/`, Hugging Face/hf-xet caches kept under `SKALD_WHISPER_CACHE`/`.cache/whisper`): `Systran/faster-whisper-small` (`536b0662742c02347bc0e980a01041f333bce120`) for `en-us`, `en-gb`, `es`, `fr`, `it`, `pt-br` (`base` hallucinated 30s-boundary repetition loops on `en-us` at `temperature=0.0`), and `Systran/faster-whisper-medium` (`08e178d48790749d25932bbc082711ddcfdfbc4f`) for `hi`. Initial `kokoro/v1.0` thresholds in `selftest/thresholds.json` come from N=5 runs (`seeds 1001..1005`) using `ceil_0.01(max(worst + 0.05, worst * 1.5))`. `ci.yml` runs `en-us` (plus fake-adapter noise failure and isolation probes) on every commit (<60 s), `.github/workflows/cpu-models.yml` runs all 7 languages weekly/`workflow_dispatch`, and `slow.yml` ignores `tests/test_intelligibility.py`. | Builder (T04.2) |
| 2026-12-19 | T04.2 | How should Kokoro's non-English punctuation splitter handle numeric separators and short abbreviations (O-1, R1-1)? | In `worker/skald_worker/adapters/kokoro.py` (`_split_non_english_punct`), `.` or `,` between two digits (`1.425`, `3,5`, `1.000.000`, `12,345`) is not a split point, and `.` is not a split point when immediately after a case-sensitive whole-token match from closed per-language abbreviation lists (`fr`: `M, MM, Mme, Mlle, Mgr, Dr, St, Ste`; `es`: `Sr, Sra, Srta, D, Dª, Dr, Dra, Ud, Uds, Sto, Sta`; `pt-br`: `Sr, Sra, Srta, D, Dr, Dra, V, Ex, Exmo, Exma, Prof, Profa, Sto, Sta`; `it`: `Sig, Dott, Prof, S, V, On`; `hi`: none) and followed by whitespace and a word; sentence-final `.`, `...`, `—`, quotes, and `।` still split to preserve prosody tokens. | Orchestrator |
| 2026-12-16 | T05.1 | How do `worker.hello` and the contract suite handle clone-reference audio requirements? | Clone-capable adapters declare optional `clone_reference: { sample_rate, min_seconds, max_seconds }` in `worker.hello` (default bounds 5.0 and 30.0 s); adapters without `"clone"` omit it (`null`). `FakeAdapter` declares `{sample_rate: 24000, min_seconds: 5.0, max_seconds: 30.0}`, and `test_hello_contract` checks presence for clone-capable adapters and absence for non-clone adapters (e.g., Kokoro). SPEC B6 updated. | Orchestrator |
| 2026-12-16 | T05.1 | How are `VoiceProfile`, voice library storage, and `voices.delete` structured (amending T01.4's flat `consent`/`calibrated_cps`)? | `VoiceProfile` (`<userData>/voices/<v_xxxxxxxx>/voice.json`, atomic temp-file + `os.replace`) stores `calibration: {language, chars_per_second, sample_text} \| null`, `reference_sha256: str \| null`, and `consent: {granted: true, at: <UTC ISO>, statement: "I have the right to use this voice"} \| null`, replacing T01.4's flat `calibrated_cps` and `consent: bool`. `voices.delete` removes `<userData>/voices/<voice_id>/` and raises `SkaldError(..., code=INVALID_PARAMS)` for unknown or invalid IDs. | Orchestrator |
| 2026-12-16 | T05.1 | What exact pipeline order and ffmpeg settings apply to clone reference import? | In order: (a) local existing regular file only (2+ char URL schemes rejected as `unsupported_format`, Windows drive letters `C:\...` allowed); (b) `consent: true` required before touching disk (otherwise `-32602` via `INVALID_PARAMS`); (c)–(d) shared bundled ffmpeg helper (`skald_core/audio/ffmpeg.py`, reused by `rpc/system.py`) converts to mono at `clone_reference.sample_rate` and trims leading/trailing silence at −50 dBFS (`silenceremove` + `areverse`, preserving internal pauses); (e) check length after trimming against `min_seconds`/`max_seconds`; (f) two-pass EBU R128 `loudnorm` to −18 LUFS integrated / −3 dBTP true peak / LRA 11 into mono `PCM_16` WAV; (g) write `<userData>/voices/<id>/reference.wav` atomically, storing `"voices/<id>/reference.wav"` and its SHA-256 on the profile. Watermarks are never touched (D15). | Orchestrator |
| 2026-12-16 | T05.1 | How do `voices.list`, preset caching, and `voices.preview` calibration work? | `voices.list` returns saved library profiles plus preset voices for installed compatible checkpoints (T03.6 `.complete` installs plus SHA-256-verified `bundled: true` revisions such as Kokoro). Presets are cached per `(model, checkpoint, revision, adapter_version)` under `<userData>/voices/presets/`, calling `worker.voices` through `WorkerManager` on cache misses with `device_from_fit(fit)`. `voices.preview` (job, `{voice_id, language}`) renders a sample sentence from `skald_core/voices/samples.py` (covering all `FakeAdapter` and `KokoroAdapter` languages) to `<userData>/voices/<id>/preview.wav` (default fixed seed `42` in tests), rejects unknown or unsupported languages synchronously with `-32602`, and records `calibration` using C1.2-normalized Unicode code point length (`len(normalize(sample_text)) / duration_s`). | Orchestrator |
| 2026-12-16 | T05.1 | Were `workers/manager.py` T03.8 carries addressed in T05.1? | No: T05.1 did not need to touch `core/skald_core/workers/manager.py`, so per Orchestrator Decision 6 the T03.8 carries (exact spawn counts, sibling temp-cleanup test, 8 KB stderr cap, shutdown during a call) remain untouched for a follow-up. | Orchestrator |
| 2026-12-19 | T04.2 | [REVIEW] sign-off | Kokoro intelligibility thresholds approved by the Orchestrator (N=5, seeds 1001–1005, formula ceil_0.01(max(worst+0.05, worst×1.5))): en-us 0.05, en-gb 0.05, es 0.19, fr 0.19, hi 0.46, it 0.25, pt-br 0.22, as committed in selftest/thresholds.json. The first CPU Model Intelligibility run on master passed all 7 languages on Linux and Windows. | Orchestrator |
| 2026-12-19 | T05.1 | Can sync `voices.create` (clone import) block the serial RPC loop (R1-3)? | Known limit: sync `voices.create` (clone import) can block the RPC loop for pathological inputs, bounded by the 1 GiB / duration / ffmpeg-timeout caps; revisit if the UI shows it. | Orchestrator |
| 2026-12-22 | T04.3 | How is the `selftest` CLI structured, and how does it handle lazy imports and app-identical installs? | `core/skald_core/cli.py` runs as `python -m skald_core.cli selftest --models <ids \| all-gpu> [--packs <names>] [--catalog <path>] [--report <path>]`. It reuses `skald_core/verify/intelligibility.py` and `selftest/thresholds.json` without duplicating them. `faster-whisper` stays lazily imported; existing guard tests must pass plus a new probe asserting `import skald_core.cli` never loads `faster_whisper`, `av`, or `ctranslate2`. Packs and models install through `PackManager` and `install_model` (`use_cache=False` so `--catalog` is honored) with SHA verification; torch is never pip-installed separately. | Orchestrator |
| 2026-12-22 | T04.3 | How do the model-less smoke packs (`torch-cu12-smoke`, `torch-cpu-smoke`) run and pass? | `--packs torch-cu12-smoke` (and `--packs torch-cpu-smoke`) installs the pack via `PackManager`, runs the pack's `check.py` (which also reports `torch.version.cuda`), and records install time, torch and CUDA versions, and device. On a GPU runtime a CUDA pack passes only if CUDA is visible (`device` starts with `"cuda"`); the CPU smoke pack passes when `device == "cpu"`. | Orchestrator |
| 2026-12-22 | T04.3 | What does `--models all-gpu` select, which device does Kokoro use, and what metrics are recorded? | `all-gpu` selects every active catalog checkpoint with a non-null `cuda` hardware tier (printing `"No GPU models in the catalog yet."` and continuing without error when none exist). Kokoro always runs on CPU, even on Colab. If a GPU checkpoint does not fit the detected GPU (`hw.gpus` non-empty and `device == "cpu"`), it fails with its fit reason instead of silently running on CPU (R1-1). Per checkpoint, record install time, load time, RTF, WER/CER per passage and language, QC, pass/fail against `thresholds.json`, `fit_reason`, `torch`, `torch_cuda`, and peak VRAM (from the worker's `torch.cuda.max_memory_allocated` where torch is loaded; `null` for Kokoro). Environment records GPU name, driver, `driver_cuda` (from `nvidia-smi`), Python, onnxruntime, Skald, and adapter versions; each pack/checkpoint records its own `torch` and `torch_cuda` (R1-5). | Orchestrator |
| 2026-12-22 | T04.3 | What output files and exit code does `selftest` produce? | Writes `report.json` (documented `schema_version: 1` keys), `report.md` (summary table with a PASS/FAIL row per pack and checkpoint, passage details, and a final `**Overall: PASS/FAIL**` line), and WAV samples under `samples/` next to the report. Exits non-zero if any pack or checkpoint fails. | Orchestrator |
| 2026-12-22 | T04.3 | How are `selftest/selftest.ipynb`, `CONTRIBUTING.md`, and notebook CI structured? | `selftest/selftest.ipynb` (nbformat 4, GPU metadata, all outputs cleared, no secrets, never mounts Drive) states the safety rules in cell 0; cell 1 sets `BRANCH = "master"`, `MODELS = ["kokoro"]`, `PACKS = ["torch-cu12-smoke"]` and checks `nvidia-smi` (Colab stop message `"Runtime → Change runtime type → T4 GPU, then Run all again."`, Kaggle alternative message); cell 2 runs in order: clone at `BRANCH` → `python3 -I scripts/fetch_deps.py` (runtime Python) → prepend vendored Python 3.12 (`vendor/python/linux64/bin`) to `PATH` → `SKALD_SKIP_APP=1 bash scripts/setup.sh` (which skips the Node.js check when `SKALD_SKIP_APP=1`) → verify `core/.venv` Python 3.12.16; cell 3 runs the selftest with `PYTHON*`/`UV_*` stripped (never using Colab's preinstalled torch or extra `pip install`s), and cell 4 renders `report.md` plus `Audio` players. `CONTRIBUTING.md` adds a "Testing on a GPU" section with the Open in Colab badge, PR-branch instructions, and Kaggle alternative (T09.6 completes the file). CI (`core/tests/test_selftest_notebook.py`) checks valid JSON, nbformat 4, cleared outputs/execution counts, GPU metadata, safety rules, no `drive.mount`, no token-looking strings, `fetch_deps.py` before `setup.sh`, vendored Python `PATH` prepend, and streaming `Popen` helper. | Orchestrator |
| 2026-12-22 | T04.3 | Were `workers/manager.py` T03.8 carries addressed in T04.3? | No: T04.3 did not touch `core/skald_core/workers/manager.py` (peak VRAM fallback lives in `worker/skald_worker/protocol.py` without importing `torch`), so per Decision 8 the T03.8 carries remain untouched. | Orchestrator |
| 2026-12-23 | T04.3 | How is the skald_worker wheel installed into model packs (R1-2)? | T04.3 R1-2: model packs need the skald_worker wheel installed (B5 step 3); not done in T04.3 (smoke packs carry their own check.py). T04.4 prerequisite: one function locates the wheel (dev: built from ./worker; production: bundled, T09.x), models/installer.py passes worker_wheel to PackManager, and the selftest uses the same path. | Orchestrator |
| 2026-12-22 | T06.2 | How are the core command and environment variables resolved in dev and production? | `resolveCoreCommand()` in `app/src/main/core.ts` is the single function for both modes: dev runs `<repo>/core/.venv/(Scripts\|bin)/python -m skald_core`; production runs `<process.resourcesPath>/core/skald-core(.exe)` (finalized in T09.2). `buildCoreEnv()` inherits `process.env`, sets `SKALD_LOG_DIR=<userData>/logs`, `SKALD_DATA_DIR=<userData>` (already redirected to `SKALD_DEV_DATA` in dev by T06.1), and `SKALD_VENDOR` (repo `vendor/` in dev, `resourcesPath` in production), and sets `SKALD_STORAGE_DIR` only when the user chose a custom storage folder (omitted now because no setting exists yet). Paths with spaces are supported (`shell: false`). | Orchestrator |
| 2026-12-22 | T06.2 | How do stdio framing, malformed stdout, stderr logging, and startup `system.info` work? | Stdout uses a `StringDecoder('utf8')` line-buffered reader handling partial lines, multiple messages per chunk, and UTF-8 split across chunks; malformed or non-object lines are logged and ignored (never crash the app). Responses route by numeric `id`; notifications go to subscribers. Stderr appends to `<SKALD_LOG_DIR>/core.log` and rotates to `core.log.1` at 5 MiB (using `appendFileSync` so Windows rotation does not lock the file). Main never logs to stdout; on startup it calls `system.info` and writes versions to `<SKALD_LOG_DIR>/app.log` and stderr. Nothing is exposed to the renderer yet (T06.3 adds the typed bridge). | Orchestrator |
| 2026-12-22 | T06.2 | What request timeout, crash restart, shutdown tree-kill, and `powerSaveBlocker` rules apply? | Sync requests default to a 30 s timeout (configurable per call); on timeout, only that request rejects and its late response is ignored. On unexpected exit (or synchronous `spawn` throw), all pending requests reject, the old process tree is reaped best-effort, `core.crashed` is emitted, and the core restarts once; after a second crash within 60 s it stays down and keeps the error for the UI. Deliberate shutdown is not a crash. On app quit, repeated `before-quit` events keep calling `preventDefault()` while awaiting one shutdown promise, calling `app.exit(0)` only after it settles: main sends `system.shutdown`, then after 3 s kills the entire process tree without new npm dependencies: Windows spawns with `windowsHide: true` and kills with `taskkill /PID <pid> /T /F` (5 s timeout, falling back to `process.kill(pid, 'SIGKILL')` on non-zero exit/timeout; exit 128/`ESRCH` treated as success; state becomes `'failed'` if termination cannot be confirmed); POSIX spawns `detached: true` in its own process group and calls `process.kill(-pid, 'SIGKILL')`. `powerSaveBlocker` (`prevent-app-suspension`) tracks `job_id`s ONLY from `render.start`, `render.resume`, and `render.rerender` (not `render.status` or `render.plan`), removes each id on `job.finished`, and clears all ids on crash or exit. | Orchestrator |
| 2026-12-22 | T06.2 | How are the T06.1 security carry-overs (R1-5, R2-1) handled? | R1-5: `app/src/main/permissions.ts` sets default-deny `session.setPermissionRequestHandler` (`callback(false)`) and `setPermissionCheckHandler` (`false`); `navigation.ts` unconditionally calls `event.preventDefault()` on `will-attach-webview`. R2-1 (updated T06.2 round 2): ALL in-window navigation (`will-navigate`, `will-frame-navigate`, `will-redirect`) is block-only and never calls `shell.openExternal`; the only way to open the system browser is `window.open` / `target="_blank"` through `setWindowOpenHandler` (always `{ action: 'deny' }`, calling `shell.openExternal` only for allowlisted `https:` URLs). | Orchestrator |
| 2026-12-24 | T06.2 | How must the renderer open external links? | External links must use `target="_blank"` (or `window.open`); in-window navigation is always blocked. T06.4 provides a shared `ExternalLink` component. | Orchestrator |
| 2026-12-24 | T04.4 | T04.3 prerequisites (R1-2 worker wheel, R2-1, R2-2, R2-3) | One `resolve_worker_wheel()` helper locates the `skald_worker` wheel (dev: built deterministically from `./worker` into `.cache/worker-wheels/<hash16>/`; prod: bundled stub finalized in T09.x). `models/installer.py` and `cli.py` pass it to `PackManager` for packs without `check.py` (reinstalled when worker source digest changes). In selftest, a CUDA-only model on a 0-GPU host fails with `needs_nvidia_gpu`; the dead `torch_cuda` hello branch is removed; failed pack cells in `report.md` show `"failed"`. | Orchestrator |
| 2026-12-24 | T04.4 | Q1: How is Chatterbox integrated when PyPI `chatterbox-tts` 0.1.7 lacks V3/Nano and requires GPL-3.0 `pykakasi`? | (a) Mirror `resemble-ai/chatterbox` `src/chatterbox` @ `ab55923c27757c90cfcc407baa57dc25a7d25217` (MIT) verbatim into `worker/skald_worker/_vendor/chatterbox/` with attribution, `LICENSE`, `SOURCE.md`, `PATCHES.md` (incl. Patch 3 `__init__.py` `PackageNotFoundError` fallback), and `scripts/verify_chatterbox_mirror.py`. Imported lazily only by `adapters/chatterbox.py`. `packs/chatterbox/requirements.in` pins permissive binary-wheel deps (using `omegaconf==2.4.0` for binary wheels, `setuptools==80.10.2` for `resemble-perth`'s `pkg_resources` import, omitting `pykakasi` and unused `gradio`); `torchaudio` added to `make_locks.py`'s `PYTORCH_INDEX_ALLOWLIST`. D2 amended verbatim. | Orchestrator |
| 2026-12-24 | T04.4 | Q2: How are `ve`/`s3gen` pickle weights and runtime `Cangjie5_TC.json` downloads handled in Multilingual V3? | (a) Two minimal patches in `_vendor/chatterbox/`: (1) `mtl_tts.py` loads `ve.safetensors` and `s3gen.safetensors` (not `s3gen_v3`) via `load_safetensors`, verified tensor-for-tensor against `.pt`; catalog pins zero pickle files. (2) `models/tokenizers/tokenizer.py` reads `Cangjie5_TC.json` from the local pinned model directory so `_load_cangjie_mapping` makes no network requests (full offline V3 load was completed by R1-1 Patch 4, which makes `spacy_pkuseg.pkuseg()` lazy). | Orchestrator |
| 2026-12-24 | T04.4 | Q3 (★): How are mixed CPU/CUDA checkpoints, per-checkpoint languages, and unmeasured GPU VRAM represented? | (a) `CatalogCheckpoint` gains optional `hardware` and `languages` overrides; `CudaHardware.min_vram_gb` may be `null` (fit skips only the VRAM check; `validate --release` rejects `null`). Fit, installer, and `cli.py` (incl. R2-1) use effective per-checkpoint hardware. `catalog/catalog.schema.json` re-exported (`schema_version` stays 1). Chatterbox: `nano` CPU-only (`cuda: null`); `multilingual-v3` and `turbo` CUDA-only (`cpu: null`, `min_vram_gb: null` until Colab run); `turbo`/`nano` languages `en-us`, `en-gb`. | Orchestrator |
| 2026-12-24 | T04.4 | Q4: How are `exaggeration` and `cfg_weight` handled on Turbo and Nano? | (a) Schema keeps `exaggeration` (default `0.5`, range `0–2`) and `cfg_weight` (default `0.5`, range `0–1`) and passes them to `multilingual-v3`. On `turbo`/`nano`, pass `0.0` silently when left at defaults; log a warning to worker log (never stdout) only when the caller sets non-default values. | Orchestrator |
| 2026-12-24 | T04.4 | Q5a: Is Japanese (`ja`) advertised for Multilingual V3? | (a) Omit `ja` from Multilingual V3's advertised languages (22 languages total; later 21 after R1-1 omitted `zh`) because upstream requires GPL-3.0 `pykakasi` (D10); explain why in the model card and reject `ja` cleanly in the adapter. | Orchestrator |
| 2026-12-24 | T04.4 | Q5b (★): How are unmeasured GPU threshold rows represented and reported in `selftest`? | Provisional rows set `"provisional": true` with `max_error_rate: null` and optional `reference_cps: null`. While provisional, the duration-ratio QC check reports `"n/a (provisional)"` while silence, clipping, and NaN QC still run. `selftest` shows provisional rows as `PROVISIONAL` with overall `**Overall: PROVISIONAL — thresholds pending**` and exit code `0` unless something actually failed. | Orchestrator |
| 2026-12-26 | T04.4 | How are single-run (N=1) GPU intelligibility thresholds calculated for `chatterbox/multilingual-v3` and `chatterbox/turbo`? | Single-run (N=1) GPU baselines use `ceil_0.01(max(worst + 0.08, worst * 1.75))` (recorded alongside the N=5 formula in `selftest/thresholds.json`), because GPU output is non-deterministic and only one seed was run; values may be tightened from additional runs with Orchestrator approval (C3.5). Approved non-provisional `max_error_rate` from the Tesla T4 run (`5c939bc`): V3 `en-us 0.08`, `en-gb 0.10`, `es 0.27`, `fr 0.18`, `hi 0.67`, `it 0.60`, `pt-br 0.42`; Turbo `en-us 0.08`, `en-gb 0.08`. | Orchestrator |
| 2026-12-26 | T04.4 | How are missing `reference_cps` values handled on non-provisional threshold rows? | Non-provisional rows may set `reference_cps: null` only when explicitly flagged `"duration_uncalibrated": true`. The duration-ratio check reports `"n/a (uncalibrated)"` while silence, clipping, and NaN QC still run. `skald_core.catalog.validate --release` rejects provisional, `duration_uncalibrated`, or null-`reference_cps` rows for active checkpoints. `report.md` adds a `Chars/s` column per passage (and live selftest output prints `cps=...`) so future pasted reports carry the calibration values. | Orchestrator |
| 2026-12-26 | T04.4 | What CUDA hardware tier values are recorded for `chatterbox` from the Tesla T4 run? | From the 2026-12-26 T4 run (`5c939bc`, peak VRAM V3 `3725.7 MiB`, Turbo `3199.4 MiB`): `min_vram_gb` = `ceil_0.5(peak MiB × 1.25 / 1024)` → V3 `5.0`, Turbo `4.0` (model-level `4.0`); `rtf_reference` → V3 `1.13`, Turbo `0.57` (model-level `null`); `cuda.min_ram_gb: 8.0` is a policy figure (not measured), labeled as such in `docs/models/chatterbox.md`. | Orchestrator |
| 2026-12-26 | T04.4 | Were the T03.8 `workers/manager.py` carries resolved? | Yes (due because O-3 touched `manager.py`): crash/timeout tests assert exact spawn counts (`2`/`1`/`2`); temp-cleanup test plants sibling files verifying only `.<stem>.*.tmp.wav` is deleted; per-worker stderr tail is capped at `8192` UTF-8 bytes (`STDERR_TAIL_MAX_BYTES`); shutdown before or during an in-flight call raises `SkaldError("adapter_unavailable", ...)`. `WorkerLoadInfo` and `unload_idle` stay because they are actively used and tested. | Orchestrator |
| 2026-12-26 | T04.4 | R1-1: How is `spacy_pkuseg`'s eager download of `spacy_ontonotes.zip` into `~/.pkuseg` handled? | Option (b): add Patch 4 to `_vendor/chatterbox/models/tokenizers/tokenizer.py` to initialize `spacy_pkuseg.pkuseg()` lazily inside `ChineseCangjieConverter.__call__` (invoked only for `language_id == "zh"`), and drop `"zh"` from Multilingual V3's advertised languages (21 languages; requesting `zh` returns `INVALID_PARAMS`). Follow-up: pin the `spacy_pkuseg` segmenter model archive in the catalog before re-enabling `"zh"`. | Orchestrator |
| 2026-12-26 | T04.4 | R1-3: How are Apache-2.0 files inside the vendored Chatterbox mirror attributed and shipped? | The mirror is MIT, with 16 files under Apache-2.0 (WeNet / CosyVoice / Alibaba / Mobvoi / ESPnet / JHU). Ship `LICENSE-APACHE-2.0` alongside `LICENSE` in `worker/skald_worker/_vendor/chatterbox/` and `worker/pyproject.toml` `package-data` (upstream has no `NOTICE` file), list all 16 files in `SOURCE.md` and `docs/models/chatterbox.md`, and accept `LICENSE-APACHE-2.0` in `scripts/verify_chatterbox_mirror.py`. | Orchestrator |
| 2026-12-26 | T04.4 | O-4: What `reference_cps` values were calibrated from the 4th Colab T4 run on `84ea225`? | From the 2026-12-26T13:01:07Z T4 run on `84ea225` (Overall PASS 2/2; lazy-`pkuseg` V3 load verified on GPU): removed `duration_uncalibrated` and recorded `reference_cps` for `multilingual-v3` (`en-us 16.65`, `en-gb 16.84`, `es 16.77`, `fr 19.32`, `hi 13.66`, `it 17.87`, `pt-br 16.29`) and `turbo` (`en-us 15.0`, `en-gb 16.64`). Every `max_error_rate` stays unchanged. `catalog.validate --release` now fails only on `<3 active models`. | Orchestrator |
| 2026-12-24 | T04.5 | How are checkpoints with different capabilities in one family represented? | The catalog's checkpoint and the `worker.load` response each have a `capabilities` list that defaults to the family's; a checkpoint may only narrow it. `worker.hello` keeps the family list. `voices.list`, `voices.create`, the worker's own checks and the contract suite use the checkpoint's list. `voices.create` refuses a voice kind the checkpoint lacks (such as a clone on CustomVoice) with INVALID_PARAMS. Kokoro and the fake adapter are unaffected (tested). | Orchestrator |
| 2026-12-24 | T04.5 | How is the shared `Qwen3-TTS-Tokenizer-12Hz` pinned? | It isn't pinned separately. Every checkpoint repo ships a byte-identical `speech_tokenizer/`, so each checkpoint pins its own repo exactly as upstream ships it, with no schema change. Cost: 0.68 GB per extra checkpoint, 2.73 GB of repeats and 18.6 GB in total if all five are installed. Hard-linking identical files by SHA-256 in the installer is left to a later task. | Orchestrator |
| 2026-12-24 | T04.5 | Which dtype does `auto` mean for Qwen3-TTS? | bfloat16 on GPUs with native support (compute capability 8.0 or newer), else **float32**, not float16 as B6 says by default: upstream issue QwenLM/Qwen3-TTS#43 reports a CUDA assert during sampling with float16 on a Turing GPU, where float32 works. The GPU self-test measures the resulting VRAM on a T4. | Orchestrator |
| 2026-12-24 | T04.5 | Is there a CPU lock for Qwen3-TTS? | No. 0.6B CustomVoice measured RTF 6.2–7.0 on CPU (float32, 4 threads), above the limit of 3, so the pack is CUDA-only and the adapter declares `deterministic_cpu = False`. | Orchestrator |
| 2026-12-24 | T04.5 | Which pack dependencies needed a decision? | `torchaudio` (required by `qwen-tts`) joins the PyTorch-index allowlist in `make_locks.py`. `soxr` (LGPL-2.1-or-later, via `librosa`) is acceptable because the user's machine installs it from PyPI and Skald never ships it. The `sox` wrapper needs no SoX binary; its import warning and `qwen-tts`'s flash-attn message go to stderr, never stdout (tested). | Orchestrator |
| 2026-12-24 | T04.5 | How are Qwen3-TTS hardware figures and languages recorded before the GPU run? | VRAM and RTF stay null ("not measured") in the catalog until the owner's self-test; the null-able shape comes from T04.4. All 11 mapped languages are listed; `de`, `ja`, `ko`, `ru` and `zh` are "not yet verified" in the model card because no V4 passages exist. Hindi is not supported by the model. | Orchestrator |
| 2026-12-26 | T04.5 | What voice does V4 use for checkpoints without presets? | A `selftest/thresholds.json` row's `voice` may be a preset id, a clone (`{"kind": "clone", "clip": "cb_fr_female"}`) or a design (`{"kind": "design", "description": "…"}`); the harness calls `synthesize` or `design_sample` to match. Clone clips are T04.4's committed Kokoro-rendered starters (`worker/skald_worker/assets/chatterbox/`), whose `PROVENANCE.json` supplies the transcript, so no new audio is committed. Every Qwen3-TTS checkpoint × verified language has a provisional row (30 in total). | Orchestrator |
| 2026-12-26 | T04.5 | How are run-time model downloads prevented? | Every model worker and pack check starts with `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`, overriding the user's own values (`OFFLINE_ENV` in `packs/manager.py`). The V3 contract suite runs its worker with sockets blocked and an empty home directory, and fails on any connection attempt, so every adapter's real loading and tokenizer path is covered. | Orchestrator |
| 2026-12-26 | T04.5 | Which error does the Qwen3-TTS adapter return for an unsupported language? | INVALID_PARAMS with kind `unsupported_format`. | Orchestrator |
| 2026-12-27 | T04.5 | What thresholds and CUDA hardware values are recorded for `qwen3`? | From three self-test runs on `f61e9d8` (T4 float32: 0.6B and 1.7B; L4 bfloat16: 1.7B): `max_error_rate` = `ceil_0.01(max(worst + 0.08, worst × 1.75))`, where worst is the worse of the two runs for 1.7B; `reference_cps` = the measured value (the mean of the two runs for 1.7B). `min_vram_gb` = `ceil_0.5(peak MiB × 1.25 / 1024)` and `rtf_reference` come from the T4, because float32 needs about twice the VRAM of bfloat16. `cuda.min_ram_gb` (8.0 for 0.6B, 12.0 for 1.7B) is a policy figure, labeled as such in `docs/models/qwen3.md`. | Orchestrator |
| 2026-12-27 | T04.5 | When are a voice's style parameters checked (R1-1)? | At `voices.create`, with INVALID_PARAMS on `style_params`: a checkpoint without the `style` capability accepts none (except `speed` where it has the `speed` capability), and on an installed checkpoint names and values must match the adapter's `params_schema`. The schema is cached with the checkpoint's presets, so the model is loaded only if it isn't cached yet. An uninstalled checkpoint gets the capability check only. | Orchestrator |
| 2026-12-27 | T04.9 | Is slow Qwen3 rendering handled as its own task? | Yes: T04.9, before T05.4 and T05.5. It measures first (opt-in bench on a T4), then adds batched synthesis if some batch size gives ≥ 1.5× the batch-1 throughput with no error rate over its threshold. Thresholds don't change. Upstream check on this date: `qwen-tts` 0.1.1, our pin, is still the newest release, and the package on upstream's `main` branch is identical to it, so there is nothing to upgrade to. | Orchestrator |
| 2027-01-02 | T04.9 | Batching or two workers per GPU (Stage A acceptance)? | **Batching.** T4 bench, commit `4923c03`, 16 chunks of 8 to 245 characters. `0.6b-customvoice`: 5.51 characters/s one at a time, 13.56 (2.46×) at batch 4, 23.57 (4.27×) at batch 8, out of memory at 16. `1.7b-base`: 7.30 one at a time, 15.90 (2.18×) at batch 4, out of memory at 8. Two worker processes reached only 1.08× on 0.6B with twice the VRAM and ran out of memory on 1.7B, so B6's "one model worker at a time" stays. The profile explains it: the GPU is idle 53–61 % of the time, waiting for about 6,500 kernel launches per audio frame. | Orchestrator |
| 2027-01-02 | T04.9 | Which chunks may share a batch, and when may a checkpoint batch at all? | Same checkpoint, voice spec, style and language, up to `max_batch`. This is **provisional**: mixing languages and voices may be allowed later if the T4 self-test passes with mixed batches, which the self-test renders. A checkpoint declares `max_batch` > 1 only if its batched V4 passes every threshold on the T4; thresholds don't change for batches. | Orchestrator |
| 2027-01-02 | T04.9 | Why did `0.6b-customvoice` score 0.40 on en-us in the bench, at batch 4 and at batch 8? | Not our argument mapping, not padding and not language mixing. Both runs drew the same random numbers for their first four chunks, so the two equal scores are one result counted twice, and at batch 4 those chunks were all English. Replaying the T4's batches on a CPU with the GPU's random numbers turned the 8-character chunk `said he.` into 8.3 s of coughing. The same chunk alone, with the same numbers, gives the same samples, and alone with other seeds it ran over 4 s in 4 of 48 tries, so this is a weakness of the model on very short chunks. The replay still scored 0.0375 and 0.0250, so **the 0.40 itself was not reproduced on a CPU**; `selftest/bench_qwen3.py --batching-check` compares the same chunks alone and in both batches on a T4 and prints what Whisper heard. | Builder |
| 2027-01-02 | T04.9 | How does `qwen3` choose `max_batch` at load? | `(free VRAM after load − 1,024 MiB) ÷ 1,100 MiB`, between 1 and the largest size that fitted on a T4: 8 for 0.6B, 4 for 1.7B. 1,100 MiB is what one more maximum-length chunk needs in float32; in bfloat16 it is half. The speech decoder sets it: its window stops growing at 325 frames, which every chunk of 26 s or more fills. VoiceDesign stays at 1 because it only makes samples. Before scoring, the self-test renders one batch of `max_batch` chunks of `max_chars` characters to prove that the value fits. | Builder |

## Appendix 4 — Claude Code cloud environment

One environment named **Skald**, used by every Claude session (Orchestrator, Reviewers, Claude Builders). Other agents' cloud environments (e.g. Codex) need the same domains and tools.

**Where:** at claude.ai/code, the environment selector is the first control under the message box on the new-session screen → **New environment**.

**Network access:** **Custom**, with **Also include default list of common package managers** checked (covers PyPI, npm, GitHub including release downloads and raw files, and Ubuntu mirrors). **Allowed domains**, one per line:

```text
huggingface.co
*.huggingface.co
*.hf.co
download.pytorch.org
download-r2.pytorch.org
www.gutenberg.org
```

(Hugging Face's CDN hostnames change from time to time; if downloads fail, check the redirect host in the error and add it.)

**Environment variables:** none.

**Setup script:**

```bash
#!/bin/bash
# Skald cloud setup. Must exit 0 and finish within ~5 minutes so it gets cached.

# Python 3.12 — Ubuntu 24.04 normally has it; install with uv only if missing.
if ! command -v python3.12 >/dev/null 2>&1; then
  uv python install 3.12 || true
  P="$(uv python find 3.12 2>/dev/null)" && ln -sf "$P" /usr/local/bin/python3.12 || true
fi

# venv support for the system Python, plus the libraries Electron needs for headless tests (xvfb).
apt-get update -qq || true
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
  python3.12-venv xvfb libgtk-3-0t64 libnss3 libasound2t64 libgbm1 libxss1 libxtst6 >/dev/null 2>&1 || true

python3.12 --version || true
node --version || true
exit 0
```
