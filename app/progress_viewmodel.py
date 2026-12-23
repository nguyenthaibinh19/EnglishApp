"""Progress dashboard presentation model — pure transforms over LearningProgressSnapshot.

No Tkinter. No SRS recalculation. No network.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from friendly_time import friendly_iso_day, friendly_moment
from learning_progress import LearningProgressSnapshot, RecentAttemptItem


@dataclass(frozen=True)
class ProgressDayRow:
    date_label: str
    summary_label: str
    attempt_count: int
    mastery_attempt_count: int
    bar_ratio: float  # 0..1 relative to busiest day in the window


@dataclass(frozen=True)
class ProgressAttemptRow:
    word: str
    when_label: str
    result_label: str


@dataclass(frozen=True)
class ProgressViewModel:
    language_code: str
    language_label: str
    title: str
    # Overview
    total_label: str
    practiced_label: str
    new_label: str
    due_label: str
    future_label: str
    attention_label: str
    # Activity
    attempts_label: str
    mastery_answers_label: str
    mastery_rate_label: str
    # Recent
    recent_days_title: str
    recent_days: Tuple[ProgressDayRow, ...]
    recent_attempts_title: str
    recent_attempts: Tuple[ProgressAttemptRow, ...]
    # Empty-state flags
    empty_vocab: bool
    never_practiced: bool
    no_attempts: bool
    nothing_due: bool
    no_attention: bool
    overview_hint: str
    activity_hint: str
    can_change_language: bool


def _format_rate(rate: Optional[float]) -> str:
    import config

    if rate is None:
        return config.ui("Chưa có lần trả lời", "No answers yet")
    pct = int(round(rate * 100))
    return config.ui(f"Nhớ đúng {pct}%", f"{pct}% remembered")


def _result_label(item: RecentAttemptItem) -> str:
    import config
    from vocabulary_library import attempt_status_label
    from attempt_history import LearningAttempt

    # Reuse Word Detail attempt wording via a thin LearningAttempt adapter.
    attempt = LearningAttempt(
        timestamp=item.timestamp,
        language_code="",
        word=item.word,
        user_answer="",
        expected_answer="",
        correct=item.correct,
        verdict=item.verdict or "wrong",
        hint_used=item.hint_used,
        prompt=item.prompt,
        vocab_id=item.vocab_id,
    )
    return attempt_status_label(attempt)


def _when_label(timestamp: str) -> str:
    return friendly_moment(timestamp) or "—"


def build_progress_view_model(
    snapshot: LearningProgressSnapshot,
    language_label: str,
    *,
    study_language_count: int = 1,
) -> ProgressViewModel:
    """Map LearningProgressSnapshot into localized Progress dashboard copy."""
    import config

    empty = int(snapshot.vocab_total or 0) <= 0
    practiced = int(snapshot.practiced_word_count or 0)
    never = (not empty) and practiced == 0
    no_attempts = int(snapshot.total_attempt_count or 0) == 0
    nothing_due = int(snapshot.due_review_count or 0) == 0
    no_attention = int(snapshot.attention_word_count or 0) == 0

    if empty:
        overview_hint = config.ui(
            "Bạn chưa có từ nào. Hãy thêm từ để bắt đầu.",
            "You have no words yet. Add some to begin.",
        )
        total_label = config.ui("0 từ", "0 words")
        practiced_label = config.ui("Đã luyện 0 từ", "0 words practiced")
        new_label = config.ui("0 từ chưa học", "0 not studied yet")
        due_label = config.ui("Không có từ cần ôn hôm nay", "Nothing to review now")
        future_label = config.ui("0 từ ôn sau", "0 to review later")
        attention_label = config.ui("Không có từ hay sai", "No tricky words")
    else:
        overview_hint = ""
        if never:
            overview_hint = config.ui(
                "Bạn đã có từ rồi. Học buổi đầu tiên thôi!",
                "Your words are ready. Start your first session!",
            )
        total_label = config.ui(f"{snapshot.vocab_total} từ", f"{snapshot.vocab_total} words")
        practiced_label = config.ui(f"Đã luyện {practiced} từ", f"{practiced} words practiced")
        new_label = config.ui(
            f"{snapshot.new_word_count} từ chưa học",
            f"{snapshot.new_word_count} not studied yet",
        )
        if nothing_due:
            due_label = config.ui("Không có từ cần ôn hôm nay", "Nothing to review now")
        else:
            due_label = config.ui(
                f"{snapshot.due_review_count} từ cần ôn",
                f"{snapshot.due_review_count} to review",
            )
        future_label = config.ui(
            f"{snapshot.future_review_count} từ ôn sau",
            f"{snapshot.future_review_count} to review later",
        )
        if no_attention:
            attention_label = config.ui("Không có từ hay sai", "No tricky words")
        else:
            attention_label = config.ui(
                f"{snapshot.attention_word_count} từ cần luyện lại",
                f"{snapshot.attention_word_count} words to practice again",
            )

    if no_attempts:
        activity_hint = config.ui(
            "Bạn chưa trả lời câu nào.",
            "You have not answered anything yet.",
        )
        attempts_label = config.ui("0 lần trả lời", "0 answers")
        mastery_answers_label = config.ui("Nhớ đúng 0 lần", "0 remembered")
    else:
        activity_hint = ""
        attempts_label = config.ui(
            f"{snapshot.total_attempt_count} lần trả lời",
            f"{snapshot.total_attempt_count} answers",
        )
        mastery_answers_label = config.ui(
            f"Nhớ đúng {snapshot.mastery_attempt_count} lần",
            f"{snapshot.mastery_attempt_count} remembered",
        )

    peak = max((day.attempt_count for day in snapshot.recent_days), default=0)
    day_rows = []
    for day in snapshot.recent_days:
        ratio = (day.attempt_count / peak) if peak else 0.0
        day_rows.append(
            ProgressDayRow(
                date_label=friendly_iso_day(day.date),
                summary_label=config.ui(
                    f"{day.attempt_count} câu · nhớ đúng {day.mastery_attempt_count}",
                    f"{day.attempt_count} answers · {day.mastery_attempt_count} remembered",
                ),
                attempt_count=day.attempt_count,
                mastery_attempt_count=day.mastery_attempt_count,
                bar_ratio=ratio,
            )
        )

    attempt_rows = tuple(
        ProgressAttemptRow(
            word=item.word,
            when_label=_when_label(item.timestamp),
            result_label=_result_label(item),
        )
        for item in snapshot.recent_attempts
    )

    return ProgressViewModel(
        language_code=snapshot.language_code,
        language_label=language_label,
        title=config.ui("Tiến độ", "Progress"),
        total_label=total_label,
        practiced_label=practiced_label,
        new_label=new_label,
        due_label=due_label,
        future_label=future_label,
        attention_label=attention_label,
        attempts_label=attempts_label,
        mastery_answers_label=mastery_answers_label,
        mastery_rate_label=_format_rate(snapshot.mastery_attempt_rate),
        recent_days_title=config.ui("7 ngày gần đây", "Last 7 days"),
        recent_days=tuple(day_rows),
        recent_attempts_title=config.ui("Câu trả lời gần đây", "Recent answers"),
        recent_attempts=attempt_rows,
        empty_vocab=empty,
        never_practiced=never,
        no_attempts=no_attempts,
        nothing_due=nothing_due,
        no_attention=no_attention,
        overview_hint=overview_hint,
        activity_hint=activity_hint,
        can_change_language=int(study_language_count) > 1,
    )
