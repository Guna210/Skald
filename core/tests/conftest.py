"""Shared pytest fixtures for skald_core tests."""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest


@pytest.fixture
def short_tmp() -> Iterator[Path]:
    with tempfile.TemporaryDirectory(prefix="sk_", ignore_cleanup_errors=True) as tmp:
        yield Path(tmp)
