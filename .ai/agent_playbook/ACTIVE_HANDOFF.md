# Active handoff

Rolling coordination checkpoint. Product position is [current_state.md](../current_state.md). This file is coordination, not a second source of truth.

## 1. Checkpoint metadata

- Written: 2026-11-29.
- Phase 20.1 closed + Architect-accepted: `APP_20D1_CLOSED_INTEGRATED_LOCAL_CANDIDATE` / `APP_20D1_ARCHITECT_ACCEPTED_CLOSED`. PR [#43](https://github.com/nguyenthaibinh19/EnglishApp/pull/43) merge `d8b4df32f44c9656555cd7a104cf1118ceff5f9d`.
- Owner-reviewed EXE: `2e5593de131900aa970fc28df3857f1aeed0a3fe`. Closeout safety EXE: `f7f397a6ec8b58fd489b2bfbb87e00f29970ae5f`.
- Phase 20.2 review branch: `phase20.2/production-readiness`. Tag `APP_20D2_INTEGRATED_RC_READY_FOR_REVIEW`. Foundation accepted (`APP_20D2_FOUNDATION_ACCEPTED_INTEGRATION_REQUIRED`); integration delivered on this branch. **Do not merge** before Architect review.
- Isolated RC artifacts: `D:\EnglishApp\.local\20d2-readiness\rc\` (EXE + upgraded synthetic data). Network-disabled; not production-connected RC smoke.
- Public release remains v1.5.0 (`154bf03…`). Proposed v1.6.0 is not publicly released.
- AI Memory MCP read-only pilot: `APP_AI_MEMORY_CURSOR_CONNECTION_VERIFIED` (reference only; verify live Git; do not install inside LangStudyGuard; no capture hooks; no permission changes).
- 18B.9 **PAUSED.** 18B.10A deferred. `LocalAIProvider` **NOT AUTHORIZED**. No live AI in 20.2.

## 2. Evidence

- 20.1 plan: [PHASE-20.1-integrated-local-candidate.md](../plans/PHASE-20.1-integrated-local-candidate.md). Candidate artifacts: `D:\EnglishApp\.local\20d1-candidate\`.
- 20.2 plan: [PHASE-20.2-production-readiness.md](../plans/PHASE-20.2-production-readiness.md). Fixtures/RC: `D:\EnglishApp\.local\20d2-readiness\`.
- Smoke: `tools/smoke_20d2_readiness_rc.py` → `integrated-smoke-evidence.json`.
- Launcher: `tools/launch_20d2_readiness_rc.bat`.

## 3. Next authorized action

1. Architect reviews Phase 20.2 integrated RC branch and isolated EXE evidence.
2. Do not activate production AppData adaptive, live AI, Startup lock replacement, or public release without a new brief.
3. Do not install Taste Skill or AI Memory.

## 4. STOP

- Do not paste secrets, session tokens, or learner records into chat.
- Do not resume 18B.9 or implement 18B.10B–E.
- Put disposable artifacts in `D:\EnglishApp\.local`.
