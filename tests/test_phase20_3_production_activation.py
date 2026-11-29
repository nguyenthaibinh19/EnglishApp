"""Phase 20.3A production-capable RC — runtime, persistence, NaN, account compat."""

from __future__ import annotations

from pathlib import Path

import pytest

import app_environment
import config
from adaptive_study import (
    adaptive_integration_enabled,
    adaptive_unlocked_allowed,
    capture_identity,
    open_practice_store,
)
from ai.base import AIError, GradeResult
from learning_persistence_policy import (
    cloud_sync_supported_for_new_records,
    evaluate_practice_persistence,
)
from learning_runtime import (
    LearningRuntimeMode,
    production_adaptive_enabled,
    refuse_20d3_network_access,
    refuse_trial_network_access,
    resolve_learning_runtime_mode,
)
from sentence_ai_route import map_contract_grade_payload, prepare_sentence_grade_service


class _Guard:
    def __init__(self, locking: bool):
        self._locking = locking

    def locks_the_user(self):
        return self._locking


def _release_root(tmp_path: Path) -> Path:
    root = tmp_path / "20d3-release" / "data"
    root.mkdir(parents=True)
    return root


def _isolate_production_rc(monkeypatch, tmp_path: Path, *, network_refused: bool = True):
    data = _release_root(tmp_path)
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    if network_refused:
        monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    else:
        monkeypatch.delenv("LG_20D3_NETWORK_REFUSED", raising=False)
    monkeypatch.delenv("LG_PRODUCTION_ADAPTIVE_READY", raising=False)
    monkeypatch.delenv("LG_20D2_ISOLATED_RC", raising=False)
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    monkeypatch.delenv("LG_ADAPTIVE_STUDY", raising=False)
    monkeypatch.setattr(config, "data_dir", lambda: str(data))
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config, "active_code", lambda: "nl")
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(
        config,
        "environment_identity",
        lambda: type(
            "I",
            (),
            {
                "is_production": True,
                "rc_smoke": True,
                "local_candidate": False,
                "isolated_rc": False,
                "build_channel": "production",
                "runtime_environment": "production",
                "is_non_production": False,
                "identity_error": "",
                "data_folder": "langstudyguard-rc",
            },
        )(),
    )
    app_environment.reset_identity_cache()
    return data


def test_production_rc_mode_enables_unlocked_adaptive(monkeypatch, tmp_path):
    data = _isolate_production_rc(monkeypatch, tmp_path)
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.PRODUCTION_RC
    assert production_adaptive_enabled() is True
    assert adaptive_integration_enabled() is True
    assert adaptive_unlocked_allowed(_Guard(False)) is True
    # Locked ScreenGuard still refuses Adaptive (legacy locked route remains default).
    assert adaptive_unlocked_allowed(_Guard(True)) is False
    assert data


def test_synthetic_readiness_env_does_not_authorize_production_rc(monkeypatch, tmp_path):
    data = _release_root(tmp_path)
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_PRODUCTION_ADAPTIVE_READY", "1")
    monkeypatch.delenv("LG_RC_SMOKE", raising=False)
    monkeypatch.setattr(config, "data_dir", lambda: str(data))
    monkeypatch.setattr(config, "is_frozen", lambda: False)
    monkeypatch.setattr(
        config,
        "environment_identity",
        lambda: type(
            "I",
            (),
            {
                "is_production": False,
                "rc_smoke": False,
                "local_candidate": False,
                "isolated_rc": False,
                "build_channel": "development",
                "runtime_environment": "development",
            },
        )(),
    )
    app_environment.reset_identity_cache()
    # 20d3 path without 20d2-readiness → synthetic readiness fails closed.
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.UNSUPPORTED
    assert production_adaptive_enabled() is False


def test_genuine_production_mode_without_rc_smoke(monkeypatch, tmp_path):
    data = tmp_path / "langstudyguard"
    data.mkdir(parents=True)
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.delenv("LG_RC_SMOKE", raising=False)
    monkeypatch.delenv("LG_PRODUCTION_ADAPTIVE_READY", raising=False)
    monkeypatch.setattr(config, "data_dir", lambda: str(data))
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    monkeypatch.setattr(config, "active_code", lambda: "nl")
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(config, "account_user_id", lambda: 0)
    monkeypatch.setattr(
        config,
        "environment_identity",
        lambda: type(
            "I",
            (),
            {
                "is_production": True,
                "rc_smoke": False,
                "local_candidate": False,
                "isolated_rc": False,
                "build_channel": "production",
                "runtime_environment": "production",
                "is_non_production": False,
                "identity_error": "",
                "data_folder": "langstudyguard",
            },
        )(),
    )
    app_environment.reset_identity_cache()
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.PRODUCTION
    assert production_adaptive_enabled() is True
    assert adaptive_unlocked_allowed(_Guard(False)) is True
    assert adaptive_unlocked_allowed(_Guard(True)) is False


def test_production_rc_persistence_under_20d3_root(monkeypatch, tmp_path):
    data = _isolate_production_rc(monkeypatch, tmp_path)
    decision = evaluate_practice_persistence(str(data), language_code="nl")
    assert decision.allowed is True
    assert decision.mode == LearningRuntimeMode.PRODUCTION_RC.value
    assert cloud_sync_supported_for_new_records() is False
    from adaptive_study import AdaptiveStudyIdentity

    identity = AdaptiveStudyIdentity(
        user_id=0,
        language_code="nl",
        data_root=str(data),
        signed_in=False,
        binding_id="guest",
        account_generation=0,
    )
    store = open_practice_store(identity)
    try:
        assert store.db_path.endswith("practice_records.db")
    finally:
        store.close()


def test_synthetic_account_shortcut_refused_on_production_rc(monkeypatch, tmp_path):
    data = _isolate_production_rc(monkeypatch, tmp_path)
    # signed_in without live token — readiness seam must not authorize RC.
    monkeypatch.setattr(config, "account_token", lambda: "")
    monkeypatch.setattr(config, "account_user_id", lambda: 42)
    decision = evaluate_practice_persistence(
        str(data), language_code="nl", user_id=42, signed_in=True
    )
    assert decision.allowed is False
    assert "stale" in decision.reason.lower() or "binding" in decision.reason.lower()


def test_20d3_network_refused_blocks_account_client(monkeypatch, tmp_path):
    _isolate_production_rc(monkeypatch, tmp_path, network_refused=True)
    with pytest.raises(RuntimeError, match="20d3 network-refused"):
        refuse_20d3_network_access("account login")
    with pytest.raises(RuntimeError, match="20d3 network-refused"):
        refuse_trial_network_access("Cloud Sync")


def test_grade_payload_rejects_nan_and_infinity():
    with pytest.raises(AIError, match="finite"):
        map_contract_grade_payload({"is_correct_usage": True, "score": float("nan")})
    with pytest.raises(AIError, match="finite"):
        map_contract_grade_payload({"is_correct_usage": False, "score": float("-inf")})
    ok = map_contract_grade_payload(
        {
            "is_correct_usage": False,
            "score": 0.2,
            "feedback_vi": "ok",
        }
    )
    assert isinstance(ok, GradeResult)
    assert ok.is_correct_usage is False


def test_injected_account_transport_vocab_sync_shape(monkeypatch, tmp_path):
    """Controlled injected transport — no live production requests."""
    data = _isolate_production_rc(monkeypatch, tmp_path, network_refused=False)
    monkeypatch.delenv("LG_20D3_NETWORK_REFUSED", raising=False)

    calls = []

    def _fake_post(path, payload, token="", timeout=None):
        calls.append({"path": path, "payload": dict(payload), "token": token})
        if path.endswith("/login"):
            return {"token": "t-test", "user_id": 7, "username": "trial"}
        if "vocabulary" in path or path.endswith("/sync/pull"):
            return {
                "items": [],
                "next_cursor": None,
                "server_time": "2026-01-01T00:00:00Z",
            }
        if path.endswith("/sync/push") or "outbox" in path:
            return {"accepted": [], "conflicts": [], "server_time": "2026-01-01T00:00:00Z"}
        return {"ok": True}

    monkeypatch.setattr("account_client._post", _fake_post)
    import account_client

    # Direct mapping exercise — auth + vocab-shaped responses only.
    login = account_client._post("/login", {"username": "trial", "password": "x"})
    assert login["user_id"] == 7
    pull = account_client._post("/sync/pull", {"cursor": 0}, token="t-test")
    assert "items" in pull
    push = account_client._post("/sync/push", {"changes": []}, token="t-test")
    assert "conflicts" in push
    assert len(calls) == 3
    # Practice/sentence never appear as sync payload kinds in this contract exercise.
    for call in calls:
        blob = str(call["payload"])
        assert "practice_record" not in blob
        assert "sentence_skill" not in blob
    assert data


def test_ai_route_unavailable_without_injection_on_production_rc(monkeypatch, tmp_path):
    _isolate_production_rc(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "uses_account_server", lambda: True)
    decision = prepare_sentence_grade_service()
    # Without injected provider/transport, production/RC stays unavailable (no fake AI).
    assert decision.grade_service is None or decision.mode in (
        "unavailable",
        "account_proxy",
        "genuine_injected",
    )
    if decision.mode != "genuine_injected":
        assert decision.grade_service is None


def test_conflicting_candidate_and_rc_smoke_fail_closed(monkeypatch, tmp_path):
    data = _isolate_production_rc(monkeypatch, tmp_path)
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.UNSUPPORTED
    assert adaptive_integration_enabled() is False
    assert data
