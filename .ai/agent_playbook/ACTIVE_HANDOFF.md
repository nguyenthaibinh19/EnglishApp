# Active handoff

Rolling coordination checkpoint. Product position is [current_state.md](../current_state.md). This file is coordination, not a second source of truth.

## 1. Checkpoint metadata

- Written: 2026-11-29.
- Tag target: `APP_20D3A_PRODUCTION_RC_READY_FOR_REVIEW` (review branch; **do not merge** from this task).
- Prior Architect acceptance: `APP_20D2_ARCHITECT_ACCEPTED_CLOSED`.
- Verified main baseline: `f971e9c4d0b22a763875d539eacec9db855ae17e`.
- Branch: `phase20.3/production-activation`.
- Proposed version: v1.6.0 (not public release). Public release remains v1.5.0.
- RC root: `D:\EnglishApp\.local\20d3-release\` — production-channel `langstudyguard-rc.exe`.
- Network-refused launcher: `tools/launch_20d3_network_refused_rc.bat` (**not** a live production-connected smoke).
- Production-connected procedure (later Owner auth): `tools/launch_20d3_production_connected_rc.bat.example`.
- AI Memory MCP read-only pilot: preferred briefing onboarding; verify live Git; do not install inside LangStudyGuard. See [AI_MEMORY_EVALUATION.md](AI_MEMORY_EVALUATION.md).

## 2. Evidence

- Checklist: [PHASE-20.3-production-activation-checklist.md](../plans/PHASE-20.3-production-activation-checklist.md)
- Carry-forward upgrade/rollback: Phase 20.2 evidence under `.local\20d2-readiness\`
- 20d3 network-refused smoke evidence: `.local\20d3-release\network-refused-smoke-evidence.json`
- Interactive Adaptive/Sentence frozen GUI clicks: **manual Owner** (automation not treated as completion)

## 3. Next authorized action

1. Architect reviews the 20.3A branch / RC package; **do not merge** until acceptance.
2. Owner may run the network-refused trial via `tools\launch_20d3_network_refused_rc.bat`.
3. Production-connected smoke, real AppData upgrade, public release, Startup, and actual ScreenGuard lock activation remain **Owner-gated**.
4. Do not install Taste Skill or AI Memory into LangStudyGuard.

## 4. STOP

- Do not paste secrets, session tokens, or learner records into chat.
- Do not resume 18B.9 or implement 18B.10B–E.
- Put disposable artifacts in `D:\EnglishApp\.local`.
- Do not describe the network-refused trial as a successful live production-connected smoke.
