# Current state

> HOT rolling snapshot. Soft budget ~8–12 KB UTF-8. Historical narrative: Git `3c116b2497ccb7f61d31dc05852dd12250bfebbf:.ai/current_state.md` and [archive/INDEX.md](archive/INDEX.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](agent_playbook/KNOWLEDGE_LIFECYCLE.md). Architect: `APP_KNOWLEDGE_LIFECYCLE_V1_ACCEPTED_WITH_MINOR_CORRECTIONS` (reviewed docs `6419c89acc2e402da042655d90c64e4c0d32aa58`).

## Product position (released vs merged vs pending)

| Layer | State |
|-------|--------|
| **Public release** | **v1.5.0** installed download (`154bf03c6856667cf1322cfe4e6f31996e05e09f`). Release tests: 978 passed, 24 skipped, 0 failed. |
| **Merged on main, unreleased** | Phases **19.2B–19.6** learning/UI (Adaptive, practice records, sentence skill, Library/Progress/Settings, local WinRT listening path in source). Not in the v1.5.0 download. |
| **Phase 20.1 / 20.2** | **CLOSED** on main. 20.1 PR [#43](https://github.com/nguyenthaibinh19/EnglishApp/pull/43) `d8b4df3…`. 20.2 tag `APP_20D2_CLOSED_INTEGRATED_RC` / Architect `APP_20D2_ARCHITECT_ACCEPTED_CLOSED` @ `f971e9c…`. Artifacts under `.local\20d1-candidate\` and `.local\20d2-readiness\` (preserved). |
| **Phase 20.3A** | **Pending Architect review** — tag target `APP_20D3A_PRODUCTION_RC_READY_FOR_REVIEW`. Branch `phase20.3/production-activation`; RC binary identity `3c116b2497ccb7f61d31dc05852dd12250bfebbf`. Proposed **v1.6.0** — **not** Architect-accepted as a product release, **not** production-tested as a release, **not** publicly released. |
| **Knowledge lifecycle V1** | **Architect-accepted** with minor corrections (`APP_KNOWLEDGE_LIFECYCLE_V1_ACCEPTED_WITH_MINOR_CORRECTIONS`). Docs closeout on this branch; does not change RC binary. |

## Architecture & operations (short)

- Desktop is local-first. Production AI credentials stay **server-side**. `LocalAIProvider` **NOT AUTHORIZED**.
- **Production Cloud Sync (three facts, do not collapse):**
  1. **Historical operational observation (2026-11-24):** controlled pilot was reported **ON**.
  2. **Verification:** that ON state was **not rechecked** at the 2026-11-27 checkpoint; later HOT docs must not invent a fresh verified OFF/ON reading.
  3. **Authorization:** further enablement, timer changes, or treating Sync as accepted production default still require **explicit Owner authorization**. `SKIPPED` sync-verify ≠ successful restore. Same-VPS sync backups ≠ off-box recovery (18B.9).
- Practice / sentence skill records are **device-local** (no new sync payloads in 20.3A).
- Identity isolation: [ADR-025](decisions/ADR-025-environment-identity-and-isolation.md). Installed production AppData/Startup must not be mutated by RC/candidate trials.
- Locked ScreenGuard study remains **legacy VocabQuizApp** until a separate locked-Adaptive acceptance. Unlocked Adaptive is part of the proposed v1.6.0 RC scope under review.

### Operational recovery boundaries (concise)

- **Retired / non-production trial data:** do not reuse or promote `.local\20d1-candidate\`, `.local\20d2-readiness\`, or prior RC AppData/recovery roots as production; 20.3 uses `.local\20d3-release\` only for this RC.
- **Backup limitations:** accounts backup and sync-backup timers are separately gated; disabled/inactive timers and `SKIPPED` verifier results are not restore success.
- **Unresolved incidents (pointers only):** pre-fix executable-path audit remains ACCEPTED **UNSAFE** (Issue #8); Startup `--lock` hotfix **DEFERRED** / undiagnosed; D5A2D2/D5A2D3 **FAIL** preserved — [NEGATIVE_KNOWLEDGE.md](agent_playbook/NEGATIVE_KNOWLEDGE.md).

## Current task / review checkpoint

- **Checkpoint:** Phase 20.3A production-capable RC **ready for review** (not accepted).
- **Verified main baseline:** `f971e9c4d0b22a763875d539eacec9db855ae17e`.
- **RC:** `.local\20d3-release\` — `langstudyguard-rc.exe` (channel=production, version=1.6.0). Network-refused launcher: `tools/launch_20d3_network_refused_rc.bat` (**not** a live production-connected smoke).
- **Checklist:** [PHASE-20.3-production-activation-checklist.md](plans/PHASE-20.3-production-activation-checklist.md).
- **Coordination:** [ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md).

## Applicable restrictions (must not forget)

- No public release / installed EXE replacement / Startup change / real ScreenGuard lock activation without explicit Owner authorization.
- No production VPS / live backend / live AI / real learner AppData activation from RC trials.
- **18B.9 PAUSED, NOT CLOSED.** Google Drive production **NOT CONFIGURED**. Do not resume 18B.9 without a new brief.
- **18B.10A** audit accepted; **18B.10B–E NOT AUTHORIZED**.
- Taste Skill / installing AI Memory **inside** LangStudyGuard: **not authorized**. The **external** EnglishApp read-only Personal AI Brain MCP pilot **is** approved for briefing/retrieval. See [AI_MEMORY_EVALUATION.md](agent_playbook/AI_MEMORY_EVALUATION.md).
- Historical **FAIL/UNSAFE** evidence preserved — [NEGATIVE_KNOWLEDGE.md](agent_playbook/NEGATIVE_KNOWLEDGE.md).

## Unresolved blockers / deferred

- Owner-authorized **production-connected** RC smoke; real-data upgrade/rollback; public v1.6.0 release brief.
- Locked Adaptive replacement; full C-APP-AI-001 structured sentence wire extension — deferred for initial v1.6.0 unless separately accepted.
- Off-box remote backup activation; **authorized** Cloud Sync changes after the unrechecked 2026-11-24 pilot observation; Website deploy — not this checkpoint.

## Next authorized action

1. Architect reviews Phase **20.3A RC** on `phase20.3/production-activation` — **do not merge** without acceptance.
2. Owner may run the **network-refused** 20d3 trial only.
3. Knowledge lifecycle V1 closeout docs only — **do not** rebuild the RC (`3c116b2497ccb7f61d31dc05852dd12250bfebbf`).

## Pointers (WARM)

- Invariants: [invariants.md](invariants.md) · Architecture: [architecture.md](architecture.md) · Roadmap: [roadmap.md](roadmap.md)
- Plans 20.x / 19.x summaries: [plans/](plans/) · Archive (COLD): [archive/INDEX.md](archive/INDEX.md)
- Workflow: [AI_AGENT_WORKFLOW.md](agent_playbook/AI_AGENT_WORKFLOW.md)
