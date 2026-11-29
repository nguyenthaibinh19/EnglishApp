# Cold archive index (V1)

Retrieval tier: **COLD**. Archiving changes placement, not authority. Active restrictions remain in HOT/WARM and [NEGATIVE_KNOWLEDGE.md](../agent_playbook/NEGATIVE_KNOWLEDGE.md).

Pre-compaction rolling docs: Git pathspecs at `3c116b2:.ai/current_state.md` and `3c116b2:.ai/roadmap.md`.

## Layout

| Folder | Use |
|--------|-----|
| `historical-handoffs/` | Dated chat-boundary snapshots |
| `completed-plans/` | Closed phase evidence / lab docs no longer needed routinely |
| `superseded-designs/` | Reserved (empty in V1) |
| `retired-procedures/` | Reserved (empty in V1) |
| `historical-checkpoints/` | Reserved for future checkpoint extracts (empty in V1) |

Stubs remain under original `.ai/plans/` and `.ai/agent_playbook/handoffs/` paths.

## Archived items (V1)

| Original path | Archive path | Topic / status | Reason | Source rev | Replacement / notes |
|---------------|--------------|----------------|--------|------------|---------------------|
| `agent_playbook/handoffs/2026-11-03-phase-18B8.md` | `historical-handoffs/…` | HISTORICAL handoff | Dated snapshot | pre-`3c116b2` | `ACTIVE_HANDOFF.md` |
| `agent_playbook/handoffs/2026-11-16-phase-18B9-offbox.md` | `historical-handoffs/…` | HISTORICAL handoff | Dated snapshot | pre-`3c116b2` | `PHASE-18B.9-offbox-status.md` (still WARM) |
| `plans/PHASE-18B.9D5A2D2-wsl-isolation.md` | `completed-plans/…` | FAIL evidence | COLD body; restriction remains | pre-`3c116b2` | Negative knowledge row |
| `plans/PHASE-18B.9D5A2D3-helper-journal-evidence.md` | `completed-plans/…` | FAIL evidence | same | pre-`3c116b2` | Negative knowledge row |
| `plans/PHASE-18B.9D5A2D4…D7`, `D5A2C3`, `D5A2D0`, `9B`, `9C1`, `accelerated-readiness` | `completed-plans/…` | Closed 18B.9 subgates | Completed evidence | pre-`3c116b2` | Off-box status plan stays active/paused |
| `plans/GOV-0A*`, `GOV-0E-A*` | `completed-plans/…` | Closed governance smokes | Historical | pre-`3c116b2` | `ecosystem/` remains WARM |
| `plans/PHASE-18C.4B/C`, `18C.4P-R1…R5` | `completed-plans/…` | Lab/pilot step docs | Historical | pre-`3c116b2` | 18C closures still in current_state |
| `plans/APP-*`, `HETZNER-*` | `completed-plans/…` | Historical audits/RC notes | Historical | pre-`3c116b2` | Stub at original path |

**Unresolved risks kept visible in HOT:** 18B.9 PAUSED; Drive NOT CONFIGURED; 18B.10B–E unauthorized; historical UNSAFE audit (Issue #8).

## Not archived in V1 (ambiguous / still WARM)

- `PHASE-18B.9-offbox-status.md` — active pause map
- `PHASE-18B.10A-api-abuse-resistance-audit.md` — deferred implementation constraints
- `PHASE-18B.3`, `18C.1–4` core acceptance docs still referenced
- All accepted ADRs; `invariants.md`; active procedures; Phase 19–20 plans
- `PHASE-19.1-ux-redesign-spec.md` — still governs deferred item 8 / direction
