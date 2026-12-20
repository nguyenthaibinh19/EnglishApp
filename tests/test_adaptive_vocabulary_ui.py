"""Adaptive preview window. This file exercises the real CustomTkinter card."""

from __future__ import annotations

import random
import threading
import tkinter as tk

import config
import pytest
import ui_foundation
import voice_prefs
from adaptive_vocabulary import (
    INDEPENDENT_RECALL,
    INTRODUCTION,
    MISSING_LETTERS,
    MULTIPLE_CHOICE,
    AdaptiveSessionBridge,
    AdaptiveVocabularySession,
)
from adaptive_vocabulary_app import AdaptiveVocabularyApp, _voice_problem
from attempt_history import AttemptHistory
from daily_study import DailyStudyPlan
from progress import Progress
from listening import ListeningAudioError
from speech_player import reset_playback_state
from study_session import KIND_LISTENING, KIND_READING, build_study_session

FIETS = "11111111-1111-4111-8111-111111111111"
HUIS = "22222222-2222-4222-8222-222222222222"
BOEK = "33333333-3333-4333-8333-333333333333"
WATER = "44444444-4444-4444-8444-444444444444"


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

class _SilentVoice:
    def __init__(self):
        self.calls = []

    def play(self, text, language_code, rate=0, voice_name=None):
        self.calls.append((text, language_code, rate, voice_name))
        raise ListeningAudioError("No voice for this language on this PC. You can continue.")


def _during_mainloop(window, action, predicate, steps=40):
    """Run action while Tk is in mainloop so worker audio callbacks can land."""
    state = {"started": False, "ok": False}

    def tick(left):
        if not state["started"]:
            state["started"] = True
            action()
        try:
            state["ok"] = bool(predicate())
        except tk.TclError:
            state["ok"] = False
        if state["ok"] or left <= 0:
            window.quit()
            return
        window.after(30, lambda: tick(left - 1))

    window.after(0, lambda: tick(steps))
    window.mainloop()
    return state["ok"]


@pytest.fixture(scope="module")
def tk_root():
    root = tk.Tk()
    root.withdraw()
    yield root
    try:
        root.destroy()
    except tk.TclError:
        pass


def _close_window(window):
    try:
        if window.winfo_exists():
            window.destroy()
    except tk.TclError:
        pass


def _plan():
    return DailyStudyPlan(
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


def test_preview_leave_and_missing_voice_do_not_record(tmp_path, monkeypatch, tk_root):
    reset_playback_state()
    controller = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: INTRODUCTION},
    )
    study = build_study_session(_plan())
    bridge = AdaptiveSessionBridge(study, controller, locked=False)
    progress = Progress(str(tmp_path / "progress.json"))
    attempts = AttemptHistory(str(tmp_path / "attempts.jsonl"), language_code="nl")
    left = []
    voice = _SilentVoice()
    monkeypatch.setattr(voice_prefs, "selected_voice_name", lambda code: "Microsoft Frank" if code == "nl" else "")
    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            controller,
            bridge=bridge,
            progress=progress,
            attempts=attempts,
            on_completed=lambda: left.append("done"),
            on_leave=lambda: left.append("leave"),
            provider=voice,
            locked=False,
        )
        window.update()
        assert "de fiets" in app.shell.exercise.frame.winfo_children()[1].cget("text")
        assert _during_mainloop(
            window,
            lambda: app.shell.exercise.normal_button.invoke(),
            lambda: config.ui("Chưa có giọng", "No voice")
            in app.shell.exercise.voice_note.cget("text"),
        )
        assert app.shell.check_button.cget("state") == "normal"
        assert voice.calls[0][2] == 0
        assert voice.calls[0][3] == "Microsoft Frank"
        assert _during_mainloop(
            window,
            lambda: app.shell.exercise.slow_button.invoke(),
            lambda: len(voice.calls) >= 2
            and config.ui("Chưa có giọng", "No voice")
            in app.shell.exercise.voice_note.cget("text"),
        )
        assert voice.calls[1][2] == -4
        app._leave()
        tk_root.update()
    finally:
        _close_window(window)
        reset_playback_state()
    assert left == ["leave"]
    assert study.vocabulary_complete() is False
    assert study.status(KIND_READING) == "pending"
    assert study.status(KIND_LISTENING) == "pending"
    assert attempts.load_attempts() == []
    assert progress.data["words"] == {}


def test_wrong_independent_answer_records_once_on_the_card(tmp_path, tk_root):
    controller = AdaptiveVocabularySession(
        [word(FIETS, "de fiets", "bicycle")],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: INDEPENDENT_RECALL},
    )
    progress = Progress(str(tmp_path / "progress.json"))
    attempts = AttemptHistory(str(tmp_path / "attempts.jsonl"), language_code="nl")
    finished = []
    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            controller,
            progress=progress,
            attempts=attempts,
            on_completed=lambda: finished.append("done"),
            provider=_SilentVoice(),
        )
        window.update()
        assert config.ui("Gõ từ", "Type the word") in app.shell.exercise.kicker.cget("text")
        app.shell.exercise.entry.insert(0, "nope")
        app._check()
        window.update()
        assert "de fiets" in app.shell.feedback.cget("text")
        app._check()
        assert len(attempts.load_attempts()) == 1
        assert attempts.load_attempts()[0].correct is False
        assert app._applied_writes == 1
        app._continue()
        assert finished == []
    finally:
        _close_window(window)


class _Key:
    def __init__(self, keysym, char="", state=0):
        self.keysym = keysym
        self.char = char
        self.state = state


def _inner(entry):
    return getattr(entry, "_entry", entry)


def _answer_whole_word(app, window) -> None:
    card = app.session.current_card()
    exercise = app.shell.exercise
    inputs = getattr(exercise, "inputs", None)
    if inputs:
        fills = [card.reveal_word[index] for index, char in enumerate(card.mask) if char == "_"]
        exercise._on_key(_Key(fills[0], fills[0]), 0)
        exercise._on_key(_Key("BackSpace"), 0 if exercise.inputs[0].get() else 1)
        for entry, char in zip(exercise.inputs, fills):
            entry.delete(0, "end")
            entry.insert(0, char)
        inner = getattr(exercise.inputs[-1], "_entry", exercise.inputs[-1])
        inner.focus_set()
        inner.event_generate("<Return>")
    else:
        exercise.entry.insert(0, card.reveal_word)
        inner = getattr(exercise.entry, "_entry", exercise.entry)
        inner.focus_set()
        inner.event_generate("<Return>")
    window.update()


def test_empty_plan_does_not_show_successful_completion(tmp_path, tk_root):
    controller = AdaptiveVocabularySession([], language_code="nl", rng=random.Random(1))
    study = build_study_session(_plan())
    bridge = AdaptiveSessionBridge(study, controller, locked=False)
    finished = []
    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            controller,
            bridge=bridge,
            on_completed=lambda: finished.append("done"),
            on_leave=lambda: finished.append("leave"),
            provider=_SilentVoice(),
            locked=False,
        )
        window.update()
        assert app._phase == "empty"
        assert config.ui("Chưa có từ", "no planned words") in app.shell.feedback.cget("text")
        app.shell.continue_button.invoke()
        tk_root.update()
    finally:
        _close_window(window)
    assert finished == ["leave"]
    assert study.vocabulary_complete() is False


def test_keyboard_walk_completes_once_with_authoritative_write(tmp_path, tk_root):
    controller = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: MULTIPLE_CHOICE},
    )
    study = build_study_session(_plan())
    bridge = AdaptiveSessionBridge(study, controller, locked=False)
    progress = Progress(str(tmp_path / "progress.json"))
    attempts = AttemptHistory(str(tmp_path / "attempts.jsonl"), language_code="nl")
    voice = _SilentVoice()
    finished = []
    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            controller,
            bridge=bridge,
            progress=progress,
            attempts=attempts,
            on_completed=lambda: finished.append("done"),
            provider=voice,
            locked=False,
        )
        window.update()
        card = app.session.current_card()
        assert card.kind == "multiple_choice"
        window.focus_force()
        window.event_generate(str(card.correct_index + 1))
        window.update()
        assert app.shell.exercise.choice_index() == card.correct_index
        original = app.session.submit

        def submit_once(*args, **kwargs):
            app._check()
            return original(*args, **kwargs)

        app.session.submit = submit_once
        before = app.session.counters.recognition_successes
        app.shell.check_button.invoke()
        window.update()
        app.session.submit = original
        assert app.session.counters.recognition_successes == before + 1
        chosen = app.shell.exercise.buttons[card.correct_index]
        assert chosen.cget("fg_color") == ui_foundation.COLOR_SOFT_GREEN
        # Multiple choice completes the word without writing LearningAttempt or Progress.
        assert attempts.load_attempts() == []
        assert progress.data["words"] == {}
        assert app._applied_writes == 0
        assert config.ui("Từ vựng 1/1", "Vocabulary 1/1") in app.shell.counter.cget("text")
        app._check()
        assert app._applied_writes == 0
        app.shell.continue_button.invoke()
        window.update()
        assert app._phase == "complete"
        assert config.ui("Từ vựng 1/1", "Vocabulary 1/1") in app.shell.counter.cget("text")
        assert app.shell.progress.get() == 1
        assert config.ui("Xong phần từ vựng", "vocabulary round is done") in app.shell.feedback.cget("text")
        assert config.ui("vẫn còn", "still waiting") in app.shell.feedback.cget("text")
        app.shell.continue_button.invoke()
        app._close_complete()
    finally:
        _close_window(window)
    assert finished == ["done"]
    assert bridge.completion_calls == 1
    assert study.vocabulary_complete() is True
    assert study.status(KIND_READING) == "pending"
    assert study.status(KIND_LISTENING) == "pending"


def test_five_new_words_gui_callbacks_reach_five_of_five(tmp_path, tk_root):
    """Five new words finish in five varied exercises (1 per word)."""
    poort = "55555555-5555-4555-8555-555555555555"
    entries = [
        word(FIETS, "beginnen", "to begin", "Ik wil beginnen."),
        word(HUIS, "werken", "to work"),
        word(BOEK, "leren", "to learn"),
        word(WATER, "schrijven", "to write"),
        word(poort, "lezen", "to read"),
    ]
    controller = AdaptiveVocabularySession(
        entries,
        language_code="nl",
        pool=entries,
        rng=random.Random(1),
    )
    plan = DailyStudyPlan(
        language_code="nl",
        vocab_total=5,
        due_review_count=0,
        new_word_count=5,
        future_review_count=0,
        attention_word_count=0,
        planned_vocab_count=5,
        reading_enabled=False,
        listening_enabled=False,
    )
    study = build_study_session(plan)
    bridge = AdaptiveSessionBridge(study, controller, locked=False)
    progress = Progress(str(tmp_path / "progress5.json"))
    attempts = AttemptHistory(str(tmp_path / "attempts5.jsonl"), language_code="nl")
    finished = []
    seen_kinds = []
    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            controller,
            bridge=bridge,
            progress=progress,
            attempts=attempts,
            on_completed=lambda: finished.append("done"),
            provider=_SilentVoice(),
            locked=False,
        )
        window.update()
        assert config.ui("Từ vựng 0/5", "Vocabulary 0/5") in app.shell.counter.cget("text")
        assert config.ui("luyện có hỗ trợ", "assisted practice") not in app.shell.stage.cget("text")

        for _ in range(10):
            if app.session.finished or app._phase == "complete":
                break
            card = app.session.current_card()
            assert card is not None
            seen_kinds.append(card.kind)
            before_writes = app._applied_writes
            expected_delta = 1 if card.kind == "independent_recall" else 0
            if card.kind == "multiple_choice":
                app.shell.exercise._select(card.correct_index)
                window.update()
                app.shell.check_button.invoke()
                window.update()
                assert app._phase == "feedback"
                assert app._applied_writes == before_writes
                app.shell.continue_button.invoke()
                window.update()
                continue
            exercise = app.shell.exercise
            inputs = getattr(exercise, "inputs", None)
            if inputs:
                fills = [
                    card.reveal_word[index]
                    for index, char in enumerate(card.mask)
                    if char == "_"
                ]
                assert len(fills) == len(inputs)
                for entry, char in zip(inputs, fills):
                    entry.delete(0, "end")
                    entry.insert(0, char)
            else:
                exercise.entry.delete(0, "end")
                exercise.entry.insert(0, card.reveal_word)
            window.update()
            app.shell.check_button.invoke()
            window.update()
            assert app._phase == "feedback", (
                card.kind,
                app.shell.feedback.cget("text"),
                exercise.answer_text(),
            )
            assert app._applied_writes == before_writes + expected_delta
            app.shell.continue_button.invoke()
            window.update()

        ir_count = sum(1 for k in seen_kinds if k == "independent_recall")
        assert len(seen_kinds) == 5
        assert set(seen_kinds) == {"multiple_choice", "missing_letters", "independent_recall"}
        assert app._phase == "complete"
        assert app.session.counters.words_completed == 5
        assert config.ui("Từ vựng 5/5", "Vocabulary 5/5") in app.shell.counter.cget("text")
        assert len(attempts.load_attempts()) == ir_count
        assert app._applied_writes == ir_count
        assert ir_count < 5
        app.shell.continue_button.invoke()
        app._close_complete()
    finally:
        _close_window(window)
    assert finished == ["done"]
    assert bridge.completion_calls == 1
    assert study.vocabulary_complete() is True


def test_stale_and_busy_voice_stay_on_the_current_card(tk_root):
    reset_playback_state()
    controller = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: INTRODUCTION},
    )
    gate = threading.Event()

    class _Hold:
        def __init__(self):
            self.calls = 0
            self.finished = threading.Event()

        def play(self, *_args, **_kwargs):
            try:
                self.calls += 1
                if self.calls == 1:
                    gate.wait(3)
                    raise ListeningAudioError("old card voice")
                raise ListeningAudioError("current card voice")
            finally:
                self.finished.set()

    voice = _Hold()
    window = tk.Toplevel(tk_root)
    seen = {}
    try:
        app = AdaptiveVocabularyApp(
            window,
            controller,
            provider=voice,
            locked=False,
        )
        window.update()

        def tick(phase, left):
            if phase == 0:
                app.shell.exercise.normal_button.invoke()
                app.shell.exercise.slow_button.invoke()
                seen["busy"] = app.shell.exercise.voice_note.cget("text")
                app.shell.check_button.invoke()
                gate.set()
                window.after(40, lambda: tick(1, left - 1))
                return
            if voice.finished.is_set() and phase == 1:
                window.after(40, lambda: tick(2, left - 1))
                return
            if phase == 2:
                seen["note"] = app.shell.exercise.voice_note.cget("text")
                seen["kind"] = app.session.current_card().kind
                window.quit()
                return
            if left <= 0:
                window.quit()
                return
            window.after(40, lambda: tick(phase, left - 1))

        window.after(0, lambda: tick(0, 40))
        window.mainloop()
    finally:
        gate.set()
        _close_window(window)
        reset_playback_state()
    assert config.ui("Đang phát một đoạn khác", "Another clip is still playing") in seen["busy"]
    assert seen["kind"] == "multiple_choice"
    assert "old card voice" not in seen["note"]


def test_playback_failure_is_not_a_missing_voice(tk_root):
    reset_playback_state()
    missing = _voice_problem(ListeningAudioError("No voice for nl."))
    installed = _voice_problem(
        ListeningAudioError("No Windows text-to-speech voice is installed for Dutch.")
    )
    failed = _voice_problem(ListeningAudioError("Speech playback failed."))
    assert config.ui("Chưa có giọng", "No voice") in missing
    assert config.ui("Chưa có giọng", "No voice") in installed
    assert config.ui("Không phát được", "Playback did not finish") in failed
    assert config.ui("Chưa có giọng", "No voice") not in failed

    class _Broken:
        def play(self, *_args, **_kwargs):
            raise ListeningAudioError("Speech playback failed.")

    controller = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: INTRODUCTION},
    )
    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(window, controller, provider=_Broken(), locked=False)
        window.update()
        assert _during_mainloop(
            window,
            lambda: app.shell.exercise.normal_button.invoke(),
            lambda: config.ui("Không phát được", "Playback did not finish")
            in app.shell.exercise.voice_note.cget("text")
            and config.ui("Chưa có giọng", "No voice")
            not in app.shell.exercise.voice_note.cget("text"),
        )
    finally:
        _close_window(window)
        reset_playback_state()


def test_tab_leaves_the_final_missing_letter_field(tk_root):
    controller = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: MISSING_LETTERS},
    )
    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(window, controller, provider=_SilentVoice(), locked=False)
        window.deiconify()
        window.focus_force()
        window.update()
        exercise = app.shell.exercise
        inners = [_inner(item) for item in exercise.inputs]
        assert len(inners) >= 2
        inners[0].focus_set()
        window.update()
        assert exercise._on_key(_Key("Tab"), 0) == "break"
        window.update()
        assert window.focus_get() == inners[1]
        assert exercise._on_key(_Key("Tab", state=1), 1) == "break"
        window.update()
        assert window.focus_get() == inners[0]
        assert exercise._on_key(_Key("ISO_Left_Tab"), 0) is None
        last = len(inners) - 1
        inners[last].focus_set()
        window.update()
        assert exercise._on_key(_Key("Tab"), last) is None
        inners[last].event_generate("<Tab>")
        window.update()
        assert window.focus_get() not in inners
        inners[0].focus_set()
        window.update()
        inners[0].event_generate("<Shift-Tab>")
        window.update()
        assert window.focus_get() not in inners
    finally:
        _close_window(window)


def test_incomplete_missing_letters_stay_on_the_card(tmp_path, tk_root):
    controller = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: MISSING_LETTERS},
    )
    attempts = AttemptHistory(str(tmp_path / "attempts.jsonl"), language_code="nl")
    progress = Progress(str(tmp_path / "progress.json"))
    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            controller,
            progress=progress,
            attempts=attempts,
            provider=_SilentVoice(),
            locked=False,
        )
        window.update()
        exercise = app.shell.exercise
        assert exercise.kind == "missing_letters"
        for entry in exercise.inputs[:-1]:
            entry.insert(0, "e")
        assert exercise.answer_text() == ""
        app.shell.check_button.invoke()
        window.update()
        assert app._phase == "answer"
        assert config.ui("Hãy điền hết", "Fill every missing") in app.shell.feedback.cget("text")
        assert controller.level_of(FIETS) == MISSING_LETTERS
        assert controller.counters.assisted_successes == 0
        assert attempts.load_attempts() == []
        assert progress.data["words"] == {}
    finally:
        _close_window(window)


def test_long_missing_letter_mask_wraps_inside_the_card(tk_root):
    from study_presentation import MissingLettersExercise

    window = tk.Toplevel(tk_root)
    window.geometry("480x560")
    card = type("Card", (), {})()
    card.mask = "_" * 16
    card.kicker = "k"
    card.prompt = "a long meaning that stays on the card"
    card.guidance = ""
    try:
        exercise = MissingLettersExercise(window, card)
        exercise.frame.pack()
        window.update()
        parents = {item.master for item in exercise.inputs}
        assert len(exercise.inputs) == 16
        assert len(parents) >= 2
        assert exercise.frame.winfo_reqwidth() <= 480
    finally:
        _close_window(window)


def test_preview_persists_practice_and_rotates_next_session(tmp_path, tk_root):
    from practice_store import PracticeStoreError, open_guest_store

    store = open_guest_store(str(tmp_path / "guest"), "nl")
    controller = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: INTRODUCTION},
    )
    study = build_study_session(_plan())
    bridge = AdaptiveSessionBridge(study, controller, locked=False)
    progress = Progress(str(tmp_path / "progress.json"))
    attempts = AttemptHistory(str(tmp_path / "attempts.jsonl"), language_code="nl")
    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            controller,
            bridge=bridge,
            progress=progress,
            attempts=attempts,
            practice_store=store,
            provider=_SilentVoice(),
            locked=False,
        )
        window.update()
        app.shell.check_button.invoke()
        window.update()
        card = app.session.current_card()
        app.shell.exercise._select(card.correct_index)
        app.shell.check_button.invoke()
        window.update()
        assert app.practice_saved == 2
        app._check()
        assert app.practice_saved == 2
        assert store.count() == 2
        rows = store.for_vocab(FIETS, "nl")
        assert [row.outcome for row in rows] == ["acknowledged", "exact"]
        assert rows[0].actual_kind == "introduction"
        assert rows[1].actual_kind == "multiple_choice"
        assert "user_answer" not in rows[0].__dict__
        app._leave()
        tk_root.update()
    finally:
        store.close()
        _close_window(window)
    assert study.vocabulary_complete() is False
    assert attempts.load_attempts() == []
    assert progress.data["words"] == {}
    reopened = open_guest_store(str(tmp_path / "guest"), "nl")
    try:
        again = AdaptiveVocabularySession(
            [pool()[0]],
            language_code="nl",
            pool=pool(),
            rng=random.Random(4),
            attempts=attempts.load_attempts(),
            practice_history=reopened.for_vocab(FIETS, "nl"),
            exercise_history=reopened.exercise_history_for_vocab(FIETS, "nl"),
        )
        assert again.current_card().kind != "multiple_choice"
        assert again.current_card().kind in ("missing_letters", "independent_recall")
    finally:
        reopened.close()

    missed = open_guest_store(str(tmp_path / "miss"), "nl")
    missing = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: MISSING_LETTERS},
    )
    hinted = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: INDEPENDENT_RECALL},
    )
    other = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            other,
            missing,
            practice_store=missed,
            provider=_SilentVoice(),
            locked=False,
        )
        other.update()
        app.shell.check_button.invoke()
        other.update()
        assert missed.count() == 0
        assert app._phase == "answer"
    finally:
        missed.close()
        _close_window(other)
    hint_store = open_guest_store(str(tmp_path / "hint"), "nl")
    hint_window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            hint_window,
            hinted,
            progress=Progress(str(tmp_path / "hint-progress.json")),
            attempts=AttemptHistory(str(tmp_path / "hint-attempts.jsonl"), language_code="nl"),
            practice_store=hint_store,
            provider=_SilentVoice(),
            locked=False,
        )
        hint_window.update()
        app._hear(0)
        app.shell.hint_button.invoke()
        hint_window.update()
        assert hint_store.count() == 0
        assert app.session.current_card().kind == "guided_typing"
    finally:
        hint_store.close()
        _close_window(hint_window)

    class _Broken:
        def append(self, _record):
            raise PracticeStoreError("disk full")

    broken_window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            broken_window,
            AdaptiveVocabularySession(
                [pool()[0]],
                language_code="nl",
                pool=pool(),
                rng=random.Random(4),
                level_overrides={FIETS: INTRODUCTION},
            ),
            practice_store=_Broken(),
            provider=_SilentVoice(),
            locked=False,
        )
        broken_window.update()
        app.shell.check_button.invoke()
        broken_window.update()
        assert app.practice_unsaved == 1
        assert app.practice_saved == 0
        assert config.ui("chưa được lưu", "was not saved") in app.shell.exercise.voice_note.cget("text")
    finally:
        _close_window(broken_window)


def test_free_review_window_refuses_bridge_and_writes_zero_srs(tmp_path, tk_root):
    from adaptive_vocabulary import SESSION_PURPOSE_FREE_REVIEW

    controller = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: INDEPENDENT_RECALL},
        session_purpose=SESSION_PURPOSE_FREE_REVIEW,
    )
    progress = Progress(str(tmp_path / "fr-progress.json"))
    attempts = AttemptHistory(str(tmp_path / "fr-attempts.jsonl"), language_code="nl")
    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            controller,
            bridge=None,
            progress=progress,
            attempts=attempts,
            provider=_SilentVoice(),
            locked=False,
        )
        window.update()
        app.shell.exercise.entry.insert(0, "de fiets")
        app._check()
        window.update()
        assert app._applied_writes == 0
        assert attempts.load_attempts() == []
        assert progress.data["words"] == {}
        app._continue()
        window.update()
        assert app._phase == "complete"
        assert config.ui("không thay đổi lịch ôn SRS", "SRS schedule unchanged") in app.shell.feedback.cget("text")
    finally:
        _close_window(window)


def test_locked_adaptive_enforces_screenguard_and_emergency_exit(monkeypatch, tmp_path, tk_root):
    import ui_common
    from adaptive_vocabulary import AdaptiveSessionBridge
    from daily_study import DailyStudyPlan
    from study_session import build_study_session

    info_calls = []
    confirm_answers = [False, True]

    class _FakeLockingGuard:
        def __init__(self, window, enabled=False, on_close_attempt=None, on_unlocked_close=None):
            self.window = window
            self.enabled = bool(enabled)
            self.on_close_attempt = on_close_attempt
            self.on_unlocked_close = on_unlocked_close

        def locks_the_user(self):
            return self.enabled

        def allows_unlocked_leave(self):
            return not self.enabled

        def show_info(self, title, body):
            info_calls.append((title, body))

        def confirm_emergency_exit(self):
            return confirm_answers.pop(0) if confirm_answers else True

    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(ui_common, "ScreenGuard", _FakeLockingGuard)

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

    # 1. Incomplete locked session refuses close and requires emergency confirmation.
    study1 = build_study_session(plan)
    ctrl1 = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: MULTIPLE_CHOICE},
    )
    bridge1 = AdaptiveSessionBridge(study1, ctrl1, locked=True)
    emergencies = []
    completions1 = []
    w1 = tk.Toplevel(tk_root)
    try:
        app1 = AdaptiveVocabularyApp(
            w1,
            ctrl1,
            bridge=bridge1,
            on_completed=lambda: completions1.append("done"),
            on_emergency=lambda: emergencies.append("exit"),
            on_sentence_practice=lambda: None,
            provider=_SilentVoice(),
            locked=True,
            required=True,
        )
        w1.update()
        assert app1.guard.locks_the_user() is True
        assert app1.shell.emergency_button.winfo_manager() == "pack"
        assert app1.shell.leave_button.winfo_manager() == ""

        # Premature close is refused while required & incomplete.
        app1._on_close_attempt()
        assert w1.winfo_exists()
        assert len(info_calls) == 1
        assert study1.vocabulary_complete() is False
        assert completions1 == []

        # Emergency exit declined -> stays open.
        app1._emergency_exit()
        assert w1.winfo_exists()
        assert emergencies == []

        # Emergency exit confirmed -> calls on_emergency, never marks complete.
        app1._emergency_exit()
        assert emergencies == ["exit"]
        assert study1.vocabulary_complete() is False
        assert completions1 == []
    finally:
        _close_window(w1)

    # 2. Completing all planned words unlocks cleanly and suppresses optional sentence CTA.
    study2 = build_study_session(plan)
    ctrl2 = AdaptiveVocabularySession(
        [pool()[0]],
        language_code="nl",
        pool=pool(),
        rng=random.Random(4),
        level_overrides={FIETS: MULTIPLE_CHOICE},
    )
    bridge2 = AdaptiveSessionBridge(study2, ctrl2, locked=True)
    completions2 = []
    w2 = tk.Toplevel(tk_root)
    try:
        app2 = AdaptiveVocabularyApp(
            w2,
            ctrl2,
            bridge=bridge2,
            on_completed=lambda: completions2.append("done"),
            on_emergency=lambda: emergencies.append("unexpected"),
            on_sentence_practice=lambda: None,
            provider=_SilentVoice(),
            locked=True,
            required=True,
        )
        w2.update()
        card = ctrl2.current_card()
        app2.shell.exercise._select(card.correct_index)
        app2._check()
        app2._continue()
        w2.update()
        assert app2._phase == "complete"
        assert app2._sentence_cta is None
        app2._on_close_attempt()
        assert completions2 == ["done"]
        assert study2.vocabulary_complete() is True
        assert not w2.winfo_exists()
    finally:
        _close_window(w2)


def test_quiz_app_practice_and_manager_views_use_ctk(monkeypatch, tmp_path, tk_root):
    import ai_teacher
    import customtkinter as ctk
    import ui_common
    from progress import Progress
    from quiz_app import VocabQuizApp
    from vocab_store import VocabStore

    vocab_path = tmp_path / "vocab.json"
    store = VocabStore(str(vocab_path))
    store.add("de fiets", "xe đạp")
    store.add("het huis", "ngôi nhà")
    progress = Progress(str(tmp_path / "progress.json"))

    # Run async grading synchronously in test so _grade_sentence callback chain executes end-to-end.
    monkeypatch.setattr(
        ui_common,
        "run_async",
        lambda _w, work, on_ok, on_err: on_ok(work()),
    )
    graded_calls = []

    def _fake_check_sentence(word, sentence, meaning):
        graded_calls.append((word, sentence, meaning))
        return {
            "is_correct_usage": True,
            "score": 0.95,
            "feedback_vi": "Câu rất tự nhiên.",
            "corrected_sentence": "",
            "suggested_sentence": "Ik fiets elke dag.",
        }

    monkeypatch.setattr(ai_teacher, "check_sentence", _fake_check_sentence)

    window = tk.Toplevel(tk_root)
    try:
        app = VocabQuizApp(
            window,
            store=store,
            progress=progress,
            locked=False,
            allow_manage=True,
            target=2,
            language_code="nl",
        )
        window.update()

        # Practice (sentence writing) view: empty validation + mocked AI grading + error path.
        app._open_practice("free")
        window.update()
        assert isinstance(app.practice_view, ctk.CTkFrame)
        assert isinstance(app.practice_input, ctk.CTkTextbox)
        assert isinstance(app.practice_result, ctk.CTkTextbox)
        assert isinstance(app.grade_button, ctk.CTkButton)

        # Empty input shows warning and does not invoke AI.
        app._grade_sentence()
        assert graded_calls == []
        assert app.practice_status.cget("text")

        # Valid sentence runs mocked check_sentence and writes result into CTkTextbox.
        app.practice_input.insert("1.0", "Ik ga met de fiets naar school.")
        app._grade_sentence()
        assert len(graded_calls) == 1
        assert "Câu rất tự nhiên." in app.practice_result.get("1.0", "end")
        assert str(app.grade_button.cget("state")) == "normal"

        # Error handler re-enables grade button and shows error feedback safely.
        app._on_sentence_error(RuntimeError("network down"))
        assert str(app.grade_button.cget("state")) == "normal"
        assert "network down" in app.practice_result.get("1.0", "end")
        app._leave_practice()

        # Vocabulary manager view: CTK widgets + synthetic add, select, update, delete.
        app._open_manager()
        window.update()
        assert isinstance(app.manager_view, ctk.CTkFrame)
        assert isinstance(app.search_entry, ctk.CTkEntry)
        assert app.word_listbox.size() == 2

        # Add a new word via form vars.
        app.form_vars["word"].set("het boek")
        app.form_vars["vi"].set("quyển sách")
        app._add_word()
        assert store.count() == 3
        assert app.word_listbox.size() == 3

        # Select and update the added word.
        app.word_listbox.selection_clear(0, tk.END)
        app.word_listbox.selection_set(2)
        app._on_word_selected()
        assert app.form_vars["word"].get() == "het boek"
        app.form_vars["vi"].set("cuốn sách")
        app._update_word()
        assert store.get(2)["meaning"] == "cuốn sách"

        # Delete the selected word with mocked yes confirmation.
        monkeypatch.setattr(app.guard, "ask_yes_no", lambda _t, _m: True)
        app.word_listbox.selection_clear(0, tk.END)
        app.word_listbox.selection_set(2)
        app._delete_word()
        assert store.count() == 2
        assert app.word_listbox.size() == 2
        app._close_manager()
    finally:
        _close_window(window)
