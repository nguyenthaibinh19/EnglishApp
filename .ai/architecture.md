# Architecture

Durable subsystem boundaries. Exact code lives in `app/`; this document states ownership and contracts.

See also: [invariants.md](invariants.md), [decisions/](decisions/).

## Vocabulary

- **`VocabularyEntry` / VocabStore** own lexical information (`word`, `meaning`, alternatives, optional note/POS) plus optional enrichment (`examples`, `pronunciation.ipa`, controlled `forms`).
- **Stable UUID (`id` / `vocab_id`)** owns learning identity — see [ADR-009](decisions/ADR-009-stable-vocabulary-identity.md).
- Editable spelling/meaning must never own Progress / SRS / attempt identity.
- Lexical model: [ADR-010](decisions/ADR-010-vocabulary-model-v2.md); enrichment storage: [ADR-011](decisions/ADR-011-vocabulary-enrichment-model.md); review-before-apply: [ADR-012](decisions/ADR-012-enrichment-review-before-apply.md).
- Enrichment pipeline (domain, not Tkinter):

```text
VocabularyEntry → EnrichmentService → VocabularyEnrichmentProvider
    → EnrichmentDraft (ephemeral) → review/select → apply → VocabStore.update
```

- Drafts are never auto-persisted. Production AI enrichment uses `AccountServerVocabularyEnrichmentProvider` → `/api/enrich` (review-before-apply; [ADR-013](decisions/ADR-013-ai-vocabulary-enrichment.md)). Enrich UI appears when AI is configured.

## Progress

- Current **aggregate** learning state per vocab item (seen/correct/wrong/streak/last_seen + SRS fields).
- Does **not** replace complete historical event history.
- Keys: vocab UUID (progress v3); `legacy_index` supports word→id compatibility reads.

## SRS / Scheduler

| Concern | Owner | Role |
|---------|--------|------|
| Long-term due scheduling | `srs` + Progress fields `interval_days` / `due_at` | When a word is due for review |
| Candidate priority + in-session requeue | `VocabScheduler` / `scheduler` | Which item to ask next in a session |

Do not conflate “due now” with “requeued later in this session”. See [ADR-001](decisions/ADR-001-scheduler-separation.md), [ADR-006](decisions/ADR-006-srs-v2.md).

## AttemptHistory

- Historical answer events (JSONL, append-oriented).
- `vocab_id` is identity when available; `word` is a historical spelling snapshot.
- Feeds Mistake Book, analytics, future AI dataset work. See [ADR-004](decisions/ADR-004-learning-attempt-history.md).

## Practice records

- Append-only recognition and assisted vocabulary events in a separate `practice_records.db`. ADR-026 is Accepted. See [ADR-026](decisions/ADR-026-practice-records.md).
- Not a `LearningAttempt`, not an SRS review, and not a Cloud Sync progress event.
- Guest and account files stay separate. The file is not `account_study.db`.
- Observable error classes are `near_match` and `incorrect_answer`. Practice older than the latest independent attempt does not override that attempt.
- Persistence is authorized by `learning_persistence_policy` after runtime-mode, account, language, and exact data-root checks. See Environment identity, persistence, and Phase 20.3B activation. Phase 19.4C development-only Home writes are historical; proposed v1.6.0 merged source also opens authorized practice files for genuine production and production-connected RC. Public v1.5.0 does not contain this store.
- On branch `feat/ui-unification` (`4d2aab8c5ba8`, `DEVELOPER-TESTED` / `PENDING TECH LEAD REVIEW`), `practice_records.db` keeps `schema_version = 1`, remains separate from `account_study.db` and the sync outbox, and adds an additive `exercise_history` table (monotonic `history_id`, no learner text) driving **purpose-aware** bounded LRU rotation over actual rendered kinds: eligible `planned` words filter `exercise_history` to `review_purpose == "planned"` (guaranteeing authoritative `independent_recall` at least once every `<= 3` submitted eligible planned sessions for that word when feasible and local history is available), while `free_review` / `future_fallback` see all rows for variety. Not guaranteed across devices, unavailable storage, abandoned exercises, or unselected words. Recognition, assisted, `FUTURE`-fallback, and `free_review` submissions emit `write=None`.

## MistakeBook

- **Derived** state from AttemptHistory — not a separate persistent attention store.
- Current rule: latest non-mastered attempt → needs attention; latest mastered → cleared. See [ADR-005](decisions/ADR-005-mistake-book-semantics.md).

## DailyStudyPlanner

- Derives today’s workload semantics: NEW / DUE / FUTURE / NEEDS ATTENTION.
- Plans are **not** persisted.
- Must never present future-review fallback as “due”. See [ADR-007](decisions/ADR-007-daily-study-planner.md).

## Learning Progress Dashboard / You (Phase 19.6)

```text
VocabStore + Progress + AttemptHistory + MistakeBook
        ↓
LearningProgressSnapshot (derived, not persisted)
        ↓
ProgressViewModel → ProgressApp (You)
        ↓ optional env-gated
SentencePracticeSummaryView ← SentenceSkillRecord (device-local, read-only)
```

- Read-only analytics for one study language (practiced/new headline, 7-day activity, recent independent answers).
- Words to practice uses Mistake Book attention (not due reviews); Practice these words reuses the existing unlocked quiz path.
- Optional sentence summary reuses `adaptive_unlocked_allowed`, opens an existing skill DB read-only only, and never creates files for emptiness.
- Reuses DailyStudy / SRS / MistakeBook helpers — UI must not redefine them.
- Overview **Needs attention** = current actionable vocab only (orphans excluded from that count).
- See [ADR-014](decisions/ADR-014-learning-progress-dashboard.md) and [PHASE-19.6-library-progress-settings.md](plans/PHASE-19.6-library-progress-settings.md).

## Vocabulary Library / Words (Phase 19.6)

- FreeHome Words opens `VocabularyLibraryApp` for the active account/language.
- Language change must destroy and reopen the library — never lift another language’s window.
- List rows use `learning_state_label`; `FILTER_*` keys stay `all` / `due` / `new` / `attention` (due copy: To review).
- Add Word collapses optional fields; edit/delete/enrichment resolve by captured UUID (`resolve_vocab_target`) and reject stale account/language bindings — never fall back to a prior store index.

## StudySession

- Logical activity state machine: Vocabulary required when planned count > 0; Reading optional when enabled; Listening optional when enabled (default off).
- Order when present: vocabulary → reading → listening.
- Does **not** own Tkinter locking/window enforcement. See [ADR-008](decisions/ADR-008-study-session.md).

## Listening

```text
VocabStore / Progress / MistakeBook
        ↓
listening_source (target select + cache + fallback)
        ↓
ai_teacher → AIService → AIProvider → OpenAIProvider
   (production desktop: POST /api/listening)
        ↓
validated ListeningItem
        ↓
ListeningSession → WindowsSpeechProvider
                   System.Speech preferred
                   WinRT only for the same language
```

- StudyGuard chooses up to 2 target words; AI only writes content ([ADR-017](decisions/ADR-017-listening-content-generation.md)).
- Question/answer/transcript = study language; meaning = native; lookup on demand.
- Answer must be grounded in transcript. Cache + bundled sample fallback. No Listening attempt/SRS/mastery writes.
- StudyMaster must **not** discover Windows voices during construction. TTS discovery runs only when Listening is enabled and the learner opens Listening, via `ui_common.run_async` (off the Tk thread). Provider/catalog is cached for the StudyMaster lifetime. Async discovery completion auto-opens Listening only when still safe (no other study child open; pending language still active); otherwise the cache remains for a later explicit click. Listening callbacks bind the window's language explicitly (not mutable `active_code()`).
- No Progress / SRS / AttemptHistory writes from Listening.
- Playback goes through one shared slot in `speech_player`. Listening, Voice Settings, Vocabulary Library, Word Detail, and Study Feedback use that slot. A saved voice is device-local and is not an account preference. Discovery and synthesis stay off the Tk thread. A missing same-language voice uses the unavailable path. There is no wrong-language voice and no cloud speech fallback.

## Sentence practice

- Progressive sentence exercises are a **separate skill** from vocabulary recall. Phase 19.5A/B are merged unreleased source and are **not** in the public v1.5.0 download. App-domain structured feedback and local SentenceSkillRecord persistence — still no `LearningAttempt`, Progress, SRS, Mistake Book, PracticeRecord v1, or sync outbox writes from sentence practice. Adaptive starts use an explicit session plan; skipped levels are not claimed as demonstrated skill.
- Content contract: versioned `SentenceExercise` / `GrammarRule` / `SentencePack` in `sentence_content.py`, including `family_id` for related scaffolding. Reviewed `accepted_answers` are content; AI drafts are not answer keys. Dutch A1 remains author-curated / pending expert validation.
- Ladder: word bank → fill blank → guided writing → independent writing (`sentence_practice.py`). Local grading for reviewed answers; simulated AIService adapter for unlisted open writing — provisional only. Progress = distinct achieved levels. Explicit easier-related recovery is available.
- Structured feedback (`sentence_feedback.py`) is validated at the trust boundary. `GradeResult` / deployed `/api/grade` / `C-APP-AI-001` v0.2.0 stay unchanged; future transport mapping is documented only ([ADR-027](decisions/ADR-027-structured-sentence-feedback-and-skill.md)).
- Grammar Companion selects curated rules by evidenced error hints (`grammar_companion.py`), shows original/corrected segments when available, and keeps model suggestions distinct from reviewed examples. Uncertain cases stay guidance-only. No full Grammar Library browser yet.
- Sentence skill history: append-only `sentence_skill_records.db` under guest/account data roots (`sentence_skill_store.py`). Cross-session policy `sentence-skill-family-support-v1` prefers related scaffolding for recent reliable local incorrect evidence; provisional AI does not drive selection.
- UI: unlocked `SentencePracticeApp` via StudyMaster **Sentence** and optional post-adaptive CTA. Activation follows the same `adaptive_unlocked_allowed` runtime gate as Adaptive Study. Locked ScreenGuard sessions and the public v1.5.0 Study button do not open Sentence Practice. Post-vocab sentence defers Reading/Listening until the sentence round ends; exit/account/language invalidate deferred transitions. Residual UI copy may still mention `LG_ADAPTIVE_STUDY`; the runtime contract is `learning_runtime` + `adaptive_study`. See [PHASE-19.5A-sentence-practice.md](plans/PHASE-19.5A-sentence-practice.md) and [PHASE-19.5B-structured-feedback-sentence-skill.md](plans/PHASE-19.5B-structured-feedback-sentence-skill.md).

## Adaptive Study and locked quiz

Distinguish **historical v1.5.0** vs **released v1.6.0 / canonical `main`**. Code: `learning_runtime.py`, `adaptive_study.py`. Historical 19.4C opt-in plan remains in [PHASE-19.4C-adaptive-study-integration.md](plans/PHASE-19.4C-adaptive-study-integration.md) and is not the current production activation mechanism.

| Surface | Public v1.5.0 (historical) | Public v1.6.0 & Canonical `main` (merged PR #46 + PR #47) |
|---------|----------------------------|-----------------------------------------------------------|
| Installed Study / locked ScreenGuard | Legacy `VocabQuizApp` | Routes Vocabulary to locked `AdaptiveVocabularyApp` via `adaptive_vocab_allowed(guard)` while preserving ScreenGuard lock, required completion, Emergency Exit, and unlocked-only Sentence Practice (`adaptive_unlocked_allowed(guard)` stays `False` when locked). |
| Unlocked Adaptive | Not in the download | Authorized when `PRODUCTION_ADAPTIVE_PRODUCT_ENABLED` and runtime mode is genuine `PRODUCTION` or `PRODUCTION_RC`; unified single `Vocabulary` / `Từ vựng` button, 1 varied active exercise per word per session (purpose-aware LRU rotation), F1/F2/F3 boundaries. |
| Development preview | N/A as a public install | Source `LG_ADAPTIVE_STUDY=1` + validated isolated `LG_DATA_DIR` only. |
| Local candidate / isolated 20d2 RC | N/A | Isolated authorized roots; network guest-trial boundary. |
| Genuine production | Classic locked quiz; `%APPDATA%\langstudyguard` | Both unlocked and locked Vocabulary use Adaptive Vocabulary after `authorize_genuine_production` (released in `v1.6.0`). |
| Production-connected RC | N/A | Unlocked Adaptive after exact `20d3-release` authorization; ScreenGuard lock remains forbidden on RC. |

- On **historical v1.5.0**, locked StudyMaster routed to `VocabQuizApp`, unlocked Adaptive did not ship, and strict due/new selection did not use `FUTURE` fallback.
- Practice persistence statuses: `ok` / `unavailable` / `disabled`. Unavailable is never reported as saved.
- Account generation + language bindings invalidate stale callbacks.
- `LG_ADAPTIVE_STUDY` is a development/preview opt-in. It is not the production Adaptive activation mechanism.
- **Merged on `main` / released in `v1.6.0` (PR #47 merge `9c5bfed5cdd1`, accepted implementation `c7eb6a7e2baf`, `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` at source-review level):**
  - `AdaptiveVocabularySession` assigns one varied active exercise per word per session (`multiple_choice`, `missing_letters`, or `independent_recall`) using purpose-aware bounded LRU rotation (`choose_exercise_kind`) over feasible kinds and enforces explicit `session_purpose` (`planned` | `free_review`) and per-word `write_eligibility` (`authoritative` | `practice_only`). `select_session_entries` splits `due_new_ids` vs `future_fallback_ids` (`allow_future_fallback` defaults to `False` for strict callers).
  - `StudyMaster` exposes a single `Từ vựng` / `Vocabulary` button per language row and routes **both** unlocked and locked `ScreenGuard` sessions to `AdaptiveVocabularyApp` via `adaptive_vocab_allowed(guard)` (while `SentencePracticeApp` remains unlocked-only via `adaptive_unlocked_allowed(guard)`). Both unlocked and locked `StudyMaster` pass `allow_future_fallback=True` (keeping `FUTURE` fallback words strictly practice-only with zero authoritative writes) and route post-completion clicks to `SESSION_PURPOSE_FREE_REVIEW` (`bridge=None, progress=None, attempts=None, on_completed=None`, `required=False`).
  - **Locked safety & exception-safe terminal finalization (`9e3af9fa5293` / `c7eb6a7e2baf`):** Required locked sessions (`_is_required_locked()`) never expose an ordinary premature `Leave` action on active, empty, or exhausted/deferred screens; empty/incomplete/stale/write-failed sessions use non-recursive, idempotent `_recover_to_study_master()` / `_terminate_without_completion()` without marking Vocabulary complete so parent `StudyMasterApp` resumes ScreenGuard enforcement via `<Destroy>` → scheduled `_show_menu`. `_apply_write()` catches authoritative persistence exceptions honestly without blindly replaying partial writes, and `_close_complete()` never recurses into `_leave()`. `_close_complete()` wraps `bridge.note_finished()` and `on_completed()` with `try/except/finally` + `_finalize_window_teardown()`: completion is delivered at most once, `_bridge_completed` vs `_completion_notified` preserves the distinction when downstream notification fails after legitimate bridge completion (without rolling back or replaying valid learning evidence), `practice_store` cleanup and window destruction are guaranteed in `finally`, `_terminated` is set only after the window is actually gone, and authorized `_emergency_exit()` stays usable whenever `_window_alive()` is True. Parent and all child activities share `StudyMasterApp._force_emergency_terminate()`, which runs after `confirm_emergency_exit()` succeeds, treats `progress.save()` as best-effort (logging unsaved failures honestly without blocking ScreenGuard release or exit), never marks unfinished activities complete, and preserves missing/lost emergency credential disarming (`allows_unlocked_leave()`).
  - Product name, bundled fonts, and the fox come from `app/brand.py`; colors and widgets from `app/ui_foundation.py`; the background street from `app/street_scene.py`; internal states reach learners only through `friendly_sync` and `friendly_time`. Fixed texts use `ui_foundation.bilingual`, so open screens follow a change of the learner's own language; `setup_wizard` asks for it before sign-in, and `account_prefs` sends it ([ADR-028](decisions/ADR-028-learner-facing-presentation.md)).
  - `VocabQuizApp` legacy practice/manager subviews are migrated to CustomTkinter (`ui_common.set_text` uses `.configure(state=...)`).

## UI (Tkinter)

- Home Dashboard, Progress Dashboard, Vocabulary Library, Mistake Book, quiz/reading/listening adapters consume domain models / view-models.
- Must not independently reimplement SRS / Mistake / DailyStudy rules.
- `fox_reminder` picks the word and the time, `fox_window` draws the visit, `fox_companion` keeps both going and decides what closing Home does ([ADR-030](decisions/ADR-030-fox-reminder.md)).
- `ai_notice` labels AI text and makes the report a learner can email ([ADR-032](decisions/ADR-032-ai-disclosure-and-reports.md)).
- ScreenGuard owns lock/fullscreen enforcement.
- Activity launch is transactional (`ui_common.launch_toplevel_app`): constructor failure destroys the partial Toplevel and must not leave a blank orphan or hidden root.
- StudyMaster keeps the parent root mapped during child activities; parent uses `pause_enforcement` (not fullscreen release) while a child ScreenGuard is active. Avoid withdraw/deiconify.
- `ScreenGuard.pause_enforcement` / `enforcement_paused` stop focus/topmost fighting without changing fullscreen/state/geometry. `release_display` is the rare heavy path; the updater no longer uses it, because it waits for the end of a locked session.
- Micro-popups that would still flash as `Toplevel` under lock (Reading word actions) may use an in-window overlay Frame and must **not** pause ScreenGuard enforcement.
- **Reading Word Saving — Hybrid Contextual Lemmatization (merged on `main` via PR #48 `d1ab6b026a0b`, released in `v1.6.1`, Tech Lead accepted impl `385292eb441f`):**
  - Tier 1 offline (`app/lemmatizer.py` + `app/dictionary.py`): conservative, evidence-backed lemmatization across all 7 study languages (`nl`, `en`, `de`, `fr`, `es`, `it`, `pt`). Curated unambiguous irregular tables resolve high-frequency irregulars offline (preserving German noun capitalization and accents; ambiguous homographs such as English `saw`/`rose`/`lives`/`leaves` and Dutch `reizen`/`wegen`/`prijzen` are omitted). Offline dictionary headwords (`dictionary.has_headword` — zero network, checking exact casing before lowercase) are **never** overridden by suffix heuristics; unverified suffix heuristics never fire without dictionary confirmation; `existing_words` is never treated as proof of semantic equivalence; multiple plausible dictionary hits are treated as ambiguous and retain the cleaned surface form. `dictionary.lookup_with_headword` / `lookup_wikdict_with_headword` preserve the same F1 conservative semantics (direct headword keys first, then `lemmatizer.resolve_lemma` with the SQLite DB as oracle; ambiguous words such as Dutch `paarden` with both `paard` and `paren` return `("", [])` instead of arbitrarily selecting one candidate).
  - Tier 2 optional contextual AI (`AIProvider.lemmatize_word` → `OpenAIProvider` with `max_completion_tokens=160` when `reasoning_effort="none"` or legacy non-reasoning models → `AIService.lemmatize_word` → `POST /api/lemmatize` on `account_server.py` / `account_client.lemmatize_word`): triggered via an **explicit non-blocking `Gợi ý AI` / `AI refine` button** (no automatic background AI call on every word click). Bound end-to-end by an immutable `LemmatizeAuthContext` (`use_account_proxy`, `user_id`, `token` with `repr=False`, monotonic `config.account_auth_epoch()`, and `account_generation` wired from `StudyMasterApp`): revalidated before and after dispatch; when `auth_context.use_account_proxy=True`, the bound proxy context is authoritative (contradictory routing arguments such as `profile` or `use_account_proxy=False` fail closed with `AIError` rather than falling through to the direct provider), never substituting another account's token, never falling back to a direct desktop provider on logout, rejecting `A -> B -> A` switch-away-and-back transitions, and never caching results under invalid/mismatched scopes (cache keys store SHA-256 `token_fingerprint()` only, never raw tokens). Legitimate server-side (`profile`, no bound proxy auth) and explicitly configured non-account provider calls remain supported. Inflight reservations (`_ai_lemma_inflight`, protected by `_ai_lemma_lock`) are released in the worker's `finally` block (and on synchronous launch failure), independent of `ui_common.run_async` destroyed-widget callback suppression. Server adds persistent SQLite rate/quota/budget enforcement (`app/lemmatize_quota.py` → separate lazy `lemmatize_quota.db`, zero PII/tokens, survives restarts: `30/min` per-account sliding window, `300/day` per-account UTC cap, `5000/day` global UTC cap, `2/user` & `8/global` concurrency, HTTP `429`, fail-closed HTTP `503` on DB error), 8 KB body cap + 15s bounded body read timeout (`sync_http._read_bounded`), strict language (`languages.is_supported_language`, no default fallback) and native (`vi`|`en`) validation before provider invocation, strict `sanitize_lemmatize_ai_payload` validation, and hardened `deploy/hetzner/Caddyfile` (`read_body 15s`, `read_header 10s`, `write 90s`, `idle 2m`, `max_size 80KB`, `response_header_timeout 75s`, security headers).
  - UX, provenance & overlay safety (`ReadingApp._open_word_popup`): stays an in-window `tk.Frame` overlay (never pauses ScreenGuard), clamps vertically above `_emergency_btn`, releases `grab_set` on close/Escape/outside-click/setup-failure (outside clicks targeting `_emergency_btn` close the overlay and immediately invoke `_emergency_exit`). Uses immutable `_PopupRequestSnapshot` + `StringVar.trace_add("write")` revisions + explicit meaning provenance (`meaning_origin`: `none|auto|manual`, `meaning_for_word`, `meaning_for_word_rev`): changing the target word immediately invalidates completed or pending auto-generated meanings, preserves manually entered meanings as drafts requiring explicit re-confirmation before saving under the changed word, and preserves manually entered meanings during explicit AI refinement (staging the AI `(lemma, meaning)` pair behind an explicit `Dùng gợi ý AI` / `Apply AI` action while keeping seamless AI updates when no manual meaning exists). Rejects saving/translating/refining an empty target word (never restoring a previous lemma), enforces the same non-mutating lexical headword mismatch contract in both Translate and Save, uses article-aware `inspect_existing_vocab_entry` (`de pad` ≠ `het pad`, `der/die/das Band`, `le/la tour`, ambiguous bare matches prompt article clarification), and attaches the surrounding Reading sentence as `example`.
- `reset_window` restores `state("normal")` on real page/root transitions only — not micro-navigation.
- Utility windows should use `transient(parent)` / `open_owned_popup` rather than appearing as independent app restarts.
- **CustomTkinter UI unification & F4 hardening (2026-12-19/20, branch `feat/ui-unification`, accepted implementation `c7eb6a7e2baf` — `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` at source-review level; pending Windows/Codex QA if requested):** Shared CTK helpers live in `app/ui_foundation.py` across desktop screens while keeping `ScreenGuard` lock safety and tracked `ttk.Combobox` controls intact. `_cleanup_option_menu_dropdown` isolates the CustomTkinter `5.2.2` `_dropdown_menu` / `ScalingTracker` private-API compatibility shim (idempotent, destroys dropdown when alive, removes only that dropdown's bound `_set_scaling` callback, logs unexpected failures). `StudyMasterApp` tracks and cancels `_dict_check_job`, `_preferred_adaptive_job`, and `_sync_refresh_job` when its shell frame is destroyed.

## AI

```text
consumers → ai_teacher facade → AIService → AIProvider → OpenAIProvider
```

Capabilities: grade sentence, generate reading, generate listening, enrich vocabulary (POS/forms/examples), contextual word lemmatization (`/api/lemmatize`, merged on `main` via PR #48 `d1ab6b026a0b`, VPS deploy separately gated).

- OpenAI is one implementation, not the architecture ([ADR-003](decisions/ADR-003-ai-provider-boundary.md)).
- **OpenAI model migration (merged on canonical `main` via PR #49 at `912c62bf1e27`, accepted impl `039dbdad6fc9`, approved review HEAD `71c9d1c4d188` — `TECH LEAD ACCEPTED`, `APP_OPENAI_MIGRATION_APPROVED_FOR_CANONICAL_MERGE`; production VPS deployment NOT STARTED, live verification PENDING ahead of the 2027-01-14 OpenAI `gpt-4o-mini` shutdown):**
  - Default model updated to `gpt-6-luna` (`config.DEFAULT_OPENAI_MODEL`, `server.env.example`, `.env.example`).
  - `OpenAIProvider._build_chat_kwargs()` uses `max_completion_tokens` for reasoning models and official OpenAI endpoints (falling back to `max_tokens` only for non-reasoning models on custom third-party `OPENAI_BASE_URL`), explicitly sends `store=False` on official OpenAI endpoints (`base_url=None` or `*.openai.com`, omitted on custom third-party endpoints for compatibility; PR [#51](https://github.com/nguyenthaibinh19/EnglishApp/pull/51) `5a5e8742eca8`), enforces thread-local task-specific output token limits across all five AI operations (`grade_answer=700`, `generate_reading=4096`, `generate_listening=600`, `enrich_vocabulary=512`, `lemmatize_word=160`; scaled `>=512` if active reasoning is enabled), defaults `reasoning_effort="none"` for `gpt-6-luna*` (overridable via validated `OPENAI_REASONING_EFFORT`), omits `temperature` / sampling parameters on reasoning-capable models (`gpt-6*`, `gpt-5*`, `o1*`, `o3*`, `o4*`), and retains `temperature` without `reasoning_effort` for legacy `gpt-4o-mini` during migration/rollback. None of the five AI operations forward account identifiers (`user_id`, `username`, `email`), passwords, OTPs, Bearer tokens, or OpenAI `user`/`metadata` parameters.
  - `OpenAIProvider._chat_json()` fails closed unconditionally on non-empty `refusal` or `finish_reason="content_filter"` (even when parseable JSON text is also present), and cleanly rejects empty choices, empty/multipart errors, `finish_reason="length"` truncation, invalid or non-object JSON, and SDK exceptions via `AIError`, while capturing non-sensitive numeric telemetry in `last_call_metrics`.
  - `deploy/hetzner/deploy_lemmatize_update.sh` adds isolated `--ai-only` mode (5-file closure: `app_environment.py`, `config.py`, `languages.py`, `ai/base.py`, `ai/openai_provider.py`, leaving `/etc/caddy/Caddyfile`, website routing, `account_server.py`, and `caddy.service` untouched byte-for-byte) plus `--skip-caddy` and `--set-model <model>`, with end-to-end Linux privilege boundaries: never executes `guard`-owned `APP_DIR/venv/bin/python` as `root` (root helpers use root-owned `/usr/bin/python3 -I`, stdlib-only; `PY_BIN` runs only under `APP_USER` via `run_as_app_user`); eliminates all root path-based `cp`/`chown`/`chmod`/`rm`/`mv`/`mkdir` on `guard`-writable `APP_DIR` via `safe_app_fs` and `update_env_model`/`validate_env_model_file` (reading trusted source/backup bytes before permanently dropping `setgroups([]) + setgid + setuid` to `APP_USER` for writes/unlinks, dropping effective `euid`/`egid` to `APP_USER` during staging and backup reads, walking `dir_fd` with `O_NOFOLLOW | O_DIRECTORY`, rejecting destination/parent/dangling symlinks via `lstat`, and performing atomic `O_CREAT|O_EXCL|O_NOFOLLOW` + `fchmod` + `renameat` replacement with SHA-256 verification while preserving root-only backup confidentiality); stores backups in root-owned `0700` `/var/backups/language-guard-admin/updates` (historical `/var/backups/language-guard` and backup timers untouched, validating every ancestor from `/`); queries `systemctl show` for non-secret identity properties only (`ActiveState`, `SubState`, `MainPID`, `WorkingDirectory` — never `Environment` or `EnvironmentFiles`) and inspects `/proc/<MainPID>/environ` directly in memory for allowlisted non-secret keys + `settings.json` + `.env` without exposing credentials; and fails closed on any rollback `.env` read or runtime verification error.
- Production API key remains **server-side**.
- Vocabulary enrichment is advisory ([ADR-012](decisions/ADR-012-enrichment-review-before-apply.md), [ADR-013](decisions/ADR-013-ai-vocabulary-enrichment.md)).

## Account / server

- Desktop uses HTTP + account token (`Bearer` + body token).
- Authenticated AI endpoints: `/api/grade`, `/api/reading`, `/api/enrich`, `/api/listening` (plus `/api/lemmatize` merged on `main` via PR #48 `d1ab6b026a0b` + persistent SQLite quota/Caddy hardening `d581b4a1f2c4` + PR #49 GPT-6 Luna migration merged at `912c62bf1e27`).
- **Public Beta Account Registration, Privacy/18+, Identity Non-Reuse & Rollback Readiness (Live Production: registration OPEN since 2026-12-23, Owner-confirmed, [current_state.md](current_state.md); PR [#51](https://github.com/nguyenthaibinh19/EnglishApp/pull/51) DEPLOYED dark by the Owner on 2026-12-22 at canonical `main` `7994dc59f467`, previous production PR [#50](https://github.com/nguyenthaibinh19/EnglishApp/pull/50) `1bab9a279188`, with verified Public Beta accounts, durable activation marker, Resend/OTP secrets, website routing, `gpt-6-luna`, `PUBLIC_REGISTRATION_ENABLED=0` at that time; PR #51 impl `5a5e8742eca8` + `d2b88f5b6038` + `14078cade23d` — `TECH LEAD ACCEPTED`, merged on canonical `main` at `f90176cadc05`):**
  - **Three independent launch controls:** website visibility (Caddy preview routing), registration edge isolation (a Caddy `handle` gate on the 3 signup endpoints, marked `X-LSG-Gate: private`), and the backend flag `PUBLIC_REGISTRATION_ENABLED`. Caddy orders directives itself (`handle` runs before `respond`), so the gate must be a `handle` that precedes every matched `handle` able to proxy `/api/*`. While the website is in preview, non-preview requests fall through to the backend, so outside `GET /` returns its health JSON.
  - `app/account_store.py`: concurrency-safe additive schema v2 (`email`, `email_verified`, `plan_tier`, `ai_enabled`, `sync_enabled`, `research_opt_in`, `age_confirmed_18_plus`, `age_confirmed_at`, `pending_registrations`, `password_reset_codes`, `data_requests`, `erased_user_ids`), strict server-side **18+** boolean attestation (`validate_age_confirmation`, re-checked inside `verify_registration()`, collecting NO date of birth or identity documents), strictly monotonic non-reusable `user_id` allocation (`schema_meta['last_allocated_user_id']`, `_allocate_next_user_id()`, and SQLite `trg_users_preserve_hwm_after_delete`/`after_insert` triggers preserving non-reuse even across raw manual SQL `DELETE FROM users`), retryable cross-database GDPR erasure helper `erase_account_records()` + `erased_user_ids` (pseudonymous) + `erasure_journal` (hashed auth buckets of unfinished erasures), `trg_users_require_reserved_id` (blocks account creation by rolled-back code), and `accounts.identity-ledger.json` outside `accounts.db` (allocation high-water mark + erased IDs) with `reconcile_after_restore()` for disaster restores (`d2b88f5b6038`); the companion databases act as independent evidence against a stale ledger at account creation, erasure and recovery, and `auth_limits.db` carries a per-erasure receipt (`14078cade23d`), HMAC-SHA256 keyed OTPs (`OTP_HMAC_SECRET`), `scrypt` password hashing for new/reset passwords with seamless legacy PBKDF2 login, atomic `login()` session issuance (`BEGIN IMMEDIATE` + constant-time `(password_hash, salt)` & `active` revalidation), and staged non-destructive OTP persistence.
  - `app/account_server.py`: requires strict boolean `"age_confirmed_18_plus": true` and rejects unsolicited DOB/ID fields (`400`) on `POST /api/register`; fail-closed `PUBLIC_REGISTRATION_ENABLED` activation gate (defaults to disabled on missing/empty/`0`/invalid; blocks `/api/register`, `/api/verify-email` including previously pending transactions, and `/api/resend-verification` with `503` while preserving login, password recovery, Sync, and AI), uniform `/api/resend-verification` HTTP `200` across all 5 transaction states, pre-lookup email quota check (`auth_limits.check_email_quota`), authenticated rate limits on `/api/password` (`10/15m`) and `/api/account/data-request` (`5/24h`), `Cache-Control: no-store`, trusted-proxy `X-Real-IP` extraction, and empty-payload `/api/grade` guard so Desktop `v1.6.1` `session_still_valid()` consumes 0 AI quota (no desktop rebuild required). Optional learning analytics remain completely disabled (zero ingestion endpoints; `research_opt_in` is a preference flag only).
  - `app/ai_quota.py` (`ai_quota.db`) enforces shared persistent 5-route AI caps (`AI_GLOBAL_DAILY_LIMIT=600` default) + `AI_EMERGENCY_DISABLE=1` kill switch; `app/auth_limits.py` (`auth_limits.db`) enforces auth rate limits & segregated register/recovery daily email budgets; `app/email_sender.py` sends transactional OTPs via Resend (EU sending region `eu-west-1`; Resend states that stored data is in the US) (`noreply@notify.langstudyguard.com`, keeping Brevo ops alerts untouched); `app/sync_http.py` enforces `sync_enabled`.
  - `deploy/hetzner/deploy_lemmatize_update.sh`: complete 15-file stdlib-only `--public-beta` closure (`SKIP_CADDY=1`, preserving `/etc/caddy/Caddyfile`, `.env` secrets, `accounts.db`, `study_sync.db`, durable activation marker, and `gpt-6-luna`), WAL-safe root-only `0600` `accounts-pre-migration.db` disaster archive (outside `manifest.txt`, never restored during ordinary rollback), service stop (`systemctl stop language-guard.service`) BEFORE downgrade inspection (`safe_app_fs inspect-public-beta-state`), permanent fail-closed `ROLLBACK_BLOCKED_UNSAFE_DOWNGRADE` against pre-Public-Beta downgrades while permitting compatible Public-Beta-to-Public-Beta rollback (e.g. deployed PR #51 back to PR #50 `1bab9a279188`, verifying actual backed-up `OPENAI_MODEL`, and confirming the account-creation guard in `accounts.db` before restoring an older `account_store.py`). Exact HTTP API contract: [PUBLIC-BETA-ACCOUNT-AND-QUOTA.md](plans/PUBLIC-BETA-ACCOUNT-AND-QUOTA.md); Beta-to-Beta upgrade, private smoke, retention & GDPR runbook: [PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md](procedures/PUBLIC_BETA_DEPLOY_AND_VERIFICATION.md).
- **Retention and GDPR operations:** clean-up of expired auth and quota rows is activity-driven, not scheduled, and some expired rows are never pruned. Measured behaviour, requests, breaches and archive removal: [GDPR_OPERATIONS.md](procedures/GDPR_OPERATIONS.md). Data categories, recipients, legal assessments and transfers: [PUBLIC-BETA-GDPR-REGISTER-AND-ASSESSMENTS.md](plans/PUBLIC-BETA-GDPR-REGISTER-AND-ASSESSMENTS.md). The Tech Lead accepted both documents; legal sign-off (D1–D8) is open.
- Do not expose the account DB directly to the desktop client.
- Reading generation wire may still use field name `vi` for meaning — local vocab schema remains canonical `meaning`.

## Account Cloud Sync (Phase 18A store + Phase 18B.1 HTTP)

```text
account_server.py  (STUDY_SYNC_ENABLED must be exactly "1")
        ↓  Bearer session only — user_id from account_store.user_for_token()
sync_http.py
        ↓
app/sync_store.py  →  study_sync.db  (separate from accounts.db)
        ↓
vocabulary_entities + vocabulary_changes
(revision, tombstone, operation_id, change cursor)
```

- Local-first: desktop AppData remains the working store; cloud sync is not required to study.
- Phase 18A (accepted commit `94f1bf7`) implements **vocabulary entity persistence only** ([ADR-018](decisions/ADR-018-account-cloud-sync.md), status **Accepted**). It does not activate production sync.
- Phase 18B.1 (accepted commit `599e473`, [ADR-019](decisions/ADR-019-vocabulary-sync-http.md) **Accepted**) adds POST `/api/sync/vocabulary/put|delete|changes` behind a **default-off** server flag. Disabled requests do not open `study_sync.db`. Sync routes reject body-token fallback and client-supplied `user_id`.
- Phase 18B.2 (accepted commit `5f4251a`, [ADR-020](decisions/ADR-020-sync-database-backup.md) **Accepted**) adds a separate sync backup/restore path. It does not replace `backup_accounts.py` and is not on the daily timer. Phase 18B.3 (accepted commit `97f7b25`) is the production-readiness plan.
- Phase 18B.4 (accepted commit `d277791`, [ADR-021](decisions/ADR-021-sync-backup-alerts.md) **Accepted**) adds repository timer units and the source alert contract. Phase 18B.8 later installed those units and left `language-guard-sync-backup.timer` disabled. Sync-backup paging is not operational. The sync flag stays unset.
- Phase 18B.5 is **CLOSED** (GitHub-verified `69307892f779e61de7b99563eb5c76ad4296cbcc`). `app/sync_restore_verify.py` checks the newest `study-sync-*.db` by restoring it with `restore_database` into a new directory under a verification root, then opening that copy read-only. It requires `PRAGMA integrity_check` = `ok` and schema version 2, and it does not call `sync_store.connect()`. A missing backup with an absent live path is a skip and creates no database. A directory, symlink, or other non-file at the live path is a failure. The verification root is canonicalized before any mkdir or chmod, including when an ancestor symlink would land in a protected directory. Backup names must be real ASCII timestamps. The newest failure does not select an older file. Phase 18B.8 later enabled the production verify timer. Its natural `SKIPPED` result is not a successful restore.
- Phase 18B.6 is **CLOSED** at `39f3a0bbbc47dda2c213324a820d198d0f0c3501`. It is an ancestor of `main` and is not a VPS deployment. Staging is a separate copied package with its own synthetic accounts, sync database, backup directory, verification root, and proof directory. A pre-start guard refuses a non-loopback bind, port `8765`, a path that resolves into `/opt/language-guard` or `/var/backups/language-guard`, overlapping account and sync paths, symlink aliases into those trees, and a provider key other than the staging fake. An existing staging `.env` must match the staging-only allowlist before the process listens; the pre-materialization guard may run while that file is absent. Proof output is a new non-overwriting file in the proof directory. On Windows, symlink tests skipped because `os.symlink` is unavailable, including the POSIX proof-partial regression. Follow-up QA: one oversized sync request returned 413 and then `ConnectionAbortedError` (WinError 10053); a rerun passed and the full suite did not reproduce it. Local tests do not deploy that tree to the VPS or install `language-guard-staging.service`. Phase 18B.7 later closed as a controlled dark deploy of different server source; this staging drill still does not authorize a staging host.
- Phase 18B.8 health monitoring source is committed at `24e600b` (merge `65b045a`). Production deployment and the 2026-11-10 natural runs passed. The sync-verify timer is enabled. Its `ReadOnlyPaths` line prefixes the absent app and sync-backup directories with `-`. The 07:00 UTC run recorded `SKIPPED`, which is not a successful restore. The 09:00 report was provider-accepted, and the user received both messages. The sync-backup timer is installed, disabled, and inactive. Accounts snapshot mode `0600` from `09556f9` is deployed. Neither change sets `STUDY_SYNC_ENABLED`. Phase 18B.8 is CLOSED — Leader Accepted, 2026-11-10. See [HEALTH_MONITORING.md](procedures/HEALTH_MONITORING.md).
- [ADR-022](decisions/ADR-022-event-first-automatic-account-sync.md) is **Accepted**; **18C.1** shipped the local vertical slice (schema v3 + progress HTTP default-off + per-account client). **18C.2** wires signed-in Tkinter study flows through `study_data.open_study_data()` to `AccountLocalStore`, adds preferences contract v1 (`/api/sync/preferences/*` in `sync_meta`, no schema bump), account day buckets/streak, conflict-resolution UI, and consent-gated guest vocabulary import (attempt-history ledger import still deferred). Production activation remains separately gated. Schema v3 stores immutable attempts and a `progress_changes` journal. The client keeps confirmed + provisional projections. Synced means both outboxes are clear, both download streams are caught up, and no blocking conflict is open. Guest `vocab.json` / `progress.json` / `attempts.jsonl` remain for guest mode only and must not auto-upload on login.
- Login and AI routes still call `account_store.login()` / `user_for_token()` with no directory argument. Sync uses that same `user_for_token()` so it sees the same `accounts.db`. `STUDY_SYNC_DIR` overrides only the sync file.
- `deploy/hetzner/setup.sh` must package the account-server import closure (`sync_http.py`, `sync_store.py`, `vocab_identity.py`, `vocabulary_model.py`, plus the existing AI/listening modules). Importing that package with the flag unset must not create `study_sync.db`. This phase does not run the script on the VPS.
- Not in 18B.1: desktop sync, VPS deploy, production flag, Progress/SRS merge, AttemptHistory sync, settings sync.
- Optimistic concurrency via `expected_revision`; conflicts do not mutate.
- Deletes are tombstones; no silent resurrection.
- `operation_id` retries are idempotent only when the mutation matches; mismatched reuse conflicts.
- Do not store auth tokens or API keys in sync payloads.

## Off-box backup (Phase 18B.9)

Phase 18B.9 is open. The preferred store is Google Drive and the fallback is an unprovisioned Backblaze B2 bucket. [ADR-024](decisions/ADR-024-offbox-age-drive.md) accepts a local age `.age` artifact and a Drive adapter through step 18B.9D5A2C. `VERIFIED` means the downloaded ciphertext SHA-256 matches. It does not mean the daily report, a restore drill, or a production schedule. The VPS has the `lg-backup` user and an empty backup directory, and it does not have the adapter, age, or an OAuth token. `app/offbox_poc.py` remains the closed Restic proof. The step ids D4C through D5A2C1 are defined in [PHASE-18B.9-offbox-status.md](plans/PHASE-18B.9-offbox-status.md). D5A2C1 is CLOSED — Leader Accepted, 2026-11-16, as a localhost milestone. It is not installed and it is not Phase 18B.9C2.

## Environment identity, persistence, and Phase 20.3B activation

Build channel, runtime environment, backend host, account identity, data directory, Cloud Sync status, and version/SHA are **independent** facts ([ADR-025](decisions/ADR-025-environment-identity-and-isolation.md)). A Git branch or EXE filename alone does not authorize production network writes. Staging uses `%APPDATA%\langstudyguard-staging\` and never adopts the production session token or production host. Non-production `LG_DATA_DIR` overrides that overlap production AppData/install paths are rejected. Account/sync HTTP never follows credentialed redirects. Identity is visible on the login/setup window and StudyMaster. Unknown/mismatched identity fails closed. Staging EXE: `build_staging_exe.bat` → `dist-staging/langstudyguard-staging.exe` (must not overwrite `dist/langstudyguard.exe`). **Staging backend/trial is not activated** — reserved for future Owner authorization; local tests use development/localhost.

Phase 20.3B R4 (accepted preflight on unmerged PR #46; actual frozen EXE and production-connected execution **NOT STARTED**):

- Independent frozen EXE-layout anchor (`<base>/dist/langstudyguard-rc.exe`) plus matching `LG_AUTHORIZED_RC_ROOT`.
- Network-refused RC data root: exact `<base>/data`. Connected RC data root: exact `<base>/data-connected`. No generic connected-RC fallback.
- Genuine production AppData: exact `%APPDATA%\langstudyguard` after `authorize_genuine_production`. Trial/RC roots are not production.
- Strict path resolution; symlink/junction/reparse redirects refused. Authorization before legacy migration and settings access. Incomplete/refused migration does not return the authorized root as success.
- Conflicting activation markers fail closed. Network-refused 20d3 is not live connected smoke.

Practice/Sentence persistence (`learning_persistence_policy.py`): device-local; genuine production may use exact production AppData only after verified production identity. Production install dir, recovery, retired `20d1-candidate` / `20d2-readiness`, and protected `%APPDATA%\langstudyguard-rc` remain refused. Guest and account files stay separate. New practice/sentence records are not Cloud Sync payloads.

## Windows installation and Startup

Frozen `prepare()` in `app/install.py` is the installation boundary ([ADR-023](decisions/ADR-023-windows-installation-safety.md)). A source run does nothing. Staging/development frozen builds skip production install/Startup ([ADR-025](decisions/ADR-025-environment-identity-and-isolation.md)).

```text
other frozen path + installed file already present → stop, no copy, no launch, no Startup
running path is the installed exe → seed missing samples only
destination and langstudyguard.lnk both absent → exclusive first install, then one --lock shortcut
staging/dev frozen → run in place; no production LOCALAPPDATA copy; no langstudyguard.lnk
```

- One running copy per data folder: `app/single_instance.py` holds a named Windows mutex and passes requests of later starts to the open window; `app/start_blocked_app.py` is the page for a start that cannot get the data. The installer releases ownership before it starts the installed copy, and the updater starts the new one after the old process has ended.
- The production installed executable is `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe`. Learner data is `%APPDATA%\langstudyguard`.
- The Startup shortcut is created once, after a new learner confirms an emergency code or chooses to study without the lock ([ADR-029](decisions/ADR-029-optional-screen-lock.md)). Its `--lock` locks only while `config.screen_lock_on()`. Registration refuses an existing `langstudyguard.lnk` and does not delete `Dutch Guard.lnk` or unrelated shortcuts.
- A failed first install removes only the executable and link that the same attempt created.
- Process spawn is not application initialization.
- The updater can still replace the installed executable after the learner accepts an update inside the installed app. It does not recreate Startup. An external copy cannot use that path while an install exists.
- The decision is committed at `3dff28d3f78a22da0fda73a50168ed9c3d6e9d57`. Local binary status is in [current_state.md](current_state.md).

## Two distributions, one codebase

- `distribution` answers whether this is the direct app or the Microsoft Store app, before anything reads data. `store_startup` and `store_startup_ui` handle the Windows startup task, `store_coexist` keeps the two apps apart and offers the copy of study data. The direct app uses none of the last three ([ADR-031](decisions/ADR-031-microsoft-store-distribution.md)).
- `packaging/msix` builds the Store package. The steps, the texts for Partner Center and what the Owner has to do are in [docs/store](../docs/store/submission.md).

## Languages

Canonical `StudyLanguage` registry ([ADR-002](decisions/ADR-002-canonical-study-languages.md)). Study language ≠ UI/native language.
