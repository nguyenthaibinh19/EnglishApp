# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **PR #46 branch (untouched, unmerged):** `phase20.3b/production-connected-validation` at `e64e711b52103547979e5e88710416f4e6cbdfcb` (R4 impl `cd490bce…`, reviewed tip `557a1925…`, accepted docs `59d93a34…`)
- **Active review branch:** `feat/ui-unification` (PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) targeting `phase20.3b/production-connected-validation`, unmerged)
- **Prior reviewed PR #47 commits:** code `8d2f15b1b035328c8a40db675ea0b5111616bf62`, docs `a0dad1d1cc457f69a0534bb81819dde6335cdb89`
- **F1–F4 corrections commit SHA:** `96ef8bfcc9851f2341eb3fd04980d6e248e4a861` (13 files)
- **Canonical ≠ Memory tip:** Personal AI Brain read-only MCP at canonical main `e6419d0a9587`; Layer 4 `chk_6b15668ee6194965` `superseded` (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** PR #47 Tech Lead corrections F1–F4 (`DEVELOPER-TESTED` / `PENDING TECH LEAD REVIEW`).
- **Scope:** F1 exercise completion vs SRS mastery (`write=None` for MC/ML/guided typing); F2 domain + UI practice-only boundaries (`FUTURE` fallback, `free_review`, bridge refusal); F3 additive `exercise_history` table + bounded LRU rotation (no 5s heuristic); F4 CTK `5.2.2` dropdown cleanup & `StudyMasterApp` timer teardown.
- **Local EXE (untouched during F1–F4):** `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` remains the prior `8d2f15b1b035` build (`7875692B…`); v1.5.0 backup `langstudyguard.v1.5.0.exe.bak` (`6954DBDA…`). Rebuild/replace NOT authorized in this correction task. Public GitHub Release remains **v1.5.0**.

## 3. Latest Leader / Owner decisions

- Owner / Tech Lead (2026-12-19): Preserve UI unification, single `Từ vựng` button, and 1 varied exercise/word/session; fix F1 (P1), F2 (P1), F3 (P2), and F4 hardening; do not rebuild EXE or merge PR #46/#47; return for Tech Lead review.
- Architect (2026-12-17): `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED` (55 pass / 7 UNVERIFIED skips / 0 fail). Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3).

## 4. Pending corrections / review

- **Pending ChatGPT Tech Lead review** on corrected PR #47 (`96ef8bfcc985` + docs commit) and proposed ADR-026 amendment (`DEVELOPER-TESTED / PENDING TECH LEAD REVIEW`).
- Do not initiate Codex QA until Tech Lead approves.

## 5. Blockers / unresolved risks

- Public **v1.5.0**; PR #46 and PR #47 unmerged. Installed local EXE (`8d2f15b1b035`) predates `96ef8bfcc985` corrections.
- Full suite run (`1,224` collected: `1,186 passed / 26 skipped / 12 failed / 0 errors`): 10 failures reproduced identically on pinned baseline `e64e711b5210` (`native=vi` x3, `sentence_window` x4, `init.tcl`/`tk.tcl` x1, Gate 3 v1.5.0 reader closure x1, unfocused `study_card_ui` x1); 1 unfocused flake (`test_ctk_keyboard`) passed standalone; 1 introduced failure (`test_listening_lazy_tts::test_first_capability_check_uses_run_async`, `.configure()` vs `.config()`) fixed & verified PASS.
- Six real Windows symlink cases + one exclusive-handle denial remain **UNVERIFIED**; Gate 3 rollback reader closure **UNVERIFIED**; `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` unresolved; frozen R4 RC / connected execution **NOT STARTED**.

## 6. Local / uncommitted work

- `D:\EnglishApp`: unrelated `phase18b8/health-monitoring` (untouched).
- `D:\EnglishApp-worktrees\phase19.4a`: PR #46 at `e64e711b…` (clean, untouched).
- `D:\EnglishApp-worktrees\ui-unification`: `feat/ui-unification` (active worktree).

## 7. Evidence

- Focused F1–F4 & ScreenGuard run (12 suites incl. `test_home_and_studymaster_lifecycle_on_one_tk`): `153 passed / 3 skipped / 2 baseline native=vi failures`.
- Full pytest run on `ui-unification`: `1,186 passed / 26 skipped / 12 failed / 0 errors` (2m4s, Python 3.13.13, Win 11); baseline comparison confirmed 10/12 baseline, 1/12 focus flake, 1/12 fixed (`test_first_capability_check_uses_run_async` PASS).
- Docs updated: [current_state.md](../current_state.md), [invariants.md](../invariants.md), [architecture.md](../architecture.md), [ADR-026](../decisions/ADR-026-practice-records.md), [lessons.md](../lessons.md).

## 8. Authorized / unauthorized

**Authorized:** F1–F4 code/test fixes, `.ai/` docs, commit & push PR #47 (`feat/ui-unification`).
**Unauthorized:** Merge PR #46/#47; canonical `main` changes; rebuild/replace installed EXE or backup; public GitHub Release; Startup/AppData edits; VPS/auth/Sync/AI/Brain changes; `brain sync`; self-approval or initiating Codex QA.

## 9. Next permitted action / STOP

Return corrected PR #47 (`96ef8bfcc985` + docs commit) to Owner and ChatGPT Tech Lead for review.

**STOP:** Do not merge, rebuild, release, or run `brain sync` / `sync-brain.cmd`.
