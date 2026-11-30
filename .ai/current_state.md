# Current state

> HOT rolling snapshot. Soft budget ~8–12 KB UTF-8. Historical narrative: Git `3c116b2497ccb7f61d31dc05852dd12250bfebbf:.ai/current_state.md` and [archive/INDEX.md](archive/INDEX.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](agent_playbook/KNOWLEDGE_LIFECYCLE.md).

## Product position (released vs merged vs pending)

| Layer | State |
|-------|--------|
| **Public release** | **v1.5.0** installed download (`154bf03c6856667cf1322cfe4e6f31996e05e09f`). Release tests: 978 passed, 24 skipped, 0 failed. |
| **Merged on main, unreleased** | Phases **19.2B–19.6** learning/UI. Not in the v1.5.0 download. |
| **Phase 20.1 / 20.2** | **CLOSED** on main. 20.1 PR [#43](https://github.com/nguyenthaibinh19/EnglishApp/pull/43) `d8b4df32f44c9656555cd7a104cf1118ceff5f9d`. 20.2 Architect `APP_20D2_ARCHITECT_ACCEPTED_CLOSED` @ `f971e9c4d0b22a763875d539eacec9db855ae17e`. |
| **Phase 20.3A** | Closeout in progress: Adaptive Vocabulary Owner-trial **blocker fix** (non-terminating / 0/5 progress). Adaptive **not** Owner-accepted until retest. Foundation accepted with corrections. Proposed **v1.6.0** — **not** released. |
| **Knowledge lifecycle V1** | **Architect-accepted closed** (`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`). Reviewed intro `6419c89acc2e402da042655d90c64e4c0d32aa58`; closeout `1e9faf3d1856543fa1590b15b6aef67b7419c5af`. |

## Architecture & operations (short)

- Desktop is local-first. Production AI credentials stay **server-side**. `LocalAIProvider` **NOT AUTHORIZED**.
- **Production Cloud Sync (three facts):** (1) historical pilot **ON** 2026-11-24; (2) **not rechecked** 2026-11-27; (3) further activation still **Owner-gated**. `SKIPPED` ≠ restore success.
- Runtime modes: local-candidate / isolated 20d2 / network-refused 20d3 / production-connected RC / installed production — single policy via `learning_runtime` (`trial_guest_boundary_active`, `screen_lock_activation_allowed`, `authorize_genuine_production`).
- Practice / sentence records **device-local**. Identity: [ADR-025](decisions/ADR-025-environment-identity-and-isolation.md).
- Locked ScreenGuard keeps legacy quiz; unlocked Adaptive is proposed v1.6.0 scope under review.

### Operational recovery boundaries (concise)

- Do not promote `.local\20d1-candidate\`, `.local\20d2-readiness\`, or prior RC AppData/recovery as production; corrected RC lives under `.local\20d3-release\`.
- Backup timers gated; `SKIPPED` is not restore success.
- UNSAFE audit / `--lock` DEFERRED / D5A2D2–D3 FAIL — [NEGATIVE_KNOWLEDGE.md](agent_playbook/NEGATIVE_KNOWLEDGE.md).

## Current task / review checkpoint

- **Verified main:** `f971e9c4d0b22a763875d539eacec9db855ae17e`.
- **Branch:** `phase20.3/production-activation` — Adaptive stay-on-success + progress label + hard defer (Owner 0/5 blocker).
- **Owner retest:** network-refused RC under `.local\20d3-release\` via `tools/launch_20d3_network_refused_rc.bat`. Adaptive acceptance **pending**.
- **Evidence plan:** [PHASE-20.3-production-activation-checklist.md](plans/PHASE-20.3-production-activation-checklist.md).
- **Coordination:** [ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md).

## Applicable restrictions

- No public release / installed EXE / Startup / actual ScreenGuard lock without Owner authorization.
- No live production backend / live AI / real learner AppData from RC trials.
- **18B.9 PAUSED, NOT CLOSED.** Drive **NOT CONFIGURED**. **18B.10B–E NOT AUTHORIZED**.
- External read-only AI Memory MCP pilot **approved**; in-product AI Memory / Taste Skill **not authorized**.

## Next authorized action

1. Owner retests Adaptive Vocabulary on rebuilt network-refused RC.
2. Architect reviews 20.3A closeout after Adaptive retest — **do not merge** until acceptance.
3. Production-connected smoke / real upgrade / public release remain Owner-gated.

## Pointers (WARM)

- [invariants.md](invariants.md) · [architecture.md](architecture.md) · [roadmap.md](roadmap.md)
- [archive/INDEX.md](archive/INDEX.md) · [AI_AGENT_WORKFLOW.md](agent_playbook/AI_AGENT_WORKFLOW.md)
