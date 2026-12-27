# Backlog: an answer longer than 500 characters blocks later sync

> Status: **CORRECTED by PR [#76](https://github.com/nguyenthaibinh19/EnglishApp/pull/76), merged 2026-12-27, not released.** Current behavior, trade-offs and limits: [OVERSIZED-ANSWER-SYNC.md](OVERSIZED-ANSWER-SYNC.md). Kept as the record of the problem as found on 2026-12-26; the text below describes `main` before the correction, and released versions up to v1.8.0 still behave this way.

## What happens

The server accepts at most 500 characters in each text of a vocabulary attempt (`_MAX_ATTEMPT_TEXT` in `app/sync_store.py`) and answers HTTP 400 to a longer one. The desktop app does not check the length when it saves an answer. `AccountSyncEngine._push_progress` sends waiting answers in order, and the refusal ends the whole sync round. The refused answer stays first, so every later round stops at the same place.

## Reproduction (synthetic data, local test server, Linux, sync code as on `main` at `10ffbd8263a8`)

1. Sign in to a test account with sync access.
2. Answer a vocabulary word with 501 characters, then answer another word normally.
3. Let sync run several rounds.

Observed: every progress request carries the 501-character answer and is refused. The second answer is never sent. Two answers stay waiting, and the status stays "Pending".

## Effect

- **Later answers** of that account on that PC are not uploaded, so they do not reach the Mistake Book on another PC.
- In the same round the app also does not reach the download of progress from other PCs or the sync of study preferences. Vocabulary still syncs, because it goes first.
- The learner is not told why. The app sends the same refused answer again in every round.
- **Nothing is lost on the PC.** The long answer and the later ones stay in the account's local history and in its outbox.
- Not measured: how many learners have such an answer. No production data was looked at.

## What a fix must do

- **Release answers that are already stuck.** Outboxes of installed versions can hold such a row, so a length check for new answers is not enough.
- **Never shorten the answer silently, and never drop it silently.** Exact wrong answers stay as typed ([ADR-022](../decisions/ADR-022-event-first-automatic-account-sync.md) and the Owner's decision of 2026-12-25). If one answer cannot be sent, the learner must be able to see that.
- Let the later answers, the progress download and the preferences continue when one answer is refused.
- Keep event IDs, so that nothing is sent twice.
- A higher server limit changes the server and the sync contract and needs its own approval.

## Regression tests that the fix needs

- 500 characters are accepted; 501 characters do not block the next answer. The same for the other texts of an attempt.
- Characters outside the basic range (emoji) at the limit: the server counts Unicode code points.
- An outbox made by an older version with a stuck row recovers after the update, and the full text is still on the PC.
- Progress from another PC and preferences still arrive while one answer is refused.
- No event is sent twice, and none goes to another account.
