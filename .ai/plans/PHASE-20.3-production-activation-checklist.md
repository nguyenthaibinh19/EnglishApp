# Phase 20.3 — Production activation checklist (not started)

Status: **CHECKLIST ONLY**. Do not implement or execute from this document without a new Architect brief.

## 1. Genuine production runtime and persistence

- [ ] Explicit production Adaptive authorization distinct from local-candidate and isolated-20d2 markers
- [ ] Authorized production AppData write policy for PracticeRecord / SentenceSkillRecord
- [ ] Fail-closed refusal for mismatched identity / data root / language / account binding
- [ ] Preserve legacy locked Study as fallback until separate acceptance

## 2. Existing account-server compatibility

- [ ] Signed-in session under production identity with existing vocabulary Cloud Sync only
- [ ] Confirm practice/sentence records stay device-local (no new sync payloads)
- [ ] No live AI unless C-APP-AI-001 activation is separately approved

## 3. Controlled production-connected RC smoke

- [ ] ADR-025 `langstudyguard-rc` / `LG_RC_SMOKE` path with Owner-controlled credentials
- [ ] Distinct from network-disabled isolated 20d2 RC
- [ ] Updater still blocked; production AppData not overwritten by RC smoke data

## 4. Real upgrade authorization and backup/rollback

- [ ] Owner-authorized backup of installed v1.5.0 data before upgrade
- [ ] Non-destructive upgrade validation on controlled copy first
- [ ] Rollback plan: previous EXE + ignore new practice/sentence DBs
- [ ] No force-push; no silent destructive migration

## 5. Final Owner acceptance and public release

- [ ] Owner acceptance of proposed v1.6.0 scope (including deferred locked-adaptive and AI contract)
- [ ] Public release brief before replacing installed EXE / Startup behavior
- [ ] Publication tag and download artifact only after explicit approval

## Deferred (explicitly not required for initial v1.6.0)

- Adaptive locked-study replacement
- C-APP-AI-001 wire-contract extension for full structured sentence feedback
