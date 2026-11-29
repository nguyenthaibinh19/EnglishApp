# Active handoff

Rolling HOT coordination. Product position: [current_state.md](../current_state.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Checkpoint metadata

- Written: 2026-11-29.
- Tag target: `APP_20D3A_CORRECTED_PRODUCTION_RC_READY_FOR_REVIEW` (**do not merge** without Architect acceptance).
- Knowledge Lifecycle V1: **`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`**.
- Prior: `APP_20D3A_PRODUCTION_FOUNDATION_ACCEPTED_CORRECTIONS_REQUIRED`.
- Verified main: `f971e9c4d0b22a763875d539eacec9db855ae17e`.
- Branch: `phase20.3/production-activation`.
- Prior RC source: `3c116b2497ccb7f61d31dc05852dd12250bfebbf` (preserved artifact when rebuilt).
- Proposed version: **v1.6.0** (not public). Public release remains **v1.5.0**.
- Network-refused launcher: `tools/launch_20d3_network_refused_rc.bat`.
- Connected procedure (Owner-gated): `tools/launch_20d3_production_connected_rc.bat.example`.

## 2. Evidence

- Checklist: [PHASE-20.3-production-activation-checklist.md](../plans/PHASE-20.3-production-activation-checklist.md)
- Corrections: unified guest-trial + screen-lock policy; `authorize_genuine_production`; public account-client/sync injected tests
- Smoke evidence: `.local\20d3-release\network-refused-smoke-evidence.json`
- Archive: [archive/INDEX.md](../archive/INDEX.md) · [stub_map.yaml](../archive/stub_map.yaml)

## 3. Next authorized action

1. Architect reviews corrected 20.3A RC package.
2. Owner may run network-refused trial only.
3. Connected smoke / real AppData upgrade / public release / Startup / lock — **Owner-gated**.

## 4. STOP

- No secrets or learner records in chat.
- Do not resume 18B.9 or implement 18B.10B–E.
- Do not describe network-refused trial as live production-connected smoke.
- Do not mark 20.3A as released.
- Do not modify the AI Memory Brain engine; AuthorityTier MCP failure is recorded, not re-debugged.
