"""One answer that the server cannot take must not stop the sync of everything else.

Every test runs against the real account server on localhost, with synthetic data.
"""

from __future__ import annotations

import gc
import os
import threading
from http.server import ThreadingHTTPServer

import pytest

import account_local_store
import account_prefs
import account_server
import account_session
import account_store
import config
import sync_store
import ui_foundation
from account_local_store import (
    OUTBOX_KIND_PROGRESS,
    STATUS_OFFLINE,
    STATUS_PARTIAL,
    STATUS_SYNCED,
    AccountLocalStore,
)
from account_sync_client import AccountSyncClient, SyncClientError
from account_sync_engine import AccountSyncEngine

HUIS = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
BOOM = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
FIELDS = ("word_snapshot", "user_answer", "expected_answer", "prompt")
OFFLINE_URL = "http://127.0.0.1:9"
LONG = "x" * 501


class Client(AccountSyncClient):
    """The real client. Records which answers it sends."""

    def __init__(self, base_url, token):
        super().__init__(base_url, token, timeout=5)
        self.sent = []

    def accept_progress(self, event):
        self.sent.append(event["event_id"])
        return super().accept_progress(event)


class PC:
    """One account on one PC."""

    def __init__(self, lab, folder, user):
        self.lab = lab
        self.root = str(lab.tmp / folder)
        self.user = user
        self.start()

    def start(self):
        user_id, token = self.lab.users[self.user]
        self.store = AccountLocalStore(user_id, data_root=self.root)
        self.client = Client(self.lab.base, token)
        self.engine = AccountSyncEngine(self.store, self.client, poll_seconds=3600)
        self.lab.engines.append(self.engine)

    def restart(self):
        self.engine.stop()
        self.start()

    def answer(self, text="huis", *, word=HUIS, verdict="wrong", **changes):
        fields = {
            "word_snapshot": "huis" if word == HUIS else "boom",
            "user_answer": text,
            "expected_answer": "huis" if word == HUIS else "boom",
            "prompt": "house" if word == HUIS else "tree",
            **changes,
        }
        return self.store.record_learning_attempt(
            language_code="nl", vocab_id=word, verdict=verdict, hint_used=False, **fields
        )

    def answers(self):
        return {row["event_id"]: row["user_answer"] for row in self.store.list_attempts("nl")}

    def outbox(self):
        rows = self.store._conn.execute(
            "SELECT event_id, state, payload_json FROM outbox WHERE kind = ? ORDER BY id",
            (OUTBOX_KIND_PROGRESS,),
        )
        return [tuple(row) for row in rows]


class Lab:
    def __init__(self, tmp, base):
        self.tmp, self.base = tmp, base
        self.users, self.engines = {}, []
        for name in ("alice", "bob"):
            account_store.add_user(name, "synthetic-secret")
            token = account_store.login(name, "synthetic-secret")
            self.users[name] = (int(account_store.user_for_token(token)["id"]), token)

    def on_server(self, user="alice"):
        """Accepted answers of one account, in the order of acceptance."""
        connection = sync_store.connect(sync_store.db_path(str(self.tmp / "server")))
        try:
            changes = sync_store.list_progress_changes(connection, user_id=self.users[user][0])
            return [(change.event.event_id, change.event.user_answer) for change in changes]
        finally:
            connection.close()


@pytest.fixture
def lab(tmp_path, monkeypatch):
    # Tk fonts left by earlier test files must not end in the server thread.
    gc.collect()
    folder = tmp_path / "server"
    folder.mkdir()
    monkeypatch.setattr(
        account_store,
        "db_path",
        lambda explicit=None: os.path.join(explicit or str(folder), account_store.DB_FILE),
    )
    monkeypatch.setenv("STUDY_SYNC_ENABLED", "1")
    monkeypatch.setenv("STUDY_SYNC_DIR", str(folder))
    # settings.json of this "PC". Preferences are part of each sync round.
    monkeypatch.setenv("LG_DATA_DIR", str(tmp_path / "settings"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), account_server.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    lab = Lab(tmp_path, f"http://127.0.0.1:{server.server_address[1]}")
    yield lab
    for engine in lab.engines:
        engine.stop()
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


# --- the reported problem ---


def test_a_501_character_answer_does_not_block_the_next_answers(lab):
    pc = PC(lab, "pc", "alice")
    first = pc.answer("hius")
    long = pc.answer(LONG)
    second = pc.answer("bom", word=BOOM)
    third = pc.answer("huis", verdict="exact")

    for _ in range(3):
        pc.engine.sync_once()

    assert lab.on_server() == [(first, "hius"), (second, "bom"), (third, "huis")]
    assert pc.client.sent == [first, second, third]
    assert pc.answers()[long] == LONG


def test_other_progress_and_preferences_arrive_while_an_answer_is_held(lab):
    pc, other = PC(lab, "pc", "alice"), PC(lab, "other", "alice")
    pc.engine.sync_once()
    other.engine.sync_once()
    pc.answer(LONG)
    elsewhere = other.answer("hous")
    account_prefs.persist_account_preferences(other.store, {"reading_level": "B2"})
    other.engine.sync_once()

    pc.engine.sync_once()

    assert pc.answers()[elsewhere] == "hous"
    assert pc.store.get_preferences()["reading_level"] == "B2"


@pytest.mark.parametrize("field", FIELDS)
def test_each_text_of_an_answer_has_the_same_limit(lab, field):
    pc = PC(lab, "pc", "alice")
    at_limit = pc.answer(**{field: "x" * 500} if field != "user_answer" else {"text": "x" * 500})
    pc.answer(**{field: LONG} if field != "user_answer" else {"text": LONG})
    after = pc.answer("boom", word=BOOM)

    assert pc.engine.sync_once().status == STATUS_PARTIAL
    assert [event_id for event_id, _ in lab.on_server()] == [at_limit, after]


@pytest.mark.parametrize(
    "character",
    ["é", "ệ", "e\u0323\u0302", "语", "😀", "👩\u200d🏫"],
    ids=["latin", "vietnamese", "combining", "chinese", "emoji", "joined-emoji"],
)
def test_the_limit_counts_code_points_as_the_server_does(lab, character):
    text = (character * 501)[:500]
    pc = PC(lab, "pc", "alice")
    fits = pc.answer(text)
    too_long = pc.answer(text + "a")

    assert pc.engine.sync_once().held_progress == 1
    assert lab.on_server() == [(fits, text)]
    assert pc.answers()[too_long] == text + "a"
    # The app did not guess: the server refuses exactly what was held.
    held = pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)[0]["payload"]
    with pytest.raises(SyncClientError) as refused:
        pc.client.accept_progress(held)
    assert refused.value.status == 400


def test_four_full_texts_of_emoji_fit_in_one_request(lab):
    pc = PC(lab, "pc", "alice")
    full = "😀" * 500
    event = pc.answer(full, word_snapshot=full, expected_answer=full, prompt=full)
    assert pc.engine.sync_once().status == STATUS_SYNCED
    assert lab.on_server() == [(event, full)]


# --- nothing is lost, sent twice or sent for ever ---


def test_a_held_answer_is_never_sent_and_its_row_never_changes(lab):
    pc = PC(lab, "pc", "alice")
    long = pc.answer(LONG)
    before = pc.outbox()
    for _ in range(5):
        pc.engine.sync_once()
    pc.restart()
    pc.engine.sync_once()

    assert pc.client.sent == []
    assert pc.outbox() == before
    assert before[0][:2] == (long, "pending")


def test_an_outbox_from_an_older_version_recovers(lab):
    """Older versions left the same rows: the long answer first, the later ones behind it."""
    pc = PC(lab, "pc", "alice")
    long = pc.answer(LONG)
    later = [pc.answer(f"fout {n}") for n in range(3)]
    with pytest.raises(SyncClientError):  # what v1.8.0 did in every round
        pc.client.accept_progress(pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)[0]["payload"])
    pc.restart()

    assert pc.engine.sync_once().status == STATUS_PARTIAL
    assert [event_id for event_id, _ in lab.on_server()] == later
    assert pc.answers()[long] == LONG


def test_the_stored_data_stays_readable_for_an_older_version(lab):
    pc = PC(lab, "pc", "alice")
    pc.answer(LONG)
    pc.answer("fout")
    pc.engine.sync_once()
    connection = pc.store._conn
    assert {state for _, state, _ in pc.outbox()} == {"pending", "acked"}
    version = connection.execute("SELECT value FROM meta WHERE key = 'schema_version'")
    assert version.fetchone()[0] == "1"
    columns = [row["name"] for row in connection.execute("PRAGMA table_info(outbox)")]
    assert columns == [
        "id", "kind", "operation_id", "event_id", "language_code", "vocab_id",
        "payload_json", "state", "ack_state_version", "created_at", "updated_at",
    ]  # fmt: skip


def test_a_higher_limit_later_uploads_the_held_answer_once(lab, monkeypatch):
    pc = PC(lab, "pc", "alice")
    long = pc.answer(LONG)
    pc.engine.sync_once()
    for module in (sync_store, account_local_store):  # the server and the app
        monkeypatch.setattr(module, "_MAX_ATTEMPT_TEXT", 600)
    pc.restart()
    pc.engine.sync_once()
    assert pc.engine.sync_once().status == STATUS_SYNCED
    assert lab.on_server() == [(long, LONG)]
    assert pc.client.sent == [long]


def test_offline_answers_arrive_once_and_in_order_after_reconnecting(lab):
    pc = PC(lab, "pc", "alice")
    pc.client.base_url = OFFLINE_URL
    normal = [pc.answer("een"), pc.answer(LONG), pc.answer("twee"), pc.answer(LONG), pc.answer("drie")]
    del normal[1], normal[2]
    assert pc.engine.sync_once().status == STATUS_OFFLINE
    assert pc.store.status().pending_progress == 3

    pc.client.base_url = lab.base
    for _ in range(3):
        status = pc.engine.sync_once()
    assert (status.status, status.held_progress) == (STATUS_PARTIAL, 2)
    assert [event_id for event_id, _ in lab.on_server()] == normal


def test_a_lost_reply_does_not_count_an_answer_twice(lab):
    pc = PC(lab, "pc", "alice")
    pc.answer(LONG)
    event = pc.answer("fout")
    pc.client.accept_progress(pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)[1]["payload"])
    pc.engine.sync_once()
    assert lab.on_server() == [(event, "fout")]
    assert pc.store.confirmed_progress("nl", HUIS)["seen"] == 1


def test_an_answer_refused_for_another_reason_is_tried_once_per_start(lab):
    pc = PC(lab, "pc", "alice")
    refused = pc.answer("fout", expected_answer="")
    later = pc.answer("bom", word=BOOM)
    for _ in range(3):
        status = pc.engine.sync_once()
    assert (status.status, status.held_progress) == (STATUS_PARTIAL, 1)
    assert pc.client.sent == [refused, later]

    pc.restart()
    pc.engine.sync_once()
    assert pc.client.sent == [refused]
    assert lab.on_server() == [(later, "bom")]


@pytest.mark.parametrize("code", [401, 403, 404, 408, 429, 500, 503])
def test_only_a_refusal_of_the_answer_itself_sets_it_aside(lab, monkeypatch, code):
    pc = PC(lab, "pc", "alice")
    pc.answer("een")
    pc.answer("twee")
    tried = []

    def failing(event):
        tried.append(event["event_id"])
        raise SyncClientError("synthetic", status=code)

    monkeypatch.setattr(pc.client, "accept_progress", failing)
    status = pc.engine.sync_once()
    assert len(tried) == 1
    assert (status.pending_progress, status.held_progress) == (2, 0)


def test_accounts_on_one_pc_stay_apart(lab):
    alice = PC(lab, "pc", "alice")
    long = alice.answer(LONG)
    alice.engine.sync_once()
    alice.engine.stop()

    bob = PC(lab, "pc", "bob")
    event = bob.answer("fout")
    assert bob.engine.sync_once().status == STATUS_SYNCED
    assert bob.client.sent == [event]
    assert (lab.on_server("alice"), lab.on_server("bob")) == ([], [(event, "fout")])

    alice.start()
    assert alice.engine.sync_once().status == STATUS_PARTIAL
    assert alice.answers() == {long: LONG}


# --- the word's schedule on this PC ---


def test_a_held_answer_stops_setting_the_schedule_after_a_later_answer(lab):
    pc = PC(lab, "pc", "alice")
    pc.answer(LONG)
    pc.engine.sync_once()
    held = pc.store.provisional_progress("nl", HUIS)
    assert (held["seen"], held["wrong"], held["streak"]) == (1, 1, 0)

    pc.answer("huis", verdict="exact")
    pc.engine.sync_once()
    local = pc.store.provisional_progress("nl", HUIS)
    account = pc.store.confirmed_progress("nl", HUIS)
    assert (local["seen"], local["correct"], local["wrong"]) == (2, 1, 1)
    for field in ("streak", "interval_days", "due_at"):
        assert local[field] == account[field]


def test_an_earlier_answer_does_not_hide_a_held_one(lab):
    pc = PC(lab, "pc", "alice")
    pc.answer("huis", verdict="exact")
    pc.answer(LONG)
    pc.engine.sync_once()
    assert pc.store.confirmed_progress("nl", HUIS)["streak"] == 1
    assert pc.store.provisional_progress("nl", HUIS)["streak"] == 0


def test_a_later_answer_on_another_pc_sets_the_schedule_too(lab):
    pc, other = PC(lab, "pc", "alice"), PC(lab, "other", "alice")
    pc.answer(LONG)
    pc.engine.sync_once()
    other.answer("huis", verdict="exact")
    other.engine.sync_once()
    pc.engine.sync_once()
    local = pc.store.provisional_progress("nl", HUIS)
    assert (local["seen"], local["wrong"], local["streak"]) == (2, 1, 1)
    assert local["due_at"] == pc.store.confirmed_progress("nl", HUIS)["due_at"]


# --- what the learner sees ---


@pytest.fixture
def signed_in(lab, monkeypatch):
    import account_sync_engine

    pc = PC(lab, "pc", "alice")
    monkeypatch.setattr(account_sync_engine, "_active_engine", pc.engine)
    monkeypatch.setattr(account_session, "is_signed_in", lambda: True)
    monkeypatch.setattr(config, "account_user_id", lambda: pc.store.user_id)
    yield pc
    account_sync_engine._active_engine = None


@pytest.mark.parametrize("native", ["vi", "en"])
def test_the_learner_reads_what_is_kept_here_and_what_to_do(signed_in, monkeypatch, native):
    monkeypatch.setattr(config, "native_code", lambda: native)
    pc = signed_in
    pc.answer(LONG)
    pc.engine.sync_once()
    label, detail = account_session.describe_cloud_sync()
    text = account_session.sync_sentence(label)

    assert label == STATUS_PARTIAL
    assert ui_foundation.sync_status_kind(label) == "pending"
    assert "huis" in text and "500" in text
    assert ("ngắn hơn" if native == "vi" else "shorter answer") in text
    # The support details can be copied and sent. No study content in them.
    assert "huis" not in detail and LONG not in detail + text

    pc.answer("bom", word=BOOM, prompt=LONG)
    pc.engine.sync_once()
    text = account_session.sync_sentence(STATUS_PARTIAL)
    assert "huis" in text and "boom" in text
    assert ("Rút ngắn từ hoặc nghĩa" if native == "vi" else "Shorten the word or its meaning") in text


def test_a_refused_answer_has_its_own_text(signed_in, monkeypatch):
    monkeypatch.setattr(config, "native_code", lambda: "en")
    signed_in.answer("fout", expected_answer="")
    signed_in.engine.sync_once()
    text = account_session.sync_sentence(STATUS_PARTIAL)
    assert "huis" in text and "try again" in text and "500" not in text


def test_long_and_many_words_do_not_flood_the_account_card(signed_in, monkeypatch):
    monkeypatch.setattr(config, "native_code", lambda: "en")
    signed_in.answer(word_snapshot="w" * 501)
    for n in range(9):
        signed_in.answer(LONG, word_snapshot=f"woord{n}")
    signed_in.engine.sync_once()
    assert len(account_session.sync_sentence(STATUS_PARTIAL)) < 500


def test_logging_out_names_held_answers_apart_from_waiting_ones(signed_in, monkeypatch):
    monkeypatch.setattr(config, "native_code", lambda: "en")
    signed_in.answer(LONG)
    signed_in.answer("fout")
    summary = account_session.pending_sync_summary()
    assert (summary.pending_progress, summary.held_progress) == (1, 1)
    assert "1 answer(s) kept only on this PC" in summary.user_message()

    signed_in.engine.sync_once()
    summary = account_session.pending_sync_summary()
    assert (summary.pending_progress, summary.held_progress) == (0, 1)
    assert summary.has_pending
