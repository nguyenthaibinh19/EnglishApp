# Phase 20.3 — Production activation checklist

Status: **20.3A corrected production RC ready for review** (`APP_20D3A_CORRECTED_PRODUCTION_RC_READY_FOR_REVIEW`).

Architect: production foundation accepted with corrections required (`APP_20D3A_PRODUCTION_FOUNDATION_ACCEPTED_CORRECTIONS_REQUIRED`). Knowledge Lifecycle V1: **Architect-accepted closed** (`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`).

Verified main baseline: `f971e9c4d0b22a763875d539eacec9db855ae17e`. Branch: `phase20.3/production-activation`.

Prior RC source identity (superseded binary): `3c116b2497ccb7f61d31dc05852dd12250bfebbf` — preserved as `dist\langstudyguard-rc-from-3c116b2.exe` under `.local\20d3-release\` when rebuilt.

## 1. Genuine production runtime and persistence

- [x] Explicit production Adaptive authorization distinct from local-candidate and isolated-20d2 markers
- [x] Unified guest-trial boundary includes network-refused 20d3 (`trial_guest_boundary_active` wired in `main` / `config` token adoption)
- [x] Production-connected RC may authenticate later; ScreenGuard lock / emergency lock enrollment still refused (`screen_lock_activation_allowed`)
- [x] `authorize_genuine_production` — frozen + channel + no identity_error + no trial markers (not `is_production` alone)
- [x] Practice/Sentence AppData allow only under verified production; RC uses isolated `20d3-release`
- [x] Legacy locked Study remains default under ScreenGuard

## 2. Existing account-server compatibility

- [x] Public `login_session` + `AccountSyncEngine.sync_once` via injected transports (no live production requests)
- [x] Vocabulary outbox ack path; account-switch isolation by user_id store path
- [x] No practice/sentence sync payloads
- [x] NaN/Inf rejected before GradeResult
- [ ] Signed-in session with Owner credentials — **deferred to Owner-authorized connected smoke**

## 3. Controlled production-connected RC smoke

- [x] ADR-025 production RC under `.local\20d3-release\`
- [x] Network-refused trial path (`LG_20D3_NETWORK_REFUSED=1`)
- [x] Distinct from isolated 20d2 RC
- [ ] Owner-authorized production-connected smoke — **pending**
- [x] Updater / Startup / production AppData isolation retained

## 4. Real upgrade authorization and backup/rollback

- [x] Carry-forward Phase 20.2 synthetic upgrade/rollback evidence
- [ ] Owner-authorized backup / controlled upgrade / rollback — **pending Owner**

## 5. Final Owner acceptance and public release

- [ ] Owner acceptance of proposed v1.6.0 scope
- [ ] Public release brief before installed EXE / Startup replacement

## Deferred (initial v1.6.0)

- Adaptive locked-study replacement
- C-APP-AI-001 wire-contract extension for full structured sentence feedback
