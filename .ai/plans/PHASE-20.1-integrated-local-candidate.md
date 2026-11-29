# Phase 20.1 — Integrated Local Product Candidate (v1.6.0 proposed)

**Tag:** `APP_20D1_INTEGRATED_LOCAL_CANDIDATE_READY_FOR_OWNER_REVIEW`  
**Branch:** `phase20.1/integrated-local-candidate`  
**Baseline main:** `df846c6d0622e5a758660503ba0136e018f19b56`  
**Architect prior:** `APP_19D6_ARCHITECT_ACCEPTED_CLOSED`  
**Status:** Ready for Product Owner review. **Not** authorized for public release. **Do not merge** before Architect review.

## Objective

Stop expanding the Phase 19 feature set. Deliver one identifiable Windows local-candidate executable that integrates the accepted Phase 19 learning experience so the Owner can explore it without demo scripts and without replacing installed v1.5.0.

## Activation (fail-closed)

| Marker | Meaning |
|--------|---------|
| EXE basename `langstudyguard-local-candidate*` | Frozen candidate identity |
| `LG_LOCAL_CANDIDATE=1` | Explicit env marker |
| `--local-candidate` | CLI marker |
| `LG_ADAPTIVE_STUDY=1` | Adaptive / practice / sentence opt-in (unchanged) |
| `LG_DATA_DIR` under `…\20d1-candidate\…` | Authorized isolated synthetic root |

Ordinary `langstudyguard.exe` without these markers keeps the frozen Adaptive hard-block. Missing or invalid isolation refuses start / refuses Adaptive. Module: `app/local_candidate.py`.

**Frozen-runtime restrictions preserved:** production AppData, install dir, RC AppData, recovery dirs, production auto-updater, Startup registration, ScreenGuard lock activation, and production backend credentials are not opened by this candidate.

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
- Built from commit: `2e5593de131900aa970fc28df3857f1aeed0a3fe`
- Output root: `D:\EnglishApp\.local\20d1-candidate\`
- EXE: `D:\EnglishApp\.local\20d1-candidate\dist\langstudyguard-local-candidate.exe`
- Launcher: `D:\EnglishApp\.local\20d1-candidate\Launch-Local-Candidate.bat`
- Synthetic data: `D:\EnglishApp\.local\20d1-candidate\data\`
- Evidence: `D:\EnglishApp\.local\20d1-candidate\product-smoke-evidence.json`

Build: `build_local_candidate_exe.bat` + `LangStudyGuardLocalCandidate.spec`.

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
