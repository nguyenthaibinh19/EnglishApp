# Current state

> HOT rolling snapshot. Soft budget ~8–12 KB UTF-8. Historical narrative: Git pathspecs + [archive/INDEX.md](archive/INDEX.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](agent_playbook/KNOWLEDGE_LIFECYCLE.md).

## Product position (released vs merged vs pending)

| Layer | State |
|-------|--------|
| **Public release** | **v1.5.0** installed download (`154bf03c6856667cf1322cfe4e6f31996e05e09f`). Release tests: 978 passed, 24 skipped, 0 failed. Installed Study remains the classic locked quiz. |
| **Merged on main, unreleased** | Phases **19.2B–19.6** learning/UI + **Phase 20.1–20.3A** proposed **v1.6.0** source. Not in the v1.5.0 download. |
| **Phase 20.1 / 20.2** | **CLOSED** on main. 20.1 PR [#43](https://github.com/nguyenthaibinh19/EnglishApp/pull/43). 20.2 Architect `APP_20D2_ARCHITECT_ACCEPTED_CLOSED`. |
| **Phase 20.3A** | **CLOSED** — `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED` / `APP_20D3A_CLOSED_PRODUCTION_RC`. PR [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45) merge `81b53d7b8d592fe8bdc418cfb9b444a4b230d273`. Adaptive Owner-accepted (`APP_20D3A_ADAPTIVE_OWNER_TRIAL_ACCEPTED`). Proposed **v1.6.0** merged, **not** released. |
| **Knowledge lifecycle V1** | **Architect-accepted closed** (`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`). |
| **Continuous Leader handoff V1** | **Architect-accepted closed** (`APP_CONTINUOUS_LEADER_HANDOFF_V1_ARCHITECT_ACCEPTED_CLOSED`). Permanent kickoff: [LEADER_ONBOARDING_PROMPT.md](agent_playbook/LEADER_ONBOARDING_PROMPT.md). |
| **Genuine Leader transition** | **CLOSED** — `APP_GENUINE_LEADER_HANDOFF_V1_CLOSED` / docs closeout accepted. Historical ChatGPT Leader conversation. |
| **Phase 20.3B** | **Activation-safety preflight R4 accepted (bounded contract, unmerged PR #46)** — `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`; independent 55 pass / 7 UNVERIFIED skips / 0 fail. Actual frozen RC and production-connected execution **NOT STARTED**; Gate 3 rollback reader closure **UNVERIFIED**. [checklist](plans/PHASE-20.3B-production-connected-validation-checklist.md). |

## Architecture & operations (short)

- Desktop is local-first. Production AI credentials stay **server-side**. `LocalAIProvider` **NOT AUTHORIZED**.
- **Production Cloud Sync (three facts):** (1) historical pilot **ON** 2026-11-24; (2) **not rechecked** 2026-11-27; (3) further activation still **Owner-gated**. `SKIPPED` ≠ restore success.
- Runtime modes: local-candidate / isolated 20d2 / network-refused 20d3 / production-connected RC / installed production — `learning_runtime` policy.
- Practice / sentence records **device-local**. Genuine production persistence requires verified identity and exact AppData. Identity: [ADR-025](decisions/ADR-025-environment-identity-and-isolation.md).
- Proposed v1.6.0: unlocked Adaptive after production / production-RC authorization. Locked ScreenGuard keeps legacy quiz. Public v1.5.0 remains classic.

### Operational recovery boundaries (concise)

- Do not promote `.local\20d1-candidate\`, `.local\20d2-readiness\`, prior RC AppData, or recovery roots as production.
- Authorized 20d3 RC: independent frozen layout under `.local\20d3-release\`; network-refused data exact `<base>/data`; connected data exact `<base>/data-connected`; `LG_AUTHORIZED_RC_ROOT` must match. Ordinary production AppData: `%APPDATA%\langstudyguard` when genuine production is authorized.
- Backup timers gated; `SKIPPED` is not restore success.
- UNSAFE audit / `--lock` DEFERRED / D5A2D2–D3 FAIL — [NEGATIVE_KNOWLEDGE.md](agent_playbook/NEGATIVE_KNOWLEDGE.md).

## Current task / review checkpoint

- **Verified main:** `e6419d0a95875df3bf119a6076e954555cb4d8ee`. Product RC merge under it: PR #45 `81b53d7…`.
- **Final 20.3A RC build identity:** source `2306d62b6923139b70fcc24e783b5fac057c6d7e` under `.local\20d3-release\`. Actual frozen **R4** rebuild: **NOT STARTED**.
- **Accepted preflight:** Phase 20.3B R4 implementation `cd490bce3c2dbcb1774677e7df43c217016e445a`; reviewed tip `557a1925e684c666d3fc59a7320a951eb16cb081` (PR #46, unmerged). Evidence and limits: [checklist](plans/PHASE-20.3B-production-connected-validation-checklist.md).
- **Working model (Owner decision 2026-12-19):** Owner controls roadmap/scope/pace; Antigravity primary implementer and `.ai/` maintainer; ChatGPT Tech Lead / Architect; Codex independent QA after major Tech Lead reviews; Cursor optional support. Historical: 2026-12-17 Owner+ChatGPT primary. [workflow](agent_playbook/AI_AGENT_WORKFLOW.md).
- **Final docs checkpoint accepted:** `59d93a3469878868f750773875bdd4bf6e4759b7` received Tech Lead acceptance (`APP_FINAL_DOCUMENTATION_RECONCILIATION_ARCHITECT_ACCEPTED`, `APP_CURSOR_TO_ANTIGRAVITY_HANDOFF_READY`). Cursor documentation reconciliation is **CLOSED**. Antigravity onboarding complete (`APP_ANTIGRAVITY_PRIMARY_DEVELOPER_ONBOARDING_COMPLETE`).
- **Active feature/review branch:** `feat/ui-unification` (PR [#47](https://github.com/nguyenthaibinh19/EnglishApp/pull/47), base `phase20.3b/production-connected-validation` @ `e64e711b52103547979e5e88710416f4e6cbdfcb`; PR #46 untouched and unmerged).
  - Prior reviewed code/tests: `8d2f15b1b035328c8a40db675ea0b5111616bf62` (docs `a0dad1d1cc457f69a0534bb81819dde6335cdb89`).
  - **F1–F4 corrections:** `96ef8bfcc9851f2341eb3fd04980d6e248e4a861` (docs `98eba109577d`); F1/F2 accepted at source-review, F4 accepted pending Windows QA.
  - **F3 purpose-aware rotation correction:** `4d2aab8c5ba825eb8edd9b0c85438e2462ecf0a1` (docs `04828f2d69cd`) — approved by Tech Lead.
  - **Owner post-trial locked Adaptive (`6c4fb4f84d10`), F1–F3 locked safety (`9e3af9fa5293`), & exception-safe terminal finalization (`c7eb6a7e2baf`):**
    - Unified both unlocked and locked ScreenGuard Vocabulary onto `AdaptiveVocabularyApp` (`adaptive_vocab_allowed`; `SentencePracticeApp` remains unlocked-only via `adaptive_unlocked_allowed`), using `allow_future_fallback=True` with `FUTURE` fallback words strictly practice-only, and migrated `VocabQuizApp` practice/manager subviews to CTK.
    - Hardened locked safety (`9e3af9fa5293`) & exception-safe finalization (`c7eb6a7e2baf`): required locked sessions block ordinary premature `_leave()`, recover empty/incomplete/stale/failed sessions safely to still-locked `StudyMaster`, handle `apply_independent_write` exceptions without blind replay, guarantee `practice_store` cleanup and window destruction in `finally` even if `bridge.note_finished()` or `on_completed()` raises (preserving `_bridge_completed` vs `_completion_notified` distinction without rolling back valid evidence), keep `_emergency_exit()` usable whenever `_window_alive()` is True, and unify parent & child confirmed Emergency Exit on `_force_emergency_terminate()`.
    - Test evidence (`c7eb6a7e2baf`): focused 13-suite run `197 passed / 3 skipped / 1 host-locale native=vi baseline failure` (`tests/test_locked_adaptive_safety.py` 14/14 PASS including real scheduled parent guard recovery without manual `_show_menu()`); combined full regression (`1,264` total): `test_health_monitor.py` standalone `58 passed / 5 skipped / 0 failed` + remaining suite `1,168 passed / 21 skipped / 12 baseline/env failed / 0 errors` = `1,226 passed / 26 skipped / 12 failed / 0 errors` (zero introduced regressions).
  - Status: **`APP_UI_UNIFICATION_LOCKED_ADAPTIVE_TECH_LEAD_ACCEPTED` (2026-12-20, source-review level)** for implementation `c7eb6a7e2baf6a2df84c2555b2de2e80cc837fb1` / reviewed HEAD `bf42d4d3717d64b13037994127a72c7a6e668687` and the ADR-026 amendment. **Distinction:** source-review acceptance is **NOT** independent Codex QA, **NOT** PR merge approval, and **NOT** public release approval. PR #46 and PR #47 remain OPEN and unmerged; public GitHub Release remains **v1.5.0**.
  - Current local installed EXE (untouched): `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` (`37,065,075` B, SHA-256 `8432D68B31E49E2D9BE3370D6B0D93D207F3117C6F10C52F72818CC4B0B51C42`, built from `6c4fb4f84d10`; predates `9e3af9fa5293` and `c7eb6a7e2baf`); original v1.5.0 backup `langstudyguard.v1.5.0.exe.bak` (`6954DBDADEC226140AC35E55395FFDA0C20A31B1EBAFFDE643C7EDCD6D6EE1E9`) preserved untouched. Public GitHub Release remains **v1.5.0**.
- **Owner Memory sync:** after accepted merge to verified remote `main`, `brain sync --project-id english-app`. Do not sync from unmerged branches. Layer 4 finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` remains unresolved.
- **Next:** Awaiting Owner decision on next authorized operation (independent Codex QA, PR #46/#47 merge, local EXE rebuild from `c7eb6a7e2baf`, frozen R4 RC / connected validation, Gate 3 rollback reader closure, or public v1.6.0 release — all separately Owner-gated).
- **Coordination:** [ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md).

## Applicable restrictions

- No public release / installed EXE / Startup / actual ScreenGuard lock without Owner authorization.
- No live production backend / live AI / real learner AppData without a new Owner-gated 20.3B brief.
- **18B.9 PAUSED, NOT CLOSED.** Drive **NOT CONFIGURED**. **18B.10B–E NOT AUTHORIZED**.
- External read-only AI Memory MCP pilot **approved**; in-product AI Memory / Taste Skill **not authorized**.
- Do not reopen accepted R4 or introduce R5 from documentation work.

## Next authorized action

1. Await explicit Owner instruction: independent Codex QA on PR #47 (`c7eb6a7e2baf`), PR #46/#47 merge to `main`, local EXE rebuild from `c7eb6a7e2baf`, or next product work.
2. Only under explicit Owner authorization: actual frozen R4 RC build and isolated smoke; production-connected smoke and/or controlled upgrade (note deferred Gate 3 `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED`); public GitHub Release; `brain sync --project-id english-app` after verified merge to `main`.

## Pointers (WARM)

- [invariants.md](invariants.md) · [architecture.md](architecture.md) · [roadmap.md](roadmap.md)
- [archive/INDEX.md](archive/INDEX.md) · [AI_AGENT_WORKFLOW.md](agent_playbook/AI_AGENT_WORKFLOW.md)
