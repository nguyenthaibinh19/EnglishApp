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
- **Prior reviewed baselines:** initial `91f02f956dd8`/`fbe8a63e52a5`; F1–F6 `2a48918b7d8d`/`27f6a7146734`; B1–B3 `3873812ebbc5`/`b611f098af7b`.
- **Final contract-closure implementation SHA (C1–C2):** `385292eb441fff1800bb7d766273e1f440f64a7c` (3 files).
- **Status:** `DEVELOPER-TESTED` / `PENDING TECH LEAD REVIEW` (`APP_READING_LEMMATIZATION_FINAL_CONTRACT_CLOSURE_READY_FOR_REVIEW`).
- **Scope (C1–C2 contract closure on top of F1–F6 + B1–B3):**
  - C1 (`app/reading_app.py`): explicit `AI refine` never silently discards a manually entered meaning; both same-lemma and changed-lemma AI proposals stage behind an explicit `Dùng gợi ý AI` / `Apply AI` action (`accept_pending_ai_suggestion`), invalidated on subsequent edits; seamless AI replacement preserved when no manual meaning exists.
  - C2 (`app/ai/service.py`): `AIService.lemmatize_word` treats `auth_context.use_account_proxy=True` as authoritative over routing — conflicting `profile` or `use_account_proxy=False` fails closed with `AIError` and never invokes the direct provider; legitimate server-side and explicit non-account provider calls remain preserved.
- **Test evidence (`385292eb441f`):** `tests/test_reading_lemmatization.py` **`173 passed / 0 skipped / 0 failed`**; focused + 17 adjacent suites **`347 passed / 0 skipped / 0 failed`**.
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

Await ChatGPT Tech Lead review of PR [#48](https://github.com/nguyenthaibinh19/EnglishApp/pull/48) (`feat/reading-lemmatization`, C1–C2 final contract closure at `385292eb441f` + docs checkpoint). Do not merge, deploy `/api/lemmatize` to VPS, rebuild production EXE, release, or run `brain sync` without explicit Owner authorization.
