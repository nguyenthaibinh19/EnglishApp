# Phase 20.2 — Production Readiness / Integrated RC (CLOSED)

**Tag:** `APP_20D2_CLOSED_INTEGRATED_RC`  
**Architect decisions:** `APP_20D1_ARCHITECT_ACCEPTED_CLOSED`, `APP_20D2_FOUNDATION_ACCEPTED_INTEGRATION_REQUIRED`, `APP_20D2_RC_FOUNDATION_ACCEPTED_FINAL_CORRECTIONS_REQUIRED`  
**Branch:** `phase20.2/production-readiness`  
**Verified main base:** `d8b4df32f44c9656555cd7a104cf1118ceff5f9d`  
**Closeout head:** see merge PR / remote main after merge.

## Proposed v1.6.0 release scope (this closeout)

Included:

- Phase 19 UI, library, progress, settings, multilingual local audio
- Adaptive Vocabulary on the unlocked study route
- Optional Dutch A1 Sentence Practice + Grammar Companion
- Device-local PracticeRecord / SentenceSkillRecord history
- Existing account + vocabulary Cloud Sync compatibility
- Existing legacy locked Study route (default under ScreenGuard)

Deferred (not mandatory blockers for initial v1.6.0):

- Adaptive locked-study replacement
- Full exercise-specific AI contract expansion / live C-APP-AI-001 activation

## Final corrections delivered

| Area | Result |
|------|--------|
| Isolated RC safety | Verified development channel + `20d2-readiness` root before settings; unified guest boundary with local candidate; no network/sync/live AI/install/updater/emergency/Startup/lock |
| Persistence | Policy validates root/language/account binding; refusals surface as store-unavailable errors |
| AI mapping | Strict GradeResult transport validation; fake/transport remains test-only; legacy target-word not exercise authority |
| Upgrade/rollback | Real stores + v1.5.0 reader subprocess for guest and separate account fixture |
| Frozen smoke | EXE normal GUI launch/close/relaunch + protected-path before/after; interactive Adaptive/Sentence clicks **unverified** (window not on primary automation monitor) |

## Evidence

- `D:\EnglishApp\.local\20d2-readiness\rc\`
- EXE: `dist\langstudyguard-20d2-rc.exe`
- Launcher: `tools\launch_20d2_readiness_rc.bat`
- `frozen-gui-smoke-evidence.json`, `upgrade-evidence.json`, account fixture under `account-compat\`
- Do **not** overwrite Owner 20.1 candidate data under `20d1-candidate\`

## Next

Phase 20.3 activation checklist: [PHASE-20.3-production-activation-checklist.md](PHASE-20.3-production-activation-checklist.md). Do not execute live production activation from Phase 20.2.
