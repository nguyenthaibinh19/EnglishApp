# Phase 20.1 — Integrated Local Product Candidate (v1.6.0 proposed)

**Tag:** `APP_20D1_CLOSED_INTEGRATED_LOCAL_CANDIDATE`  
**Prior review tag:** `APP_20D1_INTEGRATED_LOCAL_CANDIDATE_READY_FOR_OWNER_REVIEW`  
**Owner trial:** `APP_20D1_OWNER_TRIAL_ACCEPTED_CLOSEOUT_REQUIRED`  
**Branch:** `phase20.1/integrated-local-candidate`  
**Baseline main:** `df846c6d0622e5a758660503ba0136e018f19b56`  
**Merge:** PR [#43](https://github.com/nguyenthaibinh19/EnglishApp/pull/43) @ `d8b4df32f44c9656555cd7a104cf1118ceff5f9d`  
**Architect prior:** `APP_19D6_ARCHITECT_ACCEPTED_CLOSED`  
**Status:** Closed and merged. **Not** a public release.

## Objective

Stop expanding the Phase 19 feature set. Deliver one identifiable Windows local-candidate executable that integrates the accepted Phase 19 learning experience so the Owner can explore it without demo scripts and without replacing installed v1.5.0.

## Activation (fail-closed)

Markers are **claims only**. Privileges require all of: claim + verified `development` build manifest (frozen) + valid `20d1-candidate` data root.

| Gate | Meaning |
|------|---------|
| EXE basename / `LG_LOCAL_CANDIDATE=1` / `--local-candidate` | Explicit candidate claim |
| Embedded `build_manifest.json` `channel=development` | Independently verified frozen identity |
| `LG_DATA_DIR` under `…\20d1-candidate\…` | Authorized isolated synthetic root |
| `LG_ADAPTIVE_STUDY=1` | Adaptive / practice / sentence opt-in |

A production or mismatched frozen build cannot gain candidate privileges through filename, CLI, or environment markers. Isolation is validated before settings/credentials/learning stores open. Account auth, Cloud Sync, and live AI are refused at the runtime/service boundary. Simulated sentence grading requires an authorized synthetic context and never runs on a production learner path.

**Frozen-runtime restrictions preserved:** production AppData, install dir, RC AppData, recovery dirs, production auto-updater, Startup registration, ScreenGuard lock activation, and production backend credentials are not opened by this candidate. Installed-app emergency/Startup/updater behavior is unchanged.

## Integrated behaviour

- FreeHome **Start learning** opens Adaptive Vocabulary when eligible (one primary study action).
- **Legacy Quiz** remains a Home fallback and StudyMaster Vocabulary route.
- DailyStudyPlan target reconciliation unchanged — Adaptive refuses rather than silently reducing N.
- PracticeRecord + SentenceSkillRecord persist only under the authorized candidate root.
- Sentence Practice: reviewed local answers grade locally; unlisted open writing gets honest ungraded feedback. `FakeSentenceGradeProvider` only when `LG_SENTENCE_SIMULATED_AI=1`.
- No live AI calls. No Cloud Sync for new record types. No real learner-data import.

## Build identity

- Channel: `development` (staging packaging mechanics reused; local-only output).
- Proposed version: `1.6.0` (manifest). Public release remains v1.5.0.
- **Owner-reviewed EXE revision (pre-closeout):** embedded commit `2e5593de131900aa970fc28df3857f1aeed0a3fe`
- **Closeout safety EXE revision:** rebuilt from the closeout commit (see evidence / build_manifest after rebuild)
- Output root: `D:\EnglishApp\.local\20d1-candidate\` (Owner trial data preserved)
- EXE: `D:\EnglishApp\.local\20d1-candidate\dist\langstudyguard-local-candidate.exe`
- Launcher: `D:\EnglishApp\.local\20d1-candidate\Launch-Local-Candidate.bat`
- Synthetic data: `D:\EnglishApp\.local\20d1-candidate\data\`
- Evidence: `D:\EnglishApp\.local\20d1-candidate\product-smoke-evidence.json`

Build: `build_local_candidate_exe.bat` + `LangStudyGuardLocalCandidate.spec`.

## Closeout tests

Focused activation / isolation / guest-boundary suite: **38 passed** (`test_local_candidate` + adaptive integration + RC smoke isolation).

## Owner launch (one click)

1. Double-click `D:\EnglishApp\.local\20d1-candidate\Launch-Local-Candidate.bat`
2. Title bar shows **LOCAL CANDIDATE**
3. Explore Home → Start learning (Adaptive), Words, You/Progress, Settings, Legacy Quiz fallback

## Production AI still requires (not in 20.1)

See `local_candidate.production_ai_integration_requirements()` and Phase 20.2 checklist below.

## Phase 20.2 remaining readiness (checklist only)

- [ ] Genuine AI provider integration (C-APP-AI-001); remove any synthetic default
- [ ] Safe production-data activation decision for PracticeRecord / SentenceSkillRecord
- [ ] Compatibility with existing v1.5.0 account and guest data
- [ ] Locked-study Adaptive integration **or** explicit retained legacy locked route
- [ ] Upgrade and rollback plan for v1.6.0
- [ ] Existing Cloud Sync compatibility (no silent schema break)
- [ ] Final release validation / Architect authorization for public EXE

## Restrictions observed

No production VPS access, no live AI, no real account login, no real learner-data migration, no production AppData writes, no GitHub Release publish, no production EXE replacement, no Startup/updater changes, no adaptive locked-session activation, no new mastery formula, no server schema/sync protocol changes, no Grammar Library expansion, no force-push.

## Evidence

- Product smoke: `D:\EnglishApp\.local\20d1-candidate\product-smoke-evidence.json`
- Screenshots: `D:\EnglishApp\.local\20d1-candidate\screenshots\`
- Focused tests: `tests/test_local_candidate.py` + adaptive integration suite
