# Phase 20.2 — Production Readiness (v1.6.0 prep)

**Tag:** `APP_20D2_PRODUCTION_READINESS_READY_FOR_REVIEW`  
**Branch:** `phase20.2/production-readiness`  
**Base main:** Phase 20.1 merge (see closeout PR)  
**Status:** Ready for Architect review. **Do not merge** without Architect acceptance. **Not** a public release. **Not** live production AppData activation.

## Prior closeout

- Phase 20.1 closed: `APP_20D1_CLOSED_INTEGRATED_LOCAL_CANDIDATE`
- Owner-reviewed EXE: `2e5593de131900aa970fc28df3857f1aeed0a3fe`
- Closeout safety EXE: `f7f397a6ec8b58fd489b2bfbb87e00f29970ae5f`

## What this phase prepares

| Area | Delivered | Not yet activated |
|------|-----------|-------------------|
| Runtime modes | `learning_runtime.py` separates development preview, local candidate, production RC, production-ready fixtures | Live production AppData adaptive |
| Genuine AI route | `sentence_ai_route.py` injected contract-compatible provider path | Live `/api/grade` calls; wire-contract revision |
| Persistence policy | `learning_persistence_policy.py` explicit gates | Writing practice/sentence DBs under real production AppData |
| Locked adaptive | `locked_adaptive_readiness.py` synthetic-guard probes | Owner-machine lock / Startup replacement |
| Upgrade/rollback | `upgrade_v150_v160.py` synthetic v1.5.0 fixtures | Real learner DB migration |

## Runtime activation (fail-closed)

- Local-candidate markers **never** authorize production AppData.
- Production-capable adaptive requires `LG_PRODUCTION_ADAPTIVE_READY=1` and `LG_DATA_DIR` under `20d2-readiness`.
- Locked adaptive readiness additionally requires `LG_LOCKED_ADAPTIVE_READY=1`.
- Legacy locked `VocabQuizApp` remains the default production fallback.

## AI contract note

Legacy target-word `GradeResult` is **not** authoritative exercise-specific sentence/grammar grading. Structured ADR-027 validation remains required. Deployed C-APP-AI-001 is unchanged; extensions need Architect approval. See `REQUIRED_CONTRACT_EXTENSIONS` in `sentence_ai_route.py`.

## Evidence

- Fixture root: `D:\EnglishApp\.local\20d2-readiness\`
- Focused tests: `tests/test_phase20_2_production_readiness.py` (+ candidate/adaptive regressions)

## Remaining production activation requirements

See `learning_runtime.remaining_production_activation_requirements()`.
