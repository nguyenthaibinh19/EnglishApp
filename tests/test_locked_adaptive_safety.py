"""Focused safety regression tests for locked ScreenGuard Adaptive Vocabulary (F1-F3).

Covers:
1. Required locked session with exhausted or deferred words.
2. Required locked empty-session recovery.
3. Account identity becoming stale on the completion screen (F2 non-recursive).
4. Authoritative persistence failure before completion (including partial write / no replay).
5. Confirmed Emergency Exit with an injected progress.save() exception (parent & child).
6. Rejected or cancelled Emergency Exit (ScreenGuard stays armed).
7. Missing / lost emergency credential recovery (startup & mid-session).
8. Parent ScreenGuard restoration after failed child launch and incomplete recovery.
9. Exactly-once successful completion and resource cleanup under repeated triggers.
10. Locked and unlocked optional-review boundaries.

Uses synthetic data and controlled ScreenGuard fixtures only; never activates a
real production fullscreen lock.
"""

from __future__ import annotations

import os
import random
import tkinter as tk

import pytest

import adaptive_vocabulary
import config
import dictionary
import emergency_credential
import learning_runtime
import ui_common
from adaptive_study import AdaptiveStudyIdentity, build_integrated_session
from adaptive_vocabulary import (
    INDEPENDENT_RECALL,
    MULTIPLE_CHOICE,
    SESSION_PURPOSE_FREE_REVIEW,
    AdaptiveSessionBridge,
    AdaptiveVocabularySession,
)
from adaptive_vocabulary_app import AdaptiveVocabularyApp
from attempt_history import AttemptHistory
from daily_study import DailyStudyPlan
from progress import Progress
from study_session import build_study_session
from vocab_store import VocabStore

FIETS = "11111111-1111-4111-8111-111111111111"
HUIS = "22222222-2222-4222-8222-222222222222"
BOEK = "33333333-3333-4333-8333-333333333333"
TAFEL = "44444444-4444-4444-8444-444444444444"


def _pool():
    return [
        {"id": FIETS, "word": "de fiets", "meaning": "xe dap"},
        {"id": HUIS, "word": "het huis", "meaning": "ngoi nha"},
        {"id": BOEK, "word": "het boek", "meaning": "quyen sach"},
        {"id": TAFEL, "word": "de tafel", "meaning": "cai ban"},
    ]


def _plan(planned: int = 1) -> DailyStudyPlan:
    return DailyStudyPlan(
        language_code="nl",
        vocab_total=max(planned, 1),
        due_review_count=0,
        new_word_count=planned,
        future_review_count=0,
        attention_word_count=0,
        planned_vocab_count=planned,
        reading_enabled=False,
        listening_enabled=False,
    )


class _SilentVoice:
    def speak_to_file(self, text: str, language_code: str, out_path: str, *, rate: int = 0, voice_name=None):
        return out_path


class _SpyPracticeStore:
    def __init__(self):
        self.records = []
        self.history = []
        self.closed = 0

    def append(self, record):
        self.records.append(record)

    def append_exercise_history(self, entry):
        self.history.append(entry)

    def close(self):
        self.closed += 1


class _ControlledGuard:
    """Controlled ScreenGuard double without fullscreen/topmost machine locking."""

    def __init__(
        self,
        window,
        enabled=False,
        on_close_attempt=None,
        on_unlocked_close=None,
        *,
        confirm_results=None,
        info_calls=None,
        error_calls=None,
        lock_active_fn=None,
    ):
        self.window = window
        self.enabled = bool(enabled)
        self.on_close_attempt = on_close_attempt
        self.on_unlocked_close = on_unlocked_close
        self._confirm_results = list(confirm_results) if confirm_results is not None else [True]
        self._info_calls = info_calls if info_calls is not None else []
        self._error_calls = error_calls if error_calls is not None else []
        self._lock_active_fn = lock_active_fn
        self._credential_lost = False
        self._credential_blocked = False
        self._suspend_depth = 0
        self.pause_calls = 0
        self.resume_calls = 0
        self.refocus_cancelled = 0

    def locks_the_user(self) -> bool:
        if not self.enabled:
            return False
        if callable(self._lock_active_fn) and not self._lock_active_fn():
            self.disarm_lost_credential()
            return False
        return True

    def allows_unlocked_leave(self) -> bool:
        if self.enabled:
            self.locks_the_user()
        return bool(self._credential_blocked or self._credential_lost)

    def disarm_lost_credential(self) -> None:
        self.enabled = False
        self._credential_lost = True
        self._credential_blocked = True

    def pause_enforcement(self) -> None:
        self._suspend_depth += 1
        self.pause_calls += 1

    def resume_enforcement(self, refocus: bool = True) -> None:
        if self._suspend_depth > 0:
            self._suspend_depth -= 1
        self.resume_calls += 1

    def _cancel_refocus(self) -> None:
        self.refocus_cancelled += 1

    def track_combobox(self, _widget) -> None:
        pass

    def show_info(self, title: str, message: str) -> None:
        self._info_calls.append((title, message))

    def show_error(self, title: str, message: str) -> None:
        self._error_calls.append((title, message))

    def ask_yes_no(self, _title: str, _message: str) -> bool:
        return True

    def confirm_emergency_exit(self) -> bool:
        if self.allows_unlocked_leave():
            self.disarm_lost_credential()
            return True
        if self._confirm_results:
            return bool(self._confirm_results.pop(0))
        return False


def _close_widget(widget) -> None:
    try:
        if widget is not None and widget.winfo_exists():
            widget.destroy()
    except tk.TclError:
        pass


@pytest.fixture(scope="module")
def tk_root():
    root = tk.Tk()
    root.withdraw()
    yield root
    try:
        root.destroy()
    except tk.TclError:
        pass


def _isolate_studymaster(monkeypatch, tmp_path):
    """Isolate config/env for synthetic StudyMasterApp tests."""
    import json

    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    settings = data / "settings.json"
    settings.write_text(
        json.dumps(
            {
                "native": "en",
                "language": "nl",
                "study_languages": ["nl"],
                "activities": {"reading": False, "listening": False},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("LG_DATA_DIR", str(data))
    monkeypatch.setenv("LG_ADAPTIVE_STUDY", "1")
    monkeypatch.delenv("LG_20D2_ISOLATED_RC", raising=False)
    monkeypatch.delenv("LG_PRODUCTION_ADAPTIVE_READY", raising=False)
    monkeypatch.delenv("LG_LOCAL_CANDIDATE", raising=False)
    monkeypatch.setattr(config, "SETTINGS_FILE", str(settings))
    monkeypatch.setattr(config, "data_dir", lambda: str(data))
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(config, "is_frozen", lambda: False)
    monkeypatch.setattr(dictionary, "is_ready", lambda *_a, **_k: True)
    monkeypatch.setattr(config, "QUIZ_TARGET_CORRECT", 1)
    monkeypatch.setattr(
        learning_runtime,
        "resolve_learning_runtime_mode",
        lambda: learning_runtime.LearningRuntimeMode.DEVELOPMENT_PREVIEW,
    )
    config.clear_account()
    lang_dir = data / "languages" / "nl"
    lang_dir.mkdir(parents=True, exist_ok=True)
    store = VocabStore(str(lang_dir / "vocab.json"))
    for entry in _pool():
        store.add(entry["word"], entry["meaning"])
    return data


# ============================================================================
# 1. Required locked session with exhausted / deferred words (F1)
# ============================================================================

def test_required_locked_exhausted_deferred_words_recovers_without_completion(
    monkeypatch, tk_root
):
    info_calls = []
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(adaptive_vocabulary, "DEFER_AFTER_PRESENTATIONS", 2)
    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=False, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
            info_calls=info_calls,
        ),
    )

    study = build_study_session(_plan(1))
    ctrl = AdaptiveVocabularySession(
        [_pool()[0]],
        language_code="nl",
        pool=_pool(),
        rng=random.Random(1),
        level_overrides={FIETS: MULTIPLE_CHOICE},
    )
    bridge = AdaptiveSessionBridge(study, ctrl, locked=True)
    spy_store = _SpyPracticeStore()
    completed = []
    left = []

    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            ctrl,
            bridge=bridge,
            practice_store=spy_store,
            on_completed=lambda: completed.append("done"),
            on_leave=lambda: left.append("left"),
            provider=_SilentVoice(),
            locked=True,
            required=True,
        )
        window.update()

        # Ordinary _leave() while actively answering is refused under required lock.
        app._leave()
        assert window.winfo_exists()
        assert len(info_calls) == 1
        assert left == []

        # Exhaust presentations with wrong answers to trigger deferral -> incomplete screen.
        for _ in range(3):
            if app._phase == "incomplete":
                break
            card = ctrl.current_card()
            assert card is not None
            wrong_idx = (card.correct_index + 1) % len(card.choices)
            app.shell.exercise._select(wrong_idx)
            app._check()
            app._continue()
            window.update()

        assert ctrl.incomplete_exhausted is True
        assert app._phase == "incomplete"
        btn_text = app.shell.continue_button.cget("text")
        assert btn_text not in ("Để lúc khác", "Leave for now")
        assert app.shell.emergency_button.winfo_manager() == "pack"
        assert app.shell.leave_button.winfo_manager() == ""

        # Trigger bounded recovery button -> closes child without marking complete.
        app.shell.continue_button.invoke()
        assert not window.winfo_exists()
        assert study.vocabulary_complete() is False
        assert completed == []
        assert left == ["left"]
        assert spy_store.closed == 1
        assert bridge.note_finished() is False
    finally:
        _close_widget(window)


# ============================================================================
# 2. Required locked empty-session recovery (F1)
# ============================================================================

def test_required_locked_empty_session_recovery_does_not_expose_leave_or_complete(
    monkeypatch, tk_root
):
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=False, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
        ),
    )

    study = build_study_session(_plan(1))
    ctrl = AdaptiveVocabularySession([], language_code="nl", pool=_pool(), rng=random.Random(1))
    bridge = AdaptiveSessionBridge(study, ctrl, locked=True)
    spy_store = _SpyPracticeStore()
    completed = []
    left = []

    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            ctrl,
            bridge=bridge,
            practice_store=spy_store,
            on_completed=lambda: completed.append("done"),
            on_leave=lambda: left.append("left"),
            provider=_SilentVoice(),
            locked=True,
            required=True,
        )
        window.update()
        assert app._phase == "empty"
        btn_text = app.shell.continue_button.cget("text")
        assert btn_text not in ("Để lúc khác", "Leave for now")

        # Recovery via Enter / button returns safely without marking complete.
        app._on_return()
        assert not window.winfo_exists()
        assert study.vocabulary_complete() is False
        assert completed == []
        assert left == ["left"]
        assert spy_store.closed == 1
    finally:
        _close_widget(window)


# ============================================================================
# 3. Account identity becoming stale on completion screen (F2 non-recursive)
# ============================================================================

def test_stale_identity_on_completion_screen_is_non_recursive_and_never_completes(
    monkeypatch, tmp_path, tk_root
):
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=False, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
        ),
    )

    generation_box = {"gen": 1}

    class _ToggleIdentity:
        def still_current(self, *, account_generation=None):
            return account_generation == 1

    study = build_study_session(_plan(1))
    ctrl = AdaptiveVocabularySession(
        [_pool()[0]],
        language_code="nl",
        pool=_pool(),
        rng=random.Random(1),
        level_overrides={FIETS: MULTIPLE_CHOICE},
    )
    bridge = AdaptiveSessionBridge(study, ctrl, locked=True)
    spy_store = _SpyPracticeStore()
    completed = []
    left = []

    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            ctrl,
            bridge=bridge,
            practice_store=spy_store,
            identity=_ToggleIdentity(),
            account_generation_reader=lambda: generation_box["gen"],
            on_completed=lambda: completed.append("done"),
            on_leave=lambda: left.append("left"),
            provider=_SilentVoice(),
            locked=True,
            required=True,
        )
        window.update()
        card = ctrl.current_card()
        app.shell.exercise._select(card.correct_index)
        app._check()
        app._continue()
        window.update()
        assert app._phase == "complete"

        # Account switches while completion screen is open.
        generation_box["gen"] = 2

        # Must terminate cleanly with zero RecursionError and zero completion.
        app._close_complete()
        app._close_complete()
        app._on_return()
        app._on_close_attempt()

        assert not window.winfo_exists()
        assert app._terminated is True
        assert app._phase == "closed"
        assert completed == []
        assert study.vocabulary_complete() is False
        assert bridge.completion_calls == 0
        assert left == ["left"]
        assert spy_store.closed == 1
    finally:
        _close_widget(window)


# ============================================================================
# 4. Authoritative persistence failure before completion (F2 + no replay)
# ============================================================================

def test_authoritative_write_exception_and_partial_write_never_complete_or_replay(
    monkeypatch, tmp_path, tk_root
):
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=False, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
        ),
    )

    progress_calls = []

    class _RecordingProgress:
        def record(self, word, *, correct, vocab_id=None):
            progress_calls.append((word, correct, vocab_id))

    class _FailingAttempts:
        def record(self, attempt):
            raise OSError("simulated attempt disk failure")

    study = build_study_session(_plan(1))
    ctrl = AdaptiveVocabularySession(
        [_pool()[0]],
        language_code="nl",
        pool=_pool(),
        rng=random.Random(1),
        level_overrides={FIETS: INDEPENDENT_RECALL},
    )
    bridge = AdaptiveSessionBridge(study, ctrl, locked=True)
    spy_store = _SpyPracticeStore()
    completed = []
    left = []

    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            ctrl,
            bridge=bridge,
            progress=_RecordingProgress(),
            attempts=_FailingAttempts(),
            practice_store=spy_store,
            on_completed=lambda: completed.append("done"),
            on_leave=lambda: left.append("left"),
            provider=_SilentVoice(),
            locked=True,
            required=True,
        )
        window.update()
        app.shell.exercise.entry.insert(0, "de fiets")
        app._check()
        window.update()

        assert app._authoritative_write_failed is True
        assert app._authoritative_write_error and "OSError" in app._authoritative_write_error
        assert app._applied_writes == 0
        assert app._phase == "feedback"
        assert len(progress_calls) == 1

        # Repeated _check() must NOT blindly replay progress.record().
        app._check()
        assert len(progress_calls) == 1

        # Continuing recovers safely without completing or recursing.
        app._continue()
        assert not window.winfo_exists()
        assert completed == []
        assert study.vocabulary_complete() is False
        assert left == ["left"]
        assert spy_store.closed == 1

        # Calling _close_complete() on a terminated failed session is a safe no-op.
        app._close_complete()
        assert completed == []
    finally:
        _close_widget(window)


# ============================================================================
# 5 & 6. Confirmed vs Rejected Emergency Exit with progress.save() failure (F3)
# ============================================================================

def test_confirmed_emergency_exit_succeeds_when_progress_save_raises_parent_and_child(
    monkeypatch, tmp_path, capsys, tk_root
):
    from main import StudyMasterApp

    _isolate_studymaster(monkeypatch, tmp_path / "emg-parent")
    confirm_answers = [False, True]
    created_guards = []

    def _guard_factory(w, enabled=None, on_close_attempt=None, on_unlocked_close=None):
        g = _ControlledGuard(
            w,
            enabled=True if enabled is None else enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
            confirm_results=[confirm_answers.pop(0)] if confirm_answers else [True],
        )
        created_guards.append(g)
        return g

    monkeypatch.setattr(ui_common, "ScreenGuard", _guard_factory)

    # Case A: Parent StudyMasterApp.emergency_exit_all()
    root1 = tk.Toplevel(tk_root)
    root1.withdraw()
    finished_cb = []
    app1 = StudyMasterApp(root1, on_finished=lambda: finished_cb.append("home"))
    root1.update()
    monkeypatch.setattr(
        app1.progress,
        "save",
        lambda: (_ for _ in ()).throw(OSError("disk full during emergency")),
    )

    # Rejected confirmation -> guard stays armed, root stays alive.
    app1.emergency_exit_all()
    assert app1.guard.enabled is True
    assert app1._force_exit is False
    assert root1.winfo_exists()
    assert app1._session_for("nl").vocabulary_complete() is False

    # Confirmed emergency -> disarms guard, destroys root even though progress.save() raises!
    app1.guard._confirm_results = [True]
    app1.emergency_exit_all()
    assert app1._force_exit is True
    assert app1.guard.enabled is False
    assert finished_cb == []  # Forced emergency does NOT bounce back to FreeHome.
    assert app1._session_for("nl").vocabulary_complete() is False
    assert not root1.winfo_exists()
    out = capsys.readouterr().out
    assert "progress.save() failed (unsaved)" in out

    # Case B: Child AdaptiveVocabularyApp._emergency_exit() -> StudyMasterApp._force_emergency_terminate()
    _isolate_studymaster(monkeypatch, tmp_path / "emg-child")
    root2 = tk.Toplevel(tk_root)
    root2.withdraw()
    confirm_answers[:] = [True, False, True]
    app2 = StudyMasterApp(root2, on_finished=lambda: finished_cb.append("home2"))
    root2.update()
    app2.open_adaptive_vocab_section("nl")
    root2.update()
    assert app2.vocab_window is not None and app2.vocab_window.winfo_exists()

    # Inject persistence failure AFTER _activate() so the active Progress instance throws.
    save_attempts = []

    def _boom_save():
        save_attempts.append(1)
        raise PermissionError("readonly disk")

    monkeypatch.setattr(app2.progress, "save", _boom_save)

    # Locate the child AdaptiveVocabularyApp via its emergency_button callback.
    child_guard = created_guards[-1]
    assert child_guard.enabled is True
    # First confirm is False -> rejected: child & parent stay open and locked.
    child_window = app2.vocab_window
    # Invoke the emergency button through StudyCardShell inside child_window.
    emergency_buttons = []

    def _find_buttons(widget):
        for child in widget.winfo_children():
            if hasattr(child, "cget"):
                try:
                    txt = str(child.cget("text"))
                    if txt in ("Thoát khẩn cấp", "Emergency exit"):
                        emergency_buttons.append(child)
                except Exception:
                    pass
            _find_buttons(child)

    _find_buttons(child_window)
    assert emergency_buttons, "Expected Emergency exit button on locked AdaptiveVocabularyApp"

    # Rejected confirmation -> stays open and locked.
    emergency_buttons[0].invoke()
    assert child_window.winfo_exists()
    assert root2.winfo_exists()
    assert app2._force_exit is False
    assert app2._session_for("nl").vocabulary_complete() is False
    assert save_attempts == []

    # Confirmed emergency -> terminates child & parent cleanly despite PermissionError!
    child_guard._confirm_results = [True]
    emergency_buttons[0].invoke()
    assert save_attempts == [1]
    assert app2._force_exit is True
    assert app2.guard.enabled is False
    assert not child_window.winfo_exists()
    assert not root2.winfo_exists()
    assert app2._session_for("nl").vocabulary_complete() is False
    assert finished_cb == []
    out2 = capsys.readouterr().out
    assert "progress.save() failed (unsaved)" in out2


# ============================================================================
# 7. Missing / lost emergency credential recovery (F1 + F3)
# ============================================================================

def test_missing_and_lost_emergency_credential_never_traps_locked_adaptive(
    monkeypatch, tk_root
):
    monkeypatch.setattr(config, "LOCK_SCREEN", True)

    # Prevent real fullscreen/topmost attributes on test Toplevel while exercising REAL ScreenGuard logic!
    real_attrs = tk.Toplevel.attributes

    def _safe_attrs(self, *args, **kwargs):
        if args and args[0] in ("-fullscreen", "-topmost"):
            return None
        return real_attrs(self, *args, **kwargs)

    monkeypatch.setattr(tk.Toplevel, "attributes", _safe_attrs)

    # Part A: Missing credential at launch -> ScreenGuard refuses to lock, learner can leave.
    monkeypatch.setattr(emergency_credential, "lock_allowed", lambda: False)
    study_a = build_study_session(_plan(1))
    ctrl_a = AdaptiveVocabularySession(
        [_pool()[0]],
        language_code="nl",
        pool=_pool(),
        rng=random.Random(1),
        level_overrides={FIETS: MULTIPLE_CHOICE},
    )
    bridge_a = AdaptiveSessionBridge(study_a, ctrl_a, locked=True)
    wa = tk.Toplevel(tk_root)
    try:
        app_a = AdaptiveVocabularyApp(
            wa,
            ctrl_a,
            bridge=bridge_a,
            provider=_SilentVoice(),
            locked=True,
            required=True,
        )
        wa.update()
        assert app_a.guard.enabled is False
        assert app_a.guard.allows_unlocked_leave() is True
        assert app_a._is_required_locked() is False
        app_a._on_close_attempt()
        assert not wa.winfo_exists()
        assert study_a.vocabulary_complete() is False
    finally:
        _close_widget(wa)

    # Part B: Credential present at launch, then lost mid-session -> disarms & exits cleanly!
    cred_state = {"usable": True}
    monkeypatch.setattr(emergency_credential, "lock_allowed", lambda: cred_state["usable"])
    study_b = build_study_session(_plan(1))
    ctrl_b = AdaptiveVocabularySession(
        [_pool()[0]],
        language_code="nl",
        pool=_pool(),
        rng=random.Random(1),
        level_overrides={FIETS: MULTIPLE_CHOICE},
    )
    bridge_b = AdaptiveSessionBridge(study_b, ctrl_b, locked=True)
    emergencies = []
    wb = tk.Toplevel(tk_root)
    try:
        app_b = AdaptiveVocabularyApp(
            wb,
            ctrl_b,
            bridge=bridge_b,
            on_emergency=lambda: emergencies.append("recovered"),
            provider=_SilentVoice(),
            locked=True,
            required=True,
        )
        wb.update()
        assert app_b.guard.locks_the_user() is True
        assert app_b._is_required_locked() is True

        # Credential disappears mid-session.
        cred_state["usable"] = False
        app_b._emergency_exit()
        assert emergencies == ["recovered"]
        assert app_b.guard.enabled is False
        assert app_b.guard.allows_unlocked_leave() is True
        assert not wb.winfo_exists()
        assert study_b.vocabulary_complete() is False
    finally:
        _close_widget(wb)


# ============================================================================
# 8. Parent ScreenGuard restoration after failed launch & incomplete recovery
# ============================================================================

def test_parent_screenguard_restored_after_failed_launch_and_incomplete_recovery(
    monkeypatch, tmp_path, tk_root
):
    from main import StudyMasterApp
    import adaptive_vocabulary_app

    _isolate_studymaster(monkeypatch, tmp_path / "parent-restore")
    error_calls = []

    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=None, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=True if enabled is None else enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
            error_calls=error_calls,
        ),
    )

    root = tk.Toplevel(tk_root)
    root.withdraw()
    try:
        app = StudyMasterApp(root)
        root.update()
        assert app.guard.enabled is True
        assert app.guard._suspend_depth == 0

        # Part A: Child constructor fails -> parent guard resumes & no orphan window remains.
        real_cls = adaptive_vocabulary_app.AdaptiveVocabularyApp

        def _exploding_init(*_args, **_kwargs):
            raise RuntimeError("boom during adaptive child init")

        monkeypatch.setattr(adaptive_vocabulary_app, "AdaptiveVocabularyApp", _exploding_init)
        app.open_adaptive_vocab_section("nl")
        root.update()
        assert app.vocab_window is None
        assert app._menu_hidden is False
        assert app.guard._suspend_depth == 0
        assert app.guard.resume_calls >= 1
        assert len(error_calls) == 1

        # Part B: Child launches cleanly, then hits incomplete recovery -> parent resumes still locked!
        monkeypatch.setattr(adaptive_vocabulary_app, "AdaptiveVocabularyApp", real_cls)
        monkeypatch.setattr(adaptive_vocabulary, "DEFER_AFTER_PRESENTATIONS", 1)
        resumes_before = app.guard.resume_calls
        app.open_adaptive_vocab_section("nl")
        root.update()
        assert app.vocab_window is not None and app.vocab_window.winfo_exists()
        assert app._menu_hidden is True
        assert app.guard._suspend_depth == 1

        # Destroy child (as _recover_to_study_master() does) and process scheduled _show_menu callback.
        app.vocab_window.destroy()
        root.update()
        app._show_menu()
        assert app.vocab_window is None
        assert app._menu_hidden is False
        assert app.guard._suspend_depth == 0
        assert app.guard.resume_calls > resumes_before
        assert app._session_for("nl").vocabulary_complete() is False
    finally:
        _close_widget(root)


# ============================================================================
# 9. Exactly-once successful completion and resource cleanup
# ============================================================================

def test_exactly_once_completion_and_cleanup_under_repeated_triggers(monkeypatch, tk_root):
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=False, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
        ),
    )

    study = build_study_session(_plan(1))
    ctrl = AdaptiveVocabularySession(
        [_pool()[0]],
        language_code="nl",
        pool=_pool(),
        rng=random.Random(1),
        level_overrides={FIETS: MULTIPLE_CHOICE},
    )
    bridge = AdaptiveSessionBridge(study, ctrl, locked=True)
    spy_store = _SpyPracticeStore()
    completed = []

    window = tk.Toplevel(tk_root)
    try:
        app = AdaptiveVocabularyApp(
            window,
            ctrl,
            bridge=bridge,
            practice_store=spy_store,
            on_completed=lambda: completed.append("done"),
            provider=_SilentVoice(),
            locked=True,
            required=True,
        )
        window.update()
        card = ctrl.current_card()
        app.shell.exercise._select(card.correct_index)
        app._check()
        app._continue()
        window.update()
        assert app._phase == "complete"

        # Repeated triggers: _close_complete, _on_return, _on_close_attempt, _leave.
        app._close_complete()
        app._close_complete()
        app._on_return()
        app._on_close_attempt()
        app._leave()

        assert completed == ["done"]
        assert bridge.completion_calls == 1
        assert study.vocabulary_complete() is True
        assert spy_store.closed == 1
        assert not window.winfo_exists()
    finally:
        _close_widget(window)


# ============================================================================
# 10. Locked and unlocked optional-review boundaries
# ============================================================================

def test_locked_and_unlocked_optional_review_boundaries(monkeypatch, tmp_path, tk_root):
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=False, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
        ),
    )

    # Part A: Locked optional post-completion review (required=False, free_review, bridge=None).
    progress = Progress(str(tmp_path / "opt-progress.json"))
    attempts = AttemptHistory(str(tmp_path / "opt-attempts.jsonl"), language_code="nl")
    ctrl_locked_opt = AdaptiveVocabularySession(
        [_pool()[0]],
        language_code="nl",
        pool=_pool(),
        rng=random.Random(1),
        level_overrides={FIETS: INDEPENDENT_RECALL},
        session_purpose=SESSION_PURPOSE_FREE_REVIEW,
    )
    w_locked = tk.Toplevel(tk_root)
    try:
        app_opt = AdaptiveVocabularyApp(
            w_locked,
            ctrl_locked_opt,
            bridge=None,
            progress=progress,
            attempts=attempts,
            provider=_SilentVoice(),
            locked=True,
            required=False,
        )
        w_locked.update()
        assert app_opt._is_required_locked() is False
        app_opt.shell.exercise.entry.insert(0, "de fiets")
        app_opt._check()
        assert app_opt._applied_writes == 0
        assert progress.data["words"] == {}
        assert attempts.load_attempts() == []
        # Optional review under lock closes cleanly without blocking.
        app_opt._on_close_attempt()
        assert not w_locked.winfo_exists()
    finally:
        _close_widget(w_locked)

    # Part B: Unlocked empty / incomplete session still preserves ordinary Leave for now.
    ctrl_unlocked_empty = AdaptiveVocabularySession(
        [], language_code="nl", pool=_pool(), rng=random.Random(1)
    )
    left = []
    w_unlocked = tk.Toplevel(tk_root)
    try:
        app_un = AdaptiveVocabularyApp(
            w_unlocked,
            ctrl_unlocked_empty,
            on_leave=lambda: left.append("left"),
            provider=_SilentVoice(),
            locked=False,
            required=False,
        )
        w_unlocked.update()
        assert app_un._phase == "empty"
        assert app_un.shell.continue_button.cget("text") in ("Để lúc khác", "Leave for now")
        app_un.shell.continue_button.invoke()
        assert not w_unlocked.winfo_exists()
        assert left == ["left"]
    finally:
        _close_widget(w_unlocked)


# ============================================================================
# 11. Real incomplete-session recovery + scheduled parent ScreenGuard resume
# ============================================================================

def _pump_until(root, predicate, timeout: float = 0.6) -> bool:
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        root.update()
        if predicate():
            return True
        time.sleep(0.01)
    root.update()
    return bool(predicate())


def test_real_incomplete_recovery_restores_parent_screenguard_via_scheduled_callback(
    monkeypatch, tmp_path, tk_root
):
    from main import StudyMasterApp

    _isolate_studymaster(monkeypatch, tmp_path / "real-incomplete-resume")
    monkeypatch.setattr(adaptive_vocabulary, "DEFER_AFTER_PRESENTATIONS", 1)
    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=None, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=True if enabled is None else enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
        ),
    )

    root = tk.Toplevel(tk_root)
    root.withdraw()
    try:
        app = StudyMasterApp(root)
        root.update()
        resumes_before = app.guard.resume_calls

        app.open_adaptive_vocab_section("nl")
        root.update()
        child_win = app.vocab_window
        assert child_win is not None and child_win.winfo_exists()
        child_app = getattr(child_win, "_adaptive_app", None)
        assert isinstance(child_app, AdaptiveVocabularyApp)
        assert app._menu_hidden is True
        assert app.guard._suspend_depth == 1

        # Drive the actual child session to incomplete_exhausted via wrong answers.
        for _ in range(4):
            if child_app._phase == "incomplete":
                break
            card = child_app.session.current_card()
            assert card is not None
            if card.kind == "multiple_choice":
                wrong_idx = (card.correct_index + 1) % len(card.choices)
                child_app.shell.exercise._select(wrong_idx)
            elif card.kind == "missing_letters":
                for entry in child_app.shell.exercise.inputs:
                    entry.delete(0, tk.END)
                    entry.insert(0, "z")
            else:
                child_app.shell.exercise.entry.delete(0, tk.END)
                child_app.shell.exercise.entry.insert(0, "wrong-answer")
            child_app._check()
            child_app._continue()
            root.update()

        assert child_app._phase == "incomplete"
        assert child_app.shell.continue_button.cget("text") not in (
            "Để lúc khác",
            "Leave for now",
        )

        # Invoke the real recovery button and wait for the real scheduled after(50) resume.
        # Do NOT call app._show_menu() manually.
        child_app.shell.continue_button.invoke()
        resumed = _pump_until(
            root, lambda: (not app._menu_hidden) and app.guard._suspend_depth == 0
        )
        assert resumed is True
        assert app.vocab_window is None
        assert app.guard.resume_calls > resumes_before
        assert app._session_for("nl").vocabulary_complete() is False
    finally:
        _close_widget(root)


# ============================================================================
# 12. Exception-safe terminal finalization (A: bridge raises, C: repeats, D: parent)
# ============================================================================

@pytest.mark.parametrize("kind", adaptive_vocabulary.ACTIVE_EXERCISES)
def test_bridge_note_finished_exception_cleans_up_restores_parent_and_never_replays(
    monkeypatch, tmp_path, tk_root, kind
):
    from main import StudyMasterApp

    _isolate_studymaster(monkeypatch, tmp_path / "bridge-boom")
    # The app picks a kind at random. Every kind has to end the same way.
    monkeypatch.setattr(
        adaptive_vocabulary, "choose_exercise_kind", lambda *_args, **_kwargs: kind
    )
    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=None, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=True if enabled is None else enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
        ),
    )

    root = tk.Toplevel(tk_root)
    root.withdraw()
    try:
        app = StudyMasterApp(root)
        root.update()
        resumes_before = app.guard.resume_calls

        app.open_adaptive_vocab_section("nl")
        root.update()
        child_win = app.vocab_window
        child_app = child_win._adaptive_app
        spy_store = _SpyPracticeStore()
        if child_app.practice_store is not None:
            child_app.practice_store.close()
        child_app.practice_store = spy_store

        bridge_calls = []
        completed_calls = []
        orig_on_completed = child_app.on_completed

        def _failing_note_finished():
            bridge_calls.append(1)
            raise RuntimeError("bridge persistence exploded")

        def _spy_on_completed():
            completed_calls.append(1)
            if callable(orig_on_completed):
                orig_on_completed()

        monkeypatch.setattr(child_app.bridge, "note_finished", _failing_note_finished)
        child_app.on_completed = _spy_on_completed

        # Complete the single planned word to reach the completion screen.
        card = child_app.session.current_card()
        assert card.kind == kind
        if card.kind == "multiple_choice":
            child_app.shell.exercise._select(card.correct_index)
        elif card.kind == "missing_letters":
            hidden = [ch for ch, shown in zip(card.reveal_word, card.mask) if shown == "_"]
            assert len(hidden) == len(child_app.shell.exercise.inputs)
            for entry, ch in zip(child_app.shell.exercise.inputs, hidden):
                entry.insert(0, ch)
        else:
            child_app.shell.exercise.entry.insert(0, card.reveal_word)
        child_app._check()
        child_app._continue()
        root.update()
        assert child_app._phase == "complete"

        # Trigger completion -> bridge raises, yet cleanup & window destroy MUST run.
        child_app._close_complete()
        # Repeated terminal callbacks must be safe no-ops without replaying bridge.
        child_app._close_complete()
        child_app._leave()
        child_app._on_close_attempt()
        child_app._on_return()

        assert bridge_calls == [1]
        assert completed_calls == []
        assert child_app._completion_calls == 1
        assert child_app._bridge_completed is False
        assert child_app._completion_notified is False
        assert child_app._completion_error and "RuntimeError" in child_app._completion_error
        assert spy_store.closed == 1
        assert not child_win.winfo_exists()
        assert child_app._terminated is True
        assert app._session_for("nl").vocabulary_complete() is False

        # Real scheduled parent ScreenGuard restoration fires without manual _show_menu().
        resumed = _pump_until(
            root, lambda: (not app._menu_hidden) and app.guard._suspend_depth == 0
        )
        assert resumed is True
        assert app.guard.resume_calls > resumes_before
        assert app.vocab_window is None
    finally:
        _close_widget(root)


# ============================================================================
# 13. Exception-safe terminal finalization (B: on_completed raises after bridge OK)
# ============================================================================

def test_on_completed_exception_preserves_bridge_completion_and_cleans_up(
    monkeypatch, tmp_path, tk_root
):
    from main import StudyMasterApp

    _isolate_studymaster(monkeypatch, tmp_path / "on-completed-boom")
    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=None, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=True if enabled is None else enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
        ),
    )

    monkeypatch.setattr(
        adaptive_vocabulary,
        "choose_exercise_kind",
        lambda *_args, **_kwargs: INDEPENDENT_RECALL,
    )

    root = tk.Toplevel(tk_root)
    root.withdraw()
    try:
        app = StudyMasterApp(root)
        root.update()
        resumes_before = app.guard.resume_calls

        app.open_adaptive_vocab_section("nl")
        root.update()
        child_win = app.vocab_window
        child_app = child_win._adaptive_app
        spy_store = _SpyPracticeStore()
        if child_app.practice_store is not None:
            child_app.practice_store.close()
        child_app.practice_store = spy_store

        card = child_app.session.current_card()
        assert card.kind == INDEPENDENT_RECALL
        child_app.shell.exercise.entry.insert(0, card.reveal_word)
        child_app._check()
        child_app._continue()
        root.update()
        assert child_app._phase == "complete"
        assert child_app._applied_writes == 1
        attempts_before = len(app.attempts.load_attempts())
        assert attempts_before == 1

        on_completed_calls = []

        def _failing_on_completed():
            on_completed_calls.append(1)
            raise RuntimeError("downstream notification failure")

        child_app.on_completed = _failing_on_completed

        child_app._close_complete()
        # Repeated terminal callbacks must not replay bridge, on_completed, or authoritative write.
        child_app._close_complete()
        child_app._leave()
        child_app._on_close_attempt()
        child_app._on_return()

        assert on_completed_calls == [1]
        assert child_app._completion_calls == 1
        assert child_app._bridge_completed is True
        assert child_app._completion_notified is False
        assert child_app._completion_error and "RuntimeError" in child_app._completion_error
        # Legitimate bridge completion and authoritative attempt are preserved (not rolled back or replayed).
        assert app._session_for("nl").vocabulary_complete() is True
        assert child_app.bridge.completion_calls == 1
        assert len(app.attempts.load_attempts()) == attempts_before
        assert spy_store.closed == 1
        assert not child_win.winfo_exists()
        assert child_app._terminated is True

        # Real scheduled parent ScreenGuard restoration fires without manual _show_menu().
        resumed = _pump_until(
            root, lambda: (not app._menu_hidden) and app.guard._suspend_depth == 0
        )
        assert resumed is True
        assert app.guard.resume_calls > resumes_before
        assert app.vocab_window is None
    finally:
        _close_widget(root)


# ============================================================================
# 14. Emergency Exit remains usable whenever a locked window remains alive (E)
# ============================================================================

@pytest.mark.parametrize("failure_stage", ["bridge", "on_completed"])
def test_emergency_exit_remains_usable_when_window_survives_failed_finalization(
    monkeypatch, tk_root, failure_stage
):
    monkeypatch.setattr(config, "LOCK_SCREEN", True)
    monkeypatch.setattr(
        ui_common,
        "ScreenGuard",
        lambda w, enabled=False, on_close_attempt=None, on_unlocked_close=None: _ControlledGuard(
            w,
            enabled=enabled,
            on_close_attempt=on_close_attempt,
            on_unlocked_close=on_unlocked_close,
            confirm_results=[True],
        ),
    )

    study = build_study_session(_plan(1))
    ctrl = AdaptiveVocabularySession(
        [_pool()[0]],
        language_code="nl",
        pool=_pool(),
        rng=random.Random(1),
        level_overrides={FIETS: MULTIPLE_CHOICE},
    )
    bridge = AdaptiveSessionBridge(study, ctrl, locked=True)
    spy_store = _SpyPracticeStore()
    emergencies = []
    bridge_calls = []
    on_completed_calls = []

    if failure_stage == "bridge":
        def _boom_bridge():
            bridge_calls.append(1)
            raise RuntimeError("bridge boom")

        monkeypatch.setattr(bridge, "note_finished", _boom_bridge)
        on_completed = lambda: on_completed_calls.append(1)
    else:
        orig_nf = bridge.note_finished

        def _ok_bridge():
            bridge_calls.append(1)
            return orig_nf()

        monkeypatch.setattr(bridge, "note_finished", _ok_bridge)

        def _boom_cb():
            on_completed_calls.append(1)
            raise RuntimeError("on_completed boom")

        on_completed = _boom_cb

    window = tk.Toplevel(tk_root)
    real_destroy = window.destroy
    try:
        app = AdaptiveVocabularyApp(
            window,
            ctrl,
            bridge=bridge,
            practice_store=spy_store,
            on_completed=on_completed,
            on_emergency=lambda: emergencies.append("exited"),
            provider=_SilentVoice(),
            locked=True,
            required=True,
        )
        window.update()
        card = ctrl.current_card()
        app.shell.exercise._select(card.correct_index)
        app._check()
        app._continue()
        window.update()
        assert app._phase == "complete"

        # Simulate window.destroy() failing during finalization so the locked window remains alive.
        window.destroy = lambda: (_ for _ in ()).throw(tk.TclError("destroy refused"))
        app._close_complete()

        assert app._window_alive() is True
        assert app._terminated is False
        assert spy_store.closed == 1
        assert app._completion_calls == 1
        assert app._completion_error is not None

        # Repeated _close_complete() must NOT re-deliver completion.
        app._close_complete()
        assert bridge_calls == [1]
        assert on_completed_calls == ([] if failure_stage == "bridge" else [1])

        # Authorized Emergency Exit MUST still work while the locked window is alive.
        window.destroy = real_destroy
        app._emergency_exit()
        assert emergencies == ["exited"]
        assert not window.winfo_exists()
        assert app._terminated is True
        if failure_stage == "bridge":
            assert app._bridge_completed is False
            assert study.vocabulary_complete() is False
        else:
            assert app._bridge_completed is True
            assert study.vocabulary_complete() is True
    finally:
        window.destroy = real_destroy
        _close_widget(window)
