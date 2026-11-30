"""Shared pytest fixtures. Production code is unchanged."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _clear_phase20_runtime_markers(monkeypatch):
    """Prevent leaked shell env from activating Phase 20.1/20.2 trial modes."""
    for name in (
        "LG_20D2_ISOLATED_RC",
        "LG_PRODUCTION_ADAPTIVE_READY",
        "LG_LOCKED_ADAPTIVE_READY",
        "LG_LOCAL_CANDIDATE",
        "LG_SENTENCE_SIMULATED_AI",
        "LG_20D3_NETWORK_REFUSED",
        "LG_RC_SMOKE",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def vocab_file(tmp_path: Path) -> Path:
    path = tmp_path / "vocab.json"
    path.write_text(
        json.dumps(
            [
                {"word": "de fiets", "vi": "xe đạp"},
                {"word": "het huis", "vi": "ngôi nhà"},
                {"word": "de trein", "vi": "tàu hỏa"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def empty_progress_file(tmp_path: Path) -> Path:
    return tmp_path / "progress.json"
