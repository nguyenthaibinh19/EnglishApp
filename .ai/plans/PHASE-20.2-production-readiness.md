# Phase 20.2 — Production Readiness / Integrated RC (v1.6.0 prep)

**Tag:** `APP_20D2_INTEGRATED_RC_READY_FOR_REVIEW`  
**Prior scaffolding tag:** `APP_20D2_PRODUCTION_READINESS_READY_FOR_REVIEW`  
**Architect decisions:** `APP_20D1_ARCHITECT_ACCEPTED_CLOSED`, `APP_20D2_FOUNDATION_ACCEPTED_INTEGRATION_REQUIRED`  
**Branch:** `phase20.2/production-readiness`  
**Verified main base:** `d8b4df32f44c9656555cd7a104cf1118ceff5f9d`  
**Status:** Integrated RC ready for Architect review. **Do not merge** without Architect acceptance. **Not** a public release. **Not** live production AppData activation.

## What was implemented (actual)

| Area | Implementation | Verification |
|------|----------------|--------------|
| Runtime authorization | `learning_runtime.py` — mutually exclusive modes; conflicting markers → `UNSUPPORTED` with no fallback | Focused pytest |
| Persistence wiring | `learning_persistence_policy.assert_learning_persistence_allowed` in `adaptive_study.open_practice_store` / `open_sentence_skill_store` | Store open + append under `20d2-readiness` |
| Realistic upgrade | `upgrade_v150_v160.py` uses Progress / AttemptHistory / AccountLocalStore / PracticeStore / SentenceSkillStore | Nonempty progress/attempts; real `account_study.db` outbox |
| Rollback | Isolated subprocess with tagged `v1.5.0` (`154bf03…`) readers | Readers open upgraded tree; ignore new DBs |
| AI boundary | `sentence_ai_route.py` injected provider/transport; production path never Fake | Mapping tests; unavailable vs simulated differentiated |
| Isolated RC EXE | `build_20d2_readiness_rc.bat` → `langstudyguard-20d2-rc.exe` (development channel, network refused) | EXE `--check` + integrated smoke |
| Study lock scope | Legacy locked `VocabQuizApp` remains production default; Adaptive unlocked-only for RC | `legacy_locked_route_still_default_for_production()` |

## Isolated RC vs production-connected RC

| Kind | Identity | Network | Data |
|------|----------|---------|------|
| **Isolated 20d2 RC** (this phase) | `langstudyguard-20d2-rc` + `LG_20D2_ISOLATED_RC` + `20d2-readiness` | Refused (no production credentials) | `D:\EnglishApp\.local\20d2-readiness\rc\data` |
| Production-connected RC smoke (ADR-025) | `langstudyguard-rc` / `LG_RC_SMOKE` | Production HTTPS backend | `%APPDATA%\langstudyguard-rc` — **not used here**; practice stores refuse that root |

## Evidence

- Root: `D:\EnglishApp\.local\20d2-readiness\`
- RC: `D:\EnglishApp\.local\20d2-readiness\rc\dist\langstudyguard-20d2-rc.exe`
- Launcher: `tools/launch_20d2_readiness_rc.bat`
- Smoke: `tools/smoke_20d2_readiness_rc.py` → `integrated-smoke-evidence.json`
- Upgrade/rollback: `upgrade-evidence.json`
- Focused tests: `tests/test_phase20_2_production_readiness.py` (+ local candidate + adaptive integration)

## Simulated vs implemented

- **Implemented:** runtime gates, persistence policy on real open paths, real store writes, injected AI mapping, isolated RC packaging, v1.5.0 reader rollback process.
- **Simulated only:** live `/api/grade` host; production AppData adaptive; adaptive locked Study replacement; public release / Startup / installed EXE.

## AI contract gap (unchanged wire)

Required extensions before full structured sentence feedback (do **not** deploy without approval):

- `grammar_skill_refs[]`, wire `error_classification`, `evidence_status` (reviewed vs provisional_ai)
- `exercise_id` / `family_id` binding on `/api/grade` responses
- See `REQUIRED_CONTRACT_EXTENSIONS` in `sentence_ai_route.py`

Legacy target-word `GradeResult` is **not** authoritative exercise-specific grammar grading.

## Remaining production activation requirements

1. Architect + Owner acceptance to replace legacy locked VocabQuizApp on production Study (not in this RC).
2. Authorized production AppData write policy for PracticeRecord / SentenceSkillRecord.
3. Live C-APP-AI-001 activation + contract extension decision.
4. Production-connected RC smoke with Owner-controlled credentials (distinct from this isolated RC).
5. Explicit public-release brief before Startup / installed EXE replacement.

## Owner instructions (isolated RC trial)

1. Do **not** replace the installed v1.5.0.
2. Run `tools\launch_20d2_readiness_rc.bat` (sets isolated data under `.local\20d2-readiness\rc\data`).
3. Expect unlocked Adaptive Study when eligible; Vocabulary remains the locked legacy path.
4. AI stays honestly unavailable unless an explicit synthetic test flag is set; no production credentials.
5. Report issues; do not enable Startup locking from this trial.
