# How to update project memory

Update `.ai/` **only for durable facts** — not for temporary debugging or session chatter.

Follow [KNOWLEDGE_LIFECYCLE.md](../agent_playbook/KNOWLEDGE_LIFECYCLE.md): keep HOT docs within soft budgets; close phases without re-copying full narratives into `current_state` / `roadmap`; archive only with stubs or updated links; never rewrite FAIL/UNSAFE evidence to look successful. Update [lifecycle_manifest.yaml](../lifecycle_manifest.yaml) when classifying or archiving material documents.

**Standing rule:** a completed phase, architectural change, operational change, or safety fix is not fully closed until the relevant `.ai/` files match the repository, the tests, and the deployment evidence. Chat history is not that record.

## When to update what

| Change | Update |
|--------|--------|
| Architecture / subsystem boundaries | [`architecture.md`](../architecture.md) and a new or existing ADR where appropriate |
| Invariant / must-not-break rule | [`invariants.md`](../invariants.md) **and** corresponding tests |
| Schema / persistence contracts | [`current_state.md`](../current_state.md) + relevant ADR and/or procedure (e.g. vocab schema) |
| Published desktop release | [`deployment_state.md`](../deployment_state.md) + [`current_state.md`](../current_state.md) + the release record. A release does not deploy a backend |
| Completed or current roadmap phase | [`current_state.md`](../current_state.md) + [`roadmap.md`](../roadmap.md) |
| Deployed, enabled, or still blocked operations | [`deployment_state.md`](../deployment_state.md) only, with date and provenance; other files link to it. Update it the day the Owner confirms a deployment. Do not mark a plan milestone deployed because its source commit exists |
| Windows install or Startup safety | [`current_state.md`](../current_state.md), [`invariants.md`](../invariants.md), and [ADR-023](../decisions/ADR-023-windows-installation-safety.md) |

## What does not belong in `.ai/`

- Temporary debugging notes
- Session-only implementation details
- Raw chat transcripts
- Exhaustive “files touched today” lists
- Details easily discovered from a single function in code

## ADR history

Do **not** rewrite old ADR history when a decision changes.

Instead:

1. Mark the old ADR status as **`Superseded by ADR-XXX`**
2. Create a **new Accepted** ADR (`ADR-XXX`) that records the replacement decision

## Authority

- Project memory must **not** duplicate easily discoverable implementation details.
- **Code and tests remain authoritative** for exact behavior.
- If memory conflicts with tested behavior, investigate — do not blindly trust either side.

## Related

- [`.ai/README.md`](../README.md) — purpose and agent workflow
- [`HOW_TO_RUN_TESTS.md`](HOW_TO_RUN_TESTS.md)
