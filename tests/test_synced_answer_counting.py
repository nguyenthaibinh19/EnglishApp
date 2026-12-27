"""An answer that the account's progress already contains must not be counted again.

Every test runs against the real account server on localhost, with synthetic data and a
clock that only the test moves.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import account_local_store
import srs
import sync_store
from account_local_store import OUTBOX_KIND_PROGRESS, STATUS_PARTIAL, STATUS_SYNCED
from account_sync_engine import AccountSyncEngine
from test_legacy_attempt_ledger import _import, _line
from test_oversized_answer_sync import BOOM, HUIS, LONG, OFFLINE_URL, PC, lab  # noqa: F401

LADDER = (1, 3, 7, 14, 30)
COUNTS = ("seen", "correct", "wrong", "streak")
SCHEDULE = ("interval_days", "due_at")

# The real store of the released v1.8.0, an unchanged copy of its Git blob.
V180_FILE = Path(__file__).parent / "fixtures" / "v1_8_0" / "account_local_store.py"
V180_BLOB = "3459b8af15e02d4cb1ab5d5a9e3200ebf1f30355"
_spec = importlib.util.spec_from_file_location("account_local_store_v1_8_0", V180_FILE)
v180 = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = v180
_spec.loader.exec_module(v180)


class Clock:
    def __init__(self):
        self.now = datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def tick(self, **delta):
        self.now += timedelta(**(delta or {"minutes": 1}))
        return self.now


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(srs, "utc_now", clock)  # the server
    monkeypatch.setattr(account_local_store, "utc_now", clock)  # the PC
    monkeypatch.setattr(v180, "utc_now", clock)
    return clock


@pytest.fixture
def pc(lab, clock):  # noqa: F811
    return PC(lab, "pc", "alice")


def expected(*history):
    """Fold (mastered, time) by hand, without the app's own functions."""
    seen = correct = streak = interval = 0
    due = None
    for mastered, at in history:
        seen += 1
        correct += mastered
        streak = streak + 1 if mastered else 0
        interval = LADDER[min(streak, 5) - 1] if mastered else 0
        due = at + timedelta(days=interval)
    return {
        "seen": seen,
        "correct": correct,
        "wrong": seen - correct,
        "streak": streak,
        "interval_days": interval,
        "due_at": due.isoformat(timespec="seconds"),
    }


def shown(pc, word=HUIS):
    """What the learner's statistics and the review schedule use."""
    row = pc.store.provisional_progress("nl", word)
    return {name: row[name] for name in COUNTS + SCHEDULE}


def in_account(pc, word=HUIS):
    row = pc.store.confirmed_progress("nl", word)
    return {name: row[name] for name in COUNTS + SCHEDULE}


def answer(pc, clock, mastered=True, *, sync=True, **changes):
    """One answer, and its place in the expected history."""
    at = clock.tick()
    pc.answer(verdict="exact" if mastered else "wrong", **changes)
    if sync:
        pc.engine.sync_once()
    return mastered, at


class V180Engine:
    """The order of requests of v1.8.0: upload what waits, oldest first, then download."""

    _pull_progress = AccountSyncEngine._pull_progress

    def __init__(self, store, client):
        self.store, self.client = store, client

    def sync_once(self):
        for item in self.store.pending_outbox(OUTBOX_KIND_PROGRESS):
            self.store.acknowledge_progress_upload(
                item["event_id"], self.client.accept_progress(item["payload"])
            )
        self._pull_progress()

    def stop(self):
        self.store.close()


class V180PC(PC):
    """A PC with the store of v1.8.0. It can open the database of another PC object."""

    def start(self):
        super().start()
        self.engine.stop()
        self.store = v180.AccountLocalStore(self.store.user_id, data_root=self.root)
        self.engine = V180Engine(self.store, self.client)
        self.lab.engines.append(self.engine)


def change_version(pc, kind, *, offline=True):
    """Close the app and open the same database with another version."""
    pc.engine.stop()
    changed = kind(pc.lab, Path(pc.root).name, pc.user)
    if offline:
        changed.client.base_url = OFFLINE_URL
    return changed


def reconnect(pc):
    pc.client.base_url = pc.lab.base


def lose_reply(pc):
    """The server accepts the oldest waiting answer, and the reply does not arrive."""
    pc.client.accept_progress(pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)[0]["payload"])


def everything_except_the_projection(store):
    tables = ("learning_attempts", "outbox", "progress_confirmed", "legacy_import_ledger",
              "daily_activity", "sync_conflicts", "meta")
    return {t: [tuple(r) for r in store._conn.execute(f"SELECT * FROM {t}")] for t in tables}


# --- answers of this PC ---


@pytest.mark.parametrize("count", [4, 10])
def test_synced_correct_answers_count_once(pc, clock, count):
    history = [answer(pc, clock) for _ in range(count)]
    assert shown(pc) == in_account(pc) == expected(*history)
    assert (shown(pc)["seen"], shown(pc)["streak"]) == (count, count)


def test_synced_mixed_answers_count_once(pc, clock):
    history = [answer(pc, clock, ok) for ok in (True, True, False, True, False, True, True)]
    assert shown(pc) == in_account(pc) == expected(*history)
    assert [shown(pc)[name] for name in COUNTS] == [7, 5, 2, 2]


@pytest.mark.parametrize("waiting", [[True], [False], [True, True, False, True]])
def test_waiting_answers_come_on_top_of_the_account(pc, clock, waiting):
    history = [answer(pc, clock) for _ in range(3)]
    account = in_account(pc)
    history += [answer(pc, clock, ok, sync=False) for ok in waiting]
    assert shown(pc) == expected(*history)
    assert in_account(pc) == account == expected(*history[:3])


def test_offline_study_arrives_once_after_reconnecting(pc, clock):
    history = [answer(pc, clock), answer(pc, clock)]
    online, pc.client.base_url = pc.client.base_url, OFFLINE_URL
    history += [answer(pc, clock, ok) for ok in (False, True, True)]
    assert shown(pc) == expected(*history)

    pc.client.base_url = online
    back = clock.tick(days=2)
    pc.engine.sync_once()
    # The server plans from the time it received the answers (ADR-022).
    assert shown(pc) == in_account(pc)
    assert shown(pc) == expected(*history[:2], (False, back), (True, back), (True, back))


def test_a_partly_uploaded_queue_counts_each_answer_once(pc, clock, monkeypatch):
    history = [answer(pc, clock, sync=False) for _ in range(4)]
    accept, sent = pc.client.accept_progress, []

    def drops_after_two(event):
        if len(sent) == 2:
            raise ConnectionError("synthetic")
        sent.append(event)
        return accept(event)

    monkeypatch.setattr(pc.client, "accept_progress", drops_after_two)
    try:
        pc.engine.sync_once()
    except ConnectionError:
        pass
    assert in_account(pc)["seen"] == 2
    assert [shown(pc)[name] for name in COUNTS] == [4, 4, 0, 4]
    monkeypatch.undo()
    pc.store.close()


# --- replies in another order ---


def test_each_acknowledgement_in_upload_order_and_repeats(pc, clock):
    history = [answer(pc, clock, ok, sync=False) for ok in (True, False, True, True)]
    waiting = pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)
    received = clock.tick()
    replies = [(item["event_id"], pc.client.accept_progress(item["payload"])) for item in waiting]
    accepted = [(ok, received) for ok, _ in history]
    for count, reply in enumerate(replies, start=1):
        pc.store.acknowledge_progress_upload(*reply)
        for repeated in replies[:count]:
            pc.store.acknowledge_progress_upload(*repeated)
            assert in_account(pc) == expected(*accepted[:count])
            assert shown(pc) == expected(*accepted[:count], *history[count:])


def test_an_acknowledgement_that_overtakes_others_does_not_say_what_it_contains(lab, clock):  # noqa: F811
    """Two histories give this PC the same data, so no local rule can be right for both.

    The app does not get here: it uploads one answer at a time, in outbox order.
    """
    shown_now, after_download = [], []
    for user, others in (("alice", 0), ("bob", 2)):
        pc, other = PC(lab, "pc", user), PC(lab, "other", user)
        clock.now = datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc)
        own = [answer(pc, clock, sync=False) for _ in range(4)]
        waiting = pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)
        for item in waiting[: 2 - others]:
            pc.client.accept_progress(item["payload"])  # contained in the third reply
        for _ in range(others):
            other.answer(verdict="exact")  # or contained: two answers of another PC
        other.engine.sync_once()
        reply = pc.client.accept_progress(waiting[2]["payload"])
        pc.store.acknowledge_progress_upload(waiting[2]["event_id"], reply)
        assert in_account(pc)["seen"] == 3
        shown_now.append(shown(pc))

        pc.engine._pull_progress()  # says which answers the account contains
        after_download.append(shown(pc))
        if not others:
            assert shown(pc) == expected(*[(True, clock.now)] * 3, own[3])
        pc.engine.sync_once()
        assert shown(pc) == in_account(pc)
    assert shown_now[0] == shown_now[1]
    assert [state["seen"] for state in shown_now] == [6, 6]
    assert [state["seen"] for state in after_download] == [4, 6]


def test_two_running_copies_of_the_app_never_acknowledge_out_of_order(lab, clock):  # noqa: F811
    """The second copy runs a whole sync between the server's answer and the first reply."""
    first, second = PC(lab, "pc", "alice"), PC(lab, "pc", "alice")
    for word in (HUIS, HUIS, BOOM, HUIS, HUIS):
        answer(first, clock, sync=False, word=word)
    acknowledged = []
    for copy in (first, second):
        original = copy.store.acknowledge_progress_upload

        def acknowledge(event_id, body, original=original):
            original(event_id, body)
            acknowledged.append(event_id)
            waiting = {i["event_id"] for i in first.store.pending_outbox(OUTBOX_KIND_PROGRESS)}
            order = [row[0] for row in first.outbox()]
            assert not waiting & set(order[: order.index(event_id)])
            check_against_history(lab, first, HUIS)

        copy.store.acknowledge_progress_upload = acknowledge
    accept = first.client.accept_progress

    def slow_reply(event):
        body = accept(event)
        second.engine._pull_progress()  # downloaded before its acknowledgement
        check_against_history(lab, first, HUIS)
        second.engine._push_progress()
        return body

    first.client.accept_progress = slow_reply
    first.engine.sync_once()
    assert len(acknowledged) > 5
    assert shown(first)["seen"] == in_account(first)["seen"] == 4


def test_an_answer_that_is_downloaded_before_its_acknowledgement(pc, clock):
    history = [answer(pc, clock), answer(pc, clock, sync=False)]
    waiting = pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)[0]
    pc.client.accept_progress(waiting["payload"])  # the reply is lost
    pc.engine._pull_progress()
    assert pc.store.pending_outbox(OUTBOX_KIND_PROGRESS) == [waiting]  # still sent again
    assert shown(pc) == in_account(pc) == expected(*history)

    pc.engine.sync_once()
    assert pc.store.pending_outbox(OUTBOX_KIND_PROGRESS) == []
    assert shown(pc) == in_account(pc) == expected(*history)


def test_an_acknowledgement_without_progress_keeps_the_answer_until_the_download(pc, clock):
    history = [answer(pc, clock), answer(pc, clock, sync=False)]
    waiting = pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)[0]
    reply = pc.client.accept_progress(waiting["payload"])
    pc.store.acknowledge_progress_upload(waiting["event_id"], {"event": reply["event"]})
    assert in_account(pc)["seen"] == 1
    assert shown(pc) == expected(*history)
    pc.engine._pull_progress()
    assert shown(pc) == in_account(pc) == expected(*history)


# --- the PC's clock is set back between two answers (ADR-022, separate from the above) ---


@pytest.mark.parametrize("verdicts", [(True, False), (False, True), (True, True, False, True)])
def test_a_clock_that_goes_back_does_not_matter_once_synced(pc, clock, verdicts):
    for ok in verdicts:
        answer(pc, clock, ok, sync=False)
        clock.tick(hours=-2)
    assert [shown(pc)[name] for name in COUNTS[:3]] == [
        len(verdicts), sum(verdicts), len(verdicts) - sum(verdicts)
    ]
    received = clock.tick()
    pc.engine.sync_once()
    assert shown(pc) == in_account(pc) == expected(*[(ok, received) for ok in verdicts])


@pytest.mark.xfail(
    strict=True,
    reason="Known: waiting answers are ordered by occurred_at, ADR-022 says local commit order",
)
@pytest.mark.parametrize("verdicts", [(True, False), (False, True), (True, True, False, True)])
def test_waiting_answers_follow_the_order_in_which_they_were_saved(pc, clock, verdicts):
    history = []
    for ok in verdicts:
        history.append(answer(pc, clock, ok, sync=False))
        clock.tick(hours=-2)
    assert shown(pc)["streak"] == expected(*history)["streak"]


# --- other PCs and accounts ---


def test_answers_from_another_pc(lab, pc, clock):  # noqa: F811
    other = PC(lab, "other", "alice")
    history = []
    for ok, device in ((True, pc), (True, other), (False, other), (True, pc), (True, other)):
        history.append(answer(device, clock, ok))
    waiting = answer(pc, clock, sync=False)
    assert shown(pc)["seen"] == 5  # has not downloaded the last answer yet

    pc.engine._pull_progress()
    assert shown(pc) == expected(*history, waiting)
    pc.engine.sync_once()
    other.engine.sync_once()
    assert shown(pc) == shown(other) == in_account(pc) == expected(*history, waiting)


def test_signing_out_and_changing_accounts(lab, clock):  # noqa: F811
    alice, bob = PC(lab, "pc", "alice"), PC(lab, "pc", "bob")
    hers, his = [], []
    for _ in range(3):
        hers.append(answer(alice, clock))
        his.append(answer(bob, clock, False))
        alice.restart()
        bob.restart()
        alice.engine.sync_once()
    assert shown(alice) == in_account(alice) == expected(*hers)
    assert shown(bob) == in_account(bob) == expected(*his)


# --- answers that stay on this PC, imports, deleted words ---


def test_a_held_answer_and_later_answers_count_once(pc, clock):
    before = [answer(pc, clock), answer(pc, clock)]
    answer(pc, clock, False, text=LONG)
    assert [shown(pc)[name] for name in COUNTS] == [3, 2, 1, 0]
    later = [answer(pc, clock) for _ in range(3)]

    account = expected(*before, *later)
    assert in_account(pc) == account
    assert shown(pc) == {**account, "seen": 6, "wrong": 1}
    assert pc.store.status().status == STATUS_PARTIAL
    pc.restart()
    assert shown(pc) == {**account, "seen": 6, "wrong": 1}


def test_a_guest_import_and_later_answers_count_once(pc, clock):
    first = answer(pc, clock)
    imported_at = clock.tick()
    lines = [_line(HUIS, timestamp="2020-01-01T00:00:00+00:00", prompt=str(n)) for n in range(2)]
    assert _import(pc.store, b"".join(lines))["imported"] == 2
    history = [first, (True, imported_at), (True, imported_at)]
    assert shown(pc) == expected(*history)
    pc.engine.sync_once()
    assert shown(pc) == in_account(pc) == expected(*history)

    assert _import(pc.store, b"".join(lines))["imported"] == 0  # the ledger knows them
    history += [answer(pc, clock), answer(pc, clock)]
    assert shown(pc) == in_account(pc) == expected(*history)


def test_an_edited_or_deleted_word_keeps_its_counts(pc, clock):
    word = {"id": HUIS, "word": "huis", "meaning": "house"}
    key = {"language_code": "nl", "vocab_id": HUIS}
    pc.store.upsert_vocabulary(**key, payload=word)
    history = [answer(pc, clock), answer(pc, clock)]
    pc.store.upsert_vocabulary(**key, payload={**word, "meaning": "home"})
    history.append(answer(pc, clock))
    pc.store.delete_vocabulary(**key)
    pc.engine.sync_once()
    pc.restart()
    assert shown(pc) == in_account(pc) == expected(*history)


# --- databases written by the real v1.8.0 ---


def test_the_v180_store_is_the_released_one():
    content = V180_FILE.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest() == V180_BLOB


@pytest.fixture
def old(lab, clock):  # noqa: F811
    return V180PC(lab, "pc", "alice")


def test_opening_the_account_repairs_stored_statistics(old, clock):
    history = [answer(old, clock) for _ in range(4)]
    other_word = answer(old, clock, word=BOOM)
    wrong = shown(old)
    assert (wrong["seen"], wrong["streak"], wrong["interval_days"]) == (7, 7, 30)
    before = everything_except_the_projection(old.store)

    pc = change_version(old, PC)
    assert shown(pc) == in_account(pc) == expected(*history)
    assert shown(pc, BOOM) == expected(other_word)
    assert everything_except_the_projection(pc.store) == before
    pc.restart()
    assert shown(pc) == expected(*history)


def test_the_repair_keeps_waiting_and_held_answers(old, clock):
    history = [answer(old, clock) for _ in range(3)]
    answer(old, clock, False, sync=False, text=LONG)
    waiting = answer(old, clock, sync=False)
    assert shown(old)["seen"] == 7
    pc = change_version(old, PC)
    assert shown(pc) == expected(*history, (False, waiting[1]), waiting)

    reconnect(pc)
    pc.engine.sync_once()
    account = expected(*history, waiting)
    assert in_account(pc) == account
    assert shown(pc) == {**account, "seen": 5, "wrong": 1}


@pytest.mark.parametrize("earlier", [0, 1, 3])
@pytest.mark.parametrize("ok", [True, False])
def test_an_answer_that_v180_downloaded_before_its_acknowledgement(old, clock, earlier, ok):
    """Tech Lead review F1: repaired offline, although its server_seq is unknown."""
    history = [answer(old, clock) for _ in range(earlier)]
    history.append(answer(old, clock, ok, sync=False))
    lose_reply(old)
    old.engine._pull_progress()
    row = old.store.list_attempts("nl")[-1]
    assert row["server_seq"] is None
    assert shown(old)["seen"] > len(history)
    before = everything_except_the_projection(old.store)

    pc = change_version(old, PC)
    for _ in range(3):
        assert shown(pc) == in_account(pc) == expected(*history)
        assert everything_except_the_projection(pc.store) == before
        pc.restart()
        pc.client.base_url = OFFLINE_URL
    assert len(pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)) == 1  # still sent again

    reconnect(pc)
    pc.engine.sync_once()
    assert pc.store.pending_outbox(OUTBOX_KIND_PROGRESS) == []
    assert shown(pc) == in_account(pc) == expected(*history)
    assert len(pc.lab.on_server()) == len(history)


def test_unsynced_answers_of_v180_stay_after_a_lost_acknowledgement(old, clock):
    history = [answer(old, clock, sync=False)]
    lose_reply(old)
    old.engine._pull_progress()
    history += [answer(old, clock, ok, sync=False) for ok in (False, True)]
    pc = change_version(old, PC)
    assert shown(pc) == expected(*history)
    history.append(answer(pc, clock, sync=False))
    assert shown(pc) == expected(*history)
    assert len(pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)) == 4

    reconnect(pc)
    now = clock.tick()
    pc.engine.sync_once()
    assert shown(pc) == in_account(pc)
    assert shown(pc) == expected(history[0], *[(ok, now) for ok, _ in history[1:]])


def test_an_unsynced_answer_without_server_seq_is_never_taken_as_accepted(old, clock):
    history = [answer(old, clock), answer(old, clock, sync=False)]
    pc = change_version(old, PC)
    assert [row["server_seq"] for row in pc.store.list_attempts("nl")] == [1, None]
    assert shown(pc) == expected(*history)
    assert in_account(pc) == expected(history[0])


def test_what_v180_did_not_record_is_corrected_by_the_next_sync(lab, old, clock):  # noqa: F811
    """Known limit: another PC's later answer hides that the first one was accepted.

    Confirmed names only the last answer that it contains, and v1.8.0 did not note
    that it had downloaded its own. Until the next sync it still counts as waiting.
    """
    history = [answer(old, clock, sync=False)]
    lose_reply(old)
    history.append(answer(PC(lab, "other", "alice"), clock))
    old.engine._pull_progress()
    pc = change_version(old, PC)
    assert in_account(pc) == expected(*history)
    assert shown(pc)["seen"] == 3

    reconnect(pc)
    pc.engine.sync_once()
    assert shown(pc) == in_account(pc) == expected(*history)


def test_going_back_to_v180_and_updating_again(old, clock):
    history = [answer(old, clock) for _ in range(3)]
    pc = old
    for _ in range(2):
        pc = change_version(pc, PC, offline=False)
        assert shown(pc) == expected(*history)
        history.append(answer(pc, clock))
        assert shown(pc) == expected(*history)
        pc = change_version(pc, V180PC, offline=False)
        history.append(answer(pc, clock, sync=False))
        lose_reply(pc)
        pc.engine._pull_progress()
        assert shown(pc)["seen"] > len(history)
    pc = change_version(pc, PC)
    assert shown(pc) == in_account(pc) == expected(*history)


def test_opening_an_account_with_right_statistics_writes_no_projection(pc, clock):
    answer(pc, clock)
    answer(pc, clock, sync=False)
    stored = tuple(pc.store._conn.execute("SELECT * FROM progress_provisional").fetchone())
    clock.tick(days=1)
    pc.restart()
    assert tuple(pc.store._conn.execute("SELECT * FROM progress_provisional").fetchone()) == stored


# --- any history ---


def test_the_shown_progress_equals_the_accepted_history(lab, clock):  # noqa: F811
    """200 steps on two PCs: answers, syncs, downloads only, lost replies, restarts."""
    import random

    chance = random.Random(20261227)
    pcs = [PC(lab, "one", "alice"), PC(lab, "two", "alice")]
    for _ in range(200):
        clock.tick(minutes=chance.randint(1, 600))
        pc, step = chance.choice(pcs), chance.random()
        if step < 0.5:
            pc.answer(verdict=chance.choice(["exact", "exact", "wrong"]), word=chance.choice([HUIS, BOOM]))
        elif step < 0.7:
            pc.engine.sync_once()
        elif step < 0.8:
            pc.engine._pull_progress()
        elif step < 0.95:
            for item in pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)[:1]:
                pc.client.accept_progress(item["payload"])  # the reply is lost
        else:
            pc.restart()
        for word in (HUIS, BOOM):
            check_against_history(lab, pc, word)
    for pc in pcs * 2:
        pc.engine.sync_once()
    for word in (HUIS, BOOM):
        assert shown(pcs[0], word) == shown(pcs[1], word) == in_account(pcs[0], word)
        assert shown(pcs[0], word)["seen"] > 20
    assert pcs[0].store.status().status == STATUS_SYNCED


def check_against_history(lab, pc, word):  # noqa: F811
    """Downloaded or acknowledged answers in server order, then what still waits here."""
    confirmed = pc.store.confirmed_progress("nl", word)
    top = confirmed["last_server_seq"] if confirmed else 0
    connection = sync_store.connect(sync_store.db_path(str(lab.tmp / "server")))
    try:
        accepted = [
            change.event
            for change in sync_store.list_progress_changes(
                connection, user_id=lab.users["alice"][0], limit=100
            )
        ]
        while len(accepted) % 100 == 0 and accepted:
            more = sync_store.list_progress_changes(
                connection, user_id=lab.users["alice"][0], after_cursor=len(accepted), limit=100
            )
            if not more:
                break
            accepted += [change.event for change in more]
    finally:
        connection.close()
    known = [e for e in accepted if e.vocab_id == word and e.server_seq <= top]
    history = [(e.mastered, srs.parse_utc(e.received_at)) for e in known]
    known_ids = {e.event_id for e in known}
    for item in pc.store.pending_outbox(OUTBOX_KIND_PROGRESS):
        if item["vocab_id"] == word and item["event_id"] not in known_ids:
            payload = item["payload"]
            history.append((bool(payload["mastered"]), srs.parse_utc(payload["occurred_at"])))
    if history:
        assert shown(pc, word) == expected(*history)
