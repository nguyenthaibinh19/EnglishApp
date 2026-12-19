# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **Active branch:** `phase20.3b/production-connected-validation` (PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46), unmerged)
- **R4 implementation SHA:** `cd490bce3c2dbcb1774677e7df43c217016e445a`
- **Independently reviewed R4 tip:** `557a1925e684c666d3fc59a7320a951eb16cb081` (tested product pin; later documentation checkpoints must not change `app/`, `tests/`, or `tools/`)
- **Documentation reconciliation checkpoint:** `c1e3621bb63d9dfca92f79dc84bec8aba69f3dae`
- **Latest documentation checkpoint before this closeout:** `9037184177d1c1c373e3554db81b031aeaddbed5`
- **Canonical ≠ Memory tip:** Personal AI Brain is orientation only. Layer 4 may remain stale (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** Documentation-only targeted fix after Tech Lead review. Delivery: final F1/F2 procedure correction on PR #46. D1–D4 from `c1e3621` accepted within reviewed scope.
- **Accepted product position:** Phase 20.3A CLOSED; 20.3B activation preflight R4 **ACCEPTED** on the executed 62-probe contract only. No R5. No merge.
- **Exact scope:** `.ai/` documentation only. Preserve accepted R4 implementation.
- **Product gate:** 20.3B connected validation, actual frozen R4 EXE, and controlled upgrade **NOT STARTED**.

## 3. Latest Leader / Owner decisions

- Architect (2026-12-17): `APP_20D3B_R4_INDEPENDENT_REVERIFICATION_ACCEPTED`; `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`. Independent QA: **55 pass / 7 UNVERIFIED skips / 0 fail**.
- Owner (2026-12-17, historical): Owner + ChatGPT directly develop; ChatGPT owned `.ai/`.
- Owner (2026-12-19, current): Owner controls roadmap/scope/pace; **Antigravity** primary implementer and `.ai/` maintainer; **ChatGPT** Tech Lead / Architect (no routine briefs, no pace management); **Codex** independent QA after major Tech Lead reviews; **Cursor** optional support. [workflow](AI_AGENT_WORKFLOW.md).
- Accepted architecture preserved (independent frozen anchor, exact mode roots, F2/F4, Sync event-first).
- Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3).

## 4. Pending corrections / review

- ChatGPT Tech Lead review of this F1/F2 targeted documentation fix. Do not self-approve.
- Antigravity takeover: recover architecture, ADRs, code/test baseline before any source change.
- Actual frozen RC build / isolated smoke, connected smoke and controlled upgrade remain Owner-gated.

## 5. Blockers / unresolved risks

- Public release **v1.5.0**; proposed **v1.6.0** merged unreleased. PR #46 unmerged.
- Production-connected RC / real upgrade / EXE / Startup / lock: **not authorized**.
- Actual frozen EXE behavior: **not yet verified**.
- Six real Windows symlink cases + one exclusive-handle strict resolution denial: **UNVERIFIED** (junctions verified).
- Developer full suite is not clean (R4 developer run: 1188 pass / 26 skip / 9 fail / 11 errors). Independent QA did not rerun it.
- Upgrade/rollback reader closure: **UNVERIFIED** (deferred Gate 3).
- Residual UI copy may still mention `LG_ADAPTIVE_STUDY` after Phase 20 runtime authorization; source was not changed in this docs task.
- `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` unresolved.
- Host-admin / fully compromised process remains **out of threat model**.

## 6. Local / uncommitted work

- Primary checkout `D:\EnglishApp` may remain on an unrelated historical branch; use the `phase19.4a` worktree / PR #46 branch for this review. Reconcile `git status` before new implementation.

## 7. Evidence

- Checklist: [PHASE-20.3B-production-connected-validation-checklist.md](../plans/PHASE-20.3B-production-connected-validation-checklist.md)
- Preserved QA: `D:\EnglishApp\qa-evidence\APP_20D3B_R2`, `_R3`, `_R3_INDEPENDENT`, `_R4`, `_R4_INDEPENDENT`
- Probe hashes: original41 `e668a6a7…`; completion21 `da1e6813…`
- Combined independent acceptance: **55 passed / 0 failed / 7 UNVERIFIED skips**
- Architecture / invariants / ADR-025 clarification: [architecture.md](../architecture.md), [invariants.md](../invariants.md), [ADR-025](../decisions/ADR-025-environment-identity-and-isolation.md)
- PR: https://github.com/nguyenthaibinh19/EnglishApp/pull/46

## 8. Authorized / unauthorized

**Authorized now:** ChatGPT Tech Lead review of this documentation handoff; Antigravity read-only recovery after that review.
**Unauthorized:** Merge; actual frozen RC build/launch; production-connected execution; real learner AppData; upgrade; EXE/Startup changes; auth/Sync/AI/VPS or Brain changes; inventing decisions; reopening R4.

## 9. Next permitted action / STOP

1. Return this F1/F2 documentation correction to ChatGPT Tech Lead. STOP after handback.
2. After review, Antigravity recovers live Git, HOT docs, ADRs, source and tests with the Owner.
3. Actual frozen RC / isolated smoke and connected smoke / upgrade only under a **new** Owner brief.

**STOP:** No merge or production-connected activation from this checkpoint. Do not run `brain sync` before an accepted canonical merge.
