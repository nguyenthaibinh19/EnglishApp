# Active handoff

Rolling coordination checkpoint. Product position is [current_state.md](../current_state.md). This file is coordination, not a second source of truth.

## 1. Checkpoint metadata

- Written: 2026-11-29.
- Tag: `APP_20D1_CLOSED_INTEGRATED_LOCAL_CANDIDATE` (closeout in progress / merge).
- Prior Owner trial: `APP_20D1_OWNER_TRIAL_ACCEPTED_CLOSEOUT_REQUIRED`.
- Branch: `phase20.1/integrated-local-candidate` closeout head `f7f397a6ec8b58fd489b2bfbb87e00f29970ae5f`.
- Owner-reviewed EXE embedded commit: `2e5593de131900aa970fc28df3857f1aeed0a3fe`.
- Closeout safety EXE embedded commit: `f7f397a6ec8b58fd489b2bfbb87e00f29970ae5f`.
- Baseline main before merge: `df846c6d0622e5a758660503ba0136e018f19b56`.
- Public release remains v1.5.0. Proposed candidate version v1.6.0 is not a public release.
- AI Memory MCP read-only pilot: `APP_AI_MEMORY_CURSOR_CONNECTION_VERIFIED` (reference only; do not install AI Memory inside LangStudyGuard).
- 18C.1–18C.3B remain CLOSED. 18B.10A **AUDIT ACCEPTED, IMPLEMENTATION DEFERRED.** 18B.9 **PAUSED.**
- `C-APP-AI-001` v0.2.0 unchanged. No live AI. `LocalAIProvider` still **NOT AUTHORIZED**.

## 2. Evidence

- Plan: [PHASE-20.1-integrated-local-candidate.md](../plans/PHASE-20.1-integrated-local-candidate.md).
- Candidate root: `D:\EnglishApp\.local\20d1-candidate\` (Owner trial data preserved).
- Closeout evidence: `closeout-evidence.json` under the candidate root.
- Focused closeout tests: **38 passed**.

## 3. Next authorized action

1. Complete Phase 20.1 PR merge closeout, then start Phase 20.2 production readiness on `phase20.2/production-readiness`.
2. Do not publish a public release or replace installed v1.5.0 from this candidate.
3. Do not install Taste Skill or AI Memory. Do not modify Memory credentials/engine/index.

## 4. STOP

- Do not paste secrets, session tokens, or learner records into chat.
- Do not resume 18B.9 or implement 18B.10B–E.
- Put disposable artifacts in `D:\EnglishApp\.local`. See [LOCAL_WORKSPACE_POLICY.md](../procedures/LOCAL_WORKSPACE_POLICY.md).
