"""Phase 20.2 genuine sentence AI route (no live calls under this brief).

Wires injected, contract-compatible providers through the existing AIService
and account-proxy seam. Does not revise C-APP-AI-001 or call a live host.
Fake/simulated AI must never appear on the ordinary production learner path.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

import config
from ai.base import AIError, AIProvider, GradeResult
from ai.service import AIService
from learning_runtime import LearningRuntimeMode, resolve_learning_runtime_mode
from local_candidate import guest_boundary_active, sentence_simulated_ai_enabled


@dataclass(frozen=True)
class SentenceAIRouteDecision:
    mode: str  # genuine_injected | simulated_synthetic | unavailable | refused
    grade_service: Optional[AIService]
    note: str
    provisional_label: str = ""


REQUIRED_CONTRACT_EXTENSIONS = (
    "Exercise-specific grading fields beyond legacy target-word GradeResult "
    "(rule id, segment corrections, provisional certainty) must stay validated "
    "as in ADR-027 structured feedback — do not treat target-word GradeResult "
    "as authoritative grammar grading for open writing.",
    "Deployed C-APP-AI-001 wire contract remains unchanged in Phase 20.2; "
    "any extension needs Architect approval.",
    "Missing for full structured sentence feedback: grammar_skill_refs[], "
    "error_classification taxonomy on the wire, evidence_status "
    "(reviewed vs provisional_ai), and exercise_id / family_id binding on "
    "/api/grade responses.",
)


def _productionish_learner_path() -> bool:
    """Ordinary production / production-connected RC must never get fake AI."""
    try:
        identity = config.environment_identity()
        if identity.is_production or getattr(identity, "rc_smoke", False):
            return True
        if str(getattr(identity, "build_channel", "") or "").lower() == "production":
            return True
    except Exception:
        pass
    mode = resolve_learning_runtime_mode()
    return mode in (
        LearningRuntimeMode.LEGACY_LOCKED,
        LearningRuntimeMode.PRODUCTION_RC,
    )


def prepare_sentence_grade_service(
    *,
    injected_provider: Optional[AIProvider] = None,
    prefer_account_proxy: bool = True,
    injected_transport: Optional[Callable[..., dict]] = None,
) -> SentenceAIRouteDecision:
    """Select a grade service for sentence practice without live AI by default.

    - Authorized synthetic simulated mode: Fake provider only when explicitly flagged.
    - Injected contract-compatible provider / transport: readiness verification.
    - Local candidate / isolated RC guest boundary: never live account proxy.
    - Ordinary production path: never Fake; honest ungraded when unavailable.
    """
    if _productionish_learner_path() and injected_provider is None and injected_transport is None:
        return SentenceAIRouteDecision(
            mode="unavailable",
            grade_service=None,
            note=(
                "Production learner path: simulated AI disabled; "
                "open writing stays honestly ungraded without live activation."
            ),
        )

    if guest_boundary_active() or resolve_learning_runtime_mode() == LearningRuntimeMode.ISOLATED_RC:
        if sentence_simulated_ai_enabled() and injected_provider is not None:
            return SentenceAIRouteDecision(
                mode="simulated_synthetic",
                grade_service=AIService(provider=injected_provider),
                note="Synthetic simulated AI inside authorized candidate/RC test context.",
                provisional_label="simulated_test",
            )
        if sentence_simulated_ai_enabled() and not _productionish_learner_path():
            from sentence_practice_app import build_demo_grade_service

            return SentenceAIRouteDecision(
                mode="simulated_synthetic",
                grade_service=build_demo_grade_service("accept_valid"),
                note="Synthetic simulated AI flag enabled in authorized context.",
                provisional_label="simulated_test",
            )
        if injected_provider is not None:
            return SentenceAIRouteDecision(
                mode="genuine_injected",
                grade_service=AIService(provider=injected_provider),
                note="Injected provider under isolated RC/candidate (no live network).",
                provisional_label="provisional_ai",
            )
        return SentenceAIRouteDecision(
            mode="refused",
            grade_service=None,
            note="Isolated candidate/RC guest boundary: no live AI; ungraded open writing.",
        )

    if injected_transport is not None:
        # Controlled local test service: map through account-proxy shape without network.
        provider = _TransportBackedProvider(injected_transport)
        return SentenceAIRouteDecision(
            mode="genuine_injected",
            grade_service=AIService(provider=provider),
            note=(
                "Injected transport validates request/response mapping for "
                "C-APP-AI-001-compatible GradeResult. Not a live network call. "
                "Legacy target-word fields remain provisional, not exercise authority."
            ),
            provisional_label="provisional_ai",
        )

    if injected_provider is not None:
        return SentenceAIRouteDecision(
            mode="genuine_injected",
            grade_service=AIService(provider=injected_provider),
            note=(
                "Injected contract-compatible provider for readiness verification. "
                "Not a live network call. Label feedback as provisional when shown."
            ),
            provisional_label="provisional_ai",
        )

    # Do not auto-enable account proxy live calls in Phase 20.2.
    if prefer_account_proxy and config.uses_account_server():
        return SentenceAIRouteDecision(
            mode="unavailable",
            grade_service=None,
            note=(
                "Account session present, but Phase 20.2 does not authorize live "
                "AI calls. Open writing stays honestly ungraded until release activation."
            ),
        )

    return SentenceAIRouteDecision(
        mode="unavailable",
        grade_service=None,
        note="No injected provider and no authorized simulated mode.",
    )


def map_contract_grade_payload(raw: Any) -> GradeResult:
    """Strict C-APP-AI-001-shaped mapping. Rejects coerced / contradictory payloads."""
    if not isinstance(raw, dict):
        raise AIError("grade payload must be an object")
    if "is_correct_usage" not in raw:
        raise AIError("grade payload missing is_correct_usage")
    usage = raw.get("is_correct_usage")
    if not isinstance(usage, bool):
        raise AIError("is_correct_usage must be a boolean")
    if "score" not in raw:
        raise AIError("grade payload missing score")
    score = raw.get("score")
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        raise AIError("score must be a number")
    score_f = float(score)
    if score_f < 0.0 or score_f > 1.0:
        raise AIError("score must be between 0 and 1 inclusive")
    # Reject contradictory correctness vs score signals.
    if usage and score_f < 0.5:
        raise AIError("contradictory grade payload: correct usage with low score")
    if (not usage) and score_f > 0.85:
        raise AIError("contradictory grade payload: incorrect usage with high score")
    for name in ("feedback_vi", "corrected_sentence", "suggested_sentence"):
        if name in raw and raw[name] is not None and not isinstance(raw[name], str):
            raise AIError(f"{name} must be a string when present")
    return GradeResult(
        is_correct_usage=usage,
        score=score_f,
        feedback_vi=str(raw.get("feedback_vi") or ""),
        corrected_sentence=str(raw.get("corrected_sentence") or ""),
        suggested_sentence=str(raw.get("suggested_sentence") or ""),
    )


class _TransportBackedProvider:
    """Maps a grade_sentence-shaped dict transport into GradeResult (test seam)."""

    def __init__(self, transport: Callable[..., dict]):
        self._transport = transport

    def grade_answer(self, request) -> GradeResult:
        raw = self._transport(
            word=str(getattr(request, "target_word", "") or ""),
            sentence=str(getattr(request, "user_sentence", "") or ""),
            meaning=str(getattr(request, "meaning", "") or ""),
        )
        return map_contract_grade_payload(raw)

    def generate_reading(self, request):
        raise AIError("reading not available on transport-backed grade provider")

    def generate_listening(self, request):
        raise AIError("listening not available on transport-backed grade provider")

    def enrich_vocabulary(self, request):
        raise AIError("enrichment not available on transport-backed grade provider")


def legacy_target_word_grade_is_authoritative_for_exercise() -> bool:
    """Legacy /api/grade target-word results are not exercise-specific authority."""
    return False


def grade_with_injected_service(
    service: AIService,
    *,
    target_word: str,
    learner_answer: str,
    meaning: str = "",
) -> GradeResult:
    """Synchronous grade through an injected service (tests / readiness only)."""
    try:
        return service.grade_answer(
            target_word,
            learner_answer,
            meaning,
            use_account_proxy=False,
        )
    except AIError:
        raise
