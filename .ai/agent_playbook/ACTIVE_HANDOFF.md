# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical `main` merges (2026-12-20):**
  - PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46) (`phase20.3b/production-connected-validation`, `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`) merged at `7230ab0`.
  - PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) (`feat/ui-unification`, accepted impl `c7eb6a7e2baf`, closeout docs `cade1c145440`, `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`) merged at `9c5bfed5cdd1a90337fb5901e55573435c07aeec`.
- **Public release:** **`v1.6.0`** (Owner-authorized release 2026-12-20 from `main`, asset `langstudyguard.zip`; `APP_VERSION = "1.6.0"`).
- **Personal AI Brain:** Synchronized against `origin/main` after `v1.6.0` push (`sync-brain.cmd`); Layer 4 staleness (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`) tracked separately.

## 2. Active task and scope

- **Active feature branch / PR:** `feat/reading-lemmatization` / PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (branched from `origin/main` `b5ff10f0f443`, worktree `D:\EnglishApp-worktrees\reading-lemmatization`).
- **Prior reviewed baselines:** initial `91f02f956dd8`/`fbe8a63e52a5`; F1–F6 `2a48918b7d8d`/`27f6a7146734`.
- **Final consistency implementation SHA (B1–B3):** `3873812ebbc5321407e676c212272e6461c116f7` (9 files).
- **Status:** `DEVELOPER-TESTED` / `PENDING TECH LEAD REVIEW` (`APP_READING_LEMMATIZATION_FINAL_CONSISTENCY_READY_FOR_TECH_LEAD_REVIEW`).
- **Scope (B1–B3 final consistency corrections on top of F1–F6):**
  - B1 (`app/reading_app.py`, `app/dictionary.py`): meaning provenance (`none|auto|manual` bound to `(word, word_rev)`) clears completed/pending auto-meanings on word edits or toggles; manual meanings preserved as drafts requiring explicit re-confirmation; empty target word rejected (never restoring a previous lemma); `dictionary.lookup_with_headword` preserves conservative F1 ambiguity (e.g. Dutch `paarden` with `paard`+`paren` returns `("", [])`); Translate and Save enforce the same non-mutating mismatch contract on different lexical headwords.
  - B2 (`app/reading_app.py`): thread-safe `_ai_lemma_lock` around `_ai_lemma_inflight` / `_ai_lemma_cache`; inflight key released in worker `finally` (and on launch exception) independently of destroyed-widget callback suppression in `ui_common.run_async`; zero duplicate concurrent calls; reopening after completion succeeds cleanly.
  - B3 (`app/config.py`, `app/ai/base.py`, `app/ai/service.py`, `app/ai_teacher.py`, `app/account_client.py`, `app/reading_app.py`, `app/main.py`): immutable `LemmatizeAuthContext` (`use_account_proxy`, `user_id`, bound `token` with `repr=False`, monotonic `config.account_auth_epoch()`, `account_generation`) revalidated before and after dispatch; never substitutes another account's token, never falls back to direct desktop AI provider on logout, rejects `A -> B -> A` switch-away-and-back callbacks, never caches under invalid/mismatched scopes, and hashes token fingerprints in cache keys (zero raw tokens in logs/diagnostics). Preserves explicit non-account provider mode.
- **Test evidence (`3873812ebbc5`):** `tests/test_reading_lemmatization.py` **`171 passed / 0 skipped / 0 failed`**; focused + 17 adjacent suites **`345 passed / 0 skipped / 0 failed`**; `test_locked_adaptive_safety.py` + `test_adaptive_vocabulary.py` `42 passed / 1 pre-existing random-seed failure` (`test_locked_adaptive_safety.py:1125` `card.missing_chars`, already on `main`).
- **VPS / Release boundary:** `/api/lemmatize` has NOT been deployed to VPS `langstudyguard.com` (before deploy: persistent rate limits & quotas, global OpenAI spending safeguards, Caddy edge protection & timeouts); public release remains `v1.6.0` (`fda24795e12c`); installed local EXE (`35EC02A6…`) and v1.5.0 backup (`6954DBDA…`) untouched; Brain sync NOT run.
- **Completed prior milestone:** PR #46 & PR #47 merged into `main`; `v1.6.0` released (`fda24795e12c`), locally installed, and Personal AI Brain synced (`b5ff10f0f443`).

## 3. Latest Leader / Owner decisions

- Owner (2026-12-20): Authorized merging PR #46 & PR #47 to `main`, building/installing and publishing GitHub Release `v1.6.0`, syncing AI Memory, and scheduling Reading Hybrid Contextual Lemmatization as the next feature.
- Tech Lead (2026-12-20): `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` at source-review level for `c7eb6a7e2baf` / `bf42d4d3717d` and ADR-026 amendment.
- Architect (2026-12-17): `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED` (55 pass / 7 UNVERIFIED skips / 0 fail). Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3).

## 4. Remaining open gates / limitations

- Independent Codex QA was not executed prior to Owner-authorized `v1.6.0` release.
- Six real Windows symlink cases + one exclusive-handle denial remain **UNVERIFIED**; Gate 3 rollback-reader closure (`APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`) remains **UNVERIFIED**; `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` remains open in Personal AI Brain.
- Full regression on `c7eb6a7e2baf` (`1,264` total): `1,226 passed / 26 skipped / 12 baseline/env failed / 0 errors` (`test_health_monitor.py` standalone `58 pass / 5 skip / 0 fail` + remaining suite `1,168 pass / 21 skip / 12 fail / 0 err`). Single-process full pytest still hits unrelated cross-thread `tkinter.font.Font.__del__` GC deadlock in `test_health_monitor.py`.

## 5. Local worktrees

- `D:\EnglishApp`: unrelated `phase18b8/health-monitoring` (untouched).
- `D:\EnglishApp-worktrees\release-v1.6.0`: canonical `main` (clean release worktree).
- Original v1.5.0 backup: `C:\Users\mrbin\AppData\Local\langstudyguard\langstudyguard.v1.5.0.exe.bak` (`36,250,260` B, SHA-256 `6954DBDA…`, untouched).

## 6. Next permitted action

Await ChatGPT Tech Lead review of PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (`feat/reading-lemmatization`, B1–B3 final consistency corrections at `3873812ebbc5` + docs checkpoint). Do not merge, deploy `/api/lemmatize` to VPS, rebuild production EXE, release, or run `brain sync` without explicit Owner authorization.
