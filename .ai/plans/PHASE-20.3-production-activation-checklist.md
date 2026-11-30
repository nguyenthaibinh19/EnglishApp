# Phase 20.3 — Production activation checklist

Status: **20.3A Adaptive Vocabulary Owner-trial blocker fix in closeout** — Adaptive Vocabulary is **not** Owner-accepted until retest.

Architect: production foundation accepted with corrections required (`APP_20D3A_PRODUCTION_FOUNDATION_ACCEPTED_CORRECTIONS_REQUIRED`). Knowledge Lifecycle V1: **Architect-accepted closed** (`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`).

Verified main baseline: `f971e9c4d0b22a763875d539eacec9db855ae17e`. Branch: `phase20.3/production-activation`.

## Owner-reported defect (RELEASE BLOCKER)

- Symptom: Adaptive Vocabulary stayed at **0/5** (word `beginnen`, stage Introduction / Làm quen) and felt non-terminating during network-refused RC trial of source `508e862b6992c64280d4254ddec5d14b1a616964`.
- Root cause: (1) successful assisted/recognition steps **rotated** to the next word, so a 5-new-word plan interleaved introductions before any Independent Recall; (2) header fraction counted **only** Independent Recall completions, so it stayed `0/5` through the whole assisted ladder; (3) prolonged failures never hard-deferred a word (soft presentation cap only).
- Fix: stay on the current word after cooperative success until Independent Recall; label progress as `Tự nhớ N/M` with assisted stage text; hard-defer after `DEFER_AFTER_PRESENTATIONS` without counting completion; incomplete exhaustion UI does not call study completion.
- Adaptive Vocabulary Owner acceptance: **pending focused Owner retest** on the rebuilt RC.

**Fix source SHA:** `edbf1c2692d82b54cbe99515347241864428bf10`.

**Rebuilt RC:** `.local\20d3-release\dist\langstudyguard-rc.exe` — SHA-256 `33c8b5d74560e9626bac019889f1fcf9cb10d03b59461e1d99f28ff992edaf5e`; launcher `tools/launch_20d3_network_refused_rc.bat`. Smoke `protected_unchanged: true`. Frozen Adaptive GUI automation: **not claimed**; Owner focused retest required.

**Regression:** 44 passed (`test_adaptive_vocabulary.py` + `test_adaptive_vocabulary_ui.py` + `test_adaptive_study_integration.py`), including 5-word GUI callback path `0/5 → 5/5`.

**Prior corrected RC (Owner trial):** source `508e862…` — preserved as `dist\langstudyguard-rc-from-508e862.exe`.

**Prior RC source identity:** `3c116b2497ccb7f61d31dc05852dd12250bfebbf` — `dist\langstudyguard-rc-from-3c116b2.exe`.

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
