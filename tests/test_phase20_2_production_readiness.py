"""Phase 20.2 integrated production-readiness / isolated RC behavioral tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import app_environment
import config
from adaptive_study import (
    adaptive_integration_enabled,
    adaptive_locked_route_ready,
    adaptive_unlocked_allowed,
    capture_identity,
    open_practice_store,
    open_sentence_skill_store,
)
from ai.base import GradeResult
from learning_persistence_policy import (
    cloud_sync_supported_for_new_records,
    evaluate_practice_persistence,
)
from learning_runtime import (
    LearningRuntimeMode,
    production_capable_adaptive_enabled,
    refuse_isolated_rc_network_access,
    resolve_learning_runtime_mode,
)
from locked_adaptive_readiness import (
    legacy_locked_route_still_default_for_production,
    probe_locked_adaptive_completion,
)
from sentence_ai_route import (
    REQUIRED_CONTRACT_EXTENSIONS,
    legacy_target_word_grade_is_authoritative_for_exercise,
    prepare_sentence_grade_service,
    grade_with_injected_service,
)
from upgrade_v150_v160 import (
    STABLE_VOCAB,
    demonstrate_rollback_compatibility,
    perform_v160_upgrade_actions,
    seed_v150_account_fixture,
    seed_v150_guest_fixture,
)


class _FakeProvider:
    def grade_answer(self, request):
        return GradeResult(
            is_correct_usage=True,
            score=0.9,
            feedback_vi="ok",
            corrected_sentence=str(request.user_sentence or ""),
            suggested_sentence="",
        )

    def generate_reading(self, request):
        return {}

    def generate_listening(self, request):
        raise NotImplementedError

    def enrich_vocabulary(self, request):
        raise NotImplementedError


class _Guard:
    def __init__(self, locking: bool):
        self._locking = locking

    def locks_the_user(self):
        return self._locking


def _readiness_root(tmp_path: Path) -> Path:
    root = tmp_path / "20d2-readiness" / "data"
    root.mkdir(parents=True)
    return root


def _isolate_readiness(monkeypatch, tmp_path: Path, *, locked: bool = False):
    data = _readiness_root(tmp_path)
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_PRODUCTION_ADAPTIVE_READY", "1")
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    monkeypatch.delenv("LG_ADAPTIVE_STUDY", raising=False)
    monkeypatch.delenv("LG_20D2_ISOLATED_RC", raising=False)
    if locked:
        monkeypatch.setenv("LG_LOCKED_ADAPTIVE_READY", "1")
    else:
        monkeypatch.delenv("LG_LOCKED_ADAPTIVE_READY", raising=False)
    monkeypatch.setattr(config, "data_dir", lambda: str(data))
    monkeypatch.setattr(config, "is_frozen", lambda: False)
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
    return data


def test_runtime_modes_separate_candidate_from_production_ready(monkeypatch, tmp_path):
    data = _isolate_readiness(monkeypatch, tmp_path)
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.PRODUCTION_READY
    assert production_capable_adaptive_enabled() is True
    assert adaptive_integration_enabled() is True
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.PRODUCTION_READY
    other = tmp_path / "other" / "data"
    other.mkdir(parents=True)
    monkeypatch.setenv("LG_DATA_DIR", str(other))
    monkeypatch.setattr(config, "data_dir", lambda: str(other))
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.UNSUPPORTED
    assert production_capable_adaptive_enabled() is False


def test_conflicting_markers_fail_closed_without_fallback(monkeypatch, tmp_path):
    data = _isolate_readiness(monkeypatch, tmp_path)
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    monkeypatch.setenv("LG_PRODUCTION_ADAPTIVE_READY", "1")
    # Claimed candidate without 20d1 root → unsupported; no fallback to production_ready.
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.UNSUPPORTED
    assert adaptive_integration_enabled() is False
    assert str(data)


def test_local_candidate_marker_does_not_authorize_production_appdata(monkeypatch, tmp_path):
    prodish = tmp_path / "AppData" / "langstudyguard"
    prodish.mkdir(parents=True)
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    monkeypatch.setenv("LG_DATA_DIR", str(prodish))
    monkeypatch.setenv("LG_PRODUCTION_ADAPTIVE_READY", "1")
    monkeypatch.setattr(config, "data_dir", lambda: str(prodish))
    mode = resolve_learning_runtime_mode()
    assert mode == LearningRuntimeMode.UNSUPPORTED
    decision = evaluate_practice_persistence(str(prodish))
    assert decision.allowed is False


def test_injected_ai_route_and_transport_mapping(monkeypatch, tmp_path):
    from ai.base import AIError
    from sentence_ai_route import map_contract_grade_payload

    _isolate_readiness(monkeypatch, tmp_path)
    decision = prepare_sentence_grade_service(injected_provider=_FakeProvider())
    assert decision.mode == "genuine_injected"
    assert decision.provisional_label == "provisional_ai"
    result = grade_with_injected_service(
        decision.grade_service,
        target_word="huis",
        learner_answer="Het huis is groot.",
        meaning="house",
    )
    assert result.is_correct_usage is True
    assert legacy_target_word_grade_is_authoritative_for_exercise() is False
    assert any("grammar_skill_refs" in item for item in REQUIRED_CONTRACT_EXTENSIONS)

    def _transport(*, word, sentence, meaning):
        assert word == "boek"
        return {
            "is_correct_usage": True,
            "score": 0.8,
            "feedback_vi": "provisional",
            "corrected_sentence": sentence,
            "suggested_sentence": "",
        }

    via_transport = prepare_sentence_grade_service(injected_transport=_transport)
    assert via_transport.mode == "genuine_injected"
    mapped = grade_with_injected_service(
        via_transport.grade_service,
        target_word="boek",
        learner_answer="Ik lees een boek.",
        meaning="book",
    )
    assert mapped.feedback_vi == "provisional"

    with pytest.raises(AIError):
        map_contract_grade_payload({"is_correct_usage": "yes", "score": 0.9})
    with pytest.raises(AIError):
        map_contract_grade_payload({"is_correct_usage": True, "score": "0.9"})
    # Low score + correct usage is allowed by C-APP-AI-001 (no invented thresholds).
    low_ok = map_contract_grade_payload({"is_correct_usage": True, "score": 0.1})
    assert low_ok.score == 0.1
    with pytest.raises(AIError, match="finite"):
        map_contract_grade_payload({"is_correct_usage": True, "score": float("nan")})
    with pytest.raises(AIError, match="finite"):
        map_contract_grade_payload({"is_correct_usage": False, "score": float("inf")})
    with pytest.raises(AIError):
        map_contract_grade_payload(
            {"is_correct_usage": True, "score": 0.9, "feedback_vi": 12}
        )


def test_production_path_never_gets_fake_ai(monkeypatch, tmp_path):
    _isolate_readiness(monkeypatch, tmp_path)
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
                "build_channel": "production",
                "runtime_environment": "production",
            },
        )(),
    )
    monkeypatch.setenv("LG_SENTENCE_SIMULATED_AI", "1")
    decision = prepare_sentence_grade_service()
    assert decision.mode == "unavailable"
    assert decision.grade_service is None


def test_unavailable_ai_without_injection(monkeypatch, tmp_path):
    _isolate_readiness(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "uses_account_server", lambda: False)
    decision = prepare_sentence_grade_service()
    assert decision.mode == "unavailable"
    assert decision.grade_service is None


def test_persistence_policy_wired_into_store_open(monkeypatch, tmp_path):
    data = _isolate_readiness(monkeypatch, tmp_path)
    decision = evaluate_practice_persistence(str(data), language_code="nl")
    assert decision.allowed is True
    assert cloud_sync_supported_for_new_records() is False
    identity = capture_identity("nl", data_root=str(data))
    # Force guest shape.
    from adaptive_study import AdaptiveStudyIdentity

    identity = AdaptiveStudyIdentity(
        user_id=0,
        language_code="nl",
        data_root=str(data),
        signed_in=False,
        binding_id="abc",
        account_generation=0,
    )
    store = open_practice_store(identity)
    try:
        assert store.db_path.endswith("practice_records.db")
    finally:
        store.close()
    skill = open_sentence_skill_store(identity)
    try:
        assert "sentence_skill_records.db" in skill.db_path
    finally:
        skill.close()


def test_locked_adaptive_readiness_synthetic_guard(monkeypatch, tmp_path):
    from daily_study import DailyStudyPlan
    from study_data import StudyBundle

    data = _isolate_readiness(monkeypatch, tmp_path, locked=True)
    assert adaptive_unlocked_allowed(_Guard(True)) is True
    assert adaptive_locked_route_ready(_Guard(True)) is True
    assert adaptive_locked_route_ready(_Guard(False)) is False
    assert legacy_locked_route_still_default_for_production() is True

    class _Store:
        def all_entries(self):
            return []

        def count(self):
            return 0

    class _Progress:
        def get(self, _vocab_id):
            return None

    bundle = StudyBundle(
        language_code="nl",
        signed_in=False,
        vocab=_Store(),
        progress=_Progress(),
        attempts=None,
    )
    practice = type(
        "P",
        (),
        {"ok": True, "store": None, "history": (), "note": "", "unavailable": False},
    )()
    probe = probe_locked_adaptive_completion(
        guard=_Guard(True),
        study_bundle=bundle,
        planned_count=3,
        practice=practice,
    )
    assert probe.can_open_while_locked is True
    assert probe.incomplete_blocks_completion is True
    assert data


def test_realistic_upgrade_and_v150_reader_rollback(monkeypatch, tmp_path):
    guest = seed_v150_guest_fixture(tmp_path / "20d2-readiness" / "guest")
    progress = json.loads(
        (guest / "languages" / "nl" / "progress.json").read_text(encoding="utf-8")
    )
    assert STABLE_VOCAB[0]["id"] in json.dumps(progress)
    attempts_text = (guest / "languages" / "nl" / "attempts.jsonl").read_text(
        encoding="utf-8"
    )
    assert attempts_text.strip()
    assert STABLE_VOCAB[0]["id"] in attempts_text

    monkeypatch.setenv("LG_DATA_DIR", str(guest))
    monkeypatch.setenv("LG_PRODUCTION_ADAPTIVE_READY", "1")
    monkeypatch.setattr(config, "data_dir", lambda: str(guest))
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
                "build_channel": "development",
                "runtime_environment": "development",
            },
        )(),
    )
    app_environment.reset_identity_cache()

    upgraded = perform_v160_upgrade_actions(guest, language="nl", signed_in=False)
    assert upgraded.ok is True, upgraded.notes
    assert "vocab.json" in upgraded.preserved
    assert "practice_records.db" in upgraded.new_files_present
    assert (guest / "languages" / "nl" / "practice_records.db").stat().st_size > 0
    assert (guest / "languages" / "nl" / "sentence_skill_records.db").stat().st_size > 0

    rolled = demonstrate_rollback_compatibility(guest)
    assert rolled.ok is True, rolled.notes
    assert rolled.details.get("commit")
    assert int(rolled.details.get("attempt_count") or 0) >= 1


def test_account_fixture_pending_outbox_preserved(monkeypatch, tmp_path):
    account = seed_v150_account_fixture(tmp_path / "20d2-readiness" / "account")
    db = account / "accounts" / "42" / "account_study.db"
    assert db.is_file() and db.stat().st_size > 0
    settings = json.loads((account / "settings.json").read_text(encoding="utf-8"))
    assert settings.get("account_token") == ""
    assert "listening_voice_tokens" in settings

    from account_local_store import AccountLocalStore

    store = AccountLocalStore(42, data_root=str(account))
    try:
        pending_before = store.pending_outbox()
        assert pending_before
    finally:
        store.close()

    monkeypatch.setenv("LG_DATA_DIR", str(account))
    monkeypatch.setenv("LG_PRODUCTION_ADAPTIVE_READY", "1")
    monkeypatch.setattr(config, "data_dir", lambda: str(account))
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
                "build_channel": "development",
                "runtime_environment": "development",
            },
        )(),
    )
    app_environment.reset_identity_cache()

    upgraded = perform_v160_upgrade_actions(
        account, language="nl", signed_in=True, user_id=42
    )
    assert upgraded.ok is True, upgraded.notes
    assert upgraded.details["pending_outbox_after"] >= upgraded.details["pending_outbox_before"]

    store = AccountLocalStore(42, data_root=str(account))
    try:
        kinds = {str(row.get("kind") or "") for row in store.pending_outbox()}
        assert not any(k.startswith("practice") or k.startswith("sentence") for k in kinds)
    finally:
        store.close()


def test_isolated_rc_refuses_network(monkeypatch, tmp_path):
    data = _isolate_readiness(monkeypatch, tmp_path)
    monkeypatch.setenv("LG_20D2_ISOLATED_RC", "1")
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.ISOLATED_RC
    with pytest.raises(RuntimeError, match="Isolated 20d2 RC refuses"):
        refuse_isolated_rc_network_access("account login")
    assert adaptive_integration_enabled() is True
    assert data


def test_isolated_rc_markers_without_root_fail_closed(monkeypatch, tmp_path):
    from learning_runtime import authorize_isolated_rc, isolated_rc_isolation_error

    other = tmp_path / "not-readiness" / "data"
    other.mkdir(parents=True)
    monkeypatch.setenv("LG_20D2_ISOLATED_RC", "1")
    monkeypatch.setenv("LG_DATA_DIR", str(other))
    monkeypatch.delenv("LG_PRODUCTION_ADAPTIVE_READY", raising=False)
    monkeypatch.setattr(config, "data_dir", lambda: str(other))
    monkeypatch.setattr(config, "is_frozen", lambda: False)
    ok, detail = authorize_isolated_rc(frozen=False)
    assert ok is False
    assert "20d2-readiness" in detail
    assert isolated_rc_isolation_error()
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.UNSUPPORTED
    assert adaptive_integration_enabled() is False


def test_persistence_stale_language_refused(monkeypatch, tmp_path):
    data = _isolate_readiness(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "active_code", lambda: "en")
    decision = evaluate_practice_persistence(
        str(data), language_code="nl", signed_in=False, user_id=0
    )
    assert decision.allowed is False
    assert "language" in decision.reason.lower()
