# Active handoff

Rolling HOT coordination checkpoint (~3–5 KB). Product position: [current_state.md](../current_state.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md). This file is **not** a second source of truth.

## 1. Checkpoint metadata

- Written: 2026-11-29.
- Tag target (product RC): `APP_20D3A_PRODUCTION_RC_READY_FOR_REVIEW` — **do not merge** without Architect acceptance of 20.3A.
- Knowledge lifecycle: `APP_KNOWLEDGE_LIFECYCLE_V1_ACCEPTED_WITH_MINOR_CORRECTIONS` (reviewed docs `6419c89acc2e402da042655d90c64e4c0d32aa58`); closeout tag target `APP_KNOWLEDGE_LIFECYCLE_V1_CLOSEOUT_READY`.
- Prior Architect acceptance: `APP_20D2_ARCHITECT_ACCEPTED_CLOSED`.
- Verified main: `f971e9c4d0b22a763875d539eacec9db855ae17e`.
- Branch: `phase20.3/production-activation`. RC identity commit: `3c116b2497ccb7f61d31dc05852dd12250bfebbf` (**do not rebuild**).
- Proposed version: **v1.6.0** (not public). Public release remains **v1.5.0**.
- RC root: `.local\20d3-release\` — network-refused launcher `tools/launch_20d3_network_refused_rc.bat` (**not** live connected smoke).
- AI Memory: external read-only MCP pilot **approved** for briefing; verify live Git; **no** install into LangStudyGuard.

## 2. Evidence

- Checklist: [PHASE-20.3-production-activation-checklist.md](../plans/PHASE-20.3-production-activation-checklist.md)
- 20d2 carry-forward: `.local\20d2-readiness\` (not production)
- 20d3 smoke evidence: `.local\20d3-release\network-refused-smoke-evidence.json`
- Archive provenance: [archive/INDEX.md](../archive/INDEX.md) + [archive/stub_map.yaml](../archive/stub_map.yaml)
- Negative knowledge: [NEGATIVE_KNOWLEDGE.md](NEGATIVE_KNOWLEDGE.md)

## 3. Next authorized action

1. Architect reviews **Phase 20.3A RC** (lifecycle docs already accepted with minor closeout).
2. Owner may run network-refused 20d3 trial only.
3. Production-connected smoke, real AppData upgrade, public release, Startup, ScreenGuard lock, Cloud Sync activation changes — **Owner-gated**.
4. Do not install Taste Skill or AI Memory into the product.

## 4. STOP

- No secrets, tokens, or learner records in chat.
- Do not resume 18B.9 or implement 18B.10B–E.
- Disposable artifacts → `.local\` only.
- Do not describe network-refused trial as successful live production-connected smoke.
- Do not mark 20.3A as Architect-accepted, production-tested, or released.
- Do not rewrite the recorded AuthorityTier MCP failure or modify the Brain engine.
