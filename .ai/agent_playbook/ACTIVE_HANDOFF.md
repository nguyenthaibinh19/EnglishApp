# Active handoff

Rolling HOT coordination. Product position: [current_state.md](../current_state.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Checkpoint metadata

- Written: 2026-11-30.
- Closed: `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED` / `APP_20D3A_CLOSED_PRODUCTION_RC`.
- Owner Adaptive: `APP_20D3A_ADAPTIVE_OWNER_TRIAL_ACCEPTED`.
- Knowledge Lifecycle V1: `APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`.
- PR: [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45) merge `81b53d7b8d592fe8bdc418cfb9b444a4b230d273`.
- Approved tip merged: `e8230939887fbbfa29275c7f98145bfc51e41ffa`.
- Final RC build identity: `2306d62b6923139b70fcc24e783b5fac057c6d7e`.
- Public release remains **v1.5.0**. Proposed **v1.6.0** is merged unreleased.
- Production-connected RC and real upgrade remain **Owner-gated** (Phase 20.3B).

## 2. Evidence

- Phase 20.3A plan: [PHASE-20.3-production-activation-checklist.md](../plans/PHASE-20.3-production-activation-checklist.md)
- Phase 20.3B checklist: [PHASE-20.3B-production-connected-validation-checklist.md](../plans/PHASE-20.3B-production-connected-validation-checklist.md)
- Lifecycle: [lifecycle_manifest.yaml](../lifecycle_manifest.yaml) · [archive/stub_map.yaml](../archive/stub_map.yaml)

## 3. Next authorized action

1. **Owner:** run `brain sync --project-id english-app` (merge verified; do not skip).
2. Begin Phase 20.3B only under a new Owner/Architect brief.
3. No public release / installed EXE / Startup / lock without separate authorization.

## 4. STOP

- Merge acceptance ≠ production activation or public release.
- No secrets or learner records in chat.
- Do not resume 18B.9 or implement 18B.10B–E.
- Do not modify AI Memory Brain engine or permissions.
