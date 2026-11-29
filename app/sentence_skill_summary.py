"""Read-only sentence-practice summary for Progress (Phase 19.6).

Pure presentation over SentenceSkillRecord history. Reuses the Adaptive Study
activation guard. Does not create a database for an empty view, does not run
schema initialization on read, and does not duplicate the selection policy in
the widget.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Sequence

from sentence_skill_record import (
    EVIDENCE_PROVISIONAL_AI,
    EVIDENCE_RELIABLE_LOCAL,
    EVIDENCE_REVIEWED,
    OUTCOME_INCORRECT,
    OUTCOME_PROVISIONAL_ACCEPT,
    OUTCOME_PROVISIONAL_CORRECT,
    OUTCOME_REVIEWED_CORRECT,
    SentenceSkillRecord,
)
from sentence_skill_policy import select_from_sentence_skill_history


@dataclass(frozen=True)
class SentencePracticeSummaryView:
    """Learner-facing, device-local sentence practice summary."""

    available: bool
    status: str  # ok | empty | unavailable | disabled
    title: str
    subtitle: str
    reviewed_correct_count: int
    assisted_count: int
    provisional_count: int
    suggestion: str
    device_local_note: str
    detail_lines: tuple[str, ...] = ()


def _count_outcomes(history: Sequence[SentenceSkillRecord]) -> tuple[int, int, int]:
    reviewed = 0
    assisted = 0
    provisional = 0
    for row in history:
        if row.outcome == OUTCOME_REVIEWED_CORRECT and row.evidence_status == EVIDENCE_REVIEWED:
            reviewed += 1
            if row.exercise_kind in ("word_bank", "fill_blank", "guided_writing"):
                assisted += 1
        elif row.outcome == OUTCOME_INCORRECT and row.evidence_status == EVIDENCE_RELIABLE_LOCAL:
            if row.exercise_kind in ("word_bank", "fill_blank", "guided_writing"):
                assisted += 1
        elif row.outcome in (OUTCOME_PROVISIONAL_ACCEPT, OUTCOME_PROVISIONAL_CORRECT):
            if row.evidence_status == EVIDENCE_PROVISIONAL_AI:
                provisional += 1
    return reviewed, assisted, provisional


def build_sentence_practice_summary(
    history: Sequence[SentenceSkillRecord] = (),
    *,
    exercises: Sequence = (),
    study_language: str = "",
    content_version: str = "",
    status: str = "ok",
) -> SentencePracticeSummaryView:
    """Build a presentation model. Pass status=disabled|unavailable for soft empty."""
    import config

    device_note = config.ui(
        "Lịch sử luyện câu chỉ lưu trên thiết bị này (chưa đồng bộ đám mây).",
        "Sentence practice history stays on this device (not cloud-synced).",
    )
    title = config.ui("Luyện câu", "Sentence practice")

    if status == "disabled":
        return SentencePracticeSummaryView(
            available=False,
            status="disabled",
            title=title,
            subtitle=config.ui(
                "Tóm tắt luyện câu chưa bật trong phiên này.",
                "Sentence practice summary is not enabled in this session.",
            ),
            reviewed_correct_count=0,
            assisted_count=0,
            provisional_count=0,
            suggestion="",
            device_local_note=device_note,
        )
    if status == "unavailable":
        return SentencePracticeSummaryView(
            available=False,
            status="unavailable",
            title=title,
            subtitle=config.ui(
                "Không đọc được lịch sử luyện câu.",
                "Sentence practice history could not be read.",
            ),
            reviewed_correct_count=0,
            assisted_count=0,
            provisional_count=0,
            suggestion="",
            device_local_note=device_note,
        )

    reviewed, assisted, provisional = _count_outcomes(history)
    if reviewed == 0 and assisted == 0 and provisional == 0:
        return SentencePracticeSummaryView(
            available=True,
            status="empty",
            title=title,
            subtitle=config.ui(
                "Chưa có bằng chứng luyện câu đáng tin trên thiết bị này.",
                "No reliable sentence-practice evidence on this device yet.",
            ),
            reviewed_correct_count=0,
            assisted_count=0,
            provisional_count=0,
            suggestion="",
            device_local_note=device_note,
        )

    suggestion = ""
    if exercises:
        decision = select_from_sentence_skill_history(
            history,
            exercises,
            study_language=study_language,
            content_version=content_version,
        )
        if decision.family_id and decision.preferred_kind:
            suggestion = config.ui(
                f"Gợi ý luyện lại: {decision.preferred_kind.replace('_', ' ')} "
                f"(gia đình bài liên quan).",
                f"Suggested practice: {decision.preferred_kind.replace('_', ' ')} "
                f"(related exercise family).",
            )

    lines = [
        config.ui(
            f"{reviewed} câu đúng đã duyệt",
            f"{reviewed} reviewed-correct sentence submissions",
        ),
        config.ui(
            f"{assisted} lần luyện có hỗ trợ",
            f"{assisted} assisted sentence practice events",
        ),
    ]
    if provisional:
        lines.append(
            config.ui(
                f"{provisional} kết quả AI tạm thời (không phải đúng đã duyệt)",
                f"{provisional} provisional AI outcomes (not reviewed correctness)",
            )
        )

    return SentencePracticeSummaryView(
        available=True,
        status="ok",
        title=title,
        subtitle=config.ui(
            "Tóm tắt từ lịch sử kỹ năng câu trên thiết bị.",
            "Summary from on-device sentence skill history.",
        ),
        reviewed_correct_count=reviewed,
        assisted_count=assisted,
        provisional_count=provisional,
        suggestion=suggestion,
        device_local_note=device_note,
        detail_lines=tuple(lines),
    )


def load_sentence_practice_summary_for_language(
    language_code: str,
    *,
    allow_open: bool = False,
    guard=None,
) -> SentencePracticeSummaryView:
    """Read existing sentence skill history when Adaptive Study integration allows it.

    Never creates directories or files. Never initializes schema on the read path.
    Learner-facing unavailable copy never includes exception text or filesystem paths.
    """
    code = str(language_code or "").strip().lower()
    if not allow_open:
        return build_sentence_practice_summary(status="disabled")

    try:
        from adaptive_study import (
            adaptive_unlocked_allowed,
            capture_identity,
            open_sentence_skill_store,
        )
        from sentence_content import load_pack
        from sentence_skill_store import (
            resolve_sentence_skill_db_path,
            load_sentence_skill_history,
        )
    except Exception:
        return build_sentence_practice_summary(status="unavailable")

    # Reuse the accepted adaptive integration activation guard (frozen + opt-in +
    # isolated data root + unlocked ScreenGuard when a guard is provided).
    if not adaptive_unlocked_allowed(guard):
        return build_sentence_practice_summary(status="disabled")

    store = None
    try:
        identity = capture_identity(code, account_generation=0)
        if not identity.still_current():
            return build_sentence_practice_summary(status="unavailable")
        if str(identity.language_code or "") != code:
            return build_sentence_practice_summary(status="unavailable")

        db_path = resolve_sentence_skill_db_path(
            identity.data_root,
            signed_in=identity.signed_in,
            user_id=identity.user_id,
            study_language=identity.language_code,
        )
        if not os.path.isfile(db_path):
            return build_sentence_practice_summary(status="empty")

        store = open_sentence_skill_store(identity, readonly=True)
        if not identity.still_current():
            return build_sentence_practice_summary(status="unavailable")

        history = load_sentence_skill_history(store, code)
        if not history:
            return build_sentence_practice_summary(status="empty")
        try:
            pack = load_pack(code, "A1")
            exercises = pack.exercises
            content_version = str(pack.content_version)
        except Exception:
            exercises = ()
            content_version = ""
        return build_sentence_practice_summary(
            history,
            exercises=exercises,
            study_language=code,
            content_version=content_version,
            status="ok",
        )
    except Exception:
        return build_sentence_practice_summary(status="unavailable")
    finally:
        if store is not None:
            try:
                store.close()
            except Exception:
                pass
