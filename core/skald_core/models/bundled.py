"""Verification and CI/dev resolution helpers for bundled catalog revisions."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path, PurePosixPath

from skald_core import net
from skald_core.catalog.schema import _REPO_ROOT, Catalog, CatalogRevision, build_file_url
from skald_core.rpc import INVALID_PARAMS, SkaldError


def _is_safe_segment(segment: str) -> bool:
    return bool(
        segment
        and segment not in {".", ".."}
        and "/" not in segment
        and "\\" not in segment
        and "\x00" not in segment
    )


def _validate_segment(segment: str, label: str) -> str:
    if not _is_safe_segment(segment):
        raise SkaldError(
            "internal",
            "Invalid params",
            details=[
                {"loc": [label], "msg": f"Invalid {label}: {segment!r}", "type": "value_error"}
            ],
            code=INVALID_PARAMS,
        )
    return segment


def _safe_file_dest(base_dir: Path, rel_path: str) -> Path:
    if not rel_path or rel_path.startswith("/") or "\\" in rel_path or "\x00" in rel_path:
        raise SkaldError(
            "unsupported_format",
            f"Unsafe model file path: {rel_path!r}",
            details={"path": rel_path},
        )
    posix = PurePosixPath(rel_path)
    if any(part in {"", ".", ".."} for part in posix.parts):
        raise SkaldError(
            "unsupported_format",
            f"Unsafe model file path: {rel_path!r}",
            details={"path": rel_path},
        )
    base_resolved = base_dir.resolve()
    target = (base_resolved / Path(*posix.parts)).resolve()
    try:
        target.relative_to(base_resolved)
    except ValueError as exc:
        raise SkaldError(
            "unsupported_format",
            f"Model file path escapes revision directory: {rel_path!r}",
            details={"path": rel_path},
        ) from exc
    return base_dir / Path(*posix.parts)


def resolve_bundled_revision_dir(
    model_id: str,
    checkpoint_id: str,
    revision_id: str,
    *,
    bundled_models_dir: Path | None = None,
) -> Path:
    """Resolve `<bundled_models_dir>/<model_id>/<checkpoint_id>/<revision_id>`."""
    _validate_segment(model_id, "model_id")
    _validate_segment(checkpoint_id, "checkpoint_id")
    _validate_segment(revision_id, "revision_id")

    if bundled_models_dir is not None:
        base = bundled_models_dir
    else:
        env_dir = os.environ.get("SKALD_BUNDLED_MODELS_DIR", "").strip()
        if env_dir:
            base = Path(env_dir)
        else:
            meipass = getattr(sys, "_MEIPASS", None)
            base = (Path(meipass) if meipass else _REPO_ROOT) / "models"
    return base / model_id / checkpoint_id / revision_id


def default_bundled_dest_dir(model_id: str) -> Path | None:
    """Return the dev/CI destination override for a bundled model (e.g. Kokoro), or None."""
    env_kokoro = os.environ.get("SKALD_KOKORO_DIR", "").strip()
    env_bundled = os.environ.get("SKALD_BUNDLED_MODELS_DIR", "").strip()
    if model_id == "kokoro" and env_kokoro:
        return Path(env_kokoro)
    if model_id == "kokoro" and not env_bundled and not getattr(sys, "_MEIPASS", None):
        return _REPO_ROOT / ".cache" / "kokoro-models"
    return None


def verify_revision_files(rev: CatalogRevision, files_dir: Path) -> dict[str, str]:
    """Verify every file in `rev` exists inside `files_dir` and matches size + SHA-256."""
    if not files_dir.is_dir():
        raise SkaldError(
            "model_download_failed",
            f"Bundled model directory does not exist: {files_dir}",
            details={"files_dir": str(files_dir), "revision_id": rev.id},
            hint="Verify bundled model files are present.",
        )

    verified: dict[str, str] = {}
    for f_entry in rev.files:
        dest = _safe_file_dest(files_dir, f_entry.path)
        if not dest.is_file():
            raise SkaldError(
                "model_download_failed",
                f"Missing bundled model file {f_entry.path!r} in {files_dir}.",
                details={"files_dir": str(files_dir), "file": f_entry.path},
                hint="Restore or re-download bundled model files.",
            )
        actual_size, actual_sha = net._file_size_and_sha256(dest)
        if actual_size != f_entry.size or actual_sha != f_entry.sha256:
            raise SkaldError(
                "checksum_mismatch",
                f"Bundled model file {f_entry.path!r} failed SHA-256 verification.",
                details={
                    "file": f_entry.path,
                    "expected_size": f_entry.size,
                    "actual_size": actual_size,
                    "expected_sha256": f_entry.sha256,
                    "actual_sha256": actual_sha,
                },
                hint="The bundled model file is corrupted; restore or re-download it.",
            )
        verified[f_entry.path] = actual_sha
    return verified


def ensure_bundled_revision(
    model_id: str,
    checkpoint_id: str | None = None,
    revision_id: str | None = None,
    *,
    dest_dir: Path | None = None,
    dest_root: Path | None = None,
    catalog_path: Path | None = None,
    allow_download: bool = True,
) -> Path:
    """Download if needed (when allowed) and strictly SHA-verify a bundled catalog revision."""
    if catalog_path is None:
        meipass = getattr(sys, "_MEIPASS", None)
        cat_path = (Path(meipass) if meipass else _REPO_ROOT) / "catalog" / "catalog.json"
    else:
        cat_path = catalog_path

    catalog = Catalog.model_validate_json(cat_path.read_text(encoding="utf-8"))
    model = next((m for m in catalog.models if m.id == model_id), None)
    if model is None:
        raise SkaldError("internal", f"Unknown model {model_id!r} in {cat_path}.")

    target_cp_id = model.checkpoints[0].id if checkpoint_id is None else checkpoint_id
    cp = next((c for c in model.checkpoints if c.id == target_cp_id), None)
    if cp is None:
        raise SkaldError("internal", f"Unknown checkpoint {target_cp_id!r} for {model_id!r}.")

    target_rev_id = cp.default_revision if revision_id is None else revision_id
    rev = next((r for r in cp.revisions if r.id == target_rev_id), None)
    if rev is None:
        raise SkaldError(
            "internal", f"Unknown revision {target_rev_id!r} for {model_id}/{target_cp_id}."
        )
    if not rev.bundled:
        raise SkaldError(
            "internal",
            f"Revision {model_id}/{target_cp_id}/{target_rev_id} is not marked bundled.",
        )

    if dest_dir is not None:
        target_dir = dest_dir
    elif dest_root is not None:
        target_dir = dest_root / model.id / cp.id / rev.id
    else:
        target_dir = resolve_bundled_revision_dir(model.id, cp.id, rev.id)

    if allow_download:
        target_dir.mkdir(parents=True, exist_ok=True)
        for f_entry in rev.files:
            dest = _safe_file_dest(target_dir, f_entry.path)
            if dest.is_file():
                actual_size, actual_sha = net._file_size_and_sha256(dest)
                if actual_size == f_entry.size and actual_sha == f_entry.sha256:
                    continue
                dest.unlink(missing_ok=True)
            url = build_file_url(rev.source, f_entry.path)
            net.download(url, dest, sha256=f_entry.sha256, size=f_entry.size)

    verify_revision_files(rev, target_dir)
    return target_dir


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `python -m skald_core.models.bundled`."""
    parser = argparse.ArgumentParser(
        description="Fetch and/or SHA-256 verify bundled catalog model files."
    )
    parser.add_argument("--model", required=True, help="Catalog model id (e.g. kokoro).")
    parser.add_argument("--checkpoint", default=None, help="Checkpoint id (default: first).")
    parser.add_argument(
        "--revision", default=None, help="Revision id (default: checkpoint default)."
    )
    parser.add_argument("--dest", type=Path, default=None, help="Flat destination folder.")
    parser.add_argument(
        "--dest-root",
        type=Path,
        default=None,
        help="Structured root folder (`<dest-root>/<model>/<cp>/<rev>`).",
    )
    parser.add_argument("--catalog", type=Path, default=None, help="Path to catalog.json.")
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify existing files without downloading.",
    )
    args = parser.parse_args(argv)
    try:
        target = ensure_bundled_revision(
            args.model,
            args.checkpoint,
            args.revision,
            dest_dir=args.dest,
            dest_root=args.dest_root,
            catalog_path=args.catalog,
            allow_download=not args.verify_only,
        )
    except (SkaldError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Verified bundled model {args.model!r} in {target}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
