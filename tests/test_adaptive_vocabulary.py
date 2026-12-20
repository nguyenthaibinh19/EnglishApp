"""Adaptive vocabulary ladder. Domain tests are not GUI proof."""

from __future__ import annotations

import random

import config
import pytest

from adaptive_vocabulary import (
    GUIDED_TYPING,
    INDEPENDENT_RECALL,
    INTRODUCTION,
    MISSING_LETTERS,
    MULTIPLE_CHOICE,
    AdaptivePreviewRefused,
    AdaptiveSessionBridge,
    AdaptiveVocabularySession,
    apply_independent_write,
    build_exercise,
    guided_guidance,
    guided_pattern,
    mask_usable,
    missing_letters_ready,
    reconstruct_mask,
    mask_target,
    split_mask_rows,
    speech_for_card,
    starting_level,
)
from attempt_history import LearningAttempt
from daily_study import DailyStudyPlan
from quiz_engine import QuizEngine
from study_session import KIND_READING, build_study_session

FIETS = "11111111-1111-4111-8111-111111111111"
HUIS = "22222222-2222-4222-8222-222222222222"
BOEK = "33333333-3333-4333-8333-333333333333"
WATER = "44444444-4444-4444-8444-444444444444"
POORT = "55555555-5555-4555-8555-555555555555"


def word(vid, text, meaning, example=""):
    entry = {"id": vid, "word": text, "meaning": meaning}
    if example:
        entry["example"] = example
    return entry


def pool():
    return [
        word(FIETS, "de fiets", "bicycle", "Ik ga met de fiets."),
        word(HUIS, "het huis", "house"),
        word(BOEK, "het boek", "book"),
        word(WATER, "het water", "water"),
    ]


def session(entries, **kwargs):
    items = list(entries)
    return AdaptiveVocabularySession(
        items,
        language_code="nl",
        pool=kwargs.pop("pool", pool()),
        rng=kwargs.pop("rng", random.Random(4)),
        **kwargs,
    )


def attempt(vid, *, correct, verdict, hint=False, language="nl"):
    return LearningAttempt(
        timestamp="2026-11-27T12:00:00+00:00",
        language_code=language,
        word="de fiets",
        user_answer="fiets" if correct else "nope",
        expected_answer="de fiets",
        correct=correct,
        verdict=verdict,
        hint_used=hint,
        prompt="bicycle",
        vocab_id=vid,
    )


def drive_success(controller: AdaptiveVocabularySession, limit=12):
    kinds = []
    for _ in range(limit):
        card = controller.current_card()
        if card is None:
            break
        kinds.append((card.vocab_id, card.kind))
        if card.kind == INTRODUCTION:
            controller.continue_card()
            continue
        if card.kind == MULTIPLE_CHOICE:
            result = controller.submit(choice_index=card.correct_index)
            assert result.write is None
            assert result.practice is not None
        elif card.kind == MISSING_LETTERS or card.kind == GUIDED_TYPING:
            result = controller.submit(card.reveal_word)
            assert result.write is None
            assert result.practice is not None
        else:
            result = controller.submit(card.reveal_word)
            assert result.write is not None
            assert result.practice is None
        assert result.history_entry is not None
        assert result.completed_word is True
        controller.continue_card()
        if controller.finished:
            break
    return kinds


def test_new_word_starts_at_introduction_and_mastered_due_word_at_recall():
    assert starting_level(None, None) == INTRODUCTION
    assert starting_level({"seen": 0}, None) == INTRODUCTION
    latest = attempt(FIETS, correct=False, verdict="wrong")
    assert starting_level({"seen": 2, "streak": 0}, latest) == GUIDED_TYPING
    mastered = attempt(FIETS, correct=True, verdict="exact")
    due = {"seen": 3, "streak": 2, "due_at": "2020-01-01T00:00:00+00:00"}
    assert starting_level(due, mastered) == INDEPENDENT_RECALL


def test_new_dutch_word_completes_in_one_exercise():
    controller = session([pool()[0]])
    kinds = [kind for _vid, kind in drive_success(controller)]
    assert len(kinds) == 1
    assert kinds[0] in (MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL)
    assert controller.finished
    assert controller.counters.words_completed == 1
    assert controller.take_completion() is True
    assert controller.take_completion() is False


def test_exercise_rotates_with_bounded_lru_and_no_fuzzy_timestamp():
    from datetime import datetime, timezone
    from practice_record import build_exercise_history_entry, build_practice_record
    import uuid

    now = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)
    # Primary path: monotonic exercise_history handles identical timestamps cleanly.
    same_ts = "2026-11-27T12:00:00+00:00"
    h_mc = build_exercise_history_entry(
        exercise_instance_id=uuid.uuid4().hex,
        session_id=uuid.uuid4().hex,
        vocab_id=FIETS,
        language_code="nl",
        actual_kind=MULTIPLE_CHOICE,
        intended_kind=MULTIPLE_CHOICE,
        review_purpose="planned",
        occurred_at=same_ts,
        history_id=1,
    )
    h_ml = build_exercise_history_entry(
        exercise_instance_id=uuid.uuid4().hex,
        session_id=uuid.uuid4().hex,
        vocab_id=FIETS,
        language_code="nl",
        actual_kind=MISSING_LETTERS,
        intended_kind=MISSING_LETTERS,
        review_purpose="planned",
        occurred_at=same_ts,
        history_id=2,
    )
    after_two = session(
        [pool()[0]],
        exercise_history=[h_mc, h_ml],
        now=now,
        rng=random.Random(1),
    )
    assert after_two.current_card().kind == INDEPENDENT_RECALL

    # Full 6-session cycle guarantees every feasible kind appears in each block of 3.
    history = []
    chosen_kinds = []
    for step in range(6):
        s = session(
            [pool()[0]],
            exercise_history=history,
            now=now,
            rng=random.Random(step + 10),
        )
        card = s.current_card()
        chosen_kinds.append(card.kind)
        if card.kind == MULTIPLE_CHOICE:
            res = s.submit(choice_index=card.correct_index)
        else:
            res = s.submit(card.reveal_word)
        assert res.history_entry is not None
        from dataclasses import replace

        history.append(replace(res.history_entry, history_id=step + 1, occurred_at=same_ts))
    assert set(chosen_kinds[:3]) == {MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL}
    assert set(chosen_kinds[3:6]) == {MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL}

    # Actual rendered kind (not intended_kind) drives rotation.
    fallback_hist = build_exercise_history_entry(
        exercise_instance_id=uuid.uuid4().hex,
        session_id=uuid.uuid4().hex,
        vocab_id=FIETS,
        language_code="nl",
        actual_kind=MISSING_LETTERS,
        intended_kind=MULTIPLE_CHOICE,
        review_purpose="planned",
        occurred_at=same_ts,
        history_id=1,
    )
    after_fallback = session(
        [pool()[0]],
        exercise_history=[fallback_hist],
        now=now,
        rng=random.Random(1),
    )
    assert after_fallback.current_card().kind != MISSING_LETTERS

    # Legacy fallback without exercise_history uses deterministic sort (no 5s fuzzy match).
    older_mc = build_practice_record(
        practice_event_id=uuid.uuid4().hex,
        exercise_instance_id=uuid.uuid4().hex,
        session_id=uuid.uuid4().hex,
        vocab_id=FIETS,
        language_code="nl",
        actual_kind=MULTIPLE_CHOICE,
        intended_kind=MULTIPLE_CHOICE,
        support_level="recognition",
        outcome="exact",
        occurred_at="2026-11-27T11:59:59+00:00",
    )
    later_ir = attempt(FIETS, correct=True, verdict="exact")
    next_legacy = session(
        [pool()[0]],
        attempts=[later_ir],
        practice_history=[older_mc],
        now=now,
        rng=random.Random(1),
    )
    # Only MISSING_LETTERS is unseen among feasible kinds -> must pick MISSING_LETTERS.
    assert next_legacy.current_card().kind == MISSING_LETTERS


def test_rotation_skips_infeasible_kinds_safely():
    # Single-word pool makes MULTIPLE_CHOICE infeasible.
    only_one = [word(FIETS, "de fiets", "bicycle")]
    history = []
    seen = []
    for step in range(4):
        s = session(only_one, pool=only_one, exercise_history=history, rng=random.Random(step))
        card = s.current_card()
        seen.append(card.kind)
        res = s.submit(card.reveal_word)
        from dataclasses import replace

        history.append(replace(res.history_entry, history_id=step + 1))
    assert MULTIPLE_CHOICE not in seen
    assert set(seen[:2]) == {MISSING_LETTERS, INDEPENDENT_RECALL}
    # Single-letter word makes MC and MISSING_LETTERS infeasible -> always IR.
    tiny = [word(FIETS, "a", "a")]
    s_tiny = session(tiny, pool=tiny, rng=random.Random(1))
    assert s_tiny.current_card().kind == INDEPENDENT_RECALL


def test_explicit_introduction_override_advances_to_multiple_choice():
    controller = session([pool()[0], pool()[1]], level_overrides={FIETS: INTRODUCTION})
    assert controller.current_card().vocab_id == FIETS
    assert controller.current_card().kind == INTRODUCTION
    controller.continue_card()
    assert controller.current_card().vocab_id == FIETS
    assert controller.current_card().kind == MULTIPLE_CHOICE
    result = controller.submit(choice_index=controller.current_card().correct_index)
    assert result.write is None
    assert result.practice is not None
    assert result.history_entry is not None
    assert result.completed_word is True
    controller.continue_card()
    assert controller.current_card().vocab_id == HUIS
    assert controller.counters.words_completed == 1


def test_five_new_words_finish_in_five_varied_exercises():
    entries = [
        word(FIETS, "beginnen", "to begin", "Ik wil beginnen."),
        word(HUIS, "werken", "to work"),
        word(BOEK, "leren", "to learn"),
        word(WATER, "schrijven", "to write"),
        word(POORT, "lezen", "to read"),
    ]
    controller = session(entries, pool=entries, rng=random.Random(1))
    assert controller.counters.planned == 5
    steps = 0
    seen_kinds = []
    ir_writes = 0
    while not controller.finished and steps < 10:
        card = controller.current_card()
        assert card is not None
        seen_kinds.append(card.kind)
        if card.kind == MULTIPLE_CHOICE:
            result = controller.submit(choice_index=card.correct_index)
            assert result.write is None
            assert result.practice is not None
        elif card.kind == MISSING_LETTERS:
            result = controller.submit(card.reveal_word)
            assert result.write is None
            assert result.practice is not None
        else:
            result = controller.submit(card.reveal_word)
            assert result.write is not None
            assert result.write.mastered is True
            ir_writes += 1
        assert result.history_entry is not None
        assert result.completed_word is True
        controller.continue_card()
        steps += 1
    assert controller.finished
    assert controller.counters.words_completed == 5
    assert controller.counters.words_deferred == 0
    assert steps == 5
    assert set(seen_kinds) == {MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL}
    assert controller.counters.independent_mastered == ir_writes
    assert ir_writes < 5


def test_mixed_new_and_review_session_finishes():
    mastered = attempt(HUIS, correct=True, verdict="exact")
    due = {"seen": 3, "streak": 2, "due_at": "2020-01-01T00:00:00+00:00"}
    controller = session(
        [pool()[0], pool()[1]],
        progress_words={HUIS: due},
        attempts=[mastered],
        pool=pool(),
    )
    steps = 0
    while not controller.finished and steps < 10:
        card = controller.current_card()
        assert card is not None
        if card.kind == MULTIPLE_CHOICE:
            controller.submit(choice_index=card.correct_index)
        else:
            controller.submit(card.reveal_word)
        controller.continue_card()
        steps += 1
    assert controller.finished
    assert controller.counters.words_completed == 2
    assert steps == 2


def test_two_failures_rotate_and_never_drop_to_introduction():
    controller = session(
        [pool()[0], pool()[1]],
        level_overrides={FIETS: MULTIPLE_CHOICE, HUIS: MULTIPLE_CHOICE},
    )
    assert controller.current_card().vocab_id == FIETS
    fail1 = controller.submit(choice_index=0 if controller.current_card().correct_index != 0 else 1)
    assert fail1.write is None
    assert fail1.practice is not None and fail1.practice.outcome == "wrong"
    controller.continue_card()
    assert controller.current_card().vocab_id == HUIS
    assert controller.level_of(FIETS) == MULTIPLE_CHOICE
    ok = controller.submit(choice_index=controller.current_card().correct_index)
    assert ok.write is None
    assert ok.practice is not None and ok.practice.outcome == "exact"
    assert ok.completed_word is True
    controller.continue_card()
    # HUIS is done; FIETS returns and stays on MULTIPLE_CHOICE (never INTRODUCTION).
    assert controller.current_card().vocab_id == FIETS
    controller.submit(choice_index=0 if controller.current_card().correct_index != 0 else 1)
    controller.continue_card()
    assert controller.level_of(FIETS) == MULTIPLE_CHOICE
    assert controller.current_card().kind == MULTIPLE_CHOICE


def test_independent_recall_two_failures_step_down_to_guided_typing():
    controller = session([pool()[0]], level_overrides={FIETS: INDEPENDENT_RECALL})
    w1 = controller.submit("nope")
    assert w1.write is not None and w1.write.mastered is False
    controller.continue_card()
    assert controller.current_card().kind == INDEPENDENT_RECALL
    w2 = controller.submit("nope")
    assert w2.write is not None and w2.write.mastered is False
    controller.continue_card()
    assert controller.current_card().kind == GUIDED_TYPING
    ok = controller.submit(controller.current_card().reveal_word)
    assert ok.write is None
    assert ok.practice is not None and ok.practice.support_level == "assisted"
    assert ok.history_entry is not None
    assert ok.completed_word is True


def test_repeated_guided_failures_reveal_more_then_step_down():
    controller = session([pool()[0]], level_overrides={FIETS: GUIDED_TYPING})
    assert controller.current_card().mask.startswith("d_")
    assert "de fiets" not in controller.current_card().mask
    controller.submit("nope")
    controller.continue_card()
    assert controller.current_card().kind == GUIDED_TYPING
    assert controller.current_card().mask.startswith("de")
    controller.submit("nope")
    controller.continue_card()
    assert controller.current_card().kind == MISSING_LETTERS


def test_mask_keeps_unicode_space_and_punctuation():
    rng = random.Random(1)
    masked = mask_target("één", rng)
    assert masked is not None
    assert len(masked) == len("één")
    assert "_" in masked
    phrase = mask_target("op de fiets", rng)
    assert " " in phrase
    assert phrase.replace("_", "") != ""
    punct = mask_target("rock-'n'-roll", rng)
    assert "-" in punct and "'" in punct
    assert mask_target("é", rng) is None
    guidance = guided_guidance("één", 1)
    assert "één" not in guidance
    assert guided_pattern("één", 1) != "één"
    assert "_" in guided_pattern("één", 1)
    assert "één" not in guided_pattern("één", 2)


def test_ambiguous_or_thin_pools_fall_back():
    twin = word(POORT, "de poort", "bicycle")
    card = build_exercise(pool()[0], [pool()[0], twin], random.Random(1), "nl", MULTIPLE_CHOICE)
    assert card.kind != MULTIPLE_CHOICE
    assert card.intended_kind == MULTIPLE_CHOICE
    thin = build_exercise(pool()[0], [pool()[0]], random.Random(1), "nl", MULTIPLE_CHOICE)
    assert thin.kind != MULTIPLE_CHOICE


def test_hint_switches_to_guided_typing_and_produces_no_authoritative_write():
    controller = session([pool()[0]], level_overrides={FIETS: INDEPENDENT_RECALL})
    result = controller.request_assistance()
    assert result.status == "help"
    assert result.write is None
    assert controller.current_card().kind == GUIDED_TYPING
    assert controller.counters.independent_answered == 0
    done = controller.submit("de fiets")
    assert done.write is None
    assert done.practice is not None
    assert done.practice.support_level == "assisted"
    assert done.history_entry is not None
    assert done.completed_word is True


def test_independent_recall_records_once_and_near_is_not_mastery():
    controller = session([pool()[0]], level_overrides={FIETS: INDEPENDENT_RECALL})
    # "fietsen" is a near miss only when distance and length qualify; use a short typo on a long form.
    result = controller.submit("de fiets")
    assert result.write is not None
    assert result.write.verdict == "exact"
    assert result.write.mastered is True
    assert result.write.hint_used is False
    again = controller.submit("de fiets")
    assert again.status == "ignored"
    assert again.write is None
    controller.continue_card()

    other = session(
        [word(BOEK, "het boek", "book")],
        level_overrides={BOEK: INDEPENDENT_RECALL},
    )
    near = other.submit("het boeek")
    assert near.write is not None
    assert near.write.verdict == "near"
    assert near.write.mastered is False
    assert "het boek" in near.feedback
    assert config.ui("chưa phải lần tự nhớ chính xác", "not an exact recall") in near.feedback
    wrong = session(
        [word(WATER, "het water", "water")],
        level_overrides={WATER: INDEPENDENT_RECALL},
    )
    missed = wrong.submit("nope")
    assert missed.write.mastered is False
    assert missed.write.verdict == "wrong"
    assert wrong.counters.words_completed == 0


def test_introduction_does_not_ask_for_a_write_and_active_exercises_do():
    controller = session([pool()[0]], level_overrides={FIETS: INTRODUCTION})
    intro_res = controller.continue_card()
    assert intro_res.write is None
    assert controller.counters.words_completed == 0
    card = controller.current_card()
    assert card.kind == MULTIPLE_CHOICE
    mc_res = controller.submit(choice_index=card.correct_index)
    assert mc_res.write is None
    assert mc_res.practice is not None
    assert mc_res.history_entry is not None
    assert mc_res.completed_word is True
    controller.continue_card()
    assert controller.counters.words_completed == 1
    assert controller.counters.independent_mastered == 0
    assert controller.finished is True


def test_apply_write_is_the_only_progress_path_and_runs_once():
    class ProgressSink:
        def __init__(self):
            self.calls = []

        def record(self, word, correct, autosave=True, reviewed_at=None, *, vocab_id=None):
            self.calls.append((word, correct, vocab_id))

    class AttemptSink:
        def __init__(self):
            self.rows = []

        def record(self, attempt):
            self.rows.append(attempt)

    controller = session([pool()[0]], level_overrides={FIETS: INDEPENDENT_RECALL})
    result = controller.submit("nope")
    progress = ProgressSink()
    attempts = AttemptSink()
    apply_independent_write(progress, attempts, result.write, timestamp="2026-11-27T12:00:00+00:00")
    assert progress.calls == [("de fiets", False, FIETS)]
    assert len(attempts.rows) == 1
    assert attempts.rows[0].hint_used is False
    intro = session([pool()[0]], level_overrides={FIETS: INTRODUCTION})
    assert intro.continue_card().write is None


def test_language_isolation_and_leave_do_not_complete_the_study_session():
    english_attempt = attempt(FIETS, correct=False, verdict="wrong", language="en")
    dutch = session([pool()[0]], attempts=[english_attempt], rng=random.Random(1))
    english = AdaptiveVocabularySession(
        [word(FIETS, "the bicycle", "fiets")],
        language_code="en",
        pool=[word(FIETS, "the bicycle", "fiets"), word(HUIS, "the house", "huis"), word(BOEK, "the book", "boek")],
        attempts=[english_attempt],
        rng=random.Random(1),
    )
    assert dutch.state_key(FIETS) != english.state_key(FIETS)

    plan = DailyStudyPlan(
        language_code="nl",
        vocab_total=1,
        due_review_count=0,
        new_word_count=1,
        future_review_count=0,
        attention_word_count=0,
        planned_vocab_count=1,
        reading_enabled=True,
        listening_enabled=True,
    )
    study = build_study_session(plan)
    bridge = AdaptiveSessionBridge(study, dutch, locked=False)
    bridge.leave()
    assert study.vocabulary_complete() is False
    assert study.status(KIND_READING) == "pending"
    assert bridge.note_finished() is False
    locked_bridge = AdaptiveSessionBridge(study, dutch, locked=True)
    assert locked_bridge.locked is True
    locked_bridge.leave()
    assert study.vocabulary_complete() is False
    assert locked_bridge.note_finished() is False
    from adaptive_vocabulary import SESSION_PURPOSE_FREE_REVIEW

    free_review = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(1),
        session_purpose=SESSION_PURPOSE_FREE_REVIEW,
    )
    with pytest.raises(ValueError):
        AdaptiveSessionBridge(study, free_review, locked=True)


def test_audio_stays_hidden_until_independent_submit():
    controller = session([pool()[0]], level_overrides={FIETS: INDEPENDENT_RECALL})
    card = controller.current_card()
    assert speech_for_card(card, "answer").allowed is False
    intro = session([pool()[0]], level_overrides={FIETS: INTRODUCTION}).current_card()
    assert speech_for_card(intro, "answer").allowed is True
    assert intro.show_example == "Ik ga met de fiets."
    bare = session([word(HUIS, "het huis", "house")], level_overrides={HUIS: INTRODUCTION}).current_card()
    assert bare.show_example == ""


def test_prolonged_failure_defers_word_without_false_completion():
    from adaptive_vocabulary import DEFER_AFTER_PRESENTATIONS

    one = session([pool()[0]], level_overrides={FIETS: INDEPENDENT_RECALL})
    one._states[FIETS].presentations = DEFER_AFTER_PRESENTATIONS
    card = one.current_card()
    assert card is not None
    one.submit("nope")
    one.continue_card()
    assert one.counters.words_completed == 0
    assert one.counters.words_deferred == 1
    assert one._states[FIETS].deferred is True
    assert one.finished is False
    assert one.incomplete_exhausted is True
    assert one.current_card() is None
    assert one.take_completion() is False

    both = session(
        [pool()[0], pool()[1]],
        level_overrides={FIETS: INDEPENDENT_RECALL, HUIS: INDEPENDENT_RECALL},
    )
    # Below the hard defer bound, failures still rotate so peers get a turn.
    both._states[FIETS].presentations = DEFER_AFTER_PRESENTATIONS - 2
    both._states[HUIS].presentations = DEFER_AFTER_PRESENTATIONS - 2
    seen = []
    for _ in range(2):
        card = both.current_card()
        assert card is not None
        seen.append(card.vocab_id)
        both.submit("nope")
        both.continue_card()
    assert seen == [FIETS, HUIS]
    assert both.finished is False
    assert both.counters.words_completed == 0
    assert set(both._order) == {FIETS, HUIS}


def test_empty_or_invalid_plan_is_not_a_completed_session():
    empty = AdaptiveVocabularySession([], language_code="nl", rng=random.Random(1))
    assert empty.current_card() is None
    assert empty.finished is False
    assert empty.take_completion() is False
    invalid = AdaptiveVocabularySession(
        [{"word": "de fiets", "meaning": "bicycle"}],
        language_code="nl",
        rng=random.Random(1),
    )
    assert invalid.current_card() is None
    assert invalid.finished is False
    plan = DailyStudyPlan(
        language_code="nl",
        vocab_total=0,
        due_review_count=0,
        new_word_count=0,
        future_review_count=0,
        attention_word_count=0,
        planned_vocab_count=1,
        reading_enabled=True,
        listening_enabled=True,
    )
    study = build_study_session(plan)
    bridge = AdaptiveSessionBridge(study, empty, locked=False)
    assert bridge.note_finished() is False
    assert study.vocabulary_complete() is False
    assert study.status(KIND_READING) == "pending"


def test_incomplete_missing_letters_do_not_fail_or_advance():
    assert missing_letters_ready("d_ fi_ts", "de fiets") is True
    assert missing_letters_ready("d_ fi_ts", "de fits") is False
    assert missing_letters_ready("d_ fi_ts", "d1 fiets") is False
    controller = session([pool()[0]], level_overrides={FIETS: MISSING_LETTERS})
    card = controller.current_card()
    fills = [card.reveal_word[index] for index, char in enumerate(card.mask) if char == "_"]
    fills[-1] = ""
    partial = reconstruct_mask(card.mask, fills)
    presentations = controller._states[FIETS].presentations
    result = controller.submit(partial)
    assert result.status == "empty"
    assert result.write is None
    assert result.success is None
    assert controller.current_card() is card
    assert controller.level_of(FIETS) == MISSING_LETTERS
    assert controller._states[FIETS].consecutive_failures == 0
    assert controller._states[FIETS].presentations == presentations
    assert controller.counters.assisted_successes == 0
    assert controller.continue_card().status == "ignored"
    assert controller.current_card() is card
    wrong = reconstruct_mask(card.mask, ["x"] * len(fills))
    assert missing_letters_ready(card.mask, wrong) is True
    graded = controller.submit(wrong)
    assert graded.status == "feedback"
    assert graded.success is False
    assert graded.write is None
    assert graded.practice is not None
    assert graded.practice.outcome == "wrong"


def test_long_masks_wrap_or_fall_back_to_another_exercise():
    wrapped = "_" * 16
    rows = split_mask_rows(wrapped, MISSING_LETTERS)
    assert len(rows) >= 2
    assert mask_usable(wrapped, MISSING_LETTERS) is True
    assert mask_usable("_" * 50, MISSING_LETTERS) is False
    phrase = " ".join(["fiets"] * 5)
    entry = word(FIETS, phrase, "bicycles")
    card = build_exercise(entry, [entry], random.Random(1), "nl", MISSING_LETTERS)
    assert card.kind == MISSING_LETTERS
    assert card.intended_kind == MISSING_LETTERS
    assert len(split_mask_rows(card.mask, MISSING_LETTERS)) >= 2
    assert mask_usable(card.mask, MISSING_LETTERS) is True
    long_text = "a" * 90
    long_entry = word(FIETS, long_text, "long")
    fallen = build_exercise(long_entry, [long_entry], random.Random(1), "nl", MISSING_LETTERS)
    assert fallen.kind == INTRODUCTION
    assert fallen.intended_kind == MISSING_LETTERS
    guided = build_exercise(long_entry, [long_entry], random.Random(1), "nl", GUIDED_TYPING)
    assert guided.kind == INTRODUCTION
    assert guided.intended_kind == GUIDED_TYPING


def test_missing_letter_fields_rebuild_the_word_and_complete():
    assert reconstruct_mask("d_ fi_ts", ["e", "e"]) == "de fiets"
    assert reconstruct_mask("w_ll-'n'-r_ll", ["e", "o"]) == "well-'n'-roll"
    assert reconstruct_mask("é_n", ["é"]) == "één"
    assert reconstruct_mask("d_", [""]) == "d"
    controller = session([pool()[0]], level_overrides={FIETS: MISSING_LETTERS})
    card = controller.current_card()
    assert card.kind == MISSING_LETTERS
    assert card.support_level == "assisted"
    fills = [card.reveal_word[index] for index, char in enumerate(card.mask) if char == "_"]
    answer = reconstruct_mask(card.mask, fills)
    result = controller.submit(answer)
    assert result.write is None
    assert result.practice is not None
    assert result.practice.support_level == "assisted"
    assert result.history_entry is not None
    assert result.completed_word is True
    assert result.success is True
    assert controller.counters.assisted_successes == 1
    assert controller.counters.independent_answered == 0
    controller.continue_card()
    assert controller.finished is True


def test_future_fallback_and_free_review_are_practice_only():
    from adaptive_vocabulary import SESSION_PURPOSE_FREE_REVIEW

    # FUTURE fallback word is practice-only even on independent recall.
    fb = session(
        [pool()[0]],
        level_overrides={FIETS: INDEPENDENT_RECALL},
        practice_only_vocab_ids={FIETS},
    )
    assert fb.is_authoritative_eligible(FIETS) is False
    res_fb = fb.submit("de fiets")
    assert res_fb.write is None
    assert res_fb.practice is None
    assert res_fb.history_entry is not None
    assert res_fb.history_entry.review_purpose == "future_fallback"
    assert res_fb.completed_word is True
    assert fb.counters.independent_answered == 0
    assert fb.counters.independent_mastered == 0
    assert fb.counters.practice_only_recall_successes == 1

    # Free review is practice-only for exact, near, and wrong, and refuses bridge.
    fr = session(
        [pool()[0]],
        level_overrides={FIETS: INDEPENDENT_RECALL},
        session_purpose=SESSION_PURPOSE_FREE_REVIEW,
    )
    res_wrong = fr.submit("nope")
    assert res_wrong.write is None
    assert res_wrong.history_entry.review_purpose == "free_review"
    fr.continue_card()
    res_exact = fr.submit("de fiets")
    assert res_exact.write is None
    assert res_exact.history_entry.review_purpose == "free_review"
    assert res_exact.completed_word is True
    assert fr.counters.independent_answered == 0
    assert fr.counters.independent_mastered == 0
    plan = DailyStudyPlan(
        language_code="nl",
        vocab_total=1,
        due_review_count=0,
        new_word_count=1,
        future_review_count=0,
        attention_word_count=0,
        planned_vocab_count=1,
        reading_enabled=False,
        listening_enabled=False,
    )
    with pytest.raises(ValueError):
        AdaptiveSessionBridge(build_study_session(plan), fr, locked=False)


def test_legacy_quiz_still_records_an_independent_answer(tmp_path):
    from attempt_history import AttemptHistory
    from progress import Progress
    from vocab_store import VocabStore

    path = tmp_path / "vocab.json"
    path.write_text("[]", encoding="utf-8")
    store = VocabStore(str(path))
    store.add("de fiets", "bicycle")
    progress = Progress(str(tmp_path / "progress.json"))
    attempts = AttemptHistory(str(tmp_path / "attempts.jsonl"), language_code="nl")
    engine = QuizEngine(store, progress, target=1, attempt_history=attempts, language_code="nl")
    engine.pick_next()
    engine.submit("de fiets")
    assert len(attempts.load_attempts()) == 1
    assert attempts.load_attempts()[0].correct is True


def test_planned_rotation_not_starved_by_interleaved_free_reviews(tmp_path):
    """Reproduces Tech Lead starvation: planned -> free_review -> free_review x6 days."""
    from dataclasses import replace
    from datetime import datetime, timedelta, timezone
    from adaptive_vocabulary import SESSION_PURPOSE_FREE_REVIEW, SESSION_PURPOSE_PLANNED
    from attempt_history import AttemptHistory
    from progress import Progress
    from practice_store import open_guest_store

    store = open_guest_store(str(tmp_path / "guest"), "nl")
    progress = Progress(str(tmp_path / "progress.json"))
    attempts = AttemptHistory(str(tmp_path / "attempts.jsonl"), language_code="nl")
    base_time = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    planned_kinds = []
    free_kinds = []
    try:
        for day in range(6):
            now = base_time + timedelta(days=day)
            # 1) One planned session per day.
            p_ctrl = session(
                [pool()[0]],
                progress_words=progress.data["words"],
                attempts=attempts.load_attempts(),
                practice_history=store.for_vocab(FIETS, "nl"),
                exercise_history=store.exercise_history_for_vocab(FIETS, "nl"),
                now=now,
                rng=random.Random(0),  # deterministic tie-break worst-case seed
                session_purpose=SESSION_PURPOSE_PLANNED,
            )
            p_card = p_ctrl.current_card()
            planned_kinds.append(p_card.kind)
            if p_card.kind == MULTIPLE_CHOICE:
                p_res = p_ctrl.submit(choice_index=p_card.correct_index)
                assert p_res.write is None
            elif p_card.kind == MISSING_LETTERS:
                p_res = p_ctrl.submit(p_card.reveal_word)
                assert p_res.write is None
            else:
                p_res = p_ctrl.submit(p_card.reveal_word)
                assert p_res.write is not None
                apply_independent_write(
                    progress, attempts, p_res.write, timestamp=now.isoformat()
                )
            if p_res.practice is not None:
                store.append(replace(p_res.practice, occurred_at=now.isoformat()))
            store.append_exercise_history(
                replace(p_res.history_entry, occurred_at=now.isoformat())
            )

            # 2) Two free-review sessions immediately after each planned session.
            for fr_idx in range(2):
                fr_now = now + timedelta(minutes=fr_idx + 1)
                fr_ctrl = session(
                    [pool()[0]],
                    progress_words=progress.data["words"],
                    attempts=attempts.load_attempts(),
                    practice_history=store.for_vocab(FIETS, "nl"),
                    exercise_history=store.exercise_history_for_vocab(FIETS, "nl"),
                    now=fr_now,
                    rng=random.Random(0),
                    session_purpose=SESSION_PURPOSE_FREE_REVIEW,
                )
                fr_card = fr_ctrl.current_card()
                free_kinds.append(fr_card.kind)
                if fr_card.kind == MULTIPLE_CHOICE:
                    fr_res = fr_ctrl.submit(choice_index=fr_card.correct_index)
                else:
                    fr_res = fr_ctrl.submit(fr_card.reveal_word)
                assert fr_res.write is None
                if fr_res.practice is not None:
                    store.append(replace(fr_res.practice, occurred_at=fr_now.isoformat()))
                store.append_exercise_history(
                    replace(fr_res.history_entry, occurred_at=fr_now.isoformat())
                )
    finally:
        store.close()

    assert set(planned_kinds[:3]) == {MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL}
    assert set(planned_kinds[3:6]) == {MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL}
    assert planned_kinds.count(INDEPENDENT_RECALL) == 2
    assert set(free_kinds) == {MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL}
    assert len(attempts.load_attempts()) == 2


def test_planned_rotation_not_starved_by_many_free_reviews_and_preserves_srs(tmp_path):
    """10 free reviews between each planned session + non-zero SRS state untouched."""
    from dataclasses import replace
    from datetime import datetime, timedelta, timezone
    from adaptive_vocabulary import SESSION_PURPOSE_FREE_REVIEW, SESSION_PURPOSE_PLANNED
    from attempt_history import AttemptHistory
    from progress import Progress
    from practice_store import open_guest_store

    store = open_guest_store(str(tmp_path / "guest"), "nl")
    progress = Progress(str(tmp_path / "progress.json"))
    attempts = AttemptHistory(str(tmp_path / "attempts.jsonl"), language_code="nl")
    # Seed non-zero mastered SRS state that is now due.
    seed_ts = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
    progress.record("de fiets", correct=True, reviewed_at=seed_ts, vocab_id=FIETS)
    progress.record("de fiets", correct=True, reviewed_at=seed_ts + timedelta(days=1), vocab_id=FIETS)
    attempts.record(
        LearningAttempt(
            timestamp=(seed_ts + timedelta(days=1)).isoformat(),
            language_code="nl",
            word="de fiets",
            user_answer="de fiets",
            expected_answer="de fiets",
            correct=True,
            verdict="exact",
            hint_used=False,
            prompt="bicycle",
            vocab_id=FIETS,
        )
    )
    baseline_stats = dict(progress.word_stats("de fiets", vocab_id=FIETS))
    assert baseline_stats["streak"] == 2
    assert baseline_stats["interval_days"] == 3

    base_time = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    planned_kinds = []
    try:
        for round_idx in range(6):
            now = base_time + timedelta(days=round_idx)
            # 10 free reviews before each planned session (including exact & wrong IR).
            for fr_idx in range(10):
                fr_now = now + timedelta(minutes=fr_idx)
                before_snapshot = dict(progress.word_stats("de fiets", vocab_id=FIETS))
                fr_ctrl = session(
                    [pool()[0]],
                    progress_words=progress.data["words"],
                    attempts=attempts.load_attempts(),
                    practice_history=store.for_vocab(FIETS, "nl"),
                    exercise_history=store.exercise_history_for_vocab(FIETS, "nl"),
                    now=fr_now,
                    rng=random.Random(fr_idx),
                    session_purpose=SESSION_PURPOSE_FREE_REVIEW,
                )
                fr_card = fr_ctrl.current_card()
                if fr_card.kind == INDEPENDENT_RECALL and fr_idx == 0:
                    w_res = fr_ctrl.submit("wrong_answer")
                    assert w_res.write is None
                    fr_ctrl.continue_card()
                fr_res = (
                    fr_ctrl.submit(choice_index=fr_card.correct_index)
                    if fr_card.kind == MULTIPLE_CHOICE
                    else fr_ctrl.submit(fr_card.reveal_word)
                )
                assert fr_res.write is None
                if fr_res.practice is not None:
                    store.append(replace(fr_res.practice, occurred_at=fr_now.isoformat()))
                store.append_exercise_history(
                    replace(fr_res.history_entry, occurred_at=fr_now.isoformat())
                )
                after_snapshot = dict(progress.word_stats("de fiets", vocab_id=FIETS))
                assert after_snapshot == before_snapshot

            p_now = now + timedelta(minutes=30)
            p_ctrl = session(
                [pool()[0]],
                progress_words=progress.data["words"],
                attempts=attempts.load_attempts(),
                practice_history=store.for_vocab(FIETS, "nl"),
                exercise_history=store.exercise_history_for_vocab(FIETS, "nl"),
                now=p_now,
                rng=random.Random(0),
                session_purpose=SESSION_PURPOSE_PLANNED,
            )
            p_card = p_ctrl.current_card()
            planned_kinds.append(p_card.kind)
            p_res = (
                p_ctrl.submit(choice_index=p_card.correct_index)
                if p_card.kind == MULTIPLE_CHOICE
                else p_ctrl.submit(p_card.reveal_word)
            )
            if p_res.write is not None:
                apply_independent_write(progress, attempts, p_res.write, timestamp=p_now.isoformat())
            if p_res.practice is not None:
                store.append(replace(p_res.practice, occurred_at=p_now.isoformat()))
            store.append_exercise_history(
                replace(p_res.history_entry, occurred_at=p_now.isoformat())
            )
    finally:
        store.close()

    assert set(planned_kinds[:3]) == {MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL}
    assert set(planned_kinds[3:6]) == {MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL}
    assert planned_kinds.count(INDEPENDENT_RECALL) == 2


def test_future_fallback_history_does_not_starve_planned_when_due(tmp_path):
    """Multiple future_fallback rounds before becoming DUE must not starve planned IR."""
    from dataclasses import replace
    from datetime import datetime, timedelta, timezone
    from attempt_history import AttemptHistory
    from progress import Progress
    from practice_store import open_guest_store

    store = open_guest_store(str(tmp_path / "guest"), "nl")
    progress = Progress(str(tmp_path / "progress.json"))
    attempts = AttemptHistory(str(tmp_path / "attempts.jsonl"), language_code="nl")
    now = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    # Seed a FUTURE word.
    progress.record("de fiets", correct=True, reviewed_at=now - timedelta(days=1), vocab_id=FIETS)
    before_stats = dict(progress.word_stats("de fiets", vocab_id=FIETS))
    try:
        # Three future_fallback rounds across all 3 kinds — zero SRS writes.
        for idx, kind in enumerate((MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL)):
            fb_ts = now + timedelta(minutes=idx + 1)
            fb_ctrl = session(
                [pool()[0]],
                progress_words=progress.data["words"],
                attempts=attempts.load_attempts(),
                practice_history=store.for_vocab(FIETS, "nl"),
                exercise_history=store.exercise_history_for_vocab(FIETS, "nl"),
                now=fb_ts,
                level_overrides={FIETS: kind},
                practice_only_vocab_ids={FIETS},
            )
            card = fb_ctrl.current_card()
            res = (
                fb_ctrl.submit(choice_index=card.correct_index)
                if card.kind == MULTIPLE_CHOICE
                else fb_ctrl.submit(card.reveal_word)
            )
            assert res.write is None
            if res.practice is not None:
                store.append(replace(res.practice, occurred_at=fb_ts.isoformat()))
            store.append_exercise_history(
                replace(res.history_entry, occurred_at=fb_ts.isoformat())
            )
        assert dict(progress.word_stats("de fiets", vocab_id=FIETS)) == before_stats
        assert attempts.load_attempts() == []

        # Now the word becomes DUE: planned rotation must NOT leak future_fallback rows
        # (and must NOT leak legacy practice_records written by those future_fallback rounds).
        planned_kinds = []
        for idx in range(3):
            p_ts = now + timedelta(days=idx + 2)
            p_ctrl = session(
                [pool()[0]],
                progress_words=progress.data["words"],
                attempts=attempts.load_attempts(),
                practice_history=store.for_vocab(FIETS, "nl"),
                exercise_history=store.exercise_history_for_vocab(FIETS, "nl"),
                now=p_ts,
                rng=random.Random(0),
            )
            p_card = p_ctrl.current_card()
            planned_kinds.append(p_card.kind)
            p_res = (
                p_ctrl.submit(choice_index=p_card.correct_index)
                if p_card.kind == MULTIPLE_CHOICE
                else p_ctrl.submit(p_card.reveal_word)
            )
            if p_res.write is not None:
                apply_independent_write(progress, attempts, p_res.write, timestamp=p_ts.isoformat())
            if p_res.practice is not None:
                store.append(replace(p_res.practice, occurred_at=p_ts.isoformat()))
            store.append_exercise_history(
                replace(p_res.history_entry, occurred_at=p_ts.isoformat())
            )
    finally:
        store.close()

    assert set(planned_kinds) == {MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL}
    assert len(attempts.load_attempts()) == 1


def test_planned_does_not_leak_free_review_practice_records_when_history_present():
    """Even if planned-filtered exercise_history is empty, free_review PracticeRecords must not leak."""
    from datetime import datetime, timezone
    from practice_record import build_exercise_history_entry, build_practice_record
    import uuid

    now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    ts = "2026-12-01T12:00:00+00:00"
    fr_practice = build_practice_record(
        practice_event_id=uuid.uuid4().hex,
        exercise_instance_id=uuid.uuid4().hex,
        session_id=uuid.uuid4().hex,
        vocab_id=FIETS,
        language_code="nl",
        actual_kind=MULTIPLE_CHOICE,
        intended_kind=MULTIPLE_CHOICE,
        support_level="recognition",
        outcome="exact",
        occurred_at=ts,
    )
    fr_history = build_exercise_history_entry(
        exercise_instance_id=fr_practice.exercise_instance_id,
        session_id=fr_practice.session_id,
        vocab_id=FIETS,
        language_code="nl",
        actual_kind=MULTIPLE_CHOICE,
        intended_kind=MULTIPLE_CHOICE,
        review_purpose="free_review",
        occurred_at=ts,
        history_id=1,
    )
    # With rng choosing index 0 among all 3 unseen kinds, planned MUST still see all 3 as unseen
    # (not exclude MULTIPLE_CHOICE due to the free_review PracticeRecord).
    seen_initial = set()
    for seed in range(20):
        s = session(
            [pool()[0]],
            practice_history=[fr_practice],
            exercise_history=[fr_history],
            now=now,
            rng=random.Random(seed),
        )
        seen_initial.add(s.current_card().kind)
    assert seen_initial == {MULTIPLE_CHOICE, MISSING_LETTERS, INDEPENDENT_RECALL}
