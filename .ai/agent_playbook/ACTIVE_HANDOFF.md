# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **PR #46 branch (untouched, unmerged):** `phase20.3b/production-connected-validation` at `e64e711b52103547979e5e88710416f4e6cbdfcb` (R4 impl `cd490bce…`, reviewed tip `557a1925…`, accepted docs `59d93a34…`)
- **Active review branch:** `feat/ui-unification` (PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) targeting `phase20.3b/production-connected-validation`, unmerged)
- **Prior reviewed PR #47 commits:** `8d2f15b1b035` / `a0dad1d1cc45`; F1–F4 `96ef8bfcc985` / `98eba109577d`
- **Locked ScreenGuard Adaptive + CTK quiz_app commit SHA:** `6c4fb4f84d10b6e015dd6c9ff966d09857c75d05` (9 files)
- **Canonical ≠ Memory tip:** Personal AI Brain read-only MCP at canonical main `e6419d0a9587`; Layer 4 `chk_6b15668ee6194965` `superseded` (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** Owner post-trial update on `feat/ui-unification` (`6c4fb4f84d10` + docs checkpoint): (1) CustomTkinter migration of `quiz_app.py` sentence-practice and vocab-manager views; (2) Locked `ScreenGuard` Adaptive Vocabulary route (`adaptive_vocab_allowed`, `AdaptiveVocabularyApp(locked=True, required=..., on_emergency=...)`, `AdaptiveSessionBridge(locked=True)`).
- **Status:** `DEVELOPER-TESTED` / `OWNER TRIAL PASSED` / `PENDING TECH LEAD REVIEW`.
- **Local EXE:** Rebuilt and Owner-verified at `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` (`37,065,075` B, SHA-256 `8432D68B…`); v1.5.0 backup `langstudyguard.v1.5.0.exe.bak` (`6954DBDA…`) untouched. Public GitHub Release remains **v1.5.0**.

## 3. Latest Leader / Owner decisions

- Tech Lead (2026-12-19, after `98eba109577d`): F1 & F2 accepted at source level; F4 accepted at source review pending Windows QA; additive `exercise_history` accepted in principle; required F3 purpose-aware rotation fix to resolve cross-purpose `planned` `independent_recall` starvation.
- Architect (2026-12-17): `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED` (55 pass / 7 UNVERIFIED skips / 0 fail). Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3).

## 4. Pending corrections / review

- **Pending ChatGPT Tech Lead review** on PR #47 locked ScreenGuard Adaptive Vocabulary route + `quiz_app.py` CTK views (`6c4fb4f84d10` + docs checkpoint). Owner confirmed live trial passed and wants to promote to main/production once Tech Lead approves. Do not merge or initiate Codex QA until Tech Lead approves.

## 5. Blockers / unresolved risks

- Public **v1.5.0**; PR #46 and PR #47 unmerged. Installed local EXE (`8d2f15b1b035`) predates `96ef8bfcc985` / `4d2aab8c5ba8`.
- Combined full suite (`1,248` collected: `1,211 passed / 26 skipped / 11 failed / 0 errors` across `test_health_monitor.py` standalone + remaining suite): all 11 failures are established baseline/environment issues (`native=vi` x3, `sentence_window` x4, Gate 3 reader closure x1, unfocused headless focus x2, Tcl `sizegrip.tcl` teardown flake x1 — passed standalone). Earlier single-process full run hit a cross-thread `tkinter.font.Font.__del__` GC deadlock inside `test_health_monitor.py` (diagnosed via `faulthandler`).
- Six real Windows symlink cases + one exclusive-handle denial remain **UNVERIFIED**; Gate 3 rollback reader closure **UNVERIFIED**; `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` unresolved; frozen R4 RC / connected execution **NOT STARTED**.

## 6. Local / uncommitted work

- `D:\EnglishApp`: unrelated `phase18b8/health-monitoring` (untouched).
- `D:\EnglishApp-worktrees\phase19.4a`: PR #46 at `e64e711b…` (clean, untouched).
- `D:\EnglishApp-worktrees\ui-unification`: `feat/ui-unification` (active worktree).

## 7. Evidence

- Before/after starvation proof (`planned -> free_review -> free_review` × 6 days): `98eba109577d` `ir_count=0` (`['missing_letters']*6`) → `4d2aab8c5ba8` `ir_count=2` (`['missing_letters', 'independent_recall', 'multiple_choice']×2`).
- Focused 5-suite run (`6c4fb4f84d10`): `97 passed / 0 failed / 0 skipped` (includes `test_locked_adaptive_enforces_screenguard_and_emergency_exit`, `test_quiz_app_practice_and_manager_views_use_ctk`, and all 14 `test_adaptive_vocabulary_ui.py` tests).
- Combined full suite (`1,250` total): `test_health_monitor.py` standalone `58 pass / 5 skip / 0 fail`; remaining suite `1,141 pass / 21 skip / 11 baseline fail / 14 transient Tcl setup errors in test_adaptive_vocabulary_ui.py` (`1,199 passed / 26 skipped / 11 failed / 14 errors`; zero introduced failures).
- Docs updated: [ADR-026](../decisions/ADR-026-practice-records.md), [architecture.md](../architecture.md), [invariants.md](../invariants.md), [current_state.md](../current_state.md).

## 8. Authorized / unauthorized

**Authorized:** F3 purpose-aware rotation fix, tests, `.ai/` docs, commit & push PR #47 (`feat/ui-unification`).
**Unauthorized:** Merge PR #46/#47; canonical `main` changes; rebuild/replace installed EXE or backup; public GitHub Release; Startup/AppData edits; VPS/auth/Sync/AI/Brain changes; `brain sync`; self-approval or initiating Codex QA.

## 9. Next permitted action / STOP

Return corrected PR #47 (`4d2aab8c5ba8` + docs commit) to Owner and ChatGPT Tech Lead for review.

**STOP:** Do not merge, rebuild, release, or run `brain sync` / `sync-brain.cmd`.
