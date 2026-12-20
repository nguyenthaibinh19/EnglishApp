# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **PR #46 branch (untouched, unmerged):** `phase20.3b/production-connected-validation` at `e64e711b52103547979e5e88710416f4e6cbdfcb` (R4 impl `cd490bce…`, reviewed tip `557a1925…`, accepted docs `59d93a34…`)
- **Active review branch:** `feat/ui-unification` (PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47) targeting `phase20.3b/production-connected-validation`, unmerged)
- **Prior reviewed PR #47 commits (historical):** `8d2f15b1b035` / `a0dad1d1cc45`; F1–F4 `96ef8bfcc985` / `98eba109577d`; F3 rotation `4d2aab8c5ba8` / `04828f2d69cd`; locked Adaptive `6c4fb4f84d10` / `afd4899701d9`; locked safety F1–F3 `9e3af9fa5293` / `d53915bd0a2d`
- **Accepted PR #47 implementation SHA:** `c7eb6a7e2baf6a2df84c2555b2de2e80cc837fb1` (reviewed HEAD `bf42d4d3717d64b13037994127a72c7a6e668687`, `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` at source-review level, 2026-12-20)
- **Canonical ≠ Memory tip:** Personal AI Brain read-only MCP at canonical main `e6419d0a9587`; Layer 4 `chk_6b15668ee6194965` `superseded` (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** PR #47 UI unification + unified single-exercise Adaptive Vocabulary + locked ScreenGuard safety & exception-safe terminal finalization (`c7eb6a7e2baf` / reviewed HEAD `bf42d4d3717d`) — **CLOSED AT SOURCE-REVIEW LEVEL** (`APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`).
- **Status:** `TECH LEAD ACCEPTED AT SOURCE-REVIEW LEVEL` (**NOT** independently QA'd, PR #46 & PR #47 **UNMERGED**, **NOT** publicly released). No further product-code changes requested for this phase.
- **Current local installed EXE (untouched):** `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` is the prior `6c4fb4f84d10` Owner trial build (`37,065,075` B, SHA-256 `8432D68B31E49E2D9BE3370D6B0D93D207F3117C6F10C52F72818CC4B0B51C42`; predates `9e3af9fa5293` and `c7eb6a7e2baf`). Original v1.5.0 backup `langstudyguard.v1.5.0.exe.bak` (`36,250,260` B, SHA-256 `6954DBDADEC226140AC35E55395FFDA0C20A31B1EBAFFDE643C7EDCD6D6EE1E9`) is untouched. *(Historical: an earlier `8d2f15b1b035` local build `7875692B…` was replaced during Owner trials on 2026-12-19.)* Public GitHub Release remains **v1.5.0**.

## 3. Latest Leader / Owner decisions

- Tech Lead (2026-12-20, after `bf42d4d3717d`): **`APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`** — accepted implementation `c7eb6a7e2baf6a2df84c2555b2de2e80cc837fb1` and ADR-026 amendment at source-review level (distinct from independent QA, PR merge, and release approval).
- Owner (2026-12-19): Unify both unlocked and locked ScreenGuard Vocabulary onto Adaptive Vocabulary; promote after Tech Lead approval.
- Architect (2026-12-17): `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED` (55 pass / 7 UNVERIFIED skips / 0 fail). Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3).

## 4. Pending corrections / review

- **Source review CLOSED (`APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`).** No further product-code changes requested for this phase.
- **Outstanding release gates (separately Owner-gated):** independent Codex QA (if requested), PR #46 & PR #47 merge to `main`, local EXE rebuild from `c7eb6a7e2baf`, frozen R4 RC / connected validation, Gate 3 rollback reader closure, public v1.6.0 GitHub Release, and `brain sync --project-id english-app` after verified merge to `main`.

## 5. Blockers / unresolved risks

- Public **v1.5.0**; PR #46 and PR #47 unmerged. Current installed local EXE (`8432D68B…`, built from `6c4fb4f84d10`) predates `9e3af9fa5293` and `c7eb6a7e2baf` and was intentionally left untouched.
- Current combined full suite (`c7eb6a7e2baf`, `1,264` collected): `1,226 passed / 26 skipped / 12 failed / 0 errors` (`test_health_monitor.py` standalone `58 pass / 5 skip / 0 fail` + remaining suite `1,168 pass / 21 skip / 12 fail / 0 err`). All 12 failures are established baseline/Windows environment issues (`native=vi` x4, `sentence_window` x4, Gate 3 reader closure x1, unfocused headless focus x1, transient Tcl `panedwindow.tcl` x1, transient Windows loopback `WinError 10053` on HTTP 413 x1). Single-process full pytest still hits unrelated cross-thread `tkinter.font.Font.__del__` GC deadlock inside `test_health_monitor.py`. *(Historical: prior `4d2aab8c5ba8` run was `1,211 passed / 26 skipped / 11 failed / 0 errors` on `1,248` tests; `9e3af9fa5293` was `1,222 passed / 26 skipped / 10 failed / 1 error` on `1,259` tests.)*
- Six real Windows symlink cases + one exclusive-handle denial remain **UNVERIFIED**; Gate 3 rollback reader closure **UNVERIFIED**; `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` unresolved; frozen R4 RC / connected execution **NOT STARTED**.

## 6. Local / uncommitted work

- `D:\EnglishApp`: unrelated `phase18b8/health-monitoring` (untouched).
- `D:\EnglishApp-worktrees\phase19.4a`: PR #46 at `e64e711b…` (clean, untouched).
- `D:\EnglishApp-worktrees\ui-unification`: `feat/ui-unification` (active worktree).

## 7. Evidence

- Before/after terminal finalization proof (`bridge.note_finished()` / `on_completed()` raising):
  - BEFORE (`d53915bd0a2d`): both cases left `window_alive=True, store_closed=0, terminated=True, emergency_ran=False`.
  - AFTER (`c7eb6a7e2baf`): both cases clean up (`window_alive=False, store_closed=1, terminated=True`), distinguish `bridge_completed=False` vs `True`, and if `window.destroy()` fails (`alive_after_fail=True`), `_emergency_exit()` stays usable (`emergency_ran=True`).
- Focused 13-suite run (`c7eb6a7e2baf`): `197 passed / 3 skipped / 1 baseline native=vi failure` (`tests/test_locked_adaptive_safety.py` 14/14 PASS including tests A–E and real scheduled parent guard recovery without manual `_show_menu()`).
- Current combined full suite (`c7eb6a7e2baf`, `1,264` total): `1,226 passed / 26 skipped / 12 failed / 0 errors` (zero introduced regressions).
- Docs reconciled: [ADR-026](../decisions/ADR-026-practice-records.md), [architecture.md](../architecture.md), [invariants.md](../invariants.md), [current_state.md](../current_state.md).

## 8. Authorized / unauthorized

**Authorized:** Documentation-only closeout checkpoint under `.ai/` recording `APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED`.
**Unauthorized without explicit Owner authorization:** Product-code edits; Codex QA initiation; merge PR #46/#47; canonical `main` changes; rebuild/replace installed EXE or backup; public GitHub Release; Startup/AppData edits; VPS/auth/Sync/AI/Brain changes; `brain sync`.

## 9. Next permitted action / STOP

**STOP and await the Owner's next instruction.** Do not merge, rebuild, release, initiate Codex QA, or run `brain sync` / `sync-brain.cmd` until explicitly directed by the Owner.
