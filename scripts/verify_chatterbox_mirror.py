"""Verify worker/skald_worker/_vendor/chatterbox against SOURCE.md (and optionally upstream).

Offline mode (default): checks that every file matches its recorded SHA-256 in SOURCE.md and
no unexpected extra files exist.
Online mode (--online): downloads resemble-ai/chatterbox at the pinned commit and checks that
every file except those listed in PATCHES.md is byte-identical to upstream.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MIRROR_DIR = REPO_ROOT / "worker" / "skald_worker" / "_vendor" / "chatterbox"
UPSTREAM_REPO = "resemble-ai/chatterbox"
UPSTREAM_SHA = "ab55923c27757c90cfcc407baa57dc25a7d25217"
PATCHED_FILES: frozenset[str] = frozenset(
    {"__init__.py", "mtl_tts.py", "models/tokenizers/tokenizer.py"}
)
EXTRA_LOCAL_FILES: frozenset[str] = frozenset({"LICENSE-APACHE-2.0"})
METADATA_FILES: frozenset[str] = frozenset({"SOURCE.md", "PATCHES.md"})

_MANIFEST_ROW_RE = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*`([0-9a-f]{64})`\s*\|\s*$")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_source_manifest(source_md: Path) -> dict[str, str]:
    """Read `(relpath -> sha256)` entries from the manifest table in SOURCE.md."""
    manifest: dict[str, str] = {}
    for line in source_md.read_text(encoding="utf-8").splitlines():
        match = _MANIFEST_ROW_RE.match(line.strip())
        if match:
            manifest[match.group(1)] = match.group(2)
    return manifest


def _actual_files(mirror_dir: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for path in sorted(mirror_dir.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
            continue
        rel = path.relative_to(mirror_dir).as_posix()
        if rel in METADATA_FILES:
            continue
        found[rel] = path
    return found


def _check_patch4_lazy_segmenter(mirror_dir: Path) -> list[str]:
    """Verify Patch 4 is documented and ChineseCangjieConverter.__init__ is lazy."""
    errors: list[str] = []
    patches_md = mirror_dir / "PATCHES.md"
    if not patches_md.is_file() or "Patch 4" not in patches_md.read_text(encoding="utf-8"):
        errors.append("PATCHES.md is missing Patch 4 documentation.")
    tok_path = mirror_dir / "models" / "tokenizers" / "tokenizer.py"
    if not tok_path.is_file():
        return errors
    tree = ast.parse(tok_path.read_text(encoding="utf-8"), filename=str(tok_path))
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "ChineseCangjieConverter":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == "__init__":
                    for sub in ast.walk(item):
                        if (
                            isinstance(sub, ast.Call)
                            and isinstance(sub.func, ast.Attribute)
                            and sub.func.attr == "_init_segmenter"
                        ):
                            errors.append(
                                "Patch 4 violated: ChineseCangjieConverter.__init__ calls "
                                "_init_segmenter() eagerly."
                            )
    return errors


def verify_offline(mirror_dir: Path = MIRROR_DIR) -> list[str]:
    errors: list[str] = []
    source_md = mirror_dir / "SOURCE.md"
    if not source_md.is_file():
        return [f"Missing SOURCE.md at {source_md}"]
    manifest = parse_source_manifest(source_md)
    if not manifest:
        return [f"No SHA-256 manifest rows found in {source_md}"]

    actual = _actual_files(mirror_dir)
    for rel in sorted(EXTRA_LOCAL_FILES - set(actual)):
        errors.append(f"Missing required local license file: {rel}")
    for rel in sorted(set(manifest) - set(actual)):
        errors.append(f"Missing mirrored file: {rel}")
    for rel in sorted(set(actual) - set(manifest)):
        errors.append(f"Unexpected extra file in mirror: {rel}")
    for rel in sorted(set(manifest) & set(actual)):
        digest = _sha256(actual[rel].read_bytes())
        if digest != manifest[rel]:
            errors.append(f"SHA-256 mismatch for {rel}: expected {manifest[rel]}, got {digest}")
    errors.extend(_check_patch4_lazy_segmenter(mirror_dir))
    return errors


def verify_online(mirror_dir: Path = MIRROR_DIR) -> list[str]:
    errors = verify_offline(mirror_dir)
    url = f"https://github.com/{UPSTREAM_REPO}/archive/{UPSTREAM_SHA}.tar.gz"
    req = urllib.request.Request(url, headers={"User-Agent": "skald-verify-mirror"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        tar_bytes = resp.read()

    prefix = f"chatterbox-{UPSTREAM_SHA}/"
    upstream_files: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            if member.name == f"{prefix}LICENSE":
                rel = "LICENSE"
            elif member.name.startswith(f"{prefix}src/chatterbox/") and member.name.endswith(".py"):
                rel = member.name[len(f"{prefix}src/chatterbox/") :]
            else:
                continue
            extracted = tf.extractfile(member)
            assert extracted is not None
            upstream_files[rel] = extracted.read()

    actual = _actual_files(mirror_dir)
    for rel in sorted(set(upstream_files) - set(actual)):
        errors.append(f"Upstream file missing from mirror: {rel}")
    for rel in sorted((set(actual) - EXTRA_LOCAL_FILES) - set(upstream_files)):
        errors.append(f"Mirror file not present upstream: {rel}")
    for rel in sorted(set(upstream_files) & set(actual)):
        local_bytes = actual[rel].read_bytes()
        if rel in PATCHED_FILES:
            if local_bytes == upstream_files[rel]:
                errors.append(f"Expected patch missing in {rel} (identical to upstream)")
        elif local_bytes != upstream_files[rel]:
            errors.append(f"Unpatched file differs from upstream {UPSTREAM_SHA}: {rel}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--online",
        action="store_true",
        help="Download upstream tarball at pinned SHA and diff every file.",
    )
    parser.add_argument(
        "--mirror-dir",
        type=Path,
        default=MIRROR_DIR,
        help="Path to the vendored chatterbox directory.",
    )
    args = parser.parse_args(argv)
    errors = verify_online(args.mirror_dir) if args.online else verify_offline(args.mirror_dir)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    mode = "online" if args.online else "offline"
    print(f"Chatterbox mirror OK ({mode}, {UPSTREAM_SHA[:10]}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
