# Active handoff

Rolling coordination checkpoint. Product position is [current_state.md](../current_state.md). This file is coordination, not a second source of truth.

## 1. Checkpoint metadata

- Written: 2026-11-29.
- Tag: `APP_20D1_INTEGRATED_LOCAL_CANDIDATE_READY_FOR_OWNER_REVIEW`.
- Branch: `phase20.1/integrated-local-candidate` (review only — **do not merge** before Architect review).
- Baseline main: `df846c6d0622e5a758660503ba0136e018f19b56`.
- Prior closed: `APP_19D6_CLOSED_LIBRARY_PROGRESS_SETTINGS` / Phase 19.6 merge PR [#42](https://github.com/nguyenthaibinh19/EnglishApp/pull/42).
- Proposed candidate version: **v1.6.0** (not authorized for public release). Installed download remains **v1.5.0**.
- 18C.1–18C.3B remain CLOSED. 18B.10A **AUDIT ACCEPTED, IMPLEMENTATION DEFERRED.** 18B.9 **PAUSED.** Staging **NOT STARTED.**
- Taste Skill and AI Memory remain **PROPOSED — NOT AUTHORIZED FOR INSTALLATION.**
- Ecosystem: `C-APP-AI-001` v0.2.0 unchanged. Deployed `/api/grade` unchanged. No private AI repo changes. `LocalAIProvider` still **NOT AUTHORIZED**. No live AI in Phase 20.1.

## 2. Evidence

- Plan: [PHASE-20.1-integrated-local-candidate.md](../plans/PHASE-20.1-integrated-local-candidate.md).
- Candidate root: `D:\EnglishApp\.local\20d1-candidate\`.
- EXE: `D:\EnglishApp\.local\20d1-candidate\dist\langstudyguard-local-candidate.exe`.
- Launcher: `D:\EnglishApp\.local\20d1-candidate\Launch-Local-Candidate.bat`.
- Synthetic data: `D:\EnglishApp\.local\20d1-candidate\data\`.
- Smoke evidence: `product-smoke-evidence.json` + `screenshots\` under the candidate root.
- Activation: EXE basename / `LG_LOCAL_CANDIDATE=1` / `--local-candidate` + `LG_ADAPTIVE_STUDY=1` + `LG_DATA_DIR` under `20d1-candidate` + `LOCK_SCREEN=0`.

## 3. Next authorized action

1. Product Owner launches the local candidate via the bat launcher and explores the integrated learning flow.
2. Architect reviews the branch; merge only after Architect approval.
3. Do not implement Phase 20.2 production changes without the next Architect brief.
4. Do not publish GitHub Releases, replace installed v1.5.0, write production AppData, enable Startup, or call live AI from this candidate.
5. Do not install Taste Skill or AI Memory. Leave Phase 18 safety decisions closed.

## 4. STOP

- Do not paste secrets, session tokens, or learner records into chat.
- Do not resume 18B.9 or implement 18B.10B–E.
- Put disposable artifacts in `D:\EnglishApp\.local`. See [LOCAL_WORKSPACE_POLICY.md](../procedures/LOCAL_WORKSPACE_POLICY.md).
