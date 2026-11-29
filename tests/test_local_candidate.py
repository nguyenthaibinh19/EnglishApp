"""Phase 20.1 local candidate activation and fail-closed isolation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import app_environment
import config
from adaptive_study import adaptive_integration_enabled
from local_candidate import (
    adaptive_study_authorized_for_frozen,
    authorize_local_candidate,
    candidate_isolation_error,
    candidate_markers_present,
    guest_boundary_active,
    is_local_candidate,
    refuse_candidate_network_access,
    sentence_simulated_ai_enabled,
    validate_candidate_data_root,
)


def _candidate_root(tmp_path: Path) -> Path:
    root = tmp_path / "20d1-candidate" / "data"
    root.mkdir(parents=True)
    return root


def _dev_manifest(tmp_path: Path, channel: str = "development"):
    path = tmp_path / "build_manifest.json"
    path.write_text(
        json.dumps(
            {
                "channel": channel,
                "version": "1.6.0",
                "commit_sha": "deadbeef",
                "built_at": "2026-11-29T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    return app_environment.BuildManifest(
        channel=channel,
        version="1.6.0",
        commit_sha="deadbeef",
        built_at="2026-11-29T00:00:00Z",
    )


def _isolate_candidate(monkeypatch, tmp_path: Path, *, adaptive: bool = True):
    data = _candidate_root(tmp_path)
    settings = data / "settings.json"
    settings.write_text("{}", encoding="utf-8")
    lang = data / "languages" / "nl"
    lang.mkdir(parents=True)
    (lang / "vocab.json").write_text("[]", encoding="utf-8")
    (lang / "progress.json").write_text(json.dumps({"words": {}}), encoding="utf-8")
    (lang / "attempts.jsonl").write_text("", encoding="utf-8")
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    monkeypatch.setenv("LOCK_SCREEN", "0")
    if adaptive:
        monkeypatch.setenv("LG_ADAPTIVE_STUDY", "1")
    else:
        monkeypatch.delenv("LG_ADAPTIVE_STUDY", raising=False)
    monkeypatch.delenv("LG_SENTENCE_SIMULATED_AI", raising=False)
    monkeypatch.delenv("LG_20D2_ISOLATED_RC", raising=False)
    monkeypatch.delenv("LG_PRODUCTION_ADAPTIVE_READY", raising=False)
    monkeypatch.setattr(config, "SETTINGS_FILE", str(settings))
    monkeypatch.setattr(config, "data_dir", lambda: str(data))
    monkeypatch.setattr(config, "LOCK_SCREEN", False)
    monkeypatch.setattr(
        app_environment,
        "load_build_manifest",
        lambda path=None: _dev_manifest(tmp_path),
    )
    config.clear_account()
    app_environment.reset_identity_cache()
    return data


def test_markers_detect_env_and_cli(monkeypatch, tmp_path):
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    monkeypatch.setattr(sys, "argv", ["python"])
    assert candidate_markers_present(frozen=False) is False
    assert is_local_candidate(frozen=False) is False
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    assert candidate_markers_present(frozen=False) is True
    # Marker alone without isolated root is not authorized.
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    assert is_local_candidate(frozen=False) is False
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    monkeypatch.setattr(sys, "argv", ["python", "--local-candidate"])
    assert candidate_markers_present(frozen=False) is True
    monkeypatch.setattr(sys, "argv", ["python"])
    exe = tmp_path / "langstudyguard-local-candidate.exe"
    exe.write_bytes(b"x")
    monkeypatch.setattr(sys, "executable", str(exe), raising=False)
    assert candidate_markers_present(frozen=True) is True
    plain = tmp_path / "langstudyguard.exe"
    plain.write_bytes(b"x")
    monkeypatch.setattr(sys, "executable", str(plain), raising=False)
    assert candidate_markers_present(frozen=True) is False


def test_data_root_requires_authorized_segment(tmp_path, monkeypatch):
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    bad = tmp_path / "other" / "data"
    bad.mkdir(parents=True)
    monkeypatch.setenv("LG_DATA_DIR", str(bad))
    ok, detail = validate_candidate_data_root()
    assert ok is False
    assert "20d1-candidate" in detail
    good = _candidate_root(tmp_path)
    monkeypatch.setenv("LG_DATA_DIR", str(good))
    ok, detail = validate_candidate_data_root()
    assert ok is True
    assert Path(detail) == good.resolve()


def test_fail_closed_when_marker_without_root(monkeypatch, tmp_path):
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    err = candidate_isolation_error()
    assert err
    assert "LG_DATA_DIR" in err or "20d1-candidate" in err


def test_production_channel_refuses_candidate_markers(monkeypatch, tmp_path):
    """Filename/env markers must not unlock a production frozen build."""
    data = _candidate_root(tmp_path)
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    monkeypatch.setenv("LG_ADAPTIVE_STUDY", "1")
    exe = tmp_path / "langstudyguard-local-candidate.exe"
    exe.write_bytes(b"x")
    monkeypatch.setattr(sys, "executable", str(exe), raising=False)
    monkeypatch.setattr(sys, "argv", ["langstudyguard-local-candidate.exe"])
    monkeypatch.setattr(
        app_environment,
        "load_build_manifest",
        lambda path=None: _dev_manifest(tmp_path, channel="production"),
    )
    ok, detail = authorize_local_candidate(frozen=True)
    assert ok is False
    assert "development" in detail
    assert is_local_candidate(frozen=True) is False
    assert adaptive_study_authorized_for_frozen() is False


def test_development_channel_authorizes_with_root(monkeypatch, tmp_path):
    data = _isolate_candidate(monkeypatch, tmp_path)
    exe = tmp_path / "langstudyguard-local-candidate.exe"
    exe.write_bytes(b"x")
    monkeypatch.setattr(sys, "executable", str(exe), raising=False)
    ok, detail = authorize_local_candidate(frozen=True)
    assert ok is True
    assert Path(detail) == data.resolve()
    assert is_local_candidate(frozen=True) is True


def test_frozen_adaptive_only_with_authorized_candidate(monkeypatch, tmp_path):
    data = _isolate_candidate(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(
        "adaptive_study.adaptive_data_root_allowed",
        lambda data_root=None: (True, str(data)),
    )
    exe = tmp_path / "langstudyguard-local-candidate.exe"
    exe.write_bytes(b"x")
    monkeypatch.setattr(sys, "executable", str(exe), raising=False)
    assert adaptive_study_authorized_for_frozen() is True
    assert adaptive_integration_enabled() is True
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    monkeypatch.setattr(sys, "argv", ["python"])
    monkeypatch.setattr(sys, "executable", str(tmp_path / "langstudyguard.exe"), raising=False)
    assert adaptive_study_authorized_for_frozen() is False
    assert adaptive_integration_enabled() is False


def test_ordinary_frozen_still_blocks_without_candidate(monkeypatch, tmp_path):
    data = tmp_path / "plain"
    data.mkdir()
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_ADAPTIVE_STUDY", "1")
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    monkeypatch.setattr(sys, "argv", ["python"])
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config, "data_dir", lambda: str(data))
    monkeypatch.setattr(
        "adaptive_study.adaptive_data_root_allowed",
        lambda data_root=None: (True, str(data)),
    )
    assert adaptive_integration_enabled() is False


def test_simulated_ai_never_on_production_channel(monkeypatch, tmp_path):
    _isolate_candidate(monkeypatch, tmp_path)
    monkeypatch.setenv("LG_SENTENCE_SIMULATED_AI", "1")
    identity = type(
        "I",
        (),
        {
            "is_production": True,
            "build_channel": "production",
            "rc_smoke": False,
            "local_candidate": False,
        },
    )()
    monkeypatch.setattr(app_environment, "get_identity", lambda: identity)
    assert sentence_simulated_ai_enabled() is False


def test_simulated_ai_ok_on_authorized_candidate(monkeypatch, tmp_path):
    _isolate_candidate(monkeypatch, tmp_path)
    monkeypatch.setenv("LG_SENTENCE_SIMULATED_AI", "1")
    identity = type(
        "I",
        (),
        {
            "is_production": False,
            "build_channel": "development",
            "rc_smoke": False,
            "local_candidate": True,
        },
    )()
    monkeypatch.setattr(app_environment, "get_identity", lambda: identity)
    # Source (non-frozen) authorized candidate path.
    assert sentence_simulated_ai_enabled() is True
    monkeypatch.delenv("LG_SENTENCE_SIMULATED_AI", raising=False)
    assert sentence_simulated_ai_enabled() is False


def test_guest_boundary_refuses_network(monkeypatch, tmp_path):
    _isolate_candidate(monkeypatch, tmp_path)
    assert guest_boundary_active() is True
    with pytest.raises(RuntimeError, match="guest synthetic|refuses"):
        refuse_candidate_network_access(action="login")


def test_account_client_refuses_local_candidate(monkeypatch, tmp_path):
    import account_client

    _isolate_candidate(monkeypatch, tmp_path)
    with pytest.raises(account_client.AccountError, match="Local candidate|guest"):
        account_client.login_session("owner", "secret")


def test_account_sync_bootstrap_skips_candidate(monkeypatch, tmp_path):
    from account_sync_bootstrap import maybe_start_account_sync

    _isolate_candidate(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "account_token", lambda: "tok")
    monkeypatch.setattr(config, "ACCOUNT_SERVER_URL", "http://127.0.0.1:8765")
    assert maybe_start_account_sync() is None


def test_updater_refuses_local_candidate(monkeypatch, tmp_path):
    import updater

    _isolate_candidate(monkeypatch, tmp_path)
    identity = type(
        "I",
        (),
        {
            "rc_smoke": False,
            "local_candidate": True,
            "runtime_environment": "development",
        },
    )()
    monkeypatch.setattr(config, "environment_identity", lambda: identity)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    assert updater.updates_allowed() is False
