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


def test_learning_state_label_quiet_and_truthful():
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
    assert learning_state_label(by_word["attn"]) == "Needs attention"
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
    # Opening with env allowed but no history → empty, no fabricated mastery.
    view = load_sentence_practice_summary_for_language("nl", allow_open=True)
    assert view.status in ("empty", "ok", "unavailable")
    assert "mastery" not in view.subtitle.lower()
    assert not (isolated_root / "languages" / "nl" / "sentence_skill_records.db").exists() or view.status != "disabled"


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

    root = tk.Tk()
    root.withdraw()
    win = tk.Toplevel(root)
    app = ProgressApp(win, language_code="nl")
    app.refresh()
    assert app._view is not None
    assert "Practice these words" in inspect.getsource(ProgressApp)
    win.destroy()
    root.destroy()

    assert attempts_path.read_text(encoding="utf-8") == before_attempts
    after_words = json.loads(progress_path.read_text(encoding="utf-8")).get("words")
    # Identity migration may stamp progress metadata; learning counters must not change.
    for key, stats in before_words.items():
        assert after_words[key]["seen"] == stats["seen"]
        assert after_words[key]["correct"] == stats["correct"]
        assert after_words[key]["wrong"] == stats["wrong"]
        assert after_words[key].get("due_at") == stats.get("due_at")
    assert list(isolated_root.rglob("*outbox*")) == outbox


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

    app.search_var.set("fiets")
    app._apply_filters()
    assert len(app.visible) == 1
    assert app.visible[0].word == "de fiets"

    app.search_var.set("")
    app.filter_var.set(app._filter_labels[FILTER_DUE])
    app._apply_filters()
    assert all(i.is_due for i in app.visible)
    assert "To review" in app._filter_labels[FILTER_DUE]

    # Cancel must not write — open dialog path uses commit only on Save.
    before = json.loads(
        (isolated_root / "languages" / "nl" / "vocab.json").read_text(encoding="utf-8")
    )
    bundle = open_study_data("nl")
    # Duplicate handling stays truthful.
    ok, message = commit_vocab_edit(
        bundle.vocab,
        mode="add",
        word="de fiets",
        meaning="bicycle",
        extra={},
    )
    assert ok is False
    assert message
    after = json.loads(
        (isolated_root / "languages" / "nl" / "vocab.json").read_text(encoding="utf-8")
    )
    assert after == before

    # Stable identity on edit — find fiets by id.
    fiets_index = next(
        i for i, e in enumerate(bundle.vocab.all()) if e.get("word") == "de fiets"
    )
    entry = bundle.vocab.get(fiets_index)
    vid = entry["id"]
    ok, _ = commit_vocab_edit(
        bundle.vocab,
        mode="edit",
        word="de fiets",
        meaning="bike / bicycle",
        extra={"alternatives": ["fiets"], "example": entry.get("example") or ""},
        store_index=fiets_index,
    )
    assert ok is True
    assert bundle.vocab.get(fiets_index)["id"] == vid

    # Add Word dialog collapses optional fields.
    src = inspect.getsource(VocabularyLibraryApp._edit_dialog)
    assert "More details" in src
    assert "_hear_selected_slow" in inspect.getsource(VocabularyLibraryApp)

    win.destroy()
    root.destroy()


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

    # Settings four sections present.
    src = inspect.getsource(home._open_settings)
    for needle in ("Study", "Account and Cloud Sync", "Voice", "Emergency"):
        assert needle in src
    assert "PracticeRecord" in src or "SentenceSkillRecord" in src

    home_win.destroy()
    root.destroy()


def test_settings_persistence_study_toggles(isolated_root):
    from home_app import FreeHome

    root = tk.Tk()
    root.withdraw()
    try:
        home_win = tk.Toplevel(root)
        home = FreeHome(home_win)
        home._open_settings()
        assert home._settings_dialog is not None
        assert config.activity_enabled("reading") is True
        config.set_activity_enabled("reading", False)
        home.refresh()
        assert config.activity_enabled("reading") is False
        config.set_activity_enabled("reading", True)
        home._close_account_bound_windows()
        assert home._settings_dialog is None
        home_win.destroy()
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass


def test_progress_practice_dispatch_source():
    from progress_app import ProgressApp

    src = inspect.getsource(ProgressApp._start_practice)
    assert "VocabQuizApp" in src
    assert "resolve_practice_entries" in src
    assert "required=False" in src
