# Active handoff

Rolling HOT coordination for continuous Leader recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **Active branch:** `phase20.3b/production-connected-validation` (PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46))
- **Verified R3 tip (R4 base):** `b073bdf621508461bc032df6d024f913ce38cc73`
- **R3 implementation SHA:** `5c90c955f8e778e3fe5e07dbfef50c93bdc9f539`
- **R4 implementation SHA:** `cd490bce3c2dbcb1774677e7df43c217016e445a`
- **Canonical ≠ Memory tip:** Personal AI Brain is orientation only. Layer 4 may remain stale (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** Phase 20.3B activation-safety preflight **R4** (A–D contract completion from independent R3). Delivery: `APP_20D3B_ACTIVATION_PREFLIGHT_R4_READY_FOR_INDEPENDENT_REVERIFICATION`.
- **Architect decisions:** `APP_20D3B_R3_INDEPENDENT_REVERIFICATION_ACCEPTED`; `APP_20D3B_ACTIVATION_PREFLIGHT_R4_REQUIRED`.
- **Exact scope:** A–D implementation + synthetic/independent-probe evidence only. No merge, connected smoke, real auth/sync, upgrade, or EXE replace.
- **Product gate:** 20.3A CLOSED; Genuine Leader handoff V1 CLOSED; 20.3B connected validation **NOT STARTED**.

## 3. Latest Leader / Owner decisions

- Independent Codex R3 re-verification accepted as QA evidence (not milestone acceptance).
- D2–D5 accepted within executed R3 scope; R4 does not reopen them except to prevent regression.
- Accepted architecture preserved (independent frozen anchor, exact mode roots, F2/F4, Sync event-first).
- Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3; not an R4 activation regression).

## 4. Pending corrections / review

- Independent re-verification of R4 against the established 62-probe acceptance contract.
- Architect acceptance only after independent re-verification.
- Connected smoke / controlled upgrade remain Owner-gated afterward.

## 5. Blockers / unresolved risks

- Public release **v1.5.0**; proposed **v1.6.0** merged unreleased.
- Production-connected RC / real upgrade / EXE / Startup / lock: **not authorized**.
- Actual frozen EXE behavior: **not yet verified** (synthetic frozen metadata only).
- Real Windows file/dir symlink privilege: **UNVERIFIED** (junctions verified).
- Upgrade/rollback reader closure: **UNVERIFIED** (deferred Gate 3).
- Host-admin / fully compromised process remains **out of threat model**.

## 6. Local / uncommitted work

- Report `git status` if dirty after R4 push.

## 7. Evidence

- Checklist: [PHASE-20.3B-production-connected-validation-checklist.md](../plans/PHASE-20.3B-production-connected-validation-checklist.md)
- Original R2 / R3 / R3_INDEPENDENT QA (preserved): under `D:\EnglishApp\qa-evidence\`
- R4 harness: `D:\EnglishApp\qa-evidence\APP_20D3B_R4`
- Probe hashes: original41 `e668a6a7…`; completion21 `da1e6813…`
- Combined acceptance: **55 passed / 0 failed / 7 skipped**
- PR: https://github.com/nguyenthaibinh19/EnglishApp/pull/46

## 8. Authorized / unauthorized

**Authorized now:** Independent re-verification of R4; then Architect acceptance.
**Unauthorized:** Merge; production-connected execution; real learner AppData; Brain engine changes; inventing decisions.

## 9. Next permitted action / STOP

1. Independent agent re-verifies R4 against original41 + completion21 (62-probe contract).
2. Architect accepts or requires further correction.
3. Connected smoke / upgrade only under a **new** Owner/Architect brief.

**STOP:** No merge or production-connected activation from this checkpoint.
