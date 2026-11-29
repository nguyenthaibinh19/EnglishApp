"""Phase 20.1 local candidate activation and fail-closed isolation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import config
from adaptive_study import adaptive_integration_enabled
from local_candidate import (
    adaptive_study_authorized_for_frozen,
    candidate_isolation_error,
    is_local_candidate,
    sentence_simulated_ai_enabled,
    validate_candidate_data_root,
)


def _candidate_root(tmp_path: Path) -> Path:
    root = tmp_path / "20d1-candidate" / "data"
    root.mkdir(parents=True)
    return root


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
    monkeypatch.setattr(config, "SETTINGS_FILE", str(settings))
    monkeypatch.setattr(config, "data_dir", lambda: str(data))
    monkeypatch.setattr(config, "LOCK_SCREEN", False)
    config.clear_account()
    return data


def test_markers_detect_env_and_cli(monkeypatch, tmp_path):
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    monkeypatch.setattr(sys, "argv", ["python"])
    assert is_local_candidate(frozen=False) is False
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    assert is_local_candidate(frozen=False) is True
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    monkeypatch.setattr(sys, "argv", ["python", "--local-candidate"])
    assert is_local_candidate(frozen=False) is True
    monkeypatch.setattr(sys, "argv", ["python"])
    exe = tmp_path / "langstudyguard-local-candidate.exe"
    exe.write_bytes(b"x")
    monkeypatch.setattr(sys, "executable", str(exe), raising=False)
    assert is_local_candidate(frozen=True) is True
    plain = tmp_path / "langstudyguard.exe"
    plain.write_bytes(b"x")
    monkeypatch.setattr(sys, "executable", str(plain), raising=False)
    assert is_local_candidate(frozen=True) is False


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


def test_frozen_adaptive_only_with_candidate(monkeypatch, tmp_path):
    data = _isolate_candidate(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(
        "adaptive_study.adaptive_data_root_allowed",
        lambda data_root=None: (True, str(data)),
    )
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


def test_simulated_ai_flag_default_off(monkeypatch, tmp_path):
    _isolate_candidate(monkeypatch, tmp_path)
    assert sentence_simulated_ai_enabled() is False
    monkeypatch.setenv("LG_SENTENCE_SIMULATED_AI", "1")
    assert sentence_simulated_ai_enabled() is True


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
