# Phase 20.3 — Production activation checklist

Status: **20.3A production-capable RC implemented for review** (`APP_20D3A_PRODUCTION_RC_READY_FOR_REVIEW`). Live production AppData activation, production-connected smoke with real credentials, and public release remain **Owner-gated**.

Verified main baseline: `f971e9c4d0b22a763875d539eacec9db855ae17e`. Branch: `phase20.3/production-activation`.

## 1. Genuine production runtime and persistence

- [x] Explicit production Adaptive authorization distinct from local-candidate and isolated-20d2 markers (`LearningRuntimeMode.PRODUCTION` / `PRODUCTION_RC`)
- [x] Authorized production AppData write policy for PracticeRecord / SentenceSkillRecord (genuine production identity only; RC uses isolated `20d3-release`)
- [x] Fail-closed refusal for mismatched identity / data root / language / account binding
- [x] Preserve legacy locked Study as fallback (Adaptive refused while ScreenGuard locks)

## 2. Existing account-server compatibility

- [x] Injected/local transport exercises for auth + vocabulary sync shapes (no live production requests)
- [x] Confirm practice/sentence records stay device-local (no new sync payloads)
- [x] No live AI; open writing honestly ungraded; NaN/Inf rejected before GradeResult
- [ ] Signed-in session under production identity with Owner credentials — **deferred to Owner-authorized connected smoke**

## 3. Controlled production-connected RC smoke

- [x] ADR-025 production RC build (`langstudyguard-rc`, channel=production, v1.6.0) under `.local\20d3-release\`
- [x] Network-refused trial path (`LG_20D3_NETWORK_REFUSED=1`) — not claimed as live smoke
- [x] Distinct from network-disabled isolated 20d2 RC
- [ ] Owner-authorized production-connected smoke without network-refused marker — **pending**
- [x] Updater still blocked under RC smoke; production AppData not used as RC data root

## 4. Real upgrade authorization and backup/rollback

- [x] Carry-forward Phase 20.2 synthetic upgrade/rollback evidence
- [ ] Owner-authorized backup of installed v1.5.0 data before upgrade — **pending**
- [ ] Non-destructive upgrade validation on controlled copy first — **pending Owner**
- [ ] Rollback plan execution on Owner machine — **pending**

## 5. Final Owner acceptance and public release

- [ ] Owner acceptance of proposed v1.6.0 scope (including deferred locked-adaptive and AI contract)
- [ ] Public release brief before replacing installed EXE / Startup behavior
- [ ] Publication tag and download artifact only after explicit approval

## Deferred (explicitly not required for initial v1.6.0)

- Adaptive locked-study replacement
- C-APP-AI-001 wire-contract extension for full structured sentence feedback
