# Cold archive index (V1)

Retrieval tier: **COLD**. Archiving changes placement, not authority. Active restrictions remain in HOT/WARM and [NEGATIVE_KNOWLEDGE.md](../agent_playbook/NEGATIVE_KNOWLEDGE.md).

Machine-readable stub → archive map: [stub_map.yaml](stub_map.yaml).

## Provenance pins (full SHAs)

| Role | Full commit |
|------|-------------|
| Pre-compaction source of archived plan/handoff bodies | `3c116b2497ccb7f61d31dc05852dd12250bfebbf` |
| Knowledge lifecycle V1 docs introduction (reviewed) | `6419c89acc2e402da042655d90c64e4c0d32aa58` |
| Pre-compaction HOT rolling narratives | `3c116b2497ccb7f61d31dc05852dd12250bfebbf:.ai/current_state.md`, `…:.ai/roadmap.md` |

Example recovery: `git show 3c116b2497ccb7f61d31dc05852dd12250bfebbf:.ai/plans/PHASE-18B.9D5A2D2-wsl-isolation.md`

## Layout

| Folder | Use |
|--------|-----|
| `historical-handoffs/` | Dated chat-boundary snapshots |
| `completed-plans/` | Closed phase evidence / lab docs no longer needed routinely |
| `superseded-designs/` | Reserved (empty in V1) |
| `retired-procedures/` | Reserved (empty in V1) |
| `historical-checkpoints/` | Reserved for future checkpoint extracts (empty in V1) |

Stubs remain under original `.ai/plans/` and `.ai/agent_playbook/handoffs/` paths and point at archive bodies.

## Archived items (V1)

Exact paths use POSIX form under `.ai/`. Source revision for moved bodies is always `3c116b2497ccb7f61d31dc05852dd12250bfebbf` unless noted.

| Original path | Archive path | Topic / status | Archive reason | Replacement / notes |
|---------------|--------------|----------------|----------------|---------------------|
| `agent_playbook/handoffs/2026-11-03-phase-18B8.md` | `archive/historical-handoffs/2026-11-03-phase-18B8.md` | HISTORICAL handoff | Dated snapshot | `agent_playbook/ACTIVE_HANDOFF.md` |
| `agent_playbook/handoffs/2026-11-16-phase-18B9-offbox.md` | `archive/historical-handoffs/2026-11-16-phase-18B9-offbox.md` | HISTORICAL handoff | Dated snapshot | `plans/PHASE-18B.9-offbox-status.md` (still WARM) |
| `plans/PHASE-18B.9D5A2D2-wsl-isolation.md` | `archive/completed-plans/PHASE-18B.9D5A2D2-wsl-isolation.md` | FAIL evidence | COLD body; restriction remains | Negative knowledge |
| `plans/PHASE-18B.9D5A2D3-helper-journal-evidence.md` | `archive/completed-plans/PHASE-18B.9D5A2D3-helper-journal-evidence.md` | FAIL evidence | same | Negative knowledge |
| `plans/PHASE-18B.9D5A2D4-interrupted-transfer-semantics.md` | `archive/completed-plans/…` | Closed subgate | Completed evidence | Off-box status stays WARM |
| `plans/PHASE-18B.9D5A2D5-revised-isolation-evidence.md` | `archive/completed-plans/…` | Closed subgate | Completed evidence | Off-box status stays WARM |
| `plans/PHASE-18B.9D5A2D6-source-integration-readiness.md` | `archive/completed-plans/…` | Closed subgate | Completed evidence | Off-box status stays WARM |
| `plans/PHASE-18B.9D5A2D7-source-integration-candidate.md` | `archive/completed-plans/…` | Closed subgate | Completed evidence | Off-box status stays WARM |
| `plans/PHASE-18B.9D5A2C3-production-readiness.md` | `archive/completed-plans/…` | Planning complete | Completed evidence | Off-box status stays WARM |
| `plans/PHASE-18B.9D5A2D0-canonical-source-inventory.md` | `archive/completed-plans/…` | Inventory | Completed evidence | Off-box status stays WARM |
| `plans/PHASE-18B.9B-local-recovery-poc.md` | `archive/completed-plans/…` | Closed PoC | Completed evidence | 18B.9 remains PAUSED |
| `plans/PHASE-18B.9C1-external-readiness.md` | `archive/completed-plans/…` | Design accepted | Completed evidence | 18B.9C2 still NOT AUTHORIZED |
| `plans/PHASE-18B.9-accelerated-readiness.md` | `archive/completed-plans/…` | Historical readiness | Completed evidence | Off-box status stays WARM |
| `plans/GOV-0A-governance-blueprint.md` | `archive/completed-plans/…` | Closed governance | Historical | `ecosystem/` remains WARM |
| `plans/GOV-0A-LEADERSHIP_HANDOFF_PROTOCOL.md` | `archive/completed-plans/…` | Closed governance | Historical | `ecosystem/` |
| `plans/GOV-0E-A1-agent-project-automation.md` | `archive/completed-plans/…` | Closed smoke | Historical | `ecosystem/` |
| `plans/GOV-0E-A2-live-smoke.md` | `archive/completed-plans/…` | Closed smoke | Historical | `ecosystem/` |
| `plans/PHASE-18C.4B-machine-a-lab-smoke.md` | `archive/completed-plans/…` | Lab smoke | Historical | 18C closures in HOT |
| `plans/PHASE-18C.4C-real-two-pc-acceptance.md` | `archive/completed-plans/…` | Lab acceptance | Historical | 18C closures in HOT |
| `plans/PHASE-18C.4P-R1-final-deployment-package.md` | `archive/completed-plans/…` | Pilot step | Historical | 18C.4P notes |
| `plans/PHASE-18C.4P-R1-upgrade-candidate.md` | `archive/completed-plans/…` | Pilot step | Historical | 18C.4P notes |
| `plans/PHASE-18C.4P-R2-dark-deploy.md` | `archive/completed-plans/…` | Pilot step | Historical | 18C.4P notes |
| `plans/PHASE-18C.4P-R3-test-client.md` | `archive/completed-plans/…` | Pilot step | Historical | 18C.4P notes |
| `plans/PHASE-18C.4P-R4-sync-activation.md` | `archive/completed-plans/…` | Pilot step | Historical | 18C.4P notes |
| `plans/PHASE-18C.4P-R5-progress-sync.md` | `archive/completed-plans/…` | Pilot step | Historical | 18C.4P notes |
| `plans/APP-114-VOCAB-RECOVERY-RC-SYNC-STATUS.md` | `archive/completed-plans/…` | Historical RC note | Historical | Stub at original path |
| `plans/APP-48-VOCAB-SOURCE-AUDIT.md` | `archive/completed-plans/…` | Historical audit | Historical | Stub at original path |
| `plans/APP-RC-ADD-WORD-SAVE.md` | `archive/completed-plans/…` | Historical RC note | Historical | Stub at original path |
| `plans/APP-RC-FREEHOME-SYNC-LABEL.md` | `archive/completed-plans/…` | Historical RC note | Historical | Stub at original path |
| `plans/HETZNER-LOGIN-API-READONLY-INSPECTION.md` | `archive/completed-plans/…` | Historical inspection | Historical | Stub at original path |

**Unresolved risks kept visible in HOT:** 18B.9 PAUSED; Drive NOT CONFIGURED; 18B.10B–E unauthorized; historical UNSAFE audit (Issue #8); Cloud Sync pilot observation unrechecked.

## Not archived in V1 (ambiguous / still WARM)

- `plans/PHASE-18B.9-offbox-status.md` — active pause map
- `plans/PHASE-18B.10A-api-abuse-resistance-audit.md` — deferred implementation constraints
- `PHASE-18B.3`, `18C.1–4` core acceptance docs still referenced
- All accepted ADRs; `invariants.md`; active procedures; Phase 19–20 plans
- `plans/PHASE-19.1-ux-redesign-spec.md` — still governs deferred item 8 / direction
