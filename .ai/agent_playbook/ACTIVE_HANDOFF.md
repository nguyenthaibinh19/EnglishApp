# Active handoff

Rolling HOT coordination for continuous Leader recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **Active branch:** `phase20.3b/production-connected-validation` (PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46))
- **Verified R2 tip:** `4fabbfe170986e2e2099366a21a3ba48e11820b9`
- **R2 implementation SHA:** `b7a7c44f01efa9453899bbdf00ff0df7704a141f`
- **R3 tip:** (see latest push after this handoff update)
- **Canonical ≠ Memory tip:** Personal AI Brain is orientation only. Layer 4 may remain stale (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** Phase 20.3B activation-safety preflight **R3** (D1–D8 independent-QA-driven corrections). Delivery: `APP_20D3B_ACTIVATION_PREFLIGHT_R3_READY_FOR_INDEPENDENT_REVERIFICATION`.
- **Architect decisions:** `APP_20D3B_R2_INDEPENDENT_QA_ACCEPTED`; `APP_20D3B_ACTIVATION_PREFLIGHT_R3_REQUIRED`.
- **Exact scope:** D1–D8 implementation + synthetic/independent-probe evidence only. No merge, connected smoke, real auth/sync, upgrade, or EXE replace.
- **Product gate:** 20.3A CLOSED; Genuine Leader handoff V1 CLOSED; 20.3B connected validation **NOT STARTED**.

## 3. Latest Leader / Owner decisions

- Independent Codex QA accepted as evidence (not milestone acceptance).
- Accepted architecture preserved (independent frozen anchor, exact mode roots, F2/F4, Sync event-first).
- Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3; not an R2 activation regression).

## 4. Pending corrections / review

- Independent Codex **re-verification** of R3 against original 41 probes.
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

- Report `git status` if dirty after R3 push.

## 7. Evidence

- Checklist: [PHASE-20.3B-production-connected-validation-checklist.md](../plans/PHASE-20.3B-production-connected-validation-checklist.md)
- Original R2 QA (preserved): `D:\EnglishApp\qa-evidence\APP_20D3B_R2`
- R3 runner (harness-only; probes byte-identical): `D:\EnglishApp\qa-evidence\APP_20D3B_R3`
- Independent R3 probe result: **34 passed / 7 skipped / 0 failed**
- PR: https://github.com/nguyenthaibinh19/EnglishApp/pull/46

## 8. Authorized / unauthorized

**Authorized now:** Independent Codex re-verification of R3; then Architect acceptance.
**Unauthorized:** Merge; production-connected execution; real learner AppData; Brain engine changes; inventing decisions.

## 9. Next permitted action / STOP

1. Independent Codex re-verifies R3 against original probes.
2. Architect accepts or requires further correction.
3. Connected smoke / upgrade only under a **new** Owner/Architect brief.

**STOP:** No merge or production-connected activation from this checkpoint.
