# ADR-033 Cloud Sync stays automatic, and exact mistakes follow the learner

Status: **Accepted as product direction** (Owner, 2026-12-25). **Not implemented by this ADR**, and it authorizes no code change. Builds on [ADR-004](ADR-004-learning-attempt-history.md), [ADR-005](ADR-005-mistake-book-semantics.md), [ADR-018](ADR-018-account-cloud-sync.md) and [ADR-022](ADR-022-event-first-automatic-account-sync.md) and replaces none of them.

Numbering: ADR-031 and ADR-032 are used by the open Microsoft Store drafts (PR #66 to #70), so this is 033.

## Context

A privacy review on 2026-12-25 asked whether Cloud Sync needs a switch, and whether the server needs the learner's typed answers. Today a signed-in desktop account syncs by itself. Each finished vocabulary answer is stored with the word, the question, the expected answer and the exact typed answer. The Mistake Book shows that typed answer.

Leaving the text out would store less, but a learner on a second computer would no longer see what they had typed.

## Decision

1. Cloud Sync stays **automatic** for eligible signed-in desktop accounts.
2. No separate on/off switch for Cloud Sync is requested now.
3. Guest Mode stays available for local study without account sync.
4. **Before signing in**, users get clear and accurate information about automatic sync. It must say that answers waiting on the PC from offline study are uploaded too.
5. Exact incorrect answers stay available on all of the learner's devices through the Mistake Book.
6. A learner who signs in on another computer can see the actual incorrect answer typed on the first one, for that mistake.
7. The question and the expected answer are kept where they are needed to understand the mistake.
8. Historical or waiting answers are not removed just to make GDPR work simpler.
9. It is to be assessed whether exact **correct** answers and redundant text fields need to stay on the server without a time limit.
10. The mastery behaviour of the Mistake Book does not change without a separate Owner approval: an item leaves the list when its latest attempt is mastered (ADR-005).
11. Cloud Sync data does not automatically become research, analytics or model-training data.
12. Research stays a separate future purpose. It needs a documented lawful basis, suitable transparency, and a separate valid permission where one is needed.

**Note, 2026-12-26 (Owner and Tech Lead), on points 1, 2, 4 and 5:** confirmed. The information is also shown when a saved session reopens, and the first time after an upgrade it comes before the next upload. It is information, not a consent checkbox. Postponing it or changing accounts must not lose waiting answers, and the emergency exit keeps working. The work is in its own pull request.

**Note, 2026-12-27, on points 4 and 5:** the information in the app is merged (PR #72, [ADR-035](ADR-035-sync-notice.md)) and not released; the website is open. Exception to point 5: an answer with a text over 500 characters stays on the PC where it was typed ([behavior](../plans/OVERSIZED-ANSWER-SYNC.md)). It no longer blocks later answers (PR #76).

## What this is not

This is a product direction. It is **not** a legal finding that Article 6(1)(b) GDPR covers every field or every retention period. The Owner's D1 approval of 2026-12-22 does not settle that either.

## Open: necessity assessment

| Data | Position |
|---|---|
| Exact incorrect answer, with the question and expected answer needed to understand it | Kept and synced by this decision. The legal ground and the period are still to be assessed |
| Exact correct answers | To be assessed |
| Text that repeats the synced word or meaning | To be assessed |
| Period for detailed answer history | None set. To be decided |

## Consequences for later work

- Data minimization must be designed around points 5 to 8. Dropping the typed answer from every attempt is not an option.
- An answer that is too long for the server must not block later answers. The fix must not silently shorten or drop it: ADR-022 forbids truncation on the server.
- Older app versions still send every field, so a server change has to accept them.
- The information before sign-in, in the app and on the website, needs its own task. The website is a separate repository.
- Status and other follow-ups: [roadmap.md](../roadmap.md), "Privacy follow-up".

## Do not

- Do not add a sync switch, remove typed answers, or shorten history on the basis of this ADR.
- Do not reuse synced answers for research, statistics or training.
- Do not cite this ADR as legal approval.
