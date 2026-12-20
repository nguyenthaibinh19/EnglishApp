# ADR-026 Practice records

Status: **Accepted.** Merged by PR #36 at `91d3c60f59c5d26d321433a9334c6af31e09c1a5`. Closeout corrections `5f27db9b946f909fdadc1e07609850848121e60a`. Review checkpoint `440a99ecb316e3a9c69e8c7ef72b591d2ac84b8e`. Not a release. Not in the installed v1.5.0 download.

## Context

Phase 19.1 section 10 and E2 require an append-only practice record for recognition and assisted vocabulary. Those exercises cannot be stored as today's progress events. A progress event is `exact`, `near`, or `wrong`, and the server applies the SRS ladder from it. An assisted success must not be sent as one of those events.

Phase 19.4A already shows the exercises. Independent recall already appends one `LearningAttempt`.

## Decision

A practice event is a separate record. It is not a `LearningAttempt` and it is not an SRS review.

The record format is version 1. Each row has a practice event id, an exercise instance id, a session id, the vocabulary UUID, a supported study language, the actual kind, the intended kind, the support level, the outcome, an observable error class, a UTC occurrence time, and the policy id `adaptive-vocab-session-v1`. That policy id is not an SRS algorithm id.

Introduction is stored as `acknowledged`. Graded recognition and assisted answers are stored as `exact`, `near`, or `wrong`. Support level must match the actual kind: introduction and multiple choice are recognition; missing letters and guided typing are assisted. A near answer is recorded as `near_match`. A wrong answer is recorded as `incorrect_answer`. Spelling, conjugation, word order, vocabulary sense, and grammar are not inferred from a generic wrong answer. The row does not store the learner's typed answer.

The same exercise instance is inserted once. A repeat of that submission returns the stored row only when session id, intended kind, support level, outcome, and error class also match. A contradictory replay is rejected. Rows are not updated. Ordering uses parsed UTC timestamps. Equal timestamps keep append order.

The file is `practice_records.db`. A guest language uses `languages/{code}/practice_records.db`. An account uses `accounts/{user_id}/practice_records.db`. Neither file is `account_study.db`. The caller must pass an explicit, non-empty data root. At 19.4B acceptance, production AppData, protected RC data, and recovery directories were refused for every runtime identity. Resolved paths, including symbolic links and junctions where the platform reports them, must stay under that root. Guest rows are not copied into an account file. Invalid stored rows are skipped on read. They do not crash adaptive startup and they are not rewritten.

Writing a practice row does not call `Progress.record`, does not change SRS fields, does not clear Mistake Book attention, and does not enqueue a Cloud Sync progress event. Independent recall keeps the existing attempt path and does not also write a practice row. If storage fails, the learner is told the practice result was not saved.

The cross-session start rule is conservative. An exact unaided attempt, or an existing mastered streak, still starts at independent recall. Assisted success does not promote a non-mastered word to independent recall. Practice that is older than, or equal to, the latest independent attempt cannot override that attempt. For a new word, the latest recent success starts one step harder and stops at guided typing. Two recent failures at the tail start one step easier. Records older than 14 days, records that fail validation, and records whose format version is not 1 are ignored. The in-session step-down remains two failures. SRS due dates stay on the existing scheduler.

A future sync revision, if practice records are synced, is additive. Old clients and the current server keep accepting only `exact`, `near`, and `wrong` progress events. An unknown practice record on an older server is ignored. It must not block vocabulary sync.

## Why

The learning engine can remember recognition and assisted practice without pretending that practice was an independent review.

## Consequences

Easier: a later session can start from saved evidence. Harder: two local files now exist beside AttemptHistory, and a future deletion or sync pass has to know about both. This phase does not delete old rows and does not sync them. StudyMaster still opens the legacy quiz.

## Do not

Do not write practice rows into `account_study.db`. Do not import guest practice into an account. Do not send a practice row as a progress event. Do not treat assisted success as mastery. Do not diagnose linguistic error classes beyond `near_match` and `incorrect_answer`.

## Amendment — Phase 20 persistence authorization (2026-12-19 docs reconciliation)

The 19.4B refusal of production AppData for every identity is historical. Current merged source (`learning_persistence_policy.py`, `practice_store.refuse_practice_data_root`) authorizes device-local practice persistence under:

- genuine production: exact production AppData after verified production identity;
- production-connected / network-refused RC: exact authorized `20d3-release` mode root;
- development preview, local candidate, isolated 20d2, and synthetic readiness: their isolated authorized roots.

Still refused: production install directory, recovery/incident paths, protected `%APPDATA%\langstudyguard-rc`, retired `20d1-candidate` / `20d2-readiness` as production, guest-to-account import, and Cloud Sync of practice rows. This amendment does not authorize a public release or production-connected execution.

## Amendment — Unified single-exercise vocabulary, F1–F3 boundaries & locked ScreenGuard safety (2026-12-20, TECH LEAD ACCEPTED AT SOURCE-REVIEW LEVEL)

Status: **TECH LEAD ACCEPTED AT SOURCE-REVIEW LEVEL** (`APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`, 2026-12-20; branch `feat/ui-unification`, accepted implementation `c7eb6a7e2baf6a2df84c2555b2de2e80cc837fb1`, reviewed HEAD `bf42d4d3717d64b13037994127a72c7a6e668687`; prior reviewed milestones `8d2f15b1b035`, `96ef8bfcc985`, `4d2aab8c5ba8`, `6c4fb4f84d10`, `9e3af9fa5293`). All original Accepted ADR-026 text above remains unchanged. **Source-review acceptance is not independent QA, PR merge, or public release approval** (PR #47 remains unmerged; independent Codex QA not run; public release remains v1.5.0).

### Context

Owner trial feedback found the 5-step per-word intra-session climb (`introduction -> multiple_choice -> missing_letters -> guided_typing -> independent_recall`) excessive (~25 steps for 5 words). The initial PR #47 implementation (`8d2f15b1b035`) merged the duplicate `Adaptive` / `Từ vựng` buttons and switched to one exercise per word, but Tech Lead review identified merge blockers: recognition/assisted answers emitted `IndependentWrite(mastered=True)`, `FUTURE` fallback and `free_review` could alter SRS, and exercise rotation relied on a 5-second fuzzy timestamp heuristic.

### Corrected design (F1–F3)

1. **One varied active exercise per word per session (no mandatory 5-step climb):**
   - Active pool: `multiple_choice`, `missing_letters`, `independent_recall`.
   - Bounded retries and assistance (`request_assistance` / 2 IR failures -> `guided_typing`) remain available within the session.
2. **Exercise completion vs SRS mastery (F1):**
   - `multiple_choice` (recognition), `missing_letters` (assisted, even without extra hints), and `guided_typing` (assisted) may complete a word in the current session (`words_completed += 1`), emit a device-local `PracticeRecord` + `ExerciseHistoryEntry`, and **never** emit an `IndependentWrite` (`write=None` for both correct and wrong answers).
   - They never call `Progress.record`, never append `LearningAttempt`, never alter SRS `streak` / `due_at` / `interval_days` / `wrong`, and never enqueue a Cloud Sync progress event.
   - `introduction` stays acknowledgement-only (`outcome="acknowledged"`, `write=None`).
   - Only eligible, unassisted `independent_recall` on NEW/DUE words in a `planned` session emits `IndependentWrite` (`exact` -> `mastered=True`, `near` -> complete with `mastered=False`, `wrong` -> requeue with `mastered=False`).
3. **Explicit write-eligibility boundary for `FUTURE` fallback and `free_review` (F2):**
   - `allow_future_fallback` defaults to `False` for strict due/new callers. Unlocked `StudyMaster` passes `True` and `select_session_entries` separates `due_new_ids` from `future_fallback_ids`.
   - `FUTURE` fallback words and `session_purpose="free_review"` sessions are strictly `practice_only` at the domain layer (`AdaptiveVocabularySession`) and defense-in-depth at the UI layer (`main.py` passes `bridge=None, progress=None, attempts=None, on_completed=None` for free review; `AdaptiveSessionBridge` and `AdaptiveVocabularyApp` refuse attaching a completion bridge to `free_review`).
   - Even exact/near/wrong `independent_recall` in `FUTURE` fallback or `free_review` produces `write=None` (counted separately in `practice_only_recall_successes`), preserving SRS `streak`, `due_at`, `interval_days`, and `wrong`, and emitting no authoritative `LearningAttempt` or outbox event.
   - **Owner decision & locked safety hardening (2026-12-19/20, commits `6c4fb4f84d10` / `9e3af9fa5293` / `c7eb6a7e2baf`, `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` at source-review level):** Locked `ScreenGuard` sessions also route Vocabulary to `AdaptiveVocabularyApp(locked=True, required=not review_only, on_emergency=self._force_emergency_terminate)` via `adaptive_vocab_allowed(guard)` and use the same `allow_future_fallback=True` selection policy (keeping `FUTURE` fallback words strictly practice-only with zero authoritative writes). Required locked sessions never expose an ordinary premature `Leave` action (empty/incomplete/stale/write-failed screens recover via non-recursive, idempotent `_recover_to_study_master()` without marking complete so parent `StudyMaster` resumes ScreenGuard enforcement), `_apply_write()` catches persistence exceptions honestly without blindly replaying partial writes, `_close_complete()` wraps completion callbacks with exception-safe `finally` teardown (`_finalize_window_teardown()`, preserving `_bridge_completed` vs `_completion_notified` distinction without rolling back valid evidence and keeping `_emergency_exit()` usable whenever `_window_alive()` is True), confirmed Emergency Exit across parent and all child activities routes through `_force_emergency_terminate()` (resilient to `progress.save()` failure), missing/lost emergency credential recovery remains intact, and unlocked-only `SentencePracticeApp` stays disabled when locked (`adaptive_unlocked_allowed(guard)` stays `False`). `VocabQuizApp`'s legacy practice/manager subviews are migrated to CustomTkinter for UI consistency.
4. **Additive `exercise_history` table & purpose-aware bounded LRU rotation (F3):**
   - `practice_records.db` keeps `meta.schema_version = 1` and the `practice_records` table unchanged, and adds an additive `exercise_history` table (`history_id INTEGER PRIMARY KEY AUTOINCREMENT`, `exercise_instance_id UNIQUE`, `session_id`, `vocab_id`, `language_code`, `actual_kind`, `intended_kind`, `review_purpose`, `occurred_at`, `owner_scope`) — storing **no** raw learner answer text and **no** fake `LearningAttempt`s.
   - **Reproduced starvation scenario (resolved in `4d2aab8c5ba8`):** Prior commit `96ef8bfcc985` mixed `planned`, `free_review`, and `future_fallback` rows inside `_ordered_recent_actual_kinds()`. Repeating `planned -> free_review -> free_review` for 6 days caused `planned` to emit `missing_letters` all 6 times (`0` authoritative `independent_recall` opportunities) while `independent_recall` occurred only in `free_review`.
   - **Purpose-aware fix:** For an eligible NEW/DUE word in a `planned` session, `_ordered_recent_actual_kinds` filters `exercise_history` to `review_purpose == "planned"` (and does **not** fall through to legacy `practice_records` once any `exercise_history` row exists for that word/language). Practice-only sessions (`free_review` / `future_fallback`) continue seeing all `exercise_history` rows to preserve immediate cross-purpose variety without interfering with the planned rotation guarantee.
   - Pre-history legacy attempts (`< earliest_ts`) and strictly-later attempts (`> latest_ts`, e.g., locked `VocabQuizApp`) remain preserved in chronological order; legacy v1 databases without `exercise_history` open cleanly without losing historical `PracticeRecord` rows and fall back deterministically by `(parsed_utc, source_rank, index)`.
   - **Guarantee & conditions:** When all three active kinds are feasible and local `exercise_history` is persisted, every feasible kind (including authoritative `independent_recall`) is selected at least once every `<= 3` eligible `planned` sessions in which that word is selected and submitted (not abandoned). Infeasible kinds are skipped safely.
   - **Not guaranteed:** across different devices (history is device-local), when practice storage is unavailable, when a session/exercise is abandoned, or for words never selected into a `planned` session.

### Account Sync, limitations & compatibility

- `practice_records` and `exercise_history` remain **device-local only** (never in `account_study.db`, never enqueued into the Cloud Sync outbox, server progress-event contract unchanged).
- Because rotation history is device-local, exercise order across different PCs is not guaranteed to be identical.
- Older `practice_records.db` files lacking `exercise_history` open safely (`exercise_history_for_vocab` returns `[]` on missing table; `_prepare()` creates the table idempotently).
- No weighted SRS algorithm is introduced in this task.
- Open note: the locally installed EXE (`8432D68B…`, built from `6c4fb4f84d10`; historical `8d2f15b1b035` build `7875692B…` was replaced during Owner trials) predates `9e3af9fa5293` and `c7eb6a7e2baf` and remains untouched pending explicit Owner authorization. Public GitHub Release remains **v1.5.0**.
