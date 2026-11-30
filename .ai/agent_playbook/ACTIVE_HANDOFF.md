# Active handoff

Rolling HOT coordination for continuous Leader recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified before this addendum):** `0fda32cd614340adef257f8ce562f1a083665beb`. Confirm `origin/main` after this docs tip.
- **Active branch / revision:** `main` (no open Phase 20.3B implementation branch)
- **Canonical ≠ Memory tip:** Personal AI Brain / Web Brief is orientation only; verify live Git.

## 2. Active task and scope

- **Task:** Continuous Leader handoff V1 **addendum** — permanent `LEADER_ONBOARDING_PROMPT.md` + Web Brief ownership; still under `APP_CONTINUOUS_LEADER_HANDOFF_V1_READY_FOR_REVIEW`.
- **Exact scope:** documentation governance only; no application source, tests, EXE, Brain engine/permissions, or Phase 20.3B start.
- **Product gate:** Phase **20.3A CLOSED**; Phase **20.3B NOT STARTED**.

## 3. Latest Leader / Owner decisions

- **Leader/Architect (20.3A):** `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED` / `APP_20D3A_CLOSED_PRODUCTION_RC` (PR [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45) merge `81b53d7…`).
- **Owner Adaptive:** `APP_20D3A_ADAPTIVE_OWNER_TRIAL_ACCEPTED`.
- **Owner (handoff V1):** Continuous Leader handoff V1 **APPROVED**; addendum extends permanent onboarding prompt + Web Brief ownership.
- **Knowledge lifecycle:** `APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED` (reconciled on verified main `5b53d23…`).

## 4. Pending corrections / review

- Documentation checkpoint awaits Leader review acceptance of `APP_CONTINUOUS_LEADER_HANDOFF_V1_READY_FOR_REVIEW` (including this addendum).
- No open Adaptive or 20.3A source corrections.

## 5. Blockers / unresolved risks

- Public release remains **v1.5.0**; proposed **v1.6.0** merged unreleased.
- Production-connected RC / real upgrade / installed EXE / Startup / lock: **Owner-gated** (20.3B).
- **18B.9 PAUSED**; **18B.10B–E NOT AUTHORIZED**.
- Layer 4 Brain checkpoints may lag live Git until Owner runs post-merge `brain sync`.

## 6. Local / uncommitted work

- Docs addendum in progress on `main` until pushed; report `git status` if dirty thereafter.

## 7. Evidence

- 20.3A: [PHASE-20.3-production-activation-checklist.md](../plans/PHASE-20.3-production-activation-checklist.md) · PR #45
- 20.3B (not started): [PHASE-20.3B-production-connected-validation-checklist.md](../plans/PHASE-20.3B-production-connected-validation-checklist.md)
- Final RC build identity: `2306d62b6923139b70fcc24e783b5fac057c6d7e`
- Lifecycle: [lifecycle_manifest.yaml](../lifecycle_manifest.yaml) · [archive/stub_map.yaml](../archive/stub_map.yaml)
- Onboarding prompt: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md)
- Web Brief ownership / path: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md) §6

## 8. Authorized / unauthorized

**Authorized now:** documentation-only checkpoint under `.ai/` for this handoff addendum; Leader onboarding/review of Cursor docs report.

**Unauthorized:** Phase 20.3B live activation; app source/test/EXE changes; merge of unrelated work; deploy; VPS; production AppData; Startup; public release; Brain engine/permission changes; inventing Owner/Leader decisions; second canonical Web Brief inside EnglishApp.

## 9. Next permitted action / STOP

1. Leader reviews continuous-handoff V1 + addendum; Owner starts genuine new-chat onboarding via [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md) (optionally attaching the Web Brief file).
2. Owner may run `brain sync --project-id english-app` if Memory still lags.
3. Phase 20.3B only under a **new** Owner/Architect brief.

**STOP:** No Phase 20.3B start from this checkpoint. No secrets/learner data in chat. Onboarding ≠ implementation authorization. Web Brief ≠ authorization.
