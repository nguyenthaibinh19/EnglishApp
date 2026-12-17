# Active handoff

Rolling HOT coordination for continuous Leader recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **Active branch:** `phase20.3b/production-connected-validation` (PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46))
- **Verified R3 tip (R4 base):** `b073bdf621508461bc032df6d024f913ce38cc73`
- **R3 implementation SHA:** `5c90c955f8e778e3fe5e07dbfef50c93bdc9f539`
- **R4 implementation SHA:** `cd490bce3c2dbcb1774677e7df43c217016e445a`
- **Independently reviewed R4 tip:** `557a1925e684c666d3fc59a7320a951eb16cb081` (subsequent documentation checkpoint does not change this tested pin).
- **Canonical ≠ Memory tip:** Personal AI Brain is orientation only. Layer 4 may remain stale (`BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** Phase 20.3B activation-safety preflight **R4 ACCEPTED** (executed contract only; active PR unmerged).
- **Architect decisions (2026-12-17):** `APP_20D3B_R4_INDEPENDENT_REVERIFICATION_ACCEPTED`; `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED`.
- **Exact scope:** A–D implementation + synthetic/independent-probe evidence only. No merge, connected smoke, real auth/sync, upgrade, or EXE replace.
- **Product gate:** 20.3A CLOSED; Genuine Leader handoff V1 CLOSED; 20.3B connected validation **NOT STARTED**.

## 3. Latest Leader / Owner decisions

- Independent Codex R4 re-verification accepted: **55 pass / 7 UNVERIFIED skips / 0 fail**; all 12 prior completion failures corrected. Preflight accepted, not full milestone or release acceptance.
- Owner decision (2026-12-17): after R4, Owner and ChatGPT directly develop; ChatGPT maintains canonical project documentation; Cursor becomes optional implementation support; Codex remains selective independent QA. [Canonical workflow](AI_AGENT_WORKFLOW.md).
- D2–D5 accepted within executed R3 scope; R4 does not reopen them except to prevent regression.
- Accepted architecture preserved (independent frozen anchor, exact mode roots, F2/F4, Sync event-first).
- Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3; not an R4 activation regression).

## 4. Pending corrections / review

- R4 bounded acceptance complete; no R5 required by the agreed evidence.
- Read-only primary developer takeover: recover architecture, applicable ADRs, code/test baseline and engineering workflow before source changes.
- Actual frozen RC build / isolated smoke, connected smoke and controlled upgrade remain Owner-gated; Gate 3 deferred.

## 5. Blockers / unresolved risks

- Public release **v1.5.0**; proposed **v1.6.0** merged unreleased.
- Production-connected RC / real upgrade / EXE / Startup / lock: **not authorized**.
- Actual frozen EXE behavior: **not yet verified** (synthetic frozen metadata only).
- Six real Windows symlink cases + one exclusive-handle strict resolution denial: **UNVERIFIED** (junctions verified; injected seams pass).
- Developer full suite is not clean: 1188 pass / 26 skip / 9 fail / 11 errors; independent QA did not rerun it.
- Upgrade/rollback reader closure: **UNVERIFIED** (deferred Gate 3).
- Host-admin / fully compromised process remains **out of threat model**.

## 6. Local / uncommitted work

- Independent QA reports its existing local worktree remained at `440a99ecb316e3a9c69e8c7ef72b591d2ac84b8e`, clean tracked status before/after; it tested a separate pinned archive, not that HEAD. Reconcile local branch/dirty state before new implementation. The Architect has not inspected that local worktree.

## 7. Evidence

- Checklist: [PHASE-20.3B-production-connected-validation-checklist.md](../plans/PHASE-20.3B-production-connected-validation-checklist.md)
- Original R2 / R3 / R3_INDEPENDENT QA (preserved): under `D:\EnglishApp\qa-evidence\`
- R4 harness: `D:\EnglishApp\qa-evidence\APP_20D3B_R4`
- Probe hashes: original41 `e668a6a7…`; completion21 `da1e6813…`
- Independent R4 evidence: `qa-evidence/APP_20D3B_R4_INDEPENDENT/ARCHITECT-REPORT.txt` and preserved suite logs/source manifest on Owner workstation. Architect reviewed handback and verified GitHub SHA/diff, not raw local files.
- Combined independent acceptance: **55 passed / 0 failed / 7 UNVERIFIED skips**
- PR: https://github.com/nguyenthaibinh19/EnglishApp/pull/46

## 8. Authorized / unauthorized

**Authorized now:** Documentation-only acceptance/takeover checkpoint per workflow §11 and read-only engineering context recovery / next brief preparation.
**Unauthorized:** Source commit/push without scoped approval; merge; actual frozen RC build/launch; production-connected execution; real learner AppData; upgrade; EXE/Startup changes; auth/Sync/AI/VPS or Brain changes; inventing decisions.

## 9. Next permitted action / STOP

1. Record this acceptance and ownership transition; preserve the tested pin.
2. Owner + ChatGPT recover and inspect the relevant code/architecture/test environment; agree scope for the next implementation.
3. Actual frozen RC / isolated smoke and connected smoke / upgrade only under a **new** Owner/Architect brief; no implicit authorization.

**STOP:** No merge or production-connected activation from this checkpoint.
