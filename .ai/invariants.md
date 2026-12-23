# Invariants

Rules that must not be broken casually. Tests encode many of these; this file states them for agents and humans.

## Stable vocabulary identity

```text
vocab_id is immutable.
```

- Editing `word` / `meaning` / alternatives must **never** regenerate the ID.
- Rename must preserve Progress, SRS, Attempts, Mistake Book linkage, and Word Detail history.
- See [ADR-009](decisions/ADR-009-stable-vocabulary-identity.md).

## Vocabulary lexical schema

Canonical **local** fields:

```text
meaning
alternatives
part_of_speech   (optional)
examples         (optional; structured)
pronunciation    (optional; ipa only for now)
forms            (optional; small controlled set)
```

Not as primary persisted names:

```text
vi
alt
type
example   (legacy string — migrate to examples[])
```

Legacy fields may remain supported for **reading/migration** only. New writes use canonical fields. Enrichment fields do not affect answer matching. See [ADR-010](decisions/ADR-010-vocabulary-model-v2.md), [ADR-011](decisions/ADR-011-vocabulary-enrichment-model.md).

## Enrichment never silently overwrites

```text
External enrichment must NEVER silently overwrite canonical vocabulary data.
```

- Suggestions arrive as ephemeral `EnrichmentDraft`.
- Learners review and explicitly apply selected fields.
- Missing draft fields must not clear existing canonical values.
- See [ADR-012](decisions/ADR-012-enrichment-review-before-apply.md).

## Progress / SRS

- Progress state follows vocabulary ID (progress.json v3).
- SRS **future** items must not be reported as **due** in Daily Study / Home.
- Legacy missing `due_at` remains due (current Phase 8 behavior).
- Long-term due ≠ within-session requeue.

## Mastery semantics

Current mastery-compatible success (`LearningAttempt.correct` / Progress `correct` increments):

```text
verdict == exact
AND
hint_used == False
```

Near answers and hint-assisted exact answers are **non-mastered**. Do not casually redefine `LearningAttempt.correct`.

## Adaptive vocabulary preview

- Phase 19.4A is merged source and is not in the installed v1.5.0 download. Public v1.5.0 Study and locked sessions stay on the legacy quiz.
- Proposed v1.6.0 merged source authorizes **unlocked** Adaptive for genuine production and production-connected RC after identity/root checks. Locked ScreenGuard sessions still keep `VocabQuizApp`. `LG_ADAPTIVE_STUDY` remains a development/preview opt-in, not the production activation mechanism.
- Introduction, multiple choice, and assisted practice do not write an attempt or SRS progress. Only a submitted independent recall uses the existing attempt path.
- An incomplete missing-letter answer is not a failed exercise and does not move the session ladder. A completed assisted answer still does not write SRS.
- Phase 20 runtime modes are mutually exclusive and fail closed: conflicting markers must not fall back to another activation route. Local-candidate markers never authorize production AppData. Isolated `20d2-readiness` RC requires verified development channel + explicit data root before settings/services; it is network-disabled and is not production-connected RC smoke. Practice/Sentence stores open only after the persistence policy validates account, language, environment, and data root; refusals are storage-unavailable outcomes. Injected AI transports must validate GradeResult field types/bounds; fake/simulated AI must never appear on the ordinary production learner path. Legacy target-word grading is not authoritative exercise-specific grammar grading.
- Phase 20.3B R4 activation: independent frozen EXE-layout anchor; `LG_AUTHORIZED_RC_ROOT` must match; network-refused RC root exact `<base>/data`; connected RC root exact `<base>/data-connected`; genuine production AppData exact and separately authorized; strict path resolution; reparse refusal; authorization before migration/settings. Incomplete migration must not succeed as the authorized root. Actual frozen R4 EXE and production-connected execution remain **NOT STARTED**.
- **Owner product update & F1–F3 locked safety hardening (2026-12-19/20, merged on `main` `9c5bfed5cdd1`, released in `v1.6.0` — `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` at source-review level; independent Codex QA not run):** Both unlocked and locked `ScreenGuard` vocabulary flows use Adaptive Vocabulary (`adaptive_vocab_allowed(guard)`), assigning **1 varied active exercise per word per session** (`multiple_choice`, `missing_letters`, or `independent_recall`) using **purpose-aware** bounded LRU rotation over feasible kinds: eligible `planned` words filter `exercise_history` to `review_purpose == "planned"` so `free_review` / `future_fallback` cannot starve authoritative `independent_recall` (guaranteed `<= 3` eligible submitted planned sessions for that word when all 3 kinds are feasible and local history is available; not guaranteed across devices, unavailable history, abandoned exercises, or unselected words). Exercise completion is strictly separate from SRS mastery: `multiple_choice`, `missing_letters`, and `guided_typing` may complete a word in-session and persist device-local `PracticeRecord` + `ExerciseHistoryEntry` rows, but emit **`write=None`**. Only eligible unassisted `independent_recall` on NEW/DUE words in a `planned` session emits `IndependentWrite`. Both unlocked and locked Vocabulary use `allow_future_fallback=True` while keeping `FUTURE` fallback words and `free_review` strictly practice-only. Under required locked `ScreenGuard`, `AdaptiveVocabularyApp(locked=True, required=True)` blocks premature close and ordinary `_leave()`, exposes system recovery (not ordinary Leave) on empty/incomplete/stale/failed screens without marking Vocabulary complete, uses a non-recursive exception-safe terminal lifecycle (`_finalize_window_teardown()` guarantees store cleanup & window destruction even if `bridge.note_finished()` or `on_completed()` raises, preserves `_bridge_completed` vs `_completion_notified`, keeps `_emergency_exit()` usable while `_window_alive()` is True, handles `apply_independent_write` exceptions without blind replay), preserves missing/lost credential recovery, suppresses unlocked-only `SentencePracticeApp`, and routes confirmed Emergency Exit through `StudyMasterApp._force_emergency_terminate()` so `progress.save()` failure cannot block exit.

## Sentence practice (19.5A/B closed)

- Sentence submissions must never create vocabulary `LearningAttempt` rows, call `Progress.record`, change SRS, clear Mistake Book attention, write PracticeRecord v1, or enqueue vocabulary progress outbox events.
- Reviewed `accepted_answers` are curated content. Outcomes distinguish reviewed correct, definite incorrect, incomplete, unlisted, provisional accept/correct, unavailable, and ungraded.
- Incomplete word-bank input is not a failed exercise. Unlisted open-writing / guided alternatives are not definitive wrong unless a template violation is evidenced.
- Claim conjugation/article/word-order only with sufficient evidence; otherwise use neutral guidance.
- Unavailable AI is not a learner failure. Fake/simulated grading must be labeled as development-only — not a live AI call.
- AI grades are provisional and must not become answer keys or validated grammar rules. Malformed GradeResult fields yield ungraded — not wrong.
- Structured sentence feedback is App-domain and trust-boundary validated. Do not change `GradeResult` required fields or deployed `/api/grade`. Do not invent error classes from score alone. Do not trust unrelated grammar_rule_id values.
- SentenceSkillRecord is a separate append-only local file (`sentence_skill_records.db`). Do not store raw learner sentences, raw AI responses, or corrected text. Do not sync it yet. Do not write it into `account_study.db` or `practice_records.db`. Provisional AI evidence must not drive selection.
- Progress counts distinct achieved levels, not raw correct tallies. Abandon and missing content are not successful completion.
- App exit, account switch, language change, and return to Home must close sentence windows and invalidate deferred Reading/Listening transitions.
- Sentence Practice uses the same unlocked Adaptive runtime gate. Public v1.5.0 does not include it. Locked ScreenGuard sessions do not open it. Development preview still requires isolated `LG_DATA_DIR` when using `LG_ADAPTIVE_STUDY`. Proposed v1.6.0 unlocked genuine-production / production-RC authorization does not make Sentence Practice a locked-session or public-release path.
- Only Dutch A1 ships a curated pack in 19.5A/B; do not claim complete multilingual grammar coverage or expert linguistic validation.

## Library / Progress / Settings presentation (19.6)

- Words / You / Settings are presentation over existing stores — not a new learning engine. Do not recalculate SRS or mastery in widgets.
- Due reviews (`FILTER_DUE` / To review) must not be conflated with Mistake Book attention.
- FreeHome library reuse: switching study language must destroy the previous library window; never lift or edit another language’s vocabulary.
- Account switch must close library, word detail, progress, settings, and conflict windows; do not start a second sync-status poller.
- Progress / You rendering must not create vocabulary attempt, SRS, or outbox learning events. Explicit Practice these words and Add/Edit keep existing authorized write paths.
- Word Detail mutations must resolve by captured vocabulary UUID under the original account/language binding. Do not mutate a different word at a stale store index after reorder, delete, or sync refresh. Reject stale enrichment callbacks.
- Sentence-practice summary reuses the Adaptive Study activation guard. It is read-only and device-local. Do not fabricate grammar mastery. Open only an already-authorized persistence root; do not create a sentence-skill database merely to render emptiness. Do not expose exception text or filesystem paths to learners.
- Guest Import consent binds to the approved account and language. Invalidate on account/language change and Home→Study. Revalidate before grant/import. Never auto-import.
- Settings must not invent preference keys, fabricate Synced status, or cloud-sync practice/sentence history. Show conflict / guest-import actions only when eligible. Never show emergency codes in titles, logs, or screenshots.

## Adaptive Study integration (19.4C historical + Phase 20)

- Historical 19.4C: Adaptive Study required `LG_ADAPTIVE_STUDY=1` and a validated isolated `LG_DATA_DIR`. That opt-in remains the **development preview** path.
- Current proposed v1.6.0 source: unlocked Adaptive also activates for authorized genuine production and production-connected RC. Locked ScreenGuard sessions keep `VocabQuizApp`. Frozen public v1.5.0 remains classic.
- Do not reinterpret a locked required Study child as unlocked merely to open Adaptive Vocabulary.
- Due/new eligible unique vocab ids must equal `planned_vocab_count`. Do not silently shrink the target or pad with future reviews / invalid ids.
- Unique independent successes satisfy that N; recognition/assisted do not. Independent success without an authoritative write must not complete the session.
- Vocabulary completion must not auto-complete Reading or Listening.
- Adaptive windows bind account generation, language, and data root. Late callbacks must not write a previous account's store. Same-language repeats lift; language changes close the bound window.
- Practice `unavailable` must not be reported as saved.
- **Owner product update & F1–F3 locked safety hardening (2026-12-19/20, merged on `main` `9c5bfed5cdd1`, released in `v1.6.0` — `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` at source-review level; independent Codex QA not run):** `StudyMaster` renders a single `Vocabulary` / `Từ vựng` button per language row (removing the duplicate `Adaptive` button) and routes it to `open_adaptive_vocab_section` whenever `adaptive_vocab_allowed(guard)` is True (both unlocked and locked `ScreenGuard` sessions; `SentencePracticeApp` remains unlocked-only via `adaptive_unlocked_allowed(guard)`). `StudyMaster` calls `build_integrated_session(..., allow_future_fallback=True, session_purpose=...)` for both unlocked and locked sessions (default `allow_future_fallback=False` preserved for strict due/new callers). `select_session_entries` tags `due_new_ids` vs `future_fallback_ids`; `FUTURE` fallback and `free_review` (opened after today's target is complete, with `bridge=None, progress=None, attempts=None, on_completed=None`, `required=False`) are strictly practice-only. `AdaptiveSessionBridge` and `AdaptiveVocabularyApp` support `locked=True` for planned required sessions while refusing to attach a completion bridge to `free_review`, separating ordinary `_leave()` from system-driven `_recover_to_study_master()`, ensuring non-recursive exception-safe teardown, and routing confirmed parent/child Emergency Exit through `_force_emergency_terminate()` (best-effort save, never blocking exit).

## Practice records

- Recognition and assisted vocabulary events belong in `practice_records.db`. They do not belong in `account_study.db` or AttemptHistory.
- A practice row must not call `Progress.record`, change SRS, clear Mistake Book attention, or enqueue a Cloud Sync progress event.
- Independent recall remains the only vocabulary path that appends a `LearningAttempt`.
- Guest practice is not imported into an account. An exact unaided attempt still outranks assisted practice for the next start, and assisted success does not make a non-mastered word mastered.
- Practice that is older than, or equal to, the latest independent attempt cannot override that attempt's starting-level evidence.
- Observable error classes stay conservative: `near_match` and `incorrect_answer`. Do not invent unsupported linguistic diagnoses.
- The practice store refuses production **install** dirs, recovery directories, and the protected `%APPDATA%\langstudyguard-rc` folder for every identity. Production **AppData** is refused unless genuine production identity is verified and the root is the exact authorized production AppData path.
- Production-connected RC persistence is allowed only under the exact authorized `20d3-release` mode root (`data` or `data-connected`). Retired trial roots and recovery paths remain refused.
- Integrated sessions open the account/guest practice file for the captured identity. They must not use the standalone 19.4B preview database as the live app store. Fail closed on stale account/language/root bindings.
- **Owner product update (2026-12-19, branch `feat/ui-unification`, corrected commit `96ef8bfcc985` — `DEVELOPER-TESTED`, `PENDING TECH LEAD REVIEW`):** `practice_records.db` remains a separate device-local append-only SQLite file (`meta.schema_version = 1`; never inside `account_study.db`, never imported from guest, never synced to the outbox) and adds an additive `exercise_history` table (no learner text, idempotent by `exercise_instance_id`) for monotonic bounded rotation across all rendered exercise kinds (including practice-only `independent_recall`). Recognition, assisted, `FUTURE`-fallback, and `free_review` submissions emit zero `LearningAttempt` / `Progress.record` / outbox writes. See proposed amendment in [ADR-026](decisions/ADR-026-practice-records.md).

## Mistake Book

- Latest **mastered** attempt → item does **not** currently need attention.
- Latest **non-mastered** attempt → item needs attention.
- Not a permanent dump of every historical error.

## AI security

- Production AI credentials stay server-side.
- Never embed the server OpenAI API key into the frozen desktop executable, settings, logs, or test fixtures.
- OpenAI provider parameter compatibility & deployment privilege boundaries (merged on `main` via PR #49 `912c62bf1e27`, accepted impl `039dbdad6fc9`, `TECH LEAD ACCEPTED`; production deployment NOT STARTED, live verification PENDING): reasoning-capable models (`gpt-6*`, `gpt-5*`, `o1*`, `o3*`, `o4*`) must use `max_completion_tokens` (never legacy `max_tokens`), enforce bounded task-specific output limits across all five AI operations (`grade=700`, `reading=4096`, `listening=600`, `enrich=512`, `lemmatize=160`), must not receive unsupported `temperature` / sampling parameters, default `gpt-6-luna*` to `reasoning_effort="none"` (with fail-closed validation on `OPENAI_REASONING_EFFORT`), and fail closed unconditionally on non-empty `refusal` or `finish_reason="content_filter"` (regardless of whether parseable JSON content is also present) as well as empty, truncated (`finish_reason="length"`), or non-object JSON responses cleanly via `AIError`; legacy `gpt-4o-mini` remains backward-compatible without `reasoning_effort` for safe staged migration and `.env` rollback. Production deployment (`deploy_lemmatize_update.sh`) must never execute `guard`-writable Python (`APP_DIR/venv`) as `root` (root helpers use root-owned `/usr/bin/python3 -I` stdlib-only), must never perform privileged path-based `cp`/`chown`/`chmod`/`rm`/`mv`/`mkdir` on `guard`-writable `APP_DIR` (all `APP_DIR` staging, backup reads, deployment writes, `.env` updates, and rollback restores/removals drop privileges to `APP_USER` and use `dir_fd` + `O_NOFOLLOW | O_DIRECTORY` + `lstat` symlink rejection + atomic `O_CREAT|O_EXCL|O_NOFOLLOW` + `renameat`, while preserving root-only `0700`/`0600` backup confidentiality), must store migration backups in `/var/backups/language-guard-admin/updates` (outside `guard`-owned `/var/backups/language-guard`, validating every ancestor from `/`), must preserve `/etc/caddy/Caddyfile` and website routing byte-for-byte in `--ai-only` mode, must reject ambiguous `.env` `OPENAI_MODEL` declarations before mutation, must never request `Environment` or `EnvironmentFiles` from `systemctl show` into process arguments (verifying runtime model via `MainPID` + `/proc/<MainPID>/environ` allowlisted non-secret keys + `settings.json` + `.env` with zero secret exposure), and must never suppress rollback `.env` read failures.
- AI vocabulary enrichment is advisory only (draft → review → Apply); see [ADR-013](decisions/ADR-013-ai-vocabulary-enrichment.md).

## Public Beta account, privacy/18+, identity non-reuse, quota & rollback safety (Production deployed: PR #51 at `7994dc59f467`, 2026-12-22, signup CLOSED; impl `5a5e8742eca8` + `d2b88f5b6038` + `14078cade23d` `TECH LEAD ACCEPTED`, merged on canonical `main` at `f90176cadc05`)

- **18+ eligibility & data minimization:** New Public Beta registration (`POST /api/register`, `start_registration`, `stage_registration`, `verify_registration`) MUST enforce explicit strict-boolean `"age_confirmed_18_plus": true` (replaces prior 16+ threshold). Missing, `false`, or non-boolean declarations fail closed (`400` / `ValueError`). Unsolicited DOB or identity-document fields are refused (`400`); only boolean `age_confirmed_18_plus` + UTC `age_confirmed_at` are persisted. Existing legacy and pre-PR-#51 accounts stay untouched (`age_confirmed_18_plus = 0`).
- **Account identity non-reuse & GDPR erasure safety (PR #51 F1):** Previously allocated `users.id` values MUST NEVER be assigned to new accounts — including after raw manual SQL `DELETE FROM users` — enforced via monotonic `schema_meta['last_allocated_user_id']`, atomic `_allocate_next_user_id()` inside `BEGIN IMMEDIATE`, and SQLite `AFTER DELETE`/`AFTER INSERT` triggers on `users`. Manual GDPR erasure MUST use `account_store.erase_account_records()` to clean all account, session, OTP, data-request, `study_sync.db` (including `sync_meta` `user_preferences_v1:<uid>`), `ai_quota.db`, `lemmatize_quota.db`, and hashed `auth_limits.db` records while recording only the integer `user_id` and time in `erased_user_ids` (pseudonymous operational records, not anonymous data). Any disaster backup restore MUST run `account_store.reconcile_after_restore()` before restarting the service so erased user data cannot be resurrected.
- **Account ID recovery boundary (PR #51 recovery closure `d2b88f5b6038`):**
  - Every `users` insert must reserve its ID in the same transaction (`_allocate_next_user_id()`); `trg_users_require_reserved_id` in `accounts.db` aborts any other insert. This binds rolled-back code too: under PR #50 existing accounts work, but web and admin account creation is impossible until PR #51 or later is back.
  - `accounts.identity-ledger.json` (beside `accounts.db`, mode `0600`) is written **before** the matching commit. It may be ahead of the database, never behind. A linked database whose ledger is missing, unreadable, foreign or older MUST NOT create accounts, and MUST NOT get a new ledger automatically.
  - `connect()` refuses an `accounts.db` that contains an account the ledger records as erased.
  - An erasure is finished only when `erase_account_records()` returns `complete: True`. The databases are not atomic together; a failed run is repaired and repeated. Never delete an `erasure_journal` row by hand.
  - **Allocation boundary (`14078cade23d`):** account creation MUST also refuse when `study_sync.db`, `ai_quota.db` or `lemmatize_quota.db` holds data for an ID above the ledger's high-water mark, or cannot be read. Never advance the ledger to match. Sign-in and study requests do not run this check.
  - **Erasure precondition (`14078cade23d`):** `erase_account_records()` MUST NOT delete anything unless the ledger is present, valid, linked to this database and not older than the data.
  - **`auth_limits.db` after an erasure (`14078cade23d`):** its rows are hashes of names and emails, which are not kept after an erasure. A finished cleanup writes the receipt `meta['erased_user:<user_id>']` there. Without the receipt, cleanup MUST stay incomplete until every row from before the erasure is older than the longest rate-limit window (24 hours). Never bulk-delete unexpired rows without Owner and Tech Lead approval.
  - `reconcile_after_restore()` MUST NOT return if any single erasure is incomplete.
- **AI data minimization, `store=False` & retention accuracy:** None of the 5 AI routes (`/api/grade`, `/api/reading`, `/api/listening`, `/api/enrich`, `/api/lemmatize`) may forward account identifiers (`user_id`, `username`, `email`), passwords, OTPs, Bearer tokens, or OpenAI `user`/`metadata` fields to OpenAI. `OpenAIProvider` explicitly sets `store=False` on official OpenAI endpoints (`base_url=None` or `*.openai.com`) and omits `store` on custom third-party `OPENAI_BASE_URL` endpoints. Distinguish OpenAI data sharing (disabled across all 3 categories), API content storage (`store=False`), and OpenAI's DPA/API abuse-monitoring retention; distinguish count-based rolling backup retention (`KEEP = 14` newest snapshots, not guaranteed 14-day wall-clock expiry), time-based 14-day quota pruning, paused/unconfigured offsite backups, and manually cleaned root-owned pre-migration archives; use **one month** (GDPR Art. 12, with legal exceptions) for data-request fulfillment; never claim an unverified OpenAI dollar budget as a hard cap (rely on verified `AI_GLOBAL_DAILY_LIMIT=600` + `AI_EMERGENCY_DISABLE=1`). Optional learning analytics remain disabled (no collection endpoints/telemetry; Cloud Sync unaffected).
- **GDPR operations and retention claims:**
  - **Clean-up and secure deletion (merged via PR #55, not deployed):** `purge_expired_records()` deletes only rows without any remaining effect. It MUST NOT create, migrate or repair a database or the ledger, so it never uses `connect()`; counting uses read-only connections only. It MUST refuse, before any change, when an existing database is empty, foreign, incomplete or damaged, when it holds a trigger, foreign key or virtual table that the server does not create, or when the identity ledger is not trustworthy, and MUST NOT touch identity records, `erasure_journal`, `data_requests` or erasure receipts. Every server connection that writes or deletes personal data sets `secure_delete=ON`, and an erasure reads it back before deleting anything. The account server's request log MUST hold only values from fixed lists and the status, never text from the request.
  - The identity ledger, `erased_user_ids` and the ID high-water mark are never deleted, edited or reduced by a retention review. A reduction is a product change that needs Owner and Tech Lead approval and must keep account IDs non-reusable.
  - Never state a retention period as a guaranteed maximum unless the code enforces it. The 24-hour and 14-day clean-ups run only on later activity; used password-reset rows, expired sessions and unused `auth_hits` buckets are not pruned today ([GDPR_OPERATIONS.md](procedures/GDPR_OPERATIONS.md) Section 1).
  - Pre-upgrade `accounts-pre-migration.db` archives are removed only by the Owner, by hand, one exact path at a time, 30 days after verified deployment, unless a recovery, security or legal hold is recorded.
  - An agreement, a transfer mechanism (adequacy or SCCs) and a completed transfer-impact assessment are three separate facts. Never claim Zero Data Retention, a certification, or EU storage at Resend (`eu-west-1` is only its sending region).
  - Signed agreements, request and incident logs, exports and private controller details never enter Git. This repository is public.
- Unverified registrations live only in `pending_registrations` (anti-pre-hijacking); no `users` row is created until OTP verification succeeds. OTPs are keyed with `OTP_HMAC_SECRET` (HMAC-SHA256); legacy email-less accounts stay `email_verified = 0`.
- **F1 Credential lifecycle atomicity (TECH LEAD ACCEPTED):** `account_store.login()` revalidates `active == 1` and the exact verified `(password_hash, salt)` snapshot inside `BEGIN IMMEDIATE` before inserting into `sessions` so a paused login can never issue a valid token against credentials superseded by concurrent `change_password()`, `confirm_password_reset()`, `set_password()`, or `set_active(False)`.
- **F3 Fail-closed activation gate & uniform OTP/resend confidentiality:** `PUBLIC_REGISTRATION_ENABLED` defaults to **disabled** (missing, empty, `0`, `false`, or invalid values fail closed; only explicit `1` or `true` enables signup). When disabled/paused, `/api/register`, `/api/verify-email` (including previously pending registrations), and `/api/resend-verification` must ALL return `503` while existing PBKDF2/`scrypt` login, password recovery, Cloud Sync, and AI remain operational. `/api/resend-verification` must return identical `200 {"ok": true, "resend_after": 60, "message": "..."}` responses across real-in-cooldown, dummy, expired, unknown, and consumed transactions while enforcing the actual 60s server-side email cooldown silently (0 emails sent, 0 email quota consumed, valid OTP preserved). Daily email quota is checked before account lookup (uniform `429`, zero existence oracle); OTP delivery failure or mid-flight quota exhaustion aborts staged rows without silently invalidating a previously usable recovery or signup code.
- **Desktop `v1.6.1` compatibility (no rebuild):** `POST /api/login` returns `token`, `user_id`, and `username`; empty `POST /api/grade` (`{}`) session probes from `account_client.session_still_valid()` return `400` **before** acquiring `_AI_QUOTA_GUARD` (0 AI quota consumed) while revoked tokens still return `401`.
- **Private registration isolation:**
  - Website visibility, the Caddy signup gate and `PUBLIC_REGISTRATION_ENABLED` are separate controls and MUST be verified separately. A website deployment or a passed private smoke never authorizes public registration.
  - The signup gate MUST be a `handle` that runs before any other `handle` able to proxy the 3 signup endpoints, never a standalone `respond`. Reuse an existing gate; never add a second one.
  - A bare `503` does not prove the gate, because the disabled backend also returns `503`. Proof needs the gate status, `X-LSG-Gate: private` (set only inside the gate's `handle`) and the gate body, from a known non-Owner connection, on all 3 endpoints, before **and** after the backend flag is enabled.
  - The live signup gate and the website preview restriction are protected baseline. Never duplicate them, and never remove or loosen them as cleanup; both stay in place throughout a private smoke. Changing either needs its own Owner decision.
  - The website is publicly available only when an outside `GET` returns the intended HTML content. Backend JSON with `200` on `/` is the preview fallback, and `HEAD` proves nothing.
  - On unexpected behaviour, disable the backend flag and verify closure first; only then change or remove a gate.
- **F2 Durable activation boundary & safe post-public rollback:** Ordinary rollback must never overwrite live `accounts.db` or `study_sync.db` or discard newly registered accounts / stable `user_id`s. A durable root-owned activation marker (`/var/backups/language-guard-admin/public-beta-activated.marker`, `root:root`, `0600`) must be established before the first authorized activation (including private live smoke via `--record-public-beta-activation`), is auto-latched whenever active Public Beta state is detected, survives registration pause, restart, and empty databases, and is never removed by ordinary rollback. Once the marker exists (or live state after stopping `language-guard.service` is `ACTIVE=1`), downgrading to a pre-Public-Beta backend MUST permanently fail closed (`ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE`); partial `--keep-account-store` downgrade is removed. Private live smoke requires an actual temporary Caddy edge access restriction on `/api/register`, `/api/verify-email`, and `/api/resend-verification` while preserving login, recovery, AI, Cloud Sync, website routing, and Brevo operational alerts. Any permitted rollback (pre-activation or Beta-to-Beta) preserves `user_id`s, accounts, study data, auth protections, bounded AI spending, and verifies the **actual** backed-up `OPENAI_MODEL` (production already runs `gpt-6-luna`). Full contract: [PUBLIC-BETA-ACCOUNT-AND-QUOTA.md](plans/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md).

## Reading optionality

- Reading remains optional when enabled in settings.
- Reading / AI / network failure must not permanently block lock-session completion after **required** vocabulary work is complete.
- **Reading Hybrid Lemmatization (merged on `main` via PR #48 `d1ab6b026a0b`, released in `v1.6.1`, Tech Lead accepted impl `385292eb441f`):**
  - Conservative offline lemmatization & lookup (F1/B1): retain surface when evidence is insufficient; never override a verified dictionary headword with suffix heuristics; never fire unverified suffix rules without dictionary confirmation; never treat existing learner vocabulary as proof of semantic equivalence; retain surface conservatively when multiple plausible dictionary candidates exist across both `resolve_lemma()` and `dictionary.lookup_with_headword()`; preserve meaningful capitalization (e.g. German nouns) and accents.
  - Word/meaning provenance & async consistency (F2/B1/C1): every async lookup/AI callback binds to an immutable popup-scoped revision + word + language + account snapshot (`_PopupRequestSnapshot`); automatically generated meanings are tagged with `(meaning_for_word, meaning_for_word_rev)` and are immediately invalidated whenever the target word changes (even after async completion or on form toggle); manually entered meanings are preserved as drafts across word edits (requiring explicit re-confirmation before saving) and are **never** silently discarded when clicking `AI refine` (AI proposals are staged for explicit acceptance via `Apply AI`, invalidated on any subsequent edit, while seamless AI replacement remains active when no manual meaning exists); saving/translating/refining an empty target word is rejected rather than silently restoring a previous lemma; Translate and Save enforce the same non-mutating contract when dictionary lookup returns a different lexical headword.
  - Request lifecycle & authoritative account-bound dispatch (B2/B3/C2): inflight AI deduplication keys are protected by a lock and released in the worker's `finally` block (independent of widget destruction or `ui_common.run_async` callback suppression); account-proxied lemmatization carries an immutable `LemmatizeAuthContext` (`use_account_proxy`, `user_id`, bound `token` excluded from `repr`, monotonic `config.account_auth_epoch()`, and `account_generation`) revalidated before and after dispatch — when `auth_context.use_account_proxy=True`, contradictory routing arguments (`profile` or `use_account_proxy=False`) fail closed with `AIError` and never invoke the direct provider, never substituting another account's token, never falling back to a direct desktop AI provider on logout, rejecting switch-away-and-back (`A -> B -> A`) callbacks, never caching under invalid/mismatched scopes, and never storing raw tokens in cache keys, logs, or diagnostics. Legitimate server-side and explicit non-account provider calls remain preserved.
  - Article-aware duplicate detection (F3): equivalent bare/articled citation forms (`fiets` ↔ `de fiets`) match when unique; entries with conflicting explicit articles (`de pad` vs `het pad`, `de bal` vs `het bal`, `der/die/das Band`, `le/la tour`) are distinct lexical senses and must not be merged or rejected as duplicates; ambiguous bare matches across multiple articled entries must not silently select one existing entry.
  - Strict AI & HTTP validation (F4): reject non-string or malformed `lemma` and metadata (`AIError`); invalid AI output never overwrites a valid offline suggestion; `/api/lemmatize` explicitly validates supported study languages (`languages.is_supported_language`, never fallback) and native languages (`vi`|`en`) before invoking the provider; preserves Bearer auth and safe generic errors.
  - API usage & ScreenGuard overlay safety (F5/F6 + VPS hardening `d581b4a1f2c4`): contextual AI refinement is an explicit non-blocking action (never auto-fired on every word click) with scoped caching, thread-safe in-flight deduplication, and bounded `max_completion_tokens=160` output limit (at `reasoning_effort="none"` / legacy `gpt-4o-mini`, scaled `>=512` if active reasoning is enabled); server enforces persistent SQLite quotas (`lemmatize_quota.db`, lazy-created, separate from `accounts.db` and `study_sync.db`, zero PII/tokens, `30/min` per-user, `300/day` per-user, `5000/day` global, fail-closed HTTP `503` on DB error, HTTP `429` on limit), 8 KB body cap + 15s bounded read deadline, and hardened Caddy edge timeouts/headers (`deploy/hetzner/Caddyfile`); in-window `tk.Frame` overlay never pauses ScreenGuard, never obstructs safe access to Emergency Exit (clamps above button and routes outside clicks on `_emergency_btn` to `_emergency_exit` after closing), releases `grab_set` on close/Escape/outside-click/failure, and ignores callbacks after destruction. Owner should also maintain an OpenAI billing hard cap alongside the server global daily request cap.

## Listening optionality / audio safety

- Listening stays optional. The settings default remains off. A local Windows provider exists in source after Phase 19.3 and is not part of the installed v1.5.0 download.
- Missing or failed audio leaves Listening unavailable and must not permanently block lock-session completion after required vocabulary work.
- A voice from another language is refused. There is no cloud speech fallback. Saved voice tokens stay on the device and are not synced.
- Listening answer feedback must not redefine vocabulary mastery / SRS. See [ADR-015](decisions/ADR-015-listening-activity.md).

## StudySession vs ScreenGuard

- StudySession decides **logical** completion.
- ScreenGuard / Tkinter owns **lock enforcement**.
- Do not move lock/security behavior into the session-domain model.
- Activity Toplevel construction failures must not leave orphan blank windows or a withdrawn/unusable parent root.
- Optional activity Tk adapters must not equate “unresolved” with “required”.
- Returning to non-lock Home must restore a normal (non-zoomed) window state.
- Internal child navigation must not change the parent window's visible fullscreen/normal state merely to display an owned popup. Use `ScreenGuard.pause_enforcement` / `enforcement_paused`; reserve `release_display` for rare external dialogs.

## Persistence safety

- Schema migration must preserve existing user learning data.
- Destructive migration is unacceptable without an explicit migration design.
- When rewriting user persistence: prefer atomic temp-write + flush/fsync + `os.replace`.
- Migrations must be **idempotent**.

## Account Cloud Sync (foundation)

Current production, 2026-11-24: `STUDY_SYNC_ENABLED` is exactly `1`, the seven Sync routes are deployed, and `language-guard-sync-backup.timer` is enabled. Sentences below that say the flag is unset or the timer is disabled record the phase in which they were written. Do not turn the flag off or disable the timer to match those older sentences. The live record is [PHASE-18D.2B-production-backend-sync-backup.md](plans/PHASE-18D.2B-production-backend-sync-backup.md).

- Sync persistence (when present) lives in **`study_sync.db`**, not production `accounts.db` ([ADR-018](decisions/ADR-018-account-cloud-sync.md)).
- Vocabulary sync identity is the immutable `vocab_id`; never regenerate IDs on sync write.
- Stale entity `expected_revision` must **conflict without mutation** (no silent overwrite).
- Deleted entities are tombstones; must not be silently resurrected.
- Replay of the same `operation_id` is idempotent only when entity key, delete intent, canonical payload, **and** the operation’s `expected_revision` all match; any mismatch is a conflict.
- Sync payloads must use an explicit allowlist (canonical + supported legacy aliases + valid enrichment). Unsupported fields must be **rejected**, never silently dropped while acknowledging success.
- Sensitive keys (tokens / API keys / passwords) must be rejected recursively, including nested objects and `examples[]` items.
- Numeric sync arguments (`user_id`, revisions, cursors, limits) must be real integers — not bool or float.
- Phase 18A does **not** activate production sync or automatic desktop upload. Accepted store commit: `94f1bf7`.
- Phase 18B.1 HTTP sync is **off** unless `STUDY_SYNC_ENABLED` is exactly `1`. While off, sync routes must not open or create `study_sync.db`.
- Sync HTTP takes `user_id` only from `account_store.user_for_token()` on `Authorization: Bearer`, the same call existing login/AI routes use. Body `token` and JSON `user_id` are not authority. There is no separate account-directory override.
- The Hetzner account-server file list includes the sync import closure. Importing that package with `STUDY_SYNC_ENABLED` unset must not create `study_sync.db`.
- Sync HTTP errors stay non-sensitive: no stack traces, SQLite paths, passwords, tokens, or provider secrets. Page size is at most 500 changes.
- Phase 18B.1 itself did not perform production deployment, enable production sync, or add a desktop sync client. Accepted HTTP commit: `599e473`. The later Phase 18B.7 dark deploy copied that server source with Sync OFF. At that deploy `STUDY_SYNC_ENABLED` was unset and Sync was not activated. The 2026-11-27 checkpoint is the later statement.
- Sync backup uses SQLite's online backup API, publishes only after `integrity_check`, and never creates a missing `study_sync.db` or deletes the source. Retention touches only the `study-sync-` prefix. Restore refuses an existing destination. Phase 18B.4 timer templates exist in the repository and at `/opt/language-guard/deploy/hetzner/`. Phase 18B.8 installed them into `/etc/systemd/system` and left `language-guard-sync-backup.timer` disabled and inactive. It has not been started. Accepted backup-timer commit: `d277791`. A missing source emits no alert. Backup failure and the retention warning emit safe status events. No production alert destination is configured. Disappearance detection and RPO freshness are not operational. On-VPS retention is not sufficient for activation. Abuse-resistance controls must be implemented and verified effective before the flag is set. Accepted backup commit: `5f4251a`. Accepted planning commit: `97f7b25`.
- Phase 18B.5 restore verification is closed and GitHub-verified at `69307892f779e61de7b99563eb5c76ad4296cbcc`. Phase 18B.7 copied that source to the VPS. Phase 18B.8 enabled the production verifier. A recorded `SKIPPED` result is not a successful restore. It restores the newest validly named `study-sync-*.db` into a new directory, opens that copy read-only, and does not migrate it. `PRAGMA integrity_check` must be `ok` and the schema version must be 2. It must not restore onto the live database, `accounts.db`, the backup file, or `/opt/language-guard`. A missing backup creates no database. An absent live path is a skip and is not proof the database never existed. A live directory, symlink, or other non-file is a failure. The verification root is resolved, including ancestor symlinks, before any directory is created or its mode is changed. Names must be real ASCII timestamps `study-sync-YYYYMMDD-HHMMSS-ffffff.db`. A failed newest backup is not replaced by an older file. Cleanup removes only that run directory.
- Phase 18B.6 local staging is closed at `39f3a0bbbc47dda2c213324a820d198d0f0c3501` and is not a VPS deployment. The staging process uses a copied package so `accounts.db` stays beside that copy, and `STUDY_SYNC_DIR` points only at the staging sync file. The pre-start guard runs before databases are created. When a staging `.env` exists, its fields must be the staging allowlist; the server does not listen until that file exists and matches, while the pre-materialization guard may run before the file exists. Proof files are created only as new names inside the staging proof directory, never by replacing another file. Staging binds only `127.0.0.1`, never port `8765`, and never uses a real provider key. `language-guard-staging.service` is a repository template and is not installed. On Windows, symlink tests skipped because `os.symlink` is unavailable, including the POSIX proof-partial regression. Passing local tests does not authorize a staging host.
- Phase 18B.7 controlled dark deploy is closed. Production runs server source `d0f2f004c85ce9f4265d33bd034ba18423f1e3a5`. Twelve approved files matched their SHA-256 checksums, and `language-guard.service` was restarted. At the 18B.7 deploy `STUDY_SYNC_ENABLED` was unset. While it is unset, the three sync routes stay 404 and must not create `study_sync.db`; that file remained absent after the deploy. The accounts backup timer is unchanged by that deploy. No sync timer was installed in the 18B.7 deploy. The seven Linux symlink and `systemd-analyze` tests are deferred and are not passes. Phase 18B.8 health monitoring is CLOSED — Leader Accepted, 2026-11-10. The collector must not create `study_sync.db`, must not read the live accounts database, and must not treat a skipped sync backup or provider acceptance as success or delivery. The sync-backup timer is installed, disabled, and inactive. The sync-verify timer is enabled and operational. Its `ReadOnlyPaths` line prefixes the absent `/opt/language-guard/app` and `/var/backups/language-guard/study-sync` paths with `-`. The natural run at `2026-11-10 07:00:00 UTC` recorded `SKIPPED` at `2026-11-10T07:00:01Z`. The natural 09:00 report finished at `2026-11-10 08:00:07 UTC`. Commit `09556f9` is deployed: new accounts snapshots are mode `0600`, and the 2026-11-10 snapshot `accounts-20261110-032712.db` is mode `0600`. No verifier traverse grant was added.
- Phase 18B.9 off-box backup is not activated. Google Drive stays **NOT CONFIGURED** until a reviewed production job is active. A fake, localhost, or missing `transport` value cannot satisfy a production retention, recovery, monitoring, or freshness gate. HTTP success alone is not `VERIFIED`. `VERIFIED` requires the SHA-256 of the downloaded ciphertext. A restore drill does not create that state. `SKIPPED` remains not a successful restore. The VPS `lg-backup` user, uid 994 gid 977, is not a WSL lab user. `app/offbox_poc.py` is not the uploader. Phase 18B.9C2 is not authorized, and step 18B.9D5A2C1 is not that phase. No off-box step may delete a snapshot, a lab file, or a Drive object. The map is [PHASE-18B.9-offbox-status.md](plans/PHASE-18B.9-offbox-status.md) and [ADR-024](decisions/ADR-024-offbox-age-drive.md).
- Answer matching uses the study language passed by the caller, then a legacy `nl` or `en` entry key when no language was passed. Explicit `articles` and `elisions` still override that choice. Settings `language` must not replace the language of another quiz. A near match or a hint is not SRS mastery. Recording a new attempt appends a row and does not rewrite older attempt lines. The Article-Matching Hotfix that encodes this is CLOSED and GitHub-verified at `d0f2f004c85ce9f4265d33bd034ba18423f1e3a5`. Canonical `word` entries remain supported. Windows RC QA at that commit: full pytest 487 passed, 7 skipped; smoke all checks passed. Those seven skips are Linux symlink tests and `systemd-analyze`; they are not passes. Windows RC QA at that commit was paused and unpublished. A local executable is not a release, and a Windows pytest pass does not prove Linux runtime safety.
- An oversized sync body is rejected with 413 from `Content-Length` before the database opens. On 2026-10-30 one Windows client then raised WinError 10053. On 2026-11-02 the same test passed in the full suite and in five immediate reruns. That abort is follow-up QA. It is not a reason to change the production HTTP handler.
- ADR-022 is accepted. As of the 18C.3A audit (`dc6dc8a`), Phase 18C.1/18C.2 have implemented the per-account SQLite store, outbox, worker, and progress HTTP in source. The 18C.3A audit recorded production `STUDY_SYNC_ENABLED` off. The 2026-11-24 checkpoint later recorded the controlled pilot on, and that observation was not rechecked on 2026-11-27. The guest AttemptHistory ledger is **18C.3B CLOSED — Architect Accepted** (PR #28, merge `610d979434f8ff10274e8000916563e1e2f57126`). See [PHASE-18C.3B-guest-attempt-ledger.md](plans/PHASE-18C.3B-guest-attempt-ledger.md). Imported `occurred_at` stays evidence. Provisional scheduling for those rows follows outbox order and the enqueue clock. A line that fails the server progress-event rules is not enqueued. A reparse point on the attempt path or an ancestor is refused. It is on `main` and does not enable Cloud Sync. It does not enable `STUDY_SYNC_ENABLED`, add a second desktop client, or treat a client-supplied `user_id` as account identity. The rules below bind the current source and any later milestone. Progress counters must not be merged by adding `progress.json` files together. SRS fold order is server accept order, and `due_at` uses server `received_at` with `ladder-v2`, so a late wrong answer may reset streak and a skewed device clock must not set the schedule. Confirmed and provisional projections stay separate. A download page persists each new attempt once, applies a newer confirmed snapshot, skips an older snapshot without regressing confirmed, and conflicts when an equal `state_version` has different content. Pending local attempts are not dropped. The progress cursor advances only in the commit that applies the whole validated page. An upload acknowledgement must not advance that cursor past changes not yet downloaded. Attempt payloads may contain bounded answer text and must stay account-isolated; logs must not contain that text, prompts, vocabulary content, tokens, or secrets. Machine-global `attempts.jsonl` must not be rewritten in place to add event ids. Import identity is file identity plus byte offset; the line hash is verification only, so identical lines at different offsets stay distinct. Truncation or file replacement must not delete events already imported. A replacement file requires an overlap preflight, and new consent alone must not upload a line whose hash already exists in the ledger. Unreconciled overlaps do not upload. An explicit distinct-attempt choice is the only path to a second event, and it must not delete the original. Guest or other-account files must not upload without explicit consent for that account. The per-account sync database is not an atomic transaction with `progress.json` or `attempts.jsonl`. Signed-in daily activity is stored in that account database and must not be written into another account or into `progress.json`. `progress.json` `days` is guest/legacy only. Account-wide daily analytics are not part of this design. Synced requires a clear vocabulary outbox, a clear progress outbox, both download cursors caught up, and no unresolved blocking conflict. Future signed-in vocabulary is isolated by account. Machine-global guest vocabulary must not automatically appear in or upload to an account.

## Windows installation and Startup

- A frozen executable that is not the installed path must not overwrite `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` when that file exists, must not start it, and must not create or change Startup ([ADR-023](decisions/ADR-023-windows-installation-safety.md)).
- Launching the installed executable must not copy itself and must not create or rewrite the Startup shortcut.
- Startup registration must not delete or replace an existing `langstudyguard.lnk`, `Dutch Guard.lnk`, or unrelated shortcut.
- A failed first install may remove only the executable and Startup link created by that attempt.
- A successful process spawn is not proof the application finished initializing.
- The hash, Startup state, and remaining `--lock` / Emergency Exit gaps are in [current_state.md](current_state.md). Do not treat a configured shortcut as a tested lock session.

## Test isolation

- Tests must not modify real user AppData.
- Sync store tests must use `tmp_path` only — never write production `accounts.db` or live AppData.
- Tests must not contact production services (OpenAI, VPS, live dictionaries) unless an explicit, isolated fixture says otherwise — prefer fakes / `tmp_path`.

## Language architecture

- Study language and UI/native language are **distinct**.
- The learner's own (UI/native) language is an account preference. Every way to change it must mark it for sync or keep it for the first sync, or the account's older value comes back (`tests/test_native_language_switch.py`).
- A language picked before sign-in belongs to the first account that signs in. It must never reach another account. It is forgotten once that account's store holds it, or when an older app version has written `settings.json` before anyone signed in here: then the owner cannot be known, so do not guess. That is detected by the line break at the end of the file (`config._SETTINGS_END`), which v1.6.1 does not write; keep it (`tests/test_native_language_sync.py`).
- Change `settings.json` only inside `config.edit_settings()`, and compute the new value from the content it yields. Do not call `account_prefs` or wait for another thread inside it: the sync worker takes the preference store lock first and the settings lock second. Decide inside it whether a change is allowed, and act on files or sessions afterwards, only when the returned result says it happened (`config.remove_study_code`). Nothing else may call `_write_settings`; a test checks this. The lock covers threads of one process, not two running copies of the app (`tests/test_settings_concurrency.py`).
- Tk objects (fonts, variables, images) end only on the window thread. `main()` runs the whole window inside `tk_lifetime.window_collection()`: automatic garbage collection is off, and a timer on the window thread collects. Do not call `gc.enable()` or `gc.collect()` in the desktop app elsewhere. A worker that is given a window or its callbacks goes through `ui_common.run_async`, or empties its references with `tk_lifetime.release_on_window`. Server and command line processes do not use this (`tests/test_tk_lifetime.py`).
- No update question, download window or restart during a locked session. `updater.py` checks `session_locked` before the question, after the answer and before it installs, and keeps the update for `offer_deferred`, which runs when the session ends. An emergency exit asks nothing (`tests/test_update_during_lock.py`).
- A file error (`account_sync_engine.is_file_error`) never ends the sync worker: it waits longer after each failure, up to about a minute, keeps pending changes, and does not say "Synced". Any other error stays visible. Code that the worker uses to change settings must raise `OSError`, not swallow it (`tests/test_sync_file_errors.py`).
- Write downloaded or accepted preferences to `settings.json` first, and only then make their revision the edit base in the account store (`account_prefs._adopt`). The other order lets an edit made before the retry silently replace newer account values (`tests/test_prefs_write_failure.py`).
- Upload only the preferences the learner edited (`account_prefs.persist_account_preferences(edits=...)`), on the revision they were edited on. Never fill absent fields or drop unknown activity keys on the account.
- Core architecture must not assume Dutch except explicit backward-compatibility / default behavior.
