# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **PR #46 branch (untouched, unmerged):** `phase20.3b/production-connected-validation` at `e64e711b52103547979e5e88710416f4e6cbdfcb` (R4 impl `cd490bce…`, reviewed tip `557a1925…`, accepted docs `59d93a34…`)
- **Active review branch:** `feat/ui-unification` (PR targeting `phase20.3b/production-connected-validation`, unmerged)
- **Code/tests commit SHA:** `8d2f15b1b035328c8a40db675ea0b5111616bf62` (23 files: Wave 1 + Wave 2 CTK UI unification + unified 1-exercise-per-word Vocabulary)
- **Canonical ≠ Memory tip:** Personal AI Brain read-only MCP at canonical main `e6419d0a9587`; Layer 4 `chk_6b15668ee6194965` `superseded` (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** Wave 1 + Wave 2 UI Unification + Unified single-exercise Vocabulary mode (`DEVELOPER-TESTED` / `PENDING TECH LEAD REVIEW`).
- **Scope:** Shared CTK helpers in `app/ui_foundation.py` across desktop windows; single `Từ vựng` / `Vocabulary` button in `StudyMaster`; 1 varied active exercise/word/session with rotation (`multiple_choice`, `missing_letters`, `independent_recall`); `allow_future_fallback=True` for unlocked `StudyMaster`; `adaptive_study.py` docstring & copy debt resolved.
- **Local build/install (Owner-authorized 2026-12-19):** Production EXE built from `8d2f15b1b035` (`37,051,409` B, SHA-256 `7875692B6304421F4A6B232827618EE95A9EF58B241CDDE2D9827CDA402DC3A4`, `account_server_url` only) installed at `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe`; v1.5.0 backed up to `langstudyguard.v1.5.0.exe.bak` (`36,250,260` B, SHA-256 `6954DBDADEC226140AC35E55395FFDA0C20A31B1EBAFFDE643C7EDCD6D6EE1E9`). `%APPDATA%\langstudyguard` & Startup untouched. Public GitHub Release remains **v1.5.0**.

## 3. Latest Leader / Owner decisions

- Owner (2026-12-19): Approved Wave 1+2 UI unification; directed merging duplicate `Adaptive`/`Từ vựng` into 1 exercise/word/session; authorized local production EXE build + `%LOCALAPPDATA%` install with v1.5.0 `.bak` backup; authorized commit/push/PR on `feat/ui-unification` for ChatGPT Tech Lead review.
- Tech Lead (2026-12-19, prior checkpoint): `APP_FINAL_DOCUMENTATION_RECONCILIATION_ARCHITECT_ACCEPTED`; `APP_CURSOR_TO_ANTIGRAVITY_HANDOFF_READY`.
- Architect (2026-12-17): `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED` (55 pass / 7 UNVERIFIED skips / 0 fail). Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3).

## 4. Pending corrections / review

- **Pending ChatGPT Tech Lead review** on `feat/ui-unification` PR (code `8d2f15b1b035` + docs commit), including proposed ADR-026 amendment on whether MC / unhinted missing-letters exact answers should set `mastered=True` in `LearningAttempt` / `Progress.record`.
- Independent Codex QA pending after Tech Lead review.

## 5. Blockers / unresolved risks

- Public **v1.5.0**; PR #46 and `feat/ui-unification` PR remain unmerged.
- Pre-existing test caveats: `test_home_and_studymaster_lifecycle_on_one_tk` hangs on 300ms `_ensure_missing_dictionaries` `wait_window`; headless Windows focus tests (`test_ctk_keyboard.py`, `test_study_card_ui.py`) fail when unfocused; `test_phase19_6_library_progress_settings.py::test_learning_state_label_quiet_and_truthful` fails under `native=vi`; full regression suite not clean (R4 baseline: 1188 pass / 26 skip / 9 fail / 11 errors).
- Six real Windows symlink cases + one exclusive-handle denial remain **UNVERIFIED**; Gate 3 rollback reader closure **UNVERIFIED**; `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` unresolved.
- Actual frozen R4 RC / production-connected execution remain **NOT STARTED**.

## 6. Local / uncommitted work

- `D:\EnglishApp`: unrelated `phase18b8/health-monitoring` with local untracked artifacts (untouched).
- `D:\EnglishApp-worktrees\phase19.4a`: PR #46 at `e64e711b…` (clean, untouched).
- `D:\EnglishApp-worktrees\ui-unification`: `feat/ui-unification` (active worktree).

## 7. Evidence

- Developer tests on `feat/ui-unification`: 14 Wave 2 suites `128 passed`; 9 vocabulary/activation/lifecycle suites (excluding hanging `test_home_and_studymaster_lifecycle_on_one_tk`) 2 failures -> fixed `drive_success` + re-ran `test_adaptive_vocabulary.py` + `test_tab_leaves_the_final_missing_letter_field`: `24 passed, 0 failed`; `StudyMasterApp` row button check: `['Từ vựng', 'Câu', 'Đọc', 'Nghe', 'Bỏ']`.
- Preview EXE `--rc-smoke --check`: `ExitCode: 0`, `status: "ok"`, SHA-256 `D766BC4949232DC02D3D12DE7E10B742C31B84D3567383CAC42C93A58AA62967`.
- Docs updated: [current_state.md](../current_state.md), [invariants.md](../invariants.md), [architecture.md](../architecture.md), [ADR-026](../decisions/ADR-026-practice-records.md).

## 8. Authorized / unauthorized

**Authorized:** `feat/ui-unification` commit, push, PR creation; local production EXE build & `%LOCALAPPDATA%` install with v1.5.0 `.bak`; `.ai/` docs checkpoint.
**Unauthorized:** Merge to `main` or PR #46; public GitHub Release; Startup shortcut edits; real learner AppData modification; VPS/auth/Sync/AI/Brain changes; running `brain sync` before canonical merge.

## 9. Next permitted action / STOP

1. Submit `feat/ui-unification` PR for ChatGPT Tech Lead review; address any review feedback.
2. Independent Codex QA after Tech Lead acceptance.

**STOP:** Do not merge, publish a GitHub Release, or run `brain sync` / `sync-brain.cmd` before an accepted merge to `main`.
