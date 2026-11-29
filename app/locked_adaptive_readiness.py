"""Phase 20.2 locked Adaptive Study readiness (synthetic guards only).

Does not activate adaptive locking on the Owner machine or change Startup.
Legacy locked VocabQuizApp remains the safe production fallback.
"""

from __future__ import annotations

from dataclasses import dataclass

from adaptive_study import (
    adaptive_integration_enabled,
    adaptive_locked_route_ready,
    build_integrated_session,
)
from learning_runtime import locked_adaptive_readiness_enabled
from study_session import KIND_VOCABULARY, STATUS_COMPLETED, STATUS_PENDING


@dataclass(frozen=True)
class LockedAdaptiveProbe:
    ready: bool
    can_open_while_locked: bool
    incomplete_blocks_completion: bool
    legacy_fallback_retained: bool
    notes: tuple[str, ...]


def probe_locked_adaptive_completion(
    *,
    guard,
    study_bundle,
    planned_count: int,
    practice,
) -> LockedAdaptiveProbe:
    """Verify locked readiness gates and incomplete-session honesty."""
    legacy_fallback = True
    if not locked_adaptive_readiness_enabled():
        return LockedAdaptiveProbe(
            ready=False,
            can_open_while_locked=False,
            incomplete_blocks_completion=True,
            legacy_fallback_retained=legacy_fallback,
            notes=("LG_LOCKED_ADAPTIVE_READY + 20d2-readiness fixtures required.",),
        )
    if not adaptive_integration_enabled():
        return LockedAdaptiveProbe(
            ready=False,
            can_open_while_locked=False,
            incomplete_blocks_completion=True,
            legacy_fallback_retained=legacy_fallback,
            notes=("Adaptive integration not enabled for this runtime.",),
        )
    can_open = adaptive_locked_route_ready(guard)
    built = build_integrated_session(
        study_bundle,
        planned_count=planned_count,
        practice=practice,
    )
    # Incomplete / refused selection must not mark vocabulary completed.
    incomplete_blocks = True
    if not built.ok:
        incomplete_blocks = True
    else:
        # Session exists but note_finished / complete only after independent success.
        session = built.session
        # No automatic complete — required activity stays pending until truthful finish.
        incomplete_blocks = session.status(KIND_VOCABULARY) != STATUS_COMPLETED

    notes = [
        "Assisted/recognition success must not complete required locked vocabulary.",
        "Emergency access and legacy VocabQuizApp remain available until Architect acceptance.",
        "This probe does not register Startup or lock the Owner machine.",
    ]
    if can_open and built.ok and incomplete_blocks:
        # Pending is the honest initial state.
        notes = ("Locked adaptive readiness path prepared for synthetic fixtures.",) + tuple(
            notes[1:]
        )

    return LockedAdaptiveProbe(
        ready=bool(can_open and incomplete_blocks),
        can_open_while_locked=bool(can_open),
        incomplete_blocks_completion=bool(incomplete_blocks),
        legacy_fallback_retained=legacy_fallback,
        notes=tuple(notes),
    )


def legacy_locked_route_still_default_for_production() -> bool:
    """Until Architect/Owner accept replacement, production stays on VocabQuizApp."""
    return True
