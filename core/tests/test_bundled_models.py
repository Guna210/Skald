"""Tests for bundled revision SHA-256 verification (never skipped in dev or CI)."""

from __future__ import annotations

import hashlib
import http.server
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from skald_core.catalog.client import annotate_catalog
from skald_core.catalog.schema import Catalog, CatalogRevision
from skald_core.models.bundled import (
    ensure_bundled_revision,
    resolve_bundled_revision_dir,
    verify_revision_files,
)
from skald_core.models.bundled import (
    main as bundled_main,
)
from skald_core.rpc import SkaldError
from skald_core.schemas import HardwareInfo


@contextmanager
def _run_server(files: dict[str, bytes]) -> Iterator[str]:
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def do_GET(self) -> None:
            rel = self.path.lstrip("/")
            if rel not in files:
                self.send_response(404)
                self.end_headers()
                return
            data = files[rel]
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    class _Server(http.server.ThreadingHTTPServer):
        daemon_threads = True

    server = _Server(("127.0.0.1", 0), Handler)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
    )
    thread.start()
    try:
        yield f"http://127.0.0.1:{int(server.server_address[1])}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _cpu_hw() -> HardwareInfo:
    return HardwareInfo(
        os="Linux",
        cpu_model="CPU",
        physical_cores=4,
        logical_cores=4,
        ram_total_bytes=16 * 1024**3,
        ram_free_bytes=8 * 1024**3,
        disk_free_bytes=50 * 1024**3,
        gpus=[],
    )


def _sample_catalog_dict(model_bytes: bytes, voices_bytes: bytes) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "min_app_version": "0.1.0",
        "updated_at": "2026-12-14",
        "models": [
            {
                "id": "kokoro",
                "name": "Kokoro-82M",
                "status": "active",
                "family_adapter": "kokoro",
                "pack": None,
                "summary": "Bundled Kokoro model",
                "license": {
                    "name": "Apache-2.0",
                    "url": "https://www.apache.org/licenses/LICENSE-2.0",
                    "commercial": True,
                },
                "languages": ["en-us"],
                "capabilities": ["presets", "blend", "speed"],
                "hardware": {"cpu": {"min_ram_gb": 4.0, "rtf_reference": 0.7}, "cuda": None},
                "notes": {"watermark": None},
                "checkpoints": [
                    {
                        "id": "v1.0",
                        "max_chars": 350,
                        "default_revision": "model-files-v1.1",
                        "revisions": [
                            {
                                "id": "model-files-v1.1",
                                "bundled": True,
                                "min_adapter_version": "0.1.0",
                                "source": {
                                    "host": "github-release",
                                    "repo": "thewh1teagle/kokoro-onnx",
                                    "ref": "model-files-v1.1",
                                },
                                "files": [
                                    {
                                        "path": "kokoro-v1.0.fp16.onnx",
                                        "format": "onnx",
                                        "size": len(model_bytes),
                                        "sha256": hashlib.sha256(model_bytes).hexdigest(),
                                    },
                                    {
                                        "path": "voices-v1.0.bin",
                                        "format": "npz",
                                        "size": len(voices_bytes),
                                        "sha256": hashlib.sha256(voices_bytes).hexdigest(),
                                    },
                                ],
                                "changelog": "Bundled v1.0",
                            }
                        ],
                    }
                ],
            }
        ],
    }


def test_bundled_revision_always_verifies_sha_and_detects_tamper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_data = b"fake-onnx-payload-bytes" * 4
    voices_data = b"fake-voices-payload-bytes" * 3
    catalog = Catalog.model_validate(_sample_catalog_dict(model_data, voices_data))
    rev = CatalogRevision.model_validate(catalog.models[0].checkpoints[0].revisions[0].model_dump())

    bundled_root = tmp_path / "bundled_models"
    monkeypatch.setenv("SKALD_BUNDLED_MODELS_DIR", str(bundled_root))
    rev_dir = resolve_bundled_revision_dir("kokoro", "v1.0", "model-files-v1.1")
    rev_dir.mkdir(parents=True)

    # 1. Even with a .complete marker present, missing files fail verification -> installed=False.
    (rev_dir / ".complete").write_text("{}", encoding="utf-8")
    with pytest.raises(SkaldError) as exc_missing:
        verify_revision_files(rev, rev_dir)
    assert exc_missing.value.kind == "model_download_failed"

    view_missing = annotate_catalog(
        catalog,
        source="bundled",
        adapter_versions={"kokoro": "0.1.0"},
        models_root=tmp_path / "storage_models",
        hardware=_cpu_hw(),
    )
    assert view_missing.models[0].installed is False

    # 2. Write valid files -> verify succeeds and installed=True.
    (rev_dir / "kokoro-v1.0.fp16.onnx").write_bytes(model_data)
    (rev_dir / "voices-v1.0.bin").write_bytes(voices_data)
    verified = verify_revision_files(rev, rev_dir)
    assert verified["kokoro-v1.0.fp16.onnx"] == hashlib.sha256(model_data).hexdigest()

    view_ok = annotate_catalog(
        catalog,
        source="bundled",
        adapter_versions={"kokoro": "0.1.0"},
        models_root=tmp_path / "storage_models",
        hardware=_cpu_hw(),
    )
    assert view_ok.models[0].installed is True

    # 3. Flip 1 byte in model file -> checksum_mismatch and installed=False.
    tampered = bytearray(model_data)
    tampered[0] ^= 0xFF
    (rev_dir / "kokoro-v1.0.fp16.onnx").write_bytes(bytes(tampered))

    with pytest.raises(SkaldError) as exc_bad:
        verify_revision_files(rev, rev_dir)
    assert exc_bad.value.kind == "checksum_mismatch"

    view_tampered = annotate_catalog(
        catalog,
        source="bundled",
        adapter_versions={"kokoro": "0.1.0"},
        models_root=tmp_path / "storage_models",
        hardware=_cpu_hw(),
    )
    assert view_tampered.models[0].installed is False


def test_ensure_bundled_revision_downloads_verifies_and_recovers_tamper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_data = b"bundled-kokoro-onnx" * 10
    voices_data = b"bundled-kokoro-voices" * 8
    cat_path = tmp_path / "catalog.json"
    cat_path.write_text(
        json.dumps(_sample_catalog_dict(model_data, voices_data)),
        encoding="utf-8",
    )
    dest_dir = tmp_path / "kokoro-cache"

    with _run_server(
        {
            "kokoro-v1.0.fp16.onnx": model_data,
            "voices-v1.0.bin": voices_data,
        }
    ) as base_url:
        monkeypatch.setattr(
            "skald_core.models.bundled.build_file_url",
            lambda _src, fp: f"{base_url}/{fp.lstrip('/')}",
        )
        ensure_bundled_revision("kokoro", dest_dir=dest_dir, catalog_path=cat_path)
        assert (dest_dir / "kokoro-v1.0.fp16.onnx").read_bytes() == model_data

        # Verify-only CLI passes when valid.
        assert (
            bundled_main(
                [
                    "--model",
                    "kokoro",
                    "--dest",
                    str(dest_dir),
                    "--catalog",
                    str(cat_path),
                    "--verify-only",
                ]
            )
            == 0
        )

        # Corrupt 1 byte -> verify-only fails (1), ensure re-downloads & heals.
        bad = bytearray(model_data)
        bad[5] ^= 0x01
        (dest_dir / "kokoro-v1.0.fp16.onnx").write_bytes(bytes(bad))
        assert (
            bundled_main(
                [
                    "--model",
                    "kokoro",
                    "--dest",
                    str(dest_dir),
                    "--catalog",
                    str(cat_path),
                    "--verify-only",
                ]
            )
            == 1
        )

        ensure_bundled_revision("kokoro", dest_dir=dest_dir, catalog_path=cat_path)
        assert (dest_dir / "kokoro-v1.0.fp16.onnx").read_bytes() == model_data
