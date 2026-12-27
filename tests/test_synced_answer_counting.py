"""An answer that the account's progress already contains must not be counted again.

Every test runs against the real account server on localhost, with synthetic data and a
clock that only the test moves.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

import account_local_store
import srs
import sync_store
from account_local_store import OUTBOX_KIND_PROGRESS, STATUS_PARTIAL, STATUS_SYNCED
from test_legacy_attempt_ledger import _import, _line
from test_oversized_answer_sync import BOOM, HUIS, LONG, OFFLINE_URL, PC, lab  # noqa: F401

LADDER = (1, 3, 7, 14, 30)
COUNTS = ("seen", "correct", "wrong", "streak")
SCHEDULE = ("interval_days", "due_at")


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


def counted_by_v180(pc, word=HUIS):
    """Rebuild one word with the selection of v1.8.0, as an installed app stored it."""
    store = pc.store
    version = store.confirmed_progress("nl", word)["state_version"]
    stats = in_account(pc, word)
    for row in store._conn.execute(
        """
        SELECT a.mastered, a.occurred_at FROM learning_attempts a
        JOIN outbox o ON o.event_id = a.event_id AND o.kind = 'progress'
        WHERE a.vocab_id = ? AND (o.state = 'pending' OR o.ack_state_version < ?)
        ORDER BY a.occurred_at, a.event_id
        """,
        (word, version),
    ).fetchall():
        stats["seen"] += 1
        stats["correct" if row["mastered"] else "wrong"] += 1
        stats["streak"] = stats["streak"] + 1 if row["mastered"] else 0
        srs.apply_review_to_stats(
            stats, mastered=bool(row["mastered"]), reviewed_at=srs.parse_utc(row["occurred_at"])
        )
    store._conn.execute(
        "UPDATE progress_provisional SET "
        + ", ".join(f"{name} = :{name}" for name in stats)
        + " WHERE vocab_id = :word",
        {**stats, "word": word},
    )
    store._conn.commit()
    return stats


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


def test_acknowledgements_that_repeat_or_arrive_out_of_order(pc, clock):
    history = [answer(pc, clock, sync=False) for _ in range(4)]
    waiting = pc.store.pending_outbox(OUTBOX_KIND_PROGRESS)
    replies = [(item["event_id"], pc.client.accept_progress(item["payload"])) for item in waiting]
    final = expected(*[(True, clock.now)] * 4)

    pc.store.acknowledge_progress_upload(*replies[2])
    assert in_account(pc)["seen"] == 3  # answers 1 to 3
    for reply in (replies[3], replies[0], replies[1], *replies, replies[0]):
        pc.store.acknowledge_progress_upload(*reply)
    assert shown(pc) == in_account(pc) == final
    assert len(history) == final["seen"]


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


# --- statistics that an installed version already stored ---


def test_opening_the_account_repairs_stored_statistics(pc, clock):
    history = [answer(pc, clock) for _ in range(4)]
    other_word = answer(pc, clock, word=BOOM)
    wrong = counted_by_v180(pc)
    assert (wrong["seen"], wrong["streak"], wrong["interval_days"]) == (7, 7, 30)
    pc.client.base_url = OFFLINE_URL
    before = everything_except_the_projection(pc.store)

    pc.restart()  # no sync
    assert shown(pc) == in_account(pc) == expected(*history)
    assert shown(pc, BOOM) == expected(other_word)
    assert everything_except_the_projection(pc.store) == before


def test_the_repair_keeps_waiting_and_held_answers(pc, clock):
    history = [answer(pc, clock) for _ in range(3)]
    answer(pc, clock, False, text=LONG)
    history += [answer(pc, clock), answer(pc, clock, sync=False)]
    right = {**expected(*history), "seen": 6, "wrong": 1}
    assert shown(pc) == right
    assert counted_by_v180(pc) != right
    pc.restart()
    assert shown(pc) == right


def test_the_repair_runs_again_after_going_back_to_an_older_version(pc, clock):
    history = [answer(pc, clock) for _ in range(3)]
    for _ in range(2):
        assert counted_by_v180(pc) != expected(*history)
        pc.restart()
        assert shown(pc) == expected(*history)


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
