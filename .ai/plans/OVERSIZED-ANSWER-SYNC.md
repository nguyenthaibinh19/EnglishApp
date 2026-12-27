# An answer longer than 500 characters must not block sync

> Status: **Tech Lead accepted and MERGED on 2026-12-27 (PR [#76](https://github.com/nguyenthaibinh19/EnglishApp/pull/76)), not released.** Tested on Linux. Windows and the packaged EXE are not tested. Problem as found: [backlog record](BACKLOG-OVERSIZED-ANSWER-SYNC.md). Desktop only. The server, its database and the sync contract do not change.

## The problem

The server accepts at most 500 Unicode code points in each text of a vocabulary attempt (`word_snapshot`, `user_answer`, `expected_answer`, `prompt`; [ADR-022](../decisions/ADR-022-event-first-automatic-account-sync.md)) and answers HTTP 400 to a longer one. The desktop app saves the answer without a length check, sends waiting answers in order, and ends the whole round at the first refusal. The refused answer stays first, so every later round stops there too.

On that PC, later answers are never uploaded, progress from other PCs is not downloaded and study preferences do not sync. The learner only sees "Syncing…". Nothing is lost locally.

`prompt` is the meaning of the word. A saved word with a meaning over 500 characters therefore has the same effect with every answer, however short.

## Behavior

1. **The app checks the length before sending**, with the server's own limit and way of counting. A too long answer is *held*: it is not sent, and the round goes on with the next one.
2. **The check runs on the outbox, not when the answer is saved.** Answers that are already stuck in an installed version are released by the update itself.
3. **Nothing is shortened, deleted or rewritten.** The held answer keeps its full text and its event ID, and its outbox row stays `pending`. "Held" is worked out from the row each time and is not stored.
4. **An answer that the server refuses with HTTP 400 for another reason is set aside too**, in memory, until sync starts again (next start of the app or sign-in). It is tried once per start, not in every round. Every other error still ends the round, as before.
5. **The learner is told.** When all else is up to date, the state is "Partly synced" instead of "Synced". The account card names the word, says that the item is only on this PC, and says what helps: a shorter answer, or a shorter word or meaning. Logging out names held answers apart from answers that still wait.
6. **The word's schedule stays usable.** The local view adds waiting answers on top of the account's progress. A held answer would stay on top for ever and reset the streak after every later correct answer. Once the account has a later answer for that word, the held one still counts in the totals but no longer sets the streak or the due date.

## Trade-offs

| Choice | Gain | Cost |
|---|---|---|
| Hold instead of upload | No contract change, no altered learning data | The held answer does not reach other PCs or their Mistake Book. The account's totals lack it, so this PC can show one answer more. A held wrong answer does not reset the streak in the account. |
| Later answers overtake the held one | One item cannot block the rest | The server order lacks that event. The order of all other events is unchanged. |
| "Held" is computed, not stored | No migration. If the limit is raised in a later version, held answers upload by themselves with the same event ID | Going back to v1.8.0 or older blocks at the same answer again, as it does today. No data is lost, and updating again releases it. |
| "Partly synced" stays while an answer is held | Never claims that everything is in the account | It cannot be dismissed. |
| No limit in the answer box | The answer is graded and kept as typed | A new long answer can still be held. |

ADR-022 lists an over-long answer under "Conflict / Action required". This keeps its rules (blocks "Synced", applies to that event only, no endless retry) with its own state, because the existing conflict text asks the learner to choose between two devices, and there is no such choice here.

## Not implemented

**Tech Lead, 2026-12-27:** the server limit stays at 500 characters; nothing is truncated or deleted, and the payload is not expanded. So A and B are not to be built. C and D would need their own decision.

- **A. Raise the server limit**, so that held answers reach the account. Expanded payload and a changed ADR-022 contract; needs a server deployment before the desktop release, and new totals for storage and the 32 KB request limit.
- **B. Upload the event with a note in place of the long text.** The totals would be right everywhere, but other PCs would show a text that the learner did not type. Contrary to the decision to keep wrong answers verbatim. Not recommended.
- **C. Let the learner dismiss the notice, or delete the held answer.** A new retention rule and stored state.
- **D. A length limit in the answer box or in the word editor.** Prevents new cases, but changes study screens and is not needed to unblock sync.

## Known limits

- **Older bug, needs its own fix and review:** `_rebuild_provisional_unlocked` in `app/account_local_store.py` counts an uploaded answer again when the account has a newer one for the same word (`o.ack_state_version < confirmed_version`; ADR-022 defines the opposite). On `main` at `10ffbd8`, four correct answers to one word, each synced, give 7 answers and streak 7 on that PC and 4 and 4 in the account, so the word comes back too late. This change neither causes nor corrects it. **P1 before the next desktop release** (Tech Lead, 2026-12-27), in its own pull request.
- Found by reading the code, not fixed here: a *vocabulary* upload that the server refuses (for example a saved word over 32 KB) also ends the round.
- How many learners have such an answer is not known. No production data was looked at.

## Tests

`tests/test_oversized_answer_sync.py` runs the real client, sync worker and account server on localhost: the reported case, each text field, Unicode at the limit, existing outboxes, offline and reconnect, a lost reply, account switching, other refusals, the local schedule and the texts for the learner.
