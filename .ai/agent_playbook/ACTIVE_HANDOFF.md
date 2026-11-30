# Active handoff

Rolling HOT coordination for continuous Leader recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified content tip):** `93ef8a945d2d9935088b4d1de082a0709af69298` (handoff V1 package; product closeout under it: `5b53d239…`). Confirm `origin/main` after any stamp refresh.
- **Active branch / revision:** `main` (no open Phase 20.3B implementation branch)
- **Canonical ≠ Memory tip:** Personal AI Brain is orientation only; verify live Git.

## 2. Active task and scope

- **Task:** Continuous Leader handoff V1 delivered — Leader review of `APP_CONTINUOUS_LEADER_HANDOFF_V1_READY_FOR_REVIEW`.
- **Exact scope:** documentation governance only; no application source, tests, EXE, or Phase 20.3B start.
- **Product gate:** Phase **20.3A CLOSED**; Phase **20.3B NOT STARTED**.

## 3. Latest Leader / Owner decisions

- **Leader/Architect (20.3A):** `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED` / `APP_20D3A_CLOSED_PRODUCTION_RC` (PR [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45) merge `81b53d7…`).
- **Owner Adaptive:** `APP_20D3A_ADAPTIVE_OWNER_TRIAL_ACCEPTED`.
- **Owner (this task):** Continuous Leader handoff V1 **APPROVED** for documentation delivery on main.
- **Knowledge lifecycle:** `APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED` (reconciled on verified main `5b53d23…`).

## 4. Pending corrections / review

- This documentation checkpoint awaits Leader review acceptance of `APP_CONTINUOUS_LEADER_HANDOFF_V1_READY_FOR_REVIEW`.
- No open Adaptive or 20.3A source corrections.

## 5. Blockers / unresolved risks

- Public release remains **v1.5.0**; proposed **v1.6.0** merged unreleased.
- Production-connected RC / real upgrade / installed EXE / Startup / lock: **Owner-gated** (20.3B).
- **18B.9 PAUSED**; **18B.10B–E NOT AUTHORIZED**.
- Layer 4 Brain checkpoints may lag live Git until Owner runs post-merge `brain sync`.

## 6. Local / uncommitted work

- None on clean `main` after docs tip; report `git status` if dirty.

## 7. Evidence

- 20.3A: [PHASE-20.3-production-activation-checklist.md](../plans/PHASE-20.3-production-activation-checklist.md) · PR #45
- 20.3B (not started): [PHASE-20.3B-production-connected-validation-checklist.md](../plans/PHASE-20.3B-production-connected-validation-checklist.md)
- Final RC build identity: `2306d62b6923139b70fcc24e783b5fac057c6d7e`
- Lifecycle: [lifecycle_manifest.yaml](../lifecycle_manifest.yaml) · [archive/stub_map.yaml](../archive/stub_map.yaml)
- Onboarding prompt: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md) §3.3

## 8. Authorized / unauthorized

**Authorized now:** documentation-only checkpoint under `.ai/` for this handoff protocol; Leader onboarding/review of Cursor docs report.

**Unauthorized:** Phase 20.3B live activation; app source/test/EXE changes; merge of unrelated work; deploy; VPS; production AppData; Startup; public release; Brain engine/permission changes; inventing Owner/Leader decisions.

## 9. Next permitted action / STOP

1. Leader reviews this continuous-handoff V1 package; genuine new-chat onboarding uses §3.3 kickoff when Owner starts it.
2. Owner may run `brain sync --project-id english-app` if Memory still lags (post-20.3A merge).
3. Phase 20.3B only under a **new** Owner/Architect brief.

**STOP:** No Phase 20.3B start from this checkpoint. No secrets/learner data in chat. Onboarding ≠ implementation authorization.
