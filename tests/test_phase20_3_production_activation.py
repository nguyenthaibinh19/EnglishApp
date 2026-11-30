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


def _release_base(tmp_path: Path) -> Path:
    base = tmp_path / "20d3-release"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _release_root(tmp_path: Path, *, connected: bool = False) -> Path:
    base = _release_base(tmp_path)
    root = base / ("data-connected" if connected else "data")
    root.mkdir(parents=True, exist_ok=True)
    return root


def _isolate_production_rc(
    monkeypatch, tmp_path: Path, *, network_refused: bool = True, connected: bool = False
):
    # Mode-specific exact roots: network-refused → data; connected → data-connected.
    use_connected = (not network_refused) or connected
    if network_refused:
        use_connected = False
    data = _release_root(tmp_path, connected=use_connected)
    base = _release_base(tmp_path)
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(base))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))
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
                "install_folder": "langstudyguard-rc",
                "exe_basename": "langstudyguard-rc.exe",
                "version": "1.6.0",
                "commit_sha": "test",
                "startup_link": "",
                "network_writes_allowed": True,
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
    appdata = tmp_path / "Roaming"
    data = appdata / "langstudyguard"
    data.mkdir(parents=True)
    monkeypatch.setenv("APPDATA", str(appdata))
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


def test_public_account_client_and_sync_engine_injected_contract(monkeypatch, tmp_path):
    """Public login_session + AccountSyncEngine via injected transports (no live host)."""
    from account_local_store import (
        OUTBOX_KIND_VOCAB_PUT,
        AccountLocalStore,
    )
    from account_sync_client import AccountSyncClient
    from account_sync_engine import AccountSyncEngine
    import account_client
    import sync_http

    data = _isolate_production_rc(monkeypatch, tmp_path, network_refused=False)
    monkeypatch.delenv("LG_20D3_NETWORK_REFUSED", raising=False)
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    # Connected RC may reach account APIs; assert_network must allow localhost fixture.
    monkeypatch.setattr(
        "app_environment.assert_network_writes_allowed", lambda *_a, **_k: None
    )

    auth_calls = []

    def _account_post(path, payload, token="", timeout=None):
        auth_calls.append({"path": path, "payload": dict(payload), "token": token})
        if path == "/api/login":
            return {"token": "t-public", "user_id": 7, "username": "trial"}
        if path == "/api/session":
            return {"user_id": 7, "username": "trial"}
        raise account_client.AccountError(f"unexpected account path {path}")

    monkeypatch.setattr(account_client, "_post", _account_post)
    token, user_id = account_client.login_session("trial", "pw")
    assert token == "t-public" and user_id == 7
    assert auth_calls[0]["path"] == "/api/login"
    assert "password" in auth_calls[0]["payload"]

    sync_calls = []
    vocab_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"

    def _sync_post(self, path, payload):
        sync_calls.append({"path": path, "payload": dict(payload), "token": self.token})
        if path == sync_http.SYNC_CHANGES:
            return {
                "changes": [],
                "next_cursor": int(payload.get("after_cursor") or 0),
                "server_time": "2026-01-01T00:00:00Z",
                "has_more": False,
            }
        if path == sync_http.SYNC_PUT:
            body = dict(payload)
            body.setdefault("revision", 1)
            body.setdefault("deleted", False)
            # Echo nested learner payload so ack fingerprint matches local entity.
            if "payload" not in body and isinstance(body.get("payload"), dict):
                pass
            return body
        if path == sync_http.SYNC_PROGRESS_CHANGES:
            return {
                "changes": [],
                "next_cursor": 0,
                "server_time": "2026-01-01T00:00:00Z",
                "has_more": False,
            }
        if path == sync_http.SYNC_PREFERENCES_GET:
            return {"values": {}, "revision": 0}
        if path == sync_http.SYNC_PREFERENCES_PUT:
            return {"values": payload.get("values") or {}, "revision": 1}
        raise RuntimeError(f"unexpected sync path {path}")

    monkeypatch.setattr(AccountSyncClient, "_post", _sync_post)

    store_a = AccountLocalStore(7, data_root=str(data))
    try:
        op_id = store_a.upsert_vocabulary(
            language_code="nl",
            vocab_id=vocab_id,
            payload={"id": vocab_id, "word": "huis", "meaning": "house"},
        )
        assert op_id
        pending = store_a.pending_outbox(OUTBOX_KIND_VOCAB_PUT)
        assert pending
        assert pending[0]["operation_id"] == op_id
        assert pending[0]["vocab_id"] == vocab_id
        assert pending[0]["payload"]["operation_id"] == op_id
        assert pending[0]["payload"]["vocab_id"] == vocab_id
        kinds = {str(row.get("kind") or "") for row in store_a.pending_outbox()}
        assert OUTBOX_KIND_VOCAB_PUT in kinds
        assert not any("practice" in k or "sentence" in k for k in kinds)
        engine = AccountSyncEngine(
            store_a, AccountSyncClient("http://127.0.0.1:9", token), poll_seconds=3600
        )
        status = engine.sync_once()
        assert status is not None
        put_calls = [c for c in sync_calls if c["path"] == sync_http.SYNC_PUT]
        assert put_calls, "vocabulary push must invoke SYNC_PUT"
        put_payload = put_calls[0]["payload"]
        assert put_payload.get("vocab_id") == vocab_id
        assert put_payload.get("operation_id") == op_id
        assert put_payload.get("language_code") == "nl"
        assert put_calls[0]["token"] == "t-public"
        # Successful outbox processing: acknowledged operation no longer pending.
        pending_after = store_a.pending_outbox(OUTBOX_KIND_VOCAB_PUT)
        assert not any(row.get("operation_id") == op_id for row in pending_after)
        assert store_a.is_outbox_pending(op_id) is False
        for call in sync_calls:
            blob = str(call["payload"])
            assert "practice_record" not in blob
            assert "sentence_skill" not in blob
            assert call["token"] == "t-public"
        assert any(c["path"] == sync_http.SYNC_CHANGES for c in sync_calls)
        path_a = store_a.path
    finally:
        store_a.close()

    # Account-switch isolation: different user_id → separate account study DB.
    store_b = AccountLocalStore(8, data_root=str(data))
    try:
        assert store_b.user_id == 8
        assert store_b.path != path_a
        pending_b = store_b.pending_outbox()
        assert not any(vocab_id in str(row) for row in pending_b)
        monkeypatch.setattr(config, "account_token", lambda: "")
        assert config.account_token() == ""
    finally:
        store_b.close()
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


def test_network_refused_is_guest_trial_and_blocks_screen_lock(monkeypatch, tmp_path):
    from learning_runtime import (
        screen_lock_activation_allowed,
        trial_guest_boundary_active,
    )

    _isolate_production_rc(monkeypatch, tmp_path, network_refused=True)
    assert trial_guest_boundary_active() is True
    assert screen_lock_activation_allowed() is False


def test_production_connected_rc_allows_account_but_not_screen_lock(monkeypatch, tmp_path):
    from learning_runtime import (
        production_connected_rc_active,
        screen_lock_activation_allowed,
        trial_guest_boundary_active,
    )

    _isolate_production_rc(monkeypatch, tmp_path, network_refused=False)
    monkeypatch.delenv("LG_20D3_NETWORK_REFUSED", raising=False)
    assert trial_guest_boundary_active() is False
    assert production_connected_rc_active() is True
    assert screen_lock_activation_allowed() is False


def test_is_production_alone_insufficient_for_appdata(monkeypatch, tmp_path):
    from learning_runtime import authorize_genuine_production
    from practice_store import refuse_practice_data_root

    prodish = tmp_path / "AppData" / "langstudyguard"
    prodish.mkdir(parents=True)
    monkeypatch.setenv("LG_DATA_DIR", str(prodish))
    monkeypatch.setattr(config, "data_dir", lambda: str(prodish))
    monkeypatch.setattr(config, "is_frozen", lambda: True)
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
                "identity_error": "channel mismatch",
                "build_channel": "development",
                "runtime_environment": "production",
                "data_folder": "langstudyguard",
            },
        )(),
    )
    ok, detail = authorize_genuine_production(frozen=True)
    assert ok is False
    assert "error" in detail.lower() or "production" in detail.lower()
    # Refuse still blocks AppData while authorization fails.
    problem = refuse_practice_data_root(str(prodish), appdata=str(tmp_path / "AppData"))
    assert problem


def test_network_refused_reload_clears_stored_account_token(monkeypatch, tmp_path):
    """Guest-trial must clear adopted tokens through real config.reload()."""
    from learning_runtime import trial_guest_boundary_active

    data = _release_root(tmp_path)
    settings = data / "settings.json"
    settings.write_text(
        '{"account_token":"must-not-load","account_user_id":9,"environment":"rc-smoke"}',
        encoding="utf-8",
    )
    base = _release_base(tmp_path)
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(base))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    monkeypatch.delenv("LG_PRODUCTION_ADAPTIVE_READY", raising=False)
    monkeypatch.delenv("LG_20D2_ISOLATED_RC", raising=False)
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    monkeypatch.delenv("LG_ADAPTIVE_STUDY", raising=False)
    monkeypatch.setattr(config, "SETTINGS_FILE", str(settings))
    monkeypatch.setattr(config, "data_dir", lambda: str(data))
    monkeypatch.setattr(config, "is_frozen", lambda: False)
    monkeypatch.setattr(config, "active_code", lambda: "nl")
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
                "install_folder": "langstudyguard-rc",
                "exe_basename": "langstudyguard-rc.exe",
                "version": "1.6.0",
                "commit_sha": "test",
                "startup_link": "",
                "network_writes_allowed": False,
            },
        )(),
    )
    app_environment.reset_identity_cache()
    assert trial_guest_boundary_active() is True
    config.ACCOUNT_TOKEN = "must-not-load"
    config.reload()
    assert config.ACCOUNT_TOKEN == ""
    assert config.account_token() == ""


def test_production_rc_refuses_retired_candidate_and_recovery_roots(monkeypatch, tmp_path):
    from practice_store import refuse_practice_data_root

    _isolate_production_rc(monkeypatch, tmp_path, network_refused=True)
    candidate = tmp_path / "20d1-candidate" / "data"
    candidate.mkdir(parents=True)
    monkeypatch.setenv("LG_DATA_DIR", str(candidate))
    monkeypatch.setattr(config, "data_dir", lambda: str(candidate))
    decision = evaluate_practice_persistence(str(candidate), language_code="nl")
    assert decision.allowed is False
    reason = decision.reason.lower()
    assert (
        "20d1" in reason
        or "trial" in reason
        or "release" in reason
        or "retired" in reason
        or "authorized" in reason
        or "not authorized" in reason
    )

    readiness = tmp_path / "20d2-readiness" / "data"
    readiness.mkdir(parents=True)
    monkeypatch.setenv("LG_DATA_DIR", str(readiness))
    monkeypatch.setattr(config, "data_dir", lambda: str(readiness))
    decision2 = evaluate_practice_persistence(str(readiness), language_code="nl")
    assert decision2.allowed is False

    recovery = tmp_path / "Local" / "LanguageGuard-Recovery" / "data"
    recovery.mkdir(parents=True)
    problem = refuse_practice_data_root(
        str(recovery),
        appdata=str(tmp_path / "AppData"),
        localappdata=str(tmp_path / "Local"),
    )
    assert problem


def test_account_sync_bootstrap_respects_network_refused_guest_trial(monkeypatch, tmp_path):
    from account_sync_bootstrap import maybe_start_account_sync
    from account_sync_engine import active_engine, stop_active

    _isolate_production_rc(monkeypatch, tmp_path, network_refused=True)
    monkeypatch.setattr(config, "account_token", lambda: "should-not-start")
    monkeypatch.setattr(config, "ACCOUNT_SERVER_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(config, "account_user_id", lambda: 7)
    stop_active()
    assert maybe_start_account_sync() is None
    assert active_engine() is None


def test_b3_refused_production_skips_legacy_migration(monkeypatch, tmp_path):
    """Destination validation must run before legacy migration."""
    import learning_runtime

    order = []

    def fake_validate(path=None):
        order.append("validate")
        return False, "refused for test"

    def boom(*_a, **_k):
        order.append("migrate")
        raise AssertionError("migration must not run")

    monkeypatch.setattr(
        learning_runtime, "validate_genuine_production_data_root", fake_validate
    )
    monkeypatch.setattr(config, "_migrate_user_data", boom)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
    appdata = tmp_path / "Roaming"
    appdata.mkdir()
    legacy = appdata / "DutchGuard"
    legacy.mkdir()
    (legacy / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    monkeypatch.delenv("LG_RC_SMOKE", raising=False)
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
    with pytest.raises(app_environment.EnvironmentIdentityError):
        config.data_dir()
    assert order == ["validate"]
    assert not (appdata / "langstudyguard").exists()


def test_b3_reload_refused_rc_skips_settings_read(monkeypatch, tmp_path):
    reads = {"n": 0}

    def fail_read():
        reads["n"] += 1
        raise AssertionError("settings must not be read on refused RC")

    monkeypatch.setattr(config, "_read_settings", fail_read)
    monkeypatch.delenv("LG_TEST_RC_ANCHOR", raising=False)
    monkeypatch.delenv("LG_AUTHORIZED_RC_ROOT", raising=False)
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    monkeypatch.setenv("LG_DATA_DIR", str(tmp_path / "nope"))
    monkeypatch.setattr(config, "is_frozen", lambda: False)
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
                "version": "1.6.0",
                "network_writes_allowed": False,
            },
        )(),
    )
    app_environment.reset_identity_cache()
    config.ACCOUNT_TOKEN = "clear-me"
    config.reload()
    assert config.data_root_error()
    assert config.ACCOUNT_TOKEN == ""
    assert reads["n"] == 0


def test_b4_existing_nondirectory_component_refused(tmp_path):
    from learning_runtime import resolve_activation_path

    base = tmp_path / "20d3-release"
    base.mkdir()
    file_path = base / "data"
    file_path.write_text("not-a-dir", encoding="utf-8")
    ok, detail = resolve_activation_path(str(file_path), allow_missing_final=False)
    assert ok is False
    assert "non-directory" in detail.lower() or "directory" in detail.lower()


def test_b4_missing_final_under_validated_parent_allowed(tmp_path):
    from learning_runtime import resolve_activation_path

    base = tmp_path / "20d3-release"
    base.mkdir()
    missing = base / "data"
    ok, resolved = resolve_activation_path(str(missing), allow_missing_final=True)
    assert ok is True
    assert Path(resolved) == missing.resolve()


# --- Phase 20.3B activation-safety preflight (Architect F1–F3) ---


def test_f1_exact_authorized_rc_root_accepted(monkeypatch, tmp_path):
    from learning_runtime import validate_release_rc_data_root

    data = _isolate_production_rc(monkeypatch, tmp_path, network_refused=True)
    ok, detail = validate_release_rc_data_root(str(data))
    assert ok is True
    assert Path(detail) == data.resolve()


def test_f1_same_name_20d3_release_under_unauthorized_parent_refused(monkeypatch, tmp_path):
    from learning_runtime import validate_release_rc_data_root

    authorized = _release_base(tmp_path / "authorized")
    (authorized / "data").mkdir(parents=True)
    decoy_base = tmp_path / "elsewhere" / "20d3-release"
    decoy = decoy_base / "data"
    decoy.mkdir(parents=True)
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(authorized))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(authorized))
    monkeypatch.setenv("LG_DATA_DIR", str(decoy))
    monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    ok, detail = validate_release_rc_data_root(str(decoy))
    assert ok is False
    assert "exact" in detail.lower() or "authorized" in detail.lower() or "anchor" in detail.lower()


def test_b1_redirecting_both_env_vars_to_decoy_refused(monkeypatch, tmp_path):
    """Independent anchor must not be overridden by rewriting both env vars."""
    from learning_runtime import validate_release_rc_data_root

    real = _release_base(tmp_path / "real")
    (real / "data").mkdir(parents=True)
    decoy = _release_base(tmp_path / "decoy")
    (decoy / "data").mkdir(parents=True)
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(real))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(decoy))
    monkeypatch.setenv("LG_DATA_DIR", str(decoy / "data"))
    monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    ok, detail = validate_release_rc_data_root(str(decoy / "data"))
    assert ok is False
    assert "anchor" in detail.lower() or "match" in detail.lower()


def test_b2_cross_mode_data_roots_refused(monkeypatch, tmp_path):
    from learning_runtime import validate_release_rc_data_root

    base = _release_base(tmp_path)
    network = base / "data"
    connected = base / "data-connected"
    network.mkdir(parents=True)
    connected.mkdir(parents=True)
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(base))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(base))

    monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    monkeypatch.setenv("LG_DATA_DIR", str(connected))
    ok, detail = validate_release_rc_data_root(str(connected))
    assert ok is False
    assert "exact" in detail.lower() or "network-refused" in detail.lower()

    monkeypatch.delenv("LG_20D3_NETWORK_REFUSED", raising=False)
    monkeypatch.setenv("LG_DATA_DIR", str(network))
    ok2, detail2 = validate_release_rc_data_root(str(network))
    assert ok2 is False
    assert "exact" in detail2.lower() or "connected" in detail2.lower()

    ok3, _ = validate_release_rc_data_root(str(base))
    assert ok3 is False
    dist = base / "dist"
    dist.mkdir()
    ok4, _ = validate_release_rc_data_root(str(dist))
    assert ok4 is False


def test_f2_connected_rc_without_authorized_root_refused(monkeypatch, tmp_path):
    from learning_runtime import validate_release_rc_data_root

    data = _release_root(tmp_path, connected=True)
    monkeypatch.delenv("LG_AUTHORIZED_RC_ROOT", raising=False)
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.delenv("LG_20D3_NETWORK_REFUSED", raising=False)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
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
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.UNSUPPORTED
    ok, detail = validate_release_rc_data_root(str(data))
    assert ok is False
    assert (
        "LG_AUTHORIZED_RC_ROOT" in detail
        or "LG_TEST_RC_ANCHOR" in detail
        or "anchor" in detail.lower()
    )


def test_f2_connected_rc_authorized_data_connected_accepted(monkeypatch, tmp_path):
    data = _isolate_production_rc(monkeypatch, tmp_path, network_refused=False, connected=True)
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.PRODUCTION_RC
    decision = evaluate_practice_persistence(str(data), language_code="nl")
    assert decision.allowed is True


def test_f3_genuine_production_refuses_non_appdata_root(monkeypatch, tmp_path):
    from learning_runtime import authorize_genuine_production

    appdata = tmp_path / "Roaming"
    appdata.mkdir()
    wrong = tmp_path / "not-appdata" / "langstudyguard"
    wrong.mkdir(parents=True)
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("LG_DATA_DIR", str(wrong))
    monkeypatch.setattr(config, "is_frozen", lambda: True)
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
    ok, detail = authorize_genuine_production(frozen=True)
    assert ok is False
    assert "exact" in detail.lower() or "appdata" in detail.lower()


def test_f3_genuine_production_accepts_exact_appdata(monkeypatch, tmp_path):
    from learning_runtime import authorize_genuine_production, validate_genuine_production_data_root

    appdata = tmp_path / "Roaming"
    data = appdata / "langstudyguard"
    data.mkdir(parents=True)
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.delenv("LG_DATA_DIR", raising=False)
    monkeypatch.setattr(config, "is_frozen", lambda: True)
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
    ok, detail = authorize_genuine_production(frozen=True)
    assert ok is True
    assert Path(detail) == data.resolve()
    ok2, detail2 = validate_genuine_production_data_root(str(data))
    assert ok2 is True
    assert Path(detail2) == data.resolve()


def test_f1_rc_refuses_production_appdata_overlap(monkeypatch, tmp_path):
    from learning_runtime import validate_release_rc_data_root

    authorized = _release_base(tmp_path)
    (authorized / "data").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("LG_TEST_RC_ANCHOR", str(authorized))
    monkeypatch.setenv("LG_AUTHORIZED_RC_ROOT", str(authorized))
    monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    appdata = tmp_path / "Roaming"
    prod = appdata / "langstudyguard"
    prod.mkdir(parents=True)
    monkeypatch.setenv("APPDATA", str(appdata))
    monkeypatch.setenv("LG_DATA_DIR", str(prod))
    ok, detail = validate_release_rc_data_root(str(prod))
    assert ok is False


def test_production_rc_reload_fails_closed_without_authorized_root(monkeypatch, tmp_path):
    data = _release_root(tmp_path)
    settings = data / "settings.json"
    settings.write_text("{}", encoding="utf-8")
    monkeypatch.delenv("LG_AUTHORIZED_RC_ROOT", raising=False)
    monkeypatch.delenv("LG_TEST_RC_ANCHOR", raising=False)
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_RC_SMOKE", "1")
    monkeypatch.setenv("LG_20D3_NETWORK_REFUSED", "1")
    monkeypatch.setattr(config, "SETTINGS_FILE", str(settings))
    monkeypatch.setattr(config, "is_frozen", lambda: False)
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
                "version": "1.6.0",
                "network_writes_allowed": False,
            },
        )(),
    )
    app_environment.reset_identity_cache()
    config.ACCOUNT_TOKEN = "must-clear"
    config.reload()
    assert config.data_root_error()
    assert config.ACCOUNT_TOKEN == ""
