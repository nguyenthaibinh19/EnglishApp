# StudyGuard project memory (`.ai/`)

Durable engineering memory for langstudyguard / StudyGuard. Chat is working context only.

**Lifecycle (V1):** [agent_playbook/KNOWLEDGE_LIFECYCLE.md](agent_playbook/KNOWLEDGE_LIFECYCLE.md) — HOT / WARM / COLD retrieval. Cold store: [archive/INDEX.md](archive/INDEX.md) + [archive/stub_map.yaml](archive/stub_map.yaml). Machine-readable index: [lifecycle_manifest.yaml](lifecycle_manifest.yaml) (coordinate with Antigravity before MCP parsers depend on it). Architect-accepted with minor corrections (`APP_KNOWLEDGE_LIFECYCLE_V1_ACCEPTED_WITH_MINOR_CORRECTIONS`).

## Source-of-truth hierarchy

```text
Tests / executable behavior  +  Current code  +  ADRs / invariants  +  Git history  +  Roadmap / current state
```

Investigate conflicts; do not blindly trust docs over tests or vice versa.

## Startup (lifecycle-aware)

1. Compact briefing (MCP `memory_briefing` if available; else HOT files below).
2. Verify **live Git**. For production, read [deployment_state.md](deployment_state.md): Git does not show what is deployed.
3. Retrieve relevant **WARM** docs for the task.
4. Retrieve **COLD** archive only for explicit historical investigation.
5. Read full applicable invariants/ADRs before consequential changes.

The **external** EnglishApp read-only Personal AI Brain MCP pilot is **approved** for briefing/retrieval when connected. Installing AI Memory **inside** LangStudyGuard (or Taste Skill) remains **unauthorized**. Memory is **reference, never execution authorization**. Repository stays usable when MCP is unavailable. Until Brain supports lifecycle-aware retrieval, do **not** claim COLD exclusion is operational at the MCP layer.

## HOT navigation

| File | Role |
|------|------|
| [current_state.md](current_state.md) | Released vs merged vs pending; restrictions; next action |
| [deployment_state.md](deployment_state.md) | **Canonical:** what runs on production, with date and provenance |
| [agent_playbook/ACTIVE_HANDOFF.md](agent_playbook/ACTIVE_HANDOFF.md) | Continuous coordination checkpoint |
| [agent_playbook/CHAT_HANDOFF_PROTOCOL.md](agent_playbook/CHAT_HANDOFF_PROTOCOL.md) | Continuous handoff + Memory-first onboarding |
| [agent_playbook/LEADER_ONBOARDING_PROMPT.md](agent_playbook/LEADER_ONBOARDING_PROMPT.md) | Permanent ChatGPT Tech Lead / Architect onboarding prompt (copy-ready) |
| [roadmap.md](roadmap.md) | Directional plan (compact) |
| [agent_playbook/NEGATIVE_KNOWLEDGE.md](agent_playbook/NEGATIVE_KNOWLEDGE.md) | Rejected / FAIL / deferred pointers |

## WARM (on demand)

| Path | Role |
|------|------|
| [invariants.md](invariants.md) | Rules that must not be broken |
| [architecture.md](architecture.md) | Subsystem boundaries |
| [decisions/](decisions/) | ADRs (accepted ADRs still govern) |
| [procedures/](procedures/) | How-to checklists still in force |
| [plans/](plans/) | Active/deferred/recent closed phase notes (+ stubs to archive) |
| [lessons.md](lessons.md) | Durable engineering lessons |
| [agent_playbook/AI_AGENT_WORKFLOW.md](agent_playbook/AI_AGENT_WORKFLOW.md) | Collaboration workflow |
| [ecosystem/](ecosystem/) | Cross-repo governance |

## COLD

[archive/](archive/) — historical handoffs and completed evidence. Prefer Git history for obsolete versions of rolling HOT documents.

## What belongs / does not

**Belongs:** ADRs, contracts, invariants, migration constraints, roadmap, procedures, durable lessons, lifecycle metadata.

**Does not:** raw chats, ephemeral debug notes, secrets, learner data, exhaustive single-session file lists.
