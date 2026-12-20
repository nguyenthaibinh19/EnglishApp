# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical `main` merges (2026-12-20):**
  - PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46) (`phase20.3b/production-connected-validation`, `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`) merged at `7230ab0`.
  - PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) (`feat/ui-unification`, accepted impl `c7eb6a7e2baf`, closeout docs `cade1c145440`, `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`) merged at `9c5bfed5cdd1a90337fb5901e55573435c07aeec`.
- **Public release:** **`v1.6.0`** (Owner-authorized release 2026-12-20 from `main`, asset `langstudyguard.zip`; `APP_VERSION = "1.6.0"`).
- **Personal AI Brain:** Synchronized against `origin/main` after `v1.6.0` push (`sync-brain.cmd`); Layer 4 staleness (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`) tracked separately.

## 2. Active task and scope

- **Active feature branch / PR:** `feat/reading-lemmatization` (branched from `origin/main` `b5ff10f0f443`, worktree `D:\EnglishApp-worktrees\reading-lemmatization`).
- **Implementation SHA:** `91f02f956dd862d59255c39c3e0cdabe38b8b4d5` (10 files, +2061/-25).
- **Status:** `DEVELOPER-TESTED` / `OWNER PREVIEW PASSED` / `PENDING TECH LEAD REVIEW`.
- **Scope:**
  - `app/lemmatizer.py`: Tier 1 offline lemmatizer (curated irregulars across 7 languages, `'t kofschip`-aware Dutch + multilingual morphological candidate generation, anti-overstemming stopwords, article-aware `find_existing_vocab_entry`, sanitized optional contextual AI hook).
  - `app/dictionary.py`: `has_headword` (zero-network local SQLite oracle) and `lookup_with_headword`.
  - `app/ai/base.py`, `app/ai/openai_provider.py`, `app/ai/service.py`, `app/ai_teacher.py`, `app/account_client.py`, `app/account_server.py`: `AIProvider.lemmatize_word` + authenticated `POST /api/lemmatize` (strictly validated/sanitized, server-side key only, never mutates vocab).
  - `app/reading_app.py`: In-window editable `Từ cần lưu` lemma UX (`Dạng bài`/`Dạng gốc` toggle), article-aware duplicate guard, automatic Reading sentence `example`, and silent background contextual AI refinement that never overwrites manual user edits and never pauses ScreenGuard.
  - `tests/test_reading_lemmatization.py`: 68 tests (focused 6-suite run: `109 passed / 0 failed`; combined full regression `1,331` total: `1,295 passed / 26 skipped / 10 baseline failed / 0 errors`).
- **VPS / Release boundary:** `/api/lemmatize` has NOT been deployed to VPS `langstudyguard.com` (desktop falls back silently to Tier 1 offline); public release remains `v1.6.0` (`fda24795e12c`); installed local EXE (`35EC02A6…`) and v1.5.0 backup (`6954DBDA…`) untouched.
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

Await ChatGPT Tech Lead review of the `feat/reading-lemmatization` PR (`91f02f956dd8` + docs commit). Do not merge, deploy `/api/lemmatize` to VPS, rebuild production EXE, release, or run `brain sync` without explicit Owner authorization.
