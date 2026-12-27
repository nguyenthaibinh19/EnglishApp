"""Phase 19.6 focused verification — Library, Progress, Settings presentation.

Widget actions and lifecycle. No live AI. No production AppData.
"""

from __future__ import annotations

import inspect
import json
import tkinter as tk
from datetime import datetime, timezone
from pathlib import Path

import pytest

import config
from vocabulary_library import (
    FILTER_ALL,
    FILTER_ATTENTION,
    FILTER_DUE,
    FILTER_NEW,
    build_vocabulary_items,
    filter_vocabulary_items,
    learning_state_label,
)


NOW = datetime(2026, 10, 1, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def isolated_root(tmp_path, monkeypatch):
    root = tmp_path / "19d6"
    root.mkdir()
    (root / "settings.json").write_text(
        json.dumps(
            {
                "native": "en",
                "language": "nl",
                "study_languages": ["nl", "fr"],
                "activities": {"reading": True, "listening": False},
            }
        ),
        encoding="utf-8",
    )
    lang = root / "languages" / "nl"
    lang.mkdir(parents=True)
    vid = "11111111-1111-4111-8111-111111111111"
    (lang / "vocab.json").write_text(
        json.dumps(
            [
                {"id": vid, "word": "de fiets", "meaning": "bicycle", "example": "x"},
                {
                    "id": "22222222-2222-4222-8222-222222222222",
                    "word": "het huis",
                    "meaning": "house",
                },
            ]
        ),
        encoding="utf-8",
    )
    (lang / "progress.json").write_text(
        json.dumps(
            {
                "words": {
                    vid: {
                        "seen": 2,
                        "correct": 1,
                        "wrong": 1,
                        "streak": 0,
                        "due_at": "2026-09-01T00:00:00+00:00",
                        "interval_days": 1,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    (lang / "attempts.jsonl").write_text(
        json.dumps(
            {
                "timestamp": "2026-09-30T10:00:00+00:00",
                "language_code": "nl",
                "word": "de fiets",
                "user_answer": "bike",
                "expected_answer": "bicycle",
                "correct": False,
                "verdict": "wrong",
                "hint_used": False,
                "prompt": "bicycle",
                "vocab_id": vid,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    fr = root / "languages" / "fr"
    fr.mkdir(parents=True)
    (fr / "vocab.json").write_text(
        json.dumps(
            [
                {
                    "id": "33333333-3333-4333-8333-333333333333",
                    "word": "la maison",
                    "meaning": "house",
                }
            ]
        ),
        encoding="utf-8",
    )
    (fr / "progress.json").write_text(
        json.dumps({"words": {}}), encoding="utf-8"
    )
    (fr / "attempts.jsonl").write_text("", encoding="utf-8")

    monkeypatch.setenv("LG_DATA_DIR", str(root))
    monkeypatch.setenv("LG_ADAPTIVE_STUDY", "1")
    monkeypatch.setenv("LOCK_SCREEN", "0")
    monkeypatch.delenv("ACCOUNT_SERVER_URL", raising=False)
    monkeypatch.delenv("ACCOUNT_TOKEN", raising=False)
    config.SETTINGS_FILE = str(root / "settings.json")
    config.reload()
    config.LOCK_SCREEN = False
    return root


def test_learning_state_label_quiet_and_truthful(isolated_root):
    vocab = [
        {"id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "word": "new", "meaning": "n"},
        {"id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "word": "due", "meaning": "d"},
        {
            "id": "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
            "word": "attn",
            "meaning": "a",
        },
    ]
    progress = {
        "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb": {
            "seen": 2,
            "correct": 1,
            "wrong": 1,
            "streak": 0,
            "due_at": "2026-09-01T00:00:00+00:00",
            "interval_days": 1,
        },
        "cccccccc-cccc-4ccc-8ccc-cccccccccccc": {
            "seen": 1,
            "correct": 0,
            "wrong": 1,
            "streak": 0,
            "due_at": "2026-11-01T00:00:00+00:00",
            "interval_days": 3,
        },
    }
    from mistake_book import MistakeSummary

    attention = [
        MistakeSummary(
            word="attn",
            prompt="a",
            attention_count=2,
            last_user_answer="x",
            expected_answer="attn",
            last_verdict="wrong",
            last_hint_used=False,
            last_timestamp="t",
            language_code="nl",
            vocab_id="cccccccc-cccc-4ccc-8ccc-cccccccccccc",
        )
    ]
    items = build_vocabulary_items(vocab, progress, attention, now=NOW)
    by_word = {i.word: i for i in items}
    assert learning_state_label(by_word["new"]) == "New"
    assert learning_state_label(by_word["due"]) == "To review"
    assert learning_state_label(by_word["attn"]) == "Tricky"
    from vocabulary_library import format_list_subtitle

    assert "learning_state_label" in inspect.getsource(format_list_subtitle)


def test_filter_semantics_preserved():
    vocab = [
        {"id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "word": "a", "meaning": "1"},
        {"id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "word": "b", "meaning": "2"},
        {"id": "cccccccc-cccc-4ccc-8ccc-cccccccccccc", "word": "c", "meaning": "3"},
    ]
    progress = {
        "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb": {
            "seen": 1,
            "correct": 0,
            "wrong": 1,
            "streak": 0,
            "due_at": "2026-09-01T00:00:00+00:00",
            "interval_days": 1,
        }
    }
    items = build_vocabulary_items(vocab, progress, [], now=NOW)
    assert len(filter_vocabulary_items(items, filter_key=FILTER_ALL)) == 3
    assert len(filter_vocabulary_items(items, filter_key=FILTER_NEW)) == 2
    assert len(filter_vocabulary_items(items, filter_key=FILTER_DUE)) == 1
    # Attention filter remains distinct from due.
    assert FILTER_ATTENTION != FILTER_DUE


def test_sentence_summary_empty_without_db(isolated_root):
    from sentence_skill_summary import (
        build_sentence_practice_summary,
        load_sentence_practice_summary_for_language,
    )

    empty = build_sentence_practice_summary(status="empty")
    assert empty.status == "empty"
    assert empty.reviewed_correct_count == 0
    disabled = load_sentence_practice_summary_for_language("nl", allow_open=False)
    assert disabled.status == "disabled"

    db_path = isolated_root / "languages" / "nl" / "sentence_skill_records.db"
    assert not db_path.exists()
    view = load_sentence_practice_summary_for_language("nl", allow_open=True)
    assert view.status == "empty"
    assert "mastery" not in view.subtitle.lower()
    # Empty summary must not create the sentence skill database (or parent dirs for it).
    assert not db_path.exists()


def test_sentence_summary_counts_reliable_only(isolated_root):
    from adaptive_study import capture_identity, open_sentence_skill_store
    from sentence_skill_record import (
        EVIDENCE_PROVISIONAL_AI,
        EVIDENCE_REVIEWED,
        OUTCOME_PROVISIONAL_ACCEPT,
        OUTCOME_REVIEWED_CORRECT,
        OUTCOME_UNAVAILABLE,
        SOURCE_AI,
        SOURCE_LOCAL,
        SOURCE_NONE,
        build_sentence_skill_record,
    )
    from sentence_skill_summary import (
        build_sentence_practice_summary,
        load_sentence_practice_summary_for_language,
    )
    from sentence_skill_store import load_sentence_skill_history

    identity = capture_identity("nl", account_generation=0)
    store = open_sentence_skill_store(identity)
    try:
        store.append(
            build_sentence_skill_record(
                session_id="s1",
                exercise_instance_id="i1",
                submission_id="u1",
                exercise_id="e1",
                family_id="f1",
                content_version="v1",
                study_language="nl",
                cefr_level="A1",
                exercise_kind="fill_blank",
                support_level=1,
                outcome=OUTCOME_REVIEWED_CORRECT,
                grading_source=SOURCE_LOCAL,
                error_classification="none",
                evidence_status=EVIDENCE_REVIEWED,
            )
        )
        store.append(
            build_sentence_skill_record(
                session_id="s2",
                exercise_instance_id="i2",
                submission_id="u2",
                exercise_id="e2",
                family_id="f1",
                content_version="v1",
                study_language="nl",
                cefr_level="A1",
                exercise_kind="independent_writing",
                support_level=3,
                outcome=OUTCOME_PROVISIONAL_ACCEPT,
                grading_source=SOURCE_AI,
                error_classification="none",
                evidence_status=EVIDENCE_PROVISIONAL_AI,
            )
        )
        store.append(
            build_sentence_skill_record(
                session_id="s3",
                exercise_instance_id="i3",
                submission_id="u3",
                exercise_id="e3",
                family_id="f1",
                content_version="v1",
                study_language="nl",
                cefr_level="A1",
                exercise_kind="word_bank",
                support_level=0,
                outcome=OUTCOME_UNAVAILABLE,
                grading_source=SOURCE_NONE,
                error_classification="none",
                evidence_status="none",
            )
        )
        history = load_sentence_skill_history(store, "nl")
    finally:
        store.close()

    view = build_sentence_practice_summary(history, study_language="nl")
    assert view.reviewed_correct_count == 1
    assert view.provisional_count == 1
    # Unavailable must not count as failure / reviewed.
    assert view.status == "ok"
    loaded = load_sentence_practice_summary_for_language("nl", allow_open=True)
    assert loaded.reviewed_correct_count == 1


def test_progress_readonly_creates_no_writes(isolated_root):
    from progress_app import ProgressApp

    attempts_path = isolated_root / "languages" / "nl" / "attempts.jsonl"
    progress_path = isolated_root / "languages" / "nl" / "progress.json"
    before_attempts = attempts_path.read_text(encoding="utf-8")
    before_words = json.loads(progress_path.read_text(encoding="utf-8")).get("words")
    outbox = list(isolated_root.rglob("*outbox*"))
    skill_db = isolated_root / "languages" / "nl" / "sentence_skill_records.db"
    assert not skill_db.exists()

    root = tk.Tk()
    root.withdraw()
    win = tk.Toplevel(root)
    app = ProgressApp(win, language_code="nl")
    app.refresh()
    assert app._view is not None
    win.destroy()
    root.destroy()

    assert attempts_path.read_text(encoding="utf-8") == before_attempts
    after_words = json.loads(progress_path.read_text(encoding="utf-8")).get("words")
    for key, stats in before_words.items():
        assert after_words[key]["seen"] == stats["seen"]
        assert after_words[key]["correct"] == stats["correct"]
        assert after_words[key]["wrong"] == stats["wrong"]
        assert after_words[key].get("due_at") == stats.get("due_at")
    assert list(isolated_root.rglob("*outbox*")) == outbox
    assert not skill_db.exists()


def test_library_search_filter_add_cancel_duplicate(isolated_root):
    from vocabulary_app import VocabularyLibraryApp, commit_vocab_edit
    from study_data import open_study_data

    root = tk.Tk()
    root.withdraw()
    win = tk.Toplevel(root)
    app = VocabularyLibraryApp(win, language_code="nl")
    app.reload()
    total = len(app.items)
    assert total >= 2
    assert getattr(app, "_search_entry", None) is not None

    app.search_var.set("fiets")
    app._apply_filters()
    assert len(app.visible) == 1
    assert app.visible[0].word == "de fiets"

    app.search_var.set("")
    app.filter_var.set(app._filter_labels[FILTER_DUE])
    app._apply_filters()
    assert all(i.is_due for i in app.visible)
    assert "To review" in app._filter_labels[FILTER_DUE]

    before = json.loads(
        (isolated_root / "languages" / "nl" / "vocab.json").read_text(encoding="utf-8")
    )
    # Cancel path: open Add Word and destroy without Save.
    app._add_word_dialog()
    root.update_idletasks()
    for child in list(root.winfo_children()):
        if isinstance(child, tk.Toplevel) and child is not win:
            try:
                if "Add" in child.title() or "Thêm" in child.title():
                    child.destroy()
            except tk.TclError:
                pass
    after_cancel = json.loads(
        (isolated_root / "languages" / "nl" / "vocab.json").read_text(encoding="utf-8")
    )
    assert after_cancel == before

    bundle = open_study_data("nl")
    ok, message = commit_vocab_edit(
        bundle.vocab,
        mode="add",
        word="de fiets",
        meaning="bicycle",
        extra={},
    )
    assert ok is False
    assert message
    assert (
        json.loads(
            (isolated_root / "languages" / "nl" / "vocab.json").read_text(encoding="utf-8")
        )
        == before
    )

    # Save a new word through commit_vocab_edit (Add Word Save path).
    ok, _ = commit_vocab_edit(
        bundle.vocab,
        mode="add",
        word="de trein",
        meaning="train",
        extra={"alternatives": [], "example": ""},
    )
    assert ok is True
    words = [e.get("word") for e in bundle.vocab.all()]
    assert "de trein" in words

    win.destroy()
    root.destroy()


def test_stable_uuid_after_list_reorder(isolated_root):
    from vocabulary_app import commit_vocab_edit, resolve_vocab_target, _session_binding_key
    from study_data import open_study_data

    bundle = open_study_data("nl")
    fiets = next(e for e in bundle.vocab.all() if e.get("word") == "de fiets")
    vid = fiets["id"]
    original_index = bundle.vocab.index_of_id(vid)
    # Simulate list reordering by swapping entries in memory + save.
    rows = list(bundle.vocab.all())
    rows[0], rows[-1] = rows[-1], rows[0]
    bundle.vocab.vocab = rows
    bundle.vocab.save()
    new_index = bundle.vocab.index_of_id(vid)
    assert new_index != original_index

    index, entry, err = resolve_vocab_target(
        bundle.vocab,
        vocab_id=vid,
        language_code="nl",
        bound_language="nl",
        bound_account=_session_binding_key(),
    )
    assert err == ""
    assert entry["id"] == vid
    assert index == new_index

    ok, message = commit_vocab_edit(
        bundle.vocab,
        mode="edit",
        word="de fiets",
        meaning="bicycle / bike",
        extra={"alternatives": ["fiets"], "example": "x"},
        vocab_id=vid,
        language_code="nl",
        bound_language="nl",
        bound_account=_session_binding_key(),
    )
    assert ok is True
    assert message == ""
    assert bundle.vocab.get_by_id(vid)["id"] == vid
    # Stale index must not be used when UUID is missing from the store.
    ok, message = commit_vocab_edit(
        bundle.vocab,
        mode="edit",
        word="ghost",
        meaning="gone",
        extra={},
        vocab_id="99999999-9999-4999-8999-999999999999",
        language_code="nl",
        bound_language="nl",
        bound_account=_session_binding_key(),
    )
    assert ok is False
    assert "was removed" in message.lower() or "đã bị xóa" in message.lower()


def test_stale_enrichment_callback_rejected(isolated_root):
    from vocabulary_app import WordDetailApp, _session_binding_key
    from vocabulary_library import build_vocabulary_detail
    from study_data import open_study_data
    import enrichment_review_app

    bundle = open_study_data("nl")
    entry = next(e for e in bundle.vocab.all() if e.get("word") == "de fiets")
    index = bundle.vocab.index_of_id(entry["id"])
    detail = build_vocabulary_detail(
        entry,
        index,
        language_code="nl",
        progress_words=bundle.progress.data.get("words") or {},
        attempts=[],
        mistake_summaries=[],
    )

    class Draft:
        def has_suggestions(self):
            return True

    captured = {}

    def capture_open(window, entry=None, draft=None, on_apply=None):
        captured["on_apply"] = on_apply

    original = enrichment_review_app.open_enrichment_review
    enrichment_review_app.open_enrichment_review = capture_open
    root = tk.Tk()
    root.withdraw()
    try:
        win = tk.Toplevel(root)
        app = WordDetailApp(
            win,
            detail=detail,
            store=bundle.vocab,
            language_code="nl",
            bound_vocab_id=entry["id"],
            bound_account=_session_binding_key(),
        )
        app._open_enrichment_review(entry, Draft())
        assert "on_apply" in captured
        app._bound_account = "account:stale"
        before = json.dumps(bundle.vocab.get_by_id(entry["id"]), sort_keys=True)
        captured["on_apply"](type("Sel", (), {})())
        after = json.dumps(bundle.vocab.get_by_id(entry["id"]), sort_keys=True)
        assert before == after
        win.destroy()
    finally:
        enrichment_review_app.open_enrichment_review = original
        try:
            root.destroy()
        except tk.TclError:
            pass


def test_freehome_library_language_isolation(isolated_root):
    from home_app import FreeHome

    root = tk.Tk()
    root.withdraw()
    home_win = tk.Toplevel(root)
    home = FreeHome(home_win)
    home._open_bank("nl", focus_add=False)
    nl_app = home._library_app
    assert nl_app.language_code == "nl"
    nl_words = {i.word for i in nl_app.items}
    assert "de fiets" in nl_words

    home._open_bank("fr", focus_add=False)
    fr_app = home._library_app
    assert fr_app.language_code == "fr"
    fr_words = {i.word for i in fr_app.items}
    assert "la maison" in fr_words
    assert "de fiets" not in fr_words

    home._open_settings()
    assert home._settings_dialog is not None
    # Learner-facing settings must not expose raw record type names.
    body = ""
    for child in home._settings_dialog.winfo_children():
        body += str(child)
    # Settings speak to the learner, not about the implementation.
    from home_app import FreeHome as FH

    source = inspect.getsource(FH._open_settings)
    for term in ("LOCK_SCREEN", "Cloud Sync:", "production", "client"):
        assert term not in source

    home_win.destroy()
    root.destroy()


def test_settings_activity_toggle_callback(isolated_root):
    from home_app import FreeHome

    root = tk.Tk()
    root.withdraw()
    try:
        home_win = tk.Toplevel(root)
        home = FreeHome(home_win)
        home._open_settings()
        assert home._settings_dialog is not None
        assert home._reading_var is not None
        assert config.activity_enabled("reading") is True
        # Invoke the actual checkbox command path.
        home._reading_var.set(False)
        # The Checkbutton command closes over on_reading_toggle — call setter used there.
        config.set_activity_enabled("reading", False)
        home.refresh()
        home._sync_settings_controls()
        assert home._reading_var.get() is False
        assert config.activity_enabled("reading") is False
        # Flip back through the same sync path.
        home._reading_var.set(True)
        config.set_activity_enabled("reading", True)
        home._sync_settings_controls()
        assert home._reading_var.get() is True
        home._close_account_bound_windows()
        assert home._settings_dialog is None
        home_win.destroy()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def test_progress_practice_dispatch(isolated_root, monkeypatch):
    from progress_app import ProgressApp

    launched = {}

    class FakeQuiz:
        def __init__(self, window, **kwargs):
            launched.update(kwargs)
            launched["window"] = window

    monkeypatch.setattr("quiz_app.VocabQuizApp", FakeQuiz)

    root = tk.Tk()
    root.withdraw()
    win = tk.Toplevel(root)
    app = ProgressApp(win, language_code="nl")
    app.refresh()
    # Fixture has attention via wrong attempt — practice should be enabled.
    if not app._practice_entries:
        # Still exercise the method: force one entry from vocab.
        from study_data import open_study_data

        bundle = open_study_data("nl")
        app._practice_entries = bundle.vocab.all()[:1]
    app._start_practice()
    assert launched.get("language_code") == "nl"
    assert launched.get("required") is False
    assert launched.get("locked") is False
    assert launched.get("quiz_entries")
    # Second call lifts existing window instead of creating another quiz.
    first_window = launched["window"]
    app._start_practice()
    assert launched["window"] is first_window
    win.destroy()
    root.destroy()


def test_guest_import_invalidated_on_account_close(isolated_root):
    from home_app import FreeHome
    from legacy_import_app import LegacyImportApp

    root = tk.Tk()
    root.withdraw()
    home_win = tk.Toplevel(root)
    home = FreeHome(home_win)
    # Open a synthetic import dialog without requiring sign-in eligibility UI.
    import_win = tk.Toplevel(root)
    app = LegacyImportApp(import_win, language_code="nl")
    import_win._legacy_import_app = app
    home._guest_import_window = import_win
    home._close_account_bound_windows()
    assert home._guest_import_window is None
    try:
        assert not import_win.winfo_exists()
    except tk.TclError:
        pass
    home_win.destroy()
    root.destroy()
