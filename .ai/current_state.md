# Current state

> HOT rolling snapshot. Soft budget ~8–12 KB UTF-8. Historical narrative: Git pathspecs + [archive/INDEX.md](archive/INDEX.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](agent_playbook/KNOWLEDGE_LIFECYCLE.md).

## Product position (released vs merged vs pending)

| Layer | State |
|-------|--------|
| **Public release** | **v1.5.0** installed download (`154bf03c6856667cf1322cfe4e6f31996e05e09f`). Release tests: 978 passed, 24 skipped, 0 failed. |
| **Merged on main, unreleased** | Phases **19.2B–19.6** learning/UI + **Phase 20.1–20.3A** proposed **v1.6.0** source. Not in the v1.5.0 download. |
| **Phase 20.1 / 20.2** | **CLOSED** on main. 20.1 PR [#43](https://github.com/nguyenthaibinh19/EnglishApp/pull/43). 20.2 Architect `APP_20D2_ARCHITECT_ACCEPTED_CLOSED`. |
| **Phase 20.3A** | **CLOSED** — `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED` / `APP_20D3A_CLOSED_PRODUCTION_RC`. PR [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45) merge `81b53d7b8d592fe8bdc418cfb9b444a4b230d273`. Adaptive Owner-accepted (`APP_20D3A_ADAPTIVE_OWNER_TRIAL_ACCEPTED`). Proposed **v1.6.0** merged, **not** released. |
| **Knowledge lifecycle V1** | **Architect-accepted closed** (`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`). |
| **Continuous Leader handoff V1** | **Architect-accepted closed** (`APP_CONTINUOUS_LEADER_HANDOFF_V1_ARCHITECT_ACCEPTED_CLOSED`). Permanent kickoff: [LEADER_ONBOARDING_PROMPT.md](agent_playbook/LEADER_ONBOARDING_PROMPT.md). |
| **Genuine Leader transition** | **CLOSED** — `APP_GENUINE_LEADER_HANDOFF_V1_CLOSED` / docs closeout accepted. New ChatGPT Leader is active. |
| **Phase 20.3B** | **Activation-safety preflight R4 accepted (bounded contract, unmerged PR #46)** — `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`; independent 55 pass / 7 UNVERIFIED skips / 0 fail. Actual frozen RC and production-connected execution **NOT STARTED**; Gate 3 rollback reader closure **UNVERIFIED**. [checklist](plans/PHASE-20.3B-production-connected-validation-checklist.md). |

## Architecture & operations (short)

- Desktop is local-first. Production AI credentials stay **server-side**. `LocalAIProvider` **NOT AUTHORIZED**.
- **Production Cloud Sync (three facts):** (1) historical pilot **ON** 2026-11-24; (2) **not rechecked** 2026-11-27; (3) further activation still **Owner-gated**. `SKIPPED` ≠ restore success.
- Runtime modes: local-candidate / isolated 20d2 / network-refused 20d3 / production-connected RC / installed production — `learning_runtime` policy.
- Practice / sentence records **device-local**. Identity: [ADR-025](decisions/ADR-025-environment-identity-and-isolation.md).
- Unlocked Adaptive is in proposed v1.6.0 merged source; locked ScreenGuard keeps legacy quiz until a later brief.

### Operational recovery boundaries (concise)

- Do not promote `.local\20d1-candidate\`, `.local\20d2-readiness\`, prior RC AppData, or recovery roots as production.
- Authorized 20d3 RC data: under `.local\20d3-release\` (exact resolved path at startup). Ordinary production AppData: `%APPDATA%\langstudyguard` when genuine production is authorized.
- Backup timers gated; `SKIPPED` is not restore success.
- UNSAFE audit / `--lock` DEFERRED / D5A2D2–D3 FAIL — [NEGATIVE_KNOWLEDGE.md](agent_playbook/NEGATIVE_KNOWLEDGE.md).

## Current task / review checkpoint

- **Verified main:** `e6419d0a95875df3bf119a6076e954555cb4d8ee`. Product RC merge under it: PR #45 `81b53d7…`.
- **Final RC build identity:** source `2306d62b6923139b70fcc24e783b5fac057c6d7e` under `.local\20d3-release\`.
- **Leader:** new ChatGPT conversation active (`APP_GENUINE_LEADER_HANDOFF_V1_CLOSED`). Kickoff: [LEADER_ONBOARDING_PROMPT.md](agent_playbook/LEADER_ONBOARDING_PROMPT.md).
- **Accepted preflight:** Phase 20.3B R4 implementation `cd490bce3c2dbcb1774677e7df43c217016e445a`; reviewed tip `557a1925e684c666d3fc59a7320a951eb16cb081` (PR #46, unmerged). Evidence and limits: [checklist](plans/PHASE-20.3B-production-connected-validation-checklist.md).
- **Working model (Owner decision 2026-12-17):** Owner + ChatGPT directly develop; ChatGPT owns official `.ai/` documentation; Cursor optional, Codex selective independent QA. [workflow](agent_playbook/AI_AGENT_WORKFLOW.md).
- **Owner Memory sync:** `brain sync --project-id english-app` if document index lags; Layer 4 freshness remains a Brain concern.
- **Next:** Primary developer takeover and read-only recovery of applicable architecture/source/tests; draft a new scoped Owner/Architect brief for actual frozen RC build, isolated smoke and subsequent connected/upgrade gates — [checklist](plans/PHASE-20.3B-production-connected-validation-checklist.md).
- **Coordination:** [ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md).

## Applicable restrictions

- No public release / installed EXE / Startup / actual ScreenGuard lock without Owner authorization.
- No live production backend / live AI / real learner AppData without Owner-gated 20.3B brief.
- **18B.9 PAUSED, NOT CLOSED.** Drive **NOT CONFIGURED**. **18B.10B–E NOT AUTHORIZED**.
- External read-only AI Memory MCP pilot **approved**; in-product AI Memory / Taste Skill **not authorized**.

## Next authorized action

1. Complete documentation-only takeover checkpoint; recover the applicable code/architecture in a pinned worktree and prepare the next scoped brief.
2. Only under a **new** Owner/Architect brief: actual frozen RC build and isolated smoke; separately scoped connected smoke and/or controlled upgrade. Do not treat preflight acceptance as execution permission.
3. Public release / installed EXE replacement remain separately Owner/Architect-gated.

## Pointers (WARM)

- [invariants.md](invariants.md) · [architecture.md](architecture.md) · [roadmap.md](roadmap.md)
- [archive/INDEX.md](archive/INDEX.md) · [AI_AGENT_WORKFLOW.md](agent_playbook/AI_AGENT_WORKFLOW.md)
