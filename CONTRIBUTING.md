# Contributing to Skald

See `AGENTS.md` for repository rules and Builder workflow, and `SPEC.md` for architecture, defaults, and the task list.

> Note: task T09.6 completes the rest of this guide (full prerequisites, setup walkthrough, and PR checklist).

## Testing on a GPU

Skald uses a self-contained notebook at `selftest/selftest.ipynb` (see `SPEC.md` C3.6) to test engine packs and models on an NVIDIA GPU. It installs packs and models exactly as the desktop app does (`uv` + bundled Python + hash-locked lockfiles) and never uses Colab's preinstalled PyTorch.

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Guna210/Skald/blob/master/selftest/selftest.ipynb)

### Running on Google Colab (T4 GPU)

1. Click **Open in Colab** above to open `selftest/selftest.ipynb` from `master`.
2. Select **Runtime → Change runtime type → T4 GPU**.
3. In Cell 1, set:
   - `BRANCH`: `"master"` (or the PR branch to test — see below)
   - `MODELS`: e.g. `["kokoro"]` or `["all-gpu"]`
   - `PACKS`: e.g. `["torch-cu12-smoke"]`
4. Run **Runtime → Run all**. The notebook clones the repo at `BRANCH`, runs `scripts/fetch_deps.py` with the runtime Python, prepends the vendored Python 3.12 to `PATH`, runs `scripts/setup.sh`, runs `python -m skald_core.cli selftest`, and displays `report.md` plus audio players for every sample.

### Testing a pull request branch

- If the PR does **not** change `selftest/selftest.ipynb`, open the notebook from `master` using the badge above and set `BRANCH = "<pr-branch>"` in Cell 1 (task branch names contain `/`, which does not fit Colab's direct URL format reliably).
- If the PR **does** change `selftest/selftest.ipynb`, open it via **File → Open notebook → GitHub**, select `Guna210/Skald`, pick the PR branch, and open `selftest/selftest.ipynb`.

### Safety rules

- Never mount Google Drive in the notebook.
- Never put tokens, API keys, or secrets in any cell.
- Only run branches that have been reviewed.
- Clear all cell outputs before committing changes to `selftest/selftest.ipynb`.

### Running on Kaggle (alternative)

1. Import `selftest/selftest.ipynb` into a new Kaggle notebook.
2. Under **Settings**, enable **Internet** and select **Accelerator → GPU T4 x2** (or another NVIDIA GPU).
3. Set `BRANCH`, `MODELS`, and `PACKS` in Cell 1, then click **Run All**.

### Local CPU self-test

To run the same command locally on CPU (for example with Kokoro or the CPU smoke pack):

```bash
source scripts/dev-env.sh
core/.venv/bin/python -m skald_core.cli selftest --models kokoro --report .cache/selftest/report.json
core/.venv/bin/python -m skald_core.cli selftest --packs torch-cpu-smoke --report .cache/selftest-pack/report.json
```
