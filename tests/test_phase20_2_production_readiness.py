"""Phase 20.2 production-readiness focused behavioral tests."""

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
)
from ai.base import GradeResult
from learning_persistence_policy import (
    cloud_sync_supported_for_new_records,
    evaluate_practice_persistence,
)
from learning_runtime import (
    LearningRuntimeMode,
    production_capable_adaptive_enabled,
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
    demonstrate_rollback_compatibility,
    seed_v150_account_fixture,
    seed_v150_guest_fixture,
    simulate_non_destructive_upgrade,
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
    if locked:
        monkeypatch.setenv("LG_LOCKED_ADAPTIVE_READY", "1")
    else:
        monkeypatch.delenv("LG_LOCKED_ADAPTIVE_READY", raising=False)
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
    # Candidate markers must not be required.
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.PRODUCTION_READY
    # Without readiness segment → unsupported
    other = tmp_path / "other" / "data"
    other.mkdir(parents=True)
    monkeypatch.setenv("LG_DATA_DIR", str(other))
    monkeypatch.setattr(config, "data_dir", lambda: str(other))
    assert resolve_learning_runtime_mode() == LearningRuntimeMode.UNSUPPORTED
    assert production_capable_adaptive_enabled() is False


def test_local_candidate_marker_does_not_authorize_production_appdata(monkeypatch, tmp_path):
    prodish = tmp_path / "AppData" / "langstudyguard"
    prodish.mkdir(parents=True)
    monkeypatch.setenv("LG_LOCAL_CANDIDATE", "1")
    monkeypatch.setenv("LG_DATA_DIR", str(prodish))
    monkeypatch.setenv("LG_PRODUCTION_ADAPTIVE_READY", "1")
    monkeypatch.setattr(config, "data_dir", lambda: str(prodish))
    # Still unsupported / not production_ready because segment missing + practice refuse.
    mode = resolve_learning_runtime_mode()
    assert mode in (
        LearningRuntimeMode.UNSUPPORTED,
        LearningRuntimeMode.LOCAL_CANDIDATE,
    )
    if mode == LearningRuntimeMode.LOCAL_CANDIDATE:
        # Candidate still cannot use production folder names via practice refuse.
        decision = evaluate_practice_persistence(str(prodish))
        assert decision.allowed is False


def test_injected_ai_route_without_live_calls(monkeypatch, tmp_path):
    _isolate_readiness(monkeypatch, tmp_path)
    decision = prepare_sentence_grade_service(injected_provider=_FakeProvider())
    assert decision.mode == "genuine_injected"
    assert decision.grade_service is not None
    result = grade_with_injected_service(
        decision.grade_service,
        target_word="huis",
        learner_answer="Het huis is groot.",
        meaning="house",
    )
    assert result.is_correct_usage is True
    assert legacy_target_word_grade_is_authoritative_for_exercise() is False
    assert REQUIRED_CONTRACT_EXTENSIONS


def test_unavailable_ai_without_injection(monkeypatch, tmp_path):
    _isolate_readiness(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "uses_account_server", lambda: False)
    decision = prepare_sentence_grade_service()
    assert decision.mode == "unavailable"
    assert decision.grade_service is None


def test_persistence_policy_allows_readiness_refuses_sync(monkeypatch, tmp_path):
    data = _isolate_readiness(monkeypatch, tmp_path)
    decision = evaluate_practice_persistence(str(data))
    assert decision.allowed is True
    assert cloud_sync_supported_for_new_records() is False


def test_locked_adaptive_readiness_synthetic_guard(monkeypatch, tmp_path):
    from daily_study import DailyStudyPlan
    from study_data import StudyBundle

    data = _isolate_readiness(monkeypatch, tmp_path, locked=True)
    assert adaptive_unlocked_allowed(_Guard(True)) is True
    assert adaptive_locked_route_ready(_Guard(True)) is True
    assert adaptive_locked_route_ready(_Guard(False)) is False
    assert legacy_locked_route_still_default_for_production() is True

    # Incomplete build path: empty vocab → refuse, must not complete.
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


def test_upgrade_and_rollback_synthetic_fixtures(tmp_path):
    guest = seed_v150_guest_fixture(tmp_path / "20d2-readiness" / "guest")
    upgraded = simulate_non_destructive_upgrade(guest)
    assert upgraded.ok is True
    assert "vocab.json" in upgraded.preserved
    assert "practice_records.db" in upgraded.new_files_present
    rolled = demonstrate_rollback_compatibility(guest)
    assert rolled.ok is True
    assert "practice_records.db" in rolled.rollback_ignorable

    account = seed_v150_account_fixture(tmp_path / "20d2-readiness" / "account")
    assert (account / "accounts" / "42" / "pending_sync_events.jsonl").is_file()
    settings = json.loads((account / "settings.json").read_text(encoding="utf-8"))
    assert settings.get("account_token") == ""
    assert "listening_voice_tokens" in settings
