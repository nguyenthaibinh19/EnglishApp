# Each synced answer counts once in the local progress

> Status: **IN REVIEW, not merged, not released** (PR [#80](https://github.com/nguyenthaibinh19/EnglishApp/pull/80), branch `claude/project-thread-srl4vt`). P1 before the next desktop release. Tested on Linux only; Windows and the packaged EXE are **PENDING**. Desktop only: server, schema and sync contract do not change. Rule: [ADR-022](../decisions/ADR-022-event-first-automatic-account-sync.md), "covered".

## Problem and cause

The PC shows confirmed progress (from the account) plus its own answers that confirmed does not contain yet. `_rebuild_provisional_unlocked` in `app/account_local_store.py` compared the acknowledged version the wrong way round, so it added contained answers again: four synced correct answers gave seen 7 and streak 7, and the word came back too late. The account itself was right.

## Correction

`_UNCOVERED_ATTEMPTS` is the only definition of "not contained yet". An answer of this PC is contained when one of these proves it:

1. It is acknowledged, and confirmed `state_version` is not older than the acknowledged one.
2. Its `server_seq` is not greater than confirmed `last_server_seq`. A download now stores `server_seq` for this PC's own answers too.
3. Confirmed names it as `last_event_id`. Needed for databases of v1.8.0 and older (F1).

A missing `server_seq` alone, or the local order, never counts as proof.

Opening an account rebuilds the words whose stored total does not fit. It needs no connection and has no "done" mark, so it also works after a downgrade and a second update. It changes only `progress_provisional`.

## Tech Lead review of `c738b22c7ca9` (2026-12-27): REQUEST CHANGES

### F1, offline upgrade from v1.8.0: corrected

One correct answer, accepted by the server, reply lost, then downloaded by the v1.8.0 store, then opened offline by the new version:

| | seen | correct | streak | interval_days | due_at |
|---|---|---|---|---|---|
| `c738b22c7ca9` | 2 | 2 | 2 | 3 | 4 March |
| Corrected, and expected | 1 | 1 | 1 | 1 | 2 March |

v1.8.0 did not store that the downloaded answer was its own accepted one (`server_seq` stays empty). The worker of v1.8.0 does not reach this state alone, because a failed upload ends the round before the download. It needs a second process on the same database. Versions before v1.7.0 allowed two running copies.

**Remaining limit.** If another PC's later answer to the same word was downloaded as well, confirmed names that answer, and nothing in the old database names the first one as accepted. It counts twice until the next sync, which starts with that upload. Totals can show in some cases how many own answers are contained, but not which ones when more than one waits, and the streak and date depend on that. Not guessed.

### F2, an acknowledgement that overtakes others: not a defect that can be corrected locally

Four waiting answers, all accepted, only the third reply applied: seen 6 instead of 4 until the next download. The reply says that the account has three answers, not which ones. If two of them came from another PC, 6 is the right number, and this PC holds exactly the same data in both cases (`test_an_acknowledgement_that_overtakes_others_does_not_say_what_it_contains`).

The app does not reach this state: it uploads one answer at a time in outbox order and stops at the first failure, so the earlier answers are acknowledged first. A held or refused answer is skipped, but the server did not accept it. Two processes on one database keep the order too (`test_two_running_copies_of_the_app_never_acknowledge_out_of_order`). The one theoretical exception is an HTTP 400 that something between app and server sends after the server accepted the answer; the download in the same round corrects it.

Decision proposed: no code change. If uploads ever run in parallel or in batches, the reply must first name the contained answers, or the download must run before the statistics are rebuilt.

### Order of waiting answers (ADR-022): separate, not corrected here

Waiting answers are added in the order of `occurred_at`, then `event_id`. ADR-022 says local commit order. If the clock of the PC goes back between two answers, the shown streak and date can be wrong until they are synced; the totals and the account are right. Three cases are recorded as strict `xfail` in `test_waiting_answers_follow_the_order_in_which_they_were_saved`.

Recommended: a small PR of its own that always sorts by outbox ID. Tried locally: those three cases then pass and the related sync tests stay green.

## Tests

`tests/test_synced_answer_counting.py`: real client, sync engine and account server on localhost, a clock that only the test moves, expected values folded by hand. `tests/fixtures/v1_8_0/account_local_store.py` is the unchanged file of tag `v1.8.0` (blob `3459b8af15e0`), and a test checks its hash. Do not edit it.

```text
xvfb-run -a python -m pytest -q tests/test_synced_answer_counting.py
```

Full Linux suite on the code commit `2e912d937e67` compared with `main` `42f202cdede1`, with restic 0.19.1, and the three keyboard files run apart under openbox:

| | Passed | Failed | Skipped | Expected failure |
|---|---|---|---|---|
| `main` | 2840 | 33 | 32 | 0 |
| PR #80 | 2876 | 33 | 32 | 3 |

The 33 failures are the same tests on both: 30 need Windows, 3 in `test_vps_lemmatize_deploy_preflight.py` need a server-like setup ([how](../procedures/HOW_TO_RUN_TESTS.md)).

## For the next agent

- Wait for the Tech Lead's review of PR #80. Do not merge it, change `APP_VERSION`, release or deploy.
- After a merge: update this status, [current_state.md](../current_state.md), [roadmap.md](../roadmap.md) and [ACTIVE_HANDOFF.md](../agent_playbook/ACTIVE_HANDOFF.md).
