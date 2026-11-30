# Phase 20.3 — Production activation checklist

Status: **CLOSED** — `APP_20D3A_ARCHITECT_ACCEPTED_CLOSED` / `APP_20D3A_CLOSED_PRODUCTION_RC`.

Architect merge: `APP_20D3A_ARCHITECT_ACCEPTED_READY_FOR_MERGE` → PR [#45](https://github.com/nguyenthaibinh19/EnglishApp/pull/45) merge `81b53d7b8d592fe8bdc418cfb9b444a4b230d273` (approved tip `e8230939887fbbfa29275c7f98145bfc51e41ffa`). Owner: **`APP_20D3A_ADAPTIVE_OWNER_TRIAL_ACCEPTED`**. Knowledge Lifecycle V1: **`APP_KNOWLEDGE_LIFECYCLE_V1_ARCHITECT_ACCEPTED_CLOSED`**.

Public release remains **v1.5.0**. Proposed **v1.6.0** is merged unreleased. Next: [PHASE-20.3B-production-connected-validation-checklist.md](PHASE-20.3B-production-connected-validation-checklist.md).

## Owner Adaptive acceptance

- **`APP_20D3A_ADAPTIVE_OWNER_TRIAL_ACCEPTED`** — Product Owner confirmed successful retest of Adaptive Vocabulary on RC built from `edbf1c2692d82b54cbe99515347241864428bf10`.
- Owner-accepted EXE preserved when later rebuilds occur: record SHA-256 `33c8b5d74560e9626bac019889f1fcf9cb10d03b59461e1d99f28ff992edaf5e` / `langstudyguard-rc-from-edbf1c2.exe` as applicable.

## Owner-reported defect (resolved)

- Symptom: Adaptive Vocabulary stayed at **0/5** during network-refused trial of `508e862…`.
- Root cause: success rotation + IR-only counter + no hard deferral.
- Fix source: `edbf1c2692d82b54cbe99515347241864428bf10` (Owner-accepted).

## Final closeout corrections (this tip)

1. Persistence: production and PRODUCTION_RC require authorized roots; refuse retired `20d1-candidate` / `20d2-readiness` and recovery/incident path segments.
2. `account_sync_bootstrap.maybe_start_account_sync` uses `trial_guest_boundary_active`.
3. Network-refused token clear verified via real `config.reload()` + isolated settings fixture.
4. AccountSyncEngine injected path asserts SYNC_PUT, preserved `operation_id`/`vocab_id`, and successful outbox acknowledgment.

**Focused tests:** 16 passed (`test_phase20_3_production_activation.py`).

**Final closeout RC:** source `2306d62b6923139b70fcc24e783b5fac057c6d7e` — `.local\20d3-release\dist\langstudyguard-rc.exe` SHA-256 `a7bd287f48ebfd7f6abc81798052b55d759ecd78cf49dcbed665bdb03533718a`; launcher `tools/launch_20d3_network_refused_rc.bat`; smoke `protected_unchanged: true`. Safety/boundary rebuild only — no Adaptive product redesign; full Owner Adaptive retest not required.

**Owner-accepted Adaptive EXE preserved:** `langstudyguard-rc-from-edbf1c2.exe` (SHA-256 `33c8b5d74560e9626bac019889f1fcf9cb10d03b59461e1d99f28ff992edaf5e`, source `edbf1c2…`).

**Post-merge Owner Memory sync (after Architect merge to verified remote main):** `brain sync --project-id english-app` — see [KNOWLEDGE_LIFECYCLE.md](../agent_playbook/KNOWLEDGE_LIFECYCLE.md) §9.

**Prior RC identities:** `508e862…` → `langstudyguard-rc-from-508e862.exe`; `3c116b2…` → `langstudyguard-rc-from-3c116b2.exe`.

## 1. Genuine production runtime and persistence

- [x] Explicit production Adaptive authorization distinct from local-candidate and isolated-20d2 markers
- [x] Unified guest-trial boundary includes network-refused 20d3 (`trial_guest_boundary_active` wired in `main` / `config` token adoption)
- [x] Production-connected RC may authenticate later; ScreenGuard lock / emergency lock enrollment still refused (`screen_lock_activation_allowed`)
- [x] `authorize_genuine_production` — frozen + channel + no identity_error + no trial markers (not `is_production` alone)
- [x] Practice/Sentence AppData allow only under verified production; RC uses isolated `20d3-release`
- [x] PRODUCTION_RC refuses retired candidate/readiness roots; recovery/incident segments refused at practice boundary
- [x] Guest-trial policy applied in `account_sync_bootstrap`
- [x] Legacy locked Study remains default under ScreenGuard

## 2. Existing account-server compatibility

- [x] Public `login_session` + `AccountSyncEngine.sync_once` via injected transports (no live production requests)
- [x] Vocabulary SYNC_PUT + outbox ack + operation/vocab identity preservation
- [x] Account-switch isolation by user_id store path
- [x] No practice/sentence sync payloads
- [x] NaN/Inf rejected before GradeResult
- [x] `config.reload()` clears stored token under network-refused guest trial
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
