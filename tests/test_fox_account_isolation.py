"""A reminder belongs to the account and language it was drawn from, and ends with them.

These tests use the real Home page, account callback, settings file and word stores.
"""

from __future__ import annotations

import sqlite3
import tkinter as tk

import pytest

import config
import dictionary
import fox_companion
import fox_reminder
import home_app
import study_data
import tray_icon
import windows_desktop

WORDS = {
    ("anna", "nl"): ("annafiets", "xe của Anna"),
    ("anna", "fr"): ("annavélo", "xe Pháp của Anna"),
    ("bram", "nl"): ("bramhuis", "nhà của Bram"),
    (None, "nl"): ("gastboek", "sổ của khách"),
}
IDS = {"anna": 5, "bram": 6}


def sign_in(name):
    if name is None:
        config.clear_account()
    else:
        config.save_account(name, f"token-{name}", user_id=IDS[name])


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("LG_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(dictionary, "is_ready", lambda *_args: True)
    monkeypatch.setattr(tray_icon, "add", lambda *args: None)
    monkeypatch.setattr(windows_desktop, "idle_seconds", lambda: 0.0)
    monkeypatch.setattr(windows_desktop, "may_interrupt", lambda: True)
    monkeypatch.setattr(fox_companion.FoxCompanion, "_in_app", lambda self: False)
    config.save_language_choices("vi", ["nl", "fr"])
    for (name, code), (word, meaning) in WORDS.items():
        sign_in(name)
        store = study_data.open_study_data(code).vocab
        while store.count():
            store.delete(0)
        assert store.add(word, meaning)
    sign_in("anna")
    config.set_language("nl")
    try:
        window = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    fox_reminder.set_enabled(True)
    home_app.FreeHome(window)
    fox_companion.start(window, window.destroy)
    yield window
    try:
        window.destroy()
    except tk.TclError:
        pass
    config.clear_account()


def shown(root):
    """Every text the fox has on the screen now."""
    texts = []
    for child in root.winfo_children():
        if isinstance(child, tk.Toplevel) and child.wm_overrideredirect():
            for canvas in child.winfo_children():
                for item in canvas.find_all():
                    if canvas.type(item) == "text":
                        texts.append(canvas.itemcget(item, "text"))
    return texts


def switch(root, name):
    """What the account panel does after a login, switch or logout."""
    sign_in(name)
    root._free_home._on_account_session_changed()


@pytest.mark.parametrize("target", ["bram", None], ids=["to another account", "to guest"])
@pytest.mark.parametrize("ask", [False, True], ids=["showing", "asking"])
def test_an_account_change_ends_the_visit_at_once(root, target, ask):
    companion = root._fox_companion
    assert companion.call(ask=ask)
    old = companion._visit
    assert set(shown(root)) & set(WORDS["anna", "nl"])
    switch(root, target)
    assert companion._visit is None and old.phase == "done"
    assert shown(root) == []
    assert companion._watch_job is None  # the old watcher does not go on
    for _ in range(5):
        assert companion.call(ask=False)
        assert set(shown(root)) == set(WORDS[target, "nl"])
        companion._visit.close()


def test_logout_during_a_question_never_shows_the_answer(root):
    """The session can also end elsewhere, such as in a worker that got "token expired"."""
    companion = root._fox_companion
    assert companion.call(ask=True)
    visit = companion._visit
    visit._clear_hint()
    visit._entry.insert(0, "wrong")
    config.clear_account()  # no callback yet
    visit._submit()
    assert WORDS["anna", "nl"][0] not in shown(root)
    assert companion._visit is None and visit.phase == "done"


def test_a_session_that_ends_without_a_callback_ends_the_visit(root):
    companion = root._fox_companion
    assert companion.call(ask=False)
    visit = companion._visit
    config.clear_account()
    if visit.phase != "done":
        visit.window.after_cancel(visit._job)
        visit._tick()  # the next picture, 20 ms later
    assert companion._visit is None and shown(root) == []


def test_a_pending_visit_after_the_change_uses_the_new_account(root):
    companion = root._fox_companion
    pending = companion._timer
    switch(root, "bram")
    assert companion._timer != pending
    assert pending not in root.tk.call("after", "info")
    companion._due()
    assert set(shown(root)) & set(WORDS["bram", "nl"])
    assert not set(shown(root)) & set(WORDS["anna", "nl"])


def test_an_account_change_while_the_word_is_read(root, monkeypatch):
    real = study_data.open_study_data

    def change_after_reading(code=None):
        bundle = real(code)
        config.clear_account()
        return bundle

    monkeypatch.setattr(study_data, "open_study_data", change_after_reading)
    assert not root._fox_companion.call(ask=False)
    assert shown(root) == []


def test_a_language_change_ends_the_visit(root):
    companion = root._fox_companion
    assert companion.call(ask=True)
    old = companion._visit
    root._free_home._set_active_language("fr")
    assert companion._visit is None and old.phase == "done" and shown(root) == []
    assert companion.call(ask=False)
    assert set(shown(root)) == set(WORDS["anna", "fr"])


def test_a_language_change_elsewhere_is_seen_by_the_watcher(root):
    companion = root._fox_companion
    assert companion.call(ask=False)
    config.set_language("fr")
    root.after_cancel(companion._watch_job)
    companion._watch()
    assert companion._visit is None


def test_changing_accounts_twice_is_still_a_change(root):
    companion = root._fox_companion
    assert companion.call(ask=False)
    sign_in("bram")
    sign_in("anna")
    root.after_cancel(companion._watch_job)
    companion._watch()
    assert companion._visit is None


def test_reminders_write_no_learning_data(root, tmp_path):
    def rows():
        found = {}
        for path in sorted((tmp_path / "data").rglob("*")):
            if path.suffix == ".db":
                with sqlite3.connect(path) as db:
                    names = [
                        r[0]
                        for r in db.execute("select name from sqlite_master where type='table'")
                    ]
                    found[path.name, "db", str(path.parent)] = {
                        name: db.execute(f'select * from "{name}"').fetchall() for name in names
                    }
            elif path.is_file() and path.suffix in (".json", ".jsonl"):
                found[str(path)] = path.read_bytes()
        return found

    companion = root._fox_companion
    before = rows()
    assert any("db" in key for key in before if isinstance(key, tuple))
    for answer in ("annafiets", "wrong"):
        assert companion.call(ask=True)
        visit = companion._visit
        visit._clear_hint()
        visit._entry.insert(0, answer)
        visit._submit()
        assert visit.phase == "result"
        visit.close()
    assert rows() == before
