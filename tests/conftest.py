"""Shared pytest fixtures. Production code is unchanged."""

from __future__ import annotations

import gc
import json
import sys
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolate_server_quota_and_abuse_guards(tmp_path: Path, monkeypatch):
    """Keep persistent server quota/auth-limit DBs isolated per test (never pollute app/)."""
    guard_dir = tmp_path / "_guard_state"
    guard_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("AI_QUOTA_DIR", str(guard_dir))
    monkeypatch.setenv("AUTH_LIMITS_DIR", str(guard_dir))
    monkeypatch.setenv("LEMMATIZE_QUOTA_DIR", str(guard_dir))
    srv = sys.modules.get("account_server")
    if srv is not None:
        import ai_quota
        import auth_limits
        import lemmatize_quota

        monkeypatch.setattr(
            srv,
            "_AI_QUOTA_GUARD",
            ai_quota.PersistentAIQuotaGuard(db_path=str(guard_dir / "ai_quota.db")),
        )
        monkeypatch.setattr(
            srv,
            "_AUTH_ABUSE_GUARD",
            auth_limits.PersistentAuthAbuseGuard(db_path=str(guard_dir / "auth_limits.db")),
        )
        monkeypatch.setattr(
            srv,
            "_LEMMATIZE_GUARD",
            lemmatize_quota.PersistentLemmatizeGuard(db_path=str(guard_dir / "lemmatize_quota.db")),
        )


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


@pytest.fixture(autouse=True)
def _restore_account_token():
    """A test that signs in must not leave its token to the next test.

    Signing in and ``config.reload()`` set this global, also after a test's own patches
    are undone. A later test that fakes being signed out would then be half signed in.
    """
    before = getattr(sys.modules.get("config"), "ACCOUNT_TOKEN", "")
    yield
    config = sys.modules.get("config")
    if config is not None:
        config.ACCOUNT_TOKEN = before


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


@pytest.fixture
def window_thread():
    """End Tk objects only on the test thread, as the app does while its window is open.

    For tests that run a server or a sync worker in this process. If one of their threads
    collects a closed screen, from this test or an earlier file, its fonts wait for a Tk
    event loop that no test runs, and that thread stands still. Request this before the
    fixture that starts the thread, so that it ends after the thread has stopped.
    """
    import tk_lifetime

    gc.collect()
    with tk_lifetime.window_collection():
        yield
