"""The fox reminds. It must not steal the keyboard, touch progress, or trap the learner."""

from __future__ import annotations

import os
import random
import sys
import tkinter as tk
from datetime import date

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))

import config
import fox_companion
import fox_reminder
import fox_window
import main
import study_data
import tray_icon
import windows_desktop

WORDS = [
    {"id": f"id-{word}", "word": word, "meaning": meaning}
    for word, meaning in (
        ("de fiets", "xe đạp"),
        ("het huis", "ngôi nhà"),
        ("het weer", "thời tiết"),
        ("samen", "cùng nhau"),
        ("altijd", "luôn luôn"),
        ("de winkel", "cửa hàng"),
        ("begrijpen", "hiểu"),
        ("één", "một"),
    )
]


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "_settings_path", lambda: str(tmp_path / "settings.json"))


@pytest.fixture
def root():
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    yield window
    try:
        window.destroy()
    except tk.TclError:
        pass


def _visit(word="de fiets", ask=False):
    entry = next(e for e in WORDS if e["word"] == word)
    return fox_reminder.Visit(entry["word"], entry["meaning"], ask, entry, "nl")


# ---------- words ----------


def test_every_word_has_the_same_chance():
    bag = fox_reminder.Bag(random.Random(1))
    seen = [bag.draw(WORDS, "nl").word for _ in range(4000)]
    for entry in WORDS:
        assert 400 < seen.count(entry["word"]) < 600


def test_the_last_five_words_stay_away():
    bag = fox_reminder.Bag(random.Random(2))
    seen = [bag.draw(WORDS, "nl").word for _ in range(200)]
    for i in range(len(seen) - 5):
        assert len(set(seen[i : i + 6])) == 6


@pytest.mark.parametrize("count", [1, 2, 3])
def test_a_short_list_still_works(count):
    bag = fox_reminder.Bag(random.Random(3))
    seen = [bag.draw(WORDS[:count], "nl").word for _ in range(20)]
    assert set(seen) == {e["word"] for e in WORDS[:count]}
    if count > 1:
        assert all(a != b for a, b in zip(seen, seen[1:]))


def test_words_without_a_meaning_are_left_out():
    bag = fox_reminder.Bag()
    assert bag.draw([], "nl") is None
    assert bag.draw([{"word": "leeg", "meaning": ""}], "nl") is None
    assert bag.draw([{"word": "leeg"}, WORDS[0]], "nl").word == "de fiets"


def test_one_visit_in_three_asks():
    bag = fox_reminder.Bag(random.Random(4))
    asked = sum(bag.draw(WORDS, "nl").ask for _ in range(3000))
    assert 900 < asked < 1100


def test_answers_are_checked_like_the_quiz():
    assert _visit("de fiets").accepts("de fiets")
    assert _visit("de fiets").accepts(" Fiets ")
    assert _visit("één").accepts("een")
    assert _visit("begrijpen").accepts("begripen")
    assert not _visit("de fiets").accepts("huis")
    assert not _visit("de fiets").accepts("")


# ---------- choices ----------


def test_defaults_and_choices():
    # Owner decision 2026-12-24: off until the learner says yes, then every 30 minutes.
    assert fox_reminder.read_settings() == fox_reminder.FoxSettings(False, 30, unanswered=True)
    fox_reminder.set_enabled(True)
    assert fox_reminder.read_settings() == fox_reminder.FoxSettings(True, 30)
    fox_reminder.set_minutes(fox_reminder.MANY)
    fox_reminder.set_enabled(False)
    assert fox_reminder.read_settings() == fox_reminder.FoxSettings(False, 15, False)
    with pytest.raises(ValueError):
        fox_reminder.set_minutes(1)


def test_rest_ends_at_midnight():
    fox_reminder.rest_today(date(2026, 12, 24))
    assert fox_reminder.read_settings(date(2026, 12, 24)).resting
    assert not fox_reminder.read_settings(date(2026, 12, 25)).resting


def test_damaged_settings_fall_back():
    with config.edit_settings() as payload:
        payload[fox_reminder.SETTINGS_KEY] = {"enabled": "?", "minutes": "x", "rest_day": 3}
    # An unclear answer is not a yes, and is not asked about again.
    assert fox_reminder.read_settings() == fox_reminder.FoxSettings()


def test_the_delay_is_around_the_choice():
    delays = [fox_reminder.delay_seconds(30) for _ in range(200)]
    assert min(delays) >= 21 * 60 and max(delays) <= 39 * 60


# ---------- the ride ----------


class _Clock:
    now = 100.0

    def __call__(self):
        return self.now


def _ride(root, visit, monkeypatch, *, held=False):
    monkeypatch.setattr(fox_window.FoxVisit, "_held", lambda self: held)
    clock, done = _Clock(), []
    fox = fox_window.FoxVisit(
        root, visit, on_done=lambda: done.append(True), on_menu=lambda x, y: None, clock=clock
    )
    return fox, clock, done


def _pass(root, fox, clock, seconds):
    for _ in range(int(seconds / 0.05)):
        if fox.phase == "done":
            return
        clock.now += 0.05
        fox.window.after_cancel(fox._job)
        fox._tick()


def test_it_rides_in_waits_and_rides_out(root, monkeypatch):
    fox, clock, done = _ride(root, _visit(), monkeypatch)
    assert fox.phase == "in"
    _pass(root, fox, clock, 4)
    assert fox.phase == "stop"
    _pass(root, fox, clock, 5)
    assert fox.phase == "out" and not done
    _pass(root, fox, clock, 5)
    assert fox.phase == "done" and done == [True]


def test_nobody_answers(root, monkeypatch):
    fox, clock, _done = _ride(root, _visit(ask=True), monkeypatch)
    _pass(root, fox, clock, 18)
    assert fox.phase == "stop"
    _pass(root, fox, clock, 8)
    assert fox.phase in ("out", "done")


def test_a_pointer_left_on_the_card_does_not_hold_it_for_ever(root, monkeypatch):
    fox, clock, _done = _ride(root, _visit(), monkeypatch, held=True)
    _pass(root, fox, clock, 40)
    assert fox.phase == "stop"
    _pass(root, fox, clock, 40)
    assert fox.phase == "done"


@pytest.mark.parametrize("answer, right", [("fiets", True), ("huis", False)])
def test_an_answer_shows_the_word_and_ends_the_visit(root, monkeypatch, answer, right):
    fox, clock, done = _ride(root, _visit(ask=True), monkeypatch)
    _pass(root, fox, clock, 4)
    fox._submit()
    assert fox.phase == "stop"  # the hint in the box is not an answer
    fox._clear_hint()
    fox._entry.insert(0, answer)
    fox._submit()
    assert fox.phase == "result" and fox._entry is None
    assert fox._jumping is right
    _pass(root, fox, clock, 12)
    assert done == [True]


def test_without_animations_it_stands_and_goes(root, monkeypatch):
    monkeypatch.setattr(fox_window.street_scene, "motion_allowed", lambda: False)
    fox, clock, done = _ride(root, _visit(), monkeypatch)
    assert fox.phase == "stop"
    _pass(root, fox, clock, 6)
    assert done == [True]


# ---------- the companion ----------


class _Icon:
    def __init__(self):
        self.removed = False

    def remove(self):
        self.removed = True

    def take_foreground(self):
        pass


class _Home:
    refreshed = 0

    def refresh(self):
        self.refreshed += 1


@pytest.fixture
def icon(monkeypatch):
    made = _Icon()
    monkeypatch.setattr(tray_icon, "add", lambda *args: made)
    return made


@pytest.fixture
def companion(root, icon, monkeypatch):
    class Bundle:
        class vocab:
            all = staticmethod(lambda: WORDS)

    monkeypatch.setattr(study_data, "open_study_data", lambda code=None: Bundle)
    monkeypatch.setattr(windows_desktop, "idle_seconds", lambda: 0.0)
    monkeypatch.setattr(windows_desktop, "may_interrupt", lambda: True)
    monkeypatch.setattr(fox_companion.FoxCompanion, "_in_app", lambda self: False)
    root._free_home = _Home()
    fox_reminder.set_enabled(True)
    fox_companion.start(root, root.destroy)
    return root._fox_companion


def test_it_comes_when_nothing_is_in_the_way(companion):
    companion._due()
    assert companion._visit is not None and companion._timer is not None
    companion._send_away()
    assert companion._visit is None


@pytest.mark.parametrize("reason", ["full screen", "away", "in the app", "study page", "resting"])
def test_it_stays_away(companion, root, monkeypatch, reason):
    if reason == "full screen":
        monkeypatch.setattr(windows_desktop, "may_interrupt", lambda: False)
    elif reason == "away":
        monkeypatch.setattr(windows_desktop, "idle_seconds", lambda: 301.0)
    elif reason == "in the app":
        monkeypatch.setattr(fox_companion.FoxCompanion, "_in_app", lambda self: True)
    elif reason == "study page":
        root._free_home = None
    else:
        fox_reminder.rest_today()
    companion._due()
    assert companion._visit is None
    assert companion._timer is not None  # the next one is planned


def test_it_leaves_when_a_full_screen_app_starts(companion, monkeypatch):
    assert companion.call()
    monkeypatch.setattr(windows_desktop, "may_interrupt", lambda: False)
    companion._watch()
    assert companion._visit is None


def test_closing_hides_the_window_and_opening_brings_it_back(companion, root):
    dialog = tk.Toplevel(root)
    fox_companion.close_window(root)
    assert root.state() == "withdrawn" and not dialog.winfo_exists()
    fox_companion.show_hidden(root)
    assert root.state() == "normal" and root._free_home.refreshed == 1


def test_closing_ends_the_app_when_the_fox_is_off(companion, root, icon):
    fox_reminder.set_enabled(False)
    fox_companion.settings_changed(root)
    assert icon.removed and companion._timer is None
    fox_companion.close_window(root)
    with pytest.raises(tk.TclError):
        root.winfo_exists()


def test_closing_ends_the_app_when_there_is_no_icon(root, monkeypatch):
    monkeypatch.setattr(tray_icon, "add", lambda *args: None)
    fox_reminder.set_enabled(True)
    fox_companion.start(root, root.destroy)
    fox_companion.close_window(root)
    with pytest.raises(tk.TclError):
        root.winfo_exists()


def test_a_locked_session_has_no_way_out_through_the_icon(companion, root, monkeypatch):
    import updater

    quits = []
    companion._quit_app = lambda: quits.append(True)
    monkeypatch.setattr(updater, "session_locked", lambda window: True)
    monkeypatch.setattr(tk, "Menu", lambda *a, **k: pytest.fail("no menu while locked"))
    companion.open_menu(0, 0)
    companion._quit()
    assert not quits


def test_a_hidden_window_stays_hidden_when_a_page_is_drawn(root):
    import ui_common

    root.withdraw()
    ui_common.reset_window(root)
    assert root.state() == "withdrawn"


def test_quitting_from_study_saves(companion, root, monkeypatch):
    """The real quit action goes through StudyMaster when a study page is open."""
    ended = []
    root._free_home = None
    root._study_master = type("S", (), {"_force_emergency_terminate": lambda s: ended.append(1)})()
    monkeypatch.setattr(main, "_closed_for_new_start", False)
    main._close_window_for_new_start(root)
    assert ended == [1]


def test_a_visit_writes_nothing(companion, monkeypatch):
    import progress

    monkeypatch.setattr(
        progress.Progress, "record", lambda *a, **k: pytest.fail("progress was written")
    )
    assert companion.call(ask=True)
    visit = companion._visit
    visit._clear_hint()
    visit._entry.insert(0, visit.visit.word)
    visit._submit()
    assert visit.phase == "result"


def test_after_a_locked_session_the_app_waits_hidden(companion, root, monkeypatch, tmp_path):
    """The locked start at sign-in is over: the screen is free, and the fox can come."""
    import dictionary
    import home_app

    monkeypatch.setattr(study_data, "open_study_data", main.open_study_data)
    monkeypatch.setenv("LG_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(dictionary, "is_ready", lambda *_args: True)
    config.save_language_choices("vi", ["nl"])
    study = main.StudyMasterApp(root)
    assert root._free_home is None
    study.quit_all()
    assert isinstance(root._free_home, home_app.FreeHome)
    assert root.state() == "withdrawn"
    study = main.StudyMasterApp(root)
    study._force_emergency_terminate()
    with pytest.raises(tk.TclError):
        root.winfo_exists()
