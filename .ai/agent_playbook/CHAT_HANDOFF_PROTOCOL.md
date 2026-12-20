# Continuous Leader handoff & Memory-first onboarding (V1)

Canonical protocol for ChatGPT Tech Lead / Architect replacement, including unexpected conversation context exhaustion. Owner-approved continuous readiness. In this V1 protocol, **Leader** means the ChatGPT Tech Lead / Architect role after the Owner decision of 2026-12-19. Primary implementation recovery for Antigravity uses the same live Git + HOT/WARM documents.

Related: [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md) (permanent kickoff) · [ACTIVE_HANDOFF.md](ACTIVE_HANDOFF.md) (rolling coordination) · [AI_AGENT_WORKFLOW.md](AI_AGENT_WORKFLOW.md) (roles & briefs) · [KNOWLEDGE_LIFECYCLE.md](KNOWLEDGE_LIFECYCLE.md) (HOT/WARM/COLD) · [current_state.md](../current_state.md) (accepted product position).

## 1. Canonical state vs active working state

| Layer | What it is | Authority |
|-------|------------|-----------|
| **Canonical state** | Accepted architecture, ADRs/invariants, closed milestones, verified `origin/main` | Live GitHub `main` + accepted docs/tests/code |
| **Active working state** | Current task, latest Owner feedback, Leader decisions, pending review, unmerged branch/PR, local dirty tree, authorization boundaries | `ACTIVE_HANDOFF.md` on the **applicable** branch + live Git of that branch/PR — **not** automatically accepted |

- Canonical `main` remains authoritative for **accepted** project knowledge.
- Active-branch documents describe **pending** work. Do not treat them as accepted canonical decisions until merged/accepted.
- Personal AI Brain (Web Brief / MCP) is a **retrieval and orientation** layer, not an independent authorization authority. Always verify live Git.

If a decision exists only in an unavailable conversation and was never persisted, **explicitly acknowledge it cannot be reliably recovered**. No agent may manufacture Owner or Leader decisions.

## 2. Continuous handoff (always-ready)

Do **not** wait until a conversation approaches its context limit. Keep the project continuously recoverable.

### 2.1 Rolling `ACTIVE_HANDOFF.md` fields

Maintain these fields (compact; refresh at material transitions only):

1. Last verified **canonical main** SHA  
2. **Active branch** and last verified revision (or `main` / none)  
3. Active **task** and exact scope  
4. Latest explicit **Leader** decision (quoted tag or short statement)  
5. Latest material **Owner** feedback  
6. Pending corrections and **review** status  
7. Known **blockers** / unresolved risks  
8. Local/uncommitted work (when reported)  
9. **Evidence** references: PR, commit, diff, tests, reports  
10. **Authorized** and **unauthorized** operations  
11. **Next permitted action** and **STOP** conditions  

### 2.2 When to refresh

Refresh `ACTIVE_HANDOFF.md` (and publish a documentation checkpoint when status changes) at:

- Important Leader/Owner decisions  
- Task assignment or scope change  
- Material failure / BLOCKED / UNSAFE  
- Review handback ready for Leader  
- Milestone accept / reject / close  
- Before intentional chat handoff  

**Not** after every message, green test, or routine micro-edit.

Dated files under `handoffs/` remain **immutable snapshots**. Prefer Git pathspecs for older rolling-document versions.

## 3. Leader onboarding protocol

A new Leader recovers sufficient understanding **without** reading the entire `.ai/` corpus or depending on the previous transcript.

### 3.1 Sequence

1. Read the latest Personal AI Brain **Web Brief** or MCP `memory_briefing` if available.  
2. Verify **live GitHub**: `origin/main`, active branch, open PR, relevant SHAs.  
3. Recover `current_state.md` and `ACTIVE_HANDOFF.md` from the **applicable** branch (usually `main`; use review-branch copies only for pending work).  
4. Read HOT documents; retrieve relevant **WARM** knowledge (invariants index → full ADRs/plans as needed).  
5. Read **full** applicable invariants, ADRs, **source**, and **tests** before consequential decisions.  
6. Retrieve **COLD** historical evidence only when needed.  
7. Reconcile conflicting, stale, reported vs independently verified information.  
8. Return an explicit onboarding readiness decision.

### 3.2 Readiness markers

| Marker | Meaning |
|--------|---------|
| `APP_LEADER_ONBOARDING_ACCEPTED` | Sufficient understanding of product state, active task, prior decisions, current authorization, and next action |
| `APP_LEADER_ONBOARDING_PARTIAL` | Gaps remain; name them; do not pretend full readiness |

**Reading a briefing alone is not sufficient.**

**Onboarding does not authorize** implementation, source changes, merge, deployment, or production activation.

### 3.3 Permanent new-chat kickoff prompt

**Canonical prompt file:** [LEADER_ONBOARDING_PROMPT.md](LEADER_ONBOARDING_PROMPT.md) (HOT / ACTIVE / maintained_reference).

The Owner may start a new ChatGPT conversation with only a repository link to that file and an instruction to read and execute it. Do **not** duplicate the full prompt body in this protocol or other docs.

## 4. Continuity evaluation (next genuine Leader handoff)

When the Owner and a **new** ChatGPT conversation perform a real handoff, record in [AI_MEMORY_EVALUATION.md](AI_MEMORY_EVALUATION.md):

- Briefing source SHA and size  
- Live canonical main and active-branch revisions  
- Additional documents retrieved  
- Correct recovery of product state  
- Correct recovery of latest Owner and Leader decisions  
- Correct identification of active tasks and authorization boundaries  
- Missing or stale information  
- Number of necessary Owner clarifications  
- Ability to recover and review the next actual implementation or independent QA report  
- Actual token telemetry if available; otherwise **N/A**  

Do **not** claim continuity success from a self-generated summary alone. Do **not** run a separate synthetic benchmark in place of the genuine handoff.

## 5. Safety

Never paste passwords, tokens, credential URLs, live learner rows, or private identities into handoffs, Memory, or chat. Use repository-relative and `%APPDATA%` / `%LOCALAPPDATA%` forms.

## 6. Web Brief ownership (derived reference only)

| Role | Responsibility |
|------|----------------|
| **ChatGPT Tech Lead / Architect** | Defines onboarding and major-phase acceptance criteria; reviews documentation; does not own routine implementation or pace |
| **Antigravity** | Primary EnglishApp implementer and ongoing `.ai/` documentation maintainer with the Owner; also maintains the Brain engine and briefing-generation logic as a separate external-project role |
| **Cursor (optional support)** | Previous primary EnglishApp implementer; returns scoped implementation/evidence when requested; no standing documentation ownership |
| **Personal AI Brain** | Generates the Web Brief from indexed knowledge |
| **Owner** | Provides the generated Web Brief to ChatGPT Web when direct MCP access is unavailable; runs post-merge sync after verified remote `main` |

Do **not** manually maintain a second canonical Web Brief inside EnglishApp. The Web Brief is **derived reference context**, not a source of authorization. Preserve GitHub fallback, live revision verification, and active-branch recovery when Memory is stale or MCP is unavailable.

**Post-merge sync (Owner), after verified remote `main`:**

```text
brain sync --project-id english-app
```

**Known Web Brief output path (Owner workstation):**

```text
D:\AI memory\brain-data\briefs\english-app-web-brief.md
```

**Path status:** Verified against the Owner Personal AI Brain sync helper convention (`brain-data\briefs\<project_id>-web-brief.md` in `D:\AI memory\sync-brain.ps1`) and confirmed present on the Owner workstation at addendum time. Not a second EnglishApp source of truth. If the Brain data-dir or sync helper changes, Antigravity/Owner update this path note; mark **reported / pending confirmation** until re-verified.
