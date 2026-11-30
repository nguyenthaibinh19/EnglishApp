# Active handoff

Rolling HOT coordination. Product position: [current_state.md](../current_state.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Checkpoint metadata

- Written: 2026-11-30.
- Tag target: `APP_20D3A_FINAL_CLOSEOUT_READY` (**do not merge** until final Architect review).
- Owner Adaptive: **`APP_20D3A_ADAPTIVE_OWNER_TRIAL_ACCEPTED`** (retest confirmed).
- Prior Architect Adaptive: `APP_20D3A_ADAPTIVE_FIX_ACCEPTED_PENDING_OWNER_RETEST` — resolved.
- Knowledge Lifecycle V1: **`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`**.
- Verified main: `f971e9c4d0b22a763875d539eacec9db855ae17e`.
- Branch: `phase20.3/production-activation`.
- Owner-accepted Adaptive RC source: `edbf1c2692d82b54cbe99515347241864428bf10` (preserved EXE `langstudyguard-rc-from-edbf1c2.exe`).
- Final closeout RC source: `2306d62b6923139b70fcc24e783b5fac057c6d7e` — SHA-256 `a7bd287f48ebfd7f6abc81798052b55d759ecd78cf49dcbed665bdb03533718a`.
- Proposed version: **v1.6.0** (not public). Public release remains **v1.5.0**.
- Network-refused launcher: `tools/launch_20d3_network_refused_rc.bat`.

## 2. Evidence

- Checklist: [PHASE-20.3-production-activation-checklist.md](../plans/PHASE-20.3-production-activation-checklist.md)
- Final closeout corrections: authorized 20d3/production persistence roots; guest-trial in account sync bootstrap; `config.reload()` token clear; AccountSyncEngine push/ack outbox evidence.
- Post-merge Owner Memory sync (after Architect merge to main): `brain sync --project-id english-app` — [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md) §9.
- Archive: [archive/INDEX.md](../archive/INDEX.md) · [stub_map.yaml](../archive/stub_map.yaml)

## 3. Next authorized action

1. Architect final review of `APP_20D3A_FINAL_CLOSEOUT_READY` — **do not merge** until acceptance.
2. After merge to verified remote main: Owner runs `brain sync --project-id english-app`.
3. Connected smoke / real AppData upgrade / public release / Startup / lock — **Owner-gated**.

## 4. STOP

- No secrets or learner records in chat.
- Do not resume 18B.9 or implement 18B.10B–E.
- Do not describe network-refused trial as live production-connected smoke.
- Do not mark 20.3A as released.
- Do not sync Brain before canonical merge; do not modify Brain engine/permissions.
