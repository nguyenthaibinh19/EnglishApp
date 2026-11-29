"""Phase 20.2 genuine sentence AI route preparation (no live calls).

Wires injected, contract-compatible providers through the existing AIService
and account-proxy seam. Does not revise C-APP-AI-001 or call a live host.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import config
from ai.base import AIError, AIProvider, GradeResult
from ai.service import AIService
from local_candidate import guest_boundary_active, sentence_simulated_ai_enabled


@dataclass(frozen=True)
class SentenceAIRouteDecision:
    mode: str  # genuine_injected | simulated_synthetic | unavailable | refused_candidate
    grade_service: Optional[AIService]
    note: str


REQUIRED_CONTRACT_EXTENSIONS = (
    "Exercise-specific grading fields beyond legacy target-word GradeResult "
    "(rule id, segment corrections, provisional certainty) must stay validated "
    "as in ADR-027 structured feedback — do not treat target-word GradeResult "
    "as authoritative grammar grading for open writing.",
    "Deployed C-APP-AI-001 wire contract remains unchanged in Phase 20.2; "
    "any extension needs Architect approval.",
)


def prepare_sentence_grade_service(
    *,
    injected_provider: Optional[AIProvider] = None,
    prefer_account_proxy: bool = True,
) -> SentenceAIRouteDecision:
    """Select a grade service for sentence practice without live AI by default.

    - Authorized synthetic simulated mode: Fake provider only when explicitly flagged.
    - Injected contract-compatible provider: used for readiness verification.
    - Local candidate / guest boundary: never live account proxy.
    - Otherwise: None → honest ungraded open writing.
    """
    if guest_boundary_active():
        if sentence_simulated_ai_enabled() and injected_provider is not None:
            return SentenceAIRouteDecision(
                mode="simulated_synthetic",
                grade_service=AIService(provider=injected_provider),
                note="Synthetic simulated AI inside authorized candidate/test context.",
            )
        if sentence_simulated_ai_enabled():
            from sentence_practice_app import build_demo_grade_service

            return SentenceAIRouteDecision(
                mode="simulated_synthetic",
                grade_service=build_demo_grade_service("accept_valid"),
                note="Synthetic simulated AI flag enabled in authorized context.",
            )
        return SentenceAIRouteDecision(
            mode="refused_candidate",
            grade_service=None,
            note="Local candidate guest boundary: no live AI; ungraded open writing.",
        )

    if injected_provider is not None:
        return SentenceAIRouteDecision(
            mode="genuine_injected",
            grade_service=AIService(provider=injected_provider),
            note=(
                "Injected contract-compatible provider for readiness verification. "
                "Not a live network call."
            ),
        )

    # Do not auto-enable account proxy live calls in Phase 20.2 readiness.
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
