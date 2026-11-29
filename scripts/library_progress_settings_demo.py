"""Phase 19.6 Library / Progress / Settings visual demonstration.

Isolated synthetic root only:

    set LG_DATA_DIR=D:\\EnglishApp\\.local\\19d6-preview
    set LG_ADAPTIVE_STUDY=1
    set LOCK_SCREEN=0
    python scripts/library_progress_settings_demo.py

No production AppData. No live AI. Guest synthetic data only.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(r"D:\EnglishApp\.local\19d6-preview")
SHOTS = ROOT / "screenshots"
EVIDENCE = ROOT / "library-progress-settings-evidence.json"

APP_DIR = Path(__file__).resolve().parents[1] / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

FIETS = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
HUIS = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
BOEK = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
WATER = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"
LANG = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"
EMPTY_LANG = "nl-empty"  # not used as folder; empty state via temporary wipe


def _env_prepare() -> None:
    os.environ["LG_DATA_DIR"] = str(ROOT)
    os.environ["LG_ADAPTIVE_STUDY"] = "1"
    os.environ["LOCK_SCREEN"] = "0"
    os.environ.pop("ACCOUNT_SERVER_URL", None)
    os.environ.pop("ACCOUNT_TOKEN", None)
    os.environ.pop("OPENAI_API_KEY", None)


def _utc(days_ago: int = 0, hour: int = 12) -> str:
    dt = datetime.now(timezone.utc) - timedelta(days=days_ago)
    dt = dt.replace(hour=hour, minute=10, second=0, microsecond=0)
    return dt.isoformat().replace("+00:00", "Z")


def _wipe_and_seed() -> None:
    if ROOT.resolve() != Path(r"D:\EnglishApp\.local\19d6-preview").resolve():
        raise SystemExit(f"refusing to wipe unexpected root: {ROOT}")
    if ROOT.exists():
        shutil.rmtree(ROOT)
    ROOT.mkdir(parents=True)
    SHOTS.mkdir(parents=True)

    settings = {
        "native": "en",
        "language": "nl",
        "study_languages": ["nl"],
        "activities": {"reading": True, "listening": False},
        "ui_language": "en",
    }
    (ROOT / "settings.json").write_text(
        json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lang = ROOT / "languages" / "nl"
    lang.mkdir(parents=True)
    entries = [
        {
            "id": FIETS,
            "word": "de fiets",
            "meaning": "bicycle",
            "example": "Ik ga met de fiets naar school.",
            "alternatives": ["fiets"],
        },
        {
            "id": HUIS,
            "word": "het huis",
            "meaning": "house",
            "example": "Het huis is groot.",
        },
        {
            "id": BOEK,
            "word": "het boek",
            "meaning": "book",
        },
        {
            "id": WATER,
            "word": "het water",
            "meaning": "water",
        },
        {
            "id": LANG,
            "word": "de verantwoordelijkheid",
            "meaning": "responsibility; the duty of taking care of something important",
            "example": "Verantwoordelijkheid nemen is moeilijk.",
        },
    ]
    (lang / "vocab.json").write_text(
        json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    due_past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    due_future = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    progress = {
        "words": {
            FIETS: {
                "seen": 4,
                "correct": 2,
                "wrong": 2,
                "streak": 0,
                "due_at": due_past,
                "interval_days": 1,
            },
            HUIS: {
                "seen": 3,
                "correct": 3,
                "wrong": 0,
                "streak": 3,
                "due_at": due_future,
                "interval_days": 4,
            },
            BOEK: {
                "seen": 0,
                "correct": 0,
                "wrong": 0,
                "streak": 0,
            },
            WATER: {
                "seen": 2,
                "correct": 1,
                "wrong": 1,
                "streak": 0,
                "due_at": due_past,
                "interval_days": 1,
            },
            # LANG left without progress → New
        }
    }
    (lang / "progress.json").write_text(
        json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    attempts = [
        {
            "timestamp": _utc(0, 9),
            "language_code": "nl",
            "word": "de fiets",
            "user_answer": "bike",
            "expected_answer": "bicycle",
            "correct": False,
            "verdict": "wrong",
            "hint_used": False,
            "prompt": "bicycle",
            "vocab_id": FIETS,
        },
        {
            "timestamp": _utc(0, 10),
            "language_code": "nl",
            "word": "de fiets",
            "user_answer": "bicycle",
            "expected_answer": "bicycle",
            "correct": True,
            "verdict": "exact",
            "hint_used": False,
            "prompt": "bicycle",
            "vocab_id": FIETS,
        },
        {
            "timestamp": _utc(1, 14),
            "language_code": "nl",
            "word": "het water",
            "user_answer": "H2O",
            "expected_answer": "water",
            "correct": False,
            "verdict": "near",
            "hint_used": False,
            "prompt": "water",
            "vocab_id": WATER,
        },
        {
            "timestamp": _utc(2, 11),
            "language_code": "nl",
            "word": "het huis",
            "user_answer": "house",
            "expected_answer": "house",
            "correct": True,
            "verdict": "exact",
            "hint_used": False,
            "prompt": "house",
            "vocab_id": HUIS,
        },
        {
            "timestamp": _utc(3, 16),
            "language_code": "nl",
            "word": "het water",
            "user_answer": "water",
            "expected_answer": "water",
            "correct": True,
            "verdict": "exact",
            "hint_used": True,
            "prompt": "water",
            "vocab_id": WATER,
        },
    ]
    (lang / "attempts.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in attempts) + "\n",
        encoding="utf-8",
    )


def _seed_sentence_skill() -> None:
    from adaptive_study import capture_identity, open_sentence_skill_store
    from sentence_skill_record import (
        EVIDENCE_PROVISIONAL_AI,
        EVIDENCE_REVIEWED,
        OUTCOME_PROVISIONAL_ACCEPT,
        OUTCOME_REVIEWED_CORRECT,
        SOURCE_LOCAL,
        SOURCE_AI,
        build_sentence_skill_record,
    )

    identity = capture_identity("nl", account_generation=0)
    store = open_sentence_skill_store(identity)
    try:
        rows = [
            build_sentence_skill_record(
                session_id=str(uuid.uuid4()),
                exercise_instance_id=str(uuid.uuid4()),
                submission_id=str(uuid.uuid4()),
                exercise_id="nl.a1.fill.1",
                family_id="nl.a1.present",
                content_version="demo-1",
                study_language="nl",
                cefr_level="A1",
                exercise_kind="fill_blank",
                support_level=1,
                outcome=OUTCOME_REVIEWED_CORRECT,
                grading_source=SOURCE_LOCAL,
                error_classification="none",
                evidence_status=EVIDENCE_REVIEWED,
                grammar_skill_refs=("nl.present.simple",),
            ),
            build_sentence_skill_record(
                session_id=str(uuid.uuid4()),
                exercise_instance_id=str(uuid.uuid4()),
                submission_id=str(uuid.uuid4()),
                exercise_id="nl.a1.bank.1",
                family_id="nl.a1.present",
                content_version="demo-1",
                study_language="nl",
                cefr_level="A1",
                exercise_kind="word_bank",
                support_level=0,
                outcome=OUTCOME_REVIEWED_CORRECT,
                grading_source=SOURCE_LOCAL,
                error_classification="none",
                evidence_status=EVIDENCE_REVIEWED,
            ),
            build_sentence_skill_record(
                session_id=str(uuid.uuid4()),
                exercise_instance_id=str(uuid.uuid4()),
                submission_id=str(uuid.uuid4()),
                exercise_id="nl.a1.free.1",
                family_id="nl.a1.present",
                content_version="demo-1",
                study_language="nl",
                cefr_level="A1",
                exercise_kind="independent_writing",
                support_level=3,
                outcome=OUTCOME_PROVISIONAL_ACCEPT,
                grading_source=SOURCE_AI,
                error_classification="none",
                evidence_status=EVIDENCE_PROVISIONAL_AI,
            ),
        ]
        for row in rows:
            store.append(row)
    finally:
        store.close()


def _reload_config() -> None:
    import config

    config.SETTINGS_FILE = str(ROOT / "settings.json")
    config.reload()
    config.LOCK_SCREEN = False


def grab(window, path: Path) -> None:
    window.update_idletasks()
    window.update()
    try:
        window.lift()
        window.attributes("-topmost", True)
        window.focus_force()
    except Exception:
        pass
    window.update()
    time.sleep(0.2)
    from PIL import ImageGrab

    image = ImageGrab.grab(window=window.winfo_id())
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)
    print(f"shot {path.name} {image.size[0]}x{image.size[1]}")


def _pump(window, ms: int = 80) -> None:
    window.update_idletasks()
    window.update()
    time.sleep(ms / 1000.0)
    window.update()


def main() -> int:
    _env_prepare()
    _wipe_and_seed()
    _reload_config()
    _seed_sentence_skill()

    import tkinter as tk
    import config
    from home_app import FreeHome
    from vocabulary_app import VocabularyLibraryApp, WordDetailApp
    from progress_app import ProgressApp
    from voice_settings_app import VoiceSettingsApp
    from vocabulary_library import FILTER_DUE, FILTER_NEW, filter_vocabulary_items

    evidence = {
        "phase": "19.6",
        "root": str(ROOT),
        "screenshots": [],
        "notes": [],
    }

    root = tk.Tk()
    root.withdraw()
    home_win = tk.Toplevel(root)
    home = FreeHome(home_win)
    _pump(home_win, 120)
    grab(home_win, SHOTS / "01-home-navigation.png")
    evidence["screenshots"].append("01-home-navigation.png")

    # --- Words populated ---
    home._open_bank("nl", focus_add=False)
    _pump(home_win, 150)
    lib = home._library_app
    assert lib is not None
    grab(lib.window, SHOTS / "02-words-populated.png")
    evidence["screenshots"].append("02-words-populated.png")

    # Search
    lib.search_var.set("fiets")
    _pump(lib.window, 80)
    grab(lib.window, SHOTS / "03-words-search.png")
    evidence["screenshots"].append("03-words-search.png")

    # Filter To review
    lib.search_var.set("")
    lib.filter_var.set(lib._filter_labels[FILTER_DUE])
    lib._apply_filters()
    _pump(lib.window, 80)
    grab(lib.window, SHOTS / "04-words-filter-to-review.png")
    evidence["screenshots"].append("04-words-filter-to-review.png")
    evidence["notes"].append(
        f"to_review_visible={len(lib.visible)} new_total="
        f"{len(filter_vocabulary_items(lib.items, filter_key=FILTER_NEW))}"
    )

    # Empty library state (temporary)
    lib.filter_var.set(lib._filter_labels["all"] if "all" in lib._filter_labels else list(lib._filter_labels.values())[0])
    from vocabulary_library import FILTER_ALL

    lib.filter_var.set(lib._filter_labels[FILTER_ALL])
    original_items = list(lib.items)
    lib.items = []
    lib._apply_filters()
    _pump(lib.window, 60)
    grab(lib.window, SHOTS / "05-words-empty-library.png")
    evidence["screenshots"].append("05-words-empty-library.png")
    lib.items = original_items
    lib._apply_filters()

    # Add Word collapsed / expanded
    before_tops = set(root.winfo_children())
    lib._add_word_dialog()
    _pump(lib.window, 100)
    add_dialog = None
    for w in root.winfo_children():
        if w in before_tops:
            continue
        if not isinstance(w, tk.Toplevel):
            continue
        try:
            title = w.title()
        except tk.TclError:
            continue
        if "Add" in title or "Thêm" in title:
            add_dialog = w
            break
    if add_dialog is None:
        # Toplevel may be owned under the library window
        for w in lib.window.winfo_children():
            if isinstance(w, tk.Toplevel):
                add_dialog = w
                break
    assert add_dialog is not None, "Add Word dialog did not open"
    grab(add_dialog, SHOTS / "06-add-word-collapsed.png")
    evidence["screenshots"].append("06-add-word-collapsed.png")

    def _find_more_button(widget):
        try:
            children = widget.winfo_children()
        except tk.TclError:
            return None
        for child in children:
            text = ""
            try:
                text = str(child.cget("text"))
            except (tk.TclError, ValueError, TypeError):
                text = ""
            if "More details" in text or "Thêm chi tiết" in text:
                return child
            found = _find_more_button(child)
            if found is not None:
                return found
        return None

    more = _find_more_button(add_dialog)
    if more is not None:
        more.invoke()
        _pump(add_dialog, 80)
    grab(add_dialog, SHOTS / "07-add-word-expanded.png")
    evidence["screenshots"].append("07-add-word-expanded.png")
    try:
        add_dialog.destroy()
    except tk.TclError:
        pass

    # Word Detail
    fiets = next(i for i in lib.items if i.word == "de fiets")
    lib._open_detail(fiets.store_index)
    _pump(lib.window, 120)
    detail_win = lib.detail_window
    grab(detail_win, SHOTS / "08-word-detail.png")
    evidence["screenshots"].append("08-word-detail.png")
    try:
        detail_win.destroy()
    except tk.TclError:
        pass

    # Longer content / minimum size
    try:
        lib.window.geometry("520x420")
    except tk.TclError:
        pass
    lib.filter_var.set(lib._filter_labels[FILTER_ALL])
    lib._apply_filters()
    _pump(lib.window, 60)
    grab(lib.window, SHOTS / "09-words-min-size-long-content.png")
    evidence["screenshots"].append("09-words-min-size-long-content.png")

    # --- You / Progress ---
    home._show_progress("nl")
    _pump(home_win, 150)
    prog_win = home.progress_window
    grab(prog_win, SHOTS / "10-you-progress-populated.png")
    evidence["screenshots"].append("10-you-progress-populated.png")

    # Empty progress (fresh language view by temporarily wiping attempts display)
    # Capture honest empty via a second ProgressApp on empty synthetic subset.
    empty_root = ROOT / "_empty_view"
    # Soft empty: destroy and reopen Progress with monkeypatched empty snapshot.
    from learning_progress import LearningProgressSnapshot
    from progress_viewmodel import build_progress_view_model
    import progress_app as progress_mod

    empty_snap = LearningProgressSnapshot(
        language_code="nl",
        vocab_total=0,
        practiced_word_count=0,
        new_word_count=0,
        due_review_count=0,
        future_review_count=0,
        attention_word_count=0,
        total_attempt_count=0,
        mastery_attempt_count=0,
        non_mastery_attempt_count=0,
        mastery_attempt_rate=None,
        recent_days=(),
        recent_attempts=(),
    )
    original_load = progress_mod.load_learning_progress

    def _empty_load(_code):
        return empty_snap

    progress_mod.load_learning_progress = _empty_load
    try:
        if prog_win is not None and prog_win.winfo_exists():
            prog_win.destroy()
        home._show_progress("nl")
        _pump(home_win, 120)
        grab(home.progress_window, SHOTS / "11-you-progress-empty.png")
        evidence["screenshots"].append("11-you-progress-empty.png")
    finally:
        progress_mod.load_learning_progress = original_load
        if home.progress_window is not None:
            try:
                home.progress_window.destroy()
            except tk.TclError:
                pass
        home._show_progress("nl")
        _pump(home_win, 120)
        grab(home.progress_window, SHOTS / "12-sentence-practice-summary.png")
        evidence["screenshots"].append("12-sentence-practice-summary.png")

    # --- Settings ---
    home._open_settings()
    _pump(home_win, 150)
    settings = home._settings_dialog
    grab(settings, SHOTS / "13-settings-sections.png")
    evidence["screenshots"].append("13-settings-sections.png")

    # Vietnamese UI pass on settings title area
    config.set_native("vi")
    home.refresh()
    try:
        settings.destroy()
    except tk.TclError:
        pass
    home._settings_dialog = None
    home._open_settings()
    _pump(home_win, 120)
    grab(home._settings_dialog, SHOTS / "14-settings-vietnamese.png")
    evidence["screenshots"].append("14-settings-vietnamese.png")
    config.set_native("en")

    # Voice unavailable (open voice settings; synthetic env may lack Dutch TTS)
    voice_win = tk.Toplevel(root)
    VoiceSettingsApp(voice_win)
    _pump(voice_win, 200)
    grab(voice_win, SHOTS / "15-voice-settings.png")
    evidence["screenshots"].append("15-voice-settings.png")
    try:
        voice_win.destroy()
    except tk.TclError:
        pass

    # Language-safe library reuse check (same session)
    home._open_bank("nl", focus_add=False)
    first_id = id(home._library_app)
    home._open_bank("nl", focus_add=False)
    same_id = id(home._library_app)
    evidence["notes"].append(f"library_reuse_same_language={first_id == same_id}")

    EVIDENCE.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(evidence, indent=2))

    try:
        root.destroy()
    except tk.TclError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
