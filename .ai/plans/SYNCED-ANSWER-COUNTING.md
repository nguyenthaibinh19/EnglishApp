# Each synced answer counts once in the local progress

> Status: **counting: TECH LEAD ACCEPTED AND MERGED 2026-12-27, not released** (PR [#80](https://github.com/nguyenthaibinh19/EnglishApp/pull/80), accepted HEAD `537c8e2bea0f`, merge `cede15d58b19b0a9fe918ffb29952f21f86a370e`, tree `8be5d30351dd64d22e5306984987cd0f807239d4` equal to the accepted one). **Order of waiting answers: TECH LEAD ACCEPTED AND MERGED 2026-12-27, not released** (PR [#82](https://github.com/nguyenthaibinh19/EnglishApp/pull/82), accepted HEAD `a410c86bd2a8`, merge `8bd3b28be4e9cd84b9ef3598c1bc182d4acc269b`, tree `43fda5a90dbef8ad6697ba809fb5c69d7760e4d5` equal to the accepted one). Tested on Linux only; Windows and the packaged EXE are **PENDING**. Desktop only: server, schema and sync contract do not change. Rule: [ADR-022](../decisions/ADR-022-event-first-automatic-account-sync.md), "covered".

## Problem and cause

The PC shows confirmed progress (from the account) plus its own answers that confirmed does not contain yet. `_rebuild_provisional_unlocked` in `app/account_local_store.py` compared the acknowledged version the wrong way round, so it added contained answers again: four synced correct answers gave seen 7 and streak 7, and the word came back too late. The account itself was right.

## Correction

`_UNCOVERED_ATTEMPTS` is the only definition of "not contained yet". An answer of this PC is contained when one of these proves it:

1. It is acknowledged, and confirmed `state_version` is not older than the acknowledged one.
2. Its `server_seq` is not greater than confirmed `last_server_seq`. A download now stores `server_seq` for this PC's own answers too.
3. Confirmed names it as `last_event_id`. Needed for databases of v1.8.0 and older (F1).

A missing `server_seq` alone, or the local order, never counts as proof.

Opening an account rebuilds the words whose stored total does not fit. It needs no connection and has no "done" mark, so it also works after a downgrade and a second update. It changes only `progress_provisional`.

## Tech Lead review of `c738b22c7ca9` (2026-12-27): changes requested, then accepted at `537c8e2bea0f`

### F1, offline upgrade from v1.8.0: corrected, remaining limit accepted

One correct answer, accepted by the server, reply lost, then downloaded by the v1.8.0 store, then opened offline by the new version:

| | seen | correct | streak | interval_days | due_at |
|---|---|---|---|---|---|
| `c738b22c7ca9` | 2 | 2 | 2 | 3 | 4 March |
| Corrected, and expected | 1 | 1 | 1 | 1 | 2 March |

v1.8.0 did not store that the downloaded answer was its own accepted one (`server_seq` stays empty). The worker of v1.8.0 does not reach this state alone, because a failed upload ends the round before the download. It needs a second process on the same database. Versions before v1.7.0 allowed two running copies.

**Remaining limit, accepted by the Tech Lead.** If another PC's later answer to the same word was downloaded as well, confirmed names that answer, and nothing in the old database names the first one as accepted. It counts twice until the next sync, which starts with that upload. Totals can show in some cases how many own answers are contained, but not which ones when more than one waits, and the streak and date depend on that. Not guessed.

### F2, an acknowledgement that overtakes others: accepted protocol limit

Four waiting answers, all accepted, only the third reply applied: seen 6 instead of 4 until the next download. The reply says that the account has three answers, not which ones. If two of them came from another PC, 6 is the right number, and this PC holds exactly the same data in both cases (`test_an_acknowledgement_that_overtakes_others_does_not_say_what_it_contains`).

The app does not reach this state: it uploads one answer at a time in outbox order and stops at the first failure, so the earlier answers are acknowledged first. A held or refused answer is skipped, but the server did not accept it. Two processes on one database keep the order too (`test_two_running_copies_of_the_app_never_acknowledge_out_of_order`). The one theoretical exception is an HTTP 400 that something between app and server sends after the server accepted the answer; the download in the same round corrects it.

Decision (Tech Lead): no code change. If uploads ever run in parallel or in batches, the reply must first name the contained answers, or the download must run before the statistics are rebuilt.

## Order of waiting answers (ADR-022)

**Problem.** Waiting answers were added in the order of `occurred_at`, then of the random `event_id`. When the clock of the PC went back between two answers, or two answers to a word had the same second, the shown streak, interval and date could be wrong until the next sync. Totals and the account were right.

**Correction.** `ORDER BY o.id`, the outbox ID. It is the local commit order: `AUTOINCREMENT` never gives an ID again, the row is written in the transaction that saves the answer, no code deletes outbox rows, and the upload uses the same order, so the server adds the answers in it too. `occurred_at` still gives the time of each review. A guest import already used this order.

**Schedules that are already stored.** Correcting the order alone does not repair them: seen, correct and wrong are right, so the check of the totals finds nothing, and the wrong date stays until the word gets another answer or a sync. Reproduced with the real v1.8.0 store. Opening an account now also looks at words whose waiting answers have a different order by clock than by outbox ID, works those out again and writes only a different result. No sync is needed. Confirmed, attempts, the outbox and other words are not changed, and a second start writes nothing.

**Cost.** Synthetic account with 1,000 words and 20,000 answers: opening takes 0.04 s, as before. Each word with a different order adds about 10 ms at every opening until it is synced (200 such words: 2 s). This needs a clock that went back between two waiting answers to that word.

**Limit.** The review time is still the clock of the PC. With a wrong clock the date is only as good as that clock until the sync, when the server's time replaces it (ADR-022).

## Tests

`tests/test_synced_answer_counting.py`: real client, sync engine and account server on localhost, a clock that only the test moves, expected values worked out by hand. `tests/fixtures/v1_8_0/account_local_store.py` is the unchanged file of tag `v1.8.0` (blob `3459b8af15e0`), and a test checks its hash. Do not edit it.

```text
xvfb-run -a python -m pytest -q tests/test_synced_answer_counting.py
```

57 passed at `e94fabecd7d6`. With the code of `main` `cede15d58b19`, 16 of them fail. The three former strict `xfail` cases pass, and their markers are gone.

Full Linux suite, with restic 0.19.1, and the three keyboard files run apart under openbox:

| | Passed | Failed | Errors | Skipped | Expected failure |
|---|---|---|---|---|---|
| Before PR #80 (`42f202cdede1`) | 2840 | 33 | 0 | 32 | 0 |
| With PR #80 (run at `2e912d937e67`; app and tests equal `main` `cede15d58b19`) | 2876 | 33 | 0 | 32 | 3 |
| Order correction (`e94fabecd7d6`) | 2897 | 33 | 0 | 32 | 0 |

The 33 failures are the same tests each time: 30 need Windows, 3 in `test_vps_lemmatize_deploy_preflight.py` need a server-like setup ([how](../procedures/HOW_TO_RUN_TESTS.md)).

## For the next agent

- Both corrections are in the [v1.8.1 candidate](DESKTOP-v1.8.1-RELEASE.md). Next: the Windows and EXE checklist, on the Tech Lead's word.
- The cost at opening is an optimization for later ([roadmap.md](../roadmap.md)), not part of v1.8.1.
