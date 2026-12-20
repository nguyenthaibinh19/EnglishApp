# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **PR #46 branch (untouched, unmerged):** `phase20.3b/production-connected-validation` at `e64e711b52103547979e5e88710416f4e6cbdfcb` (R4 impl `cd490bce…`, reviewed tip `557a1925…`, accepted docs `59d93a34…`)
- **Active review branch:** `feat/ui-unification` (PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) targeting `phase20.3b/production-connected-validation`, unmerged)
- **Prior reviewed PR #47 commits:** `8d2f15b1b035` / `a0dad1d1cc45`; F1–F4 `96ef8bfcc985` / `98eba109577d`; F3 rotation `4d2aab8c5ba8` / `04828f2d69cd`; locked Adaptive `6c4fb4f84d10` / `afd4899701d9`
- **Locked Adaptive safety correction commit SHA (F1–F3):** `9e3af9fa529314817b320c0c2c8a7adf23f367f0` (5 files)
- **Canonical ≠ Memory tip:** Personal AI Brain read-only MCP at canonical main `e6419d0a9587`; Layer 4 `chk_6b15668ee6194965` `superseded` (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** PR #47 locked ScreenGuard Adaptive Vocabulary safety corrections F1–F3 (`9e3af9fa5293` + docs checkpoint).
- **Status:** `DEVELOPER-TESTED` / `PENDING TECH LEAD REVIEW`.
- **Local EXE (untouched):** `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` remains prior `6c4fb4f84d10` Owner trial build (`8432D68B…`, predates `9e3af9fa5293`); v1.5.0 backup `langstudyguard.v1.5.0.exe.bak` (`6954DBDA…`) untouched. Public GitHub Release remains **v1.5.0**.

## 3. Latest Leader / Owner decisions

- Tech Lead (2026-12-19, after `98eba109577d`): F1 & F2 accepted at source level; F4 accepted at source review pending Windows QA; additive `exercise_history` accepted in principle; required F3 purpose-aware rotation fix to resolve cross-purpose `planned` `independent_recall` starvation.
- Architect (2026-12-17): `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED` (55 pass / 7 UNVERIFIED skips / 0 fail). Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3).

## 4. Pending corrections / review

- **Pending ChatGPT Tech Lead review** on PR #47 locked Adaptive safety corrections F1–F3 (`9e3af9fa5293` + docs checkpoint) and proposed ADR-026 amendment (`DEVELOPER-TESTED / PENDING TECH LEAD REVIEW`). Do not merge, rebuild EXE, or initiate Codex QA until approved.

## 5. Blockers / unresolved risks

- Public **v1.5.0**; PR #46 and PR #47 unmerged. Installed local EXE (`8d2f15b1b035`) predates `96ef8bfcc985` / `4d2aab8c5ba8`.
- Combined full suite (`1,248` collected: `1,211 passed / 26 skipped / 11 failed / 0 errors` across `test_health_monitor.py` standalone + remaining suite): all 11 failures are established baseline/environment issues (`native=vi` x3, `sentence_window` x4, Gate 3 reader closure x1, unfocused headless focus x2, Tcl `sizegrip.tcl` teardown flake x1 — passed standalone). Earlier single-process full run hit a cross-thread `tkinter.font.Font.__del__` GC deadlock inside `test_health_monitor.py` (diagnosed via `faulthandler`).
- Six real Windows symlink cases + one exclusive-handle denial remain **UNVERIFIED**; Gate 3 rollback reader closure **UNVERIFIED**; `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` unresolved; frozen R4 RC / connected execution **NOT STARTED**.

## 6. Local / uncommitted work

- `D:\EnglishApp`: unrelated `phase18b8/health-monitoring` (untouched).
- `D:\EnglishApp-worktrees\phase19.4a`: PR #46 at `e64e711b…` (clean, untouched).
- `D:\EnglishApp-worktrees\ui-unification`: `feat/ui-unification` (active worktree).

## 7. Evidence

- Before/after F2 proof: `afd4899701d9` `_close_complete()` with `_authoritative_write_failed=True` → `RecursionError: maximum recursion depth exceeded`; `9e3af9fa5293` → clean idempotent termination (`terminated=True, phase=closed, completed=[], exists=0`).
- Focused 12-suite run (`9e3af9fa5293`): `188 passed / 3 skipped / 1 baseline native=vi failure` (`tests/test_locked_adaptive_safety.py` 9/9 PASS; `tests/test_ui_lifecycle.py` PASS; enriched CTK `VocabQuizApp` mocked AI grading + vocab CRUD PASS).
- Combined full suite (`1,259` total): `test_health_monitor.py` standalone `58 pass / 5 skip / 0 fail`; remaining suite `1,164 pass / 21 skip / 10 baseline/env fail / 1 transient Tcl setup error` = `1,222 passed / 26 skipped / 10 failed / 1 error` (zero introduced regressions).
- Docs updated: [ADR-026](../decisions/ADR-026-practice-records.md), [architecture.md](../architecture.md), [invariants.md](../invariants.md), [current_state.md](../current_state.md).

## 8. Authorized / unauthorized

**Authorized:** F1–F3 locked Adaptive safety corrections, regression tests, `.ai/` docs, commit & push PR #47 (`feat/ui-unification`).
**Unauthorized:** Merge PR #46/#47; canonical `main` changes; rebuild/replace installed EXE or backup; public GitHub Release; Startup/AppData edits; VPS/auth/Sync/AI/Brain changes; `brain sync`; self-approval or initiating Codex QA.

## 9. Next permitted action / STOP

Return corrected PR #47 (`9e3af9fa5293` + docs commit) to Owner and ChatGPT Tech Lead for review (`APP_UI_UNIFICATION_LOCKED_ADAPTIVE_SAFETY_CORRECTION_READY_FOR_TECH_LEAD_REVIEW`).

**STOP:** Do not merge, rebuild, release, or run `brain sync` / `sync-brain.cmd`.
