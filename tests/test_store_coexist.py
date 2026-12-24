"""The Store app next to the direct app: never both, and copies only (ADR-031)."""

from __future__ import annotations

import json
import os
import sqlite3
import sys

import pytest

import account_local_store
import config
import distribution
import emergency_credential
import store_coexist

NAMES = {
    "vocab.json": '[{"word": "fiets"}]',
    "progress.json": '{"fiets": 3}',
    "attempts.jsonl": '{"answer": "bike"}\n',
    "cache/audio.bin": "SECRET-cache",
}


@pytest.fixture
def places(tmp_path, monkeypatch):
    """A direct app with study data and secrets, and an empty Store app."""
    source, target = tmp_path / "Roaming" / "langstudyguard", tmp_path / "store"
    for name, text in NAMES.items():
        write(source / "languages" / "nl" / name, text)
    write(source / "emergency_credential.dat", "SECRET-code")
    write(
        source / "settings.json",
        json.dumps({
            "native": "en", "language": "nl", "study_languages": ["nl", "xx"],
            "activities": {"reading": False, "other": "SECRET"},
            "account_token": "SECRET-token", "account_user_id": 7, "screen_lock": True,
            "fox_reminder": {"enabled": True}, "startup_answered": True,
        }),
    )
    target.mkdir()
    monkeypatch.setenv("LG_DATA_DIR", str(target))
    monkeypatch.setattr(distribution, "_current", distribution.STORE)
    monkeypatch.setattr(distribution, "_direct_appdata", str(tmp_path / "Roaming"))
    monkeypatch.setattr(sys, "argv", ["x"])
    monkeypatch.setattr(store_coexist, "take_direct_place", lambda: True)
    return source, target


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def account(source, *, unsent=False, sent=False):
    folder = source / "accounts" / "7"
    folder.mkdir(parents=True)
    connection = sqlite3.connect(folder / "account_study.db")
    connection.execute("CREATE TABLE outbox (state TEXT)")
    connection.execute("CREATE TABLE legacy_import_ledger (offset INTEGER)")
    connection.execute("INSERT INTO outbox VALUES (?)", ("pending" if unsent else "acked",))
    if sent:
        connection.execute("INSERT INTO legacy_import_ledger VALUES (0)")
    connection.commit()
    connection.close()


def answers(monkeypatch, *given):
    asked, given = [], list(given)

    def ask(_question, vi, en):
        asked.append(en)
        return given.pop(0)

    monkeypatch.setattr(store_coexist, "_ask", ask)
    return asked


def test_yes_copies_study_data_and_nothing_else(places, monkeypatch):
    source, target = places
    account(source)
    before = files(source)
    asked = answers(monkeypatch, True)
    assert store_coexist.start() is True
    assert files(source) == before
    copied = files(target)
    for name in ("vocab.json", "progress.json", "attempts.jsonl"):
        assert copied[f"languages/nl/{name}"] == before[f"languages/nl/{name}"]
    assert not any(b"SECRET" in content for content in copied.values())
    settings = json.loads(copied["settings.json"])
    assert settings == {
        "native": "en", "language": "nl", "study_languages": ["nl"],
        "activities": {"reading": False},
    }
    assert not config.screen_lock_on() and emergency_credential.status() == "missing"
    assert not (target / store_coexist.STAGING).exists()
    assert store_coexist.start() is True and len(asked) == 1  # never offered again
    assert "answer history" not in asked[0]  # it was copied


def test_no_starts_fresh_and_cancel_asks_again(places, monkeypatch):
    _source, target = places
    answers(monkeypatch, None, False)
    assert store_coexist.start() is False
    assert store_coexist.start() is True
    assert not (target / "languages").exists()


def test_nothing_to_copy_asks_nothing(places, monkeypatch, tmp_path):
    monkeypatch.setattr(distribution, "_direct_appdata", str(tmp_path / "empty"))
    assert answers(monkeypatch) == [] and store_coexist.start() is True


def test_a_stopped_copy_leaves_no_study_data_and_can_run_again(places, monkeypatch):
    source, target = places
    before, real, calls = files(source), store_coexist.shutil.copyfile, []

    def stop_at_second(original, copy):
        calls.append(copy)
        if len(calls) == 2:
            raise OSError("disk full")
        return real(original, copy)

    monkeypatch.setattr(store_coexist.shutil, "copyfile", stop_at_second)
    answers(monkeypatch, True, False)
    assert store_coexist.start() is False
    assert not (target / "languages").exists() and files(source) == before
    answers(monkeypatch, True)
    assert store_coexist.start() is True
    assert files(target)["languages/nl/vocab.json"] == before["languages/nl/vocab.json"]


def test_history_that_an_account_has_stays_behind(places, monkeypatch):
    source, target = places
    account(source, unsent=True, sent=True)
    asked = answers(monkeypatch, True)
    assert store_coexist.start() is True
    assert "not in your account yet" in asked[0]
    assert "answer history stays" in asked[0]
    assert "languages/nl/vocab.json" in files(target)
    assert "languages/nl/attempts.jsonl" not in files(target)


def test_no_word_about_history_that_does_not_exist(places, monkeypatch):
    source, _target = places
    (source / "languages" / "nl" / "attempts.jsonl").unlink()
    account(source, sent=True)
    asked = answers(monkeypatch, True)
    assert store_coexist.start() is True and "answer history" not in asked[0]


def test_unreadable_account_data_counts_as_unsent_and_sent(places):
    source, _target = places
    write(source / "accounts" / "7" / "account_study.db", "not a database at all")
    assert store_coexist.account_facts(str(source)) == (True, True)


def test_the_words_of_the_account_database_are_still_these():
    assert account_local_store.DB_FILE == "account_study.db"
    assert account_local_store.OUTBOX_PENDING == "pending"
    assert account_local_store.OUTBOX_CONFLICT == "conflict"


def test_an_interrupted_database_is_copied_with_its_journal(places, monkeypatch):
    source, target = places
    path = source / "languages" / "nl" / "practice_records.db"
    writer = sqlite3.connect(path, isolation_level=None)
    writer.execute("CREATE TABLE t (a)")
    writer.executemany("INSERT INTO t VALUES (?)", [("x" * 500,)] * 50)
    writer.execute("PRAGMA cache_size=1")
    writer.execute("BEGIN")
    writer.execute("DELETE FROM t")  # unfinished, partly on the disk already
    writer.execute("CREATE TABLE u AS SELECT randomblob(200000)")
    assert os.path.isfile(str(path) + "-journal")
    store_coexist.copy_study_data(str(source), str(target), with_history=True)
    writer.execute("ROLLBACK")
    writer.close()
    reader = sqlite3.connect(target / "languages" / "nl" / "practice_records.db")
    assert reader.execute("SELECT count(*) FROM t").fetchone() == (50,)
    reader.close()


# --- Never both -----------------------------------------------------------------------


class Windows:
    def __init__(self, free):
        self.free, self.names = free, []

    def mutex(self, name):
        self.names.append(name)
        return name

    def wait(self, _handles, _seconds):
        return 0 if self.free else None


@pytest.mark.parametrize("free", [True, False])
def test_the_store_app_takes_the_name_of_the_direct_app(monkeypatch, tmp_path, free):
    import single_instance

    monkeypatch.setattr(distribution, "_direct_appdata", str(tmp_path))
    monkeypatch.setattr(store_coexist, "_direct_place", None)
    windows = Windows(free)
    assert store_coexist.take_direct_place(windows) is free
    assert windows.names == [single_instance.object_name(str(tmp_path / "langstudyguard"))]


def test_the_direct_app_is_open(places, monkeypatch):
    open_apps = [False, True]
    monkeypatch.setattr(store_coexist, "take_direct_place", lambda: open_apps.pop(0))
    asked = answers(monkeypatch, True, False)
    assert store_coexist.start() is True
    assert "Close that one first" in asked[0]


def test_a_start_by_windows_leaves_the_direct_app_alone(places, monkeypatch):
    monkeypatch.setattr(store_coexist, "take_direct_place", lambda: False)
    monkeypatch.setattr(sys, "argv", ["x", "--lock"])
    asked = answers(monkeypatch)
    assert store_coexist.start() is False and asked == []


def test_the_direct_app_does_nothing_here(monkeypatch):
    monkeypatch.setattr(distribution, "_current", distribution.DIRECT)
    assert store_coexist.start() is True
