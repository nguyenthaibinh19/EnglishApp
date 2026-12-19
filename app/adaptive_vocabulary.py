"""Unified adaptive vocabulary session. Pure domain state. No Tkinter or SRS writes.

Each planned word gets one varied active exercise per session
(multiple choice, missing letters, or independent recall), rotated across
sessions via purpose-aware bounded LRU selection over feasible active kinds.

Rotation guarantee & limitations:
- For an eligible NEW/DUE word in a ``planned`` session, rotation filters
  ``exercise_history`` to ``review_purpose == "planned"`` so practice-only
  (``free_review`` / ``future_fallback``) history cannot consume or postpone
  authoritative ``independent_recall`` opportunities.
- When all three active kinds are feasible and local ``exercise_history`` is
  available, every feasible kind (including ``independent_recall``) appears at
  least once every <= 3 eligible planned sessions in which that word is
  selected and submitted (not abandoned).
- ``exercise_history`` is device-local only; rotation order is not guaranteed
  to match across different devices or when practice storage is unavailable.

Completion vs SRS mastery:
- Recognition (multiple choice) and assisted (missing letters / guided typing)
  submissions may complete a word in the current session, emit a device-local
  PracticeRecord and ExerciseHistoryEntry, and NEVER emit an IndependentWrite
  (no LearningAttempt, no Progress.record, no SRS change, no sync outbox event).
- Only an eligible unassisted independent recall in a ``planned`` session
  (NEW or DUE word) emits an IndependentWrite.
- ``FUTURE`` fallback words and ``free_review`` sessions are strictly
  practice-only: even independent recall produces ``write=None`` and only emits
  an ExerciseHistoryEntry for local rotation.

Policy id ``adaptive-vocab-session-v1`` is not an SRS algorithm id.
"""

from __future__ import annotations

import random
import uuid
from collections import deque
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Deque, Dict, Iterable, List, Optional, Sequence

import config
from srs import is_due, is_new, utc_now
from text_utils import accepted_forms, display_word, entry_word, match_answer, normalize
from vocabulary_model import entry_example, entry_meaning
from vocab_identity import entry_id

from practice_record import (
    POLICY_ID,
    build_exercise_history_entry,
    parse_practice_time,
    practice_start_level,
    usable_practice,
)

STEP_DOWN_FAILURES = 2
# Soft cap used only to prefer another planned word after a failure.
PRESENTATION_CAP = 48
# Hard bound: after this many presentations without independent completion,
# the word is deferred (not completed) so the session cannot loop forever.
DEFER_AFTER_PRESENTATIONS = 48
# Compact study content width. The window minimum is 480; this stays inside it.
STUDY_CONTENT_WIDTH = 420
MAX_MASK_ROWS = 4
# Blank, fixed glyph, and space gap, in pixels, matching the card widgets.
_MASK_METRICS = {
    "missing_letters": (40, 22, 12),
    "guided_typing": (26, 24, 14),
}

INTRODUCTION = "introduction"
MULTIPLE_CHOICE = "multiple_choice"
MISSING_LETTERS = "missing_letters"
GUIDED_TYPING = "guided_typing"
INDEPENDENT_RECALL = "independent_recall"

LADDER: tuple[str, ...] = (
    INTRODUCTION,
    MULTIPLE_CHOICE,
    MISSING_LETTERS,
    GUIDED_TYPING,
    INDEPENDENT_RECALL,
)

ACTIVE_EXERCISES: tuple[str, ...] = (
    MULTIPLE_CHOICE,
    MISSING_LETTERS,
    INDEPENDENT_RECALL,
)

SESSION_PURPOSE_PLANNED = "planned"
SESSION_PURPOSE_FREE_REVIEW = "free_review"
SESSION_PURPOSES: tuple[str, ...] = (
    SESSION_PURPOSE_PLANNED,
    SESSION_PURPOSE_FREE_REVIEW,
)

ELIGIBILITY_AUTHORITATIVE = "authoritative"
ELIGIBILITY_PRACTICE_ONLY = "practice_only"

SUPPORT = {
    INTRODUCTION: "recognition",
    MULTIPLE_CHOICE: "recognition",
    MISSING_LETTERS: "assisted",
    GUIDED_TYPING: "assisted",
    INDEPENDENT_RECALL: "independent",
}

def _kicker(kind: str) -> str:
    labels = {
        INTRODUCTION: ("Làm quen", "Introduction"),
        MULTIPLE_CHOICE: ("Trắc nghiệm", "Multiple choice"),
        MISSING_LETTERS: ("Điền khuyết", "Fill the letters"),
        GUIDED_TYPING: ("Gõ có gợi ý", "Guided typing"),
        INDEPENDENT_RECALL: ("Gõ từ", "Type the word"),
    }
    vi, en = labels[kind]
    return config.ui(vi, en)


@dataclass(frozen=True)
class ExerciseCard:
    kind: str
    intended_kind: str
    support_level: str
    vocab_id: str
    language_code: str
    kicker: str
    prompt: str
    show_word: str = ""
    show_meaning: str = ""
    show_example: str = ""
    choices: tuple[str, ...] = ()
    correct_index: int = -1
    mask: str = ""
    guidance: str = ""
    reveal_word: str = ""
    accepted_answers: tuple[str, ...] = ()
    exercise_instance_id: str = ""


@dataclass(frozen=True)
class IndependentWrite:
    """One authoritative unassisted independent-recall submission.

    Recognition, assisted, FUTURE-fallback, and free-review submissions never
    produce this record. A near verdict is session-correct with mastered=False.
    """

    vocab_id: str
    language_code: str
    word: str
    user_answer: str
    expected_answer: str
    prompt: str
    verdict: str
    mastered: bool
    hint_used: bool = False


@dataclass(frozen=True)
class SubmitResult:
    status: str
    success: Optional[bool] = None
    verdict: str = ""
    tone: str = ""
    feedback: str = ""
    write: Optional[IndependentWrite] = None
    completed_word: bool = False
    session_finished: bool = False
    practice: object = None
    history_entry: object = None


@dataclass(frozen=True)
class SpeechPlan:
    allowed: bool
    text: str = ""
    reason: str = ""


@dataclass
class _WordState:
    vocab_id: str
    level: int
    consecutive_failures: int = 0
    assist_depth: int = 1
    completed: bool = False
    deferred: bool = False
    presentations: int = 0
    used_hint: bool = False
    write_eligibility: str = ELIGIBILITY_AUTHORITATIVE
    review_purpose: str = "planned"


@dataclass
class _Pending:
    vocab_id: str
    action: str
    write: Optional[IndependentWrite] = None


@dataclass
class SessionCounters:
    planned: int = 0
    words_completed: int = 0
    words_deferred: int = 0
    independent_answered: int = 0
    independent_session_correct: int = 0
    independent_mastered: int = 0
    recognition_successes: int = 0
    assisted_successes: int = 0
    practice_only_recall_successes: int = 0


def speech_for_card(card: Optional[ExerciseCard], phase: str) -> SpeechPlan:
    """Hearing the answer is allowed on introduction and after a checked card."""
    if card is None:
        return SpeechPlan(False, reason="no card")
    if phase == "answer" and card.kind == INTRODUCTION and card.show_word:
        return SpeechPlan(True, text=card.show_word)
    if phase == "feedback" and card.reveal_word:
        return SpeechPlan(True, text=card.reveal_word)
    if phase == "answer":
        return SpeechPlan(False, reason="answer stays hidden until check")
    return SpeechPlan(False, reason="nothing to speak")


def mask_target(word: str, rng: random.Random) -> Optional[str]:
    """Hide some letters. Spaces and punctuation stay. None when nothing meaningful remains."""
    chars = list(word or "")
    letters = [index for index, char in enumerate(chars) if char.isalpha()]
    if len(letters) < 2:
        return None
    hide_count = min(max(1, len(letters) // 2), len(letters) - 1)
    hidden = set(rng.sample(letters, hide_count))
    masked = "".join("_" if index in hidden else char for index, char in enumerate(chars))
    if "_" not in masked:
        return None
    return masked


def guided_reveal_count(word: str, depth: int) -> int:
    """How many leading characters to show. Never the whole word when it is longer than one."""
    text = word or ""
    level = min(max(int(depth), 1), 3)
    if len(text) > 1:
        return min(level, len(text) - 1)
    return 0


def guided_pattern(word: str, depth: int) -> str:
    """Prefix plus the word shape. Unrevealed letters are underscores. Spaces stay visible."""
    text = word or ""
    reveal = guided_reveal_count(text, depth)
    chars = []
    for index, char in enumerate(text):
        if index < reveal or not char.isalpha():
            chars.append(char)
        else:
            chars.append("_")
    return "".join(chars)


def guided_guidance(word: str, depth: int) -> str:
    """Short learner line. The pattern carries the prefix. Policy levels stay off the card."""
    del word, depth
    return config.ui("Gõ cả từ.", "Type the whole word.")


def reconstruct_mask(mask: str, fills: Sequence[str]) -> str:
    """Put one learner character into each blank. Fixed characters, spaces and marks stay."""
    pieces = []
    cursor = 0
    supplied = list(fills or ())
    for char in mask or "":
        if char != "_":
            pieces.append(char)
            continue
        piece = ""
        if cursor < len(supplied):
            raw = str(supplied[cursor] or "")
            piece = raw[:1]
        cursor += 1
        pieces.append(piece)
    return "".join(pieces)


def split_mask_rows(mask: str, kind: str, width: int = STUDY_CONTENT_WIDTH) -> list[str]:
    """Wrap a mask into rows that stay inside the compact study card."""
    metrics = _MASK_METRICS.get(kind)
    if metrics is None:
        return [mask] if mask else []
    box, fixed, gap = metrics
    rows: list[str] = []
    current: list[str] = []
    used = 0
    for char in mask or "":
        if char == " ":
            cell = gap
        elif char == "_":
            cell = box
        else:
            cell = fixed
        if current and used + cell > width:
            rows.append("".join(current))
            current = []
            used = 0
            if char == " ":
                continue
        current.append(char)
        used += cell
    if current:
        rows.append("".join(current))
    return rows


def mask_usable(mask: str, kind: str) -> bool:
    """False when wrapping still needs more rows than the compact card can show."""
    if not mask or kind not in _MASK_METRICS:
        return False
    return len(split_mask_rows(mask, kind)) <= MAX_MASK_ROWS


def missing_letters_ready(mask: str, answer: str) -> bool:
    """True when every blank is one letter and every fixed character is still in place."""
    pattern = mask or ""
    text = answer or ""
    if "_" not in pattern or len(text) != len(pattern):
        return False
    for pattern_char, typed in zip(pattern, text):
        if pattern_char == "_":
            if not typed.isalpha():
                return False
        elif typed != pattern_char:
            return False
    return True


def _forms(entry: dict, language_code: str) -> set[str]:
    return accepted_forms(entry, language_code=language_code)


def generate_multiple_choice(
    entry: dict,
    pool: Sequence[dict],
    rng: random.Random,
    language_code: str,
) -> Optional[ExerciseCard]:
    meaning = entry_meaning(entry)
    if not normalize(meaning):
        return None
    correct = display_word(entry) or entry_word(entry)
    correct_forms = _forms(entry, language_code)
    if not correct_forms:
        return None
    for other in pool:
        if other is entry:
            continue
        if entry_id(other) and entry_id(other) == entry_id(entry):
            continue
        if normalize(entry_meaning(other)) == normalize(meaning):
            return None
        if _forms(other, language_code) & correct_forms:
            return None
    distractors: List[str] = []
    seen = set(correct_forms)
    order = list(pool)
    rng.shuffle(order)
    for other in order:
        if entry_id(other) == entry_id(entry):
            continue
        label = display_word(other) or entry_word(other)
        forms = _forms(other, language_code)
        if not label or not forms or forms & seen or forms & correct_forms:
            continue
        if normalize(entry_meaning(other)) == normalize(meaning):
            continue
        distractors.append(label)
        seen |= forms
        if len(distractors) == 3:
            break
    if len(distractors) < 2:
        return None
    labels = distractors + [correct]
    rng.shuffle(labels)
    return _card(
        entry,
        language_code,
        MULTIPLE_CHOICE,
        MULTIPLE_CHOICE,
        prompt=meaning,
        choices=tuple(labels),
        correct_index=labels.index(correct),
            guidance=config.ui("Chọn từ đúng.", "Choose the word."),
        reveal_word=correct,
    )


def _card(entry, language_code, kind, intended, **kwargs) -> ExerciseCard:
    return ExerciseCard(
        kind=kind,
        intended_kind=intended,
        support_level=SUPPORT[kind],
        vocab_id=entry_id(entry),
        language_code=language_code,
        kicker=_kicker(kind),
        reveal_word=kwargs.pop("reveal_word", display_word(entry) or entry_word(entry)),
        accepted_answers=tuple(sorted(_forms(entry, language_code))),
        **kwargs,
    )


def build_exercise(
    entry: dict,
    pool: Sequence[dict],
    rng: random.Random,
    language_code: str,
    kind: str,
    assist_depth: int = 1,
) -> ExerciseCard:
    """Build ``kind`` or the nearest valid exercise. The intended step stays on the card."""
    order = [kind]
    for candidate in (MISSING_LETTERS, GUIDED_TYPING, MULTIPLE_CHOICE, INTRODUCTION):
        if candidate not in order and candidate != INDEPENDENT_RECALL:
            order.append(candidate)
    if kind == INDEPENDENT_RECALL:
        order = [INDEPENDENT_RECALL]
    for candidate in order:
        card = _build_exact(entry, pool, rng, language_code, candidate, assist_depth, kind)
        if card is not None:
            return card
    return _build_exact(entry, pool, rng, language_code, INTRODUCTION, assist_depth, kind)


def _build_exact(entry, pool, rng, language_code, kind, assist_depth, intended) -> Optional[ExerciseCard]:
    word = display_word(entry) or entry_word(entry)
    meaning = entry_meaning(entry)
    if kind == INTRODUCTION:
        example = entry_example(entry)
        return _card(
            entry,
            language_code,
            INTRODUCTION,
            intended,
            prompt=meaning,
            show_word=word,
            show_meaning=meaning,
            show_example=example,
            guidance="",
            reveal_word=word,
        )
    if kind == MULTIPLE_CHOICE:
        card = generate_multiple_choice(entry, pool, rng, language_code)
        if card is None:
            return None
        return ExerciseCard(
            kind=card.kind,
            intended_kind=intended,
            support_level=card.support_level,
            vocab_id=card.vocab_id,
            language_code=card.language_code,
            kicker=card.kicker,
            prompt=card.prompt,
            choices=card.choices,
            correct_index=card.correct_index,
            guidance=card.guidance,
            reveal_word=card.reveal_word,
            accepted_answers=card.accepted_answers,
        )
    if kind == MISSING_LETTERS:
        masked = mask_target(word, rng)
        if masked is None or not mask_usable(masked, MISSING_LETTERS):
            return None
        return _card(
            entry,
            language_code,
            MISSING_LETTERS,
            intended,
            prompt=meaning,
            mask=masked,
            guidance=config.ui("Điền các chữ còn thiếu.", "Fill in the missing letters."),
            reveal_word=word,
        )
    if kind == GUIDED_TYPING:
        if len(word) < 2:
            return None
        pattern = guided_pattern(word, assist_depth)
        if not mask_usable(pattern, GUIDED_TYPING):
            return None
        return _card(
            entry,
            language_code,
            GUIDED_TYPING,
            intended,
            prompt=meaning,
            mask=pattern,
            guidance=guided_guidance(word, assist_depth),
            reveal_word=word,
        )
    if kind == INDEPENDENT_RECALL:
        return _card(
            entry,
            language_code,
            INDEPENDENT_RECALL,
            intended,
            prompt=meaning,
            guidance=config.ui("Tự nhớ từ này.", "Recall this word."),
            reveal_word=word,
            show_example="",
        )
    return None


def starting_level(
    stats: Optional[dict],
    latest_attempt,
    *,
    now: Optional[datetime] = None,
    practice=(),
) -> str:
    """New words start at introduction. A non-mastered latest attempt starts one step easier.

    Recent practice can change that start. An exact unaided attempt stays at
    independent recall. Assisted success never promotes a non-mastered word
    to independent recall. Two recent practice failures can start one step easier.
    Practice that is older than, or equal to, the latest independent attempt
    does not override that attempt.
    """
    now = now or utc_now()
    base = _base_starting_level(stats, latest_attempt, now=now)
    if base == INDEPENDENT_RECALL:
        return base
    after = None
    if latest_attempt is not None:
        after = parse_practice_time(getattr(latest_attempt, "timestamp", "") or "")
    return practice_start_level(
        base,
        practice,
        allow_promote=base == INTRODUCTION,
        now=now,
        after=after,
    )


def _base_starting_level(stats, latest_attempt, *, now: datetime) -> str:
    if latest_attempt is None and is_new(stats):
        return INTRODUCTION
    mastered = _attempt_mastered(latest_attempt)
    if latest_attempt is None and stats and not is_new(stats):
        mastered = int(stats.get("streak") or 0) > 0
    if not mastered:
        return GUIDED_TYPING
    if is_due(stats, now):
        return INDEPENDENT_RECALL
    return INDEPENDENT_RECALL


def _attempt_mastered(attempt) -> bool:
    if attempt is None:
        return False
    return bool(attempt.correct) and attempt.verdict == "exact" and not attempt.hint_used


def _ordered_recent_actual_kinds(
    attempts: Iterable,
    practice_records,
    exercise_history,
    *,
    vocab_id: str,
    language_code: str,
    now: datetime,
    review_purpose: str = "planned",
) -> list[str]:
    """Return oldest-to-newest actual rendered exercise kinds for one word.

    Purpose-aware ordering:
    - When ``exercise_history`` contains valid rows for this word/language,
      ``review_purpose == "planned"`` filters to ``review_purpose == "planned"``
      so ``free_review`` and ``future_fallback`` history cannot consume or
      postpone authoritative ``independent_recall`` opportunities.
    - Practice-only purposes (``free_review`` / ``future_fallback``) see all
      ``exercise_history`` rows to preserve immediate cross-purpose variety.
    - Even if planned-only filtering yields zero rows (e.g. a word practiced
      only in ``free_review`` so far), we do NOT fall through to legacy
      ``practice_records`` (which lacks ``review_purpose`` and would leak
      practice-only rows into planned rotation).
    - Pre-history legacy attempts strictly older than the earliest
      ``exercise_history`` timestamp and strictly newer attempts (e.g. later
      locked ``VocabQuizApp`` runs) are preserved in chronological order.
    - When ``exercise_history`` is completely empty (genuine legacy v1 store or
      unavailable practice storage), falls back deterministically to
      ``usable_practice`` and matching ``attempts`` sorted by
      ``(parsed_utc, source_rank, index)`` without any fuzzy timestamp window.
    """
    from datetime import timezone

    epoch = datetime.min.replace(tzinfo=timezone.utc)
    lang = str(language_code or "").strip().lower()
    purpose = str(review_purpose or "planned").strip().lower()
    matching_attempts = []
    for idx, att in enumerate(attempts or ()):
        if str(getattr(att, "vocab_id", "") or "") != vocab_id:
            continue
        code = str(getattr(att, "language_code", "") or "").strip().lower()
        if code and code != lang:
            continue
        ts = parse_practice_time(getattr(att, "timestamp", "") or "")
        kind = GUIDED_TYPING if bool(getattr(att, "hint_used", False)) else INDEPENDENT_RECALL
        matching_attempts.append((ts, idx, kind))

    all_history_rows = [
        (
            (int(getattr(item, "history_id", 0) or 0) or idx + 1),
            idx,
            item,
        )
        for idx, item in enumerate(exercise_history or ())
        if str(getattr(item, "vocab_id", "") or "") == vocab_id
        and str(getattr(item, "language_code", "") or "").strip().lower() == lang
        and str(getattr(item, "actual_kind", "") or "") in LADDER
    ]
    if all_history_rows:
        all_history_rows.sort(key=lambda row: (row[0], row[1]))
        if purpose == "planned":
            relevant_rows = [
                row
                for row in all_history_rows
                if str(getattr(row[2], "review_purpose", "") or "").strip().lower()
                == "planned"
            ]
        else:
            relevant_rows = all_history_rows
        earliest_ts = parse_practice_time(
            getattr(all_history_rows[0][2], "occurred_at", "") or ""
        )
        latest_ts = parse_practice_time(
            getattr(all_history_rows[-1][2], "occurred_at", "") or ""
        )
        kinds: list[str] = []
        if earliest_ts is not None:
            earlier_attempts = [
                (ts, idx, kind)
                for ts, idx, kind in matching_attempts
                if ts is not None and ts < earliest_ts
            ]
            earlier_attempts.sort(key=lambda row: (row[0], row[1]))
            kinds.extend(row[2] for row in earlier_attempts)
        kinds.extend(str(row[2].actual_kind) for row in relevant_rows)
        if latest_ts is not None:
            later_attempts = [
                (ts, idx, kind)
                for ts, idx, kind in matching_attempts
                if ts is not None and ts > latest_ts
            ]
            later_attempts.sort(key=lambda row: (row[0], row[1]))
            kinds.extend(row[2] for row in later_attempts)
        return kinds

    # Legacy fallback without exercise_history: deterministic sort, no 5s heuristic.
    events: list[tuple[datetime, int, int, str]] = []
    for idx, rec in enumerate(usable_practice(practice_records, now=now)):
        if str(getattr(rec, "vocab_id", "") or "") != vocab_id:
            continue
        if str(getattr(rec, "language_code", "") or "").strip().lower() != lang:
            continue
        ts = parse_practice_time(getattr(rec, "occurred_at", "") or "") or epoch
        events.append((ts, 0, idx, str(rec.actual_kind)))
    for ts, idx, kind in matching_attempts:
        events.append((ts or epoch, 1, idx, kind))
    events.sort(key=lambda row: (row[0], row[1], row[2]))
    return [row[3] for row in events]


def _exercise_feasible(
    entry: dict,
    pool: Sequence[dict],
    language_code: str,
    kind: str,
) -> bool:
    if kind == INDEPENDENT_RECALL:
        return True
    if kind == MULTIPLE_CHOICE:
        return generate_multiple_choice(entry, pool, random.Random(0), language_code) is not None
    word = display_word(entry) or entry_word(entry)
    if kind == MISSING_LETTERS:
        masked = mask_target(word, random.Random(0))
        return bool(masked and mask_usable(masked, MISSING_LETTERS))
    if kind == GUIDED_TYPING:
        return len(word) >= 2 and mask_usable(guided_pattern(word, 1), GUIDED_TYPING)
    return True


def choose_exercise_kind(
    entry: dict,
    pool: Sequence[dict],
    rng: random.Random,
    language_code: str,
    *,
    recent_kinds: Sequence[str] = (),
    last_kind: Optional[str] = None,
    kind_counts: Optional[Dict[str, int]] = None,
) -> str:
    """Purpose-aware bounded LRU rotation across feasible active kinds.

    Callers pass purpose-filtered ``recent_kinds`` (from
    ``_ordered_recent_actual_kinds``): for eligible ``planned`` words with
    local ``exercise_history`` available, every feasible kind (including
    ``independent_recall``) is guaranteed to be selected at least once every
    ``len(feasible)`` (<= 3) eligible planned sessions in which the word
    participates and is submitted (not abandoned). Not guaranteed across
    different devices or when practice storage is unavailable.
    """
    feasible = [
        kind
        for kind in ACTIVE_EXERCISES
        if _exercise_feasible(entry, pool, language_code, kind)
    ]
    if not feasible:
        feasible = [INDEPENDENT_RECALL]
    history = list(recent_kinds or ())
    if not history and last_kind:
        history = [last_kind]
    last_pos = {kind: -1 for kind in feasible}
    for pos, kind in enumerate(history):
        if kind in last_pos:
            last_pos[kind] = pos
    unseen = [kind for kind in feasible if last_pos[kind] == -1]
    if unseen:
        candidates = unseen
    else:
        oldest = min(last_pos.values())
        candidates = [kind for kind in feasible if last_pos[kind] == oldest]
    if kind_counts is not None:
        min_count = min(kind_counts.get(kind, 0) for kind in candidates)
        best = [kind for kind in candidates if kind_counts.get(kind, 0) == min_count]
    else:
        best = candidates
    chosen = rng.choice(best)
    if kind_counts is not None:
        kind_counts[chosen] = kind_counts.get(chosen, 0) + 1
    return chosen


def latest_attempt_for(attempts: Iterable, vocab_id: str, language_code: str):
    found = None
    for attempt in attempts or ():
        if str(getattr(attempt, "vocab_id", "") or "") != vocab_id:
            continue
        code = str(getattr(attempt, "language_code", "") or "")
        if code and code != language_code:
            continue
        found = attempt
    return found


class AdaptiveVocabularySession:
    """One unlocked vocabulary session. State is keyed by language and vocabulary id."""

    def __init__(
        self,
        entries: Sequence[dict],
        *,
        language_code: str,
        pool: Sequence[dict] = None,
        progress_words: Optional[dict] = None,
        attempts: Iterable = (),
        rng: Optional[random.Random] = None,
        now: Optional[datetime] = None,
        session_id: str = "",
        step_down_after: int = STEP_DOWN_FAILURES,
        level_overrides: Optional[dict] = None,
        practice_history=(),
        exercise_history=(),
        session_purpose: str = SESSION_PURPOSE_PLANNED,
        practice_only_vocab_ids: Iterable[str] = (),
    ):
        purpose = str(session_purpose or SESSION_PURPOSE_PLANNED).strip().lower()
        if purpose not in SESSION_PURPOSES:
            raise ValueError(f"Unsupported session_purpose: {session_purpose!r}")
        self.session_purpose = purpose
        self.session_id = session_id or uuid.uuid4().hex
        self.language_code = str(language_code or "").strip().lower()
        self.rng = rng or random.Random()
        self.now = now or utc_now()
        self.step_down_after = max(1, int(step_down_after))
        self.pool = list(pool if pool is not None else entries)
        self.progress_words = progress_words or {}
        self.abandoned = False
        self._completion_taken = False
        self._entries: Dict[str, dict] = {}
        self._states: Dict[str, _WordState] = {}
        self._order: Deque[str] = deque()
        self._pending: Optional[_Pending] = None
        self._card: Optional[ExerciseCard] = None
        self.counters = SessionCounters()
        overrides = level_overrides or {}
        practice_only_set = {str(vid or "").strip() for vid in (practice_only_vocab_ids or ()) if str(vid or "").strip()}
        history: Dict[str, list] = {}
        for record in practice_history or ():
            if str(getattr(record, "language_code", "") or "").strip().lower() != self.language_code:
                continue
            history.setdefault(str(getattr(record, "vocab_id", "") or ""), []).append(record)
        ex_history: Dict[str, list] = {}
        for item in exercise_history or ():
            if str(getattr(item, "language_code", "") or "").strip().lower() != self.language_code:
                continue
            ex_history.setdefault(str(getattr(item, "vocab_id", "") or ""), []).append(item)
        attempts_list = list(attempts or ())
        seen = set()
        kind_counts: Dict[str, int] = {kind: 0 for kind in ACTIVE_EXERCISES}
        for entry in entries or ():
            if not isinstance(entry, dict):
                continue
            vid = entry_id(entry)
            if not vid or vid in seen:
                continue
            seen.add(vid)
            self._entries[vid] = entry
            if self.session_purpose == SESSION_PURPOSE_FREE_REVIEW:
                eligibility = ELIGIBILITY_PRACTICE_ONLY
                word_purpose = "free_review"
            elif vid in practice_only_set:
                eligibility = ELIGIBILITY_PRACTICE_ONLY
                word_purpose = "future_fallback"
            else:
                eligibility = ELIGIBILITY_AUTHORITATIVE
                word_purpose = "planned"
            override = overrides.get(vid)
            if override in LADDER:
                kind = override
            else:
                recent_kinds = _ordered_recent_actual_kinds(
                    attempts_list,
                    history.get(vid, ()),
                    ex_history.get(vid, ()),
                    vocab_id=vid,
                    language_code=self.language_code,
                    now=self.now,
                    review_purpose=word_purpose,
                )
                kind = choose_exercise_kind(
                    entry,
                    self.pool,
                    self.rng,
                    self.language_code,
                    recent_kinds=recent_kinds,
                    kind_counts=kind_counts,
                )
            if kind not in LADDER:
                kind = INDEPENDENT_RECALL
            self._states[vid] = _WordState(
                vocab_id=vid,
                level=LADDER.index(kind),
                write_eligibility=eligibility,
                review_purpose=word_purpose,
            )
            self._order.append(vid)
        self.counters.planned = len(self._order)
        self._rebuild()

    def is_authoritative_eligible(self, vocab_id: str) -> bool:
        """True only for NEW/DUE words in a planned (non-free-review) session."""
        state = self._states.get(str(vocab_id or "").strip())
        return state is not None and state.write_eligibility == ELIGIBILITY_AUTHORITATIVE

    @property
    def finished(self) -> bool:
        return self.counters.planned > 0 and self.counters.words_completed >= self.counters.planned

    @property
    def exhausted(self) -> bool:
        """True when no cards remain, including deferred-out unfinished words."""
        return not self._order and self._card is None

    @property
    def incomplete_exhausted(self) -> bool:
        """Session ended without full independent completion after some progress or deferral."""
        if not self.exhausted or self.finished or self.counters.planned <= 0:
            return False
        return self.counters.words_deferred > 0 or self.counters.words_completed > 0

    def current_card(self) -> Optional[ExerciseCard]:
        return self._card

    def state_key(self, vocab_id: str) -> tuple:
        return (self.session_id, self.language_code, vocab_id)

    def level_of(self, vocab_id: str) -> Optional[str]:
        state = self._states.get(vocab_id)
        if state is None:
            return None
        return LADDER[state.level]

    def abandon(self) -> None:
        self.abandoned = True

    def take_completion(self) -> bool:
        """True once, after every planned word has completed its exercise in this session.

        Exercise completion is distinct from SRS mastery: recognition/assisted
        completions do not imply independent SRS mastery.
        """
        if self.abandoned or not self.finished or self._completion_taken:
            return False
        if self.counters.words_deferred:
            return False
        self._completion_taken = True
        return True

    def defer_current_word(self) -> SubmitResult:
        """Leave the front word unfinished. Does not count as completed or mastery."""
        if self._pending is not None or self._card is None or self.abandoned:
            return SubmitResult("ignored")
        vid = self._card.vocab_id
        self._defer_word(vid)
        self._rebuild()
        return SubmitResult(
            "deferred",
            success=False,
            feedback=config.ui(
                "Từ này để lúc khác. Nó chưa được tính hoàn thành.",
                "This word is left for later. It does not count as completed.",
            ),
            session_finished=self.finished,
        )

    def submit(self, answer: str = "", choice_index: Optional[int] = None) -> SubmitResult:
        if self._pending is not None or self._card is None or self.abandoned:
            return SubmitResult("ignored")
        card = self._card
        if card.kind == INTRODUCTION:
            return SubmitResult("ignored")
        if card.kind == MULTIPLE_CHOICE:
            if choice_index is None:
                return SubmitResult(
                    "empty",
                    tone="empty",
                    feedback=config.ui("Hãy chọn một đáp án trước.", "Choose an answer first."),
                )
            return self._grade_choice(card, choice_index)
        text = str(answer or "").strip()
        if card.kind == MISSING_LETTERS and not missing_letters_ready(card.mask or "", text):
            return SubmitResult(
                "empty",
                tone="empty",
                feedback=config.ui(
                    "Hãy điền hết các chữ còn thiếu.",
                    "Fill every missing letter.",
                ),
            )
        if not text:
            return SubmitResult(
                "empty",
                tone="empty",
                feedback=config.ui("Hãy nhập câu trả lời trước.", "Type an answer first."),
            )
        return self._grade_text(card, text)

    def continue_card(self) -> SubmitResult:
        if self.abandoned:
            return SubmitResult("ignored")
        if self._pending is not None:
            result = self._apply_pending()
            return result
        card = self._card
        if card is not None and card.kind == INTRODUCTION:
            return self._queue_success(card, verdict="", tone="ok", feedback="")
        return SubmitResult("ignored")

    def request_assistance(self) -> SubmitResult:
        """Leave independent recall for guided typing. This is not an answer and not an attempt."""
        if self._pending is not None or self._card is None or self.abandoned:
            return SubmitResult("ignored")
        if self._card.kind != INDEPENDENT_RECALL:
            return SubmitResult("ignored")
        state = self._states[self._card.vocab_id]
        state.level = LADDER.index(GUIDED_TYPING)
        state.used_hint = True
        state.consecutive_failures = 0
        state.assist_depth = 1
        self._rebuild()
        return SubmitResult(
            "help",
            feedback=config.ui(
                "Luyện có hỗ trợ. Câu trả lời này không còn là nhớ độc lập.",
                "Assisted practice. This answer will not be independent.",
            ),
        )

    def _grade_choice(self, card: ExerciseCard, choice_index: int) -> SubmitResult:
        if choice_index < 0 or choice_index >= len(card.choices):
            return SubmitResult(
                "empty",
                tone="empty",
                feedback=config.ui("Hãy chọn một đáp án trước.", "Choose an answer first."),
            )
        history_entry = self._history_event(card)
        if choice_index == card.correct_index:
            self.counters.recognition_successes += 1
            practice = self._practice_event(card, "exact")
            self._pending = _Pending(card.vocab_id, "complete", None)
            return SubmitResult(
                "feedback",
                success=True,
                verdict="exact",
                tone="ok",
                feedback=config.ui(
                    f"Đúng rồi. Từ là {card.reveal_word}.",
                    f"That's it. The word is {card.reveal_word}.",
                ),
                write=None,
                completed_word=True,
                session_finished=False,
                practice=practice,
                history_entry=history_entry,
            )
        practice = self._practice_event(card, "wrong")
        self._pending = _Pending(card.vocab_id, "fail", None)
        return SubmitResult(
            "feedback",
            success=False,
            verdict="wrong",
            tone="bad",
            feedback=config.ui(
                f"Chưa đúng. Từ là {card.reveal_word}.",
                f"Not quite. The word is {card.reveal_word}.",
            ),
            write=None,
            completed_word=False,
            session_finished=False,
            practice=practice,
            history_entry=history_entry,
        )

    def _grade_text(self, card: ExerciseCard, answer: str) -> SubmitResult:
        entry = self._entries[card.vocab_id]
        verdict, _matched = match_answer(
            answer,
            entry,
            config.TYPO_TOLERANCE,
            language_code=self.language_code,
        )
        if card.kind == INDEPENDENT_RECALL:
            return self._grade_independent(card, entry, answer, verdict)
        # Missing letters and guided typing are always assisted/practice-only:
        # never emit an IndependentWrite or alter SRS counters/streak.
        history_entry = self._history_event(card)
        if verdict == "exact":
            self.counters.assisted_successes += 1
            practice = self._practice_event(card, "exact")
            self._pending = _Pending(card.vocab_id, "complete", None)
            return SubmitResult(
                "feedback",
                success=True,
                verdict="exact",
                tone="ok",
                feedback=config.ui(
                    f"Đúng rồi. Từ là {card.reveal_word}.",
                    f"That's it. The word is {card.reveal_word}.",
                ),
                write=None,
                completed_word=True,
                session_finished=False,
                practice=practice,
                history_entry=history_entry,
            )
        normalized_verdict = "near" if verdict == "near" else "wrong"
        tone = "near" if normalized_verdict == "near" else "bad"
        feedback = (
            config.ui(
                f"Rất gần. Từ là {card.reveal_word}.",
                f"Very close. The word is {card.reveal_word}.",
            )
            if normalized_verdict == "near"
            else config.ui(
                f"Chưa đúng. Từ là {card.reveal_word}.",
                f"Not quite. The word is {card.reveal_word}.",
            )
        )
        practice = self._practice_event(card, normalized_verdict)
        self._pending = _Pending(card.vocab_id, "fail", None)
        return SubmitResult(
            "feedback",
            success=False,
            verdict=normalized_verdict,
            tone=tone,
            feedback=feedback,
            write=None,
            completed_word=False,
            session_finished=False,
            practice=practice,
            history_entry=history_entry,
        )

    def _grade_independent(self, card, entry, answer, verdict) -> SubmitResult:
        state = self._states[card.vocab_id]
        history_entry = self._history_event(card)
        normalized_verdict = verdict if verdict in ("exact", "near", "wrong") else "wrong"
        if state.write_eligibility != ELIGIBILITY_AUTHORITATIVE:
            # FUTURE fallback and free review are strictly practice-only:
            # never emit an IndependentWrite or alter SRS/LearningAttempt.
            if normalized_verdict in ("exact", "near"):
                self.counters.practice_only_recall_successes += 1
                action = "complete"
                if normalized_verdict == "exact":
                    tone = "ok"
                    feedback = config.ui(
                        f"Đúng rồi. Từ là {card.reveal_word}. (Ôn tập — không đổi lịch SRS.)",
                        f"That's it. The word is {card.reveal_word}. (Practice only — SRS unchanged.)",
                    )
                else:
                    tone = "near"
                    feedback = config.ui(
                        f"Rất gần. Từ là {card.reveal_word}. (Ôn tập — không đổi lịch SRS.)",
                        f"Very close. The word is {card.reveal_word}. (Practice only — SRS unchanged.)",
                    )
            else:
                meaning = entry_meaning(entry)
                action = "fail"
                tone = "bad"
                feedback = config.ui(
                    f"Chưa đúng. Từ là {card.reveal_word}. Nghĩa là {meaning}.",
                    f"Not quite. The word is {card.reveal_word}. It means {meaning}.",
                )
            self._pending = _Pending(card.vocab_id, action, None)
            return SubmitResult(
                "feedback",
                success=action == "complete",
                verdict=normalized_verdict,
                tone=tone,
                feedback=feedback,
                write=None,
                completed_word=action == "complete",
                session_finished=False,
                practice=None,
                history_entry=history_entry,
            )

        mastered = normalized_verdict == "exact"
        write = IndependentWrite(
            vocab_id=card.vocab_id,
            language_code=self.language_code,
            word=entry_word(entry),
            user_answer=answer,
            expected_answer=card.reveal_word,
            prompt=entry_meaning(entry),
            verdict=normalized_verdict,
            mastered=mastered,
            hint_used=False,
        )
        self.counters.independent_answered += 1
        if normalized_verdict in ("exact", "near"):
            self.counters.independent_session_correct += 1
            if mastered:
                self.counters.independent_mastered += 1
                feedback = config.ui(
                    f"Đúng rồi. Từ là {card.reveal_word}. Bạn đã tự nhớ ra.",
                    f"That's it. The word is {card.reveal_word}. You recalled it on your own.",
                )
                tone = "ok"
                action = "complete"
            else:
                feedback = config.ui(
                    f"Rất gần. Từ là {card.reveal_word}. Đây chưa phải lần tự nhớ chính xác.",
                    f"Very close. The word is {card.reveal_word}. This is not an exact recall yet.",
                )
                tone = "near"
                action = "complete"
        else:
            meaning = entry_meaning(entry)
            feedback = config.ui(
                f"Chưa đúng. Từ là {card.reveal_word}. Nghĩa là {meaning}.",
                f"Not quite. The word is {card.reveal_word}. It means {meaning}.",
            )
            tone = "bad"
            action = "fail"
        self._pending = _Pending(card.vocab_id, action, write)
        return SubmitResult(
            "feedback",
            success=action == "complete",
            verdict=write.verdict,
            tone=tone,
            feedback=feedback,
            write=write,
            completed_word=action == "complete",
            session_finished=False,
            history_entry=history_entry,
        )

    def _queue_success(self, card, *, verdict, tone, feedback) -> SubmitResult:
        if card.support_level == "recognition":
            self.counters.recognition_successes += 1
        elif card.support_level == "assisted":
            self.counters.assisted_successes += 1
        action = "advance"
        state = self._states[card.vocab_id]
        if LADDER[state.level] == INDEPENDENT_RECALL:
            action = "complete"
        self._pending = _Pending(card.vocab_id, action, None)
        outcome = "acknowledged" if card.kind == INTRODUCTION else (verdict or "exact")
        practice = self._practice_event(card, outcome)
        if card.kind == INTRODUCTION:
            self._apply_pending()
            return SubmitResult(
                "advanced",
                success=True,
                session_finished=self.finished,
                practice=practice,
            )
        return SubmitResult(
            "feedback",
            success=True,
            verdict=verdict,
            tone=tone,
            feedback=feedback,
            practice=practice,
        )

    def _queue_failure(self, card, *, verdict, feedback, tone: str = "bad") -> SubmitResult:
        self._pending = _Pending(card.vocab_id, "fail", None)
        outcome = verdict if verdict in ("near", "wrong") else "wrong"
        return SubmitResult(
            "feedback",
            success=False,
            verdict=verdict,
            tone=tone,
            feedback=feedback,
            practice=self._practice_event(card, outcome),
        )

    def _practice_event(self, card, outcome: str):
        """Recognition and assisted submissions only. Independent recall stays separate."""
        if card.support_level == "independent" or not card.exercise_instance_id:
            return None
        from attempt_history import utc_now_iso
        from practice_record import build_practice_record

        return build_practice_record(
            practice_event_id=uuid.uuid4().hex,
            exercise_instance_id=card.exercise_instance_id,
            session_id=self.session_id,
            vocab_id=card.vocab_id,
            language_code=self.language_code,
            actual_kind=card.kind,
            intended_kind=card.intended_kind,
            support_level=card.support_level,
            outcome=outcome,
            occurred_at=utc_now_iso(),
        )

    def _history_event(self, card: ExerciseCard):
        """Device-local rendered exercise event for bounded rotation (all graded kinds)."""
        if card.kind == INTRODUCTION or not card.exercise_instance_id:
            return None
        state = self._states.get(card.vocab_id)
        if state is None:
            return None
        from attempt_history import utc_now_iso

        return build_exercise_history_entry(
            exercise_instance_id=card.exercise_instance_id,
            session_id=self.session_id,
            vocab_id=card.vocab_id,
            language_code=self.language_code,
            actual_kind=card.kind,
            intended_kind=card.intended_kind,
            review_purpose=state.review_purpose,
            occurred_at=utc_now_iso(),
        )

    def _apply_pending(self) -> SubmitResult:
        pending = self._pending
        self._pending = None
        if pending is None:
            return SubmitResult("ignored")
        state = self._states[pending.vocab_id]
        finished_now = False
        if pending.action == "complete":
            if not state.completed:
                state.completed = True
                state.deferred = False
                self.counters.words_completed += 1
            self._order = deque(vid for vid in self._order if vid != pending.vocab_id)
            finished_now = self.finished
        elif pending.action == "advance":
            # Only used for explicit INTRODUCTION cards.
            state.level = LADDER.index(MULTIPLE_CHOICE)
            state.consecutive_failures = 0
            state.assist_depth = 1
        elif pending.action == "fail":
            state.consecutive_failures += 1
            current_kind = LADDER[state.level]
            if current_kind == GUIDED_TYPING:
                state.assist_depth += 1
            if state.consecutive_failures >= self.step_down_after:
                if current_kind == INDEPENDENT_RECALL:
                    state.level = LADDER.index(GUIDED_TYPING)
                    state.used_hint = True
                elif current_kind == GUIDED_TYPING:
                    state.level = LADDER.index(MISSING_LETTERS)
                state.consecutive_failures = 0
                state.assist_depth = 1
            if state.presentations >= DEFER_AFTER_PRESENTATIONS:
                self._defer_word(pending.vocab_id)
            else:
                self._rotate(pending.vocab_id)
        self._rebuild()
        return SubmitResult("advanced", success=pending.action != "fail", session_finished=finished_now)

    def _defer_word(self, vocab_id: str) -> None:
        state = self._states.get(vocab_id)
        if state is None or state.completed:
            return
        if not state.deferred:
            state.deferred = True
            self.counters.words_deferred += 1
        self._order = deque(vid for vid in self._order if vid != vocab_id)

    def _rotate(self, vocab_id: str) -> None:
        if len(self._order) > 1 and self._order[0] == vocab_id:
            self._order.rotate(-1)

    def _prefer_word_under_cap(self) -> None:
        """One bounded pass. If every remaining word is at the cap, keep the front word."""
        total = len(self._order)
        if total <= 1:
            return
        if not any(self._states[vid].presentations < PRESENTATION_CAP for vid in self._order):
            return
        for _ in range(total - 1):
            if self._states[self._order[0]].presentations < PRESENTATION_CAP:
                return
            self._order.rotate(-1)

    def _rebuild(self) -> None:
        if not self._order:
            self._card = None
            return
        self._prefer_word_under_cap()
        vid = self._order[0]
        state = self._states[vid]
        state.presentations += 1
        kind = LADDER[state.level]
        card = build_exercise(
            self._entries[vid],
            self.pool,
            self.rng,
            self.language_code,
            kind,
            state.assist_depth,
        )
        self._card = replace(card, exercise_instance_id=uuid.uuid4().hex)


def apply_independent_write(progress, attempts, write: IndependentWrite, *, timestamp: str) -> None:
    """The existing attempt and progress path. Call this once per returned write."""
    from attempt_history import LearningAttempt

    progress.record(write.word, correct=write.mastered, vocab_id=write.vocab_id or None)
    attempts.record(
        LearningAttempt(
            timestamp=timestamp,
            language_code=write.language_code,
            word=write.word,
            user_answer=write.user_answer,
            expected_answer=write.expected_answer,
            correct=write.mastered,
            verdict=write.verdict,
            hint_used=bool(write.hint_used),
            prompt=write.prompt,
            vocab_id=write.vocab_id,
        )
    )


class AdaptivePreviewRefused(RuntimeError):
    """Raised when an unlocked-only study preview is opened under ScreenGuard lock."""


class AdaptiveSessionBridge:
    """Vocabulary completion bridge for one planned Adaptive Vocabulary session.

    Supports both unlocked sessions and locked ScreenGuard sessions.
    Leave does not mark the study activity complete. The completion call runs
    once, after every planned word has completed its exercise in this session
    (exercise completion is distinct from independent SRS mastery). Free-review
    sessions cannot attach a completion bridge.
    """

    def __init__(self, study_session, controller: AdaptiveVocabularySession, *, locked: bool = False):
        if getattr(controller, "session_purpose", SESSION_PURPOSE_PLANNED) == SESSION_PURPOSE_FREE_REVIEW:
            raise ValueError("Free-review sessions cannot attach a required StudySession completion bridge.")
        from study_session import KIND_VOCABULARY, STATUS_PENDING

        self.study_session = study_session
        self.controller = controller
        self.locked = bool(locked)
        self.completion_calls = 0
        self.kind = KIND_VOCABULARY
        if (
            study_session.has_activity(KIND_VOCABULARY)
            and study_session.status(KIND_VOCABULARY) == STATUS_PENDING
        ):
            study_session.start(KIND_VOCABULARY)

    def leave(self) -> None:
        self.controller.abandon()

    def note_finished(self) -> bool:
        if not self.controller.take_completion():
            return False
        if self.completion_calls:
            return False
        self.completion_calls += 1
        self.study_session.complete(self.kind)
        return True


def select_planned_entries(store, progress, limit: int, rng: random.Random, now=None) -> list:
    """Due and new words first, using the existing due filter. Does not write progress."""
    from scheduler import due_candidate_indices

    indices = due_candidate_indices(store, progress, now=now)
    ordered = list(indices)
    rng.shuffle(ordered)
    chosen = []
    for index in ordered:
        if len(chosen) >= max(0, int(limit)):
            break
        entry = store.get(index)
        if entry is not None:
            chosen.append(entry)
    return chosen
