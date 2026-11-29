# Active handoff

Rolling coordination checkpoint. Product position is [current_state.md](../current_state.md). This file is coordination, not a second source of truth.

## 1. Checkpoint metadata

- Written: 2026-11-29.
- Tag: `APP_19D6_CLOSED_LIBRARY_PROGRESS_SETTINGS`. Phase 19.6 Library, Progress and Settings is closed. Merge PR [#42](https://github.com/nguyenthaibinh19/EnglishApp/pull/42) at `e3a63867b6e13069aad85c9b4abee2d1a723c4c0`. Merged, unreleased development functionality.
- Prior closed: `APP_19D5B_CLOSED_STRUCTURED_FEEDBACK_SENTENCE_SKILL` / Phase 19.5B merge PR [#41](https://github.com/nguyenthaibinh19/EnglishApp/pull/41) at `98cf2191a9ebbb0d6f513c14cbaedf898fefdd48`.
- Public release remains v1.5.0. Phase 19 UI/audio/adaptive/practice/19.5/19.6 are not in that download.
- 18C.1–18C.3B remain CLOSED. 18B.10A **AUDIT ACCEPTED, IMPLEMENTATION DEFERRED.** 18B.9 **PAUSED.** Staging **NOT STARTED.**
- Taste Skill and AI Memory remain **PROPOSED — NOT AUTHORIZED FOR INSTALLATION.**
- Ecosystem: `C-APP-AI-001` v0.2.0 unchanged. Deployed `/api/grade` unchanged. No private AI repo changes. `LocalAIProvider` still **NOT AUTHORIZED**.

## 2. Evidence

- Phase 19.6: [PHASE-19.6-library-progress-settings.md](../plans/PHASE-19.6-library-progress-settings.md).
- Demo root `D:\EnglishApp\.local\19d6-preview`. Screenshots under `screenshots/`. Evidence JSON `library-progress-settings-evidence.json`.
- Activation for sentence summary / adaptive paths: `LG_ADAPTIVE_STUDY=1` + isolated `LG_DATA_DIR` + `LOCK_SCREEN=0`.
- Closeout verification **125 passed, 1 skipped, 0 failed** (per-file). Focused 19.6 file: **12 passed**.

## 3. Next authorized action

1. Wait for the Production Integration and Release Candidate Architect brief. Do not start RC work from this checkpoint alone.
2. Do not expose sentence practice or Adaptive Study on the installed Study button. Do not rebuild or publish an executable without a release brief.
3. Do not sync PracticeRecord or SentenceSkillRecord, migrate `account_study.db`, change deployed `/api/grade`, or open a Grammar Library browser without a new brief.
4. Do not install Taste Skill or AI Memory. Leave Phase 18 safety decisions closed.

## 4. STOP

- Do not paste secrets, session tokens, or learner records into chat.
- Do not resume 18B.9 or implement 18B.10B–E.
- Put disposable artifacts in `D:\EnglishApp\.local`. See [LOCAL_WORKSPACE_POLICY.md](../procedures/LOCAL_WORKSPACE_POLICY.md).
