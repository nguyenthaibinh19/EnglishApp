# Active handoff

Rolling HOT coordination for continuous recovery. Product position: [current_state.md](../current_state.md). Protocol: [CHAT_HANDOFF_PROTOCOL.md](CHAT_HANDOFF_PROTOCOL.md). Permanent ChatGPT Tech Lead kickoff: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md). Lifecycle: [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md).

## 1. Canonical vs active

- **Canonical main (verified):** `e6419d0a95875df3bf119a6076e954555cb4d8ee`
- **Active branch:** `phase20.3b/production-connected-validation` (PR [#46](https://github.com/nguyenthaibinh19/EnglishApp/pull/46), unmerged)
- **R4 implementation SHA:** `cd490bce3c2dbcb1774677e7df43c217016e445a`
- **Independently reviewed R4 tip:** `557a1925e684c666d3fc59a7320a951eb16cb081` (tested pin; docs commits must not change `app/`, `tests/`, or `tools/`)
- **Documentation reconciliation checkpoint:** `c1e3621bb63d9dfca92f79dc84bec8aba69f3dae`
- **Final accepted documentation checkpoint:** `59d93a3469878868f750773875bdd4bf6e4759b7`
- **Canonical ≠ Memory tip:** Personal AI Brain is orientation only (`brain-english-app` read-only MCP verified operational at canonical main `e6419d0a9587`; Layer 4 `chk_6b15668ee6194965` `superseded`, `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC`).

## 2. Active task and scope

- **Task:** Cursor → Antigravity handoff complete (`APP_ANTIGRAVITY_PRIMARY_DEVELOPER_ONBOARDING_COMPLETE`). Cursor documentation reconciliation **CLOSED**. Awaiting Owner's next task.
- **Accepted product position:** Phase 20.3A CLOSED; 20.3B preflight R4 **ACCEPTED** (62-probe contract only). No R5. No merge.
- **Exact scope:** `.ai/` rolling coordination update only. Tested R4 implementation (`557a1925…`) untouched.
- **Product gate:** Actual frozen R4 EXE, isolated smoke, production-connected execution, and controlled upgrade **NOT STARTED**.

## 3. Latest Leader / Owner decisions

- Tech Lead (2026-12-19, after `59d93a3469878868f750773875bdd4bf6e4759b7`): `APP_FINAL_DOCUMENTATION_RECONCILIATION_ARCHITECT_ACCEPTED`; `APP_CURSOR_TO_ANTIGRAVITY_HANDOFF_READY`.
- Architect (2026-12-17): `APP_20D3B_R4_INDEPENDENT_REVERIFICATION_ACCEPTED`; `APP_20D3B_ACTIVATION_PREFLIGHT_R4_ACCEPTED` (**55 pass / 7 UNVERIFIED skips / 0 fail**).
- Owner (2026-12-19, current): Owner controls roadmap/scope/pace; **Antigravity** primary implementer and `.ai/` maintainer; **ChatGPT** Tech Lead / Architect (no routine briefs/pace management); **Codex** independent QA after major Tech Lead reviews; **Cursor** optional support. [workflow](AI_AGENT_WORKFLOW.md).
- Accepted architecture preserved (independent frozen anchor, exact mode roots, F2/F4, Sync event-first).
- Deferred: `APP_20D3B_UPGRADE_ROLLBACK_READER_CLOSURE_UNVERIFIED` (Gate 3).

## 4. Pending corrections / review

- Cursor documentation reconciliation is **CLOSED** (no pending docs fix).
- Routine development proceeds directly between Owner and Antigravity; ChatGPT Tech Lead reviews major completed phases, followed by independent Codex QA.
- Actual frozen R4 RC build / isolated smoke, connected smoke, controlled upgrade, PR #46 merge, and public release remain Owner-gated.

## 5. Blockers / unresolved risks

- Public **v1.5.0**; proposed **v1.6.0** merged unreleased. PR #46 unmerged.
- Production-connected RC / real upgrade / EXE / Startup / lock: **not authorized**.
- Actual frozen R4 EXE behavior: **not yet verified**.
- Six real Windows symlink cases + one exclusive-handle strict resolution denial: **UNVERIFIED** (junctions verified).
- Developer full suite not clean (R4 run: 1188 pass / 26 skip / 9 fail / 11 errors). Independent QA did not rerun it.
- Upgrade/rollback reader closure: **UNVERIFIED** (deferred Gate 3).
- Residual `LG_ADAPTIVE_STUDY` UI copy and `adaptive_study.py` docstring lag the Phase 20 runtime contract.
- `BRAIN_ENGLISHAPP_STALE_LAYER4_AFTER_CANONICAL_SYNC` unresolved.
- Host-admin / fully compromised process remains **out of threat model**.

## 6. Local / uncommitted work

- Primary checkout `D:\EnglishApp` remains on unrelated `phase18b8/health-monitoring` with local untracked artifacts; do not disturb. PR #46 active worktree: `D:\EnglishApp-worktrees\phase19.4a`.

## 7. Evidence

- Checklist: [PHASE-20.3B-production-connected-validation-checklist.md](../plans/PHASE-20.3B-production-connected-validation-checklist.md)
- Preserved QA: `D:\EnglishApp\qa-evidence\APP_20D3B_R2`, `_R3`, `_R3_INDEPENDENT`, `_R4`, `_R4_INDEPENDENT`
- Probe hashes: original41 `e668a6a7…`; completion21 `da1e6813…`
- Combined independent acceptance: **55 passed / 0 failed / 7 UNVERIFIED skips**
- Clarifications: [architecture.md](../architecture.md), [invariants.md](../invariants.md), [ADR-025](../decisions/ADR-025-environment-identity-and-isolation.md)
- PR: https://github.com/nguyenthaibinh19/EnglishApp/pull/46

## 8. Authorized / unauthorized

**Authorized now:** Direct Owner + Antigravity development on Owner-selected tasks; `.ai/` documentation checkpoints under standing §11.
**Unauthorized:** Merge PR #46; actual frozen RC build/launch; production-connected execution; real learner AppData; upgrade; EXE/Startup changes; auth/Sync/AI/VPS or Brain engine changes; inventing decisions; reopening R4.

## 9. Next permitted action / STOP

1. Proceed with the Owner's next selected development task (do not autonomously choose a phase).
2. Actual frozen R4 RC / isolated smoke, connected smoke, controlled upgrade, PR #46 merge, and public release only under explicit Owner authorization.

**STOP:** No merge, build, or production-connected activation from this checkpoint. Do not run `brain sync` / `sync-brain.cmd` before an accepted canonical merge to `main`.
