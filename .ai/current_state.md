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
  - **Owner post-trial update (`6c4fb4f84d10b6e015dd6c9ff966d09857c75d05`, Owner trial passed 2026-12-19):** (1) Migrated `VocabQuizApp` `_build_practice_view` (AI sentence grading) & `_build_manager_view` to CustomTkinter (`ui_common.set_text` updated for CTK); (2) Enabled **locked ScreenGuard Adaptive Vocabulary** (`adaptive_vocab_allowed`, `AdaptiveVocabularyApp(locked=True, required=..., on_emergency=...)`, `AdaptiveSessionBridge(locked=True)` for planned sessions) while keeping `ScreenGuard` lock enforcement, required completion, Emergency Exit, F1/F2/F3 boundaries, and unlocked-only `SentencePracticeApp`. Focused 5-suite run: `97 passed / 0 failed / 0 skipped`; combined full suite (`1,250` total): `1,199 passed / 26 skipped / 11 baseline failed / 14 transient Tcl setup errors in test_adaptive_vocabulary_ui.py` (passed `14/14` standalone).
  - Status: **`DEVELOPER-TESTED` / `OWNER TRIAL PASSED` / `PENDING TECH LEAD REVIEW`** — NOT Architect-accepted on the locked-route change, NOT independently QA'd, NOT a public GitHub Release.
  - Local installed EXE: `%LOCALAPPDATA%\langstudyguard\langstudyguard.exe` (`37,065,075` B, SHA-256 `8432D68B31E49E2D9BE3370D6B0D93D207F3117C6F10C52F72818CC4B0B51C42`); original v1.5.0 backup `langstudyguard.v1.5.0.exe.bak` (`6954DBDADEC226140AC35E55395FFDA0C20A31B1EBAFFDE643C7EDCD6D6EE1E9`) preserved untouched. Public GitHub Release remains **v1.5.0**.
- **Owner Memory sync:** after accepted merge to verified remote `main`, `brain sync --project-id english-app`. Do not sync from unmerged branches. Layer 4 finding `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` remains unresolved.
- **Next:** ChatGPT Tech Lead review of `feat/ui-unification` PR (base `phase20.3b/production-connected-validation`), then independent Codex QA if requested. Frozen R4 RC, production-connected execution, controlled upgrade, PR #46 merge, and public GitHub Release remain separately Owner-gated.
- **Coordination:** [ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md).

## Applicable restrictions

- No public release / installed EXE / Startup / actual ScreenGuard lock without Owner authorization.
- No live production backend / live AI / real learner AppData without a new Owner-gated 20.3B brief.
- **18B.9 PAUSED, NOT CLOSED.** Drive **NOT CONFIGURED**. **18B.10B–E NOT AUTHORIZED**.
- External read-only AI Memory MCP pilot **approved**; in-product AI Memory / Taste Skill **not authorized**.
- Do not reopen accepted R4 or introduce R5 from documentation work.

## Next authorized action

1. ChatGPT Tech Lead reviews corrected PR #47 (`96ef8bfcc985` + docs checkpoint) against `phase20.3b/production-connected-validation`; Codex independent QA follows only after Tech Lead acceptance.
2. Only under a **new** Owner brief: actual frozen R4 RC build and isolated smoke; rebuilding local EXE with `96ef8bfcc985`; connected smoke and/or controlled upgrade.
3. Merging PRs to `main` and publishing a public GitHub Release remain separately Owner-gated.

## Pointers (WARM)

- [invariants.md](invariants.md) · [architecture.md](architecture.md) · [roadmap.md](roadmap.md)
- [archive/INDEX.md](archive/INDEX.md) · [AI_AGENT_WORKFLOW.md](agent_playbook/AI_AGENT_WORKFLOW.md)
